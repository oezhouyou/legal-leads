# Design Document — Leads Service

## Overview

This service is a FastAPI application that supports:

1. **Public lead submission** — a publicly available form for prospects to submit their contact info and resume.
2. **Internal lead management** — an API-key-guarded set of endpoints for attorneys to list leads, view details, download resumes, and update lead state.
3. **Web UI** — server-rendered HTML pages for both the public form and the internal dashboard, built with Jinja2 templates and Tailwind CSS.

Lead data is persisted in **Postgres**. Uploaded resumes are stored on **local disk** with metadata in the database. Notification emails to both the prospect and the attorney are sent asynchronously using **FastAPI BackgroundTasks** so the submission endpoint returns immediately without blocking on SMTP.

## Stack Choices & Rationale

| Component | Choice | Why |
|-----------|--------|-----|
| **API framework** | FastAPI | Async-friendly, auto-generated OpenAPI docs, built-in dependency injection for auth. |
| **Database** | PostgreSQL via SQLAlchemy 2.0 (async) | Reliable relational store; SQLAlchemy provides ORM + migration support via Alembic. |
| **File storage** | Local disk | Simplest option for a take-home; resumes are saved under a configurable directory. In production this would be swapped for S3/GCS via a storage abstraction. |
| **Migrations** | Alembic | Industry-standard migration tool for SQLAlchemy; auto-generates diffs from model changes. |
| **Auth (internal)** | Static API key via `X-API-Key` header | Simple, sufficient for the requirement. Uses FastAPI's `APIKeyHeader` security dependency so the key appears in OpenAPI docs. |
| **File upload** | `multipart/form-data` via FastAPI `UploadFile` | Standard approach for file uploads; requires `python-multipart`. |
| **Email** | `aiosmtplib` via BackgroundTasks | Non-blocking SMTP send after returning the HTTP response. MailHog used locally as an SMTP sink. |
| **Frontend** | Jinja2 + Tailwind CSS (CDN) + vanilla JS | Server-rendered templates — no frontend build step or SPA framework needed. Tailwind via CDN keeps it zero-config. |
| **Testing** | pytest + httpx (`AsyncClient`) | FastAPI's recommended testing approach; tests run against the app in-process without needing a real server. Uses an in-memory SQLite database for speed and isolation. |

## Architecture & Flows

### Public Submission Flow

```
Prospect                        API                          Postgres       Disk        SMTP
   |                             |                              |             |           |
   |-- POST /public/leads ------>|                              |             |           |
   |   (multipart/form-data)     |-- validate inputs            |             |           |
   |                             |-- save resume to disk -------|------------>|           |
   |                             |-- INSERT lead (PENDING) ---->|             |           |
   |<---- 201 Created ----------|                              |             |           |
   |                             |-- background: send emails ---|-------------|---------->|
```

1. Prospect submits `POST /public/leads` with `first_name`, `last_name`, `email`, and `resume` file.
2. API validates inputs (email format, file type/size), saves the resume to disk, and inserts a `leads` row with `state=PENDING`.
3. Returns `201 Created` immediately.
4. Background tasks send confirmation email to the prospect and notification email to the attorney.

### Internal Review Flow

1. Attorney calls internal endpoints with `X-API-Key` header.
2. Endpoints support: list/filter leads, view lead details, download resume file, and mark lead as `REACHED_OUT`.

### Web UI Flow

Both flows above are also accessible via browser:

- **Public form** (`GET /`) — Prospect fills in the form and uploads a resume. The page submits to `POST /public/leads` via `fetch()` and shows a success confirmation.
- **Internal dashboard** (`GET /dashboard`) — Attorney enters the API key on a login screen. Once authenticated (validated against `GET /internal/leads`), the dashboard displays stats cards, a filterable/paginated leads table, and a detail modal with resume download and "Mark as Reached Out" action. All API calls include the key via `X-API-Key` header from JavaScript.

## Data Model

### Table: `leads`

