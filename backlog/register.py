"""Register: load rows (TRD §2.6) and compare a sheet against them (TRD §2.5 rules 1-4) (Phase 2 U6).

Rows come from vendor-database answer keys (03 §4): the 26 dev keys always; the 200 sealed keys only after
`eval/sealed.lock` (CLAUDE.md §2.5; the store also refuses sealed rows without it). A key's values are mapped
exactly as Phase 0's answer_key() (score.KEY_MAP, multiple values joined with " ; "); `product_key` is the
in-memory twin of `score.load_key` (score.py is frozen at agent-v4) and a test keeps the two equal.
Register matching uses the sheet's extracted catalog, normalised (03 §4).
"""

import csv
import json
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from backlog import config, intake
from backlog.errors import ConfigError, SealViolation
from backlog.intake import _norm_catalog as catalog_key  # 03 §4: one catalog rule
from backlog.models import CodeFlag, FieldRow, RegisterRow, StoredFlagCause, StoredFlagType
from backlog.normalise import enclosure_family, explosion_proof
from backlog.score import KEY_MAP, match
from backlog.store import SEALED_SOURCE, Store

DEV_SOURCE = "Baldor product database (saved Nov 26)"  # TRD §2.6
CSV_COLUMNS = ("catalog", "field", "value", "source")  # TRD §2.6 register-load csv
REGISTER_FLAG_TYPES = (
    "register_mismatch",
    "expected_variation",
)  # what compare makes (and re-compare replaces)
LOAD_TABLE_PAGE = re.compile(r"load characteristics|performance", re.IGNORECASE)  # TRD §2.5 rule 3
LOAD_TABLE_LINE = {  # TRD §2.5 rule 3: the four fields, and the row label their table line starts with
    "rated_speed_rpm": re.compile(r"^\s*speed\b", re.IGNORECASE),
    "full_load_current_a": re.compile(r"^\s*line\s+amperes\b", re.IGNORECASE),
    "efficiency_full_load_pct": re.compile(r"^\s*efficiency\b", re.IGNORECASE),
    "power_factor_pct": re.compile(r"^\s*power\s+factor\b", re.IGNORECASE),
}
_NUM = re.compile(r"\d*\.\d+|\d+")


# --- loading (TRD §2.6) ------------------------------------------------------------------------------------
def register_catalog(catalog: str) -> str:
    """The catalog key register rows are stored and matched under (03 §4: upper-case, no spaces)."""
    return catalog_key(catalog)


def product_key(data: Mapping[str, Any]) -> dict[str, str]:
    """A Baldor product object → {field: 'v1 ; v2'}, exactly as score.load_key / Phase 0 answer_key()."""
    key: dict[str, str] = {}
    for attr in data.get("attributes", []):
        field = KEY_MAP.get(attr.get("text"))
        if field:
            key[field] = " ; ".join(v.get("text", "") for v in attr.get("values", []) if v.get("text"))
    return key


def _rows(catalog: str, key: Mapping[str, str], source: str) -> list[RegisterRow]:
    cat = catalog_key(catalog)
    return [RegisterRow(catalog=cat, field=f, value=v, source=source) for f, v in key.items() if v]


def load_dev(dev_dir: Path) -> list[RegisterRow]:
    """`register-load dev`: each `<catalog>.json` next to a dev PDF, keyed by its Catalog Number or file."""
    rows: list[RegisterRow] = []
    for path in sorted(dev_dir.glob("*.json")):
        if path.with_suffix(".pdf").is_file():
            key = product_key(json.loads(path.read_text(encoding="utf-8")))
            rows += _rows(key.get("catalog_number") or path.stem, key, DEV_SOURCE)
    return rows


RUN_SOURCE_PREFIX = "run:"  # 05 register: source `run:<run_id>` = that run's accepted values (Phase 4 U4)
# a field whose sheet still has one of these open is not an accepted value (the sheet disputes itself or
# fails a check); an open register_mismatch is about the register, not the reading, so it doesn't count
UNSETTLED_TYPES = ("contradiction", "check_fail")


def load_run(store: Store, run_id: str) -> list[RegisterRow]:
    """`register-load run <run_id>` (Phase 4 U4): each done sheet's field values as they stand after review
    (reviewer resolutions included), source `run:<run_id>`. Left out: empty values and fields with an open
    contradiction or check_fail flag (not accepted yet)."""
    if store.run(run_id) is None:
        raise ConfigError(f"no run {run_id} in the store")
    rows: list[RegisterRow] = []
    for sheet in store.sheets(run_id, status="done"):
        unsettled = {
            r[0]
            for r in store.conn.execute(
                "SELECT DISTINCT field FROM flags WHERE sheet_id = ? AND status = 'open'"
                f" AND type IN ({', '.join('?' for _ in UNSETTLED_TYPES)})",
                (sheet["id"], *UNSETTLED_TYPES),
            )
        }
        values = {
            f["field"]: f["value_raw"] for f in store.field_rows(sheet["id"]) if f["field"] not in unsettled
        }
        rows += _rows(sheet["catalog_extracted"] or sheet["catalog_file"], values, RUN_SOURCE_PREFIX + run_id)
    # one row per catalog + field (the register's key): a catalog read twice in the run keeps its last sheet
    return list({(r["catalog"], r["field"]): r for r in rows}.values())


