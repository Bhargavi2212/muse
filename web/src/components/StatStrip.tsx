// The one-line stat strip of the LiveRun mockup (02 §4.2: money visible: spent, per sheet, cached share), in
// plain words (PHASE-4-plain-language §1); the cache share, tool calls and the logged-only counts sit in
// "Show technical details".
import { count, duration, money, percent } from '../lib/format';
import type { RunStats } from '../lib/runStats';
import { TechDetails } from './TechDetails';

function Stat({ label, value, tone }: { label: string; value: string; tone?: 'queued' }) {
  return (
    <div className="flex flex-col gap-0.5 border-r border-rule px-3 py-1 last:border-r-0 sm:px-[18px] sm:py-1.5">
      <span className="text-[11px] font-semibold tracking-[0.04em] text-muted-2 uppercase sm:text-xs">
        {label}
      </span>
      <span className={`mono text-base font-semibold sm:text-lg ${tone === 'queued' ? 'text-queued' : ''}`}>
        {value}
      </span>
    </div>
  );
}

export function StatStrip({ stats, needPerson }: { stats: RunStats; needPerson?: number }) {
  // warnings as they arrive; once the run is done, the queue's places (warnings about the same value merge)
  const queue = count(needPerson ?? stats.queued + stats.queuedRegister);
  return (
    <section aria-label="Run numbers" className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center rounded-[10px] border border-border bg-surface py-2">
        <Stat label="Datasheets read" value={`${count(stats.done)} / ${count(stats.total)}`} />
        <Stat label="Cost so far" value={money(stats.spent)} />
        <Stat label="Cost per sheet" value={money(stats.perSheet)} />
        <Stat label="Time per sheet" value={duration(stats.avgSeconds)} />
        <Stat label="Need a person" value={queue} tone="queued" />
      </div>
      <TechDetails>
        <div className="flex flex-wrap items-center rounded-[10px] border border-border bg-surface py-2 text-ink">
          <Stat label="From cache" value={percent(stats.cachedShare)} />
          <Stat label="Tool calls" value={count(stats.toolCalls)} />
          <Stat
            label="Logged, not queued"
            value={`${count(stats.judgements)} ⚖ · ${count(stats.images)} image`}
          />
        </div>
      </TechDetails>
    </section>
  );
}
