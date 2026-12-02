// The result of "Check a new datasheet" (Phase 4 U11, docs/phases/PHASE-4-check-new-sheet.md §4, U10 words):
// what the sheet says against your records. While the run is going it waits; once done it asks Ember why each
// difference exists (once), then shows one card per difference with Keep mine / Take the new value / Type the
// right value. The sheet's own warnings follow as usual cards; matching ratings are folded.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router';

import { FlagCard } from '../components/FlagCard';
import { PageView } from '../components/PageView';
import { VendorNotice } from '../components/VendorNotice';
import { useAdapter } from '../data';
import type { QueueItem } from '../data/types';
import { capitalise, fieldLabel } from '../lib/fields';
import { count } from '../lib/format';
import { noticeFor } from '../lib/notices';

const FINAL = new Set(['done', 'failed', 'paused', 'paused_budget']);
const message = (e: unknown) => (e instanceof Error ? e.message : String(e));
const DID: Record<string, string> = { keep: 'You kept', take: 'You took the new value', edit: 'You typed' };

export function CheckResult() {
  const adapter = useAdapter();
  const queryClient = useQueryClient();
  const runId = useParams().runId ?? '';
  const result = useQuery({
    queryKey: ['check', runId],
    queryFn: () => adapter.checkResult(runId),
    refetchInterval: (q) => (q.state.data && FINAL.has(q.state.data.status) ? false : 2_000),
  });
  const explain = useMutation({
    mutationFn: () => adapter.checkExplain(runId),
    onSettled: () => void queryClient.invalidateQueries({ queryKey: ['check', runId] }),
  });
  const asked = useRef(false);
  // only straight after "Check it" (its estimate covers it): a reload or a bookmark never spends by itself
  const location = useLocation();
  const navigate = useNavigate();
  const fresh = !!(location.state as { fresh?: boolean } | null)?.fresh;
  const data = result.data;
  const needsReason = !!data && data.status === 'done' && data.differences.some((d) => !d.explanation);
  useEffect(() => {
    if (fresh && needsReason && !asked.current) {
      asked.current = true; // once: a second call would only find nothing left to explain
      // the marker lives in the browser history: drop it, so a reload or Back never asks again by itself
      void navigate(location.pathname, { replace: true, state: null });
      explain.mutate();
    }
  }, [fresh, needsReason, explain, navigate, location.pathname]);
  const sheet = useQuery({
    queryKey: ['sheet', data?.sheet_id],
    queryFn: () => adapter.getSheet(data!.sheet_id!),
    enabled: !!data?.sheet_id && data.status === 'done',
  });

  if (result.isError) return <Main>Can&apos;t open this check: {message(result.error)}</Main>;
  if (!data) return <Main>Loading…</Main>;
  if (!FINAL.has(data.status)) return <Main>Checking: Ember is reading the sheet…</Main>;
  if (data.status === 'paused_budget')
    return <Main>The check stopped at the budget limit; it can&apos;t be resumed.</Main>;
  if (data.status !== 'done')
    return (
      <Main>
        The check stopped ({data.status}). Choose the same file and press Check it again to resume it.
      </Main>
    );

  const differentCount = data.differences.length + data.decided.length;
  const vendor = sheet.data?.sheet.vendor ?? null;
  const notice = noticeFor(vendor);
  return (
    <main className="mx-auto flex max-w-[1100px] flex-col gap-5 px-4 py-7 sm:px-7">
      <h1 className="m-0 text-[24px] tracking-tight">
        <span className="mono">{data.catalog}</span> · {count(data.ratings_read)} ratings read ·{' '}
        {count(data.same.length)} same as your records · {count(differentCount)} different
      </h1>
      <p className="m-0 text-[14px] text-muted">Your records: {data.records}</p>
      {explain.isPending && <p className="m-0 text-[14px]">Asking Ember why they differ…</p>}
      {needsReason && !explain.isPending && (!fresh || asked.current) && (
        <button
          type="button"
          onClick={() => explain.mutate()}
          className="self-start rounded-md border border-accent bg-surface px-3 py-1.5 text-[13px] font-semibold text-accent"
        >
          Ask Ember why they differ (about $0.002 each)
        </button>
      )}
      {explain.isError && (
        <p role="alert" className="m-0 text-danger">
          Ember&apos;s reasons couldn&apos;t be fetched: {message(explain.error)}
        </p>
      )}
      {data.differences.map((d) => (
        <Difference
          key={d.key}
          runId={runId}
          item={d}
          vendor={vendor}
          sourceUrl={sheet.data?.sheet.source_url ?? null}
        />
      ))}
      {data.decided.map((d) => (
        <section key={d.flag_id} className="rounded-[10px] border border-border bg-surface p-4 text-[15px]">
          <b>{capitalise(fieldLabel(d.field))}:</b> {DID[d.choice] ?? d.choice}{' '}
          <span className="mono">{d.value || '(blank)'}</span>.{' '}
          <Link to={`/export?run=${encodeURIComponent(runId)}`}>See it in the export →</Link>
        </section>
      ))}
      {data.others.length > 0 && (
        <section className="flex flex-col gap-3">
          <h2 className="m-0 text-[17px]">On the sheet itself</h2>
          {data.others.map((o) => (
            <FlagCard key={o.key} item={o} />
          ))}
        </section>
      )}
      {data.same.length > 0 && (
        <details className="text-[14px]">
          <summary className="cursor-pointer">{count(data.same.length)} ratings match your records</summary>
          <ul className="m-0 mt-1.5 pl-5">
            {data.same.map((f) => (
              <li key={f}>{capitalise(fieldLabel(f))}</li>
            ))}
          </ul>
        </details>
      )}
      {notice && <VendorNotice notice={notice} sourceUrl={sheet.data?.sheet.source_url ?? null} compact />}
    </main>
  );
}

