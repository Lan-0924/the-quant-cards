# QuantCard Multi-Universe Transaction-Cost Evaluation Report

**Date:** `2026-10-10T19:47:24.914828+00:00`  
**Pipeline:** `scripts/evaluate_alpha_pool.py`  
**Transaction Cost Setting:** `0.0 bps` vs `3.0 bps`  
**Target Universes:** `Universe20`, `Universe50`, `Universe80`, `Universe100`  

---

## Executive Summary

This report evaluates the test period (Test Period) performance of the four standard universes under both zero-cost and institutional `3.0 bps` round-trip transaction costs.
All alpha pools and qualified alpha subsets are authoritative, locked artifacts from the October 10, 2026 aggregation pipeline.
**No alphas were re-mined, re-ranked, or re-qualified.**

### Consolidated Four-Portfolio Comparison Table

| Universe | Portfolio | Alpha Count | Cost (bps) | Net Sharpe | Net Return | CAGR | Max Drawdown | Turnover | Margin |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Universe20 | Alpha Pool | 87 | 0.0 | 1.063 | 0.5013 | 1.2688 | 0.6276 | 0.7908 | 1.46 |
| Universe20 | Qualified Alphas | 15 | 0.0 | 1.624 | 0.4465 | 1.1048 | 0.2980 | 1.0441 | 0.98 |
| Universe20 | Alpha Pool | 87 | 3.0 | -0.030 | -0.0141 | -0.0282 | 0.8083 | 0.7908 | -0.04 |
| Universe20 | Qualified Alphas | 15 | 3.0 | -0.851 | -0.2340 | -0.4158 | 0.4906 | 1.0441 | -0.52 |
| Universe50 | Alpha Pool | 121 | 0.0 | 4.674 | 1.7015 | 6.4160 | 0.2656 | 0.7522 | 5.21 |
| Universe50 | Qualified Alphas | 15 | 0.0 | 8.345 | 1.3873 | 4.7795 | 0.1389 | 1.2582 | 2.54 |
| Universe50 | Alpha Pool | 121 | 3.0 | 3.327 | 1.2113 | 3.9526 | 0.2787 | 0.7522 | 3.71 |
| Universe50 | Qualified Alphas | 15 | 3.0 | 3.412 | 0.5672 | 1.4740 | 0.1762 | 1.2582 | 1.04 |
| Universe80 | Alpha Pool | 134 | 0.0 | 2.428 | 0.9130 | 2.6979 | 0.4469 | 0.7522 | 2.79 |
| Universe80 | Qualified Alphas | 15 | 0.0 | 7.373 | 1.0546 | 3.2705 | 0.1155 | 1.2558 | 1.93 |
| Universe80 | Alpha Pool | 134 | 3.0 | 1.124 | 0.4227 | 1.0356 | 0.6407 | 0.7522 | 1.29 |
| Universe80 | Qualified Alphas | 15 | 3.0 | 1.651 | 0.2361 | 0.5333 | 0.1799 | 1.2558 | 0.43 |
| Universe100 | Alpha Pool | 137 | 0.0 | 2.841 | 1.0465 | 3.2367 | 0.3299 | 0.8034 | 3.00 |
| Universe100 | Qualified Alphas | 15 | 0.0 | 8.653 | 1.0422 | 3.2188 | 0.0942 | 1.3706 | 1.75 |
| Universe100 | Alpha Pool | 137 | 3.0 | 1.420 | 0.5229 | 1.3350 | 0.3678 | 0.8034 | 1.50 |
| Universe100 | Qualified Alphas | 15 | 3.0 | 1.236 | 0.1489 | 0.3229 | 0.1342 | 1.3706 | 0.25 |

---

## Detailed Universe Sections

### Universe20
- Detailed Report: [`Universe20/report.md`](Universe20/report.md)
- Comparison Table: [`Universe20/cost_comparison_table.csv`](Universe20/cost_comparison_table.csv)
- Comparison Chart: ![Universe20 Four-Portfolio Comparison](Universe20/cost_comparison_equity.png)

### Universe50
- Detailed Report: [`Universe50/report.md`](Universe50/report.md)
- Comparison Table: [`Universe50/cost_comparison_table.csv`](Universe50/cost_comparison_table.csv)
- Comparison Chart: ![Universe50 Four-Portfolio Comparison](Universe50/cost_comparison_equity.png)

### Universe80
- Detailed Report: [`Universe80/report.md`](Universe80/report.md)
- Comparison Table: [`Universe80/cost_comparison_table.csv`](Universe80/cost_comparison_table.csv)
- Comparison Chart: ![Universe80 Four-Portfolio Comparison](Universe80/cost_comparison_equity.png)

### Universe100
- Detailed Report: [`Universe100/report.md`](Universe100/report.md)
- Comparison Table: [`Universe100/cost_comparison_table.csv`](Universe100/cost_comparison_table.csv)
- Comparison Chart: ![Universe100 Four-Portfolio Comparison](Universe100/cost_comparison_equity.png)

