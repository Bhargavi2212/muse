// The review queue's display order (Bhargavi, Dec 1; 02 §4.3): what matters most first. Display order only:
// no warning, count or claim changes. Cards are ranked into groups; within a group they keep the order the
// queue arrives in (stable sort).
import type { QueueItem } from '../data/types';

export interface QueueGroup {
  rank: number;
  label: string;
}

/** The groups, in order (labels in her words). */
export const QUEUE_GROUPS: QueueGroup[] = [
  { rank: 1, label: 'Explosion-proof or not (hazardous area)' },
  { rank: 1.5, label: 'Enclosure' },
  { rank: 2, label: 'Insulation class' },
  { rank: 3, label: 'Service factor' },
  { rank: 4, label: 'Disagrees with your records' },
  { rank: 5, label: 'Frame, poles, speed, voltage, power, current' },
  { rank: 6, label: 'Efficiency and power factor' },
  { rank: 7, label: "Numbers don't add up" },
  { rank: 8, label: 'Printed "0" placeholders and generic "OPEN" headers' },
];

const OWN_GROUP: Record<string, number> = {
  insulation_class: 2,
  service_factor: 3,
  efficiency_full_load_pct: 6,
  power_factor_pct: 6,
};

/** One side of an enclosure is explosion-proof: the normaliser's meaning, or the code itself ("XP…",
 * "X/P", "explosion proof"), since a code the normaliser doesn't know can still say it. */
function explosionProof(item: QueueItem, code: string): boolean {
  if (item.meanings.find((m) => m.code === code)?.explosion_proof === true) return true;
  return /^XP|X\/P|EXPLOSION/i.test(code.trim());
}

/** Open enclosure types (drip-proof / open families): the normaliser's ODP family, or an open code it keeps
 * as its own (ODTF, OPAO, DPFV, DPG…). */
function openType(item: QueueItem, code: string): boolean {
  const c = code.trim().toUpperCase();
  if (item.meanings.find((m) => m.code === code)?.family === 'ODP') return true;
  return /^(O[DP]|DP)/.test(c) && !/^OPEN$/.test(c);
}

/** A generic "OPEN" header against an open enclosure type (ODP, OPSB, ODTF…): rule 8. */
function genericOpen(item: QueueItem): boolean {
  const [a, b] = [item.chosen_value.trim().toUpperCase(), item.other_value.trim().toUpperCase()];
  return (
    (a === 'OPEN' && openType(item, item.other_value)) || (b === 'OPEN' && openType(item, item.chosen_value))
  );
}

/** The card's group (rules in Bhargavi's order; rule 8 placeholders always last). */
export function queueRank(item: QueueItem): number {
  if (item.cause === 'printed_zero') return 8;
  if (item.field === 'enclosure' && genericOpen(item)) return 8;
  if (item.type === 'check_fail') return 7;
  if (item.field === 'enclosure') {
    const xp = explosionProof(item, item.chosen_value) !== explosionProof(item, item.other_value);
    return xp ? 1 : 1.5;
  }
  const own = OWN_GROUP[item.field];
  if (own !== undefined && own < 4) return own; // insulation, service factor: whatever the warning type
  if (item.type === 'register_mismatch') return 4;
  return own ?? 5; // efficiency / PF: 6; frame, poles, speed, volts, power, current and the rest: 5
}

/** Items in display order: by group, the queue's own order within a group. */
export function inDisplayOrder(items: QueueItem[]): QueueItem[] {
  return items
    .map((item, i) => ({ item, i, rank: queueRank(item) }))
    .sort((x, y) => x.rank - y.rank || x.i - y.i)
    .map((x) => x.item);
}
