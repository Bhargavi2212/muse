// Live run (02 §4.2, LiveRun mockup, plan D13/D14): title + status, replay speed or Pause/Resume, banners
// (03 §7), the stat strip, the run summary once it ends, and the sheets table newest first with the agent
// trail. The table builds from the run's events in every mode (live, finished, replay).
import { useQueryClient } from '@tanstack/react-query';
import { type ReactNode, useEffect, useState } from 'react';
import { Link, Navigate, useNavigate, useParams } from 'react-router';

import { StatStrip } from '../components/StatStrip';
import { TechDetails } from '../components/TechDetails';
import { VendorNotice } from '../components/VendorNotice';
import { useAdapter } from '../data';
import { rememberRun } from '../data/liveAdapter';
import type { RunOut, RunStatus } from '../data/types';
import { keys, useDefaultRunId, useQueue, useRun } from '../hooks/useRun';
import { useRunFeed } from '../hooks/useRunFeed';
import { SheetsTable, sheetPath } from '../components/SheetsTable';
import { count, money, percent, shortDay } from '../lib/format';
import { CORPUS_LABEL, runStats } from '../lib/runStats';
import { FIELD_LABEL } from '../lib/fields';
import { noticeFor } from '../lib/notices';
import { DEMO_CATALOG, TYPE_PLAIN } from '../lib/plain';

const STATUS: Record<RunStatus, { text: string; style: string }> = {
  running: { text: 'Running', style: 'bg-image-bg text-image' },
  paused: { text: 'Paused', style: 'bg-queued-bg text-queued' },
  paused_budget: { text: 'Budget stop reached', style: 'bg-register-bg text-danger' },
  done: { text: 'Done', style: 'bg-accepted-bg text-accepted' },
  failed: { text: 'Failed', style: 'bg-register-bg text-danger' },
};

const SKIP_SPEED = 1_000_000; // "Skip to the end": the rest of the recording at once

