// Sheet page values (Bhargavi, Dec 1): each value once; a rating printed per frequency is labelled with it.
import { describe, expect, it } from 'vitest';

import { plainValue } from '../components/FieldsTable';

const v = (field: string, value_raw: string, unit = '') => ({ field, value_raw, unit });

describe('plainValue', () => {
  it('labels each "//" rating with its frequency, and shows a single value once with its unit', () => {
    expect(plainValue(v('voltage_v', '230/460//190/380', 'V'), '60//50')).toBe(
      '230/460 V (60 Hz) · 190/380 V (50 Hz)',
    );
    expect(plainValue(v('rated_power_hp', '3//2', 'HP'), '60//50')).toBe('3 HP (60 Hz) · 2 HP (50 Hz)');
    expect(plainValue(v('frequency_hz', '60//50', 'Hz'), '60//50')).toBe('60 Hz · 50 Hz');
    expect(plainValue(v('rated_speed_rpm', '1755//1465', 'rpm'), '60')).toBe('1755 rpm · 1465 rpm'); // no pairing
    expect(plainValue(v('efficiency_full_load_pct', '89.5', '%'), '60')).toBe('89.5%');
    expect(plainValue(v('enclosure', 'XPFC'), '')).toBe('XPFC');
    expect(plainValue(v('service_factor', '1.00'), '')).toBe('1.00');
    expect(plainValue(v('frame', ''), '')).toBe('—');
    // values printed with their unit keep it once (real sheets: "1780 rpm", "75.5 %", "15hp", "208-230/460 VAC")
    expect(plainValue(v('rated_speed_rpm', '1780 rpm', 'rpm'), '60')).toBe('1780 rpm');
    expect(plainValue(v('efficiency_full_load_pct', '75.5 %', '%'), '')).toBe('75.5 %');
    expect(plainValue(v('rated_power_hp', '15hp', 'HP'), '')).toBe('15hp');
    expect(plainValue(v('voltage_v', '208-230/460 VAC', 'V'), '')).toBe('208-230/460 VAC');
    expect(plainValue(v('rated_power_hp', '.75 HP//0.5', 'HP'), '60//50')).toBe(
      '.75 HP (60 Hz) · 0.5 HP (50 Hz)',
    );
  });
});
