// @vitest-environment node
// Phase 3 U6: the live and replay adapters return the same shapes for one fixture run (07 §7).
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from 'vitest';

import * as f from '../test/fixtures';
import { ReadOnlyError } from './adapter';
import { detailText, liveAdapter } from './liveAdapter';
import { createReplayAdapter, filterQueue, isReplayRun } from './replayAdapter';
import type { RunEvent } from './types';

const API = 'http://127.0.0.1:8000';
const REPLAY = 'http://replay.test/replay/';
const RUN_DIR = `${REPLAY}runs/${f.RUN_ID}/`; // each recorded run in its own folder (U6b, TRD §6)
const OTHER = 'xvendor-test';
const OTHER_DIR = `${REPLAY}runs/${OTHER}/`;
const index = {
  default: f.RUN_ID,
  budget: f.budget,
  runs: [
    { id: f.RUN_ID, label: 'Baldor full run', corpus: 'baldor', n_sheets: 2, sheet_ids: [1, 2] },
    { id: OTHER, label: 'Other vendors', corpus: 'xvendor', n_sheets: 1, sheet_ids: [7] },
  ],
};
const posts: { url: string; header: string | null }[] = [];
const sheetQueries: string[] = [];

const server = setupServer(
  http.get(`${API}/runs/${f.RUN_ID}`, () => HttpResponse.json(f.run)),
  http.get(`${API}/runs/${f.RUN_ID}/sheets`, ({ request }) => {
    sheetQueries.push(new URL(request.url).search);
    return HttpResponse.json({ rows: [f.feedRow], next_cursor: 'abc' });
  }),
  http.get(`${API}/sheets/1`, () => HttpResponse.json(f.sheet)),
  http.get(`${API}/queue`, ({ request }) =>
    HttpResponse.json(
      new URL(request.url).searchParams.get('cause') === 'printed_zero'
        ? { ...f.queue, n_items: 0, groups: [] }
        : f.queue,
    ),
  ),
  http.get(`${API}/budget`, () => HttpResponse.json(f.budget)),
  http.get(`${API}/sheets/1/pages/2/boxes`, ({ request }) =>
    HttpResponse.json(new URL(request.url).searchParams.get('text') === 'XPFC' ? f.boxes.XPFC : []),
  ),
  http.post(`${API}/flags/10/resolve`, ({ request }) => {
    posts.push({ url: request.url, header: request.headers.get('X-Backlog') });
    return HttpResponse.json({ flag_ids: [10], status: 'accepted', value_after: 'XPFC' });
  }),
  http.post(`${API}/runs`, () =>
    HttpResponse.json({ detail: 'estimate $9 is above the $2 left' }, { status: 409 }),
  ),
  http.post(`${API}/runs/estimate`, () =>
    HttpResponse.json(
      {
        detail: [
          { loc: ['body', 'corpus'], msg: "Input should be 'baldor' or 'dev'", type: 'literal_error' },
        ],
      },
      { status: 422 },
    ),
  ),
  http.get(`${REPLAY}index.json`, () => HttpResponse.json(index)),
  http.get(`${RUN_DIR}run.json`, () => HttpResponse.json(f.replayRun)),
  http.get(`${RUN_DIR}events.jsonl`, () =>
    HttpResponse.text(f.events.map((e) => JSON.stringify(e)).join('\n')),
  ),
  http.get(`${RUN_DIR}sheets/1.json`, () => HttpResponse.json(f.sheet)),
  http.get(`${RUN_DIR}queue.json`, () => HttpResponse.json(f.queue)),
  http.get(`${RUN_DIR}boxes/1/2.json`, () => HttpResponse.json(f.boxes)),
);

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }));
afterEach(() => {
  server.resetHandlers();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});
afterAll(() => server.close());

const replay = () => createReplayAdapter(REPLAY);

