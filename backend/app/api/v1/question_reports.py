"""
"Report a wrong question" routes (MIM — M6, W12)

  POST  /api/question-reports            report a practice or quiz question
                                         201 new report · 200 an open report already existed
  GET   /api/question-reports[?status=]  admin: all · teacher: reports on own quizzes · student: own reports
  PATCH /api/question-reports/{id}       quiz teacher or admin: resolve / dismiss / reopen
"""

from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field

from app.api.deps import get_current_active_user, get_data_store
from app.services.question_report_service import QuestionReportService

router = APIRouter(prefix="/question-reports", tags=["Question reports"])


class QuestionReportCreate(BaseModel):
    source: Literal["practice", "quiz"]
    source_id: str = Field(..., min_length=1, max_length=128)
    question_id: str = Field(..., min_length=1, max_length=128, description="Quiz question id, or practice question index")
    reason: Literal["wrong_answer", "unclear", "typo", "other"]
    comment: str = Field("", max_length=500)


class QuestionReportUpdate(BaseModel):
    status: Literal["open", "resolved", "dismissed"]
    note: str = Field("", max_length=500)


def get_question_report_service(data_store=Depends(get_data_store)) -> QuestionReportService:
    return QuestionReportService(data_store)


def _http_error(error: Exception) -> HTTPException:
    if isinstance(error, LookupError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error))
    if isinstance(error, PermissionError):
        return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(error))
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error))


@router.post("", status_code=status.HTTP_201_CREATED)
async def report_question(
    body: QuestionReportCreate,
    response: Response,
    user=Depends(get_current_active_user),
    service: QuestionReportService = Depends(get_question_report_service),
):
    try:
        report, created = await service.create(user, body.model_dump())
    except (LookupError, PermissionError, ValueError) as error:
        raise _http_error(error)
    if not created:
        response.status_code = status.HTTP_200_OK
    return report


@router.get("")
async def list_question_reports(
    status_filter: Optional[str] = Query(None, alias="status"),
    user=Depends(get_current_active_user),
    service: QuestionReportService = Depends(get_question_report_service),
) -> dict:
    try:
        reports: List[dict] = await service.list(user, status_filter)
    except ValueError as error:
        raise _http_error(error)
    return {"reports": reports}


@router.patch("/{report_id}")
async def review_question_report(
    report_id: str,
    body: QuestionReportUpdate,
    user=Depends(get_current_active_user),
    service: QuestionReportService = Depends(get_question_report_service),
):
    try:
        return await service.update(user, report_id, body.status, body.note)
    except (LookupError, PermissionError, ValueError) as error:
        raise _http_error(error)
