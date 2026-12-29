import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import JobDescriptionPage from './JobDescriptionPage.jsx';
import { ApiError } from '../api/client.js';

const api = vi.hoisted(() => ({
  createJobDescription: vi.fn(),
  deleteJobDescription: vi.fn(),
  getJobDescription: vi.fn(),
  getJobDescriptions: vi.fn(),
  getResumes: vi.fn(),
}));

vi.mock('../api/jobDescriptions.js', () => ({
  createJobDescription: api.createJobDescription,
  deleteJobDescription: api.deleteJobDescription,
  getJobDescription: api.getJobDescription,
  getJobDescriptions: api.getJobDescriptions,
}));
vi.mock('../api/resumes.js', () => ({ getResumes: api.getResumes }));
vi.mock('../context/AuthContext.jsx', () => ({ useAuth: () => ({ accessToken: 'memory-token' }) }));

const savedJob = { id: 11, title: 'Platform Engineer', company: 'Northwind', description: 'Build APIs.', created_at: '2026-01-01T00:00:00Z' };
const savedResume = { id: 5, original_filename: 'resume.pdf', created_at: '2026-02-01T00:00:00Z' };

function renderPage() {
  function LocationProbe() {
    const location = useLocation();
    return <output data-testid="navigation-state">{JSON.stringify(location.state)}</output>;
  }
  return render(<MemoryRouter initialEntries={['/job-description']}><Routes><Route path="/job-description" element={<JobDescriptionPage />} /><Route path="/analysis/loading" element={<LocationProbe />} /></Routes></MemoryRouter>);
}

async function enterValidJob(user, company = 'Acme') {
  await user.type(document.querySelector('#job-title'), 'QA Engineer');
  if (company) await user.type(document.querySelector('#company-name'), company);
  await user.type(document.querySelector('#job-description'), 'Build reliable software.');
}

