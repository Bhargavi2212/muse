# Page citations: is the value visibly printed on the page Ember cites?

Measured by `backlog page-citations` ($0), from the PDFs' own text boxes: a cited value counts as visible when at least one part of it (a two-speed rating's speeds can sit on different pages) is printed as a whole token inside the page's crop box; a one-character value doesn't count in the header or footer strip. Values read from a page image Ember asked for, and rotated pages, are counted apart. Blank values are not counted.

**Dev set (`eval-dev-c7ac409`, every field with a value): 374 of 389 cited values are visible on the cited page (96%).** Of the 5 cited values printed on the next or previous page, 0 are in the cited page's text layer outside its visible area. 104 of the visible values are one character (phase, poles, a class letter), matched anywhere in the page body.

| where the cited value is visibly printed | values | share |
|---|---|---|
| visible on cited page | 374 | 96% |
| read from a page image | 8 | 2% |
| on the next page | 5 | 1% |
| on another page | 2 | 1% |

**Flag sample (both sides of the 30 sampled flags of full-42060e7): 50 of 58 (86%).** Of the 7 cited values printed on the next or previous page, 7 are in the cited page's text layer outside its visible area. 10 of the visible values are one character (phase, poles, a class letter), matched anywhere in the page body.

| where the cited value is visibly printed | values | share |
|---|---|---|
| visible on cited page | 50 | 86% |
| on the next page | 7 | 12% |
| on another page | 1 | 2% |

Why a cited page can be off, where measured: in the flag sample (the full run's PDFs), the cited page carries the value from the neighbouring page in its text layer, outside the area a reader sees (counted above). Ember reads the text layer, so it can cite that page although a reader sees the value on the next one. On the dev set this is not the cause (counted above); those few values are not explained here. The values are right; the page a reader should open is the one where the value is visible. The stored answers are not changed.
