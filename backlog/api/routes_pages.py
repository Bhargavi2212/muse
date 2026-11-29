"""Page routes (TRD §3, Phase 3 U4): page PNG renders (cached), highlight boxes, the local source PDF.

Renders are cached at DATA_DIR/pages/<sheet sha256>/<n>.png (05 §2), written to a temporary name and
renamed, so a reader never sees half a file. `/pdf` serves the PDF from this machine (live only; replay
links to the vendor URL instead, plan D15). The routes are sync (FastAPI runs them on worker threads);
`pages` serialises every pdfium call with its process-wide lock.
"""

import uuid
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse

from backlog import config, pages
from backlog.api.app import get_settings, get_store, not_found
from backlog.models import Rect
from backlog.store import Store

router = APIRouter()


def _sheet_pdf(store: Store, sheet_id: int) -> tuple[Path, str]:
    row = store.conn.execute("SELECT path, sha256 FROM sheets WHERE id = ?", (sheet_id,)).fetchone()
    if row is None:
        raise not_found(f"sheet {sheet_id}")
    pdf = Path(row["path"])
    if not pdf.is_file():
        raise not_found(f"the PDF of sheet {sheet_id}")
    return pdf, row["sha256"]


@router.get("/sheets/{sheet_id}/pages/{n}.png", response_class=FileResponse)
def page_png(
    sheet_id: int,
    n: int,
    store: Annotated[Store, Depends(get_store)],
    settings: Annotated[config.Settings, Depends(get_settings)],
) -> FileResponse:
    """Page `n` rendered 1600 px wide (cached after the first request)."""
    pdf, sha = _sheet_pdf(store, sheet_id)
    cached = settings.data_dir / "pages" / sha / f"{n}.png"
    if not cached.is_file():
        try:
            png = pages.render(pdf, n)
        except pages.PageError as exc:
            raise not_found(f"page {n} of sheet {sheet_id} ({exc})") from exc
        cached.parent.mkdir(parents=True, exist_ok=True)
        tmp = cached.with_name(f".{n}-{uuid.uuid4().hex}.tmp")
        tmp.write_bytes(png)
        tmp.replace(cached)
    return FileResponse(cached, media_type="image/png", headers={"Cache-Control": "max-age=86400"})


@router.get("/sheets/{sheet_id}/pages/{n}/boxes")
def page_boxes(sheet_id: int, n: int, text: str, store: Annotated[Store, Depends(get_store)]) -> list[Rect]:
    """Where `text` is on page `n` (0-1 rectangles, top-left origin); [] when it isn't there."""
    pdf, _ = _sheet_pdf(store, sheet_id)
    try:
        return pages.boxes(pdf, n, text)
    except pages.PageError as exc:
        raise not_found(f"page {n} of sheet {sheet_id} ({exc})") from exc


@router.get("/sheets/{sheet_id}/pdf", response_class=FileResponse)
def source_pdf(sheet_id: int, store: Annotated[Store, Depends(get_store)]) -> FileResponse:
    """The sheet's PDF from this machine ("open source PDF" in live mode)."""
    pdf, _ = _sheet_pdf(store, sheet_id)
    return FileResponse(pdf, media_type="application/pdf", filename=pdf.name)
