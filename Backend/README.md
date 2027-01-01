# SmartHire backend

FastAPI backend for authenticated user accounts, resume and job-description management, matching analyses, analysis history, and resume improvement suggestions, backed by MySQL. See the [root project README](../README.md), [architecture](../docs/architecture.md), and [API reference](../docs/api-reference.md).

For production security responsibilities and a deployment checklist, see the [SmartHire Deployment Security Guide](../docs/deployment-security.md). This README covers backend setup and application-specific configuration.

## Requirements

- Python 3.11–3.13 and PowerShell on Windows.
- MySQL Server 8.0+ reachable by the backend.
- A MySQL database and a least-privilege application account created by the database administrator.

## Install, configure, and start

```powershell
cd D:\SmartHire\Backend
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
```

Edit the local `.env` with the MySQL host, database name, application username, and password supplied by your administrator. `.env` is ignored by Git. Do not paste secrets into source files or commit `.env`.

Then start the API:

```powershell
python -m uvicorn smarthire_backend.main:app --reload --host 127.0.0.1 --port 8000
```

API docs: `http://127.0.0.1:8000/docs`. Health check: `Invoke-RestMethod http://127.0.0.1:8000/api/health`. The health endpoint is a process check and does not claim that MySQL is connected.

API documentation is enabled by default for local development. Set `SMARTHIRE_API_DOCS_ENABLED=false` in the deployment environment to disable `/docs`, `/redoc`, and `/openapi.json`. This setting is evaluated when the application is created; the application does not infer an environment from the host name or deployment platform.

### Production environment configuration

