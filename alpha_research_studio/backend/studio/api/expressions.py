"""Public expression endpoints: validate and format (no account needed; IP rate-limited)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from ..config import Settings
from ..errors import StudioError
from ..expression.formatter import pretty
from ..expression.validator import ValidationResult, validate
from ..registry.service import validation_context
from .deps import rate_limited, settings_dep

router = APIRouter(prefix="/expressions", tags=["expressions"])


class ExpressionIn(BaseModel):
    # Hard transport cap; the configurable product limit is enforced by the validator.
    expression: str = Field(..., max_length=20_000)


class DiagnosticOut(BaseModel):
    severity: str
    code: str
    message: str
    span: tuple[int, int] | None = None


class ValidationOut(BaseModel):
    valid: bool
    canonical: str | None
    pretty: str | None
    alpha_id: str | None
    diagnostics: list[DiagnosticOut]
    depth: int | None
    node_count: int | None
    lookback: int | None
    datafields: list[str]
    operators: list[str]
    returns_boolean: bool


def _out(result: ValidationResult, settings: Settings) -> ValidationOut:
    ctx_ops = validation_context(settings).operators
    return ValidationOut(
        valid=result.valid,
        canonical=result.canonical,
        pretty=pretty(result.ast, ctx_ops) if result.valid and result.ast is not None else None,
        alpha_id=result.alpha_id,
        diagnostics=[DiagnosticOut(**d.to_dict()) for d in result.diagnostics],
        depth=result.depth,
        node_count=result.node_count,
        lookback=result.lookback,
        datafields=result.datafields,
        operators=result.operators,
        returns_boolean=result.returns_boolean,
    )


def run_validation(expression: str, settings: Settings) -> ValidationResult:
    return validate(expression, validation_context(settings))


@router.post(
    "/validate",
    response_model=ValidationOut,
    summary="Validate an expression",
    dependencies=[Depends(rate_limited("validate", "rate_validate_per_min"))],
)
def validate_expression(body: ExpressionIn, settings: Settings = Depends(settings_dep)) -> ValidationOut:
    return _out(run_validation(body.expression, settings), settings)


class FormatOut(BaseModel):
    canonical: str
    pretty: str


@router.post(
    "/format",
    response_model=FormatOut,
    summary="Format an expression in canonical form",
    dependencies=[Depends(rate_limited("validate", "rate_validate_per_min"))],
)
def format_expression(body: ExpressionIn, settings: Settings = Depends(settings_dep)) -> FormatOut:
    result = run_validation(body.expression, settings)
    if not result.valid:
        first = result.errors[0]
        raise StudioError(
            first.message,
            code="invalid_expression",
            status_code=422,
            span=first.span,
            details={"diagnostics": [d.to_dict() for d in result.diagnostics]},
        )
    out = _out(result, settings)
    return FormatOut(canonical=out.canonical or "", pretty=out.pretty or "")
