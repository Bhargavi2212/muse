"""Strict scorer (ported from research/phase0/run_phase0.py, Nov 27 version) and the page check (04-TRD §7).

Strict = the same set of values as the answer key: nothing missing, nothing extra. "extra" (every key value
present, more given) is reported as extra_in_doc when the extra numbers are printed on the sheet; "wrong" is
reported as doc_vs_db when every number Ember gave is printed on the sheet (the database, not Ember, differs).
Behaviour is Phase 0's; the only change is that the key's voltage is an argument instead of a module global
(Phase 1 plan Q12). Reproduced on Phase 0's agent2 outputs: tests/data/test_score_regression.py.
"""

import json
import re
from collections.abc import Sequence
from pathlib import Path

from backlog.models import MatchResult, ScoreLabel, ScoreRow, SheetScore

KEY_MAP = {  # answer-key label on baldor.com -> our field name (Phase 0)
    "Catalog Number": "catalog_number", "Output @ Frequency": "rated_power_hp",
    "Voltage @ Frequency": "voltage_v", "Frequency": "frequency_hz",
    "Current @ Voltage": "full_load_current_a", "Speed": "rated_speed_rpm",
    "Number of Poles": "number_of_poles", "Frame": "frame", "Enclosure": "enclosure",
    "Efficiency @ 100% Load": "efficiency_full_load_pct", "Insulation Class": "insulation_class",
    "Service Factor": "service_factor", "Power Factor": "power_factor_pct",
    "Phase": "phase", "Design Code": "nema_design_code",
}  # fmt: skip
FIELDS = list(KEY_MAP.values())
NUMERIC = {
    "rated_power_hp", "voltage_v", "frequency_hz", "full_load_current_a", "rated_speed_rpm",
    "number_of_poles", "efficiency_full_load_pct", "service_factor", "power_factor_pct", "phase",
}  # fmt: skip
PERCENT_FIELDS = {"efficiency_full_load_pct", "power_factor_pct"}
ENCLOSURE_MAP = {"XPFC": "TEFC", "XP": "TEFC", "XPNV": "TENV", "OPSB": "ODP", "OPEN": "ODP", "DP": "ODP"}
NOT_APPLICABLE = ("-", "--")
TOL_CURRENT = 0.02  # relative tolerances (Phase 0)
TOL_PERCENT = 0.005
TOL_OTHER = 0.001
TOL_ABS_FLOOR = 0.005
NUM = re.compile(r"\d*\.\d+|\d+")
TOKEN = re.compile(r"[a-z0-9]+")
THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}\b)")


def load_key(path: Path) -> tuple[dict[str, str], list[str]]:
    """Vendor product JSON → ({field: 'v1 ; v2'}, unknown labels). Values exactly as Phase 0 answer_key()."""
    data = json.loads(path.read_text(encoding="utf-8"))
    key: dict[str, str] = {}
    unknown: list[str] = []
    for attr in data.get("attributes", []):
        label = attr.get("text")
        field = KEY_MAP.get(label)
        if field:
            key[field] = " ; ".join(v.get("text", "") for v in attr.get("values", []) if v.get("text"))
        elif label:
            unknown.append(str(label))
    return key, unknown


def nums(s: str, before_at: bool = False) -> list[float]:
    parts = [p.split("@")[0] if before_at else p for p in re.split(r";|/", s)]
    return [float(x) for p in parts for x in NUM.findall(p.replace(",", ""))]


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def _clean(s: str) -> str:
    return re.sub(r"\([^)]*\)", " ", s)  # drop '(3.7 kW)'-style alternate units


