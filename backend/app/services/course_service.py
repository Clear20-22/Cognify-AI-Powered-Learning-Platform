import io
import uuid
from datetime import datetime
from typing import Optional
from zipfile import BadZipFile

import pdfplumber
from pdfminer.pdfdocument import PDFPasswordIncorrect
from pptx import Presentation
from pptx.exc import PackageNotFoundError
from pdfplumber.utils.exceptions import PdfminerException

from app.db.base import IDataStore


# Search, duplicate-code checks and enrolment lookups scan every course, not just
# the newest 100 (the data store default).
COURSE_SCAN_LIMIT = 100_000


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
        courses = await self.data_store.list_courses(limit=COURSE_SCAN_LIMIT)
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

    async def get_enrolled_course_ids(self, student_id: str) -> list[str]:
        courses = await self.data_store.list_courses(limit=COURSE_SCAN_LIMIT)
        return [
            course["id"]
            for course in courses
            if student_id in course.get("enrolled_student_ids", [])
        ]

    async def update_course(self, course_id: str, updates: dict):
        return await self.data_store.update_course(course_id, updates)

    async def delete_course(self, course_id: str):
        course = await self.data_store.get_course(course_id)
        if not course:
            return False
        for material in course.get("materials", []):
            storage_id = material.get("storage_id")
            if storage_id:
                await self.data_store.delete_course_material_file(storage_id)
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

    async def add_material(self, course_id: str, owner_id: str, filename: str, content: bytes):
        course = await self.data_store.get_course(course_id)
        if not course:
            return None

        text = ""
        lower_name = filename.lower()
        if lower_name.endswith(".pdf"):
            try:
                with pdfplumber.open(io.BytesIO(content)) as pdf:
                    text = "\n".join(page.extract_text() or "" for page in pdf.pages)
            except (PdfminerException, PDFPasswordIncorrect, ValueError, OSError) as exc:
                raise ValueError("Invalid or corrupted PDF file") from exc
        elif lower_name.endswith(".pptx"):
            try:
                presentation = Presentation(io.BytesIO(content))
                for slide in presentation.slides:
                    for shape in slide.shapes:
                        if hasattr(shape, "text"):
                            text += shape.text + "\n"
            except (BadZipFile, PackageNotFoundError, KeyError, ValueError, OSError) as exc:
                raise ValueError("Invalid or corrupted PPTX file") from exc
        else:
            raise ValueError("Only PDF and PPTX lecture materials are supported")

        material_id = f"material_{uuid.uuid4().hex}"
        content_type = (
            "application/pdf"
            if lower_name.endswith(".pdf")
            else "application/vnd.openxmlformats-officedocument.presentationml.presentation"
        )
        storage_id = await self.data_store.store_course_material_file(
            material_id, filename, content_type, content
        )
        material = {
            "id": material_id,
            "filename": filename,
            "file_type": "pdf" if lower_name.endswith(".pdf") else "pptx",
            "content_type": content_type,
            "size": len(content),
            "extracted_text": text[:100000],
            "uploaded_by": owner_id,
            "uploaded_at": datetime.now().isoformat(),
            "storage_id": storage_id,
        }
        materials = list(course.get("materials", []))
        materials.append(material)
        updated_course = await self.data_store.update_course(course_id, {"materials": materials})
        if not updated_course:
            await self.data_store.delete_course_material_file(storage_id)
            return None
        return material

    async def get_material_file(self, course_id: str, material_id: str):
        course = await self.data_store.get_course(course_id)
        if not course:
            return None
        material = next(
            (item for item in course.get("materials", []) if item.get("id") == material_id),
            None,
        )
        if not material or not material.get("storage_id"):
            return None
        content = await self.data_store.get_course_material_file(material["storage_id"])
        if content is None:
            return None
        return {"metadata": material, "content": content}

    async def delete_material(self, course_id: str, material_id: str):
        course = await self.data_store.get_course(course_id)
        if not course:
            return None
        existing = next(
            (item for item in course.get("materials", []) if item.get("id") == material_id),
            None,
        )
        if existing is None:
            return False
        storage_id = existing.get("storage_id")
        if storage_id:
            await self.data_store.delete_course_material_file(storage_id)
        materials = [m for m in course.get("materials", []) if m.get("id") != material_id]
        await self.data_store.update_course(course_id, {"materials": materials})
        return True
