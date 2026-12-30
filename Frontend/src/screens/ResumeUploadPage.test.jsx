import { afterEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor, cleanup } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { ApiError } from '../api/client.js';
import { uploadResume } from '../api/resumes.js';
import { useAuth } from '../context/AuthContext.jsx';
import ResumeUploadPage from './ResumeUploadPage.jsx';
import { createAnalysis } from '../api/analyses.js';

vi.mock('../api/resumes.js', () => ({
  uploadResume: vi.fn(),
  getResumes: vi.fn(),
  getResume: vi.fn(),
  deleteResume: vi.fn(),
}));
vi.mock('../context/AuthContext.jsx', () => ({ useAuth: vi.fn(), useOptionalAuth: () => null }));
vi.mock('../api/analyses.js', () => ({ createAnalysis: vi.fn() }));

function renderPage() {
  useAuth.mockReturnValue({ accessToken: 'resume-test-token' });
  return render(
    <MemoryRouter initialEntries={['/upload-resume']}>
      <Routes>
        <Route path="/upload-resume" element={<ResumeUploadPage />} />
        <Route path="/job-description" element={<h1>Job matching destination</h1>} />
      </Routes>
    </MemoryRouter>,
  );
}

function selectFile(file) {
  const input = document.getElementById('resume-file-input');
  fireEvent.change(input, { target: { files: [file] } });
}

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

describe('ResumeUploadPage', () => {
  it.each([
    ['PDF', 'resume.pdf', 'application/pdf'],
    ['DOCX', 'resume.docx', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'],
  ])('uploads a valid %s resume and shows success', async (_kind, filename, type) => {
    const user = userEvent.setup();
    uploadResume.mockResolvedValue({ filename });
    renderPage();
    selectFile(new File(['resume bytes'], filename, { type }));
    await user.click(screen.getByRole('button', { name: /Upload & Continue/ }));

    expect((await screen.findByText(`${filename} was uploaded successfully.`)).textContent).toContain('uploaded successfully');
    expect(screen.getByRole('link', { name: 'View My Resumes' }).getAttribute('href')).toBe('/resumes');
    expect(screen.getByRole('link', { name: 'Continue to Job Matching' }).getAttribute('href')).toBe('/job-description');
    expect(uploadResume).toHaveBeenCalledWith(expect.any(File), 'resume-test-token');
  });

  it('navigates to job matching after upload without creating an analysis', async () => {
    const user = userEvent.setup();
    uploadResume.mockResolvedValue({ filename: 'resume.pdf' });
    renderPage();
    selectFile(new File(['resume bytes'], 'resume.pdf', { type: 'application/pdf' }));
    await user.click(screen.getByRole('button', { name: /Upload & Continue/ }));
    await screen.findByRole('link', { name: 'Continue to Job Matching' });

    await user.click(screen.getByRole('link', { name: 'Continue to Job Matching' }));
    expect(await screen.findByRole('heading', { name: 'Job matching destination' })).toBeTruthy();
    expect(uploadResume).toHaveBeenCalledTimes(1);
    expect(createAnalysis).not.toHaveBeenCalled();
  });

  it('rejects an unsupported file type before making an API request', async () => {
    renderPage();
    selectFile(new File(['image'], 'resume.png', { type: 'image/png' }));
    expect((await screen.findByRole('alert')).textContent).toContain('Choose a PDF or DOCX');
    expect(screen.getByRole('button', { name: /Upload & Continue/ }).disabled).toBe(true);
    expect(uploadResume).not.toHaveBeenCalled();
  });

  it('rejects a file larger than 10 MB before upload', async () => {
    renderPage();
    const file = new File(['x'], 'large.pdf', { type: 'application/pdf' });
    Object.defineProperty(file, 'size', { value: 10 * 1024 * 1024 + 1 });
    selectFile(file);
    expect((await screen.findByRole('alert')).textContent).toContain('10 MB');
    expect(uploadResume).not.toHaveBeenCalled();
  });

  it('shows an API validation or upload error safely', async () => {
    const user = userEvent.setup();
    uploadResume.mockRejectedValue(new ApiError(422, 'Please check the submitted information.'));
    renderPage();
    selectFile(new File(['resume'], 'resume.pdf', { type: 'application/pdf' }));
    await user.click(screen.getByRole('button', { name: /Upload & Continue/ }));
    expect((await screen.findByRole('alert')).textContent).toContain('SmartHire could not read this file');
    expect(screen.queryByText('private')).toBeNull();
  });

  it('uses clear messages for 413, 415 and expired authentication errors', async () => {
    const user = userEvent.setup();
    renderPage();
    const file = new File(['resume'], 'resume.pdf', { type: 'application/pdf' });
    selectFile(file);
    uploadResume.mockRejectedValueOnce(new ApiError(413, 'The selected upload is too large.'));
    await user.click(screen.getByRole('button', { name: /Upload & Continue/ }));
    expect((await screen.findByRole('alert')).textContent).toContain('exceeds the 10 MB upload limit');

    uploadResume.mockRejectedValueOnce(new ApiError(415, 'The request could not be completed.'));
    await user.click(screen.getByRole('button', { name: /Upload & Continue/ }));
    expect((await screen.findByRole('alert')).textContent).toContain('could not read this file');

    uploadResume.mockRejectedValueOnce(new ApiError(401, 'Authentication failed.'));
    await user.click(screen.getByRole('button', { name: /Upload & Continue/ }));
    expect((await screen.findByRole('alert')).textContent).toContain('session has expired');
  });

  it('shows loading state and prevents duplicate submissions', async () => {
    const user = userEvent.setup();
    let resolveUpload;
    uploadResume.mockReturnValue(new Promise((resolve) => { resolveUpload = resolve; }));
    renderPage();
    selectFile(new File(['resume'], 'resume.pdf', { type: 'application/pdf' }));
    const button = screen.getByRole('button', { name: /Upload & Continue/ });
    await user.click(button);
    expect(screen.getByRole('button', { name: /Uploading/ }).disabled).toBe(true);
    await user.click(screen.getByRole('button', { name: /Uploading/ }));
    expect(uploadResume).toHaveBeenCalledTimes(1);
    resolveUpload({ filename: 'resume.pdf' });
    await waitFor(() => expect(document.body.textContent).toContain('uploaded successfully'));
  });
});
