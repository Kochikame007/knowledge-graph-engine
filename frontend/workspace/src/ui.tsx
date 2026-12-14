import { useEffect, useState, type ReactNode } from 'react';
import { readableError, request, segment } from './api';

export type Page = { page: 'ingest' } | { page: 'runs'; runId?: string } | { page: 'graphs'; graphId?: string; revision?: string; nodeId?: string };

function route(): Page {
  try {
    const [page, first, second, third] = window.location.hash.replace(/^#\/?/, '').split('/').map(decodeURIComponent);
    if (page === 'runs') return { page, runId: first };
    if (page === 'graphs') return { page, graphId: first, revision: second, nodeId: third };
  } catch {
    // Invalid deep links return to the workspace entry point.
  }
  return { page: 'ingest' };
}

export function useRoute(): Page {
  const [page, setPage] = useState(route);
  useEffect(() => {
    const update = () => setPage(route());
    window.addEventListener('hashchange', update);
    return () => window.removeEventListener('hashchange', update);
  }, []);
  return page;
}

export const graphRoute = (graphId: string, revision: string, nodeId?: string) =>
  `#/graphs/${segment(graphId)}/${segment(revision)}${nodeId ? '/' + segment(nodeId) : ''}`;

type Resource<T> = { key: string; data?: T; error?: string };

export function useResource<T>(path: string | null) {
  const [requestVersion, refresh] = useState(0);
  const key = `${path}:${requestVersion}`;
  const [load, setLoad] = useState<Resource<T>>({ key: '' });
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    request<T>(path, { signal: controller.signal }).then(data => {
      if (!controller.signal.aborted) setLoad({ key, data });
    }).catch(error => {
      if (!controller.signal.aborted) setLoad({ key, error: readableError(error) });
    });
    return () => controller.abort();
  }, [path, key]);
  return {
    loading: Boolean(path) && load.key !== key,
    data: load.key === key ? load.data : undefined,
    error: load.key === key ? load.error : undefined,
    retry: () => refresh(value => value + 1),
  };
}

export function ErrorNotice({ error, retry }: { error: string; retry?: () => void }) {
  return <div className="error-notice" role="alert">
    <p>{error}</p>{retry && <button className="button" onClick={retry}>Retry</button>}
  </div>;
}

export function Title({ title, description, action }: { title: string; description?: string; action?: ReactNode }) {
  return <div className="intro"><div><h1>{title}</h1>{description && <p>{description}</p>}</div>{action}</div>;
}

export function LineExtent({ start, end }: { start?: number; end?: number }) {
  return <>{start ? (end && end !== start ? `${start}–${end}` : start) : 'Whole file'}</>;
}
