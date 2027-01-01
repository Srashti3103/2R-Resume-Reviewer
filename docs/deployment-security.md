# SmartHire Deployment Security Guide

This guide separates protections implemented by SmartHire from controls that must be configured and verified by the deployment operator. The repository does not establish a production provider, domain, proxy, database service, storage volume, or backup system. Following this guide is not evidence that an external control is active.

For component setup, see the [backend guide](../Backend/README.md) and [frontend guide](../Frontend/README.md). The rate-limit values and detailed request limits remain in the backend guide.

Dependency versions and audit procedures are documented in the [backend dependency guidance](../Backend/README.md#dependency-maintenance-and-security-audits) and [frontend dependency guidance](../Frontend/README.md#dependency-security). Vulnerability results depend on current advisory data access; an unavailable registry or audit source means verification is incomplete, not that dependencies are clear.

## Development and production configuration

Local development remains HTTP-based: the frontend normally runs at `http://localhost:5173`, the backend runs on loopback, and backend API docs are enabled. The backend settings default to `SMARTHIRE_ENVIRONMENT=development` and retain the localhost CORS origin.

For a production API, set `SMARTHIRE_ENVIRONMENT=production`. The backend validates configuration when settings are created and refuses to start if required production values are missing or unsafe. Required settings are:

- `SMARTHIRE_JWT_SECRET_KEY`
- `SMARTHIRE_MYSQL_HOST`
- `SMARTHIRE_MYSQL_DATABASE`
- `SMARTHIRE_MYSQL_USER`
- `SMARTHIRE_MYSQL_PASSWORD`
- `SMARTHIRE_CORS_ORIGINS`
- `SMARTHIRE_API_DOCS_ENABLED=false`

`SMARTHIRE_MYSQL_PORT` is optional and defaults to `3306`. Production CORS configuration must contain one or more exact HTTPS frontend origins. The following uses a reserved placeholder domain; replace it with the actual frontend origin at deployment time:

```text
SMARTHIRE_ENVIRONMENT=production
SMARTHIRE_CORS_ORIGINS=["https://frontend.example"]
SMARTHIRE_API_DOCS_ENABLED=false
```

Provide the JWT secret and MySQL password through a protected deployment secret manager or equivalent runtime injection. Do not put secret values in source control, frontend variables, build output, support tickets, or logs. The backend `.env` file is for local configuration and is Git-ignored; production secret provisioning is the operator’s responsibility.

The frontend production build requires `VITE_API_BASE_URL` to be an absolute HTTPS URL. It rejects malformed values, credentials embedded in the URL, localhost/loopback hosts, query strings, and fragments. The build URL is public configuration and must not contain secrets. Local development keeps the API client’s loopback fallback. See [frontend deployment notes](../Frontend/README.md#deployment).

## HTTPS, TLS, and HSTS

**Application code:** The backend does not terminate TLS or enable HSTS. The frontend repository contains a Netlify-style SPA route fallback, but that file does not configure TLS, HTTP redirects, or security headers.

**Deployment operator:** Serve the frontend and public API over HTTPS. Configure the hosting platform or reverse proxy to terminate TLS with valid certificates and redirect HTTP requests to HTTPS. Protect any proxy-to-backend or backend-to-database network hop according to the trust boundary; do not assume that TLS at the public edge protects internal traffic.

Configure HSTS at the HTTPS edge, not on local HTTP. Enable it only after every affected hostname is HTTPS-ready. Add `includeSubDomains` or preload only after confirming every covered subdomain can remain HTTPS-only. Verify behavior in the deployed response headers.

## CORS and browser authentication

In development, the backend’s default CORS origin is `http://localhost:5173`. In production, configure `SMARTHIRE_CORS_ORIGINS` with exact HTTPS frontend origins. Production validation rejects wildcard, localhost, loopback, and non-HTTPS origins. Do not use `*` in production.

The backend permits the `Authorization` header and does not enable credentialed CORS. The frontend sends bearer tokens in authorization headers; the application does not use cookie-based authentication. Keep the deployed frontend URL in the allowlist and avoid broad preview-origin rules.

## JWT signing and rotation

The backend uses HS256 and validates tokens with that algorithm. `SMARTHIRE_JWT_SECRET_KEY` must contain at least 32 UTF-8 bytes. Production validation checks that it is supplied and meets that existing threshold. Use a high-entropy value from a secure secret manager; never commit it or print it during deployment.

Token lifetime defaults to 30 minutes and remains configurable within the existing 1–1440 minute range. This guide does not change the expiration or authentication policy. The backend has one configured signing secret and no overlapping key ring: rotating the secret invalidates previously issued tokens. Plan rotation as a coordinated change that signs current users out.

## MySQL access and transport

**Application code:** MySQL credentials are `SecretStr` settings, the SQLAlchemy URL is assembled without rendering the password, SQL echo is disabled, and the database engine does not configure TLS options. No application-level MySQL TLS or certificate verification is currently set up.

**Deployment operator:** Provision credentials through protected runtime configuration. Restrict MySQL network access to the backend or a trusted database proxy. Give the runtime account only the privileges needed for application reads and writes on the SmartHire database; use a separately controlled migration identity if schema changes require additional privileges. Require encrypted connections between the backend and MySQL and verify the server certificate using the trusted CA. This must be enforced by the MySQL service, a verified TLS proxy, or a separately implemented application TLS configuration; this repository does not prove it is active.

The application can start without database settings in development, but database operations cannot work until configuration is present. Production validation requires the database settings before the application starts. This checks configuration presence, not database connectivity or privileges.

## Private resume storage and recovery

**Application code:** Resume files are kept in a private backend storage directory and are not exposed through a public download route. Storage keys are generated UUIDs; uploaded filenames are display metadata and are not used as file paths. Path checks constrain storage under the backend root and check resume/quarantine entries for unsafe symlinks. Staging files are removed during normal success and error cleanup. Account and resume deletion use mapped quarantine tombstones; the existing cleanup worker retries pending deletion cleanup approximately once per minute while the application is running. That worker also removes only recognized staging files older than `SMARTHIRE_RESUME_STAGING_TTL_SECONDS` (default 24 hours, minimum one hour) when the matching upload lease is present and can be acquired. The upload holds that OS-level lease while it stages, validates, and promotes the file. Cleanup scans only direct entries in the private resume storage directory, uses non-following metadata checks, and leaves recent, active, symlink, or ambiguous files untouched. Files without a lease, including staging files from older application versions, are deliberately preserved.

**Deployment operator:** Provide durable storage that survives container restarts and redeployments. Configure ownership and permissions so only the backend service account and explicitly authorized recovery/backup processes can access it. Application code does not set or verify host ACLs, directory permissions, or encryption at rest; do not claim encryption at rest without separate evidence.

Multiple backend instances must see the same resume files and quarantine tombstones for the existing recovery model to work consistently. If using shared storage, verify its atomic rename, locking, and durability behavior under concurrent instances. Instance-local container disks can lose resumes or leave database rows pointing to files that another instance cannot see.

A hard process or host failure can interrupt normal staging cleanup. The existing worker retries eligible stale staging cleanup after startup and approximately once per minute while running; this is best-effort cleanup, not a durable cleanup outbox. A crash before a lease is created can leave an unleased stage that automatic cleanup intentionally preserves, and lease-only marker files can remain after an interrupted cleanup. The lease mechanism depends on the storage filesystem providing reliable cross-process file locks; verify that behavior for the deployed volume and across every backend instance. Do not manually remove resume files or database records as a deployment cleanup shortcut.

## Reverse proxy, limits, headers, and logs

**Application code:** Non-upload API bodies are counted as streamed bytes with a default 1 MiB limit and a 512 KiB minimum setting. Resume upload requests use their separate 10 MiB file limit plus multipart overhead. The backend returns `X-Content-Type-Options: nosniff`, uses `Cache-Control: no-store` on API responses, and sets `Referrer-Policy: no-referrer` on documentation pages. API rate limits are process-local; see the [backend rate-limit table](../Backend/README.md#api-rate-limits). IP identification reads the ASGI peer address, not arbitrary forwarded headers.

**Deployment operator:** Enforce a matching or stricter request-body limit at ingress, allowing enough room for the resume multipart overhead. Set connection, header-read, body-read, and idle timeouts suitable for document uploads and analysis work. Configure TLS termination and HSTS at the HTTPS edge. Preserve the backend’s response headers or set equivalent headers at the edge without introducing conflicting values.

If the API is behind a proxy, strip untrusted incoming forwarding headers and configure the ASGI server to trust proxy headers only from known proxy addresses. Trusting forwarded headers from all clients can let callers spoof client identity. Without trusted proxy handling, the rate limiter may see the proxy peer address and share the anonymous IP quota across users. The repository does not include a production proxy or server configuration.

The application’s inspected log messages use fixed text and do not log request bodies, passwords, resume contents, or private file paths. Production process and proxy logging are not configured here. Restrict log access and retention, redact authorization headers and credentials, and avoid recording request bodies or uploaded resume data.

## Backups, retention, and account deletion

**Application code:** Account deletion removes the user’s associated online database records and initiates/retries cleanup of that account’s resume files. This does not remove copies already captured by independent backups.

**Deployment operator:** Back up MySQL and the persistent resume storage. Encrypt backup data, restrict backup and restore access, store copies separately from the application host, and document a retention period that matches legal and business requirements. Test restores on a schedule and verify restored database records and resume files remain consistent. A restore may reintroduce records or files that were later deleted; define how deletion requests are reapplied and how retained backups expire. The repository does not configure backup jobs, encryption, access policies, or retention.

## Deployment checklist

- [ ] Set `SMARTHIRE_ENVIRONMENT=production` and provide every required production setting through protected configuration.
- [ ] Use exact HTTPS frontend origins in `SMARTHIRE_CORS_ORIGINS`; do not use a wildcard.
- [ ] Set `SMARTHIRE_API_DOCS_ENABLED=false` in production.
- [ ] Build the frontend with an explicit, valid HTTPS `VITE_API_BASE_URL`.
- [ ] Confirm frontend and API HTTPS, certificate validity, and HTTP-to-HTTPS redirects.
- [ ] Configure HSTS at the HTTPS edge only after all affected hosts are ready.
- [ ] Require MySQL TLS with certificate verification and restrict database network access.
- [ ] Use a least-privilege runtime database account and protected credentials.
- [ ] Mount durable, private resume storage shared by all backend instances that handle the same records.
- [ ] Configure ingress body limits and request/connection timeouts without weakening application limits.
- [ ] Trust proxy headers only from known proxy addresses; strip caller-supplied forwarding headers.
- [ ] Verify response headers and configure production log redaction, access control, and retention.
- [ ] Back up both MySQL and resume files, restrict and encrypt backups, set retention, and test restoration.
- [ ] Document how account deletions are handled in retained backups.

## Troubleshooting

- **Backend refuses to start:** Check the names in the safe production validation error. Confirm required settings are present, CORS is an explicit HTTPS origin list, and docs are explicitly disabled. Do not paste secret values into logs or tickets.
- **Frontend build rejects the API URL:** Confirm `VITE_API_BASE_URL` is present in the build environment and is an absolute HTTPS URL without embedded credentials, a local host, query, or fragment.
- **Browser reports a CORS error:** Compare the browser’s exact frontend origin (scheme, hostname, and port) with `SMARTHIRE_CORS_ORIGINS`. Do not “fix” this with a wildcard.
- **Uploads fail at the proxy:** Check the ingress limit against the backend’s separate upload cap and multipart overhead, plus configured request timeouts.
- **Resume files disappear after redeploy:** Verify the configured persistent volume is mounted consistently by every backend instance.
- **MySQL connection fails after TLS enforcement:** Verify the database requires TLS and that the client path validates the correct CA. The current application engine has no TLS options of its own.
- **Rate limits appear shared behind a proxy:** Verify trusted proxy configuration is limited to the real proxy addresses. Per-process application limits do not aggregate across workers or replicas.
