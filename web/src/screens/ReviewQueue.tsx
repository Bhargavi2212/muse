// Review queue (02 §4.3, ReviewQueue mockup, plan D3/D4/D11): left, the open items grouped type → cause with
// pattern lines and field filters; right, the item with Page A / Page B and the flag card; actions Accept (A),
// Other (O), Edit (E), Not in document (N), Skip (→), J / K to move. The selected item is in the URL
// (?item=<key>). Replay is read-only.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useMemo, useState } from 'react';
import { useSearchParams } from 'react-router';

import { FlagCard } from '../components/FlagCard';
import type { PageTab } from '../components/PageView';
import { PageView } from '../components/PageView';
import { PatternLine } from '../components/PatternLine';
import { useAdapter } from '../data';
import type { QueueItem, QueueOut, ResolveIn } from '../data/types';
import { useKeyboardShortcuts } from '../hooks/useKeyboardShortcuts';
import { keys, useDefaultRunId, useQueue } from '../hooks/useRun';
import { FIELD_GROUPS, TYPE_HEADING, TYPE_NAME, capitalise, fieldLabel } from '../lib/fields';
import { count } from '../lib/format';

type Action = ResolveIn['action'];

/** The queue in display order, filtered to the chosen field group. */
export function visibleItems(queue: QueueOut, fields: string[] | null): QueueItem[] {
  return queue.groups.flatMap((g) =>
    g.causes.flatMap((c) => c.items.filter((i) => !fields || fields.includes(i.field))),
  );
}

export function pageTabs(item: QueueItem): PageTab[] {
  const tabs: PageTab[] = item.chosen_pages
    .filter((p) => p > 0)
    .map((page) => ({ label: 'Page A', page, value: item.chosen_value, field: item.field }));
  if (item.type !== 'register_mismatch')
    for (const page of item.other_pages.filter((p) => p > 0))
      tabs.push({ label: 'Page B', page, value: item.other_value, field: item.field });
  return tabs;
}

