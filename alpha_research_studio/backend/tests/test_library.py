"""Alpha library (versions, duplicate, delete), runs linked to versions, comparisons."""

from __future__ import annotations

import pytest

from .test_simulation_api import BODY, api, heartbeat, sim_env, work  # noqa: F401 - fixtures

EXPR = "rank(ts_mean(close, window=24))"


def _create(api, h, name="Momentum", expr=EXPR, **kw):
    r = api.post("/api/v1/alphas", json={"name": name, "expression": expr, "hypothesis": "trend", **kw}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def test_create_list_get_update(api, alice):
    a = _create(api, alice, name="  Momentum   24h ")
    assert a["name"] == "Momentum 24h" and a["n_versions"] == 1
    assert a["latest_version"]["expression"] == "rank(ts_mean(close:last, window=24))"  # canonical
    assert a["versions"][0]["version"] == 1 and a["last_result"] is None
    listing = api.get("/api/v1/alphas", headers=alice).json()
    assert listing["total"] == 1 and listing["items"][0]["id"] == a["id"]
    assert api.get("/api/v1/alphas?q=ts_mean", headers=alice).json()["total"] == 1
    assert api.get("/api/v1/alphas?q=nothing", headers=alice).json()["total"] == 0
    u = api.patch(f"/api/v1/alphas/{a['id']}", json={"name": "Renamed", "hypothesis": "h2"}, headers=alice).json()
    assert u["name"] == "Renamed" and u["hypothesis"] == "h2"
    assert api.patch(f"/api/v1/alphas/{a['id']}", json={"name": "   "}, headers=alice).status_code == 422


def test_invalid_expression_is_rejected(api, alice):
    r = api.post("/api/v1/alphas", json={"name": "x", "expression": "rank(nope)"}, headers=alice)
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_expression"


def test_versions_are_append_only(api, alice):
    a = _create(api, alice)
    r = api.post(f"/api/v1/alphas/{a['id']}/versions", json={"expression": "rank( ts_mean(close:last,window=24) )"}, headers=alice)
    assert r.status_code == 409 and r.json()["error"]["code"] == "version_unchanged"
    d = api.post(f"/api/v1/alphas/{a['id']}/versions", json={"expression": "rank(ts_mean(close, window=48))", "note": "longer"}, headers=alice).json()
    assert [v["version"] for v in d["versions"]] == [2, 1]
    assert d["latest_version"]["note"] == "longer" and d["versions"][1]["expression"].endswith("window=24))")


def test_runs_link_to_versions_and_survive_alpha_deletion(api, alice):
    heartbeat()
    a = _create(api, alice)
    v1 = a["latest_version"]
    body = {**BODY, "expression": EXPR, "alpha_version_id": v1["id"]}
    sim = api.post("/api/v1/simulations", json=body, headers=alice).json()["simulations"][0]
    assert sim["alpha_id"] == a["id"] and sim["label"] == "Momentum v1"
    # A run claiming a version must run exactly that version's expression.
    bad = api.post("/api/v1/simulations", json={**body, "expression": "rank(close)"}, headers=alice)
    assert bad.status_code == 409 and bad.json()["error"]["code"] == "version_mismatch"
    work()
    d = api.get(f"/api/v1/alphas/{a['id']}", headers=alice).json()
    assert d["n_simulations"] == 1 and d["last_result"]["simulation_id"] == sim["id"]
    assert d["last_result"]["universe"] == "U20" and isinstance(d["last_result"]["sharpe"], float)
    assert api.get(f"/api/v1/simulations?alpha_id={a['id']}", headers=alice).json()["total"] == 1

    assert api.delete(f"/api/v1/alphas/{a['id']}", headers=alice).status_code == 204
    assert api.get(f"/api/v1/alphas/{a['id']}", headers=alice).status_code == 404
    kept = api.get(f"/api/v1/simulations/{sim['id']}", headers=alice).json()
    assert kept["status"] == "completed" and kept["alpha_id"] is None and kept["label"] == "Momentum v1"


def test_duplicate(api, alice):
    a = _create(api, alice)
    api.post(f"/api/v1/alphas/{a['id']}/versions", json={"expression": "rank(close)"}, headers=alice)
    c = api.post(f"/api/v1/alphas/{a['id']}/duplicate", headers=alice).json()
    assert c["name"] == "Momentum (copy)" and c["n_versions"] == 1
    assert c["latest_version"]["expression"] == "rank(close:last)" and "v2" in c["latest_version"]["note"]
    n = api.post(f"/api/v1/alphas/{a['id']}/duplicate", json={"name": "Other"}, headers=alice).json()
    assert n["name"] == "Other"


def test_tenancy_and_quota(api, alice, bob, monkeypatch):
    from studio.config import reset_settings_cache

    a = _create(api, alice)
    for method, path, kw in (
        ("get", f"/api/v1/alphas/{a['id']}", {}),
        ("patch", f"/api/v1/alphas/{a['id']}", {"json": {"name": "x"}}),
        ("post", f"/api/v1/alphas/{a['id']}/versions", {"json": {"expression": "rank(close)"}}),
        ("post", f"/api/v1/alphas/{a['id']}/duplicate", {}),
        ("delete", f"/api/v1/alphas/{a['id']}", {}),
    ):
        r = getattr(api, method)(path, headers=bob, **kw)
        assert r.status_code == 404 and r.json()["error"]["code"] == "alpha_not_found", (method, path)
    assert api.get("/api/v1/alphas", headers=bob).json()["total"] == 0
    # Bob cannot attach his run to Alice's version.
    heartbeat()
    r = api.post("/api/v1/simulations", json={**BODY, "expression": EXPR, "alpha_version_id": a["latest_version"]["id"]}, headers=bob)
    assert r.status_code == 404
    assert api.get("/api/v1/alphas").status_code == 401

    monkeypatch.setenv("STUDIO_USER_MAX_ALPHAS", "2")
    reset_settings_cache()
    _create(api, alice, name="second")
    r = api.post("/api/v1/alphas", json={"name": "third", "expression": EXPR}, headers=alice)
    assert r.status_code == 429 and r.json()["error"]["code"] == "alpha_limit"
    assert api.post(f"/api/v1/alphas/{a['id']}/duplicate", headers=alice).status_code == 429


def test_comparison_by_group_and_ids(api, alice, bob):
    heartbeat()
    body = {**BODY, "settings": {**BODY["settings"], "universes": ["U20", "U50", "U80"]}}
    out = api.post("/api/v1/simulations", json=body, headers=alice).json()
    work()
    g = api.post("/api/v1/comparisons", json={"group_id": out["group_id"]}, headers=alice)
    assert g.status_code == 200, g.text
    items = g.json()["items"]
    assert [i["simulation"]["universe"] for i in items] == ["U20", "U50", "U80"]
    assert all(len(i["series"]["t"]) == 60 for i in items)  # daily points
    ids = [s["id"] for s in out["simulations"]][:2]
    h = api.post("/api/v1/comparisons", json={"simulation_ids": ids, "resolution": "1h"}, headers=alice).json()
    assert len(h["items"]) == 2 and len(h["items"][0]["series"]["t"]) == 60 * 24
    # Other users' simulations are invisible.
    r = api.post("/api/v1/comparisons", json={"simulation_ids": ids}, headers=bob)
    assert r.status_code == 404
    assert api.post("/api/v1/comparisons", json={"group_id": out["group_id"]}, headers=bob).status_code == 404
    for bad in ({}, {"simulation_ids": ids, "group_id": out["group_id"]}, {"simulation_ids": ids[:1]}, {"simulation_ids": [ids[0], ids[0]]}):
        assert api.post("/api/v1/comparisons", json=bad, headers=alice).status_code == 422, bad
    assert api.post("/api/v1/comparisons", json={"simulation_ids": ["x"] * 9}, headers=alice).status_code == 422


def test_account_deletion_removes_library(api, alice):
    a = _create(api, alice)
    r = api.request("DELETE", "/api/v1/auth/account", json={"confirm": "DELETE"}, headers=alice)
    assert r.status_code == 204, r.text
    # Signing in again creates a fresh, empty account.
    assert api.get("/api/v1/alphas", headers=alice).json()["total"] == 0
    assert api.get(f"/api/v1/alphas/{a['id']}", headers=alice).status_code == 404


def test_private_reads_are_rate_limited_per_user(api, alice, bob, monkeypatch):
    from studio.config import reset_settings_cache

    monkeypatch.setenv("STUDIO_RATE_DEFAULT_PER_MIN", "3")
    reset_settings_cache()
    codes = [api.get("/api/v1/alphas", headers=alice).status_code for _ in range(5)]
    assert codes[:3] == [200, 200, 200] and codes[3] == 429
    assert api.get("/api/v1/simulations", headers=alice).status_code == 429  # same user bucket
    assert api.get("/api/v1/alphas", headers=bob).status_code == 200  # other users unaffected
