"""Tests for A8 institution departments, CSV imports, and reports."""

from app.core.config import get_settings

PASSWORD = "SecurePass123"


def signup(client, email, role="student"):
    return client.post(
        "/api/auth/signup",
        json={"email": email, "password": PASSWORD, "fullName": "Institution User", "role": role, "consent": True},
    )


def headers(response):
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def admin_headers(test_client, monkeypatch):
    monkeypatch.setattr(get_settings(), "ADMIN_EMAILS", "institution-admin@test.com")
    signup(test_client, "institution-admin@test.com", "student")
    response = test_client.post(
        "/api/auth/signin",
        json={"email": "institution-admin@test.com", "password": PASSWORD},
    )
    return headers(response)


def test_department_crud_and_user_assignment(test_client, monkeypatch):
    admin = admin_headers(test_client, monkeypatch)
    created = test_client.post(
        "/api/users/institution/departments",
        json={"name": "Computer Science"},
        headers=admin,
    )
    assert created.status_code == 201

    student = signup(test_client, "cse@test.com").json()
    assigned = test_client.patch(
        f"/api/users/institution/users/{student['user_id']}/department",
        json={"department": "Computer Science"},
        headers=admin,
    )
    assert assigned.status_code == 200

    departments = test_client.get("/api/users/institution/departments", headers=admin)
    assert departments.json()["departments"] == ["Computer Science"]

    deleted = test_client.delete(
        "/api/users/institution/departments/Computer%20Science",
        headers=admin,
    )
    assert deleted.status_code == 200


def test_csv_student_import_and_report(test_client, monkeypatch):
    admin = admin_headers(test_client, monkeypatch)
    csv_content = (
        "email,name,department\n"
        "student1@test.com,Student One,Science\n"
        "student2@test.com,Student Two,Science\n"
    )
    imported = test_client.post(
        "/api/users/institution/students/import",
        files={"file": ("students.csv", csv_content, "text/csv")},
        headers=admin,
    )
    assert imported.status_code == 200
    assert imported.json()["imported"] == 2

    report = test_client.get("/api/users/institution/report", headers=admin)
    assert report.status_code == 200
    data = report.json()
    assert data["totals"]["students"] >= 2
    assert data["departments"]["Science"] == 2


def test_departments_are_shared_between_admins(test_client, monkeypatch):
    monkeypatch.setattr(get_settings(), "ADMIN_EMAILS", "inst-a1@test.com,inst-a2@test.com")
    first = headers(signup(test_client, "inst-a1@test.com"))
    second = headers(signup(test_client, "inst-a2@test.com"))
    test_client.post("/api/users/institution/departments", json={"name": "Physics"}, headers=first)

    seen = test_client.get("/api/users/institution/departments", headers=second)
    assert seen.json()["departments"] == ["Physics"]

    student = signup(test_client, "phy@test.com").json()
    assigned = test_client.patch(
        f"/api/users/institution/users/{student['user_id']}/department",
        json={"department": "Physics"},
        headers=second,
    )
    assert assigned.status_code == 200

    removed = test_client.delete("/api/users/institution/departments/Physics", headers=second)
    assert removed.status_code == 200
    assert test_client.get("/api/users/institution/departments", headers=first).json()["departments"] == []


def test_imported_student_can_sign_in_with_temporary_password(test_client, monkeypatch):
    admin = admin_headers(test_client, monkeypatch)
    imported = test_client.post(
        "/api/users/institution/students/import",
        files={"file": ("s.csv", "email,name\nnew-stu@test.com,New Student\n", "text/csv")},
        headers=admin,
    ).json()
    temp = imported["students"][0]["temporary_password"]
    signin = test_client.post("/api/auth/signin", json={"email": "new-stu@test.com", "password": temp})
    assert signin.status_code == 200
    assert signin.json()["role"] == "student"


def test_unknown_department_delete_is_404_and_students_are_forbidden(test_client, monkeypatch):
    admin = admin_headers(test_client, monkeypatch)
    assert test_client.delete("/api/users/institution/departments/Nope", headers=admin).status_code == 404
    student = headers(signup(test_client, "plain-stu@test.com"))
    assert test_client.get("/api/users/institution/report", headers=student).status_code == 403
