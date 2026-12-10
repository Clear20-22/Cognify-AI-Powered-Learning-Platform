"""
Document API Endpoints
"""

from typing import Optional, Dict, Any
from fastapi import APIRouter, Depends, UploadFile, File, HTTPException, status, Query, Request
from fastapi.responses import FileResponse, Response
import logging
import os
import uuid
from datetime import datetime

from app.api.deps import (
    get_document_service, get_ai_service, get_current_active_user, get_usage_service, get_data_store,
)
from app.api.v1.usage import quota_exceeded_http
from app.services.usage_service import AIQuotaExceededError, UsageService
from app.schemas.document import (
    DocumentUploadResponse,
    DocumentResponse,
    DocumentListResponse,
    DocumentProcessRequest,
    DocumentProcessResponse,
    DocumentAskRequest,
    DocumentAskResponse,
    Citation,
)
from app.schemas.quiz_attempt import QuizSubmitRequest, QuizAttemptResponse
from app.core.config import get_settings
from app.services.document_service import DocumentService
from app.services.ai_service import (
    AIService,
    QuizGenerationError,
    AITimeoutError,
    AIRateLimitError,
    enforce_ai_rate_limit,
)
from app.models.quiz_attempt import QuizAttempt

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/documents")


def _own_user_id(current_user: Dict[str, Any], requested_id: Optional[str]) -> str:
    """The user is the one in the token. A different user_id in the request is rejected (403, #41)."""
    if requested_id and requested_id != current_user["id"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only use your own documents",
        )
    return current_user["id"]



@router.post("/upload", response_model=DocumentUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    user_id: Optional[str] = Query(None),
    current_user: Dict[str, Any] = Depends(get_current_active_user),
    doc_service: DocumentService = Depends(get_document_service)
):
    """
    Upload a PDF or PPTX document.
    
    - **file**: PDF or PPTX file (max size: DOCUMENT_MAX_UPLOAD_MB, see /documents/upload-limit)
    - **user_id**: Optional user ID (must match the signed-in user)
    
    Returns the uploaded document information.
    """
    effective_user_id = _own_user_id(current_user, user_id)
    
    try:
        document = await doc_service.upload_document(effective_user_id, file)
        
        return DocumentUploadResponse(
            id=document.id,
            filename=document.filename,
            file_type=document.file_type,
            file_size=document.file_size,
            processing_status=document.processing_status,
            created_at=document.created_at
        )
    except Exception as e:
        logger.error(f"Upload document error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to upload document: {str(e)}"
        )


@router.get("/", response_model=DocumentListResponse)
async def get_documents(
    user_id: Optional[str] = Query(None),
    current_user: Dict[str, Any] = Depends(get_current_active_user),
    doc_service: DocumentService = Depends(get_document_service)
):
    """
    Get all documents for the current user.
    
    - **user_id**: Optional user ID (must match the signed-in user)
    
    Returns a list of all uploaded documents.
    """
    effective_user_id = _own_user_id(current_user, user_id)
    
    try:
        documents = await doc_service.get_user_documents(effective_user_id)
        
        return DocumentListResponse(
            documents=[
                DocumentResponse(
                    id=doc.id,
                    user_id=doc.user_id,
                    filename=doc.filename,
                    file_type=doc.file_type,
                    file_size=doc.file_size,
                    page_count=doc.page_count,
                    processing_status=doc.processing_status,
                    extracted_text=doc.extracted_text,
                    metadata=doc.metadata,
                    created_at=doc.created_at,
                    processed_at=doc.processed_at
                )
                for doc in documents
            ],
            total=len(documents)
        )
    except Exception as e:
        logger.error(f"Get documents error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve documents: {str(e)}"
        )


@router.get("/upload-limit")
async def get_upload_limit():
    """Maximum document upload size, so clients never hard-code it."""
    return {"max_upload_mb": get_settings().DOCUMENT_MAX_UPLOAD_MB}


