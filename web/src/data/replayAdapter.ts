// The public replay (02 §5, TRD §6): the recorded runs' static files under `replay/runs/<run_id>/`
// (index.json lists them; U6b), played back at 1× or 20×, $0, no API. Read-only: every write throws ReadOnlyError and the screens show "Replay: read-only".
import type {
  DataAdapter,
  ExportKind,
  QueueFilter,
  ReplayRunChoice,
  ReplayStartInfo,
  SourceLines,
  StreamOptions,
} from './adapter';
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

/** index.json (TRD §6, U6b): the runs this replay holds; sheet ids are unique across runs. */
interface ReplayIndex {
  default: string;
  budget: BudgetOut;
  runs: (ReplayRunChoice & { sheet_ids: number[] })[];
}

/** A missing file reads as a 404 the screens already handle (Sheet detail shows "not found"). */
const notFound = (what: string) => new Error(`replay file ${what}: 404`);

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

  // which run each sheet belongs to (index.json), filled before any per-sheet call (pageUrl is sync)
  let runOfSheet = new Map<number, string>();
  const index = () =>
    fetchJson<ReplayIndex>('index.json').then((ix) => {
      runOfSheet = new Map(ix.runs.flatMap((r) => r.sheet_ids.map((id) => [id, r.id] as const)));
      return ix;
    });
  const dir = (runId: string) => `runs/${encodeURIComponent(runId)}/`;
  /** The run's folder, or a 404 for a run the replay doesn't hold (never another run's files). */
  const runDir = async (runId: string) => {
    if (!(await index()).runs.some((r) => r.id === runId)) throw notFound(`${dir(runId)}run.json`);
    return dir(runId);
  };

  // per sheet (ids are unique across runs): which pages have renders, a lines file, a public trace
  const pages = new Map<number, number[]>();
  const withLines = new Set<number>();
  const withTraces = new Set<number>();
  const run = (runId: string) =>
    runDir(runId)
      .then((d) => fetchJson<ReplayRun>(`${d}run.json`))
      .then((r) => {
        // required: a replay exported before these lists existed must be re-exported, never silently degraded
        if (!Array.isArray(r.replay.lines) || !Array.isArray(r.replay.traces))
          throw new Error('run.json is from an older replay-export: run `backlog replay-export` again');
        for (const [id, p] of Object.entries(r.replay.pages)) pages.set(Number(id), p);
        r.replay.lines.forEach((id) => withLines.add(id));
        r.replay.traces.forEach((id) => withTraces.add(id));
        return r;
      });
  /** The folder of the run holding a sheet, with that run's page lists loaded. */
  const sheetDir = async (sheetId: number) => {
    await index();
    const runId = runOfSheet.get(sheetId);
    if (!runId) throw notFound(`sheets/${sheetId}.json`);
    await run(runId);
    return dir(runId);
  };
  const events = (runId: string): Promise<RunEvent[]> =>
    runDir(runId).then((d) =>
      once(`${d}events.jsonl`, async () =>
        (await fetchText(`${d}events.jsonl`))
          .split('\n')
          .filter((line) => line.trim())
          .map((line) => JSON.parse(line) as RunEvent),
      ),
    );

  const readOnly = (what: string) => () => Promise.reject(new ReadOnlyError(what));

  return {
    mode: 'replay',
    defaultRunId: async () => (await index()).default,
    replayRuns: async () =>
      (await index()).runs.map(({ id, label, corpus, n_sheets }) => ({ id, label, corpus, n_sheets })),
    getRun: (runId) => run(runId),
    replayStart: async (runId) => fetchJson<ReplayStartInfo>(`${await runDir(runId)}start.json`),
    async getSheets(runId, opts = {}): Promise<SheetsPage> {
      const latest = new Map<number, FeedRow>();
      for (const e of await events(runId)) {
        if (e.type === 'sheet_done' && isFeedRow(e.row)) {
          latest.delete(e.row.id); // a retried sheet moves to its newest place (plan D14)
          latest.set(e.row.id, e.row);
        }
      }
      const rows = [...latest.values()].reverse().filter((r) => !opts.status || r.status === opts.status);
      return { rows, next_cursor: null };
    },
    async getSheet(sheetId) {
      // pageUrl needs the run's page list before a screen asks for a page
      return fetchJson<SheetDetail>(`${await sheetDir(sheetId)}sheets/${sheetId}.json`);
    },
    async getQueue(runId, filter: QueueFilter = {}): Promise<QueueOut> {
      await run(runId); // as getSheet: page renders are known before the queue's pages are shown
      return filterQueue(await fetchJson<QueueOut>(`${dir(runId)}queue.json`), filter);
    },
    getBudget: async () => (await index()).budget,
    getCorpora: async () => [],
    getEvidence: () => fetchJson<EvidenceOut>('evidence.json'),
    getRegister: async () => [],
    async maximoPreview(runId, catalog) {
      // maximo_preview.json (U11): one motor's rows from the recorded run's maximo.csv; any other motor, or
      // a run without the file (the cross-vendor run), is "not in this replay" (null), never "no rows"
      try {
        const d = await runDir(runId);
        const p = await fetchJson<{ catalog: string; rows: MaximoRowOut[] }>(`${d}maximo_preview.json`);
        return p.catalog === catalog ? p.rows : null;
      } catch {
        return null;
      }
    },
    streamEvents(runId, onEvent, opts: StreamOptions = {}) {
      // Paced by the wall clock, not by chained gaps: each tick sends every event whose `t` the recording
      // has reached, so timer lateness never adds up and 20× is 20× even where events are ms apart.
      let stopped = false;
      let timer: ReturnType<typeof setInterval> | undefined;
      const speed = opts.speed ?? 1;
      events(runId).then(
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
    pageUrl: (sheetId, page) => {
      const runId = runOfSheet.get(sheetId);
      return runId && pages.get(sheetId)?.includes(page)
        ? `${base}${dir(runId)}pages/${sheetId}/${page}.png`
        : null;
    },
    async boxes(sheetId, page, text) {
      try {
        const d = await sheetDir(sheetId);
        return (await fetchJson<Boxes>(`${d}boxes/${sheetId}/${page}.json`))[text] ?? [];
      } catch {
        return []; // no precomputed boxes: no box (never a guess)
      }
    },
    // the small export files ship with the replay (Bhargavi, Nov 29); the full token trace (179 MB) doesn't
    exportUrl: (runId: string, kind: ExportKind, includeQueued = false) => {
      if (kind === 'trace.jsonl') return null;
      const name =
        includeQueued && kind.startsWith('maximo.')
          ? kind.replace('maximo.', 'maximo_incl_unverified.')
          : kind;
      return `${base}${dir(runId)}exports/${name}`;
    },
    sourcePdfUrl: (_sheetId, sourceUrl) => sourceUrl,
    // public traces are exported for the demo sheets (the ones with renders) only (plan U11)
    traceUrl: (sheetId) => {
      const runId = runOfSheet.get(sheetId);
      return runId && withTraces.has(sheetId) ? `${base}${dir(runId)}traces/${sheetId}.jsonl` : null;
    },
    async sourceLines(sheetId) {
      try {
        const d = await sheetDir(sheetId);
        if (!withLines.has(sheetId)) return {};
        return await fetchJson<SourceLines>(`${d}lines/${sheetId}.json`);
      } catch {
        return {}; // a sheet with renders (or a values-only run) has no lines file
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
    checkUpload: readOnly('checking a new datasheet'),
    checkStart: readOnly('checking a new datasheet'),
    checkExplain: readOnly('checking a new datasheet'),
    checkResult: readOnly('checking a new datasheet'),
    checkDecide: readOnly('checking a new datasheet'),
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
