"""'Report a wrong question' on practice and quiz questions (MIM — M6, W12)."""

import asyncio
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from main import app

PASSWORD = "SecurePass123"


def make_user(client, role="student"):
    email = f"{role}-{uuid4().hex[:8]}@reporttest.com"
    response = client.post("/api/auth/signup", json={
        "email": email, "password": PASSWORD, "fullName": email.split("@")[0], "role": role,
    })
    assert response.status_code == 200, response.text
    data = response.json()
    return data["user_id"], {"Authorization": f"Bearer {data['access_token']}"}


def make_admin(client):
    user_id, headers = make_user(client)
    app.state.data_store.users[user_id]["role"] = "admin"
    return user_id, headers


def iso(minutes):
    return (datetime.now(timezone.utc) + timedelta(minutes=minutes)).isoformat()


@pytest.fixture
def quiz_setup(test_client):
    """A published quiz with one question, its teacher, an enrolled student and an outsider."""
    client = test_client
    _, teacher = make_user(client, "teacher")
    _, student = make_user(client)
    _, outsider = make_user(client)
    course = client.post("/api/courses", json={
        "title": "Algorithms", "code": f"ALG{uuid4().hex[:5]}", "description": "",
    }, headers=teacher)
    assert course.status_code == 201, course.text
    course_id = course.json()["id"]
    assert client.post(f"/api/courses/{course_id}/enroll", headers=student).status_code == 200
    quiz = client.post("/api/quizzes", json={
        "course_id": course_id, "title": "Week 1", "duration_minutes": 10,
        "questions": [{
            "text": "2 + 2?", "options": ["3", "4"], "correct_index": 0,
            "topic": "Maths", "difficulty": "easy", "explanation": "",
        }],
    }, headers=teacher)
    assert quiz.status_code == 201, quiz.text
    quiz_id = quiz.json()["id"]
    client.post(f"/api/quizzes/{quiz_id}/publish", json={"start_at": iso(-5), "end_at": iso(60)},
                headers=teacher)
    question_id = client.get(f"/api/quizzes/{quiz_id}", headers=teacher).json()["questions"][0]["id"]
    return client, teacher, student, outsider, quiz_id, question_id


def quiz_report(quiz_id, question_id, **fields):
    return {"source": "quiz", "source_id": quiz_id, "question_id": question_id,
            "reason": "wrong_answer", "comment": "The answer should be 4", **fields}


def test_student_reports_quiz_question_and_teacher_reviews(quiz_setup):
    client, teacher, student, _, quiz_id, question_id = quiz_setup
    response = client.post("/api/question-reports", json=quiz_report(quiz_id, question_id), headers=student)
    assert response.status_code == 201, response.text
    report = response.json()
    assert report["status"] == "open"
    assert report["question"]["text"] == "2 + 2?"
    assert report["source_title"] == "Week 1"

    listed = client.get("/api/question-reports?status=open", headers=teacher).json()["reports"]
    assert [r["id"] for r in listed] == [report["id"]]

    reviewed = client.patch(f"/api/question-reports/{report['id']}",
                            json={"status": "resolved", "note": "Fixed the key"}, headers=teacher)
    assert reviewed.status_code == 200
    assert reviewed.json()["status"] == "resolved"
    assert reviewed.json()["resolution_note"] == "Fixed the key"
    # The student sees the outcome of their own report.
    mine = client.get("/api/question-reports", headers=student).json()["reports"]
    assert mine[0]["status"] == "resolved"


def test_reporting_twice_returns_the_open_report(quiz_setup):
    client, _, student, _, quiz_id, question_id = quiz_setup
    first = client.post("/api/question-reports", json=quiz_report(quiz_id, question_id), headers=student)
    again = client.post("/api/question-reports", json=quiz_report(quiz_id, question_id, reason="typo"),
                        headers=student)
    assert again.status_code == 200
    assert again.json()["id"] == first.json()["id"]


def test_outsider_cannot_report_or_review(quiz_setup):
    client, _, student, outsider, quiz_id, question_id = quiz_setup
    assert client.post("/api/question-reports", json=quiz_report(quiz_id, question_id),
                       headers=outsider).status_code == 403
    report = client.post("/api/question-reports", json=quiz_report(quiz_id, question_id), headers=student).json()
    # A student, even the reporter, cannot review.
    assert client.patch(f"/api/question-reports/{report['id']}", json={"status": "dismissed"},
                        headers=student).status_code == 403
    # Another teacher does not see or review it.
    _, other_teacher = make_user(client, "teacher")
    assert client.get("/api/question-reports", headers=other_teacher).json()["reports"] == []
    assert client.patch(f"/api/question-reports/{report['id']}", json={"status": "dismissed"},
                        headers=other_teacher).status_code == 403


def test_validation(quiz_setup):
    client, _, student, _, quiz_id, question_id = quiz_setup
    assert client.post("/api/question-reports", json=quiz_report(quiz_id, "qq_missing"),
                       headers=student).status_code == 404
    assert client.post("/api/question-reports", json=quiz_report("nope", question_id),
                       headers=student).status_code == 404
    assert client.post("/api/question-reports", json=quiz_report(quiz_id, question_id, reason="other", comment=""),
                       headers=student).status_code == 400
    assert client.post("/api/question-reports", json=quiz_report(quiz_id, question_id, reason="boring"),
                       headers=student).status_code == 422
    assert client.post("/api/question-reports", json=quiz_report(quiz_id, question_id)).status_code in (401, 403)


