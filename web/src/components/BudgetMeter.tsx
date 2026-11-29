// The header's budget bar (every mockup: "Budget ▭ $0.18 of $8.00"); amber near the stop (02 §4.2).
import { money } from '../lib/format';

const NEAR_STOP = 0.9; // share of the $8 stop at which the bar turns amber

export function BudgetMeter({ spent, stop }: { spent: number; stop: number }) {
  const share = stop > 0 ? Math.min(spent / stop, 1) : 0;
  const near = share >= NEAR_STOP;
  return (
    <div className="flex items-center gap-2.5 text-[13px] text-muted">
      <span>Budget</span>
      <div
        className="relative h-2 w-40 rounded bg-rule"
        role="meter"
        aria-label="Budget spent"
        aria-valuemin={0}
        aria-valuemax={stop}
        aria-valuenow={spent}
        aria-valuetext={`${money(spent, 2)} of ${money(stop, 2)}`}
      >
        <div
          className={`h-2 rounded ${near ? 'bg-queued' : 'bg-accent'}`}
          style={{ width: `${Math.max(share * 100, 1)}%` }}
        />
      </div>
      <span className="mono text-ink">
        {money(spent, 2)} of {money(stop, 2)}
      </span>
    </div>
  );
}
