// A tiny recorded run, typed against the generated API types: if the API's shapes change, `tsc` fails here
// first. No vendor text: catalog codes and values are made up.
import type { ReplayRun } from '../data/replayAdapter';
import type { BudgetOut, FeedRow, QueueOut, RunEvent, RunOut, SheetDetail } from '../data/types';

export const RUN_ID = 'full-abc1234';

export const run: RunOut = {
  id: RUN_ID,
  corpus: 'baldor',
  prompt_version: 'agent-v4.1',
  effort: 'minimal',
  commit_hash: 'abc1234',
  status: 'done',
  started_at: '2026-11-29T14:33:39.793+00:00',
  finished_at: '2026-11-29T14:56:04.571+00:00',
  n_found: 2,
  n_sheets: 2,
  by_status: { done: 2 },
  spent_usd: 0.0026,
  per_sheet_usd: 0.0013,
  cached_share: 0.55,
  avg_seconds: 4.2,
  n_tool_calls: 3,
  flags: [{ type: 'contradiction', cause: 'perf_header_enclosure', status: 'open', n: 2 }],
  commits: { ember: { abc1234: 2 } },
};

export const budget: BudgetOut = { spent_usd: 5.2725, stop_usd: 8, left_usd: 2.7275 };

export const replayRun: ReplayRun = {
  ...run,
  replay: {
    recorded_at: run.finished_at!,
    duration_s: 1.5,
    budget,
    pages: { '1': [2, 6] },
    lines: [2],
    traces: [1],
  },
};

export const feedRow: FeedRow = {
  id: 1,
  catalog: 'TEST1',
  status: 'done',
  motor_type: 'AC',
  n_flags_queued: 2,
  n_tool_calls: 2,
  cost_usd: 0.0013,
  seconds: 4.1,
  error: null,
  values: { encl: { value: 'XPFC', state: 'flagged' }, hp: { value: '3', state: 'accepted' } },
  trail: [
    { kind: 'tool', label: 'page 2', type: null, field: null, count: 1 },
    { kind: 'tool', label: 'check: all pass', type: null, field: null, count: 1 },
    {
      kind: 'queued',
      label: 'contradiction · enclosure',
      type: 'contradiction',
      field: 'enclosure',
      count: 1,
    },
    { kind: 'info', label: 'judgement', type: 'judgement', field: null, count: 1 },
  ],
};

export const events: RunEvent[] = [
  { t: 0.1, type: 'status', status: 'running' },
  {
    t: 1.0,
    type: 'tool_call',
    sheet_id: 1,
    catalog: 'TEST1',
    turn: 0,
    tool: 'get_page_image',
    note: 'page 2',
  },
  { t: 2.0, type: 'sheet_done', row: feedRow },
  { t: 2.0, type: 'cost', spent: 0.0013, per_sheet: 0.0013, cached_pct: 0.5 },
  { t: 3.5, type: 'sheet_done', row: { ...feedRow, id: 2, catalog: 'TEST2', n_flags_queued: 0, trail: [] } },
  { t: 3.5, type: 'status', status: 'done' },
];

export const sheet: SheetDetail = {
  sheet: {
    id: 1,
    run_id: RUN_ID,
    catalog_file: 'TEST1',
    catalog_extracted: 'TEST1',
    vendor: 'Baldor',
    description: '3HP, 1755RPM, 3PH, 60HZ, 182TC, XPFC',
    pages: 11,
    has_text: true,
    text_source: 'rebuilt',
    source_url: 'https://example.invalid/TEST1.pdf',
    motor_type: 'AC',
    motor_type_source: 'ember',
    explosion_proof: true,
    status: 'done',
    turns: 2,
    n_tool_calls: 2,
    input_tokens: 19655,
    cached_tokens: 12380,
    output_tokens: 1046,
    reasoning_tokens: 0,
    cost_usd: 0.0013,
    seconds: 4.1,
    error: null,
  },
  fields: [],
  flags: [],
  tool_calls: [],
};

export const queue: QueueOut = {
  run_id: RUN_ID,
  n_items: 2,
  groups: [
    {
      type: 'contradiction',
      n_items: 2,
      causes: [
        {
          cause: 'perf_header_enclosure',
          label: 'Performance-page header disagrees',
          n_items: 2,
          sheets_with_cause: 2,
          sheets_in_run: 2,
          items: [1, 2].map((sheetId) => ({
            key: `${sheetId}0`,
            flag_ids: [sheetId * 10],
            sheet_id: sheetId,
            catalog: `TEST${sheetId}`,
            description: null,
            pages: 11,
            field: sheetId === 1 ? 'enclosure' : 'frame',
            type: 'contradiction' as const,
            cause: 'perf_header_enclosure' as const,
            cause_label: 'Performance-page header disagrees',
            chosen_value: 'XPFC',
            chosen_pages: [2],
            other_value: 'TEFC',
            other_pages: [6, 8],
            details: ['p6 says TEFC'],
            register_note: null,
            meanings: [],
            checks: [],
          })),
        },
      ],
    },
  ],
};

export const boxes = { XPFC: [{ x0: 0.59, y0: 0.13, x1: 0.62, y1: 0.15 }] };
