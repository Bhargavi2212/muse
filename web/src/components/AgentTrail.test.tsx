import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import type { TrailChip } from '../data/types';
import { AgentTrail, chipView } from './AgentTrail';

const tool = (label: string): TrailChip => ({ kind: 'tool', label, type: null, field: null, count: 1 });

describe('AgentTrail chips (TRD §3 text, plan D7, LiveRun mockup colours)', () => {
  it('colours the check by its result: all pass green, a FAIL amber, a REVIEW violet', () => {
    expect(chipView(tool('check: all pass')).style).toContain('text-accepted');
    expect(chipView(tool('check: 1 not passed [power_balance:FAIL]')).style).toContain('text-queued');
    expect(chipView(tool('check: 1 not passed [rated_speed_vs_synchronous:REVIEW]')).style).toContain(
      'text-judgement',
    );
    expect(chipView(tool('page 4')).style).toContain('text-image');
    expect(chipView(tool("search 'FLA' → 3 lines")).text).toBe("search 'FLA' → 3 lines");
  });

  it('one chip per queued flag; info grouped with its count, unknown types fall back plainly', () => {
    const queued: TrailChip = {
      kind: 'queued',
      label: '',
      type: 'check_fail',
      field: 'rated_power_hp',
      count: 1,
    };
    expect(chipView(queued)).toMatchObject({ text: "⚠ numbers don't add up · rated power" });
    const info = (type: string, count: number): TrailChip => ({
      kind: 'info',
      label: type,
      type,
      field: null,
      count,
    });
    expect(chipView(info('judgement', 1)).text).toBe('⚖ judgement ×1');
    expect(chipView(info('image_read', 7)).text).toBe('🖼 image ×7');
    expect(chipView(info('expected_variation', 3)).text).toBe('≈ expected variation ×3');
    expect(chipView(info('filtered', 1)).text).toBe('ⓘ filtered ×1');
    expect(chipView(info('register info', 2)).text).toBe('ⓘ records, info only ×2');
    expect(chipView(info('something_new', 1)).text).toBe('ⓘ something_new ×1');
  });

  it('renders the chips in order', () => {
    render(<AgentTrail trail={[tool('page 2'), tool('check: all pass')]} />);
    expect(screen.getAllByText(/page 2|check: all pass/).map((e) => e.textContent)).toEqual([
      'page 2',
      'check: all pass',
    ]);
  });
});
