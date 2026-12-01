# Marking Ember's flags against the PDF

Input: /mnt/user-data/uploads/muse/datasheet-backlog/eval/flag_sample.csv (30 rows). Each row is one flag an AI system (Ember) raised on a Baldor motor datasheet. The PDF for row X is /mnt/user-data/uploads/muse/phase0/cc/pdf/<catalog>.pdf . Read the PDF pages yourself (Read tool, `pages` parameter). Ember's text is a CLAIM to verify, not evidence. Do not use the web or any other folder.

For every row decide:

- **real** (y/n)
  - contradiction: y if the sheet really prints both values (chosen_value on chosen_page, other_value on other_page, or wherever you find them) for this field, so the sheet disagrees with itself. n if Ember misread a side, a value isn't printed where claimed, or the two values don't actually conflict (e.g. one is clearly a different quantity).
  - check_fail: y if the sheet's own printed values really fail the named physics check as stated. n if Ember misread a value, or the check doesn't apply to this motor (e.g. the two currents are for different frequencies, not voltages).
  - register_mismatch: y if the sheet really prints Ember's value for this field and it differs from the register value given in other_value. Don't judge which side is right.
- **worth_review** (y/n): would a maintenance planner want to look at this before trusting the value in their asset register? y = the difference could change a decision (replacement motor, spare part, protection setting, hazardous-area use, efficiency compliance). n = harmless (e.g. a packet header rounding vs nameplate rpm of a few rpm, a near-threshold rounding failure, a check that doesn't apply). If real = n, worth_review = n.
- **note**: what the PDF actually shows, with page numbers (one or two sentences).

Write /home/claude/xk/<OUT>.json as a list of 30 objects: {"n": 1, "flag_id": 821, "real": "y", "worth_review": "n", "note": "..."} in row order. Then reply with counts (real y/n, worth_review y/n) and the rows you were unsure about.
