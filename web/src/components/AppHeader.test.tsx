import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, useLocation } from 'react-router';
import { describe, expect, it } from 'vitest';

import type { DataAdapter, ReplayRunChoice } from '../data/adapter';
import { AdapterContext } from '../data';
import * as f from '../test/fixtures';
import { AppHeader, switchRunPath } from './AppHeader';

function fakeAdapter(mode: 'live' | 'replay', runs: ReplayRunChoice[] = []): DataAdapter {
  const never = () => Promise.reject(new Error('not in this test'));
  return {
    mode,
    defaultRunId: async () => f.RUN_ID,
    replayRuns: async () => runs,
    replayStart: async () => null,
    checkUpload: never,
    checkStart: never,
    checkExplain: never,
    checkResult: never,
    checkDecide: never,
    getRun: async () => (mode === 'replay' ? f.replayRun : f.run),
    getSheets: never,
    getSheet: async (id) => ({ ...f.sheet, sheet: { ...f.sheet.sheet, id, run_id: 'xvendor-6971416' } }),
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

function Where() {
  const { pathname, search } = useLocation();
  return <output aria-label="where">{pathname + search}</output>;
}

function renderHeader(mode: 'live' | 'replay', runs: ReplayRunChoice[] = [], at = '/') {
  render(
    <AdapterContext.Provider value={fakeAdapter(mode, runs)}>
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter initialEntries={[at]}>
          <AppHeader />
          <Where />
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

  it('labels the replay; Start run is in the header as in the mockups (U12)', async () => {
    renderHeader('replay');
    expect(await screen.findByText(/Recording of a real run · Nov 29 · 2 datasheets/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Start run' })).toHaveAttribute('href', '/start');
    expect(screen.queryByRole('combobox', { name: 'Run' })).toBeNull(); // one run: no switch
  });

  it("switches between the replay's runs and keeps the screen where the other run has it (U6b)", async () => {
    const runs = [
      { id: f.RUN_ID, label: 'Baldor full run', corpus: 'baldor', n_sheets: 3433 },
      {
        id: 'xvendor-6971416',
        label: 'Other vendors (AutomationDirect, WEG, TECO)',
        corpus: 'xvendor',
        n_sheets: 168,
      },
    ];
    renderHeader('replay', runs, `/queue?run=${f.RUN_ID}`);
    const pick = await screen.findByRole('combobox', { name: 'Run' });
    expect(pick).toHaveValue(f.RUN_ID);
    expect(screen.getByRole('option', { name: 'Baldor motors · 3,433 datasheets' })).toBeInTheDocument();
    await userEvent.selectOptions(pick, 'xvendor-6971416');
    expect(screen.getByRole('status', { name: 'where' })).toHaveTextContent('/queue?run=xvendor-6971416');
  });

  it("a sheet link without ?run= shows the sheet's own run in the header", async () => {
    const runs = [
      { id: f.RUN_ID, label: 'Baldor full run', corpus: 'baldor', n_sheets: 3433 },
      { id: 'xvendor-6971416', label: 'Other vendors', corpus: 'xvendor', n_sheets: 168 },
    ];
    renderHeader('replay', runs, '/sheet/3827');
    await waitFor(() => expect(screen.getByRole('combobox', { name: 'Run' })).toHaveValue('xvendor-6971416'));
  });

  it("sends a sheet or a live run to the other run's Live run (a sheet belongs to one run)", () => {
    expect(switchRunPath('/sheet/12', 'x-1')).toBe('/run/x-1');
    expect(switchRunPath('/run/full-1', 'x-1')).toBe('/run/x-1');
    expect(switchRunPath('/export', 'x 1')).toBe('/export?run=x%201');
    expect(switchRunPath('/evidence', 'x-1')).toBe('/evidence?run=x-1');
  });
});
