import { afterEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor, cleanup } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { ApiError } from '../api/client.js';
import { deleteResume, getResume, getResumes } from '../api/resumes.js';
import { useAuth } from '../context/AuthContext.jsx';
import MyResumesPage from './MyResumesPage.jsx';

vi.mock('../api/resumes.js', () => ({
  uploadResume: vi.fn(),
  getResumes: vi.fn(),
  getResume: vi.fn(),
  deleteResume: vi.fn(),
}));
vi.mock('../context/AuthContext.jsx', () => ({ useAuth: vi.fn(), useOptionalAuth: () => null }));

const resume = {
  id: 27,
  original_filename: 'engineer-resume.pdf',
  media_type: 'application/pdf',
  file_size_bytes: 2048,
  created_at: '2026-04-05T00:00:00Z',
};

function renderPage() {
  useAuth.mockReturnValue({ accessToken: 'resume-test-token' });
  return render(<MemoryRouter><MyResumesPage /></MemoryRouter>);
}

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

describe('MyResumesPage', () => {
  it('loads and displays real resume metadata without private fields', async () => {
    getResumes.mockResolvedValue([resume]);
    renderPage();

    expect(await screen.findByRole('heading', { name: 'engineer-resume.pdf' })).toBeTruthy();
    expect(screen.getByText(/Uploaded/)).toBeTruthy();
    expect(screen.getByText(/2 KB/)).toBeTruthy();
    expect(screen.queryByText(/extracted_text|storage_key/)).toBeNull();
    expect(getResumes).toHaveBeenCalledWith('resume-test-token', 20, 0);
  });

  it('shows a loading state while the list request is pending', () => {
    getResumes.mockReturnValue(new Promise(() => {}));
    renderPage();
    expect(screen.getByRole('status').textContent).toContain('Loading your resumes');
  });

  it('shows the designed empty state when no resumes exist', async () => {
    getResumes.mockResolvedValue([]);
    renderPage();
    expect(await screen.findByRole('heading', { name: 'No resumes uploaded yet' })).toBeTruthy();
  });

  it('shows a safe list error and supports retry', async () => {
    const user = userEvent.setup();
    getResumes.mockRejectedValueOnce(new ApiError(401, 'Authentication failed.'))
      .mockResolvedValueOnce([resume]);
    renderPage();
    expect((await screen.findByRole('alert')).textContent).toContain('session has expired');
    await user.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByRole('heading', { name: 'engineer-resume.pdf' })).toBeTruthy();
  });

  it('loads the next page when requested', async () => {
    const user = userEvent.setup();
    getResumes.mockResolvedValueOnce(Array.from({ length: 20 }, (_, index) => ({
      ...resume,
      id: index + 1,
      original_filename: `resume-${index + 1}.pdf`,
    }))).mockResolvedValueOnce([]);
    renderPage();

    await user.click(await screen.findByRole('button', { name: 'Next' }));
    await waitFor(() => expect(getResumes).toHaveBeenLastCalledWith('resume-test-token', 20, 20));
    expect(await screen.findByRole('heading', { name: 'No resumes uploaded yet' })).toBeTruthy();
  });

  it('fetches and displays safe metadata in the view dialog', async () => {
    const user = userEvent.setup();
    getResumes.mockResolvedValue([resume]);
    getResume.mockResolvedValue(resume);
    renderPage();
    await user.click(await screen.findByRole('button', { name: 'View Details' }));

    expect(await screen.findByRole('dialog')).toBeTruthy();
    expect(screen.getByText('application/pdf')).toBeTruthy();
    expect(screen.getByText('2 KB')).toBeTruthy();
    expect(getResume).toHaveBeenCalledWith('27', 'resume-test-token');
    expect(screen.queryByText(/extracted_text|storage_key/)).toBeNull();
  });

  it('shows a safe detail retrieval error', async () => {
    const user = userEvent.setup();
    getResumes.mockResolvedValue([resume]);
    getResume.mockRejectedValue(new ApiError(404, 'The requested item could not be found.'));
    renderPage();
    await user.click(await screen.findByRole('button', { name: 'View Details' }));
    expect((await screen.findByRole('alert')).textContent).toContain('could not be found');
    expect(screen.getByRole('dialog')).toBeTruthy();
  });

  it('confirms before deleting, then refreshes the list on success', async () => {
    const user = userEvent.setup();
    getResumes.mockResolvedValueOnce([resume]).mockResolvedValueOnce([]);
    deleteResume.mockResolvedValue(undefined);
    renderPage();
    await user.click(await screen.findByRole('button', { name: /Delete/ }));
    expect(screen.getByRole('dialog')).toBeTruthy();
    expect(screen.getByRole('dialog').textContent).toContain('Delete engineer-resume.pdf?');
    expect(deleteResume).not.toHaveBeenCalled();

    await user.click(screen.getByRole('button', { name: 'Delete resume' }));
    await waitFor(() => expect(deleteResume).toHaveBeenCalledWith(27, 'resume-test-token'));
    expect(await screen.findByRole('heading', { name: 'No resumes uploaded yet' })).toBeTruthy();
    expect(getResumes).toHaveBeenCalledTimes(2);
  });

  it('keeps the confirmation open and shows a safe error when deletion fails', async () => {
    const user = userEvent.setup();
    getResumes.mockResolvedValue([resume]);
    deleteResume.mockRejectedValue(new ApiError(404, 'The requested item could not be found.'));
    renderPage();
    await user.click(await screen.findByRole('button', { name: /Delete/ }));
    await user.click(screen.getByRole('button', { name: 'Delete resume' }));

    expect((await screen.findByRole('alert')).textContent).toContain('may already have been removed');
    expect(screen.getByRole('dialog')).toBeTruthy();
  });

  it('does not fetch a resume list without an access token', async () => {
    useAuth.mockReturnValue({ accessToken: null });
    render(<MemoryRouter><MyResumesPage /></MemoryRouter>);
    expect((await screen.findByRole('alert')).textContent).toContain('session has expired');
    expect(getResumes).not.toHaveBeenCalled();
  });
});
