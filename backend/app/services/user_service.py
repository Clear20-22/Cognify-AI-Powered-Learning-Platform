"""
User Service - Handles user-related operations
"""

import hmac
import logging
import smtplib
import asyncio
from email.message import EmailMessage
from secrets import token_urlsafe
from typing import Optional, Dict, Any, List
from datetime import datetime, timedelta
from app.core.config import get_settings
from app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
    create_url_token,
    hash_url_token,
)
from app.core.utils import generate_uuid, sanitize_dict
from app.db.base import MongoDataStore
from app.models.user import UserRole

try:
    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token as google_id_token
except ImportError:
    google_requests = None
    google_id_token = None

logger = logging.getLogger(__name__)

# Fields that must never leave the service layer
PRIVATE_USER_FIELDS = [
    "hashed_password",
    "password",
    "failed_login_attempts",
    "first_failed_login_at",
    "locked_until",
    "refresh_token_hash",
    "refresh_token_expires_at",
    "refresh_sessions",
    "token_version",
    "email_verification_token_hash",
    "password_reset_token_hash",
]

INVALID_CREDENTIALS_MESSAGE = "Invalid email or password"


class AccountLockedError(Exception):
    """Raised when sign-in is blocked after too many failed attempts (NFR-SEC-07)."""


class AccountDisabledError(Exception):
    """Raised when a deactivated user tries to sign in (FR-AUTH-09)."""


def get_user_role(user: Dict[str, Any]) -> UserRole:
    """Return a user's role, treating missing or unknown values as student."""
    try:
        return UserRole(user.get("role") or UserRole.STUDENT)
    except ValueError:
        return UserRole.STUDENT


def _admin_emails() -> set:
    """Emails configured to receive the admin role."""
    raw = get_settings().ADMIN_EMAILS
    return {email.strip().lower() for email in raw.split(",") if email.strip()}


def _teacher_invite_codes() -> List[str]:
    """Invite codes that make a new account a teacher without approval (A4)."""
    raw = get_settings().TEACHER_INVITE_CODES
    return [code.strip() for code in raw.split(",") if code.strip()]


def _valid_teacher_invite(code: Optional[str]) -> bool:
    """Constant-time check of a sign-up invite code against the configured list."""
    if not code:
        return False
    supplied = code.strip().encode()
    return any(hmac.compare_digest(supplied, valid.encode()) for valid in _teacher_invite_codes())


TEACHER_REQUEST_PENDING = "pending"
TEACHER_REQUEST_DECLINED = "declined"