/** /run: the run the app opens on (the recorded run in replay, the last one opened here when live). */
export function RunRedirect({ root = false }: { root?: boolean }) {
  const adapter = useAdapter();
  const run = useDefaultRunId();
  // U12: the public link starts where the product starts (the Start screen); deep links are unchanged
  if (root && adapter.mode === 'replay') return <Navigate to="/start" replace />;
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
  const queue = useQueue(runId);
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
            <h1 className="m-0 text-xl tracking-tight sm:text-2xl">
              {CORPUS_LABEL[info.corpus] ?? info.corpus} · {count(info.n_sheets)} sheets
            </h1>
            <span className={`rounded-xl px-[9px] py-[3px] text-xs font-semibold ${STATUS[status].style}`}>
              {STATUS[status].text}
            </span>
          </div>
          <TechDetails className="mt-1">
            <span className="mono">
              run {info.id} · Muse Ember · effort {info.effort} · prompt {info.prompt_version} ·{' '}
              {shortDay(info.started_at)}
            </span>
          </TechDetails>
        </div>
        <div className="flex items-center gap-2 text-[13px] text-muted">
          {adapter.mode === 'replay' ? (
            <>
              <span>Recording</span>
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
              {status !== 'done' && (
                <button
                  type="button"
                  onClick={() => setSpeed(SKIP_SPEED)}
                  className="rounded-md border border-control bg-surface px-3 py-[7px] text-[13px]"
                >
                  Skip to the end
                </button>
              )}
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
      {/* Bhargavi, Dec 1: the progress, the end banner, then the table (the intro is on Start only) */}
      <StatStrip stats={stats} needPerson={status === 'done' ? queue.data?.n_items : undefined} />
      {adapter.mode === 'replay' && status === 'done' && queue.data && (
        // U12: the end of the recording leads to the queue, which opens on CCPX18346T
        <section
          aria-label="Done"
          className="flex flex-wrap items-baseline gap-x-3 gap-y-1 rounded-[10px] border border-accent bg-accepted-bg px-4 py-3 text-[17px]"
        >
          <b>
            Done: {count(info.n_sheets)} datasheets read, {count(queue.data.n_items)} need a person.
          </b>
          <Link to={`/queue?run=${encodeURIComponent(info.id)}`} className="font-semibold">
            See them →
          </Link>
        </section>
      )}

      <SheetsTable
        rows={feed.order.map((id) => feed.rows.get(id)!)}
        total={info.n_sheets}
        errorsOnly={errorsOnly}
        errors={stats.errors}
        onErrorsOnly={setErrorsOnly}
        onOpen={(sheetId) => void navigate(sheetPath(sheetId, runId))}
        runId={runId}
      />
      {status === 'done' && <RunSummary run={info} />}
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

/** PHASE-4-plain-language §1: three lines above everything on the full run, then the CCPX18346T page.
 * Every number is the run's or its queue's. */
export function Intro({ run, afterLines }: { run: RunOut; afterLines?: ReactNode }) {
  const adapter = useAdapter();
  const queue = useQueue(run.id);
  const demo = queue.data?.groups
    .flatMap((g) => g.causes.flatMap((c) => c.items))
    .find((i) => i.catalog === DEMO_CATALOG);
  // the page-2 render of the demo sheet, only when the replay holds it (and with the vendor's notice)
  const img = demo ? adapter.pageUrl(demo.sheet_id, 2) : null;
  const notice = noticeFor('Baldor');
  const queueLink = `/queue?run=${encodeURIComponent(run.id)}`;
  return (
    <section aria-label="What this is" className="flex flex-col gap-3">
      <p className="m-0 max-w-[900px] text-[17px] leading-relaxed">
        <b>
          Every plant keeps a list of its motors and their ratings, typed by hand from manufacturer PDFs. When
          that list is wrong, the wrong spare gets ordered or a motor that isn&apos;t explosion-proof goes
          into a hazardous area.
        </b>
      </p>
      <p className="m-0 max-w-[900px] text-[17px] leading-relaxed">
        <b>
          Ember, Meta&apos;s model, read {count(run.n_sheets)} Baldor motor datasheets for{' '}
          {money(run.spent_usd, 2)}, checked every number, and found{' '}
          {queue.data ? count(queue.data.n_items) : '…'} places that need a person.
        </b>
      </p>
      <p className="m-0 text-[17px]">
        <b>
          <Link to={queueLink}>See the most important one →</Link> ·{' '}
          <Link to="/evidence">How we know it&apos;s right →</Link>
        </b>
      </p>
      {afterLines /* U12: the Start screen's "Watch the recorded run", above the picture */}
      {img && (
        <figure className="m-0 flex max-w-[420px] flex-col gap-1.5">
          <Link to={queueLink}>
            <img
              src={img}
              alt={`Page 2 of the ${DEMO_CATALOG} datasheet`}
              className="block h-auto w-full rounded border border-border"
            />
          </Link>
          <figcaption className="text-[13px] text-muted">
            A real datasheet page. Ember reads {Object.keys(FIELD_LABEL).length} ratings like these from each
            one.
          </figcaption>
          {notice && <VendorNotice notice={notice} footnote />}
        </figure>
      )}
    </section>
  );
}

/** 02 §4.2: when the run finishes, its summary with links to the queue, the export and Evidence (02 §4.6). */
function RunSummary({ run }: { run: RunOut }) {
  // the queue's places per type (as the queue and the intro count them), else the run's open warnings
  const queue = useQueue(run.id);
  const open = new Map<string, number>();
  if (queue.data) for (const g of queue.data.groups) open.set(g.type, g.n_items);
  else for (const f of run.flags) if (f.status === 'open') open.set(f.type, (open.get(f.type) ?? 0) + f.n);
  const flags = [...open].map(([type, n]) => `${TYPE_PLAIN[type] ?? type}: ${count(n)}`).join(' · ');
  return (
    <section
      aria-label="Run summary"
      className="flex flex-wrap items-center gap-x-4 gap-y-1 rounded-[10px] border border-border bg-surface px-4 py-3 text-sm"
    >
      <span className="font-semibold">Run finished</span>
      <span className="mono">
        {count(run.n_sheets)} datasheets · {money(run.spent_usd)} · {money(run.per_sheet_usd)} per sheet
      </span>
      <span>Need a person: {flags || 'none'}</span>
      <span>Errors: {count(run.by_status.error ?? 0)}</span>
      <span className="ml-auto flex gap-3">
        <Link to={`/queue?run=${encodeURIComponent(run.id)}`}>Review queue</Link>
        <Link to={`/export?run=${encodeURIComponent(run.id)}`}>Export</Link>
        <Link to="/evidence">Evidence</Link>
      </span>
      <TechDetails className="w-full">
        <span className="mono">
          {run.id} · {percent(run.cached_share)} of input from cache
        </span>
      </TechDetails>
    </section>
  );
}
