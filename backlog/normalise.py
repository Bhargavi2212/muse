"""Normalise one sheet's final answer for the store (Phase 2 U5; TRD §2.3 motor type, §2.5; 05 fields).

Pure (L1). Units are stored apart from values; numbers lose trailing zeros and unit words; multi-rating values
keep their order ("230/460", "13/6.5"; "//" separates frequency groups); a value that isn't clearly numeric
keeps its printed text. Enclosure: value_norm = family (Phase 0 map), explosion-proof = code starts with XP.
Motor type: Ember's if AC/DC, else the manifest fallback; Ember ≠ manifest AC → a code info flag.
"""

import logging
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any, Literal

from backlog.intake import _norm_catalog as catalog_key  # 03 §4: one catalog rule (intake.py stays frozen)
from backlog.models import AgentFinal, CodeFlag, FieldRow, MotorType
from backlog.score import ENCLOSURE_MAP, FIELDS, page_check

log = logging.getLogger(__name__)

HP_TO_KW = 0.7457  # TRD §2.5
KW_DECIMALS = 3
FIELD_UNITS = {  # TRD §2.5: HP, V, A, Hz, rpm, %
    "rated_power_hp": "HP",
    "voltage_v": "V",
    "frequency_hz": "Hz",
    "full_load_current_a": "A",
    "rated_speed_rpm": "rpm",
    "efficiency_full_load_pct": "%",
    "power_factor_pct": "%",
}
NUMERIC_FIELDS = frozenset(FIELD_UNITS) | {"number_of_poles", "service_factor", "phase"}
# kW is not stripped: a kW-only rating in the HP field stays as printed ("3.7 kW"), never mislabelled HP.
_UNIT_WORDS = re.compile(r"(?<![a-z])(?:hp|vac|vdc|volts?|v|hz|amps?|a|rpm|ph)(?![a-z])|%", re.IGNORECASE)
_RPM_SLASH = re.compile(r"r/min", re.IGNORECASE)  # before "/" splits ratings
_THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")  # "1,750" → "1750"
_NUMBER = re.compile(r"\d*\.?\d+")
_NUMERIC_PART = re.compile(r"^\d*\.?\d+(?:-\d*\.?\d+)?$")  # "230", "1.5", ranges like "208-230"


@dataclass
class Normalised:
    """What normalise adds to a stored sheet: the 15 field rows, code flags and derived sheet columns."""

    fields: list[FieldRow]
    code_flags: list[CodeFlag] = field(default_factory=list)
    sheet_extra: dict[str, Any] = field(default_factory=dict)


def _number(text: str) -> str:
    """'1.000' → '1', '60.00' → '60', '.5' → '0.5', '04' → '4'."""
    try:
        return f"{Decimal(text).normalize():f}"
    except InvalidOperation:  # not reachable for _NUMBER matches; kept as printed if it ever is
        return text


def normalise_value(field_name: str, raw: str) -> tuple[str, str]:
    """(value_norm, unit) for one field. Non-numeric fields: value as printed, trimmed (enclosure: family)."""
    value = raw.strip()
    unit = FIELD_UNITS.get(field_name, "")
    if field_name == "enclosure":
        return enclosure_family(value), unit
    if field_name not in NUMERIC_FIELDS or not value:
        return value, unit
    text = _RPM_SLASH.sub("rpm", re.sub(r"\([^)]*\)", " ", value))  # drop '(3.7 kW)'-style alternates
    text = _THOUSANDS.sub("", text)
    groups = []
    for group in text.split("//"):
        parts = []
        for part in re.split(r"[/;]", group):  # "2.4 A @ 230 V; 1.2 A @ 460 V" is two ratings too
            part = _UNIT_WORDS.sub(" ", part.split("@")[0]).strip()
            part = re.sub(r"\s*-\s*", "-", part)
            if not _NUMERIC_PART.match(part):
                return value, ""  # not clearly numeric ("-", "N/A", "3.7 kW"): as read, and no unit claimed
            parts.append(_NUMBER.sub(lambda m: _number(m.group(0)), part))
        groups.append("/".join(parts))
    return "//".join(groups), unit


def enclosure_family(code: str) -> str:
    """TRD §2.5: enclosure family via the Phase 0 map (XPFC→TEFC, XPNV→TENV, OPSB/OPEN/DP→ODP)."""
    key = code.strip().upper()
    return ENCLOSURE_MAP.get(key, key)


