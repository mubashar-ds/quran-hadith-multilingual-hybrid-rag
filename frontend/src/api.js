import { useEffect, useState } from 'react';

const baseUrl = process.env.REACT_APP_FICTIONAL_DEMO === '1' || process.env.REACT_APP_API_URL === '/'
  ? ''
  : (process.env.REACT_APP_API_URL || 'http://127.0.0.1:8000').replace(/\/+$/, '');

const STATUS_MESSAGES = {
  413: 'The request is too large.',
  422: 'The request was rejected. Check the query and selected options.',
  503: 'The retrieval services are unavailable. Check the local API, database and embedding model.',
};

export async function apiRequest(path, options) {
  let response;
  try {
    response = await fetch(`${baseUrl}${path}`, options);
  } catch (error) {
    if (error.name === 'AbortError') throw error;
    throw new Error('Unable to reach the retrieval API. Check that the local backend is running.');
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const detail = typeof body.detail === 'string' ? body.detail : null;
    throw new Error(detail || STATUS_MESSAGES[response.status] || `The request failed (HTTP ${response.status}).`);
  }
  return response.json();
}

export function useDatasetStatus() {
  const [state, setState] = useState({ status: 'loading' });
  useEffect(() => {
    const controller = new AbortController();
    apiRequest('/dataset', { signal: controller.signal })
      .then(data => { if (!controller.signal.aborted) setState({ status: 'ready', data }); })
      .catch(() => { if (!controller.signal.aborted) setState({ status: 'error' }); });
    return () => controller.abort();
  }, []);
  return state;
}

export function useLibrary(path) {
  const [result, setResult] = useState(null);
  useEffect(() => {
    const controller = new AbortController();
    apiRequest(path, { signal: controller.signal })
      .then(data => { if (!controller.signal.aborted) setResult({ path, data }); })
      .catch(error => {
        if (!controller.signal.aborted) setResult({ path, error: error.message });
      });
    return () => controller.abort();
  }, [path]);
  return result?.path === path ? result : {};
}
