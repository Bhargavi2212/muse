// Replay smoke (plan U11): every route opens with no console errors, the queue's keyboard path works and
// stays read-only, and axe finds no serious or critical accessibility violations.
import AxeBuilder from '@axe-core/playwright';
import { expect, type Page, test } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';

const FIXTURE = join(import.meta.dirname, 'fixture', 'replay');
const EVIDENCE = join(import.meta.dirname, '..', 'public', 'replay', 'evidence.json');
// two recorded runs (U6b, TRD §6): the default (full) run and a values-only one
const index = JSON.parse(readFileSync(join(FIXTURE, 'index.json'), 'utf-8')) as {
  default: string;
  runs: { id: string; sheet_ids: number[] }[];
};
const other = index.runs.find((r) => r.id !== index.default)!;
const run = JSON.parse(readFileSync(join(FIXTURE, 'runs', index.default, 'run.json'), 'utf-8')) as {
  id: string;
  prompt_version: string;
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
      // evidence.json is the committed one (not part of a run export)
      const body = readFileSync(path === 'evidence.json' ? EVIDENCE : join(FIXTURE, path));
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
  ['live run', `/run/${run.id}`, /Datasheets read/],
  ['review queue', `/queue?run=${run.id}`, /Needs a person/],
  ['sheet detail', `/sheet/${demoSheet}`, /What Ember did/],
  ['export', `/export?run=${run.id}`, /Export/],
  ['evidence', '/evidence', /How we know it/],
  ['start', '/start', /Start a run/],
];

for (const [name, hash, heading] of ROUTES) {
  test(`${name} opens with no console errors and no serious axe violations`, async ({ page }) => {
    const errors = await open(page, hash);
    await expect(page.getByText(heading).first()).toBeVisible();
    await expect(page.getByText('Recording of a real run', { exact: false }).first()).toBeVisible();
    await page.waitForLoadState('networkidle');
    expect(errors).toEqual([]);
    expect(await axe(page)).toEqual([]);
    // the third-party notice is in the footer of every screen (eval/NOTICE.md)
    await expect(page.getByRole('contentinfo')).toContainText('ABB Motors and Mechanical Inc.');
  });
}

test('the queue: J moves to the next item and K back; A changes nothing (read-only)', async ({ page }) => {
  const errors = await open(page, `/queue?run=${run.id}`);
  await expect(page.getByText('This is a recording of a real run. Buttons are off.')).toBeVisible();
  await expect(page.getByRole('button', { name: /^Keep / })).toBeDisabled();
  const heading = page.getByRole('heading', { level: 1 });
  await expect(heading).not.toBeEmpty();
  const first = (await heading.textContent()) ?? '';
  await page.keyboard.press('j');
  await expect(heading).not.toHaveText(first);
  await page.keyboard.press('k');
  await expect(heading).toHaveText(first);
  const count = page.getByText(/^Needs a person · [\d,]+$/).first();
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
      .or(page.getByText(/No page image/))
      .first(),
  ).toBeVisible();
  await page.goto('./#/sheet/2');
  await expect(page.getByText('What Ember did').first()).toBeVisible();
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
  await expect(page.getByText('What Ember did').first()).toBeVisible();
  await expect(page.getByRole('combobox', { name: 'Run' })).toHaveValue(other.id);
  await page.waitForLoadState('networkidle');
  expect(errors).toEqual([]);
  expect(await axe(page)).toEqual([]);
});

// PHASE-4-plain-language "Done when": on the five screens, no run id, prompt version, token count or tool
// name is visible outside "Show technical details" (closed <details> content isn't rendered, so innerText
// leaves it out).
const FORBIDDEN = [
  run.id,
  run.prompt_version,
  /\btok\b/,
  /\btokens?\b/,
  /\bReplay\b/,
  'run_physics_check',
  'search_document',
  'get_page_image',
];
const PLAIN_SCREENS: [string, string, RegExp][] = [
  ['live run', `/run/${run.id}`, /Datasheets read/],
  ['review queue', `/queue?run=${run.id}`, /Needs a person/],
  ['sheet detail', `/sheet/${demoSheet}?run=${run.id}`, /What Ember did/],
  ['export', `/export?run=${run.id}`, /Export/],
  ['evidence', '/evidence', /How we know it/],
];
for (const [name, hash, heading] of PLAIN_SCREENS) {
  test(`${name}: no technical names outside "Show technical details"`, async ({ page }) => {
    await open(page, hash);
    await expect(page.getByText(heading).first()).toBeVisible();
    await page.waitForLoadState('networkidle');
    const text = await page.locator('body').innerText();
    for (const word of FORBIDDEN)
      expect(typeof word === 'string' ? text.includes(word) : word.test(text), String(word)).toBe(false);
  });
}

