// The Live run stat strip (LiveRun mockup), computed from the feed so it grows as the run (or replay) plays.
import type { LiveRow } from '../hooks/useRunFeed';
import type { FeedState } from '../hooks/useRunFeed';

/** A run's corpus in words (Live run title, Export title). */
export const CORPUS_LABEL: Record<string, string> = {
  baldor: 'Baldor motors',
  dev: 'Dev set',
  folder: 'Folder',
};

export interface RunStats {
  done: number;
  errors: number;
  total: number;
  spent: number;
  perSheet: number;
  cachedShare: number;
  avgSeconds: number;
  toolCalls: number;
  queued: number; // contradiction + check_fail flags waiting for a person
  queuedRegister: number; // register_mismatch flags waiting
  judgements: number; // logged, not queued
  images: number;
}

export function runStats(feed: FeedState, total: number): RunStats {
  const finished: LiveRow[] = [];
  for (const row of feed.rows.values()) if (!row.running) finished.push(row);
  const done = finished.filter((r) => r.status === 'done');
  let toolCalls = 0;
  let queued = 0;
  let queuedRegister = 0;
  let judgements = 0;
  let images = 0;
  for (const row of feed.rows.values()) {
    toolCalls += row.n_tool_calls;
    for (const chip of row.trail) {
      if (chip.kind === 'queued') {
        if (chip.type === 'register_mismatch') queuedRegister += 1;
        else queued += 1;
      } else if (chip.kind === 'info' && chip.type === 'judgement') judgements += chip.count;
      else if (chip.kind === 'info' && chip.type === 'image_read') images += chip.count;
    }
  }
  const seconds = done.reduce((s, r) => s + (r.seconds ?? 0), 0);
  return {
    done: done.length,
    errors: finished.filter((r) => r.status === 'error').length,
    total,
    spent: feed.cost?.spent ?? 0,
    perSheet: feed.cost?.per_sheet ?? 0,
    cachedShare: feed.cost?.cached_pct ?? 0,
    avgSeconds: done.length ? seconds / done.length : 0,
    toolCalls,
    queued,
    queuedRegister,
    judgements,
    images,
  };
}
