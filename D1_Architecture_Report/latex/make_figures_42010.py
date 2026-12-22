"""Vẽ các hình kiến trúc cho báo cáo D1 (bản ISO/IEC/IEEE 42010, tiếng Việt).

Chạy:  python make_figures_42010.py [thư_mục_đầu_ra]   (mặc định ./figures)
Xuất PDF (vector) để chèn vào LaTeX.
"""
from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("figures")
OUT.mkdir(parents=True, exist_ok=True)
plt.rcParams["font.family"] = "Arial"
plt.rcParams["pdf.fonttype"] = 42

INK = "#1F2933"
MUTED = "#52606D"
SHARED = ("#E6EEF8", "#2F5D8A")
MINING = ("#E8F4EA", "#2E7D4F")
PATTERN = ("#FBEFE3", "#B3641E")
LIVE = ("#F1E9F7", "#6B3FA0")
NEUTRAL = ("#F4F5F7", "#7B8794")


def new(w, h):
    fig, ax = plt.subplots(figsize=(w, h))
    ax.set_xlim(0, w)
    ax.set_ylim(0, h)
    ax.axis("off")
    return fig, ax


def box(ax, x, y, w, h, title, body=None, color=NEUTRAL, tsize=10.5, bsize=8.5, bold=True):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08",
                                fc=color[0], ec=color[1], lw=1.4))
    if body:
        ax.text(x + w / 2, y + h - 0.2, title, ha="center", va="top", fontsize=tsize,
                fontweight="bold" if bold else "normal", color=INK)
        ax.text(x + w / 2, y + h - 0.5, body, ha="center", va="top", fontsize=bsize, color=MUTED,
                linespacing=1.35)
    else:
        ax.text(x + w / 2, y + h / 2, title, ha="center", va="center", fontsize=tsize,
                fontweight="bold" if bold else "normal", color=INK)


def arrow(ax, p, q, color=MUTED, ls="-", rad=0.0, lw=1.3):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle="-|>", mutation_scale=12, color=color, lw=lw,
                                 linestyle=ls, connectionstyle=f"arc3,rad={rad}"))


def band(ax, x, y, w, h, label, color):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.12",
                                fc="none", ec=color[1], lw=1.0, ls=(0, (4, 3))))
    ax.text(x + 0.12, y + h - 0.12, label, ha="left", va="top", fontsize=9, color=color[1],
            fontweight="bold")


def save(fig, name):
    fig.savefig(OUT / name, bbox_inches="tight", facecolor="white")
    plt.close(fig)


