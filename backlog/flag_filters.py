"""Code-only filters: some of Ember's queued flags become info flags with their own cause (Bhargavi, Nov 29).

Pure (L1). Run after normalise on every done sheet (and re-run, $0, on stored answers). They never change what
Ember answered (sheets.final_json) and never remove a flag: a filtered flag stays visible as `info`, its
detail starting with "[filter <cause>; Ember: <type>/<cause>]". Ember's printed_zero flags and every flag
on the 9 expected dev contradictions stay queued (tests/data). Thresholds are not tuned: the physics bands
are as frozen at agent-v4.1, and current-falls-as-voltage-rises fails stay queued.

1. not_applicable: a DC motor's number_of_poles printed "0"/"00" (no poles on a DC armature): the field is
   blanked and its flags become info.
2. formatting: both values equal after normalise (units, leading zeros, punctuation).
3. rounding: equal (half-up) at the less precise print's precision, and that print has a decimal or the
   values are within 0.5% (Bhargavi, Nov 29: 1.15 vs 1.2 and 91.7 vs 92 are info; SF 1.15 vs 1 is not).
4. partial: one side prints a superset of the other's ratings (1760/875 vs 1760).
5. unit_kw: rated power printed in kW; the power balance, redone with kW, passes -> its check_fail is info.
6. wrong_branch: final motor type DC, an AC-only check fails, and the DC branch has no FAIL (a guard: 0 sheets
   in R2; CD1803R's FAIL was the DC branch itself, ratio 1.121).
"""

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from backlog.models import AgentFinal, Flag, MotorType
from backlog.normalise import HP_TO_KW, normalise_value
from backlog.physics import AC_ONLY_CHECKS, physics_check

COMPARED_TYPES = frozenset({"contradiction"})  # filters 1-4 act on contradictions (never printed_zero)
KEEP_CAUSES = frozenset({"printed_zero"})
NO_POLES = frozenset({"0", "00"})
ROUNDING_MAX_GAP = Decimal("0.005")  # Bhargavi, Nov 29: rounding with an integer print only within 0.5%
_NUM = re.compile(r"(?:(?<![\w.])-)?\d*\.?\d+")  # a sign only where it isn't a range (208-230)
_KW = re.compile(r"(?<![a-z])kw(?![a-z])", re.IGNORECASE)
POWER_WORDS = re.compile(r"power[ _-]?balance", re.IGNORECASE)
# rounding and partial compare ratings only: a frame or a code is not a list of ratings (review: 287-8AT)
RATING_FIELDS = frozenset(
    [
        "rated_power_hp",
        "voltage_v",
        "frequency_hz",
        "full_load_current_a",
        "rated_speed_rpm",
        "number_of_poles",
        "efficiency_full_load_pct",
        "service_factor",
        "power_factor_pct",
        "phase",
    ]
)
# wrong_branch: Ember's detail must name the AC-only check that failed (review: never a shared check)
AC_CHECK_WORDS = {
    "rated_speed_vs_synchronous": r"synchronous|slip",
    "power_balance": r"power[ _-]?balance|sqrt\(?3|\u221a3|ac formula",
    "power_factor_range": r"power[ _-]?factor",
    "poles_value": r"\bpoles?\b",
    "frequency_value": r"frequency|\bhz\b",
}


def _ratings(text: str) -> list[tuple[str, str]]:
    """(number, its operating point) for every rating: '5.6 A @ 230 V / 2.8 A @ 460 V' ->
    [('5.6', '230V'), ('2.8', '460V')]. The point after '@' is compared, never dropped (review)."""
    out: list[tuple[str, str]] = []
    for part in re.split(r"[/;]", text):
        value, _, point = part.partition("@")
        where = re.sub(r"[^A-Z0-9.]", "", point.upper())
        out += [(n, where) for n in _NUM.findall(re.sub(r"(?<=\d),(?=\d{3}\b)", "", value))]
    return out


def _all_numbers(text: str) -> list[str]:
    """Every rating number (the operating points after '@' left out)."""
    return [n for n, _ in _ratings(text)]


