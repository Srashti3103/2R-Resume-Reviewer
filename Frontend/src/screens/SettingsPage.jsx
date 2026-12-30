import markup from '../exports/settings.html?raw';
import StitchScreen from '../components/StitchScreen.jsx';
import { useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext.jsx';

export default function SettingsPage() {
  const { user, updateProfile, changePassword, deleteAccount } = useAuth();
  const navigate = useNavigate();

  const handlePasswordUpdate = useCallback(async (currentPassword, newPassword) => {
    await changePassword(currentPassword, newPassword);
    navigate('/login', { replace: true, state: { passwordUpdated: true } });
  }, [changePassword, navigate]);

  const handleAccountDelete = useCallback(async (currentPassword) => {
    await deleteAccount(currentPassword);
    navigate('/login', { replace: true, state: { accountDeleted: true } });
  }, [deleteAccount, navigate]);

  return (
    <StitchScreen
      source={markup}
      screen="settings"
      profile={user}
      onProfileUpdate={updateProfile}
      onPasswordUpdate={handlePasswordUpdate}
      onAccountDelete={handleAccountDelete}
    />
  );
}
