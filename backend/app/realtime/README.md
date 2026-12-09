# Masum — live quizzes and notifications (FR-RT-01..07)

Cognify combines a FastAPI service layer and repository-backed authentication
with React 19, Vite and Tailwind. This contribution adds an isolated real-time
subsystem and connects it to the current shared role contract. Existing tutoring,
practice exams, documents, account management and notes keep their own modules.

## Use the feature

Start the backend and frontend using the root README. Sign in with a registered
teacher or student account; anonymous demo sessions cannot use live rooms.
The Classrooms and Teacher Dashboard pages include live quiz links and a private
**Class updates** panel. The notification stream stays connected while navigating.

1. A teacher opens `/live/host`, writes 1–50 questions with 2–6 distinct options
   and one correct answer, and creates a room.
2. Students open `/live` and enter the six-character code.
3. The owning teacher starts and advances questions. The server accepts one
   answer per student/question before its deadline and broadcasts the standings.
4. Correct answers earn 1000 points. Reconnecting with the same account/code
   restores the participant's submitted answer and score.
5. Ending a room blocks new participants. Existing participants can reconnect
   to view the final standings while the room is retained.

The registered routes are part of this PR; no integration patch is needed.
Only Masum's files, additive route registration in shared files, and his TODO
entries are changed. A teammate must review before merging to `main`.

## Requirement coverage

| Requirement | Implementation |
| --- | --- |
| FR-RT-01 | Teacher creates a session with a unique random six-character code. |
| FR-RT-02 | Authenticated students join by code; invalid/unknown/expired/closed rooms produce clear errors. |
| FR-RT-03 | Only the owning teacher advances; question state is pushed immediately. |
| FR-RT-04 | Validated server-side answers, one per student/question, with deadline enforcement. |
| FR-RT-05 | Server-scored ranked leaderboard broadcasts after accepted answers. |
| FR-RT-06 | Reconnect and backend restart restore unexpired rooms, membership, submitted answers, deadlines and score from MongoDB. |
| FR-RT-07 | Live quiz start/results, assignment creation and assignment grading publish authorized private updates, with durable replay and dismissal. |

Subsecond question and score delivery is checked locally. Internet delivery
latency depends on the deployed server and network.

## HTTP and WebSocket contracts

HTTP uses `Authorization: Bearer <access_token>` and Akram's shared
`require_role(...)` dependency. Socket identity is reloaded from the datastore
and normalized through the same active-user contract. Inactive accounts and
unauthorized roles are denied; only the original teacher controls their room.

```text
POST /api/live/sessions                 teacher; creates and returns room state
GET  /api/live/sessions/{code}          owner or already joined student
POST /api/live/sessions/{code}/advance  owning teacher
POST /api/live/sessions/{code}/end      owning teacher
GET  /api/live/notifications            current account's latest updates
POST /api/live/notifications/dismiss    current account; {"notification_ids":[...]}
WS   /ws/live/{code}                   owner or student joining by code
WS   /ws/notifications                 private account updates
```

Creation body (the correct answer is a zero-based option index):

```json
{"title":"Math revision","questions":[{"question":"2 + 2?","options":["3","4"],"correct_answer":1,"time_limit_seconds":30}]}
```

Answer keys are excluded from public state. Questions support 5–300 second
limits. The teacher controls progression; expiry blocks further answers.

Send authentication as the first socket frame within ten seconds, keeping the
credential out of URLs and request logs:

```json
{"type":"authenticate","token":"<access_token>"}
```

Commands are `{"type":"advance"}`, `{"type":"end"}` and
`{"type":"answer","question_id":"<server id>","answer":1}`.
Replies include `state`, `answer_accepted`, `error` and heartbeat messages.
Do not send client-calculated scores, user IDs or answer keys.

`VITE_API_URL` configures the backend URL as in the rest of the frontend.
WebSockets automatically select `ws:` or `wss:` from that URL.

## Notification contract for quiz and assignment owners