# ------------------------------------------------------------- Hình: bối cảnh / tổng thể
def fig_context():
    fig, ax = new(13, 11.2)
    # tác nhân ngoài
    box(ax, 0.3, 0.15, 6.0, 0.8, "Binance USDT-M — REST công khai (mainnet): klines, exchangeInfo, funding",
        None, NEUTRAL, tsize=8.8, bold=False)
    box(ax, 6.7, 0.15, 6.0, 0.8, "Binance USDS-M Futures TESTNET (chỉ nhận lệnh từ paper_trading)",
        None, NEUTRAL, tsize=8.8, bold=False)

    band(ax, 0.3, 1.3, 12.4, 3.0, "(1) NỀN TẢNG DỮ LIỆU DÙNG CHUNG  —  shared/", SHARED)
    box(ax, 0.6, 1.6, 2.7, 2.0, "Thu thập dữ liệu", "shared/data/crypto_universe\nklines 5 phút, 530 mã\nuniverse động theo ADV30\nU20 / U50 / U80 / U100", SHARED)
    box(ax, 3.6, 1.6, 2.7, 2.0, "Bộ dữ liệu nghiên cứu", "research_data/\nraw · feature_store\ncache/matrix (≈ 68 GB)\n2021-01 → 2026-09", SHARED)
    box(ax, 6.6, 1.6, 2.7, 2.0, "Đặc trưng + MatrixStore", "shared/features\n49 đặc trưng 5 phút\nshared/data/matrix.py\n5m → 1h, mask, cache", SHARED)
    box(ax, 9.6, 1.6, 2.8, 2.0, "Thư viện chỉ số", "shared/evaluation/\nmetrics.py\nSharpe, MaxDD, turnover,\nIC (một nguồn duy nhất)", SHARED)
    arrow(ax, (3.3, 2.6), (3.6, 2.6))
    arrow(ax, (6.3, 2.6), (6.6, 2.6))

    band(ax, 0.3, 4.6, 7.0, 4.7, "(2) NHÁNH DATA MINING  —  quantcards/", MINING)
    box(ax, 0.6, 7.3, 3.1, 1.5, "operators + autoalpha", "52 toán tử, cây biểu thức\nGA phân tầng + PCA-QD", MINING)
    box(ax, 3.95, 7.3, 3.1, 1.5, "qualification", "IC → backtest → lọc chỉ số\nAlpha Pool / Qualified", MINING)
    box(ax, 0.6, 5.0, 3.1, 1.6, "allocation", "Equal Weight\nMVO walk-forward\n(Ledoit–Wolf, trần 0,25)", MINING)
    box(ax, 3.95, 5.0, 3.1, 1.6, "backtest", "một độ trễ shift(1)\nchi phí phẳng / thực tế", MINING)
    arrow(ax, (3.7, 8.05), (3.95, 8.05))
    arrow(ax, (5.5, 7.3), (2.15, 6.6))
    arrow(ax, (3.7, 5.8), (3.95, 5.8))

    band(ax, 7.6, 4.6, 5.1, 4.7, "(4) H&S + CNN BRANCH A v2  —  pattcards/", PATTERN)
    box(ax, 7.9, 7.3, 4.5, 1.5, "detector", "upstream MIT (giữ nguyên) + adapter\nđiểm phá vỡ đường cổ, nến 1 giờ", PATTERN)
    box(ax, 7.9, 5.95, 4.5, 1.15, "cnn  (bộ lọc chất lượng)", "đầu vào 7 × 64, 40.545 tham số, τ* = 0,5259", PATTERN, bsize=8)
    box(ax, 7.9, 4.85, 4.5, 0.95, "simulator + evaluation", None, PATTERN, tsize=10)
    arrow(ax, (10.15, 7.3), (10.15, 7.1))
    arrow(ax, (10.15, 5.95), (10.15, 5.8))

    band(ax, 0.3, 9.5, 7.0, 1.45, "(3) PAPER TRADING  —  paper_trading/", LIVE)
    box(ax, 0.6, 9.7, 6.45, 0.85, "32 shadow book (giá mainnet) + 4 executed book (testnet)", None, LIVE, tsize=9.5)
    arrow(ax, (1.0, 6.6), (1.0, 9.7), color=LIVE[1], ls="--")

    arrow(ax, (3.8, 4.3), (3.8, 4.6), color=SHARED[1], lw=2.2)
    arrow(ax, (10.15, 4.3), (10.15, 4.6), color=SHARED[1], lw=2.2)
    ax.text(6.5, 4.45, "cả hai nhánh đọc cùng dữ liệu, universe, ma trận và thư viện chỉ số",
            ha="center", va="center", fontsize=8.5, color=SHARED[1], style="italic")
    arrow(ax, (2.0, 0.95), (2.0, 1.6), color=NEUTRAL[1])
    # paper trading -> testnet (đường vòng bên phải)
    ax.plot([7.05, 12.95], [10.1, 10.1], color=LIVE[1], ls="--", lw=1.0)
    ax.plot([12.95, 12.95], [10.1, 0.55], color=LIVE[1], ls="--", lw=1.0)
    arrow(ax, (12.95, 0.55), (12.7, 0.55), color=LIVE[1], ls="--", lw=1.0)
    ax.text(12.85, 9.85, "lệnh market", fontsize=7.5, color=LIVE[1], ha="right")
    save(fig, "fig_context.pdf")


# ------------------------------------------------------------- Hình: phụ thuộc module
def fig_modules():
    fig, ax = new(11, 4.6)
    box(ax, 0.3, 0.3, 10.4, 1.0, "shared/   (paths · data · features · evaluation.metrics)", None, SHARED, tsize=10.5)
    box(ax, 0.3, 2.0, 3.2, 1.0, "quantcards/", None, MINING)
    box(ax, 3.9, 2.0, 3.2, 1.0, "paper_trading/", None, LIVE)
    box(ax, 7.5, 2.0, 3.2, 1.0, "pattcards/", None, PATTERN)
    box(ax, 0.3, 3.5, 10.4, 0.85, "scripts/{data, quantcards, pattcards, paper_trading}   (điểm vào; thư viện không bao giờ import scripts)",
        None, NEUTRAL, tsize=9.5, bold=False)
    for x in (1.9, 5.5, 9.1):
        arrow(ax, (x, 2.0), (x, 1.3), color=SHARED[1])
        arrow(ax, (x, 3.5), (x, 3.0))
    arrow(ax, (3.9, 2.5), (3.5, 2.5), color=MINING[1])
    ax.text(5.5, 1.62, "mũi tên = \"được phép import\"; quantcards không import pattcards; pattcards không import quantcards, paper_trading",
            ha="center", fontsize=8.2, color=MUTED, style="italic")
    save(fig, "fig_modules.pdf")


