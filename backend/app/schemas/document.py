"""
Document Pydantic Schemas
"""

from typing import Optional, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field


class DocumentUploadResponse(BaseModel):
    """Response after uploading a document."""
    
    id: str
    filename: str
    file_type: str
    file_size: int
    processing_status: str
    created_at: datetime


class DocumentResponse(BaseModel):
    """Detailed document response."""
    
    id: str
    user_id: str
    filename: str
    file_type: str
    file_size: int
    page_count: Optional[int] = None
    processing_status: str
    extracted_text: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    processed_at: Optional[datetime] = None


class DocumentListResponse(BaseModel):
    """Response containing list of documents."""
    
    documents: list[DocumentResponse]
    total: int


class DocumentProcessRequest(BaseModel):
    """Request to process document with AI."""
    
    action: str = Field(..., description="Action: generate_notes, generate_quiz, summarize, important_topics")
    options: Dict[str, Any] = Field(default_factory=dict)


class DocumentAskRequest(BaseModel):
    """Question about one document (FR-DOC-07)."""

    question: str = Field(..., min_length=1, max_length=1000)


class Citation(BaseModel):
    """Where in the document an answer came from (S5)."""

    document_id: str
    document: str = Field(description="Document file name")
    page: Optional[int] = Field(None, description="Page (PDF) or slide (PPTX) number; null if unknown")
    unit: str = Field("page", description="'page' or 'slide'")
    excerpt: str


class DocumentAskResponse(BaseModel):
    """Answer grounded in the document's text."""

    success: bool
    answer: str
    citations: list[Citation] = Field(default_factory=list)
    grounded: bool = Field(description="False when the document had nothing relevant to the question")


class DocumentProcessResponse(BaseModel):
    """Response after processing document."""
    
    success: bool
    action: str
    result: Dict[str, Any]
    message: str
