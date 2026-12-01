"""The baseline template parser (Phase 4 U5): Baldor "Label | value" rows, no model."""

from backlog.baseline.template_parser import parse
from backlog.score import FIELDS

PACKET = """=== PAGE 1 ===
Customer information packet
=== PAGE 2 ===
CUSTOMER INFORMATION PACKET | CCPX18346T - 3HP, 1755//1465RPM, 3PH, 60HZ, 182TC, XPFC, F1
Specifications | Part Detail
Enclosure | XPFC | Revision | D
Frame | 182TC | Type | AC
Frequency | 50.00 Hz | Base
60.00 Hz | Status | PRD/A
Output @ Frequency | 2.000 HP @ 50 HZ | CD Diagram | CD0005
3.000 HP @ 60 HZ | Poles | 04
Phase | 3 | Leads | 9#16
Voltage @ Frequency | 230.0 V @ 60 HZ | Created date | 04-17-2019
460.0 V @ 60 HZ
Agency Approvals | UL
CSA EEV
Current @ Voltage | 8.200 A @ 230.0 V
4.100 A @ 460.0 V
Design Code | B
=== PAGE 3 ===
Efficiency @ 100% Load | 89.5 %
Insulation Class | F
Number of Poles | 4
Power Factor | 77
Service Factor | 1.00
Speed | 1755 rpm
=== PAGE 6 ===
Enclosure | TEFC
Speed | 1757 rpm
"""


def test_reads_each_label_once_with_continuation_lines() -> None:
    got = parse(PACKET)
    assert list(got) == FIELDS  # always the 15 fields
    assert got == {
        "catalog_number": "CCPX18346T",  # from the page header
        "rated_power_hp": "2.000 HP @ 50 HZ / 3.000 HP @ 60 HZ",  # continuation line with trailing pairs
        "voltage_v": "230.0 V @ 60 HZ / 460.0 V @ 60 HZ",
        "frequency_hz": "50.00 Hz / 60.00 Hz",
        "full_load_current_a": "8.200 A @ 230.0 V / 4.100 A @ 460.0 V",
        "rated_speed_rpm": "1755 rpm",  # the first value; the performance page's 1757 is never seen
        "number_of_poles": "4",
        "frame": "182TC",
        "enclosure": "XPFC",  # first printed; the TEFC header on page 6 is ignored (no second look)
        "efficiency_full_load_pct": "89.5 %",
        "insulation_class": "F",
        "service_factor": "1.00",
        "power_factor_pct": "77",
        "phase": "3",
        "nema_design_code": "B",
    }


def test_an_unknown_row_ends_a_continuation() -> None:
    got = parse("Voltage @ Frequency | 460 V\nAgency Approvals | UL\n230 V\n")
    assert got["voltage_v"] == "460 V"  # "230 V" follows an unknown label, not the voltage row


def test_a_sheet_without_the_template_gives_nothing() -> None:
    weg = "DATA SHEET\nThree-Phase Induction Motor - Squirrel Cage\nOutput : 5 HP\nFrequency : 60 Hz\n"
    assert parse(weg) == dict.fromkeys(FIELDS, "")


def test_page_footers_and_markers_end_a_value() -> None:
    """U5 review (GNEM2506T-G): a footer after the last current line was joined into the value."""
    packet = "Current @ Voltage | 33.000 A @ 230.0 V\n16.500 A @ 460.0 V\nPage 2 of 11\n=== PAGE 3 ===\n"
    got = parse(packet)
    assert got["full_load_current_a"] == "33.000 A @ 230.0 V / 16.500 A @ 460.0 V"
