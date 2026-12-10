"""
Tests for A4: a self-registered teacher needs admin approval or an invite code.
"""

import pytest
from app.core.config import get_settings

PASSWORD = "SecurePass123"
ADMIN_EMAIL = "admin@test.com"


def signup(client, email, role="student", code=None):
    body = {"email": email, "password": PASSWORD, "fullName": "Approval Test", "role": role, "consent": True}
    if code is not None:
        body["teacherInviteCode"] = code
    return client.post("/api/auth/signup", json=body)


def headers(response):
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def approval_on(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "TEACHER_SIGNUP_REQUIRES_APPROVAL", True)
    monkeypatch.setattr(settings, "TEACHER_INVITE_CODES", "CAMPUS-2026, DEPT-CSE")
    monkeypatch.setattr(settings, "ADMIN_EMAILS", ADMIN_EMAIL)
    return settings


@pytest.fixture
def admin(test_client, approval_on):
    return headers(signup(test_client, ADMIN_EMAIL))


def test_teacher_signup_without_code_is_pending_student(test_client, approval_on):
    response = signup(test_client, "pending@test.com", role="teacher")
    assert response.status_code == 200
    data = response.json()
    assert data["role"] == "student"
    assert data["teacher_request"] == "pending"

    me = test_client.get("/api/auth/me", headers=headers(response)).json()
    assert me["role"] == "student"
    assert me["teacher_request"] == "pending"


def test_pending_teacher_cannot_use_teacher_endpoints(test_client, approval_on):
    pending = headers(signup(test_client, "pending@test.com", role="teacher"))
    response = test_client.post(
        "/api/courses",
        json={"title": "Algebra", "code": "MATH101", "description": "x"},
        headers=pending,
    )
    assert response.status_code == 403


@pytest.mark.parametrize("code", ["CAMPUS-2026", " DEPT-CSE "])
def test_valid_invite_code_makes_teacher_immediately(test_client, approval_on, code):
    response = signup(test_client, "invited@test.com", role="teacher", code=code)
    assert response.status_code == 200
    assert response.json()["role"] == "teacher"
    assert response.json()["teacher_request"] is None


def test_wrong_invite_code_falls_back_to_pending(test_client, approval_on):
    response = signup(test_client, "guess@test.com", role="teacher", code="WRONG")
    assert response.json()["role"] == "student"
    assert response.json()["teacher_request"] == "pending"


def test_invite_code_ignored_for_students(test_client, approval_on):
    response = signup(test_client, "student@test.com", role="student", code="CAMPUS-2026")
    assert response.json()["role"] == "student"
    assert response.json()["teacher_request"] is None


def test_admin_sees_and_approves_pending_request(test_client, admin):
    pending = signup(test_client, "pending@test.com", role="teacher")
    user_id = pending.json()["user_id"]

    listed = test_client.get("/api/users", headers=admin).json()["users"]
    entry = next(u for u in listed if u["id"] == user_id)
    assert entry["teacher_request"] == "pending"

    approved = test_client.patch(
        f"/api/users/{user_id}/teacher-request", json={"approve": True}, headers=admin
    )
    assert approved.status_code == 200
    assert approved.json()["role"] == "teacher"
    assert approved.json()["teacher_request"] is None

    # The same token now has teacher powers (role is read from the database).
    course = test_client.post(
        "/api/courses",
        json={"title": "Algebra", "code": "MATH101", "description": "x"},
        headers=headers(pending),
    )
    assert course.status_code == 201


def test_admin_declines_request(test_client, admin):
    pending = signup(test_client, "pending@test.com", role="teacher")
    user_id = pending.json()["user_id"]
    declined = test_client.patch(
        f"/api/users/{user_id}/teacher-request", json={"approve": False}, headers=admin
    )
    assert declined.status_code == 200
    assert declined.json()["role"] == "student"
    assert declined.json()["teacher_request"] == "declined"

    again = test_client.patch(
        f"/api/users/{user_id}/teacher-request", json={"approve": True}, headers=admin
    )
    assert again.status_code == 400


def test_only_admin_can_decide(test_client, approval_on):
    pending = signup(test_client, "pending@test.com", role="teacher")
    other = headers(signup(test_client, "other@test.com"))
    response = test_client.patch(
        f"/api/users/{pending.json()['user_id']}/teacher-request",
        json={"approve": True},
        headers=other,
    )
    assert response.status_code == 403


def test_decision_on_user_without_request_or_missing_user(test_client, admin):
    student = signup(test_client, "student@test.com")
    no_request = test_client.patch(
        f"/api/users/{student.json()['user_id']}/teacher-request",
        json={"approve": True},
        headers=admin,
    )
    assert no_request.status_code == 400
    missing = test_client.patch(
        "/api/users/user_nope/teacher-request", json={"approve": True}, headers=admin
    )
    assert missing.status_code == 404


def test_admin_role_change_settles_pending_request(test_client, admin):
    pending = signup(test_client, "pending@test.com", role="teacher")
    user_id = pending.json()["user_id"]
    changed = test_client.patch(
        f"/api/users/{user_id}/role", json={"role": "teacher"}, headers=admin
    )
    assert changed.status_code == 200
    assert changed.json()["teacher_request"] is None


def test_admin_created_teacher_needs_no_approval(test_client, admin):
    response = test_client.post(
        "/api/users", json={"email": "made@test.com", "role": "teacher"}, headers=admin
    )
    assert response.status_code == 201
    assert response.json()["user"]["role"] == "teacher"