def load_csv(path: Path) -> list[RegisterRow]:
    """`register-load csv <file>`: columns catalog,field,value,source (a plant's own register)."""
    with path.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if tuple(reader.fieldnames or ()) != CSV_COLUMNS:
            raise ConfigError(f"{path}: columns must be {','.join(CSV_COLUMNS)}, got {reader.fieldnames}")
        rows = list(reader)
    unknown = sorted({r["field"] for r in rows} - set(KEY_MAP.values()))
    if unknown:
        raise ConfigError(f"{path}: unknown fields {unknown}; use the 15 field names (TRD §2.3)")
    if any(r["source"] == SEALED_SOURCE for r in rows):
        raise SealViolation(f'{path}: source "{SEALED_SOURCE}" is reserved for the sealed keys')
    return [
        RegisterRow(catalog=catalog_key(r["catalog"]), field=r["field"], value=r["value"], source=r["source"])
        for r in rows
        if r["value"].strip()
    ]


def load_sealed(settings: config.Settings) -> list[RegisterRow]:
    """`register-load --sealed`: refused unless eval/sealed.lock exists (CLAUDE.md §2.5, TRD §2.6).

    The file is a JSON object of 200 entries, catalog → {code, description, source, retrieved, attributes}
    (plan review §A Q2). It is opened only after the lock check.
    """
    if not settings.sealed_lock.exists():
        raise SealViolation(f"register-load --sealed refused: {settings.sealed_lock} does not exist")
    data = json.loads(settings.sealed_keys.read_text(encoding="utf-8"))
    rows: list[RegisterRow] = []
    for catalog, product in sorted(data.items()):
        rows += _rows(catalog, product_key(product), SEALED_SOURCE)
    return rows


# --- compare (TRD §2.5) ------------------------------------------------------------------------------------
def in_load_table(field: str, value: str, page_texts: Sequence[str]) -> bool:
    """Rule 3: each register number is on a load-table / performance-test line for the same property.

    The page must mention "Load Characteristics" or "Performance"; the line must start with the row label
    (Speed / Line amperes / Efficiency / Power Factor). Text after "@" (a rated voltage) is not a value.
    """
    numbers = [n for part in value.split(";") for n in _NUM.findall(part.split("@")[0])]
    label = LOAD_TABLE_LINE.get(field)
    if not numbers or label is None:
        return False
    lines = [
        ln
        for text in page_texts
        if LOAD_TABLE_PAGE.search(text)
        for ln in text.splitlines()
        if label.search(ln)
    ]
    printed = {float(x) for ln in lines for x in _NUM.findall(ln)}
    return all(float(n) in printed for n in numbers)  # as numbers: register "32.600 A" == table "32.6"


def compare(
    fields: Sequence[FieldRow], register_rows: Sequence[RegisterRow], page_texts: Sequence[str]
) -> list[CodeFlag]:
    """TRD §2.5 rules 1-4, first match wins, per field with a register row; returns the code-made flags.

    1 equal (strict scorer tolerances) → nothing. 1b every register value matches and the sheet prints more
    ratings (scorer "extra") → info `register_partial`. 2 enclosure: same family and explosion-proof status →
    info `enclosure_naming`, else `register_mismatch` (never rule 3). 3 one of the 4 load-table fields with
    the register value on its table line → `expected_variation` (info). 4 otherwise `register_mismatch`.
    """
    flags: list[CodeFlag] = []
    for source in sorted({r["source"] for r in register_rows}):  # each register is compared on its own
        flags += _compare_source(fields, [r for r in register_rows if r["source"] == source], page_texts)
    return flags


