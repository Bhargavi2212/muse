// The words people see (docs/phases/PHASE-4-plain-language.md, U10). Every sentence here is the spec's, word
// for word; every number in it comes from the run data or evidence.json, never typed here. Technical names
// (run ids, prompt version, tokens, tool names, hashes) stay in "Show technical details".
import type { QueueItem, RunOut } from '../data/types';

/** The sheet the public link opens on (PHASE-4-plain-language §2; demo scenes 1 and 3). */
export const DEMO_CATALOG = 'CCPX18346T';

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/** "2026-11-29T14:33:39Z" → "Nov 29" (the date as recorded, UTC). */
export function monthDay(iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? '' : `${MONTHS[d.getUTCMonth()]} ${d.getUTCDate()}`;
}

/** "the full run (Nov 29)" / "the other-brands run (Dec 1)"; any other run keeps its id. */
export function runName(run: Pick<RunOut, 'id' | 'corpus' | 'started_at'>): string {
  const day = monthDay(run.started_at);
  if (run.corpus === 'baldor') return `the full run (${day})`;
  if (run.corpus === 'xvendor') return `the other-brands run (${day})`;
  return run.id;
}

/** The run switch's options (§6). */
export function runChoiceLabel(corpus: string, label: string): string {
  if (corpus === 'baldor') return 'Baldor motors';
  if (corpus === 'xvendor') return 'Other brands (WEG, TECO, AutomationDirect)';
  return label;
}

/** Warning types as people read them (§ word table). */
export const TYPE_PLAIN: Record<string, string> = {
  contradiction: 'The sheet disagrees with itself',
  register_mismatch: 'The sheet disagrees with your records',
  check_fail: "The numbers don't add up",
};

/** Cause names where the spec words them (§2); any other cause keeps its stored label. */
const CAUSE_PLAIN: Record<string, string> = {
  nameplate_vs_spec: 'Nameplate and spec page disagree',
};

export function causePlain(cause: string, label: string): string {
  return CAUSE_PLAIN[cause] ?? label;
}

/** Ember's tools as plain steps (§ word table). */
export const TOOL_PLAIN: Record<string, string> = {
  run_physics_check: 'checked the numbers',
  search_document: 'searched the sheet',
  get_page_image: 'looked at the page',
};

/** "Page 2" / "Pages 6 and 8" / "Pages 2, 3 and 5". */
export function pagesPhrase(pages: number[]): { text: string; plural: boolean } {
  const ps = pages.filter((p) => p > 0);
  if (ps.length <= 1) return { text: `Page ${ps[0] ?? ''}`.trim(), plural: false };
  return { text: `Pages ${ps.slice(0, -1).join(', ')} and ${ps.at(-1)}`, plural: true };
}

/** An enclosure code with what it means for hazardous areas: "XPFC (explosion-proof)". */
function withMeaning(item: QueueItem, value: string): string {
  if (item.field !== 'enclosure') return value;
  const m = item.meanings.find((x) => x.code === value);
  if (m?.explosion_proof === true) return `${value} (explosion-proof)`;
  if (m?.explosion_proof === false) return `${value} (not explosion-proof)`;
  return value;
}

