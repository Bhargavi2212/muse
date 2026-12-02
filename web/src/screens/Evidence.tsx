// Evidence (02 §4.6, demo scene 7; Phase 4 U8): every number read from a committed eval file, each with a link
// to that file in the public repo. Reached from the run summary, not the home screen. No charts (02 §6).
// PHASE-4-plain-language §5: four sentences first (numbers from evidence.json's `plain`), the limits in
// plain words, then every section under "Show the full numbers", each with a one-line plain title.
import { useQuery } from '@tanstack/react-query';

import { useAdapter } from '../data';
import type { EvidenceOut, EvidenceSection, EvidenceTable } from '../data/types';
import { money } from '../lib/format';

function sourceUrl(repo: string, path: string): string {
  return `${repo}/blob/main/${path}`;
}

function Sources({ repo, paths }: { repo: string; paths: string[] }) {
  return (
    <span className="text-xs text-muted">
      {' '}
      (source:{' '}
      {paths.map((p, i) => (
        <span key={p}>
          {i > 0 && ', '}
          <a href={sourceUrl(repo, p)} target="_blank" rel="noreferrer" className="mono">
            {p}
          </a>
        </span>
      ))}
      )
    </span>
  );
}

const LINK = /^\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)$/;

/** A cell as text, or a link when the source file wrote a markdown link (the flag sample's vendor PDFs). */
function Cell({ text }: { text: string }) {
  const m = LINK.exec(text);
  if (!m) return <>{text.replaceAll('\\|', '|')}</>;
  return (
    <a href={m[2]} target="_blank" rel="noreferrer">
      {m[1]}
    </a>
  );
}

