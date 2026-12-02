// 07 §7 DataAdapter: the screens never call fetch directly. liveAdapter = the local API (`backlog serve`)
// + SSE; replayAdapter = the static files of a recorded run (TRD §6), read-only, $0.
import type {
  BudgetOut,
  CheckDecideIn,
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

export type ExportKind =
  'register.csv' | 'register.xlsx' | 'maximo.csv' | 'maximo.xlsx' | 'queue.csv' | 'report.md' | 'trace.jsonl';

/** Replay's lines/<sheet_id>.json (TRD §6): field → where each queued value of it is printed. */
export type SourceLines = Record<string, { page: number; value: string; line: string }[]>;

/** The queue filters the screens use (the API also takes `vendor`; no screen filters by vendor yet). */
export interface QueueFilter {
  type?: string;
  field?: string;
  cause?: string;
}

export interface StreamOptions {
  /** Live: resume after this event id. Replay: start here. */
  from?: number;
  /** Replay only: 1 or 20 (02 §5). */
  speed?: number;
  /** The stream can't be read (live: disconnected, the browser retries; replay: the file is missing);
   * `null`: it is back (live), so a banner can go. */
  onError?: (message: string | null) => void;
}

export class ReadOnlyError extends Error {
  constructor(what: string) {
    super(`Replay: read-only (${what} needs the live app)`);
    this.name = 'ReadOnlyError';
  }
}

/** A recorded run's start.json (Phase 4 U12): what the Start screen showed before the run. */
export interface ReplayStartInfo {
  est_usd: number;
  spent_usd: number;
  n_found: number;
  ac: number | null;
  dc_or_unclear: number | null;
  records: { source: string; sheets: number }[];
}

/** One run in the replay's index.json (TRD §6). */
export interface ReplayRunChoice {
  id: string;
  label: string;
  corpus: string;
  n_sheets: number;
}

export interface DataAdapter {
  readonly mode: 'live' | 'replay';
  /** The run the app opens on (replay: index.json's default; live: the last one opened here, else VITE_DEFAULT_RUN). */
  defaultRunId(): Promise<string | null>;
  /** The recorded runs a replay holds, for the header's run switch (U6b, TRD §6); live: none. */
  replayRuns(): Promise<ReplayRunChoice[]>;
  /** A recorded run's Start-screen numbers (U12); live: null (the live Start screen estimates). */
  replayStart(runId: string): Promise<ReplayStartInfo | null>;
  getRun(runId: string): Promise<RunOut>;
  getSheets(runId: string, opts?: { status?: string; cursor?: string | null }): Promise<SheetsPage>;
  getSheet(sheetId: number): Promise<SheetDetail>;
  getQueue(runId: string, filter?: QueueFilter): Promise<QueueOut>;
  getBudget(): Promise<BudgetOut>;
  getCorpora(): Promise<CorpusOut[]>;
  /** Evidence (02 §4.6): committed eval numbers with their source files. Replay: evidence.json. */
  getEvidence(): Promise<EvidenceOut>;
  /** Register sources in the store, with row counts (Start screen). */
  getRegister(): Promise<RegisterSourceOut[]>;
  /** The first rows of the run's maximo.csv for one motor (Export preview); null: replay doesn't hold it. */
  maximoPreview(runId: string, catalog: string): Promise<MaximoRowOut[] | null>;
  /** Calls `onEvent` for each event in order; returns a function that stops the stream. */
  streamEvents(
    runId: string,
    onEvent: (event: RunEvent, id: number) => void,
    opts?: StreamOptions,
  ): () => void;
  pageUrl(sheetId: number, page: number): string | null;
  boxes(sheetId: number, page: number, text: string): Promise<Rect[]>;
  exportUrl(runId: string, kind: ExportKind, includeQueued?: boolean): string | null;
  sourcePdfUrl(sheetId: number, sourceUrl: string | null): string | null;
  /** The sheet's public trace (TRD §4); replay has it for the demo sheets only. */
  traceUrl(sheetId: number): string | null;
  /** Replay, for sheets without page renders: the source text line(s) of each queued value (03 §5). */
  sourceLines(sheetId: number): Promise<SourceLines>;
  // writes: live only (replay throws ReadOnlyError)
  estimate(body: EstimateIn): Promise<EstimateOut>;
  startRun(body: StartIn): Promise<RunActionOut>;
  pause(runId: string): Promise<RunActionOut>;
  resume(runId: string): Promise<RunActionOut>;
  resolveFlag(flagId: number, body: ResolveIn): Promise<ResolveOut>;
  /** Phase 4 U3: every open card of one pattern (type + cause), one action; and its undo. */
  resolvePattern(body: PatternIn): Promise<PatternOut>;
  undoPattern(bulkId: string): Promise<UndoOut>;
  loadRegister(source: 'dev' | 'csv', file?: File): Promise<RegisterLoadOut>;
  /** Phase 4 U11, check a new datasheet: upload ($0), check it (COSTS MONEY), Ember's reasons (COSTS
   * MONEY), the result, keep mine / take the new value. Live only. */
  checkUpload(file: File): Promise<CheckUploadOut>;
  checkStart(uploadId: string): Promise<RunActionOut>;
  checkExplain(runId: string): Promise<RunActionOut>;
  checkResult(runId: string): Promise<CheckResultOut>;
  checkDecide(runId: string, body: CheckDecideIn): Promise<CheckDecision>;
}
