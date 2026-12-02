import { cleanup, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import { marks } from '../components/FieldsTable';
import type { FieldOut, FlagOut, SheetDetail as Detail } from '../data/types';
import { ApiError } from '../data/liveAdapter';
import { fakeAdapter, renderAt } from '../test/fakeAdapter';
import * as f from '../test/fixtures';
import { SheetDetail } from './SheetDetail';

const field = (name: string, over: Partial<FieldOut> = {}): FieldOut => ({
  field: name,
  value_raw: 'x',
  value_norm: 'x',
  unit: '',
  page: 2,
  state: 'accepted',
  from_image: false,
  judgement: false,
  register_value: null,
  page_check: true,
  ...over,
});
const baseFlag: FlagOut = {
  id: 0,
  field: 'enclosure',
  type: 'contradiction',
  cause: 'perf_header_enclosure',
  cause_label: 'Performance-page header disagrees',
  status: 'open',
  source: 'ember',
  detail: 'Spec page and nameplate show XPFC; performance header shows TEFC',
  chosen_value: 'XPFC',
  chosen_page: 2,
  other_value: 'TEFC',
  other_page: 6,
  resolved_at: null,
  value_before: null,
  value_after: null,
  info_category: null,
  ember_original: null,
};

const detail: Detail = {
  ...f.sheet,
  fields: [
    field('enclosure', { value_raw: 'XPFC', value_norm: 'XPFC', state: 'flagged' }),
    field('rated_power_hp', { value_raw: '3', value_norm: '3', unit: 'HP', page: 4, from_image: true }),
    field('rated_speed_rpm', {
      value_raw: '1800',
      value_norm: '1800',
      unit: 'rpm',
      page: 4,
      judgement: true,
    }),
    field('frame', { value_raw: '182TC', value_norm: '182TC', page_check: false }),
    field('catalog_number', { value_raw: 'TEST1', value_norm: 'TEST1', page: 1, register_value: 'TEST1' }),
  ],
  flags: [
    { ...baseFlag, id: 896 },
    { ...baseFlag, id: 897, other_page: 8 }, // the same queue item (plan D3)
    {
      ...baseFlag,
      id: 900,
      field: 'frame',
      cause: 'formatting',
      cause_label: 'Same value, different formatting',
      status: 'info',
      info_category: 'filtered',
      detail: '[filter formatting; Ember: contradiction/other] p2 says 182TC, p6 says 182-TC',
      chosen_value: '182TC',
      other_value: '182-TC',
      ember_original: {
        type: 'contradiction',
        cause: 'other',
        cause_label: 'Other',
        detail: 'p2 says 182TC, p6 says 182-TC',
      },
    },
    {
      ...baseFlag,
      id: 901,
      field: 'rated_speed_rpm',
      type: 'judgement',
      cause: 'sync_speed',
      cause_label: 'Rated speed = synchronous speed',
      status: 'info',
      info_category: 'judgement',
      detail: 'Page 4 says PERMANENT MAGNET MOTOR; kept 1800',
      chosen_value: '1800',
      other_value: '',
    },
  ],
  tool_calls: [
    {
      id: 1,
      turn: 0,
      tool: 'get_page_image',
      args: { page: 4 },
      note: 'page 4',
      result: 'Page 4 of 11 is attached in the next message.',
      ms: 5,
    },
    {
      id: 2,
      turn: 0,
      tool: 'search_document',
      args: { query: 'FLA' },
      note: "search 'FLA' → 1 lines",
      result: 'p2: FLA | 8.2',
      ms: 1,
    },
    {
      id: 3,
      turn: 1,
      tool: 'run_physics_check',
      args: { rated_power_hp: '3', voltage_v: '230' },
      note: 'check: 1 not passed [rated_speed_vs_synchronous:REVIEW]',
      result: [
        {
          check: 'rated_speed_vs_synchronous',
          result: 'REVIEW',
          detail: '1800 rpm = synchronous speed 120·60/4',
        },
        { check: 'power_balance', result: 'PASS', detail: '3 HP = 2237 W out vs 2251 W (ratio 0.99)' },
      ],
      ms: 2,
    },
  ],
};

function setup(mode: 'live' | 'replay' = 'live', over: Partial<Parameters<typeof fakeAdapter>[1]> = {}) {
  const boxesAsked: string[] = [];
  const adapter = fakeAdapter(mode, {
    getSheet: async () => detail,
    pageUrl: (id, page) => `/pages/${id}/${page}.png`,
    boxes: async (_id, page, text) => {
      boxesAsked.push(`${page}:${text}`);
      return [{ x0: 0.1, y0: 0.1, x1: 0.2, y1: 0.12 }];
    },
    traceUrl: (id) => `/sheets/${id}/trace`,
    ...over,
  });
  renderAt(adapter, '/sheet/:sheetId', '/sheet/1', <SheetDetail />);
  return { boxesAsked };
}

describe('SheetDetail', () => {
  it('shows the header, the text-layer note, the cost line and the trace link', async () => {
    setup();
    expect(await screen.findByRole('heading', { level: 1, name: 'TEST1' })).toBeInTheDocument();
    expect(
      screen.getByText(
        /3HP, 1755RPM.* · Baldor · 11 pages · AC motor · text rebuilt from positions$/, // the prompt version: technical details
      ),
    ).toBeInTheDocument();
    expect(screen.getByText(/\$0\.00130 · 4\.1 s · 2 turns/)).toBeInTheDocument();
    expect(screen.getByText(/in 19,655 tok \(12,380 cached\) · out 1,046 · reasoning 0/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Raw trace (JSON)' })).toHaveAttribute('href', '/sheets/1/trace');
    expect(
      await screen.findByRole('link', { name: 'the full run (Nov 29)' }), // the run in plain words
    ).toHaveAttribute('href', `/run/${f.RUN_ID}`);
    expect(screen.getByText('Cost $0.0013 · 4 seconds')).toBeInTheDocument(); // PHASE-4-plain-language §4
  });

  it('says what Ember did in plain steps; the raw calls are behind "Show technical details"', async () => {
    setup();
    const steps = await screen.findByRole('region', { name: 'Steps' });
    const items = [...steps.querySelector('ol')!.children].map((li) => li.textContent); // the plain steps
    expect(items[0]).toBe('Read the 11-page datasheet.');
    expect(items).toContain('Looked at page 4 as an image, because the text there was unclear.');
    expect(items.at(-1)).toMatch(/^Result: \d+ ratings read, \d+ need a person\.$/);
    const raw = within(steps).getByText('Show technical details').closest('details')!;
    expect(raw.open).toBe(false);
  });

  it('timeline: calls in tool_calls order by turn, code captions, every check with its detail', async () => {
    setup();
    const timeline = await screen.findByRole('region', { name: 'What Ember did' });
    const text = timeline.textContent!;
    const at = (s: string) => text.indexOf(s);
    expect(at('Asked for page 4')).toBeGreaterThan(-1);
    expect(at('Asked for page 4')).toBeLessThan(at("Searched 'FLA' → 1 lines"));
    expect(at("Searched 'FLA'")).toBeLessThan(at('Checked the draft: 1 not passed'));
    expect(
      within(timeline).getByText(/rated_speed_vs_synchronous: 1800 rpm = synchronous speed/),
    ).toBeInTheDocument();
    expect(within(timeline).getByText(/power_balance: 3 HP = 2237 W out vs 2251 W/)).toBeInTheDocument();
    expect(within(timeline).getByText('→ Page 4 of 11 is attached in the next message.')).toBeInTheDocument();
    // failures and REVIEWs shown, passes folded under "N checks passed" (as on the queue card)
    const folded = within(timeline).getByText('1 check passed').closest('details')!;
    expect(folded).not.toHaveAttribute('open');
    expect(within(folded).getByText(/power_balance: 3 HP/)).toBeInTheDocument();
    expect(folded).not.toContainElement(within(timeline).getByText(/rated_speed_vs_synchronous: 1800 rpm/));
    expect(
      within(timeline).getByText('Final answer: 5 fields, 2 notes, 1 needs a person.'),
    ).toBeInTheDocument();
    expect(within(timeline).getByText(/1 value read from a page image:/)).toBeInTheDocument();
  });

  it('a filtered info flag shows its label and Ember’s original type and cause', async () => {
    setup();
    expect(await screen.findByText('ⓘ filtered')).toBeInTheDocument();
    expect(screen.getByText('Same value, different formatting', { exact: false })).toBeInTheDocument();
    expect(
      screen.getByText('Ember flagged it as contradiction (Other): p2 says 182TC, p6 says 182-TC'),
    ).toBeInTheDocument();
    expect(screen.queryByText(/\[filter formatting/)).toBeNull(); // the stored prefix is not shown raw
  });

  it('a queue item is one card: its pages merged, one link to the queue', async () => {
    setup();
    const links = await screen.findAllByRole('link', { name: 'Open in the review queue' });
    expect(links).toHaveLength(1);
    expect(links[0]).toHaveAttribute('href', `/queue?run=${f.RUN_ID}&item=896`);
    expect(screen.getByText('XPFC (p2) vs TEFC (p6, p8)')).toBeInTheDocument();
    expect(screen.getAllByText(/performance header shows TEFC/)).toHaveLength(1);
  });

  it('marks per field come from the stored columns', () => {
    const text = (x: FieldOut) => marks(x).map((m) => m.text);
    expect(text(detail.fields[0]!)).toEqual(['⚠ in the queue']);
    expect(text(detail.fields[1]!)).toEqual(['✓ accepted', '🖼 from image']);
    expect(text(detail.fields[2]!)).toEqual(['✓ accepted', '⚖ judgement']);
    expect(text(detail.fields[3]!)).toEqual(['✓ accepted', 'not found on p2']);
    expect(text(detail.fields[4]!)).toEqual(['✓ accepted']); // register agrees: no mark
    // the register chip comes from the register compare's own flag, never a string compare here
    const reg = (status: FlagOut['status']): FlagOut => ({
      ...baseFlag,
      type: 'register_mismatch',
      cause: 'other',
      status,
      other_value: 'TEFC',
    });
    const encl = field('enclosure', { register_value: 'TEFC', value_norm: 'TEFC', value_raw: 'XPFC' });
    expect(marks(encl, [reg('open')]).map((m) => m.text)).toContain('register: TEFC');
    expect(marks(encl, [reg('other')]).map((m) => m.text)).toContain('register: TEFC (reviewed)');
    expect(
      marks(field('efficiency_full_load_pct', { register_value: '89.5', value_norm: '89.5 %' }), [
        reg('open'),
      ]).map((m) => m.text),
    ).toEqual(['✓ accepted']); // other field's flag; no compare of 89.5 vs 89.5 %
  });

  it('opens on the page Ember asked for, boxing the values read there; a click switches to the field’s page', async () => {
    const { boxesAsked } = setup();
    const img = await screen.findByRole('img');
    expect(img).toHaveAttribute('src', '/pages/1/4.png');
    // the vendor's copyright notice in full beside the render (eval/NOTICE.md)
    expect(screen.getByText(/Copyright © 2018 ABB Motors and Mechanical Inc/)).toBeInTheDocument();
    await waitFor(() => expect(boxesAsked).toEqual(['4:1800'])); // rated power '3' is one character: not boxed
    await userEvent.click(screen.getByRole('button', { name: 'Frame' }));
    expect(screen.getByRole('img')).toHaveAttribute('src', '/pages/1/2.png');
    await waitFor(() => expect(boxesAsked).toContain('2:182TC'));
    const pages = within(screen.getByRole('group', { name: 'Pages' })).getAllByRole('button');
    expect(pages.map((b) => b.textContent)).toEqual(['Frame · p2 182TC', 'p4 ']);
    expect(screen.getByRole('button', { name: 'Frame', pressed: true })).toBeInTheDocument();
  });

  it('no page asked for: opens on the first flag’s field page; with no flags either, says so', async () => {
    const noPages = { ...detail, tool_calls: detail.tool_calls.slice(1) };
    setup('live', { getSheet: async () => noPages });
    expect(await screen.findByRole('img')).toHaveAttribute('src', '/pages/1/2.png'); // the open enclosure flag
    expect(screen.getByRole('button', { name: 'Enclosure', pressed: true })).toBeInTheDocument();
    cleanup();
    setup('live', { getSheet: async () => ({ ...noPages, flags: [] }) });
    expect(await screen.findByText(/Ember didn't ask to see a page of this sheet/)).toBeInTheDocument();
    expect(screen.queryByRole('img')).toBeNull();
  });

  it('a vendor without a copyright notice gets no page render (no notice, no render)', async () => {
    setup('live', { getSheet: async () => ({ ...detail, sheet: { ...detail.sheet, vendor: 'Other Co' } }) });
    expect(await screen.findByRole('region', { name: 'What Ember did' })).toBeInTheDocument();
    expect(screen.queryByRole('img')).toBeNull();
  });

  it('an unknown sheet is a plain not-found page', async () => {
    setup('live', {
      getSheet: async () => {
        throw new ApiError(404, 'sheet 1');
      },
    });
    expect(await screen.findByRole('heading', { name: 'Nothing here' })).toBeInTheDocument();
  });
});
