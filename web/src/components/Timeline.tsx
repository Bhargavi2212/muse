// "What Ember did" (02 §4.4, SheetDetail mockup, plan U9): each turn's tool calls with a code caption, their
// arguments and the recorded result, then the final answer's counts and its flags as typed cards. Only what
// was stored: no sentence here claims to be Ember's thinking.
import { Link } from 'react-router';

import type { FieldOut, FlagOut, ToolCallOut } from '../data/types';
import { capitalise, fieldLabel } from '../lib/fields';
import { argsText, caption, checksOf, cards, finalLine, resolvedText, turns } from '../lib/timeline';
import { CheckResults } from './FlagCard';

const CARD = {
  queued: 'border-queued-border bg-selected',
  judge: 'border-judgement-border bg-judgement-tint',
  image: 'border-image-border bg-image-tint',
  info: 'border-border bg-surface',
} as const;
const BADGE = {
  queued: 'bg-queued-bg text-queued',
  judge: 'bg-judgement-bg text-judgement',
  image: 'bg-image-bg text-image',
  info: 'bg-ground text-muted',
} as const;
type Kind = keyof typeof CARD;

const TYPE_WORD: Record<string, string> = {
  contradiction: 'contradiction',
  register_mismatch: 'register',
  check_fail: 'check failed',
  judgement: 'judgement',
  image_read: 'image',
  expected_variation: 'expected variation',
};

function flagView(f: FlagOut): { kind: Kind; badge: string } {
  if (f.status !== 'info') return { kind: 'queued', badge: `⚠ ${TYPE_WORD[f.type] ?? f.type}` };
  switch (f.info_category) {
    case 'judgement':
      return { kind: 'judge', badge: '⚖ judgement' };
    case 'image_read':
      return { kind: 'image', badge: '🖼 image' };
    case 'expected_variation':
      return { kind: 'info', badge: '≈ expected variation' };
    case 'filtered':
      return { kind: 'info', badge: 'ⓘ filtered' };
    default:
      return { kind: 'info', badge: 'ⓘ register info' };
  }
}

function Call({ call }: { call: ToolCallOut }) {
  const checks = call.tool === 'run_physics_check' ? checksOf(call.result) : null;
  const text = typeof call.result === 'string' ? call.result : null;
  return (
    <li className="rounded-lg border border-call-border bg-surface px-3 py-2.5 text-[13px]">
      <div className="text-muted">{capitalise(caption(call))}</div>
      <div className="mt-0.5">
        <span className="mono font-semibold">{call.tool}</span>
        <span className="mono">{argsText(call)}</span>
      </div>
      {call.tool === 'run_physics_check' && (
        <details className="mt-1 text-xs text-muted">
          <summary className="cursor-pointer">The draft Ember sent</summary>
          <dl className="mono m-0 mt-1 grid grid-cols-[max-content_1fr] gap-x-3">
            {Object.entries(call.args).map(([k, v]) => (
              <div key={k} className="contents">
                <dt>{k}</dt>
                <dd className="m-0 break-all">{String(v)}</dd>
              </div>
            ))}
          </dl>
        </details>
      )}
      <div className="mono mt-1.5 text-xs leading-normal text-muted">
        {checks ? (
          <CheckResults checks={checks} />
        ) : text !== null ? (
          <pre className="m-0 font-[inherit] whitespace-pre-wrap">→ {text}</pre>
        ) : (
          <pre className="m-0 font-[inherit] whitespace-pre-wrap">→ {JSON.stringify(call.result)}</pre>
        )}
      </div>
    </li>
  );
}

const pagesOf = (ps: number[]) => {
  const real = [...new Set(ps.filter((p) => p > 0))].sort((a, b) => a - b);
  return real.length ? ` (${real.map((p) => `p${p}`).join(', ')})` : '';
};

