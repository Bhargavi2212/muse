// The Live run feed (02 §4.2, plan D13/D14): the run's events, from the first, folded into rows newest first,
// the latest cost, the run status and the notices. The same path serves a live run, a finished run and the
// replay. Events are applied in batches (one state update per FLUSH_MS), so 10,000 events stay smooth.
import { useEffect, useRef, useState } from 'react';

import type { DataAdapter } from '../data/adapter';
import type { FeedRow, RunEvent, RunStatus } from '../data/types';
import { isFeedRow } from '../data/types';

const FLUSH_MS = 100;

/** A finished sheet (its FeedRow) or one still running (its tool calls so far). */
export interface LiveRow extends FeedRow {
  running: boolean;
  retrying: boolean;
}

export interface FeedState {
  order: number[]; // sheet ids, newest first (a running sheet is placed when its first event arrives)
  rows: Map<number, LiveRow>;
  status: RunStatus | null;
  cost: { spent: number; per_sheet: number; cached_pct: number } | null;
  slow: string | null; // notice text while the API is slow (03 §7)
  rateLimited: string | null;
  lastId: number;
}

export const emptyFeed = (): FeedState => ({
  order: [],
  rows: new Map(),
  status: null,
  cost: null,
  slow: null,
  rateLimited: null,
  lastId: 0,
});

function runningRow(id: number, catalog: string): LiveRow {
  return {
    id,
    catalog,
    status: 'running',
    motor_type: null,
    n_flags_queued: 0,
    n_tool_calls: 0,
    cost_usd: null,
    seconds: null,
    error: null,
    values: {},
    trail: [],
    running: true,
    retrying: false,
  };
}

/** Fold a batch of events into a new state (pure; the arrays and map are copied once per batch). */
export function applyEvents(prev: FeedState, batch: [RunEvent, number][]): FeedState {
  if (batch.length === 0) return prev;
  const rows = new Map(prev.rows);
  let order = prev.order;
  let { status, cost, slow, rateLimited, lastId } = prev;
  const front: number[] = []; // ids moving to the top in this batch, newest last
  const moved = new Set<number>();
  const toFront = (id: number) => {
    if (moved.has(id)) front.splice(front.indexOf(id), 1);
    moved.add(id);
    front.push(id);
  };
  for (const [event, id] of batch) {
    if (id <= lastId) continue; // already applied (an overlapping reconnect)
    lastId = id;
    switch (event.type) {
      case 'tool_call': {
        const row = rows.get(event.sheet_id);
        if (!row || !row.running) {
          // a new sheet, or a finished one tried again (03 §7: error sheets are retried at the end of the
          // run): its trail restarts from this call
          rows.set(event.sheet_id, { ...runningRow(event.sheet_id, event.catalog), retrying: !!row });
          toFront(event.sheet_id);
        }
        const current = rows.get(event.sheet_id)!;
        rows.set(event.sheet_id, {
          ...current,
          catalog: event.catalog, // a row made by a retrying notice only knew the id
          n_tool_calls: current.n_tool_calls + 1,
          trail: [...current.trail, { kind: 'tool', label: event.note, type: null, field: null, count: 1 }],
        });
        break;
      }
      case 'sheet_done': {
        const row = event.row;
        const feed: FeedRow = isFeedRow(row)
          ? row
          : { ...runningRow(row.id, row.catalog), ...row, status: row.status as FeedRow['status'] };
        rows.set(row.id, { ...feed, running: false, retrying: false }); // the stored trail replaces the live one
        toFront(row.id);
        break;
      }
      case 'cost':
        cost = { spent: event.spent, per_sheet: event.per_sheet, cached_pct: event.cached_pct };
        break;
      case 'status':
        status = event.status;
        break;
      case 'notice':
        if (event.kind === 'slow') slow = event.detail;
        else if (event.kind === 'rate_limited') rateLimited = event.detail;
        else if (event.kind === 'recovered') {
          if (event.detail === 'slow') slow = null;
          else rateLimited = null;
        } else if (event.kind === 'retrying' && event.sheet_id !== null) {
          const row = rows.get(event.sheet_id);
          if (row?.running) rows.set(event.sheet_id, { ...row, retrying: true });
          else if (!row) {
            // the sheet's first call hung before any tool call: show it, by id until its catalog arrives
            rows.set(event.sheet_id, { ...runningRow(event.sheet_id, `#${event.sheet_id}`), retrying: true });
            toFront(event.sheet_id);
          }
        }
        break;
    }
  }
  if (front.length) {
    order = [...front.reverse(), ...prev.order.filter((id) => !moved.has(id))];
  }
  return { order, rows, status, cost, slow, rateLimited, lastId };
}

/** Streams `runId` from its first event; `speed` (replay) changes resume from the last event seen. */
export function useRunFeed(adapter: DataAdapter, runId: string | null, speed = 20) {
  const [feed, setFeed] = useState<FeedState>(emptyFeed);
  const [connection, setConnection] = useState<string | null>(null);
  const lastId = useRef(0);
  useEffect(() => {
    setFeed(emptyFeed());
    setConnection(null);
    lastId.current = 0;
  }, [runId]);
  useEffect(() => {
    if (!runId) return undefined;
    let pending: [RunEvent, number][] = [];
    const flush = () => {
      if (pending.length) {
        const batch = pending;
        pending = [];
        setFeed((prev) => applyEvents(prev, batch));
      }
    };
    const timer = setInterval(flush, FLUSH_MS);
    const stop = adapter.streamEvents(
      runId,
      (event, id) => {
        lastId.current = Math.max(lastId.current, id);
        pending.push([event, id]);
      },
      { from: lastId.current, speed, onError: setConnection },
    );
    return () => {
      stop();
      flush();
      clearInterval(timer);
    };
  }, [adapter, runId, speed]);
  return { feed, connection };
}
