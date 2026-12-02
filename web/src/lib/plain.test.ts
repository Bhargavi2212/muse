// PHASE-4-plain-language: the spec's sentences, filled only from the item, the run or the recorded calls.
import { describe, expect, it } from 'vitest';

import type { QueueItem } from '../data/types';
import * as f from '../test/fixtures';
import { openingIndex } from '../screens/ReviewQueue';
import {
  cardHeadline,
  checkSentence,
  monthDay,
  pagesPhrase,
  runName,
  sheetSteps,
  whyItMatters,
} from './plain';

const base = f.queue.groups[0]!.causes[0]!.items[0]!;
const item = (over: Partial<QueueItem>): QueueItem => ({ ...base, ...over });
const meanings = [
  { code: 'XPFC', family: 'TEFC', explosion_proof: true },
  { code: 'TEFC', family: 'TEFC', explosion_proof: false },
];

describe('plain words', () => {
  it('names runs by brand and date, never by id', () => {
    expect(monthDay('2026-11-29T14:33:39.793+00:00')).toBe('Nov 29');
    expect(runName({ id: 'full-42060e7', corpus: 'baldor', started_at: '2026-11-29T14:33:39Z' })).toBe(
      'the full run (Nov 29)',
    );
    expect(runName({ id: 'xvendor-6971416', corpus: 'xvendor', started_at: '2026-12-01T11:00:00Z' })).toBe(
      'the other-brands run (Dec 1)',
    );
  });

  it('writes the card top line per type (§3), the CCPX18346T line word for word', () => {
    const ccpx = item({
      type: 'contradiction',
      field: 'enclosure',
      chosen_value: 'XPFC',
      chosen_pages: [2],
      other_value: 'TEFC',
      other_pages: [6, 8],
      meanings,
    });
    expect(cardHeadline(ccpx)).toBe(
      'Page 2 says XPFC (explosion-proof). Pages 6 and 8 say TEFC (not explosion-proof).',
    );
    expect(
      cardHeadline(
        item({ type: 'register_mismatch', field: 'power_factor_pct', chosen_value: '90', other_value: '96' }),
      ),
    ).toBe('The sheet says 90. Your records say 96.');
    const fail = item({
      type: 'check_fail',
      field: 'rated_power_hp',
      checks: [
        {
          check: 'power_balance',
          result: 'FAIL',
          detail: '1 HP = 746 W out vs 115 V*7 A*PF 0.8*eff 0.97 = 627 W (ratio 1.19, expected 0.88-1.12)',
        },
      ],
    });
    expect(cardHeadline(fail)).toBe(
      "These ratings can't all be true: 1 HP needs about 746 W, but the volts × amps × efficiency here give 627 W.",
    );
    expect(pagesPhrase([2, 3, 5]).text).toBe('Pages 2, 3 and 5');
    // no value on the sheet: never "The sheet says ." (review U10)
    expect(
      cardHeadline(
        item({ type: 'register_mismatch', field: 'insulation_class', chosen_value: '', other_value: 'F' }),
      ),
    ).toBe('Your records say F.');
    // the card's own field failed its own check: not headed with the power sentence (review U10)
    const eff = item({
      type: 'check_fail',
      field: 'efficiency_full_load_pct',
      checks: [
        { check: 'efficiency_range', result: 'FAIL', detail: '30% (expected 50-99%)' },
        { check: 'power_balance', result: 'FAIL', detail: '1 HP = 746 W out vs x = 300 W (ratio 2.5)' },
      ],
    });
    expect(cardHeadline(eff)).toBe('Efficiency 30 % is outside what a motor can have (50-99%).');
  });

  it('says each failed check in plain words, numbers from the check (Bhargavi, Dec 1)', () => {
    const c = (check: string, detail: string) => checkSentence({ check, detail });
    expect(c('current_falls_as_voltage_rises', '208 V -> 4.2 A, 230 V -> 4.4 A, 460 V -> 2.2 A')).toBe(
      'At a higher voltage the motor should draw less current, but here 230 V draws 4.4 A and 208 V draws 4.2 A.',
    );
    expect(c('rated_speed_vs_synchronous', '1850 rpm does not fit 4 poles at 60 Hz (synchronous 1800)')).toBe(
      "A 4-pole motor on 60 Hz can't run faster than 1,800 rpm, but the sheet says 1,850.",
    );
    // far below synchronous speed the "can't run faster" sentence would be untrue: the general one
    expect(c('rated_speed_vs_synchronous', '900 rpm does not fit 4 poles at 60 Hz (synchronous 1800)')).toBe(
      "These ratings can't all be true: 900 rpm does not fit 4 poles at 60 Hz (synchronous 1800).",
    );
    expect(c('frequency_value', '120 Hz (expected 50 or 60)')).toBe(
      "120 Hz isn't a standard supply frequency (50 or 60 Hz).",
    );
    expect(c('service_factor_value', '1.6 (expected 1.0-1.5)')).toBe(
      'Service factor 1.6 is outside what a motor can have (1.0-1.5).',
    );
    expect(
      c(
        'power_balance',
        '2 HP = 1491 W out vs 115 V*20 A*PF 0.79*eff 0.687 = 1248 W (ratio 1.19, expected 0.88-1.12)',
      ),
    ).toBe(
      "These ratings can't all be true: 2 HP needs about 1,491 W, but the volts × amps × efficiency here give 1,248 W.",
    );
    expect(c('something_else', 'odd result')).toBe("These ratings can't all be true: odd result.");
    expect(c('current_falls_as_voltage_rises', '460 V -> 140 A, 460 V -> 150 A')).toBe(
      "These ratings can't all be true: 460 V draws 140 A and 460 V draws 150 A.",
    );
  });

  it('says why it matters only where the field has a reason (§3)', () => {
    expect(whyItMatters('enclosure')).toBe(
      'Explosion-proof matters if this motor goes into a hazardous area.',
    );
    expect(whyItMatters('frame')).toBe('This decides which replacement motor or spare part fits.');
    expect(whyItMatters('phase')).toBeNull();
  });

  it('opens the queue on CCPX18346T when no item is chosen (§2)', () => {
    const items = [item({ key: 'a', catalog: 'X1' }), item({ key: 'b', catalog: 'CCPX18346T' })];
    expect(openingIndex(items)).toBe(1);
    expect(openingIndex([items[0]!])).toBe(0);
  });

  it('turns the recorded calls into the sheet steps (§4)', () => {
    const steps = sheetSteps({
      sheet: { pages: 7 },
      tool_calls: [
        { tool: 'get_page_image', args: { page: '4' }, result: null },
        {
          tool: 'run_physics_check',
          args: {},
          result: [
            { check: 'power_balance', result: 'FAIL' },
            { check: 'efficiency_range', result: 'PASS' },
          ],
        },
      ],
      fields: [{ value_raw: '3' }, { value_raw: '' }],
      flags: [{ status: 'open' }, { status: 'info' }],
    });
    expect(steps).toEqual([
      'Read the 7-page datasheet.',
      "1 check failed: the numbers don't add up for power",
      'Looked at page 4 as an image, because the text there was unclear.',
      'Result: 1 ratings read, 1 need a person.',
    ]);
  });
});
