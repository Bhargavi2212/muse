"""GET /evidence (Phase 4 U8; TRD §3): the Evidence screen's content, from committed files only."""

from typing import Annotated

from fastapi import APIRouter, Depends

from backlog import config, evidence
from backlog.api.app import get_settings
from backlog.models import EvidenceOut

router = APIRouter()


@router.get("/evidence")
def get_evidence(settings: Annotated[config.Settings, Depends(get_settings)]) -> EvidenceOut:
    """Every number with its source file (a missing or changed source is an error, not a blank)."""
    return evidence.build(settings.repo_root)
