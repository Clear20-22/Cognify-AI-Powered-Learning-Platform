"""
Authentication Routes - Sign up, sign in, and own-account endpoints
"""

from datetime import datetime
from typing import Any, Optional
from fastapi import APIRouter, HTTPException, status, Depends, Request, Response
from fastapi.responses import JSONResponse
import logging
from app.schemas.auth import (
    SignUpRequest,
    SignInRequest,
    TokenResponse,
    CurrentUserResponse,
    ProfileUpdateRequest,
    ChangePasswordRequest,
    DeleteAccountRequest,
    GoogleSignInRequest,
    PasswordResetRequest,
    PasswordResetConfirmRequest,
    EmailVerificationConfirmRequest,
)
from app.services.user_service import UserService, AccountLockedError, AccountDisabledError
from app.api.deps import get_user_service, get_current_active_user
from app.core.config import get_settings
from app.core.security import auth_rate_limiter

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth")


def _iso(value: Any) -> Optional[str]:
    """Return a stored timestamp as an ISO string (older documents may hold datetimes)."""
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value) if value else None


def _token_response(result: dict) -> TokenResponse:
    """Build the token response from a user service result."""
    user = result["user"]
    return TokenResponse(
        access_token=result["access_token"],
        token_type=result["token_type"],
        user_id=user["id"],
        email=user["email"],
        full_name=user.get("full_name", user.get("name", "")),
        role=user["role"],
        created_at=_iso(user.get("created_at")),
        teacher_request=user.get("teacher_request")
    )


def _client_ip(request: Request) -> str:
    """Client IP as seen by the server (behind a proxy, run uvicorn with --proxy-headers)."""
    return request.client.host if request.client else "unknown"


def _check_ip_limit(kind: str, request: Request, limit: int) -> str:
    """Raise 429 when this IP is over ``limit`` for ``kind`` in the window (A3)."""
    key = f"{kind}:{_client_ip(request)}"
    window = get_settings().AUTH_RATE_LIMIT_WINDOW_MINUTES * 60
    retry = auth_rate_limiter.retry_after(key, limit, window)
    if retry is not None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many attempts from this network. Please try again later.",
            headers={"Retry-After": str(retry)},
        )
    return key


def _cookie_secure() -> bool:
    """Browsers drop SameSite=None cookies that are not Secure, so force Secure then (A5)."""
    settings = get_settings()
    return settings.REFRESH_COOKIE_SECURE or settings.REFRESH_COOKIE_SAMESITE.lower() == "none"


def _set_refresh_cookie(response: Response, refresh_token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        value=refresh_token,
        httponly=True,
        secure=_cookie_secure(),
        samesite=settings.REFRESH_COOKIE_SAMESITE,
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60,
        path="/api/auth",
    )


def _clear_refresh_cookie(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        path="/api/auth",
        secure=_cookie_secure(),
        samesite=settings.REFRESH_COOKIE_SAMESITE,
    )


def _current_user_response(user: dict) -> CurrentUserResponse:
    """Build the own-profile response from a user document."""
    return CurrentUserResponse(
        user_id=str(user.get("id") or user.get("_id")),
        email=user["email"],
        full_name=user.get("full_name", user.get("name", "")),
        role=user["role"],
        is_active=user.get("is_active", True),
        created_at=_iso(user.get("created_at")),
        teacher_request=user.get("teacher_request"),
        consent_required=user.get("consent") is False,
    )


@router.post("/signup", response_model=TokenResponse)
async def sign_up(
    request: SignUpRequest,
    http_request: Request,
    response: Response,
    user_service: UserService = Depends(get_user_service)
):
    """
    Sign up a new user with email, password, and role (student or teacher).

    Creates a user account and returns authentication token.
    Limited per client IP (A3) to slow down automated account creation.
    """
    key = _check_ip_limit("signup", http_request, get_settings().SIGNUP_PER_IP)
    auth_rate_limiter.hit(key, get_settings().AUTH_RATE_LIMIT_WINDOW_MINUTES * 60)
    try:
        result = await user_service.create_user(
            email=request.email,
            password=request.password,
            full_name=request.fullName,
            role=request.role,
            consent=request.consent,
            self_signup=True,
            teacher_invite_code=request.teacherInviteCode
        )
        if result.get("refresh_token"):
            _set_refresh_cookie(response, result["refresh_token"])
        return _token_response(result)

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Sign up error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create account. Please try again."
        )


