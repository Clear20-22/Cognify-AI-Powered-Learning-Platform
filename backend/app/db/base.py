"""
Database Base Classes & Interface Definitions
Base repository pattern and data access layer
"""

from abc import ABC, abstractmethod
from typing import Optional, List, Dict, Any
from datetime import datetime
import logging
from bson import ObjectId
from gridfs.errors import NoFile
from motor.motor_asyncio import AsyncIOMotorGridFSBucket

logger = logging.getLogger(__name__)


class IDataStore(ABC):
    """Abstract Interface contract for all DataStores (MongoDB, In-Memory, etc.)."""

    # User methods
    @abstractmethod
    async def add_user(self, user_id: str, user_data: Dict[str, Any]) -> Dict[str, Any]: ...

    @abstractmethod
    async def get_user(self, user_id: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    async def get_user_by_email(self, email: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    async def update_user(self, user_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    async def list_users(self, limit: int = 100) -> List[Dict[str, Any]]: ...

    # Course methods (ARIK — FR-CRS)
    @abstractmethod
    async def add_course(self, course_id: str, course_data: Dict[str, Any]) -> Dict[str, Any]: ...

    @abstractmethod
    async def get_course(self, course_id: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    async def list_courses(self, limit: int = 100) -> List[Dict[str, Any]]: ...

    @abstractmethod
    async def update_course(self, course_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    async def delete_course(self, course_id: str) -> bool: ...

    @abstractmethod
    async def store_course_material_file(
        self, material_id: str, filename: str, content_type: str, content: bytes
    ) -> str: ...

    @abstractmethod
    async def get_course_material_file(self, file_id: str) -> Optional[bytes]: ...

    @abstractmethod
    async def delete_course_material_file(self, file_id: str) -> bool: ...

    # Chat methods
    @abstractmethod
    async def add_chat(self, chat_id: str, chat_data: Dict[str, Any]) -> Dict[str, Any]: ...

    @abstractmethod
    async def get_chat(self, chat_id: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    async def get_user_chats(self, user_id: str) -> List[Dict[str, Any]]: ...

    @abstractmethod
    async def delete_chats_by_user(self, user_id: str) -> int: ...

    @abstractmethod
    async def update_chat(self, chat_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]: ...

    # Exam methods
    @abstractmethod
    async def add_exam(self, exam_id: str, exam_data: Dict[str, Any]) -> Dict[str, Any]: ...

    @abstractmethod
    async def get_exam(self, exam_id: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    async def get_user_exams(self, user_id: str) -> List[Dict[str, Any]]: ...

    @abstractmethod
    async def update_exam(self, exam_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    async def delete_exam(self, exam_id: str) -> bool: ...

    # Note methods
    @abstractmethod
    async def add_note(self, note_id: str, note_data: Dict[str, Any]) -> Dict[str, Any]: ...

    @abstractmethod
    async def get_note(self, note_id: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    async def get_user_notes(self, user_id: str, limit: int = 100) -> List[Dict[str, Any]]: ...

    @abstractmethod
    async def update_note(self, note_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    async def delete_note(self, note_id: str) -> bool: ...

    # Assignment methods
    @abstractmethod
    async def add_assignment(self, assignment_id: str, data: Dict[str, Any]) -> Dict[str, Any]: ...

    @abstractmethod
    async def get_assignment(self, assignment_id: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    async def list_assignments(self, filters: Dict[str, Any], limit: int = 500) -> List[Dict[str, Any]]: ...

    @abstractmethod
    async def update_assignment(self, assignment_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    async def delete_assignment(self, assignment_id: str) -> bool: ...

    # Classroom methods
    @abstractmethod
    async def add_classroom(self, classroom_id: str, data: Dict[str, Any]) -> Dict[str, Any]: ...

    @abstractmethod
    async def get_classroom(self, classroom_id: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    async def list_classrooms(self, filters: Dict[str, Any], limit: int = 500) -> List[Dict[str, Any]]: ...

    @abstractmethod
    async def add_classroom_student(self, classroom_id: str, student_id: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    async def remove_classroom_student(self, classroom_id: str, student_id: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    async def add_classroom_announcement(self, announcement_id: str, data: Dict[str, Any]) -> Dict[str, Any]: ...

    @abstractmethod
    async def list_classroom_announcements(self, classroom_id: str, limit: int = 500) -> List[Dict[str, Any]]: ...

    # Submission methods (one submission per student per assignment)
    @abstractmethod
    async def save_submission(self, submission_id: str, data: Dict[str, Any]) -> Dict[str, Any]: ...

    @abstractmethod
    async def get_submission(self, submission_id: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    async def list_submissions(self, filters: Dict[str, Any], limit: int = 1000) -> List[Dict[str, Any]]: ...

    @abstractmethod
    async def update_submission(self, submission_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    async def delete_submissions(self, filters: Dict[str, Any]) -> int: ...

    # Binary file storage (assignment attachments and submission files)
    @abstractmethod
    async def store_file(self, file_id: str, filename: str, content_type: str, data: bytes) -> None: ...

    @abstractmethod
    async def get_file(self, file_id: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    async def delete_file(self, file_id: str) -> bool: ...

    # Payment methods (ARIK — R1)
    @abstractmethod
    async def add_payment(self, payment_id: str, data: Dict[str, Any]) -> Dict[str, Any]: ...

    @abstractmethod
    async def get_payment(self, payment_id: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    async def update_payment(self, payment_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    async def transition_payment(
        self, payment_id: str, expected_statuses: List[str], updates: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]: ...

    # AI usage (SOJIB - S4): one counter record per user per UTC day
    @abstractmethod
    async def add_ai_usage(
        self, user_id: str, day: str, feature: str, tokens_in: int, tokens_out: int
    ) -> None: ...

    @abstractmethod
    async def get_ai_usage(self, user_id: str, day: str) -> Dict[str, Any]: ...

    @abstractmethod
    async def list_ai_usage(self, user_id: str) -> List[Dict[str, Any]]: ...

    @abstractmethod
    async def delete_ai_usage_by_user(self, user_id: str) -> int: ...

    # Documents (SOJIB - issue #12): records, file bytes and quiz attempts that work on
    # every store, so the documents module does not need MongoDB/GridFS directly
    @abstractmethod
    async def add_document(self, data: Dict[str, Any]) -> Dict[str, Any]: ...

    @abstractmethod
    async def get_document(self, doc_id: str, user_id: Optional[str] = None) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    async def list_documents(self, user_id: str, limit: int = 100) -> List[Dict[str, Any]]: ...

    @abstractmethod
    async def update_document(self, doc_id: str, updates: Dict[str, Any]) -> None:
        """Set fields on a document; keys may be dotted ("metadata.error")."""

    @abstractmethod
    async def delete_document(self, doc_id: str, user_id: str) -> bool: ...

    @abstractmethod
    async def store_document_file(self, filename: str, data: bytes, metadata: Dict[str, Any]) -> str:
        """Save the uploaded file's bytes; returns the id to keep on the document record."""

    @abstractmethod
    async def read_document_file(self, file_id: str) -> Optional[bytes]: ...

    @abstractmethod
    async def delete_document_file(self, file_id: str) -> bool: ...

    @abstractmethod
    async def add_document_quiz_attempt(self, data: Dict[str, Any]) -> None: ...

    @abstractmethod
    async def get_latest_document_quiz_attempt(self, doc_id: str, user_id: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    async def list_document_quiz_attempts(self, user_id: str) -> List[Dict[str, Any]]: ...

    @abstractmethod
    async def delete_document_quiz_attempts_by_user(self, user_id: str) -> int: ...

    # Teacher quiz methods (MIM — FR-QZ)
    @abstractmethod
    async def add_quiz(self, quiz_id: str, data: Dict[str, Any]) -> Dict[str, Any]: ...

    @abstractmethod
    async def get_quiz(self, quiz_id: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    async def list_quizzes(self, filters: Dict[str, Any], limit: int = 500) -> List[Dict[str, Any]]: ...

    @abstractmethod
    async def update_quiz(self, quiz_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    async def delete_quiz(self, quiz_id: str) -> bool: ...

    @abstractmethod
    async def add_quiz_attempt(self, attempt_id: str, data: Dict[str, Any]) -> Dict[str, Any]: ...

    @abstractmethod
    async def get_quiz_attempt(self, attempt_id: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    async def list_quiz_attempts(self, filters: Dict[str, Any], limit: int = 5000) -> List[Dict[str, Any]]: ...

    @abstractmethod
    async def update_quiz_attempt(self, attempt_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    async def delete_quiz_attempts(self, filters: Dict[str, Any]) -> int: ...

    # "Report a wrong question" (MIM — M6)
    @abstractmethod
    async def add_question_report(self, report_id: str, data: Dict[str, Any]) -> Dict[str, Any]: ...

    @abstractmethod
    async def get_question_report(self, report_id: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    async def list_question_reports(self, filters: Dict[str, Any], limit: int = 500) -> List[Dict[str, Any]]: ...

    @abstractmethod
    async def update_question_report(self, report_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]: ...

    # Unread-badge read state, one record per user (MIM — M5)
    @abstractmethod
    async def get_read_state(self, user_id: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    async def save_read_state(self, user_id: str, data: Dict[str, Any]) -> Dict[str, Any]: ...


class BaseRepository:
    """Base repository for data access operations"""
    
    def __init__(self, db):
        self.db = db
    
    async def create(self, collection: str, document_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        data["_id"] = document_id
        data["id"] = document_id
        data["created_at"] = datetime.now().isoformat()
        await self.db[collection].insert_one(data)
        return data
    
    async def get_by_id(self, collection: str, document_id: str) -> Optional[Dict[str, Any]]:
        return await self.db[collection].find_one({"_id": document_id})
    
    async def update(self, collection: str, document_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        updates["updated_at"] = datetime.now().isoformat()
        await self.db[collection].update_one(
            {"_id": document_id},
            {"$set": updates}
        )
        return await self.get_by_id(collection, document_id)
    
    async def delete(self, collection: str, document_id: str) -> bool:
        result = await self.db[collection].delete_one({"_id": document_id})
        return result.deleted_count > 0
    
    async def list(self, collection: str, filters: Dict[str, Any] = None, limit: int = 100) -> List[Dict[str, Any]]:
        filters = filters or {}
        cursor = self.db[collection].find(filters).sort("created_at", -1).limit(limit)
        return await cursor.to_list(length=limit)


class MongoDataStore(BaseRepository, IDataStore):
    """MongoDB data store implementing IDataStore interface."""
    
    def __init__(self, db):
        super().__init__(db)
        self.users = db.users
        self.chats = db.chats
        self.exams = db.exams
        self.notes = db.notes
        self.documents = db.documents
        self.fs = AsyncIOMotorGridFSBucket(db)
    
    async def add_user(self, user_id: str, user_data: Dict) -> Dict:
        return await self.create("users", user_id, user_data)
    
    async def get_user(self, user_id: str) -> Optional[Dict]:
        return await self.get_by_id("users", user_id)
    
    async def get_user_by_email(self, email: str) -> Optional[Dict]:
        return await self.users.find_one({"email": email})

    async def update_user(self, user_id: str, updates: Dict) -> Optional[Dict]:
        return await self.update("users", user_id, updates)

    async def list_users(self, limit: int = 100) -> List[Dict]:
        return await self.list("users", {}, limit)

    # Course methods (ARIK — FR-CRS)
    async def add_course(self, course_id: str, course_data: Dict) -> Dict:
        return await self.create("courses", course_id, course_data)

    async def get_course(self, course_id: str) -> Optional[Dict]:
        return await self.get_by_id("courses", course_id)

    async def list_courses(self, limit: int = 100) -> List[Dict]:
        return await self.list("courses", {}, limit)

    async def update_course(self, course_id: str, updates: Dict) -> Optional[Dict]:
        return await self.update("courses", course_id, updates)

    async def delete_course(self, course_id: str) -> bool:
        return await self.delete("courses", course_id)

    async def store_course_material_file(
        self, material_id: str, filename: str, content_type: str, content: bytes
    ) -> str:
        file_id = await self.fs.upload_from_stream(
            filename,
            content,
            metadata={"material_id": material_id, "content_type": content_type},
        )
        return str(file_id)

    async def get_course_material_file(self, file_id: str) -> Optional[bytes]:
        if not ObjectId.is_valid(file_id):
            return None
        try:
            stream = await self.fs.open_download_stream(ObjectId(file_id))
        except NoFile:
            return None
        return await stream.read()

    async def delete_course_material_file(self, file_id: str) -> bool:
        if not ObjectId.is_valid(file_id):
            return False
        try:
            await self.fs.delete(ObjectId(file_id))
        except NoFile:
            return False
        return True

    async def add_chat(self, chat_id: str, chat_data: Dict) -> Dict:
        return await self.create("chats", chat_id, chat_data)
    
    async def get_chat(self, chat_id: str) -> Optional[Dict]:
        return await self.get_by_id("chats", chat_id)
    
    async def get_user_chats(self, user_id: str) -> List[Dict]:
        return await self.list("chats", {"user_id": user_id})

    async def delete_chats_by_user(self, user_id: str) -> int:
        result = await self.db["chats"].delete_many({"user_id": user_id})
        return result.deleted_count
    
    async def update_chat(self, chat_id: str, updates: Dict) -> Optional[Dict]:
        return await self.update("chats", chat_id, updates)
    
    async def add_exam(self, exam_id: str, exam_data: Dict) -> Dict:
        return await self.create("exams", exam_id, exam_data)
    
    async def get_exam(self, exam_id: str) -> Optional[Dict]:
        return await self.get_by_id("exams", exam_id)
    
    async def update_exam(self, exam_id: str, updates: Dict) -> Optional[Dict]:
        return await self.update("exams", exam_id, updates)
    
    async def get_user_exams(self, user_id: str) -> List[Dict]:
        return await self.list("exams", {"user_id": user_id})
    
    async def delete_exam(self, exam_id: str) -> bool:
        return await self.delete("exams", exam_id)
    
    async def add_note(self, note_id: str, note_data: Dict) -> Dict:
        return await self.create("notes", note_id, note_data)
    
    async def get_note(self, note_id: str) -> Optional[Dict]:
        return await self.get_by_id("notes", note_id)
    
    async def get_user_notes(self, user_id: str, limit: int = 100) -> List[Dict]:
        return await self.list("notes", {"user_id": user_id}, limit)
    
    async def update_note(self, note_id: str, updates: Dict) -> Optional[Dict]:
        return await self.update("notes", note_id, updates)
    
    async def delete_note(self, note_id: str) -> bool:
        return await self.delete("notes", note_id)

    async def add_assignment(self, assignment_id: str, data: Dict) -> Dict:
        return await self.create("assignments", assignment_id, data)

    async def get_assignment(self, assignment_id: str) -> Optional[Dict]:
        return await self.get_by_id("assignments", assignment_id)

    async def list_assignments(self, filters: Dict, limit: int = 500) -> List[Dict]:
        return await self.list("assignments", filters, limit)

    async def update_assignment(self, assignment_id: str, updates: Dict) -> Optional[Dict]:
        return await self.update("assignments", assignment_id, updates)

    async def delete_assignment(self, assignment_id: str) -> bool:
        return await self.delete("assignments", assignment_id)

    async def add_classroom(self, classroom_id: str, data: Dict) -> Dict:
        return await self.create("classrooms", classroom_id, data)

    async def get_classroom(self, classroom_id: str) -> Optional[Dict]:
        return await self.get_by_id("classrooms", classroom_id)

    async def list_classrooms(self, filters: Dict, limit: int = 500) -> List[Dict]:
        return await self.list("classrooms", filters, limit)

    async def add_classroom_student(self, classroom_id: str, student_id: str) -> Optional[Dict]:
        await self.db["classrooms"].update_one(
            {"_id": classroom_id},
            {"$addToSet": {"student_ids": student_id}}
        )
        return await self.get_classroom(classroom_id)

    async def remove_classroom_student(self, classroom_id: str, student_id: str) -> Optional[Dict]:
        await self.db["classrooms"].update_one(
            {"_id": classroom_id},
            {"$pull": {"student_ids": student_id}}
        )
        return await self.get_classroom(classroom_id)

    async def add_classroom_announcement(self, announcement_id: str, data: Dict) -> Dict:
        return await self.create("classroom_announcements", announcement_id, data)

    async def list_classroom_announcements(self, classroom_id: str, limit: int = 500) -> List[Dict]:
        return await self.list("classroom_announcements", {"classroom_id": classroom_id}, limit)

    async def save_submission(self, submission_id: str, data: Dict) -> Dict:
        data["_id"] = submission_id
        data["id"] = submission_id
        await self.db["submissions"].replace_one({"_id": submission_id}, data, upsert=True)
        return data

    async def get_submission(self, submission_id: str) -> Optional[Dict]:
        return await self.get_by_id("submissions", submission_id)

    async def list_submissions(self, filters: Dict, limit: int = 1000) -> List[Dict]:
        cursor = self.db["submissions"].find(filters).sort("submitted_at", -1).limit(limit)
        return await cursor.to_list(length=limit)

    async def update_submission(self, submission_id: str, updates: Dict) -> Optional[Dict]:
        return await self.update("submissions", submission_id, updates)

    async def delete_submissions(self, filters: Dict) -> int:
        result = await self.db["submissions"].delete_many(filters)
        return result.deleted_count

    async def store_file(self, file_id: str, filename: str, content_type: str, data: bytes) -> None:
        await self.fs.upload_from_stream_with_id(
            file_id, filename, data, metadata={"content_type": content_type}
        )

    async def get_file(self, file_id: str) -> Optional[Dict]:
        try:
            grid_out = await self.fs.open_download_stream(file_id)
        except Exception:
            return None
        return {
            "filename": grid_out.filename,
            "content_type": (grid_out.metadata or {}).get("content_type", "application/octet-stream"),
            "data": await grid_out.read(),
        }

    async def delete_file(self, file_id: str) -> bool:
        try:
            await self.fs.delete(file_id)
            return True
        except Exception:
            return False

    # Payment methods (ARIK — R1)
    async def add_payment(self, payment_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        return await self.create("payments", payment_id, data)

    async def get_payment(self, payment_id: str) -> Optional[Dict[str, Any]]:
        return await self.get_by_id("payments", payment_id)

    async def update_payment(self, payment_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        return await self.update("payments", payment_id, updates)

    async def transition_payment(
        self, payment_id: str, expected_statuses: List[str], updates: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        updates["updated_at"] = datetime.now().isoformat()
        await self.db["payments"].update_one(
            {"_id": payment_id, "status": {"$in": expected_statuses}},
            {"$set": updates},
        )
        return await self.get_payment(payment_id)

    async def add_ai_usage(
        self, user_id: str, day: str, feature: str, tokens_in: int, tokens_out: int
    ) -> None:
        await self.db.ai_usage.update_one(
            {"_id": f"{user_id}:{day}"},
            {
                "$inc": {
                    "requests": 1,
                    "tokens_in": tokens_in,
                    "tokens_out": tokens_out,
                    f"by_feature.{feature}": 1,
                },
                "$setOnInsert": {"user_id": user_id, "day": day},
            },
            upsert=True,
        )

    async def get_ai_usage(self, user_id: str, day: str) -> Dict[str, Any]:
        doc = await self.db.ai_usage.find_one({"_id": f"{user_id}:{day}"})
        return dict(doc) if doc else {}

    async def list_ai_usage(self, user_id: str) -> List[Dict[str, Any]]:
        cursor = self.db.ai_usage.find({"user_id": user_id}).sort("day", -1)
        return await cursor.to_list(length=5000)

    async def delete_ai_usage_by_user(self, user_id: str) -> int:
        result = await self.db.ai_usage.delete_many({"user_id": user_id})
        return result.deleted_count

    # Documents (SOJIB - issue #12). Same collections, GridFS ids and record shape as before.
    async def add_document(self, data: Dict[str, Any]) -> Dict[str, Any]:
        await self.db.documents.insert_one(dict(data))
        return data

    async def get_document(self, doc_id: str, user_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        query = {"id": doc_id} if user_id is None else {"id": doc_id, "user_id": user_id}
        return await self.db.documents.find_one(query)

    async def list_documents(self, user_id: str, limit: int = 100) -> List[Dict[str, Any]]:
        cursor = self.db.documents.find({"user_id": user_id}).sort("created_at", -1)
        return await cursor.to_list(length=limit)

    async def update_document(self, doc_id: str, updates: Dict[str, Any]) -> None:
        await self.db.documents.update_one({"id": doc_id}, {"$set": updates})

    async def delete_document(self, doc_id: str, user_id: str) -> bool:
        result = await self.db.documents.delete_one({"id": doc_id, "user_id": user_id})
        return result.deleted_count > 0

    async def store_document_file(self, filename: str, data: bytes, metadata: Dict[str, Any]) -> str:
        file_id = await self.fs.upload_from_stream(filename=filename, source=data, metadata=metadata)
        return str(file_id)

    async def read_document_file(self, file_id: str) -> Optional[bytes]:
        try:
            grid_out = await self.fs.open_download_stream(ObjectId(file_id))
            return await grid_out.read()
        except Exception:
            return None

    async def delete_document_file(self, file_id: str) -> bool:
        try:
            await self.fs.delete(ObjectId(file_id))
            return True
        except Exception:
            return False

    async def add_document_quiz_attempt(self, data: Dict[str, Any]) -> None:
        await self.db.quiz_attempts.insert_one(dict(data))

    async def get_latest_document_quiz_attempt(self, doc_id: str, user_id: str) -> Optional[Dict[str, Any]]:
        return await self.db.quiz_attempts.find_one(
            {"document_id": doc_id, "user_id": user_id}, sort=[("created_at", -1)]
        )

    async def list_document_quiz_attempts(self, user_id: str) -> List[Dict[str, Any]]:
        cursor = self.db.quiz_attempts.find({"user_id": user_id}).sort("created_at", -1)
        return await cursor.to_list(length=5000)

    async def delete_document_quiz_attempts_by_user(self, user_id: str) -> int:
        result = await self.db.quiz_attempts.delete_many({"user_id": user_id})
        return result.deleted_count

    # Teacher quiz methods (MIM — FR-QZ). "course_quiz_attempts" is separate from the
    # document "quiz_attempts" collection used by documents.py.
    async def add_quiz(self, quiz_id: str, data: Dict) -> Dict:
        return await self.create("course_quizzes", quiz_id, data)

    async def get_quiz(self, quiz_id: str) -> Optional[Dict]:
        return await self.get_by_id("course_quizzes", quiz_id)

    async def list_quizzes(self, filters: Dict, limit: int = 500) -> List[Dict]:
        return await self.list("course_quizzes", filters, limit)

    async def update_quiz(self, quiz_id: str, updates: Dict) -> Optional[Dict]:
        return await self.update("course_quizzes", quiz_id, updates)

    async def delete_quiz(self, quiz_id: str) -> bool:
        return await self.delete("course_quizzes", quiz_id)

    async def add_quiz_attempt(self, attempt_id: str, data: Dict) -> Dict:
        return await self.create("course_quiz_attempts", attempt_id, data)

    async def get_quiz_attempt(self, attempt_id: str) -> Optional[Dict]:
        return await self.get_by_id("course_quiz_attempts", attempt_id)

    async def list_quiz_attempts(self, filters: Dict, limit: int = 5000) -> List[Dict]:
        return await self.list("course_quiz_attempts", filters, limit)

    async def update_quiz_attempt(self, attempt_id: str, updates: Dict) -> Optional[Dict]:
        return await self.update("course_quiz_attempts", attempt_id, updates)

    async def delete_quiz_attempts(self, filters: Dict) -> int:
        result = await self.db["course_quiz_attempts"].delete_many(filters)
        return result.deleted_count

    # "Report a wrong question" (MIM — M6)
    async def add_question_report(self, report_id: str, data: Dict) -> Dict:
        return await self.create("question_reports", report_id, data)

    async def get_question_report(self, report_id: str) -> Optional[Dict]:
        return await self.get_by_id("question_reports", report_id)

    async def list_question_reports(self, filters: Dict, limit: int = 500) -> List[Dict]:
        return await self.list("question_reports", filters, limit)

    async def update_question_report(self, report_id: str, updates: Dict) -> Optional[Dict]:
        return await self.update("question_reports", report_id, updates)

    # Unread-badge read state (MIM — M5): one document per user, _id = user id.
    async def get_read_state(self, user_id: str) -> Optional[Dict]:
        return await self.get_by_id("read_states", user_id)

    async def save_read_state(self, user_id: str, data: Dict) -> Dict:
        doc = {**data, "user_id": user_id, "updated_at": datetime.now().isoformat()}
        await self.db["read_states"].update_one({"_id": user_id}, {"$set": doc}, upsert=True)
        return {**doc, "id": user_id}
