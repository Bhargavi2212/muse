// Start run (02 §4.1, Main mockup, plan D5/D6/D18): a prepared corpus or a local folder, the register it
// compares against, settings, and "Before you start" from POST /runs/estimate. Spending starts only from the
// confirm dialog (PHASE-3-screens §2); the API refuses again on its own (dirty tree, lock, over budget).
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useCallback, useState } from 'react';
import { useNavigate } from 'react-router';

import { CheckSheet } from '../components/CheckSheet';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { EstimatePanel, type Reason, startBlock } from '../components/EstimatePanel';
import { RegisterPanel } from '../components/RegisterPanel';
import { useAdapter } from '../data';
import { ReplayStart } from './ReplayStart';
import type { EstimateIn } from '../data/types';
import { keys, useBudget } from '../hooks/useRun';
import { count, money } from '../lib/format';

type CorpusName = 'baldor' | 'dev' | 'xvendor';
type Source = { kind: 'corpus'; name: CorpusName } | { kind: 'folder'; path: string };
const FOLDER_TEXT =
  'A folder of PDFs on this machine (the app runs locally). Scanned before anything is sent.';
const message = (e: unknown) => (e instanceof Error ? e.message : String(e));

const CONCURRENCY = 32; // config.CONCURRENCY
const TRIAL_SIZE = 20; // 02 §4.1
/** The typed number if it is a whole number in [min, max], else null (the reason is shown, never a guess). */
function wholeIn(text: string, min: number, max: number): number | null {
  const n = Number(text.trim());
  return text.trim() !== '' && Number.isInteger(n) && n >= min && n <= max ? n : null;
}
const why = (text: string): Reason => ({ kind: 'other', text });

function body(source: Source | null): EstimateIn | null {
  if (!source) return null;
  if (source.kind === 'corpus') return { corpus: source.name };
  return source.path.trim() ? { folder: source.path.trim() } : null;
}

/** The recording (public link) shows what a run started from (U12); the local app can start one. */
export function StartRun() {
  const adapter = useAdapter();
  return adapter.mode === 'replay' ? <ReplayStart /> : <LiveStart />;
}