export function ReviewQueue() {
  const adapter = useAdapter();
  const [params, setParams] = useSearchParams();
  const fallback = useDefaultRunId().data ?? null;
  const runId = params.get('run') ?? fallback;
  const queue = useQueue(runId);
  const [group, setGroup] = useState(0);
  const [editing, setEditing] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const queryClient = useQueryClient();
  const readOnly = adapter.mode === 'replay';

  const items = useMemo(
    () => (queue.data ? visibleItems(queue.data, FIELD_GROUPS[group]!.fields) : []),
    [queue.data, group],
  );
  // react-router applies a URL change in a transition: a refetch can render first with the old URL, and a key
  // pressed then would act on the wrong item. So the pick is held here until the URL catches up; a URL change
  // from elsewhere (a link) wins, since the URL then no longer shows what it showed at the pick.
  const [picked, setPicked] = useState<{ key: string; from: string | null } | null>(null);
  const urlKey = params.get('item');
  const selectedKey = picked && picked.from === urlKey ? picked.key : urlKey;
  if (picked && urlKey === picked.key) setPicked(null); // caught up: the URL alone again
  // ?item= is an item key, or one of its flag ids (Sheet detail links a flag)
  const found = items.findIndex(
    (i) => i.key === selectedKey || i.flag_ids.some((id) => String(id) === selectedKey),
  );
  const index = Math.max(0, found);
  const gone = !!selectedKey && !!queue.data && found < 0 && items.length > 0; // resolved, or filtered out
  const item = items[index];
  const select = (target: QueueItem | undefined) => {
    setEditing(null);
    setProblem(null);
    if (!target) return;
    setPicked({ key: target.key, from: urlKey });
    const next = new URLSearchParams(params);
    next.set('item', target.key);
    if (runId) next.set('run', runId);
    setParams(next, { replace: true });
  };
  const move = (step: number) => {
    if (resolve.isPending) return; // the item after a resolve is computed from the current index
    select(items[Math.min(Math.max(index + step, 0), items.length - 1)]);
  };

  const resolve = useMutation({
    mutationFn: (body: ResolveIn) => adapter.resolveFlag(item!.flag_ids[0]!, body),
    onMutate: () => ({ sheetId: item!.sheet_id }), // the item being resolved, before the selection moves
    onSuccess: async (_out, _body, ctx) => {
      const after = items[index + 1] ?? items[index - 1];
      select(after);
      await queryClient.invalidateQueries({ queryKey: ['queue'] });
      await queryClient.invalidateQueries({ queryKey: ['sheet', ctx.sheetId] }); // Sheet detail shares it
      if (runId) await queryClient.invalidateQueries({ queryKey: keys.run(runId) });
    },
    onError: async (e, _body, ctx) => {
      setProblem(e instanceof Error ? e.message : String(e));
      // e.g. 409: already resolved elsewhere; the queue as it is now drops the stale item
      await queryClient.invalidateQueries({ queryKey: ['queue'] });
      if (ctx) await queryClient.invalidateQueries({ queryKey: ['sheet', ctx.sheetId] });
    },
  });
  const act = (action: Action, value?: string) => {
    if (!item || readOnly || resolve.isPending) return;
    if (action === 'other' && !item.other_value.trim() && item.type !== 'register_mismatch') return;
    setProblem(null);
    resolve.mutate(value === undefined ? { action } : { action, value });
  };

  useKeyboardShortcuts(
    {
      j: () => move(1),
      k: () => move(-1),
      ArrowRight: () => move(1), // Skip: next item, nothing changes, nothing logged (03 §2)
      a: () => act('accept'),
      o: () => act('other'),
      n: () => act('not_in_doc'),
      e: () => !readOnly && item && setEditing(item.chosen_value),
    },
    editing === null,
  );

  const sheet = useQuery({
    queryKey: ['sheet', item?.sheet_id],
    queryFn: () => adapter.getSheet(item!.sheet_id),
    enabled: !!item,
  });

  if (queue.isError)
    return <p className="p-7 text-danger">Can&apos;t load the queue: {String(queue.error)}</p>;
  if (!queue.data) return null;

  return (
    <div className="flex min-h-[calc(100vh-61px)] flex-wrap items-stretch">
      <QueueList
        queue={queue.data}
        group={group}
        onGroup={(g) => {
          setGroup(g);
          setEditing(null);
        }}
        items={items}
        selected={item?.key ?? null}
        onSelect={select}
        readOnly={readOnly}
      />
      <section className="flex min-w-0 flex-[999_1_620px] flex-wrap content-start gap-5 px-4 py-5 sm:px-6">
        {!item ? (
          <p className="text-[15px] text-muted">Nothing waiting for a person here.</p>
        ) : (
          <>
            <div className="flex w-full flex-wrap items-baseline justify-between gap-2">
              <div>
                <div className="text-[13px] text-muted">
                  {TYPE_NAME[item.type] ?? item.type} · {count(index + 1)} of {count(items.length)}
                </div>
                <h1 className="m-0 mt-0.5 text-[22px] tracking-tight">
                  <span className="mono">{item.catalog}</span> · {capitalise(fieldLabel(item.field))}
                </h1>
                <div className="mt-0.5 text-[13px] text-muted">
                  {item.description ?? ''}
                  {item.pages ? ` · ${item.pages} pages` : ''}
                </div>
              </div>
              <div className="flex items-center gap-2 text-[13px] text-muted">
                {readOnly && (
                  <span className="rounded-xl bg-hover px-2.5 py-1 text-xs font-semibold text-ink">
                    Replay: read-only
                  </span>
                )}
                <Kbd>J</Kbd> <Kbd>K</Kbd> next / previous
              </div>
            </div>
            <div className="min-w-0 flex-[999_1_560px]">
              <PageView
                key={item.key}
                sheetId={item.sheet_id}
                tabs={pageTabs(item)}
                sourceUrl={sheet.data?.sheet.source_url ?? null}
                vendor={sheet.data?.sheet.vendor ?? null}
                noPage={
                  item.chosen_value
                    ? 'The other value is your register’s, not the sheet’s.'
                    : 'Ember found no value for this field on the sheet; your register has one.'
                }
              />
            </div>
            <div className="flex min-w-0 flex-[1_1_360px] flex-col gap-3.5">
              <FlagCard item={item} />
              <Actions
                item={item}
                readOnly={readOnly}
                busy={resolve.isPending}
                editing={editing}
                onEditing={setEditing}
                onAct={act}
                onSkip={() => move(1)}
              />
              {gone && (
                <p role="status" className="m-0 text-[13px] text-muted">
                  The item you opened is no longer open in this view (resolved, or hidden by the filter).
                </p>
              )}
              {problem && (
                <p role="alert" className="m-0 text-[13px] text-danger">
                  {problem}
                </p>
              )}
              <p className="m-0 text-[12.5px] text-muted">
                Every action is logged with before / after values and goes into the export&apos;s audit trail.
              </p>
            </div>
          </>
        )}
      </section>
    </div>
  );
}

