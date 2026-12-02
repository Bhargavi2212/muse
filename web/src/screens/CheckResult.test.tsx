// Check a new datasheet (Phase 4 U11): the panel refuses before sending, the recording disables it, the
// result asks Ember once for its reasons, shows only differences as cards, and sends the choice.
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import { CheckSheet } from '../components/CheckSheet';
import type { CheckResultOut } from '../data/types';
import * as f from '../test/fixtures';
import { fakeAdapter, renderAt } from '../test/fakeAdapter';
import { CheckResult } from './CheckResult';

const diff = {
  ...f.queue.groups[0]!.causes[0]!.items[0]!,
  key: '9',
  flag_ids: [9],
  type: 'register_mismatch' as const,
  field: 'power_factor_pct',
  chosen_value: '90',
  chosen_pages: [2],
  other_value: '96',
  other_pages: [0],
};

function result(over: Partial<CheckResultOut> = {}): CheckResultOut {
  return {
    run_id: 'check-abc1234-0123abcd',
    status: 'done',
    records: 'Baldor product database copy (226 motors, saved Nov 26)',
    sheet_id: 1,
    catalog: 'VEL11307A',
    ratings_read: 15,
    same: Array.from({ length: 14 }, (_, i) => (i === 0 ? 'frame' : `f${i}`)),
    differences: [diff],
    others: [],
    decided: [],
    ...over,
  };
}

describe('Check a new datasheet', () => {
  it('refuses a non-PDF or a file over 20 MB before anything is sent', async () => {
    const sent: string[] = [];
    const adapter = fakeAdapter('live', {
      checkUpload: async (file) => {
        sent.push(file.name);
        throw new Error('not here');
      },
    });
    renderAt(adapter, '/queue', '/queue', <CheckSheet />);
    await userEvent.click(screen.getByRole('button', { name: 'Check a new datasheet' }));
    const input = screen.getByLabelText(/One PDF datasheet/);
    await userEvent.upload(input, new File(['x'], 'notes.txt', { type: 'text/plain' }), {
      applyAccept: false,
    });
    expect(await screen.findByRole('alert')).toHaveTextContent('Choose a PDF file.');
    const big = new File(['x'], 'big.pdf', { type: 'application/pdf' });
    Object.defineProperty(big, 'size', { value: 21 * 1024 * 1024 });
    await userEvent.upload(input, big);
    expect(await screen.findByRole('alert')).toHaveTextContent('The file is over 20 MB.');
    expect(sent).toEqual([]);
  });

  it('is off in the recording', () => {
    renderAt(fakeAdapter('replay'), '/queue', '/queue', <CheckSheet />);
    expect(screen.getByRole('button', { name: 'Check a new datasheet' })).toBeDisabled();
  });

  it('shows the file, your records and the estimate, then checks it', async () => {
    const started: string[] = [];
    const adapter = fakeAdapter('live', {
      checkUpload: async () => ({
        upload_id: '0123abcd0123abcd',
        file_name: 'VEL11307A.pdf',
        pages: 9,
        records: 'Baldor product database copy (226 motors, saved Nov 26)',
        est_usd: 0.0035,
        left_usd: 2.45,
      }),
      checkStart: async (id) => {
        started.push(id);
        return { run_id: 'check-abc1234-0123abcd', message: 'started' };
      },
    });
    renderAt(adapter, '/queue', '/queue', <CheckSheet />);
    await userEvent.click(screen.getByRole('button', { name: 'Check a new datasheet' }));
    await userEvent.upload(
      screen.getByLabelText(/One PDF datasheet/),
      new File(['%PDF'], 'VEL11307A.pdf', { type: 'application/pdf' }),
    );
    expect(
      await screen.findByText('Your records: Baldor product database copy (226 motors, saved Nov 26)'),
    ).toBeInTheDocument();
    expect(screen.getByText(/Estimate: about \$0\.004/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Check it' }));
    expect(await screen.findByText('other page at /check/check-abc1234-0123abcd')).toBeInTheDocument();
    expect(started).toEqual(['0123abcd0123abcd']);
  });

  it('the result never spends by itself on open; asks Ember on the button, once; sends the choice', async () => {
    let explained = 0;
    const decided: unknown[] = [];
    let current = result();
    const adapter = fakeAdapter('live', {
      checkResult: async () => current,
      checkExplain: async () => {
        explained += 1;
        current = result({
          differences: [
            {
              ...diff,
              explanation: {
                reason: 'register_entry_error',
                text: 'Page 2 prints 90.',
                page: 2,
                verified: false,
              },
            },
          ],
        });
        return { run_id: current.run_id, message: 'explained' };
      },
      checkDecide: async (_run, body) => {
        decided.push(body);
        return { flag_id: 9, field: 'power_factor_pct', choice: body.choice, value: '90' };
      },
      getSheet: async () => f.sheet,
    });
    renderAt(adapter, '/check/:runId', '/check/check-abc1234-0123abcd', <CheckResult />);
    expect(await screen.findByText('VEL11307A', { exact: false, selector: 'h1 *' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(
      'VEL11307A · 15 ratings read · 14 same as your records · 1 different',
    );
    expect(await screen.findByText('Your records: 96 · This sheet: 90 (page 2)')).toBeInTheDocument();
    // opened without "Check it" (a reload, a bookmark): nothing is spent until the button is pressed
    expect(explained).toBe(0);
    await userEvent.click(screen.getByRole('button', { name: /Ask Ember why they differ/ }));
    expect(await screen.findByText('Page 2 prints 90.', { exact: false })).toBeInTheDocument();
    expect(screen.getByText(/Ember's reason is unchecked/)).toBeInTheDocument();
    expect(explained).toBe(1);
    await userEvent.click(screen.getByRole('button', { name: 'Take the new value (90)' }));
    await waitFor(() => expect(decided).toEqual([{ flag_id: 9, choice: 'take' }]));
    expect(screen.getByText('14 ratings match your records')).toBeInTheDocument();
  });
});