@router.get("/{doc_id}", response_model=DocumentResponse)
async def get_document(
    doc_id: str,
    user_id: Optional[str] = Query(None),
    current_user: Dict[str, Any] = Depends(get_current_active_user),
    doc_service: DocumentService = Depends(get_document_service)
):
    """
    Get a specific document by ID.
    
    - **doc_id**: Document ID
    - **user_id**: Optional user ID (must match the signed-in user)
    """
    effective_user_id = _own_user_id(current_user, user_id)
    
    try:
        document = await doc_service.get_document(doc_id, effective_user_id)
        
        if not document:
            raise HTTPException(status_code=404, detail="Document not found")
        
        return DocumentResponse(
            id=document.id,
            user_id=document.user_id,
            filename=document.filename,
            file_type=document.file_type,
            file_size=document.file_size,
            page_count=document.page_count,
            processing_status=document.processing_status,
            extracted_text=document.extracted_text,
            metadata=document.metadata,
            created_at=document.created_at,
            processed_at=document.processed_at
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Get document error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve document: {str(e)}"
        )


@router.get("/{doc_id}/file")
async def get_document_file(
    doc_id: str,
    token: Optional[str] = Query(None),
    user_id: Optional[str] = Query(None),
    doc_service: DocumentService = Depends(get_document_service)
):
    """
    Get the actual document file (PDF/PPTX) from GridFS.
    
    - **doc_id**: Document ID
    - **token**: JWT token of the signed-in user (required; iframes cannot send headers)
    - **user_id**: Optional; must match the token's user
    """
    try:
        # The PDF is shown in an iframe, which cannot send an Authorization header,
        # so the signed-in user's token comes in the query string. A bare user_id is
        # never trusted (#41).
        effective_user_id = None
        if token:
            from app.core.security import decode_access_token
            try:
                user_data = decode_access_token(token)
                if user_data and "sub" in user_data:
                    effective_user_id = user_data["sub"]
            except Exception:
                logger.warning("Invalid token for document file request")

        if not effective_user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Not authenticated",
                headers={"WWW-Authenticate": "Bearer"},
            )
        if user_id and user_id != effective_user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only use your own documents",
            )

        # Get document
        document = await doc_service.get_document(doc_id, effective_user_id)
        if not document:
            raise HTTPException(status_code=404, detail="Document not found")
        
        # Get file content from GridFS
        file_content = await doc_service.get_document_file(doc_id, effective_user_id)
        if not file_content:
            raise HTTPException(status_code=404, detail="File not found")
        
        # Set media type and content disposition
        media_type = "application/pdf" if document.file_type == "pdf" else "application/vnd.openxmlformats-officedocument.presentationml.presentation"
        
        headers = {}
        if document.file_type == "pdf":
            # For PDF, use inline to display in browser
            headers["Content-Disposition"] = f'inline; filename="{document.filename}"'
        else:
            # For PPTX, use attachment to download
            headers["Content-Disposition"] = f'attachment; filename="{document.filename}"'
        
        return Response(
            content=file_content,
            media_type=media_type,
            headers=headers
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Get document file error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve document file: {str(e)}"
        )


@router.delete("/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    doc_id: str,
    user_id: Optional[str] = Query(None),
    current_user: Dict[str, Any] = Depends(get_current_active_user),
    doc_service: DocumentService = Depends(get_document_service)
):
    """
    Delete a document.
    
    - **doc_id**: Document ID
    - **user_id**: Optional user ID (must match the signed-in user)
    """
    effective_user_id = _own_user_id(current_user, user_id)
    
    try:
        deleted = await doc_service.delete_document(doc_id, effective_user_id)
        
        if not deleted:
            raise HTTPException(status_code=404, detail="Document not found")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Delete document error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete document: {str(e)}"
        )


