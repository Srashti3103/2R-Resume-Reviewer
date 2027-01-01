# SmartHire Architecture

SmartHire is a single React frontend and FastAPI backend backed by MySQL. The repository does not define a production hosting topology or separate cloud services.

```mermaid
flowchart LR
  Browser[Browser / React + Vite]
  API[FastAPI application]
  Auth[JWT and current-user dependency]
  Services[Application services]
  DB[(MySQL via SQLAlchemy)]
  Files[Private resume storage]
  Browser -->|JSON and bearer Authorization| API
  API --> Auth
  API --> Services
  Services --> DB
  Services --> Files
```

## Frontend

`Frontend/src/App.jsx` defines public and protected routes. `AuthContext` holds the current user and access token in memory. API modules use the shared client to call the backend. `StitchScreen` connects the existing Google Stitch-derived visual exports to route behavior; application work should preserve that visual foundation. The source design export is in `stitch_smarthire_ai_platform_frontend/`.

## Backend

`Backend/src/smarthire_backend/main.py` creates the FastAPI app, installs middleware, and includes the API router. Route modules under `api/routes/` validate requests, apply authentication and ownership checks, and delegate business operations to `services/`. Pydantic schemas describe API input and output. SQLAlchemy models and session helpers are under `models/` and `db/`; Alembic revisions are under `Backend/migrations/`.

## API communication and authentication

The frontend sends HTTP requests to the configured API base URL. Protected requests send a bearer access token in the `Authorization` header. FastAPI validates the JWT through `get_current_user`; resource queries scope resumes, job descriptions, and analyses to the authenticated account. Tokens are held in frontend memory and are not persisted to browser storage. Login/register return authentication/public account data; the backend does not use cookie authentication.

## Resume upload and extraction

1. The authenticated client sends a PDF or DOCX as multipart field `file` to `POST /api/resumes/upload`.
2. The backend enforces the upload request limit, validates file type and document structure, and copies data into a private staging file.
3. PDF or DOCX text is extracted. Skill extraction matches terms against the application's catalog.
4. The backend promotes the staged file to a generated UUID-based storage key and persists resume metadata, extracted text, and recognized skill associations in MySQL.
5. The upload service removes staging and lease files on normal success or error. The existing cleanup worker retries deletion tombstones and eligible stale staging cleanup; see the [deployment security guide](deployment-security.md#private-resume-storage-and-recovery) for limits.

Original filenames are metadata, not storage paths. The repository does not claim encryption at rest.

## Job descriptions and matching

Users save job-description text through the job-description API. The backend extracts recognized required skills using the skill catalog and stores associations with the owned job description. Creating an analysis requires an owned resume and owned job description. The matching service compares catalog skill IDs and stores a snapshot of matched and missing required skills. Its score is matched required skills divided by all recognized required skills, multiplied by 100 and rounded to two decimals. It rejects analysis creation when no required skills were recognized.

Analysis results and history are persisted in MySQL. Improvement suggestions are fetched for an owned analysis and include catalog-driven missing-skill guidance and possible statement clarity findings supported by extracted resume text.

## Database responsibilities and security boundaries

MySQL stores users, resumes and extracted text, job descriptions, analyses, and related skill associations. The backend constructs SQLAlchemy queries and applies user ownership filters. The database service, network restrictions, credentials, TLS, backups, and retention are deployment responsibilities described in the [security guide](deployment-security.md). Uploaded files reside in backend private storage, which must be provisioned as durable and private by the operator.

See the [API reference](api-reference.md) for implemented routes and the backend/frontend guides for local setup.
