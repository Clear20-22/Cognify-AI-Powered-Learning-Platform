"""Issue #15: exam endpoints need a signed-in owner."""
from uuid import uuid4


def test_exam_routes_require_login(test_client):
    for method, url in [("get", "/api/exams/users/u1"), ("get", "/api/exams/x"),
                        ("delete", "/api/exams/x")]:
        assert getattr(test_client, method)(url).status_code == 401
    assert test_client.post("/api/exams/progress", json={"exam_id": "x", "answers": {}}).status_code == 401


def test_cannot_list_or_create_for_another_user(test_client, make_user):
    alice, alice_h = make_user(f"a{uuid4().hex[:6]}@example.com")
    bob, _ = make_user(f"b{uuid4().hex[:6]}@example.com")
    assert test_client.get(f"/api/exams/users/{bob}", headers=alice_h).status_code == 403
    assert test_client.get(f"/api/exams/users/{alice}", headers=alice_h).status_code == 200
    r = test_client.post("/api/exams", headers=alice_h, json={
        "user_id": bob, "topic": "Maths", "difficulty": "easy", "num_questions": 1, "language": "en"})
    assert r.status_code == 403


def test_cannot_read_or_delete_another_users_exam(test_client, make_user):
    alice, alice_h = make_user(f"a{uuid4().hex[:6]}@example.com")
    bob, bob_h = make_user(f"b{uuid4().hex[:6]}@example.com")
    store = test_client.app.state.data_store
    exam_id = f"exam_{uuid4().hex[:8]}"
    test_client.portal.call(store.add_exam, exam_id, {
        "user_id": alice, "topic": "Maths", "status": "created", "questions": [], "answers": {}})
    assert test_client.get(f"/api/exams/{exam_id}", headers=bob_h).status_code == 404
    assert test_client.delete(f"/api/exams/{exam_id}", headers=bob_h).status_code == 404
    assert test_client.post("/api/exams/progress", headers=bob_h,
                            json={"exam_id": exam_id, "answers": {}}).status_code == 404
    assert test_client.get(f"/api/exams/{exam_id}", headers=alice_h).status_code == 200
