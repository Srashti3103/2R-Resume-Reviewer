import { useCallback, useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import markup from '../exports/my_resumes.html?raw';
import { deleteResume, getResume, getResumes } from '../api/resumes.js';
import { ApiError } from '../api/client.js';
import { useAuth } from '../context/AuthContext.jsx';
import StitchScreen from '../components/StitchScreen.jsx';

const PAGE_SIZE = 20;

function requestErrorMessage(error, operation) {
  if (error instanceof ApiError && error.status === 401) {
    return 'Your session has expired. Please sign in again.';
  }
  if (error instanceof ApiError && error.status === 404) {
    return operation === 'view'
      ? 'This resume could not be found. Refresh the list and try again.'
      : 'This resume may already have been removed. Refresh the list and try again.';
  }
  return error instanceof ApiError
    ? error.message
    : 'The resume request could not be completed. Please try again.';
}

function formatDate(value) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? 'Date unavailable' : date.toLocaleString();
}

function formatSize(value) {
  if (!Number.isFinite(value)) return 'Unavailable';
  if (value < 1024 * 1024) return `${Math.max(1, Math.round(value / 1024))} KB`;
  return `${(value / (1024 * 1024)).toFixed(1)} MB`;
}

function ResumeDialog({ title, children, onClose, labelledBy, actions }) {
  return createPortal(
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" onMouseDown={(event) => {
      if (event.target === event.currentTarget) onClose();
    }}>
      <section
        role="dialog"
        aria-modal="true"
        aria-labelledby={labelledBy}
        className="w-full max-w-lg rounded-md border border-light-outline-variant bg-light-surface-container-lowest p-6 shadow-xl"
      >
        <div className="flex items-start justify-between gap-4">
          <h2 id={labelledBy} className="font-headline text-title-lg text-light-on-surface">{title}</h2>
          <button type="button" onClick={onClose} aria-label="Close dialog" className="rounded px-2 py-1 text-light-on-surface-variant hover:bg-light-surface-container-low">×</button>
        </div>
        <div className="mt-4">{children}</div>
        {actions && <div className="mt-6 flex justify-end gap-3">{actions}</div>}
      </section>
    </div>,
    document.body,
  );
}

export default function MyResumesPage() {
  const { accessToken } = useAuth();
  const [resumes, setResumes] = useState([]);
  const [offset, setOffset] = useState(0);
  const [isLoading, setIsLoading] = useState(true);
  const [listError, setListError] = useState('');
  const [reloadKey, setReloadKey] = useState(0);
  const [viewState, setViewState] = useState(null);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [isDeleting, setIsDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState('');

  useEffect(() => {
    let active = true;
    if (!accessToken) {
      setIsLoading(false);
      setListError('Your session has expired. Please sign in again.');
      return () => { active = false; };
    }
    setIsLoading(true);
    setListError('');
    getResumes(accessToken, PAGE_SIZE, offset)
      .then((records) => {
        if (active) setResumes(Array.isArray(records) ? records : []);
      })
      .catch((error) => {
        if (active) setListError(requestErrorMessage(error, 'list'));
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });
    return () => { active = false; };
  }, [accessToken, offset, reloadKey]);

  const retryList = useCallback(() => setReloadKey((current) => current + 1), []);

  const handleViewResume = useCallback(async (resumeId) => {
    setViewState({ loading: true, resume: null, error: '' });
    try {
      const resume = await getResume(resumeId, accessToken);
      setViewState({ loading: false, resume, error: '' });
    } catch (error) {
      setViewState({ loading: false, resume: null, error: requestErrorMessage(error, 'view') });
    }
  }, [accessToken]);

  const handleDeleteResume = useCallback((resumeId) => {
    const resume = resumes.find((item) => String(item.id) === String(resumeId));
    if (!resume) return;
    setDeleteError('');
    setDeleteTarget(resume);
  }, [resumes]);

  const confirmDelete = useCallback(async () => {
    if (!deleteTarget || isDeleting) return;
    setIsDeleting(true);
    setDeleteError('');
    try {
      await deleteResume(deleteTarget.id, accessToken);
      setDeleteTarget(null);
      if (resumes.length === 1 && offset > 0) setOffset(Math.max(0, offset - PAGE_SIZE));
      else retryList();
    } catch (error) {
      setDeleteError(requestErrorMessage(error, 'delete'));
    } finally {
      setIsDeleting(false);
    }
  }, [accessToken, deleteTarget, isDeleting, offset, resumes.length, retryList]);

  const handlePageChange = useCallback((direction) => {
    setOffset((current) => direction === 'next'
      ? current + PAGE_SIZE
      : Math.max(0, current - PAGE_SIZE));
  }, []);

  const listState = {
    loading: isLoading,
    error: listError,
    offset,
    limit: PAGE_SIZE,
    hasNext: resumes.length === PAGE_SIZE,
  };

  return (
    <>
      <StitchScreen
        source={markup}
        screen="resumes"
        resumes={resumes}
        resumeList={listState}
        onResumeView={handleViewResume}
        onResumeDelete={handleDeleteResume}
        onResumePageChange={handlePageChange}
        onResumeListRetry={retryList}
      />
      {viewState && (
        <ResumeDialog
          title={viewState.loading ? 'Resume details' : (viewState.resume?.original_filename || viewState.resume?.filename || 'Resume details')}
          labelledBy="resume-detail-title"
          onClose={() => setViewState(null)}
        >
          {viewState.loading && <p className="font-body text-body-md text-light-on-surface-variant" role="status">Loading resume details…</p>}
          {viewState.error && <p className="font-body text-body-md text-light-error" role="alert">{viewState.error}</p>}
          {viewState.resume && (
            <dl className="grid grid-cols-1 gap-3 font-body text-body-md">
              <div><dt className="text-light-on-surface-variant">File type</dt><dd className="text-light-on-surface">{viewState.resume.media_type || 'Unavailable'}</dd></div>
              <div><dt className="text-light-on-surface-variant">File size</dt><dd className="text-light-on-surface">{formatSize(viewState.resume.file_size_bytes)}</dd></div>
              <div><dt className="text-light-on-surface-variant">Uploaded</dt><dd className="text-light-on-surface">{formatDate(viewState.resume.created_at)}</dd></div>
            </dl>
          )}
        </ResumeDialog>
      )}
      {deleteTarget && (
        <ResumeDialog
          title="Delete resume?"
          labelledBy="resume-delete-title"
          onClose={() => !isDeleting && setDeleteTarget(null)}
          actions={
            <>
              <button type="button" disabled={isDeleting} onClick={() => setDeleteTarget(null)} className="rounded border border-light-outline-variant px-4 py-2 font-label text-label-md disabled:opacity-50">Cancel</button>
              <button type="button" disabled={isDeleting} onClick={confirmDelete} className="rounded bg-light-error px-4 py-2 font-label text-label-md text-light-on-error disabled:opacity-50">{isDeleting ? 'Deleting…' : 'Delete resume'}</button>
            </>
          }
        >
          <p className="font-body text-body-md text-light-on-surface">Delete <strong>{deleteTarget.original_filename || deleteTarget.filename}</strong>? This also removes its saved analysis history.</p>
          {deleteError && <p className="mt-3 font-body text-body-sm text-light-error" role="alert">{deleteError}</p>}
        </ResumeDialog>
      )}
    </>
  );
}
