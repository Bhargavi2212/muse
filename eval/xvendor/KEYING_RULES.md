# Cross-vendor key writing rules (ground truth for an evaluation)

You are writing answer keys for motor datasheets. Another system will later be scored against your keys, so accuracy matters more than speed. Read the PDF yourself (Read tool with the `pages` parameter; at most 20 pages per call). Do NOT use the web, any other key folder, or any file except the PDFs and jobs.json.

For each sheet assigned to you, write ONE file `<OUT>/<layout>__<code>.json`:

```json
{"code": "...", "layout": "...", "brand": "...",
 "fields": {"<field>": {"value": "...", "not_printed": false, "page": 2, "note": ""}, ...}}
```

All 15 fields must be present:
catalog_number, rated_power_hp, voltage_v, frequency_hz, full_load_current_a, rated_speed_rpm, number_of_poles, frame, enclosure, efficiency_full_load_pct, insulation_class, service_factor, power_factor_pct, phase, nema_design_code

Rules:
1. Copy each value exactly as printed on the sheet, including the unit if printed next to it (e.g. "460 V", "1755 rpm", "91.0 %").
2. Several rated values (e.g. 230/460 V, two speeds, 50/60 Hz) → all of them, separated by " ; " (e.g. "230 ; 460").
3. Give the NAMEPLATE / rated value. If a performance or load table also shows the value at other loads, use the full-load / rated one.
4. rated_speed_rpm = rated full-load speed (e.g. 1755), never the synchronous speed (1800), unless only the synchronous speed is printed — then leave value "" with not_printed true and say so in note.
5. full_load_current_a = full-load amps at each rated voltage, same order as voltage_v.
6. enclosure = the abbreviation exactly as printed (TEFC, ODP, TENV, XPFC, ...). If only words are printed (e.g. "Totally Enclosed Fan Cooled"), copy the words.
7. insulation_class = the single letter (A, B, F, H). efficiency_full_load_pct and power_factor_pct = the full-load (100 %) values.
8. number_of_poles / nema_design_code / phase: only if printed. Do not compute poles from speed. Do not infer phase or design.
9. catalog_number = the product's catalog / part number as printed on the sheet.
10. Not printed anywhere in the document → "value": "" and "not_printed": true. Never guess, never compute.
11. page = the 1-based PDF page number where you read the value (for not_printed use null).
12. Anything ambiguous (two different values for the same rated quantity, unclear table, value only in an image) → still choose per rules 1-3, and write the reason in "note".
13. For long packets (TECO, 12-37 pages) look at every page at least briefly; the rated data is usually on page 2 but check for nameplate pages and contradictions later in the packet.

When all your sheets are done, reply with: number of files written, and a list of sheets/fields where you were unsure.
