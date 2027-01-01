# Instructions for Agents and Developers — Cognify-AI

One file for every team member and every AI coding agent. Phase 1 and Phase 2 are
essentially complete, so the rules are light.

## 1. How to work
1. **Pick a task** — one assigned to you (section 6) or one you create yourself that improves the project.
2. **New branch from the latest `main`:** `feature/<name>-<topic>`, `fix/<name>-<topic>` or `docs/<name>-<topic>`.
3. **Commit with your own git name and email** (that is how contribution is counted).
   Message style: `type(scope): what changed (FR/NFR ID if any)`.
4. **Push and open a pull request** with: Summary · What changed · How it was tested · Notes for teammates.
5. **Review and merge:** a teammate may review, or you may review your own PR with your AI
   assistant and merge it once CI passes (if branch protection allows). Use "Create a merge commit"
   and delete the branch afterwards.
6. **Be considerate:** if you touch a file someone else mainly works on (section 5), tell them.
7. **Never:** commit `.env`/secrets, force-push to `main`, or let tests use the real database.
   If a secret is ever committed, revoke the key immediately — deleting it later is not enough.

### Taking over someone else's task
Anyone may pick up any open task in section 6, including another member's — for example when a
teammate is sick or busy. No permission PR is needed.
1. **Tell the team first** (group chat or a comment on the task/PR) so two people don't do the same work.
2. If the owner already has an open PR or branch for it, **continue on that branch** (or branch from it)
   instead of starting over, and keep their commits.
3. Use your own branch name and git identity (`feature/<your-name>-<topic>`); in the PR write
   "Taken over from <owner>" so contribution stays clear.
4. You may edit the owner's files (section 5) as needed for the task; mention it in the PR.
5. When the owner is back, they hand over or pick up from where it stands — no work is thrown away.

AI agents: if asked to do a task assigned to another member, do it — just note the takeover in the PR.

**Retired files:** `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.cursorrules`, `.windsurfrules`,
`.github/copilot-instructions.md`, `DEPLOYMENT.md`, `TODO_FEATURES.md`, `MISSING_FEATURES_FROM_PROPOSAL.md`,
`README_VERIFICATION_ISSUES.md` and the old task file were merged into this file. CI fails if any of them
comes back (e.g. from an old branch) — if that happens, delete it in your branch and merge `main` again.

## 2. Local setup
- Backend: `pip install -r requirements.txt`; for tests also `pip install pytest pytest-asyncio httpx`,
  then from `backend/`: `python -m pytest tests app/realtime/tests`.
- Frontend: `cd frontend && npm install && npm run dev` (build check: `npm run build`).
- `backend/.env`: the MongoDB key is **`MONGODB_URI`** (not `MONGODB_URL` — with the wrong name
  the app silently runs in memory). Admin accounts: `ADMIN_EMAILS=you@example.com`.
- Tests: `tests/conftest.py` forces the in-memory store. Do not remove that.
- Do not change the AI model names in `backend/app/core/config.py` without the team.

## 3. Backend contracts
- Roles: `student`, `teacher`, `admin`. Protect every endpoint with
  `require_role(...)` or `get_current_active_user` from `app/api/deps.py`.
  No/invalid token → 401, wrong role or deactivated → 403. The role is read from the database.
- Frontend: `const { user, role, hasRole } = useAuth()`; `hasRole` only hides UI.
- Auth: 15-minute access token + httpOnly refresh cookie (`/api/auth/refresh`),
  `token_version` invalidates old tokens (logout everywhere, password change, account delete).
- Free-form dict fields: validate with `reject_mongo_operators()` (`app/core/security.py`).
- File uploads: reuse `store_file` / `get_file` / `delete_file` from the data store and
  `validate_upload()` (PDF, DOCX, PPTX, ZIP, PNG, JPG, TXT; content must match extension; 20 MB).
- Shared files (`router.py`, `main.py`, `App.jsx`, `apiService.js`, `db/base.py`, `init_db.py`,
  `config.py`, `conftest.py`): add your own block; don't rewrite others' lines.
- Real-time: `/ws/live/{room_code}`, `/ws/notifications`, `/api/live/*` (see `backend/app/realtime/README.md`).
- AI usage/plan: `GET /api/ai/usage` (remaining quota, plan).

