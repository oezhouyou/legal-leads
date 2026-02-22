# Leads Service

A FastAPI application for managing prospect leads. Prospects submit their contact information and resume through a public form; attorneys review, download resumes, and mark leads as contacted through an internal dashboard.

## Features

- **Public lead form** — collects first name, last name, email, and resume (PDF/DOC/DOCX)
- **Email notifications** — confirmation email to the prospect + notification to the attorney (async, non-blocking)
- **Internal dashboard** — API-key-protected UI with stats, filtering, pagination, detail view, resume download, and state management
- **Lead state machine** — `PENDING` &rarr; `REACHED_OUT` (enforced, no invalid transitions)
- **REST API** — full JSON API alongside the UI; auto-generated OpenAPI docs at `/docs`

## Tech Stack

| Layer | Technology |
|-------|-----------|
| API | FastAPI (async) |
| Database | PostgreSQL + SQLAlchemy 2.0 (async) |
| Migrations | Alembic |
| File storage | Local disk (configurable path) |
| Email | aiosmtplib + MailHog (local dev) |
| Frontend | Jinja2 + Tailwind CSS (CDN) + vanilla JS |
| Auth | Static API key (`X-API-Key` header) |
| Testing | pytest + httpx + aiosqlite (in-memory) |
| Containerization | Docker + Docker Compose |

## Quick Start

### Prerequisites

- **Docker** + **Docker Compose** installed
- Ports `8000`, `5432`, `8025`, `1025` available

### Run

```bash
cp .env.example .env
docker compose up --build
```

Once healthy, open:

| URL | Description |
|-----|-------------|
| http://localhost:8000/ | Public lead submission form |
| http://localhost:8000/dashboard | Internal dashboard (API key: `supersecret`) |
| http://localhost:8000/docs | OpenAPI / Swagger UI |
| http://localhost:8025 | MailHog — view captured emails |

Database migrations run automatically on startup.

### Run Without Docker

Start only Postgres and MailHog via Docker, then run the app natively:

```bash
docker compose up db mailhog
```

In a separate terminal:

```bash
python -m venv .venv
source .venv/bin/activate   # or .venv\Scripts\activate on Windows
pip install -r requirements.txt

export DATABASE_URL="postgresql+psycopg://leads:leads@localhost:5432/leads"
export SMTP_HOST=localhost
export INTERNAL_API_KEY=supersecret

alembic upgrade head
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## Running Tests

Tests use an in-memory SQLite database — no external services required:

```bash
pip install -r requirements.txt
pytest tests/ -v
```

```
tests/test_internal.py::test_list_leads_empty            PASSED
tests/test_internal.py::test_list_leads_with_data         PASSED
tests/test_internal.py::test_list_leads_filter_by_state   PASSED
tests/test_internal.py::test_get_lead_detail              PASSED
tests/test_internal.py::test_get_lead_not_found           PASSED
tests/test_internal.py::test_update_lead_state            PASSED
tests/test_internal.py::test_update_lead_invalid_transition PASSED
tests/test_internal.py::test_download_resume              PASSED
tests/test_internal.py::test_unauthorized_without_api_key PASSED
tests/test_internal.py::test_unauthorized_wrong_api_key   PASSED
tests/test_public.py::test_create_lead_success            PASSED
tests/test_public.py::test_create_lead_invalid_email      PASSED
tests/test_public.py::test_create_lead_unsupported_file_type PASSED
tests/test_public.py::test_create_lead_empty_file         PASSED

14 passed
```

## API Endpoints

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| `POST` | `/public/leads` | None | Submit a new lead (multipart form) |
| `GET` | `/internal/leads` | API key | List leads (filterable by state, paginated) |
| `GET` | `/internal/leads/{id}` | API key | Get lead details + resume metadata |
| `PATCH` | `/internal/leads/{id}` | API key | Update lead state (`REACHED_OUT`) |
| `GET` | `/internal/leads/{id}/resume` | API key | Download resume file |
| `GET` | `/healthz` | None | Health check |

## Smoke Tests (curl)

```bash
# 1. Create a lead
curl -X POST "http://localhost:8000/public/leads" \
  -F "first_name=Ada" -F "last_name=Lovelace" \
  -F "email=ada@example.com" \
  -F "resume=@resume.pdf;type=application/pdf"

# 2. Check emails in MailHog
open http://localhost:8025

# 3. List leads
curl "http://localhost:8000/internal/leads" -H "X-API-Key: supersecret"

# 4. Get lead details
curl "http://localhost:8000/internal/leads/<LEAD_ID>" -H "X-API-Key: supersecret"

# 5. Download resume
curl "http://localhost:8000/internal/leads/<LEAD_ID>/resume" \
  -H "X-API-Key: supersecret" -o resume.pdf

# 6. Mark as reached out
curl -X PATCH "http://localhost:8000/internal/leads/<LEAD_ID>" \
  -H "X-API-Key: supersecret" -H "Content-Type: application/json" \
  -d '{"state": "REACHED_OUT"}'
```

## Configuration

All settings are configured via environment variables (see `.env.example`):

| Variable | Default | Purpose |
|----------|---------|---------|
| `INTERNAL_API_KEY` | `supersecret` | API key for internal endpoints |
| `DATABASE_URL` | `postgresql+psycopg://leads:leads@db:5432/leads` | Database connection string |
| `RESUME_STORAGE_DIR` | `/var/lib/leads/resumes` | Resume upload directory |
| `MAX_RESUME_BYTES` | `10485760` (10 MB) | Max resume file size |
| `SMTP_HOST` | `mailhog` | SMTP server host |
| `SMTP_PORT` | `1025` | SMTP server port |
| `SMTP_FROM` | `no-reply@example.local` | Sender email address |
| `ATTORNEY_NOTIFICATION_EMAIL` | `attorney@example.local` | Attorney notification recipient |

## Project Structure

```
alma/
├── app/
│   ├── main.py                # FastAPI app, router mounting
│   ├── config.py              # Pydantic Settings (env-based config)
│   ├── database.py            # SQLAlchemy async engine + session
│   ├── dependencies.py        # API key auth dependency
│   ├── models/lead.py         # SQLAlchemy ORM model
│   ├── schemas/lead.py        # Pydantic request/response schemas
│   ├── routers/
│   │   ├── web.py             # HTML pages (public form + dashboard)
│   │   ├── public.py          # POST /public/leads (JSON API)
│   │   └── internal.py        # Internal endpoints (JSON API)
│   ├── services/
│   │   ├── lead.py            # Business logic (CRUD, state machine)
│   │   └── email.py           # Async email sending
│   └── templates/             # Jinja2 + Tailwind CSS templates
├── alembic/                   # Database migrations
├── tests/                     # pytest test suite (14 tests)
├── docker-compose.yml         # API + Postgres + MailHog
├── Dockerfile
├── design.md                  # Architecture & design decisions
└── requirements.txt
```

## Documentation

- **[design.md](design.md)** — Architecture, data model, API specification, and design decisions

## Clean Up

```bash
docker compose down        # stop services
docker compose down -v     # stop + delete volumes (resets DB)
```
