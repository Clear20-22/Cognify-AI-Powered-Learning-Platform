"""
API v1 Router - Main router combining all v1 endpoints
"""

from fastapi import APIRouter
from app.api.v1 import auth, users, chat, exams, notes, documents, classrooms

router = APIRouter(prefix="/api")

# Include all v1 routers
router.include_router(auth.router, tags=["Authentication"])
router.include_router(users.router, tags=["Users"])
router.include_router(chat.router, tags=["Chat"])
router.include_router(exams.router, tags=["Exams"])
router.include_router(notes.router, tags=["Notes"])
router.include_router(documents.router, tags=["Documents"])

# SOJIB: AI usage and daily limits (S4)
from app.api.v1 import usage
router.include_router(usage.router, tags=["AI Usage"])

# ARIK — Course Management (FR-CRS)
from app.api.v1 import courses
router.include_router(courses.router, tags=["Courses"])
router.include_router(classrooms.router, tags=["Classrooms"])

# Masum: live quiz HTTP routes (FR-RT-01..07).
from app.api.v1.live import router as live_router
router.include_router(live_router)
# Assignments (AKRAM)
from app.api.v1 import assignments  # noqa: E402
router.include_router(assignments.router, tags=["Assignments"])

# ARIK — Pro subscription payments (R1).
from app.api.v1 import payments  # noqa: E402
router.include_router(payments.router, tags=["Payments"])

# MIM — Teacher quizzes and topic analytics (FR-QZ-01..09, FR-ANL-03/04)
from app.api.v1 import quizzes  # noqa: E402
router.include_router(quizzes.router)
# MIM — "Report a wrong question" on practice and quiz questions (M6)
from app.api.v1 import question_reports  # noqa: E402
router.include_router(question_reports.router)

# MIM — unread-badge read state on the server (M5)
from app.api.v1 import read_state  # noqa: E402
router.include_router(read_state.router)
