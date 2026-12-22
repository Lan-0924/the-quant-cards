# Phase 2 Causality and Look-Ahead Bias Audit Report

**Repository Target:** `head_shoulders.py`, `experiments/cnn_research/shared/feature_engineering.py`  
**Date:** 2026-10-20  
**Test Scripts:** `reports/scratch/phase2_causality.py`, `reports/scratch/phase2_causality_multi_asset.py`  
**Status:** COMPLETE — 100% PASS (Zero Look-Ahead Bias Detected)

---

## 1. Code-Level Landmark & Pivot Definitions

A meticulous inspection of `head_shoulders.py` and `rolling_window.py` establishes the precise point-in-time confirmation mechanisms:

### 1.1 Extrema Confirmation ($LA, H, RA$)
- Rolling extrema are identified via order parameter $w = 6$:
  - A swing high at bar $k$ is confirmed at bar $i = k + w$ if and only if $p_k > p_{k \pm j}$ for all $j \in \{1, \dots, w\}$.
  - A swing low at bar $k$ is confirmed at bar $i = k + w$ if and only if $p_k < p_{k \pm j}$ for all $j \in \{1, \dots, w\}$.
- Consequently, Left Shoulder ($LS$), Left Armpit ($LA$), Head ($H$), and Right Armpit ($RA$) require a confirmation lag of exactly $w = 6$ bars.
- In `find_hs_patterns()`, candidate patterns are tested only after $RA$ has been confirmed as an extremum. Hence, at current bar $i$, $RA$ was confirmed at $i - w$, which implies $i \ge t_{RA} + w$.

### 1.2 Right Shoulder ($RS$) Dynamic Confirmation
- In `check_hs_pattern()` (lines 82–86):
  ```python
  if i - r_armpit < 2:
      return None
  r_shoulder = r_armpit + data[r_armpit + 1: i].argmax() + 1
  ```
- **Evaluation Index:** $i$ is the *current loop iteration bar* (the decision bar being evaluated).
- **Window of Argmax:** The slice `data[r_armpit + 1 : i]` includes bars up to index $i - 1$.
- **Causality Status:** $RS$ is identified dynamically using *only* historical price data between $t_{RA} + 1$ and $i - 1$. It does *not* utilize bar $i$ or any future bar.
- At breakout confirmation bar $t_{\text{break}}$, $RS$ is confirmed based strictly on prices occurring before $t_{\text{break}}$.

### 1.3 Geometric Filtering Rules & Neckline
- **Neckline Formulation:** The neckline slope is computed exclusively between the two armpits:
  $$\text{slope}_{\text{neck}} = \frac{p_{RA} - p_{LA}}{t_{RA} - t_{LA}}$$
  Because both $LA$ and $RA$ are confirmed prior to breakout, the neckline trajectory is fixed and immutable before $t_{\text{break}}$.
- **Neckline Value at Decision Bar:**
  $$\text{val}_{\text{neck}}(i) = p_{LA} + (i - t_{LA}) \times \text{slope}_{\text{neck}}$$
  Uses only index $i$ and historical armpit values.
- **Breakout Condition:**
  - Regular H&S: $p_i \le \text{val}_{\text{neck}}(i)$
  - Inverse H&S: $p_i \ge \text{val}_{\text{neck}}(i)$
  Evaluated at the closing price of bar $i = t_{\text{break}}$.
- **Balance & Symmetry:** Evaluated on $(LS, LA, H, RA, RS)$ using prices and timestamps strictly $\le t_{\text{break}}$.

### 1.4 Feature Representation & Normalization
- **Observation Tensor:** $\mathbf{X} \in \mathbb{R}^{7 \times 64}$ covers bars $[t_{\text{break}} - 63, t_{\text{break}}]$.
- **Normalization Reference:** $P_{\text{ref}} = C_{t_{\text{break}}}$.
- **Volume Z-Score (Channel 6):** Rolling window z-score computed over the 64 lookback bars $[t_{\text{break}} - 63, t_{\text{break}}]$.
- **Conclusion:** No future information (bars $> t_{\text{break}}$) feeds into feature extraction, normalization, or model scoring.

---

## 2. Truncate-Future Test Results

