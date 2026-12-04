"""Classroom creation and enrollment endpoints."""

import logging

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import get_classroom_service, get_current_active_user
from app.schemas.announcement import (
    AnnouncementCreate,
    AnnouncementListResponse,
    AnnouncementResponse,
)
from app.schemas.classroom import (
    ClassroomCreate,
    ClassroomJoin,
    ClassroomJoinResponse,
    ClassroomListResponse,
    ClassroomPeopleResponse,
    ClassroomResponse,
)
from app.services.classroom_service import ClassroomService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/classrooms")


def _http_error(error: Exception) -> HTTPException:
    if isinstance(error, LookupError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error))
    if isinstance(error, PermissionError):
        return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(error))
    if isinstance(error, ValueError):
        return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error))
    logger.error("Classroom error: %s", error)
    return HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Something went wrong. Please try again.",
    )


@router.post("", response_model=ClassroomResponse, status_code=status.HTTP_201_CREATED)
async def create_classroom(
    request: ClassroomCreate,
    current_user: dict = Depends(get_current_active_user),
    service: ClassroomService = Depends(get_classroom_service),
):
    try:
        return await service.create(current_user, request.model_dump())
    except Exception as error:
        raise _http_error(error)


@router.get("", response_model=ClassroomListResponse)
async def list_classrooms(
    user: dict = Depends(get_current_active_user),
    service: ClassroomService = Depends(get_classroom_service),
):
    try:
        classrooms = await service.list_for_user(user)
        return ClassroomListResponse(classrooms=classrooms, total=len(classrooms))
    except Exception as error:
        raise _http_error(error)


@router.post("/join", response_model=ClassroomJoinResponse)
async def join_classroom(
    request: ClassroomJoin,
    current_user: dict = Depends(get_current_active_user),
    service: ClassroomService = Depends(get_classroom_service),
):
    try:
        return await service.join(current_user, request.join_code)
    except Exception as error:
        raise _http_error(error)


@router.get("/{classroom_id}/people", response_model=ClassroomPeopleResponse)
async def list_classroom_people(
    classroom_id: str,
    current_user: dict = Depends(get_current_active_user),
    service: ClassroomService = Depends(get_classroom_service),
):
    try:
        return await service.list_people(current_user, classroom_id)
    except Exception as error:
        raise _http_error(error)


@router.get("/{classroom_id}/announcements", response_model=AnnouncementListResponse)
async def list_classroom_announcements(
    classroom_id: str,
    current_user: dict = Depends(get_current_active_user),
    service: ClassroomService = Depends(get_classroom_service),
):
    try:
        announcements = await service.list_announcements(current_user, classroom_id)
        return AnnouncementListResponse(announcements=announcements, total=len(announcements))
    except Exception as error:
        raise _http_error(error)


@router.post(
    "/{classroom_id}/announcements",
    response_model=AnnouncementResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_classroom_announcement(
    classroom_id: str,
    request: AnnouncementCreate,
    current_user: dict = Depends(get_current_active_user),
    service: ClassroomService = Depends(get_classroom_service),
):
    try:
        return await service.create_announcement(
            current_user, classroom_id, request.model_dump()
        )
    except Exception as error:
        raise _http_error(error)
