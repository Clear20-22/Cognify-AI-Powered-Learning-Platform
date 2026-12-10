"""
Exam Routes - Exam creation and submission endpoints
"""

from fastapi import APIRouter, HTTPException, status, Depends
import logging
from app.schemas.exam import (
    ExamCreateRequest,
    ExamCreateResponse,
    ExamSubmitRequest,
    ExamSubmitResponse,
    ExamProgressRequest,
    QuestionResponse,
    QuestionResultResponse
)
from app.services.exam_service import ExamService
from app.api.deps import get_exam_service, get_current_active_user

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/exams")


def _uid(user: dict) -> str:
    return str(user.get("id") or user.get("_id"))


def _check_user(user: dict, user_id: str) -> None:
    """Only the user themself (or an admin) may act on their exams (issue #15)."""
    if user.get("role") != "admin" and str(user_id) != _uid(user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your exam")


async def _owned_exam(exam_service: ExamService, exam_id: str, user: dict) -> dict:
    raw = await exam_service.data_store.get_exam(exam_id)  # unsanitized: has user_id
    if not raw:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam not found")
    if user.get("role") != "admin" and str(raw.get("user_id")) != _uid(user):
        # 404, not 403: do not reveal that someone else's exam exists
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam not found")
    return await exam_service.get_exam(exam_id)


@router.post("", response_model=ExamCreateResponse)
async def create_exam(
    request: ExamCreateRequest,
    exam_service: ExamService = Depends(get_exam_service),
    current_user: dict = Depends(get_current_active_user),
):
    """
    Create a new adaptive exam on a topic.
    
    Generates personalized questions based on difficulty level.
    """
    _check_user(current_user, request.user_id)
    try:
        logger.info(f"📝 Creating exam: {request.topic} ({request.difficulty}) in {request.language}")
        
        result = await exam_service.create_exam(
            user_id=request.user_id,
            topic=request.topic,
            difficulty=request.difficulty,
            num_questions=request.num_questions,
            language=request.language
        )
        
        # Convert questions to response format
        questions = [QuestionResponse(**q) for q in result["questions"]]
        
        return ExamCreateResponse(
            success=result["success"],
            exam_id=result["exam_id"],
            topic=result["topic"],
            difficulty=result["difficulty"],
            num_questions=result["num_questions"],
            questions=questions,
            message="Exam created successfully"
        )
        
    except Exception as e:
        logger.error(f"Create exam error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create exam: {str(e)}"
        )


@router.post("/submit", response_model=ExamSubmitResponse)
async def submit_exam(
    request: ExamSubmitRequest,
    exam_service: ExamService = Depends(get_exam_service),
    current_user: dict = Depends(get_current_active_user),
):
    """
    Submit exam answers for grading.
    
    Returns score and detailed feedback for each question.
    """
    await _owned_exam(exam_service, request.exam_id, current_user)
    try:
        result = await exam_service.submit_exam(
            exam_id=request.exam_id,
            answers=request.answers
        )
        
        # Convert results to response format
        results = [QuestionResultResponse(**r) for r in result["results"]]
        
        return ExamSubmitResponse(
            success=result["success"],
            exam_id=result["exam_id"],
            score=result["score"],
            correct=result["correct"],
            total=result["total"],
            percentage=result["percentage"],
            results=results,
            message=result["message"]
        )
        
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Submit exam error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to submit exam: {str(e)}"
        )


@router.post("/progress")
async def save_exam_progress(
    request: ExamProgressRequest,
    exam_service: ExamService = Depends(get_exam_service),
    current_user: dict = Depends(get_current_active_user),
):
    """
    Save exam progress without submitting.
    
    Marks exam as 'in_progress' and stores current answers.
    """
    await _owned_exam(exam_service, request.exam_id, current_user)
    try:
        await exam_service.save_progress(
            exam_id=request.exam_id,
            answers=request.answers
        )
        return {"success": True, "message": "Progress saved"}
    except Exception as e:
        logger.error(f"Save progress error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to save progress: {str(e)}"
        )


@router.get("/users/{user_id}")
async def get_user_exams(
    user_id: str,
    exam_service: ExamService = Depends(get_exam_service),
    current_user: dict = Depends(get_current_active_user),
):
    """Get all exams for a user."""
    _check_user(current_user, user_id)
    try:
        exams = await exam_service.get_user_exams(user_id)
        return {"exams": exams}
    except Exception as e:
        logger.error(f"Get user exams error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get user exams: {str(e)}"
        )


@router.get("/{exam_id}")
async def get_exam(
    exam_id: str,
    exam_service: ExamService = Depends(get_exam_service),
    current_user: dict = Depends(get_current_active_user),
):
    """Get exam details (only after submission)."""
    return await _owned_exam(exam_service, exam_id, current_user)


@router.delete("/{exam_id}")
async def delete_exam(
    exam_id: str,
    exam_service: ExamService = Depends(get_exam_service),
    current_user: dict = Depends(get_current_active_user),
):
    """Delete an exam."""
    await _owned_exam(exam_service, exam_id, current_user)
    try:
        result = await exam_service.delete_exam(exam_id)
        
        if not result:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Exam not found"
            )
        
        return {"success": True, "message": "Exam deleted successfully"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Delete exam error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete exam: {str(e)}"
        )

