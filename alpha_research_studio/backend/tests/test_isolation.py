"""The studio must live entirely inside alpha_research_studio/: no change anywhere else."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
PREFIX = "alpha_research_studio/"


def _git(*args: str) -> str | None:
    if shutil.which("git") is None:
        return None
    r = subprocess.run(["git", "-C", str(REPO_ROOT), *args], capture_output=True, text=True, encoding="utf-8")
    return r.stdout if r.returncode == 0 else None


@pytest.mark.skipif(_git("rev-parse", "--verify", "main") is None, reason="not a git checkout with a main branch")
def test_only_studio_paths_differ_from_main():
    committed = _git("diff", "--name-only", "main...HEAD") or ""
    working = _git("status", "--porcelain", "--untracked-files=all") or ""
    paths = [p for p in committed.splitlines() if p]
    for line in working.splitlines():
        path = line[3:].split(" -> ")[-1].strip('"')
        if path:
            paths.append(path)
    outside = sorted({p for p in paths if not p.startswith(PREFIX)})
    assert not outside, f"changes outside {PREFIX}: {outside[:20]}"


def test_no_eval_or_exec_in_studio_code():
    import re

    banned = re.compile(r"(?<![\w.])(eval|exec)\(")
    pickle = re.compile(r"\bpickle\.loads?\(|allow_pickle\s*=\s*True")
    offenders = []
    for path in (REPO_ROOT / "alpha_research_studio" / "backend" / "studio").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if banned.search(text) or pickle.search(text):
            offenders.append(path.name)
    assert not offenders, offenders
