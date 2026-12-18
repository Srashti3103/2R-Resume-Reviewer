import markup from '../exports/my_resumes.html?raw';
import StitchScreen from '../components/StitchScreen.jsx';
export default function MyResumesPage() { return <StitchScreen source={markup} screen="resumes" />; }
