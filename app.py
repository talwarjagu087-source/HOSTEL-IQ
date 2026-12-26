import io
import hashlib
import hmac
import os
import re
import secrets
import smtplib
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from email.message import EmailMessage
from functools import wraps
from flask import Flask, Response, abort, g, render_template, request, redirect, session, url_for
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect
import qrcode
from qrcode.image.svg import SvgPathImage
from itsdangerous import BadSignature, URLSafeTimedSerializer
import click
from werkzeug.security import check_password_hash, generate_password_hash
from complaint_ai import classify_complaint
from hostel_assistant import answer_question

app = Flask(__name__)

app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get(
    "DATABASE_URL", "sqlite:///hostel.db"
)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["MAIL_SERVER"] = os.environ.get("MAIL_SERVER", "")
app.config["MAIL_PORT"] = int(os.environ.get("MAIL_PORT", "587"))
app.config["MAIL_USERNAME"] = os.environ.get("MAIL_USERNAME", "")
app.config["MAIL_PASSWORD"] = os.environ.get("MAIL_PASSWORD", "")
app.config["MAIL_FROM"] = os.environ.get("MAIL_FROM", "")
app.config["MAIL_USE_TLS"] = os.environ.get("MAIL_USE_TLS", "1") == "1"
app.config["APP_BASE_URL"] = os.environ.get(
    "APP_BASE_URL", "http://127.0.0.1:5000"
)

db = SQLAlchemy(app)
csrf = CSRFProtect(app)

COMPLAINT_CATEGORIES = [
    "Maintenance",
    "Cleanliness",
    "Noise",
    "Safety",
    "Other"
]
COMPLAINT_STATUSES = ["Open", "In Progress", "Resolved"]


class Student(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    student_id = db.Column(db.String(30), unique=True, nullable=False)
    email = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(15), nullable=False)
    room = db.Column(db.String(20), nullable=False)


class Room(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    room_number = db.Column(db.String(20), unique=True, nullable=False)
    capacity = db.Column(db.Integer, nullable=False)


class Attendance(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.String(30), nullable=False)
    student_name = db.Column(db.String(100), nullable=False)
    action = db.Column(db.String(20), nullable=False)
    recorded_at = db.Column(db.DateTime, default=datetime.now)


class Complaint(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.String(30), nullable=False)
    student_name = db.Column(db.String(100), nullable=False)
    category = db.Column(db.String(30), nullable=False)
    description = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="Open")
    submitted_at = db.Column(db.DateTime, nullable=False, default=datetime.now)


class ComplaintTriage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    complaint_id = db.Column(
        db.Integer,
        db.ForeignKey("complaint.id"),
        unique=True,
        nullable=False
    )
    suggested_category = db.Column(db.String(30), nullable=False)
    category_confidence = db.Column(db.Float, nullable=False)
    suggested_priority = db.Column(db.String(20), nullable=False)
    priority_confidence = db.Column(db.Float, nullable=False)
    suggested_department = db.Column(db.String(40), nullable=False)
    classified_at = db.Column(db.DateTime, nullable=False, default=datetime.now)


class Visitor(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    visitor_name = db.Column(db.String(100), nullable=False)
    visitor_phone = db.Column(db.String(20), nullable=False)
    student_id = db.Column(
        db.String(30),
        db.ForeignKey("student.student_id"),
        nullable=False
    )
    purpose = db.Column(db.String(200), nullable=False)
    checked_in_at = db.Column(db.DateTime, nullable=False, default=datetime.now)
    checked_out_at = db.Column(db.DateTime)
    checked_in_by = db.Column(db.String(80), nullable=False)


class VisitorPass(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    visitor_id = db.Column(
        db.Integer,
        db.ForeignKey("visitor.id"),
        unique=True,
        nullable=False
    )
    token = db.Column(db.String(64), unique=True, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.now)


class Fee(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(
        db.String(30),
        db.ForeignKey("student.student_id"),
        nullable=False
    )
    description = db.Column(db.String(100), nullable=False)
    amount = db.Column(db.Numeric(10, 2), nullable=False)
    due_date = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="Pending")
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.now)
    paid_at = db.Column(db.DateTime)


class ParentContact(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(
        db.String(30),
        db.ForeignKey("student.student_id"),
        unique=True,
        nullable=False
    )
    parent_name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(254), nullable=False)
    consent_given = db.Column(db.Boolean, nullable=False, default=False)
    consent_recorded_at = db.Column(db.DateTime)
    consent_recorded_by = db.Column(db.String(80))
    email_verified = db.Column(db.Boolean, nullable=False, default=False)
    verified_at = db.Column(db.DateTime)
    verification_token_hash = db.Column(db.String(64))
    verification_expires_at = db.Column(db.DateTime)


class WeeklyEmailLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    parent_contact_id = db.Column(
        db.Integer,
        db.ForeignKey("parent_contact.id"),
        nullable=False
    )
    student_id = db.Column(db.String(30), nullable=False)
    recipient = db.Column(db.String(254), nullable=False)
    period_start = db.Column(db.Date, nullable=False)
    period_end = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(20), nullable=False)
    sent_at = db.Column(db.DateTime)
    error_message = db.Column(db.String(500))


class OccupancySnapshot(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    captured_on = db.Column(db.Date, unique=True, nullable=False)
    student_count = db.Column(db.Integer, nullable=False)
    bed_capacity = db.Column(db.Integer, nullable=False)


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False)
    student_id = db.Column(
        db.String(30),
        db.ForeignKey("student.student_id"),
        unique=True
    )


with app.app_context():
    db.create_all()


@app.before_request
def load_logged_in_user():
    user_id = session.get("user_id")
    g.user = db.session.get(User, user_id) if user_id else None
    if user_id and g.user is None:
        session.clear()


@app.context_processor
def inject_current_user():
    return {"current_user": getattr(g, "user", None)}


def roles_required(*allowed_roles):
    def decorator(view_function):
        @wraps(view_function)
        def wrapped_view(*args, **kwargs):
            if g.user is None:
                return redirect(url_for("login"))
            if g.user.role not in allowed_roles:
                abort(403)
            return view_function(*args, **kwargs)
        return wrapped_view
    return decorator


