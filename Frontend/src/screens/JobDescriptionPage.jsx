import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import StitchScreen from '../components/StitchScreen.jsx';
import { createJobDescription, deleteJobDescription, getJobDescription, getJobDescriptions } from '../api/jobDescriptions.js';
import { getResumes } from '../api/resumes.js';
import { ApiError } from '../api/client.js';
import { useAuth } from '../context/AuthContext.jsx';
import markup from '../exports/job_description_input.html?raw';

const PAGE_SIZE = 20;

function safeError(error, fallback) {
  if (error?.status === 401) return 'Your session has expired. Please sign in again.';
  if (error?.status === 404) return 'This saved job description is no longer available.';
  return error instanceof ApiError ? error.message : fallback;
}

function displayDate(value) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? 'Date unavailable' : date.toLocaleDateString();
}

export default function JobDescriptionPage() {
  const { accessToken } = useAuth();
  const navigate = useNavigate();
  const [jobs, setJobs] = useState([]);
  const [jobOffset, setJobOffset] = useState(0);
  const [jobList, setJobList] = useState({ loading: true, error: '', hasNext: false });
  const [resumes, setResumes] = useState([]);
  const [resumeOffset, setResumeOffset] = useState(0);
  const [resumeList, setResumeList] = useState({ loading: true, error: '', hasNext: false });
  const [selectedResumeId, setSelectedResumeId] = useState('');
  const [selectedResume, setSelectedResume] = useState(null);
  const [selectedJobDescriptionId, setSelectedJobDescriptionId] = useState('');
  const [jobSubmitting, setJobSubmitting] = useState(false);
  const submitLock = useRef(false);
  const resumeRequestPending = useRef(false);
  const resumeRequestId = useRef(0);
  const resumeOffsetRef = useRef(0);
  const resumeRequestOffset = useRef(0);
  const [detail, setDetail] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState('');
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [deleteError, setDeleteError] = useState('');
  const [deleting, setDeleting] = useState(false);

  const loadJobs = useCallback(async (offset = 0) => {
    if (!accessToken) return;
    setJobList((current) => ({ ...current, loading: true, error: '' }));
    try {
      const records = await getJobDescriptions(accessToken, PAGE_SIZE, offset);
      const page = Array.isArray(records) ? records : [];
      setJobs(page);
      setJobOffset(offset);
      setJobList({ loading: false, error: '', hasNext: page.length === PAGE_SIZE, offset, limit: PAGE_SIZE });
    } catch (error) {
      setJobList({ loading: false, error: safeError(error, 'Unable to load saved job descriptions.'), hasNext: false, offset, limit: PAGE_SIZE });
    }
  }, [accessToken]);

  const loadResumes = useCallback(async (offset = 0) => {
    if (!accessToken || resumeRequestPending.current) return;
    resumeRequestPending.current = true;
    const requestId = ++resumeRequestId.current;
    resumeRequestOffset.current = offset;
    setResumeList((current) => ({ ...current, loading: true, error: '' }));
    try {
      const records = await getResumes(accessToken, PAGE_SIZE, offset);
      if (requestId !== resumeRequestId.current) return;
      const page = Array.isArray(records) ? records : [];
      setResumes(page);
      setResumeOffset(offset);
      resumeOffsetRef.current = offset;
      setResumeList({ loading: false, error: '', hasNext: page.length === PAGE_SIZE });
    } catch (error) {
      if (requestId === resumeRequestId.current) {
        setResumeList((current) => ({
          ...current,
          loading: false,
          error: safeError(error, 'Unable to load uploaded resumes.'),
          hasNext: false,
        }));
      }
    } finally {
      if (requestId === resumeRequestId.current) resumeRequestPending.current = false;
    }
  }, [accessToken]);

  useEffect(() => {
    loadJobs(0);
    loadResumes();
  }, [loadJobs, loadResumes]);

  const submitJob = useCallback(async (data) => {
    if (submitLock.current || !accessToken) return;
    submitLock.current = true;
    setJobSubmitting(true);
    try {
      await createJobDescription(data, accessToken);
      await loadJobs(0);
      return 'Job description saved. No analysis was started.';
    } catch (error) {
      throw new Error(safeError(error, 'Unable to save this job description. Please try again.'));
    } finally {
      submitLock.current = false;
      setJobSubmitting(false);
    }
  }, [accessToken, loadJobs]);

  const viewJob = useCallback(async (id) => {
    if (id === null) {
      setDetail(null);
      setDetailError('');
      return;
    }
    setDetail(null);
    setDetailError('');
    setDetailLoading(true);
    try {
      setDetail(await getJobDescription(id, accessToken));
    } catch (error) {
      setDetailError(safeError(error, 'Unable to load this job description.'));
    } finally {
      setDetailLoading(false);
    }
  }, [accessToken]);

  const confirmDelete = async () => {
    if (!deleteTarget || deleting) return;
    setDeleting(true);
    setDeleteError('');
    try {
      await deleteJobDescription(deleteTarget.id, accessToken);
      if (String(deleteTarget.id) === selectedJobDescriptionId) setSelectedJobDescriptionId('');
      setDeleteTarget(null);
      await loadJobs(jobOffset);
    } catch (error) {
      setDeleteError(safeError(error, 'Unable to delete this job description.'));
    } finally {
      setDeleting(false);
    }
  };

  const selectedIdsAreValid = Number.isSafeInteger(Number(selectedResumeId))
    && Number(selectedResumeId) > 0
    && Number.isSafeInteger(Number(selectedJobDescriptionId))
    && Number(selectedJobDescriptionId) > 0;

  const changeResumePage = (direction) => {
    if (resumeList.loading || resumeRequestPending.current) return;
    const nextOffset = direction === 'next'
      ? resumeOffset + PAGE_SIZE
      : Math.max(0, resumeOffset - PAGE_SIZE);
    if (direction === 'next' && !resumeList.hasNext) return;
    if (direction !== 'next' && resumeOffset === 0) return;
    loadResumes(nextOffset);
  };

  const startAnalysis = () => {
    if (!selectedIdsAreValid) return;
    navigate('/analysis/loading', {
      state: {
        resumeId: Number(selectedResumeId),
        jobDescriptionId: Number(selectedJobDescriptionId),
      },
    });
  };

  return <StitchScreen
    source={markup}
    screen="job"
    jobSubmitting={jobSubmitting}
    onJobSubmit={submitJob}
  >
    <section className="mx-auto max-w-6xl px-6 pb-12 flex flex-col gap-8" aria-label="Job description management">
      <div className="bg-light-surface-container-lowest rounded-md border border-light-outline-variant p-6 shadow-sm flex flex-col gap-3">
        <h2 className="font-headline text-title-lg text-light-on-surface">Choose a resume</h2>
        <p className="font-body text-body-sm text-light-on-surface-variant">Select a saved resume and job description, then start a skill-match analysis when you’re ready.</p>
        {resumeList.loading && <p role="status" className="font-body text-body-sm text-light-on-surface-variant">Loading resumes…</p>}
        {resumeList.error && <div role="alert" className="flex flex-wrap items-center gap-3"><span className="font-body text-body-sm text-light-error">{resumeList.error}</span><button type="button" onClick={() => loadResumes(resumeRequestOffset.current)} className="font-label text-label-md text-light-primary underline">Try again</button></div>}
        {!resumeList.loading && !resumeList.error && !resumes.length && resumeOffset === 0
          && <p className="font-body text-body-sm text-light-on-surface-variant">No uploaded resumes yet. <Link to="/upload-resume" className="font-label text-light-primary underline">Upload a resume</Link></p>}
        {!resumeList.loading && !resumeList.error && !resumes.length && resumeOffset > 0
          && <p className="font-body text-body-sm text-light-on-surface-variant">No resumes are available on this page.</p>}
        {resumes.length > 0 && <label className="font-label text-label-lg text-light-on-surface">Resume<select aria-label="Select a resume" disabled={resumeList.loading} value={selectedResumeId} onChange={(event) => {
                const nextId = event.target.value;
                setSelectedResumeId(nextId);
                setSelectedResume(resumes.find((resume) => String(resume.id) === nextId) || (String(selectedResume?.id) === nextId ? selectedResume : null));
              }} className="mt-2 block w-full rounded border border-light-outline-variant bg-light-surface-container-lowest px-3.5 py-2.5 font-body text-body-md">
                <option value="">Choose an uploaded resume</option>
                {selectedResume && !resumes.some((resume) => String(resume.id) === String(selectedResume.id))
                  && <option value={String(selectedResume.id)}>{selectedResume.original_filename} · Selected from another page</option>}
                {resumes.map((resume) => <option key={resume.id} value={String(resume.id)}>{resume.original_filename} · Uploaded {displayDate(resume.created_at)}</option>)}
              </select></label>}
        {(resumeOffset > 0 || resumeList.hasNext) && <nav className="flex items-center gap-3" aria-label="Resume selection pages">
          <button type="button" disabled={resumeOffset === 0 || resumeList.loading} onClick={() => changeResumePage('previous')} className="px-3 py-2 rounded border border-light-outline-variant font-label text-label-md disabled:opacity-50">Previous</button>
          <span className="font-body text-body-sm text-light-on-surface-variant">Page {Math.floor(resumeOffset / PAGE_SIZE) + 1}</span>
          <button type="button" disabled={!resumeList.hasNext || resumeList.loading} onClick={() => changeResumePage('next')} className="px-3 py-2 rounded border border-light-outline-variant font-label text-label-md disabled:opacity-50">Next</button>
        </nav>}
        {selectedResumeId && <p className="font-body text-body-sm text-light-on-surface-variant" role="status">Resume selected.</p>}
      </div>

      <section className="flex flex-col gap-4" aria-labelledby="saved-jobs-heading">
        <h2 id="saved-jobs-heading" className="font-headline text-title-lg text-light-on-surface">Saved job descriptions</h2>
        {jobList.loading ? <p role="status" className="font-body text-body-sm text-light-on-surface-variant">Loading job descriptions…</p>
          : jobList.error ? <div role="alert" className="flex flex-wrap items-center gap-3"><span className="font-body text-body-sm text-light-error">{jobList.error}</span><button type="button" onClick={() => loadJobs(jobOffset)} className="font-label text-label-md text-light-primary underline">Try again</button></div>
            : jobs.length ? <><div className="grid grid-cols-1 md:grid-cols-2 gap-4">{jobs.map((job) => <article key={job.id} className="bg-light-surface-container-lowest rounded-md border border-light-outline-variant p-5 shadow-sm"><h3 className="font-headline text-title-md text-light-on-surface break-words">{job.title}</h3><p className="mt-1 font-body text-body-sm text-light-on-surface-variant">{job.company || 'Company not provided'} · Saved {displayDate(job.created_at)}</p><p className="mt-2 font-body text-body-sm text-light-on-surface-variant">Job description ID {job.id}</p><div className="mt-4 flex flex-wrap items-center gap-4"><label className="inline-flex items-center gap-2 font-label text-label-md text-light-on-surface"><input type="radio" name="selected-job-description" aria-label={`Select ${job.title} for analysis`} value={String(job.id)} checked={selectedJobDescriptionId === String(job.id)} onChange={() => setSelectedJobDescriptionId(String(job.id))} />Select for analysis</label><button type="button" onClick={() => viewJob(job.id)} className="font-label text-label-lg text-light-primary hover:underline">View</button><button type="button" onClick={() => { setDeleteTarget(job); setDeleteError(''); }} className="font-label text-label-md text-light-error hover:underline">Delete</button></div></article>)}</div>
              {(jobOffset > 0 || jobList.hasNext) && <nav className="flex items-center justify-center gap-4" aria-label="Job description pages"><button type="button" disabled={jobOffset <= 0 || jobList.loading} onClick={() => loadJobs(Math.max(0, jobOffset - PAGE_SIZE))} className="px-3 py-2 rounded border border-light-outline-variant font-label text-label-md disabled:opacity-50">Previous</button><span className="font-body text-body-sm text-light-on-surface-variant">Page {Math.floor(jobOffset / PAGE_SIZE) + 1}</span><button type="button" disabled={!jobList.hasNext || jobList.loading} onClick={() => loadJobs(jobOffset + PAGE_SIZE)} className="px-3 py-2 rounded border border-light-outline-variant font-label text-label-md disabled:opacity-50">Next</button></nav>}</>
              : <p className="font-body text-body-sm text-light-on-surface-variant">No saved job descriptions yet.</p>}
        <div className="flex flex-col items-start gap-2">
          <button type="button" disabled={!selectedIdsAreValid} onClick={startAnalysis} className="px-5 py-2.5 rounded bg-light-primary text-light-on-primary font-label text-label-lg shadow-sm disabled:opacity-50 disabled:cursor-not-allowed">Start Analysis</button>
          {!selectedIdsAreValid && <p className="font-body text-body-sm text-light-on-surface-variant">Select one resume and one saved job description to continue.</p>}
        </div>
      </section>
    </section>

    {detailLoading && <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"><section role="dialog" aria-modal="true" aria-label="Loading job description" className="rounded-md bg-light-surface-container-lowest p-6" aria-busy="true"><p role="status">Loading job description…</p></section></div>}
    {detail && <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" onMouseDown={(event) => { if (event.target === event.currentTarget) viewJob(null); }}><section role="dialog" aria-modal="true" aria-labelledby="job-detail-title" className="max-h-[85vh] w-full max-w-2xl overflow-y-auto rounded-md bg-light-surface-container-lowest p-6 shadow-xl"><div className="flex justify-between gap-4"><h2 id="job-detail-title" className="font-headline text-title-lg text-light-on-surface">{detail.title}</h2><button type="button" onClick={() => viewJob(null)} aria-label="Close job details" className="font-label text-light-primary">Close</button></div><p className="mt-2 font-body text-body-sm text-light-on-surface-variant">{detail.company || 'Company not provided'} · Saved {displayDate(detail.created_at)}</p><p className="mt-4 whitespace-pre-wrap break-words font-body text-body-md text-light-on-surface">{detail.description}</p></section></div>}
    {detailError && <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"><section role="alertdialog" aria-modal="true" aria-label="Job description unavailable" className="w-full max-w-md rounded-md bg-light-surface-container-lowest p-6 shadow-xl"><p className="text-light-error">{detailError}</p><button type="button" onClick={() => setDetailError('')} className="mt-4 font-label text-light-primary">Close</button></section></div>}
    {deleteTarget && <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"><section role="alertdialog" aria-modal="true" aria-labelledby="job-delete-title" className="w-full max-w-md rounded-md bg-light-surface-container-lowest p-6 shadow-xl"><h2 id="job-delete-title" className="font-headline text-title-lg text-light-on-surface">Delete job description?</h2><p className="mt-2 font-body text-body-sm text-light-on-surface-variant">Delete “{deleteTarget.title}” from your saved job descriptions?</p>{deleteError && <p role="alert" className="mt-3 text-light-error">{deleteError}</p>}<div className="mt-5 flex justify-end gap-3"><button type="button" disabled={deleting} onClick={() => setDeleteTarget(null)} className="px-3 py-2 rounded border border-light-outline-variant">Cancel</button><button type="button" disabled={deleting} onClick={confirmDelete} className="px-3 py-2 rounded bg-light-error text-white">{deleting ? 'Deleting…' : 'Delete'}</button></div></section></div>}
  </StitchScreen>;
}
