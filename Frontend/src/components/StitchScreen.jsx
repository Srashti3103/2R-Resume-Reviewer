import { createPortal } from 'react-dom';
import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useOptionalAuth } from '../context/AuthContext.jsx';

const destinations = {
  'MainDashboard.html': '/dashboard', 'ResumeUpload.html': '/upload-resume',
  'MyResumes.html': '/resumes', 'AnalysisResultsDashboard.html': '/history',
  'AnalysisHistory.html': '/history', 'Settings.html': '/settings',
  'LandingPage.html': '/', 'Authentication.html': '/login', 'JobDescriptionInput.html': '/job-description',
};
const EMPTY_RESUMES = [];
const EMPTY_RESUME_LIST = {};
const EMPTY_ANALYSES = [];
const EMPTY_ANALYSIS_LIST = {};
const EMPTY_DASHBOARD_DATA = {};
const DASHBOARD_COUNT_LIMIT = 100;

function replaceText(value, replacements) {
  return replacements.reduce((text, [from, to]) => text.replaceAll(from, to), value);
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (character) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  })[character]);
}

function profileIdentity(profile) {
  const displayName = typeof profile?.display_name === 'string'
    ? profile.display_name.trim()
    : '';
  const name = displayName || 'SmartHire user';
  const words = name.split(/\s+/).filter(Boolean);
  const initials = words.length > 1
    ? `${words[0][0]}${words.at(-1)[0]}`
    : (words[0]?.slice(0, 2) || 'SU');
  return { name, initials: initials.toLocaleUpperCase() };
}

function updateDescriptionWordCount(mount) {
  const description = mount.querySelector('#job-description');
  const counter = mount.querySelector('#job-description-word-count');
  if (!description || !counter) return;
  const words = description.value.trim().split(/\s+/u).filter(Boolean).length;
  counter.textContent = `${words} ${words === 1 ? 'word' : 'words'}`;
}

function formatResumeDate(value) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? 'Date unavailable' : date.toLocaleDateString();
}

function formatResumeSize(value) {
  if (!Number.isFinite(value)) return 'Size unavailable';
  if (value < 1024 * 1024) return `${Math.max(1, Math.round(value / 1024))} KB`;
  return `${(value / (1024 * 1024)).toFixed(1)} MB`;
}

function resumeCard(resume) {
  const id = escapeHtml(resume.id);
  const filename = escapeHtml(resume.original_filename || resume.filename || 'Resume');
  const filenameExtension = (resume.original_filename || resume.filename || '').split('.').pop();
  const fileType = escapeHtml(
    ['pdf', 'docx'].includes(filenameExtension?.toLowerCase())
      ? filenameExtension.toUpperCase()
      : (resume.media_type?.split('/').pop()?.toUpperCase() || 'File'),
  );
  const uploaded = escapeHtml(formatResumeDate(resume.created_at));
  const size = escapeHtml(formatResumeSize(resume.file_size_bytes));
  return `<article data-component-id="card-action" data-component-type="card" data-component-variant="action" class="resume-card bg-light-surface-container-lowest rounded-md border border-light-outline-variant p-6 shadow-sm flex flex-col justify-between gap-4 h-full">
    <div class="flex flex-col gap-3">
      <div class="flex items-start justify-between gap-3">
        <span class="w-10 h-10 shrink-0 rounded bg-light-primary-soft text-light-on-primary-soft flex items-center justify-center"><span class="material-symbols-outlined text-[20px]" aria-hidden="true">description</span></span>
        <span class="px-2.5 py-1 rounded-full bg-light-surface-container text-light-on-surface-variant font-mono text-mono-sm">${fileType}</span>
      </div>
      <div><h3 class="font-headline text-title-md text-light-on-surface break-words">${filename}</h3>
        <p class="font-body text-body-sm text-light-on-surface-variant mt-1">Uploaded ${uploaded} · ${size}</p>
      </div>
      <p class="pt-2 font-body text-body-sm text-light-on-surface-variant">Resume ID ${id}</p>
    </div>
    <footer class="pt-4 border-t border-light-surface-container flex items-center justify-between gap-3">
      <button type="button" data-resume-view="${id}" class="font-label text-label-lg text-light-primary hover:underline">View Details</button>
      <button type="button" data-resume-delete="${id}" class="inline-flex items-center gap-1 font-label text-label-md text-light-on-surface-variant hover:text-light-error"><span class="material-symbols-outlined text-[16px]" aria-hidden="true">delete</span><span>Delete</span></button>
    </footer>
  </article>`;
}

function analysisRow(analysis) {
  const score = Number(analysis.match_score);
  const scoreText = Number.isFinite(score) ? `${score.toFixed(2).replace(/\.00$/, '')}%` : 'Unavailable';
  const title = escapeHtml(analysis.job_title || 'Job title unavailable');
  const filename = escapeHtml(analysis.resume_filename || 'Resume unavailable');
  const date = escapeHtml(formatResumeDate(analysis.created_at));
  const id = encodeURIComponent(String(analysis.id));
  const badge = score >= 80 ? 'bg-success-container text-on-success-container'
    : score >= 70 ? 'bg-warning-container text-on-warning-container'
      : 'bg-light-surface-container text-light-on-surface-variant';
  return `<tr class="history-row hover:bg-light-surface-container-low transition-colors" data-title="${title.toLowerCase()}" data-resume="${filename.toLowerCase()}" data-score="${Number.isFinite(score) ? score : 0}">
    <td class="px-5 py-4 font-title text-title-sm text-light-on-surface">${title}</td>
    <td class="px-5 py-4 font-body text-body-md text-light-on-surface-variant break-all">${filename}</td>
    <td class="px-5 py-4"><span class="px-2.5 py-1 rounded-full ${badge} font-mono text-mono-sm tabular-nums">${scoreText}</span></td>
    <td class="px-5 py-4 font-body text-body-md text-light-on-surface-variant tabular-nums">${date}</td>
    <td class="px-5 py-4 text-right"><a href="/analysis/results/${id}" class="font-label text-label-lg text-light-primary hover:underline">View Report</a></td>
  </tr>`;
}

function dashboardDate(value) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? 'Date unavailable' : date.toLocaleDateString();
}

function dashboardAnalysisRow(analysis) {
  const title = escapeHtml(analysis.job_title || 'Job title unavailable');
  const filename = escapeHtml(analysis.resume_filename || 'Resume unavailable');
  const score = Number(analysis.match_score);
  const scoreText = Number.isFinite(score) ? `${score.toFixed(2).replace(/\.00$/, '')}%` : 'Unavailable';
  const date = escapeHtml(dashboardDate(analysis.created_at));
  const id = encodeURIComponent(String(analysis.id));
  const scoreClass = score >= 80 ? 'bg-success-container text-on-success-container'
    : score >= 70 ? 'bg-warning-container text-on-warning-container'
      : 'bg-light-surface-container text-light-on-surface-variant';
  return `<tr class="hover:bg-light-surface-container-low transition-colors duration-state-change">
    <td class="px-5 py-4"><p class="font-title text-title-sm text-light-on-surface">${title}</p><p class="font-body text-body-sm text-light-on-surface-variant">${filename}</p></td>
    <td class="px-5 py-4"><span class="inline-flex items-center px-2.5 py-1 rounded-full ${scoreClass} font-mono text-mono-sm tabular-nums">${scoreText}</span></td>
    <td class="px-5 py-4 text-light-on-surface-variant font-body tabular-nums">${date}</td>
    <td class="px-5 py-4 text-right"><a href="/analysis/results/${id}" class="font-label text-label-lg text-light-primary hover:underline">View Report</a></td>
  </tr>`;
}

function dashboardActivityItem(activity) {
  const icon = activity.kind === 'analysis' ? 'check_circle' : activity.kind === 'resume' ? 'upload_file' : 'work';
  const iconClass = activity.kind === 'analysis' ? 'bg-success-container text-on-success-container'
    : activity.kind === 'resume' ? 'bg-light-primary-soft text-light-on-primary-soft'
      : 'bg-info-container text-on-info-container';
  return `<div class="flex items-start gap-3 ${activity.first ? '' : 'pt-4 border-t border-light-surface-container'}">
    <span class="w-8 h-8 shrink-0 rounded-full ${iconClass} flex items-center justify-center"><span class="material-symbols-outlined text-[16px]" aria-hidden="true">${icon}</span></span>
    <div class="min-w-0"><p class="font-title text-title-sm text-light-on-surface">${escapeHtml(activity.title)}</p><p class="font-body text-body-sm text-light-on-surface-variant mt-0.5">${escapeHtml(activity.detail)}</p><p class="font-mono text-mono-sm text-light-on-surface-variant mt-1">${escapeHtml(dashboardDate(activity.created_at))}</p></div>
  </div>`;
}

