// The public replay (02 §5, TRD §6): the recorded run's static files under `replay/`, played back at 1× or
// 20×, $0, no API. Read-only: every write throws ReadOnlyError and the screens show "Replay: read-only".
import type { DataAdapter, ExportKind, QueueFilter, SourceLines, StreamOptions } from './adapter';
import { ReadOnlyError } from './adapter';
import type {
  BudgetOut,
  EvidenceOut,
  FeedRow,
  MaximoRowOut,
  QueueOut,
  Rect,
  RunEvent,
  RunOut,
  SheetDetail,
  SheetsPage,
} from './types';
import { isFeedRow } from './types';

/** run.json: GET /runs/{id} plus what the replay needs to stand alone (written by `backlog replay-export`). */
export interface ReplayRun extends RunOut {
  replay: {
    recorded_at: string;
    duration_s: number;
    budget: BudgetOut;
    /** sheet id → page numbers with a render in pages/<id>/<n>.png (the ~40 demo sheets only). */
    pages: Record<string, number[]>;
    /** sheets with a lines/<id>.json (queued values' source lines, for sheets without renders) */
    lines: number[];
    /** sheets with a public trace in traces/<id>.jsonl */
    traces: number[];
  };
}

/** A run summary from run.json (the replay's run carries its `replay` block). */
export function isReplayRun(run: RunOut): run is ReplayRun {
  return 'replay' in run && typeof (run as { replay?: unknown }).replay === 'object';
}

type Boxes = Record<string, Rect[]>;
const REPLAY_TICK_MS = 50; // how often playback catches up with the recording's clock

