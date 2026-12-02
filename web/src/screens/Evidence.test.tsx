// Evidence (02 §4.6): renders the committed evidence.json (the same content as GET /evidence), every line
// with a link to its source file in the repo.
import { render, screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import type { EvidenceOut } from '../data/types';
import { EvidenceView } from './Evidence';
import raw from '../../public/replay/evidence.json?raw';

const data = JSON.parse(raw) as EvidenceOut;

describe('Evidence', () => {
  it('shows every section, and each line links its committed source', () => {
    render(<EvidenceView data={data} />);
    for (const s of data.sections) expect(screen.getByRole('heading', { name: s.title })).toBeTruthy();
    const limits = screen.getByRole('region', { name: 'Honest limits' });
    expect(within(limits).getByText(/flagged 0 of 4 sheet contradictions/)).toBeTruthy();
    const link = screen.getAllByRole('link', { name: 'eval/sealed_results.md' })[0];
    expect(link?.getAttribute('href')).toBe(`${data.repo_url}/blob/main/eval/sealed_results.md`);
  });
});

describe('Evidence in plain words (PHASE-4-plain-language §5)', () => {
  it('opens with the four sentences, numbers from evidence.json, the rest behind "Show the full numbers"', () => {
    render(<EvidenceView data={data} />);
    const p = data.plain;
    expect(screen.getByRole('heading', { level: 1, name: "How we know it's right" })).toBeTruthy();
    const list = screen.getAllByRole('list')[0]!;
    expect(list.textContent).toContain(
      `We hid the answers for ${p.sealed_motors} Baldor motors before running. Ember got ${p.sealed_per100} of every 100 ratings exactly right`,
    );
    expect(list.textContent).toContain(`it got ${p.xv_printed_per100} of 100 right`);
    expect(list.textContent).toContain(`(${p.sealed_baseline_pct} vs ${p.sealed_pct})`);
    expect(list.textContent).toContain(
      `${p.precision_real} were real problems on the sheet, and ${p.precision_worth} were worth a planner's time.`,
    );
    expect(list.textContent).toContain(`Bhargavi checked ${p.human_checked} of them herself`);
    expect(list.textContent).toContain('per 1,000 datasheets.');
    expect(screen.getByText(/flagged 0 of 4 disagreements our checkers found/)).toBeTruthy();
    const full = screen.getByText('Show the full numbers').closest('details')!;
    expect(full.open).toBe(false);
    expect(within(full).getByRole('heading', { name: 'Honest limits' })).toBeTruthy();
  });
});

describe('Evidence table cells', () => {
  it('turns a markdown PDF link into a link and keeps escaped pipes as text', () => {
    const one: EvidenceOut = {
      repo_url: 'https://github.com/x/y',
      plain: data.plain,
      sources: [],
      sections: [
        {
          id: 's',
          title: 'T',
          items: [],
          tables: [
            {
              caption: 'c',
              columns: ['note', 'PDF'],
              rows: [['A \\| B', '[PDF](https://example.com/a.pdf)']],
              source: 'eval/x.md',
            },
          ],
        },
      ],
    };
    render(<EvidenceView data={one} />);
    expect(screen.getByText('A | B')).toBeTruthy();
    expect(screen.getByRole('link', { name: 'PDF' }).getAttribute('href')).toBe('https://example.com/a.pdf');
  });
});