def match(
    field: str, truth: str, pred: str, *, normalise: bool = False, key_voltage: str = ""
) -> MatchResult | None:
    """None (no key value), ok, missing, wrong or extra (Phase 0 strict rules)."""
    if not truth.strip():
        return None
    if truth.strip() in NOT_APPLICABLE:  # vendor DB says 'not applicable'
        return "ok" if pred.strip() in ("", "-", "--", "N/A", "NA") else "wrong"
    if not pred.strip():
        return "missing"
    if normalise and field == "enclosure":
        pred = ENCLOSURE_MAP.get(norm(pred).upper(), pred)
    full_truth = truth
    if field == "full_load_current_a":  # only REQUIRE currents at the rated voltages
        volts = {round(v) for v in nums(key_voltage, before_at=True)}
        parts = [
            x for x in truth.split(";") if not volts or any(round(v) in volts for v in nums(x.split("@")[-1]))
        ]
        truth = " ; ".join(parts) or truth
    if field in NUMERIC:
        t, p = nums(_clean(truth), before_at=True), nums(_clean(pred), before_at=True)
        allowed = nums(_clean(full_truth), before_at=True)
        if field == "phase":
            t = allowed = [x for x in t if x in (1, 3)] or t
        pct = field in PERCENT_FIELDS
        if pct:
            p = [x * 100 if x <= 1 else x for x in p]  # 0.78 == 78 %
        tol = TOL_CURRENT if field == "full_load_current_a" else TOL_PERCENT if pct else TOL_OTHER

        def close(a: float, b: float) -> bool:
            return abs(a - b) <= max(tol * abs(a), TOL_ABS_FLOOR)

        if not t or not all(any(close(a, b) for b in p) for a in t):
            return "wrong"
        return "ok" if all(any(close(b, a) for a in allowed) for b in p) else "extra"
    tv = {norm(x) for x in re.split(r";|/", truth) if norm(x)}
    pv = {norm(x) for x in re.split(r";|/", pred) if norm(x)}
    if not tv <= pv:
        return "wrong"
    return "ok" if pv == tv else "extra"


def _printed(text: str, number: str) -> bool:
    return re.search(r"(?<![\d.])" + re.escape(number) + r"(?!\d)", text) is not None


def in_document(doc_text: str, value: str) -> bool:
    """True if every number in `value` is printed somewhere in the document text (Phase 0)."""
    numbers = NUM.findall(value)
    return bool(numbers) and all(_printed(doc_text, n) for n in numbers)


def score_sheet(
    pred: dict[str, str], key: dict[str, str], doc_text: str, *, unknown_key_labels: Sequence[str] = ()
) -> SheetScore:
    """Score one sheet's values against its key; labels as Phase 0's report() (07 §2.1)."""
    rows = []
    voltage = key.get("voltage_v", "")
    for field in FIELDS:
        truth, value = key.get(field, ""), str(pred.get(field, ""))
        result = match(field, truth, value, key_voltage=voltage)
        if result is None:
            continue
        mapped = match(field, truth, value, normalise=True, key_voltage=voltage)
        printed = in_document(doc_text, value)
        label: ScoreLabel
        if result == "extra":
            label = "extra_in_doc" if printed else "wrong"
        elif result == "wrong":
            label = "doc_vs_db" if printed else "wrong"
        elif result == "missing":
            label = "missing"
        else:
            label = "ok"
        rows.append(
            ScoreRow(field=field, truth=truth, pred=value, result=label, result_mapped=mapped or "missing")
        )
    return SheetScore(
        rows=rows,
        n_key_fields=len(rows),
        unscored_fields=[f for f in FIELDS if not key.get(f, "").strip()],
        unknown_key_labels=list(unknown_key_labels),
    )


def page_check(value: str, page: int, page_texts: Sequence[str], from_image: bool) -> bool | None:
    """Does the value's evidence sit on its stated page (TRD §7, plan Q8)? None = blank value, not checked.

    Values with numbers: every number printed on that page (thousands separators ignored). Otherwise every
    word of the value is a whole word on that page ("F" doesn't match "Efficiency"). A value read from a page
    image passes if its page exists (the text layer can't confirm it). A value split over two pages fails on
    the one stated page; the check is per stated page.
    """
    if not TOKEN.search(value.lower()):
        return None  # blank, or nothing checkable such as "-"
    if not 1 <= page <= len(page_texts):
        return False
    if from_image:
        return True
    text = THOUSANDS.sub("", page_texts[page - 1])
    numbers = NUM.findall(THOUSANDS.sub("", value))
    if numbers:
        return all(_printed(text, n) for n in numbers)
    page_tokens = set(TOKEN.findall(text.lower()))
    return all(token in page_tokens for token in TOKEN.findall(value.lower()))
