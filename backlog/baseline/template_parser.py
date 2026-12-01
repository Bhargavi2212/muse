"""Baseline: a template parser for Baldor packets, no model (Phase 4 U5; 04-TRD CLI `backlog baseline`).

What a careful engineer would write without an agent: Baldor's spec pages print
"Label | value | Label | value" rows (the same labels as the answer keys, score.KEY_MAP); a value with several
ratings continues on the next lines ("Voltage @ Frequency | 230.0 V @ 60 HZ" then "460.0 V @ 60 HZ"). It takes
the FIRST printed value of each label, joins continuation lines with " / ", and reads the catalog number from
the page header. No physics check, no second look, no page images, no judgement: what it can't do is part of
the comparison.

Built with Claude Code (disclosed in the README); developed on the 26 dev sheets. One fix came from outside
them: the U5 review read the sealed packets' text (no keys, no scores) and found page footers ("Page 2 of
11") absorbed into a multi-rating value; footers and page markers now end a value. Then run once on the
sealed 200 and the cross-vendor sheets as written.
"""

import re

from backlog.score import KEY_MAP

# a label whose value can continue on the next lines (several ratings, each on its own line)
MULTI_LABELS = frozenset({"Frequency", "Output @ Frequency", "Voltage @ Frequency", "Current @ Voltage"})
HEADER = re.compile(r"CUSTOMER INFORMATION PACKET\s*\|\s*([A-Z0-9][A-Z0-9-]*)", re.IGNORECASE)
DIGIT = re.compile(r"\d")
# page furniture that ends any open value: "Page 2 of 11" footers and the packet's "=== PAGE n ===" markers
PAGE_LINE = re.compile(r"^\s*(Page \d+ of \d+|=== PAGE \d+ ===)\s*$", re.IGNORECASE)


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.split("|")]


def parse(packet: str) -> dict[str, str]:
    """Packet text (intake.packet_text) → {field: value} for the 15 fields; "" where no label was found."""
    found: dict[str, list[str]] = {}
    open_label: str | None = None  # the multi-rating label whose value may continue on the next line

    def take_pairs(cells: list[str], start: int) -> None:
        for i in range(start, len(cells) - 1, 2):
            label, value = cells[i], cells[i + 1]
            field = KEY_MAP.get(label)
            if field and field not in found and value:
                found[field] = [value]

    for line in packet.splitlines():
        if PAGE_LINE.match(line):
            open_label = None
            continue
        cells = _cells(line)
        if len(cells) < 2 and not (open_label and DIGIT.search(line)):
            open_label = None
            continue
        first = cells[0]
        if first in KEY_MAP:  # a row that starts with a known label
            already = KEY_MAP[first] in found
            take_pairs(cells, 0)
            open_label = first if first in MULTI_LABELS and not already else None
        elif open_label and DIGIT.search(first) and first not in KEY_MAP:  # the next rating of a multi value
            found[KEY_MAP[open_label]].append(first)
            take_pairs(cells, 1)
        else:  # a row of labels the template doesn't know
            open_label = None
            take_pairs(cells, 0)

    values = {field: " / ".join(vs) for field, vs in found.items()}
    header = HEADER.search(packet)
    if "catalog_number" not in values and header:
        values["catalog_number"] = header.group(1)
    return {field: values.get(field, "") for field in KEY_MAP.values()}
