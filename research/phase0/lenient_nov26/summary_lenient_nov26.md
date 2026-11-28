# Phase 0 results

Total spend (ledger): $0.1173

| variant | effort | calls | fields scored | correct | missing | wrong | accuracy | +name mapping | avg $/sheet | avg input tok | avg reasoning tok | avg s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| coverv3 | minimal | 26 | 381 | 370 | 2 | 6 | 97.1% (+3 doc≠DB) | 98.7% | 0.00079 | 6150 | 273 | 9.1 |
| full | minimal | 5 | 74 | 73 | 0 | 0 | 98.6% (+1 doc≠DB) | 98.6% | 0.00271 | 25934 | 176 | 5.6 |
| p1 | low | 5 | 74 | 34 | 40 | 0 | 45.9% (+0 doc≠DB) | 45.9% | 0.00055 | 2939 | 415 | 4.7 |
| p1 | minimal | 26 | 381 | 174 | 196 | 8 | 45.7% (+3 doc≠DB) | 47.2% | 0.00043 | 2940 | 185 | 4.7 |
| p12 | minimal | 5 | 74 | 61 | 12 | 0 | 82.4% (+1 doc≠DB) | 82.4% | 0.00077 | 5861 | 241 | 5.3 |
| spec | minimal | 26 | 381 | 307 | 52 | 7 | 80.6% (+15 doc≠DB) | 81.9% | 0.00051 | 3265 | 251 | 13.6 |
| spec2 | minimal | 26 | 381 | 351 | 14 | 6 | 92.1% (+10 doc≠DB) | 93.4% | 0.00079 | 6150 | 258 | 21.6 |
| spec2v2 | minimal | 26 | 381 | 356 | 14 | 6 | 93.4% (+5 doc≠DB) | 94.8% | 0.00077 | 6256 | 263 | 11.3 |
| textv3 | minimal | 26 | 381 | 371 | 2 | 6 | 97.4% (+2 doc≠DB) | 99.0% | 0.00044 | 2547 | 309 | 2.6 |

Per-field accuracy (spec2v2, minimal):

- catalog_number: 26/26  (missing 0, wrong 0)
- rated_power_hp: 25/25  (missing 0, wrong 0)
- voltage_v: 25/25  (missing 0, wrong 0)
- frequency_hz: 26/26  (missing 0, wrong 0)
- full_load_current_a: 25/25  (missing 0, wrong 0)
- rated_speed_rpm: 23/25  (missing 0, wrong 0)
- number_of_poles: 25/26  (missing 1, wrong 0)
- frame: 26/26  (missing 0, wrong 0)
- enclosure: 20/26  (missing 0, wrong 6)
- efficiency_full_load_pct: 23/24  (missing 0, wrong 0)
- insulation_class: 14/26  (missing 12, wrong 0)
- service_factor: 24/26  (missing 1, wrong 0)
- power_factor_pct: 22/23  (missing 0, wrong 0)
- phase: 26/26  (missing 0, wrong 0)
- nema_design_code: 26/26  (missing 0, wrong 0)