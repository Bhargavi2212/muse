// Export (02 §4.5, Export mockup, plan D1/D2): the run's five downloads (Maximo xlsx first: the demo opens
// it), the include-queued choice (separate maximo_incl_unverified files with a REVIEW_STATUS column; the
// default Maximo files never change), and a preview of
// maximo.csv's rows for one motor, read from the file the download serves.
import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { useSearchParams } from 'react-router';

import { TechDetails } from '../components/TechDetails';
import { runName } from '../lib/plain';

import { useAdapter } from '../data';
import type { ExportKind } from '../data/adapter';
import type { MaximoRowOut } from '../data/types';
import { useDefaultRunId, useQueue, useRun } from '../hooks/useRun';
import { count } from '../lib/format';
import { CORPUS_LABEL } from '../lib/runStats';

/** The clean sheet the preview shows (a done AC sheet with no flags, every field accepted; ?motor= overrides). */
export const PREVIEW_MOTOR = 'CEBM3710T';
const PREVIEW_ROWS = 10;
const COLUMNS: (keyof MaximoRowOut)[] = [
  'ASSETNUM',
  'CLASSSTRUCTUREID',
  'ASSETATTRID',
  'ALNVALUE',
  'NUMVALUE',
  'MEASUREUNITID',
];

const DOWNLOADS: { title: string; note: string; files: { kind: ExportKind; label: string }[] }[] = [
  {
    title: 'Maximo spec import',
    note: 'one row per attribute; the XLSX keeps ALNVALUE as text, so Excel never turns "2/4" into a date',
    files: [
      { kind: 'maximo.xlsx', label: 'XLSX ↓' },
      { kind: 'maximo.csv', label: 'CSV ↓' },
    ],
  },
  {
    title: 'Register',
    note: 'one row per motor, page for every value',
    files: [
      { kind: 'register.xlsx', label: 'XLSX ↓' },
      { kind: 'register.csv', label: 'CSV ↓' },
    ],
  },
  {
    title: 'Review queue + audit trail',
    note: 'every warning, every decision, before / after',
    files: [{ kind: 'queue.csv', label: 'CSV ↓' }],
  },
  {
    // PHASE-4-plain-language: tokens and cache share are technical details (report.md and the trace hold them)
    title: 'Run report + full trace',
    note: 'cost, and every Ember call (sheet text hashed)',
    files: [
      { kind: 'report.md', label: 'MD ↓' },
      { kind: 'trace.jsonl', label: 'JSONL ↓' },
    ],
  },
];

