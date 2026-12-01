"""Cross-vendor key templates and the seal (Phase 4 U2; CLAUDE.md §2.4/§2.5)."""

import hashlib
import json
from pathlib import Path

import pytest

from backlog import config, score
from backlog.errors import ConfigError
from backlog.evals import eval_xvendor as xv

HEADER = "code,layout,brand,keyed,demo_card,intake_ok,pages,sha256,url,path\n"


def _repo(tmp_path: Path, keyed: list[str]) -> config.Settings:
    repo = tmp_path / "repo"
    (repo / "eval" / "xvendor").mkdir(parents=True)
    lines = [f"{c},weg,WEG,y,,y,1,abc,https://x/{c}.pdf,cc/extra/WEG_AD_/{c}.pdf" for c in keyed]
    lines.append("UNKEYED,teco,TECO,,,y,1,abc,https://x/u.pdf,cc/extra/TECO/u.pdf")
    (repo / xv.MANIFEST).write_text(HEADER + "\n".join(lines) + "\n", encoding="utf-8")
    for f in xv.PROVENANCE_FILES:  # sealed with the keys
        (repo / f).write_text("[]\n" if f.suffix == ".json" else "rules\n", encoding="utf-8")
    for d in xv.PROVENANCE_DIRS:
        (repo / d).mkdir()
        for c in keyed:  # one file per keyed sheet, as in keys/
            (repo / d / f"weg__{c}.json").write_bytes(b"{}\n")
    return config.load_settings(
        env_file=repo / ".env", environ={"PHASE0_DIR": str(tmp_path / "p0")}, repo_root=repo
    )


def _fill(path: Path, **overrides: dict[str, object]) -> None:
    key = json.loads(path.read_text(encoding="utf-8"))
    for f in score.FIELDS:
        key["fields"][f]["value"] = "1"
    for f, entry in overrides.items():
        key["fields"][f].update(entry)
    path.write_text(json.dumps(key, indent=2) + "\n", encoding="utf-8")


def test_template_has_empty_fields_and_label_pages() -> None:
    texts = ["Catalog # : A1 Frame 56C Output 1 HP", "Efficiency 85 % Power factor 0.8 Insulation class F"]
    t = xv.key_template({"code": "A1", "layout": "weg", "brand": "WEG", "url": "u"}, texts)
    assert list(t["fields"]) == score.FIELDS
    assert all(e["value"] == "" and e["not_printed"] is False for e in t["fields"].values())
    assert t["fields"]["frame"]["label_pages"] == [1]
    assert t["fields"]["efficiency_full_load_pct"]["label_pages"] == [2]
    assert t["fields"]["insulation_class"]["label_pages"] == [2]
    assert t["fields"]["number_of_poles"]["label_pages"] == []
    assert xv.key_file_name({"code": ".2518ES1BW56C-S", "layout": "weg"}) == "weg__.2518ES1BW56C-S.json"


