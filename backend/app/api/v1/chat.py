"""
Chat Routes - Chat and messaging endpoints
"""

from fastapi import APIRouter, HTTPException, status, Depends
import logging
from typing import Any, Dict, List
from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    ChatCreateRequest,
    ChatCreateResponse,
    ChatDetailResponse,
    MessageResponse
)
from app.services.ai_service import AITimeoutError, AIRateLimitError, enforce_ai_rate_limit
from app.services.chat_service import ChatService
from app.api.deps import get_chat_service, get_usage_service, get_current_active_user
from app.api.v1.usage import quota_exceeded_http
from app.services.usage_service import AIQuotaExceededError, UsageService

logger = logging.getLogger(__name__)
router = APIRouter()


def _ensure_same_user(requested_id: str | None, current_user: Dict[str, Any]) -> str:
    """The user is the one in the token; a different user_id in the request is rejected (403)."""
    if requested_id and requested_id != current_user["id"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only use chat as yourself",
        )
    return current_user["id"]


async def _get_own_chat(chat_service: ChatService, chat_id: str, current_user: Dict[str, Any]) -> Dict[str, Any] | None:
    """Return the chat if it is the current user's; 403 if it belongs to someone else."""
    chat = await chat_service.get_chat(chat_id)
    if chat and chat.get("user_id") != current_user["id"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this chat",
        )
    return chat


@router.post("/chat", response_model=ChatResponse)
async def send_message(
    request: ChatRequest,
    chat_service: ChatService = Depends(get_chat_service),
    usage_service: UsageService = Depends(get_usage_service),
    current_user: Dict[str, Any] = Depends(get_current_active_user),
):
    """
    Send a message and get an AI response (requires sign-in).
    
    This is the main chat endpoint for conversational learning. The user is taken
    from the access token; the conversation history is saved under that user.
    """
    try:
        if not request.message.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Message cannot be empty"
            )

        user_id = _ensure_same_user(request.user_id, current_user)
        if request.chat_id:
            await _get_own_chat(chat_service, request.chat_id, current_user)

        enforce_ai_rate_limit(f"ai_user:{user_id}")
        await usage_service.enforce(user_id)
        
        logger.info(f"💬 Processing chat message: {request.message[:50]}...")
        
        result = await chat_service.send_message(
            message=request.message,
            user_id=user_id,
            context=request.context,
            chat_id=request.chat_id
        )
        await usage_service.record(user_id, "chat", request.message, result.get("response"))
        
        return ChatResponse(**result)
        
    except AIQuotaExceededError as e:
        raise quota_exceeded_http(e)
    except AIRateLimitError as e:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(e),
            headers={"Retry-After": str(e.retry_after)},
        )
    except AITimeoutError as e:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail=str(e),
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Chat error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process chat: {str(e)}"
        )


@router.post("/chats", response_model=ChatCreateResponse)
async def create_chat(
    request: ChatCreateRequest,
    chat_service: ChatService = Depends(get_chat_service),
    usage_service: UsageService = Depends(get_usage_service),
    current_user: Dict[str, Any] = Depends(get_current_active_user),
):
    """
    Create a new chat conversation with AI-generated content (requires sign-in).
    
    This generates an educational conversation on a specific topic, owned by the
    user in the access token.
    """
    try:
        user_id = _ensure_same_user(request.user_id, current_user)
        enforce_ai_rate_limit(f"ai_user:{user_id}")
        await usage_service.enforce(user_id)
        logger.info(f"📝 Creating chat: {request.topic} ({request.difficulty})")
        
        result = await chat_service.create_chat(
            user_id=user_id,
            topic=request.topic,
            difficulty=request.difficulty
        )
        
        chat = result["chat"]
        await usage_service.record(
            user_id, "chat", request.topic,
            " ".join(m.get("content", "") for m in chat.get("messages", [])),
        )
        
        # Convert messages to response format
        messages = [MessageResponse(**msg) for msg in chat.get("messages", [])]
        
        return ChatCreateResponse(
            success=True,
            chat_id=result["chat_id"],
            topic=chat["topic"],
            difficulty=chat["difficulty"],
            messages=messages,
            message="Chat created successfully"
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
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail=str(e),
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Create chat error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create chat: {str(e)}"
        )


@router.get("/chats/{chat_id}", response_model=ChatDetailResponse)
async def get_chat(
    chat_id: str,
    chat_service: ChatService = Depends(get_chat_service),
    current_user: Dict[str, Any] = Depends(get_current_active_user),
):
    """Get one of your chats by ID (403 if it belongs to someone else)."""
    chat = await _get_own_chat(chat_service, chat_id, current_user)
    
    if not chat:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat not found"
        )
    
    # Convert messages to response format
    messages = []
    for msg in chat.get("messages", []):
        # Handle both formats: {from_user, text} and {role, content}
        role = msg.get("role") or ("user" if msg.get("from_user") == "user" else "assistant")
        content = msg.get("content") or msg.get("text", "")
        messages.append(MessageResponse(role=role, content=content))
    
    return ChatDetailResponse(
        id=chat.get("id", chat_id),
        user_id=chat["user_id"],
        topic=chat["topic"],
        difficulty=chat["difficulty"],
        messages=messages,
        created_at=chat["created_at"]
    )


@router.get("/users/{user_id}/chats")
async def get_user_chats(
    user_id: str,
    chat_service: ChatService = Depends(get_chat_service),
    current_user: Dict[str, Any] = Depends(get_current_active_user),
):
    """Get your own chats (403 when asking for another user's)."""
    _ensure_same_user(user_id, current_user)
    chats = await chat_service.get_user_chats(user_id)
    
    return {
        "user_id": user_id,
        "total": len(chats),
        "chats": chats
    }
