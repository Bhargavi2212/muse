// The 15 fields (TRD §2.3) in plain words, and the Review queue's field filter chips (ReviewQueue mockup:
// All · Enclosure · Efficiency / PF · Insulation …).

export const FIELD_LABEL: Record<string, string> = {
  catalog_number: 'catalog number',
  rated_power_hp: 'rated power',
  voltage_v: 'voltage',
  frequency_hz: 'frequency',
  full_load_current_a: 'full-load current',
  rated_speed_rpm: 'rated speed',
  number_of_poles: 'poles',
  frame: 'frame',
  enclosure: 'enclosure',
  efficiency_full_load_pct: 'efficiency',
  insulation_class: 'insulation',
  service_factor: 'service factor',
  power_factor_pct: 'power factor',
  phase: 'phase',
  nema_design_code: 'NEMA design',
};

export function fieldLabel(field: string): string {
  return FIELD_LABEL[field] ?? field;
}

/** Filter chips, in order; a chip lists the fields it shows ("All": every field). */
export const FIELD_GROUPS: { label: string; fields: string[] | null }[] = [
  { label: 'All', fields: null },
  { label: 'Enclosure', fields: ['enclosure'] },
  { label: 'Efficiency / PF', fields: ['efficiency_full_load_pct', 'power_factor_pct'] },
  { label: 'Insulation', fields: ['insulation_class'] },
  { label: 'Speed / poles', fields: ['rated_speed_rpm', 'number_of_poles'] },
  {
    label: 'Power / volts / amps',
    fields: ['rated_power_hp', 'voltage_v', 'full_load_current_a', 'frequency_hz'],
  },
  {
    label: 'Other',
    fields: ['catalog_number', 'frame', 'service_factor', 'phase', 'nema_design_code'],
  },
];

/** How the queue groups types (ReviewQueue mockup headings). */
export const TYPE_HEADING: Record<string, string> = {
  contradiction: 'The sheet disagrees with itself',
  register_mismatch: 'The sheet disagrees with your records',
  check_fail: "The numbers don't add up",
}; // PHASE-4-plain-language word table

/** The item header's type word (ReviewQueue mockup: "Contradiction · 1 of 10"). */
export const TYPE_NAME: Record<string, string> = {
  contradiction: 'The sheet disagrees with itself',
  register_mismatch: 'The sheet disagrees with your records',
  check_fail: "The numbers don't add up",
};

export function capitalise(text: string): string {
  return text ? text[0]!.toUpperCase() + text.slice(1) : text;
}

export const TYPE_BADGE: Record<string, string> = {
  contradiction: 'The sheet disagrees with itself',
  register_mismatch: 'The sheet disagrees with your records',
  check_fail: "The numbers don't add up",
};
