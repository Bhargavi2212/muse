// "Before you start" (02 §4.1, Main mockup, plan D18): POST /runs/estimate's numbers, the cost formula as the
// API reports it, the budget left, and the two Start buttons, each disabled with its reason shown.
import type { EstimateOut } from '../data/types';
import { count, money } from '../lib/format';

/** Why a start can't happen; `budget` is the run's own cost (a trial can fit when the full run doesn't). */
export interface Reason {
  kind: 'budget' | 'other';
  text: string;
}
const other = (text: string): Reason => ({ kind: 'other', text });

/** Every reason a start can't happen now (empty: it can). The API checks again; this is so the buttons
 * say why, all at once, so fixing one never uncovers another. */
export function startBlock(opts: {
  readOnly: boolean;
  estimate: EstimateOut | undefined;
  error: string | null;
}): Reason[] {
  if (opts.readOnly) return [other('Replay: read-only. Runs start from the local app.')];
  if (opts.error) return [other(opts.error)];
  const est = opts.estimate;
  if (!est) return [other('Waiting for the estimate.')];
  const out: Reason[] = [];
  if (est.n_sheets === 0) out.push(other('No sheets to run.'));
  if (est.over_budget)
    out.push({
      kind: 'budget',
      text: `The estimate (${money(est.est_usd)}) is above the ${money(est.left_usd)} left before the stop.`,
    });
  if (est.blocked) out.push(other(est.blocked));
  return out;
}

function Row(props: { label: string; value: string | number; muted?: boolean }) {
  return (
    <div className="flex items-baseline justify-between border-b border-rule py-2.5 text-sm">
      <span>{props.label}</span>
      <span className={`mono ${props.muted ? 'text-muted-2' : ''}`}>
        {typeof props.value === 'number' ? count(props.value) : props.value}
      </span>
    </div>
  );
}

export function EstimatePanel(props: {
  estimate: EstimateOut | undefined;
  scanning: string | null; // "Scanning 3,433 PDFs…" while the estimate runs (D18)
  stopUsd: number;
  trialN: number | null;
  trial: EstimateOut | undefined;
  fullBlock: Reason[];
  trialBlock: Reason[];
  onFull: () => void;
  onTrial: () => void;
}) {
  const est = props.estimate;
  // the full run's reasons, then any that only the trial has (its own estimate may be over budget)
  const reasons = [...new Set([...props.fullBlock, ...props.trialBlock].map((r) => r.text))];
  const wait = '…'; // the status line above says what is happening
  return (
    <aside
      aria-label="Before you start"
      className="flex min-w-0 flex-[1_1_340px] flex-col gap-1 rounded-xl border border-border bg-surface px-6 py-[22px]"
    >
      <div className="label-k mb-1.5">Before you start</div>
      {props.scanning && (
        <p role="status" className="m-0 mb-1 text-sm text-muted">
          {props.scanning}
        </p>
      )}
      <Row label="Motor PDFs found" value={est ? est.found : wait} muted={!est} />
      <Row label="AC motors" value={est ? est.ac_list : wait} muted={!est} />
      <Row label="DC or unclear (DC checks)" value={est ? est.dc_or_unclear : wait} muted={!est} />
      {est && est.in_no_manifest > 0 && <Row label="In neither motor list" value={est.in_no_manifest} />}
      <Row label="Duplicates skipped" value={est ? est.duplicates : wait} muted={!est} />
      {est && est.unsupported > 0 && <Row label="Not motor datasheets (skipped)" value={est.unsupported} />}
      {est && est.missing > 0 && <Row label="Listed but missing" value={est.missing} />}
      <Row
        label="With / without text layer"
        value={est ? `${count(est.with_text)} / ${count(est.without_text)}` : wait}
        muted={!est}
      />
      <Row label="Sheets with a register row" value={est ? est.register_matched : wait} muted={!est} />
      <div className="mt-3.5 rounded-[10px] bg-estimate-bg p-4">
        <div className="flex items-baseline justify-between">
          <span className="text-sm text-muted">Estimated cost</span>
          <span className="mono text-[26px] font-semibold">{est ? money(est.est_usd) : '—'}</span>
        </div>
        {est && (
          <div className="mono mt-1 text-xs text-muted">
            {count(est.n_sheets)} × {money(est.usd_per_sheet, 5)} × {est.margin.toFixed(2)} margin
          </div>
        )}
        <div className="mt-3 flex justify-between text-sm">
          <span className="text-muted">Budget left now</span>
          <span className="mono">{est ? money(est.left_usd) : '—'}</span>
        </div>
        <div className="mt-1 flex justify-between text-sm">
          <span className="text-muted">Left after this run</span>
          <span className="mono">
            {!est
              ? '—'
              : est.left_usd >= est.est_usd
                ? `≈ ${money(est.left_usd - est.est_usd)}`
                : `over by ${money(est.est_usd - est.left_usd)}`}
          </span>
        </div>
        <div className="mt-2.5 text-xs text-muted">
          Hard stop at {money(props.stopUsd)}. The run pauses there and can&apos;t resume.
        </div>
      </div>
      <div className="mt-4 flex flex-col gap-2.5">
        <button
          type="button"
          disabled={props.fullBlock.length > 0}
          onClick={props.onFull}
          className="rounded-lg border border-accent bg-accent px-4 py-[13px] text-[15px] font-semibold text-surface disabled:cursor-not-allowed disabled:opacity-50"
        >
          Start full run{est ? ` · ${count(est.n_sheets)} sheets` : ''}
        </button>
        <button
          type="button"
          disabled={props.trialBlock.length > 0}
          onClick={props.onTrial}
          className="rounded-lg border border-control bg-surface px-4 py-[11px] text-sm font-medium text-ink disabled:cursor-not-allowed disabled:opacity-50"
        >
          Trial first · {props.trialN === null ? '?' : count(props.trial?.n_sheets ?? props.trialN)} sheets
          {props.trial ? ` · ≈ ${money(props.trial.est_usd)}` : ''}
        </button>
        {reasons.length > 0 && (
          <ul className="m-0 list-none p-0 text-[13px] text-muted" data-testid="start-reason">
            {reasons.map((r) => (
              <li key={r}>{r}</li>
            ))}
          </ul>
        )}
      </div>
    </aside>
  );
}
