import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import { registerNote } from '../components/FlagCard';
import type { QueueItem, QueueOut, ResolveIn } from '../data/types';
import { fakeAdapter, renderAt } from '../test/fakeAdapter';
import * as f from '../test/fixtures';
import { ReviewQueue } from './ReviewQueue';

const ccpx: QueueItem = {
  ...f.queue.groups[0]!.causes[0]!.items[0]!,
  key: '896-897',
  flag_ids: [896, 897],
  catalog: 'CCPX1',
  description: '3HP, 182TC, XPFC',
  details: ['Spec page and nameplate show XPFC; performance header shows TEFC'],
  register_note: { flag_id: 9010, value: 'TEFC', source: 'Baldor product database (saved Nov 26)' },
  meanings: [
    { code: 'XPFC', family: 'TEFC', explosion_proof: true },
    { code: 'TEFC', family: 'TEFC', explosion_proof: false },
  ],
};
const checkFail: QueueItem = {
  ...ccpx,
  key: '50',
  flag_ids: [50],
  sheet_id: 3,
  catalog: 'CD1',
  field: 'rated_power_hp',
  type: 'check_fail',
  cause: 'other',
  cause_label: 'Other',
  chosen_value: '3',
  chosen_pages: [2],
  other_value: '',
  other_pages: [0],
  details: ['Power balance fails (AC formula)'],
  register_note: null,
  meanings: [],
  checks: [{ check: 'power_balance', result: 'FAIL', detail: '3 HP = 2237 W out vs 1995 W (ratio 1.12)' }],
};

function queueOf(items: QueueItem[]): QueueOut {
  const byType = new Map<string, QueueItem[]>();
  for (const i of items) byType.set(i.type, [...(byType.get(i.type) ?? []), i]);
  return {
    run_id: f.RUN_ID,
    n_items: items.length,
    groups: [...byType].map(([type, its]) => ({
      type: type as QueueItem['type'],
      n_items: its.length,
      causes: [
        {
          cause: its[0]!.cause,
          label: its[0]!.cause_label,
          n_items: its.length,
          sheets_with_cause: its.length,
          sheets_in_run: 10,
          items: its,
        },
      ],
    })),
  };
}

function setup(mode: 'live' | 'replay', items: QueueItem[] = [ccpx, checkFail], pages = true) {
  let current = items;
  const resolved: [number, ResolveIn][] = [];
  const boxesAsked: string[] = [];
  const adapter = fakeAdapter(mode, {
    getQueue: async () => queueOf(current),
    getSheet: async () => f.sheet,
    pageUrl: (sheetId, page) => (pages ? `/pages/${sheetId}/${page}.png` : null),
    boxes: async (sheetId, page, text) => {
      boxesAsked.push(`${sheetId}:${page}:${text}`);
      return [{ x0: 0.1, y0: 0.1, x1: 0.2, y1: 0.12 }];
    },
    sourceLines: async () => ({ enclosure: [{ page: 2, value: 'XPFC', line: 'Enclosure | XPFC' }] }),
    sourcePdfUrl: (_id, url) => url,
    resolveFlag: async (flagId, body) => {
      resolved.push([flagId, body]);
      current = current.filter((i) => !i.flag_ids.includes(flagId));
      return { flag_ids: [flagId], status: 'accepted', value_after: 'XPFC' };
    },
  });
  renderAt(adapter, '/queue', `/queue?run=${f.RUN_ID}`, <ReviewQueue />);
  return { resolved, boxesAsked };
}

