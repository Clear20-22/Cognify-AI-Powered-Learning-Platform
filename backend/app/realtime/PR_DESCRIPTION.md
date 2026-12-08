## Summary

Live rooms previously lost scores on backend restart, and classroom assignment
and grading actions did not publish class updates. Persist rooms and private
notification history in the connected `cognify_db`, and complete source delivery
and persistent dismissal for Masum's FR-RT-06/07 work.

## What changed

- Backend: Mongo/memory repository adapters, room recovery, save-before-success
  with rollback, batched bounded notification storage, durable replay/dismissal,
  and retryable errors when configured storage is unavailable.
- Sources: live quiz start/results plus successful assignment creation/grading
  publish server-authorized updates. An owned response adapter consumes public
  datastore contracts and is registered additively in `main.py`.
- Frontend: account-safe room creation, persistent clear with concurrent-update
  protection, authoritative cross-tab replay, connection/error feedback.
- Documentation: Masum's requirement checklist, contracts and validation results.

## How it was tested

- Full backend/realtime suite: **249 passed** using isolated database/AI fixtures.
- Actual mounted app verifies JWT auth, roles/ownership, question and leaderboard
  delivery under one second locally, duplicate rejection and reconnect recovery.
- Actual classroom/assignment/grading sources, Unicode payloads and private
  delivery; restart recovery, save rollback, dismissal and slow-publisher checks.
- Standalone JWT/WebSocket smoke and expanded frontend hook regressions passed.
- Targeted ESLint passed; production Vite build passed (397 modules).
- Live storage setup ping and index creation succeeded in the existing database;
  no test documents were inserted there.

Details and reproducible commands: `backend/app/realtime/VALIDATION.md` and
`backend/app/realtime/README.md`.

## Notes for teammates

- No new secrets or environment variables. Reuses the connected app Mongo client,
  `VITE_API_URL` and RBAC. First use creates `live_quiz_rooms` and
  `live_notifications` with expiry indexes.
- New routes: `GET /api/live/notifications` and
  `POST /api/live/notifications/dismiss` with `{notification_ids:[...]}`.
- Future quiz publishers can use the existing trusted notification service API;
  current assignment and grading sources are wired without editing their owners.
- One backend worker: scores survive reconnect and restart within room retention.
- Deployment owner must proxy `/ws/` with Upgrade support for same-origin Nginx.
- CI owner should add `backend/app/realtime/tests` to the existing pytest command.
- Please obtain at least one teammate approval before merging.

## Not in this PR

Multiworker coordination/pub-sub, transactional notification retries, reverse
proxy and CI changes, and other owners' module implementations. Legacy unlinked
assignment notifications use the existing list-users limit of 100,000 accounts.
Vite's non-blocking bundle-size warning and existing deprecation warnings remain.
