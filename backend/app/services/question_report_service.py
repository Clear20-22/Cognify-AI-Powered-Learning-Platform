"""
"Report a wrong question" (MIM — M6, W12).

A student flags a question on a practice test (AI-made) or on a teacher's quiz.
The report keeps a copy of the question as it was, so it still makes sense if
the question is edited later.

Who reviews it:
- Quiz question: the teacher who owns the quiz (and any admin).
- Practice-test question: an admin, because the AI wrote it.

One open report per person per question: reporting again returns the same report.

The answer key in the snapshot (correct_index / correct_answer) is shown only to
the reviewer (the quiz's teacher) and admins, never to the student who reported:
otherwise reporting a question of an open quiz would reveal its answer. Students
can only report questions of published quizzes, like the quiz API itself.
"""
import re

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from app.core.utils import generate_uuid
from app.models.user import UserRole

SOURCES = ("practice", "quiz")
REASONS = ("wrong_answer", "unclear", "typo", "other")
STATUSES = ("open", "resolved", "dismissed")
ANSWER_KEYS = ("correct_index", "correct_answer")
_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,100}$")
MAX_COMMENT = 500


def _uid(user: Dict[str, Any]) -> str:
    return str(user.get("id") or user.get("_id"))


def _is_admin(user: Dict[str, Any]) -> bool:
    return user.get("role") == UserRole.ADMIN.value


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class QuestionReportService:
    def __init__(self, data_store):
        self.store = data_store

    async def _quiz_question(self, user, quiz_id: str, question_id: str) -> Tuple[Dict, Dict]:
        quiz = await self.store.get_quiz(quiz_id)
        if not quiz:
            raise LookupError("Quiz not found")
        uid = _uid(user)
        if not (_is_admin(user) or quiz.get("teacher_id") == uid):
            # Same rule as the quiz API: students never see a draft quiz.
            if quiz.get("status") != "published":
                raise LookupError("Quiz not found")
            course = await self.store.get_course(quiz.get("course_id"))
            if not course or uid not in course.get("enrolled_student_ids", []):
                raise PermissionError("You are not in this quiz's course")
        question = next((q for q in quiz.get("questions", []) if q.get("id") == question_id), None)
        if not question:
            raise LookupError("Question not found")
        snapshot = {
            "text": question.get("text", ""),
            "options": list(question.get("options", [])),
            "correct_index": question.get("correct_index"),
            "topic": question.get("topic"),
        }
        context = {
            "reviewer_id": quiz.get("teacher_id"),
            "title": quiz.get("title", ""),
            "course_id": quiz.get("course_id"),
        }
        return snapshot, context

    async def _practice_question(self, user, exam_id: str, question_id: str) -> Tuple[Dict, Dict]:
        exam = await self.store.get_exam(exam_id)
        if not exam:
            raise LookupError("Practice test not found")
        if not (_is_admin(user) or str(exam.get("user_id")) == _uid(user)):
            raise PermissionError("This practice test is not yours")
        questions = exam.get("questions", [])
        try:
            index = int(question_id)
        except (TypeError, ValueError):
            raise LookupError("Question not found")
        if not 0 <= index < len(questions):
            raise LookupError("Question not found")
        question = questions[index]
        snapshot = {
            "text": question.get("question") or "",
            "options": list(question.get("options", [])),
            "correct_answer": question.get("correct_answer"),
            "topic": exam.get("topic"),
        }
        # No reviewer: the AI wrote it, so admins review it.
        context = {"reviewer_id": None, "title": exam.get("topic", ""), "course_id": None}
        return snapshot, context

    async def create(self, user: Dict[str, Any], fields: Dict[str, Any]) -> Tuple[Dict[str, Any], bool]:
        """Returns (report, created). created is False when an open report already existed."""
        source = fields.get("source")
        reason = fields.get("reason")
        comment = (fields.get("comment") or "").strip()
        source_id = str(fields.get("source_id") or "")
        question_id = str(fields.get("question_id") if fields.get("question_id") is not None else "")
        if not _ID_RE.match(source_id) or not _ID_RE.match(question_id):
            raise ValueError("Invalid question reference")
        if source not in SOURCES:
            raise ValueError("source must be 'practice' or 'quiz'")
        if reason not in REASONS:
            raise ValueError("Choose a reason")
        if len(comment) > MAX_COMMENT:
            raise ValueError(f"Comment can be at most {MAX_COMMENT} characters")
        if reason == "other" and not comment:
            raise ValueError("Please say what is wrong")

        if source == "quiz":
            snapshot, context = await self._quiz_question(user, source_id, question_id)
        else:
            snapshot, context = await self._practice_question(user, source_id, question_id)

        uid = _uid(user)
        existing = await self.store.list_question_reports({
            "reporter_id": uid, "source": source, "source_id": source_id,
            "question_id": question_id, "status": "open",
        }, limit=1)
        if existing:
            return self._public(existing[0], user), False

        report_id = generate_uuid("qr_")
        report = await self.store.add_question_report(report_id, {
            "source": source,
            "source_id": source_id,
            "question_id": question_id,
            "question": snapshot,
            "source_title": context["title"],
            "course_id": context["course_id"],
            "reviewer_id": context["reviewer_id"],
            "reporter_id": uid,
            "reporter_name": user.get("name") or user.get("full_name") or user.get("email", ""),
            "reason": reason,
            "comment": comment,
            "status": "open",
            "resolution_note": "",
            "reported_at": _now(),
        })
        return self._public(report, user), True

    async def list(self, user: Dict[str, Any], status: Optional[str] = None) -> List[Dict[str, Any]]:
        if status is not None and status not in STATUSES:
            raise ValueError("Unknown status")
        filters: Dict[str, Any] = {"status": status} if status else {}
        uid = _uid(user)
        if _is_admin(user):
            reports = await self.store.list_question_reports(filters)
        elif user.get("role") == UserRole.TEACHER.value:
            reports = await self.store.list_question_reports({**filters, "reviewer_id": uid})
        else:
            reports = await self.store.list_question_reports({**filters, "reporter_id": uid})
        return [self._public(r, user) for r in reports]

    async def update(self, user: Dict[str, Any], report_id: str, status: str, note: str = "") -> Dict[str, Any]:
        if status not in STATUSES:
            raise ValueError("Unknown status")
        note = (note or "").strip()
        if len(note) > MAX_COMMENT:
            raise ValueError(f"Note can be at most {MAX_COMMENT} characters")
        report = await self.store.get_question_report(report_id)
        if not report:
            raise LookupError("Report not found")
        if not (_is_admin(user) or (report.get("reviewer_id") and report["reviewer_id"] == _uid(user))):
            raise PermissionError("Only the quiz's teacher or an admin can review this report")
        updated = await self.store.update_question_report(report_id, {
            "status": status,
            "resolution_note": note,
            "reviewed_by": _uid(user),
            "reviewed_at": _now(),
        })
        return self._public(updated, user)

    @staticmethod
    def _public(report: Dict[str, Any], viewer: Dict[str, Any]) -> Dict[str, Any]:
        out = {k: v for k, v in report.items() if k != "_id"}
        is_reviewer = _is_admin(viewer) or (
            report.get("reviewer_id") and report["reviewer_id"] == _uid(viewer)
        )
        if not is_reviewer and isinstance(out.get("question"), dict):
            out["question"] = {
                k: v for k, v in out["question"].items() if k not in ANSWER_KEYS
            }
        return out