@router.post("/{doc_id}/process", response_model=DocumentProcessResponse)
async def process_document(
    doc_id: str,
    request: DocumentProcessRequest,
    user_id: Optional[str] = Query(None),
    current_user: Dict[str, Any] = Depends(get_current_active_user),
    doc_service: DocumentService = Depends(get_document_service),
    ai_service: AIService = Depends(get_ai_service),
    usage_service: UsageService = Depends(get_usage_service),
):
    """
    Process a document with AI.
    
    - **doc_id**: Document ID
    - **action**: Action to perform (generate_notes, generate_quiz, summarize, important_topics)
    - **user_id**: Optional user ID (must match the signed-in user)
    """
    effective_user_id = _own_user_id(current_user, user_id)
    
    try:
        # Get document
        document = await doc_service.get_document(doc_id, effective_user_id)
        if not document:
            raise HTTPException(status_code=404, detail="Document not found")
        
        if document.processing_status != "completed":
            raise HTTPException(status_code=400, detail="Document is still being processed")
        
        # Get text chunks
        chunks = await doc_service.get_document_text_chunks(doc_id, effective_user_id)
        if not chunks:
            raise HTTPException(status_code=400, detail="No text extracted from document")
        
        await usage_service.enforce(effective_user_id)

        # Process based on action
        result = {}
        if request.action == "generate_notes":
            # Use first chunk or combine chunks (limit to avoid token limits)
            text = "\n\n".join(chunks[:3])  # Use first 3 chunks
            notes = await ai_service.generate_study_notes(text)
            result = {"notes": notes}
            
        elif request.action == "generate_quiz":
            # Use first 2 chunks for quiz generation
            text = "\n\n".join(chunks[:2])
            questions = await ai_service.generate_quiz_from_text(text, num_questions=5)
            result = {"questions": questions}
            
        elif request.action == "summarize":
            text = "\n\n".join(chunks[:3])
            summary = await ai_service.generate_summary(text)
            result = {"summary": summary}
            
        elif request.action == "important_topics":
            text = "\n\n".join(chunks[:3])
            topics = await ai_service.generate_important_topics(text)
            result = {"topics": topics}

        else:
            raise HTTPException(status_code=400, detail=f"Unknown action: {request.action}")

        await usage_service.record(
            effective_user_id, f"document_{request.action}", "\n\n".join(chunks[:3]), str(result)
        )
        
        return DocumentProcessResponse(
            success=True,
            action=request.action,
            result=result,
            message="Document processed successfully"
        )
    except AIQuotaExceededError as e:
        raise quota_exceeded_http(e)
    except QuizGenerationError as e:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Process document error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process document: {str(e)}"
        )


@router.post("/{doc_id}/ask", response_model=DocumentAskResponse)
async def ask_document(
    doc_id: str,
    request: DocumentAskRequest,
    http_request: Request,
    user_id: Optional[str] = Query(None),
    current_user: Dict[str, Any] = Depends(get_current_active_user),
    doc_service: DocumentService = Depends(get_document_service),
    ai_service: AIService = Depends(get_ai_service),
    usage_service: UsageService = Depends(get_usage_service),
):
    """
    Ask a question about a document; the answer is grounded in its text (FR-DOC-07).

    - **doc_id**: Document ID
    - **question**: The student's question
    """
    effective_user_id = _own_user_id(current_user, user_id)
    question = request.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty")

    try:
        document = await doc_service.get_document(doc_id, effective_user_id)
        if not document:
            raise HTTPException(status_code=404, detail="Document not found")
        if document.processing_status != "completed":
            raise HTTPException(status_code=400, detail="Document is not ready for questions")

        passages = await doc_service.get_document_passages(doc_id, effective_user_id)
        if not passages:
            raise HTTPException(status_code=400, detail="No text extracted from document")

        enforce_ai_rate_limit(f"ai_user:{effective_user_id}")
        await usage_service.enforce(effective_user_id)
        answer, grounded, found = await ai_service.answer_document_question(question, passages)
        await usage_service.record(effective_user_id, "document_ask", question, answer)
        unit = "slide" if document.file_type == "pptx" else "page"
        citations = [
            Citation(
                document_id=doc_id, document=document.filename, page=c["page"],
                unit=unit, excerpt=c["excerpt"],
            )
            for c in found
        ]
        return DocumentAskResponse(
            success=True, answer=answer, grounded=grounded, citations=citations
        )
    except AIQuotaExceededError as e:
        raise quota_exceeded_http(e)
    except AIRateLimitError as e:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(e),
            headers={"Retry-After": str(e.retry_after)},
        )
    except AITimeoutError as e:
        raise HTTPException(status_code=status.HTTP_504_GATEWAY_TIMEOUT, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Ask document error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to answer question: {str(e)}"
        )


