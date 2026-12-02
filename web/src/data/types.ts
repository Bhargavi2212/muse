// Shapes the screens use. API bodies come from the generated OpenAPI types (07 §8: never hand-edited);
// the SSE events aren't in the OpenAPI document, so they mirror backlog/events.py here (TRD §3 events row).
import type { components } from '../types/api';

type S = components['schemas'];
export type RunOut = S['RunOut'];
export type FeedRow = S['FeedRow'];
export type SheetsPage = S['SheetsPage'];
export type SheetDetail = S['SheetDetail'];
export type QueueOut = S['QueueOut'];
export type QueueItem = S['QueueItem'];
export type BudgetOut = S['BudgetOut'];
export type CorpusOut = S['CorpusOut'];
export type EvidenceOut = S['EvidenceOut'];
export type EvidenceSection = S['EvidenceSection'];
export type EvidenceTable = S['EvidenceTable'];
export type Rect = S['Rect'];
export type EstimateIn = S['EstimateIn'];
export type EstimateOut = S['EstimateOut'];
export type StartIn = S['StartIn'];
export type RunActionOut = S['RunActionOut'];
export type CheckUploadOut = S['CheckUploadOut'];
export type CheckResultOut = S['CheckResultOut'];
export type CheckDecideIn = S['CheckDecideIn'];
export type CheckDecision = S['CheckDecision'];
export type ResolveIn = S['ResolveIn'];
export type ResolveOut = S['ResolveOut'];
export type PatternIn = S['PatternIn'];
export type PatternOut = S['PatternOut'];
export type UndoOut = S['UndoOut'];
export type AppliedPattern = S['AppliedPattern'];
export type QueueCause = S['QueueCause'];
export type RegisterLoadOut = S['RegisterLoadOut'];
export type TrailChip = S['TrailChip'];
export type FieldOut = S['FieldOut'];
export type RegisterSourceOut = S['RegisterSourceOut'];
export type MaximoRowOut = S['MaximoRowOut'];
export type FlagOut = S['FlagOut'];
export type ToolCallOut = S['ToolCallOut'];
export type CheckOut = S['CheckOut'];

export type RunStatus = RunOut['status'];
export const FINAL_STATUSES: readonly RunStatus[] = ['done', 'paused_budget', 'failed'];

/** The SSE row before the API enriches it (only seen if the sheet is missing from the store). */
export interface SheetRow {
  id: number;
  catalog: string;
  status: string;
  motor_type: string | null;
  n_flags_queued: number;
  n_tool_calls: number;
  cost_usd: number;
  seconds: number;
  error: string | null;
}

export type RunEvent =
  | {
      type: 'tool_call';
      t: number;
      sheet_id: number;
      catalog: string;
      turn: number;
      tool: string;
      note: string;
    }
  | { type: 'sheet_done'; t: number; row: FeedRow | SheetRow }
  | { type: 'cost'; t: number; spent: number; per_sheet: number; cached_pct: number }
  | { type: 'status'; t: number; status: RunStatus }
  | {
      type: 'notice';
      t: number;
      kind: 'slow' | 'rate_limited' | 'retrying' | 'recovered';
      detail: string;
      sheet_id: number | null;
    };

/** A FeedRow (enriched) or the bare SheetRow. */
export function isFeedRow(row: FeedRow | SheetRow): row is FeedRow {
  return 'trail' in row && 'values' in row;
}
