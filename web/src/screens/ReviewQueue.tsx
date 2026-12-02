// Review queue (02 §4.3, ReviewQueue mockup, plan D3/D4/D11): left, the open items grouped type → cause with
// pattern lines and field filters; right, the item with Page A / Page B and the flag card; actions Accept (A),
// Other (O), Edit (E), Not in document (N), Skip (→), J / K to move. The selected item is in the URL
// (?item=<key>). Replay is read-only. Words: PHASE-4-plain-language §2-3 (the card's top line, why it
// matters, the page larger with both values circled, the vendor notice once at the bottom). The queue opens
// on CCPX18346T; below the md breakpoint the list is a drawer, so the card is always on screen.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router';

import { CheckSheet } from '../components/CheckSheet';
import { FlagCard } from '../components/FlagCard';
import { TechDetails } from '../components/TechDetails';
import { VendorNotice } from '../components/VendorNotice';
import type { PageTab } from '../components/PageView';
import { PageView } from '../components/PageView';
import { PatternLine } from '../components/PatternLine';
import { sheetPath } from '../components/SheetsTable';
import { useAdapter } from '../data';
import type { QueueItem, QueueOut, ResolveIn } from '../data/types';
import { useKeyboardShortcuts } from '../hooks/useKeyboardShortcuts';
import { keys, useDefaultRunId, useQueue } from '../hooks/useRun';
import { FIELD_GROUPS, TYPE_HEADING, TYPE_NAME, capitalise, fieldLabel } from '../lib/fields';
import { count } from '../lib/format';
import { noticeFor } from '../lib/notices';
import { QUEUE_GROUPS, inDisplayOrder, queueRank } from '../lib/queueOrder';
import { DEMO_CATALOG, REPLAY_NOTE, cardHeadline, whyItMatters } from '../lib/plain';

type Action = ResolveIn['action'];

/** The queue in display order, filtered to the chosen field group. */
export function visibleItems(queue: QueueOut, fields: string[] | null): QueueItem[] {
  // display order (Bhargavi, Dec 1; 02 §4.3): what matters most first, the queue's order within a group
  return inDisplayOrder(
    queue.groups.flatMap((g) =>
      g.causes.flatMap((c) => c.items.filter((i) => !fields || fields.includes(i.field))),
    ),
  );
}

export function pageTabs(item: QueueItem): PageTab[] {
  // both values circled wherever each is printed on the page shown (PHASE-4-plain-language §3)
  const both = [item.chosen_value, item.other_value];
  const tabs: PageTab[] = item.chosen_pages
    .filter((p) => p > 0)
    .map((page) => ({ label: 'Page A', page, value: item.chosen_value, field: item.field, boxValues: both }));
  if (item.type !== 'register_mismatch')
    for (const page of item.other_pages.filter((p) => p > 0))
      tabs.push({ label: 'Page B', page, value: item.other_value, field: item.field, boxValues: both });
  return tabs;
}

