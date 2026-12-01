# Cost, from the ledger

Every Ember call goes through backlog/ember.py, which writes one ledger line per billed or assumed-billed attempt (any failed attempt counts as billed, CLAUDE.md §2.3). The ledger itself (DATA_DIR/ledger.jsonl) is not committed; this file is written from it by `backlog cost-summary`.

**Project total: $5.5411** (Phase 0 opening balance $0.1576 + $5.3835 over 8,444 Ember attempts, 44 of them assumed billed, of which 26 were HTTP 401 key errors that were probably never charged: the total is conservative). Hard stop $8.00.

**Full run `full-42060e7` (the agent's calls): $4.4158 for 3,433 sheets = $0.00129/sheet = $1.29 per 1,000 sheets**; cached share of input tokens 54.5%.

Full-run tokens: input 45,946,516 (cached 25,063,072), output 4,454,453 (reasoning 1,445,872).

All tokens: input 56,256,162 (cached 29,886,184, 53.1%), output 5,129,857 (reasoning 1,662,543).

## Per run
| run | purpose | attempts | assumed billed | $ | input tokens | cached | cached share | output | reasoning |
|---|---|---|---|---|---|---|---|---|---|
| full-42060e7 | agent | 7,130 | 0 | $4.4158 | 45,946,516 | 25,063,072 | 54.5% | 4,454,453 | 1,445,872 |
| trial-31d985e-100 | agent | 353 | 0 | $0.3696 | 4,762,756 | 2,011,068 | 42.2% | 172,778 | 45,516 |
| xvendor-6971416 | agent | 360 | 3 | $0.2175 | 2,423,136 | 1,239,124 | 51.1% | 176,239 | 63,015 |
| trial-d954298-100 | agent | 237 | 15 | $0.1816 | 1,413,474 | 599,948 | 42.4% | 135,767 | 43,746 |
| full-42060e7 | register_explain | 62 | 0 | $0.0305 | 232,274 | 15,792 | 6.8% | 17,590 | 12,351 |
| eval-dev-a09ce02 | agent | 53 | 0 | $0.0294 | 273,450 | 153,468 | 56.1% | 33,533 | 10,142 |
| eval-dev-ad862d3 | agent | 53 | 0 | $0.0276 | 275,721 | 170,212 | 61.7% | 32,803 | 9,457 |
| eval-dev-aaaee97 | agent | 26 | 26 | $0.0260 | 0 | 0 | - | 0 | 0 |
| eval-dev-002c128 | agent | 53 | 0 | $0.0238 | 275,774 | 215,464 | 78.1% | 33,760 | 9,357 |
| eval-dev-c7ac409 | agent | 53 | 0 | $0.0231 | 281,773 | 230,708 | 81.9% | 34,184 | 10,069 |
| folder-0366aa5-revisions-14 | agent | 31 | 0 | $0.0184 | 177,020 | 88,836 | 50.2% | 18,529 | 5,830 |
| eval-dev-corpus-d954298 | agent | 28 | 0 | $0.0179 | 180,334 | 97,144 | 53.9% | 18,456 | 5,857 |
| folder-0366aa5-revisions-14 | register_explain | 5 | 0 | $0.0021 | 13,934 | 1,348 | 9.7% | 1,765 | 1,331 |
