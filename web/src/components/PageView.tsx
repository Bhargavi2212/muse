// The page beside a value (02 §1: "a queued flag is never shown without the page(s) beside it"): page
// buttons (Page A / Page B …), the PNG render with a box on every place the value is printed (no match, no
// box), and in replay, for a sheet without renders, the source line from the text plus the vendor PDF (03 §5).
import { useQueries, useQuery } from '@tanstack/react-query';
import { useState } from 'react';

import { useAdapter } from '../data';
import type { SourceLines } from '../data/adapter';
import { noticeFor } from '../lib/notices';
import { VendorNotice } from './VendorNotice';

const CIRCLE = 0.012; // of the page width/height: room around the text so the circle marks it without covering it

export interface PageTab {
  label: string; // "Page A"
  page: number;
  value: string; // the value the tab names (boxed on that page)
  field: string; // replay: which lines/<sheet_id>.json entry holds its source line ('' for none)
  /** every value to box on the page, when more than the one the tab names (Sheet detail: a page Ember asked for) */
  boxValues?: string[];
  /** the panel's caption while this tab is shown (else the PageView's caption) */
  caption?: string;
}

export function PageView(props: {
  sheetId: number;
  tabs: PageTab[];
  sourceUrl: string | null;
  /** the sheet's vendor: its copyright notice is shown beside every render */
  vendor?: string | null;
  caption?: string;
  /** shown when there is no page to show (a register value, or a blank one) */
  noPage?: string;
  /** false: the caller shows the vendor's notice once, elsewhere (the queue card, at its bottom) */
  showNotice?: boolean;
  /** a cross-vendor sheet: no page image may be shown (02 §5), so it says why and links the original */
  otherBrand?: boolean;
}) {
  const adapter = useAdapter();
  const [picked, setPicked] = useState(0);
  const tab = props.tabs[Math.min(picked, props.tabs.length - 1)];
  // a page render is shown only with its vendor's copyright notice (eval/NOTICE.md); no notice, no render
  const src = tab && noticeFor(props.vendor) ? adapter.pageUrl(props.sheetId, tab.page) : null;
  const toBox = tab ? [...new Set((tab.boxValues ?? [tab.value]).filter((v) => v.trim()))] : [];
  const boxes = useQueries({
    queries: toBox.map((text) => ({
      queryKey: ['boxes', props.sheetId, tab?.page, text],
      queryFn: () => adapter.boxes(props.sheetId, tab!.page, text),
      enabled: !!src,
    })),
    combine: (results) => results.flatMap((r) => r.data ?? []),
  });
  const lines = useQuery({
    queryKey: ['lines', props.sheetId],
    queryFn: () => adapter.sourceLines(props.sheetId),
    enabled: !!tab && !src,
  });
  const pdf = adapter.sourcePdfUrl(props.sheetId, props.sourceUrl);
  const notice = noticeFor(props.vendor);

  return (
    <div className="min-w-0 overflow-hidden rounded-[10px] border border-border bg-surface">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-3 py-2.5">
        {/* toggle buttons, not ARIA tabs: arrow keys stay the queue's Skip, as everywhere on the screen */}
        <div className="flex flex-wrap" role="group" aria-label="Pages">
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
              {t.label ? `${t.label} · ` : ''}p{t.page} {t.value && <span className="mono">{t.value}</span>}
            </button>
          ))}
        </div>
        <span className="text-xs text-muted">
          {tab?.caption ?? props.caption ?? 'Vendor PDF render'}
          {pdf && (
            <>
              {' · '}
              {/* underlined: inside caption text, colour alone wouldn't mark it as a link (axe) */}
              <a href={pdf} target="_blank" rel="noreferrer" className="underline underline-offset-2">
                open source PDF
              </a>
            </>
          )}
        </span>
      </div>
      <div className="bg-page-bg p-3.5">
        {!tab && props.otherBrand ? (
          <OtherBrand pdf={pdf} />
        ) : !tab ? (
          <p className="m-0 text-sm text-muted">{props.noPage ?? 'No page to show for this value.'}</p>
        ) : src ? (
          <>
            <div className="relative bg-surface shadow-[0_1px_3px_rgba(0,0,0,.12)]">
              <img
                src={src}
                alt={`${tab.label ? `${tab.label}: ` : ''}Page ${tab.page} of the vendor datasheet`}
                className="block h-auto w-full"
              />
              {boxes.map((r, i) => (
                <div
                  key={i}
                  data-testid="highlight"
                  className="pointer-events-none absolute rounded-[50%] border-[3px] border-mark bg-[rgba(255,200,90,.14)]"
                  style={{
                    // circled (PHASE-4-plain-language §3): an ellipse a little wider than the printed text
                    left: `${(r.x0 - CIRCLE) * 100}%`,
                    top: `${(r.y0 - CIRCLE) * 100}%`,
                    width: `${(r.x1 - r.x0 + 2 * CIRCLE) * 100}%`,
                    height: `${(r.y1 - r.y0 + 2 * CIRCLE) * 100}%`,
                  }}
                />
              ))}
            </div>
            {notice && props.showNotice !== false && (
              <div className="mt-2">
                <VendorNotice notice={notice} sourceUrl={props.sourceUrl} compact />
              </div>
            )}
          </>
        ) : props.otherBrand ? (
          <OtherBrand pdf={pdf} />
        ) : (
          <SourceLine tab={tab} lines={lines.data ?? {}} pdf={pdf} />
        )}
      </div>
    </div>
  );
}

function SourceLine(props: { tab: PageTab; lines: SourceLines; pdf: string | null }) {
  const { page, value, field } = props.tab;
  // lines/<id>.json holds the queued values' lines only (U11): a field not in it was not exported, which says
  // nothing about the page, so no "not found" claim for it
  const exported = !!field && field in props.lines;
  const found = exported ? props.lines[field]!.filter((l) => l.page === page && l.value === value) : [];
  return (
    <div className="rounded bg-surface p-4 text-sm">
      <p className="m-0 mb-2 text-muted">
        No page image of this sheet in the recording.
        {exported ? ` The line on page ${page} where it is printed:` : ''}
      </p>
      {!exported ? null : found.length ? (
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

/** PHASE-4-plain-language §4: a cross-vendor sheet, whose pages may not be reproduced (02 §5). */
export function OtherBrand({ pdf }: { pdf: string | null }) {
  return (
    <p className="m-0 rounded bg-surface p-4 text-sm">
      WEG and AutomationDirect don&apos;t allow copying their documents, so this sheet is shown as text.{' '}
      {pdf && (
        <a href={pdf} target="_blank" rel="noreferrer">
          Open the original PDF →
        </a>
      )}
    </p>
  );
}
