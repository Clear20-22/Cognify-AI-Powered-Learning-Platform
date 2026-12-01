from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, status
from typing import Optional

from app.api.deps import get_data_store, require_role, get_current_active_user
from app.models.user import UserRole
from app.schemas.course import (
    CourseCreateRequest,
    CourseUpdateRequest,
    CourseResponse,
    CourseListResponse,
    CourseStudentResponse,
)
from app.services.course_service import CourseService

router = APIRouter(prefix="/courses")


def get_course_service(data_store=Depends(get_data_store)) -> CourseService:
    return CourseService(data_store)


def course_response(course: dict, user: dict, include_materials: bool = False) -> CourseResponse:
    student_ids = course.get("enrolled_student_ids", [])
    materials = []
    if include_materials:
        materials = [
            {
                key: value for key, value in material.items()
                if key != "extracted_text"
            }
            for material in course.get("materials", [])
        ]
    return CourseResponse(
        id=course["id"],
        title=course["title"],
        code=course["code"],
        description=course.get("description", ""),
        owner_id=course["owner_id"],
        student_count=len(student_ids),
        is_enrolled=user["id"] in student_ids,
        materials=materials,
        created_at=course["created_at"],
        updated_at=course.get("updated_at"),
    )


def owner_or_admin(course: dict, user: dict):
    return course["owner_id"] == user["id"] or user["role"] == "admin"


@router.post("", response_model=CourseResponse, status_code=status.HTTP_201_CREATED)
async def create_course(
    request: CourseCreateRequest,
    user: dict = Depends(require_role(UserRole.TEACHER, UserRole.ADMIN)),
    service: CourseService = Depends(get_course_service),
):
    existing = await service.list_courses(search=request.code)
    if any(course["code"].lower() == request.code.lower() for course in existing):
        raise HTTPException(status_code=400, detail="Course code already exists")
    course = await service.create_course(request.title.strip(), request.code.strip(), request.description.strip(), user["id"])
    return course_response(course, user)


@router.get("", response_model=CourseListResponse)
async def list_courses(
    q: Optional[str] = None,
    owned: bool = False,
    user: dict = Depends(get_current_active_user),
    service: CourseService = Depends(get_course_service),
):
    owner_id = user["id"] if owned else None
    courses = await service.list_courses(search=q, owner_id=owner_id)
    return CourseListResponse(total=len(courses), courses=[course_response(c, user) for c in courses])


@router.get("/{course_id}", response_model=CourseResponse)
async def get_course(
    course_id: str,
    user: dict = Depends(get_current_active_user),
    service: CourseService = Depends(get_course_service),
):
    course = await service.get_course(course_id)
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")
    can_view_materials = owner_or_admin(course, user) or user["id"] in course.get("enrolled_student_ids", [])
    return course_response(course, user, include_materials=can_view_materials)


@router.patch("/{course_id}", response_model=CourseResponse)
async def update_course(
    course_id: str,
    request: CourseUpdateRequest,
    user: dict = Depends(require_role(UserRole.TEACHER, UserRole.ADMIN)),
    service: CourseService = Depends(get_course_service),
):
    course = await service.get_course(course_id)
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")
    if not owner_or_admin(course, user):
        raise HTTPException(status_code=403, detail="Only the course owner can edit this course")
    updates = request.model_dump(exclude_unset=True)
    if "code" in updates:
        updates["code"] = updates["code"].upper()
    course = await service.update_course(course_id, updates)
    return course_response(course, user)


@router.delete("/{course_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_course(
    course_id: str,
    user: dict = Depends(require_role(UserRole.TEACHER, UserRole.ADMIN)),
    service: CourseService = Depends(get_course_service),
):
    course = await service.get_course(course_id)
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")
    if not owner_or_admin(course, user):
        raise HTTPException(status_code=403, detail="Only the course owner can delete this course")
    await service.delete_course(course_id)
    return None


@router.post("/{course_id}/enroll", response_model=CourseResponse)
async def enroll(
    course_id: str,
    user: dict = Depends(require_role(UserRole.STUDENT)),
    service: CourseService = Depends(get_course_service),
):
    course = await service.enroll(course_id, user["id"])
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")
    return course_response(course, user)


@router.delete("/{course_id}/enroll", response_model=CourseResponse)
async def unenroll(
    course_id: str,
    user: dict = Depends(require_role(UserRole.STUDENT)),
    service: CourseService = Depends(get_course_service),
):
    course = await service.unenroll(course_id, user["id"])
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")
    return course_response(course, user)


@router.get("/{course_id}/students", response_model=list[CourseStudentResponse])
async def get_students(
    course_id: str,
    user: dict = Depends(require_role(UserRole.TEACHER, UserRole.ADMIN)),
    service: CourseService = Depends(get_course_service),
):
    course = await service.get_course(course_id)
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")
    if not owner_or_admin(course, user):
        raise HTTPException(status_code=403, detail="Only the course owner can view enrolled students")
    return await service.get_students(course_id)


@router.delete("/{course_id}/students/{student_id}", response_model=CourseResponse)
async def remove_student(
    course_id: str,
    student_id: str,
    user: dict = Depends(require_role(UserRole.TEACHER, UserRole.ADMIN)),
    service: CourseService = Depends(get_course_service),
):
    course = await service.get_course(course_id)
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")
    if not owner_or_admin(course, user):
        raise HTTPException(status_code=403, detail="Only the course owner can remove students")
    course = await service.remove_student(course_id, student_id)
    return course_response(course, user)


@router.post("/{course_id}/materials", status_code=status.HTTP_201_CREATED)
async def upload_material(
    course_id: str,
    file: UploadFile = File(...),
    user: dict = Depends(require_role(UserRole.TEACHER, UserRole.ADMIN)),
    service: CourseService = Depends(get_course_service),
):
    course = await service.get_course(course_id)
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")
    if not owner_or_admin(course, user):
        raise HTTPException(status_code=403, detail="Only the course owner can upload materials")
    filename = file.filename or ""
    if not filename.lower().endswith((".pdf", ".pptx")):
        raise HTTPException(status_code=400, detail="Only PDF and PPTX files are supported")
    content = await file.read()
    if len(content) > 20 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Lecture material exceeds the 20 MB limit")
    try:
        material = await service.add_material(course_id, user["id"], filename, file.content_type or "", content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return material


@router.get("/{course_id}/materials")
async def list_materials(
    course_id: str,
    user: dict = Depends(get_current_active_user),
    service: CourseService = Depends(get_course_service),
):
    course = await service.get_course(course_id)
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")
    if not owner_or_admin(course, user) and user["id"] not in course.get("enrolled_student_ids", []):
        raise HTTPException(status_code=403, detail="Enroll in this course to access materials")
    return [
        {key: value for key, value in material.items() if key != "extracted_text"}
        for material in course.get("materials", [])
    ]


@router.delete("/{course_id}/materials/{material_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_material(
    course_id: str,
    material_id: str,
    user: dict = Depends(require_role(UserRole.TEACHER, UserRole.ADMIN)),
    service: CourseService = Depends(get_course_service),
):
    course = await service.get_course(course_id)
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")
    if not owner_or_admin(course, user):
        raise HTTPException(status_code=403, detail="Only the course owner can delete materials")
    deleted = await service.delete_material(course_id, material_id)
    if deleted is False:
        raise HTTPException(status_code=404, detail="Material not found")
    return None
