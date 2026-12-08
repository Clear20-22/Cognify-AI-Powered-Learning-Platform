from pydantic import BaseModel, Field
from typing import Any, Dict, List, Optional
from datetime import datetime


class CourseMaterial(BaseModel):
    id: str
    filename: str
    file_type: str
    content_type: str = "application/octet-stream"
    size: int
    extracted_text: str = ""
    uploaded_by: str
    uploaded_at: str
    storage_id: Optional[str] = None


class Course(BaseModel):
    id: str
    title: str
    code: str
    description: str = ""
    owner_id: str
    enrolled_student_ids: List[str] = Field(default_factory=list)
    materials: List[Dict[str, Any]] = Field(default_factory=list)
    created_at: str
    updated_at: Optional[str] = None
