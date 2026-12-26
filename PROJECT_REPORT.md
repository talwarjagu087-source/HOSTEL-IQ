# AI-Powered Smart Hostel Management System

## Abstract

The AI-Powered Smart Hostel Management System is a Flask web application for hostel administrators, wardens, students, and security staff. It provides resident and room records, attendance logging, complaints, visitor entry and exit, fee tracking, guardian email reports, and operational analytics. Local machine-learning and retrieval prototypes provide complaint triage suggestions and approved FAQ responses. Staff remain responsible for operational decisions.

## Problem statement

Hostel operations are often spread across paper records and separate communication channels. This makes it difficult to check room capacity, find complaint updates, record visitor movements, and share accurate weekly status with guardians. The project provides a single role-restricted application and records actions in a relational database.

## Objectives

- Centralize hostel resident, room, attendance, complaint, visitor, and fee records.
- Limit account access by role and keep student portal data student-specific.
- Record guardian consent and verify email addresses before sending weekly reports.
- Demonstrate local complaint triage, room recommendations, and occupancy trends.
- Provide fictional data and a bilingual English/Japanese FAQ assistant for a controlled exhibition demo.

## Users and permissions

| Role | Main access |
| --- | --- |
| Admin | Hostel dashboard and management modules |
| Warden | Residents, rooms, attendance, complaints, fees, guardians, visitors, and reports |
| Student | Own profile, own attendance, own fee records, and own complaints |
| Security | Visitor check-in/check-out and authenticated visitor passes |

Accounts are created through the Flask CLI, not a public sign-up form. Student accounts must be linked to an existing student ID.

## Architecture

```text
Browser
  -> Flask routes and role checks
      -> Jinja templates and static CSS
      -> local complaint classifier and FAQ retrieval
      -> SQLAlchemy models
          -> SQLite by default, optional MySQL via DATABASE_URL
      -> SMTP for verified, consent-based parent email
      -> CLI jobs for weekly email and daily occupancy snapshots
```

## Main modules

1. **Authentication:** password hashes, role-based route protection, CSRF-protected forms, and CLI account creation.
2. **Resident and room management:** registration, capacity validation, and room occupancy.
3. **Attendance:** recorded check-in/check-out events. These are records, not continuous location tracking.
4. **Complaints:** resident submissions, status changes, and local category/priority/department suggestions.
5. **Visitors:** security-role entry and exit records, plus authenticated QR passes.
6. **Fees:** INR fee records, due dates, and manual paid/pending status. No payment is collected online.
7. **Guardian reports:** staff-recorded consent, expiring email verification, weekly summaries, delivery logs, and retry.
8. **Recommendations and analytics:** occupancy-based room suggestions and recorded attendance, complaint, and occupancy summaries.
9. **Assistant:** local approved-FAQ retrieval with English and Japanese answers. Questions are not stored.
10. **Demo data:** fictional records using reserved `.test` email addresses; no accounts or emails are created by the seed command.

## AI and decision support

- **Complaint triage:** a small pure-Python Naive Bayes model trained on curated sample phrases suggests a category, priority, and department. It is a demo model with uncalibrated scores. Staff must review every result; it is not an emergency service.
- **Room suggestions:** sorts available rooms by current occupancy and free beds. It does not evaluate student preferences or accessibility needs, and a warden confirms any move.
- **Occupancy trend:** a seven-day straight-line estimate is shown only after at least seven daily snapshots have been recorded. It is experimental and should not be treated as a reliable forecast.
- **FAQ assistant:** matches questions to a small approved FAQ set. It is not a generative language model and cannot answer personal account questions.

## Data and privacy

The database contains resident, room, attendance, complaint, visitor, fee, user, guardian-contact, email-log, and occupancy-snapshot records. Guardian reports are sent only when staff have recorded consent and the guardian has verified the email address. Reports describe stored records and explicitly do not claim real-time tracking. Demo guardian addresses use `example.test`.

## Setup and operation

See [README.md](./README.md) for Windows setup, account creation, optional MySQL configuration, SMTP variables, and demo data.

Operational commands:

```powershell
flask --app app create-user --role admin
flask --app app seed-demo-data
flask --app app capture-daily-occupancy
flask --app app send-weekly-parent-reports
python -m unittest discover -s tests -v
```

Use a separate database for exhibition records. Schedule the snapshot and email commands with Windows Task Scheduler. Configure SMTP and a reachable HTTPS `APP_BASE_URL` before attempting real verification or reports.

## Testing

The automated `unittest` suite uses an isolated in-memory SQLite database. It covers role restrictions, CSRF rejection, resident/room capacity, complaint triage and status, visitor entry/exit and QR passes, fee validation and payment records, guardian consent/verification/report retries, the FAQ assistant, room suggestions, analytics, snapshots, and safe demo seeding.

Latest local run: **26 tests passed**. SMTP delivery to an external provider and connection to a live MySQL server were not tested.

## Limitations and future work

- The surrounding interface is primarily English; Japanese is available in the FAQ assistant but the full UI is not translated.
- The complaint model uses a small curated demo corpus and needs evaluated, representative data before operational use.
- Room recommendations do not use preference or accessibility data.
- The occupancy estimate is a simple trend, not a validated demand-planning model.
- Fee status is recorded manually; there is no payment gateway.
- Existing SQLite data is not automatically migrated to MySQL.
- Email reports require external SMTP configuration and scheduled execution.
- Production deployment still needs HTTPS, managed secrets, database backups, operational monitoring, and review of privacy/consent procedures.