describe('ReviewQueue', () => {
  it('shows Page A and every Page B with the value boxed on each', async () => {
    const { boxesAsked } = setup('live');
    const tabs = within(await screen.findByRole('group', { name: 'Pages' })).getAllByRole('button');
    expect(tabs.map((t) => t.textContent)).toEqual([
      'Page A · p2 XPFC',
      'Page B · p6 TEFC',
      'Page B · p8 TEFC',
    ]);
    expect(await screen.findByRole('img')).toHaveAttribute('src', '/pages/1/2.png'); // after the vendor is known
    // both values circled wherever each is printed on the page shown (PHASE-4-plain-language §3)
    expect(await screen.findAllByTestId('highlight')).toHaveLength(2);
    await userEvent.click(tabs[2]!);
    expect(screen.getByRole('img')).toHaveAttribute('src', '/pages/1/8.png');
    await waitFor(() => expect(boxesAsked).toContain('1:8:TEFC'));
    expect(boxesAsked.slice(0, 2)).toEqual(['1:2:XPFC', '1:2:TEFC']);
    // the vendor's copyright notice in full, once, at the bottom of the card (eval/NOTICE.md)
    expect(
      screen.getAllByText(/Copyright © 2018 ABB Motors and Mechanical Inc\. All Rights Reserved\./),
    ).toHaveLength(1);
    expect(screen.getByText(/non-commercial evaluation only/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: f.sheet.sheet.source_url! })).toBeInTheDocument();
  });

  it('shows the register note from the template and the meanings from normalise', async () => {
    setup('live');
    expect(
      await screen.findByText(
        'Your register says TEFC, from Baldor product database (saved Nov 26). It matches Page B. XPFC is explosion-proof; TEFC is not.',
      ),
    ).toBeInTheDocument();
    expect(screen.getByText('explosion-proof, TEFC family')).toBeInTheDocument();
    expect(
      registerNote({ ...ccpx, register_note: { flag_id: 1, value: 'TEFC', source: 'Plant CMMS' } }),
    ).toMatch(/^Your register says TEFC \(Plant CMMS\)\./);
  });

  it('keyboard: A accepts the whole item, the item leaves and the count drops; → and J/K only move', async () => {
    const { resolved } = setup('live');
    await screen.findByText('Needs a person · 2');
    await userEvent.keyboard('{ArrowRight}');
    expect(await screen.findByRole('heading', { name: /CD1/ })).toBeInTheDocument();
    await userEvent.keyboard('k');
    expect(await screen.findByRole('heading', { name: /CCPX1/ })).toBeInTheDocument();
    expect(resolved).toEqual([]); // Skip and J/K never write (03 §2)
    await userEvent.keyboard('a');
    await waitFor(() => expect(resolved).toEqual([[896, { action: 'accept' }]]));
    expect(await screen.findByText('Needs a person · 1')).toBeInTheDocument();
    expect(await screen.findByRole('heading', { name: /CD1/ })).toBeInTheDocument(); // the next item
  });

  it('O, N and E (with an inline value) call their actions', async () => {
    const { resolved } = setup('live', [
      ccpx,
      checkFail,
      { ...ccpx, key: '7', flag_ids: [7], catalog: 'X3' },
    ]);
    await screen.findByText('Needs a person · 3');
    await userEvent.keyboard('o');
    await waitFor(() => expect(resolved.at(-1)).toEqual([896, { action: 'other' }]));
    await screen.findByText('Needs a person · 2');
    await userEvent.keyboard('n');
    await waitFor(() => expect(resolved.at(-1)).toEqual([7, { action: 'not_in_doc' }])); // X3, the next contradiction
    await screen.findByText('Needs a person · 1');
    await userEvent.keyboard('e');
    const input = await screen.findByRole('textbox', { name: 'New value' });
    await userEvent.keyboard('a'); // typing in the field is not a shortcut
    expect(resolved).toHaveLength(2);
    await userEvent.clear(input);
    await userEvent.type(input, 'TENV{Enter}');
    await waitFor(() => expect(resolved.at(-1)).toEqual([50, { action: 'edit', value: 'TENV' }])); // CD1
  });

  it('shows the recorded check result beside Ember’s text for a failed check (GATES CD1803R)', async () => {
    setup('live', [checkFail]);
    expect(await screen.findByText('Power balance fails (AC formula)')).toBeInTheDocument();
    const checks = screen.getByText('What the check returned to Ember').parentElement!;
    expect(
      within(checks).getByText(/power_balance: 3 HP = 2237 W out vs 1995 W \(ratio 1.12\)/),
    ).toBeInTheDocument();
  });

  it('replay is read-only: a badge, disabled actions, and A does nothing', async () => {
    const { resolved } = setup('replay');
    expect(
      await screen.findByText('This is a recording of a real run. Buttons are off.'),
    ).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^Keep / })).toBeDisabled();
    await userEvent.keyboard('a');
    expect(resolved).toEqual([]);
    expect(screen.getByRole('button', { name: /Skip/ })).toBeEnabled();
  });

  it('replay without page renders shows the source line and the vendor PDF link (03 §5)', async () => {
    setup('replay', [ccpx], false);
    expect(await screen.findByText('Enclosure | XPFC')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Open the vendor PDF' })).toHaveAttribute(
      'href',
      f.sheet.sheet.source_url,
    );
    expect(screen.queryByRole('img')).toBeNull();
  });

  it('filters by field group', async () => {
    setup('live');
    await screen.findByText('Needs a person · 2');
    await userEvent.click(screen.getByRole('button', { name: 'Enclosure' }));
    expect(await screen.findByText('Needs a person · 1')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /CD1/ })).toBeNull();
  });

  it('opens the item in ?item= (the demo deep link)', async () => {
    const adapter = fakeAdapter('live', {
      getQueue: async () => queueOf([ccpx, checkFail]),
      getSheet: async () => f.sheet,
    });
    renderAt(adapter, '/queue', `/queue?run=${f.RUN_ID}&item=50`, <ReviewQueue />);
    expect(await screen.findByRole('heading', { name: /CD1/ })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /CD1/, current: true })).toBeInTheDocument();
  });

  it('a deep link to an item that is no longer open says so and shows the first open item', async () => {
    const adapter = fakeAdapter('live', {
      getQueue: async () => queueOf([ccpx, checkFail]),
      getSheet: async () => f.sheet,
    });
    renderAt(adapter, '/queue', `/queue?run=${f.RUN_ID}&item=12345`, <ReviewQueue />);
    expect(await screen.findByRole('status')).toHaveTextContent('no longer open');
    expect(screen.getByRole('heading', { name: /CCPX1/ })).toBeInTheDocument();
  });

  it('opens an item from one of its flag ids (the Sheet detail link)', async () => {
    const adapter = fakeAdapter('live', {
      getQueue: async () => queueOf([ccpx, checkFail]),
      getSheet: async () => f.sheet,
    });
    renderAt(adapter, '/queue', `/queue?run=${f.RUN_ID}&item=897`, <ReviewQueue />);
    expect(await screen.findByRole('heading', { name: /CCPX1/ })).toBeInTheDocument();
    expect(screen.queryByRole('status')).toBeNull();
  });

  it('a check that failed with nothing to compare: no blank second row, O is off', async () => {
    const { resolved } = setup('live', [checkFail]);
    await screen.findByText('Power balance fails (AC formula)');
    const other = screen.getByRole('button', { name: /^Use .* instead.*no second value on the sheet/ });
    expect(other).toBeDisabled();
    expect(other.parentElement).toHaveAttribute('title', 'no second value on the sheet');
    expect(screen.getAllByRole('row')).toHaveLength(2); // header + Ember's value only
    await userEvent.keyboard('o');
    expect(resolved).toEqual([]);
  });

  it('a refused resolve (409: already done elsewhere) says why and drops the stale item', async () => {
    let current = [ccpx, checkFail];
    const adapter = fakeAdapter('live', {
      getQueue: async () => queueOf(current),
      getSheet: async () => f.sheet,
      resolveFlag: async () => {
        current = [checkFail]; // someone resolved it in another tab
        throw new Error('flags [896, 897] are not all open queued flags');
      },
    });
    renderAt(adapter, '/queue', `/queue?run=${f.RUN_ID}`, <ReviewQueue />);
    await screen.findByText('Needs a person · 2');
    await userEvent.keyboard('a');
    expect(await screen.findByRole('alert')).toHaveTextContent('not all open queued flags');
    expect(await screen.findByText('Needs a person · 1')).toBeInTheDocument();
  });
});

