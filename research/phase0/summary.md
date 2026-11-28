# Phase 0 results (STRICT scorer: exact value sets, no substring matches)

Total spend (ledger): $0.1576

| variant | effort | calls | fields scored | correct | missing | wrong | accuracy | +name mapping | avg $/sheet | avg input tok | avg reasoning tok | avg s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| agent | minimal | 26 | 381 | 369 | 0 | 6 | 96.9% (+2 doc≠DB, +4 extra-but-printed) | 98.4% | 0.00079 | 9247 | 346 | 4.7 |
| agent2 | minimal | 26 | 381 | 369 | 0 | 6 | 96.9% (+2 doc≠DB, +4 extra-but-printed) | 98.4% | 0.00076 | 8666 | 319 | 4.2 |
| coverv3 | minimal | 26 | 381 | 368 | 2 | 6 | 96.6% (+3 doc≠DB, +2 extra-but-printed) | 98.2% | 0.00079 | 6150 | 273 | 9.1 |
| full | minimal | 5 | 74 | 72 | 0 | 0 | 97.3% (+1 doc≠DB, +1 extra-but-printed) | 97.3% | 0.00271 | 25934 | 176 | 5.6 |
| p1 | low | 5 | 74 | 34 | 40 | 0 | 45.9% (+0 doc≠DB, +0 extra-but-printed) | 45.9% | 0.00055 | 2939 | 415 | 4.7 |
| p1 | minimal | 26 | 381 | 170 | 196 | 10 | 44.6% (+3 doc≠DB, +2 extra-but-printed) | 46.2% | 0.00043 | 2940 | 185 | 4.7 |
| p12 | minimal | 5 | 74 | 61 | 12 | 0 | 82.4% (+1 doc≠DB, +0 extra-but-printed) | 82.4% | 0.00077 | 5861 | 241 | 5.3 |
| spec | minimal | 26 | 381 | 305 | 52 | 7 | 80.1% (+15 doc≠DB, +2 extra-but-printed) | 81.4% | 0.00051 | 3265 | 251 | 13.6 |
| spec2 | minimal | 26 | 381 | 347 | 14 | 6 | 91.1% (+10 doc≠DB, +4 extra-but-printed) | 92.4% | 0.00079 | 6150 | 258 | 21.6 |
| spec2v2 | minimal | 26 | 381 | 352 | 14 | 6 | 92.4% (+5 doc≠DB, +4 extra-but-printed) | 93.7% | 0.00077 | 6256 | 263 | 11.3 |
| textv3 | minimal | 26 | 381 | 367 | 2 | 6 | 96.3% (+2 doc≠DB, +4 extra-but-printed) | 97.9% | 0.00044 | 2547 | 309 | 2.6 |

Per-field accuracy (agent, minimal):

- catalog_number: 26/26  (missing 0, wrong 0, doc≠DB 0, extra-but-printed 0)
- rated_power_hp: 25/25  (missing 0, wrong 0, doc≠DB 0, extra-but-printed 0)
- voltage_v: 25/25  (missing 0, wrong 0, doc≠DB 0, extra-but-printed 0)
- frequency_hz: 26/26  (missing 0, wrong 0, doc≠DB 0, extra-but-printed 0)
- full_load_current_a: 23/25  (missing 0, wrong 0, doc≠DB 0, extra-but-printed 2)
- rated_speed_rpm: 23/25  (missing 0, wrong 0, doc≠DB 0, extra-but-printed 2)
- number_of_poles: 26/26  (missing 0, wrong 0, doc≠DB 0, extra-but-printed 0)
- frame: 26/26  (missing 0, wrong 0, doc≠DB 0, extra-but-printed 0)
- enclosure: 20/26  (missing 0, wrong 6, doc≠DB 0, extra-but-printed 0)
- efficiency_full_load_pct: 23/24  (missing 0, wrong 0, doc≠DB 1, extra-but-printed 0)
- insulation_class: 26/26  (missing 0, wrong 0, doc≠DB 0, extra-but-printed 0)
- service_factor: 25/26  (missing 0, wrong 0, doc≠DB 1, extra-but-printed 0)
- power_factor_pct: 23/23  (missing 0, wrong 0, doc≠DB 0, extra-but-printed 0)
- phase: 26/26  (missing 0, wrong 0, doc≠DB 0, extra-but-printed 0)
- nema_design_code: 26/26  (missing 0, wrong 0, doc≠DB 0, extra-but-printed 0)

## Agent run agent2 (minimal) - 26 sheets

