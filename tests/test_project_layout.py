"""Project layout contract: path resolution, env overrides and layering rules."""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from shared import paths

ROOT = Path(__file__).resolve().parents[1]
LIBRARIES = ("shared", "quantcards", "pattcards", "paper_trading")
UPSTREAM = ROOT / "pattcards" / "detector" / "upstream"


def _py_files(*tops: str):
    for top in tops:
        for f in (ROOT / top).rglob("*.py"):
            if UPSTREAM in f.parents or "__pycache__" in f.parts:
                continue
            yield f


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    mods: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            mods.add(node.module)
    return mods


def test_project_root_is_repo_root():
    assert paths.PROJECT_ROOT == ROOT
    assert (paths.PROJECT_ROOT / "pyproject.toml").is_file()


def test_project_path_resolution():
    assert paths.project_path("configs/pattcards/x.json") == ROOT / "configs" / "pattcards" / "x.json"
    assert paths.project_path("artifacts/pattcards/a.pt") == paths.ARTIFACTS_DIR / "pattcards" / "a.pt"
    assert paths.project_path("research_data/cache/m.parquet") == paths.DATA_DIR / "cache" / "m.parquet"
    absolute = Path(ROOT.anchor) / "elsewhere" / "file.txt"
    assert paths.project_path(absolute) == absolute


def test_env_overrides(tmp_path):
    env = dict(os.environ,
               QUANT_DATA_DIR=str(tmp_path / "d"), QUANT_ARTIFACTS_DIR=str(tmp_path / "a"),
               QUANT_CONFIG_DIR=str(tmp_path / "c"), QUANT_SECRET_DIR=str(tmp_path / "s"))
    env.pop("PAPER_TRADING_DIR", None)
    code = ("import json, shared.paths as p; print(json.dumps({k: str(getattr(p, k)) for k in "
            "['MATRIX_CACHE_DIR','ALPHA_POOL_DIR','PATTCARDS_CONFIG_DIR','SECRET_DIR','PAPER_TRADING_DIR']}"
            " | {'pp': str(p.project_path('artifacts/pattcards/x.pt'))}))")
    out = subprocess.run([sys.executable, "-c", code], cwd=tmp_path, env=env | {"PYTHONPATH": str(ROOT)},
                         capture_output=True, text=True, check=True).stdout
    got = {k: Path(v) for k, v in json.loads(out).items()}
    assert got["MATRIX_CACHE_DIR"] == tmp_path / "d" / "cache" / "matrix"
    assert got["ALPHA_POOL_DIR"] == tmp_path / "a" / "quantcards" / "alpha_pool"
    assert got["PATTCARDS_CONFIG_DIR"] == tmp_path / "c" / "pattcards"
    assert got["SECRET_DIR"] == tmp_path / "s"
    assert got["PAPER_TRADING_DIR"] == tmp_path / "a" / "paper_trading"
    assert got["pp"] == tmp_path / "a" / "pattcards" / "x.pt"


@pytest.mark.parametrize("top", LIBRARIES)
def test_libraries_never_import_scripts(top):
    offenders = [f.relative_to(ROOT).as_posix() for f in _py_files(top)
                 if any(m == "scripts" or m.startswith("scripts.") for m in _imported_modules(f))]
    assert offenders == []


def test_shared_does_not_depend_on_products():
    offenders = [f.relative_to(ROOT).as_posix() for f in _py_files("shared")
                 if any(m.split(".")[0] in {"quantcards", "pattcards", "paper_trading"} for m in _imported_modules(f))]
    assert offenders == []


def test_branches_are_independent():
    def uses(top, other):
        return [f.relative_to(ROOT).as_posix() for f in _py_files(top)
                if any(m.split(".")[0] == other for m in _imported_modules(f))]
    assert uses("quantcards", "pattcards") == [] and uses("quantcards", "paper_trading") == []
    assert uses("pattcards", "quantcards") == [] and uses("pattcards", "paper_trading") == []


_ABS = re.compile(r"""["'](?:[A-Za-z]:[\\/]|/home/|/Users/)""")


def test_no_machine_specific_paths_in_code():
    offenders = [f"{f.relative_to(ROOT).as_posix()}:{i}" for f in _py_files(*LIBRARIES, "scripts")
                 for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1) if _ABS.search(line)]
    assert offenders == []


def test_out_of_scope_modules_absent():
    for name in ("arw", "arw1", "arw2", "barra", "risk_model", "turnover_aware_mvo"):
        assert not list(ROOT.joinpath("quantcards").rglob(f"{name}*.py")), name
    assert not list(ROOT.joinpath("pattcards").rglob("*branch_b*"))
    text = (ROOT / "pattcards" / "dataset" / "builder.py").read_text(encoding="utf-8")
    assert "build_branch_b_dataset" not in text
