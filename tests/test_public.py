import pytest
from httpx import AsyncClient

from app.config import settings


@pytest.mark.asyncio
async def test_create_lead_success(client: AsyncClient, sample_pdf: str):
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
    body = resp.json()
    assert body["state"] == "PENDING"
    assert "id" in body
    assert "created_at" in body


@pytest.mark.asyncio
async def test_create_lead_invalid_email(client: AsyncClient, sample_pdf: str):
    with open(sample_pdf, "rb") as f:
        resp = await client.post(
            "/public/leads",
            data={
                "first_name": "Ada",
                "last_name": "Lovelace",
                "email": "not-an-email",
            },
            files={"resume": ("resume.pdf", f, "application/pdf")},
        )
    assert resp.status_code == 400
    assert resp.json()["detail"] == "Invalid email"


@pytest.mark.asyncio
async def test_create_lead_unsupported_file_type(client: AsyncClient, tmp_path):
    txt_file = tmp_path / "notes.txt"
    txt_file.write_text("hello")
    with open(txt_file, "rb") as f:
        resp = await client.post(
            "/public/leads",
            data={
                "first_name": "Ada",
                "last_name": "Lovelace",
                "email": "ada@example.com",
            },
            files={"resume": ("notes.txt", f, "text/plain")},
        )
    assert resp.status_code == 400
    assert "Unsupported file type" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_create_lead_empty_file(client: AsyncClient, tmp_path):
    empty = tmp_path / "empty.pdf"
    empty.write_bytes(b"")
    with open(empty, "rb") as f:
        resp = await client.post(
            "/public/leads",
            data={
                "first_name": "Ada",
                "last_name": "Lovelace",
                "email": "ada@example.com",
            },
            files={"resume": ("empty.pdf", f, "application/pdf")},
        )
    assert resp.status_code == 400
    assert resp.json()["detail"] == "Empty file"


@pytest.mark.asyncio
async def test_create_lead_file_too_large(client: AsyncClient, tmp_path):
    oversized = tmp_path / "big.pdf"
    oversized.write_bytes(b"x" * (settings.max_resume_bytes + 1))
    with open(oversized, "rb") as f:
        resp = await client.post(
            "/public/leads",
            data={
                "first_name": "Ada",
                "last_name": "Lovelace",
                "email": "ada@example.com",
            },
            files={"resume": ("big.pdf", f, "application/pdf")},
        )
    assert resp.status_code == 400
    assert "File too large" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_healthz(client: AsyncClient):
    resp = await client.get("/healthz")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}
