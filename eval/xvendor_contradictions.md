# Cross-vendor: contradictions found by the keyers vs flagged by Ember

**Contradictions found by the keyers vs flagged by Ember: 0/4.**

The two keyers (Claude agents, not Ember) noted 4 sheets, among the 50 keyed, where the sheet contradicts itself.
For each one, checked by Claude Code on Dec 1 ($0, no API call) against run `xvendor-6971416` in the store:
- Ember's final value;
- every flag stored for the sheet, at any status, including `info`;
- Ember's tool calls;
- the packet text Ember was given (frozen v4.1 intake).

Ember flagged none of the 4, so no flag was filtered to `info` by any rule. In every case the second value is
printed only in a page image, either a page with no text layer or the nameplate picture, and Ember didn't open
that image. Ember never had both values in front of it.

| sheet | keyers' contradiction | Ember's value | is the other value in Ember's text? | page images Ember opened | Ember's flags on the field |
|---|---|---|---|---|---|
| WEG 00136ET3EW56CFL-S | 230/460 V (data sheet) vs 208-230/460 V (nameplate) | 230/460 V (p1) | No: "208-230/460" is not in the text (the keyers read it on the nameplate image). The text has a note "USABLE @208V 3.32A SF 1.00" on p1 | none | none |
| TECO SUB_DJPP1_54 | frame 145T (p2) vs 145JP (p1) | 145T (p2) | No: page 1 has no text layer (image only) | none | none |
| TECO SUB_XP1004 | EXPLOSION PROOF (p2) vs TEFC (p1) | EXPLOSION PROOF (p2) | No: page 1 has no text layer | p2 (to read the insulation class, garbled in the text) | none |
| TECO SUB_GH0_34C | 1/3 hp (p2) vs .33 hp (p1; formatting only) | 1/3 (p2) | No: page 1 has no text layer | none | a `check_fail` on rated_power_hp (open): the physics check read "1/3" as 1 HP; Ember's own detail says the FAIL is that artifact. Not about the .33 |

Honest limits (for Evidence and the write-up):
- **Contradictions:** on the cross-vendor sheets, Ember flagged 0 of the 4 contradictions the keyers found. In
  all 4, the second value is printed only in a page image Ember didn't open:
  - on the TECO submittals, page 1 has no text layer;
  - on the WEG sheet, the value is on the nameplate picture.

  Ember compares what it reads. It doesn't open every page image. So nothing here shows that Ember finds
  contradictions on other vendors' sheets; the Baldor contradiction numbers don't carry over.
- **Fractional horsepower:** the frozen physics check takes the first number of the HP value, so "1/3" and "1/2"
  HP count as 1 HP (backlog/physics.py, `_first`). In this run, 15 of the 24 queued `check_fail` flags are on
  rated_power_hp of 1/3 or 1/2 HP motors.
  - In 13 of them, Ember's own flag detail says the power-balance FAIL comes from the checker reading the
    fraction as 1 HP.
  - In 2, it blames the three-phase formula used on a single-phase motor.

  Either way these are false flags from our checker, not contradictions in the sheets. The physics check is
  frozen with agent-v4.1 and is not changed here.

Sources: the store (sheets.final_json, flags, tool_calls) and the packet text rebuilt from each PDF with the
frozen intake. This file stands next to eval/xvendor_results.md, which is fixed by the SHA-256 in
eval/xvendor.lock and not edited.
