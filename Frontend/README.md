# SmartHire frontend

React + Vite frontend using JavaScript, Tailwind CSS 3, and React Router DOM. The original Stitch export stays in `../stitch_smarthire_ai_platform_frontend` and is read as the visual source for each route.

## Run locally

```sh
npm install
npm run dev
```

Vite prints the local URL (normally `http://localhost:5173`). Run `npm run build` for a production build and `npm run lint` for Oxlint.

Run `npm test` for automated interaction checks. `npm run prepare:stitch` refreshes generated screen copies and extracts embedded illustrations; `predev`, `prebuild`, and `prepreview` run it automatically. The script reads the original Stitch folder but does not write to it.

## Routes

`/` landing · `/login` authentication · `/dashboard` overview · `/upload-resume` upload · `/job-description` job details · `/analysis/loading` progress · `/analysis/results` results · `/resumes` resume library · `/history` history · `/settings` settings.

`src/screens` maps routes to generated copies under `src/exports`; the original Stitch export remains untouched. `src/components/StitchScreen.jsx` hosts each page body, maps the exported links to app routes, and currently retains the remaining screen scripts with a Strict Mode replay guard. The job-details validation and feedback use React state. Tailwind scans the generated HTML to retain its utility classes; `tailwind.config.js` carries the design tokens. The generated `public/assets` files preserve the embedded illustrations byte for byte and are shared if their content matches.

Form submission is prevented from sending data. Job details receive local validation only; login, account creation, persistence, upload, email, and analysis services are not connected. Resume file selection only validates PDF/DOCX extension and the 10 MB size limit in the browser.

## Deployment

The included `public/_redirects` assumes deployment to **Netlify**. It serves `index.html` for direct route requests so React Router can render deep links. Deploy the generated `dist` directory after `npm run build`; this configuration does not deploy the application or verify a Netlify account.
