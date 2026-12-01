# Cross-vendor eval: 50 keyed sheets, scored once

Run `xvendor-6971416` · commit `6971416` · prompt agent-v4.1 · keys sealed in commit `6971416` (eval/xvendor/SEALS.md); every Ember call of the run is at or after that commit (checked); that the push to GitHub came before the run is recorded in docs/GATES.md, not checked here. Scored from the run's saved outputs (what Ember read), no new Ember calls, with the scoring rules written in SEALS.md before the run and the Phase 0 strict scorer. An error sheet reads blank everywhere: its fields count as missing, except fields the key marks not printed, where blank is correct (scoring rule 2).

Commits: Ember calls by 6971416 (168 sheets).

Keys: Keys written independently by two Claude agents (not Ember; fresh context, PDFs only, no Ember output, blind to each other), both following KEYING_RULES.md; every difference between them was formatting (750/750 fields equal under the scoring rules; 729/750 with units ignored, 21 notation differences settled by rule; on WEG 00218ET3EBM56CFL-S keying rule (2) also cut 6 fields both keyers agreed on to the 60 Hz column; disagreements.md); 5 sheets the keyers agreed on under the scoring rules audited by a third agent, 0 errors (audit.json, 75 fields).

**Strict accuracy on the keyed sheets: 739 of 750 fields (98.5%)**; missing 2, wrong 2, extra values 7 (Ember gave a value the key doesn't have, counted as not correct). Printed fields: 653/663 (98.5%) correct; fields the key marks not printed (Ember must leave them blank): 86/87 correct.

## Keyed sheets per layout
| layout | sheets | fields scored | correct | missing | wrong | extra | accuracy | printed fields | not printed (blank expected) | cost/sheet | page-image calls | queued flags |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| AutomationDirect cut sheet (brands other than LS) | 12 | 180 | 179 | 0 | 0 | 1 | 99.4% | 131/132 (99.2%) | 48/48 | $0.00079 | 0 | 0 |
| AutomationDirect cut sheet: LS Electric servo | 3 | 45 | 43 | 2 | 0 | 0 | 95.6% | 16/18 (88.9%) | 27/27 | $0.00055 | 0 | 0 |
| WEG data sheet | 27 | 405 | 398 | 0 | 1 | 6 | 98.3% | 388/394 (98.5%) | 10/11 | $0.00097 | 0 | check_fail 5 |
| TECO submittal | 8 | 120 | 119 | 0 | 1 | 0 | 99.2% | 118/119 (99.2%) | 1/1 | $0.00248 | 4 | check_fail 5 |

AutomationDirect cut sheets by brand (too few per brand to read alone):

- IronHorse (3 keyed): 44 of 45 (97.8%)
- LS Electric (3 keyed): 43 of 45 (95.6%)
- Leeson (3 keyed): 45 of 45 (100.0%)
- Marathon (3 keyed): 45 of 45 (100.0%)
- Toshiba (3 keyed): 45 of 45 (100.0%)

## Keyed sheets per field
| field | correct | scored | missing | wrong | extra | accuracy |
|---|---|---|---|---|---|---|
| catalog_number | 50 | 50 | 0 | 0 | 0 | 100.0% |
| rated_power_hp | 48 | 50 | 2 | 0 | 0 | 96.0% |
| voltage_v | 49 | 50 | 0 | 0 | 1 | 98.0% |
| frequency_hz | 49 | 50 | 0 | 0 | 1 | 98.0% |
| full_load_current_a | 49 | 50 | 0 | 0 | 1 | 98.0% |
| rated_speed_rpm | 49 | 50 | 0 | 0 | 1 | 98.0% |
| number_of_poles | 50 | 50 | 0 | 0 | 0 | 100.0% |
| frame | 50 | 50 | 0 | 0 | 0 | 100.0% |
| enclosure | 50 | 50 | 0 | 0 | 0 | 100.0% |
| efficiency_full_load_pct | 49 | 50 | 0 | 0 | 1 | 98.0% |
| insulation_class | 50 | 50 | 0 | 0 | 0 | 100.0% |
| service_factor | 48 | 50 | 0 | 1 | 1 | 96.0% |
| power_factor_pct | 48 | 50 | 0 | 1 | 1 | 96.0% |
| phase | 50 | 50 | 0 | 0 | 0 | 100.0% |
| nema_design_code | 50 | 50 | 0 | 0 | 0 | 100.0% |

## Unkeyed sheets (run, not scored)
| layout / brand | sheets | done | error | cost/sheet | page-image calls | queued flags |
|---|---|---|---|---|---|---|
| ad_template / IronHorse | 11 | 11 | 0 | $0.00073 | 0 | 0 |
| ad_template / LS Electric | 12 | 12 | 0 | $0.00071 | 0 | 0 |
| ad_template / Leeson | 21 | 21 | 0 | $0.00073 | 0 | 0 |
| ad_template / Marathon | 9 | 9 | 0 | $0.00085 | 0 | 0 |
| ad_template / WEG Electric | 2 | 2 | 0 | $0.00079 | 0 | 0 |
| ironhorse_ds / IronHorse | 19 | 19 | 0 | $0.00126 | 0 | check_fail 5 |
| teco / TECO | 44 | 35 | 9 | $0.00216 | 27 | contradiction 1, check_fail 9 |

Unkeyed manifest sheets not in the run: none. Run sheets not in the manifest: none.

## Error sheets (9 of 168 run)
TECO submittals: 43 of 52 ran without error; every TECO error is an XP (explosion-proof) submittal (GATES Nov 30). Keyed sheets in error: none.

- SUB_XP0034: unexpected TypeError: unhashable type: 'ArrayObject'
- SUB_XP0104: unexpected TypeError: unhashable type: 'ArrayObject'
- SUB_XP0204: unexpected TypeError: unhashable type: 'ArrayObject'
- SUB_XP0254: unexpected TypeError: unhashable type: 'ArrayObject'
- SUB_XP0304: unexpected TypeError: unhashable type: 'ArrayObject'
- SUB_XP0404: unexpected TypeError: unhashable type: 'ArrayObject'
- SUB_XP0504: unexpected TypeError: unhashable type: 'ArrayObject'
- SUB_XP0604: unexpected TypeError: unhashable type: 'ArrayObject'
- SUB_XP7_54: unexpected TypeError: unhashable type: 'ArrayObject'

## The whole run
- 168 sheets, $0.2175 ($0.00129/sheet)
- tool calls: get_page_image 31, run_physics_check 161, search_document 11
- queued flags: contradiction 1, check_fail 24

## Per keyed sheet
| sheet | layout | brand | status | correct | scored | not correct: field (label): Ember, key |
|---|---|---|---|---|---|---|
| MTR2-P50-1AB18 | ad_template | IronHorse | done | 15 | 15 | - |
| MTRP-001-3BD36 | ad_template | IronHorse | done | 14 | 15 | service_factor (extra): Ember `1.15 (sine), 1.0 (drive)`, key `1.15` |
| MTSN-1P5-3BD18R@cutsheet | ad_template | IronHorse | done | 15 | 15 | - |
| APM-FEP09AMK-AD | ad_template | LS Electric | done | 15 | 15 | - |
| APMC-FBL02AYK-AD | ad_template | LS Electric | done | 14 | 15 | rated_power_hp (missing): Ember `(blank)`, key `200W` |
| APMC-FBL02AYK2-AD | ad_template | LS Electric | done | 14 | 15 | rated_power_hp (missing): Ember `(blank)`, key `200W` |
| 114317.00 | ad_template | Leeson | done | 15 | 15 | - |
| 140822.00 | ad_template | Leeson | done | 15 | 15 | - |
| 191207.00 | ad_template | Leeson | done | 15 | 15 | - |
| Y366 | ad_template | Marathon | done | 15 | 15 | - |
| Y535 | ad_template | Marathon | done | 15 | 15 | - |
| Y575 | ad_template | Marathon | done | 15 | 15 | - |
| 0012SDSR41H-P | ad_template | Toshiba | done | 15 | 15 | - |
| 0054SDSR42A-P | ad_template | Toshiba | done | 15 | 15 | - |
| Y756SDSR41A-P | ad_template | Toshiba | done | 15 | 15 | - |
| SUB_DJPP1_54 | teco | TECO | done | 15 | 15 | - |
| SUB_GH0_34C | teco | TECO | done | 15 | 15 | - |
| SUB_GH0_36C | teco | TECO | done | 15 | 15 | - |
| SUB_GP0014G | teco | TECO | done | 15 | 15 | - |
| SUB_NP0054 | teco | TECO | done | 14 | 15 | power_factor_pct (wrong): Ember `81.5`, key `85.5` |
| SUB_NP0104 | teco | TECO | done | 15 | 15 | - |
| SUB_S0_34 | teco | TECO | done | 15 | 15 | - |
| SUB_XP1004 | teco | TECO | done | 15 | 15 | - |
| .2518ES1BW56C-S | weg | WEG | done | 15 | 15 | - |
| .2536ES1BW56C-S | weg | WEG | done | 15 | 15 | - |
| .2536ES3E56C-S | weg | WEG | done | 15 | 15 | - |
| .3318ES1BW56CFL-S | weg | WEG | done | 15 | 15 | - |
| .3318ES3E56CFL-S | weg | WEG | done | 15 | 15 | - |
| .3318ES3EBMW56-S | weg | WEG | done | 15 | 15 | - |
| .5018ES1BW56C-S | weg | WEG | done | 15 | 15 | - |
| .5018ES3E56-S | weg | WEG | done | 15 | 15 | - |
| .5018ES3E56C-S | weg | WEG | done | 15 | 15 | - |
| .5018NT3FVD56C-S | weg | WEG | done | 15 | 15 | - |
| .5036ES1BW56C-S | weg | WEG | done | 15 | 15 | - |
| .7518ES1B56CFL-S | weg | WEG | done | 15 | 15 | - |
| .7518ES3EBMW56-S | weg | WEG | done | 15 | 15 | - |
| .7518NT3FVD56C-S | weg | WEG | done | 15 | 15 | - |
| .7536ES1B56C-S | weg | WEG | done | 15 | 15 | - |
| .7536ES3E56CFL-S | weg | WEG | done | 15 | 15 | - |
| 00118ES1B56C-S | weg | WEG | done | 15 | 15 | - |
| 00136ES1B56C-S | weg | WEG | done | 15 | 15 | - |
| 00136ET3EW56CFL-S | weg | WEG | done | 15 | 15 | - |
| 00158ES1B56C-S | weg | WEG | done | 15 | 15 | - |
| 00158ET3E145TC-S | weg | WEG | done | 15 | 15 | - |
| 00158ET3EBM56CFL-S | weg | WEG | done | 15 | 15 | - |
| 00218ES1B145TC-S | weg | WEG | done | 15 | 15 | - |
| 00218ET3E145TC-S | weg | WEG | done | 15 | 15 | - |
| 00218ET3E56CFL-S | weg | WEG | done | 15 | 15 | - |
| 00218ET3EBM56CFL-S | weg | WEG | done | 8 | 15 | voltage_v (extra): Ember `230/460 / 190-220/380 / 415`, key `230 ; 460`; frequency_hz (extra): Ember `60 / 50 / 50`, key `60 Hz`; full_load_current_a (extra): Ember `5.44/2.72 / 6.50-5.61/3.25 / 3.07`, key `5.44 A ; 2.72 A`; rated_speed_rpm (extra): Ember `1745 / 1415 / 1435`, key `1745 rpm`; efficiency_full_load_pct (extra): Ember `86.5 / 82.6 / 84.0`, key `86.5 %`; service_factor (wrong): Ember `1.15`, key `-`; power_factor_pct (extra): Ember `0.80 / 0.85 / 0.81`, key `80` |
| 00236ES1B56C-S | weg | WEG | done | 15 | 15 | - |
