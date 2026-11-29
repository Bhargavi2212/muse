// The page beside a value (02 §1: "a queued flag is never shown without the page(s) beside it"): page
// buttons (Page A / Page B …), the PNG render with a box on every place the value is printed (no match, no
// box), and in replay, for a sheet without renders, the source line from the text plus the vendor PDF (03 §5).
import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';

import { useAdapter } from '../data';
import type { SourceLines } from '../data/adapter';

const PAD = 0.004; // of the page width/height: room around the text so the box marks it without covering it

export interface PageTab {
  label: string; // "Page A"
  page: number;
  value: string; // the text boxed on that page
  field: string; // replay: which lines/<sheet_id>.json entry holds its source line
}

export function PageView(props: {
  sheetId: number;
  tabs: PageTab[];
  sourceUrl: string | null;
  caption?: string;
  /** shown when there is no page to show (a register value, or a blank one) */
  noPage?: string;
}) {
  const adapter = useAdapter();
  const [picked, setPicked] = useState(0);
  const tab = props.tabs[Math.min(picked, props.tabs.length - 1)];
  const src = tab ? adapter.pageUrl(props.sheetId, tab.page) : null;
  const boxes = useQuery({
    queryKey: ['boxes', props.sheetId, tab?.page, tab?.value],
    queryFn: () => adapter.boxes(props.sheetId, tab!.page, tab!.value),
    enabled: !!tab && !!src && !!tab.value,
  });
  const lines = useQuery({
    queryKey: ['lines', props.sheetId],
    queryFn: () => adapter.sourceLines(props.sheetId),
    enabled: !!tab && !src,
  });
  const pdf = adapter.sourcePdfUrl(props.sheetId, props.sourceUrl);

  return (
    <div className="min-w-0 overflow-hidden rounded-[10px] border border-border bg-surface">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-3 py-2.5">
        {/* toggle buttons, not ARIA tabs: arrow keys stay the queue's Skip, as everywhere on the screen */}
        <div className="flex" role="group" aria-label="Pages">
          {props.tabs.map((t, i) => (
            <button
              key={`${t.label}-${t.page}`}
              type="button"
              aria-pressed={t === tab}
              onClick={() => setPicked(i)}
              className={`-ml-px border border-control px-3.5 py-2 text-[13px] first:ml-0 first:rounded-l-md last:rounded-r-md ${
                t === tab ? 'bg-ink text-surface' : 'bg-surface text-ink'
              }`}
            >
              {t.label} · p{t.page} {t.value && <span className="mono">{t.value}</span>}
            </button>
          ))}
        </div>
        <span className="text-xs text-muted">
          {props.caption ?? 'Vendor PDF render'}
          {pdf && (
            <>
              {' · '}
              <a href={pdf} target="_blank" rel="noreferrer">
                open source PDF
              </a>
            </>
          )}
        </span>
      </div>
      <div className="bg-page-bg p-3.5">
        {!tab ? (
          <p className="m-0 text-sm text-muted">{props.noPage ?? 'No page to show for this value.'}</p>
        ) : src ? (
          <div className="relative bg-surface shadow-[0_1px_3px_rgba(0,0,0,.12)]">
            <img
              src={src}
              alt={`${tab.label}: page ${tab.page} of the vendor datasheet`}
              className="block h-auto w-full"
            />
            {(boxes.data ?? []).map((r, i) => (
              <div
                key={i}
                data-testid="highlight"
                className="pointer-events-none absolute rounded border-[2.5px] border-mark bg-[rgba(255,200,90,.18)]"
                style={{
                  left: `${(r.x0 - PAD) * 100}%`,
                  top: `${(r.y0 - PAD) * 100}%`,
                  width: `${(r.x1 - r.x0 + 2 * PAD) * 100}%`,
                  height: `${(r.y1 - r.y0 + 2 * PAD) * 100}%`,
                }}
              />
            ))}
          </div>
        ) : (
          <SourceLine tab={tab} lines={lines.data ?? {}} pdf={pdf} />
        )}
      </div>
    </div>
  );
}

function SourceLine(props: { tab: PageTab; lines: SourceLines; pdf: string | null }) {
  const { page, value, field } = props.tab;
  const found = (props.lines[field] ?? []).filter((l) => l.page === page && l.value === value);
  return (
    <div className="rounded bg-surface p-4 text-sm">
      <p className="m-0 mb-2 text-muted">
        No page render in the replay for this sheet. The line on page {page} where it is printed:
      </p>
      {found.length ? (
        found.map((l, i) => (
          <pre
            key={i}
            className="mono m-0 overflow-x-auto rounded bg-ground p-2 text-[13px] whitespace-pre-wrap"
          >
            {l.line}
          </pre>
        ))
      ) : (
        <p className="m-0 text-muted">(not found as text on that page)</p>
      )}
      {props.pdf && (
        <p className="m-0 mt-2">
          <a href={props.pdf} target="_blank" rel="noreferrer">
            Open the vendor PDF
          </a>
        </p>
      )}
    </div>
  );
}
