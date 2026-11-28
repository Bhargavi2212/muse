# eval-dev ad862d3 (agent-v4, effort minimal)

Dev set (26 sheets; tuning set, not held out). Commit `ad862d3`. Strict scorer (TRD §7).

## 1. Summary
| variant | effort | sheets | fields scored | correct | missing | wrong | accuracy | +name mapping | avg $/sheet | avg input tok | avg reasoning tok | avg s | page check | cached input | tool calls/sheet | called the check |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| agent-v4 | minimal | 26 | 381 | 369 | 0 | 6 | 96.9% (+2 doc≠DB, +4 extra-but-printed) | 98.4% | 0.00106 | 10605 | 364 | 4.2 | 97.9% | 61.7% | 1.1 | 26/26 |

## 2. Per field
| field | correct | missing | wrong | doc≠DB | extra-but-printed |
|---|---|---|---|---|---|
| catalog_number | 26/26 | 0 | 0 | 0 | 0 |
| rated_power_hp | 25/25 | 0 | 0 | 0 | 0 |
| voltage_v | 25/25 | 0 | 0 | 0 | 0 |
| frequency_hz | 26/26 | 0 | 0 | 0 | 0 |
| full_load_current_a | 23/25 | 0 | 0 | 0 | 2 |
| rated_speed_rpm | 23/25 | 0 | 0 | 0 | 2 |
| number_of_poles | 26/26 | 0 | 0 | 0 | 0 |
| frame | 26/26 | 0 | 0 | 0 | 0 |
| enclosure | 20/26 | 0 | 6 | 0 | 0 |
| efficiency_full_load_pct | 23/24 | 0 | 0 | 1 | 0 |
| insulation_class | 26/26 | 0 | 0 | 0 | 0 |
| service_factor | 25/26 | 0 | 0 | 1 | 0 |
| power_factor_pct | 23/23 | 0 | 0 | 0 | 0 |
| phase | 26/26 | 0 | 0 | 0 | 0 |
| nema_design_code | 26/26 | 0 | 0 | 0 | 0 |

## 3. Expected queued flags (06 §1.1)
| sheet | field | expected | status | Ember's values |
|---|---|---|---|---|
| AFM3529 | enclosure | contradiction / perf_header_enclosure | FOUND | TEAO (p2) vs TEFC (p5) |
| CCPX18346T | enclosure | contradiction / perf_header_enclosure | FOUND | XPFC (p2) vs TEFC (p6) |
| CESSWDM3546-5 | enclosure | contradiction / perf_header_enclosure | FOUND | TENV (p4) vs TEFC (p5) |
| ECTM3774T-G-AO | enclosure | contradiction / perf_header_enclosure | FOUND | TEAO (p2) vs TEFC (p5) |
| EJMM4107T-G | insulation_class | contradiction / nameplate_vs_spec | FOUND | F (p3) vs H (p4) |
| CTM1763T | efficiency_full_load_pct | contradiction / printed_zero | FOUND | 88 / 85.2 (p5) vs 0 (p5) |
| CTM1763T | power_factor_pct | contradiction / printed_zero | FOUND | 80 / 57 (p5) vs 0 (p5) |
| M1711T | efficiency_full_load_pct | contradiction / printed_zero | FOUND | 87.4 / 80.3 (p6) vs 0 (p6) |
| M1711T | power_factor_pct | contradiction / printed_zero | FOUND | 84 / 52 (p6) vs 0 (p6) |

EXTRA queued flags (2): check each against the PDF and mark real or false. Marked by Bhargavi, Nov 28: CESSWDM3546-5 PF real (as in agent-v3); CXT31004T-5 enclosure false ("TEF" is the truncated header description).
| sheet | field | type | cause | chosen (page) | other (page) | detail | real? |
|---|---|---|---|---|---|---|---|
| CESSWDM3546-5 | power_factor_pct | contradiction | nameplate_vs_spec | 70 (p4) | 67 (p2) | Nameplate PF 70 vs specifications Power Factor 67 and performance Power Factor 67 | real (Bhargavi) |
| CXT31004T-5 | enclosure | contradiction | perf_header_enclosure | TEFC (p2) | TEF (p5) | Specifications page shows Enclosure TEFC, while performance-data page headers on pages 5-7 and packet headers show truncated TEF | false (Bhargavi) |

## 4. Info flags (not queued)
| type | cause | count |
|---|---|---|
| expected_variation | other | 52 |
| image_read | other | 9 |
| judgement | sync_speed | 3 |

## 5. Cost
- total for these 26 sheets: $0.0276 (includes results reused from an earlier run of this commit, e.g. the --limit 1 smoke sheet)
- per sheet: avg $0.00106, max $0.00203
- ledger total after the run (Phase 0 opening included): $0.2406

## 6. Phase 1 done-when checks (spec §5)
| check | result |
|---|---|
| strict accuracy >= 96% | PASS |
| 26/26 sheets call run_physics_check | PASS |
| 26/26 valid final answers | PASS |
| cost <= $0.0010/sheet (avg) | FAIL |
| no sheet > $0.003 | PASS |
| all 9 expected flags FOUND | PASS |
| 3 PM motors: judgement / sync_speed on rated_speed_rpm | PASS |
| ECS100T2H5EF4: image_read flags | PASS |
| every EXTRA flag hand-checked by Bhargavi | done: 1 real, 1 false |
