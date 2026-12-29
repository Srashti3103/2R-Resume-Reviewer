import { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import StitchScreen from '../components/StitchScreen.jsx';
import { getAnalysis, getImprovementSuggestions } from '../api/analyses.js';
import { ApiError } from '../api/client.js';
import { useAuth } from '../context/AuthContext.jsx';
import markup from '../exports/analysis_results_dashboard.html?raw';

function safeMessage(error) {
  if (error instanceof ApiError) {
    if (error.status === 401) return 'Your session has expired. Please sign in again.';
    if (error.status === 404) return 'This analysis is unavailable or you do not have access to it.';
    return error.message;
  }
  return 'Unable to load this analysis. Please try again.';
}

function formattedDate(value) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? 'Date unavailable' : date.toLocaleString();
}

function skillList(title, skills, category) {
  return <section className="rounded-md border border-light-outline-variant bg-light-surface-container-lowest p-5">
    <h3 className="font-headline text-title-md text-light-on-surface">{title} <span className="font-mono text-mono-sm">({skills.length})</span></h3>
    {skills.length ? <ul className="mt-3 flex flex-wrap gap-2">{skills.map((skill) => <li key={`${category}-${skill.skill_id}`} className={`rounded-full px-3 py-1 font-label text-label-md ${category === 'matched' ? 'bg-success-container text-on-success-container' : 'bg-light-surface-container text-light-on-surface-variant'}`}>{skill.name}</li>)}</ul>
      : <p className="mt-3 font-body text-body-sm text-light-on-surface-variant">No {category} skills were recorded.</p>}
  </section>;
}

const ISSUE_LABELS = {
  vague_phrase: 'Vague phrase',
  generic_claim: 'Generic claim',
  unclear_action: 'Unclear action',
  possibly_truncated: 'Possibly incomplete statement',
  unusually_long: 'Unusually long statement',
};

function suggestionError(error) {
  if (error?.status === 401) return 'Your session has expired. Please sign in again.';
  if (error?.status === 404) return 'Suggestions for this analysis are unavailable or you do not have access to them.';
  if (error instanceof ApiError) {
    return error.message;
  }
  return 'Unable to load improvement suggestions. Please try again.';
}

