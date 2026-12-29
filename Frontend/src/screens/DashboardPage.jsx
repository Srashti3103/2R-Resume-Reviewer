import { useCallback, useEffect, useState } from 'react';
import markup from '../exports/main_dashboard.html?raw';
import { getAnalyses } from '../api/analyses.js';
import { getJobDescriptions } from '../api/jobDescriptions.js';
import { getResumes } from '../api/resumes.js';
import { ApiError } from '../api/client.js';
import { useAuth } from '../context/AuthContext.jsx';
import StitchScreen from '../components/StitchScreen.jsx';

const DASHBOARD_PAGE_SIZE = 100;

function dashboardError(error) {
  if (error?.status === 401) {
    return { message: 'Your session has expired. Please sign in again.', expired: true };
  }
  return {
    message: error instanceof ApiError
      ? error.message
      : 'Unable to load your dashboard data. Please try again.',
    expired: false,
  };
}

export default function DashboardPage() {
  const { user, accessToken } = useAuth();
  const [reloadKey, setReloadKey] = useState(0);
  const requestKey = `${reloadKey}:${accessToken ? (user?.id ?? 'authenticated') : 'anonymous'}`;
  const [request, setRequest] = useState({ key: null, data: null, error: null });
  const loading = Boolean(accessToken) && request.key !== requestKey;
  const error = !accessToken
    ? { message: 'Your session has expired. Please sign in again.', expired: true }
    : request.key === requestKey ? request.error : null;
  const data = request.key === requestKey ? request.data : null;

  useEffect(() => {
    let active = true;
    if (!accessToken) return () => { active = false; };

    Promise.all([
      getAnalyses(accessToken, DASHBOARD_PAGE_SIZE, 0),
      getResumes(accessToken, DASHBOARD_PAGE_SIZE, 0),
      getJobDescriptions(accessToken, DASHBOARD_PAGE_SIZE, 0),
    ])
      .then(([analyses, resumes, jobDescriptions]) => {
        if (!active) return;
        setRequest({
          key: requestKey,
          data: {
            analyses: Array.isArray(analyses) ? analyses : [],
            resumes: Array.isArray(resumes) ? resumes : [],
            jobDescriptions: Array.isArray(jobDescriptions) ? jobDescriptions : [],
          },
          error: null,
        });
      })
      .catch((failure) => {
        if (active) setRequest({ key: requestKey, data: null, error: dashboardError(failure) });
      });

    return () => { active = false; };
  }, [accessToken, requestKey]);

  const retry = useCallback(() => setReloadKey((key) => key + 1), []);

  return (
    <StitchScreen
      source={markup}
      screen="dashboard"
      profile={user}
      dashboardData={{ loading, error: error?.message || '', expired: Boolean(error?.expired), ...data }}
      onDashboardRetry={retry}
    />
  );
}
