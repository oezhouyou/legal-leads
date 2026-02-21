<img src="https://r2cdn.perplexity.ai/pplx-full-logo-primary-dark%402x.png" style="height:64px;margin-right:32px"/>

# yes, please also generate runbook.md

```markdown
# runbook.md

## Purpose
This runbook explains how to run the Leads service locally (FastAPI + Postgres + local-disk resume storage + MailHog), validate the main flows, and troubleshoot common issues.

## Prereqs
- Docker + Docker Compose installed.
- Ports available on your machine:
  - 8000: API
  - 5432: Postgres
  - 8025: MailHog web UI
  - 1025: MailHog SMTP

## Services
- `api`: FastAPI app (serves HTTP, writes resumes to a local volume, talks to Postgres, sends email via SMTP).
- `db`: Postgres database container (initialized via POSTGRES_* env vars). The official Postgres image supports POSTGRES_USER/POSTGRES_PASSWORD/POSTGRES_DB for initial setup. [web:50]
- `mailhog`: Local SMTP sink + web UI. The MailHog container typically exposes 1025 (SMTP) and 8025 (web UI). [web:51][web:54]

## Configuration
Create a `.env` file in the repo root:

```bash
# App
APP_ENV=local
APP_HOST=0.0.0.0
APP_PORT=8000

# Internal auth (API key)
INTERNAL_API_KEY=supersecret

# Postgres
POSTGRES_HOST=db
POSTGRES_PORT=5432
POSTGRES_DB=leads
POSTGRES_USER=leads
POSTGRES_PASSWORD=leads

# SQLAlchemy-style URL (if used by the app)
DATABASE_URL=postgresql+psycopg://leads:leads@db:5432/leads

# Local disk resume storage (inside container)
RESUME_STORAGE_DIR=/var/lib/leads/resumes
MAX_RESUME_BYTES=10485760  # 10MB

# Email (MailHog)
SMTP_HOST=mailhog
SMTP_PORT=1025
SMTP_FROM=no-reply@example.local
ATTORNEY_NOTIFICATION_EMAIL=attorney@example.local
```


## Start locally (Docker Compose)

From repo root:

```bash
docker compose up --build
```

Wait until:

- API is reachable: `http://localhost:8000`
- OpenAPI docs: `http://localhost:8000/docs`
- MailHog UI: `http://localhost:8025` (MailHog web UI is commonly on 8025). [web:54]


## Database migrations

If you use Alembic migrations, run them after containers are up:

```bash
docker compose exec api alembic upgrade head
```

If the take-home implementation skips migrations for speed, the app may create tables on startup; if so, note that in README and remove this section.

## Smoke tests (end-to-end)

### 1) Create a lead (public)

This endpoint expects `multipart/form-data` with text fields + an uploaded file, which is FastAPI’s documented approach for uploads (via `UploadFile`). [web:6]

```bash
curl -X POST "http://localhost:8000/public/leads" \
  -H "Accept: application/json" \
  -F "first_name=Ada" \
  -F "last_name=Lovelace" \
  -F "email=ada@example.com" \
  -F "resume=@./samples/resume.pdf;type=application/pdf"
```

Expected: `201` with JSON including `id` and `state=PENDING`.

### 2) Confirm emails were “sent”

Open MailHog UI:

- http://localhost:8025 [web:54]

Expected:

- One email to `ada@example.com` (prospect confirmation)
- One email to `ATTORNEY_NOTIFICATION_EMAIL` (internal notification)


### 3) List leads (internal)

Internal endpoints require `X-API-Key`:

```bash
curl "http://localhost:8000/internal/leads?limit=50&offset=0" \
  -H "X-API-Key: supersecret"
```

Expected: `200` with `{ items: [...], total: ... }`.

### 4) Get lead details (internal)

```bash
LEAD_ID="<paste id from create response>"

curl "http://localhost:8000/internal/leads/${LEAD_ID}" \
  -H "X-API-Key: supersecret"
```

Expected: `200` with lead fields + resume metadata.

### 5) Download resume (internal)

```bash
curl -L "http://localhost:8000/internal/leads/${LEAD_ID}/resume" \
  -H "X-API-Key: supersecret" \
  -o downloaded_resume.pdf
```

Expected: `downloaded_resume.pdf` exists and matches the uploaded file.

### 6) Mark reached out (internal)

```bash
curl -X PATCH "http://localhost:8000/internal/leads/${LEAD_ID}" \
  -H "X-API-Key: supersecret" \
  -H "Content-Type: application/json" \
  -d '{ "state": "REACHED_OUT" }'
```

Expected: `200` with `state=REACHED_OUT` and a non-null `reached_out_at`.

## Running the API outside Docker (optional)

If you run locally with a Python venv, you can start Uvicorn directly:

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Uvicorn is the typical ASGI server used to run FastAPI apps and supports `--reload` in development. [web:55][web:48]

Make sure your `DATABASE_URL` points to a reachable Postgres (either local or the docker `db` container with published ports).

## Troubleshooting

### API can’t parse multipart form uploads

Symptoms:

- 422 errors when uploading
- Errors mentioning multipart parsing

Fix:

- Ensure `python-multipart` is installed (FastAPI requires it to receive `multipart/form-data` with files/forms). [web:42]


### “Invalid API key” on internal endpoints

- Confirm you are sending `X-API-Key: <value>`
- Confirm `.env` `INTERNAL_API_KEY` matches


### Email not showing in MailHog

- Confirm MailHog is running and UI is accessible at `http://localhost:8025`. [web:54]
- Confirm app SMTP settings:
    - `SMTP_HOST=mailhog`
    - `SMTP_PORT=1025` (MailHog SMTP commonly listens on 1025). [web:51]


### Postgres auth/DB init issues

- Verify `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` are set (Postgres image uses these for initialization). [web:50]
- If you changed these values after a first run, remove volumes to re-init:

```bash
docker compose down -v
docker compose up --build
```


## Stop and clean up

Stop services:

```bash
docker compose down
```

Stop and remove volumes (DB data reset):

```bash
docker compose down -v
```

```
<span style="display:none">[^1][^10][^11][^12][^13][^14][^15][^2][^3][^4][^5][^6][^7][^8][^9]</span>

<div align="center">⁂</div>

[^1]: https://fastapi.tiangolo.com/deployment/manually/
[^2]: https://fastapi.tiangolo.com/deployment/server-workers/
[^3]: https://fastapi.tiangolo.com/tutorial/first-steps/
[^4]: https://uvicorn.dev
[^5]: https://uvicorn.run
[^6]: https://hub.docker.com/_/postgres
[^7]: https://github.com/mailhog/MailHog/issues/452
[^8]: https://www.tutorialspoint.com/fastapi/fastapi_uvicorn.htm
[^9]: https://www.warp.dev/terminus/postgres-docker-compose
[^10]: https://www.bennadel.com/blog/4340-using-mailhog-smtp-server-with-coldfusion-and-docker.htm
[^11]: https://www.geeksforgeeks.org/python/fastapi-uvicorn/
[^12]: https://github.com/docker-library/docs/blob/master/postgres/README.md
[^13]: https://mailtrap.io/blog/mailhog-explained/
[^14]: https://docs.astral.sh/uv/guides/integration/fastapi/
[^15]: https://dev.to/yugabyte/docker-composeyaml-to-start-yugabytedb-with-postgresuser-postgrespassword-postgresdb-env-4do3```

