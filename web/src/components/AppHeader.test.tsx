import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { describe, expect, it } from 'vitest';

import type { DataAdapter } from '../data/adapter';
import { AdapterContext } from '../data';
import * as f from '../test/fixtures';
import { AppHeader } from './AppHeader';

function fakeAdapter(mode: 'live' | 'replay'): DataAdapter {
  const never = () => Promise.reject(new Error('not in this test'));
  return {
    mode,
    defaultRunId: async () => f.RUN_ID,
    getRun: async () => (mode === 'replay' ? f.replayRun : f.run),
    getSheets: never,
    getSheet: never,
    getQueue: async () => f.queue,
    getBudget: async () => f.budget,
    getCorpora: async () => [],
    getEvidence: never,
    getRegister: async () => [],
    maximoPreview: async () => [],
    streamEvents: () => () => undefined,
    pageUrl: () => null,
    boxes: async () => [],
    exportUrl: () => null,
    sourcePdfUrl: () => null,
    traceUrl: () => null,
    sourceLines: async () => ({}),
    estimate: never,
    startRun: never,
    pause: never,
    resume: never,
    resolveFlag: never,
    resolvePattern: never,
    undoPattern: never,
    loadRegister: never,
  };
}

function renderHeader(mode: 'live' | 'replay') {
  render(
    <AdapterContext.Provider value={fakeAdapter(mode)}>
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter>
          <AppHeader />
        </MemoryRouter>
      </QueryClientProvider>
    </AdapterContext.Provider>,
  );
}

describe('AppHeader', () => {
  it('shows the nav, the queue count and the budget as in the mockups', async () => {
    renderHeader('live');
    expect(screen.getByRole('link', { name: 'Start run' })).toBeInTheDocument();
    expect(await screen.findByText('2')).toBeInTheDocument(); // open queue items
    expect(await screen.findByText('$5.27 of $8.00')).toBeInTheDocument();
    expect(screen.getByRole('meter', { name: 'Budget spent' })).toHaveAttribute('aria-valuenow', '5.2725');
    expect(screen.getByRole('link', { name: /Live run/ })).toHaveAttribute('href', `/run/${f.RUN_ID}`);
  });

  it('labels the replay and drops Start run (02 §5)', async () => {
    renderHeader('replay');
    expect(await screen.findByText(/Replay of a real run on 2026-11-29 · 2 sheets/)).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Start run' })).toBeNull();
  });
});
