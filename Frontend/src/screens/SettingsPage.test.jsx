import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { AuthProvider, useAuth } from '../context/AuthContext.jsx';
import AuthenticationPage from './AuthenticationPage.jsx';
import SettingsPage from './SettingsPage.jsx';
import { ApiError } from '../api/client.js';

const authApi = vi.hoisted(() => ({
  deleteCurrentUser: vi.fn(),
  fetchCurrentUser: vi.fn(),
  loginUser: vi.fn(),
  registerUser: vi.fn(),
  updateCurrentPassword: vi.fn(),
  updateCurrentUser: vi.fn(),
}));

vi.mock('../api/auth.js', () => authApi);

const token = 'settings-test-token';
const profile = {
  id: 12,
  email: 'person@example.com',
  display_name: 'Test Person',
  created_at: '2026-01-01T12:00:00',
};

function SettingsHarness() {
  const auth = useAuth();
  return auth.isAuthenticated
    ? <SettingsPage />
    : <button onClick={() => auth.login('person@example.com', 'test-only-password').catch(() => {})}>Load Settings</button>;
}

function renderSettings() {
  const user = userEvent.setup();
  render(
    <MemoryRouter initialEntries={['/settings']}>
      <AuthProvider>
        <Routes>
          <Route path="/settings" element={<SettingsHarness />} />
          <Route path="/login" element={<AuthenticationPage />} />
        </Routes>
      </AuthProvider>
    </MemoryRouter>,
  );
  fireEvent.click(screen.getByRole('button', { name: 'Load Settings' }));
  return user;
}

beforeEach(() => {
  authApi.loginUser.mockResolvedValue({ access_token: token });
  authApi.fetchCurrentUser.mockResolvedValue(profile);
});

afterEach(() => {
  vi.resetAllMocks();
});