def record_complaint(student, category, description):
    complaint = Complaint(
        student_id=student.student_id,
        student_name=student.name,
        category=category,
        description=description
    )
    db.session.add(complaint)
    db.session.flush()

    suggestion = classify_complaint(description)
    db.session.add(ComplaintTriage(
        complaint_id=complaint.id,
        suggested_category=suggestion["category"],
        category_confidence=suggestion["category_confidence"],
        suggested_priority=suggestion["priority"],
        priority_confidence=suggestion["priority_confidence"],
        suggested_department=suggestion["department"]
    ))
    db.session.commit()


def recommend_rooms(student, limit=3):
    recommendations = []
    for room in Room.query.order_by(Room.room_number).all():
        if room.room_number == student.room:
            continue
        occupied = Student.query.filter_by(room=room.room_number).count()
        available = room.capacity - occupied
        if available > 0:
            recommendations.append({
                "room": room,
                "occupied": occupied,
                "available": available,
                "occupancy_rate": round(occupied / room.capacity * 100)
            })

    recommendations.sort(
        key=lambda item: (
            item["occupancy_rate"],
            -item["available"],
            item["room"].room_number
        )
    )
    return recommendations[:limit]


def forecast_occupancy(snapshots, horizon=7):
    ordered = sorted(snapshots, key=lambda snapshot: snapshot.captured_on)
    if len(ordered) < 7:
        return []

    x_values = list(range(len(ordered)))
    y_values = [snapshot.student_count for snapshot in ordered]
    x_mean = sum(x_values) / len(x_values)
    y_mean = sum(y_values) / len(y_values)
    denominator = sum((x - x_mean) ** 2 for x in x_values)
    if denominator == 0:
        return []

    slope = sum(
        (x - x_mean) * (y - y_mean)
        for x, y in zip(x_values, y_values)
    ) / denominator
    intercept = y_mean - slope * x_mean
    last_snapshot = ordered[-1]
    forecast = []

    for offset in range(1, horizon + 1):
        raw_estimate = intercept + slope * (len(ordered) - 1 + offset)
        estimate = max(0, round(raw_estimate))
        if last_snapshot.bed_capacity > 0:
            estimate = min(estimate, last_snapshot.bed_capacity)
        forecast.append({
            "date": last_snapshot.captured_on + timedelta(days=offset),
            "student_estimate": estimate,
            "bed_capacity": last_snapshot.bed_capacity
        })

    return forecast


class MailConfigurationError(Exception):
    pass


def send_email(recipient, subject, body):
    mail_server = app.config["MAIL_SERVER"]
    mail_from = app.config["MAIL_FROM"]
    if not mail_server or not mail_from:
        raise MailConfigurationError(
            "Set MAIL_SERVER and MAIL_FROM before sending email."
        )
    if app.config["MAIL_USERNAME"] and not app.config["MAIL_PASSWORD"]:
        raise MailConfigurationError(
            "MAIL_PASSWORD is required when MAIL_USERNAME is set."
        )

    message = EmailMessage()
    message["From"] = mail_from
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(body)

    with smtplib.SMTP(
        mail_server,
        app.config["MAIL_PORT"],
        timeout=15
    ) as smtp:
        if app.config["MAIL_USE_TLS"]:
            smtp.starttls()
        if app.config["MAIL_USERNAME"]:
            smtp.login(
                app.config["MAIL_USERNAME"],
                app.config["MAIL_PASSWORD"]
            )
        smtp.send_message(message)


def parent_verification_serializer():
    return URLSafeTimedSerializer(
        app.config["SECRET_KEY"],
        salt="hostel-parent-email-verification"
    )


def issue_parent_verification(contact):
    token = parent_verification_serializer().dumps({
        "contact_id": contact.id,
        "email": contact.email
    })
    contact.verification_token_hash = hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()
    contact.verification_expires_at = datetime.now() + timedelta(hours=24)
    db.session.commit()

    verification_url = (
        app.config["APP_BASE_URL"].rstrip("/")
        + url_for("verify_parent_email", token=token)
    )
    send_email(
        contact.email,
        "Verify hostel status email address",
        (
            f"Hello {contact.parent_name},\n\n"
            "A hostel administrator recorded consent to receive weekly "
            "status reports for your ward. Verify this email address within "
            f"24 hours: {verification_url}\n\n"
            "If you did not agree to these reports, do not use the link and "
            "contact the hostel administration."
        )
    )


def weekly_report_body(contact, period_start, period_end):
    student = Student.query.filter_by(student_id=contact.student_id).first()
    if not student:
        raise ValueError("The student linked to this parent contact no longer exists.")

    attendance_dates = db.session.query(
        db.func.date(Attendance.recorded_at)
    ).filter(
        Attendance.student_id == student.student_id,
        db.func.date(Attendance.recorded_at) >= period_start.isoformat(),
        db.func.date(Attendance.recorded_at) <= period_end.isoformat()
    ).distinct().all()
    pending_fees = db.session.query(
        db.func.coalesce(db.func.sum(Fee.amount), 0)
    ).filter_by(student_id=student.student_id, status="Pending").scalar()
    pending_complaints = Complaint.query.filter(
        Complaint.student_id == student.student_id,
        Complaint.status.in_(("Open", "In Progress"))
    ).count()

    return (
        f"Dear {contact.parent_name},\n\n"
        "Here is the weekly hostel status report for your ward.\n\n"
        f"Student: {student.name} ({student.student_id})\n"
        f"Room: {student.room}\n"
        f"Reporting period: {period_start:%d %b %Y} - {period_end:%d %b %Y}\n"
        f"Days with recorded attendance events: {len(attendance_dates)}\n"
        f"Pending hostel fees: INR {pending_fees or Decimal('0.00')}\n"
        f"Pending complaints: {pending_complaints}\n\n"
        "Attendance counts are based only on recorded check-in/check-out "
        "events. They do not represent continuous or real-time location "
        "tracking. No approved-leave data is included in this report.\n\n"
        "Regards,\nHostel Administration"
    )


