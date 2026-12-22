# Aggregation Report: Universe20_2021-2026

## Summary Metrics
- **Universe:** `Universe20_2021-2026`
- **Input Candidates:** 407
- **Duplicates Removed:** 54
- **Invalid / Missing IS Sharpe:** 0
- **Missing / Undefined Correlations:** 0
- **Correlation Rejections (Rule B):** 320
- **Replacements (Rule C):** 0
- **Final Retained Alpha Count:** 87

## Retained Alphas
| Alpha ID | IS Sharpe | Depth | IC | Expression | Source Pool |
| :--- | :---: | :---: | :---: | :--- | :--- |
| `c6a8e6ff6b644721` | 3.260 | 2 | -0.0238 | `ts_rank(zscore(body_ratio:last), window=72)` | `seed2025_Universe20_2021-2026` |
| `b34982edffef6344` | 2.395 | 2 | -0.0152 | `log(signed_sqrt(taker_buy_ratio:last))` | `seed777_Universe20_2021-2026` |
| `f785b9fa038d5425` | 2.276 | 2 | -0.0214 | `less(winsorize(true_range:max), zscore(taker_buy_ratio:last))` | `seed888_Universe20_2021-2026` |
| `4e9776f55544bbe7` | 2.112 | 3 | -0.0223 | `greater(zscore(zscore(body_ratio:last)), rank(scale_l2(body_ratio:last)))` | `seed999_Universe20_2021-2026` |
| `f5906e9406d0bde0` | 2.061 | 3 | -0.0485 | `ts_max(rank(zscore(log_return:sum)), window=3)` | `seed2030_Universe20_2021-2026` |
| `346a9f09c5790cbd` | 2.036 | 2 | -0.0432 | `sub(rank(simple_return:sum), scale_l2(vwap:mean))` | `seed2026_Universe20_2021-2026` |
| `3d6662bdb6024337` | 1.982 | 2 | -0.0185 | `ts_delta(scale_maxabs(body_ratio:last), window=24)` | `seed2025_Universe20_2021-2026` |
| `17e6ee262088c443` | 1.902 | 2 | -0.0111 | `ts_median(signed_log1p(order_imbalance:last), window=2)` | `seed888_Universe20_2021-2026` |
| `32674bb9aab515e0` | 1.862 | 2 | -0.0476 | `ts_decay_linear(rank(simple_return:sum), window=5)` | `seed2026_Universe20_2021-2026` |
| `ba17bbb8bc596c18` | 1.636 | 3 | -0.0297 | `ts_delta(scale_maxabs(zscore(simple_return:sum)), window=72)` | `seed2025_Universe20_2021-2026` |
| `452ae85cd2aaa629` | 1.626 | 3 | 0.0277 | `ts_decay_linear(add(winsorize(sell_quote_ratio:last), scale_l2(average_trade_quote:std)), window=2)` | `seed314_Universe20_2021-2026` |
| `50cbfd9a7d9a4e7c` | 1.626 | 2 | -0.0056 | `ts_zscore(winsorize(taker_buy_ratio:last), window=2)` | `seed999_Universe20_2021-2026` |
| `0ace72887e4eb1a2` | 1.570 | 3 | -0.0479 | `signed_rank(ts_max(scale_l1(simple_return:sum), window=2))` | `seed2032_Universe20_2021-2026` |
| `4cceeff582bad1e1` | 1.547 | 3 | 0.0361 | `sub(demean(signed_rank(simple_return:mean)), ts_zscore(zscore(log_return:sum), window=72))` | `seed2030_Universe20_2021-2026` |
| `71fb83a7a8d6b622` | 1.471 | 3 | -0.0274 | `add(neg(signed_rank(quote_imbalance:max)), scale_l2(zscore(simple_return:mean)))` | `seed2031_Universe20_2021-2026` |
| `0e73f1c3c7f5760b` | 1.462 | 3 | -0.0159 | `ts_sum(zscore(zscore(body_ratio:last)), window=3)` | `seed999_Universe20_2021-2026` |
| `d70b9916df0b1a64` | 1.395 | 2 | -0.0083 | `ts_zscore(scale_l1(lower_shadow_ratio:last), window=2)` | `seed2025_Universe20_2021-2026` |
| `d517ab5971194b84` | 1.347 | 3 | -0.0297 | `ts_delta(zscore(zscore(simple_return:sum)), window=12)` | `seed2025_Universe20_2021-2026` |
| `2f8a143433050655` | 1.340 | 2 | -0.0271 | `ts_regression_residual(ts_return(close:last, window=2), zscore(volume:last), window=8)` | `seed42_Universe20_2021-2026` |
| `6c910652dadb24ba` | 1.336 | 2 | 0.0088 | `log(signed_log1p(dollar_volume:min))` | `seed888_Universe20_2021-2026` |
| `254c57fdb2772494` | 1.298 | 1 | -0.0433 | `sqrt(simple_return:last)` | `seed1234_Universe20_2021-2026` |
| `358ab45e89a05bba` | 1.230 | 2 | -0.0243 | `mul(signed_log1p(volume:last), signed_log1p(taker_buy_ratio:last))` | `seed101_Universe20_2021-2026` |
| `7d366e7e3ce17b1c` | 1.221 | 2 | -0.0381 | `mul(winsorize(simple_return:sum), signed_rank(quote_per_range:min))` | `seed2027_Universe20_2021-2026` |
| `1e398cd30e49dc26` | 1.184 | 2 | -0.0353 | `mul(scale_maxabs(adv:mean), zscore(log_return:sum))` | `seed2027_Universe20_2021-2026` |
| `89590dc57786ff0d` | 1.146 | 2 | 0.0244 | `winsorize(signed_rank(average_trade_quote:std))` | `seed555_Universe20_2021-2026` |
| `71b25007bee9c7e5` | 1.103 | 2 | 0.0203 | `less(ts_log_return(volume_per_trade:sum, window=8), zscore(average_trade_quote:std))` | `seed2029_Universe20_2021-2026` |
| `1a02e11dcd33fdc9` | 1.060 | 3 | -0.0333 | `ts_delta(scale_maxabs(zscore(simple_return:sum)), window=24)` | `seed2025_Universe20_2021-2026` |
| `9cea1bf8cfc3ca9d` | 1.022 | 3 | 0.0152 | `add(signed_rank(ts_median(close:sum, window=48)), scale_maxabs(signed_log1p(volume:last)))` | `seed777_Universe20_2021-2026` |
| `f0a2f0ac8f6ea88b` | 1.014 | 3 | -0.0229 | `ts_delta(scale_maxabs(winsorize(simple_return:mean)), window=2)` | `seed2025_Universe20_2021-2026` |
| `b47c91d0a384511d` | 0.990 | 2 | -0.0537 | `add(zscore(simple_return:mean), zscore(intrabar_volatility:mean))` | `seed2029_Universe20_2021-2026` |
| `a8c6e7042cce90c9` | 0.981 | 2 | 0.0223 | `ts_max(greater(close:sum, volume:min), window=72)` | `seed777_Universe20_2021-2026` |
| `08bf1ff11531b8a2` | 0.886 | 2 | -0.0445 | `greater(zscore(simple_return:sum), rank(simple_return:mean))` | `seed2026_Universe20_2021-2026` |
| `f9ab45c8b075df70` | 0.883 | 2 | -0.0158 | `mul(winsorize(volume_per_range:last), winsorize(body_ratio:last))` | `seed2031_Universe20_2021-2026` |
| `eea7c024e7567e36` | 0.875 | 1 | -0.0249 | `log(body_ratio:mean)` | `seed999_Universe20_2021-2026` |
| `05c14a9766c01bba` | 0.871 | 2 | -0.0252 | `ts_zscore(winsorize(simple_return:sum), window=12)` | `seed2027_Universe20_2021-2026` |
| `84816e66443351e8` | 0.826 | 3 | -0.0440 | `ts_max(ts_median(zscore(simple_return:sum), window=2), window=5)` | `seed2032_Universe20_2021-2026` |
| `d4282b8d0b7438c7` | 0.799 | 2 | -0.0267 | `rank(ts_max(body_volatility:min, window=120))` | `seed2028_Universe20_2021-2026` |
| `efb7ba0d0da9e41a` | 0.776 | 3 | 0.0446 | `ts_median(greater(add(quote_imbalance:max, taker_sell_ratio:max), zscore(log_return:sum)), window=2)` | `seed2032_Universe20_2021-2026` |
| `3d3b2fcb60a90d56` | 0.734 | 2 | 0.0230 | `greater(ts_decay_linear(body_ratio:last, window=24), signed_rank(simple_return:sum))` | `seed2025_Universe20_2021-2026` |
| `9b24ffd1cdcf5a1e` | 0.713 | 3 | -0.0398 | `ts_max(rank(sqrt(intrabar_volatility:mean)), window=12)` | `seed555_Universe20_2021-2026` |
| `e9a4b83b47c427d9` | 0.707 | 3 | -0.0342 | `ts_std(scale_l2(zscore(intrabar_volatility:mean)), window=24)` | `seed555_Universe20_2021-2026` |
| `169c365d8e323924` | 0.656 | 2 | -0.0369 | `add(signed_rank(simple_return:sum), zscore(adv:std))` | `seed2027_Universe20_2021-2026` |
| `a444024248d5bd61` | 0.652 | 2 | -0.0331 | `ts_var(zscore(body_volatility:mean), window=120)` | `seed2028_Universe20_2021-2026` |
| `5351cdb5cac1d03f` | 0.651 | 3 | -0.0567 | `sqrt(ts_median(winsorize(simple_return:sum), window=2))` | `seed2031_Universe20_2021-2026` |
| `ed6e0b645cc9a003` | 0.650 | 2 | 0.0228 | `ts_max(signed_rank(quote_per_trade:std), window=240)` | `seed2029_Universe20_2021-2026` |
| `e82b9acb9995b918` | 0.614 | 2 | 0.0365 | `signed_sqrt(ts_regression_residual(volume:last, dollar_volume:last, window=8))` | `seed42_Universe20_2021-2026` |
| `a490adccf4d0c6e9` | 0.610 | 2 | 0.0272 | `mul(ts_regression_residual(volume:sum, dollar_volume:sum, window=5), mul(volume:last, taker_buy_ratio:last))` | `seed42_Universe20_2021-2026` |
| `099fe8d1abbb8f40` | 0.604 | 2 | 0.0283 | `mul(ts_median(volume:mean, window=24), ts_regression_residual(volume:mean, dollar_volume:mean, window=8))` | `seed42_Universe20_2021-2026` |
| `db36278678071331` | 0.594 | 2 | -0.0463 | `ts_max(winsorize(simple_return:mean), window=3)` | `seed2025_Universe20_2021-2026` |
| `f9f3a84dddf2228a` | 0.586 | 2 | -0.0200 | `less(rank(average_trade_quote:std), signed_rank(average_trade_size:min))` | `seed314_Universe20_2021-2026` |
| `637c2f3a9c1de87e` | 0.575 | 3 | 0.0391 | `greater(ts_rank(signed_rank(simple_return:mean), window=72), scale_maxabs(zscore(simple_return:sum)))` | `seed2025_Universe20_2021-2026` |
| `c45b8edf7949aaa8` | 0.573 | 3 | -0.0164 | `rank(rank(sub(buy_sell_ratio:mean, buy_sell_ratio:std)))` | `seed555_Universe20_2021-2026` |
| `ea0b563aebb39871` | 0.546 | 2 | -0.0285 | `ts_delta(winsorize(simple_return:sum), window=5)` | `seed2025_Universe20_2021-2026` |
| `36b32e2b639243f4` | 0.504 | 3 | -0.0425 | `ts_decay_linear(scale_l1(winsorize(simple_return:mean)), window=12)` | `seed1234_Universe20_2021-2026` |
| `19fb60f44328d50b` | 0.500 | 3 | -0.0242 | `ts_max(scale_l2(zscore(intrabar_volatility:std)), window=240)` | `seed555_Universe20_2021-2026` |
| `5f6b0e66dc870a39` | 0.499 | 3 | -0.0326 | `ts_max(scale_l1(zscore(log_return:last)), window=8)` | `seed2027_Universe20_2021-2026` |
| `a8cfa9945e4b99e6` | 0.477 | 3 | -0.0139 | `ts_min(ts_regression_residual(sqrt(close:mean), zscore(taker_buy_ratio:last), window=48), window=48)` | `seed888_Universe20_2021-2026` |
| `7371e189db1ae10d` | 0.396 | 3 | 0.0073 | `less(winsorize(signed_rank(average_trade_quote:std)), ts_median(scale_maxabs(average_trade_quote:std), window=240))` | `seed555_Universe20_2021-2026` |
| `134c5d3c5424e4cc` | 0.387 | 2 | 0.0052 | `abs(signed_rank(quote_imbalance:last))` | `seed2031_Universe20_2021-2026` |
| `ca7de64dc08d1e69` | 0.345 | 2 | -0.0067 | `signed_log1p(ts_argmax(dollar_volume:last, window=12))` | `seed777_Universe20_2021-2026` |
| `a7cc65da19ed9cc5` | 0.312 | 1 | -0.0339 | `ts_log_return(close:min, window=3)` | `seed42_Universe20_2021-2026` |
| `9a7e41fbaa2798e6` | 0.300 | 3 | -0.0436 | `ts_max(demean(demean(log_return:mean)), window=8)` | `seed2026_Universe20_2021-2026` |
| `89aaf6b330cf74ec` | 0.299 | 2 | -0.0207 | `ts_var(scale_l2(adv:std), window=48)` | `seed2027_Universe20_2021-2026` |
| `ad3767f492babdba` | 0.291 | 3 | -0.0211 | `sub(scale_l1(winsorize(volume:last)), scale_l1(ts_sum(close:min, window=240)))` | `seed101_Universe20_2021-2026` |
| `1eb54154582d1969` | 0.285 | 1 | -0.0395 | `rank(simple_return:max)` | `seed2025_Universe20_2021-2026` |
| `a426f542f445b88e` | 0.274 | 3 | 0.0537 | `less(scale_l1(demean(simple_return:sum)), add(sqrt(simple_return:mean), winsorize(log_return:mean)))` | `seed2030_Universe20_2021-2026` |
| `c4958108746ce85e` | 0.273 | 3 | -0.0100 | `ts_zscore(add(winsorize(taker_buy_ratio:sum), winsorize(taker_buy_ratio:sum)), window=48)` | `seed2025_Universe20_2021-2026` |
| `fb18dda5a8bb562e` | 0.253 | 2 | -0.0224 | `add(signed_rank(volume_per_range:last), sign(body_ratio:mean))` | `seed2031_Universe20_2021-2026` |
| `a5ac9d38c98742fb` | 0.248 | 2 | -0.0354 | `ts_max(signed_log1p(simple_return:max), window=12)` | `seed1234_Universe20_2021-2026` |
| `629a7f3b659013fa` | 0.229 | 2 | 0.0105 | `ts_var(signed_sqrt(taker_buy_ratio:last), window=240)` | `seed777_Universe20_2021-2026` |
| `585b0911ee7c6ae9` | 0.208 | 2 | 0.0072 | `greater(ts_mean(close:min, window=72), signed_sqrt(taker_buy_ratio:last))` | `seed777_Universe20_2021-2026` |
| `3f693af4488840da` | 0.163 | 2 | -0.0152 | `ts_mean(sqrt(upper_shadow_ratio:min), window=240)` | `seed999_Universe20_2021-2026` |
| `0f45a99dd64bf108` | 0.154 | 2 | 0.0344 | `neg(rank(intrabar_volatility:last))` | `seed555_Universe20_2021-2026` |
| `3bc07aa3adb104aa` | 0.150 | 3 | 0.0118 | `add(signed_rank(winsorize(close:sum)), sign(zscore(volume:min)))` | `seed888_Universe20_2021-2026` |
| `e0a0a23a60ffcbf0` | 0.108 | 2 | -0.0324 | `greater(zscore(intrabar_volatility:mean), signed_rank(volume_per_range:last))` | `seed2028_Universe20_2021-2026` |
| `413a120da1880f14` | -0.015 | 3 | 0.0216 | `ts_min(ts_regression_residual(ts_log_return(close:last, window=3), zscore(taker_buy_ratio:last), window=48), window=240)` | `seed888_Universe20_2021-2026` |
| `9a01e1a98e0f4f5f` | -0.041 | 2 | 0.0263 | `add(ts_regression_residual(volume:last, dollar_volume:last, window=24), signed_sqrt(volume:last))` | `seed42_Universe20_2021-2026` |
| `8ca9ec87adfc678a` | -0.236 | 3 | -0.0256 | `ts_sum(scale_l2(zscore(simple_return:mean)), window=24)` | `seed2031_Universe20_2021-2026` |
| `b65c86707d898db9` | -0.251 | 2 | -0.0185 | `add(scale_l2(body_ratio:last), zscore(upper_shadow_ratio:min))` | `seed2025_Universe20_2021-2026` |
| `3a9977082db8f06e` | -0.285 | 3 | -0.0252 | `add(ts_rank(signed_sqrt(close:mean), window=5), signed_rank(signed_sqrt(volume:last)))` | `seed888_Universe20_2021-2026` |
| `6ec490df72524e28` | -0.362 | 3 | -0.0087 | `ts_min(signed_log1p(signed_log1p(buy_sell_ratio:last)), window=72)` | `seed555_Universe20_2021-2026` |
| `90900f90799326e1` | -0.363 | 3 | -0.0176 | `abs(sub(zscore(simple_return:sum), scale_l1(upper_shadow_ratio:min)))` | `seed2025_Universe20_2021-2026` |
| `666783b3e77d3498` | -0.597 | 2 | -0.0209 | `sign(ts_log_return(close:last, window=3))` | `seed42_Universe20_2021-2026` |
| `8762d906961aa986` | -0.702 | 2 | -0.0221 | `ts_var(ts_log_return(close:last, window=5), window=8)` | `seed42_Universe20_2021-2026` |
| `2e92cc06986dd644` | -0.748 | 3 | 0.0084 | `sub(sign(scale_l2(body_ratio:last)), zscore(winsorize(body_ratio:sum)))` | `seed2025_Universe20_2021-2026` |
| `f5d171800febc6fc` | -0.841 | 3 | -0.0200 | `signed_rank(ts_rank(signed_sqrt(close:mean), window=5))` | `seed888_Universe20_2021-2026` |
| `2408fe154bdf43a0` | -1.319 | 3 | -0.0137 | `demean(ts_zscore(signed_rank(intrabar_volatility:sum), window=48))` | `seed2029_Universe20_2021-2026` |