"""
Unread-badge read state routes (MIM — M5, W19). Every route is for the signed-in user only.

  GET    /api/read-state                          chats with unread replies + seen announcements
  POST   /api/read-state/chats/{chat_id}/unread   one more unread AI reply in that chat
  DELETE /api/read-state/chats/{chat_id}          chat opened: clear its unread replies
  POST   /api/read-state/announcements/seen       mark announcements seen  {"ids": [...]}
  POST   /api/read-state/merge                    one-time upload of a browser's old local state
"""

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import get_current_active_user, get_data_store
from app.schemas.read_state import (
    AnnouncementsSeenRequest,
    ReadStateMergeRequest,
    ReadStateResponse,
)
from app.services.read_state_service import ReadStateService

router = APIRouter(prefix="/read-state", tags=["Unread badges"])


def get_read_state_service(data_store=Depends(get_data_store)) -> ReadStateService:
    return ReadStateService(data_store)


async def _run(call) -> Dict[str, Any]:
    try:
        return await call
    except ValueError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error))


@router.get("", response_model=ReadStateResponse)
async def get_read_state(
    user=Depends(get_current_active_user),
    service: ReadStateService = Depends(get_read_state_service),
):
    return await service.get(user["id"])


@router.post("/chats/{chat_id}/unread", response_model=ReadStateResponse)
async def add_unread_chat_reply(
    chat_id: str,
    user=Depends(get_current_active_user),
    service: ReadStateService = Depends(get_read_state_service),
):
    return await _run(service.add_unread_chat_reply(user["id"], chat_id))


@router.delete("/chats/{chat_id}", response_model=ReadStateResponse)
async def mark_chat_seen(
    chat_id: str,
    user=Depends(get_current_active_user),
    service: ReadStateService = Depends(get_read_state_service),
):
    return await _run(service.mark_chat_seen(user["id"], chat_id))


@router.post("/announcements/seen", response_model=ReadStateResponse)
async def mark_announcements_seen(
    body: AnnouncementsSeenRequest,
    user=Depends(get_current_active_user),
    service: ReadStateService = Depends(get_read_state_service),
):
    return await _run(service.mark_announcements_seen(user["id"], body.ids))


@router.post("/merge", response_model=ReadStateResponse)
async def merge_read_state(
    body: ReadStateMergeRequest,
    user=Depends(get_current_active_user),
    service: ReadStateService = Depends(get_read_state_service),
):
    return await _run(service.merge(user["id"], body.chats, body.announcements))
