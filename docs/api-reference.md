# SmartHire API Reference

Base prefix: `/api`. Request schemas and validation are authoritative. Protected routes require `Authorization: Bearer <access-token>`. IDs are scoped to the authenticated user where applicable. API docs are enabled by default for development and can be disabled in production configuration.

## Authentication

| Method | Endpoint | Auth | Request | Response |
| --- | --- | --- | --- | --- |
| POST | `/api/auth/register` | No | `email`, `password`, and `display_name` | 201; public registered-user fields. Duplicate email returns 409. |
| POST | `/api/auth/login` | No | `email`, `password` | 200; bearer access token and expiry. Invalid credentials return 401. |

## User and account

| Method | Endpoint | Auth | Request | Response |
| --- | --- | --- | --- | --- |
| GET | `/api/users/me` | Yes | None | 200; current public profile. |
| PATCH | `/api/users/me` | Yes | `display_name` | 200; updated public profile. |
| POST | `/api/users/me/password` | Yes | `current_password`, `new_password` | 204; incorrect current password returns 400; invalid new password returns 422. |
| DELETE | `/api/users/me` | Yes | `current_password` | 204 after account deletion and required cleanup succeed. |

## Resume management

| Method | Endpoint | Auth | Request | Response |
| --- | --- | --- | --- | --- |
| POST | `/api/resumes/upload` | Yes | Multipart PDF/DOCX field `file`; upload limit applies | 201; public resume metadata. |
| GET | `/api/resumes?limit=20&offset=0` | Yes | Optional pagination values | 200; owned resume metadata list. |
| GET | `/api/resumes/{resume_id}` | Yes | Owned resume ID | 200; metadata, not the private file or extracted text. Missing/other-user resource is not exposed. |
| DELETE | `/api/resumes/{resume_id}` | Yes | Owned resume ID | 204 on deletion. |

## Job descriptions

| Method | Endpoint | Auth | Request | Response |
| --- | --- | --- | --- | --- |
| POST | `/api/job-descriptions` | Yes | Job title and description text | 201; saved job description and recognized skills. Saving does not create an analysis. |
| GET | `/api/job-descriptions` | Yes | None | 200; owned job descriptions. |
| GET | `/api/job-descriptions/{job_description_id}` | Yes | Owned job-description ID | 200; saved job description. |
| DELETE | `/api/job-descriptions/{job_description_id}` | Yes | Owned job-description ID | 204 on deletion. |

## Analysis and suggestions

| Method | Endpoint | Auth | Request | Response |
| --- | --- | --- | --- | --- |
| POST | `/api/analyses` | Yes | `resume_id`, `job_description_id` | 201; new persisted analysis snapshot. Requires recognized required skills. |
| GET | `/api/analyses?limit=20&offset=0` | Yes | Optional pagination values | 200; owned analysis history. |
| GET | `/api/analyses/{analysis_id}` | Yes | Owned analysis ID | 200; score, matched and missing skill results. |
| GET | `/api/analyses/{analysis_id}/improvement-suggestions` | Yes | Owned analysis ID | 200; available missing-skill and statement-clarity guidance. |

## Health

| Method | Endpoint | Auth | Request | Response |
| --- | --- | --- | --- | --- |
| GET | `/api/health` | No | None | 200; process health. It does not guarantee database connectivity. |

Rate limits apply to selected write/authentication endpoints. Request size limits and safe error behavior are described in the [backend guide](../Backend/README.md) and [deployment security guide](deployment-security.md). Exact schema details are defined under `Backend/src/smarthire_backend/schemas/`.
