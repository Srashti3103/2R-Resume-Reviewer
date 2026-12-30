import {
  createContext,
  useCallback,
  useContext,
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
import { ApiError } from '../api/client.js';

const AuthContext = createContext(null);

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
  const authOperation = useRef(0);
  const pendingOperations = useRef(0);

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
    beginOperation();
    try {
      const response = await loginUser({ email, password });
      const token = response?.access_token;
      if (typeof token !== 'string' || token.length === 0) {
        throw new Error('The login response was invalid.');
      }

      const profile = publicProfile(await fetchCurrentUser(token));
      if (operationId !== authOperation.current) return null;

      setAccessToken(token);
      setUser(profile);
      return profile;
    } catch (error) {
      if (operationId !== authOperation.current) return null;
      setAccessToken(null);
      setUser(null);
      throw safeError(error, 'Unable to sign in. Please try again.');
    } finally {
      endOperation();
    }
  }, [beginOperation, endOperation]);

  const register = useCallback(async (registrationData) => {
    beginOperation();
    try {
      return await registerUser(registrationData);
    } catch (error) {
      throw safeError(error, 'Unable to create your account. Please try again.');
    } finally {
      endOperation();
    }
  }, [beginOperation, endOperation]);

  const loadCurrentUser = useCallback(async () => {
    if (!accessToken) {
      setUser(null);
      return null;
    }

    const operationId = ++authOperation.current;
    const token = accessToken;
    beginOperation();
    try {
      const profile = publicProfile(await fetchCurrentUser(token));
      if (operationId !== authOperation.current) return null;
      setUser(profile);
      return profile;
    } catch (error) {
      if (operationId !== authOperation.current) return null;
      if (error instanceof ApiError && error.status === 401) {
        setAccessToken(null);
        setUser(null);
      }
      throw safeError(error, 'Unable to load your profile. Please try again.');
    } finally {
      endOperation();
    }
  }, [accessToken, beginOperation, endOperation]);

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
      if (operationId !== authOperation.current) return null;
      if (error instanceof ApiError && error.status === 401) {
        setAccessToken(null);
        setUser(null);
      }
      throw safeError(error, 'Unable to update your profile. Please try again.');
    } finally {
      endOperation();
    }
  }, [accessToken, beginOperation, endOperation]);

  const logout = useCallback(() => {
    authOperation.current += 1;
    setAccessToken(null);
    setUser(null);
  }, []);

  const changePassword = useCallback(async (currentPassword, newPassword) => {
    if (!accessToken) {
      setUser(null);
      throw new ApiError(401, 'Authentication failed. Check your credentials or sign in again.');
    }

    const operationId = authOperation.current;
    const token = accessToken;
    beginOperation();
    try {
      await updateCurrentPassword(currentPassword, newPassword, token);
      if (operationId !== authOperation.current) return null;
      logout();
      return true;
    } catch (error) {
      if (operationId !== authOperation.current) return null;
      if (error instanceof ApiError && error.status === 401) {
        setAccessToken(null);
        setUser(null);
      }
      throw safeError(error, 'Unable to update your password. Please try again.');
    } finally {
      endOperation();
    }
  }, [accessToken, beginOperation, endOperation, logout]);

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
      if (operationId !== authOperation.current) return null;
      if (error instanceof ApiError && error.status === 401) {
        setAccessToken(null);
        setUser(null);
      }
      throw safeError(error, 'We could not confirm whether account deletion finished. Please try again.');
    } finally {
      endOperation();
    }
  }, [accessToken, beginOperation, endOperation, logout]);

  const value = useMemo(() => ({
    user,
    accessToken,
    isAuthenticated: Boolean(user && accessToken),
    isLoading,
    login,
    register,
    logout,
    loadCurrentUser,
    updateProfile,
    changePassword,
    deleteAccount,
  }), [user, accessToken, isLoading, login, register, logout, loadCurrentUser, updateProfile, changePassword, deleteAccount]);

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