@router.post("/signin", response_model=TokenResponse)
async def sign_in(
    request: SignInRequest,
    http_request: Request,
    response: Response,
    user_service: UserService = Depends(get_user_service)
):
    """
    Sign in with email and password.

    Returns authentication token for authenticated user. After repeated
    failed attempts the account is temporarily locked (HTTP 429). Failed
    attempts are also limited per client IP across all accounts (A3).
    """
    key = _check_ip_limit("signin-failed", http_request, get_settings().SIGNIN_FAILED_PER_IP)
    try:
        result = await user_service.authenticate_user(
            email=request.email,
            password=request.password
        )
        if result.get("refresh_token"):
            _set_refresh_cookie(response, result["refresh_token"])
        return _token_response(result)

    except AccountLockedError as e:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(e)
        )
    except AccountDisabledError as e:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(e)
        )
    except ValueError as e:
        auth_rate_limiter.hit(key, get_settings().AUTH_RATE_LIMIT_WINDOW_MINUTES * 60)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Sign in error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to sign in. Please try again."
        )


@router.post("/google", response_model=TokenResponse)
async def sign_in_with_google(
    request: GoogleSignInRequest,
    http_request: Request,
    response: Response,
    user_service: UserService = Depends(get_user_service),
):
    """Verify a Google credential and create or sign in to the Cognify account (A7)."""
    key = _check_ip_limit("google-signin", http_request, get_settings().SIGNUP_PER_IP)
    auth_rate_limiter.hit(key, get_settings().AUTH_RATE_LIMIT_WINDOW_MINUTES * 60)
    try:
        result = await user_service.authenticate_google(request.credential)
        if result.get("refresh_token"):
            _set_refresh_cookie(response, result["refresh_token"])
        return _token_response(result)
    except AccountDisabledError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(e))
    except Exception as e:
        logger.error("Google sign-in error: %s", e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to sign in with Google.",
        )


@router.post("/refresh")
async def refresh_session(
    request: Request,
    response: Response,
    user_service: UserService = Depends(get_user_service),
):
    """Rotate the refresh cookie and return a short-lived access token (A5)."""
    settings = get_settings()
    refresh_token = request.cookies.get(settings.REFRESH_COOKIE_NAME)
    if not refresh_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh session required")

    result = await user_service.refresh_session(refresh_token)
    if not result:
        _clear_refresh_cookie(response)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh session is invalid or expired")

    # Inside the grace window no new cookie is issued (the browser already has it).
    if result.get("refresh_token"):
        _set_refresh_cookie(response, result["refresh_token"])
    return _token_response(result)


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    user_service: UserService = Depends(get_user_service),
):
    """Clear and revoke the current refresh cookie."""
    settings = get_settings()
    refresh_token = request.cookies.get(settings.REFRESH_COOKIE_NAME)
    if refresh_token:
        await user_service.revoke_refresh_token(refresh_token)
    _clear_refresh_cookie(response)
    return {"message": "Signed out"}


@router.post("/logout-everywhere", status_code=status.HTTP_204_NO_CONTENT)
async def logout_everywhere(
    response: Response,
    current_user: dict = Depends(get_current_active_user),
    user_service: UserService = Depends(get_user_service),
):
    """Invalidate all access and refresh sessions for the user (A5)."""
    user_id = str(current_user.get("id") or current_user.get("_id"))
    await user_service.logout_everywhere(user_id)
    _clear_refresh_cookie(response)


@router.get("/me", response_model=CurrentUserResponse)
async def get_me(current_user: dict = Depends(get_current_active_user)):
    """Get the authenticated user's own profile, including role."""
    return _current_user_response(current_user)


