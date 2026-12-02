// "Check a new datasheet" (Phase 4 U11, docs/phases/PHASE-4-check-new-sheet.md): choose one PDF; it is checked
// here (PDF, ≤ 20 MB) and on the server before anything is sent to Ember; the panel shows the file, your records
// and the estimate; "Check it" (COSTS MONEY, ≈ $0.004) runs it as a 1-sheet run and opens the result.
// Off in the recording.
import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { useNavigate } from 'react-router';

import { useAdapter } from '../data';
import type { CheckUploadOut } from '../data/types';
import { money } from '../lib/format';

const MAX_BYTES = 20 * 1024 * 1024;
const message = (e: unknown) => (e instanceof Error ? e.message : String(e));

/** The file's own problem, before anything is sent; null when it can be uploaded. */
export function fileProblem(file: File): string | null {
  if (!/\.pdf$/i.test(file.name) && file.type !== 'application/pdf') return 'Choose a PDF file.';
  if (file.size > MAX_BYTES) return 'The file is over 20 MB.';
  return null;
}

export function CheckSheet() {
  const adapter = useAdapter();
  const navigate = useNavigate();
  const off = adapter.mode === 'replay';
  const [open, setOpen] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [uploaded, setUploaded] = useState<CheckUploadOut | null>(null);
  const upload = useMutation({
    mutationFn: (file: File) => adapter.checkUpload(file),
    onSuccess: (out) => setUploaded(out),
    onError: (e) => setProblem(message(e)),
  });
  const start = useMutation({
    mutationFn: (uploadId: string) => adapter.checkStart(uploadId),
    // fresh: the result asks Ember for its reasons once; a reload or bookmark asks by a button
    onSuccess: (out) => void navigate(`/check/${encodeURIComponent(out.run_id)}`, { state: { fresh: true } }),
    onError: (e) => setProblem(message(e)),
  });

  return (
    <div className="flex flex-col gap-2">
      <span className="self-start" title={off ? 'Recording: buttons are off' : undefined}>
        <button
          type="button"
          disabled={off}
          onClick={() => setOpen((o) => !o)}
          className="rounded-md border border-accent bg-surface px-3 py-1.5 text-[13px] font-semibold text-accent disabled:cursor-not-allowed disabled:opacity-50"
        >
          Check a new datasheet
        </button>
      </span>
      {open && !off && (
        <section
          aria-label="Check a new datasheet"
          className="flex max-w-[640px] flex-col gap-2.5 rounded-[10px] border border-border bg-surface p-4 text-[14px]"
        >
          <label className="flex flex-col gap-1">
            <span className="font-semibold">One PDF datasheet (20 MB at most)</span>
            <input
              type="file"
              accept="application/pdf,.pdf"
              onChange={(e) => {
                const file = e.target.files?.[0];
                setProblem(null);
                setUploaded(null);
                if (!file) return;
                const why = fileProblem(file);
                if (why) setProblem(why);
                else upload.mutate(file);
              }}
            />
          </label>
          {upload.isPending && <p className="m-0 text-muted">Reading the file…</p>}
          {uploaded && (
            <>
              <p className="m-0">
                <span className="mono">{uploaded.file_name}</span> · {uploaded.pages}{' '}
                {uploaded.pages === 1 ? 'page' : 'pages'}
              </p>
              <p className="m-0">Your records: {uploaded.records}</p>
              <p className="m-0">
                Estimate: about {money(uploaded.est_usd, 3)} for the sheet and Ember&apos;s reason for one
                difference; each further difference about $0.002 (budget left before the $8.00 stop:{' '}
                {money(uploaded.left_usd, 2)})
              </p>
              <button
                type="button"
                disabled={start.isPending}
                onClick={() => start.mutate(uploaded.upload_id)}
                className="self-start rounded-lg border border-accent bg-accent px-4 py-2 font-semibold text-surface disabled:opacity-50"
              >
                {start.isPending ? 'Starting…' : 'Check it'}
              </button>
            </>
          )}
          {problem && (
            <p role="alert" className="m-0 text-danger">
              {problem}
            </p>
          )}
        </section>
      )}
    </div>
  );
}
