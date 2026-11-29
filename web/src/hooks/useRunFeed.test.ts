import { describe, expect, it } from 'vitest';

import type { RunEvent } from '../data/types';
import * as f from '../test/fixtures';
import { applyEvents, emptyFeed } from './useRunFeed';

const tool = (sheet: number, note: string, t = 1): RunEvent => ({
  t,
  type: 'tool_call',
  sheet_id: sheet,
  catalog: `TEST${sheet}`,
  turn: 0,
  tool: 'run_physics_check',
  note,
});

const feed = (events: RunEvent[]) =>
  applyEvents(
    emptyFeed(),
    events.map((e, i) => [e, i + 1]),
  );

describe('applyEvents', () => {
  it('shows a running sheet with its tool calls in order, then the stored trail when it is done', () => {
    const running = feed([tool(1, 'page 2'), tool(1, 'check: all pass')]);
    const row = running.rows.get(1)!;
    expect(row.running).toBe(true);
    expect(row.trail.map((c) => c.label)).toEqual(['page 2', 'check: all pass']);
    const done = applyEvents(running, [[{ t: 2, type: 'sheet_done', row: f.feedRow }, 3]]);
    expect(done.rows.get(1)!.running).toBe(false);
    expect(done.rows.get(1)!.trail).toEqual(f.feedRow.trail); // the FeedRow's trail (plan D14)
    expect(done.lastId).toBe(3);
  });

  it('keeps one row per sheet, newest first; a retried sheet moves to the top and its first try is gone', () => {
    const first = feed([
      tool(1, 'page 9'), // the first attempt of sheet 1
      { t: 2, type: 'sheet_done', row: { ...f.feedRow, id: 2, catalog: 'TEST2' } },
      { t: 3, type: 'sheet_done', row: f.feedRow },
    ]);
    expect(first.order).toEqual([1, 2]);
    const again = applyEvents(first, [
      [tool(1, 'page 2', 4), 4],
      [{ t: 5, type: 'sheet_done', row: { ...f.feedRow, seconds: 9 } }, 5],
    ]);
    expect(again.order).toEqual([1, 2]);
    expect(again.rows.size).toBe(2);
    expect(again.rows.get(1)!.seconds).toBe(9);
    expect(again.rows.get(1)!.trail.map((c) => c.label)).not.toContain('page 9');
  });

  it('tracks cost, status, slow / rate-limited notices and a retrying sheet', () => {
    const s = feed([
      tool(7, 'page 1'),
      { t: 1, type: 'notice', kind: 'retrying', detail: 'the call hung', sheet_id: 7 },
      { t: 1, type: 'notice', kind: 'slow', detail: 'p95 call time 31 s', sheet_id: null },
      { t: 1, type: 'notice', kind: 'rate_limited', detail: 'waited 70 s', sheet_id: null },
      { t: 2, type: 'cost', spent: 0.5, per_sheet: 0.001, cached_pct: 0.4 },
      { t: 3, type: 'status', status: 'paused_budget' },
    ]);
    expect(s.rows.get(7)!.retrying).toBe(true);
    expect([s.slow, s.rateLimited, s.status]).toEqual(['p95 call time 31 s', 'waited 70 s', 'paused_budget']);
    expect(s.cost).toEqual({ spent: 0.5, per_sheet: 0.001, cached_pct: 0.4 });
    const recovered = applyEvents(s, [
      [{ t: 4, type: 'notice', kind: 'recovered', detail: 'slow', sheet_id: null }, 7],
    ]);
    expect([recovered.slow, recovered.rateLimited]).toEqual([null, 'waited 70 s']);
  });

  it('marks an end-of-run retry and a first call that hung as retrying; ignores repeated events', () => {
    const done = feed([
      { t: 1, type: 'sheet_done', row: { ...f.feedRow, status: 'error', error: 'no answer' } },
    ]);
    const again = applyEvents(done, [[tool(1, 'page 2', 5), 2]]); // the error sheet tried again (03 §7)
    expect(again.rows.get(1)).toMatchObject({ running: true, retrying: true });
    const hung = feed([{ t: 1, type: 'notice', kind: 'retrying', detail: 'the call hung', sheet_id: 9 }]);
    expect(hung.rows.get(9)).toMatchObject({ catalog: '#9', running: true, retrying: true });
    expect(hung.order).toEqual([9]);
    const named = applyEvents(hung, [[tool(9, 'check: all pass', 2), 2]]);
    expect(named.rows.get(9)!.catalog).toBe('TEST9');
    const repeated = applyEvents(named, [[tool(9, 'check: all pass', 2), 2]]); // id 2 again
    expect(repeated.rows.get(9)!.trail).toHaveLength(1);
  });
});
