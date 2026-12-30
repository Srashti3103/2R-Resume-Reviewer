import markup from '../exports/authentication.html?raw';
import StitchScreen from '../components/StitchScreen.jsx';
import { useCallback } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext.jsx';

export default function AuthenticationPage() {
  const { login, register } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  const handleAuthSubmit = useCallback(async (formId, values) => {
    if (formId === 'login-form') {
      await login(values.email, values.password);
      const requested = location.state?.from;
      const pathname = typeof requested?.pathname === 'string' ? requested.pathname : '';
      const safeReturnPath = pathname.startsWith('/') && !pathname.startsWith('//') && pathname !== '/login';
      navigate(safeReturnPath
        ? { pathname, search: requested.search || '', hash: requested.hash || '' }
        : '/dashboard', { replace: true });
      return null;
    }

    await register(values);
    return { kind: 'success', message: 'Your account was created. You can now sign in.' };
  }, [location.state, login, navigate, register]);

  const authNotice = location.state?.accountDeleted
    ? 'Your account and associated data were deleted.'
    : location.state?.passwordUpdated
      ? 'Password updated. Sign in again with your new password.'
      : null;

  return <StitchScreen
    source={markup}
    screen="auth"
    onAuthSubmit={handleAuthSubmit}
    authNotice={authNotice}
  />;
}
