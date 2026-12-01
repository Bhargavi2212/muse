import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import type { QueueItem } from '../data/types';
import * as f from '../test/fixtures';
import { FlagCard, explanationLine, revisionLine } from './FlagCard';

const mismatch: QueueItem = {
  ...f.queue.groups[0]!.causes[0]!.items[0]!,
  type: 'register_mismatch',
  cause: 'other',
  cause_label: 'Other',
  field: 'service_factor',
  chosen_value: '1.15',
  chosen_pages: [2],
  other_value: '1.0',
  other_pages: [0],
  details: ["register (run:full-42060e7) says '1.0'; the sheet prints '1.15'"],
  register_note: null,
  meanings: [],
  checks: [],
  revision: { run_id: 'full-42060e7', approved_on: '2026-11-29' },
};

describe('FlagCard revisions (Phase 4 U4)', () => {
  it('a mismatch against an earlier run reads before → after, the before row first', () => {
    expect(revisionLine(mismatch)).toBe(
      'Before (approved 2026-11-29): 1.0 → After (new sheet, page 2): 1.15',
    );
    render(<FlagCard item={mismatch} />);
    expect(screen.getByText(revisionLine(mismatch)!)).toBeInTheDocument();
    const rows = screen.getAllByRole('row').slice(1); // after the header
    expect(rows[0]).toHaveTextContent('1.0before: approved in run full-42060e7 on 2026-11-29');
    expect(rows[1]).toHaveTextContent('1.15after: new sheet, p2');
  });

  it('a mismatch against any other register has no revision line', () => {
    const plain = { ...mismatch, revision: null };
    expect(revisionLine(plain)).toBeNull();
    render(<FlagCard item={plain} />);
    expect(screen.getByText('your register')).toBeInTheDocument();
    expect(screen.queryByText(/^Before/)).not.toBeInTheDocument();
  });
});

describe('FlagCard explanations (F12, Phase 4 U9)', () => {
  const explained: QueueItem = {
    ...mismatch,
    explanation: { reason: 'sheet_revision', text: 'Page 2 prints 1.15.', page: 2, verified: true },
  };

  it('shows the stored text with its page, and the likely reason', () => {
    render(<FlagCard item={explained} />);
    expect(screen.getByText(/Why they differ: Page 2 prints 1\.15\. \(page 2\)/)).toBeInTheDocument();
    expect(screen.getByText('Ember, likely sheet revision')).toBeInTheDocument();
  });

  it('says unverified when the page does not print the value', () => {
    const unverified = { ...explained, explanation: { ...explained.explanation!, verified: false } };
    expect(explanationLine(unverified)).toBe('Why they differ: Page 2 prints 1.15. (unverified)');
  });

  it('shows nothing before explain-mismatches has run', () => {
    expect(explanationLine(mismatch)).toBeNull();
    render(<FlagCard item={mismatch} />);
    expect(screen.queryByText(/Why they differ/)).not.toBeInTheDocument();
  });
});
