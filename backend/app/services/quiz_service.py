"""
Teacher Quiz Service (MIM — FR-QZ-01..09, FR-ANL-03/04)

Rules
- A teacher creates a quiz for a course they own (admins: any course). Questions are MCQs with
  2–6 options and one correct answer, each tagged with a topic and a difficulty.
- Publishing sets a start/end window. Only students enrolled in the course see it, and only
  while it is published. Questions can change until the first attempt exists.
- A student starts an attempt inside the window. The attempt gets its own question/option order
  (when shuffling is on) and an `expires_at` = min(start + duration, window end).
  The client counts down and auto-submits at `expires_at`; the server also finalises any attempt
  left open past `expires_at` + a short grace period, grading the answers saved so far.
- Correct answers are shown to a student only after the quiz window has closed, so they cannot
  be passed on to classmates who are still taking it. Score and topic breakdown are shown at once.

The course is read only through the data-store contract (`get_course`, `list_courses`).
"""

import random
from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional, Tuple

from app.core.utils import generate_uuid
from app.db.base import IDataStore
from app.models.user import UserRole

# Answers that reach the server this long after expires_at are not accepted (network slack).
GRACE_SECONDS = 30
# FR-ANL-04: a weak area is a topic under 60% accuracy with at least 5 answers.
WEAK_THRESHOLD_PERCENT = 60.0
WEAK_MIN_ANSWERS = 5