# ------------------------------------------------------------- Hình: luồng dữ liệu
def fig_data():
    fig, ax = new(13.5, 2.6)
    steps = [
        ("Binance API", "/fapi/v1/klines\nhợp đồng vĩnh cửu\ngồm mã đã hủy niêm yết"),
        ("Downloader", "klines 5 phút,\n1.000 nến / yêu cầu,\nretry, cache\ntheo từng mã"),
        ("Làm sạch", "ép kiểu, bỏ trùng,\nsắp theo thời gian,\ncắt nến 0 hoạt động\nsau hủy niêm yết"),
        ("Universe", "$ volume ngày, ADV30,\ntuổi ≥ 180 ngày,\nngưỡng vào/ra,\ntái lập hàng tháng"),
        ("Feature store", "49 đặc trưng\nmỗi mã, 5 phút\n(một parquet\nmỗi mã)"),
        ("MatrixStore", "pivot dài → rộng,\n5m → 1h (6 cách gộp),\nmask universe,\ncache parquet"),
    ]
    w, gap, x = 1.95, 0.27, 0.2
    for i, (t, b) in enumerate(steps):
        box(ax, x, 0.2, w, 2.2, t, b, SHARED, tsize=10, bsize=8.3)
        if i:
            arrow(ax, (x - gap, 1.3), (x, 1.3))
        x += w + gap
    save(fig, "fig_data_pipeline.pdf")


# ------------------------------------------------------------- Hình: dòng thời gian
def fig_timeline():
    fig, ax = plt.subplots(figsize=(13, 2.9))
    D = dt.date.fromisoformat
    rows = [
        ("Data mining", [("2021-01-01", "2022-01-01", "Khởi động", NEUTRAL),
                         ("2022-01-01", "2026-04-01", "In-sample: tìm kiếm, pool, qualification (37.201 h)", MINING),
                         ("2026-04-01", "2026-09-29", "Test (4.345 h)", SHARED)]),
        ("H&S + CNN", [("2021-01-01", "2022-01-01", "Khởi động", NEUTRAL),
                       ("2022-01-01", "2025-01-01", "Huấn luyện CNN (1.119)", PATTERN),
                       ("2025-01-01", "2026-04-01", "Validation (464)", ("#F6DEC4", "#B3641E")),
                       ("2026-04-01", "2026-09-29", "Holdout (176)", SHARED)]),
        ("Paper trading", [("2026-11-01", "2026-12-04", "Chạy từ 01/11/2026", LIVE)]),
    ]
    for i, (name, segs) in enumerate(rows):
        y = 2 - i
        for a, b, lab, c in segs:
            ax.barh(y, (D(b) - D(a)).days, left=D(a), height=0.6, color=c[0], edgecolor=c[1])
            if (D(b) - D(a)).days < 60:
                ax.text(D(a) - dt.timedelta(days=12), y, lab, ha="right", va="center", fontsize=7.8, color=INK)
            else:
                ax.text(D(a) + (D(b) - D(a)) / 2, y, lab, ha="center", va="center", fontsize=7.8, color=INK)
    ax.set_yticks([2, 1, 0], [r[0] for r in rows], fontsize=9)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.tick_params(axis="x", labelsize=8.5)
    ax.set_xlim(D("2020-12-01"), D("2026-12-20"))
    fig.savefig(OUT / "fig_timeline.pdf", bbox_inches="tight", facecolor="white")
    plt.close(fig)


