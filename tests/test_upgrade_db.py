import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import click
from sqlalchemy import create_engine, inspect, text

from GymApp.services.upgrade_db import needs_upgrade, upgrade_schema


class UpgradeDatabaseTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        root_patch = patch("GymApp.services.upgrade_db.ROOT", self.root)
        root_patch.start()
        self.addCleanup(root_patch.stop)
        self.engine = create_engine("sqlite://")
        self.addCleanup(self.engine.dispose)
        with self.engine.begin() as c:
            c.exec_driver_sql("PRAGMA foreign_keys=ON")
            c.exec_driver_sql("CREATE TABLE gym_users(id INTEGER PRIMARY KEY)")
            c.exec_driver_sql("INSERT INTO gym_users VALUES (1), (2)")
            c.exec_driver_sql("CREATE TABLE gym_workouts(id INTEGER PRIMARY KEY, member_code TEXT, "
                              "trainer TEXT, day DATE, starts TIME NOT NULL, status TEXT)")
            c.exec_driver_sql("INSERT INTO gym_workouts VALUES "
                              "(1,'A','An','2026-12-22','08:00','Đã lên lịch'),"
                              "(2,'B','Bình','2026-12-23','09:00','Đã lên lịch')")
            c.exec_driver_sql("CREATE TABLE gym_workout_details(workout_id INTEGER PRIMARY KEY "
                              "REFERENCES gym_workouts(id), trainer_id INTEGER REFERENCES gym_users(id), ends TIME)")
            c.exec_driver_sql("INSERT INTO gym_workout_details VALUES (1,2,'09:00')")
            c.exec_driver_sql("CREATE TABLE gym_workout_exercises(id INTEGER PRIMARY KEY, "
                              "workout_id INTEGER REFERENCES gym_workouts(id), sets INTEGER, reps INTEGER)")
            c.exec_driver_sql("INSERT INTO gym_workout_exercises VALUES (1,1,3,12)")
            c.exec_driver_sql("CREATE TABLE gym_invoices(id INTEGER PRIMARY KEY, amount INTEGER, valid_until DATE)")
            c.exec_driver_sql("INSERT INTO gym_invoices VALUES (1,500000,'2027-01-21')")

    def test_upgrade_twice(self):
        self.assertTrue(needs_upgrade(self.engine))
        self.assertTrue(upgrade_schema(self.engine))
        self.assertFalse(upgrade_schema(self.engine))
        schema = inspect(self.engine)
        self.assertNotIn("gym_workout_details", schema.get_table_names())
        self.assertNotIn("starts", {c["name"] for c in schema.get_columns("gym_workouts")})
        with self.engine.connect() as c:
            self.assertEqual(c.execute(text("SELECT id, trainer_id, day FROM gym_workouts ORDER BY id")).all(),
                             [(1, 2, "2026-12-22"), (2, None, "2026-12-23")])
            self.assertEqual(c.execute(text("SELECT * FROM gym_workout_exercises")).all(), [(1, 1, 3, 12)])
            self.assertEqual(c.execute(text("SELECT amount, upgrade_from_id FROM gym_invoices")).all(),
                             [(500000, None)])
        backup, = (self.root / "instance").glob("*.json")
        snapshot = json.loads(backup.read_text(encoding="utf-8"))
        self.assertEqual(snapshot["gym_workouts"][0]["starts"], "08:00")
        self.assertEqual(snapshot["gym_workout_details"][0]["ends"], "09:00")

    def test_conflict_keeps_old_data(self):
        with self.engine.begin() as c:
            c.exec_driver_sql("ALTER TABLE gym_workouts ADD COLUMN trainer_id INTEGER")
            c.exec_driver_sql("UPDATE gym_workouts SET trainer_id=1 WHERE id=1")
        with self.assertRaises(click.ClickException):
            upgrade_schema(self.engine)
        self.assertIn("gym_workout_details", inspect(self.engine).get_table_names())
        self.assertIn("starts", {c["name"] for c in inspect(self.engine).get_columns("gym_workouts")})