export function Export() {
  const adapter = useAdapter();
  const [params] = useSearchParams();
  const fallback = useDefaultRunId().data ?? null;
  const runId = params.get('run') ?? fallback;
  const motor = params.get('motor') ?? PREVIEW_MOTOR;
  const [queued, setQueued] = useState(false);
  const run = useRun(runId);
  const queue = useQueue(runId);
  const preview = useQuery({
    queryKey: ['maximo-preview', runId, motor],
    queryFn: () => adapter.maximoPreview(runId!, motor),
    enabled: !!runId,
  });

  const done = run.data?.by_status.done ?? 0;
  const waiting = queue.data?.n_items ?? 0;
  const th =
    'border-b border-border px-2 py-2 text-left text-[11px] font-semibold tracking-[0.03em] text-muted-2 uppercase';
  const td = 'mono border-b border-hover px-2 py-[7px] text-[13px]';

  return (
    <main className="mx-auto flex max-w-[1180px] flex-col gap-7 px-4 py-9 sm:px-7">
      <div>
        <h1 className="m-0 mb-1.5 text-[28px] tracking-tight">
          Export{run.data ? ` · ${CORPUS_LABEL[run.data.corpus] ?? run.data.corpus}` : ''}
        </h1>
        <p className="m-0 text-[15px] text-muted">
          {run.data &&
            `${count(done)} sheets checked. ${
              waiting === 0
                ? 'Nothing is waiting in the review queue.'
                : `${count(waiting)} ${waiting === 1 ? 'item is' : 'items are'} still waiting in the review queue.`
            }`}
          {run.data && <> From {runName(run.data)}.</>}
        </p>
        {runId && (
          <TechDetails>
            <span className="mono">run {runId}</span>
          </TechDetails>
        )}
      </div>
      <div className="flex flex-wrap items-start gap-6">
        <section className="flex min-w-0 flex-[1_1_420px] flex-col gap-3" aria-label="Downloads">
          {DOWNLOADS.map((d) => (
            <div
              key={d.title}
              className="flex items-center justify-between gap-4 rounded-[10px] border border-border bg-surface px-5 py-4"
            >
              <div className="min-w-0 flex-1">
                <div className="text-[15px] font-semibold">{d.title}</div>
                <div className="mt-0.5 text-[13px] text-muted">{d.note}</div>
              </div>
              <span className="mono flex shrink-0 gap-1.5 text-sm font-semibold whitespace-nowrap">
                {d.files.map((f, i) => {
                  const maximo = f.kind.startsWith('maximo.');
                  const url = runId ? adapter.exportUrl(runId, f.kind, maximo && queued) : null;
                  const name =
                    maximo && queued ? f.kind.replace('maximo.', 'maximo_incl_unverified.') : f.kind;
                  return (
                    <span key={f.kind}>
                      {i > 0 && <span className="text-muted-2"> · </span>}
                      {url ? (
                        <a href={url} download={name} aria-label={`${d.title}: ${name}`}>
                          {f.label}
                        </a>
                      ) : (
                        <span className="text-muted-2" aria-disabled="true">
                          {f.label}
                        </span>
                      )}
                    </span>
                  );
                })}
              </span>
            </div>
          ))}
          {adapter.mode === 'replay' && (
            <TechDetails>
              <p className="m-0">
                Replay: the files as exported from the recorded run. The full token trace stays with the local
                app; each demo sheet&apos;s public trace is linked from its Sheet detail.
              </p>
            </TechDetails>
          )}
          <fieldset className="m-0 rounded-[10px] border border-border bg-surface px-5 py-3.5 text-sm">
            <legend className="label-k px-1">Include (Maximo files)</legend>
            <label className="flex items-center gap-2 py-1">
              <input type="radio" name="include" checked={!queued} onChange={() => setQueued(false)} />
              Accepted values only
            </label>
            <label className="flex items-center gap-2 py-1">
              <input type="radio" name="include" checked={queued} onChange={() => setQueued(true)} />
              Also values that need a person, marked &quot;unverified&quot; (separate files with a
              REVIEW_STATUS column)
            </label>
          </fieldset>
        </section>
        <section
          className="min-w-0 flex-[1_1_560px] overflow-hidden rounded-[10px] border border-border bg-surface"
          aria-label="Preview of maximo.csv"
        >
          <div className="flex flex-wrap justify-between gap-2 border-b border-border px-3.5 py-3 text-sm">
            <span className="font-semibold">Preview · maximo.csv</span>
            <span className="text-muted">
              motor <span className="mono">{motor}</span> · first {PREVIEW_ROWS} rows
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full border-collapse">
              <thead>
                <tr>
                  {COLUMNS.map((c) => (
                    <th key={c} className={th}>
                      {c}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {(preview.data ?? []).map((r, i) => (
                  <tr key={i}>
                    {COLUMNS.map((c) => (
                      <td key={c} className={td}>
                        {r[c]}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
            {preview.isSuccess && preview.data === null && (
              <p className="m-0 px-3.5 py-3 text-sm text-muted">
                This replay holds the preview for one motor only; <span className="mono">{motor}</span> is not
                in it.
              </p>
            )}
            {preview.isSuccess && preview.data?.length === 0 && (
              <p className="m-0 px-3.5 py-3 text-sm text-muted">
                No rows for <span className="mono">{motor}</span> in this run&apos;s maximo.csv.
              </p>
            )}
            {preview.isError && (
              <p role="alert" className="m-0 px-3.5 py-3 text-sm text-danger">
                {preview.error instanceof Error ? preview.error.message : String(preview.error)}
              </p>
            )}
          </div>
          <div className="border-t border-border px-3.5 py-2.5 text-[13px] text-muted">
            One value → NUMVALUE. Several ratings (&quot;230/460&quot;) or text → ALNVALUE. ASSETNUM is the
            catalog number until tags are matched.
          </div>
        </section>
      </div>
    </main>
  );
}
