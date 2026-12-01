import io
import uuid
from datetime import datetime
from typing import Optional

import pdfplumber
from pptx import Presentation

from app.db.base import IDataStore


class CourseService:
    def __init__(self, data_store: IDataStore):
        self.data_store = data_store

    async def create_course(self, title: str, code: str, description: str, owner_id: str):
        course_id = f"course_{uuid.uuid4().hex}"
        now = datetime.now().isoformat()
        course = {
            "id": course_id,
            "title": title,
            "code": code.upper(),
            "description": description,
            "owner_id": owner_id,
            "enrolled_student_ids": [],
            "materials": [],
            "created_at": now,
            "updated_at": now,
        }
        return await self.data_store.add_course(course_id, course)

    async def get_course(self, course_id: str):
        return await self.data_store.get_course(course_id)

    async def list_courses(self, search: Optional[str] = None, owner_id: Optional[str] = None):
        courses = await self.data_store.list_courses()
        if owner_id:
            courses = [course for course in courses if course.get("owner_id") == owner_id]
        if search:
            query = search.lower()
            courses = [
                course for course in courses
                if query in str(course.get("title", "")).lower()
                or query in str(course.get("code", "")).lower()
            ]
        return courses

    async def update_course(self, course_id: str, updates: dict):
        return await self.data_store.update_course(course_id, updates)

    async def delete_course(self, course_id: str):
        return await self.data_store.delete_course(course_id)

    async def enroll(self, course_id: str, student_id: str):
        course = await self.data_store.get_course(course_id)
        if not course:
            return None
        student_ids = list(course.get("enrolled_student_ids", []))
        if student_id not in student_ids:
            student_ids.append(student_id)
            await self.data_store.update_course(course_id, {"enrolled_student_ids": student_ids})
        return await self.data_store.get_course(course_id)

    async def unenroll(self, course_id: str, student_id: str):
        course = await self.data_store.get_course(course_id)
        if not course:
            return None
        student_ids = [sid for sid in course.get("enrolled_student_ids", []) if sid != student_id]
        await self.data_store.update_course(course_id, {"enrolled_student_ids": student_ids})
        return await self.data_store.get_course(course_id)

    async def get_students(self, course_id: str):
        course = await self.data_store.get_course(course_id)
        if not course:
            return None
        students = []
        for student_id in course.get("enrolled_student_ids", []):
            student = await self.data_store.get_user(student_id)
            if student:
                students.append({
                    "id": student_id,
                    "full_name": student.get("full_name", ""),
                    "email": student.get("email", ""),
                })
        return students

    async def remove_student(self, course_id: str, student_id: str):
        return await self.unenroll(course_id, student_id)

    async def add_material(self, course_id: str, owner_id: str, filename: str, content_type: str, content: bytes):
        course = await self.data_store.get_course(course_id)
        if not course:
            return None

        text = ""
        lower_name = filename.lower()
        if lower_name.endswith(".pdf"):
            with pdfplumber.open(io.BytesIO(content)) as pdf:
                text = "\n".join(page.extract_text() or "" for page in pdf.pages)
        elif lower_name.endswith(".pptx"):
            presentation = Presentation(io.BytesIO(content))
            for slide in presentation.slides:
                for shape in slide.shapes:
                    if hasattr(shape, "text"):
                        text += shape.text + "\n"
        else:
            raise ValueError("Only PDF and PPTX lecture materials are supported")

        material = {
            "id": f"material_{uuid.uuid4().hex}",
            "filename": filename,
            "file_type": "pdf" if lower_name.endswith(".pdf") else "pptx",
            "size": len(content),
            "extracted_text": text[:100000],
            "uploaded_by": owner_id,
            "uploaded_at": datetime.now().isoformat(),
        }
        materials = list(course.get("materials", []))
        materials.append(material)
        await self.data_store.update_course(course_id, {"materials": materials})
        return material

    async def delete_material(self, course_id: str, material_id: str):
        course = await self.data_store.get_course(course_id)
        if not course:
            return None
        materials = [m for m in course.get("materials", []) if m.get("id") != material_id]
        if len(materials) == len(course.get("materials", [])):
            return False
        await self.data_store.update_course(course_id, {"materials": materials})
        return True