export function createReplayAdapter(base: string = `${import.meta.env.BASE_URL}replay/`): DataAdapter {
  const cache = new Map<string, Promise<unknown>>();
  /** Fetched and parsed once; a failed fetch is forgotten so a retry can succeed. */
  const once = <T>(key: string, load: () => Promise<T>): Promise<T> => {
    if (!cache.has(key)) {
      const pending = load();
      cache.set(key, pending);
      pending.catch(() => cache.delete(key));
    }
    return cache.get(key) as Promise<T>;
  };
  const fetchText = async (path: string): Promise<string> => {
    const r = await fetch(`${base}${path}`);
    if (!r.ok) throw new Error(`replay file ${path}: ${r.status}`);
    return r.text();
  };
  const fetchJson = <T>(path: string): Promise<T> =>
    once(path, async () => JSON.parse(await fetchText(path)) as T);
  const events = (): Promise<RunEvent[]> =>
    once('events.jsonl', async () =>
      (await fetchText('events.jsonl'))
        .split('\n')
        .filter((line) => line.trim())
        .map((line) => JSON.parse(line) as RunEvent),
    );
  let pages: Record<string, number[]> = {}; // which pages have renders (pageUrl is sync: filled by run())
  let withLines = new Set<number>(); // which sheets have a lines file (never ask for one that isn't there)
  let withTraces = new Set<number>();
  const run = () =>
    fetchJson<ReplayRun>('run.json').then((r) => {
      pages = r.replay.pages;
      // required: a replay exported before these lists existed must be re-exported, never silently degraded
      if (!Array.isArray(r.replay.lines) || !Array.isArray(r.replay.traces))
        throw new Error('run.json is from an older replay-export: run `backlog replay-export` again');
      withLines = new Set(r.replay.lines);
      withTraces = new Set(r.replay.traces);
      return r;
    });

  const readOnly = (what: string) => () => Promise.reject(new ReadOnlyError(what));

  return {
    mode: 'replay',
    defaultRunId: async () => (await run()).id,
    getRun: async () => run(),
    async getSheets(_runId, opts = {}): Promise<SheetsPage> {
      const latest = new Map<number, FeedRow>();
      for (const e of await events()) {
        if (e.type === 'sheet_done' && isFeedRow(e.row)) {
          latest.delete(e.row.id); // a retried sheet moves to its newest place (plan D14)
          latest.set(e.row.id, e.row);
        }
      }
      const rows = [...latest.values()].reverse().filter((r) => !opts.status || r.status === opts.status);
      return { rows, next_cursor: null };
    },
    async getSheet(sheetId) {
      await run(); // pageUrl needs run.json's page list before a screen asks for a page
      return fetchJson<SheetDetail>(`sheets/${sheetId}.json`);
    },
    async getQueue(_runId, filter: QueueFilter = {}): Promise<QueueOut> {
      await run(); // as getSheet: page renders are known before the queue's pages are shown
      return filterQueue(await fetchJson<QueueOut>('queue.json'), filter);
    },
    getBudget: async () => (await run()).replay.budget,
    getCorpora: async () => [],
    getEvidence: () => fetchJson<EvidenceOut>('evidence.json'),
    getRegister: async () => [],
    async maximoPreview(_runId, catalog) {
      // maximo_preview.json (U11): one motor's rows from the recorded run's maximo.csv; any other motor, or
      // a replay without the file, is "not in this replay" (null), never "no rows" (that would be untrue)
      try {
        const p = await fetchJson<{ catalog: string; rows: MaximoRowOut[] }>('maximo_preview.json');
        return p.catalog === catalog ? p.rows : null;
      } catch {
        return null;
      }
    },
    streamEvents(_runId, onEvent, opts: StreamOptions = {}) {
      // Paced by the wall clock, not by chained gaps: each tick sends every event whose `t` the recording
      // has reached, so timer lateness never adds up and 20× is 20× even where events are ms apart.
      let stopped = false;
      let timer: ReturnType<typeof setInterval> | undefined;
      const speed = opts.speed ?? 1;
      events().then(
        (all) => {
          if (stopped) return;
          let i = opts.from ?? 0;
          const t0 = all[i]?.t ?? 0;
          const started = Date.now();
          const tick = () => {
            const reached = t0 + ((Date.now() - started) / 1000) * speed;
            while (!stopped && i < all.length && all[i]!.t <= reached) {
              i += 1; // first, so a throwing handler can't make the next tick send the same event again
              onEvent(all[i - 1]!, i); // ids are line numbers, as in the live stream
            }
            if (i >= all.length && timer) clearInterval(timer);
          };
          tick();
          if (i < all.length) timer = setInterval(tick, REPLAY_TICK_MS);
        },
        (error: unknown) => opts.onError?.(`replay events can't be read: ${String(error)}`),
      );
      return () => {
        stopped = true;
        if (timer) clearInterval(timer);
      };
    },
    pageUrl: (sheetId, page) =>
      pages[String(sheetId)]?.includes(page) ? `${base}pages/${sheetId}/${page}.png` : null,
    async boxes(sheetId, page, text) {
      try {
        return (await fetchJson<Boxes>(`boxes/${sheetId}/${page}.json`))[text] ?? [];
      } catch {
        return []; // no precomputed boxes: no box (never a guess)
      }
    },
    // the small export files ship with the replay (Bhargavi, Nov 29); the full token trace (179 MB) doesn't
    exportUrl: (_runId: string, kind: ExportKind, includeQueued = false) => {
      if (kind === 'trace.jsonl') return null;
      const name =
        includeQueued && kind.startsWith('maximo.')
          ? kind.replace('maximo.', 'maximo_incl_unverified.')
          : kind;
      return `${base}exports/${name}`;
    },
    sourcePdfUrl: (_sheetId, sourceUrl) => sourceUrl,
    // public traces are exported for the demo sheets (the ones with renders) only (plan U11)
    traceUrl: (sheetId) => (withTraces.has(sheetId) ? `${base}traces/${sheetId}.jsonl` : null),
    async sourceLines(sheetId) {
      await run();
      if (!withLines.has(sheetId)) return {};
      try {
        return await fetchJson<SourceLines>(`lines/${sheetId}.json`);
      } catch {
        return {}; // a sheet with renders has no lines file
      }
    },
    estimate: readOnly('an estimate'),
    startRun: readOnly('starting a run'),
    pause: readOnly('pausing'),
    resume: readOnly('resuming'),
    resolveFlag: readOnly('resolving a flag'),
    resolvePattern: readOnly('a pattern action'),
    undoPattern: readOnly('undoing a pattern action'),
    loadRegister: readOnly('loading a register'),
  };
}

/** The live API's queue filters, applied to the recorded queue (counts recomputed per cause and type). */
export function filterQueue(queue: QueueOut, filter: QueueFilter): QueueOut {
  const groups = queue.groups
    .filter((g) => !filter.type || g.type === filter.type)
    .map((g) => {
      const causes = g.causes
        .filter((c) => !filter.cause || c.cause === filter.cause)
        .map((c) => {
          const items = c.items.filter((i) => !filter.field || i.field === filter.field);
          return {
            ...c,
            items,
            n_items: items.length,
            sheets_with_cause: new Set(items.map((i) => i.sheet_id)).size,
          };
        })
        .filter((c) => c.n_items > 0);
      return { ...g, causes, n_items: causes.reduce((n, c) => n + c.n_items, 0) };
    })
    .filter((g) => g.n_items > 0);
  return { ...queue, groups, n_items: groups.reduce((n, g) => n + g.n_items, 0) };
}
