"""Public documentation endpoints: operators, datafields and the editor language bundle."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from ..errors import NotFound
from ..registry import service
from .deps import rate_limited

router = APIRouter(
    prefix="/registry",
    tags=["registry"],
    dependencies=[Depends(rate_limited("default", "rate_default_per_min"))],
)


@router.get("/language", summary="Operators, datafields and aggregations for the editor")
def language() -> dict:
    return service.language_payload()


@router.get("/operators", summary="List operators")
def list_operators() -> list[dict]:
    return service.list_operators()


@router.get("/operators/{name}", summary="Operator documentation")
def get_operator(name: str) -> dict:
    doc = service.get_operator_doc(name)
    if doc is None:
        raise NotFound(f"unknown operator '{name}'", code="operator_not_found")
    return doc


@router.get("/datafields", summary="List datafields")
def list_datafields() -> list[dict]:
    return service.list_datafields()


@router.get("/datafields/{name}", summary="Datafield documentation")
def get_datafield(name: str) -> dict:
    doc = service.get_datafield_doc(name)
    if doc is None:
        raise NotFound(f"unknown datafield '{name}'", code="datafield_not_found")
    return doc
