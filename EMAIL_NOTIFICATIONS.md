# Assignment email notifications (N5)

Set SMTP credentials as backend environment secrets; never put real credentials
in this file or commit them. The required settings are listed in
[`.env.example`](./.env.example). Authenticated SMTP uses STARTTLS by default.
Use `SMTP_USE_SSL=true` instead when the provider requires implicit TLS; do not
enable both modes.

When an assignment is graded, the backend sends the student a short email that
directs them to sign in to view marks and feedback. It does not include marks,
feedback, passwords, or access tokens in the email.

Deadline reminders are sent to active students when an assignment deadline is
within `ASSIGNMENT_REMINDER_HOURS` (default 24 hours). Run the job hourly from
the `backend` directory using a scheduler such as the hosting provider's cron
service:

```text
python -m app.services.send_assignment_reminders
```

The job uses the configured MongoDB database to claim each
assignment/student/deadline reminder once. Failed sends release the claim for a
later retry; completed claims expire after 90 days. The scheduled job requires
MongoDB and valid SMTP settings. It exits unsuccessfully if the database is
unavailable or any email send fails, allowing the scheduler to report the
failure.

No email provider credentials or hosted cron service are configured in this
checkout. Configure the provider's secret environment variables and schedule
the command in the deployment account before relying on delivery.
