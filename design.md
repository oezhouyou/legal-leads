<img src="https://r2cdn.perplexity.ai/pplx-full-logo-primary-dark%402x.png" style="height:64px;margin-right:32px"/>

## Design (Postgres + local disk + API key)

This service is a FastAPI application that supports (1) a public lead submission form with resume upload and (2) an internal, API-key-guarded set of endpoints to list leads, view details, download resumes, and update lead state. It persists lead data in Postgres and stores uploaded resumes on local disk, while triggering prospect + attorney notification emails asynchronously using FastAPI background tasks. FastAPI’s `BackgroundTasks` is designed to run tasks after returning a response, keeping the submission endpoint fast.[^1]

### Key stack choices

- **API framework:** FastAPI (async-friendly, OpenAPI generated automatically, dependency injection for auth).
- **DB:** Postgres (single source of truth for lead state + metadata).
- **File storage:** local disk path (e.g., `/var/lib/leads/resumes`), storing only metadata + file path in Postgres.
- **Internal auth:** static API key via header (e.g., `X-API-Key`) using `fastapi.security.APIKeyHeader`, which extracts the key from a named header and integrates it into OpenAPI documentation.[^2]
- **Public upload:** `multipart/form-data` using FastAPI `UploadFile` for the resume, which is the documented pattern for file uploads in FastAPI.[^3]
- **Email sending:** best-effort on submit, scheduled via background tasks so we don’t block the HTTP response.[^4]


## Architecture \& flows

### Public submission flow

1. Prospect submits `POST /public/leads` as `multipart/form-data` with text fields + `resume` file. FastAPI expects `python-multipart` installed to receive form data and files.[^5]
2. API validates inputs, writes the resume to disk, and inserts a `leads` row in Postgres with `state=PENDING`.
3. API returns `201 Created` immediately, then schedules two background email tasks (prospect confirmation + attorney notification) using `BackgroundTasks.add_task(...)`.[^1]

### Internal review flow

1. Attorney UI (not built) calls internal endpoints with `X-API-Key`. `APIKeyHeader` extracts the value from that header as a dependency input.[^2]
2. Attorneys list/filter leads, view details, download resume, and mark a lead as `REACHED_OUT`.

## Data model (Postgres)

Single table `leads` (plus optional `internal_api_keys` table if you don’t want a single env var key).

### Table: `leads`

- `id` UUID PK
- `first_name` TEXT NOT NULL
- `last_name` TEXT NOT NULL
- `email` TEXT NOT NULL (index)
- `resume_path` TEXT NOT NULL (absolute or storage-root-relative path)
- `resume_filename` TEXT NOT NULL
- `resume_content_type` TEXT NULL
- `resume_size_bytes` BIGINT NULL
- `state` TEXT NOT NULL CHECK IN (`PENDING`, `REACHED_OUT`) DEFAULT `PENDING`
- `created_at` TIMESTAMPTZ NOT NULL DEFAULT now()
- `updated_at` TIMESTAMPTZ NOT NULL DEFAULT now()
- `reached_out_at` TIMESTAMPTZ NULL


### State machine

- Allowed: `PENDING -> REACHED_OUT`
- Disallowed: `REACHED_OUT -> PENDING` (unless explicitly added later)


## API spec (concrete examples)

### Auth convention (internal only)

All `/internal/*` endpoints require: `X-API-Key: <key>`. The header name is implemented via `APIKeyHeader(name="X-API-Key")` so it appears in OpenAPI and is extracted automatically.[^2]

***

### 1) Create lead (public)

**POST** `/public/leads`
**Content-Type:** `multipart/form-data` (text fields + file upload)[^3]
**Fields:** `first_name`, `last_name`, `email`, `resume` (file)

**curl**

```bash
curl -X POST "http://localhost:8000/public/leads" \
  -H "Accept: application/json" \
  -F "first_name=Ada" \
  -F "last_name=Lovelace" \
  -F "email=ada@example.com" \
  -F "resume=@/path/to/resume.pdf;type=application/pdf"
```

**201 Response**

```json
{
  "id": "4b63f2b2-43d4-4c28-a8b3-9c80411c37e5",
  "state": "PENDING",
  "created_at": "2026-02-21T23:01:12.120Z"
}
```

**400 Examples**

```json
{ "detail": "Invalid email" }
```

```json
{ "detail": "Unsupported resume file type" }
```

Notes:

- Use `UploadFile` for `resume` to handle uploaded file metadata (`filename`, `content_type`) in the request handler.[^3]
- Ensure `python-multipart` is installed or FastAPI can’t parse the form/file body.[^5]

***

### 2) List leads (internal)

**GET** `/internal/leads?state=PENDING&limit=50&offset=0&q=ada`
**Headers:** `X-API-Key: ...`

**curl**

```bash
curl "http://localhost:8000/internal/leads?state=PENDING&limit=50&offset=0&q=ada" \
  -H "X-API-Key: supersecret"
```

**200 Response**

```json
{
  "items": [
    {
      "id": "4b63f2b2-43d4-4c28-a8b3-9c80411c37e5",
      "first_name": "Ada",
      "last_name": "Lovelace",
      "email": "ada@example.com",
      "state": "PENDING",
      "created_at": "2026-02-21T23:01:12.120Z"
    }
  ],
  "limit": 50,
  "offset": 0,
  "total": 1
}
```