def deliver_weekly_report(contact, period_start, period_end, log):
    try:
        body = weekly_report_body(contact, period_start, period_end)
        send_email(
            contact.email,
            f"Weekly hostel status: {period_start:%d %b} - {period_end:%d %b}",
            body
        )
    except (MailConfigurationError, smtplib.SMTPException, OSError, ValueError) as error:
        log.status = "Failed"
        log.error_message = str(error)[:500]
        db.session.commit()
        return False

    log.status = "Sent"
    log.sent_at = datetime.now()
    log.error_message = None
    db.session.commit()
    return True


def send_weekly_parent_reports(period_start, period_end):
    contacts = ParentContact.query.filter_by(
        consent_given=True,
        email_verified=True
    ).all()
    sent_count = 0
    failed_count = 0
    skipped_count = 0

    for contact in contacts:
        already_sent = WeeklyEmailLog.query.filter_by(
            parent_contact_id=contact.id,
            period_start=period_start,
            period_end=period_end,
            status="Sent"
        ).first()
        if already_sent:
            skipped_count += 1
            continue

        log = WeeklyEmailLog(
            parent_contact_id=contact.id,
            student_id=contact.student_id,
            recipient=contact.email,
            period_start=period_start,
            period_end=period_end,
            status="Sending"
        )
        db.session.add(log)
        db.session.commit()

        if deliver_weekly_report(contact, period_start, period_end, log):
            sent_count += 1
        else:
            failed_count += 1

    return sent_count, failed_count, skipped_count


def prompt_account_password():
    password = click.prompt(
        "Password",
        hide_input=True,
        confirmation_prompt=True
    )
    if len(password) < 12:
        raise click.ClickException("Password must be at least 12 characters.")
    return password


@app.cli.command("create-user")
@click.option("--username", prompt="Username")
@click.option(
    "--role",
    type=click.Choice(["admin", "warden", "student", "security"]),
    default="admin",
    show_default=True,
    prompt=True
)
@click.option("--student-id", help="Required when creating a student account.")
def create_user(username, role, student_id):
    username = username.strip()
    if not username:
        raise click.ClickException("Username cannot be empty.")
    if User.query.filter_by(username=username).first():
        raise click.ClickException("That username already exists.")

    student = None
    if role == "student":
        if not student_id:
            raise click.ClickException("Student accounts require --student-id.")
        student = Student.query.filter_by(student_id=student_id.strip()).first()
        if not student:
            raise click.ClickException("No student has that Student ID.")
        if User.query.filter_by(student_id=student.student_id).first():
            raise click.ClickException("That student already has an account.")
    elif student_id:
        raise click.ClickException("--student-id is only valid for student accounts.")

    db.session.add(User(
        username=username,
        password_hash=generate_password_hash(prompt_account_password()),
        role=role,
        student_id=student.student_id if student else None
    ))
    db.session.commit()
    click.echo(f"Created {role} account '{username}'.")


@app.cli.command("set-user-password")
@click.option("--username", prompt="Username")
def set_user_password(username):
    username = username.strip()
    user = User.query.filter_by(username=username).first()
    if user is None:
        raise click.ClickException(f"No account exists for username '{username}'.")

    user.password_hash = generate_password_hash(prompt_account_password())
    db.session.commit()
    click.echo(f"Updated the password for '{username}'.")


