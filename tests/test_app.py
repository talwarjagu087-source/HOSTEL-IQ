import os
import unittest
from datetime import date, datetime, timedelta
from decimal import Decimal
from unittest.mock import patch
from urllib.parse import urlsplit

os.environ["DATABASE_URL"] = "sqlite://"

from app import (
    Attendance,
    Complaint,
    ComplaintTriage,
    Fee,
    OccupancySnapshot,
    ParentContact,
    Room,
    Student,
    User,
    Visitor,
    VisitorPass,
    WeeklyEmailLog,
    app,
    db,
    forecast_occupancy,
    send_weekly_parent_reports
)
from complaint_ai import classify_complaint
from hostel_assistant import answer_question
from werkzeug.security import generate_password_hash


class HostelAppTests(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        app.config["WTF_CSRF_ENABLED"] = False
        self.client = app.test_client()
        with app.app_context():
            db.drop_all()
            db.create_all()
            db.session.add(User(
                username="admin",
                password_hash=generate_password_hash("test-admin-password"),
                role="admin"
            ))
            db.session.commit()
        self.login(self.client, "admin", "test-admin-password")

    def tearDown(self):
        with app.app_context():
            db.session.remove()
            db.drop_all()

    def add_room(self, room_number="A-101", capacity=1):
        with app.app_context():
            db.session.add(Room(room_number=room_number, capacity=capacity))
            db.session.commit()

    def add_student(self, student_id="STU-1", room="A-101"):
        with app.app_context():
            db.session.add(Student(
                name="Alex Morgan",
                student_id=student_id,
                email="alex@example.com",
                phone="5550100",
                room=room
            ))
            db.session.commit()

    def login(self, client, username, password):
        return client.post("/login", data={
            "username": username,
            "password": password
        })

    def test_room_capacity_must_be_a_positive_integer(self):
        response = self.client.post("/rooms", data={
            "room_number": "A-101",
            "capacity": "not-a-number"
        })

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Capacity must be at least 1.", response.data)
        with app.app_context():
            self.assertEqual(Room.query.count(), 0)

    def test_student_cannot_be_assigned_to_a_full_or_unknown_room(self):
        self.add_room()
        student = {
            "name": "Alex Morgan",
            "student_id": "STU-1",
            "email": "alex@example.com",
            "phone": "5550100",
            "room": "A-101"
        }

        self.assertEqual(self.client.post("/students", data=student).status_code, 302)
        student["student_id"] = "STU-2"
        response = self.client.post("/students", data=student)
        self.assertIn(b"That room is full.", response.data)

        student["room"] = "UNKNOWN"
        response = self.client.post("/students", data=student)
        self.assertIn(b"Please select a valid room.", response.data)

        with app.app_context():
            self.assertEqual(Student.query.count(), 1)

    def test_attendance_records_valid_actions(self):
        self.add_room()
        self.add_student()

        response = self.client.post("/attendance", data={
            "student_id": "STU-1",
            "action": "Check In"
        })

        self.assertEqual(response.status_code, 302)
        with app.app_context():
            record = Attendance.query.one()
            self.assertEqual(record.action, "Check In")
            self.assertEqual(record.student_id, "STU-1")

        page = self.client.get("/attendance")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"Alex Morgan", page.data)

    def test_dashboard_renders_occupancy_insight(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Smart occupancy insight", response.data)
        self.assertIn(b"Add rooms and capacities", response.data)

    def test_dashboard_renders_responsive_shell_and_search_asset(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"HOSTELIQ", response.data)
        self.assertIn(b'aria-current="page"', response.data)
        self.assertIn(b'data-table-search', response.data)
        self.assertNotIn(b'class="nav-icon">?', response.data)

        script = self.client.get("/static/app.js")
        self.assertEqual(script.status_code, 200)
        try:
            self.assertIn(b"data-table-search", script.get_data())
        finally:
            script.close()

    def test_complaint_can_be_submitted_and_status_updated(self):
        self.add_room()
        self.add_student()

        response = self.client.post("/complaints", data={
            "student_id": "STU-1",
            "category": "Maintenance",
            "description": "The sink is leaking."
        })

        self.assertEqual(response.status_code, 302)
        with app.app_context():
            complaint = Complaint.query.one()
            complaint_id = complaint.id
            self.assertEqual(complaint.status, "Open")
            self.assertEqual(complaint.student_name, "Alex Morgan")
            triage = ComplaintTriage.query.filter_by(complaint_id=complaint.id).one()
            self.assertIn(triage.suggested_priority, ("High", "Medium", "Low"))

        page = self.client.get("/complaints")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"The sink is leaking.", page.data)

        response = self.client.post(
            f"/complaints/{complaint_id}/status",
            data={"status": "In Progress"}
        )
        self.assertEqual(response.status_code, 302)
        with app.app_context():
            self.assertEqual(db.session.get(Complaint, complaint_id).status, "In Progress")

        response = self.client.post(
            f"/complaints/{complaint_id}/status",
            data={"status": "Unknown"}
        )
        self.assertEqual(response.status_code, 400)
        with app.app_context():
            self.assertEqual(db.session.get(Complaint, complaint_id).status, "In Progress")

    def test_complaint_requires_a_valid_student_and_category(self):
        self.add_room()
        self.add_student()

        response = self.client.post("/complaints", data={
            "student_id": "UNKNOWN",
            "category": "Maintenance",
            "description": "The sink is leaking."
        })
        self.assertIn(b"Please select a valid student.", response.data)

        response = self.client.post("/complaints", data={
            "student_id": "STU-1",
            "category": "Invalid",
            "description": "The sink is leaking."
        })
        self.assertIn(b"Please select a valid complaint category.", response.data)

        with app.app_context():
            self.assertEqual(Complaint.query.count(), 0)

    def test_management_pages_require_authentication(self):
        anonymous_client = app.test_client()

        for path in (
            "/", "/analytics", "/students", "/rooms", "/room-recommendations",
            "/attendance", "/complaints", "/fees", "/parents", "/visitors",
            "/assistant"
        ):
            response = anonymous_client.get(path)
            self.assertEqual(response.status_code, 302)
            self.assertIn("/login", response.location)

    def test_student_portal_is_limited_to_the_signed_in_student(self):
        self.add_room()
        self.add_student()
        with app.app_context():
            db.session.add(User(
                username="alex",
                password_hash=generate_password_hash("test-student-password"),
                role="student",
                student_id="STU-1"
            ))
            db.session.commit()

        student_client = app.test_client()
        response = self.login(student_client, "alex", "test-student-password")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/student", response.location)

        response = student_client.get("/student")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Alex Morgan", response.data)

        response = student_client.get("/students")
        self.assertEqual(response.status_code, 403)

        response = student_client.post("/student", data={
            "category": "Maintenance",
            "description": "My room light is not working."
        })
        self.assertEqual(response.status_code, 302)
        with app.app_context():
            complaint = Complaint.query.one()
            self.assertEqual(complaint.student_id, "STU-1")

    def test_invalid_login_shows_generic_error(self):
        anonymous_client = app.test_client()
        response = self.login(anonymous_client, "unknown", "wrong-password")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Invalid username or password.", response.data)

    def test_post_without_csrf_token_is_rejected(self):
        app.config["WTF_CSRF_ENABLED"] = True
        try:
            response = app.test_client().post("/login", data={
                "username": "admin",
                "password": "test-admin-password"
            })
        finally:
            app.config["WTF_CSRF_ENABLED"] = False

        self.assertEqual(response.status_code, 400)

    def test_cli_creates_a_student_account_with_a_hashed_password(self):
        self.add_room()
        self.add_student()
        password = "test-student-secure"

        result = app.test_cli_runner().invoke(
            args=[
                "create-user",
                "--username", "alex",
                "--role", "student",
                "--student-id", "STU-1"
            ],
            input=f"{password}\n{password}\n"
        )

        self.assertEqual(result.exit_code, 0, result.output)
        with app.app_context():
            user = User.query.filter_by(username="alex").one()
            self.assertEqual(user.role, "student")
            self.assertEqual(user.student_id, "STU-1")
            self.assertNotEqual(user.password_hash, password)

    def test_cli_resets_an_existing_user_password(self):
        new_password = "new-admin-password-123"
        result = app.test_cli_runner().invoke(
            args=["set-user-password", "--username", "admin"],
            input=f"{new_password}\n{new_password}\n"
        )

        self.assertEqual(result.exit_code, 0, result.output)
        with app.app_context():
            user = User.query.filter_by(username="admin").one()
            self.assertNotEqual(user.password_hash, new_password)

        client = app.test_client()
        response = self.login(client, "admin", new_password)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.location, "/")

    def test_cli_password_reset_rejects_unknown_users(self):
        result = app.test_cli_runner().invoke(
            args=["set-user-password", "--username", "missing_user"],
            input="unused-password-123\nunused-password-123\n"
        )

        self.assertNotEqual(result.exit_code, 0)
        self.assertIn("No account exists", result.output)

    def test_fee_ledger_records_and_marks_a_payment(self):
        self.add_room()
        self.add_student()

        response = self.client.post("/fees", data={
            "student_id": "STU-1",
            "description": "January hostel fee",
            "amount": "12500.50",
            "due_date": "2027-01-10"
        })
        self.assertEqual(response.status_code, 302)

        with app.app_context():
            fee = Fee.query.one()
            fee_id = fee.id
            self.assertEqual(fee.status, "Pending")
            self.assertEqual(str(fee.amount), "12500.50")

        page = self.client.get("/fees")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"12500.50", page.data)
        dashboard = self.client.get("/")
        self.assertIn(b"12500.50", dashboard.data)

        response = self.client.post(f"/fees/{fee_id}/mark-paid")
        self.assertEqual(response.status_code, 302)
        with app.app_context():
            fee = db.session.get(Fee, fee_id)
            self.assertEqual(fee.status, "Paid")
            self.assertIsNotNone(fee.paid_at)

        self.add_second_student_account()
        student_client = app.test_client()
        self.login(student_client, "alex", "test-student-password")
        response = student_client.get("/student")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"January hostel fee", response.data)

    def add_second_student_account(self):
        with app.app_context():
            db.session.add(User(
                username="alex",
                password_hash=generate_password_hash("test-student-password"),
                role="student",
                student_id="STU-1"
            ))
            db.session.commit()

    def test_fee_amount_must_have_at_most_two_decimal_places(self):
        self.add_room()
        self.add_student()

        response = self.client.post("/fees", data={
            "student_id": "STU-1",
            "description": "Invalid precision",
            "amount": "12.345",
            "due_date": "2027-01-10"
        })
        self.assertIn(b"no more than two decimal places", response.data)
        with app.app_context():
            self.assertEqual(Fee.query.count(), 0)

    def test_security_can_check_in_and_check_out_visitors(self):
        self.add_room()
        self.add_student()
        with app.app_context():
            db.session.add(User(
                username="security1",
                password_hash=generate_password_hash("test-security-password"),
                role="security"
            ))
            db.session.commit()

        security_client = app.test_client()
        response = self.login(security_client, "security1", "test-security-password")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/visitors", response.location)

        response = security_client.get("/visitors")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(security_client.get("/fees").status_code, 403)

        response = security_client.post("/visitors", data={
            "visitor_name": "Jordan Lee",
            "visitor_phone": "5550101",
            "student_id": "STU-1",
            "purpose": "Family visit"
        })
        self.assertEqual(response.status_code, 302)

        with app.app_context():
            visitor = Visitor.query.one()
            visitor_id = visitor.id
            self.assertEqual(visitor.checked_in_by, "security1")
            self.assertIsNone(visitor.checked_out_at)

        qr_response = security_client.get(f"/visitors/{visitor_id}/qr")
        self.assertEqual(qr_response.status_code, 200)
        self.assertEqual(qr_response.mimetype, "image/svg+xml")
        self.assertIn(b"<svg", qr_response.data)
        with app.app_context():
            visitor_pass = VisitorPass.query.filter_by(visitor_id=visitor_id).one()
            pass_token = visitor_pass.token
        pass_page = security_client.get(f"/visitor-pass/{pass_token}")
        self.assertEqual(pass_page.status_code, 200)
        self.assertIn(b"Jordan Lee", pass_page.data)

        page = security_client.get("/visitors")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"Jordan Lee", page.data)

        response = security_client.post(f"/visitors/{visitor_id}/checkout")
        self.assertEqual(response.status_code, 302)
        with app.app_context():
            self.assertIsNotNone(db.session.get(Visitor, visitor_id).checked_out_at)
        self.assertEqual(
            security_client.post(f"/visitors/{visitor_id}/checkout").status_code,
            409
        )

    def test_local_complaint_model_suggests_category_priority_and_department(self):
        safety_result = classify_complaint(
            "A stranger entered behind me and I feel unsafe"
        )
        maintenance_result = classify_complaint(
            "Water is leaking from the ceiling and the pipe is broken"
        )

        self.assertEqual(safety_result["category"], "Safety")
        self.assertEqual(safety_result["priority"], "High")
        self.assertEqual(safety_result["department"], "Security")
        self.assertEqual(maintenance_result["category"], "Maintenance")
        self.assertEqual(maintenance_result["department"], "Maintenance")

    def test_parent_email_must_be_verified_before_weekly_report(self):
        self.add_room()
        self.add_student()
        with app.app_context():
            db.session.add(ParentContact(
                student_id="STU-1",
                parent_name="Taylor Morgan",
                email="parent@example.com",
                consent_given=False,
                email_verified=False
            ))
            db.session.commit()

            with patch("app.send_email") as send:
                counts = send_weekly_parent_reports(
                    date.today() - timedelta(days=6),
                    date.today()
                )

        self.assertEqual(counts, (0, 0, 0))
        send.assert_not_called()
        with app.app_context():
            self.assertEqual(WeeklyEmailLog.query.count(), 0)

    def test_parent_consent_verification_and_weekly_report_flow(self):
        self.add_room()
        self.add_student()

        with patch("app.send_email") as send:
            response = self.client.post("/parents", data={
                "student_id": "STU-1",
                "parent_name": "Taylor Morgan",
                "email": "parent@example.com",
                "consent": "yes"
            })
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"verification link was sent", response.data)
        self.assertEqual(send.call_count, 1)

        verification_url = next(
            part for part in send.call_args.args[2].split()
            if part.startswith("http://")
        )
        response = self.client.get(urlsplit(verification_url).path)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Email verified", response.data)

        period_end = date.today()
        period_start = period_end - timedelta(days=6)
        with app.app_context():
            db.session.add(Attendance(
                student_id="STU-1",
                student_name="Alex Morgan",
                action="Check In",
                recorded_at=datetime.combine(period_start, datetime.min.time())
            ))
            db.session.add(Fee(
                student_id="STU-1",
                description="Hostel fee",
                amount=Decimal("125.00"),
                due_date=period_end + timedelta(days=1)
            ))
            db.session.add(Complaint(
                student_id="STU-1",
                student_name="Alex Morgan",
                category="Maintenance",
                description="Leaking sink",
                status="Open"
            ))
            db.session.commit()

            with patch("app.send_email") as send_report:
                counts = send_weekly_parent_reports(period_start, period_end)
                body = send_report.call_args.args[2]

            self.assertEqual(counts, (1, 0, 0))
            self.assertIn("Days with recorded attendance events: 1", body)
            self.assertIn("Pending hostel fees: INR 125.00", body)
            self.assertIn("Pending complaints: 1", body)
            self.assertIn("real-time location tracking", body)
            self.assertEqual(WeeklyEmailLog.query.one().status, "Sent")

            with patch("app.send_email") as duplicate_send:
                duplicate_counts = send_weekly_parent_reports(period_start, period_end)
            self.assertEqual(duplicate_counts, (0, 0, 1))
            duplicate_send.assert_not_called()

    def test_failed_parent_report_is_logged_and_can_be_retried(self):
        self.add_room()
        self.add_student()
        period_end = date.today()
        period_start = period_end - timedelta(days=6)
        with app.app_context():
            contact = ParentContact(
                student_id="STU-1",
                parent_name="Taylor Morgan",
                email="parent@example.com",
                consent_given=True,
                email_verified=True
            )
            db.session.add(contact)
            db.session.commit()

            with patch("app.send_email", side_effect=OSError("SMTP unavailable")):
                counts = send_weekly_parent_reports(period_start, period_end)
            self.assertEqual(counts, (0, 1, 0))
            log = WeeklyEmailLog.query.one()
            self.assertEqual(log.status, "Failed")
            log_id = log.id

        with patch("app.send_email"):
            response = self.client.post(f"/parent-reports/{log_id}/retry")
        self.assertEqual(response.status_code, 302)
        with app.app_context():
            self.assertEqual(db.session.get(WeeklyEmailLog, log_id).status, "Sent")

    def test_room_recommendations_balance_occupancy_and_require_confirmation(self):
        self.add_room("A-101", 1)
        self.add_student("STU-1", "A-101")
        with app.app_context():
            db.session.add_all([
                Room(room_number="B-101", capacity=2),
                Room(room_number="C-101", capacity=2),
                Student(
                    name="Jamie Park",
                    student_id="STU-2",
                    email="jamie@example.com",
                    phone="5550102",
                    room="C-101"
                )
            ])
            db.session.commit()

        response = self.client.post("/room-recommendations", data={
            "student_id": "STU-1"
        })
        self.assertEqual(response.status_code, 200)
        suggestions_start = response.data.index(b"Suggestions for Alex Morgan")
        self.assertLess(
            response.data.index(b"B-101", suggestions_start),
            response.data.index(b"C-101", suggestions_start)
        )

        response = self.client.post(
            "/students/STU-1/assign-room",
            data={"room_number": "B-101"}
        )
        self.assertEqual(response.status_code, 302)
        with app.app_context():
            self.assertEqual(
                Student.query.filter_by(student_id="STU-1").one().room,
                "B-101"
            )

    def test_room_transfer_rejects_a_full_room(self):
        self.add_room("A-101", 1)
        self.add_room("B-101", 1)
        self.add_student("STU-1", "A-101")
        with app.app_context():
            db.session.add(Student(
                name="Jamie Park",
                student_id="STU-2",
                email="jamie@example.com",
                phone="5550102",
                room="B-101"
            ))
            db.session.commit()

        response = self.client.post(
            "/students/STU-1/assign-room",
            data={"room_number": "B-101"}
        )
        self.assertEqual(response.status_code, 409)

    def test_assistant_answers_approved_faqs_in_english_and_japanese(self):
        english = answer_question("How can I check my room allocation?", "en")
        japanese = answer_question("料金を確認したい", "ja")

        self.assertIn("warden", english)
        self.assertIn("ログイン", japanese)
        self.assertIn("approved answer", answer_question("unrelated question", "en"))

        response = self.client.post("/assistant", data={
            "language": "ja",
            "question": "料金を確認したい"
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn("ログイン".encode("utf-8"), response.data)

    def test_analytics_summarizes_saved_attendance_and_complaints(self):
        self.add_room()
        self.add_student()
        with app.app_context():
            db.session.add(Attendance(
                student_id="STU-1",
                student_name="Alex Morgan",
                action="Check In",
                recorded_at=datetime.now()
            ))
            db.session.add(Complaint(
                student_id="STU-1",
                student_name="Alex Morgan",
                category="Maintenance",
                description="The room light is broken"
            ))
            db.session.commit()

        response = self.client.get("/analytics")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Maintenance", response.data)
        self.assertIn(b"Recorded check-in/check-out events", response.data)
        self.assertIn(b"Forecast unavailable", response.data)

    def test_occupancy_forecast_requires_history_and_clamps_to_capacity(self):
        today = date.today()
        snapshots = [
            OccupancySnapshot(
                captured_on=today - timedelta(days=offset),
                student_count=10 + (6 - offset),
                bed_capacity=25
            )
            for offset in range(7)
        ]

        self.assertEqual(forecast_occupancy(snapshots[:6]), [])
        forecast = forecast_occupancy(snapshots)
        self.assertEqual(len(forecast), 7)
        self.assertEqual(forecast[0]["student_estimate"], 17)
        self.assertEqual(forecast[-1]["student_estimate"], 23)
        for snapshot in snapshots:
            snapshot.bed_capacity = 15
        capped_forecast = forecast_occupancy(snapshots)
        self.assertEqual(capped_forecast[-1]["student_estimate"], 15)

    def test_daily_snapshot_command_is_idempotent(self):
        self.add_room(capacity=3)
        self.add_student()

        runner = app.test_cli_runner()
        first = runner.invoke(args=["capture-daily-occupancy"])
        second = runner.invoke(args=["capture-daily-occupancy"])

        self.assertEqual(first.exit_code, 0, (first.output, first.exception))
        self.assertEqual(second.exit_code, 0, (second.output, second.exception))
        with app.app_context():
            snapshots = OccupancySnapshot.query.all()
            self.assertEqual(len(snapshots), 1)
            self.assertEqual(snapshots[0].student_count, 1)
            self.assertEqual(snapshots[0].bed_capacity, 3)

    def test_demo_seed_is_fictional_and_idempotent(self):
        runner = app.test_cli_runner()
        with app.app_context():
            User.query.delete()
            db.session.commit()

        first = runner.invoke(args=["seed-demo-data"])
        self.assertEqual(first.exit_code, 0, (first.output, first.exception))
        with app.app_context():
            self.assertEqual(Student.query.count(), 3)
            self.assertEqual(Room.query.count(), 2)
            self.assertEqual(Complaint.query.count(), 3)
            self.assertEqual(ComplaintTriage.query.count(), 3)
            self.assertEqual(Visitor.query.count(), 1)
            self.assertEqual(VisitorPass.query.count(), 1)
            self.assertEqual(ParentContact.query.count(), 3)
            self.assertFalse(ParentContact.query.filter_by(consent_given=True).first())
            self.assertEqual(WeeklyEmailLog.query.count(), 0)
            self.assertEqual(OccupancySnapshot.query.count(), 14)
            self.assertEqual(User.query.count(), 0)

        second = runner.invoke(args=["seed-demo-data"])
        self.assertEqual(second.exit_code, 0, (second.output, second.exception))
        with app.app_context():
            self.assertEqual(Student.query.count(), 3)
            self.assertEqual(Complaint.query.count(), 3)
            self.assertEqual(Visitor.query.count(), 1)
            self.assertEqual(OccupancySnapshot.query.count(), 14)

        account = runner.invoke(
            args=["create-user", "--username", "demo_admin", "--role", "admin"],
            input="demo-admin-password\ndemo-admin-password\n"
        )
        self.assertEqual(account.exit_code, 0, account.output)
        third = runner.invoke(args=["seed-demo-data"])
        self.assertEqual(third.exit_code, 0, (third.output, third.exception))

    def test_demo_seed_refuses_to_mix_with_real_hostel_records(self):
        self.add_room("A-101", 2)

        result = app.test_cli_runner().invoke(args=["seed-demo-data"])

        self.assertNotEqual(result.exit_code, 0)
        self.assertIn("separate database", result.output)
        with app.app_context():
            self.assertEqual(Room.query.count(), 1)
            self.assertEqual(Student.query.count(), 0)


if __name__ == "__main__":
    unittest.main()
