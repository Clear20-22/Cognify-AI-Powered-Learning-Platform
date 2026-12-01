"""Classroom ownership, join codes, and assignment visibility tests."""

from datetime import datetime, timedelta, timezone

PASSWORD = "SecurePass123"


def make_user(client, email, role="student"):
    response = client.post("/api/auth/signup", json={
        "email": email, "password": PASSWORD,
        "fullName": email.split("@")[0], "role": role,
    })
    assert response.status_code == 200, response.text
    data = response.json()
    return data["user_id"], {"Authorization": f"Bearer {data['access_token']}"}


def create_assignment(client, headers, **fields):
    form = {"title": "Assignment", "deadline": future(), "max_marks": "10", **fields}
    return client.post("/api/assignments", data=form, headers=headers)


def future():
    return (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()


def test_teacher_creates_classroom_and_student_joins(test_client):
    _, teacher = make_user(test_client, "class-teacher@test.com", "teacher")
    _, student = make_user(test_client, "class-student@test.com")

    created = test_client.post("/api/classrooms", json={
        "name": "Biology 101", "section": "Section A", "subject": "Biology"
    }, headers=teacher)
    assert created.status_code == 201, created.text
    classroom = created.json()
    assert classroom["name"] == "Biology 101"
    assert len(classroom["join_code"]) == 6
    assert classroom["student_count"] == 0

    joined = test_client.post("/api/classrooms/join", json={
        "join_code": classroom["join_code"].lower()
    }, headers=student)
    assert joined.status_code == 200, joined.text
    assert joined.json()["classroom"]["id"] == classroom["id"]
    assert joined.json()["already_joined"] is False
    assert test_client.get("/api/classrooms", headers=student).json()["total"] == 1

    duplicate = test_client.post("/api/classrooms/join", json={
        "join_code": classroom["join_code"]
    }, headers=student)
    assert duplicate.json()["already_joined"] is True
    assert duplicate.json()["classroom"]["student_count"] == 1


def test_any_signed_in_user_can_create_and_join_classrooms(test_client):
    _, teacher = make_user(test_client, "role-teacher@test.com", "teacher")
    _, other_teacher = make_user(test_client, "role-teacher2@test.com", "teacher")
    _, student = make_user(test_client, "role-student@test.com")

    created = test_client.post("/api/classrooms", json={"name": "My class"}, headers=student)
    assert created.status_code == 201, created.text
    assert test_client.post("/api/classrooms", json={"name": "No auth"}).status_code == 401
    assert test_client.post("/api/classrooms/join", json={"join_code": "ABC234"}, headers=student).status_code == 404
    joined = test_client.post("/api/classrooms/join", json={
        "join_code": created.json()["join_code"]
    }, headers=teacher)
    assert joined.status_code == 200, joined.text
    assert joined.json()["classroom"]["id"] == created.json()["id"]

    assert test_client.get("/api/classrooms", headers=other_teacher).json()["total"] == 0
    assignment = create_assignment(
        test_client, other_teacher, classroom_id=created.json()["id"],
        deadline=future(), max_marks="10",
    )
    assert assignment.status_code == 403


def test_students_only_see_classroom_assignments_after_join(test_client):
    _, teacher = make_user(test_client, "visibility-teacher@test.com", "teacher")
    _, enrolled = make_user(test_client, "enrolled-student@test.com")
    _, outsider = make_user(test_client, "outsider-student@test.com")

    classroom = test_client.post("/api/classrooms", json={"name": "Physics"}, headers=teacher).json()
    assignment = create_assignment(
        test_client, teacher, classroom_id=classroom["id"],
        title="Motion", deadline=future(), max_marks="10",
    )
    assert assignment.status_code == 201, assignment.text
    assignment_id = assignment.json()["id"]

    assert test_client.get("/api/assignments", headers=outsider).json()["total"] == 0
    assert test_client.get(f"/api/assignments/{assignment_id}", headers=outsider).status_code == 403
    assert test_client.post(
        f"/api/assignments/{assignment_id}/submission",
        data={"text": "answer"}, headers=outsider,
    ).status_code == 403

    test_client.post("/api/classrooms/join", json={"join_code": classroom["join_code"]}, headers=enrolled)
    listed = test_client.get("/api/assignments", headers=enrolled).json()["assignments"]
    assert [(item["id"], item["my_status"]) for item in listed] == [(assignment_id, "pending")]


def test_class_owner_can_manage_assignments_and_members_can_submit(test_client):
    _, owner = make_user(test_client, "class-owner@test.com")
    _, student = make_user(test_client, "class-member@test.com", role="teacher")

    classroom = test_client.post("/api/classrooms", json={
        "name": "Chemistry",
    }, headers=owner).json()
    assignment = create_assignment(
        test_client, owner, classroom_id=classroom["id"], title="Lab report",
    )
    assert assignment.status_code == 201, assignment.text
    assignment_id = assignment.json()["id"]

    joined = test_client.post("/api/classrooms/join", json={
        "join_code": classroom["join_code"],
    }, headers=student)
    assert joined.status_code == 200
    submitted = test_client.post(
        f"/api/assignments/{assignment_id}/submission",
        data={"text": "Observations"}, headers=student,
    )
    assert submitted.status_code == 200, submitted.text

    submissions = test_client.get(
        f"/api/assignments/{assignment_id}/submissions", headers=owner,
    )
    assert submissions.status_code == 200
    submission = submissions.json()["submissions"][0]
    graded = test_client.patch(
        f"/api/assignments/{assignment_id}/submissions/{submission['id']}/grade",
        json={"marks": 8, "feedback": "Good work"}, headers=owner,
    )
    assert graded.status_code == 200, graded.text
    assert graded.json()["marks"] == 8