# Fields that may still change after students have attempted the quiz.
EDITABLE_AFTER_ATTEMPTS = {"title", "description", "max_attempts"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat()


def _parse(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _uid(user: Dict[str, Any]) -> str:
    return str(user.get("id") or user.get("_id"))


def _is_admin(user: Dict[str, Any]) -> bool:
    return user.get("role") == UserRole.ADMIN.value


def _is_student(user: Dict[str, Any]) -> bool:
    return user.get("role") == UserRole.STUDENT.value


def _percent(correct: int, total: int) -> float:
    return round(correct * 100.0 / total, 1) if total else 0.0


def topic_scores(pairs: Iterable[Tuple[str, bool]]) -> List[Dict[str, Any]]:
    """Group (topic, is_correct) pairs into per-topic correct/total/accuracy.

    Topics are matched case-insensitively; the first spelling seen is the one shown.
    Sorted weakest first, then by topic name.
    """
    groups: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
    for topic, is_correct in pairs:
        name = (topic or "General").strip() or "General"
        group = groups.setdefault(name.lower(), {"topic": name, "correct": 0, "total": 0})
        group["total"] += 1
        group["correct"] += 1 if is_correct else 0
    scores = [
        {**group, "accuracy": _percent(group["correct"], group["total"])}
        for group in groups.values()
    ]
    return sorted(scores, key=lambda s: (s["accuracy"], s["topic"].lower()))


def weak_areas(scores: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """FR-ANL-04: topics under 60% accuracy with at least 5 answers."""
    return [
        score for score in scores
        if score["total"] >= WEAK_MIN_ANSWERS and score["accuracy"] < WEAK_THRESHOLD_PERCENT
    ]


class QuizService:
    def __init__(self, data_store: IDataStore):
        self.data_store = data_store

    # ------------------------------------------------------------------ helpers

    async def _course(self, course_id: str) -> Dict[str, Any]:
        course = await self.data_store.get_course(course_id)
        if not course:
            raise LookupError("Course not found")
        return course

    async def _quiz(self, quiz_id: str) -> Dict[str, Any]:
        quiz = await self.data_store.get_quiz(quiz_id)
        if not quiz:
            raise LookupError("Quiz not found")
        return quiz

    @staticmethod
    def _can_manage(quiz_or_course: Dict[str, Any], user: Dict[str, Any], owner_key: str) -> bool:
        return _is_admin(user) or quiz_or_course.get(owner_key) == _uid(user)

    async def _managed_quiz(self, user: Dict[str, Any], quiz_id: str) -> Dict[str, Any]:
        quiz = await self._quiz(quiz_id)
        if not self._can_manage(quiz, user, "teacher_id"):
            raise PermissionError("Only the quiz's teacher can do this")
        return quiz

    async def _enrolled_course_ids(self, user_id: str) -> List[str]:
        courses = await self.data_store.list_courses(limit=10000)
        return [c["id"] for c in courses if user_id in c.get("enrolled_student_ids", [])]

    async def _visible_quiz(self, user: Dict[str, Any], quiz_id: str) -> Dict[str, Any]:
        """A quiz the user may see: its teacher/admin, or an enrolled student once published."""
        quiz = await self._quiz(quiz_id)
        if self._can_manage(quiz, user, "teacher_id"):
            return quiz
        if quiz.get("status") != "published":
            raise LookupError("Quiz not found")
        course = await self.data_store.get_course(quiz["course_id"])
        if not course or _uid(user) not in course.get("enrolled_student_ids", []):
            raise PermissionError("Enroll in this course to take its quizzes")
        return quiz

    @staticmethod
    def window_status(quiz: Dict[str, Any], now: Optional[datetime] = None) -> str:
        if quiz.get("status") != "published":
            return "draft"
        now = now or _now()
        if now < _parse(quiz["start_at"]):
            return "upcoming"
        if now >= _parse(quiz["end_at"]):
            return "closed"
        return "open"

    @staticmethod
    def _build_questions(questions: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        built = []
        for question in questions:
            difficulty = question.get("difficulty", "medium")
            built.append({
                "id": f"qq_{generate_uuid()}",
                "text": question["text"],
                "options": list(question["options"]),
                "correct_index": question["correct_index"],
                "topic": question["topic"],
                "difficulty": getattr(difficulty, "value", difficulty),
                "explanation": question.get("explanation", ""),
            })
        return built

    async def _quiz_response(
        self, quiz: Dict[str, Any], user: Dict[str, Any], course: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        questions = quiz.get("questions", [])
        topics = list(OrderedDict((q["topic"].lower(), q["topic"]) for q in questions).values())
        result = {
            key: quiz.get(key) for key in (
                "id", "course_id", "teacher_id", "title", "description", "duration_minutes",
                "max_attempts", "shuffle_questions", "shuffle_options", "status",
                "start_at", "end_at", "created_at", "updated_at",
            )
        }
        if course is None:
            course = await self.data_store.get_course(quiz["course_id"])
        result.update({
            "description": quiz.get("description", ""),
            "course_title": (course or {}).get("title", ""),
            "window_status": self.window_status(quiz),
            "question_count": len(questions),
            "topics": topics,
        })

        attempts = await self._refreshed_attempts({"quiz_id": quiz["id"]})
        if self._can_manage(quiz, user, "teacher_id"):
            submitted = [a for a in attempts if a["status"] == "submitted"]
            result.update({
                "questions": questions,
                "attempt_count": len(submitted),
                "student_count": len({a["student_id"] for a in submitted}),
                "average_percent": (
                    round(sum(a["percent"] for a in submitted) / len(submitted), 1)
                    if submitted else None
                ),
            })
        else:
            mine = [a for a in attempts if a["student_id"] == _uid(user)]
            submitted = [a for a in mine if a["status"] == "submitted"]
            in_progress = next((a for a in mine if a["status"] == "in_progress"), None)
            result.update({
                "attempts_used": len(mine),
                "attempts_left": max(quiz["max_attempts"] - len(mine), 0),
                "in_progress_attempt_id": in_progress["id"] if in_progress else None,
                "best_percent": max((a["percent"] for a in submitted), default=None),
            })
        return result

    # ------------------------------------------------------------------ quizzes (teacher)

    async def create(self, user: Dict[str, Any], fields: Dict[str, Any]) -> Dict[str, Any]:
        """FR-QZ-01/02: a draft quiz for a course the teacher owns."""
        course = await self._course(fields["course_id"])
        if not self._can_manage(course, user, "owner_id"):
            raise PermissionError("You can only create quizzes for your own courses")
        quiz_id = f"quiz_{generate_uuid()}"
        quiz = await self.data_store.add_quiz(quiz_id, {
            "course_id": course["id"],
            "teacher_id": course["owner_id"] if _is_admin(user) else _uid(user),
            "title": fields["title"],
            "description": fields.get("description", ""),
            "duration_minutes": fields["duration_minutes"],
            "max_attempts": fields["max_attempts"],
            "shuffle_questions": fields["shuffle_questions"],
            "shuffle_options": fields["shuffle_options"],
            "questions": self._build_questions(fields.get("questions", [])),
            "status": "draft",
            "start_at": None,
            "end_at": None,
        })
        return await self._quiz_response(quiz, user, course)

    async def update(self, user: Dict[str, Any], quiz_id: str, fields: Dict[str, Any]) -> Dict[str, Any]:
        quiz = await self._managed_quiz(user, quiz_id)
        updates = {key: value for key, value in fields.items() if value is not None}
        if not updates:
            return await self._quiz_response(quiz, user)
        has_attempts = bool(await self.data_store.list_quiz_attempts({"quiz_id": quiz_id}, limit=1))
        if has_attempts and set(updates) - EDITABLE_AFTER_ATTEMPTS:
            raise ValueError(
                "Students have already attempted this quiz; only the title, description "
                "and max attempts can change now"
            )
        if "questions" in updates:
            updates["questions"] = self._build_questions(updates["questions"])
            if not updates["questions"] and quiz.get("status") == "published":
                raise ValueError("A published quiz needs at least one question")
        quiz = await self.data_store.update_quiz(quiz_id, updates)
        return await self._quiz_response(quiz, user)

    async def publish(
        self, user: Dict[str, Any], quiz_id: str, start_at: datetime, end_at: datetime
    ) -> Dict[str, Any]:
        """FR-QZ-03: open the quiz to enrolled students between start_at and end_at.

        Calling it again on a published quiz changes the window (e.g. to extend it).
        """
        quiz = await self._managed_quiz(user, quiz_id)
        if not quiz.get("questions"):
            raise ValueError("Add at least one question before publishing")
        quiz = await self.data_store.update_quiz(quiz_id, {
            "status": "published",
            "start_at": _iso(start_at),
            "end_at": _iso(end_at),
            "published_at": quiz.get("published_at") or _iso(_now()),
        })
        return await self._quiz_response(quiz, user)

    async def delete(self, user: Dict[str, Any], quiz_id: str) -> None:
        await self._managed_quiz(user, quiz_id)
        await self.data_store.delete_quiz_attempts({"quiz_id": quiz_id})
        await self.data_store.delete_quiz(quiz_id)

    async def get(self, user: Dict[str, Any], quiz_id: str) -> Dict[str, Any]:
        quiz = await self._visible_quiz(user, quiz_id)
        return await self._quiz_response(quiz, user)

    async def list_for_user(
        self, user: Dict[str, Any], course_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Teachers: their own quizzes (admins: all). Students: published quizzes of their courses."""
        filters: Dict[str, Any] = {"course_id": course_id} if course_id else {}
        if _is_student(user):
            course_ids = set(await self._enrolled_course_ids(_uid(user)))
            quizzes = [
                quiz for quiz in await self.data_store.list_quizzes({**filters, "status": "published"})
                if quiz["course_id"] in course_ids
            ]
        else:
            if not _is_admin(user):
                filters["teacher_id"] = _uid(user)
            quizzes = await self.data_store.list_quizzes(filters)
        return [await self._quiz_response(quiz, user) for quiz in quizzes]

    # ------------------------------------------------------------------ attempts (student)

    async def start_attempt(self, user: Dict[str, Any], quiz_id: str) -> Dict[str, Any]:
        """Start (or resume) an attempt. FR-QZ-03 window, FR-QZ-05 shuffling, FR-QZ-07 limit."""
        if not _is_student(user):
            raise PermissionError("Only students take quizzes")
        quiz = await self._visible_quiz(user, quiz_id)
        status = self.window_status(quiz)
        if status == "upcoming":
            raise ValueError("This quiz has not started yet")
        if status == "closed":
            raise ValueError("This quiz is closed")

        mine = await self._refreshed_attempts({"quiz_id": quiz_id, "student_id": _uid(user)})
        in_progress = next((a for a in mine if a["status"] == "in_progress"), None)
        if in_progress:
            return self._attempt_response(in_progress, quiz, user)
        if len(mine) >= quiz["max_attempts"]:
            raise ValueError("You have used all your attempts for this quiz")

        now = _now()
        questions = quiz["questions"]
        order = [q["id"] for q in questions]
        if quiz.get("shuffle_questions"):
            random.shuffle(order)
        option_orders = {}
        for q in questions:
            permutation = list(range(len(q["options"])))
            if quiz.get("shuffle_options"):
                random.shuffle(permutation)
            option_orders[q["id"]] = permutation
        expires_at = min(now + timedelta(minutes=quiz["duration_minutes"]), _parse(quiz["end_at"]))

        attempt = await self.data_store.add_quiz_attempt(f"qat_{generate_uuid()}", {
            "quiz_id": quiz_id,
            "course_id": quiz["course_id"],
            "student_id": _uid(user),
            "student_name": user.get("full_name", ""),
            "status": "in_progress",
            "started_at": _iso(now),
            "expires_at": _iso(expires_at),
            "question_order": order,
            "option_orders": option_orders,
            # A copy of the questions, so grading and analytics never depend on later edits.
            "questions": questions,
            "answers": {},
            "submitted_at": None,
            "auto_submitted": False,
        })
        return self._attempt_response(attempt, quiz, user)

    async def _owned_attempt(self, user: Dict[str, Any], attempt_id: str) -> Dict[str, Any]:
        attempt = await self.data_store.get_quiz_attempt(attempt_id)
        if not attempt or attempt["student_id"] != _uid(user):
            raise LookupError("Attempt not found")
        return await self._refresh(attempt)

    @staticmethod
    def _check_answers(attempt: Dict[str, Any], answers: Dict[str, int]) -> Dict[str, int]:
        options = attempt["option_orders"]
        for question_id, choice in answers.items():
            if question_id not in options:
                raise ValueError("Answer for a question that is not in this quiz")
            if not 0 <= choice < len(options[question_id]):
                raise ValueError("Answer index out of range")
        return answers

    async def save_answers(
        self, user: Dict[str, Any], attempt_id: str, answers: Dict[str, int]
    ) -> Dict[str, Any]:
        """Save progress. After the time is up the attempt is submitted with what was saved."""
        attempt = await self._owned_attempt(user, attempt_id)
        if attempt["status"] == "in_progress" and _now() <= self._deadline(attempt):
            merged = {**attempt.get("answers", {}), **self._check_answers(attempt, answers)}
            attempt = await self.data_store.update_quiz_attempt(attempt_id, {"answers": merged})
        quiz = await self.data_store.get_quiz(attempt["quiz_id"])
        return self._attempt_response(attempt, quiz, user)

    async def submit(
        self, user: Dict[str, Any], attempt_id: str, answers: Dict[str, int]
    ) -> Dict[str, Any]:
        """Grade the attempt. FR-QZ-04: answers that arrive after the time is up are ignored."""
        attempt = await self._owned_attempt(user, attempt_id)
        if attempt["status"] == "in_progress":
            merged = {**attempt.get("answers", {}), **self._check_answers(attempt, answers)}
            attempt = await self._finalize(attempt, merged, auto=_now() >= _parse(attempt["expires_at"]))
        quiz = await self.data_store.get_quiz(attempt["quiz_id"])
        return self._attempt_response(attempt, quiz, user)

    async def get_attempt(self, user: Dict[str, Any], attempt_id: str) -> Dict[str, Any]:
        attempt = await self.data_store.get_quiz_attempt(attempt_id)
        if not attempt:
            raise LookupError("Attempt not found")
        quiz = await self.data_store.get_quiz(attempt["quiz_id"])
        is_teacher = quiz is not None and self._can_manage(quiz, user, "teacher_id")
        if attempt["student_id"] != _uid(user) and not is_teacher:
            raise LookupError("Attempt not found")
        attempt = await self._refresh(attempt)
        return self._attempt_response(attempt, quiz, user)

    async def list_attempts(self, user: Dict[str, Any], quiz_id: str) -> List[Dict[str, Any]]:
        """Teacher: every student's attempts. Student: their own."""
        quiz = await self._visible_quiz(user, quiz_id)
        filters = {"quiz_id": quiz_id}
        if not self._can_manage(quiz, user, "teacher_id"):
            filters["student_id"] = _uid(user)
        attempts = await self._refreshed_attempts(filters)
        return [self._attempt_response(a, quiz, user, with_questions=False) for a in attempts]

    # ------------------------------------------------------------------ grading

    @staticmethod
    def _deadline(attempt: Dict[str, Any]) -> datetime:
        return _parse(attempt["expires_at"]) + timedelta(seconds=GRACE_SECONDS)

    async def _refresh(self, attempt: Dict[str, Any]) -> Dict[str, Any]:
        """FR-QZ-04 on the server: an attempt left open past its time is submitted as saved."""
        if attempt["status"] == "in_progress" and _now() > self._deadline(attempt):
            return await self._finalize(attempt, attempt.get("answers", {}), auto=True)
        return attempt

    async def _refreshed_attempts(self, filters: Dict[str, Any]) -> List[Dict[str, Any]]:
        return [await self._refresh(a) for a in await self.data_store.list_quiz_attempts(filters)]

    async def _finalize(self, attempt: Dict[str, Any], answers: Dict[str, int], auto: bool) -> Dict[str, Any]:
        questions = {q["id"]: q for q in attempt["questions"]}
        pairs = []
        correct = 0
        for question_id in attempt["question_order"]:
            question = questions[question_id]
            shown = answers.get(question_id)
            original = attempt["option_orders"][question_id][shown] if shown is not None else None
            is_correct = original == question["correct_index"]
            correct += 1 if is_correct else 0
            pairs.append((question["topic"], is_correct))
        total = len(attempt["question_order"])
        return await self.data_store.update_quiz_attempt(attempt["id"], {
            "answers": answers,
            "status": "submitted",
            "submitted_at": _iso(_now()),
            "auto_submitted": auto,
            "correct": correct,
            "total": total,
            "percent": _percent(correct, total),
            "topic_scores": topic_scores(pairs),  # FR-QZ-09
        })

    def _attempt_response(
        self,
        attempt: Dict[str, Any],
        quiz: Optional[Dict[str, Any]],
        user: Dict[str, Any],
        with_questions: bool = True,
    ) -> Dict[str, Any]:
        questions = {q["id"]: q for q in attempt["questions"]}
        option_orders = attempt["option_orders"]

        def shown_options(question_id: str) -> List[str]:
            options = questions[question_id]["options"]
            return [options[i] for i in option_orders[question_id]]

        response = {
            key: attempt.get(key) for key in (
                "id", "quiz_id", "student_id", "status", "started_at", "expires_at",
                "submitted_at", "correct", "total", "percent", "topic_scores",
            )
        }
        response.update({
            "quiz_title": (quiz or {}).get("title", ""),
            "student_name": attempt.get("student_name", ""),
            "server_time": _iso(_now()),
            "auto_submitted": bool(attempt.get("auto_submitted")),
            "saved_answers": attempt.get("answers", {}),
        })

        if attempt["status"] == "in_progress":
            if with_questions:
                response["questions"] = [
                    {
                        "id": qid,
                        "text": questions[qid]["text"],
                        "options": shown_options(qid),
                        "topic": questions[qid]["topic"],
                        "difficulty": questions[qid]["difficulty"],
                    }
                    for qid in attempt["question_order"]
                ]
            return response

        is_teacher = quiz is not None and self._can_manage(quiz, user, "teacher_id")
        quiz_closed = quiz is None or self.window_status(quiz) == "closed"
        if with_questions and (is_teacher or quiz_closed):
            answers = attempt.get("answers", {})
            response["results"] = [
                {
                    "id": qid,
                    "text": questions[qid]["text"],
                    "options": shown_options(qid),
                    "topic": questions[qid]["topic"],
                    "difficulty": questions[qid]["difficulty"],
                    "your_index": answers.get(qid),
                    "correct_index": option_orders[qid].index(questions[qid]["correct_index"]),
                    "is_correct": (
                        answers.get(qid) is not None
                        and option_orders[qid][answers[qid]] == questions[qid]["correct_index"]
                    ),
                    "explanation": questions[qid].get("explanation", ""),
                }
                for qid in attempt["question_order"]
            ]
        return response

    # ------------------------------------------------------------------ analytics (FR-ANL-03/04)

    async def topic_analytics(self, user: Dict[str, Any]) -> Dict[str, Any]:
        """Topic-wise accuracy over the student's submitted teacher quizzes and practice tests.

        Practice tests (exams) count every question under the test's topic.
        """
        user_id = _uid(user)
        pairs: List[Tuple[str, bool]] = []

        for attempt in await self._refreshed_attempts({"student_id": user_id}):
            if attempt["status"] != "submitted":
                continue
            questions = {q["id"]: q for q in attempt["questions"]}
            answers = attempt.get("answers", {})
            for qid in attempt["question_order"]:
                shown = answers.get(qid)
                is_correct = (
                    shown is not None
                    and attempt["option_orders"][qid][shown] == questions[qid]["correct_index"]
                )
                pairs.append((questions[qid]["topic"], is_correct))

        for exam in await self.data_store.get_user_exams(user_id):
            if not exam.get("submitted"):
                continue
            for result in exam.get("results") or []:
                pairs.append((exam.get("topic") or "General", bool(result.get("is_correct"))))

        scores = topic_scores(pairs)
        return {
            "topics": sorted(scores, key=lambda s: (-s["total"], s["topic"].lower())),
            "weak_areas": weak_areas(scores),
            "total_answers": len(pairs),
            "weak_threshold_percent": WEAK_THRESHOLD_PERCENT,
            "weak_min_answers": WEAK_MIN_ANSWERS,
        }
