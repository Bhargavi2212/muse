// 07 §7 lib/format: money, tokens, durations, values with units (02 §6: monospace numbers, units always shown).

/** "$0.0198", "$4.42", "$0.00129": enough digits that small per-sheet costs never read as $0.00. */
export function money(usd: number, digits?: number): string {
  const d = digits ?? (usd === 0 || Math.abs(usd) >= 1 ? 2 : Math.abs(usd) >= 0.01 ? 4 : 5);
  return `$${usd.toFixed(d)}`;
}

/** "19,655" */
export function count(n: number): string {
  return n.toLocaleString('en-US');
}

/** "4.2 s", "21 min 39 s" */
export function duration(seconds: number): string {
  if (seconds < 59.95) return `${seconds.toFixed(1)} s`; // 59.97 rounds to a minute, not "60.0 s"
  const whole = Math.round(seconds);
  return `${Math.floor(whole / 60)} min ${whole % 60} s`;
}

/** "64%" from a 0-1 share */
export function percent(share: number): string {
  return `${Math.round(share * 100)}%`;
}

/** A field value with its unit ("230/460 V"); blank values read as an em dash (02 §1: blank —). */
export function valueWithUnit(value: string, unit: string): string {
  if (!value) return '—';
  return unit && unit !== '%' ? `${value} ${unit}` : unit === '%' ? `${value}%` : value;
}

/** "Nov 29" (the LiveRun mockup's run line). */
export function shortDay(iso: string): string {
  return new Date(iso).toLocaleDateString('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' });
}

/** "2026-11-29" from an ISO timestamp (replay label). */
export function day(iso: string): string {
  return iso.slice(0, 10);
}
