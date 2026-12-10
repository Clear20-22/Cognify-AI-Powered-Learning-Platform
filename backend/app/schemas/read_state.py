"""Unread-badge read state (MIM — M5)."""

from typing import Dict, List

from pydantic import BaseModel, Field


class ReadStateResponse(BaseModel):
    chats: Dict[str, int] = Field(default_factory=dict, description="chat_id -> unread AI replies")
    announcements: List[str] = Field(default_factory=list, description="announcement ids already seen")


class AnnouncementsSeenRequest(BaseModel):
    ids: List[str] = Field(..., max_length=500)


class ReadStateMergeRequest(BaseModel):
    chats: Dict[str, int] = Field(default_factory=dict)
    announcements: List[str] = Field(default_factory=list, max_length=5000)
