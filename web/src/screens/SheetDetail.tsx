// Sheet detail (02 §4.4, SheetDetail mockup, plan U9): the header with the text-layer note, the cost line,
// "What Ember did" turn by turn, the fields table, and the page Ember asked to see (or the clicked field's
// page) with every value printed there boxed. A link to the sheet's public trace.
import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { Link, useParams } from 'react-router';

import { FieldsTable } from '../components/FieldsTable';
import { PageView, type PageTab } from '../components/PageView';
import { TechDetails } from '../components/TechDetails';
import { Timeline } from '../components/Timeline';
import { useAdapter } from '../data';
import type { SheetDetail as Detail } from '../data/types';
import { ApiError } from '../data/liveAdapter';
import { capitalise, fieldLabel } from '../lib/fields';
import { count, duration, money } from '../lib/format';
import { askedPages, orderedFlags } from '../lib/timeline';
import { runName, sheetSteps } from '../lib/plain';
import { useRun } from '../hooks/useRun';
import { NotFound } from './NotFound';

const TEXT_SOURCE: Record<string, string> = {
  layout: 'text layer',
  rebuilt: 'text rebuilt from positions',
  image_only: 'image only, no text layer',
};

/** Tabs: the clicked field's page first, then every page Ember asked for (each boxing the values on it). */
export function sheetTabs(detail: Detail, selected: string | null): PageTab[] {
  const tabs: PageTab[] = [];
  const asked = askedPages(detail.tool_calls, detail.sheet.pages);
  // one-character values (poles "2", phase "3") would box every page number and footer
  const valuesOn = (page: number) =>
    detail.fields.filter((f) => f.page === page && f.value_raw.trim().length > 1).map((f) => f.value_raw);
  const field = detail.fields.find((f) => f.field === selected && f.page > 0);
  if (field) {
    const alsoAsked = asked.includes(field.page);
    tabs.push({
      label: capitalise(fieldLabel(field.field)),
      page: field.page,
      value: field.value_raw,
      field: field.field,
      // on a page Ember asked for, the other values read there keep their boxes
      boxValues: alsoAsked ? [field.value_raw, ...valuesOn(field.page)] : undefined,
      caption: alsoAsked ? 'Vendor PDF render · a page Ember asked to see' : 'Vendor PDF render',
    });
  }
  for (const page of asked) {
    if (field && page === field.page) continue;
    const boxValues = valuesOn(page);
    tabs.push({
      label: '', // the caption says these are the pages Ember asked to see
      page,
      value: '',
      field: '',
      boxValues,
      caption: boxValues.length
        ? 'What Ember asked to see'
        : 'What Ember asked to see · no value long enough to box',
    });
  }
  return tabs;
}

/** With no page asked for, the page of the first flag's field (the timeline's order), so the panel isn't empty. */
export function focusField(detail: Detail): string | null {
  if (askedPages(detail.tool_calls, detail.sheet.pages).length) return null;
  const onPage = new Set(detail.fields.filter((f) => f.page > 0).map((f) => f.field));
  return orderedFlags(detail.flags).find((f) => onPage.has(f.field))?.field ?? null;
}

