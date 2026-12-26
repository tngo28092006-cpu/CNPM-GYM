from datetime import date, timedelta
from unittest.mock import patch

from tests.test_auth import AppTestCase
from index import app
from GymApp import dao, db
from GymApp.models import Invoice, Member, Payment, Plan, User, UserRole, init_catalog
from GymApp.services import billing


class BillingTest(AppTestCase):
    def test_upgrade_credit_and_expiry(self):
        start = date(2026, 12, 1)
        with app.app_context(), patch("GymApp.dao.today_vn", return_value=start) as clock:
            init_catalog()
            member_user = User.query.filter_by(role=UserRole.MEMBER).one()
            receptionist = User.query.filter_by(role=UserRole.RECEPTIONIST).one()
            member = Member(code="HV_A", name="An", phone=member_user.phone, user=member_user,
                            months=0, registered=start)
            db.session.add(member)
            db.session.commit()

            def buy(code):
                invoice = billing.create_invoice(member, code)
                db.session.flush()
                return invoice

            def confirm(invoice):
                billing.confirm_payment(invoice.id, receptionist)
                db.session.commit()
                db.session.refresh(invoice)

            first = buy("GT_01")
            confirm(first)
            self.assertEqual(first.valid_until, start + timedelta(days=30))

            clock.return_value = start + timedelta(days=3)
            plans, prices = billing.plan_options(member)
            self.assertEqual(prices["GT_02"], 700000)
            self.assertEqual(len(plans), 4)
            upgrade = buy("GT_02")
            self.assertEqual(upgrade.upgrade_from_id, first.id)
            self.assertEqual(upgrade.amount, 700000)
            self.assertEqual(dao.membership_end(member), first.valid_until)
            confirm(upgrade)
            self.assertEqual(upgrade.valid_until, start + timedelta(days=90))

            # Chuỗi nâng cấp trong cùng cửa sổ ba ngày chỉ trả phần còn thiếu.
            next_upgrade = buy("GT_03")
            self.assertEqual(next_upgrade.amount, 800000)
            self.assertEqual(next_upgrade.upgrade_from_id, upgrade.id)
            confirm(next_upgrade)
            self.assertEqual(next_upgrade.valid_until, start + timedelta(days=180))
            self.assertEqual(sum(p.amount for p in Payment.query), 2000000)
            with self.assertRaisesRegex(ValueError, "gói thấp hơn"):
                buy("GT_01")
            self.assertNotIn("GT_01", {p.code for p in billing.plan_options(member)[0]})

            clock.return_value = start + timedelta(days=4)
            normal = buy("GT_04")
            self.assertIsNone(normal.upgrade_from_id)
            self.assertEqual(normal.amount, 3500000)
            confirm(normal)
            self.assertEqual(normal.valid_until, start + timedelta(days=540))
            self.assertEqual(billing.update_expiry(), 0)

            clock.return_value = normal.valid_until
            renewal = buy("GT_01")
            self.assertEqual(renewal.amount, 500000)
            confirm(renewal)
            self.assertEqual(renewal.valid_until, clock.return_value + timedelta(days=30))
            self.assertEqual(Invoice.query.count(), 5)
            self.assertEqual(dao.monthly_report(2026)["revenue"][11], 5500000)

    def test_member_cannot_downgrade(self):
        start = date(2026, 12, 1)
        with patch("GymApp.dao.today_vn", return_value=start):
            with app.app_context():
                init_catalog()
                user = User.query.filter_by(role=UserRole.MEMBER).one()
                receptionist = User.query.filter_by(role=UserRole.RECEPTIONIST).one()
                member = Member(code="HV_A", name="An", phone=user.phone, user=user,
                                months=0, registered=start)
                db.session.add(member)
                bill = billing.create_invoice(member, "GT_02")
                db.session.flush()
                billing.confirm_payment(bill.id, receptionist)
                db.session.commit()
            self.login("member@example.org")
            page = self.client.get("/member").text
            self.assertNotIn('value="GT_01"', page)
            self.assertIn('value="GT_03"', page)
            response = self.client.post("/member/plan",
                                        data=dict(plan="GT_01", csrf_token=self.token("/member")),
                                        follow_redirects=True)
            self.assertIn("gói thấp hơn", response.text)
            with app.app_context():
                self.assertEqual(Invoice.query.count(), 1)

    def test_future_renewal_and_expired_upgrade(self):
        start = date(2026, 12, 1)
        with patch("GymApp.dao.today_vn", return_value=start) as clock:
            with app.app_context():
                init_catalog()
                user = User.query.filter_by(role=UserRole.MEMBER).one()
                receptionist = User.query.filter_by(role=UserRole.RECEPTIONIST).one()
                member = Member(code="HV_A", name="An", phone=user.phone, user=user,
                                months=0, registered=start)
                db.session.add(member)
                first = billing.create_invoice(member, "GT_01")
                db.session.flush()
                billing.confirm_payment(first.id, receptionist)
                db.session.commit()
                clock.return_value = start + timedelta(days=1)
                late = billing.create_invoice(member, "GT_02")
                db.session.commit()
                clock.return_value = start + timedelta(days=31)
                with self.assertRaisesRegex(ValueError, "hết hạn"):
                    billing.confirm_payment(late.id, receptionist)
                db.session.rollback()
                self.assertEqual(Payment.query.count(), 1)
                billing.cancel_invoice(late.id)
                db.session.commit()

                normal = billing.create_invoice(member, "GT_01")
                db.session.flush()
                billing.confirm_payment(normal.id, receptionist)
                db.session.commit()
                clock.return_value += timedelta(days=4)
                renewal = billing.create_invoice(member, "GT_04")
                db.session.flush()
                billing.confirm_payment(renewal.id, receptionist)
                db.session.commit()
                self.assertEqual(member.months, 12)
                info = billing.membership_info(member)
                self.assertEqual(info["months"], 1)
                self.assertEqual(info["queued"][0]["months"], 12)
                self.assertTrue(info["active"])
                self.assertEqual(info["end"], normal.valid_until)
                queued_start = normal.valid_until
                with self.assertRaisesRegex(ValueError, "có thể hủy"):
                    billing.cancel_invoice(renewal.id)
                db.session.rollback()
            self.login("member@example.org")
            page = self.client.get("/member").text
            self.assertIn('class="fs-5">1 tháng</strong>', page)
            self.assertIn("Gói đã gia hạn", page)
            clock.return_value = queued_start
            self.assertIn('class="fs-5">12 tháng</strong>', self.client.get("/member").text)

    def test_directory_and_cancel_invoice(self):
        today = date(2026, 12, 1)
        with patch("GymApp.dao.today_vn", return_value=today):
            with app.app_context():
                init_catalog()
                user = User.query.filter_by(role=UserRole.MEMBER).one()
                member = Member(code="HV_A", name="Nguyễn An", phone=user.phone,
                                user=user, months=0, registered=today)
                other = Member(code="HV_B", name="Bình", phone="0911111111",
                               months=0, registered=today)
                db.session.add_all([member, other])
                db.session.flush()
                first = billing.create_invoice(member, "GT_01")
                second = billing.create_invoice(other, "GT_02")
                db.session.commit()
                first_id, second_id = first.id, second.id

            self.login("member@example.org")
            self.assertEqual(self.client.get("/reception/members").status_code, 403)
            token = self.token("/member")
            def cancel(number):
                return self.client.post(f"/invoices/{number}/cancel",
                                        data=dict(csrf_token=token), follow_redirects=True)
            self.assertIn("Không tìm thấy", cancel(second_id).text)
            self.assertIn("Đã hủy phiếu", cancel(first_id).text)
            with app.app_context():
                self.assertEqual(Invoice.query.count(), 1)
                self.assertEqual(Payment.query.count(), 0)
            self.client.post("/logout", data=dict(csrf_token=token))
            self.login("receptionist@example.org")
            page = self.client.get("/reception/members?q=Nguyễn").text
            self.assertIn("Nguyễn An", page)
            self.assertNotIn("HV_B", page)
            self.assertIn("1 hội viên", page)
            self.assertIn('value="HV_A"', self.client.get("/reception?member=HV_A").text)
            token = self.token("/reception")
            self.assertIn("Đã hủy phiếu", cancel(second_id).text)
            with app.app_context():
                self.assertEqual(Invoice.query.count(), 0)
                self.assertEqual(Member.query.count(), 2)

    def test_all_package_lengths_and_confirm_once(self):
        start = date(2026, 12, 1)
        with app.app_context(), patch("GymApp.dao.today_vn", return_value=start):
            init_catalog()
            receptionist = User.query.filter_by(role=UserRole.RECEPTIONIST).one()
            for n, months in enumerate((1, 3, 6, 12), 1):
                member = Member(code=f"HV_T{n}", name="An", phone=f"091111111{n}",
                                months=0, registered=start)
                db.session.add(member)
                invoice = billing.create_invoice(member, f"GT_{n:02}")
                db.session.flush()
                invoice_id, amount = invoice.id, invoice.amount
                # Giá phiếu được giữ nguyên nếu QTV sửa bảng giá sau khi lập phiếu.
                db.session.get(Plan, f"GT_{n:02}").price += 100000
                db.session.commit()
                payment_id = billing.confirm_payment(invoice_id, receptionist)
                db.session.commit()
                self.assertEqual(db.session.get(Payment, payment_id).amount, amount)
                self.assertEqual(dao.membership_end(member), start + timedelta(days=30 * months))
                with self.assertRaises(ValueError):
                    billing.confirm_payment(invoice_id, receptionist)
                db.session.rollback()
            self.assertEqual(Payment.query.count(), 4)
            self.assertEqual(dao.monthly_report(2026)["revenue"][11], 7200000)
            self.assertEqual(dao.monthly_report(2026)["active"], 4)

    def test_invalid_pending_not_counted(self):
        today = date(2026, 12, 1)
        with patch("GymApp.dao.today_vn", return_value=today), app.app_context():
            init_catalog()
            for n in range(2):
                member = Member(code=f"HV_T{n}", name="An", phone=f"091111111{n}",
                                months=0, registered=today)
                db.session.add(member)
                invoice = billing.create_invoice(member, "GT_01")
                db.session.flush()
                if n == 0:
                    invoice.pending_code = None
                else:
                    invoice.amount = -1
            db.session.commit()
            receptionist = User.query.filter_by(role=UserRole.RECEPTIONIST).one()
            for invoice_id in [invoice.id for invoice in Invoice.query.all()]:
                with self.assertRaises(ValueError):
                    billing.confirm_payment(invoice_id, receptionist)
                db.session.rollback()
            self.assertEqual(Payment.query.count(), 0)
            self.assertEqual(dao.monthly_report(2026)["revenue"][11], 0)
