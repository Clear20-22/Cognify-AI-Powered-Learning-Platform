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
