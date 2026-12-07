from app.modules.documents.models import DocStatus, DocType


async def test_staff_can_update_document_status(client, staff_headers, make_worker):
    worker = await make_worker()
    docs = (await client.get(f"/api/v1/workers/{worker['id']}/documents", headers=staff_headers)).json()
    passport = next(d for d in docs if d["doc_type"] == "passport")
    response = await client.patch(
        f"/api/v1/documents/{passport['id']}",
        json={"status": "verified", "expiry_date": "2031-05-01"},
        headers=staff_headers,
    )
    assert response.status_code == 200
    assert response.json()["status"] == "verified" and response.json()["expiry_date"] == "2031-05-01"


async def test_only_admin_can_add_or_delete_documents(client, admin_headers, staff_headers, make_worker):
    worker = await make_worker()
    docs = (await client.get(f"/api/v1/workers/{worker['id']}/documents", headers=admin_headers)).json()
    victim = docs[0]

    assert (await client.delete(f"/api/v1/documents/{victim['id']}", headers=staff_headers)).status_code == 403
    assert (await client.delete(f"/api/v1/documents/{victim['id']}", headers=admin_headers)).status_code == 204

    # Re-adding the deleted type works once (201), twice conflicts (409).
    body = {"doc_type": victim["doc_type"]}
    assert (await client.post(f"/api/v1/workers/{worker['id']}/documents", json=body, headers=staff_headers)).status_code == 403
    created = await client.post(f"/api/v1/workers/{worker['id']}/documents", json=body, headers=admin_headers)
    assert created.status_code == 201
    assert (await client.post(f"/api/v1/workers/{worker['id']}/documents", json=body, headers=admin_headers)).status_code == 409


async def test_document_404s(client, admin_headers):
    assert (await client.patch("/api/v1/documents/9999", json={"status": "verified"}, headers=admin_headers)).status_code == 404
    assert (await client.get("/api/v1/workers/9999/checklist", headers=admin_headers)).status_code == 404


async def test_expiring_includes_expired_and_soon_but_not_far_future(client, admin_headers, make_worker, set_document):
    worker = await make_worker()
    await set_document(worker["id"], DocType.PASSPORT, days=-3)  # already expired
    await set_document(worker["id"], DocType.MEDICAL, days=12)  # soon
    await set_document(worker["id"], DocType.VISA, days=400)  # far away

    response = await client.get("/api/v1/documents/expiring?days=30", headers=admin_headers)
    assert response.status_code == 200
    rows = {r["doc_type"]: r for r in response.json()}
    assert set(rows) == {"passport", "medical"}
    assert rows["passport"]["days_left"] == -3 and rows["medical"]["days_left"] == 12
    assert rows["medical"]["worker_name"] == "Rahim Uddin"

    assert (await client.get("/api/v1/documents/expiring?days=1000", headers=admin_headers)).status_code == 422


async def test_checklist_states_and_next_step(client, admin_headers, make_worker, set_document):
    worker = await make_worker()
    await set_document(worker["id"], DocType.PASSPORT, days=900)
    await set_document(worker["id"], DocType.MEDICAL, days=10)  # verified but expiring soon
    await set_document(worker["id"], DocType.POLICE_CLEARANCE, status=DocStatus.SUBMITTED, days=300)

    checklist = (await client.get(f"/api/v1/workers/{worker['id']}/checklist", headers=admin_headers)).json()
    states = {i["doc_type"]: i["state"] for i in checklist["items"]}
    assert states["passport"] == "ok"
    assert states["medical"] == "expiring_soon"
    assert states["police_clearance"] == "pending_verification"
    assert states["visa"] == "missing"
    assert checklist["complete"] is False
    assert checklist["next_step"] == "police clearance: pending verification"
    assert checklist["verified_count"] == 2 and checklist["total_count"] == 7


async def test_checklist_complete_when_everything_verified(client, admin_headers, make_worker, set_document):
    worker = await make_worker()
    for doc_type in DocType:
        await set_document(worker["id"], doc_type, days=500)
    checklist = (await client.get(f"/api/v1/workers/{worker['id']}/checklist", headers=admin_headers)).json()
    assert checklist["complete"] is True and checklist["next_step"] is None


async def test_dashboard_summary(client, staff_headers, make_worker, set_document):
    a = await make_worker(passport_no="A0000001", full_name="Worker One")
    await make_worker(passport_no="A0000002", full_name="Worker Two")
    await set_document(a["id"], DocType.MEDICAL, days=5)

    summary = (await client.get("/api/v1/dashboard/summary", headers=staff_headers)).json()
    assert summary["total_workers"] == 2
    assert summary["workers_by_stage"]["registered"] == 2 and "deployed" in summary["workers_by_stage"]
    assert summary["documents_by_status"]["verified"] == 1
    assert summary["expiring_in_30_days"] == 1
