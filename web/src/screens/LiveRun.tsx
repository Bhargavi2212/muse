// Live run (02 §4.2, LiveRun mockup, plan D13/D14): title + status, replay speed or Pause/Resume, banners
// (03 §7), the stat strip, the run summary once it ends, and the sheets table newest first with the agent
// trail. The table builds from the run's events in every mode (live, finished, replay).
import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { Link, Navigate, useNavigate, useParams } from 'react-router';

import { StatStrip } from '../components/StatStrip';
import { useAdapter } from '../data';
import { rememberRun } from '../data/liveAdapter';
import type { RunOut, RunStatus } from '../data/types';
import { keys, useDefaultRunId, useRun } from '../hooks/useRun';
import { useRunFeed } from '../hooks/useRunFeed';
import { SheetsTable, sheetPath } from '../components/SheetsTable';
import { count, money, percent, shortDay } from '../lib/format';
import { CORPUS_LABEL, runStats } from '../lib/runStats';

const STATUS: Record<RunStatus, { text: string; style: string }> = {
  running: { text: 'Running', style: 'bg-image-bg text-image' },
  paused: { text: 'Paused', style: 'bg-queued-bg text-queued' },
  paused_budget: { text: 'Budget stop reached', style: 'bg-register-bg text-danger' },
  done: { text: 'Done', style: 'bg-accepted-bg text-accepted' },
  failed: { text: 'Failed', style: 'bg-register-bg text-danger' },
};
const TYPE_LABEL: Record<string, string> = {
  contradiction: 'contradictions',
  register_mismatch: 'register',
  check_fail: 'check failed',
};

/** /run: the run the app opens on (the recorded run in replay, the last one opened here when live). */
export function RunRedirect() {
  const run = useDefaultRunId();
  if (run.isPending) return null;
  if (!run.data)
    return (
      <main className="mx-auto max-w-[1180px] px-4 py-9 text-[15px] text-muted sm:px-7">
        No run yet. Start one, or open <code>/run/&lt;run id&gt;</code>.
      </main>
    );
  return <Navigate to={`/run/${encodeURIComponent(run.data)}`} replace />;
}

export function LiveRun() {
  const { runId = null } = useParams();
  const adapter = useAdapter();
  const run = useRun(runId);
  const [speed, setSpeed] = useState(20);
  const { feed, connection } = useRunFeed(adapter, runId, speed);
  const [errorsOnly, setErrorsOnly] = useState(false);
  const [action, setAction] = useState<string | null>(null);
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  useEffect(() => {
    if (runId && adapter.mode === 'live' && feed.status) {
      // a status event (resume, pause, budget stop): read the run row again; drop an old action note
      void queryClient.invalidateQueries({ queryKey: keys.run(runId) });
      setAction(null);
    }
  }, [adapter.mode, runId, feed.status, queryClient]);
  useEffect(() => {
    if (runId && adapter.mode === 'live') {
      rememberRun(runId); // the header's links and queue count follow the open run
      void queryClient.invalidateQueries({ queryKey: keys.defaultRun });
    }
  }, [adapter.mode, runId, queryClient]);

  if (run.isError) return <Problem text={`Can't open run ${runId}: ${String(run.error)}`} />;
  if (!run.data) return null;
  const info = run.data;
  // replay: the status as the recording plays; live: the run's own status (a finished run's old events
  // stream in first, so its first "running" event isn't its state now)
  const status: RunStatus = adapter.mode === 'replay' ? (feed.status ?? 'running') : info.status;
  const stats = runStats(feed, info.n_sheets);
  const control = async (what: 'pause' | 'resume') => {
    setAction(null);
    try {
      setAction((await adapter[what](info.id)).message);
      await queryClient.invalidateQueries({ queryKey: keys.run(info.id) });
    } catch (e) {
      setAction(e instanceof Error ? e.message : String(e));
    }
  };

  return (
    <main className="mx-auto flex max-w-[1400px] flex-col gap-[18px] px-4 py-6 sm:px-7">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="m-0 text-2xl tracking-tight">
              {CORPUS_LABEL[info.corpus] ?? info.corpus} · {count(info.n_sheets)} sheets
            </h1>
            <span className={`rounded-xl px-[9px] py-[3px] text-xs font-semibold ${STATUS[status].style}`}>
              {STATUS[status].text}
            </span>
          </div>
          <div className="mt-1 text-sm text-muted">
            Muse Ember · effort {info.effort} · prompt {info.prompt_version} · {shortDay(info.started_at)}
          </div>
        </div>
        <div className="flex items-center gap-2 text-[13px] text-muted">
          {adapter.mode === 'replay' ? (
            <>
              <span>Replay</span>
              {[1, 20].map((s) => (
                <button
                  key={s}
                  type="button"
                  aria-pressed={speed === s}
                  onClick={() => setSpeed(s)}
                  className={`rounded-md border px-3 py-[7px] text-[13px] ${
                    speed === s ? 'border-accent bg-image-bg text-image' : 'border-control bg-surface'
                  }`}
                >
                  {s}×
                </button>
              ))}
            </>
          ) : status === 'running' ? (
            <ControlButton onClick={() => void control('pause')}>Pause</ControlButton>
          ) : status === 'paused' ? (
            <ControlButton onClick={() => void control('resume')}>Resume (costs money)</ControlButton>
          ) : null}
        </div>
      </div>

      <Banners
        status={status}
        runId={info.id}
        connection={connection}
        slow={feed.slow}
        rateLimited={feed.rateLimited}
        action={action}
      />
      <StatStrip stats={stats} />
      {status === 'done' && <RunSummary run={info} />}

      <SheetsTable
        rows={feed.order.map((id) => feed.rows.get(id)!)}
        total={info.n_sheets}
        errorsOnly={errorsOnly}
        errors={stats.errors}
        onErrorsOnly={setErrorsOnly}
        onOpen={(sheetId) => void navigate(sheetPath(sheetId, runId))}
        runId={runId}
      />
    </main>
  );
}

