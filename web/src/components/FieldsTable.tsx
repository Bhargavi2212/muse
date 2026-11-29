// Sheet detail's fields table (02 §4.4, SheetDetail mockup): Field · Value · Page · State + marks. Every mark
// is stored: a fields column (state, from_image, judgement, page_check) or the register compare's own flag on
// that field (register_mismatch: its other_value is the register's value). Clicking a field shows its page.
import type { FieldOut, FlagOut } from '../data/types';
import { FIELD_LABEL, capitalise, fieldLabel } from '../lib/fields';
import { valueWithUnit } from '../lib/format';

const ORDER = Object.keys(FIELD_LABEL); // TRD §2.3 order

export interface Mark {
  text: string;
  style: string;
}

const STATE: Record<string, Mark> = {
  accepted: { text: '✓ accepted', style: 'bg-accepted-bg text-accepted' },
  flagged: { text: '⚠ in the queue', style: 'bg-queued-bg text-queued' },
  blank: { text: '— blank', style: 'bg-ground text-muted' },
};

/** The state chip plus one mark per stored property of the field (and its register flags, never re-compared). */
export function marks(f: FieldOut, flags: FlagOut[] = []): Mark[] {
  const out: Mark[] = [STATE[f.state] ?? { text: f.state, style: 'bg-ground text-muted' }];
  if (f.from_image) out.push({ text: '🖼 from image', style: 'bg-image-bg text-image' });
  if (f.judgement) out.push({ text: '⚖ judgement', style: 'bg-judgement-bg text-judgement' });
  if (f.page_check === false)
    out.push({ text: `not found on p${f.page}`, style: 'bg-register-bg text-danger' });
  for (const r of flags.filter((x) => x.field === f.field && x.type === 'register_mismatch')) {
    const open = r.status === 'open';
    const tail = open ? '' : r.status === 'info' ? ' (note)' : ' (reviewed)';
    out.push({
      text: `register: ${r.other_value || '(blank)'}${tail}`,
      style: open ? 'bg-register-bg text-danger' : 'bg-ground text-muted',
    });
  }
  return out;
}

export function sortFields(fields: FieldOut[]): FieldOut[] {
  const at = (name: string) => (ORDER.includes(name) ? ORDER.indexOf(name) : ORDER.length);
  return [...fields].sort((a, b) => at(a.field) - at(b.field));
}

export function FieldsTable(props: {
  fields: FieldOut[];
  flags: FlagOut[];
  selected: string | null;
  onSelect: (field: string) => void;
}) {
  const th =
    'border-b border-border px-2.5 py-2 text-left text-xs font-semibold tracking-[0.04em] text-muted-2 uppercase';
  const td = 'border-b border-hover px-2.5 py-[7px] align-top text-[13px]';
  return (
    <div className="overflow-hidden rounded-[10px] border border-border bg-surface">
      <h2 className="m-0 border-b border-border px-3.5 py-3 text-[15px] font-bold">Fields</h2>
      <div className="overflow-x-auto">
        <table className="w-full border-collapse">
          <thead>
            <tr>
              <th className={th}>Field</th>
              <th className={th}>Value</th>
              <th className={th}>Page</th>
              <th className={th}>State</th>
            </tr>
          </thead>
          <tbody>
            {sortFields(props.fields).map((f) => {
              const norm = valueWithUnit(f.value_norm, f.unit);
              const pressed = props.selected === f.field;
              return (
                <tr key={f.field} className={pressed ? 'bg-selected' : 'hover:bg-row-hover'}>
                  <td className={td}>
                    <button
                      type="button"
                      aria-pressed={pressed}
                      disabled={f.page <= 0}
                      onClick={() => props.onSelect(f.field)}
                      className="cursor-pointer border-0 bg-transparent p-0 text-left text-[13px] text-accent underline-offset-2 hover:underline disabled:cursor-default disabled:text-ink disabled:no-underline"
                    >
                      {capitalise(fieldLabel(f.field))}
                    </button>
                  </td>
                  <td className={`${td} mono font-semibold`}>
                    {f.value_raw || '—'}
                    {/* enclosure's value_norm is its family (normalise), not a second reading: not shown */}
                    {f.value_raw && f.field !== 'enclosure' && norm !== f.value_raw && (
                      <div className="font-normal text-muted">{norm}</div>
                    )}
                  </td>
                  <td className={`${td} mono`}>{f.page > 0 ? f.page : '—'}</td>
                  <td className={td}>
                    <span className="flex flex-wrap gap-1">
                      {marks(f, props.flags).map((m) => (
                        <span
                          key={m.text}
                          className={`rounded-[5px] px-[7px] py-0.5 text-[11.5px] font-semibold whitespace-nowrap ${m.style}`}
                        >
                          {m.text}
                        </span>
                      ))}
                    </span>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
