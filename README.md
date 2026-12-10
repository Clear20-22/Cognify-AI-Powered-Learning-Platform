# 🚀 Cognify — AI-Powered Learning Platform

<div align="center">

![FastAPI](https://img.shields.io/badge/FastAPI-005571?style=for-the-badge&logo=fastapi)
![React](https://img.shields.io/badge/React_19-20232A?style=for-the-badge&logo=react&logoColor=61DAFB)
![Vite](https://img.shields.io/badge/Vite-646CFF?style=for-the-badge&logo=vite&logoColor=white)
![MongoDB](https://img.shields.io/badge/MongoDB-47A248?style=for-the-badge&logo=mongodb&logoColor=white)
![TailwindCSS](https://img.shields.io/badge/Tailwind_CSS_v4-38B2AC?style=for-the-badge&logo=tailwind-css&logoColor=white)
![Groq](https://img.shields.io/badge/Groq_AI-F05032?style=for-the-badge&logo=git&logoColor=white)
![Gemini](https://img.shields.io/badge/Google_Gemini-4285F4?style=for-the-badge&logo=google&logoColor=white)

**Cognify** is a full-stack AI learning platform (FastAPI + React 19 + MongoDB). Students upload their own lecture slides, take AI practice exams, see their weak topics and study them with an AI that cites their documents. Teachers get courses, classrooms, assignments, timed quizzes, live quizzes and a dashboard; institutions get an admin panel.

</div>

---

## 📖 About The Project

### For students
- **AI tutor** — chat sessions saved per user, step-by-step explanations, Groq with Gemini fallback, an "AI may be inaccurate" notice, 30 s timeout with retry, and daily usage limits (free vs Pro).
- **Document assistant** — upload PDF/PPTX (scanned pages via **OCR, Bangla + English**); get a summary, important topics, revision notes, MCQs, and **document Q&A with page citations**.
- **AI practice exams** — any topic, difficulty and length (1–20), validated questions, maths rendered with LaTeX, in English or Bangla.
- **Teacher quizzes** — countdown timer with auto-submit, start/end window, randomized order, attempt limit, "report a wrong question".
- **Analytics** — scores by course, averages, topic-wise accuracy, weak areas (< 60 % with ≥ 5 answers), progress charts and study streaks.
- **Courses & classrooms** — browse, search, enroll/un-enroll, join classrooms by code, see announcements.
- **Assignments** — submit text or a file (20 MB), resubmit before the deadline, see marks and feedback.
- **Notes** — topic tags, keyword search, save AI answers as notes.
- **Live quizzes** — join with a 6-character room code, live leaderboard, reconnect keeps your score.
- **Notifications** — real-time alerts for new quizzes, assignments and released marks; unread badges stored on the server.

### For teachers
- Create and manage **courses** (materials, roster), **classrooms** and **assignments** (deadline, late rule, grading with feedback).
- Author **MCQ quizzes** with topic and difficulty per question, publish windows and attempt limits.
- Host **live quizzes** over WebSockets.
- **Teacher dashboard** — own assignments, submissions awaiting review, class averages, per-student progress.

### Accounts, admin and institutions
- Student / Teacher / Admin roles (RBAC). Teacher accounts need admin approval or an invite code.
- Email verification, password reset by email, strong password policy, **Sign in with Google**.
- 15-minute access tokens + httpOnly refresh cookie, **log out everywhere**.
- Consent to Privacy Policy and Terms, **data export** and **account delete**.
- Admin page (users, approvals, activate/deactivate) and **institution admin panel** (departments, CSV bulk student import, report).

### Experience
- **Bangla / English UI**, first-run onboarding tour, settings page, sectioned sidebar, responsive layout.
- **Pro plan** page with sandbox subscription checkout (bKash / SSLCommerz).
- In-memory demo mode: the app runs without a database or API keys.

---

## 📁 Comprehensive Project Structure

```
Cognify-AI-Powered-Learning-Platform/
├── 📁 backend/                        # FastAPI Python REST API
│   ├── 📁 app/
│   │   ├── 📁 api/                    # API Routing Layer
│   │   │   ├── deps.py                # Dependency Injection container
│   │   │   └── 📁 v1/                 # Version 1 Endpoint Handlers
│   │   │       ├── assignments.py     # Assignments, submissions, grading & teacher dashboard
│   │   │       ├── auth.py            # User registration & JWT authentication
│   │   │       ├── chat.py            # AI tutoring conversation routes
│   │   │       ├── classrooms.py      # Classrooms, join codes, people & announcements
│   │   │       ├── documents.py       # File upload & document processing
│   │   │       ├── exams.py           # Exam generation & grading routes
│   │   │       ├── live.py            # Live quiz HTTP routes & WebSockets
│   │   │       ├── notes.py           # Study notes management
│   │   │       ├── router.py          # Central v1 route aggregator
│   │   │       └── users.py           # User profile management
│   │   ├── 📁 core/                   # Core App Infrastructure
│   │   │   ├── config.py              # Environment settings & @lru_cache Singleton
│   │   │   ├── security.py            # JWT token creation & Passlib hashing
│   │   │   └── utils.py               # Shared utility functions (UUID generators)
│   │   ├── database.py                # Async MongoDB Connection Singleton
│   │   ├── 📁 db/                     # Data Storage Layer
│   │   │   ├── base.py                # IDataStore interface & MongoDataStore repository
│   │   │   └── init_db.py             # InMemoryDataStore fallback implementation
│   │   ├── 📁 models/                 # Domain Data Models (Pydantic / BSON)
│   │   ├── 📁 pdfReader/              # Low-level PDF/PPTX extraction utilities
│   │   ├── 📁 realtime/               # Live quiz rooms, connections & notifications (own tests)
│   │   ├── 📁 schemas/                # Request & Response Validation Schemas
│   │   └── 📁 services/               # Core Business Logic Layer
│   │       ├── 📁 ai_providers/       # AI Strategy Implementations
│   │       │   ├── base_provider.py   # BaseAIProvider abstract strategy interface
│   │       │   ├── gemini_provider.py # Google Gemini provider (model: AI_MODEL_GEMINI in config.py)
│   │       │   ├── groq_provider.py   # Groq provider (model: AI_MODEL_GROQ in config.py)
│   │       │   ├── mock_provider.py   # Offline Demo provider strategy
│   │       │   ├── provider_factory.py# AIProviderFactory & AIProviderChain (Failover)
│   │       │   └── resilience.py      # Exponential backoff retry decorator
│   │       ├── ai_service.py          # AI Subsystem Facade
│   │       ├── assignment_service.py  # Assignment, submission, grading & dashboard logic
│   │       ├── chat_service.py        # Chat session management service
│   │       ├── classroom_service.py   # Classroom membership & announcements
│   │       ├── document_extractors.py # Document Extraction Template Method & Strategies
│   │       ├── document_service.py    # Document record management
│   │       ├── exam_service.py        # Exam Service with ExamBuilder pattern
│   │       ├── note_service.py        # Notes creation and retrieval service
│   │       ├── pdf_service.py         # PDF & PPTX Service entry point
│   │       └── user_service.py        # User account service
│   ├── 📁 tests/                      # Pytest suite
│   └── main.py                        # FastAPI Application Entrypoint & Lifespan
│
├── 📁 frontend/                       # React 19 + Vite Frontend SPA
│   ├── 📁 public/                     # Static web assets
│   └── 📁 src/
│       ├── 📁 components/             # React UI View Components
│       │   ├── 📁 assignments/        # Assignment form, detail view & shared helpers
│       │   ├── AdminUsers.jsx         # Admin user management (/admin)
│       │   ├── Assignments.jsx        # Assignment list for teachers & students (/assignments)
│       │   ├── AuthModal.jsx          # Login & Signup Modal UI
│       │   ├── Avatar.jsx             # User avatar with initials
│       │   ├── ChatPage.jsx           # AI Tutoring Conversational View
│       │   ├── Classrooms.jsx         # Classrooms, join codes & class stream (/classrooms)
│       │   ├── Dashboard.jsx          # Learning Overview & Quick Actions
│       │   ├── Documents.jsx          # File Upload & Summary View
│       │   ├── History.jsx            # Past chats & exams in one view
│       │   ├── LandingPage.jsx        # Landing & Intro Page
│       │   ├── Layout.jsx             # Shared page layout wrapper
│       │   ├── Leaderboard.jsx        # Live quiz leaderboard
│       │   ├── LiveQuiz.jsx           # Join & play a live quiz (/live)
│       │   ├── LiveQuizHost.jsx       # Host a live quiz room (/live/host)
│       │   ├── Notes.jsx              # Study Notes Workspace
│       │   ├── Performance.jsx        # Analytics & Accuracy Charts
│       │   ├── PracticeTest.jsx       # Adaptive Exam Interface
│       │   ├── ProfileSettings.jsx    # Profile & password settings (/profile)
│       │   ├── Sidebar.jsx            # App navigation sidebar (links shown by role)
│       │   ├── StudyPatterns.jsx      # Study streaks & daily activity
│       │   └── TeacherDashboard.jsx   # Teacher dashboard (/teacher)
│       ├── 📁 hooks/                  # Encapsulated Custom React Hooks
│       │   ├── useAuth.jsx            # Auth Context Provider Hook
│       │   ├── useChatSession.js      # Chat state & messaging side-effects hook
│       │   ├── useDocumentManager.js  # Document upload & delete management hook
│       │   ├── useExamSession.js      # Exam creation & test submission hook
│       │   └── useLiveQuiz.js         # Live quiz WebSocket client hook
│       ├── 📁 services/
│       │   └── apiService.js          # API Facade & DTO Adapters
│       ├── App.jsx                    # Client-side Router & Route Guards
│       └── main.jsx                   # React DOM Mount Entrypoint
│
├── 📁 design_patterns/                # Software Architecture Documentation
│   └── README.md                      # In-depth Design Pattern Reference Guide
└── requirements.txt                   # Backend Python Dependencies
```

---

## 🛠️ Tech Stack

| Layer | Technology |
|---|---|
| Frontend | React 19, Vite 7, React Router 7, Tailwind CSS 4, i18next, Sentry |
| Backend | Python, FastAPI (Uvicorn), Pydantic 2, WebSockets |
| Database | MongoDB Atlas (Motor) + GridFS for files; in-memory fallback store |
| AI | Groq (primary) and Google Gemini behind a provider layer |
| Documents | pdfplumber, python-pptx, Tesseract OCR |
| Auth | JWT + httpOnly refresh cookie, bcrypt, Google Sign-In |
| Quality & ops | pytest (240+ tests), ESLint, GitHub Actions CI, branch protection, Sentry, Docker, Render (backend), Vercel (frontend) |

---

## 🚀 Quick Start Guide

### Prerequisites
- Python **3.10+**
- Node.js **18+** & `npm`
- MongoDB instance (Optional - runs in **In-Memory Demo Mode** automatically if MongoDB is omitted)

---

### 1. Backend Setup

```bash
# Clone the repository
git clone https://github.com/Clear20-22/Cognify-AI-Powered-Learning-Platform.git
cd Cognify-AI-Powered-Learning-Platform

# Create virtual environment
python3 -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install backend dependencies
pip install -r requirements.txt

# Create your environment file from the template (it goes in backend/)
cp .env.example backend/.env
```

Edit `backend/.env` with your own values (all optional for a first run):
```env
GROQ_API_KEY=your_groq_api_key_here
GEMINI_API_KEY=your_gemini_api_key_here
MONGODB_URI=mongodb://localhost:27017
DATABASE_NAME=cognify_db
SECRET_KEY=change-me-to-a-long-random-string
ADMIN_EMAILS=you@example.com
TEACHER_INVITE_CODES=CAMPUS-2026        # optional, comma-separated
```

> 👤 **Roles:** sign-up offers *Student* or *Teacher*. Admins cannot self-register: an email
> listed in `ADMIN_EMAILS` becomes Admin when it signs up (or on its next sign-in).
> A *Teacher* sign-up becomes a teacher straight away only with a valid code from
> `TEACHER_INVITE_CODES`; otherwise the account is a student with a pending request until an
> admin approves it on the Admin page. For local demos, `TEACHER_SIGNUP_REQUIRES_APPROVAL=false`
> turns the approval off.

> ⚠️ The database key is **`MONGODB_URI`** (not `MONGODB_URL`). With a wrong name the app
> silently falls back to the in-memory store and loses all data on restart.
> For MongoDB Atlas, paste the connection string from Atlas → *Connect → Drivers*
> (`mongodb+srv://...`). `backend/.env` is gitignored — never commit keys or connection strings.

Run the backend server:
```bash
cd backend
python main.py
```
> The startup log shows `✅ MongoDB connected` when the database is in use, or
> `⚠️ Running without database connection` when it falls back to in-memory.
> Server runs at `http://localhost:8000`  
> OpenAPI Interactive Docs at `http://localhost:8000/docs`

---

### 2. Frontend Setup

In a new terminal window:
```bash
cd frontend
npm install
npm run dev
```
> Application runs at `http://localhost:5173`

---

### 3. 🐳 Docker Deployment (Containerized Stack)

Deploy the full stack (Backend + Frontend Nginx + MongoDB) in 1 command:

```bash
docker compose --env-file backend/.env up --build -d
```
> `--env-file` passes your API keys and `SECRET_KEY` to the containers at run time.
> `.env` files are excluded from the image by `.dockerignore`, so secrets are never baked
> into it. In Docker the backend always uses the bundled `mongodb` container.
> Frontend served via Nginx at `http://localhost`  
> Backend REST API at `http://localhost:8000`

---

## 🏛️ Enterprise Design Patterns

Cognify incorporates **12 software design patterns** for enterprise maintainability:

1. **Strategy Pattern** — Interchangeable AI model providers & document extractors.
2. **Factory Method Pattern** — Dynamic creation of provider strategy chains & document extractors.
3. **Chain of Responsibility** — Automated AI provider failover execution (`Groq` $\rightarrow$ `Gemini` $\rightarrow$ `Mock`).
4. **Decorator Pattern** — `@with_retry_and_backoff` exponential backoff retries.
5. **Repository & Interface** — `IDataStore` interface ensuring complete parity between `MongoDataStore` & `InMemoryDataStore`.
6. **Template Method Pattern** — Standardized 4-step pipeline skeleton for document text extraction.
7. **Builder Pattern** — `ExamBuilder` for step-by-step adaptive exam model construction.
8. **Dependency Injection** — FastAPI `Depends(...)` injecting dependencies into routes.
9. **Facade Pattern** — `AIService` and `apiService.js` simplifying complex subsystem interactions.
10. **Adapter Pattern** — `adaptExamData` & `adaptDocumentData` DTO adapters in frontend.
11. **Custom Hooks Pattern** — `useChatSession`, `useExamSession`, `useDocumentManager` in React.
12. **Singleton & Cached State** — `Database.connect_db()` and `@lru_cache()` for global singletons.

> 📖 **Full Architectural Reference**: Explore the dedicated design patterns documentation at [`design_patterns/README.md`](design_patterns/README.md).

---

## 🔒 Security & OWASP Hardening

- **Passwords**: bcrypt hashing; at least 8 characters with upper case, lower case and a digit.
- **Tokens**: 15-minute JWT access token, rotating refresh token in an httpOnly cookie, `token_version` to revoke all sessions (log out everywhere, password change, account delete).
- **RBAC**: `require_role(...)` on every protected endpoint; forbidden → `403`.
- **Brute force**: 5 failed sign-ins lock the account for 10 minutes, plus per-IP rate limits on sign-in and sign-up.
- **Accounts**: email verification, teacher approval, Google Sign-In, consent, data export, account delete.
- **NoSQL injection guard**: free-form data rejects keys starting with `$` or containing `.`.
- **Uploads**: documents `.pdf`/`.pptx` up to `DOCUMENT_MAX_UPLOAD_MB` (default 50 MB); assignment files (PDF, DOCX, PPTX, ZIP, PNG, JPG, TXT) up to 20 MB with content matching the extension; filenames sanitized.
- **AI limits**: per-user rate limit and daily quota (free vs Pro).
- **Headers**: `X-Content-Type-Options`, `X-Frame-Options`, `X-XSS-Protection`, `Strict-Transport-Security`; CORS limited to the frontend origin.
- **Monitoring**: Sentry on backend and frontend (enabled when `SENTRY_DSN` is set).

---

## 🧪 Testing & Verification

Run the automated Pytest test suite (test tools are not in `requirements.txt`):
```bash
pip install pytest pytest-asyncio httpx
cd backend
python -m pytest tests app/realtime/tests
```
> Tests always use the in-memory store (`tests/conftest.py` clears `MONGODB_URI`), so they
> never touch your real database. GitHub Actions runs `backend/tests` and a frontend build on every PR.

To verify backend import integrity:
```bash
./.venv/bin/python -c "import sys; sys.path.insert(0, 'backend'); import main; print('✅ Backend main.py imported cleanly!')"
```

To build frontend production assets:
```bash
cd frontend
npm run build
```

---

## 🌐 Deployment

- **Backend**: Render Blueprint from `render.yaml` (Docker). Set `MONGODB_URI`, `CORS_ORIGINS`, `GROQ_API_KEY`, `REFRESH_COOKIE_SECURE=true` and `REFRESH_COOKIE_SAMESITE=none` in the dashboard. Keep one instance until Redis is added.
- **Frontend**: Vercel, with `VITE_API_URL` pointing to the backend HTTPS URL (sockets use `wss://`).

---

## 👥 Team — SimpleBrains (CSE-4113)

| Member | Main contribution |
|---|---|
| Md. Akram Khan | Accounts & security, RBAC, admin & institutions, assignments, notes, teacher dashboard |
| Jubayer Ahmed Sojib | AI tutor, documents, OCR, citations, usage limits, monitoring, repository setup |
| Suraya Jannat Mim | Practice exams, teacher quizzes, analytics, classrooms, dashboard, Bangla/English UI, onboarding |
| Arik Islam | Courses, payments (sandbox) |
| N. M Rashidujjaman Masum | Live quizzes, real-time notifications, deployment |

See [Instructions_for_Agent_and_Developers.md](Instructions_for_Agent_and_Developers.md) for how to contribute and the open work list.

---

## 📄 License

Distributed under the MIT License. See `LICENSE` for details.