The notification stream is read-only to clients. Live quiz start and completion
publish updates to joined participants. An additive response adapter observes
successful assignment creation and grading through their existing REST contracts.
It reloads saved entities through the public datastore, targets active classroom
members, and sends marks only to the saved submission owner. Failed operations
publish nothing. Legacy unlinked assignments target active students using the
existing list-users contract, bounded to 100,000 accounts; recipients are sent in
batches of at most 500.

Future teacher-quiz publishers can use the same trusted service API after a
successful publish, deriving recipients from their authorization rules:

```python
from app.api.v1.live import get_live_service

# Derive recipients from the module's course/ownership authorization rules.
await get_live_service(request).notifications.publish(
    recipient_ids=authorized_student_ids,
    event="assignment_created",  # or "quiz_published" / "marks_released"
    title="New assignment",
    message="A new assignment is available in your course.",
)
```

For `marks_released`, target the individual student's authorized account, never
the entire class. Do not include tokens, passwords or private marks in a class
broadcast. The broker retains and replays the latest 50 messages per account for
30 days after the account's last update. Clearing notifications persists only the
displayed IDs; a concurrently delivered update stays visible. Other tabs receive
the updated history. Notification delivery errors do not undo an already-saved
assignment or quiz command; there is no transactional outbox for retrying failed
source notifications.

## Deployment limits

Rooms and updates reuse the application's connected **`cognify_db`** database and
Mongo client. The module creates `live_quiz_rooms` and `live_notifications` with
expiry indexes on first use. Questions, participants, answers and scores persist
before success is acknowledged; failed saves return 503 and roll back local
changes. A configured but disconnected database returns 503 instead of silently
creating temporary rooms. With no MongoDB URI configured, isolated demos/tests
can use the memory repository.

Without Redis, run **one backend worker**: durable state survives restart, while
socket fan-out and active room locks remain process local. To run multiple
workers or instances, configure `REDIS_URL` to a private Redis-compatible
service and use persistent MongoDB. Redis pub/sub fans out room changes and
private notifications; distributed room locks serialize joins, answers,
advances and completion across workers. If Redis is configured without MongoDB,
live quiz storage fails closed instead of falling back to process-local state.
The Compose setup starts a local Redis service. Production deployments must set
`REDIS_URL` in the provider's secret environment settings before scaling.

The local `.env.example` leaves `REDIS_URL` blank; Docker Compose supplies its
private `redis://redis:6379/0` service URL. For hosted workers, use the provider's
private Redis connection string, preferably with TLS (`rediss://`) when the
provider requires it. Do not expose Redis publicly or put its credentials in
frontend variables.

Rooms expire after six hours; finished rooms are retained for at most one hour.
Default limits: 100 rooms, 500 participants per room, four room sockets per user,
four notification sockets per user and 5000 cached notification accounts.
The fifth connection replaces the oldest; slow socket sends time out separately.

For a same-origin HTTPS reverse proxy, its owner must forward `/ws/` to FastAPI
with WebSocket Upgrade support. The existing `frontend/nginx.conf` is outside
Masum's ownership and currently has no WebSocket location. Example configuration:

```nginx
location /ws/ {
    proxy_pass http://backend:8000;
    proxy_http_version 1.1;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection "upgrade";
    proxy_set_header Host $host;
    proxy_read_timeout 75s;
}
```

Direct local frontend/backend use works with the configured backend URL.

## Verification

Install the normal requirements plus the test tools, then run from the root:

```powershell
python -m pip install -r requirements.txt pytest pytest-asyncio httpx email-validator
python -m pytest backend/tests backend/app/realtime/tests -q
python backend/app/realtime/tests/smoke_transport.py  # set PYTHONPATH=backend
node backend/app/realtime/tests/test_frontend_hook.mjs
cd frontend
npm ci
npx eslint src/components/LiveQuiz.jsx src/components/LiveQuizHost.jsx src/components/Leaderboard.jsx src/hooks/useLiveQuiz.js
npm run build
```

The realtime test fixture adds `backend` to the import path. For the standalone
smoke script in PowerShell, first run
`$env:PYTHONPATH = (Join-Path (Get-Location) 'backend')`.
The existing CI workflow only discovers `backend/tests`; its owner should add
`backend/app/realtime/tests` to the pytest command. Actual local results and
remaining operational limits are recorded in `VALIDATION.md`.
