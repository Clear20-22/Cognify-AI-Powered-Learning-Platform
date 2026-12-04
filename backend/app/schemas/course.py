from pydantic import BaseModel, Field, field_validator
from typing import Any, List, Optional
from app.core.security import reject_mongo_operators


class CourseCreateRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=120)
    code: str = Field(..., min_length=2, max_length=30)
    description: str = Field(default="", max_length=2000)

    @field_validator("title", "code")
    @classmethod
    def validate_required_text(cls, value: str) -> str:
        reject_mongo_operators({"value": value})
        value = value.strip()
        if not value:
            raise ValueError("Text cannot be blank")
        return value

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str) -> str:
        reject_mongo_operators({"value": value})
        return value.strip()


class CourseUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=2, max_length=120)
    code: Optional[str] = Field(default=None, min_length=2, max_length=30)
    description: Optional[str] = Field(default=None, max_length=2000)

    @field_validator("title", "code")
    @classmethod
    def validate_required_text(cls, value: Optional[str]) -> Optional[str]:
        if value is not None:
            reject_mongo_operators({"value": value})
            value = value.strip()
            if not value:
                raise ValueError("Text cannot be blank")
        return value

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: Optional[str]) -> Optional[str]:
        if value is not None:
            reject_mongo_operators({"value": value})
            return value.strip()
        return value


class CourseMaterialResponse(BaseModel):
    id: str
    filename: str
    file_type: str
    content_type: str = "application/octet-stream"
    size: int
    uploaded_by: str
    uploaded_at: str


class CourseResponse(BaseModel):
    id: str
    title: str
    code: str
    description: str
    owner_id: str
    student_count: int = 0
    is_enrolled: bool = False
    materials: List[CourseMaterialResponse] = Field(default_factory=list)
    created_at: str
    updated_at: Optional[str] = None


class CourseListResponse(BaseModel):
    total: int
    courses: List[CourseResponse]


class CourseStudentResponse(BaseModel):
    id: str
    full_name: str = ""
    email: str = ""
