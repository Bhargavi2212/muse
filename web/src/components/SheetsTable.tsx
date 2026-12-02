// The Live run table (LiveRun mockup): Catalog · HP · Volts · Amps · RPM · Eff % · Encl · Agent trail · Cost ·
// Time, newest first, flagged cells in the queued colour. Above VIRTUAL_FROM rows only the visible rows are
// in the DOM (3,433 rows scroll smoothly).
import { useVirtualizer } from '@tanstack/react-virtual';
import { useRef } from 'react';
import { Link } from 'react-router';

import type { LiveRow } from '../hooks/useRunFeed';
import { count, money } from '../lib/format';
import { AgentTrail } from './AgentTrail';

const VIRTUAL_FROM = 200;
const ROW_PX = 44; // measured: 25 px chips + 2 x 9 px cell padding + the row border
const COLUMNS: [string, string][] = [
  ['hp', 'HP'],
  ['v', 'Volts'],
  ['a', 'Amps'],
  ['rpm', 'RPM'],
  ['eff', 'Eff %'],
  ['encl', 'Encl'],
];

/** Sheet detail's path; with the run, so a deep link and the header carry it (U6b). */
export function sheetPath(sheetId: number, runId?: string | null): string {
  return runId ? `/sheet/${sheetId}?run=${encodeURIComponent(runId)}` : `/sheet/${sheetId}`;
}

export function SheetsTable(props: {
  rows: LiveRow[];
  total: number;
  errorsOnly: boolean;
  errors: number;
  onErrorsOnly: (on: boolean) => void;
  onOpen: (sheetId: number) => void;
  /** the run the rows belong to: carried in the sheet link so the header stays on it (U6b) */
  runId?: string | null;
}) {
  const rows = props.errorsOnly ? props.rows.filter((r) => r.status === 'error') : props.rows;
  const scroller = useRef<HTMLDivElement>(null);
  const virtual = rows.length > VIRTUAL_FROM;
  const virtualizer = useVirtualizer({
    count: virtual ? rows.length : 0,
    getScrollElement: () => scroller.current,
    estimateSize: () => ROW_PX,
    overscan: 12,
  });
  const items = virtual ? virtualizer.getVirtualItems() : rows.map((_, index) => ({ index, start: 0 }));
  const padTop = virtual && items.length ? items[0]!.start : 0;
  const padBottom =
    virtual && items.length ? virtualizer.getTotalSize() - items[items.length - 1]!.start - ROW_PX : 0;

  return (
    <section className="overflow-hidden rounded-[10px] border border-border bg-surface">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-4 py-3">
        <span className="text-sm font-semibold">Sheets, newest first</span>
        <span className="flex flex-wrap items-center gap-3 text-[13px] text-muted">
          <span className="hidden sm:inline">What Ember did, in the order it chose</span>
          <label className="flex items-center gap-1.5">
            <input
              type="checkbox"
              checked={props.errorsOnly}
              onChange={(e) => props.onErrorsOnly(e.target.checked)}
            />
            Errors only ({count(props.errors)})
          </label>
        </span>
      </div>
      <div ref={scroller} className="max-h-[70vh] overflow-auto [overflow-anchor:none]">
        <table className="w-full border-collapse text-[13px]">
          <thead className="sticky top-0 bg-surface">
            <tr>
              {['Catalog', ...COLUMNS.map(([, h]) => h), 'What Ember did'].map((h) => (
                <Th key={h}>{h}</Th>
              ))}
              <Th right>Cost</Th>
              <Th right>Time</Th>
            </tr>
          </thead>
          <tbody>
            {padTop > 0 && <tr style={{ height: padTop }} aria-hidden="true" />}
            {items.map(({ index }) => {
              const row = rows[index]!;
              return (
                <tr
                  key={row.id}
                  className="cursor-pointer hover:bg-row-hover"
                  style={{ height: ROW_PX }}
                  onClick={() => props.onOpen(row.id)}
                >
                  <Td>
                    <Link
                      to={sheetPath(row.id, props.runId)}
                      className="mono font-semibold text-ink no-underline"
                      onClick={(e) => e.stopPropagation()}
                    >
                      {row.catalog}
                    </Link>
                  </Td>
                  {COLUMNS.map(([key]) => {
                    const cell = row.values[key];
                    return (
                      <Td key={key} mono>
                        {cell?.value ? (
                          <span
                            className={
                              cell.state === 'flagged'
                                ? 'rounded bg-queued-bg px-1.5 py-0.5 font-semibold text-queued'
                                : ''
                            }
                          >
                            {cell.value}
                          </span>
                        ) : (
                          <span className="text-muted-2">{row.running ? '' : '—'}</span>
                        )}
                      </Td>
                    );
                  })}
                  <Td>
                    <span className="inline-flex items-center gap-1 whitespace-nowrap">
                      {row.running && (
                        <span className="text-xs text-image">{row.retrying ? 'retrying…' : 'running…'}</span>
                      )}
                      {row.status === 'error' && !row.running && (
                        <span className="text-xs font-semibold text-danger">⚠ {row.error ?? 'error'}</span>
                      )}
                      <AgentTrail trail={row.trail} />
                    </span>
                  </Td>
                  <Td mono right muted>
                    {row.cost_usd != null ? money(row.cost_usd) : ''}
                  </Td>
                  <Td mono right muted>
                    {row.seconds != null ? `${row.seconds.toFixed(1)} s` : ''}
                  </Td>
                </tr>
              );
            })}
            {padBottom > 0 && <tr style={{ height: padBottom }} aria-hidden="true" />}
          </tbody>
        </table>
      </div>
      <div className="px-4 py-2.5 text-[13px] text-muted">
        {count(rows.length)} of {count(props.total)} shown · open a sheet to see each tool call and its result
      </div>
    </section>
  );
}

function Th({ children, right }: { children: string; right?: boolean }) {
  return (
    <th
      className={`border-b border-border px-2.5 py-2.5 text-xs font-semibold tracking-[0.04em] whitespace-nowrap text-muted-2 uppercase ${
        right ? 'text-right' : 'text-left'
      }`}
    >
      {children}
    </th>
  );
}

function Td(props: { children: React.ReactNode; mono?: boolean; right?: boolean; muted?: boolean }) {
  return (
    <td
      className={`border-b border-hover px-2.5 py-[9px] align-middle whitespace-nowrap ${props.mono ? 'mono' : ''} ${
        props.right ? 'text-right' : ''
      } ${props.muted ? 'text-muted' : ''}`}
    >
      {props.children}
    </td>
  );
}
