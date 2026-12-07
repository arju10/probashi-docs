from tests.conftest import worker_payload


async def test_admin_creates_worker_with_default_checklist(client, admin_headers):
    response = await client.post("/api/v1/workers", json=worker_payload(), headers=admin_headers)
    assert response.status_code == 201
    worker = response.json()
    assert worker["stage"] == "registered" and worker["passport_no"] == "A01234567"

    docs = await client.get(f"/api/v1/workers/{worker['id']}/documents", headers=admin_headers)
    assert docs.status_code == 200
    assert len(docs.json()) == 7 and all(d["status"] == "missing" for d in docs.json())


async def test_staff_can_read_but_not_write_workers(client, admin_headers, staff_headers, make_worker):
    worker = await make_worker()
    assert (await client.get("/api/v1/workers", headers=staff_headers)).status_code == 200
    assert (await client.get(f"/api/v1/workers/{worker['id']}", headers=staff_headers)).status_code == 200

    create = await client.post("/api/v1/workers", json=worker_payload(passport_no="B1"), headers=staff_headers)
    assert create.status_code == 403
    assert create.json()["error"]["code"] == "forbidden"
    assert (await client.patch(f"/api/v1/workers/{worker['id']}", json={"stage": "visa"}, headers=staff_headers)).status_code == 403
    assert (await client.delete(f"/api/v1/workers/{worker['id']}", headers=staff_headers)).status_code == 403


async def test_requires_authentication(client):
    assert (await client.get("/api/v1/workers")).status_code == 401
    assert (await client.post("/api/v1/workers", json=worker_payload())).status_code == 401


async def test_duplicate_passport_is_409_case_insensitive(client, admin_headers, make_worker):
    await make_worker()
    response = await client.post(
        "/api/v1/workers", json=worker_payload(full_name="Someone Else", passport_no="a01234567"), headers=admin_headers
    )
    assert response.status_code == 409


async def test_get_missing_worker_is_404(client, admin_headers):
    response = await client.get("/api/v1/workers/9999", headers=admin_headers)
    assert response.status_code == 404
    assert response.json() == {"error": {"code": "not_found", "message": "Worker not found."}}


async def test_invalid_body_is_422_and_does_not_leak_values(client, admin_headers):
    response = await client.post(
        "/api/v1/workers", json=worker_payload(phone="not-a-phone!!", passport_no="x"), headers=admin_headers
    )
    assert response.status_code == 422
    body = response.json()["error"]
    assert body["code"] == "validation_error"
    assert {d["field"] for d in body["details"]} >= {"phone", "passport_no"}
    assert "not-a-phone" not in response.text


async def test_list_filters_search_and_pagination(client, admin_headers, make_worker):
    await make_worker(full_name="Rahim Uddin", passport_no="A0000001", destination_country="Saudi Arabia", district="Cumilla")
    await make_worker(full_name="Karim Mia", passport_no="A0000002", destination_country="Malaysia", district="Noakhali")
    await make_worker(full_name="Jamal Hossain", passport_no="A0000003", destination_country="Malaysia", district="Cumilla")

    everything = (await client.get("/api/v1/workers", headers=admin_headers)).json()
    assert everything["total"] == 3

    by_country = (await client.get("/api/v1/workers?country=malaysia", headers=admin_headers)).json()
    assert {w["full_name"] for w in by_country["items"]} == {"Karim Mia", "Jamal Hossain"}

    by_text = (await client.get("/api/v1/workers?q=rahim", headers=admin_headers)).json()
    assert [w["full_name"] for w in by_text["items"]] == ["Rahim Uddin"]

    by_passport = (await client.get("/api/v1/workers?q=A0000003", headers=admin_headers)).json()
    assert by_passport["total"] == 1

    page = (await client.get("/api/v1/workers?limit=2&offset=2", headers=admin_headers)).json()
    assert page["total"] == 3 and len(page["items"]) == 1

    assert (await client.get("/api/v1/workers?stage=nonsense", headers=admin_headers)).status_code == 422


async def test_update_and_delete(client, admin_headers, make_worker):
    worker = await make_worker()
    updated = await client.patch(
        f"/api/v1/workers/{worker['id']}", json={"stage": "medical", "job_title": "Welder"}, headers=admin_headers
    )
    assert updated.status_code == 200
    assert updated.json()["stage"] == "medical" and updated.json()["job_title"] == "Welder"

    other = await make_worker(passport_no="Z9999999", full_name="Other Person")
    clash = await client.patch(f"/api/v1/workers/{other['id']}", json={"passport_no": "A01234567"}, headers=admin_headers)
    assert clash.status_code == 409

    deleted = await client.delete(f"/api/v1/workers/{worker['id']}", headers=admin_headers)
    assert deleted.status_code == 204
    assert (await client.get(f"/api/v1/workers/{worker['id']}", headers=admin_headers)).status_code == 404
    # documents were removed with the worker
    assert (await client.get(f"/api/v1/workers/{worker['id']}/documents", headers=admin_headers)).status_code == 404