def _dec(text: str) -> Decimal | None:
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def _places(text: str) -> int:
    return len(text.split(".")[1]) if "." in text else 0


def same_formatting(field: str, a: str, b: str) -> bool:
    """Filter 2: equal after normalise, or after stripping punctuation and leading zeros."""
    if not a.strip() or not b.strip() or a.strip() == b.strip():
        return False
    # enclosure: compare the codes, never the family (XPFC vs TEFC is a real contradiction, 06 §1.1);
    # normalise drops what follows '@', so a value with an operating point is compared in full (review)
    plain = field != "enclosure" and "@" not in a + b
    if plain and normalise_value(field, a)[0] == normalise_value(field, b)[0]:
        return True
    return bool(_squash(a)) and _squash(a) == _squash(b)


def _squash(text: str) -> str:
    """Case, spaces and leading zeros dropped; '.', '/' and a '-' between digits kept (0.5 != 5, 1/2 != 12,
    208-230/460 != 208/230/460); a '-' next to a letter goes (286-TSC == 286TSC)."""
    t = re.sub(r"(?<=\d)-(?=\d)", "~", text.upper())
    return re.sub(r"[^A-Z0-9./~]", "", t).lstrip("0")


def same_when_rounded(a: str, b: str) -> bool:
    """Filter 3 (Bhargavi, Nov 29): every pair is equal at the less precise print's precision (half-up), AND
    either (a) the less precise print has at least one decimal, or (b) the values differ by <= 0.5%.

    0.75 vs 0.8, 1.15 vs 1.2, 91.70 vs 91.7 -> (a); 91.7 vs 92 -> (b); SF 1.15 vs 1, SF 1 vs 1.25 and
    current 2.300 vs 2 are different ratings and stay queued.
    """
    ra, rb = _ratings(a), _ratings(b)
    if (
        not ra
        or len(ra) != len(rb)
        or not all(_same_point(p, q) for (_, p), (_, q) in zip(ra, rb, strict=True))
    ):
        return False  # the same operating points, in the same order
    na, nb = [n for n, _ in ra], [n for n, _ in rb]
    for x, y in zip(na, nb, strict=True):
        dx, dy = _dec(x), _dec(y)
        if dx is None or dy is None:
            return False
        places = min(_places(x), _places(y))
        q = Decimal(1).scaleb(-places)
        if dx.quantize(q, rounding=ROUND_HALF_UP) != dy.quantize(q, rounding=ROUND_HALF_UP):
            return False
        close = abs(dx - dy) <= ROUNDING_MAX_GAP * max(abs(dx), abs(dy))
        if places < 1 and not close:
            return False
    return na != nb


def _same_point(p: str, q: str) -> bool:
    """Operating points agree: equal, or one side prints none ('5.6' vs '5.6 A @ 230 V')."""
    return p == q or not p or not q


def is_partial(a: str, b: str) -> bool:
    """Filter 4: one side's ratings are a strict, non-empty subset of the other's, each at the same
    operating point ('5.6 A @ 460 V' is not part of '5.6 A @ 230 V / 2.8 A @ 460 V')."""
    sa = {(d, p) for n, p in _ratings(a) if (d := _dec(n)) is not None}
    sb = {(d, p) for n, p in _ratings(b) if (d := _dec(n)) is not None}
    if not sa or not sb or len(sa) == len(sb):
        return False
    small, big = (sa, sb) if len(sa) < len(sb) else (sb, sa)
    return all(any(d == e and _same_point(p, q) for e, q in big) for d, p in small)


def _checks(fields: dict[str, str], motor_type: MotorType) -> dict[str, str]:
    """Check name -> worst result ("FAIL" beats the rest), for the DC/kW re-checks."""
    worst: dict[str, str] = {}
    for c in physics_check(fields, motor_type):
        if worst.get(c["check"]) != "FAIL":
            worst[c["check"]] = c["result"]
    return worst