describe('JobDescriptionPage', () => {
  beforeEach(() => {
    api.createJobDescription.mockReset().mockResolvedValue({ ...savedJob, id: 12 });
    api.deleteJobDescription.mockReset().mockResolvedValue(undefined);
    api.getJobDescription.mockReset().mockResolvedValue(savedJob);
    api.getJobDescriptions.mockReset().mockResolvedValue([]);
    api.getResumes.mockReset().mockResolvedValue([]);
  });

  it('loads job descriptions and resume metadata with the in-memory token', async () => {
    api.getJobDescriptions.mockResolvedValue([savedJob]);
    api.getResumes.mockResolvedValue([savedResume]);
    renderPage();
    expect(await screen.findByText('Platform Engineer')).toBeTruthy();
    expect(screen.getByRole('option', { name: /resume.pdf/ })).toBeTruthy();
    expect(api.getJobDescriptions).toHaveBeenCalledWith('memory-token', 20, 0);
    expect(api.getResumes).toHaveBeenCalledWith('memory-token', 20, 0);
  });

  it('shows empty job and resume states', async () => {
    renderPage();
    expect(await screen.findByText('No saved job descriptions yet.')).toBeTruthy();
    expect(screen.getByText(/No uploaded resumes yet/)).toBeTruthy();
    expect(screen.getByRole('link', { name: 'Upload a resume' }).getAttribute('href')).toBe('/upload-resume');
  });

  it('submits trimmed backend field names, refreshes the list, and keeps resume selection passive', async () => {
    const user = userEvent.setup();
    api.getJobDescriptions.mockResolvedValueOnce([]).mockResolvedValueOnce([{ ...savedJob, title: 'QA Engineer' }]);
    api.getResumes.mockResolvedValue([savedResume]);
    renderPage();
    await screen.findByRole('option', { name: /resume.pdf/ });
    await user.selectOptions(screen.getByRole('combobox', { name: 'Select a resume' }), '5');
    await enterValidJob(user, ' Acme ');
    await user.click(screen.getByRole('button', { name: 'Save Job Description' }));
    expect(await screen.findByText(/No analysis was started/)).toBeTruthy();
    expect(api.createJobDescription).toHaveBeenCalledWith({ title: 'QA Engineer', description: 'Build reliable software.', company: 'Acme' }, 'memory-token');
    expect(api.getJobDescriptions).toHaveBeenCalledTimes(2);
    expect(api.getJobDescriptions).toHaveBeenLastCalledWith('memory-token', 20, 0);
    expect(api.getJobDescription).not.toHaveBeenCalled();
  });

  it('requires both selections and passes their numeric IDs to the loading route', async () => {
    const user = userEvent.setup();
    api.getJobDescriptions.mockResolvedValue([savedJob]);
    api.getResumes.mockResolvedValue([savedResume]);
    renderPage();
    const start = await screen.findByRole('button', { name: 'Start Analysis' });
    expect(start.disabled).toBe(true);
    await user.selectOptions(screen.getByRole('combobox', { name: 'Select a resume' }), '5');
    expect(start.disabled).toBe(true);
    await user.click(screen.getByRole('radio', { name: 'Select Platform Engineer for analysis' }));
    expect(start.disabled).toBe(false);
    await user.click(start);
    expect(screen.getByTestId('navigation-state').textContent).toBe(JSON.stringify({ resumeId: 5, jobDescriptionId: 11 }));
    expect(api.createJobDescription).not.toHaveBeenCalled();
  });

  it('allows an optional company and validates required fields and maximum lengths', async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByText('No saved job descriptions yet.');
    await user.type(document.querySelector('#job-title'), '   ');
    await user.type(document.querySelector('#job-description'), 'Description');
    await user.click(screen.getByRole('button', { name: 'Save Job Description' }));
    expect((await screen.findByRole('alert')).textContent).toContain('Enter a title');
    expect(api.createJobDescription).not.toHaveBeenCalled();

    await user.clear(document.querySelector('#job-title'));
    await user.type(document.querySelector('#job-title'), 'QA');
    await user.click(screen.getByRole('button', { name: 'Save Job Description' }));
    await waitFor(() => expect(api.createJobDescription).toHaveBeenCalledWith({ title: 'QA', description: 'Description' }, 'memory-token'));
  });

  it('rejects titles and descriptions that exceed backend length limits', async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByText('No saved job descriptions yet.');
    const title = document.querySelector('#job-title');
    const description = document.querySelector('#job-description');
    fireEvent.input(title, { target: { value: 'T'.repeat(201) } });
    fireEvent.input(description, { target: { value: 'D'.repeat(50001) } });
    await user.click(screen.getByRole('button', { name: 'Save Job Description' }));
    expect((await screen.findByRole('alert')).textContent).toContain('1–200 characters');
    expect(api.createJobDescription).not.toHaveBeenCalled();
  });

  it('prevents duplicate submission while create is pending', async () => {
    const user = userEvent.setup();
    let finish;
    api.createJobDescription.mockReturnValue(new Promise((resolve) => { finish = resolve; }));
    renderPage();
    await screen.findByText('No saved job descriptions yet.');
    await enterValidJob(user);
    const submit = screen.getByRole('button', { name: 'Save Job Description' });
    await user.click(submit);
    await screen.findByText('Saving job description…');
    expect(submit.disabled).toBe(true);
    expect(api.createJobDescription).toHaveBeenCalledTimes(1);
    finish(savedJob);
  });

  it('shows creation errors and preserves form values', async () => {
    const user = userEvent.setup();
    api.createJobDescription.mockRejectedValue(new ApiError(422, 'Please check the submitted information.'));
    renderPage();
    await screen.findByText('No saved job descriptions yet.');
    await enterValidJob(user);
    await user.click(screen.getByRole('button', { name: 'Save Job Description' }));
    expect((await screen.findByRole('alert')).textContent).toContain('Please check the submitted information.');
    expect(document.querySelector('#job-title').value).toBe('QA Engineer');
    expect(document.querySelector('#job-description').value).toBe('Build reliable software.');
  });

  it('loads a requested job detail and safely renders the full description', async () => {
    const user = userEvent.setup();
    api.getJobDescriptions.mockResolvedValue([savedJob]);
    renderPage();
    await user.click(await screen.findByRole('button', { name: 'View' }));
    expect(await screen.findByRole('dialog', { name: 'Platform Engineer' })).toBeTruthy();
    expect(screen.getByText('Build APIs.')).toBeTruthy();
    expect(api.getJobDescription).toHaveBeenCalledWith(11, 'memory-token');
  });

  it('handles missing or foreign job detail as a safe 404', async () => {
    const user = userEvent.setup();
    api.getJobDescriptions.mockResolvedValue([savedJob]);
    api.getJobDescription.mockRejectedValue(new ApiError(404, 'The requested item could not be found.'));
    renderPage();
    await user.click(await screen.findByRole('button', { name: 'View' }));
    expect((await screen.findByRole('alertdialog', { name: 'Job description unavailable' })).textContent).toContain('This saved job description is no longer available.');
  });

  it('confirms deletion, refreshes on success, and leaves the dialog open on failure', async () => {
    const user = userEvent.setup();
    api.getJobDescriptions.mockResolvedValue([savedJob]);
    api.deleteJobDescription.mockRejectedValue(new ApiError(404, 'The requested item could not be found.'));
    renderPage();
    await user.click(await screen.findByRole('button', { name: 'Delete' }));
    expect(screen.getByRole('alertdialog', { name: 'Delete job description?' })).toBeTruthy();
    await user.click(within(screen.getByRole('alertdialog', { name: 'Delete job description?' })).getByRole('button', { name: 'Delete', exact: true }));
    expect((await screen.findByRole('alert')).textContent).toContain('This saved job description is no longer available.');
    await user.click(within(screen.getByRole('alertdialog', { name: 'Delete job description?' })).getByRole('button', { name: 'Cancel' }));
    api.deleteJobDescription.mockResolvedValue(undefined);
    api.getJobDescriptions.mockResolvedValue([]);
    await user.click(screen.getByRole('button', { name: 'Delete' }));
    await user.click(within(screen.getByRole('alertdialog', { name: 'Delete job description?' })).getByRole('button', { name: 'Delete', exact: true }));
    await waitFor(() => expect(api.deleteJobDescription).toHaveBeenCalledWith(11, 'memory-token'));
    await waitFor(() => expect(screen.getByText('No saved job descriptions yet.')).toBeTruthy());
  });

  it('paginates saved job descriptions', async () => {
    const user = userEvent.setup();
    api.getJobDescriptions.mockResolvedValueOnce(Array.from({ length: 20 }, (_, index) => ({ ...savedJob, id: index + 1 }))).mockResolvedValueOnce([]);
    renderPage();
    await screen.findByText('Page 1');
    await user.click(screen.getByRole('button', { name: 'Next' }));
    await waitFor(() => expect(api.getJobDescriptions).toHaveBeenLastCalledWith('memory-token', 20, 20));
    expect(await screen.findByText('No saved job descriptions yet.')).toBeTruthy();
  });

  it('shows initial loading and safely reports authentication errors', async () => {
    api.getJobDescriptions.mockRejectedValue(new ApiError(401, 'Authentication failed. Check your credentials or sign in again.'));
    api.getResumes.mockRejectedValue(new ApiError(401, 'Authentication failed. Check your credentials or sign in again.'));
    renderPage();
    expect(screen.getAllByRole('status').length).toBeGreaterThan(0);
    expect(await screen.findAllByRole('alert')).toHaveLength(2);
    expect(screen.getAllByText('Your session has expired. Please sign in again.')).toHaveLength(2);
  });
});