# ------------------------------------------------------------- Hình: phễu data mining
def fig_mining():
    fig, ax = new(13.5, 5.2)
    band(ax, 0.2, 0.25, 6.4, 4.75, "AutoAlpha (mỗi lần chạy, IS 2022-01 → 2026-03)", MINING)
    box(ax, 0.5, 3.5, 2.7, 1.0, "Liệt kê độ sâu 1", None, MINING, tsize=9.5)
    box(ax, 3.55, 3.5, 2.75, 1.0, "Warm start\n160 → giữ 40 tốt nhất", None, MINING, tsize=9.5)
    box(ax, 3.55, 1.95, 2.75, 1.05, "Lai ghép cùng độ sâu\nchỉ thay thế cha", None, MINING, tsize=9.2)
    box(ax, 0.5, 1.95, 2.7, 1.05, "Cổng PCA-QD\nloại |corr| ≥ 0,90", None, MINING, tsize=9.5)
    box(ax, 0.5, 0.5, 5.8, 0.95, "Fitness = |mean rank IC| ≥ 0,005   (IC âm → đảo dấu, không loại)", None, NEUTRAL, tsize=9.2, bold=False)
    arrow(ax, (3.2, 4.0), (3.55, 4.0))
    arrow(ax, (4.9, 3.5), (4.9, 3.0))
    arrow(ax, (3.55, 2.45), (3.2, 2.45))
    arrow(ax, (1.85, 3.0), (1.85, 3.5))
    ax.text(1.95, 3.25, "độ sâu kế tiếp", fontsize=7.5, color=MUTED, va="center")
    stages = [
        ("64 lần chạy đề xuất", "79.518 biểu thức"),
        ("Được tìm kiếm chấp nhận", "1.992"),
        ("Duy nhất trong universe", "1.757"),
        ("Alpha Pool (|corr| ≤ 0,70)", "479 thành viên"),
        ("Qualified Alphas", "60 (15 / universe)"),
    ]
    y = 4.35
    for (t, n), wd in zip(stages, [5.9, 5.55, 5.2, 4.85, 4.5]):
        box(ax, 6.9 + (5.9 - wd) / 2, y, wd, 0.72, f"{t}:  {n}", None, MINING, tsize=9.2)
        if y < 4.35:
            arrow(ax, (9.85, y + 0.95), (9.85, y + 0.72))
        y -= 0.95
    arrow(ax, (6.3, 4.0), (6.9, 4.7))
    save(fig, "fig_mining_funnel.pdf")


# ------------------------------------------------------------- Hình: phân bổ + backtest
def fig_portfolio():
    fig, ax = new(13.5, 2.6)
    items = [
        ("Panel alpha", "Alpha Pool hoặc\nQualified Alphas\n(theo universe)", MINING),
        ("Ánh xạ vị thế", "demean +\nunit gross\n(dollar-neutral)", MINING),
        ("Phân bổ", "EW hoặc MVO\nwalk-forward: 720 h,\ntái cân bằng 168 h,\ntrần 0,25", MINING),
        ("Backtest", "shift(1) đúng một lần,\nPnL từ lợi suất\nclose-to-close", MINING),
        ("Chi phí", "turnover × bps / 2·10⁴\n0 / 3 / 6 bps;\nthực tế: spread,\nimpact, funding", MINING),
        ("Chỉ số", "Sharpe × √8760,\nequity cộng dồn,\nMaxDD, turnover,\nN_eff", SHARED),
    ]
    w, gap, x = 1.95, 0.27, 0.2
    for i, (t, b, c) in enumerate(items):
        box(ax, x, 0.2, w, 2.2, t, b, c, tsize=10, bsize=8.2)
        if i:
            arrow(ax, (x - gap, 1.3), (x, 1.3))
        x += w + gap
    save(fig, "fig_allocation_backtest.pdf")