describe('Settings profile integration', () => {
  it('shows the actual profile and keeps email and unsupported fields read-only', async () => {
    renderSettings();

    const nameInput = await screen.findByDisplayValue('Test Person');
    expect(screen.getByRole('img', { name: 'Test Person' }).textContent).toBe('TP');
    const emailInput = screen.getByLabelText('Email Address');
    expect(nameInput.value).toBe('Test Person');
    expect(emailInput.value).toBe('person@example.com');
    expect(emailInput.readOnly).toBe(true);
    expect(screen.getByLabelText(/Degree & Graduation Year/).disabled).toBe(true);
    expect(screen.getByLabelText(/Target Role/).disabled).toBe(true);
  });

  it('shows accurate resume storage information without inert privacy controls', async () => {
    renderSettings();
    await screen.findByDisplayValue('Test Person');

    expect(screen.getByRole('heading', { name: 'Resume Storage & Privacy' })).toBeTruthy();
    expect(document.body.textContent).toContain('Uploaded PDF and DOCX files are stored in private backend storage.');
    expect(document.body.textContent).toContain('Extracted resume text is also stored in the database.');
    expect(document.body.textContent).toContain('Resume and analysis records are associated with your authenticated account.');
    expect(document.body.textContent).toContain('initiates cleanup of stored resume files.');
    expect(document.body.textContent).not.toContain('encrypted');
    expect(document.body.textContent).not.toContain('Email analysis summaries');
    expect(document.body.textContent).not.toContain('Exclude resume from AI model training');
    expect(screen.queryAllByRole('checkbox')).toHaveLength(0);
    expect(screen.getByRole('button', { name: 'Save Profile' })).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Update Password' })).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Delete Account' })).toBeTruthy();
  });

  it.each([
    ['', 'Enter a display name before saving.'],
    ['   ', 'Enter a display name before saving.'],
    ['x'.repeat(161), 'Your display name must be 160 characters or fewer.'],
  ])('rejects invalid display name %j without an API request', async (value, expectedMessage) => {
    const user = renderSettings();
    const nameInput = await screen.findByDisplayValue('Test Person');
    fireEvent.change(nameInput, { target: { value } });
    await user.click(screen.getByRole('button', { name: 'Save Profile' }));

    expect((await screen.findByRole('alert')).textContent).toContain(expectedMessage);
    expect(authApi.updateCurrentUser).not.toHaveBeenCalled();
  });

  it('trims and saves the name, showing success only after the API resolves', async () => {
    const user = renderSettings();
    let resolveUpdate;
    authApi.updateCurrentUser.mockImplementation(() => new Promise((resolve) => {
      resolveUpdate = resolve;
    }));
    const nameInput = await screen.findByDisplayValue('Test Person');
    fireEvent.change(nameInput, { target: { value: '  Updated Person  ' } });

    await user.click(screen.getByRole('button', { name: 'Save Profile' }));
    expect(authApi.updateCurrentUser).toHaveBeenCalledWith('Updated Person', token);
    const saveButton = screen.getByRole('button', { name: /Saving/ });
    expect(saveButton.disabled).toBe(true);
    await user.click(saveButton);
    expect(authApi.updateCurrentUser).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole('status')).toBeNull();

    resolveUpdate({ ...profile, display_name: 'Updated Person' });
    expect((await screen.findByRole('status')).textContent).toContain('Profile updated.');
    expect((await screen.findByDisplayValue('Updated Person')).value).toBe('Updated Person');
    expect(screen.getByRole('img', { name: 'Updated Person' }).textContent).toBe('UP');
  });

  it('shows safe API/network errors and allows a successful retry', async () => {
    const user = renderSettings();
    authApi.updateCurrentUser
      .mockRejectedValueOnce(new ApiError(0, 'Could not connect to SmartHire. Please try again.', 'NETWORK_ERROR'))
      .mockResolvedValueOnce({ ...profile, display_name: 'Retry Person' });
    const nameInput = await screen.findByDisplayValue('Test Person');
    fireEvent.change(nameInput, { target: { value: 'Retry Person' } });

    await user.click(screen.getByRole('button', { name: 'Save Profile' }));
    expect((await screen.findByRole('alert')).textContent).toContain('Could not connect to SmartHire. Please try again.');
    await user.click(screen.getByRole('button', { name: 'Save Profile' }));
    expect((await screen.findByRole('status')).textContent).toContain('Profile updated.');
    expect(authApi.updateCurrentUser).toHaveBeenCalledTimes(2);
  });

  it('does not connect password or account deletion controls to profile updates', async () => {
    const user = renderSettings();
    await screen.findByDisplayValue('Test Person');

    await user.click(screen.getByRole('button', { name: 'Update Password' }));
    expect(authApi.updateCurrentUser).not.toHaveBeenCalled();
    await user.click(screen.getByRole('button', { name: 'Delete Account' }));
    expect(screen.getByRole('dialog')).toBeTruthy();
    expect(authApi.updateCurrentUser).not.toHaveBeenCalled();
  });

  it.each([
    ['', 'NewPassword123', 'Enter both your current and new passwords.'],
    ['CurrentPassword123', '', 'Enter both your current and new passwords.'],
    ['CurrentPassword123', 'short', 'between 8 and 128 characters'],
    ['CurrentPassword123', 'x'.repeat(129), 'between 8 and 128 characters'],
    ['SamePassword123', 'SamePassword123', 'must differ from your current password'],
  ])('validates password inputs without changing their characters', async (current, next, message) => {
    const user = renderSettings();
    await screen.findByDisplayValue('Test Person');
    const currentInput = document.getElementById('current-password');
    const newInput = document.getElementById('new-password');
    fireEvent.change(currentInput, { target: { value: current } });
    fireEvent.change(newInput, { target: { value: next } });

    await user.click(screen.getByRole('button', { name: 'Update Password' }));

    expect((await screen.findByRole('alert')).textContent).toContain(message);
    expect(authApi.updateCurrentPassword).not.toHaveBeenCalled();
    expect(currentInput.value).toBe(current);
    expect(newInput.value).toBe(next);
  });

  it('disables duplicate password submissions and redirects with a success notice after 204', async () => {
    const user = renderSettings();
    let resolveUpdate;
    authApi.updateCurrentPassword.mockImplementation(() => new Promise((resolve) => {
      resolveUpdate = resolve;
    }));
    await screen.findByDisplayValue('Test Person');
    const currentInput = document.getElementById('current-password');
    const newInput = document.getElementById('new-password');
    fireEvent.change(currentInput, { target: { value: ' current 123 ' } });
    fireEvent.change(newInput, { target: { value: 'new pass 123' } });

    await user.click(screen.getByRole('button', { name: 'Update Password' }));
    const pendingButton = screen.getByRole('button', { name: /Updating/ });
    expect(pendingButton.disabled).toBe(true);
    expect(authApi.updateCurrentPassword).toHaveBeenCalledWith(
      ' current 123 ', 'new pass 123', token,
    );
    await user.click(pendingButton);
    expect(authApi.updateCurrentPassword).toHaveBeenCalledTimes(1);

    resolveUpdate(undefined);
    expect((await screen.findByRole('status')).textContent)
      .toContain('Password updated. Sign in again with your new password.');
    expect(currentInput.value).toBe('');
    expect(newInput.value).toBe('');
    expect(screen.getByRole('heading', { name: 'Welcome back' })).toBeTruthy();
  });

  it('shows incorrect-password errors and allows retry without clearing the session', async () => {
    const user = renderSettings();
    authApi.updateCurrentPassword
      .mockRejectedValueOnce(new ApiError(400, 'Request could not be completed.'))
      .mockResolvedValueOnce(undefined);
    await screen.findByDisplayValue('Test Person');
    fireEvent.change(document.getElementById('current-password'), { target: { value: 'wrong-password' } });
    fireEvent.change(document.getElementById('new-password'), { target: { value: 'new-password-123' } });

    await user.click(screen.getByRole('button', { name: 'Update Password' }));
    expect((await screen.findByRole('alert')).textContent).toBe('Current password is incorrect.');
    expect(screen.getByLabelText('Full Name')).toBeTruthy();

    fireEvent.change(document.getElementById('current-password'), { target: { value: 'right-password' } });
    await user.click(screen.getByRole('button', { name: 'Update Password' }));
    expect((await screen.findByRole('status')).textContent).toContain('Password updated.');
    expect(authApi.updateCurrentPassword).toHaveBeenCalledTimes(2);
  });

  it('shows safe network/server errors and preserves the form for retry', async () => {
    const user = renderSettings();
    authApi.updateCurrentPassword
      .mockRejectedValueOnce(new ApiError(0, 'Could not connect to SmartHire. Please try again.', 'NETWORK_ERROR'))
      .mockRejectedValueOnce(new ApiError(500, 'The server could not complete the request. Please try again.'))
      .mockResolvedValueOnce(undefined);
    await screen.findByDisplayValue('Test Person');
    fireEvent.change(document.getElementById('current-password'), { target: { value: 'current-password' } });
    fireEvent.change(document.getElementById('new-password'), { target: { value: 'new-password-123' } });

    await user.click(screen.getByRole('button', { name: 'Update Password' }));
    expect((await screen.findByRole('alert')).textContent).toContain('Could not connect');
    await user.click(screen.getByRole('button', { name: 'Update Password' }));
    expect((await screen.findByRole('alert')).textContent).toContain('server could not complete');
    await user.click(screen.getByRole('button', { name: 'Update Password' }));
    expect((await screen.findByRole('status')).textContent).toContain('Password updated.');
    expect(authApi.updateCurrentPassword).toHaveBeenCalledTimes(3);
  });

  it('requires password confirmation and a separate final confirmation before deleting', async () => {
    const user = renderSettings();
    let resolveDelete;
    authApi.deleteCurrentUser.mockImplementation(() => new Promise((resolve) => {
      resolveDelete = resolve;
    }));
    await screen.findByDisplayValue('Test Person');
    await user.click(screen.getByRole('button', { name: 'Delete Account' }));

    expect(screen.getByRole('dialog')).toBeTruthy();
    const passwordInput = screen.getByLabelText('Current Password', { selector: '#delete-account-password' });
    expect(authApi.deleteCurrentUser).not.toHaveBeenCalled();
    await user.click(screen.getByRole('button', { name: 'Permanently Delete Account' }));
    expect((await screen.findByRole('alert')).textContent).toBe('Enter your current password to continue.');
    expect(authApi.deleteCurrentUser).not.toHaveBeenCalled();

    fireEvent.change(passwordInput, { target: { value: ' current password ' } });
    expect(authApi.deleteCurrentUser).not.toHaveBeenCalled();
    await user.click(screen.getByRole('button', { name: 'Permanently Delete Account' }));
    const pendingButton = screen.getByRole('button', { name: /Deleting/ });
    expect(pendingButton.disabled).toBe(true);
    expect(authApi.deleteCurrentUser).toHaveBeenCalledWith(' current password ', token);
    await user.click(pendingButton);
    expect(authApi.deleteCurrentUser).toHaveBeenCalledTimes(1);

    resolveDelete(undefined);
    expect((await screen.findByRole('status')).textContent)
      .toBe('Your account and associated data were deleted.');
    expect(passwordInput.value).toBe('');
    expect(screen.getByRole('heading', { name: 'Welcome back' })).toBeTruthy();
  });

  it('shows an incorrect-password error and allows retry without logging out', async () => {
    const user = renderSettings();
    authApi.deleteCurrentUser
      .mockRejectedValueOnce(new ApiError(400, 'Request could not be completed.'))
      .mockResolvedValueOnce(undefined);
    await screen.findByDisplayValue('Test Person');
    await user.click(screen.getByRole('button', { name: 'Delete Account' }));
    const passwordInput = screen.getByLabelText('Current Password', { selector: '#delete-account-password' });
    fireEvent.change(passwordInput, { target: { value: 'wrong password' } });
    await user.click(screen.getByRole('button', { name: 'Permanently Delete Account' }));

    expect((await screen.findByRole('alert')).textContent).toBe('Current password is incorrect.');
    expect(passwordInput.value).toBe('');
    expect(screen.getByLabelText('Full Name')).toBeTruthy();

    fireEvent.change(passwordInput, { target: { value: 'correct password' } });
    await user.click(screen.getByRole('button', { name: 'Permanently Delete Account' }));
    expect((await screen.findByRole('status')).textContent)
      .toBe('Your account and associated data were deleted.');
  });

  it('handles invalid requests and uncertain network/server outcomes with safe retry feedback', async () => {
    const user = renderSettings();
    authApi.deleteCurrentUser
      .mockRejectedValueOnce(new ApiError(422, 'Please check the submitted information.'))
      .mockRejectedValueOnce(new ApiError(0, 'Could not connect to SmartHire. Please try again.', 'NETWORK_ERROR'))
      .mockRejectedValueOnce(new ApiError(500, 'The server could not complete the request. Please try again.'));
    await screen.findByDisplayValue('Test Person');
    await user.click(screen.getByRole('button', { name: 'Delete Account' }));
    const passwordInput = screen.getByLabelText('Current Password', { selector: '#delete-account-password' });
    fireEvent.change(passwordInput, { target: { value: 'valid current password' } });

    await user.click(screen.getByRole('button', { name: 'Permanently Delete Account' }));
    expect((await screen.findByRole('alert')).textContent).toContain('request was rejected');
    expect(screen.getByLabelText('Full Name')).toBeTruthy();

    await user.click(screen.getByRole('button', { name: 'Permanently Delete Account' }));
    expect((await screen.findByRole('alert')).textContent).toContain('could not confirm whether account deletion finished');
    expect(screen.getByLabelText('Full Name')).toBeTruthy();

    await user.click(screen.getByRole('button', { name: 'Permanently Delete Account' }));
    expect((await screen.findByRole('alert')).textContent).toContain('could not confirm whether account deletion finished');
    expect(authApi.deleteCurrentUser).toHaveBeenCalledTimes(3);
  });

  it('clears the deletion password when the dialog is cancelled', async () => {
    const user = renderSettings();
    await screen.findByDisplayValue('Test Person');
    await user.click(screen.getByRole('button', { name: 'Delete Account' }));
    const passwordInput = screen.getByLabelText('Current Password', { selector: '#delete-account-password' });
    fireEvent.change(passwordInput, { target: { value: 'sensitive-password' } });
    await user.click(screen.getByRole('button', { name: 'Cancel' }));

    expect(passwordInput.value).toBe('');
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(authApi.deleteCurrentUser).not.toHaveBeenCalled();
  });
});
