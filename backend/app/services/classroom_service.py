"""Classroom creation and student enrollment."""

import asyncio
import secrets
from typing import Any, Dict, List

from app.core.utils import generate_uuid
from app.db.base import MongoDataStore
from app.models.user import UserRole

JOIN_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _user_id(user: Dict[str, Any]) -> str:
    return str(user.get("id") or user.get("_id"))


def _response(classroom: Dict[str, Any]) -> Dict[str, Any]:
    result = {key: value for key, value in classroom.items() if key not in {"_id", "student_ids"}}
    result["student_count"] = len(classroom.get("student_ids", []))
    return result


class ClassroomService:
    def __init__(self, data_store: MongoDataStore):
        self.data_store = data_store

    async def create(self, teacher: Dict[str, Any], fields: Dict[str, Any]) -> Dict[str, Any]:
        for _ in range(5):
            join_code = "".join(secrets.choice(JOIN_CODE_ALPHABET) for _ in range(6))
            if not await self.data_store.list_classrooms({"join_code": join_code}, limit=1):
                break
        else:
            raise RuntimeError("Could not generate a unique classroom join code")

        classroom_id = f"cls_{generate_uuid()}"
        classroom = await self.data_store.add_classroom(classroom_id, {
            **fields,
            "teacher_id": _user_id(teacher),
            "teacher_name": teacher.get("full_name", ""),
            "join_code": join_code,
            "student_ids": [],
        })
        return _response(classroom)

    async def list_for_user(self, user: Dict[str, Any]) -> List[Dict[str, Any]]:
        user_id = _user_id(user)
        classrooms = await self.data_store.list_classrooms({})
        classrooms = [
            classroom for classroom in classrooms
            if classroom.get("teacher_id") == user_id
            or user_id in classroom.get("student_ids", [])
            or user.get("role") == UserRole.ADMIN.value
        ]
        return [_response(classroom) for classroom in classrooms]

    async def join(self, student: Dict[str, Any], join_code: str) -> Dict[str, Any]:
        classrooms = await self.data_store.list_classrooms({"join_code": join_code}, limit=1)
        if not classrooms:
            raise LookupError("Classroom join code not found")
        classroom = classrooms[0]
        student_id = _user_id(student)
        already_joined = student_id in classroom.get("student_ids", [])
        if not already_joined:
            classroom = await self.data_store.add_classroom_student(classroom["id"], student_id)
        return {"classroom": _response(classroom), "already_joined": already_joined}

    async def _get_accessible_classroom(
        self, user: Dict[str, Any], classroom_id: str
    ) -> Dict[str, Any]:
        classroom = await self.data_store.get_classroom(classroom_id)
        if not classroom:
            raise LookupError("Classroom not found")
        is_admin = user.get("role") == UserRole.ADMIN.value
        is_teacher = classroom.get("teacher_id") == _user_id(user)
        is_member = _user_id(user) in classroom.get("student_ids", [])
        if not (is_admin or is_teacher or is_member):
            raise PermissionError("You do not have access to this classroom")
        return classroom

    async def list_announcements(
        self, user: Dict[str, Any], classroom_id: str
    ) -> List[Dict[str, Any]]:
        await self._get_accessible_classroom(user, classroom_id)
        return await self.data_store.list_classroom_announcements(classroom_id)

    async def create_announcement(
        self, user: Dict[str, Any], classroom_id: str, fields: Dict[str, Any]
    ) -> Dict[str, Any]:
        classroom = await self._get_accessible_classroom(user, classroom_id)
        is_admin = user.get("role") == UserRole.ADMIN.value
        if not is_admin and classroom.get("teacher_id") != _user_id(user):
            raise PermissionError("Only this classroom's teacher can post announcements")
        announcement_id = f"ann_{generate_uuid()}"
        return await self.data_store.add_classroom_announcement(announcement_id, {
            **fields,
            "classroom_id": classroom_id,
            "teacher_id": _user_id(user),
            "teacher_name": user.get("full_name", ""),
        })

    async def list_people(
        self, user: Dict[str, Any], classroom_id: str
    ) -> Dict[str, List[Dict[str, str]]]:
        classroom = await self._get_accessible_classroom(user, classroom_id)
        teacher_id = classroom.get("teacher_id", "")
        teacher = await self.data_store.get_user(teacher_id) if teacher_id else None
        student_ids = [
            student_id for student_id in classroom.get("student_ids", [])
            if student_id != teacher_id
        ]
        students = await asyncio.gather(
            *(self.data_store.get_user(student_id) for student_id in student_ids)
        )

        teachers = []
        if teacher_id:
            teachers.append({
                "id": teacher_id,
                "full_name": (teacher or {}).get("full_name") or classroom.get("teacher_name") or "Teacher",
            })

        classmates = [
            {"id": student_id, "full_name": student.get("full_name") or "Student"}
            for student_id, student in zip(student_ids, students)
            if student
        ]
        return {"teachers": teachers, "students": classmates}
