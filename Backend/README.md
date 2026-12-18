# SmartHire backend

FastAPI backend for user accounts, JWT authentication, MySQL persistence, and authenticated PDF/DOCX resume upload with text extraction. AI matching and analysis APIs are not implemented yet.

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

## Tests

```powershell
python -m pytest
```

Tests cover authentication, profile access, resume upload validation and extraction, private file cleanup, and model metadata using mocked database sessions. They do not require production data or apply migrations.

## Project map

- `src/smarthire_backend/main.py`: FastAPI application and CORS setup.
- `src/smarthire_backend/core/config.py`: validated environment settings; database credentials are optional at application startup so the health endpoint stays available.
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

CORS defaults to the Vite origin `http://localhost:5173` and permits the API's GET/POST methods and JSON/Authorization headers.