def _compare_source(
    fields: Sequence[FieldRow], register_rows: Sequence[RegisterRow], page_texts: Sequence[str]
) -> list[CodeFlag]:
    by_field = {r["field"]: r for r in register_rows}
    voltage = by_field["voltage_v"]["value"] if "voltage_v" in by_field else ""
    flags: list[CodeFlag] = []
    for row in fields:
        reg = by_field.get(row["field"])
        if reg is None:
            continue
        name, value, truth = row["field"], row["value_raw"], reg["value"]
        result = match(name, truth, value, key_voltage=voltage)
        if result == "ok":  # rule 1
            continue
        detail = f"register ({reg['source']}) says {truth!r}; the sheet prints {value!r}"
        kind: StoredFlagType = "register_mismatch"
        cause: StoredFlagCause = "other"
        if result == "extra":  # rule 1b (Bhargavi, Nov 28): every register value matches, the sheet has more
            cause, detail = "register_partial", f"the sheet prints more ratings than the register; {detail}"
        elif name == "enclosure":  # rule 2
            same_family = enclosure_family(value) == enclosure_family(truth)
            if value.strip() and same_family and explosion_proof(value) == explosion_proof(truth):
                cause, detail = "enclosure_naming", f"same family {enclosure_family(value)}; {detail}"
        elif in_load_table(name, truth, page_texts):  # rule 3
            kind, detail = "expected_variation", f"register value is in the sheet's load table; {detail}"
        flags.append(
            CodeFlag(
                type=kind,
                cause=cause,
                field=name,
                detail=detail,
                chosen_value=value,
                chosen_page=row["page"],
                other_value=truth,
                other_page=0,
            )
        )
    return flags


def with_register_values(fields: Sequence[FieldRow], register_rows: Sequence[RegisterRow]) -> list[FieldRow]:
    """Plan Q17: each field with a register row carries its register value (shown on Sheet detail).

    With rows from more than one register, the value shows each, as `value [source]` joined by " | ".
    """
    values: dict[str, list[RegisterRow]] = {}
    for r in sorted(register_rows, key=lambda r: r["source"]):
        values.setdefault(r["field"], []).append(r)
    by_field = {
        f: rs[0]["value"] if len(rs) == 1 else " | ".join(f"{r['value']} [{r['source']}]" for r in rs)
        for f, rs in values.items()
    }
    out = []
    for f in fields:
        row = FieldRow(**f)
        row["register_value"] = by_field.get(f["field"], f["register_value"])
        out.append(row)
    return out


def compare_run(store: Store, run_id: str, source: str | None = None) -> tuple[int, int]:
    """`backlog register-compare <run_id>` (TRD §2.6): re-run rules 1-4 on stored results, code only ($0).

    Replaces each done sheet's unresolved register flags and register values; resolved flags are kept, and a
    field whose register flag was already resolved gets no new one.

    With `source` (revisions, Phase 4 U4: `run:full-42060e7`), only that register counts, and only its own
    flags are replaced (found by "register (<source>) says" in the detail): flags and register values from
    the other registers (dev, plant, sealed) are left exactly as they are. Without it, every register but
    the `run:` ones (store.register_rows), and their flags are left alone. Returns (sheets, flags made).
    """
    mark = f"register ({source}) says" if source is not None else None  # = _compare_source's detail
    runs = None if source is not None else f"register ({RUN_SOURCE_PREFIX}"  # a plain compare keeps those
    sheets, made = 0, 0
    for sheet in store.sheets(run_id, status="done"):
        catalog = sheet["catalog_extracted"] or catalog_key(sheet["catalog_file"])
        if source is None:
            rows = store.register_rows(catalog)
        else:
            rows = [r for r in store.register_rows(catalog, with_runs=True) if r["source"] == source]
        if not rows:  # no register for this sheet: clear stale values and register flags, read no PDF
            if source is None:
                store.set_register_values(sheet["id"], {})
            store.replace_code_flags(
                sheet["id"], [], types=REGISTER_FLAG_TYPES, detail_has=mark, detail_lacks=runs
            )
            sheets += 1
            continue
        fields = store.field_rows(sheet["id"])
        pages = intake.page_texts(intake.packet_text(Path(sheet["path"])))
        resolved_sql = (
            "SELECT field FROM flags WHERE sheet_id = ? AND source = 'code'"
            " AND status NOT IN ('open', 'info')"
            f" AND type IN ({', '.join('?' for _ in REGISTER_FLAG_TYPES)})"
        )
        args: list[Any] = [sheet["id"], *REGISTER_FLAG_TYPES]
        if mark is not None:  # a flag resolved against another register doesn't hide this one's
            resolved_sql += " AND instr(detail, ?) > 0"
            args.append(mark)
        if runs is not None:
            resolved_sql += " AND instr(detail, ?) = 0"
            args.append(runs)
        resolved = {r[0] for r in store.conn.execute(resolved_sql, args)}
        flags = [f for f in compare(fields, rows, pages) if f["field"] not in resolved]
        if source is None:  # Sheet detail's register values stay those of the plant's registers
            carried = with_register_values(fields, rows)
            store.set_register_values(sheet["id"], {f["field"]: f["register_value"] for f in carried})
        store.replace_code_flags(
            sheet["id"], flags, types=REGISTER_FLAG_TYPES, detail_has=mark, detail_lacks=runs
        )
        sheets, made = sheets + 1, made + len(flags)
    return sheets, made
