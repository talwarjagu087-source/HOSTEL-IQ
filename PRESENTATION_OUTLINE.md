# Exhibition Presentation Outline

## 7-minute demo

| Time | Slide / demo | Talking points |
| --- | --- | --- |
| 0:00-0:45 | The hostel operations problem | Explain fragmented paper records and the goal of a single role-based system. |
| 0:45-1:30 | Architecture and roles | Show Flask, SQLAlchemy, SQLite/MySQL configuration, and admin/warden/student/security permissions. |
| 1:30-2:15 | Admin dashboard | Show residents, bed capacity, pending fee total, visitors on site, and recorded attendance. |
| 2:15-3:00 | Room allocation and student portal | Register a fictional student, show capacity checks and occupancy-based room suggestions, then sign in as that student. |
| 3:00-4:00 | Complaint triage | Submit a fictional maintenance or safety complaint. Explain the Naive Bayes category/priority/department suggestion and that staff must review it. |
| 4:00-4:45 | Visitor security | Check in a fictional visitor, display the QR pass, open it as an authenticated security user, and record exit. |
| 4:45-5:30 | Fees and reports | Show a manual fee record, then explain guardian consent, email verification, weekly report logs, and retry. Use a test SMTP account only if demonstrating delivery. |
| 5:30-6:20 | AI assistant and analytics | Ask the approved FAQ in English and Japanese. Show daily attendance, complaint categories, and occupancy snapshots/experimental trend. |
| 6:20-7:00 | Privacy, limits, and conclusion | Explain `.test` demo identities, no real-time tracking, no payment processing, the model's sample-data limits, and next steps. |

## Recommended demo preparation

1. Use a separate demo database, not the database containing real hostel records.
2. Set `SECRET_KEY` and create an admin account.
3. Run `flask --app app seed-demo-data`; the command is idempotent and uses fictional `DEMO-` records.
4. Create exhibition accounts with the CLI and `demo_` usernames (for example, `demo_admin`, `demo_student`, and `demo_security`).
5. If showing guardian email, configure a sandbox SMTP mailbox and a reachable HTTPS `APP_BASE_URL`; do not use real parent addresses.
6. Capture at least seven daily occupancy snapshots before showing the trend estimate.
7. Verify the app and tests before the exhibition. Do not display real student, guardian, or visitor data.

## Suggested viva questions

**Why use role-based access?**  
Different users need different records. Route checks restrict the admin, warden, student, and security workflows, and the student portal queries records by the signed-in student's ID.

**How are passwords stored?**  
The app stores Werkzeug password hashes rather than plaintext passwords. Accounts are created through an interactive CLI command.

**What does the complaint AI do?**  
It applies a locally trained Naive Bayes text classifier to suggest a category, priority, and department from a small sample corpus. It is advisory and not reliable enough to make safety decisions.

**How is a parent email protected?**  
Staff record consent, a time-limited token is sent to the address, and reports are sent only after verification. Delivery attempts are logged and can be retried.

**Does attendance track a student's live location?**  
No. It stores manually recorded check-in/check-out events and the reports say so explicitly.

**Why is the occupancy forecast experimental?**  
It uses a simple linear trend over daily snapshots. At least seven observations are required, and the estimate is not a validated demand forecast.

**What would be needed before real deployment?**  
HTTPS, a managed secret, backups, SMTP and MySQL configuration, a tested migration plan, privacy review, representative model evaluation, and operational monitoring.