def _parse_time(value: Optional[str]) -> Optional[datetime]:
    """Parse an ISO timestamp stored on a user document."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def _json_safe(value: Any) -> Any:
    """Convert Mongo/ObjectId/datetime values into JSON-safe export values."""
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    if isinstance(value, tuple):
        return [_json_safe(item) for item in value]
    if isinstance(value, (datetime,)):
        return value.isoformat()
    if isinstance(value, (bytes, bytearray)):
        return None
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


class UserService:
    """Service for handling user operations."""

    def __init__(self, data_store: MongoDataStore):
        self.data_store = data_store

    async def authenticate_google(self, credential: str) -> Dict[str, Any]:
        """Verify a Google ID token and create or sign in to a Cognify account (A7)."""
        settings = get_settings()
        if not settings.GOOGLE_CLIENT_ID:
            raise ValueError("Google sign-in is not configured")
        if google_id_token is None or google_requests is None:
            raise RuntimeError("Google authentication dependency is not installed")

        try:
            claims = await asyncio.to_thread(
                google_id_token.verify_oauth2_token,
                credential,
                google_requests.Request(),
                settings.GOOGLE_CLIENT_ID,
            )
        except Exception as exc:
            logger.warning("Google ID token verification failed")
            raise ValueError("Invalid Google credential") from exc

        if claims.get("email_verified") is not True:
            raise ValueError("Google account email is not verified")

        raw_email = claims.get("email")
        google_subject = claims.get("sub")
        if not isinstance(raw_email, str) or not raw_email.strip():
            raise ValueError("Google credential did not include an email")
        if not isinstance(google_subject, str) or not google_subject:
            raise ValueError("Google credential did not include a subject")
        email = raw_email.strip().lower()
        full_name = str(claims.get("name") or email.split("@")[0]).strip()
        user = await self.data_store.get_user_by_email(email)
        user_id = str(user.get("id") or user.get("_id")) if user else None

        if not user:
            user_id = f"user_{generate_uuid()}"
            role = UserRole.ADMIN if email in _admin_emails() else UserRole.STUDENT
            user_data = {
                "email": email,
                "full_name": full_name[:100],
                "hashed_password": hash_password(token_urlsafe(48)),
                "role": role.value,
                "created_at": datetime.now().isoformat(),
                "is_active": True,
                "auth_provider": "google",
                "google_subject": claims.get("sub"),
                "email_verified": True,
                # Google sign-up skips the consent checkbox, so ask at first sign-in (A6)
                "consent": False,
                "consent_source": "google",
                "preferences": {},
                "learning_stats": {},
            }
            user = await self.data_store.add_user(user_id, user_data)
        elif not user.get("is_active", True):
            raise AccountDisabledError("This account has been deactivated. Contact an administrator.")
        else:
            stored_subject = user.get("google_subject")
            if stored_subject and stored_subject != google_subject:
                raise ValueError("Google account does not match this Cognify account")
            if not stored_subject:
                # Link only after Google verified the email. Replace the password
                # so an attacker who previously registered this email cannot retain access.
                await self.data_store.update_user(
                    user_id,
                    {
                        "auth_provider": "google",
                        "google_subject": google_subject,
                        "hashed_password": hash_password(token_urlsafe(48)),
                        "email_verified": True,
                        "refresh_token_hash": None,
                        "refresh_token_expires_at": None,
                        "refresh_sessions": [],
                        "token_version": int(user.get("token_version", 0)) + 1,
                    },
                )
                user = await self.data_store.get_user(user_id) or user

        user_id = str(user.get("id") or user.get("_id"))
        role = get_user_role(user)
        if email in _admin_emails() and role != UserRole.ADMIN:
            role = UserRole.ADMIN
            user = await self.data_store.update_user(user_id, {"role": role.value}) or user
        # Carry the current token_version (linking just bumped it) and open a refresh session (A5)
        access_token = self._build_token(user_id, email, role, int(user.get("token_version", 0)))
        refresh_token = await self.issue_refresh_token(user_id)
        return {
            "success": True,
            "user": self._safe(user),
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
        }

    async def _send_email(self, recipient: str, subject: str, body: str) -> None:
        """Send an email through the configured SMTP server."""
        settings = get_settings()
        if not settings.SMTP_HOST or not settings.SMTP_FROM:
            logger.warning("SMTP is not configured; email delivery was skipped")
            return
        await asyncio.to_thread(
            self._send_email_sync,
            recipient,
            subject,
            body,
        )

    def _send_email_sync(self, recipient: str, subject: str, body: str) -> None:
        """Run blocking SMTP delivery in a worker thread."""
        settings = get_settings()
        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = settings.SMTP_FROM
        message["To"] = recipient
        message.set_content(body)

        try:
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as smtp:
                if settings.SMTP_USE_TLS:
                    smtp.starttls()
                if settings.SMTP_USER:
                    smtp.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                smtp.send_message(message)
        except (smtplib.SMTPException, OSError) as exc:
            logger.error("Failed to send authentication email: %s", exc)

    def _build_token(
        self,
        user_id: str,
        email: str,
        role: UserRole,
        token_version: int = 0,
    ) -> str:
        """Create a JWT carrying the user identifier and role (FR-AUTH-06)."""
        return create_access_token(
            data={
                "sub": user_id,
                "email": email,
                "role": role.value,
                "token_version": token_version,
            }
        )

    async def issue_email_verification(self, user_id: str, email: str) -> str:
        """Create and email a time-limited verification token (A1)."""
        token = create_url_token()
        expires = datetime.now() + timedelta(
            minutes=get_settings().EMAIL_VERIFICATION_TOKEN_MINUTES
        )
        await self.data_store.update_user(
            user_id,
            {
                "email_verification_token_hash": hash_url_token(token),
                "email_verification_expires_at": expires.isoformat(),
            },
        )
        link = f"{get_settings().FRONTEND_URL.rstrip('/')}/verify-email?token={token}"
        await self._send_email(
            email,
            "Verify your Cognify email",
            f"Verify your Cognify account by opening this link:\n\n{link}\n",
        )
        return token

    async def verify_email(self, token: str) -> bool:
        """Verify an account if the supplied token is valid and unexpired (A1)."""
        token_hash = hash_url_token(token)
        now = datetime.now()
        for user in await self.data_store.list_users(limit=10000):
            if hmac.compare_digest(user.get("email_verification_token_hash") or "", token_hash):
                expires = _parse_time(user.get("email_verification_expires_at"))
                if expires and expires > now:
                    user_id = str(user.get("id") or user.get("_id"))
                    await self.data_store.update_user(
                        user_id,
                        {
                            "email_verified": True,
                            "email_verification_token_hash": None,
                            "email_verification_expires_at": None,
                        },
                    )
                    return True
                return False
        return False

    async def request_password_reset(self, email: str) -> None:
        """Issue a reset token without revealing whether the account exists (A1)."""
        user = await self.data_store.get_user_by_email(email)
        if not user:
            return
        token = create_url_token()
        expires = datetime.now() + timedelta(
            minutes=get_settings().PASSWORD_RESET_TOKEN_MINUTES
        )
        user_id = str(user.get("id") or user.get("_id"))
        await self.data_store.update_user(
            user_id,
            {
                "password_reset_token_hash": hash_url_token(token),
                "password_reset_expires_at": expires.isoformat(),
            },
        )
        link = f"{get_settings().FRONTEND_URL.rstrip('/')}/reset-password?token={token}"
        await self._send_email(
            email,
            "Reset your Cognify password",
            f"Reset your Cognify password by opening this link:\n\n{link}\n",
        )

    async def reset_password(self, token: str, new_password: str) -> bool:
        """Reset a password with a valid, unexpired token (A1)."""
        token_hash = hash_url_token(token)
        now = datetime.now()
        for user in await self.data_store.list_users(limit=10000):
            if hmac.compare_digest(user.get("password_reset_token_hash") or "", token_hash):
                expires = _parse_time(user.get("password_reset_expires_at"))
                if expires and expires > now:
                    user_id = str(user.get("id") or user.get("_id"))
                    await self.data_store.update_user(
                        user_id,
                        {
                            "hashed_password": hash_password(new_password),
                            "password_reset_token_hash": None,
                            "password_reset_expires_at": None,
                            "failed_login_attempts": 0,
                            "first_failed_login_at": None,
                            "locked_until": None,
                            # A reset ends every existing session (A5): a thief loses access.
                            "token_version": int(user.get("token_version", 0)) + 1,
                            "refresh_sessions": [],
                            "refresh_token_hash": None,
                            "refresh_token_expires_at": None,
                        },
                    )
                    return True
                return False
        return False

    def _safe(self, user: Dict[str, Any]) -> Dict[str, Any]:
        """Strip private fields and normalise the role."""
        safe_user = sanitize_dict(user, exclude_keys=PRIVATE_USER_FIELDS)
        safe_user["role"] = get_user_role(user).value
        return safe_user

    async def delete_account(self, user_id: str, password: str) -> bool:
        """Deactivate and scrub the authenticated user's account (A6)."""
        user = await self.data_store.get_user(user_id)
        if not user:
            return False
        hashed_password = user.get("hashed_password") or user.get("password", "")
        if not verify_password(password, hashed_password):
            raise ValueError("Password is incorrect")

        # Teacher-owned courses and classrooms hold other people's work, so they are
        # not deleted silently; the owner must delete or hand them over first.
        owned_courses = [
            c for c in await self.data_store.list_courses(limit=10000)
            if c.get("owner_id") == user_id
        ]
        owned_classrooms = await self.data_store.list_classrooms({"teacher_id": user_id}, limit=10000)
        if owned_courses or owned_classrooms:
            raise ValueError(
                f"You still own {len(owned_courses)} course(s) and {len(owned_classrooms)} classroom(s). "
                "Delete them or ask an admin to transfer them before deleting your account."
            )

        # Remove the user from every course and classroom they joined
        for course in await self.data_store.list_courses(limit=10000):
            enrolled = course.get("enrolled_student_ids") or []
            if user_id in enrolled:
                await self.data_store.update_course(
                    str(course.get("id") or course.get("_id")),
                    {"enrolled_student_ids": [sid for sid in enrolled if sid != user_id]},
                )
        for classroom in await self.data_store.list_classrooms({}, limit=10000):
            if user_id in (classroom.get("student_ids") or []):
                await self.data_store.remove_classroom_student(
                    str(classroom.get("id") or classroom.get("_id")), user_id
                )

        notes = await self.data_store.get_user_notes(user_id, limit=10000)
        for note in notes:
            await self.data_store.delete_note(str(note.get("id") or note.get("_id")))

        if hasattr(self.data_store, "delete_chats_by_user"):
            await self.data_store.delete_chats_by_user(user_id)

        exams = await self.data_store.get_user_exams(user_id)
        for exam in exams:
            await self.data_store.delete_exam(str(exam.get("id") or exam.get("_id")))

        documents = await self.data_store.list_documents(user_id, limit=10000)
        for document in documents:
            for file_key in ("gridfs_id", "file_id"):
                file_id = document.get(file_key)
                if file_id:
                    await self.data_store.delete_document_file(str(file_id))
            await self.data_store.delete_document(str(document.get("id") or document.get("_id")), user_id)

        await self.data_store.delete_quiz_attempts({"user_id": user_id})
        await self.data_store.delete_quiz_attempts({"student_id": user_id})
        await self.data_store.delete_submissions({"user_id": user_id})
        await self.data_store.delete_submissions({"student_id": user_id})
        await self.data_store.delete_document_quiz_attempts_by_user(user_id)
        await self.data_store.delete_ai_usage_by_user(user_id)

        await self.data_store.update_user(
            user_id,
            {
                "is_active": False,
                "deleted_at": datetime.now().isoformat(),
                "full_name": "Deleted User",
                "email": f"deleted-{generate_uuid()}@deleted.invalid",
                "hashed_password": hash_password(generate_uuid()),
                "refresh_token_hash": None,
                "refresh_token_expires_at": None,
                "refresh_sessions": [],
                "token_version": int(user.get("token_version", 0)) + 1,
            },
        )
        return True

    async def issue_refresh_token(self, user_id: str) -> str:
        """Create one opaque refresh token and store only its hash."""
        token = create_url_token()
        expires = datetime.now() + timedelta(days=get_settings().REFRESH_TOKEN_EXPIRE_DAYS)
        user = await self.data_store.get_user(user_id) or {}
        sessions = list(user.get("refresh_sessions") or [])
        sessions = [
            session for session in sessions
            if _parse_time(session.get("expires_at")) and _parse_time(session.get("expires_at")) > datetime.now()
        ]
        sessions.append({
            "hash": hash_url_token(token),
            "expires_at": expires.isoformat(),
            "grace_hash": None,
            "grace_expires_at": None,
        })
        await self.data_store.update_user(
            user_id,
            {
                "refresh_sessions": sessions[-20:],
                "refresh_token_hash": sessions[-1]["hash"],
                "refresh_token_expires_at": expires.isoformat(),
            },
        )
        return token

    async def refresh_session(self, refresh_token: str) -> Optional[Dict[str, Any]]:
        """Rotate a refresh token and return a new access/refresh pair.

        - Current token: rotated; the old hash stays valid for a 60 s grace
          window so parallel tabs do not log each other out.
        - Token inside the grace window: a new access token only, no second
          rotation (the browser already holds the newer cookie).
        - Old token replayed after the grace window: treated as reuse of a
          stolen token, and that session is revoked.
        """
        token_hash = hash_url_token(refresh_token)
        now = datetime.now()

        def _same(value: Optional[str]) -> bool:
            return bool(value) and hmac.compare_digest(value, token_hash)

        for user in await self.data_store.list_users(limit=10000):
            sessions = list(user.get("refresh_sessions") or [])
            if not sessions and user.get("refresh_token_hash"):
                sessions = [{
                    "hash": user["refresh_token_hash"],
                    "expires_at": user.get("refresh_token_expires_at"),
                    "grace_hash": None,
                    "grace_expires_at": None,
                }]

            matched_index = None
            match_kind = None
            for index, session in enumerate(sessions):
                expires = _parse_time(session.get("expires_at"))
                grace_expires = _parse_time(session.get("grace_expires_at"))
                if _same(session.get("hash")):
                    if expires and expires > now:
                        matched_index, match_kind = index, "current"
                    break
                if _same(session.get("grace_hash")):
                    if grace_expires and grace_expires > now and expires and expires > now:
                        matched_index, match_kind = index, "grace"
                    else:
                        matched_index, match_kind = index, "reuse"
                    break
            if matched_index is None:
                continue

            user_id = str(user.get("id") or user.get("_id"))
            if match_kind == "reuse":
                remaining = [s for i, s in enumerate(sessions) if i != matched_index]
                await self.data_store.update_user(
                    user_id,
                    {
                        "refresh_sessions": remaining,
                        "refresh_token_hash": remaining[-1]["hash"] if remaining else None,
                        "refresh_token_expires_at": remaining[-1]["expires_at"] if remaining else None,
                    },
                )
                logger.warning("Refresh token reuse detected; session revoked for user %s", user_id)
                return None
            if not user.get("is_active", True):
                return None

            role = get_user_role(user)
            new_token = None
            if match_kind == "current":
                new_token = create_url_token()
                new_expires = now + timedelta(days=get_settings().REFRESH_TOKEN_EXPIRE_DAYS)
                old_hash = sessions[matched_index].get("hash")
                sessions[matched_index] = {
                    "hash": hash_url_token(new_token),
                    "expires_at": new_expires.isoformat(),
                    "grace_hash": old_hash,
                    "grace_expires_at": (now + timedelta(seconds=60)).isoformat(),
                }
                await self.data_store.update_user(
                    user_id,
                    {
                        "refresh_sessions": sessions[-20:],
                        "refresh_token_hash": sessions[matched_index]["hash"],
                        "refresh_token_expires_at": new_expires.isoformat(),
                    },
                )
            access_token = self._build_token(
                user_id,
                user["email"],
                role,
                int(user.get("token_version", 0)),
            )
            return {
                "success": True,
                "user": self._safe(user),
                "access_token": access_token,
                "refresh_token": new_token,
                "token_type": "bearer",
            }
        return None

    async def revoke_refresh_token(self, refresh_token: str) -> bool:
        """Remove one refresh token/session (A5)."""
        token_hash = hash_url_token(refresh_token)
        for user in await self.data_store.list_users(limit=10000):
            sessions = list(user.get("refresh_sessions") or [])
            filtered = []
            removed = False
            for session in sessions:
                if hmac.compare_digest(session.get("hash") or "", token_hash):
                    removed = True
                    continue
                filtered.append(session)
            if removed:
                user_id = str(user.get("id") or user.get("_id"))
                await self.data_store.update_user(
                    user_id,
                    {
                        "refresh_sessions": filtered,
                        "refresh_token_hash": filtered[-1]["hash"] if filtered else None,
                        "refresh_token_expires_at": filtered[-1]["expires_at"] if filtered else None,
                    },
                )
                return True
        return False

    async def logout_everywhere(self, user_id: str) -> bool:
        """Invalidate every session by clearing refresh state and advancing token version."""
        user = await self.data_store.get_user(user_id)
        if not user:
            return False
        await self.data_store.update_user(
            user_id,
            {
                "refresh_token_hash": None,
                "refresh_token_expires_at": None,
                "refresh_sessions": [],
                "token_version": int(user.get("token_version", 0)) + 1,
            },
        )
        return True

    async def record_consent(self, user_id: str) -> Optional[Dict[str, Any]]:
        """Record that the user accepted the current Privacy Policy and Terms (A6)."""
        return await self.data_store.update_user(
            user_id,
            {
                "consent": True,
                "consent_source": "user",
                "consent_version": get_settings().CONSENT_VERSION,
                "consent_accepted_at": datetime.now().isoformat(),
            },
        )

    async def export_account(self, user_id: str) -> Dict[str, Any]:
        """Export account-owned data in one portable JSON structure (A6)."""
        user = await self.data_store.get_user(user_id)
        if not user:
            raise ValueError("User not found")

        safe_user = self._safe(user)
        notes = await self.data_store.get_user_notes(user_id, limit=10000)
        chats = await self.data_store.get_user_chats(user_id)
        exams = await self.data_store.get_user_exams(user_id)
        documents = await self.data_store.list_documents(user_id, limit=10000)
        quiz_attempts = await self.data_store.list_quiz_attempts({"user_id": user_id}, limit=10000)
        quiz_attempts += await self.data_store.list_quiz_attempts({"student_id": user_id}, limit=10000)
        submissions = await self.data_store.list_submissions({"user_id": user_id}, limit=10000)
        submissions += await self.data_store.list_submissions({"student_id": user_id}, limit=10000)
        document_quiz_attempts = await self.data_store.list_document_quiz_attempts(user_id)
        ai_usage = await self.data_store.list_ai_usage(user_id)

        return {
            "exported_at": _json_safe(datetime.now()),
            "profile": {
                "id": _json_safe(safe_user.get("id") or safe_user.get("_id")),
                "email": _json_safe(safe_user.get("email")),
                "full_name": _json_safe(safe_user.get("full_name")),
                "role": _json_safe(safe_user.get("role")),
                "created_at": _json_safe(safe_user.get("created_at")),
                "consent": _json_safe(safe_user.get("consent")),
                "consent_version": _json_safe(safe_user.get("consent_version")),
                "consent_accepted_at": _json_safe(safe_user.get("consent_accepted_at")),
            },
            "notes": [_json_safe(sanitize_dict(note)) for note in notes],
            "chats": [_json_safe(sanitize_dict(chat)) for chat in chats],
            "exams": [_json_safe(sanitize_dict(exam)) for exam in exams],
            "documents": [_json_safe(sanitize_dict(document)) for document in documents],
            "quiz_attempts": [_json_safe(attempt) for attempt in quiz_attempts],
            "submissions": [_json_safe(submission) for submission in submissions],
            "document_quiz_attempts": [_json_safe(attempt) for attempt in document_quiz_attempts],
            "ai_usage": [_json_safe(record) for record in ai_usage],
        }

    async def create_user(
        self,
        email: str,
        password: str,
        full_name: str,
        role: UserRole = UserRole.STUDENT,
        self_signup: bool = False,
        teacher_invite_code: Optional[str] = None,
        consent: bool = False,
        created_by_admin: bool = False
    ) -> Dict[str, Any]:
        """
        Create a new user with email and password.

        Args:
            email: User email address
            password: Plain text password
            full_name: User's full name
            role: Account role (student or teacher; admin via ADMIN_EMAILS only)
            self_signup: True for public sign-up. A self-registered teacher becomes a
                student with a pending teacher request unless the invite code is valid (A4).
            teacher_invite_code: Optional invite code for self-registered teachers

        Returns:
            Dictionary with user data and access token
        """
        try:
            # Check if user already exists
            existing_user = await self.data_store.get_user_by_email(email)
            if existing_user:
                raise ValueError("Email already registered")
            # Admin-created accounts have not seen the policy yet: they are asked at
            # first sign-in instead of getting a consent record nobody gave (A6).
            if not consent and not created_by_admin:
                raise ValueError("You must accept the Privacy Policy and Terms of Service")
            consent_given = bool(consent) and not created_by_admin

            teacher_request = None
            if email.lower() in _admin_emails():
                role = UserRole.ADMIN
            elif (
                self_signup
                and get_settings().TEACHER_SIGNUP_REQUIRES_APPROVAL
                and UserRole(role) == UserRole.TEACHER
                and not _valid_teacher_invite(teacher_invite_code)
            ):
                # Teacher powers only after an admin approves (A4). Until then the
                # account is a student everywhere in the app.
                role = UserRole.STUDENT
                teacher_request = TEACHER_REQUEST_PENDING

            # Hash password
            hashed_password = hash_password(password)

            # Create user
            user_id = f"user_{generate_uuid()}"
            user_data = {
                "email": email,
                "full_name": full_name,
                "hashed_password": hashed_password,
                "role": UserRole(role).value,
                "created_at": datetime.now().isoformat(),
                "is_active": True,
                "consent": consent_given,
                "consent_source": "user" if consent_given else "admin",
                "consent_version": get_settings().CONSENT_VERSION if consent_given else None,
                "consent_accepted_at": datetime.now().isoformat() if consent_given else None,
                "token_version": 0,
                "email_verified": False,
                "email_verification_token_hash": None,
                "email_verification_expires_at": None,
                "teacher_request": teacher_request,
                "preferences": {},
                "learning_stats": {}
            }

            user = await self.data_store.add_user(user_id, user_data)
            await self.issue_email_verification(user_id, email)

            # Create access token
            access_token = self._build_token(user_id, email, UserRole(role), int(user.get("token_version", 0)))
            refresh_token = await self.issue_refresh_token(user_id)

            return {
                "success": True,
                "user": self._safe(user),
                "access_token": access_token,
                "refresh_token": refresh_token,
                "token_type": "bearer"
            }
        except Exception as e:
            logger.error(f"Create user error: {e}")
            raise

    async def authenticate_user(self, email: str, password: str) -> Dict[str, Any]:
        """
        Authenticate a user with email and password.

        Args:
            email: User email address
            password: Plain text password

        Returns:
            Dictionary with user data and access token

        Raises:
            ValueError: Wrong email or password (same message for both)
            AccountLockedError: Too many recent failed attempts
            AccountDisabledError: Account has been deactivated
        """
        try:
            # Get user by email
            user = await self.data_store.get_user_by_email(email)
            if not user:
                raise ValueError(INVALID_CREDENTIALS_MESSAGE)

            user_id = str(user.get("id") or user.get("_id"))
            now = datetime.now()

            locked_until = _parse_time(user.get("locked_until"))
            if locked_until and locked_until > now:
                minutes_left = max(1, int((locked_until - now).total_seconds() // 60) + 1)
                raise AccountLockedError(
                    f"Too many failed sign-in attempts. Try again in {minutes_left} minute(s)."
                )

            # Verify password
            hashed_password = user.get("hashed_password") or user.get("password", "")
            if not verify_password(password, hashed_password):
                await self._record_failed_login(user_id, user, now)
                raise ValueError(INVALID_CREDENTIALS_MESSAGE)

            # Checked only after the password, so it doesn't reveal which accounts exist
            if not user.get("is_active", True):
                raise AccountDisabledError("This account has been deactivated. Contact an administrator.")
            if get_settings().EMAIL_VERIFICATION_REQUIRED and not user.get("email_verified", True):
                raise ValueError("Please verify your email address before signing in")

            updates = {}
            if user.get("failed_login_attempts") or user.get("locked_until"):
                updates.update({
                    "failed_login_attempts": 0,
                    "first_failed_login_at": None,
                    "locked_until": None,
                })
            role = get_user_role(user)
            if email.lower() in _admin_emails() and role != UserRole.ADMIN:
                role = UserRole.ADMIN
                updates["role"] = role.value
            if updates:
                user = await self.data_store.update_user(user_id, updates) or user

            # Create access token
            access_token = self._build_token(
                user_id,
                email,
                role,
                int(user.get("token_version", 0)),
            )
            refresh_token = await self.issue_refresh_token(user_id)

            return {
                "success": True,
                "user": self._safe(user),
                "access_token": access_token,
                "refresh_token": refresh_token,
                "token_type": "bearer"
            }
        except Exception as e:
            logger.error(f"Authenticate user error: {e}")
            raise

    async def _record_failed_login(self, user_id: str, user: Dict[str, Any], now: datetime) -> None:
        """Count a failed sign-in and lock the account when the limit is reached."""
        settings = get_settings()
        window = timedelta(minutes=settings.LOGIN_LOCKOUT_MINUTES)

        first_failed = _parse_time(user.get("first_failed_login_at"))
        attempts = user.get("failed_login_attempts") or 0
        if first_failed is None or now - first_failed > window:
            first_failed = now
            attempts = 0
        attempts += 1

        if attempts >= settings.LOGIN_MAX_FAILED_ATTEMPTS:
            updates = {
                "failed_login_attempts": 0,
                "first_failed_login_at": None,
                "locked_until": (now + window).isoformat(),
            }
            logger.warning(f"Account {user_id} locked after {attempts} failed sign-in attempts")
        else:
            updates = {
                "failed_login_attempts": attempts,
                "first_failed_login_at": first_failed.isoformat(),
            }
        await self.data_store.update_user(user_id, updates)

    async def get_user(self, user_id: str) -> Optional[Dict[str, Any]]:
        """
        Get user by ID.

        Args:
            user_id: User identifier

        Returns:
            User data (without password)
        """
        user = await self.data_store.get_user(user_id)
        if user:
            return self._safe(user)
        return None

    async def update_user(self, user_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Update user information.

        Args:
            user_id: User identifier
            updates: Dictionary of fields to update

        Returns:
            Updated user data
        """
        try:
            updates["updated_at"] = datetime.now().isoformat()
            user = await self.data_store.update_user(user_id, updates)
            if user:
                return self._safe(user)
            return None
        except Exception as e:
            logger.error(f"Update user error: {e}")
            raise

    async def change_password(self, user_id: str, current_password: str, new_password: str) -> str:
        """
        Change a user's password after confirming the current one (FR-AUTH-10).

        Raises:
            ValueError: User not found, current password wrong, or password unchanged
            AccountLockedError: Too many recent failed attempts (A3)
        """
        user = await self.data_store.get_user(user_id)
        if not user:
            raise ValueError("User not found")

        now = datetime.now()
        locked_until = _parse_time(user.get("locked_until"))
        if locked_until and locked_until > now:
            minutes_left = max(1, int((locked_until - now).total_seconds() // 60) + 1)
            raise AccountLockedError(
                f"Too many failed password attempts. Try again in {minutes_left} minute(s)."
            )

        hashed_password = user.get("hashed_password") or user.get("password", "")
        if not verify_password(current_password, hashed_password):
            # Guessing the current password counts towards the same lockout as sign-in (A3)
            await self._record_failed_login(user_id, user, now)
            raise ValueError("Current password is incorrect")
        if verify_password(new_password, hashed_password):
            raise ValueError("New password must be different from the current password")

        await self.update_user(user_id, {"hashed_password": hash_password(new_password)})
        # A stolen access token or refresh cookie must not survive a password change (A5)
        await self.logout_everywhere(user_id)
        return await self.issue_refresh_token(user_id)

    async def list_users(self, limit: int = 100) -> List[Dict[str, Any]]:
        """List users for administrators (FR-AUTH-09)."""
        users = await self.data_store.list_users(limit)
        return [self._safe(user) for user in users]

    async def set_active(self, user_id: str, is_active: bool) -> Optional[Dict[str, Any]]:
        """Deactivate or reactivate an account (FR-AUTH-09)."""
        return await self.update_user(user_id, {"is_active": is_active})

    async def set_role(self, user_id: str, role: UserRole) -> Optional[Dict[str, Any]]:
        """Change a user's role. Any pending teacher request is settled by the change."""
        return await self.update_user(user_id, {"role": UserRole(role).value, "teacher_request": None})

    async def decide_teacher_request(self, user_id: str, approve: bool) -> Optional[Dict[str, Any]]:
        """
        Approve or decline a pending teacher sign-up (A4).

        Returns None if the user does not exist.
        Raises ValueError if the user has no pending teacher request.
        """
        user = await self.data_store.get_user(user_id)
        if not user:
            return None
        if user.get("teacher_request") != TEACHER_REQUEST_PENDING:
            raise ValueError("This user has no pending teacher request")
        if approve:
            updates = {"role": UserRole.TEACHER.value, "teacher_request": None}
        else:
            updates = {"teacher_request": TEACHER_REQUEST_DECLINED}
        return await self.update_user(user_id, updates)
