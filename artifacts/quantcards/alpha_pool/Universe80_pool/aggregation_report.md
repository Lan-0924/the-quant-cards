# Aggregation Report: Universe80_2021-2026

## Summary Metrics
- **Universe:** `Universe80_2021-2026`
- **Input Candidates:** 439
- **Duplicates Removed:** 64
- **Invalid / Missing IS Sharpe:** 0
- **Missing / Undefined Correlations:** 0
- **Correlation Rejections (Rule B):** 305
- **Replacements (Rule C):** 0
- **Final Retained Alpha Count:** 134

## Retained Alphas
| Alpha ID | IS Sharpe | Depth | IC | Expression | Source Pool |
| :--- | :---: | :---: | :---: | :--- | :--- |
| `74a541bcbcb7ed6a` | 8.104 | 2 | 0.0365 | `sub(signed_sqrt(upper_shadow_ratio:last), demean(body_ratio:last))` | `seed999_Universe80_2021-2026` |
| `ac7c5c0d78590ca0` | 7.133 | 3 | 0.0287 | `less(mul(zscore(body_ratio:last), ts_argmin(taker_buy_ratio:min, window=3)), sub(signed_sqrt(upper_shadow_ratio:last), demean(body_ratio:last)))` | `seed999_Universe80_2021-2026` |
| `c0b7a31b4e749e0e` | 6.732 | 2 | -0.0191 | `mul(scale_maxabs(upper_shadow_ratio:last), scale_l2(quote_imbalance:min))` | `seed2031_Universe80_2021-2026` |
| `813657099f1d3c1f` | 5.817 | 3 | -0.0495 | `add(add(signed_rank(simple_return:sum), winsorize(lower_shadow_ratio:last)), ts_rank(winsorize(body_ratio:last), window=72))` | `seed2025_Universe80_2021-2026` |
| `ada7bdc00b3eb58e` | 5.734 | 3 | -0.0228 | `sign(mul(zscore(body_ratio:last), ts_argmin(taker_buy_ratio:min, window=3)))` | `seed999_Universe80_2021-2026` |
| `5f470ba30d9125c0` | 4.426 | 2 | -0.0207 | `mul(sign(lower_shadow_ratio:last), sqrt(taker_buy_ratio:min))` | `seed999_Universe80_2021-2026` |
| `438d02267c3cdf37` | 4.362 | 3 | -0.0493 | `add(signed_rank(winsorize(intrabar_volatility:mean)), scale_maxabs(scale_l2(body_ratio:last)))` | `seed1234_Universe80_2021-2026` |
| `ce76ce7dd08c1e21` | 4.027 | 2 | -0.0167 | `sub(scale_maxabs(taker_buy_ratio:last), demean(taker_buy_ratio:max))` | `seed777_Universe80_2021-2026` |
| `fc687d13620745fc` | 3.810 | 3 | -0.0431 | `ts_zscore(ts_decay_linear(zscore(simple_return:sum), window=12), window=120)` | `seed2026_Universe80_2021-2026` |
| `2f29e7ae43ffa449` | 2.997 | 2 | -0.0259 | `ts_delta(signed_rank(simple_return:sum), window=3)` | `seed2027_Universe80_2021-2026` |
| `f0db0fed231085d3` | 2.803 | 2 | -0.0208 | `less(ts_log_return(volume_per_trade:sum, window=8), signed_rank(body_ratio:last))` | `seed2029_Universe80_2021-2026` |
| `75c4070f980b2bc9` | 2.731 | 3 | 0.0365 | `ts_return(less(zscore(simple_return:mean), scale_l2(log_return:sum)), window=5)` | `seed2027_Universe80_2021-2026` |
| `379145bff039d7fd` | 2.676 | 3 | -0.0524 | `add(ts_max(rank(simple_return:mean), window=2), ts_max(signed_rank(intrabar_volatility:sum), window=5))` | `seed2029_Universe80_2021-2026` |
| `ee49dc2d12944f43` | 2.660 | 3 | -0.0114 | `sqrt(ts_sum(signed_log1p(taker_buy_ratio:last), window=2))` | `seed777_Universe80_2021-2026` |
| `773cd1d35b62de4c` | 2.599 | 3 | 0.0356 | `greater(ts_argmin(ts_sum(taker_sell_ratio:mean, window=24), window=2), zscore(winsorize(simple_return:mean)))` | `seed2032_Universe80_2021-2026` |
| `6b87eba256198557` | 2.570 | 3 | -0.0221 | `mul(signed_log1p(winsorize(volume:sum)), scale_l2(winsorize(taker_buy_ratio:last)))` | `seed888_Universe80_2021-2026` |
| `f5bb38a27cbb8ed6` | 2.489 | 2 | -0.0229 | `ts_rank(signed_rank(simple_return:sum), window=5)` | `seed2029_Universe80_2021-2026` |
| `f29063945cacfead` | 2.474 | 3 | -0.0427 | `ts_max(rank(zscore(simple_return:mean)), window=8)` | `seed2027_Universe80_2021-2026` |
| `3917e639ff489b87` | 2.428 | 2 | -0.0273 | `ts_delta(signed_rank(simple_return:sum), window=12)` | `seed2025_Universe80_2021-2026` |
| `9c94bd2b6bcbe44a` | 2.326 | 2 | -0.0423 | `less(neg(body_ratio:last), zscore(intrabar_volatility:sum))` | `seed2028_Universe80_2021-2026` |
| `dcbd1b256377fd95` | 2.157 | 2 | -0.0207 | `less(signed_rank(lower_shadow_ratio:last), signed_rank(body_ratio:last))` | `seed999_Universe80_2021-2026` |
| `566d69a63eae9f83` | 2.112 | 2 | -0.0485 | `signed_sqrt(sqrt(simple_return:last))` | `seed2030_Universe80_2021-2026` |
| `f3ea23c25a41a788` | 2.058 | 2 | -0.0434 | `ts_max(signed_rank(log_return:sum), window=5)` | `seed2026_Universe80_2021-2026` |
| `fb73a23f15030352` | 1.994 | 3 | -0.0210 | `ts_rank(demean(rank(body_ratio:mean)), window=12)` | `seed999_Universe80_2021-2026` |
| `69a8aba4bd1d0eee` | 1.982 | 2 | -0.0257 | `mul(signed_rank(simple_return:sum), winsorize(lower_shadow_ratio:last))` | `seed2031_Universe80_2021-2026` |
| `f3d9ba625a2970ea` | 1.974 | 3 | -0.0369 | `ts_max(rank(winsorize(log_return:sum)), window=24)` | `seed2032_Universe80_2021-2026` |
| `a706ec8fb4fc4187` | 1.962 | 1 | 0.0179 | `rank(sell_quote_ratio:std)` | `seed314_Universe80_2021-2026` |
| `6ecf40ae331cadf5` | 1.915 | 3 | -0.0429 | `ts_median(zscore(winsorize(simple_return:mean)), window=2)` | `seed2032_Universe80_2021-2026` |
| `cba38498b815b6e3` | 1.863 | 3 | -0.0195 | `mul(ts_rank(scale_maxabs(dollar_volume:last), window=120), sub(scale_maxabs(taker_buy_ratio:last), demean(taker_buy_ratio:max)))` | `seed777_Universe80_2021-2026` |
| `0777de7f1f5eb07f` | 1.815 | 3 | -0.0432 | `less(rank(neg(log_return:sum)), scale_l2(winsorize(log_return:sum)))` | `seed2032_Universe80_2021-2026` |
| `5627584e11cbf51b` | 1.774 | 3 | -0.0180 | `ts_max(sub(rank(buy_quote_ratio:min), log(buy_sell_ratio:std)), window=5)` | `seed314_Universe80_2021-2026` |
| `3d3b2fcb60a90d56` | 1.749 | 2 | 0.0238 | `greater(ts_decay_linear(body_ratio:last, window=24), signed_rank(simple_return:sum))` | `seed2025_Universe80_2021-2026` |
| `ea0b563aebb39871` | 1.748 | 2 | -0.0289 | `ts_delta(winsorize(simple_return:sum), window=5)` | `seed2025_Universe80_2021-2026` |
| `cae86459a32a3c31` | 1.745 | 1 | -0.0362 | `ts_zscore(close:last, window=24)` | `seed42_Universe80_2021-2026` |
| `e66831aa7641bf3b` | 1.739 | 3 | -0.0183 | `abs(ts_max(zscore(body_ratio:last), window=12))` | `seed1234_Universe80_2021-2026` |
| `c32deb8e74991654` | 1.694 | 2 | -0.0146 | `add(ts_skew(close:last, window=12), ts_skew(close:last, window=24))` | `seed888_Universe80_2021-2026` |
| `8578551f2df142c2` | 1.671 | 3 | -0.0246 | `ts_std(sub(zscore(intrabar_volatility:mean), scale_maxabs(body_ratio:last)), window=12)` | `seed1234_Universe80_2021-2026` |
| `5e83a86001c24c62` | 1.631 | 2 | 0.0208 | `less(winsorize(body_ratio:last), scale_l2(lower_shadow_ratio:last))` | `seed2025_Universe80_2021-2026` |
| `0e14b7d866329777` | 1.600 | 2 | -0.0454 | `ts_max(zscore(simple_return:mean), window=5)` | `seed2029_Universe80_2021-2026` |
| `51a8574a130c8b3e` | 1.597 | 3 | -0.0070 | `mul(mul(scale_maxabs(upper_shadow_ratio:last), scale_l2(upper_shadow_ratio:std)), less(winsorize(upper_shadow_ratio:last), winsorize(lower_shadow_ratio:last)))` | `seed2031_Universe80_2021-2026` |
| `05ea4176c468452d` | 1.591 | 2 | -0.0181 | `ts_skew(scale_l2(intrabar_volatility:sum), window=48)` | `seed555_Universe80_2021-2026` |
| `fce34f5455191095` | 1.533 | 2 | -0.0164 | `log(ts_mean(taker_buy_ratio:min, window=2))` | `seed101_Universe80_2021-2026` |
| `43dec0d79e80d899` | 1.528 | 2 | -0.0075 | `ts_delta(scale_l2(quote_imbalance:min), window=12)` | `seed2031_Universe80_2021-2026` |
| `5e5f079aabdaaff2` | 1.499 | 3 | 0.0269 | `ts_mean(less(zscore(simple_return:mean), winsorize(simple_return:sum)), window=8)` | `seed2027_Universe80_2021-2026` |
| `a238fc93b341b417` | 1.446 | 2 | -0.0396 | `winsorize(signed_log1p(simple_return:max))` | `seed1234_Universe80_2021-2026` |
| `497accc33a2c798b` | 1.433 | 1 | -0.0347 | `ts_zscore(close:last, window=5)` | `seed42_Universe80_2021-2026` |
| `e0872ab75728610c` | 1.417 | 3 | -0.0177 | `ts_corr(signed_sqrt(signed_rank(volume:last)), scale_l1(signed_rank(num_trades:last)), window=72)` | `seed888_Universe80_2021-2026` |
| `60ad7a52b41ba5a3` | 1.340 | 2 | -0.0143 | `log(signed_rank(num_trades:last))` | `seed888_Universe80_2021-2026` |
| `20324cbce0137666` | 1.339 | 2 | -0.0111 | `ts_mean(scale_l2(body_ratio:last), window=8)` | `seed2028_Universe80_2021-2026` |
| `08a30717ca047708` | 1.332 | 2 | -0.0291 | `ts_delta(winsorize(log_return:mean), window=72)` | `seed2032_Universe80_2021-2026` |
| `7ce60387e23f67db` | 1.331 | 3 | -0.0185 | `ts_corr(signed_sqrt(signed_rank(volume:last)), scale_l1(signed_rank(num_trades:max)), window=72)` | `seed888_Universe80_2021-2026` |
| `19ee1aefa2a37de5` | 1.304 | 2 | -0.0152 | `ts_zscore(signed_sqrt(dollar_volume:last), window=240)` | `seed777_Universe80_2021-2026` |
| `107aa1642f487bc7` | 1.256 | 2 | -0.0327 | `winsorize(zscore(intrabar_volatility:last))` | `seed555_Universe80_2021-2026` |
| `51d46cbc83227663` | 1.237 | 2 | -0.0366 | `ts_max(sqrt(intrabar_volatility:sum), window=12)` | `seed1234_Universe80_2021-2026` |
| `d6ea828383d760d0` | 1.193 | 2 | -0.0122 | `less(winsorize(vwap:min), rank(log_return:sum))` | `seed2027_Universe80_2021-2026` |
| `9f7e274dc608173a` | 1.165 | 2 | -0.0185 | `mul(zscore(buy_quote_ratio:min), signed_rank(average_trade_size:min))` | `seed314_Universe80_2021-2026` |
| `614db99ee163d0d7` | 1.145 | 2 | -0.0171 | `ts_rank(ts_return(close:last, window=5), window=3)` | `seed42_Universe80_2021-2026` |
| `ee8261e22232ff06` | 1.137 | 2 | -0.0255 | `ts_sum(signed_rank(log_return:mean), window=12)` | `seed2026_Universe80_2021-2026` |
| `50b542c79c3d9afd` | 1.124 | 3 | -0.0112 | `ts_std(zscore(sign(body_ratio:mean)), window=5)` | `seed2031_Universe80_2021-2026` |
| `14b734cdea3812fd` | 1.106 | 2 | -0.0386 | `ts_max(zscore(simple_return:mean), window=24)` | `seed2029_Universe80_2021-2026` |
| `c07e9065dea447ee` | 1.064 | 2 | -0.0224 | `add(scale_l2(quote_imbalance:min), sign(body_ratio:mean))` | `seed2031_Universe80_2021-2026` |
| `eea7c024e7567e36` | 1.063 | 1 | -0.0261 | `log(body_ratio:mean)` | `seed999_Universe80_2021-2026` |
| `355e34597d7bc24d` | 1.040 | 2 | -0.0530 | `sqrt(ts_log_return(close:last, window=3))` | `seed42_Universe80_2021-2026` |
| `64b85073ae094f32` | 1.038 | 2 | -0.0213 | `ts_mean(rank(log_return:sum), window=24)` | `seed2026_Universe80_2021-2026` |
| `044f1a79c252295c` | 1.023 | 2 | -0.0074 | `ts_rank(mul(volume:last, taker_buy_ratio:last), window=3)` | `seed42_Universe80_2021-2026` |
| `d8b2dd55bc62ad15` | 1.010 | 2 | 0.0114 | `signed_log1p(signed_sqrt(average_trade_quote:std))` | `seed555_Universe80_2021-2026` |
| `2c40d6f4de8e443f` | 0.967 | 3 | -0.0083 | `zscore(ts_max(scale_l2(body_ratio:last), window=12))` | `seed1234_Universe80_2021-2026` |
| `974e4d381238bfbd` | 0.967 | 3 | -0.0405 | `mul(add(scale_l2(quote_imbalance:min), zscore(simple_return:mean)), abs(signed_rank(simple_return:mean)))` | `seed2031_Universe80_2021-2026` |
| `fa00f9398501c048` | 0.961 | 3 | -0.0151 | `demean(ts_std(ts_delta(log_return:last, window=3), window=2))` | `seed2032_Universe80_2021-2026` |
| `d0e654c54b8b481d` | 0.959 | 3 | 0.0145 | `ts_mean(ts_max(winsorize(taker_buy_ratio:std), window=5), window=3)` | `seed777_Universe80_2021-2026` |
| `8edb41fcb875478e` | 0.949 | 2 | 0.0409 | `mul(scale_maxabs(log_return:sum), demean(vwap:min))` | `seed2026_Universe80_2021-2026` |
| `5407dc5b92de3a8f` | 0.928 | 1 | -0.0160 | `rank(volume:last)` | `seed101_Universe80_2021-2026` |
| `b937bf167c32cde1` | 0.908 | 2 | 0.0224 | `sub(sqrt(trades_per_volume:std), signed_sqrt(buy_sell_ratio:min))` | `seed555_Universe80_2021-2026` |
| `ab0dbb0e88ee457d` | 0.900 | 3 | -0.0367 | `rank(ts_median(abs(simple_return:std), window=3))` | `seed2032_Universe80_2021-2026` |
| `de4179acb8de6d19` | 0.878 | 2 | -0.0150 | `ts_std(zscore(body_ratio:last), window=5)` | `seed1234_Universe80_2021-2026` |
| `0aaf976e2a21e2ab` | 0.873 | 3 | -0.0073 | `ts_std(ts_zscore(zscore(body_ratio:last), window=72), window=48)` | `seed2031_Universe80_2021-2026` |
| `5bbce8b51a889c6f` | 0.865 | 3 | 0.0358 | `sign(sub(scale_maxabs(volume_per_trade:std), zscore(intrabar_volatility:sum)))` | `seed555_Universe80_2021-2026` |
| `8a08a5271ab4e102` | 0.865 | 3 | -0.0111 | `demean(demean(signed_sqrt(taker_buy_ratio:mean)))` | `seed888_Universe80_2021-2026` |
| `b4311d53653d8327` | 0.834 | 2 | -0.0183 | `abs(winsorize(simple_return:mean))` | `seed2031_Universe80_2021-2026` |
| `456df8af941ae839` | 0.818 | 2 | -0.0135 | `ts_delta(zscore(intrabar_volatility:sum), window=48)` | `seed555_Universe80_2021-2026` |
| `2ae267ed1d5e6b80` | 0.808 | 1 | -0.0340 | `rank(intrabar_volatility:min)` | `seed2029_Universe80_2021-2026` |
| `10690195acfa6262` | 0.761 | 2 | 0.0063 | `less(rank(log_return:sum), scale_l2(vwap:min))` | `seed2026_Universe80_2021-2026` |
| `0e1cbc2d4f885c94` | 0.756 | 3 | -0.0211 | `mul(signed_log1p(signed_sqrt(volume:last)), ts_argmax(ts_sum(close:mean, window=12), window=3))` | `seed101_Universe80_2021-2026` |
| `64cb75254dbc02c4` | 0.705 | 3 | 0.0370 | `ts_cov(neg(zscore(simple_return:sum)), signed_log1p(scale_l1(log_return:sum)), window=8)` | `seed2032_Universe80_2021-2026` |
| `a90c25c096fed60d` | 0.689 | 2 | -0.0321 | `ts_decay_linear(winsorize(log_return:sum), window=72)` | `seed2027_Universe80_2021-2026` |
| `147eb6c320cda22b` | 0.688 | 3 | -0.0143 | `signed_log1p(sqrt(zscore(buy_quote_ratio:min)))` | `seed314_Universe80_2021-2026` |
| `a59686acb91ac1b6` | 0.667 | 2 | -0.0286 | `ts_max(signed_sqrt(intrabar_volatility:min), window=120)` | `seed555_Universe80_2021-2026` |
| `30cc00f31aefdb55` | 0.647 | 3 | -0.0321 | `ts_std(sub(winsorize(intrabar_volatility:mean), zscore(intrabar_volatility:sum)), window=72)` | `seed555_Universe80_2021-2026` |
| `f70c6e32c985cd94` | 0.604 | 2 | -0.0263 | `ts_var(signed_rank(log_return:mean), window=5)` | `seed2026_Universe80_2021-2026` |
| `05fb747c3fa063f6` | 0.573 | 2 | -0.0277 | `ts_max(zscore(intrabar_volatility:sum), window=240)` | `seed2029_Universe80_2021-2026` |
| `4d435598ed8a8648` | 0.521 | 2 | -0.0383 | `mul(signed_sqrt(quote_volume:last), zscore(intrabar_volatility:mean))` | `seed1234_Universe80_2021-2026` |
| `bc09f37da8d1e1cc` | 0.520 | 3 | -0.0078 | `ts_max(add(ts_skew(close:last, window=12), ts_skew(close:last, window=24)), window=240)` | `seed888_Universe80_2021-2026` |
| `171ecfaa9376bae1` | 0.517 | 3 | 0.0079 | `ts_median(ts_max(signed_sqrt(taker_buy_ratio:last), window=5), window=24)` | `seed777_Universe80_2021-2026` |
| `37bea37197cd7b4a` | 0.514 | 2 | -0.0139 | `ts_max(zscore(body_ratio:last), window=120)` | `seed2025_Universe80_2021-2026` |
| `328bd6f2621235b7` | 0.490 | 3 | -0.0331 | `zscore(mul(sqrt(quote_volume:last), winsorize(simple_return:sum)))` | `seed1234_Universe80_2021-2026` |
| `29edd1ef58ed61bb` | 0.484 | 2 | -0.0271 | `ts_max(winsorize(simple_return:sum), window=120)` | `seed2025_Universe80_2021-2026` |
| `04325c88e0a9a392` | 0.455 | 3 | -0.0082 | `sqrt(ts_zscore(signed_log1p(taker_buy_ratio:last), window=24))` | `seed777_Universe80_2021-2026` |
| `f8294138ec829f90` | 0.454 | 2 | 0.0198 | `less(signed_rank(intrabar_volatility:sum), rank(quote_per_range:min))` | `seed2029_Universe80_2021-2026` |
| `38a3d73decd1f75b` | 0.454 | 2 | -0.0135 | `ts_regression_residual(demean(volume_per_trade:min), mul(intrabar_volatility:mean, intrabar_volatility:sum), window=240)` | `seed555_Universe80_2021-2026` |
| `430a4016667bd9d7` | 0.431 | 2 | -0.0143 | `scale_l2(sqrt(num_trades:last))` | `seed888_Universe80_2021-2026` |
| `6a128047c3c73256` | 0.419 | 2 | -0.0151 | `add(scale_l1(dollar_volume:last), ts_delta(true_range:mean, window=240))` | `seed888_Universe80_2021-2026` |
| `126a4eb8ebdbe9f0` | 0.398 | 3 | -0.0175 | `scale_l2(add(ts_mean(taker_buy_ratio:min, window=12), scale_maxabs(volume:last)))` | `seed101_Universe80_2021-2026` |
| `fe395b688e362964` | 0.383 | 3 | 0.0093 | `ts_min(ts_regression_residual(signed_rank(volume:last), ts_skew(close:last, window=12), window=48), window=240)` | `seed888_Universe80_2021-2026` |
| `326e9c67c30a8969` | 0.378 | 2 | -0.0059 | `ts_zscore(signed_sqrt(dollar_volume:last), window=8)` | `seed777_Universe80_2021-2026` |
| `89baa74043810d0d` | 0.359 | 3 | -0.0161 | `ts_std(scale_l1(winsorize(volume:last)), window=2)` | `seed101_Universe80_2021-2026` |
| `0eda8cbb21d0990a` | 0.277 | 3 | 0.0208 | `log(log(winsorize(close:mean)))` | `seed888_Universe80_2021-2026` |
| `b9b6ec6882603cc9` | 0.143 | 2 | -0.0234 | `ts_min(zscore(intrabar_volatility:mean), window=120)` | `seed2029_Universe80_2021-2026` |
| `aaef14b33341039f` | 0.123 | 2 | -0.0221 | `ts_regression_residual(ts_return(close:last, window=5), winsorize(volume:last), window=8)` | `seed42_Universe80_2021-2026` |
| `6078c8f8c9ccf390` | 0.118 | 2 | -0.0271 | `mul(scale_l2(adv:std), winsorize(log_return:sum))` | `seed2027_Universe80_2021-2026` |
| `7abe00f984907bec` | 0.093 | 2 | -0.0200 | `mul(sub(num_trades:max, true_range:sum), signed_rank(volume:sum))` | `seed888_Universe80_2021-2026` |
| `195f8bf96781c36e` | 0.073 | 2 | -0.0090 | `ts_min(signed_sqrt(taker_buy_ratio:last), window=72)` | `seed777_Universe80_2021-2026` |
| `5166de6f9e1479a0` | 0.068 | 2 | -0.0334 | `ts_regression_residual(ts_log_return(close:last, window=3), ts_skew(close:last, window=12), window=48)` | `seed888_Universe80_2021-2026` |
| `c3cca3dfb4ab172b` | 0.054 | 3 | -0.0164 | `add(signed_sqrt(signed_rank(volume:last)), ts_var(zscore(num_trades:last), window=24))` | `seed888_Universe80_2021-2026` |
| `e266aeaa1348e76f` | 0.050 | 3 | -0.0108 | `ts_rank(signed_sqrt(signed_rank(intrabar_volatility:sum)), window=12)` | `seed2029_Universe80_2021-2026` |
| `caa6c98d1a883907` | 0.040 | 2 | -0.0195 | `mul(sub(num_trades:max, true_range:sum), winsorize(volume:last))` | `seed888_Universe80_2021-2026` |
| `6434fd688e723c30` | 0.027 | 3 | -0.0137 | `scale_l1(ts_var(scale_l2(adv:mean), window=72))` | `seed2027_Universe80_2021-2026` |
| `decd0003db7a8c4a` | -0.040 | 2 | -0.0245 | `mul(ts_min(intrabar_volatility:min, window=120), signed_rank(buy_sell_ratio:min))` | `seed555_Universe80_2021-2026` |
| `498dbe4ffb9bb40e` | -0.049 | 2 | -0.0134 | `rank(ts_log_return(dollar_volume:min, window=240))` | `seed777_Universe80_2021-2026` |
| `5a48c20221140023` | -0.055 | 3 | 0.0221 | `ts_min(ts_regression_residual(ts_log_return(close:last, window=3), ts_skew(close:last, window=12), window=48), window=240)` | `seed888_Universe80_2021-2026` |
| `5582a1ab507c2c13` | -0.060 | 2 | -0.0139 | `sub(zscore(taker_buy_ratio:last), ts_cov(close:sum, true_range:min, window=3))` | `seed888_Universe80_2021-2026` |
| `30a17ac53b543796` | -0.105 | 2 | -0.0155 | `ts_var(scale_l2(volume:last), window=24)` | `seed777_Universe80_2021-2026` |
| `5b3adef0edda4c2c` | -0.121 | 2 | 0.0212 | `mul(ts_median(volume:mean, window=24), ts_regression_residual(volume:max, dollar_volume:max, window=8))` | `seed42_Universe80_2021-2026` |
| `6b51a50ea9da5656` | -0.137 | 3 | -0.0251 | `scale_l2(ts_zscore(scale_l2(close:max), window=240))` | `seed777_Universe80_2021-2026` |
| `bd28838473b90e8b` | -0.162 | 3 | -0.0158 | `mul(zscore(ts_mean(taker_buy_ratio:min, window=5)), sub(ts_mean(volume:max, window=3), ts_mean(volume:std, window=72)))` | `seed101_Universe80_2021-2026` |
| `e82b9acb9995b918` | -0.174 | 2 | 0.0281 | `signed_sqrt(ts_regression_residual(volume:last, dollar_volume:last, window=8))` | `seed42_Universe80_2021-2026` |
| `bbff1628e65025f0` | -0.217 | 3 | -0.0138 | `mul(zscore(scale_l2(taker_buy_ratio:last)), scale_l1(winsorize(volume:last)))` | `seed777_Universe80_2021-2026` |
| `f194c83083326f97` | -0.245 | 2 | -0.0144 | `ts_return(winsorize(true_range:min), window=240)` | `seed888_Universe80_2021-2026` |
| `bbf2205646d06160` | -0.250 | 3 | -0.0188 | `scale_l2(ts_zscore(zscore(close:last), window=120))` | `seed888_Universe80_2021-2026` |
| `20ba75aa87b14c96` | -0.252 | 2 | 0.0230 | `signed_sqrt(ts_regression_residual(volume:sum, dollar_volume:sum, window=8))` | `seed42_Universe80_2021-2026` |
| `e719d86631f0a564` | -0.320 | 2 | 0.0085 | `ts_min(zscore(body_ratio:last), window=12)` | `seed2031_Universe80_2021-2026` |
| `0c194b54ce539d24` | -0.335 | 2 | 0.0144 | `ts_regression_residual(ts_regression_residual(volume:last, dollar_volume:last, window=8), winsorize(volume:last), window=8)` | `seed42_Universe80_2021-2026` |
| `e628597e1be38d1c` | -0.421 | 2 | -0.0098 | `ts_var(scale_l2(volume_per_range:sum), window=12)` | `seed2027_Universe80_2021-2026` |
| `00f6b78a533991bf` | -0.484 | 3 | 0.0240 | `mul(sub(ts_skew(volume:mean, window=12), winsorize(volume:last)), ts_regression_residual(ts_log_return(close:last, window=3), ts_skew(close:last, window=12), window=48))` | `seed888_Universe80_2021-2026` |
| `1358e730c7b33852` | -0.569 | 2 | 0.0245 | `add(ts_decay_linear(taker_buy_ratio:min, window=12), ts_regression_residual(volume:last, dollar_volume:last, window=24))` | `seed42_Universe80_2021-2026` |