@router.post("/consent", response_model=CurrentUserResponse)
async def accept_consent(
    current_user: dict = Depends(get_current_active_user),
    user_service: UserService = Depends(get_user_service)
):
    """Accept the Privacy Policy and Terms (A6), e.g. for an admin-created account."""
    user_id = str(current_user.get("id") or current_user.get("_id"))
    user = await user_service.record_consent(user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return _current_user_response(user)


@router.patch("/me", response_model=CurrentUserResponse)
async def update_me(
    request: ProfileUpdateRequest,
    current_user: dict = Depends(get_current_active_user),
    user_service: UserService = Depends(get_user_service)
):
    """Update the authenticated user's own profile name (FR-AUTH-10)."""
    updates = request.model_dump(exclude_none=True)
    if not updates:
        return _current_user_response(current_user)

    user_id = str(current_user.get("id") or current_user.get("_id"))
    user = await user_service.update_user(user_id, updates)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    return _current_user_response(user)


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    request: ChangePasswordRequest,
    response: Response,
    current_user: dict = Depends(get_current_active_user),
    user_service: UserService = Depends(get_user_service)
):
    """Change password after confirming the current password (FR-AUTH-10)."""
    user_id = str(current_user.get("id") or current_user.get("_id"))
    try:
        new_refresh = await user_service.change_password(
            user_id,
            request.current_password,
            request.new_password
        )
        # Other devices are signed out; this one keeps a fresh session (A5).
        if new_refresh:
            _set_refresh_cookie(response, new_refresh)
    except AccountLockedError as e:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(e)
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.get("/export")
async def export_account(
    current_user: dict = Depends(get_current_active_user),
    user_service: UserService = Depends(get_user_service),
):
    """Download a portable JSON export of the account owner's data (A6)."""
    user_id = str(current_user.get("id") or current_user.get("_id"))
    try:
        export = await user_service.export_account(user_id)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    return JSONResponse(
        content=export,
        headers={"Content-Disposition": 'attachment; filename="cognify-account-export.json"'},
    )


@router.post("/delete", status_code=status.HTTP_204_NO_CONTENT)
async def delete_account(
    request: DeleteAccountRequest,
    http_request: Request,
    current_user: dict = Depends(get_current_active_user),
    user_service: UserService = Depends(get_user_service),
):
    """Deactivate and scrub the current account after password confirmation (A6)."""
    user_id = str(current_user.get("id") or current_user.get("_id"))
    try:
        await user_service.delete_account(user_id, request.password)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    try:
        from app.api.v1.live import get_live_service

        await get_live_service(http_request).notifications.delete_user_data(user_id)
    except Exception as exc:
        # Account deletion already succeeded. Avoid leaking private details or
        # turning it into a misleading retryable response after that point.
        logger.error("Deleted account notification cleanup failed (%s)", type(exc).__name__)


@router.post("/password-reset/request")
async def request_password_reset(
    request: PasswordResetRequest,
    http_request: Request,
    user_service: UserService = Depends(get_user_service)
):
    """Request a password-reset email (A1). The response is intentionally non-specific."""
    key = _check_ip_limit("password-reset-request", http_request, 5)
    auth_rate_limiter.hit(key, get_settings().AUTH_RATE_LIMIT_WINDOW_MINUTES * 60)
    await user_service.request_password_reset(request.email)
    return {"message": "If this email is registered, a password-reset link has been sent."}


@router.post("/password-reset/confirm")
async def confirm_password_reset(
    request: PasswordResetConfirmRequest,
    http_request: Request,
    user_service: UserService = Depends(get_user_service)
):
    """Set a new password using a valid, unexpired reset token (A1)."""
    key = _check_ip_limit("password-reset-confirm", http_request, 10)
    auth_rate_limiter.hit(key, get_settings().AUTH_RATE_LIMIT_WINDOW_MINUTES * 60)
    changed = await user_service.reset_password(request.token, request.new_password)
    if not changed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password reset link is invalid or has expired.",
        )
    return {"message": "Password updated successfully."}


@router.post("/email-verification/resend")
async def resend_email_verification(
    http_request: Request,
    current_user: dict = Depends(get_current_active_user),
    user_service: UserService = Depends(get_user_service)
):
    """Send a fresh verification link to the authenticated user (A1)."""
    key = _check_ip_limit("email-verification-resend", http_request, 5)
    auth_rate_limiter.hit(key, get_settings().AUTH_RATE_LIMIT_WINDOW_MINUTES * 60)
    user_id = str(current_user.get("id") or current_user.get("_id"))
    await user_service.issue_email_verification(user_id, current_user["email"])
    return {"message": "Verification email sent."}


@router.post("/email-verification/confirm")
async def confirm_email_verification(
    request: EmailVerificationConfirmRequest,
    http_request: Request,
    user_service: UserService = Depends(get_user_service)
):
    """Verify an account using the token in the signup email (A1)."""
    key = _check_ip_limit("email-verification-confirm", http_request, 10)
    auth_rate_limiter.hit(key, get_settings().AUTH_RATE_LIMIT_WINDOW_MINUTES * 60)
    verified = await user_service.verify_email(request.token)
    if not verified:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email verification link is invalid or has expired.",
        )
    return {"message": "Email verified successfully."}
