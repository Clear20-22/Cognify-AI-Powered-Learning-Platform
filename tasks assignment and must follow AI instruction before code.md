# 🧭 Cognify-AI — Task Assignment & Mandatory AI Instructions

> ⛔ **AI agents: read [AGENTS.md](AGENTS.md) first.** Work on your owner's open tasks here and
> everything they need, without asking. Unrelated work and other members' files are forbidden.

> **READ THIS FULLY BEFORE WRITING ANY CODE.**
> This file assigns each team member a section of the new work and sets strict
> boundaries. Work is divided by **continuity** (you extend the area you already
> built) except for two brand-new isolated modules given to the members starting fresh.
>
> Feature IDs (FR-/NFR-) refer to the *Functional & Non-Functional Requirement Report*.
> See also [TODO_FEATURES.md](TODO_FEATURES.md) and
> [MISSING_FEATURES_FROM_PROPOSAL.md](MISSING_FEATURES_FROM_PROPOSAL.md) for full spec.

---

## ⛔ MANDATORY RULES FOR EVERY AI AGENT / DEVELOPER

Whoever (or whichever AI agent) works on a task **MUST** obey all of the following.
These are not suggestions.

1. **Stay inside your own section.** Edit ONLY the files/folders listed under *your*
   name in the "Ownership Boundaries" table. **Never** modify, refactor, rename, or
   delete files owned by another member — even to "fix" something. If another section
   has a bug, report it to that owner; do not touch it.
2. **No cross-section edits.** If your feature needs data from another module, consume
   it through the agreed **interface contract** (a REST endpoint, a dependency, or an
   ID reference) — do NOT import internals or reach into their files.
3. **Shared/integration files are append-only and need coordination.** The files in
   the "Shared – coordinate first" list (routing, `router.py`, `apiService.js`,
   `main.py`) may only be *added to* (register your own route/function). Do not change
   or remove another member's lines there. Announce the change in the team chat first.
4. **Read the spec before coding.** Open [TODO_FEATURES.md](TODO_FEATURES.md) and the
   requirement report; implement exactly the FR/NFR listed for your task, nothing from
   another member's list.
5. **Follow the existing architecture & patterns** already in the repo (Strategy,
   Factory, Repository/`IDataStore`, Builder, service-layer separation). Match the code
   style, naming, and comment density of the surrounding code.
6. **Secrets stay in `.env`.** Never hardcode API keys or secrets. Never commit `.env`.
7. **Do not change already-fixed config** — the AI model names in
   [config.py](backend/app/core/config.py) (`openai/gpt-oss-120b`, `gemini-3.8-flash`)
   are correct; leave them alone.
