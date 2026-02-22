# Runbook

## Purpose

This runbook explains how to run the Leads service locally (FastAPI + Postgres + local-disk resume storage + MailHog), validate the main flows, and troubleshoot common issues.

## Prerequisites

- **Docker** + **Docker Compose** installed.
- Ports available on your machine:
  - `8000` — API
  - `5432` — Postgres
  - `8025` — MailHog web UI
  - `1025` — MailHog SMTP

## Services

| Service   | Description |
|-----------|-------------|
| `api`     | FastAPI app — serves HTTP, writes resumes to a local volume, talks to Postgres, sends email via SMTP. |
| `db`      | Postgres database container, initialized via `POSTGRES_*` env vars. |
| `mailhog` | Local SMTP sink + web UI for inspecting sent emails during development. |

## Configuration

Copy the example env file and adjust if needed:

```bash
cp .env.example .env
```

The defaults work out of the box with Docker Compose. Key variables:

| Variable | Default | Purpose |
|----------|---------|---------|
| `INTERNAL_API_KEY` | `supersecret` | API key for internal endpoints |
| `DATABASE_URL` | `postgresql+psycopg://leads:leads@db:5432/leads` | SQLAlchemy database URL |
| `RESUME_STORAGE_DIR` | `/var/lib/leads/resumes` | Container path for uploaded resumes |
| `MAX_RESUME_BYTES` | `10485760` (10 MB) | Maximum resume file size |
| `SMTP_HOST` | `mailhog` | SMTP server hostname |
| `SMTP_PORT` | `1025` | SMTP server port |
| `SMTP_FROM` | `no-reply@example.local` | From address for notification emails |
| `ATTORNEY_NOTIFICATION_EMAIL` | `attorney@example.local` | Attorney notification recipient |

## Quick Start (Docker Compose)

From the repo root:

```bash
docker compose up --build
```

Wait until all services are healthy, then verify:

- **Public form:** http://localhost:8000/
- **Internal dashboard:** http://localhost:8000/dashboard
- **Health check:** http://localhost:8000/healthz
- **OpenAPI docs:** http://localhost:8000/docs
- **MailHog UI:** http://localhost:8025

Database migrations run automatically on startup.

## Smoke Tests (end-to-end)

### 1. Create a lead (public)

```bash
curl -X POST "http://localhost:8000/public/leads" \
  -H "Accept: application/json" \
  -F "first_name=Ada" \
  -F "last_name=Lovelace" \
  -F "email=ada@example.com" \
  -F "resume=@./tests/fixtures/sample_resume.pdf;type=application/pdf"
```

Expected: `201 Created` with JSON including `id` and `state: "PENDING"`.

### 2. Confirm emails were sent

Open MailHog at http://localhost:8025. You should see:

- One email to `ada@example.com` (prospect confirmation)
- One email to `attorney@example.local` (attorney notification)

### 3. List leads (internal)

```bash
curl "http://localhost:8000/internal/leads?limit=50&offset=0" \
  -H "X-API-Key: supersecret"
```

Expected: `200 OK` with `{ "items": [...], "total": ... }`.

### 4. Get lead details (internal)

```bash
LEAD_ID="<paste id from step 1>"

curl "http://localhost:8000/internal/leads/${LEAD_ID}" \
  -H "X-API-Key: supersecret"
```

Expected: `200 OK` with all lead fields and resume metadata.

### 5. Download resume (internal)

```bash
curl -L "http://localhost:8000/internal/leads/${LEAD_ID}/resume" \
  -H "X-API-Key: supersecret" \
  -o downloaded_resume.pdf
```

Expected: `downloaded_resume.pdf` matches the uploaded file.

### 6. Mark lead as reached out (internal)

```bash
curl -X PATCH "http://localhost:8000/internal/leads/${LEAD_ID}" \
  -H "X-API-Key: supersecret" \
  -H "Content-Type: application/json" \
  -d '{ "state": "REACHED_OUT" }'
```

Expected: `200 OK` with `state: "REACHED_OUT"` and a non-null `reached_out_at`.

## Using the Web UI

### Public Form (http://localhost:8000/)

1. Open the page in your browser.
2. Fill in first name, last name, and email.
3. Upload a resume (PDF, DOC, or DOCX) via the drag-and-drop area or file picker.
4. Click **Submit**. A success confirmation card will appear.
5. Check MailHog (http://localhost:8025) to confirm both emails were sent.

### Internal Dashboard (http://localhost:8000/dashboard)

1. Open the page in your browser. You will see a login screen.
2. Enter the API key (`supersecret` by default) and click **Sign In**.
3. The dashboard displays:
   - **Stats cards** — total, pending, and reached-out lead counts.
   - **Filter tabs** — switch between All, Pending, and Reached Out.
   - **Leads table** — click any row to open the detail modal.
4. In the detail modal you can:
   - View all lead information and resume metadata.
   - Click **Download** to save the resume file.
   - Click **Mark as Reached Out** to transition the lead state.
5. Click **Sign Out** in the top-right corner to return to the login screen.

## Running Without Docker (development)

If you prefer running outside Docker, you still need Postgres and MailHog accessible. You can start just those:

```bash
docker compose up db mailhog
```

Then in a separate terminal:

```bash
python -m venv .venv
source .venv/bin/activate   # or .venv\Scripts\activate on Windows
pip install -r requirements.txt

# Point at the Dockerized Postgres (published on localhost:5432)
export DATABASE_URL="postgresql+psycopg://leads:leads@localhost:5432/leads"
export SMTP_HOST=localhost
export INTERNAL_API_KEY=supersecret

# Run migrations
alembic upgrade head

# Start the server
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## Troubleshooting

### 422 on multipart upload

Ensure `python-multipart` is installed — FastAPI requires it to parse `multipart/form-data`.

### "Invalid API key" on internal endpoints

- Confirm you are sending the `X-API-Key` header.
- Confirm the value matches `INTERNAL_API_KEY` in your `.env`.

### Emails not showing in MailHog

- Confirm MailHog is running: http://localhost:8025
- Confirm `SMTP_HOST` and `SMTP_PORT` are correct (`mailhog:1025` inside Docker, `localhost:1025` outside).

### Postgres connection issues

- Verify `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` are set.
- If you changed these after first run, reset volumes:

```bash
docker compose down -v
docker compose up --build
```

## Stop and Clean Up

```bash
# Stop services
docker compose down

# Stop and remove volumes (resets DB data)
docker compose down -v
```