describe('pattern action (Phase 4 U3)', () => {
  function patternSetup(mode: 'live' | 'replay') {
    let applied: { bulk_id: string; n_items: number; n_flags: number; undoable: boolean } | null = null;
    const calls: string[] = [];
    const items = [ccpx, { ...ccpx, key: '7', flag_ids: [7], catalog: 'X3' }];
    const adapter = fakeAdapter(mode, {
      getQueue: async () => {
        const q = queueOf(applied ? [checkFail] : [...items, checkFail]);
        if (applied) {
          q.groups.unshift({
            type: 'contradiction',
            n_items: 0,
            causes: [{ ...queueOf(items).groups[0]!.causes[0]!, items: [], n_items: 0, applied }],
          });
        }
        return q;
      },
      getSheet: async () => f.sheet,
      resolveFlag: async (flagId, body) => {
        calls.push(`resolve ${flagId} ${body.action}`);
        return { flag_ids: [flagId], status: 'accepted' } as never;
      },
      resolvePattern: async (body) => {
        calls.push(`apply ${body.type}/${body.cause}/${body.action}`);
        applied = { bulk_id: 'bulk-1', n_items: 2, n_flags: 3, undoable: true };
        return { bulk_id: 'bulk-1', n_items: 2, n_flags: 3 };
      },
      undoPattern: async (bulkId) => {
        calls.push(`undo ${bulkId}`);
        applied = null;
        return { bulk_id: bulkId, n_flags: 3 };
      },
    });
    renderAt(adapter, '/queue', `/queue?run=${f.RUN_ID}`, <ReviewQueue />);
    return calls;
  }

  it('applies Ember’s choice to every open card of a pattern after a confirm, then offers Undo', async () => {
    const calls = patternSetup('live');
    await userEvent.click(
      await screen.findByRole('button', { name: "Accept Ember's choice for all 2 like this" }),
    );
    const dialog = screen.getByRole('dialog', { name: "Apply Ember's choice to all 2 cards?" });
    expect(within(dialog).getByText(/CCPX1 · enclosure: XPFC \(other: TEFC\)/)).toBeInTheDocument();
    expect(within(dialog).getByText(/X3 · enclosure/)).toBeInTheDocument();
    expect(calls).toEqual([]); // nothing before the confirm
    await userEvent.click(within(dialog).getByRole('button', { name: 'Yes, accept 2' }));
    await waitFor(() => expect(calls).toEqual(['apply contradiction/perf_header_enclosure/accept']));
    expect(await screen.findByText(/applied to 2/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Undo' }));
    await waitFor(() => expect(calls.at(-1)).toBe('undo bulk-1'));
    expect(
      await screen.findByRole('button', { name: "Accept Ember's choice for all 2 like this" }),
    ).toBeInTheDocument();
  });

  it('after Undo is gone and new cards come in, Apply is offered again next to the applied line', async () => {
    const items = [ccpx];
    const adapter = fakeAdapter('live', {
      getQueue: async () => {
        const q = queueOf([...items, checkFail]);
        q.groups[0]!.causes[0]!.applied = { bulk_id: 'bulk-1', n_items: 2, n_flags: 3, undoable: true };
        return q;
      },
      getSheet: async () => f.sheet,
    });
    renderAt(adapter, '/queue', `/queue?run=${f.RUN_ID}`, <ReviewQueue />);
    const line = (await screen.findByText(/applied to 2/)).closest('div')!; // the enclosure pattern's line
    expect(
      within(line).getByRole('button', { name: "Accept Ember's choice for all 1 like this" }),
    ).toBeEnabled();
    expect(within(line).getByRole('button', { name: 'Undo' })).toBeEnabled();
  });

  it('an applied pattern that can no longer be undone says why and offers no Undo', async () => {
    const adapter = fakeAdapter('live', {
      getQueue: async () => {
        const q = queueOf([ccpx, checkFail]);
        q.groups[0]!.causes[0]!.applied = { bulk_id: 'bulk-1', n_items: 2, n_flags: 3, undoable: false };
        return q;
      },
      getSheet: async () => f.sheet,
    });
    renderAt(adapter, '/queue', `/queue?run=${f.RUN_ID}`, <ReviewQueue />);
    expect(await screen.findByText(/cards reviewed since, so no undo/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Undo' })).not.toBeInTheDocument();
  });

  it('keys behind the confirm dialog do nothing, and the dialog says it is applying', async () => {
    const calls = patternSetup('live');
    await userEvent.click(
      await screen.findByRole('button', { name: "Accept Ember's choice for all 2 like this" }),
    );
    await userEvent.keyboard('a');
    expect(calls).toEqual([]);
    expect(screen.getByRole('dialog')).toBeInTheDocument();
  });

  it('is disabled in replay', async () => {
    const calls = patternSetup('replay');
    expect(
      await screen.findByRole('button', { name: "Accept Ember's choice for all 2 like this" }),
    ).toBeDisabled();
    expect(calls).toEqual([]);
  });
});
