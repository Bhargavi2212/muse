# Baseline: template parser vs the agent

The template parser (backlog/baseline/template_parser.py, built with Claude Code, no model) reads Baldor's "Label | value" rows: the first value of each of the 15 labels, continuation lines joined, the catalog from the page header. Same sheets, same keys, same strict scorer (TRD §7) as the agent; packets rebuilt with the frozen v4.1 intake, each PDF's SHA-256 equal to the stored sheet's.

**Developed on the dev set, with one fix from outside it:** the U5 review read the sealed packets' text (no keys, no scores) and found page footers ("Page 2 of 11") absorbed into a multi-rating value; footers and page markers now end a value. That fix can only have helped the baseline. Run once on the sealed set after it, as written.

## Accuracy
| set | agent answers from | sheets | fields scored | reader | correct | missing | wrong | other | accuracy |
|---|---|---|---|---|---|---|---|---|---|
| dev | `eval-dev-c7ac409` (agent-v4, one run) | 26 | 381 | baseline | 365 | 3 | 6 | 7 | 95.8% |
| dev | `eval-dev-c7ac409` (agent-v4, one run) | 26 | 381 | agent | 369 | 0 | 6 | 6 | 96.9% |
| sealed | `full-42060e7` (agent-v4.1, the run eval-sealed scored) | 200 | 2817 | baseline | 2689 | 35 | 34 | 59 | 95.5% |
| sealed | `full-42060e7` (agent-v4.1, the run eval-sealed scored) | 200 | 2817 | agent | 2707 | 1 | 36 | 73 | 96.1% |

other = not ok but printed on the sheet (doc≠DB, extra-but-printed: TRD §7); the five columns add up to fields scored. Agent numbers are one stored run each (dev: a saved eval-dev run; sealed: the run eval-sealed scored).

## What the template can't do, by design
| set | | baseline | agent |
|---|---|---|---|
| dev | contradictions found | 0 | 14 |
| dev | values read from page images | 0 | 11 |
| dev | judgement calls recorded | 0 | 3 |
| sealed | contradictions found | 0 | 89 |
| sealed | values read from page images | 0 | 9 |
| sealed | judgement calls recorded | 0 | 11 |

## Per field (dev)
| field | scored | baseline | agent |
|---|---|---|---|
| catalog_number | 26 | 100.0% | 100.0% |
| rated_power_hp | 25 | 100.0% | 100.0% |
| voltage_v | 25 | 100.0% | 100.0% |
| frequency_hz | 26 | 100.0% | 100.0% |
| full_load_current_a | 25 | 100.0% | 92.0% |
| rated_speed_rpm | 25 | 88.0% | 92.0% |
| number_of_poles | 26 | 92.3% | 100.0% |
| frame | 26 | 100.0% | 100.0% |
| enclosure | 26 | 76.9% | 76.9% |
| efficiency_full_load_pct | 24 | 95.8% | 95.8% |
| insulation_class | 26 | 96.2% | 100.0% |
| service_factor | 26 | 92.3% | 96.2% |
| power_factor_pct | 23 | 95.7% | 100.0% |
| phase | 26 | 100.0% | 100.0% |
| nema_design_code | 26 | 100.0% | 100.0% |

## Per field (sealed)
| field | scored | baseline | agent |
|---|---|---|---|
| catalog_number | 185 | 100.0% | 100.0% |
| rated_power_hp | 184 | 98.4% | 97.8% |
| voltage_v | 184 | 97.3% | 96.2% |
| frequency_hz | 184 | 98.9% | 98.4% |
| full_load_current_a | 184 | 88.6% | 91.8% |
| rated_speed_rpm | 184 | 90.8% | 90.8% |
| number_of_poles | 185 | 98.9% | 100.0% |
| frame | 200 | 96.0% | 97.0% |
| enclosure | 200 | 82.5% | 83.5% |
| efficiency_full_load_pct | 180 | 97.2% | 95.0% |
| insulation_class | 200 | 94.5% | 99.5% |
| service_factor | 199 | 96.0% | 99.5% |
| power_factor_pct | 179 | 94.4% | 94.4% |
| phase | 185 | 99.5% | 100.0% |
| nema_design_code | 184 | 100.0% | 97.8% |

Per sheet: eval/baseline/<code>.json (both readers' values and verdicts).

## How the agent runs are labelled
- dev `eval-dev-c7ac409`: commit c7ac409 has PROMPT_VERSION agent-v4; backlog/prompt.py, backlog/tools.py, backlog/physics.py, backlog/intake.py, backlog/agent.py, backlog/config.py are byte-identical (git blob ids) to tag agent-v4
- sealed `full-42060e7`: the run named in eval/sealed.lock; eval-sealed verified its frozen files.