for (const width of [390, 1024, 1440]) {
  test(`the queue card is on screen at ${width} px, with the list a drawer when narrow`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    const errors = await open(page, `/queue?run=${run.id}`);
    const card = page.getByRole('article', { name: 'Card' });
    await expect(card).toBeInViewport({ ratio: 0.2 });
    const box = (await card.boundingBox())!;
    expect(box.x).toBeGreaterThanOrEqual(0);
    expect(box.x + box.width).toBeLessThanOrEqual(width + 1); // never pushed off to the side or below a list
    if (width < 768) {
      await page.getByRole('button', { name: /Show the list/ }).click();
      await expect(page.getByRole('complementary', { name: 'Queue' })).toBeVisible();
    }
    await page.screenshot({ path: `test-results/queue-${width}.png`, fullPage: false });
    expect(errors).toEqual([]);
  });
}

// U12 (docs/phases/PHASE-4-demo-start.md): the public link opens on Start; "Watch the recorded run" plays
// from sheet 1; the end banner leads to the queue; Start → Live → Queue → Sheet → Export by clicks alone.
for (const width of [390, 1440]) {
  test(`the walk from the root by clicks alone at ${width} px, with nothing that can spend`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 900 });
    const errors = await open(page, '/');
    await expect(page.getByRole('heading', { name: 'Start a run' })).toBeVisible();
    await expect(page.getByRole('button', { name: /Start full run|Start trial|^Start$/ })).toHaveCount(0);
    await page.getByRole('button', { name: 'Watch the recorded run' }).click();
    await expect(page).toHaveURL(new RegExp(`#/run/${run.id}$`));
    await expect(page.getByText('AAA1').first()).toBeVisible({ timeout: 15_000 }); // playing from sheet 1
    const skip = page.getByRole('button', { name: 'Skip to the end' });
    if (await skip.isVisible()) await skip.click();
    const done = page.getByRole('region', { name: 'Done' });
    await expect(done).toBeVisible({ timeout: 15_000 });
    await done.getByRole('link', { name: 'See them →' }).click();
    await expect(page.getByRole('article', { name: 'Card' })).toBeVisible();
    await page.getByRole('link', { name: 'What Ember did on this sheet →' }).click();
    await expect(page.getByText('What Ember did').first()).toBeVisible();
    await page.getByRole('link', { name: 'Export', exact: true }).click();
    await expect(page.getByRole('heading', { name: /Export/ }).first()).toBeVisible();
    await page.waitForLoadState('networkidle');
    expect(errors).toEqual([]);
  });
}

test('deep links keep working; only the root changed', async ({ page }) => {
  const errors = await open(page, `/queue?run=${run.id}`);
  await expect(page.getByRole('article', { name: 'Card' })).toBeVisible();
  await page.goto('./#/evidence');
  await expect(page.getByRole('heading', { name: /How we know it/ })).toBeVisible();
  expect(errors).toEqual([]);
});

for (const [width, height] of [
  [1440, 900],
  [390, 844],
]) {
  test(`"Watch the recorded run" is on screen without scrolling at ${width}×${height}`, async ({ page }) => {
    await page.setViewportSize({ width: width!, height: height! });
    await open(page, '/');
    await expect(page.getByRole('button', { name: 'Watch the recorded run' })).toBeInViewport({ ratio: 1 });
  });
}

for (const [width, height] of [
  [1440, 900],
  [390, 844],
]) {
  test(`after "Watch the recorded run" the sheets show above the fold at ${width}×${height}, also once done`, async ({
    page,
  }) => {
    await page.setViewportSize({ width: width!, height: height! });
    const errors = await open(page, '/');
    await page.getByRole('button', { name: 'Watch the recorded run' }).click();
    await expect(page.getByRole('region', { name: 'Run numbers' })).toBeInViewport();
    const firstRow = page.getByRole('row').nth(1); // the newest sheet, under the table header
    await expect(firstRow).toBeVisible({ timeout: 15_000 });
    await expect(firstRow).toBeInViewport();
    await expect(page.getByRole('region', { name: 'What this is' })).toHaveCount(0); // the intro is on Start only
    await expect(page.getByRole('region', { name: 'Done' })).toBeVisible({ timeout: 15_000 });
    await expect(firstRow).toBeInViewport(); // the end banner doesn't push the sheets below the fold
    expect(errors).toEqual([]);
  });
}