@app.cli.command("seed-demo-data")
def seed_demo_data_command():
    non_demo_records = (
        Room.query.filter(~Room.room_number.like("DEMO-%")).first(),
        Student.query.filter(~Student.student_id.like("DEMO-%")).first(),
        User.query.filter(
            ~User.username.startswith("demo_", autoescape=True)
        ).first(),
        Attendance.query.filter(~Attendance.student_id.like("DEMO-%")).first(),
        Complaint.query.filter(~Complaint.student_id.like("DEMO-%")).first(),
        Visitor.query.filter(~Visitor.student_id.like("DEMO-%")).first(),
        Fee.query.filter(~Fee.student_id.like("DEMO-%")).first(),
        ParentContact.query.filter(~ParentContact.student_id.like("DEMO-%")).first(),
        WeeklyEmailLog.query.filter(~WeeklyEmailLog.student_id.like("DEMO-%")).first()
    )
    if any(non_demo_records):
        raise click.ClickException(
            "Demo seeding requires a separate database containing only DEMO-prefixed "
            "records and demo_ accounts."
        )

    demo_rooms = [
        ("DEMO-A-101", 3),
        ("DEMO-B-201", 4)
    ]
    for room_number, capacity in demo_rooms:
        if not Room.query.filter_by(room_number=room_number).first():
            db.session.add(Room(room_number=room_number, capacity=capacity))
    db.session.commit()

    demo_students = [
        ("DEMO-STU-1001", "Riya Sharma", "riya@example.test", "9000000001", "DEMO-A-101"),
        ("DEMO-STU-1002", "Kenji Sato", "kenji@example.test", "9000000002", "DEMO-A-101"),
        ("DEMO-STU-1003", "Aiko Tanaka", "aiko@example.test", "9000000003", "DEMO-B-201")
    ]
    for student_id, name, email, phone, room_number in demo_students:
        if not Student.query.filter_by(student_id=student_id).first():
            db.session.add(Student(
                student_id=student_id,
                name=name,
                email=email,
                phone=phone,
                room=room_number
            ))
    db.session.commit()

    students_by_id = {
        student.student_id: student
        for student in Student.query.filter(
            Student.student_id.like("DEMO-%")
        ).all()
    }
    demo_complaints = [
        ("DEMO-STU-1001", "Maintenance", "Water is leaking from the bathroom pipe."),
        ("DEMO-STU-1002", "Noise", "Loud music continues after quiet hours."),
        ("DEMO-STU-1003", "Safety", "The emergency exit is blocked.")
    ]
    for student_id, category, description in demo_complaints:
        if not Complaint.query.filter_by(
            student_id=student_id,
            description=description
        ).first():
            record_complaint(students_by_id[student_id], category, description)

    for student_id, _, _, _, _ in demo_students:
        fee_description = f"Demo hostel fee {date.today():%b %Y}"
        if not Fee.query.filter_by(
            student_id=student_id,
            description=fee_description
        ).first():
            db.session.add(Fee(
                student_id=student_id,
                description=fee_description,
                amount=Decimal("12500.00"),
                due_date=date.today() + timedelta(days=7)
            ))
        if not ParentContact.query.filter_by(student_id=student_id).first():
            db.session.add(ParentContact(
                student_id=student_id,
                parent_name="Demo Guardian",
                email=f"guardian-{student_id[-4:]}@example.test",
                consent_given=False,
                email_verified=False
            ))
    db.session.commit()

    current_time = datetime.now().replace(
        hour=8,
        minute=0,
        second=0,
        microsecond=0
    )
    for days_ago in range(14):
        event_date = date.today() - timedelta(days=days_ago)
        for index, (student_id, _, _, _, _) in enumerate(demo_students):
            event_time = datetime.combine(
                event_date,
                current_time.time()
            )
            if not Attendance.query.filter(
                Attendance.student_id == student_id,
                Attendance.action == "Check In",
                db.func.date(Attendance.recorded_at) == event_date.isoformat()
            ).first():
                db.session.add(Attendance(
                    student_id=student_id,
                    student_name=students_by_id[student_id].name,
                    action="Check In",
                    recorded_at=event_time
                ))
            if days_ago % 2 == 0 and index == 0 and not Attendance.query.filter(
                Attendance.student_id == student_id,
                Attendance.action == "Check Out",
                db.func.date(Attendance.recorded_at) == event_date.isoformat()
            ).first():
                db.session.add(Attendance(
                    student_id=student_id,
                    student_name=students_by_id[student_id].name,
                    action="Check Out",
                    recorded_at=event_time.replace(hour=20)
                ))
    db.session.commit()

    visitor = Visitor.query.filter_by(
        visitor_name="Demo Visitor",
        student_id="DEMO-STU-1001"
    ).first()
    if visitor is None:
        visitor = Visitor(
            visitor_name="Demo Visitor",
            visitor_phone="9000000099",
            student_id="DEMO-STU-1001",
            purpose="Family visit",
            checked_in_by="demo-security",
            checked_in_at=datetime.now() - timedelta(hours=1)
        )
        db.session.add(visitor)
        db.session.flush()
        db.session.add(VisitorPass(
            visitor_id=visitor.id,
            token=secrets.token_urlsafe(32)
        ))
        db.session.commit()

    bed_capacity = sum(capacity for _, capacity in demo_rooms)
    total_demo_students = len(demo_students)
    for days_ago in range(13, -1, -1):
        snapshot_date = date.today() - timedelta(days=days_ago)
        progress = 13 - days_ago
        historical_count = min(
            total_demo_students,
            max(0, total_demo_students - 3 + progress // 4)
        )
        if not OccupancySnapshot.query.filter_by(captured_on=snapshot_date).first():
            db.session.add(OccupancySnapshot(
                captured_on=snapshot_date,
                student_count=historical_count,
                bed_capacity=bed_capacity
            ))
    db.session.commit()
    click.echo("Added fictional DEMO records. No accounts or outbound emails were created.")


@app.cli.command("send-weekly-parent-reports")
def send_weekly_parent_reports_command():
    period_end = date.today()
    period_start = period_end - timedelta(days=6)
    sent_count, failed_count, skipped_count = send_weekly_parent_reports(
        period_start,
        period_end
    )
    click.echo(
        f"Weekly report run complete: {sent_count} sent, "
        f"{failed_count} failed, {skipped_count} already sent."
    )


@app.cli.command("capture-daily-occupancy")
def capture_daily_occupancy_command():
    captured_on = date.today()
    student_count = Student.query.count()
    bed_capacity = db.session.query(
        db.func.coalesce(db.func.sum(Room.capacity), 0)
    ).scalar()
    snapshot = OccupancySnapshot.query.filter_by(captured_on=captured_on).first()
    if snapshot is None:
        snapshot = OccupancySnapshot(
            captured_on=captured_on,
            student_count=student_count,
            bed_capacity=bed_capacity
        )
        db.session.add(snapshot)
    else:
        snapshot.student_count = student_count
        snapshot.bed_capacity = bed_capacity
    db.session.commit()
    click.echo(
        f"Saved occupancy snapshot for {captured_on}: "
        f"{snapshot.student_count} residents / {snapshot.bed_capacity} beds."
    )


@app.route("/login", methods=["GET", "POST"])
def login():
    message = ""
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = User.query.filter_by(username=username).first()

        if user and check_password_hash(user.password_hash, password):
            session.clear()
            session["user_id"] = user.id
            if user.role == "student":
                return redirect(url_for("student_portal"))
            if user.role == "security":
                return redirect(url_for("visitors"))
            return redirect(url_for("dashboard"))
        message = "Invalid username or password."

    return render_template("login.html", message=message)


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
@roles_required("admin", "warden")
def dashboard():
    total_students = Student.query.count()
    total_rooms = Room.query.count()
    total_beds = db.session.query(db.func.sum(Room.capacity)).scalar() or 0
    occupied_beds = total_students
    occupancy_rate = round(occupied_beds / total_beds * 100) if total_beds else 0
    pending_fee_total = db.session.query(
        db.func.coalesce(db.func.sum(Fee.amount), 0)
    ).filter_by(status="Pending").scalar()
    visitors_on_site = Visitor.query.filter_by(checked_out_at=None).count()
    today = date.today()
    attendance_start = today - timedelta(days=13)
    attendance_counts = { (attendance_start + timedelta(days=i)).isoformat(): 0 for i in range(14) }
    for record in Attendance.query.filter(
        db.func.date(Attendance.recorded_at) >= attendance_start.isoformat(),
        db.func.date(Attendance.recorded_at) <= today.isoformat()
    ).all():
        key = record.recorded_at.date().isoformat()
        attendance_counts[key] = attendance_counts.get(key, 0) + 1
    fee_paid_total = db.session.query(
        db.func.coalesce(db.func.sum(Fee.amount), 0)
    ).filter_by(status="Paid").scalar()
    open_complaints = Complaint.query.filter(Complaint.status != "Resolved").count()
    complaint_statuses = [
        (status, Complaint.query.filter_by(status=status).count())
        for status in COMPLAINT_STATUSES
    ]
    recent_attendance = Attendance.query.order_by(Attendance.recorded_at.desc()).limit(6).all()
    recent_complaints = Complaint.query.order_by(Complaint.submitted_at.desc()).limit(4).all()
    recent_visitors = Visitor.query.order_by(Visitor.checked_in_at.desc()).limit(4).all()
    paid_fees = Fee.query.filter_by(status="Paid").order_by(Fee.paid_at.desc()).limit(5).all()

    if occupied_beds > total_beds:
        smart_insight = "Assignments exceed listed bed capacity. Review room allocations."
    elif total_beds == 0:
        smart_insight = "Add rooms and capacities to begin tracking occupancy."
    elif occupancy_rate >= 90:
        smart_insight = "Occupancy is high. Review available beds before registering residents."
    else:
        smart_insight = f"{total_beds - occupied_beds} bed(s) are available across the hostel."

    return render_template(
        "dashboard.html",
        total_students=total_students,
        total_rooms=total_rooms,
        total_beds=total_beds,
        occupied_beds=occupied_beds,
        occupancy_rate=occupancy_rate,
        today_attendance=Attendance.query.filter(
            db.func.date(Attendance.recorded_at) == datetime.now().date().isoformat()
        ).count(),
        pending_fee_total=pending_fee_total,
        pending_fees=Fee.query.filter_by(status="Pending").order_by(Fee.due_date).limit(5).all(),
        fee_paid_total=fee_paid_total,
        open_complaints=open_complaints,
        complaint_statuses=complaint_statuses,
        attendance_chart_labels=[date.fromisoformat(day).strftime("%b %d") for day in attendance_counts],
        attendance_chart_values=list(attendance_counts.values()),
        recent_attendance=recent_attendance,
        recent_complaints=recent_complaints,
        recent_visitors=recent_visitors,
        paid_fees=paid_fees,
        visitors_on_site=visitors_on_site,
        smart_insight=smart_insight
    )


@app.route("/analytics")
@roles_required("admin", "warden")
def analytics():
    today = date.today()
    attendance_start = today - timedelta(days=6)
    trend_start = today - timedelta(days=29)

    attendance_by_day = { (attendance_start + timedelta(days=offset)).isoformat(): 0
                          for offset in range(7) }
    recent_attendance = Attendance.query.filter(
        db.func.date(Attendance.recorded_at) >= attendance_start.isoformat(),
        db.func.date(Attendance.recorded_at) <= today.isoformat()
    ).all()
    for record in recent_attendance:
        day = record.recorded_at.date().isoformat()
        attendance_by_day[day] = attendance_by_day.get(day, 0) + 1
    attendance_days = list(attendance_by_day.items())
    max_attendance = max(attendance_by_day.values(), default=0)

    recent_complaints = Complaint.query.filter(
        Complaint.submitted_at >= datetime.combine(trend_start, datetime.min.time())
    ).all()
    category_counts = {}
    for complaint in recent_complaints:
        category_counts[complaint.category] = (
            category_counts.get(complaint.category, 0) + 1
        )

    room_rows = []
    for room in Room.query.order_by(Room.room_number).all():
        occupied = Student.query.filter_by(room=room.room_number).count()
        room_rows.append({
            "room": room,
            "occupied": occupied,
            "occupancy_rate": round(occupied / room.capacity * 100)
        })

    occupancy_snapshots = OccupancySnapshot.query.order_by(
        OccupancySnapshot.captured_on.desc()
    ).limit(90).all()
    occupancy_snapshots.reverse()

    return render_template(
        "analytics.html",
        attendance_days=attendance_days,
        max_attendance=max_attendance,
        complaint_count=len(recent_complaints),
        category_counts=sorted(
            category_counts.items(),
            key=lambda item: (-item[1], item[0])
        ),
        repeat_categories=[
            (category, count)
            for category, count in category_counts.items()
            if count > 1
        ],
        room_rows=room_rows,
        occupancy_forecast=forecast_occupancy(occupancy_snapshots),
        occupancy_snapshot_count=len(occupancy_snapshots),
        recent_visitor_count=Visitor.query.filter(
            Visitor.checked_in_at >= datetime.combine(trend_start, datetime.min.time())
        ).count(),
        trend_start=trend_start,
        today=today
    )


@app.route("/students", methods=["GET", "POST"])
@roles_required("admin", "warden")
def students():
    message = ""

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        student_id = request.form.get("student_id", "").strip()
        email = request.form.get("email", "").strip()
        phone = request.form.get("phone", "").strip()
        room_number = request.form.get("room", "").strip()
        room = Room.query.filter_by(room_number=room_number).first()
        occupied = Student.query.filter_by(room=room_number).count()

        if not all((name, student_id, email, phone, room_number)):
            message = "Please complete all student fields."
        elif Student.query.filter_by(student_id=student_id).first():
            message = "This Student ID already exists."
        elif not room:
            message = "Please select a valid room."
        elif occupied >= room.capacity:
            message = "That room is full. Please select another room."
        else:
            student = Student(
                name=name,
                student_id=student_id,
                email=email,
                phone=phone,
                room=room_number
            )
            db.session.add(student)
            db.session.commit()
            return redirect(url_for("students"))

    available_rooms = [
        room for room in Room.query.order_by(Room.room_number).all()
        if Student.query.filter_by(room=room.room_number).count() < room.capacity
    ]

    return render_template(
        "students.html",
        students=Student.query.all(),
        available_rooms=available_rooms,
        message=message,
        error=bool(message)
    )


@app.route("/rooms", methods=["GET", "POST"])
@roles_required("admin", "warden")
def rooms():
    message = ""

    if request.method == "POST":
        room_number = request.form.get("room_number", "").strip()
        capacity_text = request.form.get("capacity", "").strip()
        try:
            capacity = int(capacity_text)
        except ValueError:
            capacity = 0

        if not room_number:
            message = "Please enter a room number."
        elif Room.query.filter_by(room_number=room_number).first():
            message = "This room already exists."
        elif capacity < 1:
            message = "Capacity must be at least 1."
        else:
            db.session.add(Room(
                room_number=room_number,
                capacity=capacity
            ))
            db.session.commit()
            return redirect(url_for("rooms"))

    room_list = Room.query.all()
    occupancy = {
        room.room_number: Student.query.filter_by(room=room.room_number).count()
        for room in room_list
    }

    return render_template(
        "rooms.html",
        rooms=room_list,
        occupancy=occupancy,
        message=message,
        error=bool(message)
    )


@app.route("/room-recommendations", methods=["GET", "POST"])
@roles_required("admin", "warden")
def room_recommendations():
    selected_student = None
    recommendations = []
    message = ""

    if request.method == "POST":
        student_id = request.form.get("student_id", "").strip()
        selected_student = Student.query.filter_by(student_id=student_id).first()
        if not selected_student:
            message = "Please select a valid student."
        else:
            recommendations = recommend_rooms(selected_student)
            if not recommendations:
                message = "No other rooms currently have an available bed."

    return render_template(
        "room_recommendations.html",
        students=Student.query.order_by(Student.name).all(),
        selected_student=selected_student,
        recommendations=recommendations,
        message=message
    )


@app.route("/students/<student_id>/assign-room", methods=["POST"])
@roles_required("admin", "warden")
def assign_student_room(student_id):
    student = Student.query.filter_by(student_id=student_id).first_or_404()
    room_number = request.form.get("room_number", "").strip()
    room = Room.query.filter_by(room_number=room_number).first()
    if not room:
        abort(400, description="Choose a valid room.")

    if room.room_number != student.room:
        occupied = Student.query.filter(
            Student.room == room.room_number,
            Student.student_id != student.student_id
        ).count()
        if occupied >= room.capacity:
            abort(409, description="That room has no available beds.")
        student.room = room.room_number
        db.session.commit()

    return redirect(url_for("room_recommendations"))


@app.route("/attendance", methods=["GET", "POST"])
@roles_required("admin", "warden")
def attendance():
    message = ""

    if request.method == "POST":
        student_id = request.form.get("student_id", "").strip()
        action = request.form.get("action", "")

        student = Student.query.filter_by(
            student_id=student_id
        ).first()

        if student and action in ["Check In", "Check Out"]:
            record = Attendance(
                student_id=student.student_id,
                student_name=student.name,
                action=action
            )
            db.session.add(record)
            db.session.commit()
            return redirect(url_for("attendance"))
        else:
            message = "Please select a valid student."

    records = Attendance.query.order_by(
        Attendance.recorded_at.desc()
    ).all()

    return render_template(
        "attendance.html",
        students=Student.query.all(),
        records=records,
        message=message,
        error=bool(message)
    )


@app.route("/visitors", methods=["GET", "POST"])
@roles_required("admin", "warden", "security")
def visitors():
    message = ""

    if request.method == "POST":
        visitor_name = request.form.get("visitor_name", "").strip()
        visitor_phone = request.form.get("visitor_phone", "").strip()
        student_id = request.form.get("student_id", "").strip()
        purpose = request.form.get("purpose", "").strip()
        student = Student.query.filter_by(student_id=student_id).first()

        if not visitor_name or not visitor_phone or not purpose:
            message = "Complete all visitor fields."
        elif len(visitor_name) > 100 or len(visitor_phone) > 20 or len(purpose) > 200:
            message = "One or more visitor fields exceed the allowed length."
        elif not student:
            message = "Please select a valid resident."
        else:
            visitor = Visitor(
                visitor_name=visitor_name,
                visitor_phone=visitor_phone,
                student_id=student.student_id,
                purpose=purpose,
                checked_in_by=g.user.username
            )
            db.session.add(visitor)
            db.session.flush()
            db.session.add(VisitorPass(
                visitor_id=visitor.id,
                token=secrets.token_urlsafe(32)
            ))
            db.session.commit()
            return redirect(url_for("visitors"))

    visitor_records = Visitor.query.order_by(
        Visitor.checked_in_at.desc(),
        Visitor.id.desc()
    ).all()
    student_names = {
        student.student_id: student.name
        for student in Student.query.all()
    }
    return render_template(
        "visitors.html",
        students=Student.query.order_by(Student.name).all(),
        visitors=visitor_records,
        student_names=student_names,
        message=message,
        error=bool(message)
    )


@app.route("/visitors/<int:visitor_id>/checkout", methods=["POST"])
@roles_required("admin", "warden", "security")
def checkout_visitor(visitor_id):
    visitor = db.get_or_404(Visitor, visitor_id)
    if visitor.checked_out_at is not None:
        abort(409, description="This visitor has already been checked out.")

    visitor.checked_out_at = datetime.now()
    db.session.commit()
    return redirect(url_for("visitors"))


@app.route("/visitors/<int:visitor_id>/qr")
@roles_required("admin", "warden", "security")
def visitor_pass_qr(visitor_id):
    visitor = db.get_or_404(Visitor, visitor_id)
    visitor_pass = VisitorPass.query.filter_by(visitor_id=visitor.id).first()
    if visitor_pass is None:
        visitor_pass = VisitorPass(
            visitor_id=visitor.id,
            token=secrets.token_urlsafe(32)
        )
        db.session.add(visitor_pass)
        db.session.commit()

    pass_url = (
        app.config["APP_BASE_URL"].rstrip("/")
        + url_for("visitor_pass_detail", token=visitor_pass.token)
    )
    qr = qrcode.QRCode(
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=6,
        border=4
    )
    qr.add_data(pass_url)
    qr.make(fit=True)
    image = qr.make_image(image_factory=SvgPathImage)
    output = io.BytesIO()
    image.save(output)
    return Response(output.getvalue(), mimetype="image/svg+xml")


@app.route("/visitor-pass/<token>")
@roles_required("admin", "warden", "security")
def visitor_pass_detail(token):
    visitor_pass = VisitorPass.query.filter_by(token=token).first_or_404()
    visitor = db.get_or_404(Visitor, visitor_pass.visitor_id)
    student = Student.query.filter_by(student_id=visitor.student_id).first()
    return render_template(
        "visitor_pass.html",
        visitor=visitor,
        student=student
    )


@app.route("/fees", methods=["GET", "POST"])
@roles_required("admin", "warden")
def fees():
    message = ""

    if request.method == "POST":
        student_id = request.form.get("student_id", "").strip()
        description = request.form.get("description", "").strip()
        amount_text = request.form.get("amount", "").strip()
        due_date_text = request.form.get("due_date", "").strip()
        student = Student.query.filter_by(student_id=student_id).first()

        try:
            amount = Decimal(amount_text)
        except InvalidOperation:
            amount = None

        try:
            due_date = date.fromisoformat(due_date_text)
        except ValueError:
            due_date = None

        if not student:
            message = "Please select a valid student."
        elif not description or len(description) > 100:
            message = "Enter a fee description of 1 to 100 characters."
        elif (
            amount is None
            or not amount.is_finite()
            or amount <= 0
            or amount > Decimal("99999999.99")
            or amount.as_tuple().exponent < -2
        ):
            message = "Enter a positive amount with no more than two decimal places."
        elif due_date is None:
            message = "Enter a valid due date."
        else:
            db.session.add(Fee(
                student_id=student.student_id,
                description=description,
                amount=amount,
                due_date=due_date
            ))
            db.session.commit()
            return redirect(url_for("fees"))

    fee_records = Fee.query.order_by(Fee.due_date, Fee.id).all()
    student_names = {
        student.student_id: student.name
        for student in Student.query.all()
    }
    return render_template(
        "fees.html",
        students=Student.query.order_by(Student.name).all(),
        fees=fee_records,
        student_names=student_names,
        message=message,
        error=bool(message)
    )


@app.route("/fees/<int:fee_id>/mark-paid", methods=["POST"])
@roles_required("admin", "warden")
def mark_fee_paid(fee_id):
    fee = db.get_or_404(Fee, fee_id)
    if fee.status == "Paid":
        abort(409, description="This fee is already marked as paid.")

    fee.status = "Paid"
    fee.paid_at = datetime.now()
    db.session.commit()
    return redirect(url_for("fees"))


@app.route("/complaints", methods=["GET", "POST"])
@roles_required("admin", "warden")
def complaints():
    message = ""

    if request.method == "POST":
        student_id = request.form.get("student_id", "").strip()
        category = request.form.get("category", "").strip()
        description = request.form.get("description", "").strip()
        student = Student.query.filter_by(student_id=student_id).first()

        if not student:
            message = "Please select a valid student."
        elif category not in COMPLAINT_CATEGORIES:
            message = "Please select a valid complaint category."
        elif not description:
            message = "Please describe the issue."
        elif len(description) > 1000:
            message = "Description must be 1000 characters or fewer."
        else:
            record_complaint(student, category, description)
            return redirect(url_for("complaints"))

    complaint_list = Complaint.query.order_by(
        Complaint.submitted_at.desc(),
        Complaint.id.desc()
    ).all()
    triage_by_id = {
        triage.complaint_id: triage
        for triage in ComplaintTriage.query.all()
    }

    return render_template(
        "complaints.html",
        students=Student.query.order_by(Student.name).all(),
        complaints=complaint_list,
        triage_by_id=triage_by_id,
        categories=COMPLAINT_CATEGORIES,
        statuses=COMPLAINT_STATUSES,
        message=message,
        error=bool(message)
    )


@app.route("/complaints/<int:complaint_id>/status", methods=["POST"])
@roles_required("admin", "warden")
def update_complaint_status(complaint_id):
    complaint = db.get_or_404(Complaint, complaint_id)
    status = request.form.get("status", "").strip()

    if status not in COMPLAINT_STATUSES:
        abort(400, description="Please choose a valid complaint status.")

    complaint.status = status
    db.session.commit()
    return redirect(url_for("complaints"))


@app.route("/parents", methods=["GET", "POST"])
@roles_required("admin", "warden")
def parents():
    message = request.args.get("notice", "")
    error = False

    if request.method == "POST":
        student_id = request.form.get("student_id", "").strip()
        parent_name = request.form.get("parent_name", "").strip()
        email = request.form.get("email", "").strip()
        consent_given = request.form.get("consent") == "yes"
        student = Student.query.filter_by(student_id=student_id).first()

        if not student:
            message = "Please select a valid student."
            error = True
        elif not parent_name or len(parent_name) > 100:
            message = "Enter a parent or guardian name of 1 to 100 characters."
            error = True
        elif (
            len(email) > 254
            or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email)
        ):
            message = "Enter a valid parent or guardian email address."
            error = True
        else:
            contact = ParentContact.query.filter_by(
                student_id=student.student_id
            ).first()
            email_changed = contact is not None and contact.email.casefold() != email.casefold()

            if contact is None:
                contact = ParentContact(student_id=student.student_id)
                db.session.add(contact)
            elif email_changed:
                contact.email_verified = False
                contact.verified_at = None
                contact.verification_token_hash = None
                contact.verification_expires_at = None

            contact.parent_name = parent_name
            contact.email = email
            contact.consent_given = consent_given
            if consent_given:
                if contact.consent_recorded_at is None or email_changed:
                    contact.consent_recorded_at = datetime.now()
                    contact.consent_recorded_by = g.user.username
            else:
                contact.consent_recorded_at = None
                contact.consent_recorded_by = None
                contact.verification_token_hash = None
                contact.verification_expires_at = None

            db.session.commit()
            if consent_given and not contact.email_verified:
                try:
                    issue_parent_verification(contact)
                except (MailConfigurationError, smtplib.SMTPException, OSError) as mail_error:
                    app.logger.warning(
                        "Could not send parent verification for student %s: %s",
                        student.student_id,
                        mail_error
                    )
                    message = (
                        "Contact saved, but verification email could not be sent. "
                        "Check mail settings and retry."
                    )
                    error = True
                else:
                    message = "Contact saved. A verification link was sent to the guardian."
            elif not consent_given:
                message = "Contact saved. Weekly reports are disabled until consent is recorded."
            else:
                message = "Contact saved. The guardian email is verified and reports are enabled."

    contacts = ParentContact.query.order_by(ParentContact.student_id).all()
    student_names = {
        student.student_id: student.name
        for student in Student.query.all()
    }
    email_logs = WeeklyEmailLog.query.order_by(
        WeeklyEmailLog.id.desc()
    ).limit(100).all()
    return render_template(
        "parents.html",
        students=Student.query.order_by(Student.name).all(),
        contacts=contacts,
        student_names=student_names,
        email_logs=email_logs,
        message=message,
        error=error
    )


