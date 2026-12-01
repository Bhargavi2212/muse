# F12 check: are Ember's mismatch reasons right? (13 of 62 checked)

Run `full-42060e7`, prompt `explain-v1:17caf3036f47` (TRD §2.7), explained Nov 30 by `backlog explain-mismatches` (62 flags, $0.0305 from the ledger). Ember's reasons on the 62: register_entry_error 33, different_rating_printed 22, sheet_revision 3, unit_or_format 2, unclear 2. "Verified" on a card only means the cited page prints the sheet's value; it says nothing about whether the reason is right. This check is about the reason.

## Method
- Sample (Bhargavi, Nov 30): 10 of the 33 register_entry_error flags, `random.Random(20261201).sample(sorted flag ids, 10)` → 9016, 9019, 9021, 9022, 9023, 9028, 9058, 9110, 9114, 9115; plus all 3 sheet_revision flags (9034, 9067, 9071).
- Checker: an independent Claude agent (not Ember; fresh context, $0), given each flag's PDF, the sheet value and page, the register value and source, and Ember's reason and text. It formed its own view from the whole PDF first (pdftotext / PyMuPDF text of every page; page images couldn't be rendered there, so text that exists only inside an image wasn't checked), then judged Ember's reason: CORRECT / WRONG / CAN'T TELL.
- Register values are the sealed keys (source `sealed`, loaded after `eval/sealed.lock`) and, for 9021, the dev keys.

## Result: the reason is right in 11 of 13 checked
| Ember's reason | checked | correct | wrong | can't tell |
|---|---|---|---|---|
| register_entry_error | 10 of 33 | 9 | 1 | 0 |
| sheet_revision | 3 of 3 | 2 (one weakly) | 1 | 0 |
| **total** | **13 of 36** | **11** | **2** | **0** |

The other 49 explanations (23 register_entry_error, 22 different_rating_printed, 2 unit_or_format, 2 unclear) are unchecked.

## Per flag
| flag | catalog | field | sheet / register | Ember | verdict | evidence (checker) |
|---|---|---|---|---|---|---|
| 9016 | CDRX18544T-5 | enclosure | XPFC / TEFC | register_entry_error | correct | p2 "Enclosure XPFC"; p5 "Enclosure: XPFC"; p7 drawing "…182-4TC XPFC…". No TEFC anywhere. |
| 9019 | CDRX282524T-5 | enclosure | XPFC / TEFC | register_entry_error | correct | p2 XPFC; p5 "Enclosure: XPFC"; p7 "HORZ XPFC 284-6TSC…". No TEFC. |
| 9021 | CDRX28324T | enclosure | XPFC / TEFC | register_entry_error | correct | p2 XPFC, "Division I"; p6, p8 "Enclosure: XPFC". No TEFC. |
| 9022 | CDX1850 | enclosure | XPFC / TEFC | register_entry_error | **wrong** (borderline): different_rating_printed | p7 drawing title "HOR X36DC 182-4CZ TEFC FACE MTD…"; footer "XPFC". TEFC is printed; Ember said it never appears. |
| 9023 | CECG334020T | rated_speed_rpm | 1800 / 3600 rpm | register_entry_error | correct | p2 "Nameplate Speed 1800", "Poles 08"; p3 "RPM 1800", 120 Hz. 3600 nowhere. |
| 9028 | CEM3157T | power_factor_pct | 77 / 82 | register_entry_error | correct | p3 "Power Factor 77"; p4 "PF 77"; p5 PF row "35 55 68 76 81 84 80". 82 not printed. |
| 9058 | CXM14142T | enclosure | XPFC / TEFC | register_entry_error | correct | p2 XPFC; p6, p8 "Enclosure: XPFC"; p10 "X-PROOF NAMEPLATE". No TEFC. |
| 9110 | VEL11307A | full_load_current_a | 6.8/3.4 A / 3.5 A @ 230 V; 7.0 A @ 115 V | register_entry_error | correct | p2 "3.400 A @ 230.0 V", "6.800 A @ 115.0 V"; p4 "AMP 6.8/3.4". 7.0 / 3.5 only as chart-axis ticks. |
| 9114 | VEM7073T | enclosure | XPFC / TEFC | register_entry_error | correct | p2 XPFC; p6, p8 "Enclosure: XPFC"; p10 "…XPFC 36M CL I-GP D". No TEFC. |
| 9115 | VESSWDM3558T | power_factor_pct | 77 / 81 | register_entry_error | correct | p3 "Power Factor 77"; p4 "PF 77"; p5 PF row "37 57 70 78 82 85 80". The only 81 is a temperature rise. |
| 9034 | CEM3711T | full_load_current_a | 23.2/11.6 A / 12.0 A @ 460 V; 24.1 A @ 230 V | sheet_revision | correct | p2 "23.200 A @ 230.0 V", "11.600 A @ 460.0 V"; p5 "AMPS 23.2/11.6". 24.1 / 12.0 not printed. |
| 9067 | ECS100T2H2DC4 | efficiency_full_load_pct | 90.4 % / 91.3 % | sheet_revision | correct (weak) | p2 "Efficiency @ 100% Load 90.4 %", "Revision D". 91.3 nowhere; nothing on the sheet separates this from register_entry_error. |
| 9071 | EFM31112 | full_load_current_a | 2.28/1.14 A / 1.21 A @ 460 V; 2.42 A @ 208/230 V | sheet_revision | **wrong**: different_rating_printed | p4 nameplate "AMP 2.42/1.21" = the register's values; p2 spec table 2.280 / 1.140. Ember said the sheet never shows them. |

## Also found (not about the reasons)
- Cited pages off: 9028 and 9115 cite page 2 for power factor; it is printed on pages 3-5. The page check still passed: it only looks for the number "77" somewhere on page 2, not for the power-factor label.
- Sheets that contradict themselves: EFM31112 (spec table 2.28/1.14 A vs nameplate 2.42/1.21 A); CEM3711T (motor types 3728M and 3730M, full-load amps 23.6/11.8 and 23.2/11.6).
- Possible register swap: the register's power factors for CEM3157T (82) and VESSWDM3558T (81) are each the other motor's 125%-load value. Could be a coincidence.

## How this may be quoted (Bhargavi, Nov 30)
Reason counts reach Evidence, the README or the video only with this check beside them: "reason correct in 11/13 checked (10 of 33 register entry errors, all 3 sheet revisions); the other 49 unchecked".