def explosion_proof(code: str) -> bool | None:
    """TRD §2.5: sheets.explosion_proof = enclosure code starts with XP; None when none is printed."""
    key = code.strip().upper()
    return key.startswith("XP") if key else None


def hp_to_kw(hp_norm: str) -> str:
    """kW (HP x 0.7457) for every number of a normalised HP value, keeping its shape:
    "1.5" → "1.119", "1/0.5" → "0.746/0.373", "3//2" → "2.237//1.491", "15-7.5" → "11.186-5.593".
    "" or a value that isn't normalised numbers (e.g. "3.7 kW" as printed) → "".
    """
    if not hp_norm or not all(_NUMERIC_PART.match(p) for g in hp_norm.split("//") for p in g.split("/")):
        return ""
    return _NUMBER.sub(lambda m: _number(str(round(float(m.group(0)) * HP_TO_KW, KW_DECIMALS))), hp_norm)


def resolve_motor_type(
    ember_value: str, fallback: Literal["AC", "unknown"] | None
) -> tuple[MotorType, Literal["ember", "manifest"]]:
    """TRD §2.3: Ember's AC/DC (any case) wins; else the manifest fallback (None → unknown)."""
    stated = ember_value.strip().upper()
    if stated in ("AC", "DC"):
        return stated, "ember"  # type: ignore[return-value]
    return (fallback or "unknown"), "manifest"


def motor_type_flag(
    ember_value: str, fallback: Literal["AC", "unknown"] | None, page: int
) -> CodeFlag | None:
    """TRD §2.3 / spec U5: Ember's stated type ≠ the manifest's AC → an info flag (judgement, cause other)."""
    stated = ember_value.strip().upper()
    if fallback != "AC" or stated not in ("AC", "DC") or stated == "AC":
        return None
    return CodeFlag(
        type="judgement", cause="other", field="motor_type",
        detail=f"Ember read motor type {stated} (page {page}); the AC manifest lists this catalog as AC",
        chosen_value=stated, chosen_page=page, other_value="AC", other_page=0,
    )  # fmt: skip


def derive_fields(final: AgentFinal, page_texts: list[str]) -> list[FieldRow]:
    """The 15 field rows (05 fields): normalised value + unit, page, from_image, judgement, page_check."""
    flagged: dict[str, set[str]] = {}
    for f in final["flags"]:
        flagged.setdefault(f["type"], set()).add(f["field"])
    rows = []
    for name in FIELDS:
        entry: Mapping[str, Any] = final["fields"].get(name) or {"value": "", "page": 0}
        raw, page = str(entry["value"]), int(entry["page"] or 0)
        norm, unit = normalise_value(name, raw)
        from_image = name in flagged.get("image_read", set())
        rows.append(FieldRow(
            field=name, value_raw=raw, value_norm=norm, unit=unit, page=page, from_image=from_image,
            judgement=name in flagged.get("judgement", set()), register_value=None,
            page_check=page_check(raw, page, page_texts, from_image),
        ))  # fmt: skip
    return rows


def normalise_sheet(
    final: AgentFinal, *, fallback: Literal["AC", "unknown"] | None, catalog_file: str, page_texts: list[str]
) -> Normalised:
    """Everything U5 adds for one done sheet: field rows, the motor-type flag, and derived sheet columns."""
    fields = derive_fields(final, page_texts)
    mt = final["motor_type"]
    motor_type, source = resolve_motor_type(mt["value"], fallback)
    flags = [f for f in [motor_type_flag(mt["value"], fallback, int(mt["page"] or 0))] if f is not None]
    by_name = {r["field"]: r for r in fields}
    extracted = catalog_key(by_name["catalog_number"]["value_raw"])
    if extracted and extracted != catalog_key(catalog_file):
        log.info(
            "%s: extracted catalog %s differs from the file name (03 §7)", catalog_file, extracted,
            extra={"event": "catalog_mismatch"},
        )  # fmt: skip
    extra = {
        "motor_type": motor_type,
        "motor_type_source": source,
        "catalog_extracted": extracted or None,
        "explosion_proof": explosion_proof(by_name["enclosure"]["value_raw"]),
    }
    return Normalised(fields=fields, code_flags=flags, sheet_extra=extra)
