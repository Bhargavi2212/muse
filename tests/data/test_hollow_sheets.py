"""agent-v4.1 on real corpus PDFs (marked `data`): hollow sheets get labelled rows."""

import pytest

from backlog import config, intake

SETTINGS = config.load_settings()
pytestmark = [
    pytest.mark.data,
    pytest.mark.skipif(not SETTINGS.corpus_dir.is_dir(), reason="CORPUS_DIR not found"),
]


@pytest.mark.parametrize(
    ("catalog", "rows"),
    [
        ("CEUHM3546T", ["Enclosure | TEFC", "Output @ Frequency | 1.000 HP @ 60 HZ", "Service Factor | 1.15",
                        "Efficiency @ 100% Load | 85.5 %", "Power Factor | 69", "Number of Poles | 4"]),
        ("1251", ["Enclosure | TENV", "Output @ Frequency | 2.000 HP @ 60 HZ", "Phase | 1 | Poles | 02"]),
    ],
)  # fmt: skip
def test_hollow_corpus_sheet_has_labelled_rows(catalog: str, rows: list[str]) -> None:
    pages = intake.page_texts(intake.packet_text(SETTINGS.corpus_dir / f"{catalog}.pdf"))
    text = "\n".join(pages)
    for row in rows:
        assert any(line.startswith(row) for line in text.splitlines()), row  # a row may have more columns