export function SheetDetail() {
  const adapter = useAdapter();
  const sheetId = Number(useParams().sheetId);
  const [selected, setSelected] = useState<string | null>(null);
  const detail = useQuery({
    queryKey: ['sheet', sheetId],
    queryFn: () => adapter.getSheet(sheetId),
    enabled: Number.isInteger(sheetId) && sheetId > 0,
    retry: (n, e) => !(e instanceof ApiError && e.status === 404) && !/: 404$/.test(String(e)) && n < 1,
  });
  const run = useRun(detail.data?.sheet.run_id ?? null); // its date and brand, for the plain words

  if (!Number.isInteger(sheetId) || sheetId <= 0) return <NotFound />;
  if (detail.isError) {
    // live: the API's 404; replay: no sheets/<id>.json in the recording
    const missing =
      (detail.error instanceof ApiError && detail.error.status === 404) ||
      /: 404$/.test(String(detail.error));
    if (missing) return <NotFound />;
    return (
      <main className="mx-auto max-w-[1400px] px-4 py-6 sm:px-7">
        <p role="alert" className="m-0 text-danger">
          Sheet {sheetId} can&apos;t be loaded: {String(detail.error)}
        </p>
      </main>
    );
  }
  if (!detail.data)
    return <main className="mx-auto max-w-[1400px] px-4 py-6 text-muted sm:px-7">Loading…</main>;

  const { sheet, fields, flags, tool_calls: calls } = detail.data;
  const otherBrand = run.data?.corpus === 'xvendor';
  const focus = selected ?? focusField(detail.data);
  const tabs = sheetTabs(detail.data, focus);
  const trace = adapter.traceUrl(sheet.id);
  const header = [
    sheet.description,
    sheet.vendor,
    sheet.pages ? `${sheet.pages} pages` : null,
    sheet.motor_type && sheet.motor_type !== 'unknown' ? `${sheet.motor_type} motor` : null,
  ].filter(Boolean); // the text source is a technical detail (below)

  return (
    <main className="mx-auto flex max-w-[1400px] flex-col gap-[18px] px-4 py-[22px] sm:px-7">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <nav aria-label="Breadcrumb" className="text-[13px]">
            <Link to={`/run/${encodeURIComponent(sheet.run_id)}`}>
              {run.data ? runName(run.data) : 'the run'}
            </Link>{' '}
            <span className="text-muted-2">/</span> sheet
          </nav>
          <h1 className="mono m-0 mt-1 mb-0.5 text-2xl">{sheet.catalog_file}</h1>
          <div className="text-sm text-muted">{header.join(' · ')}</div>
        </div>
        <div className="text-right text-[13px] leading-relaxed text-muted">
          {/* PHASE-4-plain-language §4: "Cost $0.0009 · 6 seconds"; the rest is a technical detail */}
          <div className="text-[15px] text-ink">
            {[
              sheet.cost_usd !== null ? `Cost ${money(sheet.cost_usd, 4)}` : null,
              sheet.seconds !== null ? `${Math.round(sheet.seconds)} seconds` : null,
            ]
              .filter(Boolean)
              .join(' · ')}
          </div>
          <TechDetails className="mono text-left">
            <div>
              {sheet.text_source &&
                `${TEXT_SOURCE[sheet.text_source] ?? sheet.text_source}${sheet.text_source === 'rebuilt' ? ' (agent-v4.1)' : ''} · `}
              run {sheet.run_id}
              {sheet.cost_usd !== null && ` · ${money(sheet.cost_usd)}`}
              {sheet.seconds !== null && ` · ${duration(sheet.seconds)}`}
              {sheet.turns !== null && ` · ${sheet.turns} ${sheet.turns === 1 ? 'turn' : 'turns'}`}
            </div>
            {sheet.input_tokens !== null && (
              <div>
                in {count(sheet.input_tokens)} tok ({count(sheet.cached_tokens ?? 0)} cached) · out{' '}
                {count(sheet.output_tokens ?? 0)} · reasoning {count(sheet.reasoning_tokens ?? 0)}
              </div>
            )}
            {trace && (
              <div className="font-sans">
                <a href={trace} target="_blank" rel="noreferrer">
                  Raw trace (JSON)
                </a>
              </div>
            )}
          </TechDetails>
        </div>
      </div>
      {sheet.error && (
        <p
          role="alert"
          className="m-0 rounded-lg border border-register-border bg-register-bg px-3.5 py-2.5 text-sm text-danger"
        >
          {capitalise(sheet.status)}: {sheet.error}
        </p>
      )}
      <div className="flex flex-wrap items-start gap-5">
        <section className="flex min-w-0 flex-[1_1_520px] flex-col gap-[18px]">
          <section className="rounded-[10px] border border-border bg-surface p-[18px]" aria-label="Steps">
            <h2 className="m-0 mb-2 text-[15px] font-bold">What Ember did</h2>
            <ol className="m-0 flex flex-col gap-1.5 pl-5 text-[15px]">
              {sheetSteps(detail.data).map((step, i) => (
                <li key={i}>{step}</li>
              ))}
            </ol>
            <TechDetails className="mt-3">
              <Timeline runId={sheet.run_id} calls={calls} fields={fields} flags={flags} />
            </TechDetails>
          </section>
          <FieldsTable fields={fields} flags={flags} selected={focus} onSelect={setSelected} />
        </section>
        <section className="min-w-0 flex-[1_1_520px] lg:sticky lg:top-3" aria-label="Page">
          <PageView
            key={focus ?? ''} // a new field opens on its own page
            sheetId={sheet.id}
            tabs={tabs}
            sourceUrl={sheet.source_url}
            vendor={sheet.vendor}
            otherBrand={otherBrand}
            noPage="Ember didn't ask to see a page of this sheet. Click a field to see the page it was read from."
          />
        </section>
      </div>
    </main>
  );
}