function recentDashboardActivity(data, loading, error) {
  if (loading) return '<p class="font-body text-body-sm text-light-on-surface-variant" role="status">Loading recent activity…</p>';
  if (error) return '<p class="font-body text-body-sm text-light-on-surface-variant">Recent activity is unavailable.</p>';
  const activities = [
    ...(data?.analyses || []).map((item) => ({
      kind: 'analysis', title: 'Analysis completed',
      detail: `${item.job_title || 'Job title unavailable'} · ${Number.isFinite(Number(item.match_score)) ? `${Number(item.match_score).toFixed(2).replace(/\.00$/, '')}% match` : 'Score unavailable'}`,
      created_at: item.created_at,
    })),
    ...(data?.resumes || []).map((item) => ({
      kind: 'resume', title: 'Resume uploaded', detail: item.original_filename || 'Resume filename unavailable', created_at: item.created_at,
    })),
    ...(data?.jobDescriptions || []).map((item) => ({
      kind: 'job', title: 'Job description saved', detail: item.title || 'Job title unavailable', created_at: item.created_at,
    })),
  ].filter((item) => !Number.isNaN(new Date(item.created_at).getTime()))
    .sort((left, right) => new Date(right.created_at) - new Date(left.created_at))
    .slice(0, 5);
  if (!activities.length) return '<p class="font-body text-body-sm text-light-on-surface-variant">No recent activity yet.</p>';
  return activities.map((activity, index) => dashboardActivityItem({ ...activity, first: index === 0 })).join('');
}

