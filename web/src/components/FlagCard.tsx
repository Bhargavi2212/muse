// The flag card (ReviewQueue mockup, plan D3/D4/D11). Only stored or code-made text: the values with their
// pages, "Means" from normalise for an enclosure, Ember's explanation exactly as stored, a register note from
// a template, and for a check that failed, the check result the tool returned beside Ember's text.
// PHASE-4-plain-language §3: "What Ember saw" and "Ember's pick" stay in view; the type badge, the value
// table and the raw check results move into "Show technical details".
import type { QueueItem } from '../data/types';
import { TYPE_BADGE } from '../lib/fields';
import { TechDetails } from './TechDetails';

const pages = (ps: number[]) =>
  ps
    .filter((p) => p > 0)
    .map((p) => `p${p}`)
    .join(', '); // 0: no page

function meaning(item: QueueItem, code: string): string {
  const m = item.meanings.find((x) => x.code === code);
  if (!m) return '';
  const xp =
    m.explosion_proof === true ? 'explosion-proof' : m.explosion_proof === false ? 'not explosion-proof' : '';
  return [xp, m.family && m.family !== m.code ? `${m.family} family` : ''].filter(Boolean).join(', ');
}

/** Plan D4: "Your register says {value} ({source}). It matches Page {X}." + the explosion-proof line. */
export function registerNote(item: QueueItem): string | null {
  const reg = item.register_note;
  if (!reg) return null;
  const same = (a: string) => a.trim().toUpperCase() === reg.value.trim().toUpperCase();
  const matches = same(item.other_value)
    ? ' It matches Page B.'
    : same(item.chosen_value)
      ? ' It matches Page A.'
      : '';
  // the source may carry its own brackets ("… (saved Nov 26)"): then a comma, not nested brackets
  const from = reg.source.includes('(') ? `, from ${reg.source}` : ` (${reg.source})`;
  let line = `Your register says ${reg.value}${from}.${matches}`;
  if (item.field === 'enclosure') {
    const ours = item.meanings.find((m) => m.code === item.chosen_value);
    const theirs = item.meanings.find((m) => same(m.code));
    if (ours && theirs && ours.explosion_proof !== theirs.explosion_proof && ours.explosion_proof !== null) {
      const [xp, not] = ours.explosion_proof ? [ours.code, theirs.code] : [theirs.code, ours.code];
      line += ` ${xp} is explosion-proof; ${not} is not.`;
    }
  }
  return line;
}

/** Phase 4 U4: a register value from an earlier run's accepted values is the sheet's previous revision:
 * "Before (approved <date>) → After (new sheet, page N)". */
export function revisionLine(item: QueueItem): string | null {
  const rev = item.revision;
  if (!rev) return null;
  const page = item.chosen_pages.find((p) => p > 0);
  const approved = rev.approved_on ? `approved ${rev.approved_on}` : `approved in run ${rev.run_id}`;
  const after = page ? `new sheet, page ${page}` : 'new sheet';
  return `Before (${approved}): ${item.other_value || '(blank)'} → After (${after}): ${item.chosen_value || '(blank)'}`;
}

const REASON_LABEL: Record<string, string> = {
  sheet_revision: 'sheet revision',
  register_entry_error: 'register entry error',
  different_rating_printed: 'a different rating printed',
  unit_or_format: 'unit or format',
  unclear: 'unclear',
};

/** F12 (TRD §2.7): "Why they differ: … (page N)", or "(unverified)" when the page doesn't print the value. */
export function explanationLine(item: QueueItem): string | null {
  const e = item.explanation;
  if (!e) return null;
  const where = e.verified ? `(page ${e.page})` : '(unverified)';
  return `Why they differ: ${e.text} ${where}`;
}

const RESULT_STYLE: Record<string, string> = {
  FAIL: 'text-queued',
  REVIEW: 'text-judgement',
  PASS: 'text-accepted',
};
const CHECK_ORDER: Record<string, number> = { FAIL: 0, REVIEW: 1, SKIP: 2, PASS: 3 };