@app.route("/parents/<int:contact_id>/send-verification", methods=["POST"])
@roles_required("admin", "warden")
def resend_parent_verification(contact_id):
    contact = db.get_or_404(ParentContact, contact_id)
    if not contact.consent_given or contact.email_verified:
        abort(409, description="Verification requires consent and an unverified email.")

    try:
        issue_parent_verification(contact)
    except (MailConfigurationError, smtplib.SMTPException, OSError) as mail_error:
        app.logger.warning(
            "Could not resend parent verification for student %s: %s",
            contact.student_id,
            mail_error
        )
        return redirect(url_for("parents", notice="Verification email could not be sent. Check mail settings."))

    return redirect(url_for("parents", notice="Verification email sent."))


@app.route("/parent/verify/<token>")
def verify_parent_email(token):
    try:
        payload = parent_verification_serializer().loads(token, max_age=24 * 60 * 60)
    except BadSignature:
        return render_template(
            "email_verification.html",
            verified=False,
            message="This verification link is invalid or expired."
        ), 400

    contact = db.session.get(ParentContact, payload.get("contact_id"))
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    if (
        contact is None
        or not contact.consent_given
        or contact.email.casefold() != str(payload.get("email", "")).casefold()
        or contact.verification_token_hash is None
        or not hmac.compare_digest(contact.verification_token_hash, token_hash)
        or contact.verification_expires_at is None
        or contact.verification_expires_at < datetime.now()
    ):
        return render_template(
            "email_verification.html",
            verified=False,
            message="This verification link is invalid, expired, or no longer active."
        ), 400

    contact.email_verified = True
    contact.verified_at = datetime.now()
    contact.verification_token_hash = None
    contact.verification_expires_at = None
    db.session.commit()
    return render_template(
        "email_verification.html",
        verified=True,
        message="Email verified. Weekly hostel reports can now be sent."
    )


