// The live app: `backlog serve` on 127.0.0.1 (TRD §3). Every write sends `X-Backlog: 1` (the API refuses
// writes without it: no other website can start a run). Events come over SSE; the server ends the stream
// when the run's file ends on a final status and answers the reconnect with 204, so the browser stops.
import type { DataAdapter, ExportKind, QueueFilter, StreamOptions } from './adapter';
import { FINAL_STATUSES } from './types';
import type {
  BudgetOut,
  CheckDecision,
  CheckResultOut,
  CheckUploadOut,
  CorpusOut,
  EvidenceOut,
  EstimateIn,
  EstimateOut,
  MaximoRowOut,
  PatternIn,
  PatternOut,
  QueueOut,
  Rect,
  RegisterLoadOut,
  RegisterSourceOut,
  ResolveIn,
  ResolveOut,
  RunActionOut,
  RunEvent,
  RunOut,
  SheetDetail,
  SheetsPage,
  StartIn,
  UndoOut,
} from './types';

export const API_BASE: string = import.meta.env.VITE_API_BASE ?? 'http://127.0.0.1:8000';
const LAST_RUN_KEY = 'backlog.lastRun';
const EVENT_TYPES: RunEvent['type'][] = ['tool_call', 'sheet_done', 'cost', 'status', 'notice'];

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, init);
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const body: unknown = await response.json();
      if (body && typeof body === 'object' && 'detail' in body) detail = detailText(body.detail);
    } catch {
      // not JSON: keep the status text
    }
    throw new ApiError(response.status, detail);
  }
  return (await response.json()) as T;
}

/** FastAPI's detail: a string, or (422) a list of {loc, msg} problems. */
export function detailText(detail: unknown): string {
  if (Array.isArray(detail)) {
    return detail
      .map((d: unknown) => (d && typeof d === 'object' && 'msg' in d ? String(d.msg) : JSON.stringify(d)))
      .join('; ');
  }
  return typeof detail === 'string' ? detail : JSON.stringify(detail);
}

