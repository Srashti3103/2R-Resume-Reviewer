import { afterEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { useState } from 'react';
import { AuthProvider, useAuth } from './AuthContext.jsx';
import { ApiError, requestJson } from '../api/client.js';

const authApi = vi.hoisted(() => ({
  deleteCurrentUser: vi.fn(),
  fetchCurrentUser: vi.fn(),
  loginUser: vi.fn(),
  registerUser: vi.fn(),
  updateCurrentPassword: vi.fn(),
  updateCurrentUser: vi.fn(),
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
      <button onClick={() => auth.updateProfile('Updated Person').catch(() => {})}>Update profile</button>
      <button onClick={() => auth.changePassword('Current password 123', 'New password 123').catch(() => {})}>Change password</button>
      <button onClick={() => auth.deleteAccount('Current password 123').catch(() => {})}>Delete account</button>
      <button onClick={auth.logout}>Logout</button>
      <button onClick={() => requestJson('/api/private', { token: auth.accessToken }).catch(() => {})}>Call protected API</button>
      <span data-testid="display-name">{auth.user?.display_name ?? 'none'}</span>
    </>
  );
}

function renderAuth() {
  return render(<AuthProvider><AuthProbe /></AuthProvider>);
}

afterEach(() => {
  vi.clearAllMocks();
  vi.unstubAllGlobals();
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

  it('updates the context user after a successful profile update and preserves the token', async () => {
    authApi.loginUser.mockResolvedValue({ access_token: testToken });
    authApi.fetchCurrentUser.mockResolvedValue(testProfile);
    authApi.updateCurrentUser.mockResolvedValue({
      ...testProfile,
      display_name: 'Updated Person',
    });
    renderAuth();

    fireEvent.click(screen.getByRole('button', { name: 'Login' }));
    await waitFor(() => expect(screen.getByTestId('authenticated').textContent).toBe('true'));
    fireEvent.click(screen.getByRole('button', { name: 'Update profile' }));

    await waitFor(() => expect(screen.getByTestId('display-name').textContent).toBe('Updated Person'));
    expect(authApi.updateCurrentUser).toHaveBeenCalledWith('Updated Person', testToken);
    expect(screen.getByTestId('token-in-memory').textContent).toBe('true');
    expect(screen.getByTestId('authenticated').textContent).toBe('true');
  });

  it('clears the session when a profile update returns 401', async () => {
    authApi.loginUser.mockResolvedValue({ access_token: testToken });
    authApi.fetchCurrentUser.mockResolvedValue(testProfile);
    authApi.updateCurrentUser.mockRejectedValue(new ApiError(401, 'Authentication failed.'));
    renderAuth();

    fireEvent.click(screen.getByRole('button', { name: 'Login' }));
    await waitFor(() => expect(screen.getByTestId('authenticated').textContent).toBe('true'));
    fireEvent.click(screen.getByRole('button', { name: 'Update profile' }));

    await waitFor(() => expect(screen.getByTestId('authenticated').textContent).toBe('false'));
    expect(screen.getByTestId('token-in-memory').textContent).toBe('false');
    expect(screen.getByTestId('display-name').textContent).toBe('none');
  });

  it('sends password changes with the in-memory token and clears the current session after success', async () => {
    authApi.loginUser.mockResolvedValue({ access_token: testToken });
    authApi.fetchCurrentUser.mockResolvedValue(testProfile);
    authApi.updateCurrentPassword.mockResolvedValue(undefined);
    renderAuth();

    fireEvent.click(screen.getByRole('button', { name: 'Login' }));
    await waitFor(() => expect(screen.getByTestId('authenticated').textContent).toBe('true'));
    fireEvent.click(screen.getByRole('button', { name: 'Change password' }));

    await waitFor(() => expect(screen.getByTestId('authenticated').textContent).toBe('false'));
    expect(authApi.updateCurrentPassword).toHaveBeenCalledWith(
      'Current password 123', 'New password 123', testToken,
    );
    expect(screen.getByTestId('token-in-memory').textContent).toBe('false');
    expect(screen.getByTestId('user').textContent).toBe('none');
    expect(localStorage.length).toBe(0);
    expect(sessionStorage.length).toBe(0);
  });

  it('preserves the session after an incorrect current password', async () => {
    authApi.loginUser.mockResolvedValue({ access_token: testToken });
    authApi.fetchCurrentUser.mockResolvedValue(testProfile);
    authApi.updateCurrentPassword.mockRejectedValue(new ApiError(400, 'Request could not be completed.'));
    renderAuth();

    fireEvent.click(screen.getByRole('button', { name: 'Login' }));
    await waitFor(() => expect(screen.getByTestId('authenticated').textContent).toBe('true'));
    fireEvent.click(screen.getByRole('button', { name: 'Change password' }));
    await waitFor(() => expect(authApi.updateCurrentPassword).toHaveBeenCalledTimes(1));

    expect(screen.getByTestId('authenticated').textContent).toBe('true');
    expect(screen.getByTestId('token-in-memory').textContent).toBe('true');
  });

  it('preserves the session after a network error', async () => {
    authApi.loginUser.mockResolvedValue({ access_token: testToken });
    authApi.fetchCurrentUser.mockResolvedValue(testProfile);
    authApi.updateCurrentPassword.mockRejectedValue(new ApiError(0, 'Could not connect to SmartHire. Please try again.'));
    renderAuth();

    fireEvent.click(screen.getByRole('button', { name: 'Login' }));
    await waitFor(() => expect(screen.getByTestId('authenticated').textContent).toBe('true'));
    fireEvent.click(screen.getByRole('button', { name: 'Change password' }));
    await waitFor(() => expect(authApi.updateCurrentPassword).toHaveBeenCalledTimes(1));

    expect(screen.getByTestId('authenticated').textContent).toBe('true');
    expect(screen.getByTestId('token-in-memory').textContent).toBe('true');
  });

  it('clears the session when a password update receives 401', async () => {
    authApi.loginUser.mockResolvedValue({ access_token: testToken });
    authApi.fetchCurrentUser.mockResolvedValue(testProfile);
    authApi.updateCurrentPassword.mockRejectedValue(new ApiError(401, 'Authentication failed.'));
    renderAuth();

    fireEvent.click(screen.getByRole('button', { name: 'Login' }));
    await waitFor(() => expect(screen.getByTestId('authenticated').textContent).toBe('true'));
    fireEvent.click(screen.getByRole('button', { name: 'Change password' }));

    await waitFor(() => expect(screen.getByTestId('authenticated').textContent).toBe('false'));
    expect(screen.getByTestId('token-in-memory').textContent).toBe('false');
  });

  it('deletes the account with the in-memory token and clears the session after success', async () => {
    authApi.loginUser.mockResolvedValue({ access_token: testToken });
    authApi.fetchCurrentUser.mockResolvedValue(testProfile);
    authApi.deleteCurrentUser.mockResolvedValue(undefined);
    renderAuth();

    fireEvent.click(screen.getByRole('button', { name: 'Login' }));
    await waitFor(() => expect(screen.getByTestId('authenticated').textContent).toBe('true'));
    fireEvent.click(screen.getByRole('button', { name: 'Delete account' }));

    await waitFor(() => expect(screen.getByTestId('authenticated').textContent).toBe('false'));
    expect(authApi.deleteCurrentUser).toHaveBeenCalledWith('Current password 123', testToken);
    expect(screen.getByTestId('token-in-memory').textContent).toBe('false');
    expect(screen.getByTestId('user').textContent).toBe('none');
  });

  it.each([
    [400, 'incorrect password'],
    [422, 'validation error'],
    [0, 'network error'],
    [500, 'server error'],
  ])('preserves the session after recoverable account deletion %s (%s)', async (status) => {
    authApi.loginUser.mockResolvedValue({ access_token: testToken });
    authApi.fetchCurrentUser.mockResolvedValue(testProfile);
    authApi.deleteCurrentUser.mockRejectedValue(new ApiError(status, 'Safe error message.'));
    renderAuth();

    fireEvent.click(screen.getByRole('button', { name: 'Login' }));
    await waitFor(() => expect(screen.getByTestId('authenticated').textContent).toBe('true'));
    fireEvent.click(screen.getByRole('button', { name: 'Delete account' }));
    await waitFor(() => expect(authApi.deleteCurrentUser).toHaveBeenCalledTimes(1));

    expect(screen.getByTestId('authenticated').textContent).toBe('true');
    expect(screen.getByTestId('token-in-memory').textContent).toBe('true');
  });

  it('clears the session when account deletion receives 401', async () => {
    authApi.loginUser.mockResolvedValue({ access_token: testToken });
    authApi.fetchCurrentUser.mockResolvedValue(testProfile);
    authApi.deleteCurrentUser.mockRejectedValue(new ApiError(401, 'Authentication failed.'));
    renderAuth();

    fireEvent.click(screen.getByRole('button', { name: 'Login' }));
    await waitFor(() => expect(screen.getByTestId('authenticated').textContent).toBe('true'));
    fireEvent.click(screen.getByRole('button', { name: 'Delete account' }));

    await waitFor(() => expect(screen.getByTestId('authenticated').textContent).toBe('false'));
    expect(screen.getByTestId('token-in-memory').textContent).toBe('false');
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

  it('separates session initialization from profile and password action loading', async () => {
    let resolveUpdate;
    authApi.loginUser.mockResolvedValue({ access_token: testToken });
    authApi.fetchCurrentUser.mockResolvedValue(testProfile);
    authApi.updateCurrentUser.mockReturnValue(new Promise((resolve) => { resolveUpdate = resolve; }));
    function StateProbe() {
      const auth = useAuth();
      return <>
        <span data-testid="initializing">{String(auth.isSessionInitializing)}</span>
        <span data-testid="action-loading">{String(auth.isLoading)}</span>
        <button onClick={() => auth.login('person@example.com', 'test-only-password').catch(() => {})}>Start login</button>
        <button onClick={() => auth.updateProfile('Updated Person').catch(() => {})}>Start update</button>
      </>;
    }
    render(<AuthProvider><StateProbe /></AuthProvider>);

    fireEvent.click(screen.getByRole('button', { name: 'Start login' }));
    await waitFor(() => expect(authApi.fetchCurrentUser).toHaveBeenCalledTimes(1));
    expect(screen.getByTestId('initializing').textContent).toBe('false');
    await waitFor(() => expect(screen.getByTestId('action-loading').textContent).toBe('false'));

    fireEvent.click(screen.getByRole('button', { name: 'Start update' }));
    await waitFor(() => expect(screen.getByTestId('action-loading').textContent).toBe('true'));
    expect(screen.getByTestId('initializing').textContent).toBe('false');
    resolveUpdate({ ...testProfile, display_name: 'Updated Person' });
    await waitFor(() => expect(screen.getByTestId('action-loading').textContent).toBe('false'));
  });

  it('clears another tab after logout without rebroadcasting or sending credentials', async () => {
    class TestBroadcastChannel {
      static instances = [];
      constructor(name) {
        this.name = name;
        this.messages = [];
        TestBroadcastChannel.instances.push(this);
      }
      postMessage(message) {
        this.messages.push(message);
        TestBroadcastChannel.instances
          .filter((channel) => channel !== this && channel.name === this.name)
          .forEach((channel) => channel.onmessage?.({ data: message }));
      }
      close() {}
    }
    vi.stubGlobal('BroadcastChannel', TestBroadcastChannel);
    authApi.loginUser.mockResolvedValue({ access_token: testToken });
    authApi.fetchCurrentUser.mockResolvedValue(testProfile);

    render(<>
      <AuthProvider><AuthProbe /></AuthProvider>
      <AuthProvider><AuthProbe /></AuthProvider>
    </>);
    const loginButtons = screen.getAllByRole('button', { name: 'Login' });
    fireEvent.click(loginButtons[0]);
    fireEvent.click(loginButtons[1]);
    await waitFor(() => expect(screen.getAllByTestId('authenticated').every((node) => node.textContent === 'true')).toBe(true));

    fireEvent.click(screen.getAllByRole('button', { name: 'Logout' })[0]);

    await waitFor(() => expect(screen.getAllByTestId('authenticated').every((node) => node.textContent === 'false')).toBe(true));
    expect(TestBroadcastChannel.instances[0].messages).toEqual([{ type: 'session-ended' }]);
    expect(JSON.stringify(TestBroadcastChannel.instances[0].messages)).not.toContain(testToken);
  });

  it('broadcasts an authenticated 401 to other tabs without including the token', async () => {
    class TestBroadcastChannel {
      static instances = [];
      constructor(name) {
        this.name = name;
        this.messages = [];
        TestBroadcastChannel.instances.push(this);
      }
      postMessage(message) {
        this.messages.push(message);
        TestBroadcastChannel.instances
          .filter((channel) => channel !== this && channel.name === this.name)
          .forEach((channel) => channel.onmessage?.({ data: message }));
      }
      close() {}
    }
    vi.stubGlobal('BroadcastChannel', TestBroadcastChannel);
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: false, status: 401, json: vi.fn().mockResolvedValue({ detail: 'ignored' }),
    }));
    authApi.loginUser.mockResolvedValue({ access_token: testToken });
    authApi.fetchCurrentUser.mockResolvedValue(testProfile);
    render(<AuthProvider><AuthProbe /></AuthProvider>);
    const peer = new TestBroadcastChannel('smarthire-session');
    const peerReceived = [];
    peer.onmessage = (event) => peerReceived.push(event.data);
    fireEvent.click(screen.getByRole('button', { name: 'Login' }));
    await waitFor(() => expect(screen.getByTestId('authenticated').textContent).toBe('true'));

    fireEvent.click(screen.getByRole('button', { name: 'Call protected API' }));

    await waitFor(() => expect(screen.getByTestId('authenticated').textContent).toBe('false'));
    expect(TestBroadcastChannel.instances[0].messages).toEqual([{ type: 'session-ended' }]);
    expect(peerReceived).toEqual([{ type: 'session-ended' }]);
    expect(JSON.stringify(TestBroadcastChannel.instances[0].messages)).not.toContain(testToken);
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