@router.post("/{doc_id}/quiz/submit", response_model=QuizAttemptResponse)
async def submit_quiz(
    doc_id: str,
    request: QuizSubmitRequest,
    user_id: Optional[str] = Query(None),
    current_user: Dict[str, Any] = Depends(get_current_active_user),
    doc_service: DocumentService = Depends(get_document_service),
    data_store=Depends(get_data_store),
):
    """
    Submit quiz answers and save the attempt.
    
    - **doc_id**: Document ID
    - **questions**: Quiz questions with correct answers
    - **user_answers**: User's selected answers
    - **user_id**: Optional user ID (must match the signed-in user)
    """
    effective_user_id = _own_user_id(current_user, user_id)
    
    try:
        # Verify document belongs to user
        document = await doc_service.get_document(doc_id, effective_user_id)
        if not document:
            raise HTTPException(status_code=404, detail="Document not found")
        
        # Calculate score
        correct = 0
        total = len(request.questions)
        
        # Convert user_answers keys to strings for consistency
        user_answers_dict = {str(k): v for k, v in request.user_answers.items()}
        
        for idx, question in enumerate(request.questions):
            user_answer = user_answers_dict.get(str(idx))
            if user_answer == question.get("correct"):
                correct += 1
        
        score = {
            "correct": correct,
            "total": total,
            "percentage": round((correct / total * 100) if total > 0 else 0)
        }
        
        logger.info(f"Quiz submission - User: {effective_user_id}, Doc: {doc_id}, Score: {score}")
        
        # Create quiz attempt
        attempt_id = f"attempt_{uuid.uuid4().hex[:12]}"
        quiz_attempt = QuizAttempt(
            id=attempt_id,
            user_id=effective_user_id,
            document_id=doc_id,
            questions=request.questions,
            user_answers=user_answers_dict,  # Store as strings
            score=score,
            created_at=datetime.now()
        )
        
        # Save to the data store (works with MongoDB and the in-memory store)
        await data_store.add_document_quiz_attempt(quiz_attempt.model_dump())
        
        logger.info(f"Quiz attempt saved: {attempt_id}")
        
        return QuizAttemptResponse(**quiz_attempt.model_dump())
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Submit quiz error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to submit quiz: {str(e)}"
        )


@router.get("/{doc_id}/quiz/latest", response_model=QuizAttemptResponse)
async def get_latest_quiz_attempt(
    doc_id: str,
    user_id: Optional[str] = Query(None),
    current_user: Dict[str, Any] = Depends(get_current_active_user),
    doc_service: DocumentService = Depends(get_document_service),
    data_store=Depends(get_data_store),
):
    """
    Get the latest quiz attempt for a document.
    
    - **doc_id**: Document ID
    - **user_id**: Optional user ID (must match the signed-in user)
    """
    effective_user_id = _own_user_id(current_user, user_id)
    
    try:
        # Verify document belongs to user
        document = await doc_service.get_document(doc_id, effective_user_id)
        if not document:
            raise HTTPException(status_code=404, detail="Document not found")
        
        # Get latest attempt
        attempt_data = await data_store.get_latest_document_quiz_attempt(doc_id, effective_user_id)
        
        if not attempt_data:
            logger.info(f"No quiz attempt found for doc: {doc_id}, user: {effective_user_id}")
            raise HTTPException(status_code=404, detail="No quiz attempts found")
        
        logger.info(f"Retrieved quiz attempt: {attempt_data.get('id')} for doc: {doc_id}")
        logger.info(f"Attempt has {len(attempt_data.get('questions', []))} questions and {len(attempt_data.get('user_answers', {}))} answers")
        
        return QuizAttemptResponse(**attempt_data)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Get quiz attempt error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve quiz attempt: {str(e)}"
        )
