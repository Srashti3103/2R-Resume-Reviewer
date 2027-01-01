# SmartHire

**Resume review and job matching, grounded in the skills your documents actually contain.**

SmartHire is a portfolio project that helps a user compare an uploaded PDF or DOCX resume with a saved job description. It extracts document text, recognizes skills from the application's catalog, and reports which required skills matched or were not found. The result is a transparent skill-coverage measure, not an official ATS score or a prediction of hiring outcomes.

## Why this project

Job seekers often need to compare a resume with role requirements and identify areas to review. SmartHire provides a repeatable workflow to save resumes and job descriptions, inspect skill overlap, revisit prior analyses, and receive cautious improvement guidance tied to extracted resume content.

## Features

- Register and sign in with password-based authentication.
- Upload PDF and DOCX resumes; extract text and catalog-recognized skills.
- Create, list, view, and delete saved job descriptions; extract recognized required skills.
- Select an owned resume and saved job description to create an analysis.
- Review matched and missing required skills, match percentage, and analysis history.
- View missing-skill learning guidance and possible resume-statement clarity suggestions where available.
- Manage saved resumes, display name, password, and account settings.

## Technology

| Area | Technologies |
| --- | --- |
| Frontend | React, JavaScript, Vite, Tailwind CSS 3, React Router DOM |
| Backend | Python, FastAPI, Pydantic, SQLAlchemy, Alembic |
| Database | MySQL |
| Security | JWT bearer authentication, Argon2 password hashing, rate limits and request validation |
| Documents | pypdf and python-docx |

## User workflow

1. Create an account and sign in.
2. Upload a PDF or DOCX resume. SmartHire stores the file privately and saves extracted text with the authenticated account.
3. Save a job description. Recognized required skills are extracted from its text.
4. Choose a saved resume and job description and start an analysis.
5. Review the required-skill overlap, missing skills, score, and available improvement suggestions. Reopen saved reports from Analysis History.

Saving a job description does not itself create an analysis. Users can manage resumes and job descriptions from their authenticated account.

## Matching methodology

The backend compares the catalog skill IDs extracted from the selected resume and job description. Every recognized required job skill is classified as matched when its ID is present among the resume's extracted skills; otherwise it is missing. The score is:

```text
(number of matched required skills / number of recognized required skills) × 100
```

The result is rounded to two decimal places using half-up rounding. Additional resume skills do not raise the score because the denominator contains only recognized required job skills. An analysis cannot be created when the job description has no recognized required skills. This deterministic catalog-overlap score is not an official ATS benchmark or hiring probability.

## Architecture

The React application calls the FastAPI service over JSON and authenticated bearer-token requests. FastAPI applies ownership checks, uses SQLAlchemy for MySQL access, and delegates upload, extraction, matching, and cleanup to backend services. See [architecture and data flows](docs/architecture.md), the [API reference](docs/api-reference.md), and the [deployment security guide](docs/deployment-security.md).

## Repository layout

```text
SmartHire/
├── Backend/
│   ├── src/smarthire_backend/   # API, schemas, services, models, database and security
│   ├── migrations/              # Alembic revisions
│   ├── tests/                   # Backend pytest suite
│   └── pyproject.toml           # Python dependency declarations
├── Frontend/
│   ├── src/                     # React routes, screens, API modules and tests
│   ├── public/                  # Public static assets and SPA redirect file
│   ├── package.json
│   └── package-lock.json
├── docs/                        # Architecture, API and deployment documentation
└── stitch_smarthire_ai_platform_frontend/ # Source Stitch design export
```

## Local setup

### Prerequisites

- Python 3.11–3.13.
- Node.js 22.13 or later in the Node 22 line; npm 10 or later.
- MySQL Server 8.0+ and a database/user provisioned for local development.

### Backend

In PowerShell:

```powershell
cd D:\SmartHire\Backend
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
```

Set the local database settings and a development JWT secret in `Backend/.env`. The required names and production-only validation rules are documented in the [backend guide](Backend/README.md) and [.env.example](Backend/.env.example). Keep secrets out of source control.

Create the local MySQL database and account using your MySQL administrator. Then, from `Backend` with the virtual environment active, inspect and apply pending migrations when appropriate:

```powershell
alembic current
alembic upgrade head --sql
alembic upgrade head
python -m uvicorn smarthire_backend.main:app --reload --host 127.0.0.1 --port 8000
```

`alembic upgrade head --sql` renders SQL for review; it does not apply it. `alembic upgrade head` changes the configured database, so review the pending revisions and back up as appropriate before running it.

### Frontend

In another terminal:

```powershell
cd D:\SmartHire\Frontend
npm ci
Copy-Item .env.example .env.local
npm run dev
```

For local development, `VITE_API_BASE_URL` can be set to `http://127.0.0.1:8000`; the Vite configuration also has a local fallback. Production builds require a valid HTTPS API URL. See the [frontend guide](Frontend/README.md).

## Tests and quality checks

From `Backend`:

```powershell
python -m pytest
python -m pip check
```

From `Frontend`:

```powershell
npm test
npm run lint
$env:VITE_API_BASE_URL = "https://api.example"
npm run build
Remove-Item Env:VITE_API_BASE_URL
```

The backend tests use mocked database sessions for application behavior and do not apply migrations. The frontend tests use Vitest. The production build command above uses a reserved placeholder domain; replace it with the deployment API URL in a real build environment.

## Security and dependency maintenance

Production configuration, TLS responsibilities, storage, backups, request limits, and current limitations are described in the [deployment security guide](docs/deployment-security.md). The backend uses Argon2 password hashing and bearer JWT authentication; resume files are stored in private backend storage, with extracted text held in MySQL. Encryption at rest is not claimed by this repository.

Run `pip-audit --local` from a separate audit/CI environment and `npm audit` when their advisory sources are reachable. See the [backend](Backend/README.md#dependency-maintenance-and-security-audits) and [frontend](Frontend/README.md#dependency-security) procedures. An offline or failed advisory scan is incomplete, not a clean result.

## Screenshots

The repository contains a landing-page check image and application illustration assets, but a verified set of current screenshots covering the user journey was not established during this documentation pass. Capture current landing, dashboard, resume upload, job matching, analysis result, and history screens using synthetic demo data before adding README screenshots. Do not use personal resumes or account details.

## Limitations and future work

The score is catalog-based skill overlap; it does not assess semantic equivalence, experience depth, seniority, or hiring outcomes. Recognition depends on the current skill catalog and extraction rules. Suggestion content is limited to data produced by the implemented service. Production hosting, distributed rate limiting, database TLS configuration, backups, and external vulnerability verification require deployment/operator work or connected audit tooling.

Possible future work includes broader skill coverage, carefully evaluated semantic matching, additional recommendation quality improvements, deployment infrastructure, and automated dependency auditing in connected CI. These are not represented as completed features.
