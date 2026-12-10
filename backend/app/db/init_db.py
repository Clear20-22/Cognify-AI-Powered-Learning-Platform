"""
In-Memory Data Store
Fallback storage implementing IDataStore contract when MongoDB is unavailable.
"""

import uuid
from typing import Dict, List, Optional, Any
from datetime import datetime
from app.db.base import IDataStore


class InMemoryDataStore(IDataStore):
    """Full-featured in-memory datastore implementing IDataStore."""
    
    def __init__(self):
        self.users: Dict[str, Dict[str, Any]] = {}
        self.chats: Dict[str, Dict[str, Any]] = {}
        self.exams: Dict[str, Dict[str, Any]] = {}
        self.notes: Dict[str, Dict[str, Any]] = {}
        self.courses: Dict[str, Dict[str, Any]] = {}
        self.course_material_files: Dict[str, bytes] = {}
        self.assignments: Dict[str, Dict[str, Any]] = {}
        self.classrooms: Dict[str, Dict[str, Any]] = {}
        self.classroom_announcements: Dict[str, Dict[str, Any]] = {}
        self.submissions: Dict[str, Dict[str, Any]] = {}
        self.files: Dict[str, Dict[str, Any]] = {}
        self.payments: Dict[str, Dict[str, Any]] = {}

        self.ai_usage: Dict[str, Dict[str, Any]] = {}
        self.documents: Dict[str, Dict[str, Any]] = {}
        self.document_files: Dict[str, bytes] = {}
        self.document_quiz_attempts: List[Dict[str, Any]] = []


        self.quizzes: Dict[str, Dict[str, Any]] = {}
        self.quiz_attempts: Dict[str, Dict[str, Any]] = {}
        self.question_reports: Dict[str, Dict[str, Any]] = {}

        self.read_states: Dict[str, Dict[str, Any]] = {}
    # User methods
    async def add_user(self, user_id: str, user_data: Dict[str, Any]) -> Dict[str, Any]:
        user_data["id"] = user_id
        user_data["created_at"] = datetime.now().isoformat()
        self.users[user_id] = user_data
        return user_data
    
    async def get_user(self, user_id: str) -> Optional[Dict[str, Any]]:
        return self.users.get(user_id)
    
    async def get_user_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        for user in self.users.values():
            if user.get("email") == email:
                return user
        return None

    async def update_user(self, user_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if user_id in self.users:
            self.users[user_id].update(updates)
            self.users[user_id]["updated_at"] = datetime.now().isoformat()
            return self.users[user_id]
        return None

    async def list_users(self, limit: int = 100) -> List[Dict[str, Any]]:
        return sorted(
            self.users.values(),
            key=lambda x: x.get("created_at", ""),
            reverse=True
        )[:limit]

    # Course methods (ARIK — FR-CRS)
    async def add_course(self, course_id: str, course_data: Dict[str, Any]) -> Dict[str, Any]:
        course_data["id"] = course_id
        course_data.setdefault("created_at", datetime.now().isoformat())
        course_data.setdefault("updated_at", datetime.now().isoformat())
        self.courses[course_id] = course_data
        return course_data

    async def get_course(self, course_id: str) -> Optional[Dict[str, Any]]:
        return self.courses.get(course_id)

    async def list_courses(self, limit: int = 100) -> List[Dict[str, Any]]:
        return sorted(
            self.courses.values(),
            key=lambda x: x.get("created_at", ""),
            reverse=True
        )[:limit]

    async def update_course(self, course_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if course_id in self.courses:
            self.courses[course_id].update(updates)
            self.courses[course_id]["updated_at"] = datetime.now().isoformat()
            return self.courses[course_id]
        return None

    async def delete_course(self, course_id: str) -> bool:
        if course_id in self.courses:
            del self.courses[course_id]
            return True
        return False

    async def store_course_material_file(
        self, material_id: str, filename: str, content_type: str, content: bytes
    ) -> str:
        self.course_material_files[material_id] = content
        return material_id

    async def get_course_material_file(self, file_id: str) -> Optional[bytes]:
        return self.course_material_files.get(file_id)

    async def delete_course_material_file(self, file_id: str) -> bool:
        return self.course_material_files.pop(file_id, None) is not None

    # Chat methods
    async def add_chat(self, chat_id: str, chat_data: Dict[str, Any]) -> Dict[str, Any]:
        chat_data["id"] = chat_id
        chat_data["created_at"] = datetime.now().isoformat()
        self.chats[chat_id] = chat_data
        return chat_data
    
    async def get_chat(self, chat_id: str) -> Optional[Dict[str, Any]]:
        return self.chats.get(chat_id)
    
    async def get_user_chats(self, user_id: str) -> List[Dict[str, Any]]:
        return [
            chat for chat in self.chats.values()
            if chat.get("user_id") == user_id
        ]

    async def delete_chats_by_user(self, user_id: str) -> int:
        doomed = [chat_id for chat_id, chat in self.chats.items() if chat.get("user_id") == user_id]
        for chat_id in doomed:
            del self.chats[chat_id]
        return len(doomed)

    async def update_chat(self, chat_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if chat_id in self.chats:
            self.chats[chat_id].update(updates)
            self.chats[chat_id]["updated_at"] = datetime.now().isoformat()
            return self.chats[chat_id]
        return None
    
    # Exam methods
    async def add_exam(self, exam_id: str, exam_data: Dict[str, Any]) -> Dict[str, Any]:
        exam_data["id"] = exam_id
        exam_data["created_at"] = datetime.now().isoformat()
        self.exams[exam_id] = exam_data
        return exam_data
    
    async def get_exam(self, exam_id: str) -> Optional[Dict[str, Any]]:
        return self.exams.get(exam_id)

    async def get_user_exams(self, user_id: str) -> List[Dict[str, Any]]:
        return [
            exam for exam in self.exams.values()
            if exam.get("user_id") == user_id
        ]
    
    async def update_exam(self, exam_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if exam_id in self.exams:
            self.exams[exam_id].update(updates)
            self.exams[exam_id]["updated_at"] = datetime.now().isoformat()
            return self.exams[exam_id]
        return None

    async def delete_exam(self, exam_id: str) -> bool:
        if exam_id in self.exams:
            del self.exams[exam_id]
            return True
        return False
    
    # Note methods
    async def add_note(self, note_id: str, note_data: Dict[str, Any]) -> Dict[str, Any]:
        note_data["id"] = note_id
        note_data["created_at"] = datetime.now().isoformat()
        note_data["updated_at"] = datetime.now().isoformat()
        self.notes[note_id] = note_data
        return note_data
    
    async def get_note(self, note_id: str) -> Optional[Dict[str, Any]]:
        return self.notes.get(note_id)
    
    async def get_user_notes(self, user_id: str, limit: int = 100) -> List[Dict[str, Any]]:
        user_notes = [
            note for note in self.notes.values()
            if note.get("user_id") == user_id
        ]
        return sorted(
            user_notes,
            key=lambda x: x.get("created_at", ""),
            reverse=True
        )[:limit]
    
    async def update_note(self, note_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if note_id in self.notes:
            self.notes[note_id].update(updates)
            self.notes[note_id]["updated_at"] = datetime.now().isoformat()
            return self.notes[note_id]
        return None
    
    async def delete_note(self, note_id: str) -> bool:
        if note_id in self.notes:
            del self.notes[note_id]
            return True
        return False

    # Assignment methods
    @staticmethod
    def _matches(item: Dict[str, Any], filters: Dict[str, Any]) -> bool:
        return all(item.get(key) == value for key, value in filters.items())

    async def add_assignment(self, assignment_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        data["id"] = assignment_id
        data["created_at"] = datetime.now().isoformat()
        self.assignments[assignment_id] = data
        return data

    async def get_assignment(self, assignment_id: str) -> Optional[Dict[str, Any]]:
        return self.assignments.get(assignment_id)

    async def list_assignments(self, filters: Dict[str, Any], limit: int = 500) -> List[Dict[str, Any]]:
        matching = [a for a in self.assignments.values() if self._matches(a, filters)]
        return sorted(matching, key=lambda x: x.get("created_at", ""), reverse=True)[:limit]

    async def update_assignment(self, assignment_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if assignment_id in self.assignments:
            self.assignments[assignment_id].update(updates)
            self.assignments[assignment_id]["updated_at"] = datetime.now().isoformat()
            return self.assignments[assignment_id]
        return None

    async def delete_assignment(self, assignment_id: str) -> bool:
        return self.assignments.pop(assignment_id, None) is not None

    # Classroom methods
    async def add_classroom(self, classroom_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        data["id"] = classroom_id
        data["created_at"] = datetime.now().isoformat()
        self.classrooms[classroom_id] = data
        return data

    async def get_classroom(self, classroom_id: str) -> Optional[Dict[str, Any]]:
        return self.classrooms.get(classroom_id)

    async def list_classrooms(self, filters: Dict[str, Any], limit: int = 500) -> List[Dict[str, Any]]:
        matching = [c for c in self.classrooms.values() if self._matches(c, filters)]
        return sorted(matching, key=lambda x: x.get("created_at", ""), reverse=True)[:limit]

    async def add_classroom_student(self, classroom_id: str, student_id: str) -> Optional[Dict[str, Any]]:
        classroom = self.classrooms.get(classroom_id)
        if classroom is not None and student_id not in classroom["student_ids"]:
            classroom["student_ids"].append(student_id)
        return classroom

    async def remove_classroom_student(self, classroom_id: str, student_id: str) -> Optional[Dict[str, Any]]:
        classroom = self.classrooms.get(classroom_id)
        if classroom is not None and student_id in classroom.get("student_ids", []):
            classroom["student_ids"].remove(student_id)
        return classroom

    async def add_classroom_announcement(self, announcement_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        data["id"] = announcement_id
        data["created_at"] = datetime.now().isoformat()
        self.classroom_announcements[announcement_id] = data
        return data

    async def list_classroom_announcements(self, classroom_id: str, limit: int = 500) -> List[Dict[str, Any]]:
        matching = [
            announcement for announcement in self.classroom_announcements.values()
            if announcement.get("classroom_id") == classroom_id
        ]
        return sorted(
            matching, key=lambda announcement: announcement.get("created_at", ""), reverse=True
        )[:limit]

    # Submission methods
    async def save_submission(self, submission_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        data["id"] = submission_id
        self.submissions[submission_id] = data
        return data

    async def get_submission(self, submission_id: str) -> Optional[Dict[str, Any]]:
        return self.submissions.get(submission_id)

    async def list_submissions(self, filters: Dict[str, Any], limit: int = 1000) -> List[Dict[str, Any]]:
        matching = [s for s in self.submissions.values() if self._matches(s, filters)]
        return sorted(matching, key=lambda x: x.get("submitted_at", ""), reverse=True)[:limit]

    async def update_submission(self, submission_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if submission_id in self.submissions:
            self.submissions[submission_id].update(updates)
            self.submissions[submission_id]["updated_at"] = datetime.now().isoformat()
            return self.submissions[submission_id]
        return None

    async def delete_submissions(self, filters: Dict[str, Any]) -> int:
        doomed = [sid for sid, s in self.submissions.items() if self._matches(s, filters)]
        for sid in doomed:
            del self.submissions[sid]
        return len(doomed)

    # File storage
    async def store_file(self, file_id: str, filename: str, content_type: str, data: bytes) -> None:
        self.files[file_id] = {"filename": filename, "content_type": content_type, "data": data}

    async def get_file(self, file_id: str) -> Optional[Dict[str, Any]]:
        return self.files.get(file_id)

    async def delete_file(self, file_id: str) -> bool:
        return self.files.pop(file_id, None) is not None

    # Payment methods (ARIK — R1)
    async def add_payment(self, payment_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        data["id"] = payment_id
        data["_id"] = payment_id
        data["created_at"] = datetime.now().isoformat()
        self.payments[payment_id] = data
        return data

    async def get_payment(self, payment_id: str) -> Optional[Dict[str, Any]]:
        return self.payments.get(payment_id)

    async def update_payment(self, payment_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        payment = self.payments.get(payment_id)
        if payment is None:
            return None
        payment.update(updates)
        payment["updated_at"] = datetime.now().isoformat()
        return payment

    async def transition_payment(
        self, payment_id: str, expected_statuses: List[str], updates: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        payment = self.payments.get(payment_id)
        if payment is None:
            return None
        if payment.get("status") in expected_statuses:
            payment.update(updates)
            payment["updated_at"] = datetime.now().isoformat()
        return payment

    # AI usage (SOJIB - S4)
    async def add_ai_usage(
        self, user_id: str, day: str, feature: str, tokens_in: int, tokens_out: int
    ) -> None:
        rec = self.ai_usage.setdefault(
            f"{user_id}:{day}",
            {"user_id": user_id, "day": day, "requests": 0, "tokens_in": 0,
             "tokens_out": 0, "by_feature": {}},
        )
        rec["requests"] += 1
        rec["tokens_in"] += tokens_in
        rec["tokens_out"] += tokens_out
        rec["by_feature"][feature] = rec["by_feature"].get(feature, 0) + 1

    async def get_ai_usage(self, user_id: str, day: str) -> Dict[str, Any]:
        return dict(self.ai_usage.get(f"{user_id}:{day}", {}))

    async def list_ai_usage(self, user_id: str) -> List[Dict[str, Any]]:
        return [
            dict(record) for key, record in self.ai_usage.items()
            if record.get("user_id") == user_id
        ]

    async def delete_ai_usage_by_user(self, user_id: str) -> int:
        doomed = [
            key for key, record in self.ai_usage.items()
            if record.get("user_id") == user_id
        ]
        for key in doomed:
            del self.ai_usage[key]
        return len(doomed)

    # Documents (SOJIB - issue #12)
    async def add_document(self, data: Dict[str, Any]) -> Dict[str, Any]:
        self.documents[data["id"]] = dict(data)
        return data

    async def get_document(self, doc_id: str, user_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        doc = self.documents.get(doc_id)
        if doc is None or (user_id is not None and doc.get("user_id") != user_id):
            return None
        return dict(doc)

    async def list_documents(self, user_id: str, limit: int = 100) -> List[Dict[str, Any]]:
        mine = [dict(d) for d in self.documents.values() if d.get("user_id") == user_id]
        mine.sort(key=lambda d: d.get("created_at") or "", reverse=True)
        return mine[:limit]

    async def update_document(self, doc_id: str, updates: Dict[str, Any]) -> None:
        doc = self.documents.get(doc_id)
        if doc is None:
            return
        for key, value in updates.items():
            *parents, leaf = key.split(".")
            target = doc
            for part in parents:
                if not isinstance(target.get(part), dict):
                    target[part] = {}
                target = target[part]
            target[leaf] = value

    async def delete_document(self, doc_id: str, user_id: str) -> bool:
        doc = self.documents.get(doc_id)
        if doc is None or doc.get("user_id") != user_id:
            return False
        del self.documents[doc_id]
        return True

    async def store_document_file(self, filename: str, data: bytes, metadata: Dict[str, Any]) -> str:
        file_id = f"docfile_{uuid.uuid4().hex}"
        self.document_files[file_id] = bytes(data)
        return file_id

    async def read_document_file(self, file_id: str) -> Optional[bytes]:
        return self.document_files.get(file_id)

    async def delete_document_file(self, file_id: str) -> bool:
        return self.document_files.pop(file_id, None) is not None

    async def add_document_quiz_attempt(self, data: Dict[str, Any]) -> None:
        self.document_quiz_attempts.append(dict(data))

    async def get_latest_document_quiz_attempt(self, doc_id: str, user_id: str) -> Optional[Dict[str, Any]]:
        mine = [a for a in self.document_quiz_attempts if a.get("document_id") == doc_id and a.get("user_id") == user_id]
        if not mine:
            return None
        return dict(max(mine, key=lambda a: a.get("created_at") or ""))

    async def list_document_quiz_attempts(self, user_id: str) -> List[Dict[str, Any]]:
        return [dict(a) for a in self.document_quiz_attempts if a.get("user_id") == user_id]

    async def delete_document_quiz_attempts_by_user(self, user_id: str) -> int:
        before = len(self.document_quiz_attempts)
        self.document_quiz_attempts[:] = [
            attempt for attempt in self.document_quiz_attempts
            if attempt.get("user_id") != user_id
        ]
        return before - len(self.document_quiz_attempts)

    # Teacher quiz methods (MIM — FR-QZ)
    async def add_quiz(self, quiz_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        data["id"] = quiz_id
        data["created_at"] = datetime.now().isoformat()
        self.quizzes[quiz_id] = data
        return data

    async def get_quiz(self, quiz_id: str) -> Optional[Dict[str, Any]]:
        return self.quizzes.get(quiz_id)

    async def list_quizzes(self, filters: Dict[str, Any], limit: int = 500) -> List[Dict[str, Any]]:
        matching = [q for q in self.quizzes.values() if self._matches(q, filters)]
        return sorted(matching, key=lambda x: x.get("created_at", ""), reverse=True)[:limit]

    async def update_quiz(self, quiz_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if quiz_id in self.quizzes:
            self.quizzes[quiz_id].update(updates)
            self.quizzes[quiz_id]["updated_at"] = datetime.now().isoformat()
            return self.quizzes[quiz_id]
        return None

    async def delete_quiz(self, quiz_id: str) -> bool:
        return self.quizzes.pop(quiz_id, None) is not None

    async def add_quiz_attempt(self, attempt_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        data["id"] = attempt_id
        data["created_at"] = datetime.now().isoformat()
        self.quiz_attempts[attempt_id] = data
        return data

    async def get_quiz_attempt(self, attempt_id: str) -> Optional[Dict[str, Any]]:
        return self.quiz_attempts.get(attempt_id)

    async def list_quiz_attempts(self, filters: Dict[str, Any], limit: int = 5000) -> List[Dict[str, Any]]:
        matching = [a for a in self.quiz_attempts.values() if self._matches(a, filters)]
        return sorted(matching, key=lambda x: x.get("created_at", ""), reverse=True)[:limit]

    async def update_quiz_attempt(self, attempt_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if attempt_id in self.quiz_attempts:
            self.quiz_attempts[attempt_id].update(updates)
            self.quiz_attempts[attempt_id]["updated_at"] = datetime.now().isoformat()
            return self.quiz_attempts[attempt_id]
        return None

    async def delete_quiz_attempts(self, filters: Dict[str, Any]) -> int:
        doomed = [aid for aid, a in self.quiz_attempts.items() if self._matches(a, filters)]
        for aid in doomed:
            del self.quiz_attempts[aid]
        return len(doomed)

    # "Report a wrong question" (MIM — M6)
    async def add_question_report(self, report_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        data["id"] = report_id
        data["created_at"] = datetime.now().isoformat()
        self.question_reports[report_id] = data
        return data

    async def get_question_report(self, report_id: str) -> Optional[Dict[str, Any]]:
        return self.question_reports.get(report_id)

    async def list_question_reports(self, filters: Dict[str, Any], limit: int = 500) -> List[Dict[str, Any]]:
        matching = [r for r in self.question_reports.values() if self._matches(r, filters)]
        return sorted(matching, key=lambda x: x.get("created_at", ""), reverse=True)[:limit]

    async def update_question_report(self, report_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if report_id in self.question_reports:
            self.question_reports[report_id].update(updates)
            self.question_reports[report_id]["updated_at"] = datetime.now().isoformat()
            return self.question_reports[report_id]
        return None

    # Unread-badge read state (MIM — M5)
    async def get_read_state(self, user_id: str) -> Optional[Dict[str, Any]]:
        return self.read_states.get(user_id)

    async def save_read_state(self, user_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        doc = {**data, "user_id": user_id, "id": user_id, "updated_at": datetime.now().isoformat()}
        self.read_states[user_id] = doc
        return doc
