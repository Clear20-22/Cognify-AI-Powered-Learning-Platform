"""Teacher quizzes and topic analytics (MIM — FR-QZ-01..09, FR-ANL-03/04)."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from app.services import quiz_service
from app.services.quiz_service import topic_scores, weak_areas

PASSWORD = "SecurePass123"


def make_user(client, role="student"):
    email = f"{role}-{uuid4().hex[:8]}@quiztest.com"
    response = client.post("/api/auth/signup", json={
        "email": email, "password": PASSWORD, "fullName": email.split("@")[0], "role": role, "consent": True,
    })
    assert response.status_code == 200, response.text
    data = response.json()
    return data["user_id"], {"Authorization": f"Bearer {data['access_token']}"}


def question(text, topic, correct=1, options=("A", "B", "C", "D"), difficulty="medium"):
    return {
        "text": text, "options": list(options), "correct_index": correct,
        "topic": topic, "difficulty": difficulty, "explanation": f"Option {correct} is right",
    }


def iso(delta_minutes):
    return (datetime.now(timezone.utc) + timedelta(minutes=delta_minutes)).isoformat()


@pytest.fixture
def setup(test_client):
    """A teacher with a course, an enrolled student, and an outsider student."""
    client = test_client
    _, teacher = make_user(client, "teacher")
    _, student = make_user(client)
    _, outsider = make_user(client)
    course = client.post("/api/courses", json={
        "title": "Algorithms", "code": f"ALG{uuid4().hex[:5]}", "description": ""
    }, headers=teacher)
    assert course.status_code == 201, course.text
    course_id = course.json()["id"]
    assert client.post(f"/api/courses/{course_id}/enroll", headers=student).status_code == 200
    return client, teacher, student, outsider, course_id


def create_quiz(client, teacher, course_id, **fields):
    body = {
        "course_id": course_id, "title": "Week 1 quiz", "duration_minutes": 10,
        "shuffle_questions": False, "shuffle_options": False,
        "questions": [
            question("Binary search?", "Searching", correct=1),
            question("Linear search?", "Searching", correct=0),
            question("Merge sort?", "Sorting", correct=2, difficulty="hard"),
        ],
        **fields,
    }
    return client.post("/api/quizzes", json=body, headers=teacher)


def published_quiz(client, teacher, course_id, **fields):
    created = create_quiz(client, teacher, course_id, **fields)
    assert created.status_code == 201, created.text
    published = client.post(f"/api/quizzes/{created.json()['id']}/publish", json={
        "start_at": iso(-5), "end_at": iso(60),
    }, headers=teacher)
    assert published.status_code == 200, published.text
    return published.json()


# ---------------------------------------------------------------- FR-QZ-01/02 creation

def test_teacher_creates_quiz_with_topics_and_difficulty(setup):
    client, teacher, student, _, course_id = setup
    created = create_quiz(client, teacher, course_id)
    assert created.status_code == 201, created.text
    quiz = created.json()
    assert quiz["status"] == "draft" and quiz["window_status"] == "draft"
    assert quiz["max_attempts"] == 1  # FR-QZ-07 default
    assert quiz["question_count"] == 3
    assert quiz["topics"] == ["Searching", "Sorting"]
    assert quiz["course_title"] == "Algorithms"
    assert quiz["questions"][2]["difficulty"] == "hard"
    assert quiz["questions"][0]["correct_index"] == 1

    # Drafts are invisible to students
    assert client.get("/api/quizzes", headers=student).json()["total"] == 0
    assert client.get(f"/api/quizzes/{quiz['id']}", headers=student).status_code == 404


@pytest.mark.parametrize("bad_question", [
    question("One option", "T", correct=0, options=("only",)),
    question("Seven options", "T", correct=0, options=tuple("ABCDEFG")),
    question("Bad index", "T", correct=4),
    question("Duplicate", "T", correct=0, options=("Same", "same")),
    question("No topic", "  ", correct=0),
    {**question("Bad difficulty", "T"), "difficulty": "extreme"},
])
def test_question_rules_are_enforced(setup, bad_question):
    client, teacher, _, _, course_id = setup
    response = create_quiz(client, teacher, course_id, questions=[bad_question])
    assert response.status_code == 422, response.text


def test_only_course_owner_teacher_creates_quizzes(setup):
    client, _, student, _, course_id = setup
    _, other_teacher = make_user(client, "teacher")
    assert create_quiz(client, student, course_id).status_code == 403
    assert create_quiz(client, other_teacher, course_id).status_code == 403
    assert create_quiz(client, other_teacher, "missing-course").status_code == 404
    assert client.post("/api/quizzes", json={}).status_code == 401


# ---------------------------------------------------------------- FR-QZ-03 publish window

def test_publish_window_controls_access(setup):
    client, teacher, student, outsider, course_id = setup
    quiz = create_quiz(client, teacher, course_id).json()

    bad = client.post(f"/api/quizzes/{quiz['id']}/publish", json={
        "start_at": iso(30), "end_at": iso(10)}, headers=teacher)
    assert bad.status_code == 422
    past = client.post(f"/api/quizzes/{quiz['id']}/publish", json={
        "start_at": iso(-30), "end_at": iso(-10)}, headers=teacher)
    assert past.status_code == 422

    upcoming = client.post(f"/api/quizzes/{quiz['id']}/publish", json={
        "start_at": iso(30), "end_at": iso(90)}, headers=teacher)
    assert upcoming.status_code == 200, upcoming.text
    assert upcoming.json()["window_status"] == "upcoming"

    listed = client.get("/api/quizzes", headers=student).json()
    assert listed["total"] == 1
    assert listed["quizzes"][0]["questions"] is None  # no answers for students
    assert client.post(f"/api/quizzes/{quiz['id']}/attempts", headers=student).status_code == 400

    # Not enrolled: not listed, cannot start
    assert client.get("/api/quizzes", headers=outsider).json()["total"] == 0
    assert client.post(f"/api/quizzes/{quiz['id']}/attempts", headers=outsider).status_code == 403

    opened = client.post(f"/api/quizzes/{quiz['id']}/publish", json={
        "start_at": iso(-1), "end_at": iso(90)}, headers=teacher)
    assert opened.json()["window_status"] == "open"
    assert client.post(f"/api/quizzes/{quiz['id']}/attempts", headers=student).status_code == 200


def test_cannot_publish_empty_quiz(setup):
    client, teacher, _, _, course_id = setup
    quiz = create_quiz(client, teacher, course_id, questions=[]).json()
    response = client.post(f"/api/quizzes/{quiz['id']}/publish", json={
        "start_at": iso(-1), "end_at": iso(60)}, headers=teacher)
    assert response.status_code == 400


# ---------------------------------------------------------------- taking a quiz, FR-QZ-09

def test_student_takes_quiz_and_gets_topic_breakdown(setup):
    client, teacher, student, _, course_id = setup
    quiz = published_quiz(client, teacher, course_id)

    attempt = client.post(f"/api/quizzes/{quiz['id']}/attempts", headers=student)
    assert attempt.status_code == 200, attempt.text
    attempt = attempt.json()
    assert attempt["status"] == "in_progress"
    assert len(attempt["questions"]) == 3
    assert "correct_index" not in attempt["questions"][0]
    started = datetime.fromisoformat(attempt["started_at"])
    assert datetime.fromisoformat(attempt["expires_at"]) - started == timedelta(minutes=10)

    # Resume returns the same attempt
    again = client.post(f"/api/quizzes/{quiz['id']}/attempts", headers=student).json()
    assert again["id"] == attempt["id"]

    q = {item["text"]: item["id"] for item in attempt["questions"]}
    saved = client.put(f"/api/quizzes/attempts/{attempt['id']}/answers",
                       json={"answers": {q["Binary search?"]: 1}}, headers=student)
    assert saved.status_code == 200
    assert saved.json()["saved_answers"] == {q["Binary search?"]: 1}

    submitted = client.post(f"/api/quizzes/attempts/{attempt['id']}/submit", json={
        "answers": {q["Linear search?"]: 3, q["Merge sort?"]: 2}}, headers=student)
    assert submitted.status_code == 200, submitted.text
    result = submitted.json()
    assert result["status"] == "submitted" and result["auto_submitted"] is False
    assert (result["correct"], result["total"], result["percent"]) == (2, 3, 66.7)
    assert {s["topic"]: (s["correct"], s["total"], s["accuracy"]) for s in result["topic_scores"]} == {
        "Searching": (1, 2, 50.0), "Sorting": (1, 1, 100.0),
    }
    # Quiz still open: answers are not revealed to the student yet
    assert result["results"] is None

    # FR-QZ-07: one attempt by default
    assert client.post(f"/api/quizzes/{quiz['id']}/attempts", headers=student).status_code == 400
    mine = client.get(f"/api/quizzes/{quiz['id']}", headers=student).json()
    assert (mine["attempts_used"], mine["attempts_left"], mine["best_percent"]) == (1, 0, 66.7)

    # Teacher sees the attempt with full results and stats
    teacher_view = client.get(f"/api/quizzes/{quiz['id']}/attempts", headers=teacher).json()
    assert teacher_view["total"] == 1
    detail = client.get(f"/api/quizzes/attempts/{attempt['id']}", headers=teacher).json()
    assert len(detail["results"]) == 3
    stats = client.get("/api/quizzes", headers=teacher).json()["quizzes"][0]
    assert (stats["attempt_count"], stats["student_count"], stats["average_percent"]) == (1, 1, 66.7)


def test_other_students_cannot_see_or_submit_an_attempt(setup):
    client, teacher, student, outsider, course_id = setup
    quiz = published_quiz(client, teacher, course_id)
    attempt = client.post(f"/api/quizzes/{quiz['id']}/attempts", headers=student).json()
    assert client.get(f"/api/quizzes/attempts/{attempt['id']}", headers=outsider).status_code == 404
    assert client.post(f"/api/quizzes/attempts/{attempt['id']}/submit",
                       json={"answers": {}}, headers=outsider).status_code == 404


def test_answers_must_match_attempt_questions(setup):
    client, teacher, student, _, course_id = setup
    quiz = published_quiz(client, teacher, course_id)
    attempt = client.post(f"/api/quizzes/{quiz['id']}/attempts", headers=student).json()
    qid = attempt["questions"][0]["id"]
    assert client.put(f"/api/quizzes/attempts/{attempt['id']}/answers",
                      json={"answers": {"nope": 0}}, headers=student).status_code == 400
    assert client.put(f"/api/quizzes/attempts/{attempt['id']}/answers",
                      json={"answers": {qid: 4}}, headers=student).status_code == 400


def test_teachers_do_not_take_quizzes(setup):
    client, teacher, _, _, course_id = setup
    quiz = published_quiz(client, teacher, course_id)
    assert client.post(f"/api/quizzes/{quiz['id']}/attempts", headers=teacher).status_code == 403


# ---------------------------------------------------------------- FR-QZ-05 randomisation

def test_shuffled_options_are_graded_by_shown_order(setup, monkeypatch):
    client, teacher, student, _, course_id = setup
    # Reverse every list instead of shuffling randomly, so the test is deterministic.
    monkeypatch.setattr(quiz_service.random, "shuffle", lambda items: items.reverse())
    quiz = published_quiz(client, teacher, course_id, shuffle_questions=True, shuffle_options=True)
    attempt = client.post(f"/api/quizzes/{quiz['id']}/attempts", headers=student).json()

    assert [q["text"] for q in attempt["questions"]] == ["Merge sort?", "Linear search?", "Binary search?"]
    binary = attempt["questions"][2]
    assert binary["options"] == ["D", "C", "B", "A"]
    # "B" is correct; it is shown at index 2 now.
    result = client.post(f"/api/quizzes/attempts/{attempt['id']}/submit",
                         json={"answers": {binary["id"]: 2}}, headers=student).json()
    assert result["correct"] == 1


# ---------------------------------------------------------------- FR-QZ-04 timer + auto-submit

def test_expired_attempt_is_auto_submitted_with_saved_answers(setup, monkeypatch):
    client, teacher, student, _, course_id = setup
    quiz = published_quiz(client, teacher, course_id, duration_minutes=5)
    attempt = client.post(f"/api/quizzes/{quiz['id']}/attempts", headers=student).json()
    qids = {q["text"]: q["id"] for q in attempt["questions"]}
    client.put(f"/api/quizzes/attempts/{attempt['id']}/answers",
               json={"answers": {qids["Binary search?"]: 1}}, headers=student)

    later = datetime.now(timezone.utc) + timedelta(minutes=6)
    monkeypatch.setattr(quiz_service, "_now", lambda: later)

    # A late submit cannot add answers: only the saved one counts.
    late = client.post(f"/api/quizzes/attempts/{attempt['id']}/submit", json={
        "answers": {qids["Linear search?"]: 0}}, headers=student).json()
    assert late["status"] == "submitted" and late["auto_submitted"] is True
    assert late["correct"] == 1


def test_auto_submit_at_expiry_within_grace_keeps_answers(setup, monkeypatch):
    client, teacher, student, _, course_id = setup
    quiz = published_quiz(client, teacher, course_id, duration_minutes=5)
    attempt = client.post(f"/api/quizzes/{quiz['id']}/attempts", headers=student).json()
    qid = next(q["id"] for q in attempt["questions"] if q["text"] == "Binary search?")

    at_expiry = datetime.fromisoformat(attempt["expires_at"]) + timedelta(seconds=2)
    monkeypatch.setattr(quiz_service, "_now", lambda: at_expiry)
    result = client.post(f"/api/quizzes/attempts/{attempt['id']}/submit",
                         json={"answers": {qid: 1}}, headers=student).json()
    assert result["auto_submitted"] is True
    assert result["correct"] == 1


def test_attempt_never_outlasts_the_window(setup):
    client, teacher, student, _, course_id = setup
    created = create_quiz(client, teacher, course_id, duration_minutes=120).json()
    client.post(f"/api/quizzes/{created['id']}/publish", json={
        "start_at": iso(-1), "end_at": iso(20)}, headers=teacher)
    attempt = client.post(f"/api/quizzes/{created['id']}/attempts", headers=student).json()
    remaining = datetime.fromisoformat(attempt["expires_at"]) - datetime.now(timezone.utc)
    assert remaining <= timedelta(minutes=20)


def test_results_revealed_after_window_closes(setup, monkeypatch):
    client, teacher, student, _, course_id = setup
    quiz = published_quiz(client, teacher, course_id)
    attempt = client.post(f"/api/quizzes/{quiz['id']}/attempts", headers=student).json()
    client.post(f"/api/quizzes/attempts/{attempt['id']}/submit", json={"answers": {}}, headers=student)

    after_close = datetime.now(timezone.utc) + timedelta(minutes=61)
    monkeypatch.setattr(quiz_service, "_now", lambda: after_close)
    detail = client.get(f"/api/quizzes/attempts/{attempt['id']}", headers=student).json()
    assert len(detail["results"]) == 3
    assert detail["results"][0]["your_index"] is None
    assert client.get(f"/api/quizzes/{quiz['id']}", headers=student).json()["window_status"] == "closed"


# ---------------------------------------------------------------- FR-QZ-07 attempts, editing

def test_max_attempts_and_editing_rules(setup):
    client, teacher, student, _, course_id = setup
    quiz = published_quiz(client, teacher, course_id, max_attempts=2)
    for _ in range(2):
        attempt = client.post(f"/api/quizzes/{quiz['id']}/attempts", headers=student).json()
        client.post(f"/api/quizzes/attempts/{attempt['id']}/submit", json={"answers": {}}, headers=student)
    assert client.post(f"/api/quizzes/{quiz['id']}/attempts", headers=student).status_code == 400

    # Questions are locked after attempts; title and max attempts are not.
    locked = client.patch(f"/api/quizzes/{quiz['id']}", json={
        "questions": [question("New", "T", correct=0)]}, headers=teacher)
    assert locked.status_code == 400
    renamed = client.patch(f"/api/quizzes/{quiz['id']}", json={
        "title": "Renamed", "max_attempts": 3}, headers=teacher)
    assert renamed.status_code == 200
    assert renamed.json()["title"] == "Renamed"
    assert client.post(f"/api/quizzes/{quiz['id']}/attempts", headers=student).status_code == 200

    # Students cannot edit or delete; the teacher can delete quiz and attempts.
    assert client.patch(f"/api/quizzes/{quiz['id']}", json={"title": "x"}, headers=student).status_code == 403
    assert client.delete(f"/api/quizzes/{quiz['id']}", headers=teacher).status_code == 204
    assert client.get(f"/api/quizzes/{quiz['id']}", headers=teacher).status_code == 404


def test_teacher_list_is_scoped_to_own_quizzes(setup):
    client, teacher, _, _, course_id = setup
    _, other_teacher = make_user(client, "teacher")
    create_quiz(client, teacher, course_id)
    assert client.get("/api/quizzes", headers=teacher).json()["total"] == 1
    assert client.get("/api/quizzes", headers=other_teacher).json()["total"] == 0
    assert client.get(f"/api/quizzes?course_id={course_id}", headers=teacher).json()["total"] == 1
    assert client.get("/api/quizzes?course_id=other", headers=teacher).json()["total"] == 0


# ---------------------------------------------------------------- FR-ANL-03/04 analytics

def test_topic_scores_and_weak_areas_rules():
    pairs = [("Graphs", False)] * 3 + [("graphs", True)] * 2 + [("Trees", False)] * 4 + [("DP", True)] * 5
    scores = {s["topic"]: s for s in topic_scores(pairs)}
    assert scores["Graphs"]["total"] == 5 and scores["Graphs"]["accuracy"] == 40.0
    weak = [s["topic"] for s in weak_areas(list(scores.values()))]
    # Trees is 0% but has only 4 answers; DP is 100%.
    assert weak == ["Graphs"]


def test_topic_analytics_endpoint(setup):
    client, teacher, student, _, course_id = setup
    questions = [question(f"Graph {i}", "Graphs", correct=0) for i in range(5)] + [
        question("Tree 1", "Trees", correct=0)]
    quiz = published_quiz(client, teacher, course_id, questions=questions)
    attempt = client.post(f"/api/quizzes/{quiz['id']}/attempts", headers=student).json()
    answers = {q["id"]: (0 if q["text"] in {"Graph 0", "Tree 1"} else 1) for q in attempt["questions"]}
    client.post(f"/api/quizzes/attempts/{attempt['id']}/submit", json={"answers": answers}, headers=student)

    data = client.get("/api/quizzes/analytics/topics", headers=student)
    assert data.status_code == 200, data.text
    data = data.json()
    assert data["total_answers"] == 6
    topics = {t["topic"]: (t["correct"], t["total"], t["accuracy"]) for t in data["topics"]}
    assert topics == {"Graphs": (1, 5, 20.0), "Trees": (1, 1, 100.0)}
    assert [w["topic"] for w in data["weak_areas"]] == ["Graphs"]
    assert (data["weak_threshold_percent"], data["weak_min_answers"]) == (60.0, 5)

    assert client.get("/api/quizzes/analytics/topics").status_code == 401
