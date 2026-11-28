# agent-v4 run-to-run variance: 3 eval-dev runs, same code

Dev set (26 sheets; tuning set, not held out), effort minimal, strict scorer. All three runs used the code of commit `ad862d3` (PROMPT_VERSION agent-v4); `backlog/` is identical at `002c128` and `c7ac409`, only the commit name of the run differs. Reports: `eval/dev_ad862d3.md`, `eval/dev_002c128.md`, `eval/dev_c7ac409.md`. "Queued" = a contradiction or check_fail flag (goes to the review queue); expected_variation, judgement and image_read are info only.

## Real contradictions: how many runs queued each

| sheet | field | kind | run 1 | run 2 | run 3 | queued |
|---|---|---|---|---|---|---|
| AFM3529 | enclosure | expected (perf_header_enclosure) | ✓ | ✓ | ✓ | 3/3 |
| CCPX18346T | enclosure | expected (perf_header_enclosure) | ✓ | ✓ | ✓ | 3/3 |
| CESSWDM3546-5 | enclosure | expected (perf_header_enclosure) | ✓ | ✓ | ✓ | 3/3 |
| ECTM3774T-G-AO | enclosure | expected (perf_header_enclosure) | ✓ | ✓ | ✓ | 3/3 |
| EJMM4107T-G | insulation_class | expected (nameplate_vs_spec) | ✓ | ✓ | ✓ | 3/3 |
| CTM1763T | efficiency_full_load_pct | expected (printed_zero) | ✓ | ✓ | ✓ | 3/3 |
| CTM1763T | power_factor_pct | expected (printed_zero) | ✓ | ✓ | ✓ | 3/3 |
| M1711T | efficiency_full_load_pct | expected (printed_zero) | ✓ | ✓ | ✓ | 3/3 |
| M1711T | power_factor_pct | expected (printed_zero) | ✓ | ✓ | ✓ | 3/3 |
| **9 expected** | | | 9/9 | 9/9 | 9/9 | **27/27** |
| CESSWDM3546-5 | power_factor_pct | real extra: nameplate PF 70 (p4) vs 67 (spec p3, performance p5) | ✓ | info¹ | ✓ | 2/3 |
| CESSWDM3546-5 | rated_speed_rpm | real extra: nameplate 1775 (p4) vs spec 1770 (p3) | info¹ | info¹ | ✓ | 1/3 |
| ECS101M0H1DC4 | full_load_current_a | real extra: 1.2 A @ 460 V (spec p2) vs Amps 1.05 (p5) | info¹ | ✓ | ✓ | 2/3 |
| ECS101M0H1DC4 | service_factor | real extra: 1.15 (spec p3) vs S.F. 1.00 (p5) | info¹ | ✓ | ✓ | 2/3 |
| CXT31004T-5 | frame | real extra: 405TC (p1-4) vs 405TSC (p5-7) | – | – | – | 0/3 (known limit²) |

¹ Seen and reported, but typed expected_variation (info, not queued).
² Not flagged in any agent-v4 run (agent-v3 queued it once, run a09ce02). Recorded as a known limit; no agent-v5 (Bhargavi, Nov 28).

## Queued flags and false alarms

| | run 1 | run 2 | run 3 | total |
|---|---|---|---|---|
| queued flags | 11 | 11 | 13 | 35 |
| expected (9 per run) | 9 | 9 | 9 | 27 |
| real extras | 1 | 2 | 4 | 7 |
| false (marked by Bhargavi) | 1 (CXT31004T-5 enclosure TEFC vs truncated "TEF") | 0 | 0 | **1 of 35** |

All extra flags were marked by Bhargavi against the PDFs (runs 1 and 3 in their reports; run 2's two ECS101M0H1DC4 flags are the same findings she marked real in runs a09ce02 and c7ac409).

## Accuracy and cost per run

| run | commit | strict accuracy | +name mapping | avg $/sheet | max $/sheet | cached input | page check | run spend |
|---|---|---|---|---|---|---|---|---|
| 1 | ad862d3 | 96.9% (369/381) | 98.4% | 0.00106 | 0.00203 | 61.7% | 97.9% | $0.0276 |
| 2 | 002c128 | 96.9% (369/381) | 98.4% | 0.00091 | 0.00128 | 78.1% | 98.4% | $0.0238 |
| 3 | c7ac409 | 96.9% (369/381) | 98.4% | 0.00089 | 0.00223 | 81.9% | 97.7% | $0.0231 |
| all | | 96.9% | 98.4% | **0.00096** (78 sheets) | 0.00223 | | | **$0.0745** |

Every run: 26/26 sheets called run_physics_check, 26/26 valid final answers, 3/3 permanent-magnet motors judged (sync_speed), ECS100T2H5EF4 read from page images. Ledger total after run 3: $0.2875.
