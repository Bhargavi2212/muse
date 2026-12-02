import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import type { RunEvent } from '../data/types';
import { fakeAdapter, renderAt } from '../test/fakeAdapter';
import * as f from '../test/fixtures';
import { LiveRun } from './LiveRun';

const at = (adapter: ReturnType<typeof fakeAdapter>) =>
  renderAt(adapter, '/run/:runId', `/run/${f.RUN_ID}`, <LiveRun />);

describe('LiveRun', () => {
  it('fills the table from the events: values, flagged cells, chips per queued flag, grouped info', async () => {
    at(fakeAdapter('replay'));
    const row = (await screen.findByRole('link', { name: 'TEST1' })).closest('tr')!;
    expect(within(row).getByText('XPFC')).toHaveClass('text-queued'); // the flagged enclosure cell
    expect(within(row).getByText('3')).toBeInTheDocument();
    expect(within(row).getByText('page 2')).toBeInTheDocument();
    expect(within(row).getByText('⚠ disagrees with itself · enclosure')).toBeInTheDocument();
    expect(within(row).getByText('⚖ judgement ×1')).toBeInTheDocument();
    const rows = screen.getAllByRole('row').slice(1);
    expect(rows.map((r) => within(r).getAllByRole('link')[0]!.textContent)).toEqual(['TEST2', 'TEST1']); // newest first
  });

  it('shows the stat strip from the events and the run summary once it is done', async () => {
    at(fakeAdapter('replay'));
    const strip = await screen.findByRole('region', { name: 'Run numbers' });
    await within(strip).findByText('2 / 2');
    const stat = (label: string) => within(strip).getByText(label).nextElementSibling?.textContent;
    expect(stat('Cost per sheet')).toBe('$0.00130'); // from the cost event
    expect(stat('Need a person')).toBe('2'); // run done: the queue's places (the fixture queue holds 2)
    expect(stat('Logged, not queued')).toBe('1 ⚖ · 0 image');
    expect(stat('Tool calls')).toBe('4'); // 2 per finished sheet in the fixture
    // U12: the end of the recording says what was done and leads to the queue (opens on CCPX18346T)
    const done = await screen.findByRole('region', { name: 'Done' });
    expect(done).toHaveTextContent('Done: 2 datasheets read, 2 need a person.');
    expect(within(done).getByRole('link', { name: 'See them →' })).toHaveAttribute(
      'href',
      `/queue?run=${f.RUN_ID}`,
    );
    const summary = await screen.findByRole('region', { name: 'Run summary' });
    expect(
      within(summary).getByText(/Need a person: The sheet disagrees with itself: 2/),
    ).toBeInTheDocument();
    expect(within(summary).getByRole('link', { name: 'Review queue' })).toHaveAttribute(
      'href',
      `/queue?run=${f.RUN_ID}`,
    );
  });

  it('shows the budget stop and slow banners, and replay speed controls instead of Pause', async () => {
    const events: RunEvent[] = [
      { t: 0, type: 'status', status: 'running' },
      { t: 1, type: 'notice', kind: 'slow', detail: 'p95 call time 31 s', sheet_id: null },
      { t: 2, type: 'status', status: 'paused_budget' },
    ];
    const adapter = fakeAdapter('replay', { events });
    at(adapter);
    expect(await screen.findByText(/Budget stop reached: the \$8.00 stop is final/)).toBeInTheDocument();
    expect(screen.queryByText(/Ember is slow/)).toBeNull(); // only while running
    expect(screen.queryByRole('button', { name: 'Pause' })).toBeNull();
    await userEvent.click(screen.getByRole('button', { name: '1×' }));
    expect(adapter.calls.at(-1)).toMatch(/at 1x$/); // the stream restarts from the last event seen
    expect(adapter.calls.at(-1)).toMatch(/^stream from 3/);
  });

  it('shows "Ember is slow" while a run is running', async () => {
    const events: RunEvent[] = [
      { t: 0, type: 'status', status: 'running' },
      { t: 1, type: 'notice', kind: 'slow', detail: 'p95 call time 31 s', sheet_id: null },
    ];
    at(fakeAdapter('replay', { events }));
    expect(
      await screen.findByText('Ember is slow right now; still running (p95 call time 31 s).'),
    ).toBeInTheDocument();
  });

  it('filters to errors', async () => {
    const events: RunEvent[] = [
      { t: 1, type: 'sheet_done', row: f.feedRow },
      {
        t: 2,
        type: 'sheet_done',
        row: { ...f.feedRow, id: 2, catalog: 'BAD2', status: 'error', error: 'no answer' },
      },
    ];
    at(fakeAdapter('replay', { events }));
    await screen.findByRole('link', { name: 'BAD2' });
    await userEvent.click(screen.getByRole('checkbox', { name: 'Errors only (1)' }));
    expect(screen.queryByRole('link', { name: 'TEST1' })).toBeNull();
    expect(screen.getByText('⚠ no answer')).toBeInTheDocument();
  });

  it('live: Pause calls the API for a running run', async () => {
    const adapter = fakeAdapter('live', {
      getRun: async () => ({ ...f.run, status: 'running' }),
      events: [{ t: 0, type: 'status', status: 'running' }],
    });
    at(adapter);
    await userEvent.click(await screen.findByRole('button', { name: 'Pause' }));
    expect(adapter.calls).toContain(`pause ${f.RUN_ID}`);
    expect(await screen.findByText('pausing: running sheets finish first')).toBeInTheDocument();
  });

  it('shows a retrying sheet, and a replay that has not started yet as running, not done', async () => {
    const events: RunEvent[] = [
      { t: 0, type: 'status', status: 'running' },
      { t: 1, type: 'notice', kind: 'retrying', detail: 'the call hung', sheet_id: 5 },
    ];
    at(fakeAdapter('replay', { events }));
    expect(await screen.findByText('retrying…')).toBeInTheDocument();
    expect(screen.getByText('#5')).toBeInTheDocument();
    expect(screen.getByText('Running')).toBeInTheDocument();
    expect(screen.queryByRole('region', { name: 'Run summary' })).toBeNull(); // the recorded run is done
  });
});