function Table({ repo, table }: { repo: string; table: EvidenceTable }) {
  return (
    <figure className="m-0 flex flex-col gap-1 overflow-x-auto">
      <figcaption className="text-sm font-semibold">
        {table.caption}
        <Sources repo={repo} paths={[table.source]} />
      </figcaption>
      <table className="w-full border-collapse text-sm">
        <thead>
          <tr>
            {table.columns.map((c, i) => (
              <th key={i} className="border-b border-border px-2 py-1 text-left font-medium text-muted">
                {c}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {table.rows.map((row, r) => (
            <tr key={r} className="h-7">
              {row.map((cell, c) => (
                <td key={c} className={`border-b border-border px-2 py-1 ${c > 0 ? 'mono' : ''}`}>
                  <Cell text={cell} />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  );
}

/** One plain line above each section's own title (PHASE-4-plain-language §5). */
export const SECTION_PLAIN: Record<string, string> = {
  sealed: 'The hidden-answers test, field by field',
  dev: 'The sheets we tuned on, run more than once',
  flags: 'Every warning in the full run, by kind',
  precision: 'The warnings we checked against the PDFs',
  f12: "Ember's reasons when a sheet and your records differ",
  revisions: 'Newer versions of the same datasheets',
  baseline: "Ember against a parser built for Baldor's layout",
  xvendor: 'Other brands',
  citations: 'Which page Ember points to',
  cost: 'What it cost',
  physics: 'Testing the number checks before any spend',
  ablations: 'What we tried before building',
  limits: 'Limits, in full',
};

function Section({ repo, section }: { repo: string; section: EvidenceSection }) {
  return (
    <section
      aria-labelledby={`ev-${section.id}`}
      className="flex flex-col gap-3 rounded-[10px] border border-border bg-surface px-4 py-4"
    >
      {SECTION_PLAIN[section.id] && (
        <p className="m-0 text-[15px] font-semibold">{SECTION_PLAIN[section.id]}</p>
      )}
      <h2 id={`ev-${section.id}`} className="m-0 text-base text-muted">
        {section.title}
      </h2>
      {(section.items ?? []).length > 0 && (
        <ul className="m-0 flex list-none flex-col gap-2 p-0 text-[15px]">
          {(section.items ?? []).map((item, i) => (
            <li key={i}>
              {item.label && <span className="font-semibold">{item.label}: </span>}
              <span>{item.value}</span>
              <Sources repo={repo} paths={item.sources} />
            </li>
          ))}
        </ul>
      )}
      {(section.tables ?? []).map((t, i) => (
        <Table key={i} repo={repo} table={t} />
      ))}
    </section>
  );
}

export function EvidenceView({ data }: { data: EvidenceOut }) {
  const p = data.plain;
  const all = p.human_agreed === p.human_checked ? `all ${p.human_agreed}` : `${p.human_agreed}`;
  return (
    <main className="mx-auto flex max-w-[1180px] flex-col gap-4 px-4 py-9 sm:px-7">
      <h1 className="m-0 text-[28px] tracking-tight">How we know it&apos;s right</h1>
      <ol className="m-0 flex max-w-[900px] flex-col gap-3 pl-6 text-[17px] leading-relaxed">
        <li>
          <b>
            We hid the answers for {p.sealed_motors} Baldor motors before running. Ember got {p.sealed_per100}{' '}
            of every 100 ratings exactly right
          </b>{' '}
          ({p.sealed_correct.toLocaleString('en-US')} of {p.sealed_scored.toLocaleString('en-US')}).
        </li>
        <li>
          <b>
            On {p.xv_sheets} datasheets from other brands it was never tuned on (WEG, TECO, AutomationDirect),
            it got {p.xv_printed_per100} of 100 right. A parser built for Baldor&apos;s layout got{' '}
            {p.xv_baseline_printed_per100}.
          </b>{' '}
          On Baldor&apos;s own layout that parser does almost as well as Ember ({p.sealed_baseline_pct} vs{' '}
          {p.sealed_pct}), which is why the point of Ember is checking, not copying.
        </li>
        <li>
          <b>
            Two independent AI checkers (Claude agents) compared {p.precision_n} of its warnings with the
            PDFs: {p.precision_real} were real problems on the sheet, and {p.precision_worth} were worth a
            planner&apos;s time.
          </b>{' '}
          Bhargavi checked {p.human_checked} of them herself and agreed with {all}.
        </li>
        <li>
          <b>
            The whole run cost {money(p.full_run_usd, 2)}, about {money(p.per_1000_usd, 2)} per 1,000
            datasheets.
          </b>
        </li>
      </ol>
      <section aria-labelledby="cant" className="flex max-w-[900px] flex-col gap-1.5">
        <h2 id="cant" className="m-0 text-lg">
          What it can&apos;t do yet
        </h2>
        <ul className="m-0 flex flex-col gap-1 pl-6 text-[15px]">
          <li>
            reads other brands well but flagged {p.xv_contradictions_flagged} of {p.xv_contradictions_found}{' '}
            disagreements our checkers found on them
          </li>
          <li>
            sometimes points to the page next to where a value is printed (Baldor PDFs hide text from
            neighbouring pages)
          </li>
          <li>can&apos;t tell when two plausible values (efficiency vs power factor) are swapped</li>
          <li>{p.teco_unread} TECO explosion-proof PDFs couldn&apos;t be opened</li>
        </ul>
      </section>
      <details className="flex flex-col gap-4">
        <summary className="cursor-pointer text-[15px] font-semibold">Show the full numbers</summary>
        <div className="mt-3 flex flex-col gap-4">
          <p className="m-0 text-[15px] text-muted">
            Every number below is read from a file committed in the public repo; each line links its source.
          </p>
          {data.sections.map((s) => (
            <Section key={s.id} repo={data.repo_url} section={s} />
          ))}
        </div>
      </details>
      <details className="text-sm">
        <summary>Source files and their SHA-256 ({data.sources.length})</summary>
        <ul className="mono text-xs">
          {data.sources.map((s) => (
            <li key={s.path}>
              {s.path} {s.sha256}
            </li>
          ))}
        </ul>
      </details>
    </main>
  );
}

export function Evidence() {
  const adapter = useAdapter();
  const q = useQuery({ queryKey: ['evidence'], queryFn: () => adapter.getEvidence() });
  if (q.isError) {
    return (
      <main className="mx-auto max-w-[1180px] px-4 py-9 sm:px-7">
        <h1 className="m-0 text-[28px] tracking-tight">Evidence</h1>
        <p role="alert">Evidence can't be read: {String(q.error)}</p>
      </main>
    );
  }
  if (!q.data) return <main className="mx-auto max-w-[1180px] px-4 py-9 sm:px-7">Loading evidence…</main>;
  return <EvidenceView data={q.data} />;
}
