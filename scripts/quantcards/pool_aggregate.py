"""Aggregate mined alphas by universe and apply correlation & IS Sharpe filtering.

Discovers mined Alpha Pools across multi-universe search runs, aggregates and
deduplicates candidates per universe, evaluates In-Sample (IS) Sharpe ratios,
and applies correlation-based diversity filtering (Rules A, B, and C).

Outputs the filtered Alpha Pool for each universe to ``artifacts/quantcards/alpha_pool/Universe<N>_pool/``
in the exact schema required by ``scripts/quantcards/evaluate_alpha_pool.py``.

Usage::
    python scripts/quantcards/pool_aggregate.py
    python scripts/quantcards/pool_aggregate.py --universes Universe20 Universe50
    python scripts/quantcards/pool_aggregate.py --evaluate
"""

from __future__ import annotations

import argparse
import json
import logging
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

# Allow `python scripts/<name>.py` from the repo root without an editable install.
import sys as _sys
from pathlib import Path as _Path

_REPO_ROOT = _Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in _sys.path:
    _sys.path.insert(0, str(_REPO_ROOT))

from shared.paths import ALPHA_POOL_DIR, AUTOALPHA_RUNS_DIR  # noqa: E402
from quantcards.autoalpha import Executor, node_from_dict
from quantcards.autoalpha.ast_nodes import FeatureNode
from shared.data import MatrixStore
from quantcards.backtest import BacktestConfig, bar_returns_from_close, to_positions
from shared.evaluation.metrics import sharpe_ratio
from quantcards.backtest.engine import _pnl_from_weights
from quantcards.qualification.pool_aggregator import (
    DEFAULT_CORRELATION_THRESHOLD,
    AggregationReport,
    PoolCandidate,
    fast_true_similarity,
    select_diverse_alpha_pool,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s - %(message)s")
logger = logging.getLogger("pool_aggregate")

UNIVERSE_MAPPING = {
    "Universe20": "Universe20_2021-2026",
    "Universe50": "Universe50_2021-2026",
    "Universe80": "Universe80_2021-2026",
    "Universe100": "Universe100_2021-2026",
}

REVERSE_UNIVERSE_MAPPING = {v: k for k, v in UNIVERSE_MAPPING.items()}


def canonical_universe_name(name: str) -> str:
    """Map universe string to full canonical dataset name."""
    if name in UNIVERSE_MAPPING:
        return UNIVERSE_MAPPING[name]
    for short, canonical in UNIVERSE_MAPPING.items():
        if name.startswith(short) or short in name:
            return canonical
    return name


def short_universe_name(name: str) -> str:
    """Map canonical universe name to standard short prefix."""
    if name in REVERSE_UNIVERSE_MAPPING:
        return REVERSE_UNIVERSE_MAPPING[name]
    for short in ["Universe20", "Universe50", "Universe80", "Universe100"]:
        if short in name:
            return short
    return name


def discover_mined_alphas(
    input_dirs: list[Path],
) -> dict[str, list[dict[str, Any]]]:
    """Scan directories for alpha_pool.json files and group candidates by universe."""
    discovered: dict[str, list[dict[str, Any]]] = {
        "Universe20": [],
        "Universe50": [],
        "Universe80": [],
        "Universe100": [],
    }

    pool_files: list[Path] = []
    for d in input_dirs:
        if d.is_file() and d.name == "alpha_pool.json":
            pool_files.append(d)
        elif d.is_dir():
            pool_files.extend(d.glob("**/alpha_pool.json"))

    pool_files = sorted(set(pool_files))
    logger.info("Discovered %d alpha_pool.json files", len(pool_files))

    for p in pool_files:
        # Ignore previously generated aggregated pools
        if "alpha_pool" in p.parts and any("_pool" in part for part in p.parts):
            continue

        try:
            content = json.loads(p.read_text(encoding="utf-8"))
        except Exception as exc:
            logger.warning("Failed to read %s: %s", p, exc)
            continue

        raw_uni = content.get("universe", "")
        short_uni = short_universe_name(raw_uni)
        if not short_uni or short_uni not in discovered:
            continue

        source_pool = p.parent.name
        alphas = content.get("alphas", [])
        for a in alphas:
            entry = dict(a)
            entry["source_pool"] = source_pool
            entry["canonical_universe"] = canonical_universe_name(raw_uni)
            discovered[short_uni].append(entry)

    for short_uni, items in discovered.items():
        logger.info("Loaded %d candidates for %s", len(items), short_uni)

    return discovered


class UniverseEvaluator:
    """Evaluates AST nodes and computes In-Sample Sharpe and signal panels."""

    def __init__(
        self,
        canonical_universe: str,
        train_start: str = "2022-01-01",
        train_end: str = "2026-03-31",
        freq: str = "1h",
    ) -> None:
        self.universe = canonical_universe
        self.train_start = train_start
        self.train_end = train_end
        self.freq = freq
        self.store = MatrixStore()
        self.train_matrices: dict[str, pd.DataFrame] = {}
        self.train_cols: pd.Index = pd.Index([])
        self.train_bar_returns: pd.DataFrame = pd.DataFrame()
        self.executor: Executor | None = None
        self._loaded_features: set[tuple[str, str]] = set()

    def load_features(self, leaves: set[tuple[str, str]]) -> None:
        """Load required feature matrices and prepare executor."""
        needed = sorted(leaves - self._loaded_features)
        if not needed and self.executor is not None:
            return

        logger.info(
            "Loading %d feature matrices for %s (%s -> %s)...",
            len(leaves),
            self.universe,
            self.train_start,
            self.train_end,
        )
        t0 = time.perf_counter()

        for feat, agg in leaves:
            key = f"{feat}:{agg}"
            if key not in self.train_matrices:
                self.train_matrices[key] = self.store.load_universe_matrix(
                    feat,
                    self.universe,
                    freq=self.freq,
                    method=agg,
                    start=self.train_start,
                    end=self.train_end,
                )
                self._loaded_features.add((feat, agg))

        ref_key = "close:last" if "close:last" in self.train_matrices else next(iter(self.train_matrices))
        self.train_cols = self.train_matrices[ref_key].columns
        self.train_matrices = {k: v.reindex(columns=self.train_cols) for k, v in self.train_matrices.items()}

        raw_close = self.store.load_matrix(
            "close",
            freq=self.freq,
            method="last",
            start=self.train_start,
            end=self.train_end,
        ).reindex(columns=self.train_cols)
        self.train_bar_returns = bar_returns_from_close(raw_close)

        self.executor = Executor(self.train_matrices, validate=False)
        logger.info("Matrices loaded for %s in %.2fs", self.universe, time.perf_counter() - t0)

    def evaluate_candidate(
        self, node_dict: dict[str, Any], sign: float = 1.0
    ) -> tuple[float, pd.DataFrame | None]:
        """Evaluate an AST node dict to return (is_sharpe, is_panel)."""
        if self.executor is None:
            raise RuntimeError("Executor not initialized. Call load_features first.")

        try:
            node = node_from_dict(node_dict)
            panel = self.executor.evaluate(node) * sign
        except Exception as exc:
            logger.debug("Evaluation error for node: %s", exc)
            return float("nan"), None

        # Compute dollar-neutral positions and bar returns
        weights = to_positions(panel)
        gross, _ = _pnl_from_weights(weights, self.train_bar_returns, BacktestConfig(cost_bps=0.0))
        sh = sharpe_ratio(gross.dropna(), periods_per_year=8760.0)

        return float(sh), panel

    def evaluate_panel(
        self, node_dict: dict[str, Any], sign: float = 1.0
    ) -> pd.DataFrame | None:
        """Evaluate an AST node dict to return panel only, skipping backtest overhead."""
        if self.executor is None:
            raise RuntimeError("Executor not initialized. Call load_features first.")

        try:
            node = node_from_dict(node_dict)
            return self.executor.evaluate(node) * sign
        except Exception as exc:
            logger.debug("Evaluation error for node: %s", exc)
            return None


def aggregate_universe(
    short_uni: str,
    raw_alphas: list[dict[str, Any]],
    out_dir: Path,
    corr_threshold: float = DEFAULT_CORRELATION_THRESHOLD,
    cache_dir: Path | None = None,
    train_start: str = "2022-01-01",
    train_end: str = "2026-03-31",
    test_start: str = "2026-04-01",
    test_end: str = "2026-09-29",
) -> AggregationReport:
    """Execute deduplication, Sharpe evaluation, and correlation filtering for one universe."""
    logger.info("=" * 70)
    logger.info("AGGREGATING ALPHAS FOR UNIVERSE: %s (Raw Inputs: %d)", short_uni, len(raw_alphas))
    logger.info("=" * 70)

    canonical_uni = canonical_universe_name(short_uni)
    uni_out = out_dir / f"{short_uni}_pool"
    uni_out.mkdir(parents=True, exist_ok=True)

    if not raw_alphas:
        logger.warning("No alphas found for %s", short_uni)
        report = AggregationReport(universe=canonical_uni, input_count=0)
        _save_universe_artifacts(uni_out, canonical_uni, [], report, train_start, train_end, test_start, test_end)
        return report

    # 1. Deduplicate expressions and IDs
    seen_expressions: dict[str, dict[str, Any]] = {}
    duplicates_count = 0

    for a in raw_alphas:
        expr = a.get("expression", "")
        alpha_id = str(a.get("alpha_id", ""))
        key = expr or alpha_id
        if key in seen_expressions:
            duplicates_count += 1
            continue
        seen_expressions[key] = a

    unique_raw = list(seen_expressions.values())
    logger.info(
        "%s: Removed %d duplicates. Unique candidates: %d",
        short_uni,
        duplicates_count,
        len(unique_raw),
    )

    # 2. Collect required AST feature leaves
    leaves: set[tuple[str, str]] = {("close", "last")}
    valid_raw_alphas: list[dict[str, Any]] = []

    for a in unique_raw:
        if "node" not in a:
            continue
        try:
            node = node_from_dict(a["node"])
            for n in node.walk():
                if isinstance(n, FeatureNode):
                    leaves.add((n.name, n.aggregation))
            valid_raw_alphas.append(a)
        except Exception as exc:
            logger.warning("Invalid AST for %s: %s", a.get("alpha_id"), exc)

    # 3. Load market matrices
    evaluator = UniverseEvaluator(
        canonical_universe=canonical_uni,
        train_start=train_start,
        train_end=train_end,
    )
    evaluator.load_features(leaves)

    # 4. Check / load Sharpe cache
    sharpe_cache: dict[str, float] = {}
    cache_file = (cache_dir or (out_dir / "cache")) / f"is_sharpe_{short_uni}.json"
    if cache_file.exists():
        try:
            sharpe_cache = json.loads(cache_file.read_text(encoding="utf-8"))
            logger.info("Loaded %d cached IS Sharpe values for %s", len(sharpe_cache), short_uni)
        except Exception:
            sharpe_cache = {}

    # 5. Evaluate In-Sample Sharpe for all unique candidates
    candidates: list[PoolCandidate] = []
    t_eval_start = time.perf_counter()
    newly_computed = 0

    for i, a in enumerate(valid_raw_alphas, 1):
        alpha_id = str(a["alpha_id"])
        sign = float(a.get("sign", 1.0))
        depth = int(a.get("depth", 1))
        expr = a.get("expression", "")

        sh: float
        if alpha_id in sharpe_cache:
            sh = sharpe_cache[alpha_id]
        else:
            sh, _ = evaluator.evaluate_candidate(a["node"], sign=sign)
            sharpe_cache[alpha_id] = round(sh, 4) if np.isfinite(sh) else float("nan")
            newly_computed += 1

        cand = PoolCandidate(
            alpha_id=alpha_id,
            expression=expr,
            is_sharpe=sh,
            sign=sign,
            depth=depth,
            fitness=float(a.get("fitness", 0.0)),
            ic=float(a.get("ic", float("nan"))),
            ic_ir=float(a.get("ic_ir", float("nan"))),
            t_stat=float(a.get("t_stat", float("nan"))),
            observations=int(a.get("observations", 0)),
            node=a["node"],
            features=a.get("features", []),
            source_pool=a.get("source_pool", ""),
        )
        candidates.append(cand)

        # Periodic checkpoint and progress reporting
        if i % 50 == 0 or i == len(valid_raw_alphas):
            logger.info(
                "%s: IS Sharpe evaluated %d / %d candidates (%.1fs elapsed)...",
                short_uni,
                i,
                len(valid_raw_alphas),
                time.perf_counter() - t_eval_start,
            )
            try:
                cache_file.parent.mkdir(parents=True, exist_ok=True)
                cache_file.write_text(json.dumps(sharpe_cache, indent=2), encoding="utf-8")
            except Exception:
                pass

    logger.info(
        "%s: Sharpe evaluation completed in %.1fs (%d newly computed)",
        short_uni,
        time.perf_counter() - t_eval_start,
        newly_computed,
    )

    # Save updated Sharpe cache
    try:
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps(sharpe_cache, indent=2), encoding="utf-8")
    except Exception as exc:
        logger.warning("Failed to write Sharpe cache: %s", exc)

    # 6. Correlation-based Selection with on-demand panel evaluation
    # Memory management: cache panels ONLY for retained pool alphas to guarantee < 1 GB footprint.
    def provide_panel(c: PoolCandidate) -> pd.DataFrame:
        panel = evaluator.evaluate_panel(c.node, sign=c.sign)
        if panel is None:
            raise RuntimeError(f"Failed to generate panel for {c.alpha_id}")
        return panel

    logger.info("Running correlation filtering (threshold=%.2f) on %s...", corr_threshold, short_uni)
    t_filter_start = time.perf_counter()

    retained_candidates, report = select_diverse_alpha_pool(
        candidates=candidates,
        panel_provider=provide_panel,
        threshold=corr_threshold,
        deduplicate=False,  # Already deduplicated above
        sort_by_sharpe=True,
        universe=canonical_uni,
    )
    # Add external deduplication count
    report.duplicates_removed += duplicates_count

    logger.info(
        "%s: Filtering finished in %.1fs. Retained %d / %d alphas (%d rejections, %d replacements)",
        short_uni,
        time.perf_counter() - t_filter_start,
        len(retained_candidates),
        len(candidates),
        report.correlation_rejections_count,
        report.replacements_count,
    )

    # 7. Save outputs
    _save_universe_artifacts(
        uni_out=uni_out,
        canonical_uni=canonical_uni,
        retained=retained_candidates,
        report=report,
        train_start=train_start,
        train_end=train_end,
        test_start=test_start,
        test_end=test_end,
    )

    return report


