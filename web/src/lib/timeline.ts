// Sheet detail's "What Ember did" (02 §4.4, plan U9, PHASE-3-screens "never invent narration"): every line is
// made by code from what was recorded (tool, arguments, result, note, flags). Ember's reasoning summaries are
// empty on this API, so nothing here claims to be Ember's thinking.
import type { CheckOut, FieldOut, FlagOut, ToolCallOut } from '../data/types';

export const QUEUED_TYPES = new Set(['contradiction', 'register_mismatch', 'check_fail']);

/** A call's caption, from its tool and its chip note only (TRD §3 note strings). */
export function caption(call: Pick<ToolCallOut, 'tool' | 'note'>): string {
  const { tool, note } = call;
  if (tool === 'run_physics_check')
    return `checked the draft: ${note.replace(/^check:\s*/, '').replace(/\s*\[.*\]$/, '')}`;
  if (tool === 'search_document') return note.replace(/^search /, 'searched ');
  if (tool === 'get_page_image') return note.replace(/^page /, 'asked for page ');
  return note || tool;
}

/** The call's arguments in short: (page: 4), (query: 'FLA'), (draft: 15 values). */
export function argsText(call: Pick<ToolCallOut, 'tool' | 'args'>): string {
  const { tool, args } = call;
  if (tool === 'get_page_image') return `(page: ${String(args.page ?? '')})`;
  if (tool === 'search_document') return `(query: '${String(args.query ?? '')}')`;
  if (tool === 'run_physics_check') return `(draft: ${Object.keys(args).length} values)`;
  return `(${JSON.stringify(args)})`;
}

/** The physics tool's recorded result as a check list, or null if it isn't one. */
export function checksOf(result: unknown): CheckOut[] | null {
  if (!Array.isArray(result)) return null;
  const ok = result.every(
    (r) => r && typeof r === 'object' && typeof (r as CheckOut).check === 'string' && 'result' in r,
  );
  return ok ? (result as CheckOut[]).map((c) => ({ ...c, detail: String(c.detail ?? '') })) : null;
}

/** Calls grouped by turn, in call order (the store's order: tool_calls.id). */
export function turns(calls: ToolCallOut[]): { turn: number; calls: ToolCallOut[] }[] {
  const out: { turn: number; calls: ToolCallOut[] }[] = [];
  for (const call of [...calls].sort((a, b) => a.id - b.id)) {
    const last = out.at(-1);
    if (last && last.turn === call.turn) last.calls.push(call);
    else out.push({ turn: call.turn, calls: [call] });
  }
  return out;
}

/** Pages Ember asked to see, in the order it asked, each once (only real pages of the sheet). */
export function askedPages(calls: ToolCallOut[], pages: number | null): number[] {
  const seen: number[] = [];
  for (const c of [...calls].sort((a, b) => a.id - b.id)) {
    if (c.tool !== 'get_page_image') continue;
    const n = Number(c.args.page);
    if (Number.isInteger(n) && n > 0 && (!pages || n <= pages) && !seen.includes(n)) seen.push(n);
  }
  return seen;
}

/** Open queued flags as the queue counts them: one item per sheet, field, type and value pair (plan D3). */
export function openItems(flags: FlagOut[]): FlagOut[][] {
  const items = new Map<string, FlagOut[]>();
  for (const f of flags) {
    if (f.status !== 'open' || !QUEUED_TYPES.has(f.type)) continue;
    const key = JSON.stringify([f.field, f.type, f.chosen_value, f.other_value]);
    items.set(key, [...(items.get(key) ?? []), f]);
  }
  return [...items.values()];
}

/** "Final answer: 15 fields, 9 notes, none needs a person." (counts from the store, never estimated) */
export function finalLine(fields: FieldOut[], flags: FlagOut[]): string {
  const notes = flags.filter((f) => f.status === 'info').length;
  const open = openItems(flags).length;
  // a review resolves every flag of its item at once (plan D3): count items, as the queue did
  const reviewed = cards(flags).filter(
    (c) => c[0]!.status !== 'open' && c[0]!.status !== 'info' && QUEUED_TYPES.has(c[0]!.type),
  ).length;
  const need = open === 0 ? 'none needs a person' : open === 1 ? '1 needs a person' : `${open} need a person`;
  const parts = [`${fields.length} fields`, `${notes} ${notes === 1 ? 'note' : 'notes'}`, need];
  if (reviewed) parts.push(`${reviewed} reviewed`);
  return `Final answer: ${parts.join(', ')}.`;
}

/** Flags in the order the timeline shows them: what needs a person first, then what was reviewed, then notes. */
const RANK: Record<string, number> = {
  judgement: 2,
  image_read: 3,
  expected_variation: 4,
  'register info': 5,
  filtered: 6,
};
const rank = (f: FlagOut) =>
  f.status === 'open' ? 0 : f.status !== 'info' ? 1 : (RANK[f.info_category ?? f.type] ?? 7);
export function orderedFlags(flags: FlagOut[]): FlagOut[] {
  return [...flags].sort((a, b) => rank(a) - rank(b) || a.id - b.id);
}

/** The timeline's flag cards: a queued item (open or reviewed) is one card however many flags it holds, as in
 * the queue (plan D3: same field, type and value pair); every info flag is its own card. */
export function cards(flags: FlagOut[]): FlagOut[][] {
  const groups = new Map<string, FlagOut[]>();
  for (const f of orderedFlags(flags)) {
    const key =
      f.status !== 'info' && QUEUED_TYPES.has(f.type)
        ? JSON.stringify([f.status, f.field, f.type, f.chosen_value, f.other_value, f.value_after])
        : `flag ${f.id}`;
    groups.set(key, [...(groups.get(key) ?? []), f]);
  }
  return [...groups.values()];
}

const RESOLVED: Record<string, string> = {
  accepted: "accepted Ember's value",
  other: 'chose the other value',
  edited: 'edited the value',
  not_in_doc: 'marked not in the document',
};

/** "Reviewed: chose the other value (TEFC)." for a resolved queued flag. */
export function resolvedText(flag: FlagOut): string | null {
  const what = RESOLVED[flag.status];
  if (!what) return null;
  return flag.value_after !== null && flag.status !== 'accepted'
    ? `Reviewed: ${what} (${flag.value_after || 'blank'}).`
    : `Reviewed: ${what}.`;
}