function ImprovementSuggestions({ suggestions, loading, error, onRetry }) {
  const missingSkills = Array.isArray(suggestions?.missing_skill_suggestions)
    ? suggestions.missing_skill_suggestions
    : [];
  const statements = Array.isArray(suggestions?.statement_suggestions)
    ? suggestions.statement_suggestions
    : [];

  return <section className="rounded-md border border-light-outline-variant bg-light-surface-container-lowest p-5" aria-labelledby="improvement-suggestions-heading">
    <header className="flex flex-col gap-2">
      <h2 id="improvement-suggestions-heading" className="font-headline text-title-lg text-light-on-surface">Resume Improvement Suggestions</h2>
      {suggestions?.score_context && <p className="font-body text-body-sm text-light-on-surface-variant">{suggestions.score_context}</p>}
    </header>
    {loading && <p role="status" className="mt-4 font-body text-body-sm text-light-on-surface-variant">Loading resume improvement suggestions…</p>}
    {!loading && error && <div role="alert" className="mt-4 flex flex-wrap items-center gap-3">
      <p className="font-body text-body-sm text-light-error">{error}</p>
      {error.includes('sign in')
        ? <Link to="/login" className="font-label text-light-primary underline">Sign in</Link>
        : <button type="button" onClick={onRetry} className="font-label text-light-primary underline">Try again</button>}
    </div>}
    {!loading && !error && suggestions && <div className="mt-5 flex flex-col gap-6">
      <section aria-labelledby="missing-skill-recommendations-heading">
        <h3 id="missing-skill-recommendations-heading" className="font-headline text-title-md text-light-on-surface">Missing Skills Recommendations</h3>
        {missingSkills.length ? <ul className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-2">{missingSkills.map((item) => <li key={item.skill_id} className="rounded-md border border-light-outline-variant bg-light-surface-container-low p-4">
          <h4 className="font-title text-title-sm text-light-on-surface">{item.skill_name}</h4>
          <p className="mt-2 font-body text-body-sm text-light-on-surface-variant">{item.job_relevance}</p>
          {item.learning_recommendations?.length > 0 && <ul className="mt-3 list-disc space-y-1 pl-5 font-body text-body-sm text-light-on-surface">{item.learning_recommendations.map((recommendation, index) => <li key={`${item.skill_id}-${index}`}>{recommendation}</li>)}</ul>}
        </li>)}</ul> : <p className="mt-2 font-body text-body-sm text-light-on-surface-variant">No missing skill recommendations are available for this analysis.</p>}
      </section>

      <section aria-labelledby="statement-improvements-heading">
        <h3 id="statement-improvements-heading" className="font-headline text-title-md text-light-on-surface">Resume Statement Improvements</h3>
        {statements.length ? <ul className="mt-3 flex flex-col gap-3">{statements.map((item, index) => <li key={`${item.issue_code}-${index}`} className="rounded-md border border-light-outline-variant bg-light-surface-container-low p-4">
          <p className="font-label text-label-sm text-light-primary">Possible clarity issue · {ISSUE_LABELS[item.issue_code] || 'Statement clarity'}</p>
          <blockquote className="mt-2 border-l-2 border-light-outline-variant pl-3 font-body text-body-md text-light-on-surface">{item.source_excerpt}</blockquote>
          {item.source_excerpt_truncated && <p className="mt-2 font-body text-body-sm text-light-on-surface-variant">This excerpt was shortened. Review the complete statement in the original resume.</p>}
          <p className="mt-3 font-body text-body-sm text-light-on-surface-variant">{item.explanation}</p>
        </li>)}</ul> : <p className="mt-2 font-body text-body-sm text-light-on-surface-variant">No possible resume statement clarity issues were identified in this analysis.</p>}
      </section>

      <section aria-labelledby="practical-guidance-heading" className="rounded-md border border-light-outline-variant bg-light-surface-container-low p-4">
        <h3 id="practical-guidance-heading" className="font-headline text-title-md text-light-on-surface">Practical Guidance</h3>
        {missingSkills.length || statements.length ? <ul className="mt-3 space-y-3">{missingSkills.map((item) => <li key={`claim-${item.skill_id}`} className="font-body text-body-sm text-light-on-surface"><span className="font-label">{item.skill_name}:</span> {item.resume_claim_guidance}</li>)}{statements.map((item, index) => <li key={`guidance-${item.issue_code}-${index}`} className="font-body text-body-sm text-light-on-surface"><span className="font-label">{ISSUE_LABELS[item.issue_code] || 'Statement'}:</span> {item.improvement_guidance}</li>)}</ul>
          : <p className="mt-2 font-body text-body-sm text-light-on-surface-variant">Add skills or statements to this guidance only when they reflect your actual experience and can be supported by your resume.</p>}
      </section>
      {suggestions.statement_scan_truncated && <p className="font-body text-body-sm text-light-on-surface-variant">The statement scan was limited and may not include every possible clarity issue.</p>}
    </div>}
  </section>;
}