function post<T>(path: string, body?: unknown): Promise<T> {
  return request<T>(path, {
    method: 'POST',
    headers: { 'X-Backlog': '1', ...(body === undefined ? {} : { 'Content-Type': 'application/json' }) },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}

function query(params: Record<string, string | undefined | null>): string {
  const entries = Object.entries(params).filter((e): e is [string, string] => e[1] != null && e[1] !== '');
  return entries.length ? `?${new URLSearchParams(entries).toString()}` : '';
}

export function rememberRun(runId: string): void {
  try {
    localStorage.setItem(LAST_RUN_KEY, runId);
  } catch {
    // storage blocked: the URL still carries the run
  }
}

export const liveAdapter: DataAdapter = {
  mode: 'live',
  async defaultRunId() {
    try {
      return localStorage.getItem(LAST_RUN_KEY) ?? import.meta.env.VITE_DEFAULT_RUN ?? null;
    } catch {
      return import.meta.env.VITE_DEFAULT_RUN ?? null;
    }
  },
  replayRuns: async () => [], // live runs are opened from Start run and the URL
  replayStart: async () => null,
  getRun: (runId) => request<RunOut>(`/runs/${encodeURIComponent(runId)}`),
  getSheets: (runId, opts = {}) =>
    request<SheetsPage>(
      `/runs/${encodeURIComponent(runId)}/sheets${query({ status: opts.status, cursor: opts.cursor })}`,
    ),
  getSheet: (sheetId) => request<SheetDetail>(`/sheets/${sheetId}`),
  getQueue: (runId, filter: QueueFilter = {}) =>
    request<QueueOut>(`/queue${query({ run: runId, ...filter })}`),
  getBudget: () => request<BudgetOut>('/budget'),
  getCorpora: () => request<CorpusOut[]>('/corpora'),
  getEvidence: () => request<EvidenceOut>('/evidence'),
  getRegister: () => request<RegisterSourceOut[]>('/register'),
  maximoPreview: (runId, catalog) =>
    request<MaximoRowOut[]>(`/runs/${encodeURIComponent(runId)}/maximo-preview${query({ catalog })}`),
  streamEvents(runId, onEvent, opts: StreamOptions = {}) {
    const url = `${API_BASE}/runs/${encodeURIComponent(runId)}/events${query({ from: opts.from?.toString() })}`;
    // The server ends the stream when the file ends on a final status and answers the browser's
    // reconnect with 204, which stops EventSource; closing here on the first final status would cut off
    // a resumed run (more events after a "done"), so the screen only closes it when it leaves.
    const source = new EventSource(url);
    let endedFinal = false; // the last status seen was final: an end of stream is normal, not a lost connection
    let lost = false;
    const handle = (message: MessageEvent<string>) => {
      const event = JSON.parse(message.data) as RunEvent;
      if (event.type === 'status') endedFinal = FINAL_STATUSES.includes(event.status);
      onEvent(event, Number(message.lastEventId));
    };
    for (const type of EVENT_TYPES) source.addEventListener(type, handle);
    source.addEventListener('error', () => {
      if (endedFinal || source.readyState === EventSource.CLOSED) return;
      lost = true;
      opts.onError?.('connection lost; reconnecting');
    });
    source.addEventListener('open', () => {
      if (lost) opts.onError?.(null); // back: the screen clears its banner
      lost = false;
    });
    return () => source.close();
  },
  pageUrl: (sheetId, page) => `${API_BASE}/sheets/${sheetId}/pages/${page}.png`,
  boxes: (sheetId, page, text) => request<Rect[]>(`/sheets/${sheetId}/pages/${page}/boxes${query({ text })}`),
  exportUrl: (runId, kind: ExportKind, includeQueued = false) =>
    `${API_BASE}/exports/${encodeURIComponent(runId)}/${kind}${includeQueued ? '?include_queued=true' : ''}`,
  sourcePdfUrl: (sheetId) => `${API_BASE}/sheets/${sheetId}/pdf`,
  traceUrl: (sheetId) => `${API_BASE}/sheets/${sheetId}/trace`,
  sourceLines: async () => ({}), // live always has page renders
  estimate: (body: EstimateIn) => post<EstimateOut>('/runs/estimate', body),
  startRun: (body: StartIn) => post<RunActionOut>('/runs', body),
  pause: (runId) => post<RunActionOut>(`/runs/${encodeURIComponent(runId)}/pause`),
  resume: (runId) => post<RunActionOut>(`/runs/${encodeURIComponent(runId)}/resume`),
  resolveFlag: (flagId, body: ResolveIn) => post<ResolveOut>(`/flags/${flagId}/resolve`, body),
  resolvePattern: (body: PatternIn) => post<PatternOut>('/patterns/resolve', body),
  undoPattern: (bulkId) => post<UndoOut>('/patterns/undo', { bulk_id: bulkId }),
  checkUpload(file) {
    const form = new FormData();
    form.append('file', file);
    return request<CheckUploadOut>('/sheets/check', {
      method: 'POST',
      headers: { 'X-Backlog': '1' },
      body: form,
    });
  },
  checkStart: (uploadId) => post<RunActionOut>(`/sheets/check/${encodeURIComponent(uploadId)}/run`),
  checkExplain: (runId) => post<RunActionOut>(`/sheets/check/runs/${encodeURIComponent(runId)}/explain`),
  checkResult: (runId) => request<CheckResultOut>(`/sheets/check/runs/${encodeURIComponent(runId)}`),
  checkDecide: (runId, body) =>
    post<CheckDecision>(`/sheets/check/runs/${encodeURIComponent(runId)}/decide`, body),
  loadRegister(source, file) {
    const form = new FormData();
    form.append('source', source);
    if (file) form.append('file', file);
    return request<RegisterLoadOut>('/register/load', {
      method: 'POST',
      headers: { 'X-Backlog': '1' },
      body: form,
    });
  },
};
