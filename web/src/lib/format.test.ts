import { describe, expect, it } from 'vitest';

import { count, day, duration, money, percent, valueWithUnit } from './format';

describe('format', () => {
  it('money keeps small costs readable', () => {
    expect(money(4.4158)).toBe('$4.42');
    expect(money(0.0198)).toBe('$0.0198');
    expect(money(0.00129)).toBe('$0.00129');
    expect(money(5.2725, 2)).toBe('$5.27');
    expect(money(0)).toBe('$0.00');
  });

  it('counts, durations, shares, days', () => {
    expect(count(19655)).toBe('19,655');
    expect(duration(4.25)).toBe('4.3 s');
    expect(duration(1299.4)).toBe('21 min 39 s');
    expect(duration(119.6)).toBe('2 min 0 s');
    expect(duration(59.97)).toBe('1 min 0 s');
    expect(percent(0.545)).toBe('55%');
    expect(day('2026-11-29T14:56:04.571+00:00')).toBe('2026-11-29');
  });

  it('values always show their unit; blank is a dash', () => {
    expect(valueWithUnit('230/460', 'V')).toBe('230/460 V');
    expect(valueWithUnit('91.7', '%')).toBe('91.7%');
    expect(valueWithUnit('TEFC', '')).toBe('TEFC');
    expect(valueWithUnit('', 'V')).toBe('—');
  });
});