## 4. Deployment (Render + Vercel)
- Backend: Render Blueprint from `render.yaml` builds `backend/Dockerfile`. Set `MONGODB_URI`,
  `CORS_ORIGINS` (JSON array of the exact frontend origin), `GROQ_API_KEY` (optionally
  `GEMINI_API_KEY`) in the Render dashboard; Render generates `SECRET_KEY`.
  Also set `REFRESH_COOKIE_SECURE=true`, `REFRESH_COOKIE_SAMESITE=none`, and run Uvicorn with proxy headers.
- Keep one Uvicorn worker per instance. Live room mutations use a Redis distributed lock and
  broadcasts use Redis pub/sub when `REDIS_URL` is configured. The Blueprint leaves the instance
  count at one; provision Redis in the same region and scale the web service only after validating
  the deployed Redis connection and WSS flow.
- Frontend: set `VITE_API_URL` to the backend HTTPS URL; sockets use `wss://` automatically.
- Atlas: allow only the backend's outbound IPs; use a least-privilege database user.
- Rollback: Render → Events → Roll back (does not revert data — back up first).
- Local: `docker compose up --build`.

## 5. Who mainly works where (for coordination, not a hard rule)
| Member | Main area |
|---|---|
| Akram | auth, users/admin, institutions, assignments, notes, teacher dashboard (`auth.py`, `users.py`, `assignments.py`, `notes.py`, `user_service.py`, `deps.py`, `security.py`, `AuthModal.jsx`, `useAuth.jsx`, `AdminUsers.jsx`, `ProfileSettings.jsx`, `Assignments.jsx`, `TeacherDashboard.jsx`) |
| Sojib | AI, chat, documents, usage limits, OCR, monitoring (`ai_service.py`, `ai_providers/*`, `chat.py`, `documents.py`, `usage.py`, `ChatPage.jsx`, `Documents.jsx`) |
| Mim | exams, teacher quizzes, analytics, classrooms, dashboard, i18n, onboarding, layout (`exams.py`, `quizzes.py`, `classrooms.py`, `PracticeTest.jsx`, `Performance.jsx`, `Dashboard.jsx`, `Sidebar.jsx`, `ProPlan.jsx`) |
| Arik | courses, payments, end-to-end tests (`courses.py`, `payments.py`, `Courses.jsx`, `CourseDetail.jsx`, `Checkout.jsx`, `frontend/e2e/*`) |
| Masum | real-time, deployment, email/push, Redis (`backend/app/realtime/*`, `live.py`, `LiveQuiz*.jsx`, `Leaderboard.jsx`, Docker, `render.yaml`) |

## 6. Open work
**Mim:** M3 PWA + push permission UI · M7 accessibility (keyboard, contrast, labels; Lighthouse ≥ 80).
**Arik:** R1 payment fix (open review) · R2 Pro gating + `Checkout.jsx` · R3 course search as a DB query ·
R4 materials to S3/R2 · R5 Google Classroom import · R6 Playwright tests + CI.
**Masum:** N1 finish deployment (cookie settings, OCR packages in Docker) · N2 Atlas backups + tested restore ·
N3 Redis pub/sub · N4 load test (500 students) · N5 email notifications · N6 web push ·
N7 product analytics · live-quiz socket token refresh · delete notifications on account delete.
**Akram:** faster refresh-token lookup · atomic session updates.
**Unassigned (anyone may pick up):** course question bank (FR-QZ-11) · teacher reviews/edits AI questions
before publishing (FR-AI-05) · save document revision notes into Notes (FR-DOC-08) ·
student dashboard widgets: enrolled courses, pending assignments by nearest deadline, upcoming quizzes
(FR-SDSH-01/02) · teacher topics with class accuracy < 50% (FR-ANL-07) · CSV export of results (FR-ANL-08) ·
XSS check of user content (NFR-SEC-09) · audit of text sent to AI (NFR-PRIV-02) · test coverage ≥ 60%
(NFR-MAIN-04) · AI output quality measurement (NFR-AIQ).
**Everyone:** finalize Privacy Policy/Terms · beta user interviews · translate and mobile-check own pages.

## 7. Definition of done
Endpoint protected and validated · tests added and passing · build passes · no secrets ·
PR describes what the code really does.