`SMARTHIRE_ENVIRONMENT` defaults to `development`. Set it to `production` to enable startup validation of required database and JWT settings, explicit HTTPS CORS origins, and disabled API docs. For the full production configuration example and deployment responsibilities, see the [Deployment Security Guide](../docs/deployment-security.md#development-and-production-configuration).

## Database setup and migrations

Configure the local MySQL server, database, and application account as described by your deployment environment. This application uses MySQL and does not silently substitute SQLite.

The existing installation has revisions `0001_initial` and `0002_add_user_password_hash`; this phase adds `0003_add_resume_extracted_text`. Check the database's current revision before proceeding. `alembic upgrade head --sql` renders SQL for review and does not apply it; do not execute that rendered SQL separately.

```powershell
alembic upgrade head --sql
```

To apply only revisions that are pending in the configured database, run:

```powershell
alembic upgrade head
```

The migration chain contains the initial schema, the user password hash, and the nullable `resumes.extracted_text` column. This phase does not apply migrations automatically. Review the pending migration and run `alembic upgrade head` when approved. Alembic applies only revisions not already recorded in its version table.

Rolling back the latest resume-text migration with `alembic downgrade -1` removes the `extracted_text` column and its contents. Back up first and check the current Alembic revision before using downgrade commands.

## Resume upload

`POST /api/resumes/upload` requires a bearer token and a PDF or DOCX multipart field named `file`. Files are limited to 10 MB, stored under `Backend/private_storage/resumes` with generated storage keys, and excluded from Git. Extracted text is persisted in MySQL; neither it nor the private storage key is returned by the upload response.

After applying the pending migration, open `http://127.0.0.1:8000/docs`, authorize with a test account's access token, and try `POST /api/resumes/upload` with a test document. Do not use a personal resume for development testing.

## Request and response hardening

The application enforces streamed API body limits and adds `X-Content-Type-Options: nosniff`, API `Cache-Control: no-store`, and documentation `Referrer-Policy: no-referrer`. These are application controls; they do not configure TLS, HSTS, or ingress limits. See the [Deployment Security Guide](../docs/deployment-security.md#reverse-proxy-limits-headers-and-logs) for the infrastructure boundary.

## API rate limits

The API applies fixed-window limits to registration, login, resume upload, job-description creation, analysis creation, and password update. Each request that reaches the endpoint consumes an attempt whether the operation succeeds or returns an application error. Framework-level request validation that rejects a body before the endpoint runs does not consume an endpoint attempt.

| Setting suffix | Default |
| --- | ---: |
| `RATE_LIMIT_REGISTRATION_REQUESTS` / `RATE_LIMIT_REGISTRATION_WINDOW_SECONDS` | 5 / 900 seconds per client IP |
| `RATE_LIMIT_LOGIN_IP_REQUESTS` / `RATE_LIMIT_LOGIN_IP_WINDOW_SECONDS` | 10 / 900 seconds per client IP |
| `RATE_LIMIT_LOGIN_ACCOUNT_REQUESTS` / `RATE_LIMIT_LOGIN_ACCOUNT_WINDOW_SECONDS` | 10 / 900 seconds per normalized email identifier |
| `RATE_LIMIT_RESUME_UPLOAD_REQUESTS` / `RATE_LIMIT_RESUME_UPLOAD_WINDOW_SECONDS` | 10 / 3600 seconds per authenticated user |
| `RATE_LIMIT_JOB_DESCRIPTION_CREATE_REQUESTS` / `RATE_LIMIT_JOB_DESCRIPTION_CREATE_WINDOW_SECONDS` | 20 / 3600 seconds per authenticated user |
| `RATE_LIMIT_ANALYSIS_CREATE_REQUESTS` / `RATE_LIMIT_ANALYSIS_CREATE_WINDOW_SECONDS` | 20 / 3600 seconds per authenticated user |
| `RATE_LIMIT_PASSWORD_UPDATE_REQUESTS` / `RATE_LIMIT_PASSWORD_UPDATE_WINDOW_SECONDS` | 5 / 900 seconds per authenticated user |
| `RATE_LIMIT_MAX_ENTRIES` | 50,000 active buckets per application process |

Set these as `SMARTHIRE_`-prefixed environment variables, for example `SMARTHIRE_RATE_LIMIT_LOGIN_IP_REQUESTS=8`. Keep limits positive and review expected traffic before lowering them. A rejected request receives HTTP 429, a generic message, and `Retry-After` in seconds. No permanent account lockout is used.

Client IP identification uses the ASGI peer address (`request.client.host`) and does not read `X-Forwarded-For` or other caller-supplied forwarding headers. Behind a reverse proxy, configure the ASGI server to trust proxy headers only from known proxy addresses; otherwise requests may share the proxy's peer address and therefore share anonymous IP quotas. Malformed or missing peer addresses use a shared fallback bucket.

The limiter is synchronized and bounded within one application process. It stores only keyed, process-ephemeral digests of identifiers and resets on process restart. Workers and replicas have independent counters, so this is not a distributed limit. For multi-worker production deployments, use a shared rate-limit service or enforce equivalent limits at a trusted gateway before relying on aggregate quotas.

## Tests

```powershell
python -m pytest
```

Tests cover authentication, profile access, resume upload validation and extraction, private file cleanup, and model metadata using mocked database sessions. They do not require production data or apply migrations.

## Project map

- `src/smarthire_backend/main.py`: FastAPI application and CORS setup.
- `src/smarthire_backend/core/config.py`: validated environment settings; database credentials are optional in development and required when production mode is selected.
- `src/smarthire_backend/db/base.py`: SQLAlchemy declarative base and timestamp mixin.
- `src/smarthire_backend/db/engine.py`: MySQL URL validation and lazy SQLAlchemy engine creation.
- `src/smarthire_backend/db/session.py`: session factory and cleanup-safe FastAPI dependency `get_db`.
- `src/smarthire_backend/api/routes/resumes.py`: authenticated resume upload endpoint.
- `src/smarthire_backend/services/resume_upload.py`: bounded validation, private storage, and PDF/DOCX text extraction.
- `src/smarthire_backend/models/entities.py`: ORM models, constraints, indexes, and relationships.
- `alembic.ini`, `migrations/env.py`: migration configuration and model metadata connection.
- `migrations/versions/0003_add_resume_extracted_text.py`: additive nullable extracted-text migration; apply before uploading resumes.
- `.env.example`: placeholder-only local configuration reference. `.gitignore` excludes `.env`.
- `pyproject.toml`: Python package and runtime/development dependency declarations.

The API is organized into route modules for authentication, users, resumes, job descriptions, analyses, improvement suggestions, and health. Authentication is bearer JWT based; user-owned resources are accessed through the current-user dependency. For endpoint details, see the [API reference](../docs/api-reference.md).

## Dependency maintenance and security audits

The project requires Python 3.11 through 3.13. Runtime and development dependency ranges are declared in `pyproject.toml`; the repository does not currently commit a Python dependency lockfile. Install the project and development dependencies with `python -m pip install -e ".[dev]"` in a virtual environment.

For a local consistency check, run `python -m pip check`. For an installed-environment advisory scan, run `pip-audit --local` in a temporary or CI environment without adding the tool to the application environment. The scan needs access to its vulnerability data source. The repository has no Python lockfile, so this does not establish an audit result for every possible resolution of the declared version ranges. A failed or offline scan is incomplete and must not be reported as a clean audit. Review each advisory's affected range and dependency path, then choose the smallest compatible fix and run the backend tests. Do not upgrade broadly or ignore an advisory solely to make the report pass.

## Dependencies

- FastAPI and Uvicorn: HTTP API and ASGI server.
- Pydantic Settings: typed environment configuration; `SecretStr` protects password display.
- SQLAlchemy 2.x: ORM, MySQL engine, and sessions.
- PyMySQL: pure-Python MySQL driver.
- Alembic: versioned database schema migrations.
- python-multipart: multipart upload parsing for FastAPI.
- pypdf: PDF text extraction.
- python-docx: DOCX text extraction.
- HTTPX2 and pytest: API test client and test runner.

CORS defaults to the Vite origin `http://localhost:5173` in development. It permits GET, POST, PATCH, and DELETE, with JSON and Authorization headers, and does not enable credentialed browser requests. Production origins are validated as explicit HTTPS origins; see the [Deployment Security Guide](../docs/deployment-security.md#cors-and-browser-authentication).
