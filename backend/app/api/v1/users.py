"""
User Routes - User management endpoints
"""

from fastapi import APIRouter, HTTPException, status, Depends, Query, UploadFile, File
import csv
import io
from datetime import datetime, timezone
import logging
from app.schemas.user import (
    UserCreate,
    UserResponse,
    UserListResponse,
    UserSummary,
    UserStatusUpdate,
    UserRoleUpdate,
    TeacherRequestDecision,
    InstitutionDepartmentRequest,
    InstitutionUserDepartmentRequest,
)
from app.services.user_service import UserService
from app.api.deps import get_user_service, get_current_active_user, require_role
from app.models.user import UserRole
from app.core.utils import generate_uuid

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/users")


def _user_id(user: dict) -> str:
    return str(user.get("id") or user.get("_id"))


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_user(
    request: UserCreate,
    admin: dict = Depends(require_role(UserRole.ADMIN)),
    user_service: UserService = Depends(get_user_service)
):
    """Create a new user profile without a known password (admin only)."""
    try:
        # The user would need to reset this random password
        temp_password = f"temp_{generate_uuid()}"
        user_name = request.name or request.email.split('@')[0]

        result = await user_service.create_user(
            email=request.email,
            password=temp_password,
            full_name=user_name,
            role=request.role,
            created_by_admin=True,
        )

        return {
            "success": True,
            "user_id": result["user"]["id"],
            "user": result["user"],
            "message": "User created successfully"
        }

    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Create user error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create user"
        )


@router.get("", response_model=UserListResponse)
async def list_users(
    limit: int = Query(100, ge=1, le=500),
    admin: dict = Depends(require_role(UserRole.ADMIN)),
    user_service: UserService = Depends(get_user_service)
):
    """List all users (admin only, FR-AUTH-09)."""
    users = await user_service.list_users(limit)
    summaries = [
        UserSummary(
            id=_user_id(user),
            email=user["email"],
            full_name=user.get("full_name", ""),
            role=user["role"],
            is_active=user.get("is_active", True),
            created_at=user.get("created_at"),
            teacher_request=user.get("teacher_request"),
            department=user.get("department", ""),
        )
        for user in users
    ]
    return UserListResponse(users=summaries, total=len(summaries))


IMPORT_ROW_LIMIT = 500


async def _institution_departments(user_service: UserService) -> list:
    """Departments are shared by every admin of the institution (A8)."""
    users = await user_service.list_users(limit=5000)
    names = set()
    for user in users:
        if user.get("role") == UserRole.ADMIN.value or user.get("role") == UserRole.ADMIN:
            names.update(user.get("institution_departments", []))
    return sorted(names)


@router.get("/institution/departments")
async def list_institution_departments(
    admin: dict = Depends(require_role(UserRole.ADMIN)),
    user_service: UserService = Depends(get_user_service),
):
    """List the institution's departments (A8)."""
    return {"departments": await _institution_departments(user_service)}


@router.post("/institution/departments", status_code=status.HTTP_201_CREATED)
async def add_institution_department(
    request: InstitutionDepartmentRequest,
    admin: dict = Depends(require_role(UserRole.ADMIN)),
    user_service: UserService = Depends(get_user_service),
):
    """Add a department to the institution (A8)."""
    name = request.name.strip()
    if not name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Department name is required")
    admin_id = _user_id(admin)
    departments = set(admin.get("institution_departments", []))
    departments.add(name)
    await user_service.update_user(admin_id, {"institution_departments": sorted(departments)})
    return {"department": name}


@router.delete("/institution/departments/{name}")
async def remove_institution_department(
    name: str,
    admin: dict = Depends(require_role(UserRole.ADMIN)),
    user_service: UserService = Depends(get_user_service),
):
    """Remove a department from every admin and clear it from assigned users (A8)."""
    if name not in await _institution_departments(user_service):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found")
    users = await user_service.list_users(limit=5000)
    for user in users:
        stored = user.get("institution_departments") or []
        if name in stored:
            await user_service.update_user(
                _user_id(user), {"institution_departments": sorted(set(stored) - {name})}
            )
        if user.get("department") == name:
            await user_service.update_user(_user_id(user), {"department": ""})
    return {"deleted": name}


