// Replay smoke (plan U11): every route opens with no console errors, the queue's keyboard path works and
// stays read-only, and axe finds no serious or critical accessibility violations.
import AxeBuilder from '@axe-core/playwright';
import { expect, type Page, test } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';

const FIXTURE = join(import.meta.dirname, 'fixture', 'replay');
// two recorded runs (U6b, TRD §6): the default (full) run and a values-only one
const index = JSON.parse(readFileSync(join(FIXTURE, 'index.json'), 'utf-8')) as {
  default: string;
  runs: { id: string; sheet_ids: number[] }[];
};
const other = index.runs.find((r) => r.id !== index.default)!;
const run = JSON.parse(readFileSync(join(FIXTURE, 'runs', index.default, 'run.json'), 'utf-8')) as {
  id: string;
  replay: { pages: Record<string, number[]> };
};
const demoSheet = Object.keys(run.replay.pages)[0]!;
const TYPES: Record<string, string> = {
  '.json': 'application/json',
  '.png': 'image/png',
  '.csv': 'text/csv',
};

/** Serve /replay/* from the fixture; record console errors and failed requests. */
async function open(page: Page, hash: string): Promise<string[]> {
  const errors: string[] = [];
  page.on('console', (m) => {
    if (m.type() === 'error') errors.push(m.text());
  });
  page.on('pageerror', (e) => errors.push(String(e)));
  await page.route('**/muse/replay/**', async (route) => {
    const path = decodeURIComponent(new URL(route.request().url()).pathname.replace(/^\/muse\/replay\//, ''));
    try {
      const body = readFileSync(join(FIXTURE, path));
      const ext = path.slice(path.lastIndexOf('.'));
      await route.fulfill({ body, contentType: TYPES[ext] ?? 'application/octet-stream' });
    } catch {
      errors.push(`404 ${path}`);
      await route.fulfill({ status: 404, body: '' });
    }
  });
  await page.goto(`./#${hash}`); // relative to baseURL: the site lives under /muse/ as on Pages
  return errors;
}

async function axe(page: Page) {
  const result = await new AxeBuilder({ page }).analyze();
  return result.violations
    .filter((v) => v.impact === 'serious' || v.impact === 'critical')
    .map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`);
}

const ROUTES: [string, string, RegExp][] = [
  ['live run', `/run/${run.id}`, /Baldor motors/],
  ['review queue', `/queue?run=${run.id}`, /Needs a person/],
  ['sheet detail', `/sheet/${demoSheet}`, /What Ember did/],
  ['export', `/export?run=${run.id}`, /Export/],
  ['start', '/start', /Start a run/],
];

for (const [name, hash, heading] of ROUTES) {
  test(`${name} opens with no console errors and no serious axe violations`, async ({ page }) => {
    const errors = await open(page, hash);
    await expect(page.getByText(heading).first()).toBeVisible();
    await expect(page.getByText('Replay of a real run', { exact: false })).toBeVisible();
    await page.waitForLoadState('networkidle');
    expect(errors).toEqual([]);
    expect(await axe(page)).toEqual([]);
    // the third-party notice is in the footer of every screen (eval/NOTICE.md)
    await expect(page.getByRole('contentinfo')).toContainText('ABB Motors and Mechanical Inc.');
  });
}

test('the queue: J moves to the next item and K back; A changes nothing (read-only)', async ({ page }) => {
  const errors = await open(page, `/queue?run=${run.id}`);
  await expect(page.getByText('Replay: read-only')).toBeVisible();
  await expect(page.getByRole('button', { name: /Accept Ember/ })).toBeDisabled();
  const heading = page.getByRole('heading', { level: 1 });
  await expect(heading).not.toBeEmpty();
  const first = (await heading.textContent()) ?? '';
  await page.keyboard.press('j');
  await expect(heading).not.toHaveText(first);
  await page.keyboard.press('k');
  await expect(heading).toHaveText(first);
  const count = page.getByText(/\d+ open/).first();
  const before = (await count.textContent()) ?? '';
  await page.keyboard.press('a');
  await expect(count).toHaveText(before);
  expect(errors).toEqual([]);
});

test('a sheet without renders shows the printed line and the vendor PDF link (03 §5)', async ({ page }) => {
  const errors = await open(page, `/queue?run=${run.id}&item=6`); // BBB2 rated speed: no renders, its printed line
  await expect(page.getByText('5 HP 1750 RPM')).toBeVisible();
  await expect(
    page
      .getByRole('link', { name: 'Open the vendor PDF' })
      .or(page.getByText(/No page render/))
      .first(),
  ).toBeVisible();
  await page.goto('./#/sheet/2');
  await expect(page.getByText('What Ember did')).toBeVisible();
  await page.waitForLoadState('networkidle');
  expect(errors).toEqual([]);
  expect(await axe(page)).toEqual([]);
});

test('the replay plays: rows arrive in the Live run table', async ({ page }) => {
  const errors = await open(page, `/run/${run.id}`);
  await expect(page.getByText('AAA1').first()).toBeVisible({ timeout: 15_000 });
  expect(errors).toEqual([]);
});

test('the run switch opens the other recorded run; a deep link opens its sheet (U6b)', async ({ page }) => {
  const errors = await open(page, `/run/${run.id}`);
  await expect(page.getByText('AAA1').first()).toBeVisible({ timeout: 15_000 });
  await page.getByRole('combobox', { name: 'Run' }).selectOption(other.id);
  await expect(page).toHaveURL(new RegExp(`#/run/${other.id}$`));
  await expect(page.getByText('ZZZ9').first()).toBeVisible({ timeout: 15_000 }); // only in the other run
  await page.goto(`./#/sheet/${other.sheet_ids.at(-1)}?run=${other.id}`);
  await expect(page.getByText('What Ember did')).toBeVisible();
  await expect(page.getByRole('combobox', { name: 'Run' })).toHaveValue(other.id);
  await page.waitForLoadState('networkidle');
  expect(errors).toEqual([]);
  expect(await axe(page)).toEqual([]);
});
