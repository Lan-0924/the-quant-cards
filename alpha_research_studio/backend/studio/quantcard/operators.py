"""Operator catalogue built from the live QuantCard registry (read-only introspection).

Nothing here is hand-maintained: arity, axis, parameters (names, types, defaults), the
boolean-output flag and all documentation text are taken from ``quantcards.operators``
(registry metadata, function signatures and docstrings). The studio therefore cannot
drift from the engine it simulates with.
"""

from __future__ import annotations

import inspect
import re
import textwrap
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from .bootstrap import ensure_repo_importable

#: Docstring section header, e.g. "NaN behavior:" at column 0 of the dedented docstring.
_SECTION_RE = re.compile(r"^([A-Z][A-Za-z ]+[A-Za-z]):\s*$")
#: "name: description" entries inside an Args section.
_ARG_RE = re.compile(r"^(\w+):\s*(.*)$")


@dataclass(frozen=True, slots=True)
class ParamInfo:
    name: str
    type: str  # "int" | "float"
    required: bool
    default: float | int | None
    description: str = ""
    #: Human label for a ``None`` default whose meaning is verified from the source
    #: (e.g. ``min_periods`` resolves to ``window`` via ``validate_min_periods``).
    default_label: str | None = None


@dataclass(frozen=True, slots=True)
class OperandInfo:
    name: str
    accepts_scalar: bool
    description: str = ""


@dataclass(frozen=True, slots=True)
class OperatorInfo:
    name: str
    category: str
    axis: str
    arity: int
    operands: tuple[OperandInfo, ...]
    params: tuple[ParamInfo, ...]
    requires_window: bool
    returns_boolean: bool
    sign_behavior: str
    summary: str
    details: str
    sections: tuple[tuple[str, str], ...] = field(default=())
    source: str = ""

    @property
    def param_map(self) -> dict[str, ParamInfo]:
        return {p.name: p for p in self.params}

    def syntax(self) -> str:
        parts = [o.name for o in self.operands]
        for p in self.params:
            if p.required:
                parts.append(f"{p.name}=<{p.type}>")
            else:
                shown = p.default_label or ("auto" if p.default is None else repr(p.default))
                parts.append(f"[{p.name}={shown}]")
        return f"{self.name}({', '.join(parts)})"


def parse_docstring(doc: str) -> tuple[str, str, list[tuple[str, str]], dict[str, str]]:
    """Split a Google-style docstring into (summary, details, sections, arg descriptions)."""
    lines = (doc or "").splitlines()
    pre: list[str] = []
    sections: list[tuple[str, list[str]]] = []
    for line in lines:
        m = _SECTION_RE.match(line)
        if m:
            sections.append((m.group(1), []))
        elif sections:
            sections[-1][1].append(line)
        else:
            pre.append(line)

    paragraphs = "\n".join(pre).strip().split("\n\n")
    summary = " ".join(paragraphs[0].split()) if paragraphs and paragraphs[0] else ""
    details = "\n\n".join(p.strip() for p in paragraphs[1:] if p.strip())

    out_sections: list[tuple[str, str]] = []
    args: dict[str, str] = {}
    for title, body in sections:
        text = textwrap.dedent("\n".join(body)).strip()
        if title == "Args":
            current = None
            for raw in text.splitlines():
                m = _ARG_RE.match(raw.strip()) if raw and not raw.startswith((" ", "\t")) else None
                if m:
                    current = m.group(1)
                    args[current] = m.group(2).strip()
                elif current and raw.strip():
                    args[current] = f"{args[current]} {raw.strip()}".strip()
            continue
        if text:
            out_sections.append((title, text))
    return summary, details, out_sections, args


def _param_type(annotation: str, name: str) -> str:
    ann = str(annotation)
    if ann.startswith("int"):
        return "int"
    if ann.startswith("float"):
        return "float"
    raise RuntimeError(f"unsupported parameter annotation {ann!r} for {name!r}")


def _describe(spec, repo_root: Path) -> OperatorInfo:
    fn = spec.function
    sig = inspect.signature(fn)
    params = list(sig.parameters.values())
    if len(params) < spec.arity:
        raise RuntimeError(f"operator {spec.name}: signature shorter than arity")
    summary, details, sections, arg_docs = parse_docstring(inspect.getdoc(fn) or "")

    operands = tuple(
        OperandInfo(
            name=p.name,
            accepts_scalar="float" in str(p.annotation),
            description=arg_docs.get(p.name, ""),
        )
        for p in params[: spec.arity]
    )
    extra = [p for p in params[spec.arity :]]
    if tuple(p.name for p in extra) != tuple(spec.param_names):
        raise RuntimeError(
            f"operator {spec.name}: signature params {[p.name for p in extra]} "
            f"!= registered param_names {list(spec.param_names)}"
        )
    try:
        fn_source = inspect.getsource(fn)
    except (OSError, TypeError):
        fn_source = ""
    infos = []
    for p in extra:
        required = p.default is inspect.Parameter.empty
        description = arg_docs.get(p.name, "")
        default_label = None
        # Only state semantics that the operator's own source code confirms.
        if p.name == "min_periods" and "validate_min_periods(" in fn_source:
            default_label = "window"
            description = description or (
                "Minimum number of valid observations in the window; defaults to window "
                "(must satisfy 1 <= min_periods <= window)."
            )
        if p.name == "window" and not description and "validate_window(" in fn_source:
            description = "Positive integer number of bars (hourly on this dataset)."
        infos.append(
            ParamInfo(
                name=p.name,
                type=_param_type(p.annotation, p.name),
                required=required,
                default=None if required else p.default,
                description=description,
                default_label=default_label,
            )
        )

    try:
        src = Path(inspect.getsourcefile(fn) or "").resolve()
        line = inspect.getsourcelines(fn)[1]
        source = f"{src.relative_to(repo_root).as_posix()}:{line}"
    except (OSError, TypeError, ValueError):
        source = ""

    return OperatorInfo(
        name=spec.name,
        category=spec.category,
        axis=spec.axis,
        arity=spec.arity,
        operands=operands,
        params=tuple(infos),
        requires_window=bool(spec.requires_window),
        returns_boolean=bool(spec.returns_boolean),
        sign_behavior=spec.sign_behavior,
        summary=summary or spec.description,
        details=details,
        sections=tuple(sections),
        source=source,
    )


@lru_cache(maxsize=1)
def operator_catalog() -> dict[str, OperatorInfo]:
    """All registered operators, in registry order."""
    root = ensure_repo_importable()
    from quantcards.operators import get_operators  # noqa: PLC0415 - repo import after bootstrap

    return {spec.name: _describe(spec, root) for spec in get_operators()}
