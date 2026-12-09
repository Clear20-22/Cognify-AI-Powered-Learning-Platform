# Product analytics (N7)

The backend sends beta product events to PostHog only when
`ANALYTICS_ENABLED=true`, `POSTHOG_PROJECT_API_KEY`, and
`ANALYTICS_ID_HASH_KEY` (at least 32 characters) are configured. `POSTHOG_HOST` defaults to PostHog's US
host and can be set to the HTTPS host for the project's region or self-hosted
instance. Keep both keys in the deployment secret store. Analytics is disabled
by default; enable it only after the product privacy notice and consent
requirements are in place.

The backend captures these server-side events:

| Event | Source | Metric use |
| --- | --- | --- |
| `student_signed_up` | Successful student signup | Week-1 retention cohort |
| `student_active` | Successful student signin or authenticated profile refresh | Week-1 return activity |
| `practice_test_completed` | Successful, persisted exam submission | Tests per student/week and score by same-topic attempt |
| `teacher_dashboard_opened` | Successful teacher dashboard summary request | Teacher dashboard opens/week |

PostHog receives an HMAC pseudonym for each user, not the user ID, email, name,
IP address, answer text, assignment data, or exam content. Practice-test
analytics use a separate HMAC topic key plus numeric score and attempt number;
the original topic text is not sent. GeoIP and person-profile processing are
disabled. Keep `ANALYTICS_ID_HASH_KEY` stable to preserve cohort comparisons.

The week-1 retention cohort is students who first emit `student_signed_up`;
return activity is `student_active` within the following seven days. The
practice-test events support weekly completion counts and first-vs-second
attempt score comparisons by topic key. A teacher dashboard open represents a
successful dashboard summary API load, not a count of individual dashboard
widgets. Failed requests and incomplete practice attempts are not counted.

Capture is best-effort and happens after the application response; a PostHog
outage never changes the user-facing result. No PostHog account, project key,
hash key, or production consent configuration is provisioned in this checkout.