@app.route("/parent-reports/<int:log_id>/retry", methods=["POST"])
@roles_required("admin", "warden")
def retry_parent_report(log_id):
    log = db.get_or_404(WeeklyEmailLog, log_id)
    contact = db.get_or_404(ParentContact, log.parent_contact_id)
    if log.status == "Sent":
        abort(409, description="This weekly report was already sent.")
    if not contact.consent_given or not contact.email_verified:
        abort(409, description="A verified guardian consent is required to send reports.")
    if WeeklyEmailLog.query.filter_by(
        parent_contact_id=contact.id,
        period_start=log.period_start,
        period_end=log.period_end,
        status="Sent"
    ).first():
        abort(409, description="A report for this period was already sent.")

    log.status = "Sending"
    log.error_message = None
    db.session.commit()
    if deliver_weekly_report(contact, log.period_start, log.period_end, log):
        notice = "Weekly report sent."
    else:
        notice = "Retry failed. Review the report log and mail settings."
    return redirect(url_for("parents", notice=notice))


@app.route("/assistant", methods=["GET", "POST"])
@roles_required("admin", "warden", "student", "security")
def assistant():
    question = ""
    answer = ""
    language = request.args.get("language", "en")
    message = ""

    if request.method == "POST":
        question = request.form.get("question", "").strip()
        language = request.form.get("language", "en")
        if language not in ("en", "ja"):
            message = "Choose English or Japanese."
        elif not question or len(question) > 500:
            message = "Enter a question of 1 to 500 characters."
        else:
            answer = answer_question(question, language)

    return render_template(
        "assistant.html",
        question=question,
        answer=answer,
        language=language if language in ("en", "ja") else "en",
        message=message
    )