export function FlagCard({ item }: { item: QueueItem }) {
  const isRegister = item.type === 'register_mismatch';
  const showMeans = item.field === 'enclosure' && item.meanings.length > 0;
  const rev = item.revision;
  const rows = [
    {
      value: item.chosen_value,
      where: rev ? `after: new sheet, ${pages(item.chosen_pages)}` : pages(item.chosen_pages),
      means: meaning(item, item.chosen_value),
    },
  ];
  if (isRegister || item.other_value.trim())
    rows.push({
      value: item.other_value,
      where: rev
        ? `before: approved in run ${rev.run_id}${rev.approved_on ? ` on ${rev.approved_on}` : ''}`
        : isRegister
          ? 'your register'
          : pages(item.other_pages),
      means: meaning(item, item.other_value),
    });
  if (rev) rows.reverse(); // before, then after
  const revision = revisionLine(item);
  const note = registerNote(item);
  const cell = 'border-b border-rule px-3 py-[9px] text-left align-top';
  return (
    <div className="rounded-[10px] border border-border bg-surface p-[18px]">
      {revision && <p className="m-0 text-sm font-semibold">{revision}</p>}
      {item.explanation && (
        <p className="m-0 mt-3 text-sm leading-[1.55] first:mt-0">
          {explanationLine(item)}{' '}
          <span className="text-muted">
            Ember, likely {REASON_LABEL[item.explanation.reason] ?? item.explanation.reason}
          </span>
        </p>
      )}
      {!isRegister && (
        <div className="mt-3 first:mt-0">
          <div className="text-xs font-bold tracking-[0.05em] text-muted-2 uppercase">What Ember saw</div>
          {item.details.map((d, i) => (
            <p key={i} className="m-0 mt-1.5 text-sm leading-[1.55]">
              {d}
            </p>
          ))}
          <p className="m-0 mt-1.5 text-sm">
            Ember&apos;s pick: <b className="mono">{item.chosen_value || '(blank)'}</b>.
          </p>
        </div>
      )}
      {note && (
        <div className="mt-3.5 rounded-lg border border-register-border bg-register-bg p-3 text-[13.5px] leading-normal first:mt-0">
          {note}
        </div>
      )}
      <TechDetails className="mt-3.5">
        <div className="inline-flex items-center gap-1.5 self-start rounded-xl bg-queued-bg px-2.5 py-1 text-xs font-bold text-queued">
          {TYPE_BADGE[item.type] ?? item.type} · {item.cause_label} · {item.type}/{item.cause}
        </div>
        <div className="overflow-hidden rounded-lg border border-rule text-ink">
          <table className="w-full border-collapse text-[13px] [&_tr:last-child_td]:border-b-0">
            <thead>
              <tr className="bg-row-hover">
                <th className={`${cell} font-semibold`}>Value</th>
                <th className={`${cell} font-semibold`}>Where</th>
                {showMeans && <th className={`${cell} font-semibold`}>Means</th>}
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => (
                <tr key={i}>
                  <td className={`${cell} mono font-bold`}>{r.value || '(blank)'}</td>
                  <td className={cell}>{r.where}</td>
                  {showMeans && <td className={cell}>{r.means}</td>}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {isRegister &&
          item.details.map((d, i) => (
            <p key={i} className="m-0 text-[13px]">
              Register compare: {d}
            </p>
          ))}
        {item.checks.length > 0 && (
          <div>
            <div className="text-xs font-bold tracking-[0.05em] text-muted-2 uppercase">
              What the check returned to Ember
            </div>
            <CheckResults checks={item.checks} />
          </div>
        )}
      </TechDetails>
    </div>
  );
}

/** Failures and REVIEWs first (in that order), then the passes folded: "N checks passed" opens to each one.
 * Used by the queue card and Sheet detail's timeline, so both read the same. */
export function CheckResults({ checks }: { checks: QueueItem['checks'] }) {
  const sorted = [...checks].sort((a, b) => (CHECK_ORDER[a.result] ?? 2) - (CHECK_ORDER[b.result] ?? 2));
  const notPassed = sorted.filter((c) => c.result !== 'PASS');
  const passed = sorted.filter((c) => c.result === 'PASS');
  return (
    <>
      {notPassed.length > 0 && <CheckList checks={notPassed} />}
      {passed.length > 0 && (
        <details className="mt-1 text-[13px] text-muted">
          <summary className="cursor-pointer">
            {passed.length} {passed.length === 1 ? 'check' : 'checks'} passed
          </summary>
          <CheckList checks={passed} />
        </details>
      )}
    </>
  );
}

function CheckList({ checks }: { checks: QueueItem['checks'] }) {
  return (
    <ul className="m-0 mt-1.5 list-none p-0 text-[13px]">
      {checks.map((c, i) => (
        <li key={i} className="mono border-b border-rule py-1 last:border-b-0">
          <b className={RESULT_STYLE[c.result] ?? ''}>{c.result}</b> {c.check}: {c.detail}
        </li>
      ))}
    </ul>
  );
}
