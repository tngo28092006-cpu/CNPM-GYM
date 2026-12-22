import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import click
from sqlalchemy import create_engine, inspect, text

from GymApp.services.merge_members import merge_members


class MergeMembersTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        root_patch = patch("GymApp.services.merge_members.ROOT", self.root)
        root_patch.start()
        self.addCleanup(root_patch.stop)
        self.engine = create_engine("sqlite://")
        self.addCleanup(self.engine.dispose)
        with self.engine.begin() as c:
            c.exec_driver_sql("PRAGMA foreign_keys=ON")
            c.exec_driver_sql("CREATE TABLE gym_users(id INTEGER PRIMARY KEY)")
            c.exec_driver_sql("INSERT INTO gym_users VALUES (1), (2), (3)")
            c.exec_driver_sql("CREATE TABLE gym_members(code TEXT PRIMARY KEY, name TEXT)")
            c.exec_driver_sql("INSERT INTO gym_members VALUES ('A','An'), ('B','Bình'), ('C','Chi')")
            c.exec_driver_sql("CREATE TABLE gym_member_info(code TEXT PRIMARY KEY, gender TEXT, "
                              "birth_year INTEGER, user_id INTEGER)")
            c.exec_driver_sql("INSERT INTO gym_member_info VALUES ('A','Nam',2000,1), ('B','Nữ',2001,2)")
            c.exec_driver_sql("CREATE TABLE gym_member_trainers(member_code TEXT PRIMARY KEY, trainer_id INTEGER)")
            c.exec_driver_sql("INSERT INTO gym_member_trainers VALUES ('A',3)")

    def test_merge_twice(self):
        merge_members(self.engine)
        merge_members(self.engine)
        schema = inspect(self.engine)
        self.assertEqual(set(schema.get_table_names()), {"gym_users", "gym_members"})
        self.assertEqual(len(schema.get_foreign_keys("gym_members")), 2)
        with self.engine.connect() as c:
            rows = c.execute(text("SELECT name, gender, birth_year, user_id, trainer_id "
                                  "FROM gym_members ORDER BY code")).all()
            self.assertEqual(rows, [("An", "Nam", 2000, 1, 3), ("Bình", "Nữ", 2001, 2, None),
                                    ("Chi", None, None, None, None)])
        backup, = (self.root / "instance").glob("*.json")
        self.assertEqual(json.loads(backup.read_text(encoding="utf-8"))["gym_member_trainers"][0]["trainer_id"], 3)

    def test_conflict_keeps_old_tables(self):
        with self.engine.begin() as c:
            c.exec_driver_sql("ALTER TABLE gym_members ADD gender TEXT")
            c.exec_driver_sql("UPDATE gym_members SET gender='Khác' WHERE code='A'")
        with self.assertRaises(click.ClickException):
            merge_members(self.engine)
        self.assertEqual(len(inspect(self.engine).get_table_names()), 4)
