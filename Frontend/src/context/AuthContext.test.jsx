import { afterEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { useState } from 'react';
import { AuthProvider, useAuth } from './AuthContext.jsx';
import { ApiError } from '../api/client.js';

const authApi = vi.hoisted(() => ({
  fetchCurrentUser: vi.fn(),
  loginUser: vi.fn(),
  registerUser: vi.fn(),
}));

vi.mock('../api/auth.js', () => authApi);

const testToken = 'context-test-token-never-rendered';
const testProfile = {
  id: 37,
  email: 'person@example.com',
  display_name: 'Test Person',
  created_at: '2026-01-01T12:00:00',
  password_hash: 'must-not-enter-context-user',
};

function AuthProbe() {
  const auth = useAuth();
  return (
    <>
      <span data-testid="authenticated">{String(auth.isAuthenticated)}</span>
      <span data-testid="loading">{String(auth.isLoading)}</span>
      <span data-testid="user">{auth.user?.email ?? 'none'}</span>
      <span data-testid="token-in-memory">{String(Boolean(auth.accessToken))}</span>
      <button onClick={() => auth.login('person@example.com', 'test-only-password').catch(() => {})}>
        Login
      </button>
      <button onClick={() => auth.register({ email: 'new@example.com' }).catch(() => {})}>
        Register
      </button>
      <button onClick={() => auth.loadCurrentUser().catch(() => {})}>Reload profile</button>
      <button onClick={auth.logout}>Logout</button>
    </>
  );
}

function renderAuth() {
  return render(<AuthProvider><AuthProbe /></AuthProvider>);
}

afterEach(() => {
  vi.clearAllMocks();
});

describe('AuthContext', () => {
  it('starts unauthenticated without reading browser storage', () => {
    renderAuth();

    expect(screen.getByTestId('authenticated').textContent).toBe('false');
    expect(screen.getByTestId('user').textContent).toBe('none');
    expect(screen.getByTestId('token-in-memory').textContent).toBe('false');
    expect(localStorage.length).toBe(0);
    expect(sessionStorage.length).toBe(0);
  });

  it('sets token and user only after login and profile retrieval succeed', async () => {
    authApi.loginUser.mockResolvedValue({ access_token: testToken });
    authApi.fetchCurrentUser.mockResolvedValue(testProfile);
    renderAuth();

    fireEvent.click(screen.getByRole('button', { name: 'Login' }));

    await waitFor(() => {
      expect(screen.getByTestId('authenticated').textContent).toBe('true');
      expect(screen.getByTestId('user').textContent).toBe(testProfile.email);
    });
    expect(authApi.loginUser).toHaveBeenCalledWith({
      email: 'person@example.com',
      password: 'test-only-password',
    });
    expect(authApi.fetchCurrentUser).toHaveBeenCalledWith(testToken);
    expect(screen.getByTestId('token-in-memory').textContent).toBe('true');
    expect(document.body.textContent).not.toContain(testToken);
    expect(screen.getByTestId('user').textContent).not.toContain('password_hash');
    expect(localStorage.length).toBe(0);
    expect(sessionStorage.length).toBe(0);
  });

  it('does not authenticate if profile retrieval fails after login', async () => {
    authApi.loginUser.mockResolvedValue({ access_token: testToken });
    authApi.fetchCurrentUser.mockRejectedValue(new ApiError(401, 'Authentication failed.'));
    renderAuth();

    fireEvent.click(screen.getByRole('button', { name: 'Login' }));

    await waitFor(() => {
      expect(screen.getByTestId('loading').textContent).toBe('false');
    });
    expect(screen.getByTestId('authenticated').textContent).toBe('false');
    expect(screen.getByTestId('token-in-memory').textContent).toBe('false');
  });

  it('registration calls the API without automatically authenticating', async () => {
    authApi.registerUser.mockResolvedValue({ id: 88, email: 'new@example.com' });
    renderAuth();

    fireEvent.click(screen.getByRole('button', { name: 'Register' }));

    await waitFor(() => expect(authApi.registerUser).toHaveBeenCalledWith({
      email: 'new@example.com',
    }));
    expect(screen.getByTestId('authenticated').textContent).toBe('false');
    expect(screen.getByTestId('user').textContent).toBe('none');
  });

  it('loadCurrentUser uses the in-memory token and stores only public profile fields', async () => {
    authApi.loginUser.mockResolvedValue({ access_token: testToken });
    authApi.fetchCurrentUser.mockResolvedValue(testProfile);
    renderAuth();

    fireEvent.click(screen.getByRole('button', { name: 'Login' }));
    await waitFor(() => expect(screen.getByTestId('authenticated').textContent).toBe('true'));
    fireEvent.click(screen.getByRole('button', { name: 'Reload profile' }));

    await waitFor(() => expect(authApi.fetchCurrentUser).toHaveBeenCalledTimes(2));
    expect(screen.getByTestId('authenticated').textContent).toBe('true');
    expect(document.body.textContent).not.toContain('must-not-enter-context-user');
  });

  it('logout clears the in-memory token and user', async () => {
    authApi.loginUser.mockResolvedValue({ access_token: testToken });
    authApi.fetchCurrentUser.mockResolvedValue(testProfile);
    renderAuth();

    fireEvent.click(screen.getByRole('button', { name: 'Login' }));
    await waitFor(() => expect(screen.getByTestId('authenticated').textContent).toBe('true'));
    fireEvent.click(screen.getByRole('button', { name: 'Logout' }));

    expect(screen.getByTestId('authenticated').textContent).toBe('false');
    expect(screen.getByTestId('user').textContent).toBe('none');
    expect(screen.getByTestId('token-in-memory').textContent).toBe('false');
  });

  it('replaces unexpected request errors with a safe message', async () => {
    authApi.loginUser.mockRejectedValue(new Error(testToken));
    function ErrorProbe() {
      const auth = useAuth();
      const [message, setMessage] = useState('');
      return <>
        <button onClick={() => auth.login('person@example.com', 'test-only-password').catch((error) => setMessage(error.message))}>
          Try login
        </button>
        <span data-testid="error-message">{message}</span>
      </>;
    }

    render(<AuthProvider><ErrorProbe /></AuthProvider>);
    fireEvent.click(screen.getByRole('button', { name: 'Try login' }));

    await waitFor(() => expect(screen.getByTestId('error-message').textContent).toBe('Unable to sign in. Please try again.'));
    expect(document.body.textContent).not.toContain(testToken);
  });
});
