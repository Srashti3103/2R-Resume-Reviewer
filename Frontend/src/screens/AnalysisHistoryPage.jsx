import { useCallback, useEffect, useState } from 'react';
import markup from '../exports/analysis_history.html?raw';
import { getAnalyses } from '../api/analyses.js';
import { ApiError } from '../api/client.js';
import { useAuth } from '../context/AuthContext.jsx';
import StitchScreen from '../components/StitchScreen.jsx';

const PAGE_SIZE = 20;

function listError(error) {
  if (error?.status === 401) {
    return { message: 'Your session has expired. Please sign in again.', expired: true };
  }
  return {
    message: error instanceof ApiError
      ? error.message
      : 'Unable to load your analysis history. Please try again.',
    expired: false,
  };
}

export default function AnalysisHistoryPage() {
  const { accessToken } = useAuth();
  const [offset, setOffset] = useState(0);
  const [reloadKey, setReloadKey] = useState(0);
  const requestKey = `${offset}:${reloadKey}:${accessToken ? 'authenticated' : 'anonymous'}`;
  const [history, setHistory] = useState({ key: null, analyses: [], error: null });
  const loading = Boolean(accessToken) && history.key !== requestKey;
  const analyses = history.key === requestKey ? history.analyses : [];
  const error = !accessToken
    ? { message: 'Your session has expired. Please sign in again.', expired: true }
    : history.key === requestKey ? history.error : null;

  useEffect(() => {
    let active = true;
    if (!accessToken) return () => { active = false; };

    getAnalyses(accessToken, PAGE_SIZE, offset)
      .then((records) => {
        if (active) setHistory({ key: requestKey, analyses: Array.isArray(records) ? records : [], error: null });
      })
      .catch((failure) => {
        if (active) setHistory({ key: requestKey, analyses: [], error: listError(failure) });
      });
    return () => { active = false; };
  }, [accessToken, offset, requestKey]);

  const retry = useCallback(() => setReloadKey((key) => key + 1), []);
  const changePage = useCallback((direction) => {
    setOffset((current) => direction === 'next'
      ? current + PAGE_SIZE
      : Math.max(0, current - PAGE_SIZE));
  }, []);

  return (
    <StitchScreen
      source={markup}
      screen="history"
      analyses={analyses}
      analysisList={{
        loading,
        error: error?.message || '',
        expired: Boolean(error?.expired),
        offset,
        limit: PAGE_SIZE,
        hasNext: analyses.length === PAGE_SIZE,
      }}
      onAnalysisPageChange={changePage}
      onAnalysisListRetry={retry}
    />
  );
}
