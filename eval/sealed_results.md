# Sealed eval: 200 sealed motors, scored once

Run `full-42060e7` · commit `42060e7` · prompt agent-v4.1 · strict scorer (TRD §7). Keys sealed Nov 26 (eval/SEALS.md); scored from the full run's saved outputs (Ember's answers), no new Ember calls. Error sheets count as all-missing.

Commits: Ember calls by 42060e7 (3433 sheets).

## Overall
| sheets | fields scored | correct | missing | wrong | accuracy | +enclosure mapping |
|---|---|---|---|---|---|---|
| 200 | 2817 | 2707 | 1 | 36 | 96.1% (+41 doc≠DB, +32 extra-but-printed) | 96.3% |

## Per field
| field | correct | scored | accuracy |
|---|---|---|---|
| catalog_number | 185 | 185 | 100.0% |
| rated_power_hp | 180 | 184 | 97.8% |
| voltage_v | 177 | 184 | 96.2% |
| frequency_hz | 181 | 184 | 98.4% |
| full_load_current_a | 169 | 184 | 91.8% |
| rated_speed_rpm | 167 | 184 | 90.8% |
| number_of_poles | 185 | 185 | 100.0% |
| frame | 194 | 200 | 97.0% |
| enclosure | 167 | 200 | 83.5% |
| efficiency_full_load_pct | 171 | 180 | 95.0% |
| insulation_class | 199 | 200 | 99.5% |
| service_factor | 198 | 199 | 99.5% |
| power_factor_pct | 169 | 179 | 94.4% |
| phase | 185 | 185 | 100.0% |
| nema_design_code | 180 | 184 | 97.8% |

## AC vs DC (final motor type)
| motor type | sheets | fields scored | accuracy |
|---|---|---|---|
| AC | 186 | 2762 | 96.2% |
| DC | 14 | 55 | 90.9% |

## Error sheets (0, scored all-missing)
- none

