// A DataAdapter for screen tests: fixture data, a stream that sends the given events at once, and every
// call recorded. Wrapped with the providers a screen needs (adapter, React Query, a memory router).
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render } from '@testing-library/react';
import type { ReactElement } from 'react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router';

import { AdapterContext } from '../data';
import type { DataAdapter } from '../data/adapter';
import type { RunEvent } from '../data/types';
import * as f from './fixtures';

export function fakeAdapter(
  mode: 'live' | 'replay',
  overrides: Partial<DataAdapter> & { events?: RunEvent[] } = {},
): DataAdapter & { calls: string[] } {
  const calls: string[] = [];
  const never = () => Promise.reject(new Error('not in this test'));
  const { events = f.events, ...rest } = overrides;
  return {
    calls,
    mode,
    defaultRunId: async () => f.RUN_ID,
    replayRuns: async () => [],
    replayStart: async () => null,
    checkUpload: never,
    checkStart: never,
    checkExplain: never,
    checkResult: never,
    checkDecide: never,
    getRun: async () => (mode === 'replay' ? f.replayRun : f.run),
    getSheets: never,
    getSheet: never,
    getQueue: async () => f.queue,
    getBudget: async () => f.budget,
    getCorpora: async () => [],
    getEvidence: never,
    getRegister: async () => [],
    maximoPreview: async () => [],
    streamEvents(_runId, onEvent, opts = {}) {
      calls.push(`stream from ${opts.from ?? 0} at ${opts.speed ?? 1}x`);
      events.forEach((e, i) => {
        if (i >= (opts.from ?? 0)) onEvent(e, i + 1);
      });
      return () => undefined;
    },
    pageUrl: () => null,
    boxes: async () => [],
    exportUrl: () => null,
    sourcePdfUrl: () => null,
    traceUrl: () => null,
    sourceLines: async () => ({}),
    estimate: never,
    startRun: never,
    pause: async (runId) => {
      calls.push(`pause ${runId}`);
      return { run_id: runId, message: 'pausing: running sheets finish first' };
    },
    resume: never,
    resolveFlag: never,
    resolvePattern: never,
    undoPattern: never,
    loadRegister: never,
    ...rest,
  };
}

/** Render `element` at `path` (route `pattern`) with the adapter and a fresh query client. */
export function renderAt(adapter: DataAdapter, pattern: string, path: string, element: ReactElement) {
  return render(
    <AdapterContext.Provider value={adapter}>
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            <Route path={pattern} element={element} />
            <Route path="*" element={<OtherPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>
    </AdapterContext.Provider>,
  );
}

/** Where a screen navigated to ("other page at /run/x"), so tests can check the path. */
function OtherPage() {
  return <div>other page at {useLocation().pathname}</div>;
}
