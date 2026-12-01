// Evidence (02 §4.6, demo scene 7; Phase 4 U8): every number read from a committed eval file, each with a link
// to that file in the public repo. Reached from the run summary, not the home screen. No charts (02 §6).
import { useQuery } from '@tanstack/react-query';

import { useAdapter } from '../data';
import type { EvidenceOut, EvidenceSection, EvidenceTable } from '../data/types';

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

function Section({ repo, section }: { repo: string; section: EvidenceSection }) {
  return (
    <section
      aria-labelledby={`ev-${section.id}`}
      className="flex flex-col gap-3 rounded-[10px] border border-border bg-surface px-4 py-4"
    >
      <h2 id={`ev-${section.id}`} className="m-0 text-lg">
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
  return (
    <main className="mx-auto flex max-w-[1180px] flex-col gap-4 px-4 py-9 sm:px-7">
      <h1 className="m-0 text-[28px] tracking-tight">Evidence</h1>
      <p className="m-0 text-[15px] text-muted">
        Every number below is read from a file committed in the public repo; each line links its source.
      </p>
      {data.sections.map((s) => (
        <Section key={s.id} repo={data.repo_url} section={s} />
      ))}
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
