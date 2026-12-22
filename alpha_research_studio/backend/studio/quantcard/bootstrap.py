"""Make the QuantCard repository importable without installing it.

The repo root (``QUANTCARD_REPO_ROOT``) is put on ``sys.path`` and byte-code writing is
disabled so importing repo modules never creates ``__pycache__`` files inside the
repository. Nothing is installed into, or written under, the repo.
"""

from __future__ import annotations

import subprocess
import sys
from functools import lru_cache
from pathlib import Path

from ..config import get_settings


@lru_cache(maxsize=1)
def ensure_repo_importable() -> Path:
    root = Path(get_settings().quantcard_repo_root).resolve()
    if not (root / "quantcards" / "operators").is_dir() or not (root / "shared").is_dir():
        raise RuntimeError("QUANTCARD_REPO_ROOT does not point at a QuantCard repository checkout")
    sys.dont_write_bytecode = True
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    return root


@lru_cache(maxsize=1)
def repo_commit() -> str | None:
    """Commit of the QuantCard checkout (recorded with every simulation), or None."""
    root = ensure_repo_importable()
    try:
        out = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        )
        return out.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None
