"""Dataset explorer: metadata only, matches QuantCard's universe configuration."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from .conftest import data_available, headers

REPO_ROOT = Path(__file__).resolve().parents[3]


def test_universe_docs_match_repo_config():
    """Ranks, ADV window and listing age are read from the repo config source (ast, no execution)."""
    from studio.services.datasets import universe_docs

    src = (REPO_ROOT / "shared" / "data" / "crypto_universe" / "config.py").read_text(encoding="utf-8")
    specs, scalars = {}, {}
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "UniverseSpec":
            name = node.args[0].value
            kw = {k.arg: k.value.value for k in node.keywords}
            specs[name] = (kw["entry_rank"], kw["exit_rank"])
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and isinstance(node.value, ast.Constant):
            scalars[node.target.id] = node.value.value
    docs = universe_docs()
    assert {u["stem"]: (u["entry_rank"], u["exit_rank"]) for u in docs["universes"].values()} == specs
    assert docs["adv_window_days"] == scalars["adv_window_days"]
    assert docs["min_listing_age_days"] == scalars["min_listing_age_days"]


def test_dataset_endpoints(client):
    r = client.get("/api/v1/datasets", headers=headers())
    assert r.status_code == 200
    (item,) = r.json()["items"]
    assert item["id"] == "qc_binance_usdm_pv_1h"
    d = client.get("/api/v1/datasets/qc_binance_usdm_pv_1h", headers=headers()).json()
    assert d["coverage_start"] == "2021-07-01" and d["coverage_end"] == "2026-09-29"
    assert d["presets"]["train"] == {"start": "2022-01-01", "end": "2025-12-31"}
    assert d["presets"]["test"] == {"start": "2026-01-01", "end": "2026-09-29"}
    assert [u["id"] for u in d["universes"]] == ["U20", "U50", "U80", "U100"]
    assert d["n_datafields"] == 34
    text = r.text + str(d)
    assert "research_data" not in text and "parquet" not in text and ":\\\\" not in text
    assert client.get("/api/v1/datasets/other", headers=headers()).status_code == 404
    assert client.get("/api/v1/datasets", headers=headers(key=None)).status_code == 401


@pytest.mark.data
@pytest.mark.skipif(not data_available(), reason="QuantCard dataset not available")
def test_universe_statistics_from_membership(client):
    d = client.get("/api/v1/datasets/qc_binance_usdm_pv_1h", headers=headers()).json()
    assert d["available"] is True and d["synthetic"] is False
    by = {u["id"]: u for u in d["universes"]}
    # Values verified directly against the membership files during the audit.
    assert (by["U20"]["symbols_ever"], by["U20"]["min_members"], by["U20"]["max_members"]) == (150, 20, 25)
    assert (by["U100"]["symbols_ever"], by["U100"]["min_members"], by["U100"]["max_members"]) == (392, 59, 119)
    assert by["U50"]["first_month"] == "2021-07" and by["U50"]["last_month"] == "2026-09"
    assert len(by["U80"]["monthly"]) == 63
