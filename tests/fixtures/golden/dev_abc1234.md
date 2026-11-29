# eval-dev abc1234 (agent-v4.1, effort minimal)

Dev set (26 sheets; tuning set, not held out). Commit `abc1234`. Strict scorer (TRD §7).

## 1. Summary
| variant | effort | sheets | fields scored | correct | missing | wrong | accuracy | +name mapping | avg $/sheet | avg input tok | avg reasoning tok | avg s | page check | cached input | tool calls/sheet | called the check |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| agent-v4.1 | minimal | 2 | 4 | 2 | 2 | 0 | 50.0% (+0 doc≠DB, +0 extra-but-printed) | 25.0% | 0.00000 | 200 | 10 | 0.0 | 50.0% | 40.0% | 1.0 | 2/2 |

Sheets with errors (scored all-missing; re-running the same commit retries them):
- BBB2: final answer fails schema agent-v3: 'motor_type' is a required property

## 2. Per field
| field | correct | missing | wrong | doc≠DB | extra-but-printed |
|---|---|---|---|---|---|
| catalog_number | 1/2 | 1 | 0 | 0 | 0 |
| enclosure | 1/2 | 1 | 0 | 0 | 0 |

## 3. Expected queued flags (06 §1.1)
| sheet | field | expected | status | Ember's values |
|---|---|---|---|---|
| AFM3529 | enclosure | contradiction / perf_header_enclosure | MISSING |  |
| CCPX18346T | enclosure | contradiction / perf_header_enclosure | MISSING |  |
| CESSWDM3546-5 | enclosure | contradiction / perf_header_enclosure | MISSING |  |
| ECTM3774T-G-AO | enclosure | contradiction / perf_header_enclosure | MISSING |  |
| EJMM4107T-G | insulation_class | contradiction / nameplate_vs_spec | MISSING |  |
| CTM1763T | efficiency_full_load_pct | contradiction / printed_zero | MISSING |  |
| CTM1763T | power_factor_pct | contradiction / printed_zero | MISSING |  |
| M1711T | efficiency_full_load_pct | contradiction / printed_zero | MISSING |  |
| M1711T | power_factor_pct | contradiction / printed_zero | MISSING |  |

EXTRA queued flags (1): check each against the PDF and mark real or false.
| sheet | field | type | cause | chosen (page) | other (page) | detail | real? |
|---|---|---|---|---|---|---|---|
| AAA1 | enclosure | contradiction | perf_header_enclosure | XPFC (p2) | TEFC (p6) | page 6 header says TEFC |  |

## 4. Info flags (not queued)
| type | cause | count |
|---|---|---|

## 5. Cost
- total for these 2 sheets: $0.0000 (includes results reused from an earlier run of this commit, e.g. the --limit 1 smoke sheet)
- per sheet: avg $0.00000, max $0.00000
- ledger total after the run (Phase 0 opening included): $0.1576

## 6. Phase 1 done-when checks (spec §5)
| check | result |
|---|---|
| strict accuracy >= 96% | FAIL |
| 26/26 sheets call run_physics_check | FAIL |
| 26/26 valid final answers | FAIL |
| cost <= $0.0010/sheet (avg) | PASS |
| no sheet > $0.003 | PASS |
| all 9 expected flags FOUND | FAIL |
| 3 PM motors: judgement / sync_speed on rated_speed_rpm | FAIL |
| ECS100T2H5EF4: image_read flags | FAIL |
| every EXTRA flag hand-checked by Bhargavi | (to do) |
