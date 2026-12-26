# AI Smart Hostel Management System

## Run locally on Windows

From this directory, open PowerShell and run:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:SECRET_KEY = (python -c "import secrets; print(secrets.token_hex(32))")
flask --app app create-user --role admin
python app.py
```

Keep the same `SECRET_KEY` for later runs so active sessions remain valid. The admin account command prompts for a username and a password; passwords must be at least 12 characters. There is no public account-registration page.

Open `http://127.0.0.1:5000`. Create a warden with `flask --app app create-user --role warden`, or a security account with `flask --app app create-user --role security`. To create a student account, first register the student in the admin interface, then run `flask --app app create-user --role student --student-id STU-1042` using that student's ID.

To reset an account password, run `flask --app app set-user-password --username digu` from this project directory and enter a new password twice when prompted. Passwords must be at least 12 characters. Run account commands with the same database settings as the web app.

The app uses SQLite at `instance/hostel.db` by default. To use MySQL, create the database first and set a SQLAlchemy URL before creating accounts or starting the app:

```powershell
$env:DATABASE_URL = "mysql+pymysql://hostel_user:password@localhost/ai_smart_hostel?charset=utf8mb4"
```

`PyMySQL` is included in the requirements. Tables are created on startup, but existing SQLite data is not automatically migrated or copied to MySQL. Keep database and secret values out of source control.

For an exhibition demo, point the app to a separate database before running any app command, then seed only fictional records:

```powershell
$env:DATABASE_URL = "sqlite:///demo-hostel.db"
$env:SECRET_KEY = (python -c "import secrets; print(secrets.token_hex(32))")
flask --app app seed-demo-data
flask --app app create-user --role admin
python app.py
```

When prompted for the admin username, use a `demo_` prefix (for example, `demo_admin`) so the seed command can safely be run again. The command refuses to mix demo records with non-demo hostel records or accounts. It creates no users and sends no email.

## Weekly parent reports

Configure SMTP settings in environment variables; never put the password in the app:

```powershell
$env:MAIL_SERVER = "smtp.example.com"
$env:MAIL_PORT = "587"
$env:MAIL_USERNAME = "hostel@example.com"
$env:MAIL_PASSWORD = "<SMTP app password>"
$env:MAIL_FROM = "hostel@example.com"
$env:MAIL_USE_TLS = "1"
$env:APP_BASE_URL = "https://your-hostel.example"
```

In the admin interface, open **Parent Reports**, record the guardian contact, and confirm consent was obtained. The guardian must open the verification link before weekly emails are eligible. Schedule `flask --app app send-weekly-parent-reports` in Windows Task Scheduler for the desired weekly day and time. Each run reports the previous seven days, skips already-sent periods, and records sent/failed attempts for review or retry. Set `APP_BASE_URL` to a reachable HTTPS address so guardians can verify their email. It is also used to build visitor QR pass links.

## Occupancy trend snapshots

Schedule `flask --app app capture-daily-occupancy` once per day in Windows Task Scheduler. The analytics page only shows its experimental 7-day straight-line estimate after it has at least seven daily snapshots. It is a rough trend, not a guarantee or an automated room-allocation decision.

## Current functionality

- Responsive role-aware dashboard and navigation, with in-page record search
- Admin/warden sign-in, student sign-in and role-restricted pages
- Security sign-in restricted to visitor records
- Student and room management with bed-capacity checks
- Attendance records
- Complaint submission and status tracking
- Visitor entry/exit log
- Authenticated QR visitor passes
- Manual fee ledger with due dates and recorded payment status
- Student portal for the student's own profile, attendance, complaints and fee records
- Experimental local complaint category/priority suggestions using a small Naive Bayes sample model
- English/Japanese approved-FAQ assistant
- Occupancy-balanced room suggestions requiring staff confirmation
- Descriptive attendance, complaint and room-occupancy analytics, plus an experimental snapshot-based occupancy trend
- Guardian consent and email verification, weekly report command, delivery logs and retry
- Fictional, idempotent demo data seeding for exhibition setup
- CSRF protection for form submissions

Run the automated tests with:

```powershell
python -m unittest discover -s tests -v
```

The complaint model is a demonstration trained on a small set of sample phrases. Its labels and model scores are suggestions only; staff must review complaints, and emergencies must go directly to hostel security. Room suggestions use occupancy only, not preferences or accessibility needs. Occupancy trend estimates need a history of daily snapshots and should not be treated as reliable predictions. The FAQ assistant is a small local retrieval prototype, not a generative LLM; the surrounding application UI is not fully translated into Japanese. The fee ledger records payments manually and does not process transactions. Email reports require working SMTP settings, recorded guardian consent, a verified address, and a configured weekly Windows Task Scheduler job.

See [PROJECT_REPORT.md](./PROJECT_REPORT.md) for the architecture, modules, testing, and limitations, and [PRESENTATION_OUTLINE.md](./PRESENTATION_OUTLINE.md) for the exhibition demo plan and viva questions.
