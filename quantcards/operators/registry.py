"""Central operator registry.

Registration happens at import time through the :func:`operator` decorator. The
registry is deterministic: :func:`list_operator_names` returns names in
registration order, so an expression search seeded with a fixed RNG is
reproducible across processes.
"""

from __future__ import annotations

from typing import Callable, Iterable, TypeVar

from .specs import CATEGORIES, Axis, Category, OperatorSpec, SignBehavior

F = TypeVar("F", bound=Callable)

# Insertion-ordered: dict preserves order, which is what makes the registry
# deterministic for reproducible search runs.
_REGISTRY: dict[str, OperatorSpec] = {}


def register_operator(spec: OperatorSpec) -> OperatorSpec:
    """Add ``spec`` to the registry.

    Raises:
        ValueError: If an operator with the same name is already registered.
    """
    if spec.name in _REGISTRY:
        raise ValueError(f"operator {spec.name!r} is already registered")
    _REGISTRY[spec.name] = spec
    return spec


def operator(
    *,
    name: str,
    category: Category,
    arity: int,
    axis: Axis,
    requires_window: bool = False,
    sign_behavior: SignBehavior = "NOT_APPLICABLE",
    description: str = "",
    param_names: Iterable[str] = (),
    returns_boolean: bool = False,
) -> Callable[[F], F]:
    """Decorator registering the decorated function as an operator.

    The original callable is returned unchanged, so the module-level function
    stays directly importable and testable.
    """

    def decorator(func: F) -> F:
        register_operator(
            OperatorSpec(
                name=name,
                category=category,
                function=func,
                arity=arity,
                axis=axis,
                requires_window=requires_window,
                sign_behavior=sign_behavior,
                description=description or (func.__doc__ or "").strip().split("\n")[0],
                param_names=tuple(param_names),
                returns_boolean=returns_boolean,
            )
        )
        return func

    return decorator


def get_operator(name: str) -> OperatorSpec:
    """Return the spec registered under ``name``.

    Raises:
        KeyError: If no such operator exists.
    """
    try:
        return _REGISTRY[name]
    except KeyError:
        raise KeyError(
            f"unknown operator {name!r}; available: {sorted(_REGISTRY)}"
        ) from None


def get_operators(category: str | None = None) -> tuple[OperatorSpec, ...]:
    """Return all specs, optionally filtered by ``category``."""
    if category is None:
        return tuple(_REGISTRY.values())
    if category not in CATEGORIES:
        raise ValueError(f"category must be one of {CATEGORIES}, got {category!r}")
    return tuple(s for s in _REGISTRY.values() if s.category == category)


def list_operator_names(category: str | None = None) -> tuple[str, ...]:
    """Return operator names in deterministic registration order."""
    return tuple(s.name for s in get_operators(category))


def has_operator(name: str) -> bool:
    """True when ``name`` is registered."""
    return name in _REGISTRY


def registry_size() -> int:
    """Number of registered operators."""
    return len(_REGISTRY)


def _clear_registry_for_tests() -> None:
    """Testing hook — drops all registrations. Not part of the public API."""
    _REGISTRY.clear()