def test_practice_question_goes_to_admin(test_client):
    client = test_client
    owner_id, owner = make_user(client)
    _, stranger = make_user(client)
    _, admin = make_admin(client)
    exam_id = f"exam_{uuid4().hex[:8]}"
    asyncio.run(app.state.data_store.add_exam(exam_id, {
        "user_id": owner_id, "topic": "Biology", "questions": [
            {"question": "Cells have a nucleus?", "options": ["Yes", "No"], "correct_answer": "B"},
        ],
    }))
    body = {"source": "practice", "source_id": exam_id, "question_id": "0",
            "reason": "wrong_answer", "comment": ""}

    assert client.post("/api/question-reports", json=body, headers=stranger).status_code == 403
    assert client.post("/api/question-reports", json={**body, "question_id": "5"},
                       headers=owner).status_code == 404
    response = client.post("/api/question-reports", json=body, headers=owner)
    assert response.status_code == 201, response.text
    report = response.json()
    assert report["reviewer_id"] is None
    assert report["question"]["text"] == "Cells have a nucleus?"

    assert report["id"] in [r["id"] for r in client.get("/api/question-reports", headers=admin).json()["reports"]]
    reviewed = client.patch(f"/api/question-reports/{report['id']}", json={"status": "dismissed"}, headers=admin)
    assert reviewed.status_code == 200


def test_reporter_never_gets_the_answer_key(quiz_setup):
    """Reporting a question of an open quiz must not reveal its answer (review on #53)."""
    client, teacher, student, _, quiz_id, question_id = quiz_setup
    created = client.post("/api/question-reports", json=quiz_report(quiz_id, question_id), headers=student)
    assert created.status_code == 201, created.text
    assert "correct_index" not in created.json()["question"]
    assert created.json()["question"]["options"] == ["3", "4"]  # the rest is still there

    again = client.post("/api/question-reports", json=quiz_report(quiz_id, question_id), headers=student)
    assert "correct_index" not in again.json()["question"]
    mine = client.get("/api/question-reports", headers=student).json()["reports"]
    assert all("correct_index" not in r["question"] for r in mine)

    # The quiz's teacher (the reviewer) still sees the key to judge the report.
    theirs = client.get("/api/question-reports", headers=teacher).json()["reports"]
    assert theirs[0]["question"]["correct_index"] == 0


def test_student_cannot_report_a_draft_quiz(test_client):
    """A draft quiz is 404 for students in the quiz API, so reporting it is too."""
    client = test_client
    _, teacher = make_user(client, "teacher")
    _, student = make_user(client)
    course = client.post("/api/courses", json={
        "title": "Drafts", "code": f"DRF{uuid4().hex[:5]}", "description": "",
    }, headers=teacher).json()
    assert client.post(f"/api/courses/{course['id']}/enroll", headers=student).status_code == 200
    quiz = client.post("/api/quizzes", json={
        "course_id": course["id"], "title": "Not yet", "duration_minutes": 10,
        "questions": [{"text": "1 + 1?", "options": ["2", "3"], "correct_index": 0,
                       "topic": "Maths", "difficulty": "easy", "explanation": ""}],
    }, headers=teacher).json()
    question_id = client.get(f"/api/quizzes/{quiz['id']}", headers=teacher).json()["questions"][0]["id"]

    assert client.get(f"/api/quizzes/{quiz['id']}", headers=student).status_code == 404
    response = client.post("/api/question-reports", json=quiz_report(quiz["id"], question_id), headers=student)
    assert response.status_code == 404
    assert "1 + 1?" not in response.text


def test_practice_reporter_does_not_get_the_answer(test_client):
    client = test_client
    owner_id, owner = make_user(client)
    _, admin = make_admin(client)
    exam_id = f"exam_{uuid4().hex[:8]}"
    asyncio.run(app.state.data_store.add_exam(exam_id, {
        "user_id": owner_id, "topic": "Biology", "questions": [
            {"question": "Cells?", "options": ["A", "B"], "correct_answer": "A"},
        ],
    }))
    body = {"source": "practice", "source_id": exam_id, "question_id": "0",
            "reason": "wrong_answer", "comment": ""}
    created = client.post("/api/question-reports", json=body, headers=owner)
    assert created.status_code == 201, created.text
    assert "correct_answer" not in created.json()["question"]
    # Admins review practice reports, so they see the AI's answer.
    listed = client.get("/api/question-reports", headers=admin).json()["reports"]
    mine = next(r for r in listed if r["id"] == created.json()["id"])
    assert mine["question"]["correct_answer"] == "A"


def test_rejects_malformed_ids(quiz_setup):
    client, _, student, _, quiz_id, question_id = quiz_setup
    bad = client.post("/api/question-reports", headers=student,
                      json=quiz_report("../" + quiz_id, question_id))
    assert bad.status_code in (400, 422), bad.text
    bad = client.post("/api/question-reports", headers=student,
                      json=quiz_report(quiz_id, "q 1; drop"))
    assert bad.status_code in (400, 422), bad.text