function ControlButton({ onClick, children }: { onClick: () => void; children: string }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="rounded-md border border-control bg-surface px-3.5 py-[7px] text-[13px] text-ink"
    >
      {children}
    </button>
  );
}

function Problem({ text }: { text: string }) {
  return (
    <main className="mx-auto max-w-[1180px] px-4 py-9 sm:px-7">
      <p role="alert" className="text-[15px] text-danger">
        {text}
      </p>
    </main>
  );
}

function Banners(props: {
  status: RunStatus;
  runId: string;
  connection: string | null;
  slow: string | null;
  rateLimited: string | null;
  action: string | null;
}) {
  const banners: { key: string; text: string; tone: 'amber' | 'red' | 'grey' }[] = [];
  if (props.connection)
    banners.push({ key: 'conn', text: `Live updates: ${props.connection}`, tone: 'grey' });
  if (props.slow && props.status === 'running')
    banners.push({
      key: 'slow',
      text: `Ember is slow right now; still running (${props.slow}).`,
      tone: 'amber',
    });
  if (props.rateLimited && props.status === 'running')
    banners.push({ key: 'rate', text: `${props.rateLimited}; backing off, nothing is lost.`, tone: 'amber' });
  if (props.status === 'paused')
    banners.push({
      key: 'paused',
      text: 'Paused: running sheets finished, nothing new starts.',
      tone: 'amber',
    });
  if (props.status === 'paused_budget')
    banners.push({
      key: 'budget',
      text: 'Budget stop reached: the $8.00 stop is final, so this run can’t be resumed.',
      tone: 'red',
    });
  if (props.status === 'failed')
    banners.push({
      key: 'failed',
      text: `The run stopped on an error. Done sheets are kept; resume with backlog run --resume ${props.runId}.`,
      tone: 'red',
    });
  if (props.action) banners.push({ key: 'action', text: props.action, tone: 'grey' });
  const tone = {
    amber: 'bg-queued-bg text-queued',
    red: 'bg-register-bg text-danger',
    grey: 'bg-hover text-muted',
  };
  return (
    <>
      {banners.map((b) => (
        <div
          key={b.key}
          role={b.tone === 'red' ? 'alert' : 'status'}
          className={`rounded-lg px-4 py-2.5 text-sm ${tone[b.tone]}`}
        >
          {b.text}
        </div>
      ))}
    </>
  );
}

/** 02 §4.2: when the run finishes, its summary with links to the queue, the export and Evidence (02 §4.6). */
function RunSummary({ run }: { run: RunOut }) {
  const open = new Map<string, number>();
  for (const f of run.flags) if (f.status === 'open') open.set(f.type, (open.get(f.type) ?? 0) + f.n);
  const flags = [...open].map(([type, n]) => `${count(n)} ${TYPE_LABEL[type] ?? type}`).join(' · ');
  return (
    <section
      aria-label="Run summary"
      className="flex flex-wrap items-center gap-x-4 gap-y-1 rounded-[10px] border border-border bg-surface px-4 py-3 text-sm"
    >
      <span className="font-semibold">Run finished</span>
      <span className="mono">
        {count(run.n_sheets)} sheets · {money(run.spent_usd)} · {money(run.per_sheet_usd)}/sheet ·{' '}
        {percent(run.cached_share)} cached
      </span>
      <span>Waiting for a person: {flags || 'none'}</span>
      <span>Errors: {count(run.by_status.error ?? 0)}</span>
      <span className="ml-auto flex gap-3">
        <Link to={`/queue?run=${encodeURIComponent(run.id)}`}>Review queue</Link>
        <Link to={`/export?run=${encodeURIComponent(run.id)}`}>Export</Link>
        <Link to="/evidence">Evidence</Link>
      </span>
    </section>
  );
}
