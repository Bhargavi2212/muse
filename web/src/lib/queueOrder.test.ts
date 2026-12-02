// The review queue's display order (Bhargavi, Dec 1; 02 §4.3), on the real recorded queue.
import { describe, expect, it } from 'vitest';

import type { QueueItem, QueueOut } from '../data/types';
import { openingIndex, visibleItems } from '../screens/ReviewQueue';
import * as f from '../test/fixtures';
import raw from '../../public/replay/runs/full-42060e7/queue.json?raw';
import { QUEUE_GROUPS, inDisplayOrder, queueRank } from './queueOrder';

const queue = JSON.parse(raw) as QueueOut;
const base = f.queue.groups[0]!.causes[0]!.items[0]!;
const item = (over: Partial<QueueItem>): QueueItem => ({ ...base, meanings: [], checks: [], ...over });
const enc = (a: string, b: string, meanings: QueueItem['meanings'] = []) =>
  item({
    type: 'contradiction',
    cause: 'other',
    field: 'enclosure',
    chosen_value: a,
    other_value: b,
    meanings,
  });

describe('queue display order', () => {
  it('ranks by the rules, in order', () => {
    const xp = [
      { code: 'XPFC', family: 'TEFC', explosion_proof: true },
      { code: 'TEFC', family: 'TEFC', explosion_proof: false },
    ];
    expect(queueRank(enc('XPFC', 'TEFC', xp))).toBe(1);
    expect(queueRank(enc('TEFC', 'X/P'))).toBe(1); // the code says it even when the normaliser doesn't
    const open = [
      { code: 'OPSB', family: 'ODP', explosion_proof: false },
      { code: 'OPEN', family: 'ODP', explosion_proof: false },
      { code: 'TEFC', family: 'TEFC', explosion_proof: false },
    ];
    expect(queueRank(enc('OPSB', 'OPEN', open))).toBe(8); // generic header vs an open type: last
    expect(queueRank(enc('TEFC', 'OPEN', open))).toBe(1.5); // OPEN vs a closed type: the enclosure group
    expect(queueRank(enc('ODTF', 'OPEN'))).toBe(8); // open types the normaliser keeps as their own
    expect(queueRank(enc('OPEN', 'OPAO'))).toBe(8);
    expect(queueRank(item({ type: 'contradiction', field: 'insulation_class' }))).toBe(2);
    expect(queueRank(item({ type: 'register_mismatch', field: 'service_factor' }))).toBe(3);
    expect(queueRank(item({ type: 'register_mismatch', field: 'power_factor_pct' }))).toBe(4);
    expect(queueRank(item({ type: 'contradiction', field: 'frame' }))).toBe(5);
    expect(queueRank(item({ type: 'contradiction', field: 'power_factor_pct' }))).toBe(6);
    expect(queueRank(item({ type: 'check_fail', field: 'service_factor' }))).toBe(7);
    expect(
      queueRank(item({ type: 'contradiction', cause: 'printed_zero', field: 'efficiency_full_load_pct' })),
    ).toBe(8);
  });

  it('keeps the queue order within a group and changes no count', () => {
    const items = [
      item({ key: 'a', field: 'frame' }),
      item({ key: 'b', field: 'insulation_class' }),
      item({ key: 'c', field: 'poles' }),
    ];
    expect(inDisplayOrder(items).map((i) => i.key)).toEqual(['b', 'a', 'c']);
    expect(visibleItems(queue, null)).toHaveLength(queue.n_items);
    expect(QUEUE_GROUPS.map((g) => g.rank)).toEqual(
      [...QUEUE_GROUPS.map((g) => g.rank)].sort((a, b) => a - b),
    );
  });

  it('on the recorded queue: the first 10 cards of "All" come from groups 1-3; it still opens on CCPX18346T', () => {
    const all = visibleItems(queue, null);
    expect(all.slice(0, 10).every((i) => queueRank(i) <= 3)).toBe(true);
    expect(all[openingIndex(all)]!.catalog).toBe('CCPX18346T');
    expect(all[openingIndex(all)]!.type).toBe('contradiction'); // the self-contradiction card, as before
  });
});