def _save_universe_artifacts(
    uni_out: Path,
    canonical_uni: str,
    retained: list[PoolCandidate],
    report: AggregationReport,
    train_start: str,
    train_end: str,
    test_start: str,
    test_end: str,
) -> None:
    """Save alpha_pool.json, alpha_pool.csv, aggregation_report.json and .md."""
    uni_out.mkdir(parents=True, exist_ok=True)

    depth_counts = dict(Counter(c.depth for c in retained))

    # 1. alpha_pool.json (schema required by evaluate_alpha_pool.py)
    json_data = {
        "universe": canonical_uni,
        "train_start": train_start,
        "train_end": train_end,
        "test_start": test_start,
        "test_end": test_end,
        "count": len(retained),
        "by_depth": {str(k): v for k, v in sorted(depth_counts.items())},
        "alphas": [c.to_dict() for c in retained],
    }
    (uni_out / "alpha_pool.json").write_text(
        json.dumps(json_data, indent=2), encoding="utf-8"
    )

    # 2. alpha_pool.csv
    csv_rows = []
    for c in retained:
        csv_rows.append({
            "alpha_id": c.alpha_id,
            "expression": c.expression,
            "sign": c.sign,
            "depth": c.depth,
            "fitness": c.fitness,
            "ic": c.ic,
            "ic_ir": c.ic_ir,
            "t_stat": c.t_stat,
            "is_sharpe": c.is_sharpe,
            "observations": c.observations,
            "features": c.features,
            "source_pool": c.source_pool,
        })
    df_csv = pd.DataFrame(csv_rows)
    if not df_csv.empty:
        df_csv.to_csv(uni_out / "alpha_pool.csv", index=False)
    else:
        pd.DataFrame(columns=[
            "alpha_id", "expression", "sign", "depth", "fitness", "ic",
            "ic_ir", "t_stat", "is_sharpe", "observations", "features", "source_pool"
        ]).to_csv(uni_out / "alpha_pool.csv", index=False)

    # 3. aggregation_report.json
    (uni_out / "aggregation_report.json").write_text(
        json.dumps(report.to_dict(), indent=2), encoding="utf-8"
    )

    # 4. aggregation_report.md
    md_lines = [
        f"# Aggregation Report: {canonical_uni}",
        "",
        "## Summary Metrics",
        f"- **Universe:** `{canonical_uni}`",
        f"- **Input Candidates:** {report.input_count}",
        f"- **Duplicates Removed:** {report.duplicates_removed}",
        f"- **Invalid / Missing IS Sharpe:** {report.invalid_sharpe_count}",
        f"- **Missing / Undefined Correlations:** {report.missing_corr_count}",
        f"- **Correlation Rejections (Rule B):** {report.correlation_rejections_count}",
        f"- **Replacements (Rule C):** {report.replacements_count}",
        f"- **Final Retained Alpha Count:** {report.retained_count}",
        "",
        "## Retained Alphas",
        "| Alpha ID | IS Sharpe | Depth | IC | Expression | Source Pool |",
        "| :--- | :---: | :---: | :---: | :--- | :--- |",
    ]
    for a in report.retained_alphas:
        md_lines.append(
            f"| `{a['alpha_id']}` | {a['is_sharpe']:.3f} | {a['depth']} | {a['ic']:.4f} | `{a['expression']}` | `{a.get('source_pool', '')}` |"
        )

    if report.replacements:
        md_lines.extend([
            "",
            "## Replacements (Rule C)",
            "| Candidate ID | Candidate Sharpe | Replaced ID | Replaced Sharpe | Correlation | Reason |",
            "| :--- | :---: | :--- | :---: | :---: | :--- |",
        ])
        for r in report.replacements:
            md_lines.append(
                f"| `{r['candidate_id']}` | {r['candidate_sharpe']:.3f} | `{r['replaced_id']}` | {r['replaced_sharpe']:.3f} | {r['correlation']:.3f} | {r['reason']} |"
            )

    (uni_out / "aggregation_report.md").write_text("\n".join(md_lines), encoding="utf-8")
    logger.info("Saved aggregation artifacts -> %s", uni_out)


