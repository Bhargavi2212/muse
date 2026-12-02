import { cleanup, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import { ApiError } from '../data/liveAdapter';
import type { EstimateIn, EstimateOut, StartIn } from '../data/types';
import { fakeAdapter, renderAt } from '../test/fakeAdapter';
import * as f from '../test/fixtures';
import { StartRun } from './StartRun';

const est = (over: Partial<EstimateOut> = {}): EstimateOut => ({
  run_id: 'full-abc1234',
  found: 3433,
  ac_list: 3277,
  dc_or_unclear: 156,
  in_no_manifest: 0,
  duplicates: 0,
  unsupported: 0,
  missing: 0,
  register_matched: 14,
  with_text: 3429,
  without_text: 4,
  n_sheets: 3433,
  est_usd: 5.287,
  usd_per_sheet: 0.0014,
  margin: 1.1,
  left_usd: 7.71,
  over_budget: false,
  blocked: null,
  ...over,
});

function setup(opts: { full?: Partial<EstimateOut>; mode?: 'live' | 'replay'; startError?: string } = {}) {
  const asked: EstimateIn[] = [];
  const started: StartIn[] = [];
  const loaded: string[] = [];
  const adapter = fakeAdapter(opts.mode ?? 'live', {
    getCorpora: async () => [
      { name: 'baldor', label: 'Baldor motors', n_sheets: 3433, description: 'Vendor datasheet PDFs.' },
      { name: 'dev', label: 'Dev set', n_sheets: 26, description: 'The tuning set.' },
    ],
    getRegister: async () => [{ source: 'Baldor product database (saved Nov 26)', rows: 380, catalogs: 26 }],
    estimate: async (body) => {
      asked.push(body);
      return body.trial_n
        ? est({ n_sheets: body.trial_n, est_usd: body.trial_n * 0.00154, run_id: 'trial20-abc1234' })
        : est(opts.full);
    },
    startRun: async (body) => {
      started.push(body);
      if (opts.startError) throw new ApiError(409, opts.startError);
      return { run_id: body.trial_n ? 'trial20-abc1234' : 'full-abc1234', message: 'started' };
    },
    loadRegister: async (_source, file) => {
      loaded.push(file!.name); // jsdom's File has no text(): the fake decides by name
      if (file!.name === 'bad.csv')
        throw new ApiError(422, 'r.csv: columns must be catalog,field,value,source');
      return { source: 'csv', rows: 1, catalogs: 1 };
    },
  });
  renderAt(adapter, '/start', '/start', <StartRun />);
  return { asked, started, loaded };
}

const fullButton = () => screen.findByRole('button', { name: /Start full run · 3,433 sheets/ });

describe('StartRun', () => {
  it('shows the estimate with the formula the API reports and the budget after the run', async () => {
    setup();
    const panel = await screen.findByRole('complementary', { name: 'Before you start' });
    await within(panel).findByText('$5.29');
    expect(within(panel).getByText('3,433 × $0.00140 × 1.10 margin')).toBeInTheDocument();
    expect(within(panel).getByText('≈ $2.42')).toBeInTheDocument();
    expect(within(panel).getByText('3,429 / 4')).toBeInTheDocument();
    expect(
      await within(panel).findByRole('button', { name: /Trial first · 20 sheets · ≈ \$0\.0308/ }),
    ).toBeEnabled();
  });

  it('only the confirm dialog starts a run: Cancel and Esc spend nothing, Yes starts and opens the run', async () => {
    const { started } = setup();
    await userEvent.click(await fullButton());
    const dialog = screen.getByRole('dialog', { name: 'Start the full run?' });
    expect(dialog).toHaveTextContent('3,433 sheets');
    expect(within(dialog).getByRole('button', { name: 'Cancel' })).toHaveFocus(); // the safe choice
    await userEvent.click(within(dialog).getByRole('button', { name: 'Cancel' }));
    expect(screen.queryByRole('dialog')).toBeNull();
    await userEvent.click(await fullButton());
    await userEvent.keyboard('{Escape}');
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(started).toEqual([]);
    await userEvent.click(await fullButton());
    await userEvent.click(screen.getByRole('button', { name: 'Yes, start (costs ≈ $5.29)' }));
    await waitFor(() => expect(started).toEqual([{ corpus: 'baldor', concurrency: 32 }]));
    expect(await screen.findByText('other page at /run/full-abc1234')).toBeInTheDocument();
  });

  it('a trial sends trial_n and the concurrency from Settings', async () => {
    const { started } = setup();
    await userEvent.click(screen.getByText('Settings'));
    const conc = screen.getByRole('spinbutton', { name: 'Concurrency' });
    await userEvent.clear(conc);
    await userEvent.type(conc, '8');
    await userEvent.click(await screen.findByRole('button', { name: /Trial first · 20 sheets · ≈/ }));
    await userEvent.click(screen.getByRole('button', { name: /Yes, start/ }));
    await waitFor(() => expect(started).toEqual([{ corpus: 'baldor', trial_n: 20, concurrency: 8 }]));
  });

  it.each([
    ['backlog/ has uncommitted changes: commit first'],
    ['another backlog session is spending (pid 4242)'],
  ])('a refusal the API would give disables both buttons and says why: %s', async (blocked) => {
    setup({ full: { blocked } });
    await waitFor(() => expect(screen.getByTestId('start-reason')).toHaveTextContent(blocked));
    await waitFor(() =>
      expect(screen.getByRole('button', { name: /Trial first · 20 sheets · ≈/ })).toBeDisabled(),
    );
    expect(screen.getByRole('button', { name: /Start full run/ })).toBeDisabled();
  });

  it('over budget: the full run is off with the amounts, every reason is listed, a trial that fits stays on', async () => {
    setup({ full: { over_budget: true, est_usd: 9.5, left_usd: 2.73, blocked: null } });
    const reason = await screen.findByTestId('start-reason');
    await waitFor(() =>
      expect(reason).toHaveTextContent('The estimate ($9.50) is above the $2.73 left before the stop.'),
    );
    expect(screen.getByText('over by $6.77')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Start full run/ })).toBeDisabled();
    expect(
      await screen.findByRole('button', { name: /Trial first · 20 sheets · ≈ \$0\.0308/ }),
    ).toBeEnabled();
    cleanup();
    setup({
      full: { over_budget: true, est_usd: 9.5, left_usd: 2.73, blocked: 'backlog/ has uncommitted changes' },
    });
    await waitFor(() =>
      expect(screen.getAllByRole('listitem').map((li) => li.textContent)).toEqual([
        'The estimate ($9.50) is above the $2.73 left before the stop.',
        'backlog/ has uncommitted changes',
      ]),
    );
  });

  it('a refusal from the API (409) shows in the dialog and nothing navigates', async () => {
    setup({ startError: 'run full-abc1234 already exists: resume it instead' });
    await userEvent.click(await fullButton());
    await userEvent.click(screen.getByRole('button', { name: /Yes, start/ }));
    expect(await screen.findByRole('alert')).toHaveTextContent('already exists: resume it instead');
    expect(screen.getByRole('dialog')).toBeInTheDocument();
  });

  it('a folder is estimated only once its path is submitted', async () => {
    const { asked } = setup();
    await fullButton();
    await userEvent.click(screen.getByRole('radio', { name: /A folder of PDFs/ }));
    await userEvent.type(screen.getByRole('textbox', { name: 'Folder path' }), 'D:\\pdfs');
    expect(asked.some((b) => b.folder)).toBe(false);
    const pending = 'Press Scan folder to estimate the path in the box.';
    expect(screen.getByTestId('start-reason')).toHaveTextContent(pending);
    expect(screen.getByRole('button', { name: /Start full run/ })).toBeDisabled();
    await userEvent.click(screen.getByRole('button', { name: 'Scan folder' }));
    await waitFor(() => expect(asked).toContainEqual({ folder: 'D:\\pdfs' }));
    await waitFor(() => expect(screen.queryByText(pending)).toBeNull());
    // the box changed after the scan: the estimate shown is for the old path, so Start waits for a rescan
    await userEvent.type(screen.getByRole('textbox', { name: 'Folder path' }), '2');
    expect(screen.getByTestId('start-reason')).toHaveTextContent(pending);
    expect(screen.getByRole('button', { name: /Start full run/ })).toBeDisabled();
  });

  it('a concurrency or trial size that is not a whole number in range says so and starts nothing', async () => {
    setup();
    await fullButton();
    await userEvent.click(screen.getByText('Settings'));
    const conc = screen.getByRole('spinbutton', { name: 'Concurrency' });
    await userEvent.clear(conc);
    await userEvent.type(conc, '100');
    expect(screen.getByTestId('start-reason')).toHaveTextContent(
      'Concurrency must be a whole number from 1 to 64.',
    );
    expect(screen.getByRole('button', { name: /Start full run/ })).toBeDisabled();
    await userEvent.clear(conc);
    await userEvent.type(conc, '8');
    const trial = screen.getByRole('spinbutton', { name: 'Trial size' });
    await userEvent.clear(trial);
    expect(screen.getByTestId('start-reason')).toHaveTextContent(
      'Trial size must be a whole number of 1 or more.',
    );
    expect(screen.getByRole('button', { name: /Trial first/ })).toBeDisabled();
  });

  it('once Yes is sent the dialog can’t be cancelled, and it names the source and concurrency', async () => {
    let finish: (v: { run_id: string; message: string }) => void = () => undefined;
    const adapter = fakeAdapter('live', {
      getCorpora: async () => [{ name: 'dev', label: 'Dev set', n_sheets: 26, description: 'x' }],
      estimate: async () => est({ n_sheets: 26, est_usd: 0.04 }),
      startRun: () => new Promise((resolve) => (finish = resolve)),
    });
    renderAt(adapter, '/start', '/start', <StartRun />);
    const open = await screen.findByRole('button', { name: /Start full run · 26 sheets/ });
    await waitFor(() => expect(open).toBeEnabled());
    await userEvent.click(open);
    const dialog = screen.getByRole('dialog');
    expect(dialog).toHaveTextContent('Dev set: 26 sheets, one Muse Ember agent each, 32 at a time.');
    await userEvent.click(within(dialog).getByRole('button', { name: /Yes, start/ }));
    expect(await within(dialog).findByRole('status')).toHaveTextContent('Sent: the run is starting');
    expect(within(dialog).getByRole('button', { name: 'Cancel' })).toBeDisabled();
    await userEvent.keyboard('{Escape}');
    expect(screen.getByRole('dialog')).toBeInTheDocument(); // Esc doesn't pretend to cancel a sent start
    finish({ run_id: 'full-abc1234', message: 'started' });
    expect(await screen.findByText('other page at /run/full-abc1234')).toBeInTheDocument();
  });

  it('Tab stays inside the dialog, and closing it gives focus back to the Start button', async () => {
    setup();
    const open = await fullButton();
    await userEvent.click(open);
    const dialog = screen.getByRole('dialog');
    const [cancel, yes] = within(dialog).getAllByRole('button');
    expect(cancel).toHaveFocus();
    await userEvent.tab();
    expect(yes).toHaveFocus();
    await userEvent.tab();
    expect(cancel).toHaveFocus();
    await userEvent.keyboard('{Escape}');
    expect(open).toHaveFocus();
  });

  it('loads a register CSV and says how many rows; a bad file shows the API’s message', async () => {
    const { loaded } = setup();
    expect(await screen.findByText('Baldor product database (saved Nov 26)')).toBeInTheDocument();
    const input = screen.getByLabelText('Load a CSV');
    await userEvent.upload(input, new File(['catalog,field,value,source\nA1,frame,213T,Plant\n'], 'r.csv'));
    expect(await screen.findByText('Loaded 1 rows for 1 motors.')).toBeInTheDocument();
    await userEvent.upload(input, new File(['a,b\n1,2\n'], 'bad.csv'));
    expect(await screen.findByRole('alert')).toHaveTextContent('columns must be catalog,field,value,source');
    expect(loaded).toEqual(['r.csv', 'bad.csv']);
  });

  it('replay (U12): the recorded run numbers and "Watch the recorded run", nothing that spends', async () => {
    const adapter = fakeAdapter('replay', {
      replayRuns: async () => [
        { id: f.RUN_ID, label: 'Baldor full run', corpus: 'baldor', n_sheets: 3433 },
        { id: 'xvendor-1', label: 'Other vendors', corpus: 'xvendor', n_sheets: 168 },
      ],
      replayStart: async (runId) =>
        runId === f.RUN_ID
          ? {
              est_usd: 5.28682,
              spent_usd: 4.4158,
              n_found: 3433,
              ac: 3277,
              dc_or_unclear: 156,
              records: [{ source: 'Baldor product database (saved Nov 26)', sheets: 14 }],
            }
          : { est_usd: 0.26, spent_usd: 0.22, n_found: 168, ac: null, dc_or_unclear: null, records: [] },
    });
    renderAt(adapter, '/start', '/start', <StartRun />);
    expect(await screen.findByRole('radio', { name: 'Baldor motors · 3,433 datasheets' })).toBeChecked();
    expect(
      screen.getByRole('radio', { name: 'Other brands (WEG, TECO, AutomationDirect) · 168 datasheets' }),
    ).toBeInTheDocument();
    expect(await screen.findByText('Estimated $5.29 · actual $4.42')).toBeInTheDocument();
    expect(screen.getByText('Your records: Baldor product database (saved Nov 26)')).toBeInTheDocument();
    expect(
      screen.getByText(/Found in the folder: 3,433 datasheets \(3,277 AC, 156 DC or unclear\)/),
    ).toBeInTheDocument();
    expect(
      await screen.findByText(
        /This public page can't spend money, so it plays back a real run from Nov 29\./,
      ),
    ).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Start full run|Start trial/ })).toBeNull();
    await userEvent.click(screen.getByRole('radio', { name: /Other brands/ }));
    expect(await screen.findByText('Estimated $0.26 · actual $0.22')).toBeInTheDocument();
    expect(screen.queryByText(/Your records/)).toBeNull(); // none of these brands is in your records
    await userEvent.click(screen.getByRole('button', { name: 'Watch the recorded run' }));
    expect(await screen.findByText('other page at /run/xvendor-1')).toBeInTheDocument(); // the chosen run
  });
});
