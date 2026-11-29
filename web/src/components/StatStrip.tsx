// The one-line stat strip of the LiveRun mockup (02 §4.2: money visible: spent, per sheet, cached share).
import { count, duration, money, percent } from '../lib/format';
import type { RunStats } from '../lib/runStats';

function Stat({ label, value, tone }: { label: string; value: string; tone?: 'queued' }) {
  return (
    <div className="flex flex-col gap-0.5 border-r border-rule px-[18px] py-1.5 last:border-r-0">
      <span className="text-xs font-semibold tracking-[0.04em] text-muted-2 uppercase">{label}</span>
      <span className={`mono text-lg font-semibold ${tone === 'queued' ? 'text-queued' : ''}`}>{value}</span>
    </div>
  );
}

export function StatStrip({ stats }: { stats: RunStats }) {
  const queue = `${count(stats.queued)}${stats.queuedRegister ? ` + ${count(stats.queuedRegister)} register` : ''}`;
  return (
    <section
      aria-label="Run numbers"
      className="flex flex-wrap items-center rounded-[10px] border border-border bg-surface py-2"
    >
      <Stat label="Sheets" value={`${count(stats.done)} / ${count(stats.total)}`} />
      <Stat label="Spent" value={money(stats.spent)} />
      <Stat label="Per sheet" value={money(stats.perSheet)} />
      <Stat label="From cache" value={percent(stats.cachedShare)} />
      <Stat label="Avg time" value={duration(stats.avgSeconds)} />
      <Stat label="Tool calls" value={count(stats.toolCalls)} />
      <Stat label="In queue" value={queue} tone="queued" />
      <Stat
        label="Logged, not queued"
        value={`${count(stats.judgements)} ⚖ · ${count(stats.images)} image`}
      />
    </section>
  );
}