@app.route("/student", methods=["GET", "POST"])
@roles_required("student")
def student_portal():
    student = Student.query.filter_by(student_id=g.user.student_id).first()
    if not student:
        abort(404)

    message = ""
    if request.method == "POST":
        category = request.form.get("category", "").strip()
        description = request.form.get("description", "").strip()

        if category not in COMPLAINT_CATEGORIES:
            message = "Please select a valid complaint category."
        elif not description:
            message = "Please describe the issue."
        elif len(description) > 1000:
            message = "Description must be 1000 characters or fewer."
        else:
            record_complaint(student, category, description)
            return redirect(url_for("student_portal"))

    attendance_records = Attendance.query.filter_by(
        student_id=student.student_id
    ).order_by(Attendance.recorded_at.desc()).limit(10).all()
    complaint_records = Complaint.query.filter_by(
        student_id=student.student_id
    ).order_by(Complaint.submitted_at.desc()).all()
    fee_records = Fee.query.filter_by(
        student_id=student.student_id
    ).order_by(Fee.due_date, Fee.id).all()

    return render_template(
        "student_portal.html",
        student=student,
        attendance_records=attendance_records,
        complaints=complaint_records,
        fees=fee_records,
        categories=COMPLAINT_CATEGORIES,
        message=message
    )


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
