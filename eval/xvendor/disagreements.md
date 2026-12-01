# Cross-vendor key disagreements (keyer A vs keyer B)

Recomputed by Claude Code from `keys_a/` and `keys_b/` (Dec 1). An earlier version of this file said 736/750
with 14 disagreements; that came from an inconsistent comparison and is replaced (Bhargavi, Dec 1).

| comparison | fields equal |
|---|---|
| exact strings | 659/750 (87.9%) |
| units ignored | 729/750 (97.2%) |
| the run's scoring rules (SEALS.md) | 750/750 |

"Units ignored": both values lower-cased, the unit words V, VAC, VDC, A, Hz, HP, kW, W, rpm, r/min, lb-ft, Nm,
kg, lb, °C and "%" removed, spaces collapsed; a field not_printed compares as "not printed".
The 70 fields equal only with units ignored differ in unit text alone ("230 V ; 460 V" vs "230 ; 460").

## The 21 differences with units ignored

All are notation, settled by the keying rules (SEALS.md): (4) NEMA design = the letter only; phase as printed;
(2) WEG 00218ET3EBM56CFL-S: the 60 Hz column only, service factor not_printed (its 60 Hz cell is blank).

| layout | code | field | A | B | final |
|---|---|---|---|---|---|
| ad_template | 0012SDSR41H-P | nema_design_code | Design B | B | B |
| ad_template | 0054SDSR42A-P | nema_design_code | Design B | B | B |
| ad_template | 114317.00 | nema_design_code | Design N | N | N |
| ad_template | 140822.00 | nema_design_code | Design B | B | B |
| ad_template | 191207.00 | nema_design_code | Design B | B | B |
| ad_template | MTR2-P50-1AB18 | nema_design_code | Design N | N | N |
| ad_template | MTRP-001-3BD36 | nema_design_code | Design B | B | B |
| ad_template | MTSN-1P5-3BD18R | nema_design_code | Design B | B | B |
| ad_template | Y366 | nema_design_code | Design A | A | A |
| ad_template | Y535 | nema_design_code | Design A | A | A |
| ad_template | Y575 | nema_design_code | Design A | A | A |
| ad_template | Y756SDSR41A-P | nema_design_code | Design B | B | B |
| teco | SUB_DJPP1_54 | phase | 3-PHASE | 3 | 3-PHASE |
| teco | SUB_GH0_34C | phase | 3-PHASE | 3 | 3-PHASE |
| teco | SUB_GH0_36C | phase | 3-PHASE | 3 | 3-PHASE |
| teco | SUB_GP0014G | phase | 3-PHASE | 3 | 3-PHASE |
| teco | SUB_NP0054 | phase | 3-PHASE | 3 | 3-PHASE |
| teco | SUB_NP0104 | phase | 3-PHASE | 3 | 3-PHASE |
| teco | SUB_S0_34 | phase | SINGLE PHASE | 1 | SINGLE PHASE |
| teco | SUB_XP1004 | phase | 3-PHASE | 3 | 3-PHASE |
| weg | 00218ET3EBM56CFL-S | service_factor | 1.15 ; 1.15 | 1.15 | not printed |

## Fields both keyers agreed on that a keying rule changed

WEG 00218ET3EBM56CFL-S prints 60 Hz and 50 Hz columns. Both keyers keyed every column; rule (2) keeps the 60 Hz
column only. Final values: voltage_v "230 ; 460", frequency_hz "60 Hz", full_load_current_a "5.44 A ; 2.72 A",
rated_speed_rpm "1745 rpm", efficiency_full_load_pct "86.5 %", power_factor_pct "0.80" (6 fields; the 7th,
service_factor, is in the table above). No other final value differs from both keyers.
