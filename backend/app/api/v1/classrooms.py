"""Classroom creation and enrollment endpoints."""

import logging

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import get_classroom_service, get_current_active_user
from app.schemas.classroom import (
    ClassroomCreate,
    ClassroomJoin,
    ClassroomJoinResponse,
    ClassroomListResponse,
    ClassroomResponse,
)
from app.services.classroom_service import ClassroomService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/classrooms")


def _http_error(error: Exception) -> HTTPException:
    if isinstance(error, LookupError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error))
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