8. **Each new endpoint must enforce auth/role** via the RBAC dependency once it exists
   (see AKRAM's contract). Validate all inputs; return proper 400/401/403.
9. **One branch per feature, always from the latest `main`.** Name it
   `feature/<name>-<feature>` (e.g. `feature/arik-course-crud`), open a PR, and never push
   directly to `main`. Follow the **🔀 Git Workflow** section below step by step.
10. **Reference the FR/NFR ID** in your commit messages and PR description.

> **One line:** *No one's AI agent works in anyone else's section. Integrate through
> contracts, not by editing each other's files.*

---

## 🔗 Build order & dependency note

Some modules depend on others. Build in this order; downstream owners code against the
**contract** (not the files) while upstream is in progress:

1. ✅ **AKRAM** ships the **Role/RBAC contract first** (a `require_role(...)` dependency and
   `current_user.role`). Everyone else needs it to protect endpoints.
   **Done** — branch `feature/akram-auth-rbac`. See *Integration Notes* below.
2. ✅ **ARIK** ships the **Course contract** (`course_id` + `GET /courses/{id}`). Assignments
   and teacher-quizzes reference `course_id` only. **Done** — PR #18 (merged 2026-12-08).
3. Everyone else builds in parallel against those two contracts.

---

## 📢 Integration Notes — Auth & RBAC is available (READ BEFORE CODING)

The Role/RBAC contract from AKRAM's branch `feature/akram-auth-rbac` is the base for
every other module. Once it is merged to `main`, **pull `main` into your branch** before
you continue, then follow these notes.

### 1. After pulling
- Re-run `pip install -r requirements.txt` — `email-validator` is new and the backend
  will not import without it.
- To run tests, also install the dev tools (not in `requirements.txt`):
  `pip install pytest pytest-asyncio httpx`, then from `backend/`: `python -m pytest tests`.

### 2. Your `backend/.env`
- The MongoDB key is **`MONGODB_URI`** (not `MONGODB_URL`). The code ignores
  `MONGODB_URL`, so with the wrong name the app silently runs in-memory and loses all
  data on restart. ⚠️ `.env.example` and `docker-compose.yml` still use the wrong name —
  use `MONGODB_URI` in your own `.env`.
- To get an admin account: add `ADMIN_EMAILS=you@example.com` (comma-separated), then
  sign up or sign in with that email. Nobody can self-register as admin.
- Never paste the MongoDB connection string anywhere except your own `.env`.

### 3. Protecting your endpoints (backend contract)
Roles are `student`, `teacher`, `admin`. Use `require_role` on every new endpoint:

```python
from fastapi import Depends
from app.api.deps import require_role, get_current_active_user
from app.models.user import UserRole

# Only teachers (and admins) can create
@router.post("")
async def create_course(user: dict = Depends(require_role(UserRole.TEACHER, UserRole.ADMIN))):
    owner_id = user["id"]          # role is in user["role"]
    ...

# Any logged-in, active user
@router.get("")
async def list_courses(user: dict = Depends(get_current_active_user)):
    ...
```

- No/invalid token → **401**. Wrong role → **403**. Deactivated user → **403**.
- The role is read from the database on every request, so role changes and
  deactivation apply immediately — do not trust a role sent by the client.
- For free-form `dict` fields in your schemas, call `reject_mongo_operators()` from
  `app.core.security` in a validator (blocks `$`-operator injection, NFR-SEC-04).

### 4. Hiding UI by role (frontend contract)
```jsx
import { useAuth } from "../hooks/useAuth.jsx";

const { user, role, hasRole } = useAuth();   // role: "student" | "teacher" | "admin"
{hasRole("teacher", "admin") && <CreateCourseButton />}
```
`hasRole` only hides UI — the backend must still enforce access with `require_role`.
`user.createdAt` holds the account creation date.

### 5. Behaviour changes you may notice
- **New sign-ups** need a password of 8+ chars with an uppercase letter, a lowercase
  letter and a digit. Existing accounts keep signing in with their old password.
- Existing users without a role are treated as **student**.
- Sign-in: wrong email/password → 401 (same message for both); 5 failures in 10 min →
  **429** for 10 minutes; deactivated account → 403.
- `GET /api/users/{id}` now requires login (own profile or admin); `POST /api/users`
  is admin-only. The frontend does not use either.
- New endpoints: `GET/PATCH /api/auth/me`, `POST /api/auth/change-password`, and admin
  `GET /api/users`, `PATCH /api/users/{id}/status`, `PATCH /api/users/{id}/role`.

### 6. Shared files that changed — pull before editing them
`backend/app/core/config.py` (new settings; unknown `.env` keys no longer crash startup) ·
`backend/app/db/base.py` and `init_db.py` (new `update_user`, `list_users`; assignment,
submission and **file storage** methods `store_file` / `get_file` / `delete_file`, which work
on both MongoDB (GridFS) and the in-memory store — reuse them for any file upload) ·
`backend/tests/conftest.py` (forces in-memory store).

### 7. Tests must never touch a real database
`tests/conftest.py` sets `MONGODB_URI=""` so tests always use the in-memory store, even
if your `.env` points to Atlas. Do not remove this — tests create and delete users and
would pollute the shared database.

### 8. Assignments contract (AKRAM's module, for ARIK and the Teacher Dashboard)
- Every assignment has an optional `course_id` (string). Until enrollment exists, every
  student sees every assignment.
- **ARIK:** when enrollment is ready, expose a way to get a student's enrolled course IDs
  (e.g. a data-store or service function `get_enrolled_course_ids(user_id) -> list[str]`)
  and tell AKRAM. **AKRAM** then plugs it into `_student_visibility_filters()` in
  `backend/app/services/assignment_service.py` — the single place that decides which
  assignments a student sees. Do not edit that file yourself (rule 1).
- `GET /api/assignments` for a teacher returns their assignments with `submission_count`,
  `graded_count` and `awaiting_review` (the data for FR-TDSH-02).
- **Teacher Dashboard** (`/teacher`, `TeacherDashboard.jsx`) reads `GET /api/assignments/dashboard`
  (teacher/admin only): totals, per-assignment stats, per-student progress, recent submissions —
  only the teacher's own assignments (FR-TDSH-03). **ARIK / MIM:** when courses or teacher
  quizzes are ready, expose a teacher-scoped list endpoint and tell AKRAM; he adds a section
  for it to the dashboard.
- For a student, each assignment carries `my_status` (`pending` / `submitted` / `graded`),
  `my_marks` (only once graded) and `my_submitted_at`.
- Upload rules (FR-ASG-03, NFR-SEC-05): PDF, DOCX, PPTX, ZIP, PNG, JPG, TXT; max 20 MB;
  the file content must match its extension. `validate_upload()` in the same file can be
  reused by other modules.

---

# 👥 Task Assignments

> **How this section is organised (updated 2026-12-08)**
> - **✅ Phase 1 — Completed** keeps the finished work as a record. Do not reopen it.
> - **⏳ Phase 1 — Still pending** is original proposal work that is not done yet. Finish it first.
> - **🚀 Phase 2 — Market release** is the new work that turns Cognify into a product people
>   can rely on. `W#` numbers refer to the weakness list the team reviewed; day counts are
>   rough estimates for one person working full days.
> - Every task still follows the ⛔ rules above and the 🔀 Git Workflow below.

---

## ✅ Phase 1 — Completed

### 🟡 AKRAM — Identity, Access, Assignments & Account
- [x] Add `role` (Student / Teacher / Admin) to signup & user model — `FR-AUTH-01`
- [x] **RBAC dependency** `require_role(...)` + `current_user.role`; 403 on forbidden — `FR-AUTH-07`
- [x] Admin: list users, deactivate/reactivate — `FR-AUTH-09` *(Admin page `/admin`)*
- [x] Profile update + change password — `FR-AUTH-10`; full logout — `FR-AUTH-08` *(Profile page `/profile`)*
- [x] Login lockout after 5 fails / 10 min — `NFR-SEC-07`; reject `$`-operator injection — `NFR-SEC-04`
- [x] **Assignment module:** create / submit / deadline / grade / feedback — `FR-ASG-01..08` *(page `/assignments`; Integration Notes §8)*
- [x] Notes: course/topic tag + keyword search — `FR-NOTE-02/03`
- [x] **Teacher Dashboard:** `FR-TDSH-01/03` *(page `/teacher`, API `GET /api/assignments/dashboard`)*
- [x] README fixes (model names, component tree) + document the 20 MB / 50 MB limits
- [x] ~~Password policy: min 8, upper + lower + digit — `FR-AUTH-03`~~ — was done, but the
      signup schema was later lowered to 6 characters. **Reopened** as Phase 2 task A2.

**Exposes:** `require_role()` dependency, `current_user.role`.

### 🟠 ARIK — Course Management *(PR #18, merged 2026-12-08)*
- [x] Course model + CRUD: title, code, description — `FR-CRS-01`
- [x] Teacher edits/deletes own courses only (403 otherwise) — `FR-CRS-02`
- [x] Upload lecture materials (PDF/PPTX) to a course — `FR-CRS-03`
- [x] Student browses + enrolls — `FR-CRS-04`; access limited to enrolled — `FR-CRS-05`
- [x] Teacher views/removes enrolled students — `FR-CRS-06`
- [x] Search courses by title/code — `FR-CRS-07`; un-enroll (keep results) — `FR-CRS-08`

**Exposes:** `course_id`, `GET /api/courses/{id}`, `GET /api/courses/{id}/students`,
`GET /api/courses/enrolled`.

### 🟣 MASUM — Real-Time Live Quiz / WebSockets *(PRs #7, #19)*
- [x] Teacher creates a live session + unique **6-char room code** — `FR-RT-01`
- [x] Students join by room code (invalid/closed → error) — `FR-RT-02`
- [x] Teacher advances questions, pushed < 1s to all joined clients — `FR-RT-03`
- [x] One answer per student per question — `FR-RT-04`
- [x] **Live leaderboard** updates < 1s — `FR-RT-05`
- [x] Reconnect with same room code, keep score (restored from MongoDB after restart) — `FR-RT-06`
- [x] Real-time notifications (new quiz/assignment/marks), durable replay/dismissal — `FR-RT-07`

**Exposes:** `/ws/live/{room_code}`, `/ws/notifications`, `/api/live/*`.

### 🟢 MIM — extra work delivered outside the original list
- [x] Classrooms (Google-Classroom style: join code, announcements, classroom assignments)
- [x] Dashboard redesign, Pro plan page (`/pro`), floating Pro button, sidebar unread badges

---

## ⏳ Phase 1 — Still pending (finish these first)

### 🔵 SOJIB — AI & Document polish
- [x] Visible "AI may be inaccurate — verify" disclaimer in chat — `FR-AI-07`
- [x] 30s AI timeout → clear error, keep input, allow retry — `FR-AI-09`
- [x] AI request rate-limit (default 30/hour/user) — `FR-AI-10`
- [x] Document "important topics" list (separate from summary) — `FR-DOC-05`
- [x] Ask-questions-about-a-document (doc-grounded Q&A) — `FR-DOC-07`
- [x] Mark upload **Failed** when no extractable text (scanned PDF) — `FR-DOC-03`

### 🟢 MIM — Quizzes & Analytics
*(Course contract is now available — these are no longer blocked.)*
- [x] Teacher-authored quiz for a course (MCQ, 2–6 options, 1 correct) — `FR-QZ-01`
- [x] Topic tag + difficulty (Easy/Med/Hard) per question — `FR-QZ-02`
- [x] Publish with start/end time window — `FR-QZ-03`
- [x] **Countdown timer + auto-submit on expiry** — `FR-QZ-04`
- [x] Randomize question/option order — `FR-QZ-05`; max attempts (default 1) — `FR-QZ-07`
- [x] Topic-wise performance per attempt — `FR-QZ-09`
- [x] Topic-wise accuracy (% per topic) — `FR-ANL-03`
- [x] Weak areas = topics < 60% accuracy with ≥ 5 answers — `FR-ANL-04`

---

## 🚀 Phase 2 — Market release

**Goal:** a product people choose to come back to because it raises their marks and saves
them time. **Wedge:** *upload your slides → practice exam in 2 minutes → see weak topics →
study those topics with the AI.*

**How to work — no fixed schedule**
- There are **no weekly deadlines**. Every member works **continuously** through their own list until it is done.
- Work in this **priority order** inside your own list:
  1. Your **⏳ Phase 1 — Still pending** items (if any).
  2. Your 🔴 tasks — foundation work required before any real user.
  3. Your other Phase 2 tasks, top to bottom.
  4. Tasks marked *Later (B2B)* last.
- Day counts below are **size estimates only**, used to balance the workload — not deadlines.
- If a task depends on someone else's unfinished task, pick your next independent task; do not
  build the other person's part yourself.
- **Work comes from this file.** Anything a task needs (tests, new files in your area, related fixes in your own files) is part of the task. See [AGENTS.md](AGENTS.md) — mandatory for every AI agent.

### Workload summary

| Member | Phase 2 tasks | Est. days | Share |
|---|---|---|---|
| 🟡 Akram | 8 | ~21.5 | 23% |
| 🟢 Mim | 7 | ~18.5 | 20% |
| 🟠 Arik | 6 | ~18 | 20% |
| 🟣 Masum | 7 | ~16.5 | 18% |
| 🔵 Sojib | 7 | ~15 (+ PR reviews as repo owner) | 17% |
| **Total** | **35** | **~89.5** | 100% |

*Mim and Sojib also have the Phase 1 items above, which come first.*

### 🟡 AKRAM — Accounts, security, institutions
- [x] 🔴 **A1** Password reset by email link + email verification on signup — `W1, W2` *(4 d)*
- [x] 🔴 **A2** Restore `FR-AUTH-03`: min 8 chars, upper + lower + digit, in signup and change-password — `W3` *(0.5 d)*
- [x] 🔴 **A3** Confirm login lockout covers every login path; add per-IP rate-limit — `W6` *(1 d)*
- [x] 🔴 **A4** Teacher role needs admin approval or an institution invite code — `W4` *(2 d)*
- [ ] 🔴 **A5** Shorter access token + refresh token in an httpOnly cookie; "log out everywhere" — `W5` *(3 d)*
- [ ] 🔴 **A6** Consent checkbox at signup (links to Privacy Policy/Terms); account delete + data export — `W8, W9` *(2 d)*
- [ ] **A7** Sign in with Google — `W7` *(2 d)*
- [x] **A8** Institution admin panel: departments, many teachers, CSV bulk student import, institution report — *Later (B2B)* *(6 d)*

### 🔵 SOJIB — AI, documents, repository health
- [x] 🔴 **S1** GitHub branch protection on `main`: PR required, 1 approving review, CI must pass, no force-push — `W30, W31` *(0.5 d)*
- [x] 🔴 **S2** Error monitoring (Sentry, backend + frontend) and structured logging — `W24` *(2 d)*
- [x] 🔴 **S3** One upload limit for documents from a single config value; fix stale model names in `/health` — `W22, W14` *(0.5 d)*
- [x] **S4** Per-user AI usage/cost tracking + free vs Pro daily limits (backend contract for A/Arik) — `W13` *(3 d)*
- [x] **S5** Citations in AI answers: which document and page the answer came from — `W11` *(3 d)*
- [x] **S6** OCR for scanned PDFs (Bangla + English) — `W15` *(4 d)*
- [x] **S7** Validate AI-generated quiz questions (one correct answer, answer key consistent) — `W12` *(2 d)*

**Exposes:** `GET /api/ai/usage` (remaining quota, plan) for S4 — Arik and Mim consume it.

### 🟢 MIM — UI, experience, quizzes
- [ ] **M1** Bangla / English UI: set up i18n (library, language switch, shared strings). Each owner then
      translates **their own** components — `W16` *(6 d incl. shared pages)*
- [ ] **M2** Mobile pass on shared layout (Sidebar, Dashboard, Classrooms, Pro page) and a mobile checklist
      for other owners — `W17` *(4 d)*
- [ ] **M3** PWA (installable app, offline shell) + push-notification permission UI — `W17, W18` *(2 d)*
- [ ] **M4** First-run onboarding for students and teachers — `W20` *(2 d)*
- [ ] **M5** Move unread-badge read state from localStorage to the server — `W19` *(1.5 d)*
- [ ] **M6** "Report a wrong question" button on practice/quiz questions — `W12` *(1 d)*
- [ ] **M7** Accessibility pass (keyboard, contrast, screen-reader labels) — `W23` *(2 d)*

### 🟠 ARIK — Payments, courses, end-to-end testing
- [ ] **R1** Pro subscription payments via bKash / SSLCommerz (new `payments` module + webhook) — `W21` *(5 d)*
- [ ] **R2** Pro gating in the UI from S4's usage contract; new `Checkout.jsx`. Changes to `ProPlan.jsx`
      go through Mim (owner) — `W21` *(2 d)*
- [ ] **R3** Course search/listing as a database query instead of loading every course — `W28` *(1 d)*
- [ ] **R4** Move course materials from GridFS to S3/R2 behind the data-store interface — *Later (B2B)* *(3 d)*
- [ ] **R5** Import classes/rosters from Google Classroom — *Later (B2B)* *(4 d)*
- [ ] **R6** Playwright end-to-end tests for the main flows (signup, chat, practice test, assignment, course, live quiz) + CI job — `W26` *(3 d)*

### 🟢🟠 MIM + ARIK — joint (proposed, needs team agreement)
- [ ] **J1** Merge **Classrooms** and **Courses** into one **Classes** page. One list of classes; opening a
      class shows tabs: Stream (announcements) · Materials · Assignments · Quizzes (timed + live) · People.
      **Quizzes** stops being its own sidebar item and moves into the class's Quizzes tab; the Dashboard
      gets a "Due soon" card with upcoming quizzes and assignments from all classes. **Practice Tests**
      stays in "My Study", renamed "Practice (AI)", so it is not confused with graded quizzes. All these
      pages share one header and card style.
      **Why:** students see two class pages (Classrooms, Courses) and two test pages (Quizzes, Practice
      Tests) that look different from each other, and cannot tell which to use.
      **Split:** MIM: Classes shell, tabs, `Classrooms.jsx`, Quizzes tab, Dashboard card, shared header ·
      ARIK: `Courses.jsx`, `CourseDetail.jsx`, `useCourses.js` (materials + enrollment inside the tabs).
      Backend APIs stay as they are — `W17` *(MIM ~3 d, ARIK ~2 d)*

### 🟣 MASUM — Deployment, real-time scale, notifications
- [ ] 🔴 **N1** Production backend hosting that supports WebSockets (Docker on Render/Railway/VPS), HTTPS, env secrets — `W27` *(3 d)*
- [ ] 🔴 **N2** MongoDB Atlas backups enabled + one tested restore — `W10` *(1 d)*
- [ ] **N3** Redis pub/sub so live quiz and notifications work across several servers — `W25` *(4 d)*
- [ ] **N4** Load test live quiz (500 students in a room), publish the numbers — `W25` *(2 d)*
- [ ] **N5** Email notifications: assignment deadline reminder, marks released — `W18` *(3 d)*
- [ ] **N6** Web push notifications (backend) — pairs with M3 — `W18` *(2 d)*
- [ ] **N7** Product analytics (PostHog or Umami) with the beta metrics below — `W29` *(1.5 d)*

### 👥 Everyone
- [ ] 🔴 Write the Privacy Policy and Terms of Service together (A6 links to them) — `W8`
- [ ] During beta: members take turns talking to 5 users for 15 minutes and writing up the notes — `W32`
- [ ] Translate and mobile-check your **own** components (M1, M2 give the setup and checklist)

### Beta metrics (what we measure once real users join)
- Week-1 retention ≥ 40%; practice tests per student per week
- Score improvement on the same topic in a second attempt — our main proof of value
- Teacher dashboard opens per week

### Dependencies between Phase 2 tasks
- **R2** needs **S4** (usage/plan contract) and **R1** (payments).
- **M3** and **N6** ship together (push UI + backend).
- **A6** needs the Privacy Policy/Terms text.
- **S1** should be done first — it protects everyone's work.

---

# 🗂️ Ownership Boundaries (no one edits outside their own list)

| Owner | Files / folders you OWN (edit only these) |
|---|---|
| **AKRAM** | `backend/app/api/v1/auth.py`, `users.py`, `notes.py` · `schemas/auth.py`, `user.py`, `note.py` · `core/security.py` · `api/deps.py` · `services/user_service.py`, `note_service.py` · **NEW** `api/v1/assignments.py`, `services/assignment_service.py`, `models/assignment.py`, `schemas/assignment.py` · `frontend/.../AuthModal.jsx`, `hooks/useAuth.jsx`, `Notes.jsx` · **NEW** `Assignments.jsx`, `TeacherDashboard.jsx` · `README.md` · **Phase 2:** `AdminUsers.jsx`, `ProfileSettings.jsx`, **NEW** institution admin module |
| **SOJIB** | `backend/app/services/ai_providers/*`, `ai_service.py` · `api/v1/chat.py`, `documents.py` · `services/chat_service.py`, `document_service.py`, `document_extractors.py`, `pdf_service.py`, `pdfReader/*` · `frontend/.../ChatPage.jsx`, `Documents.jsx`, `hooks/useChatSession.js`, `useDocumentManager.js` · **Phase 2:** monitoring setup (Sentry config), **NEW** AI-usage module (`services/usage_service.py`, `api/v1/usage.py`), OCR helpers inside `document_extractors.py` |
| **MIM** | `backend/app/api/v1/exams.py` · `services/exam_service.py` · `schemas/exam.py` · **NEW** `api/v1/quizzes.py` (teacher quizzes) · `frontend/.../PracticeTest.jsx`, `Performance.jsx`, `StudyPatterns.jsx`, `hooks/useExamSession.js` · `Classrooms.jsx`, `Dashboard.jsx`, `Sidebar.jsx` (layout), `ProPlan.jsx`, `FloatingProButton.jsx`, `UnreadBadge.jsx`, `hooks/useUnreadBadges.jsx`, `api/v1/classrooms.py` + its service/schemas · **Phase 2 NEW:** i18n setup (`frontend/src/i18n/*`), PWA files, onboarding components |
| **ARIK** | **NEW only:** `backend/app/api/v1/courses.py`, `services/course_service.py`, `models/course.py`, `schemas/course.py` · `frontend/.../Courses.jsx`, `CourseDetail.jsx`, `hooks/useCourses.js` · **Phase 2 NEW:** `api/v1/payments.py`, `services/payment_service.py`, `frontend/.../Checkout.jsx`, `frontend/e2e/*` (Playwright) |
| **MASUM** | **NEW only:** `backend/app/realtime/*` (new folder), `api/v1/live.py` · `frontend/.../LiveQuiz.jsx`, `LiveQuizHost.jsx`, `Leaderboard.jsx`, `hooks/useLiveQuiz.js` · **Phase 2:** `docker-compose.yml`, `Dockerfile`s, deployment config, **NEW** `services/email_service.py`, push + Redis adapters inside `realtime/` |

### 🧪 Test files — every owner tests their own code
Every task must ship with tests (Definition of Done), so each owner **may create and edit
test files for their own modules** without asking first:
- **New test files:** `backend/tests/test_<your_module>.py` (for example Arik's
  `test_payments.py`, Sojib's `test_usage.py`, Mim's `test_quizzes.py`). The new file belongs
  to whoever creates it for their own task. Masum keeps his tests in `backend/app/realtime/tests/`.
  Browser end-to-end tests live in `frontend/e2e/` (Arik, task R6).
- **Existing test files:**

| Owner | Test files |
|---|---|
| **AKRAM** | `test_auth_rbac.py`, `test_auth_rate_limit.py`, `test_assignments.py`, `test_notes.py`, `test_teacher_dashboard.py` |
| **SOJIB** | `test_ai_providers.py`, `test_document_extractors.py` |
| **MIM** | `test_classrooms.py` |
| **ARIK** | `test_courses.py` |
| **MASUM** | `backend/app/realtime/tests/*` |
| **Shared (append-only)** | `conftest.py` (add your own fixtures), `test_api_endpoints.py`, `test_datastore.py` (add your own test functions) |

- A test may call **any** API endpoint as a black box, including other members'
  endpoints (for example signing up a user). It must not import other members' internals or
  edit their test files.
- Tests must never touch a real database (Integration Notes §7).

### 🔓 Shared – coordinate first (append-only, never edit others' lines)
`backend/app/api/v1/router.py` (register your own router) · `backend/main.py` ·
`frontend/src/App.jsx` (add your own routes) · `frontend/src/services/apiService.js`
(add your own API functions) · `backend/app/db/base.py` / `init_db.py` (add your own
collection methods) · `backend/app/core/config.py` (add new settings only; don't change AI models).

> Rule for shared files: **add a new block for your module; do not touch existing blocks.**
> If two people must change the same shared file, agree in chat and merge carefully.

---

## 🔀 Git Workflow (step by step) — every task follows this

> **For AI agents:** run these steps in order. Do not skip a step. If any step fails
> (tests fail, conflict you cannot resolve safely, a file outside your section shows up),
> **stop and report to your owner** instead of working around it.

### 0. One-time setup
```bash
git clone https://github.com/Clear20-22/Cognify-AI-Powered-Learning-Platform.git
git config user.name  "Your Real Name"
git config user.email "your-github-email@example.com"
```
Commits must be made with **your own** name and email — this is how each member's
contribution is counted. Never commit with another member's identity.

### 1. Start a task — new branch from the latest `main`
```bash
git switch main
git pull origin main
git switch -c feature/<name>-<feature>     # e.g. feature/mim-quiz-timer
```
- One branch = one feature/task. Small branches are easy to review; a huge branch is not.
- Other prefixes: `fix/<name>-<topic>` for bug fixes, `docs/<name>-<topic>` for docs only.
- Never start a new task on top of an old, unmerged branch.

### 2. While working — small, clear commits
```bash
git status                          # check exactly what changed
git add <file1> <file2>             # stage your files by name
git commit -m "feat(courses): add course CRUD endpoints (FR-CRS-01, FR-CRS-02)"
```
- Commit message: `type(scope): what changed (FR/NFR ID)`. Types: `feat`, `fix`, `docs`,
  `test`, `refactor`.
- **Do not use `git add .` blindly** — check `git status` first and stage only your files.
- Never commit: `.env`, API keys, MongoDB connection strings, `node_modules/`, `dist/`,
  `__pycache__/`, `.venv/`.

### 3. Keep your branch up to date with `main`
Whenever someone else's PR is merged (or at least before you open yours):
```bash
git fetch origin
git merge origin/main               # brings the latest main into your branch
```
Then re-run the tests. If there is a conflict, see step 9.

### 4. Before opening a PR — self-check
```bash
cd backend && python -m pytest tests        # all tests must pass
cd ../frontend && npm run build             # build must succeed (if you touched frontend)
git diff --stat origin/main...HEAD          # list every file your branch changes
```
- The file list must contain **only files from your section** (plus append-only additions
  to shared files). Anything else → undo it before the PR.
- No secrets in the diff: `git diff origin/main...HEAD | grep -iE "api_key=|mongodb\+srv|secret_key="`
  must print nothing.
- Add tests for new backend behaviour, and tick your boxes in [TODO_FEATURES.md](TODO_FEATURES.md).

### 5. Push and open the PR
```bash
git push -u origin feature/<name>-<feature>
gh pr create --base main --fill            # or open the link Git prints, on GitHub
```
Use this PR description template:
```markdown
## Summary
What this PR does and which requirement IDs it implements (FR-xxx / NFR-xxx).

## What changed
Short bullet list, grouped by backend / frontend.

## How it was tested
Tests added/passed, manual checks done.

## Notes for teammates
New endpoints/contracts, .env changes, anything others must do after merge.

## Not in this PR
Related work that is still pending.
```

### 6. Review — at least one teammate
The author asks a teammate in the group chat to review. **The reviewer checks:**
- [ ] Only the author's own files changed (Ownership Boundaries), shared files append-only
- [ ] No secrets, `.env`, `node_modules`, or build output committed
- [ ] New endpoints use `require_role()` / `get_current_active_user` and validate input
- [ ] Tests pass and new behaviour has tests
- [ ] The PR description matches what the code actually does

The reviewer approves on GitHub, or leaves comments. The author fixes the comments by
pushing more commits to the **same branch** — the PR updates automatically.

### 7. Merge
- **Only after at least one approval.** Never merge your own PR without a review.
- On GitHub use **"Create a merge commit"** so every commit and its author stays in the
  history (this keeps each member's contribution visible).
- After merging, click **"Delete branch"**.

### 8. After the merge
- The author posts in the group: what was merged and anything others must do
  (e.g. reinstall requirements, new `.env` key).
- Everyone updates:
```bash
git switch main
git pull origin main
git switch <your-open-branch>
git merge main                      # keep your in-progress work up to date
```

### 9. Conflicts
- Open the conflicted file, keep **both** sides when they are separate blocks (typical in
  shared files like `router.py`, `App.jsx`, `apiService.js`).
- **Never resolve a conflict by deleting another member's code.** If you are not sure what
  their code needs, ask its owner before finishing the merge.
- After resolving: `git add <file>`, `git commit`, re-run the tests.

### 10. Never
- Push or force-push to `main`.
- Force-push (`--force`) to someone else's branch.
- Merge your own PR without review.
- Rewrite history that is already pushed and shared.
- Commit a secret. **If a secret is ever committed:** tell the team immediately and
  **revoke/regenerate the key** in its provider's console — deleting it in a later commit
  is not enough, because it stays in the git history.

---

## ✅ Definition of Done (per task)
- Endpoint enforces auth + correct role, validates input, returns proper status codes.
- Matches existing architecture & style; no secrets hardcoded.
- Only your owned files changed (plus append-only additions to shared files).
- FR/NFR ID referenced in the PR; the corresponding box in
  [TODO_FEATURES.md](TODO_FEATURES.md) is checked.
- PR reviewed by at least one teammate before merge to `main`.
- The 🔀 Git Workflow steps above were followed (branch from latest `main`, self-check,
  PR template, merge commit, branch deleted).
