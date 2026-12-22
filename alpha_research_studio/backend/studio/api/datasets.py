"""Dataset explorer endpoints (public: proxy key only)."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from ..errors import NotFound
from ..services.datasets import dataset_summary
from ..simulation.settings import DATASET_ID
from .deps import rate_limited

router = APIRouter(prefix="/datasets", tags=["datasets"], dependencies=[Depends(rate_limited("default", "rate_default_per_min"))])


@router.get("", summary="Datasets available for simulation")
def list_datasets() -> dict:
    s = dataset_summary()
    return {"items": [{k: s[k] for k in ("id", "name", "market", "frequency", "coverage_start", "coverage_end", "available", "n_datafields")}]}


@router.get("/{dataset_id}", summary="Dataset coverage and universe statistics")
def get_dataset(dataset_id: str) -> dict:
    if dataset_id != DATASET_ID:
        raise NotFound("dataset not found", code="dataset_not_found")
    return dataset_summary()
