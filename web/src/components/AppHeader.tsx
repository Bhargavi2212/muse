// The header of every mockup: logo + name, nav (Start run · Live run · Review queue [count] · Export),
// budget meter. Replay adds the label of 02 §5 in plain words (PHASE-4-plain-language §6: "Recording of a real
// run · Nov 29 · 3,433 datasheets · $4.42"); there the budget bar and run id are technical details.
import { useQuery } from '@tanstack/react-query';
import { NavLink, useLocation, useMatch, useNavigate, useSearchParams } from 'react-router';

import { useAdapter } from '../data';
import { useBudget, useDefaultRunId, useQueue, useRun } from '../hooks/useRun';
import { count, day, money } from '../lib/format';
import { monthDay, runChoiceLabel } from '../lib/plain';
import { isReplayRun } from '../data/replayAdapter';
import { BudgetMeter } from './BudgetMeter';
import { TechDetails } from './TechDetails';

const linkClass = ({ isActive }: { isActive: boolean }) =>
  `rounded-md px-2 py-1.5 text-[13px] font-medium no-underline sm:px-3 sm:py-2 sm:text-sm ${
    isActive ? 'bg-hover text-ink' : 'text-muted hover:bg-hover hover:text-ink'
  }`;

/** Where the run switch goes: the same screen for the other run where it has one, else that run's Live run
 * (a sheet belongs to one run). */
export function switchRunPath(pathname: string, runId: string): string {
  const run = encodeURIComponent(runId);
  return ['/queue', '/export', '/evidence'].includes(pathname) ? `${pathname}?run=${run}` : `/run/${run}`;
}

export function AppHeader() {
  const adapter = useAdapter();
  // the run on screen (its URL), else the one opened last here (replay: the recorded run)
  const onRun = useMatch('/run/:runId')?.params.runId;
  const [search] = useSearchParams();
  const fallback = useDefaultRunId().data ?? null;
  // a sheet link without ?run= (typed or shared by hand): the sheet's own run, so the header matches it
  const onSheet = Number(useMatch('/sheet/:sheetId')?.params.sheetId);
  const askSheet = Number.isInteger(onSheet) && onSheet > 0 && !onRun && !search.get('run');
  const sheet = useQuery({
    queryKey: ['sheet', onSheet], // Sheet detail's own query: one fetch for both
    queryFn: () => adapter.getSheet(onSheet),
    enabled: askSheet,
    retry: false,
  });
  const sheetRun = askSheet ? (sheet.data?.sheet.run_id ?? null) : null;
  const runId = onRun ?? search.get('run') ?? sheetRun ?? fallback;
  const queue = useQueue(runId);
  const run = useRun(adapter.mode === 'replay' ? runId : null);
  const budget = useBudget();
  const replay = run.data && isReplayRun(run.data) ? run.data : undefined;
  const withRun = (path: string) => (runId ? `${path}?run=${encodeURIComponent(runId)}` : path);
  // the replay's recorded runs (U6b): a switch when it holds more than one
  const runs = useQuery({
    queryKey: ['replayRuns'],
    queryFn: () => adapter.replayRuns(),
    enabled: adapter.mode === 'replay',
  });
  const navigate = useNavigate();
  const { pathname } = useLocation();

  return (
    <header className="flex flex-wrap items-center gap-4 border-b border-border bg-surface px-4 py-3 sm:px-7">
      <div className="mr-3 flex items-center gap-2.5">
        <svg
          width="22"
          height="22"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          className="text-ink"
          strokeWidth="2"
          aria-hidden="true"
        >
          <rect x="4" y="3" width="16" height="18" rx="2" />
          <path d="M8 8h8M8 12h8M8 16h5" />
          <path d="M15 16l1.5 1.5L19 15" className="stroke-accent" />
        </svg>
        <span className="text-base font-bold tracking-tight">Datasheet Backlog</span>
      </div>
      <nav className="flex flex-wrap gap-1" aria-label="Main">
        {/* U12: in the recording too, as in the mockups (it plays a recorded run, never spends) */}
        <NavLink to="/start" className={linkClass}>
          Start run
        </NavLink>
        <NavLink to={runId ? `/run/${encodeURIComponent(runId)}` : '/run'} className={linkClass}>
          Live run
        </NavLink>
        <NavLink to={withRun('/queue')} className={linkClass}>
          Review queue{' '}
          {queue.data && (
            <span className="mono rounded-[10px] bg-queued-bg px-[7px] py-px text-xs text-queued">
              {count(queue.data.n_items)}
            </span>
          )}
        </NavLink>
        <NavLink to={withRun('/export')} className={linkClass}>
          Export
        </NavLink>
      </nav>
      <div className="ml-auto flex max-w-full min-w-0 flex-wrap items-center gap-4">
        {runs.data && runs.data.length > 1 && runId && (
          <label className="flex max-w-full min-w-0 items-center gap-2 text-[13px] text-muted">
            Run
            <select
              value={runId}
              onChange={(e) => void navigate(switchRunPath(pathname, e.target.value))}
              className="max-w-full min-w-0 rounded-md border border-border bg-surface px-2 py-1 text-[13px] text-ink"
            >
              {runs.data.map((r) => (
                <option key={r.id} value={r.id}>
                  {runChoiceLabel(r.corpus, r.label)} · {count(r.n_sheets)} datasheets
                </option>
              ))}
            </select>
          </label>
        )}
        {replay && (
          <span className="text-[13px] text-muted">
            Recording of a real run · {monthDay(replay.replay.recorded_at)} · {count(replay.n_sheets)}{' '}
            datasheets · <span className="mono">{money(replay.spent_usd, 2)}</span>
          </span>
        )}
        {/* the budget bar is for the person running it; on the public recording it is a technical detail */}
        {budget.data &&
          (replay ? (
            <TechDetails>
              <span className="mono">
                run {replay.id} · recorded {day(replay.replay.recorded_at)}
              </span>
              <BudgetMeter spent={budget.data.spent_usd} stop={budget.data.stop_usd} />
            </TechDetails>
          ) : (
            <BudgetMeter spent={budget.data.spent_usd} stop={budget.data.stop_usd} />
          ))}
      </div>
    </header>
  );
}
