import { lazy, Suspense, useEffect } from 'react';
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext.jsx';
import ProtectedRoute from './components/ProtectedRoute.jsx';

const LandingPage = lazy(() => import('./screens/LandingPage.jsx'));
const AuthenticationPage = lazy(() => import('./screens/AuthenticationPage.jsx'));
const DashboardPage = lazy(() => import('./screens/DashboardPage.jsx'));
const ResumeUploadPage = lazy(() => import('./screens/ResumeUploadPage.jsx'));
const JobDescriptionPage = lazy(() => import('./screens/JobDescriptionPage.jsx'));
const AnalysisLoadingPage = lazy(() => import('./screens/AnalysisLoadingPage.jsx'));
const AnalysisResultsPage = lazy(() => import('./screens/AnalysisResultsPage.jsx'));
const MyResumesPage = lazy(() => import('./screens/MyResumesPage.jsx'));
const AnalysisHistoryPage = lazy(() => import('./screens/AnalysisHistoryPage.jsx'));
const SettingsPage = lazy(() => import('./screens/SettingsPage.jsx'));

const routeScreens = [
  ['/', LandingPage, false], ['/login', AuthenticationPage, false], ['/dashboard', DashboardPage, true], ['/upload-resume', ResumeUploadPage, true],
  ['/job-description', JobDescriptionPage, true], ['/analysis/loading', AnalysisLoadingPage, true], ['/analysis/results', AnalysisResultsPage, true],
  ['/analysis/results/:analysisId', AnalysisResultsPage, true],
  ['/resumes', MyResumesPage, true], ['/history', AnalysisHistoryPage, true], ['/settings', SettingsPage, true],
];

function RouteContent() {
  const location = useLocation();
  useEffect(() => { window.scrollTo(0, 0); }, [location.pathname]);
  return <Suspense fallback={<div className="min-h-screen flex items-center justify-center bg-light-surface font-body text-body-md text-light-on-surface-variant" role="status">Loading SmartHire…</div>}><Routes>{routeScreens.map(([path, Page, isProtected]) => <Route key={path} path={path} element={isProtected ? <ProtectedRoute><Page /></ProtectedRoute> : <Page />} />)}<Route path="*" element={<Navigate to="/" replace />} /></Routes></Suspense>;
}

export default function App() {
  return <BrowserRouter><AuthProvider><RouteContent /></AuthProvider></BrowserRouter>;
}
