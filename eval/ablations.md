# Phase 0 ablations: what Ember was given, and how well it read the dev set

Copied from `research/phase0/summary.md` (SHA-256 `a358f1343f38ef2e4f07822762e7aa67247a9db63748ea0be5afc744100aeafb`, lines 5-17); variant meanings from `research/phase0/run_phase0.py` (`cover_pages`, `pdf_variant`, `body`) and `research/phase0/agent_phase0.py`. Dev set, strict scorer, Phase 0, before the product was built. Not re-run.

Earlier figures in docs/GATES.md's Phase 0 tables (for example the full PDF and the two spec pages) came from the first, lenient scorer (`research/phase0/lenient_nov26/summary_lenient_nov26.md`); this table is the strict rescore.

Total spend (ledger): $0.1576 (source line 3).

| what Ember was given | variant | effort | calls | fields scored | correct | missing | wrong | accuracy | +name mapping | avg $/sheet | avg input tok | avg reasoning tok | avg s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| the agent (agent_phase0.py): packet text + physics check, search, page image tools | agent | minimal | 26 | 381 | 369 | 0 | 6 | 96.9% (+2 doc≠DB, +4 extra-but-printed) | 98.4% | 0.00079 | 9247 | 346 | 4.7 |
| the agent with a revised prompt (agent_phase0.py variant agent2) | agent2 | minimal | 26 | 381 | 369 | 0 | 6 | 96.9% (+2 doc≠DB, +4 extra-but-printed) | 98.4% | 0.00076 | 8666 | 319 | 4.2 |
| the fewest pages (at most three) that mention every field, as PDF, v3 instructions | coverv3 | minimal | 26 | 381 | 368 | 2 | 6 | 96.6% (+3 doc≠DB, +2 extra-but-printed) | 98.2% | 0.00079 | 6150 | 273 | 9.1 |
| the whole PDF | full | minimal | 5 | 74 | 72 | 0 | 0 | 97.3% (+1 doc≠DB, +1 extra-but-printed) | 97.3% | 0.00271 | 25934 | 176 | 5.6 |
| the first PDF page only | p1 | low | 5 | 74 | 34 | 40 | 0 | 45.9% (+0 doc≠DB, +0 extra-but-printed) | 45.9% | 0.00055 | 2939 | 415 | 4.7 |
| the first PDF page only | p1 | minimal | 26 | 381 | 170 | 196 | 10 | 44.6% (+3 doc≠DB, +2 extra-but-printed) | 46.2% | 0.00043 | 2940 | 185 | 4.7 |
| the first two PDF pages | p12 | minimal | 5 | 74 | 61 | 12 | 0 | 82.4% (+1 doc≠DB, +0 extra-but-printed) | 82.4% | 0.00077 | 5861 | 241 | 5.3 |
| the spec page code picked, as PDF | spec | minimal | 26 | 381 | 305 | 52 | 7 | 80.1% (+15 doc≠DB, +2 extra-but-printed) | 81.4% | 0.00051 | 3265 | 251 | 13.6 |
| the two spec pages code picked, as PDF | spec2 | minimal | 26 | 381 | 347 | 14 | 6 | 91.1% (+10 doc≠DB, +4 extra-but-printed) | 92.4% | 0.00079 | 6150 | 258 | 21.6 |
| the two spec pages, v2 instructions | spec2v2 | minimal | 26 | 381 | 352 | 14 | 6 | 92.4% (+5 doc≠DB, +4 extra-but-printed) | 93.7% | 0.00077 | 6256 | 263 | 11.3 |
| the text layer only (no PDF), v3 instructions | textv3 | minimal | 26 | 381 | 367 | 2 | 6 | 96.3% (+2 doc≠DB, +4 extra-but-printed) | 97.9% | 0.00044 | 2547 | 309 | 2.6 |
