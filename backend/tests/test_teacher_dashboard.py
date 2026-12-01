"""
Tests for the teacher dashboard: FR-TDSH-01 (summary), FR-TDSH-02 (awaiting review)
and FR-TDSH-03 (a teacher sees only their own data).
"""

import pytest
from app.core.config import get_settings
from tests.test_assignments import create_assignment, expire_deadline, make_user, submit


@pytest.fixture
def dash(test_client, monkeypatch):
    monkeypatch.setattr(get_settings(), "ADMIN_EMAILS", "admin@test.com")
    c = test_client
    _, teacher = make_user(c, "teacher@test.com", "teacher")
    _, other_teacher = make_user(c, "teacher2@test.com", "teacher")
    _, s1 = make_user(c, "alice@test.com")
    _, s2 = make_user(c, "bob@test.com")
    _, admin = make_user(c, "admin@test.com")

    essay = create_assignment(c, teacher, title="Essay", max_marks="10").json()
    lab = create_assignment(c, teacher, title="Lab", max_marks="20", allow_late="true").json()
    foreign = create_assignment(c, other_teacher, title="Other teacher's quiz").json()

    assert submit(c, s1, essay["id"]).status_code == 200
    assert submit(c, s2, essay["id"]).status_code == 200
    expire_deadline(c, lab["id"])
    assert submit(c, s1, lab["id"]).status_code == 200  # late
    assert submit(c, s2, foreign["id"]).status_code == 200

    subs = c.get(f"/api/assignments/{essay['id']}/submissions", headers=teacher).json()["submissions"]
    alice = next(s for s in subs if s["student_email"] == "alice@test.com")
    bob = next(s for s in subs if s["student_email"] == "bob@test.com")
    grade = f"/api/assignments/{essay['id']}/submissions/{{}}/grade"
    assert c.patch(grade.format(alice["id"]), json={"marks": 8}, headers=teacher).status_code == 200
    assert c.patch(grade.format(bob["id"]), json={"marks": 6}, headers=teacher).status_code == 200

    return {"client": c, "teacher": teacher, "other_teacher": other_teacher,
            "student": s1, "admin": admin, "essay": essay, "lab": lab, "foreign": foreign}


def get_dashboard(d, who):
    return d["client"].get("/api/assignments/dashboard", headers=d[who])


def test_dashboard_totals(dash):  # FR-TDSH-01
    response = get_dashboard(dash, "teacher")
    assert response.status_code == 200, response.text
    totals = response.json()["totals"]
    assert totals == {
        "assignments": 2, "open_assignments": 1, "submissions": 3, "awaiting_review": 1,
        "graded": 2, "late_submissions": 1, "students": 2, "average_percent": 70.0,
    }


def test_dashboard_per_assignment_stats(dash):  # FR-TDSH-01, FR-TDSH-02
    rows = {r["title"]: r for r in get_dashboard(dash, "teacher").json()["assignments"]}
    assert set(rows) == {"Essay", "Lab"}
    essay, lab = rows["Essay"], rows["Lab"]
    assert (essay["submission_count"], essay["graded_count"], essay["awaiting_review"]) == (2, 2, 0)
    assert essay["average_marks"] == 7.0 and essay["average_percent"] == 70.0
    assert (lab["submission_count"], lab["awaiting_review"], lab["late_count"]) == (1, 1, 1)
    assert lab["is_past_deadline"] is True and lab["average_percent"] is None


def test_dashboard_students_and_recent(dash):  # FR-TDSH-01
    data = get_dashboard(dash, "teacher").json()
    students = {s["student_email"]: s for s in data["students"]}
    assert set(students) == {"alice@test.com", "bob@test.com"}
    alice = students["alice@test.com"]
    assert (alice["submitted"], alice["graded"], alice["late"], alice["average_percent"]) == (2, 1, 1, 80.0)
    assert students["bob@test.com"]["submitted"] == 1  # bob's submission to the other teacher is excluded

    recent = data["recent_submissions"]
    assert len(recent) == 3
    assert recent[0]["assignment_title"] == "Lab"  # newest first
    assert all(r["assignment_title"] != "Other teacher's quiz" for r in recent)
    graded = [r for r in recent if r["status"] == "graded"]
    assert {r["marks"] for r in graded} == {8, 6}


def test_dashboard_shows_only_own_data(dash):  # FR-TDSH-03
    other = get_dashboard(dash, "other_teacher").json()
    assert [a["title"] for a in other["assignments"]] == ["Other teacher's quiz"]
    assert other["totals"]["submissions"] == 1
    assert [s["student_email"] for s in other["students"]] == ["bob@test.com"]


def test_admin_sees_all_assignments(dash):
    data = get_dashboard(dash, "admin").json()
    assert data["totals"]["assignments"] == 3
    assert data["totals"]["submissions"] == 4


def test_dashboard_requires_teacher_or_admin(dash):
    c = dash["client"]
    assert get_dashboard(dash, "student").status_code == 403
    assert c.get("/api/assignments/dashboard").status_code == 401


def test_empty_dashboard(test_client):
    _, teacher = make_user(test_client, "new.teacher@test.com", "teacher")
    data = test_client.get("/api/assignments/dashboard", headers=teacher).json()
    assert data["totals"]["assignments"] == 0
    assert data["totals"]["average_percent"] is None
    assert data["assignments"] == data["students"] == data["recent_submissions"] == []
