import { describe, expect, it } from 'vitest';

import type { FlagOut, ToolCallOut } from '../data/types';
import { argsText, askedPages, caption, checksOf, finalLine, orderedFlags, turns } from './timeline';

const call = (
  id: number,
  turn: number,
  tool: string,
  args: Record<string, unknown>,
  note: string,
): ToolCallOut => ({
  id,
  turn,
  tool,
  args,
  note,
  result: null,
  ms: null,
});
const flag = (id: number, over: Partial<FlagOut>): FlagOut => ({
  id,
  field: 'enclosure',
  type: 'contradiction',
  cause: 'other',
  cause_label: 'Other',
  status: 'open',
  source: 'ember',
  detail: 'd',
  chosen_value: 'XPFC',
  chosen_page: 2,
  other_value: 'TEFC',
  other_page: 6,
  resolved_at: null,
  value_before: null,
  value_after: null,
  info_category: null,
  ember_original: null,
  ...over,
});

describe('timeline captions (tool + note only)', () => {
  it('makes one caption per tool from the stored chip note', () => {
    expect(
      [
        { tool: 'get_page_image', note: 'page 4' },
        { tool: 'search_document', note: "search 'FLA' → 3 lines" },
        { tool: 'run_physics_check', note: 'check: all pass' },
        { tool: 'run_physics_check', note: 'check: 1 not passed [power_balance:FAIL]' },
        { tool: 'mystery', note: 'unknown tool' },
      ].map(caption),
    ).toMatchInlineSnapshot(`
      [
        "asked for page 4",
        "searched 'FLA' → 3 lines",
        "checked the draft: all pass",
        "checked the draft: 1 not passed",
        "unknown tool",
      ]
    `);
  });

  it('shows the arguments in short', () => {
    expect(argsText({ tool: 'get_page_image', args: { page: 4 } })).toBe('(page: 4)');
    expect(argsText({ tool: 'search_document', args: { query: 'FLA' } })).toBe("(query: 'FLA')");
    expect(argsText({ tool: 'run_physics_check', args: { a: '1', b: '2' } })).toBe('(draft: 2 values)');
  });
});

describe('timeline structure', () => {
  it('keeps tool_calls order, grouped by turn', () => {
    const calls = [
      call(12, 1, 'run_physics_check', {}, 'check: all pass'),
      call(10, 0, 'get_page_image', { page: 4 }, 'page 4'),
      call(11, 0, 'get_page_image', { page: 9 }, 'page 9'),
    ];
    expect(turns(calls).map((t) => [t.turn, t.calls.map((c) => c.id)])).toEqual([
      [0, [10, 11]],
      [1, [12]],
    ]);
  });

  it('lists the pages Ember asked for once each, real pages only', () => {
    const calls = [
      call(1, 0, 'get_page_image', { page: 4 }, 'page 4'),
      call(2, 0, 'get_page_image', { page: '4' }, 'page 4'),
      call(3, 1, 'get_page_image', { page: 99 }, 'page 99'),
      call(4, 1, 'get_page_image', { page: 2 }, 'page 2'),
    ];
    expect(askedPages(calls, 9)).toEqual([4, 2]);
  });

  it('reads the physics result as checks, anything else as not a check list', () => {
    expect(checksOf([{ check: 'power_balance', result: 'FAIL', detail: 'ratio 1.12' }])).toHaveLength(1);
    expect(checksOf('Page 4 of 9 is attached in the next message.')).toBeNull();
  });

  it('counts the final answer from the store: notes, items needing a person, reviewed', () => {
    const fields = Array.from({ length: 15 }, () => ({}) as never);
    const flags = [
      flag(1, {}),
      flag(2, { other_page: 8 }), // same item as 1 (plan D3)
      flag(3, { type: 'judgement', status: 'info', info_category: 'judgement' }),
      flag(4, { field: 'frame', status: 'other', value_after: 'TEFC' }),
      flag(5, { field: 'frame', status: 'other', value_after: 'TEFC', other_page: 8 }), // same review
      flag(6, { field: 'phase', status: 'info', cause: 'rounding', info_category: 'filtered' }), // not reviewed
    ];
    expect(finalLine(fields, flags)).toBe('Final answer: 15 fields, 2 notes, 1 needs a person, 1 reviewed.');
    expect(finalLine(fields, [])).toBe('Final answer: 15 fields, 0 notes, none needs a person.');
    expect(orderedFlags([flags[2]!, flags[3]!, flags[0]!]).map((f) => f.id)).toEqual([1, 4, 3]);
  });
});
