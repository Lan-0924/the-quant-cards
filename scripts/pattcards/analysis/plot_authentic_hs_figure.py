"""Generate Authentic Figure 2: Algorithmic H&S Pattern on BTC/USDT (June 2022).

Replaces the legacy 2018 out-of-period figure with an authentic pattern from the
2021-2026 experimental dataset (Pattern ID 1468 from universe20_patterns.parquet).
"""

from __future__ import annotations

import sys
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.patches import Rectangle

PROJECT_ROOT = Path(__file__).resolve().parents[3]  # project root (pyproject.toml)
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
from shared.paths import PATTCARDS_DETECTOR_DIR, PATTCARDS_PAPER_FIG_DIR  # noqa: E402

from pattcards.market_data import MarketDataLoader

OUTPUT_PATH = PATTCARDS_PAPER_FIG_DIR / "fig_hs_pattern_example.png"

def main():
    print("Loading data for authentic H&S figure...")
    patterns = pd.read_parquet(PATTCARDS_DETECTOR_DIR / "universe20_patterns.parquet")
    pat = patterns.loc[1468]

    loader = MarketDataLoader()
    o_mat, h_mat, l_mat, c_mat, v_mat = loader.load_ohlcv()

    # Time window: 2022-06-19 18:00 to 2022-06-23 04:00 UTC
    t_start = pd.to_datetime("2022-06-19 18:00:00+00:00")
    t_end = pd.to_datetime("2022-06-23 04:00:00+00:00")

    df = pd.DataFrame({
        "open": o_mat.loc[t_start:t_end, "BTCUSDT"],
        "high": h_mat.loc[t_start:t_end, "BTCUSDT"],
        "low": l_mat.loc[t_start:t_end, "BTCUSDT"],
        "close": c_mat.loc[t_start:t_end, "BTCUSDT"],
        "volume": v_mat.loc[t_start:t_end, "BTCUSDT"],
    })

    # Setup styling
    plt.style.use("seaborn-v0_8-whitegrid" if "seaborn-v0_8-whitegrid" in plt.style.available else "default")
    plt.rcParams["font.sans-serif"] = ["DejaVu Sans", "Arial", "Helvetica"]
    plt.rcParams["axes.edgecolor"] = "#333333"
    plt.rcParams["axes.linewidth"] = 0.8

    fig, (ax_price, ax_vol) = plt.subplots(
        2, 1, figsize=(11, 6.2), sharex=True, gridspec_kw={"height_ratios": [3.5, 1.0], "hspace": 0.08}
    )

    # Plot Candlesticks
    width = 0.028  # candle bar width in days
    for dt, row in df.iterrows():
        is_bull = row["close"] >= row["open"]
        color = "#2ca02c" if is_bull else "#d62728"
        # Wick
        ax_price.plot([dt, dt], [row["low"], row["high"]], color=color, lw=1.0)
        # Body
        body_bottom = min(row["open"], row["close"])
        body_height = abs(row["close"] - row["open"])
        rect = Rectangle(
            (mdates.date2num(dt) - width / 2, body_bottom),
            width,
            max(body_height, 5.0),
            facecolor=color,
            edgecolor=color,
            alpha=0.9,
            zorder=3
        )
        ax_price.add_patch(rect)

        # Volume bar
        ax_vol.bar(dt, row["volume"], width=width, color=color, alpha=0.7, edgecolor="none")

    # Swing point coordinates
    extrema = [
        ("LS\n$20,876$", pat["l_shoulder_time"], pat["l_shoulder_price"], "top", "#1f77b4", 12),
        ("LA\n$19,969$", pat["l_armpit_time"], pat["l_armpit_price"], "bottom", "#9467bd", -18),
        ("Head\n$21,605$", pat["head_time"], pat["head_price"], "top", "#d62728", 14),
        ("RA\n$20,092$", pat["r_armpit_time"], pat["r_armpit_price"], "bottom", "#9467bd", -18),
        ("RS\n$20,715$", pat["r_shoulder_time"], pat["r_shoulder_price"], "top", "#1f77b4", 12),
    ]

    for label, dt_t, price, pos, col, offset in extrema:
        dt_val = pd.to_datetime(dt_t)
        ax_price.scatter(dt_val, price, color=col, s=60, zorder=5, edgecolor="black", lw=1.0)
        va = "bottom" if pos == "top" else "top"
        ax_price.annotate(
            label,
            xy=(dt_val, price),
            xytext=(0, offset),
            textcoords="offset points",
            ha="center",
            va=va,
            fontsize=8.5,
            fontweight="bold",
            color=col,
            bbox=dict(boxstyle="round,pad=0.2", fc="#ffffff", ec=col, alpha=0.9, lw=0.8),
            zorder=6
        )

    # Neckline trajectory from LA through RA to Breakout
    dt_la = pd.to_datetime(pat["l_armpit_time"])
    p_la = pat["l_armpit_price"]
    dt_ra = pd.to_datetime(pat["r_armpit_time"])
    p_ra = pat["r_armpit_price"]
    dt_brk = pd.to_datetime(pat["break_time"])
    
    # Linear projection in log price
    t_la_num = mdates.date2num(dt_la)
    t_ra_num = mdates.date2num(dt_ra)
    t_brk_num = mdates.date2num(dt_brk)
    t_ext_num = t_brk_num + 0.15  # extend slightly past breakout
    
    slope = (np.log(p_ra) - np.log(p_la)) / (t_ra_num - t_la_num)
    t_line = np.array([t_la_num, t_ra_num, t_brk_num, t_ext_num])
    p_line = np.exp(np.log(p_la) + slope * (t_line - t_la_num))

    ax_price.plot(
        mdates.num2date(t_line), p_line, color="#e65100", lw=2.2, ls="--",
        label=f"Neckline (Slope = +{pat['neck_slope']:.4f})", zorder=4
    )

    # Breakout candle annotation
    dt_brk_dt = pd.to_datetime(pat["break_time"])
    p_brk = pat["break_price"]
    ax_price.scatter(dt_brk_dt, p_brk, color="#d62728", marker="v", s=110, zorder=6, edgecolor="black")
    ax_price.annotate(
        f"Confirmed Breakout\n{dt_brk_dt.strftime('%b %d, %H:%M UTC')}\nClose: ${p_brk:,.1f}",
        xy=(dt_brk_dt, p_brk),
        xytext=(35, -35),
        textcoords="offset points",
        ha="left",
        va="top",
        fontsize=8.5,
        fontweight="bold",
        color="#b71c1c",
        arrowprops=dict(arrowstyle="->", color="#b71c1c", lw=1.5),
        bbox=dict(boxstyle="round,pad=0.3", fc="#ffebee", ec="#b71c1c", lw=1.0),
        zorder=7
    )

    # Stop Loss & Take Profit levels
    sl_price = pat["stop_price"]
    tp_price = pat["target_price"]
    ax_price.axhline(sl_price, color="#c62828", ls=":", lw=1.2, alpha=0.8)
    ax_price.text(
        mdates.date2num(t_start) + 0.05, sl_price + 30, f"Stop-Loss: ${sl_price:,.1f} (Right Shoulder High)",
        color="#c62828", fontsize=8.0, fontweight="bold", va="bottom"
    )

    # Observation window indicator (L=64 bars preceding breakout)
    t_obs_start = dt_brk_dt - pd.Timedelta(hours=63)
    ax_price.axvspan(t_obs_start, dt_brk_dt, color="#1976d2", alpha=0.06, label="CNN Input Window ($L=64$h)")

    # Title & Formatting
    ax_price.set_title(
        "Algorithmic Head & Shoulders Detection (BTC/USDT 1-Hour | Pattern ID 1468 | $R^2 = 0.822$)\n"
        "Point-in-Time Causality: Swing Points Confirmed by Rolling Window ($w=6$) Prior to Breakout Candle",
        fontsize=11.5, fontweight="bold", pad=10
    )
    ax_price.set_ylabel("Price (USDT)", fontsize=10, fontweight="semibold")
    ax_price.set_ylim(19400, 22100)
    ax_price.yaxis.set_major_formatter(plt.FuncFormatter(lambda x, _: f"${x:,.0f}"))
    ax_price.legend(loc="lower left", fontsize=8.5, frameon=True, facecolor="#ffffff", framealpha=0.9)
    ax_price.grid(True, linestyle="--", alpha=0.5)

    # Volume Subpanel
    ax_vol.set_ylabel("Volume", fontsize=9, fontweight="semibold")
    ax_vol.yaxis.set_major_formatter(plt.FuncFormatter(lambda x, _: f"{x/1000:.0f}k"))
    ax_vol.grid(True, linestyle="--", alpha=0.5)
    ax_vol.xaxis.set_major_formatter(mdates.DateFormatter("%b %d\n%H:00"))
    ax_vol.xaxis.set_major_locator(mdates.HourLocator(byhour=[0, 6, 12, 18]))

    plt.tight_layout()
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUTPUT_PATH, dpi=300, bbox_inches="tight")
    print(f"Successfully saved authentic Figure 2 to: {OUTPUT_PATH}")
    plt.close(fig)

if __name__ == "__main__":
    main()
