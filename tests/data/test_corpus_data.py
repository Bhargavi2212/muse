"""The real corpus (Phase 2 U3; marked `data`): 3,433 motors, none missing; R1 trial avoids sealed + dev."""

from pathlib import Path

import pytest

from backlog import config, corpus, intake

SETTINGS = config.load_settings()
CODES = SETTINGS.repo_root / "eval" / "eval_codes.json"
pytestmark = [
    pytest.mark.data,
    pytest.mark.skipif(
        not (
            SETTINGS.corpus_dir.is_dir() and SETTINGS.corpus_manifest.is_file() and SETTINGS.dev_dir.is_dir()
        ),
        reason="CORPUS_DIR, CORPUS_MANIFEST or BACKLOG_DEV_DIR not found",
    ),
]


def _baldor() -> corpus.Corpus:
    manifests = intake.load_manifests(SETTINGS.corpus_manifest, SETTINGS.dc_manifest)
    return corpus.baldor_corpus(SETTINGS.corpus_dir, manifests)


def test_real_corpus_is_3433_with_none_missing() -> None:
    c = _baldor()
    assert len(c.refs) == 3433 and c.missing == []
    assert sum(r.on_dc_list for r in c.refs) == 156


def test_r1_trial_has_12_dc_and_no_sealed_or_dev_motor() -> None:
    """Spec §4 R1: --trial 100 --seed 20261128 --include-dc 12 --exclude-sealed --exclude-dev."""
    sealed = corpus.load_codes(CODES)
    dev = {p.stem for p in Path(SETTINGS.dev_dir).glob("*.pdf")}
    trial = corpus.select_trial(_baldor().refs, 100, 20261128, 12, sealed | dev)
    assert len(trial) == 100 and sum(r.on_dc_list for r in trial) == 12
    assert not {r.catalog.upper() for r in trial} & {c.upper() for c in sealed | dev}