## Per sheet
| catalog | status | key fields | correct | unscored fields | unknown key labels |
|---|---|---|---|---|---|
| AFL3520A | done | 15 | 15 |  |  |
| AOM3458 | done | 15 | 14 |  |  |
| CCPX18526T | done | 15 | 13 |  |  |
| CCPX36646T | done | 15 | 15 |  |  |
| CD2007P-2 | done | 4 | 4 | catalog_number, rated_power_hp, voltage_v, frequency_hz, full_load_current_a, rated_speed_rpm, number_of_poles, efficiency_full_load_pct, power_factor_pct, phase, nema_design_code |  |
| CDP3443 | done | 4 | 3 | catalog_number, rated_power_hp, voltage_v, frequency_hz, full_load_current_a, rated_speed_rpm, number_of_poles, efficiency_full_load_pct, power_factor_pct, phase, nema_design_code |  |
| CDPT3585 | done | 4 | 4 | catalog_number, rated_power_hp, voltage_v, frequency_hz, full_load_current_a, rated_speed_rpm, number_of_poles, efficiency_full_load_pct, power_factor_pct, phase, nema_design_code |  |
| CDPX3436 | done | 4 | 3 | catalog_number, rated_power_hp, voltage_v, frequency_hz, full_load_current_a, rated_speed_rpm, number_of_poles, efficiency_full_load_pct, power_factor_pct, phase, nema_design_code |  |
| CDPX3555 | done | 4 | 3 | catalog_number, rated_power_hp, voltage_v, frequency_hz, full_load_current_a, rated_speed_rpm, number_of_poles, efficiency_full_load_pct, power_factor_pct, phase, nema_design_code |  |
| CDRX18544T-5 | done | 15 | 14 |  |  |
| CDRX251544T | done | 15 | 13 |  |  |
| CDRX282524T-5 | done | 15 | 14 |  |  |
| CDX1850 | done | 4 | 3 | catalog_number, rated_power_hp, voltage_v, frequency_hz, full_load_current_a, rated_speed_rpm, number_of_poles, efficiency_full_load_pct, power_factor_pct, phase, nema_design_code |  |
| CEBM3554T | done | 15 | 15 |  |  |
| CEBM3710T | done | 15 | 15 |  |  |
| CECG334020T | done | 5 | 4 | catalog_number, rated_power_hp, voltage_v, frequency_hz, full_load_current_a, number_of_poles, efficiency_full_load_pct, power_factor_pct, phase, nema_design_code |  |
| CECP3587T-5 | done | 15 | 15 |  |  |
| CECP3664T | done | 15 | 15 |  |  |
| CECP4104T-4 | done | 15 | 15 |  |  |
| CECR9254T | done | 15 | 15 |  |  |
| CEDM3556 | done | 15 | 14 |  |  |
| CEL11303 | done | 15 | 15 |  |  |
| CEM2528T | done | 15 | 14 |  |  |
| CEM3154T | done | 15 | 15 |  |  |
| CEM3157T | done | 15 | 12 |  |  |
| CEM3305T-G | done | 15 | 14 |  |  |
| CEM3538-BG | done | 15 | 15 |  |  |
| CEM3550T | done | 15 | 15 |  |  |
| CEM3554T-G | done | 15 | 15 |  |  |
| CEM3558 | done | 15 | 12 |  |  |
| CEM3711T | done | 15 | 13 |  |  |
| CEM3770T-5 | done | 15 | 9 |  |  |
| CESSWDM3613T-5 | done | 15 | 15 |  |  |
| CESWDM3714T | done | 15 | 15 |  |  |
| CEUHM3554T | done | 15 | 15 |  |  |
| CEWDM3546 | done | 15 | 15 |  |  |
| CEWDM3710T-5 | done | 15 | 15 |  |  |
| CEWDM4114T | done | 15 | 15 |  |  |
| CEWDNM3545-H | done | 15 | 14 |  |  |
| CFSWDM3546T-E | done | 15 | 15 |  |  |
| CFSWDM3713T-E | done | 15 | 15 |  |  |
| CFSWDM41902T | done | 15 | 15 |  |  |
| CFSWDM41904T | done | 15 | 15 |  |  |
| CPX21746T | done | 15 | 10 |  |  |
| CSPM3305T | done | 15 | 14 |  |  |
| CSPM3610T | done | 15 | 15 |  |  |
| CSSWDM3542-H | done | 15 | 15 |  |  |
| CWDL3510 | done | 15 | 15 |  |  |
| CXL050542A-50 | done | 15 | 13 |  |  |
| CXL05142-50 | done | 15 | 12 |  |  |
| CXM050742 | done | 15 | 14 |  |  |
| CXM14142T | done | 15 | 13 |  |  |
| CXT31254T-4 | done | 15 | 15 |  |  |
| CXT3252TS | done | 15 | 15 |  |  |
| D2020P | done | 4 | 4 | catalog_number, rated_power_hp, voltage_v, frequency_hz, full_load_current_a, rated_speed_rpm, number_of_poles, efficiency_full_load_pct, power_factor_pct, phase, nema_design_code |  |
| D5015P | done | 3 | 2 | catalog_number, rated_power_hp, voltage_v, frequency_hz, full_load_current_a, rated_speed_rpm, number_of_poles, efficiency_full_load_pct, service_factor, power_factor_pct, phase, nema_design_code |  |
| D50200RR-BV | done | 4 | 4 | catalog_number, rated_power_hp, voltage_v, frequency_hz, full_load_current_a, rated_speed_rpm, number_of_poles, efficiency_full_load_pct, power_factor_pct, phase, nema_design_code |  |
| D5040R | done | 4 | 4 | catalog_number, rated_power_hp, voltage_v, frequency_hz, full_load_current_a, rated_speed_rpm, number_of_poles, efficiency_full_load_pct, power_factor_pct, phase, nema_design_code |  |
| D51250R-BV | done | 4 | 4 | catalog_number, rated_power_hp, voltage_v, frequency_hz, full_load_current_a, rated_speed_rpm, number_of_poles, efficiency_full_load_pct, power_factor_pct, phase, nema_design_code |  |
| D5130R-BV | done | 4 | 4 | catalog_number, rated_power_hp, voltage_v, frequency_hz, full_load_current_a, rated_speed_rpm, number_of_poles, efficiency_full_load_pct, power_factor_pct, phase, nema_design_code |  |
| DRX18544T | done | 15 | 10 |  |  |
| DRX21724T | done | 15 | 13 |  |  |
| DRX40764T | done | 15 | 15 |  |  |
| EBM3714TY-DI | done | 15 | 15 |  |  |
| ECP3586T-4 | done | 15 | 15 |  |  |
| ECP4102T-5 | done | 15 | 15 |  |  |
| ECP44252T-4 | done | 15 | 15 |  |  |
| ECP63774TR-4 | done | 15 | 15 |  |  |
| ECP83660T-4 | done | 15 | 15 |  |  |
| ECP83663T-5 | done | 15 | 15 |  |  |
| ECP84115T-4 | done | 15 | 15 |  |  |
| ECP84313T-5 | done | 15 | 15 |  |  |
| ECP84407TR-5 | done | 15 | 15 |  |  |
| ECP844156TR-5 | done | 15 | 15 |  |  |
| ECR9106T | done | 15 | 15 |  |  |
| ECS100A1H1DF4 | done | 15 | 15 |  |  |
| ECS100A4H3EC4 | done | 14 | 14 | nema_design_code |  |
| ECS100T2H2DC4 | done | 15 | 13 |  |  |
| ECS100T4H3DC4 | done | 15 | 14 |  |  |
| ECS101T3K0P8DC4 | done | 15 | 15 |  |  |
| ECS101T3K0P8DD4 | done | 15 | 15 |  |  |
| ECTM3581T-G | done | 15 | 15 |  |  |
| ECTM4316T-5G | done | 15 | 15 |  |  |
| EFM2515T-G | done | 15 | 14 |  |  |
| EFM31112 | done | 15 | 14 |  |  |
| EFM3709T | done | 15 | 15 |  |  |
| EFM3710T | done | 15 | 15 |  |  |
| EFM4103T | done | 15 | 15 |  |  |
| EFM4114T | done | 15 | 15 |  |  |
| EFM4312T | done | 15 | 15 |  |  |
| EFM4403T | done | 15 | 15 |  |  |
| EGDM3615T | done | 15 | 15 |  |  |
| EHM2524T | done | 15 | 14 |  |  |
| EJMM2514T | done | 15 | 13 |  |  |
| EJMM3116T | done | 15 | 14 |  |  |
| EJMM4115T-G | done | 15 | 15 |  |  |
| EL3606T | done | 15 | 15 |  |  |
| EM2333T-5 | done | 15 | 15 |  |  |
| EM2334T-58 | done | 15 | 15 |  |  |
| EM2508T | done | 15 | 15 |  |  |
| EM2528T | done | 15 | 15 |  |  |
| EM2535T-5 | done | 15 | 15 |  |  |
| EM2550T | done | 15 | 13 |  |  |
| EM2558T-4 | done | 15 | 15 |  |  |
| EM30006 | done | 15 | 15 |  |  |
| EM31155 | done | 15 | 14 |  |  |
| EM3218T-57 | done | 15 | 15 |  |  |
| EM3311T-8G | done | 15 | 15 |  |  |
| EM3313T | done | 15 | 13 |  |  |
| EM3546-5 | done | 15 | 15 |  |  |
| EM3559 | done | 15 | 15 |  |  |
| EM3610T-5 | done | 15 | 15 |  |  |
| EM3613T-57 | done | 15 | 15 |  |  |
| EM4103T-58 | done | 15 | 15 |  |  |
| EM4104T | done | 15 | 15 |  |  |
| EM4108T-G | done | 15 | 15 |  |  |
| EM4110T-5G | done | 15 | 15 |  |  |
| EM4115T-58 | done | 15 | 15 |  |  |
| EM4314TS | done | 15 | 15 |  |  |
| EM4348T | done | 15 | 15 |  |  |
| EM4404T | done | 15 | 15 |  |  |
| EMM3559 | done | 15 | 13 |  |  |
| ERHM3162TA | done | 15 | 14 |  |  |
| FDL3516TM | done | 15 | 14 |  |  |
| FSWDM3546T-E | done | 15 | 15 |  |  |
| GDL1615T | done | 15 | 14 |  |  |
| GNEM2506T-G | done | 15 | 13 |  |  |
| IDVSM3774T-5 | done | 15 | 14 |  |  |
| IDVSM4407T-4 | done | 15 | 15 |  |  |
| IDVSM44304T-4 | done | 15 | 15 |  |  |
| IDVSNM3538 | done | 15 | 15 |  |  |
| IDWNM3546T | done | 15 | 15 |  |  |
| IDWNM3554T | done | 15 | 15 |  |  |
| JL3510A | done | 15 | 15 |  |  |
| JM3107 | done | 15 | 14 |  |  |
| JML1510T | done | 15 | 13 |  |  |
| JXL051522 | done | 15 | 14 |  |  |
| L3504M | done | 15 | 15 |  |  |
| L3510T | done | 15 | 15 |  |  |
| L3513-50 | done | 15 | 14 |  |  |
| L3514A | done | 15 | 15 |  |  |
| L3514TM | done | 15 | 14 |  |  |
| M1721T | done | 13 | 12 | efficiency_full_load_pct, power_factor_pct |  |
| M3454 | done | 15 | 15 |  |  |
| RL1209A | done | 15 | 14 |  |  |
| SPM31104 | done | 15 | 15 |  |  |
| SPM3116T | done | 15 | 15 |  |  |
| SPM3710T | done | 15 | 15 |  |  |
| SPM4308T | done | 15 | 15 |  |  |
| SPM44256T-4 | done | 15 | 15 |  |  |
| SUM73004SM-4 | done | 9 | 8 | rated_power_hp, voltage_v, full_load_current_a, rated_speed_rpm, efficiency_full_load_pct, power_factor_pct |  |
| SUM77504-4 | done | 11 | 9 | frequency_hz, rated_speed_rpm, efficiency_full_load_pct, power_factor_pct |  |
| UCC10150 | done | 15 | 13 |  |  |
| UCL3145 | done | 15 | 14 |  |  |
| UCL345 | done | 15 | 14 |  |  |
| UCLE1015 | done | 13 | 12 | efficiency_full_load_pct, power_factor_pct |  |
| UCME3145 | done | 13 | 13 | efficiency_full_load_pct, power_factor_pct |  |
| VAOM3560 | done | 15 | 15 |  |  |
| VEBM3558-D | done | 15 | 12 |  |  |
| VEBM3615T-D | done | 15 | 15 |  |  |
| VECP2334T-4 | done | 15 | 15 |  |  |
| VECP3581-4 | done | 15 | 15 |  |  |
| VECP3587T | done | 15 | 15 |  |  |
| VEFWDM3546 | done | 15 | 15 |  |  |
| VEJMM3154T | done | 15 | 15 |  |  |
| VEL11304 | done | 15 | 15 |  |  |
| VEL11307A | done | 15 | 12 |  |  |
| VEL11318 | done | 15 | 15 |  |  |
| VEM31158 | done | 15 | 15 |  |  |
| VEM3542 | done | 15 | 15 |  |  |
| VEM3714T | done | 15 | 14 |  |  |
| VEM4106T | done | 15 | 15 |  |  |
| VEM7073T | done | 15 | 14 |  |  |
| VESSWDM3558T | done | 15 | 14 |  |  |
| VESSWDM3611T-5 | done | 15 | 15 |  |  |
| VEUHM3546 | done | 15 | 15 |  |  |
| VEWDM3559T | done | 15 | 15 |  |  |
| VEWDM3611T | done | 15 | 13 |  |  |
| VFDM3542 | done | 15 | 13 |  |  |
| VFSWDL3506 | done | 15 | 15 |  |  |
| VFSWDM3709T-E | done | 15 | 15 |  |  |
| VFSWDNM3554T-E | done | 15 | 15 |  |  |
| VFSWDNM3554T-E-G | done | 15 | 15 |  |  |
| VFSWDNM3611T-4E | done | 15 | 15 |  |  |
| VJPFPM2547T | done | 15 | 13 |  |  |
| VJPFPM2551T | done | 15 | 13 |  |  |
| VP3575-14 | done | 4 | 4 | catalog_number, rated_power_hp, voltage_v, frequency_hz, full_load_current_a, rated_speed_rpm, number_of_poles, efficiency_full_load_pct, power_factor_pct, phase, nema_design_code |  |
| VP3588D | done | 4 | 4 | catalog_number, rated_power_hp, voltage_v, frequency_hz, full_load_current_a, rated_speed_rpm, number_of_poles, efficiency_full_load_pct, power_factor_pct, phase, nema_design_code |  |
| VPECP4313T | done | 15 | 15 |  |  |
| VSPM3546T | done | 15 | 15 |  |  |
| VSPM3611T | done | 15 | 15 |  |  |
| VUHM3538-5 | done | 15 | 14 |  |  |
| XM21122T | done | 15 | 14 |  |  |
| XT3032T-140 | done | 15 | 15 |  |  |
| XT3206T-5 | done | 15 | 15 |  |  |
| XT32502TS-4 | done | 15 | 15 |  |  |
| XT3252TS-5 | done | 15 | 15 |  |  |
| YPC344A | done | 14 | 13 | power_factor_pct |  |
| ZDVSCP2333T | done | 15 | 15 |  |  |
| ZDWNM3554T | done | 15 | 15 |  |  |

## Agent on these sheets
- cost $0.2573 ($0.00129/sheet), cached input 54.3%
- tool calls 223 (1.1/sheet)
- flags by type and cause:
  - check_fail / other: 16
  - contradiction / nameplate_vs_spec: 33
  - contradiction / other: 19
  - contradiction / perf_header_enclosure: 22
  - contradiction / printed_zero: 15
  - expected_variation / other: 357
  - image_read / other: 9
  - judgement / other: 4
  - judgement / sync_speed: 7
