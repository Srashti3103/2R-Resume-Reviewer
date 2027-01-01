# SmartHire frontend

React + Vite frontend using JavaScript, Tailwind CSS 3, and React Router DOM. The original Stitch export stays in `../stitch_smarthire_ai_platform_frontend` and is read as the visual source for each route. See the [root project README](../README.md), [architecture](../docs/architecture.md), and [API reference](../docs/api-reference.md).

Use Node.js 22.13 or later in the Node 22 line (or another version accepted by the locked Vite, Vitest, and jsdom packages). npm 10 or later supports this repository's lockfile version 3. Install the exact committed dependency tree with `npm ci`; do not use `npm audit fix` as a substitute for reviewing dependency changes.

## Run locally

```sh
npm ci
npm run dev
```

Vite prints the local URL (normally `http://localhost:5173`). Run `npm run build` for a production build and `npm run lint` for Oxlint.

Run `npm test` for automated interaction checks. `npm run prepare:stitch` refreshes generated screen copies and extracts embedded illustrations; `predev`, `prebuild`, and `prepreview` run it automatically. The script reads the original Stitch folder but does not write to it.

## Routes

`/` landing · `/login` authentication · `/dashboard` overview · `/upload-resume` upload · `/job-description` job details · `/analysis/loading` progress · `/analysis/results` results · `/resumes` resume library · `/history` history · `/settings` settings.

`src/screens` maps routes to generated copies under `src/exports`; the original Stitch export remains untouched. `src/components/StitchScreen.jsx` hosts each page body, maps the exported links to app routes, and currently retains the remaining screen scripts with a Strict Mode replay guard. The job-details validation and feedback use React state. Tailwind scans the generated HTML to retain its utility classes; `tailwind.config.js` carries the design tokens. The generated `public/assets` files preserve the embedded illustrations byte for byte and are shared if their content matches.

Application routes use the FastAPI backend for authentication, profile and account settings, resume upload and management, saved job descriptions, matching analyses, and history. The frontend validates resume extension and size before upload; the backend performs authoritative file validation and processing.

## Deployment

The included `public/_redirects` assumes deployment to **Netlify**. It serves `index.html` for direct route requests so React Router can render deep links. Deploy the generated `dist` directory after `npm run build`; this configuration does not deploy the application or verify a Netlify account.

For HTTPS, response headers, hosting configuration, and production operations, see the [SmartHire Deployment Security Guide](../docs/deployment-security.md). The redirect file is not TLS or security-header configuration.

## Dependency security

Run `npm audit` against the committed `package-lock.json` when npm registry access is available. Review advisory identifiers, affected dependency paths, severity, and compatible fixed versions before changing `package.json` or the lockfile. If the registry cannot be reached, record the scan as incomplete and retry from connected CI; no audit output is not evidence that dependencies have no vulnerabilities. After an approved update, run `npm ci`, the frontend test suite, lint, and production build.

Production builds require `VITE_API_BASE_URL` to be set to the public SmartHire API base URL. It must be an absolute HTTPS URL and cannot contain embedded credentials, localhost/loopback hosts, a query string, or a fragment. Use a reserved placeholder such as `https://api.example` in examples and replace it with the actual API origin at build time. The Vite configuration rejects missing or invalid production values before bundling. Local development keeps the existing `http://127.0.0.1:8000` fallback.

Vite exposes `VITE_` values in the browser bundle. `VITE_API_BASE_URL` is public routing configuration; never put passwords, JWT secrets, database credentials, or other secrets in frontend environment variables. The hosting provider must separately configure HTTPS, redirects, and response security headers.