# ------------------------------------------------------------- Hình: H&S + CNN
def fig_hs():
    fig, ax = new(13.5, 2.75)
    items = [
        ("OHLCV 1 giờ", "Universe20 từ\nresearch_data/cache/\nmatrix + membership", SHARED),
        ("Detector", "cực trị cuộn\n(order 6), 5 điểm,\nđường cổ, phá vỡ\ntheo giá đóng cửa", PATTERN),
        ("Thiết lập lệnh", "vào lệnh nến sau;\nstop = vai phải,\nTP = chiều cao đầu,\ntimeout = độ rộng", PATTERN),
        ("Tensor", "7 kênh × 64 nến\nkết thúc tại nến\nphá vỡ, chuẩn hóa\ntheo close[t]", PATTERN),
        ("CNN 1D", "3 khối conv\n32-64-128, FC 32-1\n40.545 tham số\nđiểm p trong [0, 1]", PATTERN),
        ("Bộ lọc", "giao dịch nếu\np ≥ τ* = 0,5259\n(khóa trên\nvalidation)", PATTERN),
        ("Simulator", "stop ưu tiên trong nến,\nkhớp gap tại open,\n6 bps khứ hồi\n→ chỉ số", PATTERN),
    ]
    w, gap, x = 1.68, 0.2, 0.2
    for i, (t, b, c) in enumerate(items):
        box(ax, x, 0.7, w, 1.95, t, b, c, tsize=9.8, bsize=8.0)
        if i:
            arrow(ax, (x - gap, 1.65), (x, 1.65))
        x += w + gap
    ax.text(6.75, 0.35, "Nhãn = 1 nếu lợi nhuận ròng sau 6 bps > 0;  train 2022–2024 (1.119)  |  validation 2025-01 → 2026-03 (464)  |  holdout 2026-04 → 2026-09 (176)",
            ha="center", fontsize=8.6, color=MUTED)
    save(fig, "fig_hs_cnn_pipeline.pdf")


# ------------------------------------------------------------- Hình: paper trading
def fig_paper():
    fig, ax = new(13.5, 6.4)
    box(ax, 0.3, 4.6, 2.9, 1.5, "Dữ liệu mainnet", "klines 5 phút tăng dần\nWeightBudget 1.200/phút\nkhông cần API key", LIVE)
    box(ax, 0.3, 2.6, 2.9, 1.5, "Tái lập universe", "cùng quy tắc với\nshared/data/crypto_universe\n(paper_trading/universe.py)", LIVE)
    box(ax, 3.7, 3.6, 3.0, 1.9, "signals.py", "gọi quantcards.allocation\nnhư nghiên cứu; ma trận cắt\ntại giờ đã đóng;\ntrọng số append-only", LIVE)
    box(ax, 7.2, 4.6, 2.9, 1.5, "32 shadow book", "8 universe × pool/qualified\n× EW/MVO; mô hình\nchi phí nghiên cứu", LIVE)
    box(ax, 7.2, 2.4, 2.9, 1.75, "4 executed book", "U20/50/80/100_testnet\nAlpha Pool, EW\n3.750 USDT mỗi book\ngộp vào một tài khoản", LIVE)
    box(ax, 10.6, 2.4, 2.6, 1.75, "risk.py", "gross ≤ 1,05; đòn bẩy ≤ 4×\ncắt lệnh > 2.500 USDT\ndừng khi DD 25%, KILL", NEUTRAL)
    box(ax, 10.6, 0.3, 2.6, 1.5, "TESTNET", "broker.py từ chối\nmọi host khác\ntestnet", NEUTRAL)
    box(ax, 7.2, 0.3, 2.9, 1.5, "ledger.py", "vị thế ảo theo book,\nphí, funding; tài khoản\nhouse đối soát", LIVE)
    box(ax, 10.6, 4.6, 2.6, 1.5, "Báo cáo + dashboard", "đọc shadow book\nvà ledger;\ncập nhật hàng giờ", NEUTRAL)
    box(ax, 0.3, 0.3, 6.4, 1.6, "Vận hành", "máy chủ Linux, systemd user timer tại phút 01 UTC:\nrun-once --live  →  report  →  dashboard", NEUTRAL)
    arrow(ax, (3.2, 5.35), (3.7, 4.9))
    arrow(ax, (3.2, 3.35), (3.7, 4.1))
    arrow(ax, (6.7, 4.9), (7.2, 5.35))
    arrow(ax, (6.7, 4.2), (7.2, 3.3))
    arrow(ax, (10.1, 3.3), (10.6, 3.3))
    arrow(ax, (11.9, 2.4), (11.9, 1.8))
    arrow(ax, (10.6, 1.05), (10.1, 1.05))
    arrow(ax, (10.1, 5.35), (10.6, 5.35))
    save(fig, "fig_paper_trading.pdf")


if __name__ == "__main__":
    fig_context(); fig_modules(); fig_data(); fig_timeline(); fig_mining(); fig_portfolio(); fig_hs(); fig_paper()
    print(sorted(p.name for p in OUT.glob("*.pdf")))
