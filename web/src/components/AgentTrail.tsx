// The agent trail (02 §4.2, TRD §3 chip text, plan D7): Ember's tool calls in the order it made them, then
// one chip per queued flag, then the info flags grouped with a count. Colours: the LiveRun mockup's chips.
import type { TrailChip } from '../data/types';
import { fieldLabel } from '../lib/fields';

const STYLE = {
  check: 'bg-accepted-bg text-accepted border-accepted-border',
  review: 'bg-judgement-bg text-judgement border-judgement-border',
  page: 'bg-image-bg text-image border-image-border',
  flag: 'bg-queued-bg text-queued border-queued-border',
  judge: 'bg-judgement-bg text-judgement border-judgement-border',
  info: 'bg-ground text-muted border-border',
} as const;

const TYPE_LABEL: Record<string, string> = {
  contradiction: 'disagrees with itself',
  register_mismatch: 'disagrees with your records',
  check_fail: "numbers don't add up",
}; // PHASE-4-plain-language word table

const INFO: Record<string, { icon: string; label: string; style: keyof typeof STYLE }> = {
  judgement: { icon: '⚖', label: 'judgement', style: 'judge' },
  image_read: { icon: '🖼', label: 'image', style: 'page' },
  expected_variation: { icon: '≈', label: 'expected variation', style: 'info' },
  filtered: { icon: 'ⓘ', label: 'filtered', style: 'info' },
  'register info': { icon: 'ⓘ', label: 'records, info only', style: 'info' },
};

/** Text and colour of one chip. */
export function chipView(chip: TrailChip): { text: string; style: string } {
  if (chip.kind === 'tool') {
    const note = chip.label;
    if (note.startsWith('check:')) {
      const style = note.includes('all pass') ? 'check' : note.includes('FAIL') ? 'flag' : 'review';
      return { text: note, style: STYLE[style] };
    }
    return { text: note, style: STYLE.page }; // page N, search '…' → N lines
  }
  if (chip.kind === 'queued') {
    const type = TYPE_LABEL[chip.type ?? ''] ?? chip.type ?? 'flag';
    return { text: `⚠ ${type} · ${fieldLabel(chip.field ?? '')}`, style: STYLE.flag };
  }
  const info = INFO[chip.type ?? ''] ?? { icon: 'ⓘ', label: chip.label, style: 'info' as const };
  return {
    text: `${info.icon} ${info.label} ×${chip.count}`,
    style: STYLE[info.style],
  };
}

export function AgentTrail({ trail }: { trail: TrailChip[] }) {
  return (
    <span className="inline-flex gap-1 whitespace-nowrap">
      {trail.map((chip, i) => {
        const { text, style } = chipView(chip);
        return (
          <span
            key={i}
            className={`mono inline-flex items-center rounded-[5px] border px-2 py-[3px] text-[11.5px] ${style}`}
          >
            {text}
          </span>
        );
      })}
    </span>
  );
}
