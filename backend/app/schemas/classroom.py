"""Classroom request and response models."""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, field_validator


class ClassroomCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    section: str = Field("", max_length=100)
    subject: str = Field("", max_length=100)
    description: str = Field("", max_length=1000)

    @field_validator("name", "section", "subject", "description")
    @classmethod
    def clean_text(cls, value: str) -> str:
        return value.strip()

    @field_validator("name")
    @classmethod
    def name_not_blank(cls, value: str) -> str:
        if not value:
            raise ValueError("Classroom name is required")
        return value


class ClassroomJoin(BaseModel):
    join_code: str = Field(..., min_length=6, max_length=6)

    @field_validator("join_code")
    @classmethod
    def normalize_code(cls, value: str) -> str:
        return value.strip().upper()


class ClassroomResponse(BaseModel):
    id: str
    name: str
    section: str = ""
    subject: str = ""
    description: str = ""
    teacher_id: str
    teacher_name: str = ""
    join_code: str
    student_count: int = 0
    created_at: datetime


class ClassroomListResponse(BaseModel):
    classrooms: list[ClassroomResponse]
    total: int


class ClassroomJoinResponse(BaseModel):
    classroom: ClassroomResponse
    already_joined: bool


class ClassroomPerson(BaseModel):
    id: str
    full_name: str


class ClassroomPeopleResponse(BaseModel):
    teachers: list[ClassroomPerson]
    students: list[ClassroomPerson]
