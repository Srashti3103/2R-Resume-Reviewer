import { useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import StitchScreen from '../components/StitchScreen.jsx';
import { createAnalysis } from '../api/analyses.js';
import { ApiError } from '../api/client.js';
import { useAuth } from '../context/AuthContext.jsx';
import markup from '../exports/analysis_loading.html?raw';

function validId(value) {
  return Number.isSafeInteger(value) && value > 0;
}

function messageFor(error) {
  if (error instanceof ApiError) {
    if (error.status === 401) return 'Your session has expired. Please sign in again.';
    if (error.status === 404) return 'The selected resume or job description is no longer available.';
    if (error.status === 422) return 'This job description has no recognized required skills, so it cannot be analyzed yet.';
    return error.message;
  }
  return 'Analysis could not be completed. Return to the selections and try again.';
}

export default function AnalysisLoadingPage() {
  const { accessToken } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const started = useRef(false);
  const [pending, setPending] = useState(false);
  const [errorMessage, setErrorMessage] = useState('');
  const state = location.state;
  const resumeId = state?.resumeId;
  const jobDescriptionId = state?.jobDescriptionId;
  const validSelection = validId(resumeId) && validId(jobDescriptionId);

  useEffect(() => {
    if (!validSelection || started.current || !accessToken) return;
    started.current = true;
    setPending(true);
    createAnalysis({ resume_id: resumeId, job_description_id: jobDescriptionId }, accessToken)
      .then((analysis) => {
        if (!validId(analysis?.id)) {
          setErrorMessage('SmartHire returned an unexpected analysis response. Return to your selections and try again.');
          return;
        }
        navigate(`/analysis/results/${analysis.id}`, { replace: true });
      })
      .catch((error) => setErrorMessage(messageFor(error)))
      .finally(() => setPending(false));
  }, [accessToken, jobDescriptionId, navigate, resumeId, validSelection]);

  return <StitchScreen source={markup} screen="loading">
    <section className="mx-auto w-full max-w-2xl rounded-lg border border-light-outline-variant bg-light-surface-container-lowest p-6 sm:p-8 shadow-sm" aria-live="polite">
      {!validSelection && <><h1 className="font-headline text-headline-md text-light-on-surface">Choose resources first</h1><p className="mt-3 font-body text-body-md text-light-on-surface-variant">The selected resume and job description were not provided. No analysis was created.</p><Link to="/job-description" className="mt-5 inline-flex rounded bg-light-primary px-5 py-2.5 font-label text-label-lg text-light-on-primary">Back to selections</Link></>}
      {validSelection && pending && <><h1 className="font-headline text-headline-md text-light-on-surface">Analyzing your resume</h1><p className="mt-3 font-body text-body-md text-light-on-surface-variant" role="status" aria-busy="true">Comparing the selected resume with the job requirements…</p></>}
      {validSelection && errorMessage && <><h1 className="font-headline text-headline-md text-light-on-surface">Analysis could not be completed</h1><p className="mt-3 font-body text-body-md text-light-error" role="alert">{errorMessage}</p><div className="mt-5 flex flex-wrap gap-4"><Link to="/job-description" className="inline-flex rounded bg-light-primary px-5 py-2.5 font-label text-label-lg text-light-on-primary">Return to selections</Link>{errorMessage.includes('sign in') && <Link to="/login" className="inline-flex rounded border border-light-outline-variant px-5 py-2.5 font-label text-label-lg text-light-on-surface">Sign in</Link>}</div></>}
    </section>
  </StitchScreen>;
}
