"""
Teacher Quiz Routes (MIM — FR-QZ-01..09, FR-ANL-03/04)

Teacher
  POST   /api/quizzes                         create a draft quiz for an owned course
  GET    /api/quizzes[?course_id=]            own quizzes, with attempt stats (teacher-scoped list)
  GET    /api/quizzes/{id}                    quiz with questions and answers
  PATCH  /api/quizzes/{id}                    edit (questions only until the first attempt)
  POST   /api/quizzes/{id}/publish            set the start/end window
  DELETE /api/quizzes/{id}                    delete quiz and its attempts
  GET    /api/quizzes/{id}/attempts           every student's attempts

Student (enrolled in the course)
  GET    /api/quizzes[?course_id=]            published quizzes of enrolled courses
  POST   /api/quizzes/{id}/attempts           start or resume an attempt
  PUT    /api/quizzes/attempts/{aid}/answers  save progress
  POST   /api/quizzes/attempts/{aid}/submit   submit (also used for auto-submit on expiry)
  GET    /api/quizzes/attempts/{aid}          an attempt with score and topic breakdown
  GET    /api/quizzes/analytics/topics        topic accuracy and weak areas
"""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import get_current_active_user, get_data_store, require_role
from app.models.user import UserRole
from app.schemas.quiz import (
    AttemptAnswersRequest,
    AttemptListResponse,
    AttemptResponse,
    QuizCreateRequest,
    QuizListResponse,
    QuizPublishRequest,
    QuizResponse,
    QuizUpdateRequest,
    TopicAnalyticsResponse,
)
from app.services.quiz_service import QuizService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/quizzes", tags=["Quizzes"])

teacher_only = require_role(UserRole.TEACHER, UserRole.ADMIN)


def get_quiz_service(data_store=Depends(get_data_store)) -> QuizService:
    return QuizService(data_store)


def _http_error(error: Exception) -> HTTPException:
    if isinstance(error, LookupError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error))
    if isinstance(error, PermissionError):
        return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(error))
    if isinstance(error, ValueError):
        return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error))
    logger.exception("Quiz error: %s", error)
    return HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Something went wrong. Please try again.",
    )


async def _run(coro):
    try:
        return await coro
    except HTTPException:
        raise
    except Exception as error:
        raise _http_error(error)


# ---------------------------------------------------------------- analytics and attempts
# Declared before /{quiz_id} routes so the literal paths win.

@router.get("/analytics/topics", response_model=TopicAnalyticsResponse)
async def my_topic_analytics(
    user: dict = Depends(get_current_active_user),
    service: QuizService = Depends(get_quiz_service),
):
    """FR-ANL-03 topic-wise accuracy and FR-ANL-04 weak areas for the signed-in user."""
    return await _run(service.topic_analytics(user))


@router.get("/attempts/{attempt_id}", response_model=AttemptResponse)
async def get_attempt(
    attempt_id: str,
    user: dict = Depends(get_current_active_user),
    service: QuizService = Depends(get_quiz_service),
):
    return await _run(service.get_attempt(user, attempt_id))


@router.put("/attempts/{attempt_id}/answers", response_model=AttemptResponse)
async def save_attempt_answers(
    attempt_id: str,
    request: AttemptAnswersRequest,
    user: dict = Depends(get_current_active_user),
    service: QuizService = Depends(get_quiz_service),
):
    return await _run(service.save_answers(user, attempt_id, request.answers))


@router.post("/attempts/{attempt_id}/submit", response_model=AttemptResponse)
async def submit_attempt(
    attempt_id: str,
    request: AttemptAnswersRequest,
    user: dict = Depends(get_current_active_user),
    service: QuizService = Depends(get_quiz_service),
):
    return await _run(service.submit(user, attempt_id, request.answers))


# ---------------------------------------------------------------- quizzes

@router.post("", response_model=QuizResponse, status_code=status.HTTP_201_CREATED)
async def create_quiz(
    request: QuizCreateRequest,
    user: dict = Depends(teacher_only),
    service: QuizService = Depends(get_quiz_service),
):
    return await _run(service.create(user, request.model_dump()))


@router.get("", response_model=QuizListResponse)
async def list_quizzes(
    course_id: Optional[str] = None,
    user: dict = Depends(get_current_active_user),
    service: QuizService = Depends(get_quiz_service),
):
    quizzes = await _run(service.list_for_user(user, course_id))
    return QuizListResponse(total=len(quizzes), quizzes=quizzes)


@router.get("/{quiz_id}", response_model=QuizResponse)
async def get_quiz(
    quiz_id: str,
    user: dict = Depends(get_current_active_user),
    service: QuizService = Depends(get_quiz_service),
):
    return await _run(service.get(user, quiz_id))


@router.patch("/{quiz_id}", response_model=QuizResponse)
async def update_quiz(
    quiz_id: str,
    request: QuizUpdateRequest,
    user: dict = Depends(teacher_only),
    service: QuizService = Depends(get_quiz_service),
):
    fields = request.model_dump(exclude_unset=True)
    return await _run(service.update(user, quiz_id, fields))


@router.post("/{quiz_id}/publish", response_model=QuizResponse)
async def publish_quiz(
    quiz_id: str,
    request: QuizPublishRequest,
    user: dict = Depends(teacher_only),
    service: QuizService = Depends(get_quiz_service),
):
    return await _run(service.publish(user, quiz_id, request.start_at, request.end_at))


@router.delete("/{quiz_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_quiz(
    quiz_id: str,
    user: dict = Depends(teacher_only),
    service: QuizService = Depends(get_quiz_service),
):
    await _run(service.delete(user, quiz_id))
    return None


@router.post("/{quiz_id}/attempts", response_model=AttemptResponse)
async def start_attempt(
    quiz_id: str,
    user: dict = Depends(get_current_active_user),
    service: QuizService = Depends(get_quiz_service),
):
    """Start an attempt, or resume the one already in progress."""
    return await _run(service.start_attempt(user, quiz_id))


@router.get("/{quiz_id}/attempts", response_model=AttemptListResponse)
async def list_attempts(
    quiz_id: str,
    user: dict = Depends(get_current_active_user),
    service: QuizService = Depends(get_quiz_service),
):
    attempts = await _run(service.list_attempts(user, quiz_id))
    return AttemptListResponse(total=len(attempts), attempts=attempts)
