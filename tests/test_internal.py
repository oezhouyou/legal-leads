import pytest
from httpx import AsyncClient

API_KEY = "supersecret"
HEADERS = {"X-API-Key": API_KEY}


async def _create_lead(client: AsyncClient, sample_pdf: str) -> str:
    """Helper to create a lead and return its ID."""
    with open(sample_pdf, "rb") as f:
        resp = await client.post(
            "/public/leads",
            data={
                "first_name": "Ada",
                "last_name": "Lovelace",
                "email": "ada@example.com",
            },
            files={"resume": ("resume.pdf", f, "application/pdf")},
        )
    assert resp.status_code == 201
    return resp.json()["id"]


@pytest.mark.asyncio
async def test_list_leads_empty(client: AsyncClient):
    resp = await client.get("/internal/leads", headers=HEADERS)
    assert resp.status_code == 200
    body = resp.json()
    assert body["items"] == []
    assert body["total"] == 0


@pytest.mark.asyncio
async def test_list_leads_with_data(client: AsyncClient, sample_pdf: str):
    await _create_lead(client, sample_pdf)
    resp = await client.get("/internal/leads", headers=HEADERS)
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 1
    assert body["items"][0]["first_name"] == "Ada"


@pytest.mark.asyncio
async def test_list_leads_filter_by_state(client: AsyncClient, sample_pdf: str):
    await _create_lead(client, sample_pdf)
    resp = await client.get(
        "/internal/leads", params={"state": "REACHED_OUT"}, headers=HEADERS
    )
    assert resp.status_code == 200
    assert resp.json()["total"] == 0


@pytest.mark.asyncio
async def test_get_lead_detail(client: AsyncClient, sample_pdf: str):
    lead_id = await _create_lead(client, sample_pdf)
    resp = await client.get(f"/internal/leads/{lead_id}", headers=HEADERS)
    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == lead_id
    assert body["email"] == "ada@example.com"
    assert body["resume"]["filename"] == "resume.pdf"
    assert body["resume"]["download_url"] == f"/internal/leads/{lead_id}/resume"


@pytest.mark.asyncio
async def test_get_lead_not_found(client: AsyncClient):
    fake_id = "00000000-0000-0000-0000-000000000000"
    resp = await client.get(f"/internal/leads/{fake_id}", headers=HEADERS)
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_update_lead_state(client: AsyncClient, sample_pdf: str):
    lead_id = await _create_lead(client, sample_pdf)
    resp = await client.patch(
        f"/internal/leads/{lead_id}",
        json={"state": "REACHED_OUT"},
        headers=HEADERS,
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["state"] == "REACHED_OUT"
    assert body["reached_out_at"] is not None


@pytest.mark.asyncio
async def test_update_lead_invalid_transition(client: AsyncClient, sample_pdf: str):
    lead_id = await _create_lead(client, sample_pdf)
    # First transition
    await client.patch(
        f"/internal/leads/{lead_id}",
        json={"state": "REACHED_OUT"},
        headers=HEADERS,
    )
    # Try to transition back
    resp = await client.patch(
        f"/internal/leads/{lead_id}",
        json={"state": "PENDING"},
        headers=HEADERS,
    )
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_download_resume(client: AsyncClient, sample_pdf: str):
    lead_id = await _create_lead(client, sample_pdf)
    resp = await client.get(f"/internal/leads/{lead_id}/resume", headers=HEADERS)
    assert resp.status_code == 200
    assert len(resp.content) > 0


@pytest.mark.asyncio
async def test_unauthorized_without_api_key(client: AsyncClient):
    resp = await client.get("/internal/leads")
    assert resp.status_code in (401, 403)


@pytest.mark.asyncio
async def test_unauthorized_wrong_api_key(client: AsyncClient):
    resp = await client.get(
        "/internal/leads", headers={"X-API-Key": "wrong-key"}
    )
    assert resp.status_code == 401
