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

describe('Evidence table cells', () => {
  it('turns a markdown PDF link into a link and keeps escaped pipes as text', () => {
    const one: EvidenceOut = {
      repo_url: 'https://github.com/x/y',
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
