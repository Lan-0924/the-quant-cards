"""Loading of serialised alpha pools (``alpha_pool.json``) produced by pool aggregation.

Moved verbatim from ``scripts/quantcards/evaluate_alpha_pool.py`` during the 2026-12 consolidation.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from quantcards.autoalpha import Candidate, node_from_dict


def load_alpha_pool(pool_path: Path) -> tuple[dict[str, Any], list[Candidate]]:
    """Load serialized Alpha Pool from alpha_pool.json.

    Args:
        pool_path: Path to alpha_pool.json.

    Returns:
        Tuple of (metadata_dict, list of Candidate objects with reconstructed AST nodes).
    """
    if not pool_path.exists():
        raise FileNotFoundError(f"Alpha Pool file not found: {pool_path}")

    data = json.loads(pool_path.read_text(encoding="utf-8"))
    alpha_entries = data.get("alphas", [])

    candidates: list[Candidate] = []
    for entry in alpha_entries:
        if "node" not in entry:
            raise ValueError(f"Entry {entry.get('alpha_id')} missing serialized AST 'node'")
        node = node_from_dict(entry["node"])
        candidate = Candidate(
            node=node,
            fitness=float(entry.get("fitness", 0.0)),
            ic=float(entry.get("ic", float("nan"))),
            ic_ir=float(entry.get("ic_ir", float("nan"))),
            t_stat=float(entry.get("t_stat", float("nan"))),
            sign=float(entry.get("sign", 1.0)),
            observations=int(entry.get("observations", 0)),
        )
        candidates.append(candidate)

    return data, candidates