@router.post("/institution/students/import")
async def import_institution_students(
    file: UploadFile = File(...),
    admin: dict = Depends(require_role(UserRole.ADMIN)),
    user_service: UserService = Depends(get_user_service),
):
    """Bulk import students from CSV columns: email, name, department (A8)."""
    if not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Upload a CSV file")
    content = await file.read()
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="CSV is limited to 5 MB")

    try:
        text = content.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
        rows = list(reader)
    except (UnicodeDecodeError, csv.Error) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid CSV file") from exc

    if not rows:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="CSV contains no student rows")
    if not {"email", "name"} <= set(reader.fieldnames or []):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="CSV headers must include email and name",
        )

    imported = []
    failed = []
    known = set(await _institution_departments(user_service))
    departments = set(admin.get("institution_departments", []))
    for row in rows[:IMPORT_ROW_LIMIT]:
        email = (row.get("email") or "").strip().lower()
        name = (row.get("name") or "").strip()
        department = (row.get("department") or "").strip()
        if not email or not name:
            failed.append({"email": email, "reason": "email and name are required"})
            continue
        if department and department not in known:
            departments.add(department)
            known.add(department)
        # No email service yet (A1), so the admin hands each student this one-time password.
        temp_password = f"Temp{generate_uuid().replace('-', '')[:12]}9"
        try:
            result = await user_service.create_user(
                email=email,
                password=temp_password,
                full_name=name,
                role=UserRole.STUDENT,
                created_by_admin=True,
            )
            user_id = result["user"]["id"]
            await user_service.update_user(user_id, {"department": department})
            imported.append(
                {"email": email, "department": department, "temporary_password": temp_password}
            )
        except ValueError as exc:
            failed.append({"email": email, "reason": str(exc)})

    await user_service.update_user(_user_id(admin), {"institution_departments": sorted(departments)})
    return {
        "imported": len(imported),
        "failed": len(failed),
        "skipped": max(0, len(rows) - IMPORT_ROW_LIMIT),
        "students": imported,
        "errors": failed,
    }


@router.get("/institution/report")
async def institution_report(
    admin: dict = Depends(require_role(UserRole.ADMIN)),
    user_service: UserService = Depends(get_user_service),
):
    """Summarize users and departments for institution admins (A8)."""
    users = await user_service.list_users(limit=5000)
    departments = await _institution_departments(user_service)
    department_counts = {
        department: sum(1 for user in users if user.get("department") == department)
        for department in departments
    }
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "totals": {
            "users": len(users),
            "students": sum(1 for user in users if user.get("role") == "student"),
            "teachers": sum(1 for user in users if user.get("role") == "teacher"),
            "admins": sum(1 for user in users if user.get("role") == "admin"),
            "active": sum(1 for user in users if user.get("is_active", True)),
            "inactive": sum(1 for user in users if not user.get("is_active", True)),
            "departments": len(departments),
        },
        "departments": department_counts,
    }


@router.patch("/institution/users/{user_id}/department")
async def assign_institution_department(
    user_id: str,
    request: InstitutionUserDepartmentRequest,
    admin: dict = Depends(require_role(UserRole.ADMIN)),
    user_service: UserService = Depends(get_user_service),
):
    """Assign or clear a department for an institution user (A8)."""
    target = await user_service.get_user(user_id)
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    department = request.department.strip()
    if department:
        if department not in await _institution_departments(user_service):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unknown department")
    await user_service.update_user(user_id, {"department": department})
    return {"user_id": user_id, "department": department}


@router.get("/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: str,
    current_user: dict = Depends(get_current_active_user),
    user_service: UserService = Depends(get_user_service)
):
    """Get a user profile by ID (the user themselves or an admin)."""
    if _user_id(current_user) != user_id and current_user["role"] != UserRole.ADMIN.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only view your own profile"
        )

    user = await user_service.get_user(user_id)

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )

    return UserResponse(**user)


@router.patch("/{user_id}/status", response_model=UserResponse)
async def update_user_status(
    user_id: str,
    request: UserStatusUpdate,
    admin: dict = Depends(require_role(UserRole.ADMIN)),
    user_service: UserService = Depends(get_user_service)
):
    """Deactivate or reactivate an account (admin only, FR-AUTH-09)."""
    if _user_id(admin) == user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot change the status of your own account"
        )

    user = await user_service.set_active(user_id, request.is_active)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    return UserResponse(**user)


@router.patch("/{user_id}/role", response_model=UserResponse)
async def update_user_role(
    user_id: str,
    request: UserRoleUpdate,
    admin: dict = Depends(require_role(UserRole.ADMIN)),
    user_service: UserService = Depends(get_user_service)
):
    """Change a user's role (admin only)."""
    if _user_id(admin) == user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot change your own role"
        )

    user = await user_service.set_role(user_id, request.role)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    return UserResponse(**user)


@router.patch("/{user_id}/teacher-request", response_model=UserResponse)
async def decide_teacher_request(
    user_id: str,
    request: TeacherRequestDecision,
    admin: dict = Depends(require_role(UserRole.ADMIN)),
    user_service: UserService = Depends(get_user_service)
):
    """Approve (user becomes a teacher) or decline a pending teacher sign-up (admin only, A4)."""
    try:
        user = await user_service.decide_teacher_request(user_id, request.approve)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    return UserResponse(**user)