describe('both adapters', () => {
  it('return the same shapes for the same run', async () => {
    const live = liveAdapter;
    const rec = replay();
    expect((await rec.getRun(f.RUN_ID)).id).toBe((await live.getRun(f.RUN_ID)).id);
    expect(Object.keys(await rec.getRun(f.RUN_ID))).toEqual(expect.arrayContaining(Object.keys(f.run)));
    expect(isReplayRun(await rec.getRun(f.RUN_ID))).toBe(true);
    expect(isReplayRun(await live.getRun(f.RUN_ID))).toBe(false);
    expect(await rec.getSheet(1)).toEqual(await live.getSheet(1));
    expect(await rec.getQueue(f.RUN_ID)).toEqual(await live.getQueue(f.RUN_ID));
    expect(await rec.getBudget()).toEqual(await live.getBudget());
    expect(await rec.boxes(1, 2, 'XPFC')).toEqual(await live.boxes(1, 2, 'XPFC'));
    expect(await rec.boxes(1, 2, 'TEFC')).toEqual(await live.boxes(1, 2, 'TEFC'));
  });
});

describe('liveAdapter', () => {
  it('pages sheets and filters the queue through the API', async () => {
    const page = await liveAdapter.getSheets(f.RUN_ID, { status: 'error', cursor: 'xyz' });
    expect(page.next_cursor).toBe('abc');
    expect(sheetQueries).toEqual(['?status=error&cursor=xyz']);
    expect((await liveAdapter.getQueue(f.RUN_ID, { cause: 'printed_zero' })).n_items).toBe(0);
  });

  it('sends the write header and turns API refusals into errors with the reason', async () => {
    await liveAdapter.resolveFlag(10, { action: 'accept' });
    expect(posts).toEqual([{ url: `${API}/flags/10/resolve`, header: '1' }]);
    await expect(liveAdapter.startRun({ corpus: 'baldor', concurrency: 32 })).rejects.toMatchObject({
      status: 409,
      message: 'estimate $9 is above the $2 left',
    });
    await expect(liveAdapter.estimate({ corpus: 'baldor' })).rejects.toMatchObject({
      status: 422,
      message: "Input should be 'baldor' or 'dev'",
    });
    expect(detailText([{ msg: 'a' }, { msg: 'b' }])).toBe('a; b');
  });

  it('streams with ids, reports a lost connection, and leaves closing to the server (204)', () => {
    const sources: FakeEventSource[] = [];
    class FakeEventSource {
      static CLOSED = 2;
      readyState = 1;
      listeners = new Map<string, (m: MessageEvent<string>) => void>();
      closed = false;
      constructor(readonly url: string) {
        sources.push(this);
      }
      addEventListener(type: string, fn: (m: MessageEvent<string>) => void) {
        this.listeners.set(type, fn);
      }
      close() {
        this.closed = true;
        this.readyState = FakeEventSource.CLOSED;
      }
      emit(event: RunEvent, id: number) {
        this.listeners.get(event.type)!({
          data: JSON.stringify(event),
          lastEventId: String(id),
        } as MessageEvent<string>);
      }
    }
    vi.stubGlobal('EventSource', FakeEventSource);
    const got: [string, number][] = [];
    const errors: (string | null)[] = [];
    const stop = liveAdapter.streamEvents(f.RUN_ID, (e, id) => got.push([e.type, id]), {
      from: 4,
      onError: (m) => errors.push(m),
    });
    const source = sources[0]!;
    expect(source.url).toBe(`${API}/runs/${f.RUN_ID}/events?from=4`);
    source.emit(f.events[4]!, 5);
    source.emit(f.events[5]!, 6); // a final status: a resumed run may still follow, so the stream stays open
    expect(got).toEqual([
      ['sheet_done', 5],
      ['status', 6],
    ]);
    expect(source.closed).toBe(false);
    // the server ends a finished run's stream: the browser's 'error' then is normal, not a lost connection
    source.listeners.get('error')!({} as MessageEvent<string>);
    expect(errors).toEqual([]);
    // a resumed run: a new 'running' status, then a real drop, then the connection is back
    source.emit({ t: 4, type: 'status', status: 'running' }, 7);
    source.listeners.get('error')!({} as MessageEvent<string>);
    expect(errors).toEqual(['connection lost; reconnecting']);
    source.listeners.get('open')!({} as MessageEvent<string>);
    expect(errors).toEqual(['connection lost; reconnecting', null]); // null: clear the banner
    stop();
    expect(source.closed).toBe(true);
  });
});