| Column | Type | Constraints |
|--------|------|-------------|
| `id` | `UUID` | PK, server-generated |
| `first_name` | `VARCHAR(100)` | NOT NULL |
| `last_name` | `VARCHAR(100)` | NOT NULL |
| `email` | `VARCHAR(320)` | NOT NULL, indexed |
| `resume_path` | `TEXT` | NOT NULL (storage-relative path) |
| `resume_filename` | `VARCHAR(255)` | NOT NULL (original filename) |
| `resume_content_type` | `VARCHAR(100)` | NULL |
| `resume_size_bytes` | `BIGINT` | NULL |
| `state` | `VARCHAR(20)` | NOT NULL, CHECK IN (`PENDING`, `REACHED_OUT`), DEFAULT `PENDING` |
| `created_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT `now()` |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL, DEFAULT `now()` |
| `reached_out_at` | `TIMESTAMPTZ` | NULL |

### State Machine

```
PENDING ──── (attorney marks) ────> REACHED_OUT
```

- `PENDING -> REACHED_OUT` is the only allowed transition.
- Attempting any other transition returns `409 Conflict`.

## API Endpoints

### Auth Convention

All `/internal/*` endpoints require the `X-API-Key` header. Invalid or missing keys return `401 Unauthorized`.

---

### 1. Create Lead (public)

**`POST /public/leads`** — `multipart/form-data`

Fields: `first_name`, `last_name`, `email`, `resume` (file).

```bash
curl -X POST "http://localhost:8000/public/leads" \
  -F "first_name=Ada" -F "last_name=Lovelace" \
  -F "email=ada@example.com" \
  -F "resume=@resume.pdf;type=application/pdf"
```

| Status | Body |
|--------|------|
| `201` | `{ "id": "...", "state": "PENDING", "created_at": "..." }` |
| `400` | `{ "detail": "Invalid email" }` |
| `400` | `{ "detail": "Unsupported file type. Allowed: pdf, doc, docx" }` |
| `400` | `{ "detail": "File too large. Max 10MB" }` |

---

### 2. List Leads (internal)

**`GET /internal/leads?state=PENDING&limit=50&offset=0`**

```bash
curl "http://localhost:8000/internal/leads?state=PENDING" \
  -H "X-API-Key: supersecret"
```

| Status | Body |
|--------|------|
| `200` | `{ "items": [...], "total": N, "limit": 50, "offset": 0 }` |
| `401` | `{ "detail": "Invalid API key" }` |

---

### 3. Get Lead Details (internal)

**`GET /internal/leads/{lead_id}`**

| Status | Body |
|--------|------|
| `200` | Full lead object with resume metadata and `download_url` |
| `404` | `{ "detail": "Lead not found" }` |

---

### 4. Update Lead State (internal)

**`PATCH /internal/leads/{lead_id}`** — `application/json`

```json
{ "state": "REACHED_OUT" }
```

| Status | Body |
|--------|------|
| `200` | Updated lead with `state`, `reached_out_at`, `updated_at` |
| `404` | `{ "detail": "Lead not found" }` |
| `409` | `{ "detail": "Invalid state transition" }` |

---

### 5. Download Resume (internal)

**`GET /internal/leads/{lead_id}/resume`**

Returns the file as a binary download using `FileResponse`.

| Status | Body |
|--------|------|
| `200` | Binary file content |
| `404` | `{ "detail": "Lead not found" }` |

---

### 6. Health Check

**`GET /healthz`** — `200 { "status": "ok" }`

## Project Structure

```
alma/
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI app, router mounting
│   ├── config.py             # Pydantic Settings for env-based configuration
│   ├── database.py           # SQLAlchemy async engine + session factory
│   ├── dependencies.py       # Shared dependencies (DB session, API key auth)
│   ├── models/
│   │   ├── __init__.py
│   │   └── lead.py           # SQLAlchemy ORM model
│   ├── schemas/
│   │   ├── __init__.py
│   │   └── lead.py           # Pydantic request/response schemas
│   ├── routers/
│   │   ├── __init__.py
│   │   ├── web.py            # GET / and /dashboard (HTML pages)
│   │   ├── public.py         # POST /public/leads (JSON API)
│   │   └── internal.py       # GET/PATCH /internal/leads/* (JSON API)
│   ├── services/
│   │   ├── __init__.py
│   │   ├── lead.py           # Business logic (CRUD, state transitions)
│   │   └── email.py          # Email composition + sending
│   └── templates/
│       ├── base.html          # Shared layout (Tailwind CSS)
│       ├── public_form.html   # Public lead submission form
│       └── dashboard.html     # Internal dashboard (login + table + detail modal)
├── alembic/                  # Database migrations
│   ├── env.py
│   └── versions/
├── tests/
│   ├── __init__.py
│   ├── conftest.py           # Fixtures (test client, in-memory DB)
│   ├── test_public.py
│   └── test_internal.py
├── alembic.ini
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
├── .env.example
├── .gitignore
├── design.md
└── runbook.md
```

## Design Decisions

### Why local disk instead of S3?

For a take-home exercise, local disk avoids external dependencies (AWS credentials, bucket setup). The resume storage is isolated behind a service function, making it straightforward to swap for an S3 client later.

### Why background tasks instead of a task queue?

FastAPI's `BackgroundTasks` runs after the response is returned within the same process. For email sends (which are fast, best-effort operations), this is simpler than introducing Celery/Redis. In production, a proper task queue would be warranted for reliability and retry logic.

### Why API key instead of JWT/OAuth?

The requirement says "guarded by auth" without specifying a user system. A static API key is the simplest auth mechanism that satisfies the requirement. It can be upgraded to JWT with user management if needed.

### Why Jinja2 + Tailwind instead of React/Vue?

The assignment says "there is no need to develop UI", but a working UI demonstrates full-stack capability. Jinja2 templates are served directly by FastAPI with no separate build step, no Node.js toolchain, and no CORS configuration. Tailwind CSS via CDN provides a polished look without adding any build complexity. The dashboard JavaScript calls the same API endpoints that any future SPA would use, so upgrading to React/Vue later would only require replacing the templates.

### Why SQLAlchemy async?

FastAPI is async-native. Using SQLAlchemy's async engine avoids blocking the event loop on database queries, keeping the application responsive under concurrent load.