/** Keep the selected item in sight in the long list (J/K and deep links). */
const scrollIntoView = (el: HTMLButtonElement | null) => {
  const list = el?.closest<HTMLElement>('[data-queue-list]');
  if (!el || !list) return; // only the list scrolls, never the page
  const top = el.offsetTop; // the list is the offset parent (relative)
  if (top < list.scrollTop) list.scrollTop = top;
  else if (top + el.offsetHeight > list.scrollTop + list.clientHeight)
    list.scrollTop = top + el.offsetHeight - list.clientHeight;
};

function QueueList(props: {
  queue: QueueOut;
  group: number;
  onGroup: (g: number) => void;
  items: QueueItem[];
  selected: string | null;
  onSelect: (item: QueueItem) => void;
  readOnly: boolean;
}) {
  const fields = FIELD_GROUPS[props.group]!.fields;
  return (
    <aside
      className="sticky top-0 flex max-h-[calc(100vh-61px)] w-full min-w-0 flex-[1_1_300px] flex-col self-start border-r border-border bg-surface sm:max-w-[340px]"
      aria-label="Queue"
    >
      <div className="flex items-baseline justify-between px-3.5 pt-4 pb-2">
        <span className="text-base font-bold">Needs a person</span>
        <span className="mono text-[13px] text-muted">{count(props.items.length)} open</span>
      </div>
      <div className="flex flex-wrap gap-1.5 px-3.5 pb-2.5" role="group" aria-label="Fields">
        {FIELD_GROUPS.map((g, i) => (
          <button
            key={g.label}
            type="button"
            aria-pressed={i === props.group}
            onClick={() => props.onGroup(i)}
            className={`rounded-[14px] border px-2.5 py-1 text-xs ${
              i === props.group ? 'border-ink bg-ink text-surface' : 'border-control bg-surface text-ink'
            }`}
          >
            {g.label}
          </button>
        ))}
      </div>
      <div data-queue-list className="relative min-h-0 flex-1 overflow-y-auto pb-4">
        {props.queue.groups.map((g) => {
          const causes = g.causes
            .map((c) => ({ ...c, shown: c.items.filter((i) => !fields || fields.includes(i.field)) }))
            .filter((c) => c.shown.length || c.applied); // an applied pattern keeps its line (Undo)
          const n = causes.reduce((s, c) => s + c.shown.length, 0);
          return (
            <div key={g.type}>
              <div className="px-3.5 pt-3.5 pb-1.5 text-xs font-bold tracking-[0.05em] text-muted-2 uppercase">
                {TYPE_HEADING[g.type] ?? g.type} · {count(n)}
              </div>
              {causes.map((c) => (
                <div key={c.cause}>
                  <PatternLine runId={props.queue.run_id} type={g.type} cause={c} readOnly={props.readOnly} />
                  {c.shown.map((i) => (
                    <button
                      key={i.key}
                      ref={i.key === props.selected ? scrollIntoView : undefined}
                      type="button"
                      aria-current={i.key === props.selected}
                      onClick={() => props.onSelect(i)}
                      className={`flex w-full justify-between gap-2 border-l-[3px] px-3.5 py-[9px] text-left text-[13px] ${
                        i.key === props.selected
                          ? 'border-mark bg-selected'
                          : 'border-transparent hover:bg-row-hover'
                      }`}
                    >
                      <span className={`mono ${i.key === props.selected ? 'font-semibold' : ''}`}>
                        {i.catalog}
                      </span>
                      <span>{fieldLabel(i.field)}</span>
                    </button>
                  ))}
                </div>
              ))}
            </div>
          );
        })}
      </div>
    </aside>
  );
}

