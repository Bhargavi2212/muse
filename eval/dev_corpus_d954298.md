# eval-dev on corpus PDFs d954298 (agent-v4.1, effort minimal)

The 14 dev motors that are in the corpus, read from their Common Crawl corpus PDFs and scored against the dev keys (strict scorer, TRD §7); compared with the same 14 sheets of the dev-PDF run `eval-dev-c7ac409`. Dev set: tuning set, not held out.

| PDFs | run | sheets | fields scored | correct | missing | wrong | accuracy | +name mapping | avg $/sheet | avg tool calls | page images opened |
|---|---|---|---|---|---|---|---|---|---|---|---|
| corpus | `eval-dev-corpus-d954298` | 14 | 201 | 192 | 0 | 4 | 95.5% | 97.5% | 0.00128 | 1.0 | 0 |
| dev | `eval-dev-c7ac409` | 14 | 201 | 191 | 0 | 4 | 95.0% | 97.0% | 0.00098 | 1.3 | 4 |

Accuracy difference (corpus - dev): +0.5 points.

## Every field that differs (48)

| sheet | field | dev PDF value | dev score | corpus PDF value | corpus score |
|---|---|---|---|---|---|
| AFM3529 | efficiency_full_load_pct | 75.5% | ok | 75.5 % | ok |
| AFM3529 | full_load_current_a | 3.6 / 1.8 | ok | 3.6/1.8 | ok |
| AFM3529 | rated_speed_rpm | 3450 | ok | 3450 rpm | ok |
| CECP2332T | efficiency_full_load_pct | 91% | ok | 91 | ok |
| CECP2332T | frequency_hz | 60 Hz | ok | 60 | ok |
| CECP2332T | full_load_current_a | 28.4/14.2 A | ok | 28.4 / 14.2 | ok |
| CECP2332T | rated_speed_rpm | 1180 rpm | ok | 1180 | ok |
| CECP2332T | voltage_v | 230/460 V | ok | 230/460 | ok |
| CECP4402T-4 | efficiency_full_load_pct | 95.0 % | ok | 95.0 | ok |
| CECP4402T-4 | frequency_hz | 60.00 Hz | ok | 60 | ok |
| CECP4402T-4 | full_load_current_a | 110.000 A | ok | 110 | ok |
| CECP4402T-4 | rated_power_hp | 100.000 HP | ok | 100 | ok |
| CECP4402T-4 | rated_speed_rpm | 3565 rpm | ok | 3565 | ok |
| CECP4402T-4 | voltage_v | 460.0 V | ok | 460 | ok |
| CEM3207T-G | efficiency_full_load_pct | 86.5 | ok | 86.5 % | ok |
| CEM3207T-G | frequency_hz | 60 | ok | 60.00 Hz | ok |
| CEM3207T-G | full_load_current_a | 5/2.5 | ok | 5.000 A @ 230.0 V / 2.500 A @ 460.0 V | ok |
| CEM3207T-G | rated_power_hp | 1.5 | ok | 1.500 HP | ok |
| CEM3207T-G | rated_speed_rpm | 1170 | ok | 1170 rpm | ok |
| CEM3207T-G | voltage_v | 230/460 | ok | 230.0 V / 460.0 V | ok |
| CEWDM3546-H | full_load_current_a | 3.4/1.7 | ok | 3.4 / 1.7 | ok |
| CFSSP5M3615T-E-G | nema_design_code | - | ok | - | ok |
| CFSSP5M3615T-E-G | rated_speed_rpm | 1800 | ok | 1800 rpm | ok |
| CTM1763T | frequency_hz | 60 | ok | 60.00 | ok |
| CTM1763T | voltage_v | 460 | ok | 460.0 | ok |
| CXT31004T-5 | efficiency_full_load_pct | 95.4 | ok | 95.4 % | ok |
| CXT31004T-5 | frequency_hz | 60.00 | ok | 60.00 Hz | ok |
| CXT31004T-5 | full_load_current_a | 90.7 | ok | 90.700 A | ok |
| CXT31004T-5 | rated_power_hp | 100.000 | ok | 100.000 HP | ok |
| CXT31004T-5 | rated_speed_rpm | 1780 | ok | 1780 rpm | ok |
| CXT31004T-5 | voltage_v | 575.0 | ok | 575.0 V | ok |
| ECS101M0H1DC4 | efficiency_full_load_pct | 88.2 % | ok | 88.2 | ok |
| ECS101M0H1DC4 | frequency_hz | 60.00 Hz | ok | 60 | ok |
| ECS101M0H1DC4 | full_load_current_a | 2.400 A @ 230.0 V / 1.200 A @ 460.0 V | ok | 2.4 / 1.2 | ok |
| ECS101M0H1DC4 | rated_power_hp | 1.000 HP @ 60 HZ | ok | 1 | ok |
| ECS101M0H1DC4 | rated_speed_rpm | 1800 rpm | ok | 1800 | ok |
| ECS101M0H1DC4 | service_factor | 1.15 | doc_vs_db | 1.5 | ok |
| ECS101M0H1DC4 | voltage_v | 230.0 V @ 60 HZ / 460.0 V @ 60 HZ | ok | 230 / 460 | ok |
| EJMM3212T-5 | efficiency_full_load_pct | 86.5 | ok | 86.5 % | ok |
| EJMM3212T-5 | frequency_hz | 60 | ok | 60.00 Hz | ok |
| EJMM3212T-5 | full_load_current_a | 4.8 | ok | 4.800 A | ok |
| EJMM3212T-5 | rated_power_hp | 5 | ok | 5.000 HP | ok |
| EJMM3212T-5 | rated_speed_rpm | 3450 | ok | 3450 rpm | ok |
| EJMM3212T-5 | voltage_v | 575 | ok | 575.0 V | ok |
| M1711T | frequency_hz | 60 | ok | 60.00 Hz | ok |
| M1711T | number_of_poles | 4 / 8 | ok | 4/8 | ok |
| M1711T | rated_power_hp | 15-7.5 | ok | 15/7.5 | ok |
| M1711T | voltage_v | 460 | ok | 460.0 V | ok |

Ledger total after the run (Phase 0 opening included): $0.6750
