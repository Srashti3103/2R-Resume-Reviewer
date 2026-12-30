import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import AuthenticationPage from './AuthenticationPage.jsx';

const auth = vi.hoisted(() => ({ login: vi.fn(), register: vi.fn() }));
vi.mock('../context/AuthContext.jsx', () => ({ useAuth: () => auth, useOptionalAuth: () => null }));

function ReturnDestination() {
  const location = useLocation();
  return <h1 data-testid="return-location">{`${location.pathname}${location.search}${location.hash}`}</h1>;
}

function renderPage(initialEntries = ['/login']) {
  return render(
    <MemoryRouter initialEntries={initialEntries}>
      <Routes>
        <Route path="/login" element={<AuthenticationPage />} />
        <Route path="/dashboard" element={<h1>Dashboard route reached</h1>} />
        <Route path="/settings" element={<ReturnDestination />} />
      </Routes>
    </MemoryRouter>,
  );
}

async function fillLogin(user) {
  await user.type(document.getElementById('login-email'), 'person@example.com');
  await user.type(document.getElementById('login-password'), 'valid-password-1');
}

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

describe('AuthenticationPage API integration', () => {
  it('logs in and navigates to the dashboard after the context succeeds', async () => {
    const user = userEvent.setup();
    auth.login.mockResolvedValue({ id: 1 });
    renderPage();

    await fillLogin(user);
    await user.click(screen.getByRole('button', { name: 'Sign In to SmartHire' }));

    expect(await screen.findByRole('heading', { name: 'Dashboard route reached' })).toBeTruthy();
    expect(auth.login).toHaveBeenCalledWith('person@example.com', 'valid-password-1');
  });

  it('returns to the intended path, query and hash after login', async () => {
    const user = userEvent.setup();
    auth.login.mockResolvedValue({ id: 1 });
    renderPage([{
      pathname: '/login',
      state: { from: { pathname: '/settings', search: '?tab=profile', hash: '#security' } },
    }]);
    await fillLogin(user);
    await user.click(screen.getByRole('button', { name: 'Sign In to SmartHire' }));

    expect((await screen.findByTestId('return-location')).textContent).toBe('/settings?tab=profile#security');
  });

  it('shows the password-updated notice passed through route state', async () => {
    renderPage([{ pathname: '/login', state: { passwordUpdated: true } }]);

    expect((await screen.findByRole('status')).textContent)
      .toBe('Password updated. Sign in again with your new password.');
  });

  it('shows the account-deleted notice passed through route state', async () => {
    renderPage([{ pathname: '/login', state: { accountDeleted: true } }]);

    expect((await screen.findByRole('status')).textContent)
      .toBe('Your account and associated data were deleted.');
  });

  it('shows a safe login failure message and stays on the form', async () => {
    const user = userEvent.setup();
    auth.login.mockRejectedValue(new Error('Invalid email or password'));
    renderPage();

    await fillLogin(user);
    await user.click(screen.getByRole('button', { name: 'Sign In to SmartHire' }));

    expect((await screen.findByRole('alert')).textContent).toBe('Invalid email or password');
    expect(screen.getByRole('heading', { name: 'Welcome back' })).toBeTruthy();
  });

  it('registers without logging in and lets the user know they can sign in', async () => {
    const user = userEvent.setup();
    auth.register.mockResolvedValue({ id: 2 });
    renderPage();
    await user.click(screen.getByRole('tab', { name: 'Sign Up' }));
    await user.type(document.getElementById('signup-name'), 'Riya Sharma');
    await user.type(document.getElementById('signup-email'), 'riya@example.com');
    await user.type(document.getElementById('signup-password'), 'valid-password-2');
    await user.click(screen.getByRole('button', { name: 'Create Free Account' }));

    expect((await screen.findByRole('status')).textContent).toBe('Your account was created. You can now sign in.');
    expect(auth.register).toHaveBeenCalledWith({
      displayName: 'Riya Sharma', email: 'riya@example.com', password: 'valid-password-2',
    });
    expect(auth.login).not.toHaveBeenCalled();
  });

  it('shows registration failures without exposing form secrets', async () => {
    const user = userEvent.setup();
    auth.register.mockRejectedValue(new Error('Unable to create your account. Please try again.'));
    renderPage();
    await user.click(screen.getByRole('tab', { name: 'Sign Up' }));
    await user.type(document.getElementById('signup-name'), 'Riya');
    await user.type(document.getElementById('signup-email'), 'riya@example.com');
    await user.type(document.getElementById('signup-password'), 'sensitive-test-password');
    await user.click(screen.getByRole('button', { name: 'Create Free Account' }));

    expect((await screen.findByRole('alert')).textContent).toBe('Unable to create your account. Please try again.');
    expect(document.body.textContent).not.toContain('sensitive-test-password');
  });

  it('shows loading feedback and prevents a duplicate submit while login is pending', async () => {
    const user = userEvent.setup();
    let resolveLogin;
    auth.login.mockReturnValue(new Promise((resolve) => { resolveLogin = resolve; }));
    renderPage();
    await fillLogin(user);
    const button = screen.getByRole('button', { name: 'Sign In to SmartHire' });
    await user.click(button);

    expect(await screen.findByRole('status')).toBeTruthy();
    expect(button.disabled).toBe(true);
    await user.click(button);
    expect(auth.login).toHaveBeenCalledTimes(1);

    resolveLogin({ id: 1 });
    await screen.findByRole('heading', { name: 'Dashboard route reached' });
  });

  it('keeps the login, signup, reset tabs and password visibility behavior', async () => {
    const user = userEvent.setup();
    renderPage();
    await user.click(screen.getByRole('tab', { name: 'Sign Up' }));
    expect(document.getElementById('panel-signup').hasAttribute('hidden')).toBe(false);
    const password = document.getElementById('signup-password');
    await user.click(document.querySelector('.pw-toggle[data-toggle-pw="signup-password"]'));
    expect(password.type).toBe('text');
    await user.click(screen.getByRole('tab', { name: 'Reset' }));
    expect(document.getElementById('panel-forgot').hasAttribute('hidden')).toBe(false);
    await user.click(screen.getByRole('tab', { name: 'Login' }));
    expect(document.getElementById('panel-login').hasAttribute('hidden')).toBe(false);
  });

  it('validates backend-compatible password and display-name lengths locally', async () => {
    const user = userEvent.setup();
    renderPage();
    await user.click(screen.getByRole('tab', { name: 'Sign Up' }));
    await user.type(document.getElementById('signup-name'), 'Riya');
    await user.type(document.getElementById('signup-email'), 'riya@example.com');
    await user.type(document.getElementById('signup-password'), 'short');
    await user.click(screen.getByRole('button', { name: 'Create Free Account' }));

    await waitFor(() => expect(screen.getByRole('alert').textContent).toContain('between 8 and 128 characters'));
    expect(auth.register).not.toHaveBeenCalled();
    expect(document.getElementById('signup-name').maxLength).toBe(160);
    expect(document.getElementById('signup-password').maxLength).toBe(128);
  });
});