**401 Response**

```json
{ "detail": "Invalid API key" }
```


***

### 3) Get lead details (internal)

**GET** `/internal/leads/{lead_id}`
**Headers:** `X-API-Key: ...`

**curl**

```bash
curl "http://localhost:8000/internal/leads/4b63f2b2-43d4-4c28-a8b3-9c80411c37e5" \
  -H "X-API-Key: supersecret"
```

**200 Response**

```json
{
  "id": "4b63f2b2-43d4-4c28-a8b3-9c80411c37e5",
  "first_name": "Ada",
  "last_name": "Lovelace",
  "email": "ada@example.com",
  "state": "PENDING",
  "created_at": "2026-02-21T23:01:12.120Z",
  "updated_at": "2026-02-21T23:01:12.120Z",
  "reached_out_at": null,
  "resume": {
    "filename": "resume.pdf",
    "content_type": "application/pdf",
    "size_bytes": 248193,
    "download_url": "/internal/leads/4b63f2b2-43d4-4c28-a8b3-9c80411c37e5/resume"
  }
}
```

**404 Response**

```json
{ "detail": "Lead not found" }
```


***

### 4) Mark reached out (internal)

**PATCH** `/internal/leads/{lead_id}`
**Headers:** `X-API-Key: ...`
**Body:**

```json
{ "state": "REACHED_OUT" }
```

**curl**

```bash
curl -X PATCH "http://localhost:8000/internal/leads/4b63f2b2-43d4-4c28-a8b3-9c80411c37e5" \
  -H "X-API-Key: supersecret" \
  -H "Content-Type: application/json" \
  -d '{ "state": "REACHED_OUT" }'
```

**200 Response**

```json
{
  "id": "4b63f2b2-43d4-4c28-a8b3-9c80411c37e5",
  "state": "REACHED_OUT",
  "reached_out_at": "2026-02-21T23:10:44.901Z",
  "updated_at": "2026-02-21T23:10:44.901Z"
}
```

**409 Response (invalid transition)**

```json
{ "detail": "Invalid state transition" }
```


***

### 5) Download resume (internal)

**GET** `/internal/leads/{lead_id}/resume`
**Headers:** `X-API-Key: ...`
**Response:** file download (PDF/DOC/DOCX)

Implementation note: use `FileResponse` (or `StreamingResponse` for very large files) to send files from disk.[^6][^7]

**curl**

```bash
curl -L "http://localhost:8000/internal/leads/4b63f2b2-43d4-4c28-a8b3-9c80411c37e5/resume" \
  -H "X-API-Key: supersecret" \
  -o resume.pdf
```

**404 Response**

```json
{ "detail": "Resume not found" }
```


***

### Optional (recommended): Health check

**GET** `/healthz` → `200 { "status": "ok" }`

## Implementation notes (repo-ready)

- **Email background tasks:** schedule sending after returning `201` so the user isn’t blocked by SMTP/provider latency; this matches FastAPI’s intended use of `BackgroundTasks` for post-response work.[^1]
- **Uploads:** accept `resume` as `UploadFile` in a `multipart/form-data` endpoint; this is the standard FastAPI upload approach, and it requires `python-multipart` installed.[^5][^3]
- **API key auth:** implement an internal dependency using `APIKeyHeader(name="X-API-Key")` to extract the header value and compare to the configured key(s).[^2]

If you want, I can also produce a matching `docs/runbook.md` outline (docker-compose services, env vars, migration commands) so your repo reads like a complete take-home submission.
<span style="display:none">[^10][^11][^12][^13][^14][^15][^16][^17][^8][^9]</span>

<div align="center">⁂</div>

[^1]: https://fastapi.tiangolo.com/reference/background/

[^2]: https://fastapi.tiangolo.com/reference/security/

[^3]: https://fastapi.tiangolo.com/tutorial/request-files/

[^4]: https://fastapi.tiangolo.com/tutorial/background-tasks/

[^5]: https://fastapi.tiangolo.com/tutorial/request-forms-and-files/

[^6]: https://stackoverflow.com/questions/60716529/download-file-using-fastapi

[^7]: https://oneuptime.com/blog/post/2026-02-03-fastapi-file-downloads/view

[^8]: https://fastapi.tiangolo.com/tutorial/security/

[^9]: https://github.com/tiangolo/fastapi/discussions/8676

[^10]: https://stackoverflow.com/questions/77643838/customized-security-in-fastapi

[^11]: https://joshdimella.com/blog/adding-api-key-auth-to-fast-api

[^12]: https://github.com/tiangolo/fastapi/discussions/11526

[^13]: https://oneuptime.com/blog/post/2026-02-02-fastapi-openapi-documentation/view

[^14]: https://github.com/fastapi/fastapi/discussions/7964

[^15]: https://machinelearningmastery.com/securing-fastapi-endpoints-for-mlops-an-authentication-guide/

[^16]: https://www.speakeasy.com/openapi/frameworks/fastapi

[^17]: https://davidmuraya.com/blog/fastapi-file-downloads/