/** One card for a queue item's flags (or one info flag): pages merged, each distinct detail once. */
function FlagCardSmall(props: { flags: FlagOut[]; runId: string }) {
  const f = props.flags[0]!;
  const v = flagView(f);
  const original = f.ember_original;
  const resolved = resolvedText(f);
  return (
    <li className={`rounded-lg border px-3 py-2.5 text-[13px] leading-normal ${CARD[v.kind]}`}>
      <span
        className={`mr-1.5 inline-block rounded-[5px] px-[7px] py-0.5 text-[11.5px] font-semibold ${BADGE[v.kind]}`}
      >
        {v.badge}
      </span>
      <b>{capitalise(fieldLabel(f.field))}</b> · {f.cause_label}
      <div className="mono mt-1 text-xs">
        {f.chosen_value || '(blank)'}
        {pagesOf(props.flags.map((x) => x.chosen_page))}
        {f.other_value && ` vs ${f.other_value}${pagesOf(props.flags.map((x) => x.other_page))}`}
      </div>
      {original ? (
        <p className="m-0 mt-1">
          Ember flagged it as {TYPE_WORD[original.type] ?? original.type} ({original.cause_label}):{' '}
          {original.detail}
        </p>
      ) : (
        [...new Set(props.flags.map((x) => x.detail))].map((d) => (
          <p key={d} className="m-0 mt-1">
            {d}
          </p>
        ))
      )}
      {f.status === 'open' && (
        <p className="m-0 mt-1">
          <Link to={`/queue?run=${encodeURIComponent(props.runId)}&item=${f.id}`}>
            Open in the review queue
          </Link>
        </p>
      )}
      {resolved && <p className="m-0 mt-1 text-accepted">{resolved}</p>}
    </li>
  );
}

export function Timeline(props: {
  runId: string;
  calls: ToolCallOut[];
  fields: FieldOut[];
  flags: FlagOut[];
}) {
  const fromImage = props.fields.filter((f) => f.from_image && f.value_raw);
  return (
    <section className="rounded-[10px] border border-border bg-surface p-[18px]" aria-label="What Ember did">
      <h2 className="m-0 mb-1 text-[15px] font-bold">What Ember did</h2>
      <p className="m-0 mb-4 text-[13px] text-muted">
        Each step is a tool call Ember chose. Code ran the tool and returned the result.
      </p>
      <ol className="m-0 flex list-none flex-col gap-3.5 p-0">
        {turns(props.calls).map((t) => (
          <li key={`${t.turn}-${t.calls[0]!.id}`} className="flex gap-3.5">
            <div className="mono flex h-7 flex-[0_0_28px] items-center justify-center rounded-full bg-ink text-xs font-semibold text-surface">
              <span className="sr-only">Turn </span>
              {t.turn}
            </div>
            <ul className="m-0 flex flex-1 list-none flex-col gap-2 p-0">
              {t.calls.map((c) => (
                <Call key={c.id} call={c} />
              ))}
            </ul>
          </li>
        ))}
        <li className="flex gap-3.5">
          <div
            className="flex h-7 flex-[0_0_28px] items-center justify-center rounded-full bg-accent text-xs font-semibold text-surface"
            aria-hidden="true"
          >
            ✓
          </div>
          <div className="flex flex-1 flex-col gap-2">
            <div className="text-[13px] text-muted">{finalLine(props.fields, props.flags)}</div>
            <ul className="m-0 flex list-none flex-col gap-2 p-0">
              {fromImage.length > 0 && (
                <li className={`rounded-lg border px-3 py-2.5 text-[13px] ${CARD.image}`}>
                  <span
                    className={`mr-1.5 inline-block rounded-[5px] px-[7px] py-0.5 text-[11.5px] font-semibold ${BADGE.image}`}
                  >
                    🖼 image
                  </span>
                  <b>
                    {fromImage.length} {fromImage.length === 1 ? 'value' : 'values'} read from a page image:
                  </b>{' '}
                  {fromImage.map((f) => fieldLabel(f.field)).join(', ')}.
                </li>
              )}
              {cards(props.flags).map((c) => (
                <FlagCardSmall key={c[0]!.id} flags={c} runId={props.runId} />
              ))}
            </ul>
          </div>
        </li>
      </ol>
    </section>
  );
}
