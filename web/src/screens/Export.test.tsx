import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import type { ExportKind } from '../data/adapter';
import type { MaximoRowOut } from '../data/types';
import { fakeAdapter, renderAt } from '../test/fakeAdapter';
import * as f from '../test/fixtures';
import { createReplayAdapter } from '../data/replayAdapter';
import { Export, PREVIEW_MOTOR } from './Export';

const row = (attr: string, aln: string, num: string, unit: string): MaximoRowOut => ({
  ASSETNUM: PREVIEW_MOTOR,
  CLASSSTRUCTUREID: 'MOTOR-AC',
  ASSETATTRID: attr,
  ALNVALUE: aln,
  NUMVALUE: num,
  MEASUREUNITID: unit,
});
const rows = [
  row('HP', '', '7.5', 'HP'),
  row('VOLTAGE', '208-230/460', '', 'V'),
  row('ENCLOSURE', 'TEFC', '', ''),
];

function setup(mode: 'live' | 'replay' = 'live', path = `/export?run=${f.RUN_ID}`) {
  const previews: string[] = [];
  const adapter = fakeAdapter(mode, {
    exportUrl:
      mode === 'live'
        ? (runId: string, kind: ExportKind, q = false) =>
            `/exports/${runId}/${kind}${q ? '?include_queued=true' : ''}`
        : () => null,
    maximoPreview: async (_runId, catalog) => {
      previews.push(catalog);
      return catalog === PREVIEW_MOTOR ? rows : [];
    },
  });
  renderAt(adapter, '/export', path, <Export />);
  return { previews };
}

const link = (name: string) => screen.findByRole('link', { name });

describe('Export', () => {
  it('lists the five downloads, Maximo XLSX first', async () => {
    setup();
    const section = await screen.findByRole('region', { name: 'Downloads' });
    const names = within(section)
      .getAllByRole('link')
      .map((a) => a.getAttribute('href'));
    expect(names).toEqual([
      `/exports/${f.RUN_ID}/maximo.xlsx`,
      `/exports/${f.RUN_ID}/maximo.csv`,
      `/exports/${f.RUN_ID}/register.xlsx`,
      `/exports/${f.RUN_ID}/register.csv`,
      `/exports/${f.RUN_ID}/queue.csv`,
      `/exports/${f.RUN_ID}/report.md`,
      `/exports/${f.RUN_ID}/trace.jsonl`,
    ]);
  });

  it('include queued values: the Maximo links carry include_queued, the others do not', async () => {
    setup();
    await userEvent.click(await screen.findByRole('radio', { name: /Also values that need a person/ }));
    const xlsx = await link('Maximo spec import: maximo_incl_unverified.xlsx');
    expect(xlsx).toHaveAttribute('href', `/exports/${f.RUN_ID}/maximo.xlsx?include_queued=true`);
    expect(xlsx).toHaveAttribute('download', 'maximo_incl_unverified.xlsx');
    expect(await link('Maximo spec import: maximo_incl_unverified.csv')).toHaveAttribute(
      'href',
      `/exports/${f.RUN_ID}/maximo.csv?include_queued=true`,
    );
    expect(await link('Register: register.csv')).toHaveAttribute('href', `/exports/${f.RUN_ID}/register.csv`);
  });

  it('the preview shows maximo.csv’s rows for the preview motor, as the API read them', async () => {
    const { previews } = setup();
    const table = await screen.findByRole('table');
    expect(await within(table).findByText('208-230/460')).toBeInTheDocument();
    const body = within(table).getAllByRole('row').slice(1);
    expect(
      body.map((r) =>
        within(r)
          .getAllByRole('cell')
          .map((c) => c.textContent),
      ),
    ).toEqual(
      rows.map((r) => [
        r.ASSETNUM,
        r.CLASSSTRUCTUREID,
        r.ASSETATTRID,
        r.ALNVALUE,
        r.NUMVALUE,
        r.MEASUREUNITID,
      ]),
    );
    expect(previews).toEqual([PREVIEW_MOTOR]);
  });

  it('?motor= picks another motor; one with no rows says so', async () => {
    setup('live', `/export?run=${f.RUN_ID}&motor=NOPE1`);
    expect(await screen.findByText(/No rows for/)).toHaveTextContent('No rows for NOPE1');
  });

  it('says how many values still wait in the queue', async () => {
    setup();
    expect(await screen.findByText(/2 items are still waiting in the review queue/)).toBeInTheDocument();
  });

  it('replay without that motor’s preview says so instead of claiming the file has no rows', async () => {
    const adapter = fakeAdapter('replay', { exportUrl: () => null, maximoPreview: async () => null });
    renderAt(adapter, '/export', `/export?run=${f.RUN_ID}`, <Export />);
    expect(await screen.findByText(/This replay holds the preview for one motor only/)).toBeInTheDocument();
    expect(screen.queryByText(/No rows for/)).toBeNull();
  });

  it('replay: the shipped export files, no full trace, and it says so', async () => {
    // the replay adapter's own export URLs; data from the fake (jsdom has no replay files to fetch)
    const adapter = fakeAdapter('replay', { exportUrl: createReplayAdapter('/replay/').exportUrl });
    renderAt(adapter, '/export', `/export?run=${f.RUN_ID}`, <Export />);
    expect(await screen.findByText(/the files as exported from the recorded run/)).toBeInTheDocument();
    expect(await link('Maximo spec import: maximo.xlsx')).toHaveAttribute(
      'href',
      `/replay/runs/${f.RUN_ID}/exports/maximo.xlsx`,
    );
    expect(screen.queryByRole('link', { name: /trace\.jsonl/ })).toBeNull();
    await userEvent.click(screen.getByRole('radio', { name: /Also values that need a person/ }));
    expect(await link('Maximo spec import: maximo_incl_unverified.csv')).toHaveAttribute(
      'href',
      `/replay/runs/${f.RUN_ID}/exports/maximo_incl_unverified.csv`,
    );
  });
});
