import { createPortal } from 'react-dom';
import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';

const destinations = {
  'MainDashboard.html': '/dashboard', 'ResumeUpload.html': '/upload-resume',
  'MyResumes.html': '/resumes', 'AnalysisResultsDashboard.html': '/analysis/results',
  'AnalysisHistory.html': '/history', 'Settings.html': '/settings',
  'LandingPage.html': '/', 'Authentication.html': '/login', 'JobDescriptionInput.html': '/job-description',
};

function replaceText(value, replacements) {
  return replacements.reduce((text, [from, to]) => text.replaceAll(from, to), value);
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (character) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  })[character]);
}

function prepare(source, screen, profile) {
  const body = source.match(/<body\b([^>]*)>([\s\S]*?)<\/body>/i);
  const bodyClass = body?.[1].match(/class=["']([^"']*)["']/i)?.[1] || '';
  let html = body?.[2] || '';
  let scripts = [...html.matchAll(/<script\b[^>]*>([\s\S]*?)<\/script>/gi)]
    .map((match) => match[1]).filter((script) => script.trim() && !script.includes('tailwind.config'));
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
      ['Active Resume:', 'Sample Resume:'],
    ]);
    html = html.replace(
      /(<p class="font-body text-body-sm text-light-on-surface-variant truncate">)B\.Tech CS[^<]*(<\/p>)/,
      `$1${safeEmail}$2`,
    );
  }
  html = html.replace(/<script\b[^>]*>[\s\S]*?<\/script>/gi, '');
  html = html.replace(/href=["']([^"']+)["']/gi, (whole, href) => {
    const file = href.split('/').pop().split('#')[0];
    return destinations[file] ? `href="${destinations[file]}"` : whole;
  });

  if (screen === 'history') {
    html = html.replace(/(<input\b[^>]*id=["']history-search["'][^>]*>)/i, '<label class="sr-only" for="history-search">Search analysis history</label>$1');
  }
  if (screen === 'job') {
    html = html.replace(/(<form\b[^>]*id=["']jd-form["'][^>]*>[\s\S]*?)(<\/form>)/i, '$1<div id="job-form-feedback-slot"></div>$2');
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
  html = replaceText(html, userFacingReplacements);
  scripts = scripts.map((code) => replaceText(code, userFacingReplacements));

  if (['dashboard', 'results', 'resumes', 'history'].includes(screen)) {
    const note = {
      dashboard: 'Sample statistics and activity are demo data; only your account profile is real.',
      results: 'Example report only; no resume analysis has been run.',
      resumes: 'Example resume entries only; no files are stored.',
      history: 'Example history entries only; no analyses are stored.',
    }[screen];
    html = html.replace(/(<h1\b[^>]*>[\s\S]*?<\/h1>)/i, `$1<p class="font-body text-body-sm text-light-on-surface-variant mt-1">${note}</p>`);
  }
  if (screen === 'loading') {
    html = html.replace(/(<h1\b[^>]*>[\s\S]*?<\/h1>)/i, '$1<p class="font-body text-body-sm text-light-on-surface-variant mt-1">Progress states are a preview; no analysis is running.</p>');
  }
  if (screen === 'job') {
    html = html.replace(/(<h1\b[^>]*>[\s\S]*?<\/h1>)/i, '$1<p class="font-body text-body-sm text-light-on-surface-variant mt-1">Example job details. Submitting checks these fields locally; no analysis runs.</p>');
  }
  if (screen === 'upload') {
    html = html.replace(/(<h2\b[^>]*>Upload Your Resume<\/h2>)/i, '$1<p class="font-body text-body-sm text-light-on-surface-variant mt-1">Upload states are previews. File selection is checked locally and does not upload a document.</p>');
  }
  if (screen === 'settings') {
    html = html.replace(/(<h1\b[^>]*>[\s\S]*?<\/h1>)/i, '$1<p class="font-body text-body-sm text-light-on-surface-variant mt-1">Profile values are examples; changes are not stored.</p>');
  }

  return { bodyClass, html, scripts };
}

export default function StitchScreen({ source, screen, onAuthSubmit, profile }) {
  const navigate = useNavigate();
  const mountRef = useRef(null);
  const parsed = useMemo(() => prepare(source, screen, profile), [profile, source, screen]);
  const [jobFeedback, setJobFeedback] = useState(null);
  const [authFeedback, setAuthFeedback] = useState(null);
  const [fileFeedback, setFileFeedback] = useState('');
  const [feedbackTargets, setFeedbackTargets] = useState({ job: null, file: null, auth: {} });

  useEffect(() => {
    const mount = mountRef.current;
    if (!mount) return undefined;
    const jobSlot = mount.querySelector('#job-form-feedback-slot');
    const fileSlot = mount.querySelector('#resume-file-feedback-slot');
    const authSlots = Object.fromEntries(['login-form', 'signup-form'].map((id) => [id, mount.querySelector(`#${id}-react-feedback-slot`)]));
    if (jobSlot || fileSlot || Object.values(authSlots).some(Boolean)) setFeedbackTargets({ job: jobSlot, file: fileSlot, auth: authSlots });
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
      if (event.target.closest?.('#clear-form-btn')) setJobFeedback(null);
      if (event.target.closest?.('#open-delete-modal')) {
        deleteTrigger?.setAttribute('aria-expanded', 'true');
        focusFrame = requestAnimationFrame(() => {
          mount.querySelector('#delete-modal:not([hidden]) button')?.focus();
          focusFrame = undefined;
        });
      }
      if (event.target.closest?.('#cancel-delete-modal, #confirm-delete-modal')) {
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
      const fields = ['job-title', 'company-name', 'job-description'].map((id) => mount.querySelector(`#${id}`)).filter(Boolean);
      const invalid = fields.filter((field) => !field.value.trim());
      fields.forEach((field) => {
        const isInvalid = invalid.includes(field);
        field.setAttribute('aria-invalid', String(isInvalid));
        if (isInvalid) field.setAttribute('aria-describedby', 'job-form-feedback-slot');
        else field.removeAttribute('aria-describedby');
      });
      if (invalid.length) {
        setJobFeedback({ kind: 'error', text: 'Add a job title, company, and job description to continue.' });
        invalid[0].focus();
      } else {
        setJobFeedback({ kind: 'info', text: 'Details look complete. Analysis is not connected in this frontend yet.' });
      }
    };

    const onInput = (event) => {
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
    };

    const fileInput = mount.querySelector('#resume-file-input');
    const onFile = (event) => {
      const file = event.target.files?.[0];
      if (!file) return;
      if (!/\.(pdf|docx)$/i.test(file.name)) setFileFeedback('Choose a PDF or DOCX resume.');
      else if (file.size > 10 * 1024 * 1024) setFileFeedback('The selected file is larger than 10 MB.');
      else setFileFeedback(`${file.name} selected locally. It has not been uploaded.`);
    };

    let focusFrame;
    const onKeyDown = (event) => {
      const dialog = mount.querySelector('[role="dialog"][aria-modal="true"]:not([hidden])');
      if (dialog && event.key === 'Escape') {
        event.preventDefault();
        dialog.setAttribute('hidden', '');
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
  }, [navigate, onAuthSubmit, parsed, screen]);

  return <>
    <div className={parsed.bodyClass} ref={mountRef} dangerouslySetInnerHTML={{ __html: parsed.html }} />
    {feedbackTargets.job && createPortal(jobFeedback && <p className={`mt-3 font-body text-body-sm ${jobFeedback.kind === 'error' ? 'text-light-error' : 'text-light-on-surface-variant'}`} role={jobFeedback.kind === 'error' ? 'alert' : 'status'}>{jobFeedback.text}</p>, feedbackTargets.job)}
    {feedbackTargets.file && createPortal(fileFeedback && <p className="mt-2 font-body text-body-sm text-light-on-surface-variant" role="status">{fileFeedback}</p>, feedbackTargets.file)}
    {authFeedback && feedbackTargets.auth[authFeedback.form] && createPortal(<p className={`mt-3 font-body text-body-sm ${authFeedback.kind === 'error' ? 'text-light-error' : 'text-light-on-surface-variant'}`} role={authFeedback.kind === 'error' ? 'alert' : 'status'}>{authFeedback.text}</p>, feedbackTargets.auth[authFeedback.form])}
  </>;
}
