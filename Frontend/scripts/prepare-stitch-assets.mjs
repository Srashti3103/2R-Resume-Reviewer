import { createHash } from 'node:crypto';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const frontend = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const stitch = resolve(frontend, '..', 'stitch_smarthire_ai_platform_frontend');
const pages = [
  'landing_page', 'authentication', 'main_dashboard', 'resume_upload', 'job_description_input',
  'analysis_loading', 'analysis_results_dashboard', 'my_resumes', 'analysis_history', 'settings',
];
const assets = new Map();

for (const page of pages) {
  const source = await readFile(resolve(stitch, page, 'code.html'), 'utf8');
  let html = source.replace(/src=(["'])(data:image\/(png|jpeg|webp);base64,([^"']+))\1/gi, (_match, quote, _uri, type, data) => {
    const extension = type.toLowerCase() === 'jpeg' ? 'jpg' : type.toLowerCase();
    const buffer = Buffer.from(data, 'base64');
    const hash = createHash('sha256').update(buffer).digest('hex').slice(0, 16);
    const filename = `stitch-${hash}.${extension}`;
    assets.set(filename, buffer);
    return `src=${quote}/assets/${filename}${quote}`;
  });
  // Stitch's sample avatar is behind a Google sign-in redirect; use the bundled neutral fallback.
  html = html.replace(/src=(["'])https:\/\/lh3\.googleusercontent\.com\/[^"']+\1/gi, 'src=$1/assets/avatar-placeholder.svg$1');
  const output = resolve(frontend, 'src', 'exports', `${page}.html`);
  await mkdir(dirname(output), { recursive: true });
  await writeFile(output, html, 'utf8');
}

const publicAssets = resolve(frontend, 'public', 'assets');
await mkdir(publicAssets, { recursive: true });
for (const [filename, buffer] of assets) await writeFile(resolve(publicAssets, filename), buffer);
await writeFile(resolve(publicAssets, 'avatar-placeholder.svg'), `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><circle cx="32" cy="32" r="32" fill="#DCE1FF"/><text x="32" y="42" text-anchor="middle" font-family="Arial,sans-serif" font-size="24" font-weight="600" fill="#00236F">AS</text></svg>`, 'utf8');
console.log(`Prepared ${pages.length} Stitch screens and ${assets.size} unique local image assets.`);