describe('replayAdapter', () => {
  it('plays events on the recording clock at the chosen speed, ids = line numbers', async () => {
    const rec = replay();
    await rec.getSheets(f.RUN_ID); // events cached before the clock is faked
    vi.useFakeTimers();
    const got: number[] = [];
    rec.streamEvents(f.RUN_ID, (_e, id) => got.push(id), { speed: 20 });
    await vi.advanceTimersByTimeAsync(0);
    expect(got).toEqual([1]); // t 0.1
    await vi.advanceTimersByTimeAsync(50); // 1.0 s of recording at 20x: t 1.1 reached
    expect(got).toEqual([1, 2]); // t 1.0, not yet the t-2.0 pair
    await vi.advanceTimersByTimeAsync(50); // t 2.1 reached: both t-2.0 events arrive together
    expect(got).toEqual([1, 2, 3, 4]);
    await vi.advanceTimersByTimeAsync(100);
    expect(got).toEqual([1, 2, 3, 4, 5, 6]);
  });

  it('stops part-way and starts from a later event', async () => {
    const rec = replay();
    await rec.getSheets(f.RUN_ID);
    vi.useFakeTimers();
    const got: number[] = [];
    const stop = rec.streamEvents(f.RUN_ID, (_e, id) => got.push(id), { speed: 1 });
    await vi.advanceTimersByTimeAsync(1000); // t 0.1 → 1.1
    expect(got).toEqual([1, 2]);
    stop();
    await vi.advanceTimersByTimeAsync(10_000);
    expect(got).toEqual([1, 2]); // nothing after stop
    const later: number[] = [];
    rec.streamEvents(f.RUN_ID, (_e, id) => later.push(id), { from: 4, speed: 1 });
    await vi.advanceTimersByTimeAsync(0);
    expect(later).toEqual([5, 6]);
  });

  it('reports unreadable events and can fetch again after a failure', async () => {
    server.use(
      http.get(`${RUN_DIR}events.jsonl`, () => new HttpResponse(null, { status: 404 }), { once: true }),
    );
    const rec = replay();
    const errors: (string | null)[] = [];
    rec.streamEvents(f.RUN_ID, () => undefined, { onError: (m) => errors.push(m) });
    await vi.waitFor(() => expect(errors).toHaveLength(1));
    expect(errors[0]).toContain(`replay file runs/${f.RUN_ID}/events.jsonl: 404`);
    expect((await rec.getSheets(f.RUN_ID)).rows).toHaveLength(2); // the failed fetch wasn't cached
  });

  it('knows which pages have renders once the queue has arrived (no run.json race)', async () => {
    const rec = replay();
    await rec.getQueue(f.RUN_ID); // a cold deep link: the queue is the first thing asked for
    expect(rec.pageUrl(1, 2)).toBe(`${RUN_DIR}pages/1/2.png`);
  });

  it('keeps the newest row per sheet, newest first, and filters errors', async () => {
    const page = await replay().getSheets(f.RUN_ID);
    expect(page.rows.map((r) => r.id)).toEqual([2, 1]);
    expect((await replay().getSheets(f.RUN_ID, { status: 'error' })).rows).toEqual([]);
  });

  it('is read-only, offers the shipped exports (not the full trace), renders only recorded pages', async () => {
    const rec = replay();
    await rec.getRun(f.RUN_ID);
    await expect(rec.resolveFlag(10, { action: 'accept' })).rejects.toBeInstanceOf(ReadOnlyError);
    await expect(rec.startRun({ corpus: 'baldor', concurrency: 32 })).rejects.toThrow('Replay: read-only');
    expect(rec.exportUrl(f.RUN_ID, 'maximo.xlsx')).toBe(`${RUN_DIR}exports/maximo.xlsx`);
    expect(rec.exportUrl(f.RUN_ID, 'maximo.csv', true)).toBe(`${RUN_DIR}exports/maximo_incl_unverified.csv`);
    expect(rec.exportUrl(f.RUN_ID, 'trace.jsonl')).toBeNull();
    expect(rec.pageUrl(1, 2)).toBe(`${RUN_DIR}pages/1/2.png`);
    expect(rec.pageUrl(1, 3)).toBeNull(); // no render: the screen shows the source line instead (03 §5)
    expect(rec.sourcePdfUrl(1, 'https://example.invalid/TEST1.pdf')).toBe(
      'https://example.invalid/TEST1.pdf',
    );
  });

  it('refuses a run.json from an older export instead of quietly showing less', async () => {
    const old: Record<string, unknown> = { ...f.replayRun.replay };
    delete old.lines;
    delete old.traces;
    server.use(http.get(`${RUN_DIR}run.json`, () => HttpResponse.json({ ...f.replayRun, replay: old })));
    await expect(replay().getRun(f.RUN_ID)).rejects.toThrow('older replay-export');
  });

  it('asks only for the lines files run.json lists (no 404s for the rest)', async () => {
    const asked: string[] = [];
    server.use(
      http.get(`${RUN_DIR}lines/:id`, ({ params }) => {
        asked.push(String(params.id));
        return HttpResponse.json({ frame: [{ page: 2, value: '213T', line: 'Frame 213T' }] });
      }),
    );
    const rec = replay();
    expect(await rec.sourceLines(1)).toEqual({});
    expect((await rec.sourceLines(2)).frame).toHaveLength(1);
    expect(asked).toEqual(['2.json']);
  });

  it('holds several runs: the index default, the switch list, each run read from its own folder', async () => {
    const asked: string[] = [];
    const listen = ({ request }: { request: Request }) => void asked.push(request.url);
    server.events.on('request:start', listen);
    const otherRun = {
      ...f.replayRun,
      id: OTHER,
      corpus: 'xvendor',
      replay: { ...f.replayRun.replay, pages: {}, lines: [], traces: [] }, // values only (02 §5)
    };
    server.use(
      http.get(`${OTHER_DIR}run.json`, () => HttpResponse.json(otherRun)),
      http.get(`${OTHER_DIR}sheets/7.json`, () =>
        HttpResponse.json({ ...f.sheet, sheet: { ...f.sheet.sheet, id: 7, run_id: OTHER } }),
      ),
      http.get(`${OTHER_DIR}queue.json`, () => HttpResponse.json({ ...f.queue, n_items: 0, groups: [] })),
      http.get(`${OTHER_DIR}maximo_preview.json`, () => new HttpResponse(null, { status: 404 })),
    );
    const rec = replay();
    expect(await rec.defaultRunId()).toBe(f.RUN_ID);
    expect(await rec.replayRuns()).toEqual([
      { id: f.RUN_ID, label: 'Baldor full run', corpus: 'baldor', n_sheets: 2 },
      { id: OTHER, label: 'Other vendors', corpus: 'xvendor', n_sheets: 1 },
    ]);
    expect((await rec.getRun(OTHER)).id).toBe(OTHER);
    expect((await rec.getQueue(OTHER)).n_items).toBe(0);
    expect((await rec.getSheet(7)).sheet.run_id).toBe(OTHER); // a deep link finds the sheet's run
    expect(rec.pageUrl(7, 2)).toBeNull(); // no renders in a values-only run
    expect(rec.traceUrl(7)).toBeNull();
    expect(await rec.sourceLines(7)).toEqual({});
    expect(await rec.maximoPreview(OTHER, 'CEBM3710T')).toBeNull(); // not in this replay, not "no rows"
    expect(rec.exportUrl(OTHER, 'maximo.csv')).toBe(`${OTHER_DIR}exports/maximo.csv`);
    server.events.removeListener('request:start', listen);
    // the switch loads the other run's files only (U6b)
    expect(asked.filter((u) => u !== `${REPLAY}index.json` && !u.startsWith(OTHER_DIR))).toEqual([]);
  });

  it("a run or sheet the replay does not hold is a 404, never another run's files", async () => {
    const rec = replay();
    await expect(rec.getRun('nope-1')).rejects.toThrow(/: 404$/);
    await expect(rec.getSheet(99)).rejects.toThrow(/: 404$/); // Sheet detail shows "not found"
    expect(rec.pageUrl(99, 1)).toBeNull();
  });

  it('filters the recorded queue like the API and recounts', () => {
    const only = filterQueue(f.queue, { field: 'frame' });
    expect(only.n_items).toBe(1);
    expect(only.groups[0]!.causes[0]!.sheets_with_cause).toBe(1);
    expect(filterQueue(f.queue, { type: 'check_fail' }).groups).toEqual([]);
    expect(filterQueue(f.queue, { cause: 'printed_zero' }).n_items).toBe(0);
  });
});