/** With no item in the URL, the queue opens on the demo sheet (CCPX18346T), else on its first item. */
export function openingIndex(items: QueueItem[]): number {
  return Math.max(
    0,
    items.findIndex((i) => i.catalog === DEMO_CATALOG),
  );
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
  const index = found >= 0 ? found : selectedKey ? 0 : openingIndex(items);
  const [drawer, setDrawer] = useState(false); // the list on narrow screens
  const gone = !!selectedKey && !!queue.data && found < 0 && items.length > 0; // resolved, or filtered out
  const item = items[index];
  const select = (target: QueueItem | undefined) => {
    setDrawer(false);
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

  const notice = noticeFor(sheet.data?.sheet.vendor ?? null);
  const why = item ? whyItMatters(item.field) : null;
  return (
    <div className="min-h-[calc(100vh-61px)] md:grid md:grid-cols-[300px_minmax(0,1fr)] lg:grid-cols-[340px_minmax(0,1fr)]">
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
        open={drawer}
        onClose={() => setDrawer(false)}
      />
      <section className="min-w-0 px-4 py-5 sm:px-6">
        <div className="mb-3 flex flex-col gap-2">
          <p className="m-0 max-w-[820px] text-[15px] leading-normal">
            <b>
              {count(queue.data.n_items)} places where a datasheet disagrees with itself, with your records,
              or where its numbers don&apos;t add up. Ember picked the likely right value for each; you
              confirm.
            </b>
          </p>
          <CheckSheet />
          <TechDetails>
            <p className="m-0">
              How the queue is ordered (display order only; no warning, count or claim changes):
              explosion-proof or not first, then other enclosure differences, insulation class, service
              factor, disagreements with your records, frame / poles / speed / voltage / power / current,
              efficiency and power factor, numbers that don&apos;t add up, and last printed &quot;0&quot;
              placeholders and generic &quot;OPEN&quot; headers against an open enclosure type. Within a
              group, the queue&apos;s own order (warning type, then cause). Rules: web/src/lib/queueOrder.ts;
              02 §4.3.
            </p>
          </TechDetails>
          <button
            type="button"
            onClick={() => setDrawer(true)}
            className="self-start rounded-md border border-control bg-surface px-3 py-1.5 text-[13px] md:hidden"
          >
            Show the list ({count(items.length)})
          </button>
        </div>
        {!item ? (
          <p className="text-[15px] text-muted">Nothing waiting for a person here.</p>
        ) : (
          <article
            aria-label="Card"
            className="flex flex-col gap-4 rounded-[10px] border border-border bg-surface p-4 sm:p-5"
          >
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <div>
                <div className="text-[13px] text-muted">
                  {TYPE_NAME[item.type] ?? item.type} · {count(index + 1)} of {count(items.length)}
                </div>
                <h1 className="m-0 mt-0.5 text-[18px] tracking-tight">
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
                    {REPLAY_NOTE}
                  </span>
                )}
                <span className="hidden sm:inline">
                  <Kbd>J</Kbd> <Kbd>K</Kbd> next / previous
                </span>
              </div>
            </div>
            <div>
              <p className="m-0 text-[21px] leading-snug font-semibold tracking-tight">
                {cardHeadline(item)}
              </p>
              {why && <p className="m-0 mt-1.5 text-[15px] text-muted">{why}</p>}
              <p className="m-0 mt-1.5 text-[14px]">
                <Link to={sheetPath(item.sheet_id, runId)}>What Ember did on this sheet →</Link>
              </p>
            </div>
            <div className="grid gap-5 xl:grid-cols-[minmax(0,2fr)_minmax(280px,1fr)]">
              <PageView
                key={item.key}
                sheetId={item.sheet_id}
                tabs={pageTabs(item)}
                sourceUrl={sheet.data?.sheet.source_url ?? null}
                vendor={sheet.data?.sheet.vendor ?? null}
                showNotice={false}
                otherBrand={!!sheet.data && !notice && !!sheet.data.sheet.source_url}
                noPage={
                  item.chosen_value
                    ? 'The other value is your register’s, not the sheet’s.'
                    : 'Ember found no value for this field on the sheet; your register has one.'
                }
              />
              <div className="flex min-w-0 flex-col gap-3.5">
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
                  Every action is logged with before / after values and goes into the export&apos;s audit
                  trail.
                </p>
              </div>
            </div>
            {/* the vendor's copyright notice: once, small, at the bottom of the card */}
            {notice && pageTabs(item).length > 0 && (
              <VendorNotice notice={notice} sourceUrl={sheet.data?.sheet.source_url ?? null} compact />
            )}
          </article>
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
  /** narrow screens: the list is a drawer over the card, opened by "Show the list" */
  open: boolean;
  onClose: () => void;
}) {
  const fields = FIELD_GROUPS[props.group]!.fields;
  return (
    <aside
      className={`${
        props.open ? 'fixed inset-0 z-30 flex' : 'hidden'
      } min-w-0 flex-col border-r border-border bg-surface md:sticky md:top-0 md:z-auto md:flex md:max-h-[calc(100vh-61px)] md:self-start`}
      aria-label="Queue"
    >
      <div className="flex items-baseline justify-between px-3.5 pt-4 pb-2">
        <span className="text-base font-bold">Needs a person · {count(props.items.length)}</span>
        <span className="flex items-baseline gap-3">
          {props.open && (
            <button type="button" onClick={props.onClose} className="text-[13px] underline md:hidden">
              Close
            </button>
          )}
        </span>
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
        {/* the pattern actions, one per warning type and cause, unchanged (Phase 4 U3) */}
        <details className="border-b border-rule px-3.5 py-2 text-[13px]" open>
          <summary className="cursor-pointer font-bold text-ink">Accept many at once</summary>
          {props.queue.groups.map((g) =>
            g.causes
              .filter((c) => c.items.some((i) => !fields || fields.includes(i.field)) || c.applied)
              .map((c) => (
                <div key={`${g.type}-${c.cause}`} className="-mx-3.5">
                  <div className="px-3.5 pt-1.5 text-[12px] text-muted-2">
                    {TYPE_HEADING[g.type] ?? g.type}
                  </div>
                  <PatternLine runId={props.queue.run_id} type={g.type} cause={c} readOnly={props.readOnly} />
                </div>
              )),
          )}
        </details>
        {QUEUE_GROUPS.map((grp) => {
          const shown = props.items.filter((i) => queueRank(i) === grp.rank);
          if (!shown.length) return null;
          return (
            <div key={grp.rank}>
              <div className="px-3.5 pt-3.5 pb-1.5 text-[13px] font-bold text-ink">
                {grp.label} · {count(shown.length)}
              </div>
              {shown.map((i) => (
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
          Keep <span className="mono">{props.item.chosen_value || '(blank)'}</span>
        </span>
        <Kbd dark>A</Kbd>
      </button>
      {/* the hover reason sits on a wrapper: some browsers show no tooltip for a disabled button */}
      <span className="flex flex-col" title={noOther ? NO_OTHER : undefined}>
        <button type="button" disabled={off || noOther} onClick={() => props.onAct('other')} className={btn}>
          <span>
            Use <span className="mono">{props.item.other_value || '(blank)'}</span> instead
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
          <span>Type the right value</span>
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
        <span>Not on this sheet</span>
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