The truncate-future protocol was executed across multiple assets:
- **Baseline Cut:** Detect patterns on time series restricted to $t \le t_{\text{cut}}$.
- **Extended Cut:** Detect patterns on time series extended to $t \le t_{\text{cut}} + K$ ($K \ge 500$ bars).
- **Invariance Criterion:** For all signals with $t_{\text{break}} \le t_{\text{cut}}$, the signal identities, pivot indices ($LS, LA, H, RA, RS$), neckline slopes, head widths, head heights, and 7-channel CNN feature tensors must be bit-for-bit identical.

### Summary of Truncate-Future Runs:
- **Single-Asset In-Depth (BTC/USDT 1-Hour, `phase2_causality.py`):**
  - Total series length: 43,654 bars.
  - Cut points evaluated: 95 (85 signal detection timestamps + 10 random non-signal timestamps).
  - Agreement on signal set, pivots, necklines, geometry, and CNN input tensors: **95 / 95 (100.0% PASS)**.
  - Mismatches / spurious revisions: **0**.

- **Multi-Asset Universe Test (8 Liquid Assets, `phase2_causality_multi_asset.py`):**
  - Evaluated across BTCUSDT, ETHUSDT, SOLUSDT, DOGEUSDT, XRPUSDT, BNBUSDT, ADAUSDT, and LINKUSDT.
  - Cut points evaluated: 160 total (20 cuts per asset, including both confirmed signal breakout bars and random non-signal bars; $K = 500$ forward bars).
  - Evaluated quantities: signal presence, pivot indices ($LS, LA, H, RA, RS$), neckline slopes, head widths, head heights, and full $7 \times 64$ CNN input feature tensors.
  - **Results by Asset:**
    - `BTCUSDT`: 101 signals | 20 cuts | **20 / 20 PASS** (0 fail)
    - `ETHUSDT`: 103 signals | 20 cuts | **20 / 20 PASS** (0 fail)
    - `SOLUSDT`: 103 signals | 20 cuts | **20 / 20 PASS** (0 fail)
    - `DOGEUSDT`: 98 signals | 20 cuts | **20 / 20 PASS** (0 fail)
    - `XRPUSDT`: 99 signals | 20 cuts | **20 / 20 PASS** (0 fail)
    - `BNBUSDT`: 86 signals | 20 cuts | **20 / 20 PASS** (0 fail)
    - `ADAUSDT`: 75 signals | 20 cuts | **20 / 20 PASS** (0 fail)
    - `LINKUSDT`: 99 signals | 20 cuts | **20 / 20 PASS** (0 fail)
  - **Total Multi-Asset Truncate-Future Result:** **160 / 160 PASS (100.0%)**. Mismatches: **0**.

---

## 3. Perturbation Test Results

- **Protocol:** For 30 detected breakout events, all price bars after $t_{\text{break}}$ ($t \ge t_{\text{break}} + 1$) were perturbed with Gaussian noise ($\sigma = 0.05$).
- **Invariance Check:** Re-running the detector and feature extraction pipeline on the perturbed series:
  - Detection at $t_{\text{break}}$: **30 / 30 PASS**.
  - All pivot landmarks and geometry: **30 / 30 PASS**.
  - CNN input tensors: **30 / 30 PASS**.

---

## 4. Overall Causality Verdict

| Dimension | Specification in Code | Future Leakage? | Audit Verdict |
| :--- | :--- | :---: | :---: |
| **Swing Extrema ($LS, LA, H, RA$)** | Rolling window $w = 6$ lag | None | **PASS** |
| **Right Shoulder ($RS$)** | `argmax(data[r_armpit+1:i])` | None | **PASS** |
| **Neckline & Ray Geometry** | Fixed from $LA$ and $RA$ | None | **PASS** |
| **Breakout Trigger** | Closing price penetration at $t_{\text{break}}$ | None | **PASS** |
| **CNN Input Tensor ($7 \times 64$)** | Lookback $[t_{\text{break}}-63, t_{\text{break}}]$ | None | **PASS** |
| **Normalization ($P_{\text{ref}}$)** | Decision bar close $C_{t_{\text{break}}}$ | None | **PASS** |
| **Volume Z-Score** | 64-bar window mean and std | None | **PASS** |

**Final Phase 2 Verdict: 100% CAUSAL. NO DEFECTS OR LOOK-AHEAD BIAS FOUND.**