def _ac_only_fail(values: dict[str, str], detail: str) -> bool:
    """Ember's detail names a check the DC branch doesn't run (physics.AC_ONLY_CHECKS), and on the AC branch
    that check fails. A shared check (efficiency, current falls) never counts."""
    ac = _checks(values, "AC")
    return any(
        ac.get(c) == "FAIL" and re.search(AC_CHECK_WORDS[c], detail, re.IGNORECASE) for c in AC_ONLY_CHECKS
    )


def _kw_as_hp(value: str) -> str | None:
    """'4.000 KW @ 50 HZ' -> '5.36' (HP), for the kW re-check; None if not a single kW rating."""
    if not _KW.search(value):
        return None
    nums = _all_numbers(value)
    if len(nums) != 1 or _dec(nums[0]) is None:
        return None
    return f"{float(nums[0]) / HP_TO_KW:.4f}"


def filter_cause(flag: Flag, final: AgentFinal, motor_type: MotorType) -> str | None:
    """The filter cause for one Ember flag, or None (the flag keeps its type, cause and status)."""
    values = {k: str((v or {}).get("value") or "") for k, v in final["fields"].items()}
    a, b = str(flag.get("chosen_value") or ""), str(flag.get("other_value") or "")
    if motor_type == "DC" and flag["field"] == "number_of_poles":
        printed = {values.get("number_of_poles", "").strip(), a.strip(), b.strip()} - {""}
        if printed and printed <= NO_POLES:
            return "not_applicable"
    if flag["type"] in COMPARED_TYPES and flag["cause"] not in KEEP_CAUSES:
        if same_formatting(flag["field"], a, b):
            return "formatting"
        if flag["field"] in RATING_FIELDS and same_when_rounded(a, b):
            return "rounding"
        if flag["field"] in RATING_FIELDS and is_partial(a, b):
            return "partial"
    if flag["type"] == "check_fail":
        hp = _kw_as_hp(values.get("rated_power_hp", ""))
        about_power = POWER_WORDS.search(str(flag.get("detail", ""))) is not None
        redone = (
            _checks({**values, "rated_power_hp": hp}, motor_type) if hp is not None and about_power else {}
        )
        original = _checks(values, motor_type).get("power_balance") if redone else None
        if original == "FAIL" and redone.get("power_balance") == "PASS":
            return "unit_kw"
        detail = str(flag.get("detail") or "")
        dc_passes = "FAIL" not in _checks(values, "DC").values()
        if motor_type == "DC" and _ac_only_fail(values, detail) and dc_passes:
            return "wrong_branch"  # Ember's fail names an AC-only check that fails; the DC branch passes
    return None


FILTER_NOTE = re.compile(r"\[filter ([a-z_]+); Ember: ([a-z_]+)/([a-z_]+)\] ")


def filter_note(cause: str, ember_type: str, ember_cause: str) -> str:
    """The prefix a filtered flag's detail starts with (Ember's own type and cause stay readable in it)."""
    return f"[filter {cause}; Ember: {ember_type}/{ember_cause}] "


def split_filter_note(detail: str) -> tuple[str, str, str] | None:
    """A filtered flag's stored detail as (Ember's type, cause, detail); None if it was not filtered."""
    m = FILTER_NOTE.match(detail)
    return None if m is None else (m.group(2), m.group(3), detail[m.end() :])


def apply(final: AgentFinal, motor_type: MotorType) -> tuple[list[dict[str, Any]], set[str]]:
    """(Ember's flags, filtered ones downgraded; fields to blank). Ember's answer itself is not changed."""
    out: list[dict[str, Any]] = []
    for flag in final["flags"]:
        cause = filter_cause(flag, final, motor_type)
        if cause is None:
            out.append(dict(flag))
        else:
            note = filter_note(cause, str(flag["type"]), str(flag["cause"]))
            out.append({**flag, "cause": cause, "detail": note + str(flag.get("detail", ""))})
    poles_entry: dict[str, Any] = dict(final["fields"].get("number_of_poles") or {})
    poles = str(poles_entry.get("value") or "").strip()
    blank = {"number_of_poles"} if motor_type == "DC" and poles in NO_POLES else set()
    return out, blank
