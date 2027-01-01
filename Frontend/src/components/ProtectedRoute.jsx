import { Navigate, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext.jsx';

/** Require an in-memory authenticated session before rendering a protected screen. */
export default function ProtectedRoute({ children }) {
  const { isAuthenticated, isSessionInitializing, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();

  if (isSessionInitializing) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-light-surface font-body text-body-md text-light-on-surface-variant" role="status">
        Checking your session…
      </div>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" replace state={{ from: location }} />;
  }

  const handleLogoutClick = (event) => {
    const link = event.target.closest?.('a[href]');
    if (!link || !/\blogout\b/i.test(link.textContent || '')) return;
    event.preventDefault();
    logout();
    navigate('/', { replace: true });
  };

  // `contents` preserves the Stitch screen's existing layout while allowing its
  // exported Logout link to clear the in-memory session.
  return <div className="contents" onClickCapture={handleLogoutClick}>{children}</div>;
}
