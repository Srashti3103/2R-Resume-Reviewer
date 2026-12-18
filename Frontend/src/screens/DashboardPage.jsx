import markup from '../exports/main_dashboard.html?raw';
import StitchScreen from '../components/StitchScreen.jsx';
import { useAuth } from '../context/AuthContext.jsx';

export default function DashboardPage() {
  const { user } = useAuth();
  return <StitchScreen source={markup} screen="dashboard" profile={user} />;
}