def test_seal_refuses_unfinished_keys_then_seals_once(tmp_path: Path) -> None:
    settings = _repo(tmp_path, ["A1", "B2"])
    keys = settings.repo_root / xv.KEYS_DIR
    keys.mkdir(parents=True)
    for code in ("A1", "B2"):
        template = xv.key_template({"code": code, "layout": "weg", "brand": "WEG", "url": "u"}, ["Frame"])
        (keys / f"weg__{code}.json").write_text(json.dumps(template, indent=2) + "\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="is empty and not marked not_printed"):
        xv.seal(settings)
    _fill(keys / "weg__A1.json", nema_design_code={"value": "", "not_printed": True})
    _fill(keys / "weg__B2.json", phase={"value": "3", "not_printed": True})
    with pytest.raises(ConfigError, match="has a value and not_printed"):
        xv.seal(settings)
    _fill(keys / "weg__B2.json", phase={"value": "3", "not_printed": False})
    digest, n = xv.seal(settings)
    expected = hashlib.sha256((keys / "weg__A1.json").read_bytes() + (keys / "weg__B2.json").read_bytes())
    assert (digest, n) == (expected.hexdigest(), 2)  # only keyed sheets; file-name order
    text = (settings.repo_root / xv.SEALS).read_text(encoding="utf-8")
    assert digest in text and "weg__A1.json" in text and "UNKEYED" not in text
    assert hashlib.sha256((settings.repo_root / xv.MANIFEST).read_bytes()).hexdigest() in text
    assert xv.SCORING_RULES in text and xv.SETTLEMENT_RULES in text  # rules fixed before the run
    assert xv.PROVENANCE in text and "settled by Bhargavi" not in text and "hand-checked" not in text
    assert "729/750" in xv.PROVENANCE and "736" not in xv.PROVENANCE  # recomputed (Dec 1)
    audit = settings.repo_root / xv.XV_DIR / "audit.json"
    assert hashlib.sha256(audit.read_bytes()).hexdigest() in text  # the provenance files are sealed too
    assert "eval/xvendor/keys_a/ (2 files" in text
    with pytest.raises(ConfigError, match="sealed once"):
        xv.seal(settings)


def test_seal_refuses_without_its_provenance_files(tmp_path: Path) -> None:
    settings = _repo(tmp_path, ["A1"])
    keys = settings.repo_root / xv.KEYS_DIR
    keys.mkdir(parents=True)
    _fill(_template(keys, "A1"))  # a valid key: the refusal comes from the provenance, not the key checks
    (settings.repo_root / xv.XV_DIR / "audit.json").unlink()
    with pytest.raises(ConfigError, match=r"audit\.json is missing"):
        xv.seal(settings)
    (settings.repo_root / xv.XV_DIR / "audit.json").write_text("[]\n", encoding="utf-8")
    keys_b = settings.repo_root / xv.XV_DIR / "keys_b"
    (keys_b / "weg__A1.json").rename(keys_b / "weg__OTHER.json")  # a keyer's file for another sheet
    with pytest.raises(ConfigError, match=r"keys_b/ has 1 keys, not the 1 keyed sheets' files"):
        xv.seal(settings)
    (keys_b / "weg__OTHER.json").unlink()  # an empty keyer folder
    with pytest.raises(ConfigError, match=r"keys_b/ has 0 keys"):
        xv.seal(settings)
    assert not (settings.repo_root / xv.SEALS).exists()
    (keys_b / "weg__A1.json").write_bytes(b"{}\n")
    xv.seal(settings)
    lines = "weg__A1.json " + hashlib.sha256(b"{}\n").hexdigest() + "\n"  # names are covered
    assert hashlib.sha256(lines.encode()).hexdigest() in (settings.repo_root / xv.SEALS).read_text("utf-8")


def test_seal_refuses_a_missing_key(tmp_path: Path) -> None:
    settings = _repo(tmp_path, ["A1"])
    (settings.repo_root / xv.KEYS_DIR).mkdir(parents=True)
    with pytest.raises(ConfigError, match="keys missing for 1 keyed sheets"):
        xv.seal(settings)


def test_xvendor_corpus_and_start_card(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    from backlog import corpus
    from backlog.api.app import create_app

    settings = _repo(tmp_path, ["A1"])
    manifest = settings.repo_root / xv.MANIFEST
    manifest.write_text(
        manifest.read_text(encoding="utf-8")
        + "A1,ad_template,WEG Electric,,,y,1,abc,https://x/a.pdf,cc/extra/Marathon_AD_/a1_cutsheet.pdf\n",
        encoding="utf-8",
    )
    for rel in ("cc/extra/WEG_AD_/A1.pdf", "cc/extra/Marathon_AD_/a1_cutsheet.pdf"):
        (tmp_path / "p0" / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / "p0" / rel).write_bytes(b"%PDF-1.4")
    found = corpus.xvendor_corpus(manifest, tmp_path / "p0")
    assert sorted(r.catalog for r in found.refs) == ["A1", "A1@cutsheet"]  # same motor, two documents
    assert found.missing == ["UNKEYED"] and all(r.motor_type_fallback is None for r in found.refs)
    config.use_settings(settings)
    try:
        cards = TestClient(create_app(settings), base_url="http://127.0.0.1").get("/corpora").json()
    finally:
        config.use_settings(None)
    card = next(c for c in cards if c["name"] == "xvendor")
    assert card["n_sheets"] == 3 and card["label"] == "Other vendors (1 keyed)"


def _template(keys: Path, code: str) -> Path:
    t = xv.key_template({"code": code, "layout": "weg", "brand": "WEG", "url": "u"}, ["Frame"])
    path = keys / f"weg__{code}.json"
    path.write_text(json.dumps(t, indent=2) + "\n", encoding="utf-8")
    return path


def test_seal_refuses_extra_files_bad_json_non_text_values_and_another_sheets_key(tmp_path: Path) -> None:
    settings = _repo(tmp_path, ["A1"])
    keys = settings.repo_root / xv.KEYS_DIR
    keys.mkdir(parents=True)
    a1 = _template(keys, "A1")
    _fill(a1)
    (keys / "weg__OLD.json").write_text("{}", encoding="utf-8")  # a template left from an earlier draw
    with pytest.raises(ConfigError, match=r"no keyed sheet.s key: weg__OLD.json"):
        xv.seal(settings)
    (keys / "weg__OLD.json").unlink()
    a1.write_text(a1.read_text(encoding="utf-8").replace('"value": "1"', '"value": 1', 1), encoding="utf-8")
    with pytest.raises(ConfigError, match="value must be text in quotes"):
        xv.seal(settings)
    _fill(a1)
    key = json.loads(a1.read_text(encoding="utf-8"))
    key["code"] = "B2"
    a1.write_text(json.dumps(key), encoding="utf-8")
    with pytest.raises(ConfigError, match="is not this sheet's"):
        xv.seal(settings)
    a1.write_text("{ not json", encoding="utf-8")
    with pytest.raises(ConfigError, match=r"weg__A1.json is not valid JSON"):
        xv.seal(settings)


def test_real_manifest_gives_unique_run_names() -> None:
    from backlog import corpus

    manifest = Path(__file__).parents[2] / xv.MANIFEST
    if not manifest.is_file():
        pytest.skip("no manifest in this checkout")
    found = corpus.xvendor_corpus(manifest, Path("no-phase0-here"))  # every PDF missing: names only
    assert len(found.missing) == len(set(found.missing)) > 150
    assert "MTSN-1P5-3BD18R@cutsheet" in found.missing and "MTSN-1P5-3BD18R@datasheet" in found.missing
