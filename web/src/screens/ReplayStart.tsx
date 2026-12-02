// The public link's Start screen (Phase 4 U12, docs/phases/PHASE-4-demo-start.md; Main mockup, U10 words):
// the intro, the recorded runs to choose from with the numbers the Start screen showed before each run (the
// recording's start.json: the estimate made then, the cost, what was found, your records), and "Watch the
// recorded run", which plays the chosen run from sheet 1. No button here can spend money.
import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { useNavigate } from 'react-router';

import { useAdapter } from '../data';
import { useDefaultRunId, useRun } from '../hooks/useRun';
import { count, money } from '../lib/format';
import { monthDay, runChoiceLabel } from '../lib/plain';
import { Intro } from './LiveRun';

/** Your records' sources in plain words (the hidden-answers set: the U10 word table). */
function recordsName(source: string): string {
  return source === 'sealed' ? 'the answers hidden before the run' : source;
}

export function ReplayStart() {
  const adapter = useAdapter();
  const navigate = useNavigate();
  const runs = useQuery({ queryKey: ['replayRuns'], queryFn: () => adapter.replayRuns() });
  const fallback = useDefaultRunId().data ?? null;
  const [picked, setPicked] = useState<string | null>(null);
  const runId = picked ?? fallback;
  const run = useRun(runId);
  const defaultRun = useRun(fallback);
  const start = useQuery({
    queryKey: ['replayStart', runId],
    queryFn: () => adapter.replayStart(runId!),
    enabled: !!runId,
  });

  const card = (on: boolean) =>
    `flex cursor-pointer items-start gap-3.5 rounded-[10px] bg-surface px-5 py-[18px] ${
      on ? 'border-2 border-accent' : 'border border-border'
    }`;
  const s = start.data;
  const records = s?.records.map((r) => recordsName(r.source)) ?? [];

  const watchBlock = (
    <div className="flex max-w-[760px] flex-col gap-2">
      <button
        type="button"
        disabled={!runId}
        onClick={() => runId && void navigate(`/run/${encodeURIComponent(runId)}`)}
        className="self-start rounded-lg border border-accent bg-accent px-5 py-3 text-[15px] font-semibold text-surface disabled:opacity-50"
      >
        Watch the recorded run
      </button>
      {run.data && (
        <p className="m-0 text-[13px] text-muted">
          This public page can&apos;t spend money, so it plays back a real run from{' '}
          {monthDay(run.data.started_at)}. The app on a computer has a Start button.
        </p>
      )}
    </div>
  );

  return (
    <main className="mx-auto flex max-w-[1180px] flex-col gap-7 px-4 py-9 sm:px-7">
      {/* U12: the button right under the three lines, visible without scrolling (1440×900, 390×844) */}
      {defaultRun.data && <Intro run={defaultRun.data} afterLines={watchBlock} />}
      <div>
        <h1 className="m-0 mb-1.5 text-[28px] tracking-tight">Start a run</h1>
      </div>
      <fieldset className="m-0 flex max-w-[760px] flex-col gap-3 border-0 p-0">
        <legend className="mb-2 text-[15px] font-semibold">Datasheets</legend>
        {(runs.data ?? []).map((r) => (
          <label key={r.id} className={card(r.id === runId)}>
            <input
              type="radio"
              name="run"
              className="mt-1 h-[18px] w-[18px] accent-accent"
              checked={r.id === runId}
              onChange={() => setPicked(r.id)}
            />
            <span className="text-[15px] font-semibold">
              {runChoiceLabel(r.corpus, r.label)} · {count(r.n_sheets)} datasheets
            </span>
          </label>
        ))}
      </fieldset>
      {s && (
        <section aria-label="Before the run" className="flex max-w-[760px] flex-col gap-1.5 text-[15px]">
          {records.length > 0 && <p className="m-0">Your records: {records.join(' and ')}</p>}
          <p className="m-0">
            Found in the folder: {count(s.n_found)} datasheets
            {s.ac !== null && s.dc_or_unclear !== null
              ? ` (${count(s.ac)} AC, ${count(s.dc_or_unclear)} DC or unclear)`
              : ''}
          </p>
          <p className="m-0">
            Estimated {money(s.est_usd, 2)} · actual {money(s.spent_usd, 2)}
          </p>
        </section>
      )}
    </main>
  );
}