/** A failed power balance from the check's own result: "2 HP = 1491 W out vs … = 1248 W (ratio …)". */
export function powerBalance(item: QueueItem): { hp: string; need: string; got: string } | null {
  for (const c of item.checks) {
    if (c.check !== 'power_balance' || c.result !== 'FAIL') continue;
    const m = /([\d.]+) HP = (\d+) W\b.*= (\d+) W \(ratio/.exec(c.detail);
    if (m) return { hp: m[1]!, need: m[2]!, got: m[3]! };
  }
  return null;
}

/** A field's own physics check: when it failed, the card is about that, not the power balance. */
const OWN_CHECK: Record<string, string> = {
  efficiency_full_load_pct: 'efficiency_range',
  power_factor_pct: 'power_factor_range',
  service_factor: 'service_factor_value',
  rated_speed_rpm: 'rated_speed_vs_synchronous',
  full_load_current_a: 'current_falls_as_voltage_rises',
  voltage_v: 'current_falls_as_voltage_rises',
  frequency_hz: 'frequency_value',
  number_of_poles: 'poles_value',
};

const RANGE_NAME: Record<string, string> = {
  efficiency_range: 'Efficiency',
  power_factor_range: 'Power factor',
  service_factor_value: 'Service factor',
  poles_value: 'Poles',
};

const num = (x: string) => Number(x).toLocaleString('en-US', { maximumFractionDigits: 3 });

/** A failed check in her words (Bhargavi, Dec 1), every number from the check's own recorded result. */
export function checkSentence(check: { check: string; detail: string }): string {
  const d = check.detail;
  if (check.check === 'power_balance') {
    const m = /([\d.]+) HP = (\d+) W\b.*= (\d+) W \(ratio/.exec(d);
    if (m)
      return `These ratings can't all be true: ${m[1]} HP needs about ${num(m[2]!)} W, but the volts × amps × efficiency here give ${num(m[3]!)} W.`;
  }
  if (check.check === 'current_falls_as_voltage_rises') {
    const pairs = [...d.matchAll(/([\d.]+) V -> ([\d.]+) A/g)].map((m) => ({ v: m[1]!, a: m[2]! }));
    for (const hi of pairs)
      for (const lo of pairs)
        if (Number(hi.v) > Number(lo.v) && Number(hi.a) >= Number(lo.a))
          return `At a higher voltage the motor should draw less current, but here ${hi.v} V draws ${hi.a} A and ${lo.v} V draws ${lo.a} A.`;
  }
  if (check.check === 'rated_speed_vs_synchronous') {
    const m = /^([\d.]+) rpm does not fit ([\d.]+) poles at ([\d.]+) Hz \(synchronous ([\d.]+)\)/.exec(d);
    if (m && Number(m[1]) > Number(m[4]))
      // "can't run faster than" is only true above synchronous speed
      return `A ${m[2]}-pole motor on ${m[3]} Hz can't run faster than ${num(m[4]!)} rpm, but the sheet says ${num(m[1]!)}.`;
  }
  if (check.check === 'frequency_value') {
    const m = /^([\d.]+) Hz/.exec(d);
    if (m) return `${m[1]} Hz isn't a standard supply frequency (50 or 60 Hz).`;
  }
  const range = RANGE_NAME[check.check];
  if (range) {
    const m = /^([\d.]+)(%?) \(expected ([^)]+)\)/.exec(d);
    if (m) return `${range} ${m[1]}${m[2] ? ' %' : ''} is outside what a motor can have (${m[3]}).`;
  }
  // the check's result in words: "460 V -> 140 A" reads "460 V draws 140 A"
  const words = d.replace(/ -> /g, ' draws ').replace(/, (?=[\d.]+ V draws)/g, ' and ');
  return `These ratings can't all be true: ${words}.`;
}

/** The failed check a "numbers don't add up" card is about: its field's own, else the power balance, else
 * the first that failed. */
function cardCheck(item: QueueItem): { check: string; detail: string } | null {
  const failed = item.checks.filter((c) => c.result === 'FAIL');
  const own = OWN_CHECK[item.field];
  return (
    failed.find((c) => c.check === own) ??
    failed.find((c) => c.check === 'power_balance') ??
    failed[0] ??
    null
  );
}

/** The card's top line (§3), one per warning type. */
export function cardHeadline(item: QueueItem): string {
  if (item.type === 'register_mismatch') {
    const records = `Your records say ${withMeaning(item, item.other_value)}.`;
    // a sheet with no value for the field: only the records' half of the sentence (wording asked, U10)
    return item.chosen_value.trim()
      ? `The sheet says ${withMeaning(item, item.chosen_value)}. ${records}`
      : records;
  }
  if (item.type === 'check_fail') {
    const c = cardCheck(item);
    return c ? checkSentence(c) : "These ratings can't all be true.";
  }
  const a = pagesPhrase(item.chosen_pages);
  const b = pagesPhrase(item.other_pages);
  return (
    `${a.text} ${a.plural ? 'say' : 'says'} ${withMeaning(item, item.chosen_value)}. ` +
    `${b.text} ${b.plural ? 'say' : 'says'} ${withMeaning(item, item.other_value)}.`
  );
}

/** Why it matters, where the field has one (§3, fixed text per field). */
const WHY: Record<string, string> = {
  enclosure: 'Explosion-proof matters if this motor goes into a hazardous area.',
  service_factor: 'Service factor sets how hard the motor can be pushed and how its protection is set.',
  insulation_class: 'Insulation class sets the temperature the motor can safely run at.',
  efficiency_full_load_pct: 'Efficiency affects energy cost and efficiency-rule compliance.',
  power_factor_pct: 'Efficiency affects energy cost and efficiency-rule compliance.',
};
const FITS = 'This decides which replacement motor or spare part fits.';
for (const f of [
  'rated_speed_rpm',
  'number_of_poles',
  'frame',
  'voltage_v',
  'full_load_current_a',
  'rated_power_hp',
])
  WHY[f] = FITS;

export function whyItMatters(field: string): string | null {
  return WHY[field] ?? null;
}

/** "This is a recording of a real run. Buttons are off." (replaces "Replay: read-only"). */
export const REPLAY_NOTE = 'This is a recording of a real run. Buttons are off.';

/** What each physics check is about, to finish "the numbers don't add up for …" (§4). */
const CHECK_ABOUT: Record<string, string> = {
  power_balance: 'power',
  current_falls_as_voltage_rises: 'current and voltage',
  rated_speed_vs_synchronous: 'speed',
  efficiency_range: 'efficiency',
  power_factor_range: 'power factor',
  service_factor_value: 'service factor',
};

type Check = { check: string; result: string };
type Call = { tool: string; args: Record<string, unknown>; result: unknown };

/** The last physics check's results, as recorded. */
function lastChecks(calls: Call[]): Check[] | null {
  const last = [...calls].reverse().find((c) => c.tool === 'run_physics_check');
  return last && Array.isArray(last.result) ? (last.result as Check[]) : null;
}

/** Sheet page's plain steps (§4), from the recorded calls, fields and flags only. */
export function sheetSteps(d: {
  sheet: { pages: number | null };
  tool_calls: Call[];
  fields: { value_raw: string }[];
  flags: { status: string }[];
}): string[] {
  const steps: string[] = [];
  if (d.sheet.pages) steps.push(`Read the ${d.sheet.pages}-page datasheet.`);
  const checks = lastChecks(d.tool_calls);
  if (checks && checks.length) {
    const failed = checks.filter((c) => c.result === 'FAIL');
    if (failed.length) {
      const about = [...new Set(failed.map((c) => CHECK_ABOUT[c.check] ?? c.check))];
      const list = about.length > 1 ? `${about.slice(0, -1).join(', ')} and ${about.at(-1)}` : about[0];
      steps.push(
        `${failed.length} ${failed.length === 1 ? 'check' : 'checks'} failed: the numbers don't add up for ${list}`,
      );
    } else {
      const passed = checks.filter((c) => c.result === 'PASS').length;
      steps.push(`Checked the numbers: ${passed} of ${checks.length} checks passed.`);
    }
  }
  for (const c of d.tool_calls.filter((x) => x.tool === 'get_page_image')) {
    const page = Number(c.args.page);
    if (Number.isInteger(page) && page > 0)
      steps.push(`Looked at page ${page} as an image, because the text there was unclear.`);
  }
  const read = d.fields.filter((f) => f.value_raw.trim()).length;
  const open = d.flags.filter((f) => f.status === 'open').length;
  steps.push(`Result: ${read} ratings read, ${open} need a person.`);
  return steps;
}
