"""Issue #41: document routes need a token; a bare ?user_id= is never trusted."""

import io

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"


def _upload(client, headers):
    return client.post(
        "/api/documents/upload",
        files={"file": ("notes.pdf", io.BytesIO(PDF), "application/pdf")},
        headers=headers,
    )


def test_every_document_route_rejects_unauthenticated_user_id(test_client, make_user):
    uid, _ = make_user("doc-victim@example.com")
    q = f"?user_id={uid}"
    assert test_client.get(f"/api/documents/{q}").status_code == 401
    assert test_client.get(f"/api/documents/d1{q}").status_code == 401
    assert test_client.delete(f"/api/documents/d1{q}").status_code == 401
    assert test_client.post(f"/api/documents/d1/process{q}", json={"action": "summarize"}).status_code == 401
    assert test_client.post(f"/api/documents/d1/ask{q}", json={"question": "hi"}).status_code == 401
    assert test_client.get(f"/api/documents/d1/quiz/latest{q}").status_code == 401
    assert test_client.post(
        f"/api/documents/d1/quiz/submit{q}",
        json={"document_id": "d1", "questions": [], "user_answers": {}},
    ).status_code == 401
    assert test_client.post(f"/api/documents/upload{q}", files={"file": ("a.pdf", io.BytesIO(PDF))}).status_code == 401


def test_file_route_needs_a_token_not_a_user_id(test_client, make_user):
    uid, _ = make_user("doc-file-victim@example.com")
    assert test_client.get(f"/api/documents/d1/file?user_id={uid}").status_code == 401
    assert test_client.get("/api/documents/d1/file?token=not-a-token").status_code == 401


def test_user_id_of_someone_else_is_forbidden(test_client, make_user):
    victim_id, _ = make_user("doc-victim2@example.com")
    _, attacker = make_user("doc-attacker2@example.com")
    assert test_client.get(f"/api/documents/?user_id={victim_id}", headers=attacker).status_code == 403
    assert test_client.delete(f"/api/documents/d1?user_id={victim_id}", headers=attacker).status_code == 403


def test_owner_still_works_and_cannot_see_others_documents(test_client, make_user):
    _, owner = make_user("doc-owner@example.com")
    _, other = make_user("doc-other@example.com")
    up = _upload(test_client, owner)
    assert up.status_code == 201, up.text
    doc_id = up.json()["id"]

    assert [d["id"] for d in test_client.get("/api/documents/", headers=owner).json()["documents"]] == [doc_id]
    assert test_client.get(f"/api/documents/{doc_id}", headers=owner).status_code == 200
    assert test_client.get("/api/documents/", headers=other).json()["documents"] == []
    assert test_client.get(f"/api/documents/{doc_id}", headers=other).status_code == 404

    token = owner["Authorization"].split()[1]
    assert test_client.get(f"/api/documents/{doc_id}/file?token={token}").status_code == 200