function LiveStart() {
  const adapter = useAdapter();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const readOnly = adapter.mode === 'replay';
  const corpora = useQuery({ queryKey: ['corpora'], queryFn: () => adapter.getCorpora() });
  const budget = useBudget();
  const [picked, setPicked] = useState<Source | null>(null);
  const [folderText, setFolderText] = useState('');
  const [scannedFolder, setScannedFolder] = useState(''); // the path last sent to the estimate
  const [concurrencyText, setConcurrencyText] = useState(String(CONCURRENCY)); // as typed
  const [trialText, setTrialText] = useState(String(TRIAL_SIZE));
  const concurrency = wholeIn(concurrencyText, 1, 64);
  const trialN = wholeIn(trialText, 1, Number.MAX_SAFE_INTEGER);
  const [confirm, setConfirm] = useState<'full' | 'trial' | null>(null);

  const first = corpora.data?.[0];
  const source: Source | null = picked ?? (first ? { kind: 'corpus', name: first.name as CorpusName } : null);
  const req = body(source);
  const full = useQuery({
    queryKey: ['estimate', req],
    queryFn: () => adapter.estimate(req!),
    enabled: !!req && !readOnly,
    retry: false,
  });
  const trialReq = req && trialN !== null ? { ...req, trial_n: trialN } : null;
  const trial = useQuery({
    queryKey: ['estimate', trialReq],
    queryFn: () => adapter.estimate(trialReq!),
    enabled: !!trialReq && full.isSuccess, // after the full scan: the scan cache makes it instant
    retry: false,
  });

  const start = useMutation({
    mutationFn: (which: 'full' | 'trial') =>
      adapter.startRun({ ...(which === 'trial' ? trialReq! : req!), concurrency: concurrency! }),
    onSuccess: async (out) => {
      await queryClient.invalidateQueries({ queryKey: keys.defaultRun });
      void navigate(`/run/${encodeURIComponent(out.run_id)}`);
    },
  });

  const corpus = source?.kind === 'corpus' ? corpora.data?.find((c) => c.name === source.name) : undefined;
  const scanning = full.isFetching
    ? corpus
      ? `Scanning ${count(corpus.n_sheets)} PDFs… (the first scan of a corpus takes a while)`
      : 'Scanning the folder…'
    : null;
  // the box differs from the path last scanned: the estimate on screen is not for what the box shows
  const folderPending = source?.kind === 'folder' && folderText.trim() !== source.path;
  const inputs: Reason[] = [
    ...(folderPending ? [why('Press Scan folder to estimate the path in the box.')] : []),
    ...(concurrency === null ? [why('Concurrency must be a whole number from 1 to 64.')] : []),
  ];
  const fullBlock = [
    ...inputs,
    ...startBlock({
      readOnly,
      estimate: full.data,
      error: full.isError ? message(full.error) : req || folderPending ? null : 'Choose a source.',
    }),
  ];
  // the trial needs what the full run needs except its budget (a trial can fit when the full run doesn't)
  const trialBlock = [
    ...fullBlock.filter((r) => r.kind !== 'budget'),
    ...(trialN === null
      ? [why('Trial size must be a whole number of 1 or more.')]
      : startBlock({ readOnly, estimate: trial.data, error: trial.isError ? message(trial.error) : null })),
  ];
  const sourceName =
    source?.kind === 'folder'
      ? source.path
      : (corpora.data?.find((c) => c.name === source?.name)?.label ?? '');
  const chosen = confirm === 'trial' ? trial.data : full.data;
  const { reset } = start;
  const closeConfirm = useCallback(() => {
    reset();
    setConfirm(null);
  }, [reset]);

  const card = (on: boolean) =>
    `flex cursor-pointer items-start gap-3.5 rounded-[10px] bg-surface px-5 py-[18px] ${
      on ? 'border-2 border-accent' : 'border border-border'
    }`;
  const radio = 'mt-1 h-[18px] w-[18px] accent-accent';
  const input = 'mono rounded-md border border-control px-2.5 py-2 text-sm';

  return (
    <main className="mx-auto flex max-w-[1180px] flex-col gap-7 px-4 py-9 sm:px-7">
      <div>
        <h1 className="m-0 mb-1.5 text-[28px] tracking-tight">Start a run</h1>
        <div className="mb-2">
          <CheckSheet />
        </div>
        <p className="m-0 text-[15px] text-muted">
          One Muse Ember agent per datasheet. It reads the sheet, runs the physics check, looks at the page
          when the text isn&apos;t enough, and flags contradictions.
        </p>
        {readOnly && (
          <p className="m-0 mt-2 inline-block rounded-xl bg-hover px-2.5 py-1 text-xs font-semibold">
            Replay: read-only. Runs start from the local app.
          </p>
        )}
      </div>
      <div className="flex flex-wrap items-start gap-6">
        <section className="flex min-w-0 flex-[999_1_560px] flex-col gap-4">
          <fieldset className="m-0 flex flex-col gap-4 border-0 p-0">
            <legend className="label-k mb-4">Source</legend>
            {(corpora.data ?? []).map((c) => {
              const on = source?.kind === 'corpus' && source.name === c.name;
              return (
                <label key={c.name} className={card(on)}>
                  <input
                    type="radio"
                    name="source"
                    className={radio}
                    checked={on}
                    onChange={() => setPicked({ kind: 'corpus', name: c.name as CorpusName })}
                  />
                  <div className="flex-1">
                    <div className="flex flex-wrap justify-between gap-3">
                      <span className="text-base font-semibold">{c.label}</span>
                      <span className="mono text-[15px]">{count(c.n_sheets)} sheets</span>
                    </div>
                    <div className="mt-1 text-sm text-muted">{c.description}</div>
                  </div>
                </label>
              );
            })}
            <div className={`${card(source?.kind === 'folder')} flex-col`}>
              <label className="flex cursor-pointer items-start gap-3.5">
                <input
                  type="radio"
                  name="source"
                  className={radio}
                  checked={source?.kind === 'folder'}
                  onChange={() => setPicked({ kind: 'folder', path: scannedFolder })}
                />
                <span className="min-w-0 flex-1">
                  <span className="block text-base font-semibold">A folder of PDFs</span>
                  <span className="mt-1 block text-sm text-muted">{FOLDER_TEXT}</span>
                </span>
              </label>
              {source?.kind === 'folder' && (
                <form
                  className="flex w-full flex-wrap gap-2 pl-8"
                  onSubmit={(e) => {
                    e.preventDefault();
                    setScannedFolder(folderText.trim());
                    setPicked({ kind: 'folder', path: folderText.trim() });
                  }}
                >
                  <input
                    aria-label="Folder path"
                    placeholder="D:\datasheets\motors"
                    value={folderText}
                    onChange={(e) => setFolderText(e.target.value)}
                    className={`${input} min-w-0 flex-1`}
                  />
                  <button
                    type="submit"
                    className="rounded-md border border-control bg-surface px-3 py-2 text-sm"
                  >
                    Scan folder
                  </button>
                </form>
              )}
            </div>
          </fieldset>

          <div className="label-k mt-3">Existing register (optional)</div>
          <RegisterPanel readOnly={readOnly} />

          <details className="rounded-[10px] border border-border bg-surface px-5 py-3.5">
            <summary className="cursor-pointer text-sm font-semibold">Settings</summary>
            <div className="mt-3.5 grid grid-cols-1 gap-4 text-sm sm:grid-cols-3">
              <label className="flex flex-col gap-1.5">
                Concurrency
                <input
                  type="number"
                  min={1}
                  max={64}
                  value={concurrencyText}
                  onChange={(e) => setConcurrencyText(e.target.value)}
                  className={input}
                />
              </label>
              <label className="flex flex-col gap-1.5">
                Reasoning effort
                <input
                  readOnly
                  value="minimal (frozen with agent-v4.1)"
                  className={`${input} bg-ground font-sans`}
                />
              </label>
              <label className="flex flex-col gap-1.5">
                Trial size
                <input
                  type="number"
                  min={1}
                  value={trialText}
                  onChange={(e) => setTrialText(e.target.value)}
                  className={input}
                />
              </label>
            </div>
          </details>
        </section>
        <EstimatePanel
          estimate={full.data}
          scanning={scanning}
          stopUsd={budget.data?.stop_usd ?? 8}
          trialN={trialN}
          trial={trial.data}
          fullBlock={fullBlock}
          trialBlock={trialBlock}
          onFull={() => setConfirm('full')}
          onTrial={() => setConfirm('trial')}
        />
      </div>
      {confirm && chosen && (
        <ConfirmDialog
          title={confirm === 'full' ? 'Start the full run?' : 'Start a trial?'}
          confirmLabel={`Yes, start (costs ≈ ${money(chosen.est_usd)})`}
          busy={start.isPending}
          error={start.isError ? message(start.error) : null}
          onConfirm={() => start.mutate(confirm)}
          onCancel={closeConfirm}
        >
          <span className="font-semibold text-ink">{sourceName}</span>: {count(chosen.n_sheets)} sheets, one
          Muse Ember agent each, {concurrency} at a time. Estimated cost {money(chosen.est_usd)} of the{' '}
          {money(chosen.left_usd)} left; the run pauses at the {money(budget.data?.stop_usd ?? 8)} stop. Run
          id <span className="mono">{chosen.run_id}</span>.
        </ConfirmDialog>
      )}
    </main>
  );
}