def run_evaluator_on_pool(pool_dir: Path) -> dict[str, Any]:
    """Invoke evaluate_alpha_pool.py on a generated alpha pool directory."""
    logger.info("Running evaluate_alpha_pool.py on %s...", pool_dir)
    t0 = time.perf_counter()
    cmd = [
        sys.executable,
        "-u",
        str(_REPO_ROOT / "scripts" / "quantcards" / "evaluate_alpha_pool.py"),
        "--run-dir",
        str(pool_dir),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    duration = time.perf_counter() - t0

    if proc.returncode != 0:
        logger.error("evaluate_alpha_pool.py failed for %s:\n%s", pool_dir, proc.stderr)
        return {
            "status": "FAILED",
            "error": proc.stderr,
            "duration_s": duration,
        }

    # Load summary outputs
    qual_summary_file = pool_dir / "qualification_summary.json"
    comp_metrics_file = pool_dir / "comparison_metrics.csv"
    qual_alphas_file = pool_dir / "qualified_alphas.csv"

    summary: dict[str, Any] = {"status": "SUCCESS", "duration_s": round(duration, 2)}
    if qual_summary_file.exists():
        try:
            summary["funnel"] = json.loads(qual_summary_file.read_text(encoding="utf-8"))
        except Exception:
            pass

    if qual_alphas_file.exists():
        try:
            df_q = pd.read_csv(qual_alphas_file)
            summary["qualified_count"] = len(df_q)
            summary["qualified_ids"] = df_q["alpha_id"].tolist() if "alpha_id" in df_q.columns else []
        except Exception:
            summary["qualified_count"] = 0
            summary["qualified_ids"] = []

    if comp_metrics_file.exists():
        try:
            df_c = pd.read_csv(comp_metrics_file)
            summary["metrics"] = df_c.to_dict(orient="records")
        except Exception:
            pass

    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input-dir",
        default=str(AUTOALPHA_RUNS_DIR),
        help="Path to runs directory containing mined alpha pools (default: artifacts/quantcards/autoalpha_runs)",
    )
    parser.add_argument(
        "--out-dir",
        default=str(ALPHA_POOL_DIR),
        help="Target output directory for aggregated pools (default: alpha_pool)",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=DEFAULT_CORRELATION_THRESHOLD,
        help="Maximum absolute correlation threshold (default: 0.70)",
    )
    parser.add_argument(
        "--universes",
        nargs="+",
        default=["Universe20", "Universe50", "Universe80", "Universe100"],
        help="List of universes to aggregate",
    )
    parser.add_argument(
        "--train-start",
        default="2022-01-01",
        help="IS train start date",
    )
    parser.add_argument(
        "--train-end",
        default="2026-03-31",
        help="IS train end date",
    )
    parser.add_argument(
        "--test-start",
        default="2026-04-01",
        help="Test period start date",
    )
    parser.add_argument(
        "--test-end",
        default="2026-09-29",
        help="Test period end date",
    )
    parser.add_argument(
        "--evaluate",
        action="store_true",
        help="Automatically invoke evaluate_alpha_pool.py on all resulting pools",
    )
    parser.add_argument(
        "--skip-existing",
        action="store_true",
        help="Skip aggregation if valid alpha_pool.json already exists in universe output dir",
    )
    args = parser.parse_args()

    t_all_start = time.perf_counter()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cache_dir = out_dir / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)

    input_path = Path(args.input_dir)
    logger.info("Scanning for mined alphas in: %s", input_path)
    discovered = discover_mined_alphas([input_path])

    target_universes = [short_universe_name(u) for u in args.universes]
    aggregation_reports: dict[str, AggregationReport] = {}
    evaluation_results: dict[str, dict[str, Any]] = {}

    for short_uni in target_universes:
        if short_uni not in discovered:
            logger.warning("No candidates found for universe %s", short_uni)
            continue

        raw_alphas = discovered[short_uni]
        uni_pool_dir = out_dir / f"{short_uni}_pool"

        if (
            args.skip_existing
            and (uni_pool_dir / "alpha_pool.json").exists()
            and (uni_pool_dir / "aggregation_report.json").exists()
        ):
            logger.info(
                "Skipping aggregation for %s: existing artifacts found in %s",
                short_uni,
                uni_pool_dir,
            )
            rep_data = json.loads(
                (uni_pool_dir / "aggregation_report.json").read_text(encoding="utf-8")
            )
            report = AggregationReport(
                universe=rep_data.get("universe", canonical_universe_name(short_uni)),
                input_count=rep_data.get("input_count", 0),
                duplicates_removed=rep_data.get("duplicates_removed", 0),
                invalid_sharpe_count=rep_data.get("invalid_sharpe_count", 0),
                missing_corr_count=rep_data.get("missing_corr_count", 0),
                correlation_rejections_count=rep_data.get("correlation_rejections_count", 0),
                replacements_count=rep_data.get("replacements_count", 0),
                retained_count=rep_data.get("retained_count", 0),
                retained_alphas=rep_data.get("retained_alphas", []),
            )
        else:
            report = aggregate_universe(
                short_uni=short_uni,
                raw_alphas=raw_alphas,
                out_dir=out_dir,
                corr_threshold=args.threshold,
                cache_dir=cache_dir,
                train_start=args.train_start,
                train_end=args.train_end,
                test_start=args.test_start,
                test_end=args.test_end,
            )
        aggregation_reports[short_uni] = report

        if args.evaluate:
            uni_pool_dir = out_dir / f"{short_uni}_pool"
            eval_res = run_evaluator_on_pool(uni_pool_dir)
            evaluation_results[short_uni] = eval_res

    # Save overall consolidated report
    summary_data = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "total_runtime_s": round(time.perf_counter() - t_all_start, 2),
        "threshold": args.threshold,
        "universes": {k: v.to_dict() for k, v in aggregation_reports.items()},
        "evaluations": evaluation_results,
    }
    (out_dir / "aggregation_summary.json").write_text(
        json.dumps(summary_data, indent=2), encoding="utf-8"
    )

    # Print summary table
    print("\n" + "=" * 95)
    print("CONSOLIDATED ALPHA POOL AGGREGATION & EVALUATION SUMMARY")
    print("=" * 95)
    header = f"{'Universe':<14} | {'Input':>8} | {'Duplicates':>10} | {'Retained':>10} | {'Evaluated':>10} | {'Qualified':>10} | {'Status'}"
    print(header)
    print("-" * 95)

    for short_uni in target_universes:
        rep = aggregation_reports.get(short_uni)
        ev = evaluation_results.get(short_uni, {})
        in_cnt = rep.input_count if rep else 0
        dup_cnt = rep.duplicates_removed if rep else 0
        ret_cnt = rep.retained_count if rep else 0
        evaluated_cnt = ev.get("funnel", {}).get("evaluated", ret_cnt if args.evaluate else "-")
        qual_cnt = ev.get("qualified_count", "-") if args.evaluate else "-"
        status = ev.get("status", "AGGREGATED" if rep else "SKIPPED")

        print(
            f"{short_uni:<14} | {in_cnt:>8} | {dup_cnt:>10} | {ret_cnt:>10} | {str(evaluated_cnt):>10} | {str(qual_cnt):>10} | {status}"
        )

    print("=" * 95)
    print(f"Total pipeline completed in {time.perf_counter() - t_all_start:.1f}s")
    print(f"Aggregated pools written to: {out_dir.resolve()}")


if __name__ == "__main__":
    main()