- sheets that called run_physics_check: 26/26
- sheets with a final answer: 26/26
- tool calls per sheet: avg 1.1, max 3; by tool: {'run_physics_check': 26, 'get_page_image': 2}
- cost per sheet: avg $0.00076, max $0.00130
- input tokens served from cache: 143132/225317 = 64%
- seconds per sheet: avg 4.2
- sheets with flags: 11/26

  - AFM3529: enclosure: page 5 performance data header says Enclosure: TEFC, contradicts TEAO on pages 1-4 nameplate/spec; kept TEAO as nameplate value (page 4)
  - AFM3529: rated_speed_rpm: page 5 load table shows 3434 rpm at 100% load vs 3450 rpm nameplate on pages 1-4; kept 3450 rpm nameplate value
  - AFM3529: efficiency_full_load_pct: page 5 load table shows 77.7% at 100% load vs 75.5% rated on pages 2-5; kept 75.5% rated value
  - AFM3529: power_factor_pct: page 5 load table shows 76 at 100% load vs 71 rated on pages 3-5; kept 71 rated value
  - AFM3529: full_load_current_a: page 2 also lists 4.100 A @ 208.0 V in addition to nameplate 3.6/1.8 A at 230/460 V on page 4; kept nameplate 3.6/1.8 A only
  - CCPX18346T: enclosure: page 2 specifications and page 5 nameplate show XPFC; pages 6 and 8 performance data headers show TEFC for the same Type 0632M - kept XPFC as nameplate/specification enclosure
  - CESSWDM3546-5: rated_speed_rpm: kept nameplate 1775 from page 4; pages 3 and 5 list 1770 rpm
  - CESSWDM3546-5: power_factor_pct: kept nameplate 70 from page 4; pages 2, 3 and 5 list 67
  - CESSWDM3546-5: enclosure: page 5 performance header states TEFC, while pages 1-4 and 7 state TENV; kept TENV from nameplate/specification
  - CFSSP5M3615T-E-G: rated_speed_rpm: 1800 = synchronous speed; kept, page 2 Motor Letter Type 'Brushless Wound Field PM Rotor' and Synchronous Speed 1800 RPM, page 4 nameplate RPM 1800, so PM/synchronous motor
  - CTM1763T: full_load_current_a: 32/12 A are high-speed/low-speed amps at the single 460 V rating (pages 4-7), not two voltages; power_balance check SKIP for that reason
  - CTM1763T: efficiency_full_load_pct: nameplate NEMA Nom Eff printed as 0 (pages 5 and 7); values 88 / 85.2 taken from full-load (100%) load-characteristic tables on pages 5 and 7
  - CTM1763T: power_factor_pct: nameplate Power Factor printed as 0 (pages 5 and 7); values 80 / 57 taken from full-load (100%) load-characteristic tables on pages 5 and 7
  - ECS100T2H5EF4: rated_speed_rpm: 1800 = synchronous speed; kept, page 4 nameplate says FERRITE ASSISTED SYNCHRONOUS RELUCTANCE MOTOR and PERMANENT MAGNET MOTOR
  - ECS100T2H5EF4: rated_power_hp: read from page 4 image, not in text
  - ECS100T2H5EF4: voltage_v: read from page 4 image, not in text
  - ECS100T2H5EF4: full_load_current_a: read from page 4 image, not in text
  - ECS100T2H5EF4: efficiency_full_load_pct: read from page 4 image, not in text
  - ECS100T2H5EF4: power_factor_pct: read from page 4 image, not in text
  - ECS100T2H5EF4: service_factor: read from page 4 image, not in text
  - ECS100T2H5EF4: insulation_class: read from page 4 image, not in text
  - ECS100T2H5EF4: nema_design_code: B from page 2 text Design Code | B; this is a synchronous reluctance/permanent magnet motor, not a NEMA induction design, kept as printed
  - ECS101M0H1DC4: rated_speed_rpm: 1800 = synchronous speed; kept, page 2 Motor Letter Type is 'Brushless Wound Field PM Rotor' and page 2 Speed / Synchronous Speed are 1800 rpm, so 1800 is the rated speed for this PM motor
  - ECTM3774T-G-AO: enclosure: page 5 typical performance header says TEFC, but pages 2-4 specifications and nameplate say TEAO; kept TEAO (nameplate/page 4)
  - ECTM3774T-G-AO: rated_speed_rpm: nameplate 1765 rpm kept; page 5 load table shows 1763 rpm at 100% load (test value, not nameplate)
  - EJMM4107T-G: insulation_class: sheet contradicts itself - page 3 Specifications says 'Insulation Class | F' (also header F) but page 4 nameplate says 'CLASS | H'; kept F from Specifications section
  - M1711T: power_balance: SKIP - 1 voltage but 2 currents; cannot pair them; two-speed/two-output motor (15 HP 19.2 A and 7.5 HP 16.8 A at 460 V) explains 19.2/16.8 A at single voltage
  - M1711T: efficiency_full_load_pct / power_factor_pct: nameplate/performance header lists NEMA Nom. Eff. 0 and Power Factor 0 (pages 6 and 8); values 87.4/80.3 and 84/52 taken from 100% load columns of load-characteristics tables on pages 6 and 8 respectively
  - VFDL3612TM: rated_speed_rpm/power_factor_pct/efficiency_full_load_pct/full_load_current_a: nameplate values kept; page 5 performance-test table at 100% load shows 1732 rpm, PF 89, efficiency 80.8, 22.6 A, differing slightly from nameplate/spec values 1725 rpm, 88, 80.0%, 23.000 A
