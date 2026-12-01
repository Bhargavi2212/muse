# Baseline on other vendors: template parser vs the agent

The template parser (backlog/baseline/template_parser.py, built with Claude Code, no model) reads Baldor's "Label | value" rows. It is run here unchanged (last changed in `d635295`, before the cross-vendor keys were sealed) on the 50 keyed cross-vendor sheets of `xvendor-6971416`. Same keys, same sealed scoring rules and strict scorer as eval-xvendor (eval/xvendor_results.md); packets rebuilt with the frozen v4.1 intake, each PDF's SHA-256 equal to the stored sheet's. It was not adapted to these layouts.

A field the key marks not printed is correct when left blank (scoring rule 2), so a reader that finds nothing still scores on those; the printed-fields column leaves them out.

## Accuracy per layout
| layout | sheets | reader | printed fields correct | fields scored | correct | missing | wrong | extra | accuracy (all fields) | not printed (blank expected) |
|---|---|---|---|---|---|---|---|---|---|---|
| AutomationDirect cut sheet (brands other than LS) | 12 | baseline | **11/132 (8.3%)** | 180 | 59 | 108 | 12 | 1 | 32.8% | 48/48 |
| AutomationDirect cut sheet (brands other than LS) | 12 | agent | **131/132 (99.2%)** | 180 | 179 | 0 | 0 | 1 | 99.4% | 48/48 |
| AutomationDirect cut sheet: LS Electric servo | 3 | baseline | **0/18 (0.0%)** | 45 | 27 | 18 | 0 | 0 | 60.0% | 27/27 |
| AutomationDirect cut sheet: LS Electric servo | 3 | agent | **16/18 (88.9%)** | 45 | 43 | 2 | 0 | 0 | 95.6% | 27/27 |
| WEG data sheet | 27 | baseline | **53/394 (13.5%)** | 405 | 64 | 314 | 27 | 0 | 15.8% | 11/11 |
| WEG data sheet | 27 | agent | **388/394 (98.5%)** | 405 | 398 | 0 | 1 | 6 | 98.3% | 10/11 |
| TECO submittal | 8 | baseline | **0/119 (0.0%)** | 120 | 1 | 113 | 6 | 0 | 0.8% | 1/1 |
| TECO submittal | 8 | agent | **118/119 (99.2%)** | 120 | 119 | 0 | 1 | 0 | 99.2% | 1/1 |
| all keyed sheets | 50 | baseline | **64/663 (9.7%)** | 750 | 151 | 553 | 45 | 1 | 20.1% | 87/87 |
| all keyed sheets | 50 | agent | **653/663 (98.5%)** | 750 | 739 | 2 | 2 | 7 | 98.5% | 86/87 |

Of the baseline's wrong values, 12 are insulation classes read with the word ("Class F" for key "F"): the right class in a notation the strict scorer rejects, as it would for the agent (sealed rules, unchanged).

## What the template can't do, by design
| | baseline | agent |
|---|---|---|
| contradictions found | 0 | 0 |
| values read from page images | 0 | 6 |
| judgement calls recorded | 0 | 6 |

## Per field
| field | scored | baseline | agent |
|---|---|---|---|
| catalog_number | 50 | 0.0% | 100.0% |
| rated_power_hp | 50 | 0.0% | 96.0% |
| voltage_v | 50 | 6.0% | 98.0% |
| frequency_hz | 50 | 82.0% | 98.0% |
| full_load_current_a | 50 | 24.0% | 98.0% |
| rated_speed_rpm | 50 | 0.0% | 98.0% |
| number_of_poles | 50 | 30.0% | 100.0% |
| frame | 50 | 54.0% | 100.0% |
| enclosure | 50 | 6.0% | 100.0% |
| efficiency_full_load_pct | 50 | 6.0% | 98.0% |
| insulation_class | 50 | 6.0% | 100.0% |
| service_factor | 50 | 30.0% | 96.0% |
| power_factor_pct | 50 | 30.0% | 96.0% |
| phase | 50 | 0.0% | 100.0% |
| nema_design_code | 50 | 28.0% | 100.0% |

Per sheet: eval/baseline/xvendor/<layout>__<code>.json (both readers' values and verdicts).
