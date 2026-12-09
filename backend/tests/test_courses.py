from io import BytesIO

import pytest
from pptx import Presentation

PASSWORD = "SecurePass123"
PPTX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.presentationml.presentation"


def make_user(client, email, role="student"):
    response = client.post("/api/auth/signup", json={
        "email": email,
        "password": PASSWORD,
        "fullName": email.split("@")[0],
        "role": role,
        "consent": True,
    })
    assert response.status_code == 200, response.text
    data = response.json()
    return data["user_id"], {"Authorization": f"Bearer {data['access_token']}"}


def create_course(client, headers, title="Algebra Basics", code="MATH101"):
    return client.post(
        "/api/courses",
        json={"title": title, "code": code, "description": "First course"},
        headers=headers,
    )


def make_pptx():
    presentation = Presentation()
    presentation.slides.add_slide(presentation.slide_layouts[6])
    output = BytesIO()
    presentation.save(output)
    return output.getvalue()


@pytest.fixture
def course_users(test_client):
    _, teacher = make_user(test_client, "teacher@test.com", "teacher")
    _, other_teacher = make_user(test_client, "other-teacher@test.com", "teacher")
    student_id, student = make_user(test_client, "student@test.com")
    _, other_student = make_user(test_client, "other-student@test.com")
    return {
        "client": test_client,
        "teacher": teacher,
        "other_teacher": other_teacher,
        "student_id": student_id,
        "student": student,
        "other_student": other_student,
    }


def test_course_creation_validates_role_fields_and_unique_code(course_users):
    client = course_users["client"]
    teacher = course_users["teacher"]
    student = course_users["student"]

    assert create_course(client, {}).status_code == 401
    assert create_course(client, student).status_code == 403
    assert client.post(
        "/api/courses",
        json={"title": "   ", "code": "MATH101"},
        headers=teacher,
    ).status_code == 422

    created = create_course(client, teacher)
    assert created.status_code == 201, created.text
    duplicate = create_course(client, teacher, title="Another course", code="math101")
    assert duplicate.status_code == 400


def test_course_owner_controls_crud_search_and_enrollment(course_users):
    client = course_users["client"]
    teacher = course_users["teacher"]
    course = create_course(client, teacher).json()
    course_id = course["id"]

    assert client.patch(
        f"/api/courses/{course_id}",
        json={"title": "Changed"},
        headers=course_users["other_teacher"],
    ).status_code == 403
    assert client.delete(
        f"/api/courses/{course_id}",
        headers=course_users["other_teacher"],
    ).status_code == 403

    changed = client.patch(
        f"/api/courses/{course_id}",
        json={"title": "Algebra Advanced"},
        headers=teacher,
    )
    assert changed.status_code == 200
    assert changed.json()["title"] == "Algebra Advanced"

    by_title = client.get("/api/courses?q=advanced", headers=course_users["student"])
    by_code = client.get("/api/courses?q=math101", headers=course_users["student"])
    assert [item["id"] for item in by_title.json()["courses"]] == [course_id]
    assert [item["id"] for item in by_code.json()["courses"]] == [course_id]

    enrolled = client.post(
        f"/api/courses/{course_id}/enroll",
        headers=course_users["student"],
    )
    assert enrolled.status_code == 200
    assert enrolled.json()["is_enrolled"] is True
    assert client.get(
        "/api/courses/enrolled",
        headers=course_users["student"],
    ).json() == [course_id]
    assert client.get(
        "/api/courses/enrolled",
        headers=teacher,
    ).status_code == 403

    unenrolled = client.delete(
        f"/api/courses/{course_id}/enroll",
        headers=course_users["student"],
    )
    assert unenrolled.status_code == 200
    assert unenrolled.json()["is_enrolled"] is False
    assert client.get(
        "/api/courses/enrolled",
        headers=course_users["student"],
    ).json() == []
    assert client.get(f"/api/courses/{course_id}", headers=teacher).status_code == 200


def test_course_materials_are_limited_to_enrolled_students(course_users):
    client = course_users["client"]
    teacher = course_users["teacher"]
    course_id = create_course(client, teacher).json()["id"]
    material_content = make_pptx()
    upload = client.post(
        f"/api/courses/{course_id}/materials",
        files={"file": ("lecture.pptx", material_content, PPTX_CONTENT_TYPE)},
        headers=teacher,
    )
    assert upload.status_code == 201, upload.text
    material_id = upload.json()["id"]

    private_view = client.get(
        f"/api/courses/{course_id}",
        headers=course_users["other_student"],
    )
    assert private_view.status_code == 200
    assert private_view.json()["materials"] == []
    assert client.get(
        f"/api/courses/{course_id}/materials",
        headers=course_users["other_student"],
    ).status_code == 403
    assert client.get(
        f"/api/courses/{course_id}/materials/{material_id}/download",
        headers=course_users["other_student"],
    ).status_code == 403

    assert client.post(
        f"/api/courses/{course_id}/enroll",
        headers=course_users["student"],
    ).status_code == 200
    listed = client.get(
        f"/api/courses/{course_id}/materials",
        headers=course_users["student"],
    )
    assert listed.status_code == 200
    assert [material["id"] for material in listed.json()] == [material_id]
    downloaded = client.get(
        f"/api/courses/{course_id}/materials/{material_id}/download",
        headers=course_users["student"],
    )
    assert downloaded.status_code == 200
    assert downloaded.content == material_content


def test_teacher_can_view_and_remove_enrolled_students(course_users):
    client = course_users["client"]
    teacher = course_users["teacher"]
    course_id = create_course(client, teacher).json()["id"]
    student_id = course_users["student_id"]

    assert client.post(
        f"/api/courses/{course_id}/enroll",
        headers=course_users["student"],
    ).status_code == 200
    assert client.get(
        f"/api/courses/{course_id}/students",
        headers=course_users["other_teacher"],
    ).status_code == 403
    students = client.get(f"/api/courses/{course_id}/students", headers=teacher)
    assert students.status_code == 200
    assert [student["id"] for student in students.json()] == [student_id]

    removed = client.delete(
        f"/api/courses/{course_id}/students/{student_id}",
        headers=teacher,
    )
    assert removed.status_code == 200
    assert client.get(
        f"/api/courses/{course_id}/students",
        headers=teacher,
    ).json() == []


def test_more_than_100_courses_are_all_searchable_and_codes_stay_unique(course_users):
    client = course_users["client"]
    teacher = course_users["teacher"]
    student = course_users["student"]
    for i in range(101):
        assert create_course(client, teacher, title=f"Course {i}", code=f"BULK{i:03d}").status_code == 201
    # BULK000 is the oldest course, outside the newest 100.
    assert create_course(client, teacher, title="Duplicate", code="bulk000").status_code == 400
    found = client.get("/api/courses", params={"q": "BULK000"}, headers=student).json()
    assert found["total"] == 1
    oldest_id = found["courses"][0]["id"]
    assert client.post(f"/api/courses/{oldest_id}/enroll", headers=student).status_code == 200
    assert oldest_id in client.get("/api/courses/enrolled", headers=student).json()