export default function AnalysisResultsPage() {
  const { analysisId } = useParams();
  const { accessToken, user } = useAuth();
  const validAnalysisId = typeof analysisId === 'string' && /^[1-9]\d*$/.test(analysisId) && Number.isSafeInteger(Number(analysisId));
  const analysisRequestKey = `${analysisId || 'missing'}:${user?.id ?? (accessToken ? 'authenticated' : 'anonymous')}`;
  const [analysisRequest, setAnalysisRequest] = useState({ key: null, data: null, error: '' });
  const analysis = analysisRequest.key === analysisRequestKey ? analysisRequest.data : null;
  const loading = validAnalysisId && Boolean(accessToken) && analysisRequest.key !== analysisRequestKey;
  const error = !validAnalysisId
    ? 'An analysis ID is required to view a report.'
    : !accessToken
      ? 'Your session has expired. Please sign in again.'
      : analysisRequest.key === analysisRequestKey ? analysisRequest.error : '';
  const [suggestionRetry, setSuggestionRetry] = useState(0);
  const suggestionRequestKey = `${analysisRequestKey}:${suggestionRetry}`;
  const [suggestionRequest, setSuggestionRequest] = useState({ key: null, data: null, error: '' });
  const suggestionLoading = validAnalysisId && Boolean(accessToken) && suggestionRequest.key !== suggestionRequestKey;
  const suggestions = suggestionRequest.key === suggestionRequestKey ? suggestionRequest.data : null;
  const suggestionFailure = validAnalysisId && !accessToken
    ? 'Your session has expired. Please sign in again.'
    : suggestionRequest.key === suggestionRequestKey ? suggestionRequest.error : '';

  useEffect(() => {
    let active = true;
    if (!validAnalysisId || !accessToken) return () => { active = false; };
    getAnalysis(analysisId, accessToken)
      .then((record) => { if (active) setAnalysisRequest({ key: analysisRequestKey, data: record, error: '' }); })
      .catch((failure) => { if (active) setAnalysisRequest({ key: analysisRequestKey, data: null, error: safeMessage(failure) }); });
    return () => { active = false; };
  }, [accessToken, analysisId, analysisRequestKey, validAnalysisId]);

  useEffect(() => {
    let active = true;
    if (!validAnalysisId || !accessToken) return () => { active = false; };
    getImprovementSuggestions(analysisId, accessToken)
      .then((response) => {
        if (active) setSuggestionRequest({ key: suggestionRequestKey, data: response, error: '' });
      })
      .catch((failure) => {
        if (active) setSuggestionRequest({ key: suggestionRequestKey, data: null, error: suggestionError(failure) });
      });
    return () => { active = false; };
  }, [accessToken, analysisId, suggestionRequestKey, validAnalysisId]);

  const retrySuggestions = useCallback(() => setSuggestionRetry((current) => current + 1), []);

  const matchedSkills = Array.isArray(analysis?.matched_skills) ? analysis.matched_skills : [];
  const missingSkills = Array.isArray(analysis?.missing_skills) ? analysis.missing_skills : [];
  const score = Number(analysis?.match_score);

  return <StitchScreen source={markup} screen="results">
    <section className="mx-auto w-full max-w-7xl flex flex-col gap-6" aria-labelledby="analysis-results-heading">
      <header className="flex flex-col gap-2">
        <h1 id="analysis-results-heading" className="font-headline text-headline-md text-light-on-surface">Analysis Results</h1>
        <p className="font-body text-body-sm text-light-on-surface-variant">This match percentage is an internal project metric. It is not an official ATS score or a prediction of hiring outcomes.</p>
      </header>
      {loading && <p role="status" className="rounded-md border border-light-outline-variant bg-light-surface-container-lowest p-6 font-body text-body-md text-light-on-surface-variant">Loading saved analysis…</p>}
      {!loading && error && <section role="alert" className="rounded-md border border-light-outline-variant bg-light-surface-container-lowest p-6"><p className="font-body text-body-md text-light-error">{error}</p><div className="mt-4 flex gap-4"><Link to="/job-description" className="font-label text-light-primary underline">Return to selections</Link>{error.includes('sign in') && <Link to="/login" className="font-label text-light-primary underline">Sign in</Link>}</div></section>}
      {!loading && analysis && <>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <section className="rounded-md border border-light-outline-variant bg-light-surface-container-lowest p-5"><h2 className="font-label text-label-md text-light-on-surface-variant">Match percentage</h2><p className="mt-2 font-mono text-headline-md text-light-primary">{Number.isFinite(score) ? `${score.toFixed(2)}%` : 'Unavailable'}</p></section>
          <section className="rounded-md border border-light-outline-variant bg-light-surface-container-lowest p-5"><h2 className="font-label text-label-md text-light-on-surface-variant">Matched required skills</h2><p className="mt-2 font-mono text-headline-md text-light-on-surface">{analysis.matched_skill_count}</p></section>
          <section className="rounded-md border border-light-outline-variant bg-light-surface-container-lowest p-5"><h2 className="font-label text-label-md text-light-on-surface-variant">Total required skills</h2><p className="mt-2 font-mono text-headline-md text-light-on-surface">{analysis.required_skill_count}</p></section>
        </div>
        <section className="rounded-md border border-light-outline-variant bg-light-surface-container-lowest p-5"><h2 className="font-headline text-title-md text-light-on-surface">Compared resources</h2><p className="mt-2 font-body text-body-sm text-light-on-surface-variant">Resume ID {analysis.resume_id} · Job description ID {analysis.job_description_id}</p><p className="mt-1 font-body text-body-sm text-light-on-surface-variant">Created {formattedDate(analysis.created_at)}</p>{analysis.summary && <p className="mt-3 font-body text-body-md text-light-on-surface">{analysis.summary}</p>}</section>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">{skillList('Matched skills', matchedSkills, 'matched')}{skillList('Missing required skills', missingSkills, 'missing')}</div>
        <ImprovementSuggestions suggestions={suggestions} loading={suggestionLoading} error={suggestionFailure} onRetry={retrySuggestions} />
        <Link to="/job-description" className="self-start font-label text-light-primary underline">Choose another resume or job description</Link>
      </>}
    </section>
  </StitchScreen>;
}