function Main({ children }: { children: React.ReactNode }) {
  return <main className="mx-auto max-w-[1100px] px-4 py-7 text-[15px] sm:px-7">{children}</main>;
}

function Difference(props: {
  runId: string;
  item: QueueItem;
  vendor: string | null;
  sourceUrl: string | null;
}) {
  const adapter = useAdapter();
  const queryClient = useQueryClient();
  const { item } = props;
  const [typing, setTyping] = useState<string | null>(null);
  const decide = useMutation({
    mutationFn: (body: { choice: 'keep' | 'take' | 'edit'; value?: string }) =>
      adapter.checkDecide(props.runId, { flag_id: item.flag_ids[0]!, ...body }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['check', props.runId] }),
  });
  const page = item.chosen_pages.find((p) => p > 0);
  const e = item.explanation;
  const btn = 'rounded-lg border px-3.5 py-2 text-[14px] disabled:opacity-50';
  return (
    <section
      aria-label={`Difference: ${fieldLabel(item.field)}`}
      className="flex flex-col gap-3 rounded-[10px] border border-border bg-surface p-4"
    >
      <div className="text-[13px] text-muted">{capitalise(fieldLabel(item.field))}</div>
      <p className="m-0 text-[20px] leading-snug font-semibold">
        Your records: {item.other_value || '(blank)'} · This sheet: {item.chosen_value || '(blank)'}
        {page ? ` (page ${page})` : ''}
      </p>
      {e && (
        <p className="m-0 text-[15px]">
          <b>Why they differ (Ember):</b> {e.text}
          {!e.verified && <span className="text-muted"> Ember&apos;s reason is unchecked.</span>}
        </p>
      )}
      {page && (
        <PageView
          sheetId={item.sheet_id}
          tabs={[{ label: 'This sheet', page, value: item.chosen_value, field: item.field }]}
          sourceUrl={props.sourceUrl}
          vendor={props.vendor}
          showNotice={false}
          otherBrand={!noticeFor(props.vendor) && !!props.sourceUrl}
        />
      )}
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          disabled={decide.isPending}
          onClick={() => decide.mutate({ choice: 'keep' })}
          className={`${btn} border-control bg-surface`}
        >
          Keep mine ({item.other_value || '(blank)'})
        </button>
        <button
          type="button"
          disabled={decide.isPending || !item.chosen_value.trim()} // no sheet value: nothing to take
          onClick={() => decide.mutate({ choice: 'take' })}
          className={`${btn} border-accent bg-accent font-semibold text-surface`}
        >
          Take the new value ({item.chosen_value || '(blank)'})
        </button>
        {typing === null ? (
          <button
            type="button"
            disabled={decide.isPending}
            onClick={() => setTyping(item.chosen_value)}
            className={`${btn} border-control bg-surface`}
          >
            Type the right value
          </button>
        ) : (
          <form
            className="flex gap-2"
            onSubmit={(ev) => {
              ev.preventDefault();
              if (typing.trim()) decide.mutate({ choice: 'edit', value: typing.trim() });
            }}
          >
            <input
              autoFocus
              aria-label="The right value"
              value={typing}
              onChange={(ev) => setTyping(ev.target.value)}
              className="mono rounded-lg border border-accent px-3 py-2 text-sm"
            />
            <button
              type="submit"
              disabled={decide.isPending || !typing.trim()}
              className={`${btn} border-control bg-surface`}
            >
              Save
            </button>
          </form>
        )}
      </div>
      {decide.isError && (
        <p role="alert" className="m-0 text-danger">
          {message(decide.error)}
        </p>
      )}
    </section>
  );
}