const NO_OTHER = 'no second value on the sheet';

function Actions(props: {
  item: QueueItem;
  readOnly: boolean;
  busy: boolean;
  editing: string | null;
  onEditing: (v: string | null) => void;
  onAct: (action: Action, value?: string) => void;
  onSkip: () => void;
}) {
  const off = props.readOnly || props.busy;
  // a failed check with nothing to compare: "other" would just write a blank (Not in document does that)
  const noOther = !props.item.other_value.trim() && props.item.type !== 'register_mismatch';
  const base =
    'flex items-center justify-between gap-2.5 rounded-lg border px-3.5 py-[11px] text-left text-sm disabled:cursor-not-allowed disabled:opacity-50';
  const btn = `${base} border-control bg-surface text-ink`;
  return (
    <div className="flex flex-col gap-2">
      <button
        type="button"
        disabled={off}
        onClick={() => props.onAct('accept')}
        className={`${base} border-accent bg-accent font-semibold text-surface`}
      >
        <span>
          Accept Ember&apos;s value · <span className="mono">{props.item.chosen_value || '(blank)'}</span>
        </span>
        <Kbd dark>A</Kbd>
      </button>
      {/* the hover reason sits on a wrapper: some browsers show no tooltip for a disabled button */}
      <span className="flex flex-col" title={noOther ? NO_OTHER : undefined}>
        <button type="button" disabled={off || noOther} onClick={() => props.onAct('other')} className={btn}>
          <span>
            Use the other value · <span className="mono">{props.item.other_value || '(blank)'}</span>
            {noOther && <span className="sr-only"> ({NO_OTHER})</span>}
          </span>
          <Kbd>O</Kbd>
        </button>
      </span>
      {props.editing === null ? (
        <button
          type="button"
          disabled={off}
          onClick={() => props.onEditing(props.item.chosen_value)}
          className={btn}
        >
          <span>Edit value</span>
          <Kbd>E</Kbd>
        </button>
      ) : (
        <form
          className="flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            props.onAct('edit', props.editing ?? '');
          }}
        >
          <input
            autoFocus
            aria-label="New value"
            value={props.editing}
            onChange={(e) => props.onEditing(e.target.value)}
            onKeyDown={(e) => e.key === 'Escape' && props.onEditing(null)}
            className="mono min-w-0 flex-1 rounded-lg border border-accent px-3 py-2 text-sm"
          />
          <button type="submit" disabled={off || !props.editing?.trim()} className={`${btn} py-2`}>
            Save
          </button>
        </form>
      )}
      <button type="button" disabled={off} onClick={() => props.onAct('not_in_doc')} className={btn}>
        <span>Not in document</span>
        <Kbd>N</Kbd>
      </button>
      <button
        type="button"
        onClick={props.onSkip}
        className={`${base} border-dashed border-control bg-surface text-muted`}
      >
        <span>Skip</span>
        <Kbd>→</Kbd>
      </button>
    </div>
  );
}

function Kbd({ children, dark }: { children: string; dark?: boolean }) {
  return (
    <kbd
      className={`mono rounded border border-b-2 px-1.5 py-px text-[11px] ${
        dark ? 'border-kbd-dark-border bg-kbd-dark text-surface' : 'border-control bg-surface text-muted'
      }`}
    >
      {children}
    </kbd>
  );
}
