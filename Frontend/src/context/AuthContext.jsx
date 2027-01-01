import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import {
  fetchCurrentUser,
  deleteCurrentUser,
  loginUser,
  registerUser,
  updateCurrentPassword,
  updateCurrentUser,
} from '../api/auth.js';
import { ApiError, setUnauthorizedHandler } from '../api/client.js';

const AuthContext = createContext(null);
const SESSION_CHANNEL = 'smarthire-session';
const SESSION_STORAGE_SIGNAL = 'smarthire-session-ended';

function safeError(error, fallbackMessage) {
  return error instanceof ApiError ? error : new Error(fallbackMessage);
}

function publicProfile(profile) {
  if (
    !profile
    || !Number.isSafeInteger(profile.id)
    || profile.id <= 0
    || typeof profile.email !== 'string'
    || typeof profile.created_at !== 'string'
  ) {
    throw new Error('The profile response was invalid.');
  }

  return {
    id: profile.id,
    email: profile.email,
    display_name: typeof profile.display_name === 'string' ? profile.display_name : null,
    created_at: profile.created_at,
  };
}

/** Holds the in-memory user session and exposes authentication operations. */
export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [accessToken, setAccessToken] = useState(null);
  const [isLoading, setIsLoading] = useState(false);
  const [isAuthenticating, setIsAuthenticating] = useState(false);
  const [isRegistering, setIsRegistering] = useState(false);
  const [isSessionInitializing, setIsSessionInitializing] = useState(false);
  const authOperation = useRef(0);
  const pendingOperations = useRef(0);
  const accessTokenRef = useRef(null);
  const sessionChannel = useRef(null);

  const broadcastSessionEnd = useCallback(() => {
    if (sessionChannel.current) {
      sessionChannel.current.postMessage({ type: 'session-ended' });
      return;
    }

    // Fallback signal contains no authentication data and is immediately removed.
    try {
      window.localStorage.setItem(SESSION_STORAGE_SIGNAL, String(Date.now()));
      window.localStorage.removeItem(SESSION_STORAGE_SIGNAL);
    } catch {
      // Cross-tab notification is best effort when browser storage is unavailable.
    }
  }, []);

  const clearSession = useCallback(({ broadcast = false } = {}) => {
    const hadSession = accessTokenRef.current !== null;
    authOperation.current += 1;
    accessTokenRef.current = null;
    setAccessToken(null);
    setUser(null);
    if (broadcast && hadSession) broadcastSessionEnd();
  }, [broadcastSessionEnd]);

  useEffect(() => {
    if (typeof BroadcastChannel !== 'undefined') {
      try {
        sessionChannel.current = new BroadcastChannel(SESSION_CHANNEL);
        sessionChannel.current.onmessage = (event) => {
          if (event.data?.type === 'session-ended') clearSession();
        };
      } catch {
        sessionChannel.current = null;
      }
    }

    const handleStorage = (event) => {
      if (!sessionChannel.current && event.key === SESSION_STORAGE_SIGNAL && event.newValue !== null) {
        clearSession();
      }
    };
    window.addEventListener('storage', handleStorage);
    return () => {
      window.removeEventListener('storage', handleStorage);
      sessionChannel.current?.close();
      sessionChannel.current = null;
    };
  }, [clearSession]);

  const clearSessionForToken = useCallback((token) => {
    if (accessTokenRef.current === token) clearSession({ broadcast: true });
  }, [clearSession]);

  useEffect(() => setUnauthorizedHandler(clearSessionForToken), [clearSessionForToken]);

  const beginOperation = useCallback(() => {
    pendingOperations.current += 1;
    setIsLoading(true);
  }, []);

  const endOperation = useCallback(() => {
    pendingOperations.current = Math.max(0, pendingOperations.current - 1);
    setIsLoading(pendingOperations.current > 0);
  }, []);

  const login = useCallback(async (email, password) => {
    const operationId = ++authOperation.current;
    setIsAuthenticating(true);
    beginOperation();
    try {
      const response = await loginUser({ email, password });
      const token = response?.access_token;
      if (typeof token !== 'string' || token.length === 0) {
        throw new Error('The login response was invalid.');
      }

      const profile = publicProfile(await fetchCurrentUser(token));
      if (operationId !== authOperation.current) return null;

      accessTokenRef.current = token;
      setAccessToken(token);
      setUser(profile);
      return profile;
    } catch (error) {
      if (operationId !== authOperation.current) return null;
      accessTokenRef.current = null;
      setAccessToken(null);
      setUser(null);
      throw safeError(error, 'Unable to sign in. Please try again.');
    } finally {
      setIsAuthenticating(false);
      endOperation();
    }
  }, [beginOperation, endOperation]);

  const register = useCallback(async (registrationData) => {
    setIsRegistering(true);
    beginOperation();
    try {
      return await registerUser(registrationData);
    } catch (error) {
      throw safeError(error, 'Unable to create your account. Please try again.');
    } finally {
      setIsRegistering(false);
      endOperation();
    }
  }, [beginOperation, endOperation]);

  const loadCurrentUser = useCallback(async () => {
    if (!accessToken) {
      accessTokenRef.current = null;
      setUser(null);
      return null;
    }

    const operationId = ++authOperation.current;
    const token = accessToken;
    setIsSessionInitializing(true);
    beginOperation();
    try {
      const profile = publicProfile(await fetchCurrentUser(token));
      if (operationId !== authOperation.current) return null;
      setUser(profile);
      return profile;
    } catch (error) {
      if (
        operationId !== authOperation.current
        && (!(error instanceof ApiError && error.status === 401) || accessTokenRef.current !== null)
      ) return null;
      if (error instanceof ApiError && error.status === 401) {
        clearSessionForToken(token);
      }
      throw safeError(error, 'Unable to load your profile. Please try again.');
    } finally {
      setIsSessionInitializing(false);
      endOperation();
    }
  }, [accessToken, beginOperation, clearSessionForToken, endOperation]);

  const updateProfile = useCallback(async (displayName) => {
    if (!accessToken) {
      setUser(null);
      throw new ApiError(401, 'Authentication failed. Check your credentials or sign in again.');
    }

    const operationId = authOperation.current;
    const token = accessToken;
    beginOperation();
    try {
      const profile = publicProfile(await updateCurrentUser(displayName, token));
      if (operationId !== authOperation.current) return null;
      setUser(profile);
      return profile;
    } catch (error) {
      if (
        operationId !== authOperation.current
        && (!(error instanceof ApiError && error.status === 401) || accessTokenRef.current !== null)
      ) return null;
      if (error instanceof ApiError && error.status === 401) {
        clearSessionForToken(token);
      }
      throw safeError(error, 'Unable to update your profile. Please try again.');
    } finally {
      endOperation();
    }
  }, [accessToken, beginOperation, clearSessionForToken, endOperation]);

  const logout = useCallback(() => {
    clearSession({ broadcast: true });
  }, [clearSession]);

  const changePassword = useCallback(async (currentPassword, newPassword) => {
    if (!accessToken) {
      setUser(null);
      throw new ApiError(401, 'Authentication failed. Check your credentials or sign in again.');
    }

    const operationId = authOperation.current;
    const token = accessToken;
    beginOperation();
    try {
      // Password changes do not revoke previously issued stateless JWTs; those
      // tokens can remain valid in other tabs until their normal expiry.
      await updateCurrentPassword(currentPassword, newPassword, token);
      if (operationId !== authOperation.current) return null;
      logout();
      return true;
    } catch (error) {
      if (
        operationId !== authOperation.current
        && (!(error instanceof ApiError && error.status === 401) || accessTokenRef.current !== null)
      ) return null;
      if (error instanceof ApiError && error.status === 401) {
        clearSessionForToken(token);
      }
      throw safeError(error, 'Unable to update your password. Please try again.');
    } finally {
      endOperation();
    }
  }, [accessToken, beginOperation, clearSessionForToken, endOperation, logout]);

  const deleteAccount = useCallback(async (currentPassword) => {
    if (!accessToken) {
      setUser(null);
      throw new ApiError(401, 'Authentication failed. Check your credentials or sign in again.');
    }

    const operationId = authOperation.current;
    const token = accessToken;
    beginOperation();
    try {
      await deleteCurrentUser(currentPassword, token);
      if (operationId !== authOperation.current) return null;
      logout();
      return true;
    } catch (error) {
      if (
        operationId !== authOperation.current
        && (!(error instanceof ApiError && error.status === 401) || accessTokenRef.current !== null)
      ) return null;
      if (error instanceof ApiError && error.status === 401) {
        clearSessionForToken(token);
      }
      throw safeError(error, 'We could not confirm whether account deletion finished. Please try again.');
    } finally {
      endOperation();
    }
  }, [accessToken, beginOperation, clearSessionForToken, endOperation, logout]);

  const value = useMemo(() => ({
    user,
    accessToken,
    isAuthenticated: Boolean(user && accessToken),
    isLoading,
    isAuthenticating,
    isRegistering,
    isSessionInitializing,
    login,
    register,
    logout,
    loadCurrentUser,
    updateProfile,
    changePassword,
    deleteAccount,
  }), [user, accessToken, isLoading, isAuthenticating, isRegistering, isSessionInitializing, login, register, logout, loadCurrentUser, updateProfile, changePassword, deleteAccount]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

/** Access authentication state and operations from an AuthProvider descendant. */
export function useAuth() {
  const context = useContext(AuthContext);
  if (context === null) {
    throw new Error('useAuth must be used inside an AuthProvider');
  }
  return context;
}

/** Access authentication state when available, without requiring an AuthProvider. */
export function useOptionalAuth() {
  return useContext(AuthContext);
}
