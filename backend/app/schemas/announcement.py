"""Classroom announcement request and response models."""

from datetime import datetime
from pydantic import BaseModel, Field, field_validator


class AnnouncementCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=150)
    content: str = Field(..., min_length=1, max_length=5000)

    @field_validator("title", "content")
    @classmethod
    def clean_text(cls, value: str) -> str:
        return value.strip()

    @field_validator("title", "content")
    @classmethod
    def text_not_blank(cls, value: str) -> str:
        if not value:
            raise ValueError("Announcement title and message are required")
        return value


class AnnouncementResponse(BaseModel):
    id: str
    classroom_id: str
    title: str
    content: str
    teacher_id: str
    teacher_name: str = ""
    created_at: datetime


class AnnouncementListResponse(BaseModel):
    announcements: list[AnnouncementResponse]
    total: int