function prepare(source, screen, profile, resumes = [], resumeList = {}, analyses = [], analysisList = {}, dashboardData = {}) {
  const body = source.match(/<body\b([^>]*)>([\s\S]*?)<\/body>/i);
  const bodyClass = body?.[1].match(/class=["']([^"']*)["']/i)?.[1] || '';
  let html = body?.[2] || '';
  let scripts = [...html.matchAll(/<script\b[^>]*>([\s\S]*?)<\/script>/gi)]
    .map((match) => match[1]).filter((script) => script.trim() && !script.includes('tailwind.config'));
  const identity = profileIdentity(profile);
  const safeIdentityName = escapeHtml(identity.name);
  const safeInitials = escapeHtml(identity.initials);
  html = html.replace(
    /<img\b(?=[^>]*src=["'][^"']*avatar-placeholder\.svg["'])[^>]*>/gi,
    (avatar) => {
      const classes = avatar.match(/class=["']([^"']*)["']/i)?.[1] || '';
      if (!/\bw-9\s+h-9\b/.test(classes)) return avatar;
      const avatarClasses = classes.replace(/\bobject-cover\b/g, '').trim();
      return `<div role="img" aria-label="${safeIdentityName}" class="${avatarClasses} flex items-center justify-center bg-light-primary-soft font-label text-label-md text-light-on-primary-soft">${safeInitials}</div>`;
    },
  );
  html = html.replace(
    /(<p\b[^>]*class=["'][^"']*truncate[^"']*["'][^>]*>)Aarav Sharma(<\/p>)/gi,
    `$1${safeIdentityName}$2`,
  );
  if (screen === 'auth') {
    // The auth forms are handled by React below; keep the Stitch tab and password
    // visibility listeners, but remove the legacy mock login submit listener.
    scripts = scripts.map((script) => script.replace(/\s*const loginForm = document\.getElementById\('login-form'\);[\s\S]*?(?=\n\s*const forgotForm =)/, '\n'));
    html = html
      .replace(/(<input\b[^>]*id=["']login-email["'][^>]*)\s+value=["'][^"']*["']/i, '$1')
      .replace(/(<input\b[^>]*id=["']login-password["'][^>]*)\s+value=["'][^"']*["']/i, '$1')
      .replace(/(<input\b[^>]*id=["']signup-name["'][^>]*)>/i, '$1 maxlength="160">')
      .replace(/(<input\b[^>]*id=["'](?:login-password|signup-password)["'][^>]*)>/gi, '$1 maxlength="128">');
  }
  if (screen === 'upload') {
    scripts = [];
    html = html.replace(/<div\b[^>]*aria-label=["']Preview upload states["'][^>]*>[\s\S]*?<\/div>/i, '');
    for (const state of ['uploaded', 'uploading', 'invalid', 'error']) {
      html = html.replace(new RegExp(`(<div\\b[^>]*id=["']state-${state}["'][^>]*)(>)`, 'i'), '$1 hidden$2');
    }
    html = html.replace(
      /<a href="\.\.\/job-description\/JobDescriptionInput\.html"([^>]*)>([\s\S]*?)<\/a>/i,
      '<button id="submit-resume-upload" type="button"$1>$2</button><div id="resume-upload-feedback-slot" class="pt-3" aria-live="polite"></div>',
    );
  }
  if (screen === 'loading') {
    scripts = [];
    html = html.replace(/<button\b[^>]*id=["']btn-(?:progress|error)-view["'][^>]*>[\s\S]*?<\/button>/gi, '');
    html = html.replace(/<main\b([^>]*)>[\s\S]*?<\/main>/i, '<main$1><div id="analysis-loading-slot" class="w-full"></div></main>');
  }
  if (screen === 'results') {
    scripts = [];
    html = html.replace(/<main\b([^>]*)>[\s\S]*?<\/main>/i, '<main$1><div id="analysis-results-slot" class="w-full"></div></main>');
    html = html.replace(/<button\b[^>]*id=["']save-analysis-btn["'][^>]*>[\s\S]*?<\/button>/i, '');
    html = html.replace(/<button\b[^>]*id=["']download-report-btn["'][^>]*>[\s\S]*?<\/button>/i, '');
  }
  if (screen === 'resumes') {
    scripts = [];
    html = html.replace(/<div\b[^>]*aria-label=["']Preview list or empty state["'][^>]*>[\s\S]*?<\/div>/i, '');
    const cards = resumes.map(resumeCard).join('');
    html = html.replace(
      /(<section\b[^>]*id=["']resumes-grid["'][^>]*>)[\s\S]*?(<\/section>)/i,
      (_match, opening, closing) => `${opening}${cards}${closing}`,
    );
    const empty = !resumeList.loading && !resumeList.error && resumes.length === 0;
    html = html.replace(
      /<section\b([^>]*id=["']resumes-empty["'][^>]*)>/i,
      (_match, attributes) => `<section${empty ? attributes.replace(/\s+hidden(?:=["'][^"']*["'])?/i, '') : (attributes.includes('hidden') ? attributes : `${attributes} hidden`)}>`,
    );
    const gridStart = html.indexOf('id="resumes-grid"');
    const gridClose = html.indexOf('</section>', gridStart);
    if (gridStart >= 0 && gridClose >= 0) {
      const afterGrid = gridClose + '</section>'.length;
      const hasPrevious = (resumeList.offset || 0) > 0;
      const hasNext = Boolean(resumeList.hasNext);
      const pagination = (hasPrevious || hasNext)
        ? `<nav class="flex items-center justify-center gap-4" aria-label="Resume pages"><button type="button" data-resume-page="previous" ${hasPrevious ? '' : 'disabled'} class="px-3 py-2 rounded border border-light-outline-variant font-label text-label-md disabled:opacity-50">Previous</button><span class="font-body text-body-sm text-light-on-surface-variant">Page ${Math.floor((resumeList.offset || 0) / (resumeList.limit || 20)) + 1}</span><button type="button" data-resume-page="next" ${hasNext ? '' : 'disabled'} class="px-3 py-2 rounded border border-light-outline-variant font-label text-label-md disabled:opacity-50">Next</button></nav>`
        : '';
      html = `${html.slice(0, afterGrid)}<div id="resume-list-feedback-slot" class="py-2" aria-live="polite"></div>${pagination}${html.slice(afterGrid)}`;
    }
  }
  if (screen === 'history') {
    html = html.replace(/(<th\b[^>]*>\s*<span[^>]*>)[\s\S]*?(<\/span>\s*<\/th>)/i, '$1Job Title$2');
    html = html.replace(/Company<\/span>/i, 'Resume Filename</span>');
    html = html.replace(/(<tbody\b[^>]*id=["']history-tbody["'][^>]*>)[\s\S]*?(<\/tbody>)/i, `$1${analyses.map(analysisRow).join('')}$2`);
    const isLoading = Boolean(analysisList.loading);
    const hasError = Boolean(analysisList.error);
    const isEmpty = !isLoading && !hasError && analyses.length === 0 && !(analysisList.offset > 0);
    const toggleSectionHidden = (id, hidden) => {
      html = html.replace(new RegExp(`<section\\b(?=[^>]*id=["']${id}["'])[^>]*>`, 'i'), (opening) => {
        const withoutHidden = opening.replace(/\s+hidden(?:=["'][^"']*["'])?/i, '');
        return hidden ? withoutHidden.replace(/>$/, ' hidden>') : withoutHidden;
      });
    };
    toggleSectionHidden('history-table-section', isLoading || hasError || isEmpty);
    toggleSectionHidden('history-empty-section', !isEmpty);
    const tableEnd = html.indexOf('</section>', html.indexOf('id="history-table-section"')) + '</section>'.length;
    if (tableEnd >= '</section>'.length) {
      const currentPage = Math.floor((analysisList.offset || 0) / (analysisList.limit || 20)) + 1;
      const hasPrevious = (analysisList.offset || 0) > 0;
      const pagination = !isLoading && !hasError && (hasPrevious || analysisList.hasNext)
        ? `<nav class="mt-4 flex items-center justify-center gap-4" aria-label="Analysis history pages"><button type="button" data-history-page="previous" ${hasPrevious ? '' : 'disabled'} class="px-3 py-2 rounded border border-light-outline-variant font-label text-label-md disabled:opacity-50">Previous</button><span class="font-body text-body-sm text-light-on-surface-variant">Page ${currentPage}</span><button type="button" data-history-page="next" ${analysisList.hasNext ? '' : 'disabled'} class="px-3 py-2 rounded border border-light-outline-variant font-label text-label-md disabled:opacity-50">Next</button></nav>`
        : '';
      const error = hasError
        ? `<div class="py-3 flex flex-wrap items-center gap-3" role="alert"><p class="font-body text-body-sm text-light-error">${escapeHtml(analysisList.error)}</p>${analysisList.expired ? '<a href="/login" class="font-label text-label-md text-light-primary underline">Sign in again</a>' : '<button type="button" data-analysis-list-retry class="font-label text-label-md text-light-primary underline">Try again</button>'}</div>`
        : '';
      const feedback = isLoading ? '<p class="py-3 font-body text-body-sm text-light-on-surface-variant" role="status">Loading your analysis history…</p>' : error;
      html = `${html.slice(0, tableEnd)}<div id="history-list-feedback-slot">${feedback}</div>${pagination}${html.slice(tableEnd)}`;
    }
    scripts = scripts.map((code) => code
      .replace("const company = row.getAttribute('data-company') || '';", "const resume = row.getAttribute('data-resume') || '';" )
      .replace('title.includes(q) || company.includes(q)', 'title.includes(q) || resume.includes(q)'));
  }
  if (screen === 'dashboard') {
    const email = typeof profile?.email === 'string' && profile.email.trim()
      ? profile.email.trim()
      : 'Email unavailable';
    const profileName = typeof profile?.display_name === 'string' ? profile.display_name.trim() : '';
    const emailName = email.includes('@') ? email.split('@')[0].trim() : '';
    const accountName = profileName || emailName || 'SmartHire user';
    const firstName = accountName.split(/\s+/)[0] || 'there';
    const safeName = escapeHtml(accountName);
    const safeFirstName = escapeHtml(firstName);
    const safeEmail = escapeHtml(email);

    html = replaceText(html, [
      ['Aarav Sharma', safeName],
      ['Welcome back, Aarav', `Welcome back, ${safeFirstName}`],
      ['Aarav_Sharma_SWE_2026.pdf', 'Sample_Resume.pdf'],
      ['Aarav_Cloud_Resume_v2.docx', 'Sample_Cloud_Resume_v2.docx'],
      ['Active Resume:', 'Latest Resume:'],
    ]);
    html = html.replace(
      /(<p class="font-body text-body-sm text-light-on-surface-variant truncate">)B\.Tech CS[^<]*(<\/p>)/,
      `$1${safeEmail}$2`,
    );
    html = html.replace(
      'Track your resume readiness, target job alignment, and AI improvement progress.',
      'Your resumes, saved roles, and analysis results in one place.',
    );
    const dashboardLoading = Boolean(dashboardData.loading);
    const dashboardError = Boolean(dashboardData.error);
    const loadedAnalyses = Array.isArray(dashboardData.analyses) ? dashboardData.analyses : [];
    const loadedResumes = Array.isArray(dashboardData.resumes) ? dashboardData.resumes : [];
    const loadedJobs = Array.isArray(dashboardData.jobDescriptions) ? dashboardData.jobDescriptions : [];
    const metricValue = (records) => records.length === DASHBOARD_COUNT_LIMIT ? `${DASHBOARD_COUNT_LIMIT}+` : String(records.length);
    const recentScores = loadedAnalyses.slice(0, 20).map((item) => Number(item.match_score)).filter(Number.isFinite);
    const average = recentScores.length
      ? `${(recentScores.reduce((sum, score) => sum + score, 0) / recentScores.length).toFixed(1)}%`
      : '—';
    const metricValues = dashboardLoading || dashboardError
      ? ['—', '—', '—']
      : [metricValue(loadedResumes), average, metricValue(loadedJobs)];
    const metricCaptions = dashboardLoading
      ? ['Loading saved resumes…', 'Loading recent analyses…', 'Loading saved job descriptions…']
      : dashboardError
        ? ['Data unavailable', 'Data unavailable', 'Data unavailable']
        : [
          loadedResumes.length === DASHBOARD_COUNT_LIMIT ? 'First 100 records; more may exist' : 'Saved resume files',
          recentScores.length ? `Based on the latest ${recentScores.length} analyses` : 'No analyses yet',
          loadedJobs.length === DASHBOARD_COUNT_LIMIT ? 'First 100 records; more may exist' : 'Saved job descriptions',
        ];
    html = html.replace(/Total Resumes Analyzed/g, 'Saved Resumes')
      .replace('Average Match Score', 'Average Match Score (latest 20)')
      .replace('Jobs Analyzed', 'Saved Job Descriptions');
    html = html.replace(/(<section\b[^>]*aria-label=["']Key metrics["'][^>]*>)([\s\S]*?)(<\/section>)/i, (_match, opening, body, closing) => {
      let index = 0;
      const metrics = body.replace(/<article\b[\s\S]*?<\/article>/gi, (article) => {
        const value = metricValues[index] ?? '—';
        const caption = metricCaptions[index] ?? '';
        index += 1;
        return article
          .replace(/(<p\b[^>]*data-design-text-token=["']headline-lg["'][^>]*>)[\s\S]*?(<\/p>)/i, `$1${value}$2`)
          .replace(/(<p\b[^>]*data-design-text-token=["']body-sm["'][^>]*>)[\s\S]*?(<\/p>)/i, `$1${caption}$2`);
      });
      return `${opening}${metrics}${closing}`;
    });
    const latestResume = dashboardLoading ? 'Loading…' : dashboardError ? 'Unavailable' : loadedResumes[0]?.original_filename || 'No resume uploaded';
    html = html.replace(/(<span class="font-mono text-mono-sm text-light-primary">)[\s\S]*?(<\/span>)/i, (_match, opening, closing) => `${opening}${escapeHtml(latestResume)}${closing}`);
    const analysisRows = dashboardLoading
      ? '<tr><td colspan="4" class="px-5 py-5 font-body text-body-sm text-light-on-surface-variant" role="status">Loading recent analyses…</td></tr>'
      : dashboardError
        ? '<tr><td colspan="4" class="px-5 py-5 font-body text-body-sm text-light-on-surface-variant">Recent analyses are unavailable.</td></tr>'
        : loadedAnalyses.length
          ? loadedAnalyses.slice(0, 5).map(dashboardAnalysisRow).join('')
          : '<tr><td colspan="4" class="px-5 py-5 font-body text-body-sm text-light-on-surface-variant">No analyses yet. Start an analysis to see a report here.</td></tr>';
    html = html.replace(/(<tbody\b[^>]*class=["']divide-y divide-light-surface-container["'][^>]*>)[\s\S]*?(<\/tbody>)/i, (_match, opening, closing) => `${opening}${analysisRows}${closing}`);
    html = html.replace(/<section\b(?=[^>]*class=["'][^"']*lg:col-span-4)[^>]*>[\s\S]*?<\/section>/i, `<section class="lg:col-span-4 flex flex-col gap-4"><h3 class="font-headline text-title-lg text-light-on-surface">Recent Activity</h3><div class="bg-light-surface-container-lowest rounded-md border border-light-outline-variant p-5 shadow-sm flex flex-col gap-5">${recentDashboardActivity(dashboardData, dashboardLoading, dashboardError)}</div></section>`);
    const dashboardFeedback = dashboardLoading
      ? '<p class="mb-1 font-body text-body-sm text-light-on-surface-variant" role="status">Loading your dashboard…</p>'
      : dashboardError
        ? `<div class="mb-1 flex flex-wrap items-center gap-3" role="alert"><p class="font-body text-body-sm text-light-error">${escapeHtml(dashboardData.error)}</p>${dashboardData.expired ? '<a href="/login" class="font-label text-label-md text-light-primary underline">Sign in again</a>' : '<button type="button" data-dashboard-retry class="font-label text-label-md text-light-primary underline">Try again</button>'}</div>`
        : '';
    html = html.replace(/(<main\b[^>]*>)/i, `$1${dashboardFeedback}`);
  }
  html = html.replace(/<script\b[^>]*>[\s\S]*?<\/script>/gi, '');
  if (screen === 'results') {
    html = html.replace('href="../resume-upload/ResumeUpload.html" data-component-id="button-secondary"', 'href="/job-description" data-component-id="button-secondary"');
  }
  html = html.replace(/href=["']([^"']+)["']/gi, (whole, href) => {
    const file = href.split('/').pop().split('#')[0];
    return destinations[file] ? `href="${destinations[file]}"` : whole;
  });
  const removeJobMatchesLink = (contents) => contents.replace(
    /<a\b[^>]*>[\s\S]*?<\/a>/gi,
    (anchor) => {
      const label = anchor
        .replace(/<span\b[^>]*material-symbols-outlined[^>]*>[\s\S]*?<\/span>/gi, '')
        .replace(/<[^>]*>/g, ' ')
        .replace(/\s+/g, ' ')
        .trim();
      return label === 'Job Matches' ? '' : anchor;
    },
  );
  html = html.replace(
    /(<nav\b(?=[^>]*aria-label=["']Dashboard navigation["'])[^>]*>)([\s\S]*?)(<\/nav>)/i,
    (_match, opening, contents, closing) => `${opening}${removeJobMatchesLink(contents)}${closing}`,
  );
  html = html.replace(
    /(<div\b(?=[^>]*id=["']mobile-drawer["'])[^>]*>)([\s\S]*?)(<\/div>)/i,
    (_match, opening, contents, closing) => `${opening}${removeJobMatchesLink(contents)}${closing}`,
  );
  if (screen === 'history') {
    html = html.replace(/(<input\b[^>]*id=["']history-search["'][^>]*>)/i, '<label class="sr-only" for="history-search">Search analysis history</label>$1');
  }
  if (screen === 'job') {
    html = html.replace(/(<form\b[^>]*id=["']jd-form["'][^>]*>[\s\S]*?)(<\/form>)/i, '$1<div id="job-form-feedback-slot"></div>$2');
    html = html.replace(/(<input\b[^>]*id=["']job-title["'][^>]*)\s+value=["'][^"']*["']/i, '$1 maxlength="200"');
    html = html.replace(/(<input\b[^>]*id=["']company-name["'][^>]*)\s+value=["'][^"']*["']/i, '$1 maxlength="200"');
    html = html.replace(/(<span\b[^>]*class=["'][^"']*font-mono[^"']*["'][^>]*>)142 words(<\/span>)/i, '$1<span id="job-description-word-count">0 words</span>$2');
    html = html.replace(
      /<!-- Required Skills Section -->[\s\S]*?(?=<!-- Form Actions -->)/i,
      '<!-- Recognized skill guidance --><div class="rounded-md border border-light-outline-variant bg-light-surface-container-low p-4"><p class="font-body text-body-sm text-light-on-surface-variant">Recognized skills are automatically extracted from the saved job description using SmartHire’s backend skill catalog.</p></div>\n\n        ',
    );
    html = html.replace(
      'Paste the job posting details below so SmartHire can benchmark your resume against exact requirements.',
      'Save a job description, select a saved resume and job, then start a skill-match analysis.',
    );
    html = html.replace(/(<textarea\b[^>]*id=["']job-description["'][^>]*>)[\s\S]*?(<\/textarea>)/i, '$1$2');
    html = html.replace(/(<form\b[^>]*id=["']jd-form["'][^>]*>[\s\S]*?<\/form>)/i, '$1<div id="job-management-slot" class="mt-8"></div>');
  }
  if (screen === 'auth') {
    for (const id of ['login-form', 'signup-form']) {
      html = html.replace(new RegExp(`(<form\\b[^>]*id=["']${id}["'][^>]*>[\\s\\S]*?<\\/form>)`, 'i'), `$1<div id="${id}-react-feedback-slot"></div>`);
    }
  }
  if (screen === 'upload') {
    html = html.replace(/(<label\b[^>]*for=["']resume-file-input["'][^>]*>[\s\S]*?<\/label>)/i, '$1<div id="resume-file-feedback-slot"></div>');
  }

  const userFacingReplacements = [
    ['Analysis saved to your history.', 'This preview does not save analyses.'],
    ['Preparing PDF report preview...', 'Report downloads are not available in this frontend preview.'],
    ['Reset link sent! Check your inbox for instructions.', 'Password reset is not connected. No email was sent.'],
    ['Enter your account email and we will send a reset link.', 'Password reset is a visual preview. No email can be sent yet.'],
    ['Changes saved', 'Changes are local to this screen; nothing was saved.'],
    ['Your uploaded resume is still saved.', 'No resume was uploaded or saved.'],
    ['due to a temporary server error.', 'because analysis is not connected in this frontend preview.'],
    ['Stripe analysis completed', 'Sample Stripe analysis preview'],
    ['Uploaded new resume version', 'Sample resume version'],
    ['Saved Linear match report', 'Linear report preview (not saved)'],
    ['Save and revisit every analysis report', 'Preview a report library layout'],
    ['Saved Resume Library', 'Resume Library Preview'],
    ['Saved (3)', 'Examples (3)'],
    ['Permanently remove your profile, uploaded resumes, and all analysis history.', 'Account deletion is not connected; no account data will be removed.'],
    ['This will permanently delete all 3 saved resumes and 14 analysis reports. This action cannot be undone.', 'Account deletion is not connected in this frontend preview. No account or data will be deleted.'],
    ['Confirm Delete', 'Close preview'],
  ];
  const replacements = screen === 'dashboard'
    ? userFacingReplacements.filter(([sample]) => ![
      'Stripe analysis completed', 'Uploaded new resume version', 'Saved Linear match report',
    ].includes(sample))
    : userFacingReplacements;
  html = replaceText(html, replacements);
  scripts = scripts.map((code) => replaceText(code, replacements));

  if (screen === 'job') {
    html = html.replace(/(<h1\b[^>]*>[\s\S]*?<\/h1>)/i, '$1<p class="font-body text-body-sm text-light-on-surface-variant mt-1">Save the job description, then select a saved resume and job to start a skill-match analysis.</p>');
    html = html.replace(/(<button\b[^>]*type=["']submit["'][^>]*>[\s\S]*?<span[^>]*>)(Analyze Resume)(<\/span>)/i, '$1Save Job Description$3');
  }
  if (screen === 'settings') {
    scripts = scripts.map((code) => code.replace(
      /if \(confirmModal && modal\) confirmModal\.addEventListener\('click', \(\) => modal\.setAttribute\('hidden', ''\)\);/,
      '',
    ));
    html = html.replace(/(<h1\b[^>]*>[\s\S]*?<\/h1>)/i, '$1<p class="font-body text-body-sm text-light-on-surface-variant mt-1">Update the display name on your SmartHire account.</p>');
    html = html.replace(
      'Update your academic details and career target for tailored AI feedback.',
      'Your email is read-only. Only your display name can be updated here.',
    );
    html = html.replace(
      /<button type="button" class="save-settings-btn ([^"]*)">([\s\S]*?)Save Profile([\s\S]*?)<\/button>/i,
      '<button type="button" id="settings-profile-save" class="$1">$2Save Profile$3</button>',
    );
    html = html.replace(
      /(<button type="button" id="settings-profile-save"[\s\S]*?<\/button>)/i,
      '$1<div id="settings-profile-feedback" aria-live="polite"></div>',
    );
    html = html.replace(
      /<button type="button" class="save-settings-btn ([^"]*)">([\s\S]*?)Update Password([\s\S]*?)<\/button>/i,
      '<button type="button" id="settings-password-update" class="$1">$2Update Password$3</button>',
    );
    html = html.replace(
      /(<button type="button" id="settings-password-update"[\s\S]*?<\/button>)/i,
      '$1<div id="settings-password-feedback" aria-live="polite"></div>',
    );
    html = html.replace(
      'Account deletion is not connected; no account data will be removed.',
      'Permanently delete your account, uploaded resumes, and analysis history.',
    );
    html = html.replace(
      'Account deletion is not connected in this frontend preview. No account or data will be deleted.',
      'This permanently deletes your account and its associated data. Enter your current password, then confirm to continue. This action cannot be undone.',
    );
    html = html.replace('Close preview', 'Permanently Delete Account');
    html = html.replace(
      '<div class="flex items-center justify-end gap-3 pt-2">',
      '<div class="flex flex-col gap-1.5"><label for="delete-account-password" class="font-label text-label-lg text-light-on-surface">Current Password</label><input id="delete-account-password" type="password" autocomplete="current-password" class="rounded border border-light-outline-variant bg-light-surface-container-lowest px-3.5 py-2.5 font-body text-body-md text-light-on-surface focus:border-light-primary focus:ring-1 focus:ring-light-primary"></div><div id="account-delete-feedback" aria-live="polite"></div><div class="flex items-center justify-end gap-3 pt-2">',
    );
    html = html.replace(
      /<!-- 3\. Account & Privacy Preferences -->\s*<section\b[\s\S]*?<\/section>/i,
      '<!-- 3. Resume Storage & Privacy --><section class="bg-light-surface-container-lowest rounded-md border border-light-outline-variant p-6 shadow-sm flex flex-col gap-4"><div><h2 class="font-headline text-title-lg text-light-on-surface">Resume Storage &amp; Privacy</h2><p class="font-body text-body-md text-light-on-surface-variant mt-0.5">How resume content is stored and associated with your account.</p></div><div class="divide-y divide-light-surface-container"><div class="py-3 flex flex-col gap-2"><p class="font-title text-title-sm text-light-on-surface">Resume files and extracted text</p><p class="font-body text-body-sm text-light-on-surface-variant">Uploaded PDF and DOCX files are stored in private backend storage. Extracted resume text is also stored in the database.</p><p class="font-body text-body-sm text-light-on-surface-variant">Resume and analysis records are associated with your authenticated account. Deleting your account removes its associated application records and initiates cleanup of stored resume files.</p></div></div></section>',
    );
    html = html.replace('Degree &amp; Graduation Year</label>', 'Degree &amp; Graduation Year (not saved)</label>');
    html = html.replace('Target Role</label>', 'Target Role (not saved)</label>');
  }

  return { bodyClass, html, scripts };
}

export default function StitchScreen({
  source,
  screen,
  onAuthSubmit,
  profile,
  onResumeFileSelected,
  onResumeUpload,
  isResumeUploading = false,
  hasResumeFile = false,
  uploadFeedback,
  resumes = EMPTY_RESUMES,
  resumeList = EMPTY_RESUME_LIST,
  analyses = EMPTY_ANALYSES,
  analysisList = EMPTY_ANALYSIS_LIST,
  dashboardData = EMPTY_DASHBOARD_DATA,
  onResumeView,
  onResumeDelete,
  onResumePageChange,
  onResumeListRetry,
  onAnalysisPageChange,
  onAnalysisListRetry,
  onDashboardRetry,
  onProfileUpdate,
  onPasswordUpdate,
  onAccountDelete,
  authNotice,
  jobSubmitting = false,
  onJobSubmit,
  children,
}) {
  const navigate = useNavigate();
  const auth = useOptionalAuth();
  const currentProfile = profile ?? auth?.user;
  const mountRef = useRef(null);
  const parsed = useMemo(
    () => prepare(source, screen, currentProfile, resumes, resumeList, analyses, analysisList, dashboardData),
    [analysisList, analyses, currentProfile, dashboardData, resumeList, resumes, source, screen],
  );
  const [jobFeedback, setJobFeedback] = useState(null);
  const [authFeedback, setAuthFeedback] = useState(null);
  const [fileFeedback, setFileFeedback] = useState('');
  const [fileFeedbackKind, setFileFeedbackKind] = useState('info');
  const [feedbackTargets, setFeedbackTargets] = useState({ job: null, file: null, auth: {}, upload: null, resumes: null, profile: null, password: null, accountDelete: null });
  const [analysisContentTarget, setAnalysisContentTarget] = useState(null);
  const [profileFeedback, setProfileFeedback] = useState(null);
  const [passwordFeedback, setPasswordFeedback] = useState(null);
  const [accountDeleteFeedback, setAccountDeleteFeedback] = useState(null);

  useEffect(() => {
    const mount = mountRef.current;
    if (!mount) return undefined;
    const analysisSlot = screen === 'loading' ? '#analysis-loading-slot' : screen === 'results' ? '#analysis-results-slot' : '';
    setAnalysisContentTarget(analysisSlot ? mount.querySelector(analysisSlot) : null);
    const jobSlot = mount.querySelector('#job-form-feedback-slot');
    const fileSlot = mount.querySelector('#resume-file-feedback-slot');
    const uploadSlot = mount.querySelector('#resume-upload-feedback-slot');
    const resumesSlot = mount.querySelector('#resume-list-feedback-slot');
    const profileSlot = mount.querySelector('#settings-profile-feedback');
    const passwordSlot = mount.querySelector('#settings-password-feedback');
    const accountDeleteSlot = mount.querySelector('#account-delete-feedback');
    const authSlots = Object.fromEntries(['login-form', 'signup-form'].map((id) => [id, mount.querySelector(`#${id}-react-feedback-slot`)]));
    if (jobSlot || fileSlot || uploadSlot || resumesSlot || profileSlot || passwordSlot || accountDeleteSlot || Object.values(authSlots).some(Boolean)) {
      setFeedbackTargets({ job: jobSlot, file: fileSlot, auth: authSlots, upload: uploadSlot, resumes: resumesSlot, profile: profileSlot, password: passwordSlot, accountDelete: accountDeleteSlot });
    }
    if (screen === 'auth' && authNotice) {
      setAuthFeedback({ form: 'login-form', kind: 'success', text: authNotice });
    }
    if (screen === 'settings') {
      const nameInput = mount.querySelector('#profile-name');
      const emailInput = mount.querySelector('#profile-email');
      const degreeInput = mount.querySelector('#profile-degree');
      const roleInput = mount.querySelector('#profile-role');
      if (nameInput) nameInput.value = currentProfile?.display_name ?? '';
      mount.querySelector('#current-password')?.setAttribute('autocomplete', 'current-password');
      mount.querySelector('#new-password')?.setAttribute('autocomplete', 'new-password');
      if (emailInput) {
        emailInput.value = currentProfile?.email ?? '';
        emailInput.readOnly = true;
        emailInput.setAttribute('aria-readonly', 'true');
      }
      for (const field of [degreeInput, roleInput]) {
        if (field) {
          field.value = '';
          field.placeholder = 'Not stored in your profile';
          field.disabled = true;
        }
      }
    }
    const uploadButton = mount.querySelector('#submit-resume-upload');
    if (uploadButton) {
      uploadButton.disabled = isResumeUploading || !hasResumeFile;
      uploadButton.setAttribute('aria-busy', String(isResumeUploading));
      const label = uploadButton.querySelector('[data-design-text-token="label-lg"]');
      if (label) label.textContent = isResumeUploading ? 'Uploading…' : 'Upload & Continue';
    }
    if (screen === 'job') {
      updateDescriptionWordCount(mount);
      const submitButton = mount.querySelector('#jd-form button[type="submit"]');
      if (submitButton) {
        submitButton.disabled = jobSubmitting;
        submitButton.setAttribute('aria-busy', String(jobSubmitting));
        const label = submitButton.querySelector('[data-design-text-token="label-lg"]');
        if (label) label.textContent = jobSubmitting ? 'Saving…' : 'Save Job Description';
      }
    }
    const deleteTrigger = mount.querySelector('#open-delete-modal');
    deleteTrigger?.setAttribute('aria-controls', 'delete-modal');
    deleteTrigger?.setAttribute('aria-expanded', 'false');

    const scriptCleanups = [];
    const listen = (target, type, handler, options) => {
      if (!target?.addEventListener) return;
      target.addEventListener(type, handler, options);
      scriptCleanups.push(() => target.removeEventListener(type, handler, options));
    };
    for (const code of parsed.scripts) {
      // Route legacy listeners through this helper so Strict Mode cleanup removes them too.
      const trackedCode = code.replace(/([A-Za-z_$][\w$]*)\.addEventListener\s*\(/g, 'listen($1,');
      try { new Function('listen', trackedCode)(listen); } catch (error) { console.error('Stitch interaction failed:', error); }
    }

    const onClick = (event) => {
      if (event.defaultPrevented) return;
      const profileSaveButton = event.target.closest?.('#settings-profile-save');
      if (profileSaveButton) {
        event.preventDefault();
        const nameInput = mount.querySelector('#profile-name');
        const displayName = nameInput?.value.trim() ?? '';
        const invalid = !displayName || [...displayName].length > 160;
        nameInput?.setAttribute('aria-invalid', String(invalid));
        if (invalid) {
          setProfileFeedback({
            kind: 'error',
            text: displayName ? 'Your display name must be 160 characters or fewer.' : 'Enter a display name before saving.',
          });
          nameInput?.focus();
          return;
        }
        if (profileSaveButton.disabled || !onProfileUpdate) return;

        setProfileFeedback(null);
        profileSaveButton.disabled = true;
        profileSaveButton.setAttribute('aria-busy', 'true');
        const label = profileSaveButton.querySelector('[data-design-text-token="label-lg"]');
        const originalLabel = label?.textContent ?? profileSaveButton.textContent;
        if (label) label.textContent = 'Saving…';
        else profileSaveButton.textContent = 'Saving…';
        Promise.resolve(onProfileUpdate(displayName))
          .then(() => setProfileFeedback({ kind: 'success', text: 'Profile updated.' }))
          .catch((error) => setProfileFeedback({
            kind: 'error',
            text: error?.message || 'Unable to update your profile. Please try again.',
          }))
          .finally(() => {
            if (!profileSaveButton.isConnected) return;
            profileSaveButton.disabled = false;
            profileSaveButton.removeAttribute('aria-busy');
            if (label) label.textContent = originalLabel;
            else profileSaveButton.textContent = originalLabel;
          });
        return;
      }
      const passwordUpdateButton = event.target.closest?.('#settings-password-update');
      if (passwordUpdateButton) {
        event.preventDefault();
        if (passwordUpdateButton.disabled || !onPasswordUpdate) return;
        const currentInput = mount.querySelector('#current-password');
        const newInput = mount.querySelector('#new-password');
        const currentPassword = currentInput?.value ?? '';
        const newPassword = newInput?.value ?? '';
        let message = '';
        if (!currentPassword || !newPassword) {
          message = 'Enter both your current and new passwords.';
        } else {
          const characterCount = [...newPassword].length;
          if (characterCount < 8 || characterCount > 128) {
            message = 'Your new password must be between 8 and 128 characters.';
          } else if (newPassword === currentPassword) {
            message = 'Your new password must differ from your current password.';
          }
        }
        currentInput?.setAttribute('aria-invalid', String(!currentPassword));
        newInput?.setAttribute('aria-invalid', String(!newPassword || Boolean(message && currentPassword)));
        if (message) {
          setPasswordFeedback({ kind: 'error', text: message });
          (currentPassword ? newInput : currentInput)?.focus();
          return;
        }

        setPasswordFeedback(null);
        passwordUpdateButton.disabled = true;
        passwordUpdateButton.setAttribute('aria-busy', 'true');
        const label = passwordUpdateButton.querySelector('[data-design-text-token="label-lg"]');
        const originalLabel = label?.textContent ?? passwordUpdateButton.textContent;
        if (label) label.textContent = 'Updating…';
        else passwordUpdateButton.textContent = 'Updating…';
        Promise.resolve(onPasswordUpdate(currentPassword, newPassword))
          .then(() => {
            if (currentInput) currentInput.value = '';
            if (newInput) newInput.value = '';
          })
          .catch((error) => {
            const text = error?.status === 400
              ? 'Current password is incorrect.'
              : error?.status === 422
                ? 'The new password was rejected. Check that it is 8 to 128 characters and differs from your current password.'
                : error?.message || 'Unable to update your password. Please try again.';
            setPasswordFeedback({ kind: 'error', text });
          })
          .finally(() => {
            if (!passwordUpdateButton.isConnected) return;
            passwordUpdateButton.disabled = false;
            passwordUpdateButton.removeAttribute('aria-busy');
            if (label) label.textContent = originalLabel;
            else passwordUpdateButton.textContent = originalLabel;
          });
        return;
      }
      const uploadButtonTarget = event.target.closest?.('#submit-resume-upload');
      const accountDeleteButton = event.target.closest?.('#confirm-delete-modal');
      if (accountDeleteButton) {
        event.preventDefault();
        if (accountDeleteButton.disabled || !onAccountDelete) return;
        const passwordInput = mount.querySelector('#delete-account-password');
        const currentPassword = passwordInput?.value ?? '';
        if (!currentPassword) {
          passwordInput?.setAttribute('aria-invalid', 'true');
          setAccountDeleteFeedback({ kind: 'error', text: 'Enter your current password to continue.' });
          passwordInput?.focus();
          return;
        }

        passwordInput?.removeAttribute('aria-invalid');
        setAccountDeleteFeedback(null);
        accountDeleteButton.disabled = true;
        accountDeleteButton.setAttribute('aria-busy', 'true');
        const label = accountDeleteButton.querySelector('[data-design-text-token="label-lg"]');
        const originalLabel = label?.textContent ?? accountDeleteButton.textContent;
        if (label) label.textContent = 'Deleting…';
        else accountDeleteButton.textContent = 'Deleting…';
        Promise.resolve(onAccountDelete(currentPassword))
          .then(() => {
            if (passwordInput) passwordInput.value = '';
          })
          .catch((error) => {
            if (error?.status === 400 && passwordInput) passwordInput.value = '';
            const text = error?.status === 400
              ? 'Current password is incorrect.'
              : error?.status === 422
                ? 'The deletion request was rejected. Check your password and try again.'
                : error?.status === 401
                  ? 'Your session expired. Sign in again.'
                  : error?.status === 0 || error?.status >= 500
                    ? 'We could not confirm whether account deletion finished. Your account may already be deleted; you can retry to check.'
                    : error?.message || 'We could not confirm whether account deletion finished. Please try again.';
            setAccountDeleteFeedback({ kind: 'error', text });
          })
          .finally(() => {
            if (!accountDeleteButton.isConnected) return;
            accountDeleteButton.disabled = false;
            accountDeleteButton.removeAttribute('aria-busy');
            if (label) label.textContent = originalLabel;
            else accountDeleteButton.textContent = originalLabel;
          });
        return;
      }
      if (uploadButtonTarget) {
        event.preventDefault();
        if (!isResumeUploading) onResumeUpload?.();
        return;
      }
      const viewResume = event.target.closest?.('[data-resume-view]');
      if (viewResume) {
        event.preventDefault();
        onResumeView?.(viewResume.getAttribute('data-resume-view'));
        return;
      }
      const deleteResume = event.target.closest?.('[data-resume-delete]');
      if (deleteResume) {
        event.preventDefault();
        onResumeDelete?.(deleteResume.getAttribute('data-resume-delete'));
        return;
      }
      const pageButton = event.target.closest?.('[data-resume-page]');
      if (pageButton && !pageButton.disabled) {
        onResumePageChange?.(pageButton.getAttribute('data-resume-page'));
        return;
      }
      if (event.target.closest?.('[data-resume-list-retry]')) {
        onResumeListRetry?.();
        return;
      }
      const historyPageButton = event.target.closest?.('[data-history-page]');
      if (historyPageButton && !historyPageButton.disabled) {
        onAnalysisPageChange?.(historyPageButton.getAttribute('data-history-page'));
        return;
      }
      if (event.target.closest?.('[data-analysis-list-retry]')) {
        onAnalysisListRetry?.();
        return;
      }
      if (event.target.closest?.('[data-dashboard-retry]')) {
        onDashboardRetry?.();
        return;
      }
      const anchor = event.target.closest?.('a[href]');
      if (anchor) {
        const href = anchor.getAttribute('href');
        if (href?.startsWith('/') && !href.startsWith('//')) { event.preventDefault(); navigate(href); }
      }
      const menuToggle = event.target.closest?.('#sidebar-toggle, #mobile-menu-btn');
      if (menuToggle) {
        const menuId = menuToggle.id === 'mobile-menu-btn' ? 'mobile-menu' : 'mobile-drawer';
        const menu = mount.querySelector(`#${menuId}`);
        if (menu) {
          const expanded = !menu.hasAttribute('hidden');
          menuToggle.setAttribute('aria-controls', menuId);
          menuToggle.setAttribute('aria-expanded', String(expanded));
          menuToggle.setAttribute('aria-label', `${expanded ? 'Close' : 'Open'} navigation menu`);
        }
      }
      if (event.target.closest?.('#clear-form-btn')) {
        setJobFeedback(null);
        updateDescriptionWordCount(mount);
      }
      if (event.target.closest?.('#open-delete-modal')) {
        deleteTrigger?.setAttribute('aria-expanded', 'true');
        const passwordInput = mount.querySelector('#delete-account-password');
        if (passwordInput) passwordInput.value = '';
        setAccountDeleteFeedback(null);
        focusFrame = requestAnimationFrame(() => {
          mount.querySelector('#delete-modal:not([hidden]) input, #delete-modal:not([hidden]) button')?.focus();
          focusFrame = undefined;
        });
      }
      if (event.target.closest?.('#cancel-delete-modal')) {
        const passwordInput = mount.querySelector('#delete-account-password');
        if (passwordInput) passwordInput.value = '';
        passwordInput?.removeAttribute('aria-invalid');
        setAccountDeleteFeedback(null);
        mount.querySelector('#delete-modal')?.setAttribute('hidden', '');
        deleteTrigger?.setAttribute('aria-expanded', 'false');
        deleteTrigger?.focus();
      }
    };

    const onSubmit = (event) => {
      event.preventDefault();
      if (event.target.id === 'login-form' || event.target.id === 'signup-form') {
        const form = event.target;
        const isSignup = form.id === 'signup-form';
        const email = mount.querySelector(`#${isSignup ? 'signup-email' : 'login-email'}`);
        const password = mount.querySelector(`#${isSignup ? 'signup-password' : 'login-password'}`);
        const name = isSignup ? mount.querySelector('#signup-name') : null;
        const emailIsValid = /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.value.trim());
        const invalid = [
          ...(name && (!name.value.trim() || name.value.trim().length > 160) ? [name] : []),
          ...(!emailIsValid ? [email] : []),
          ...(password.value.length < 8 || password.value.length > 128 ? [password] : []),
        ];
        [name, email, password].filter(Boolean).forEach((field) => {
          field.setAttribute('aria-invalid', String(invalid.includes(field)));
          if (invalid.includes(field)) field.setAttribute('aria-describedby', `${form.id}-react-feedback-slot`);
          else field.removeAttribute('aria-describedby');
        });
        if (invalid.length) {
          setAuthFeedback({ form: form.id, kind: 'error', text: isSignup ? 'Enter a name (up to 160 characters), a valid email, and a password between 8 and 128 characters.' : 'Enter a valid email and a password between 8 and 128 characters.' });
          invalid[0].focus();
        } else if (onAuthSubmit) {
          const submitButton = form.querySelector('button[type="submit"]');
          const originalLabel = submitButton?.textContent;
          if (submitButton) {
            submitButton.disabled = true;
            submitButton.setAttribute('aria-busy', 'true');
            submitButton.textContent = isSignup ? 'Creating account…' : 'Signing in…';
          }
          setAuthFeedback({ form: form.id, kind: 'info', text: isSignup ? 'Creating your account…' : 'Signing you in…' });
          const values = isSignup
            ? { displayName: name.value.trim(), email: email.value.trim(), password: password.value }
            : { email: email.value.trim(), password: password.value };
          Promise.resolve(onAuthSubmit(form.id, values))
            .then((result) => {
              if (result?.message) setAuthFeedback({ form: form.id, kind: result.kind || 'info', text: result.message });
              else setAuthFeedback(null);
            })
            .catch((error) => {
              setAuthFeedback({ form: form.id, kind: 'error', text: error?.message || 'Unable to complete the request. Please try again.' });
            })
            .finally(() => {
              if (submitButton?.isConnected) {
                submitButton.disabled = false;
                submitButton.removeAttribute('aria-busy');
                submitButton.textContent = originalLabel;
              }
            });
        } else {
          setAuthFeedback({ form: form.id, kind: 'info', text: isSignup ? 'Account creation is not connected; no account was created.' : 'Sign in is not connected; no login occurred.' });
        }
        return;
      }
      if (event.target.id !== 'jd-form') return;
      const title = mount.querySelector('#job-title');
      const company = mount.querySelector('#company-name');
      const description = mount.querySelector('#job-description');
      const fields = [title, company, description].filter(Boolean);
      const invalid = fields.filter((field) => {
        const length = field.value.trim().length;
        if (field === title) return length < 1 || length > 200;
        if (field === description) return length < 1 || length > 50000;
        return length > 200;
      });
      fields.forEach((field) => {
        const isInvalid = invalid.includes(field);
        field.setAttribute('aria-invalid', String(isInvalid));
        if (isInvalid) field.setAttribute('aria-describedby', 'job-form-feedback-slot');
        else field.removeAttribute('aria-describedby');
      });
      if (invalid.length) {
        setJobFeedback({ kind: 'error', text: 'Enter a title (1–200 characters) and description (1–50,000 characters). Company is optional and may be up to 200 characters.' });
        invalid[0].focus();
      } else if (!jobSubmitting) {
        setJobFeedback(null);
        if (!onJobSubmit) {
          setJobFeedback({ kind: 'info', text: 'Saving a job description is not connected.' });
          return;
        }
        Promise.resolve(onJobSubmit({ title: title.value.trim(), description: description.value.trim(), ...(company?.value.trim() ? { company: company.value.trim() } : {}) }))
          .then((message) => setJobFeedback({ kind: 'success', text: message || 'Job description saved.' }))
          .catch((error) => setJobFeedback({ kind: 'error', text: error?.message || 'Unable to save this job description. Please try again.' }));
      }
    };

    const onInput = (event) => {
      if (event.target.id === 'job-description') updateDescriptionWordCount(mount);
      if (['job-title', 'company-name', 'job-description'].includes(event.target.id)) {
        event.target.removeAttribute('aria-invalid');
        event.target.removeAttribute('aria-describedby');
        setJobFeedback(null);
      }
      const authForm = event.target.closest?.('#login-form, #signup-form');
      if (authForm && event.target.matches('input')) {
        event.target.removeAttribute('aria-invalid');
        setAuthFeedback(null);
      }
      if (event.target.id === 'profile-name') {
        event.target.removeAttribute('aria-invalid');
        setProfileFeedback(null);
      }
      if (event.target.id === 'delete-account-password') {
        event.target.removeAttribute('aria-invalid');
        setAccountDeleteFeedback(null);
      }
    };

    const fileInput = mount.querySelector('#resume-file-input');
    const onFile = (event) => {
      const file = event.target.files?.[0];
      if (!file) {
        onResumeFileSelected?.(null);
        setFileFeedback('');
        setFileFeedbackKind('info');
      } else if (!/\.(pdf|docx)$/i.test(file.name)) {
        onResumeFileSelected?.(null);
        setFileFeedback('Choose a PDF or DOCX resume.');
        setFileFeedbackKind('error');
      } else if (file.size > 10 * 1024 * 1024) {
        onResumeFileSelected?.(null);
        setFileFeedback('The selected file is larger than 10 MB.');
        setFileFeedbackKind('error');
      } else {
        onResumeFileSelected?.(file);
        setFileFeedback(`${file.name} selected. Select Upload & Continue to save it.`);
        setFileFeedbackKind('info');
      }
    };

    let focusFrame;
    const onKeyDown = (event) => {
      const dialog = mount.querySelector('[role="dialog"][aria-modal="true"]:not([hidden])');
      if (dialog && event.key === 'Escape') {
        event.preventDefault();
        dialog.setAttribute('hidden', '');
        const passwordInput = dialog.querySelector('#delete-account-password');
        if (passwordInput) passwordInput.value = '';
        passwordInput?.removeAttribute('aria-invalid');
        setAccountDeleteFeedback(null);
        deleteTrigger?.setAttribute('aria-expanded', 'false');
        deleteTrigger?.focus();
        return;
      }
      if (dialog && event.key === 'Tab') {
        const focusable = [...dialog.querySelectorAll('button:not([disabled]), a[href], input:not([disabled]), [tabindex]:not([tabindex="-1"])')];
        if (!focusable.length) { event.preventDefault(); dialog.focus(); return; }
        const first = focusable[0];
        const last = focusable[focusable.length - 1];
        if (!dialog.contains(document.activeElement)) { event.preventDefault(); first.focus(); }
        else if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
        else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
        return;
      }
      if (event.key === 'Escape') {
        const drawer = mount.querySelector('#mobile-drawer:not([hidden]), #mobile-menu:not([hidden])');
        if (drawer) {
          drawer.setAttribute('hidden', '');
          const toggle = mount.querySelector('#sidebar-toggle, #mobile-menu-btn');
          toggle?.setAttribute('aria-expanded', 'false');
          toggle?.focus();
        }
        return;
      }
      const tab = event.target.closest?.('[role="tab"]');
      if (!tab || !['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
      const tabs = [...mount.querySelectorAll('[role="tab"]')];
      const index = tabs.indexOf(tab);
      if (index < 0 || !tabs.length) return;
      event.preventDefault();
      const next = event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1 : (index + (event.key === 'ArrowRight' ? 1 : -1) + tabs.length) % tabs.length;
      tabs[next].focus();
      tabs[next].click();
    };

    mount.addEventListener('click', onClick);
    mount.addEventListener('submit', onSubmit);
    mount.addEventListener('input', onInput);
    mount.addEventListener('keydown', onKeyDown);
    fileInput?.addEventListener('change', onFile);
    return () => {
      mount.removeEventListener('click', onClick);
      mount.removeEventListener('submit', onSubmit);
      mount.removeEventListener('input', onInput);
      mount.removeEventListener('keydown', onKeyDown);
      fileInput?.removeEventListener('change', onFile);
      scriptCleanups.forEach((removeListener) => removeListener());
      if (focusFrame) cancelAnimationFrame(focusFrame);
    };
  }, [
    hasResumeFile,
    isResumeUploading,
    jobSubmitting,
    navigate,
    onAuthSubmit,
    onResumeDelete,
    onResumeFileSelected,
    onResumeListRetry,
    onResumePageChange,
    onAnalysisPageChange,
    onAnalysisListRetry,
    onDashboardRetry,
    onProfileUpdate,
    onPasswordUpdate,
    onAccountDelete,
    authNotice,
    onResumeUpload,
    onResumeView,
    onJobSubmit,
    parsed,
    screen,
    currentProfile,
  ]);

  return <>
    <div className={parsed.bodyClass} ref={mountRef} dangerouslySetInnerHTML={{ __html: parsed.html }} />
    {feedbackTargets.job && createPortal(<>{jobSubmitting && <p className="mt-3 font-body text-body-sm text-light-on-surface-variant" role="status">Saving job description…</p>}{jobFeedback && <p className={`mt-3 font-body text-body-sm ${jobFeedback.kind === 'error' ? 'text-light-error' : 'text-light-on-surface-variant'}`} role={jobFeedback.kind === 'error' ? 'alert' : 'status'}>{jobFeedback.text}</p>}</>, feedbackTargets.job)}
    {feedbackTargets.file && createPortal(fileFeedback && <p className={`mt-2 font-body text-body-sm ${fileFeedbackKind === 'error' ? 'text-light-error' : 'text-light-on-surface-variant'}`} role={fileFeedbackKind === 'error' ? 'alert' : 'status'}>{fileFeedback}</p>, feedbackTargets.file)}
    {feedbackTargets.upload && uploadFeedback && createPortal(<p className={`font-body text-body-sm ${uploadFeedback.kind === 'error' ? 'text-light-error' : 'text-light-on-surface-variant'}`} role={uploadFeedback.kind === 'error' ? 'alert' : 'status'}>{uploadFeedback.text}{uploadFeedback.kind === 'success' && <> <a className="font-label text-light-primary underline" href="/resumes">View My Resumes</a> <a className="ml-3 inline-flex rounded bg-light-primary px-3 py-1.5 font-label text-label-md text-light-on-primary" href="/job-description">Continue to Job Matching</a></>}</p>, feedbackTargets.upload)}
    {feedbackTargets.resumes && resumeList.loading && createPortal(<p className="font-body text-body-sm text-light-on-surface-variant" role="status">Loading your resumes…</p>, feedbackTargets.resumes)}
    {feedbackTargets.resumes && resumeList.error && createPortal(<div className="flex flex-wrap items-center gap-3" role="alert"><p className="font-body text-body-sm text-light-error">{resumeList.error}</p><button type="button" data-resume-list-retry className="font-label text-label-md text-light-primary underline">Try again</button></div>, feedbackTargets.resumes)}
    {authFeedback && feedbackTargets.auth[authFeedback.form] && createPortal(<p className={`mt-3 font-body text-body-sm ${authFeedback.kind === 'error' ? 'text-light-error' : 'text-light-on-surface-variant'}`} role={authFeedback.kind === 'error' ? 'alert' : 'status'}>{authFeedback.text}</p>, feedbackTargets.auth[authFeedback.form])}
    {profileFeedback && feedbackTargets.profile && createPortal(<p className={`mt-2 font-body text-body-sm ${profileFeedback.kind === 'error' ? 'text-light-error' : 'text-light-on-surface-variant'}`} role={profileFeedback.kind === 'error' ? 'alert' : 'status'}>{profileFeedback.text}</p>, feedbackTargets.profile)}
    {passwordFeedback && feedbackTargets.password && createPortal(<p className={`mt-2 font-body text-body-sm ${passwordFeedback.kind === 'error' ? 'text-light-error' : 'text-light-on-surface-variant'}`} role={passwordFeedback.kind === 'error' ? 'alert' : 'status'}>{passwordFeedback.text}</p>, feedbackTargets.password)}
    {accountDeleteFeedback && feedbackTargets.accountDelete && createPortal(<p className={`mt-2 font-body text-body-sm ${accountDeleteFeedback.kind === 'error' ? 'text-light-error' : 'text-light-on-surface-variant'}`} role={accountDeleteFeedback.kind === 'error' ? 'alert' : 'status'}>{accountDeleteFeedback.text}</p>, feedbackTargets.accountDelete)}
    {children && analysisContentTarget && createPortal(children, analysisContentTarget)}
    {children && !analysisContentTarget && screen !== 'loading' && screen !== 'results' && children}
  </>;
}
