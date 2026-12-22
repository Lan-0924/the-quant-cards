# Aggregation Report: Universe50_2021-2026

## Summary Metrics
- **Universe:** `Universe50_2021-2026`
- **Input Candidates:** 440
- **Duplicates Removed:** 52
- **Invalid / Missing IS Sharpe:** 0
- **Missing / Undefined Correlations:** 0
- **Correlation Rejections (Rule B):** 319
- **Replacements (Rule C):** 0
- **Final Retained Alpha Count:** 121

## Retained Alphas
| Alpha ID | IS Sharpe | Depth | IC | Expression | Source Pool |
| :--- | :---: | :---: | :---: | :--- | :--- |
| `74a541bcbcb7ed6a` | 5.448 | 2 | 0.0308 | `sub(signed_sqrt(upper_shadow_ratio:last), demean(body_ratio:last))` | `seed999_Universe50_2021-2026` |
| `60b5f76ad4895cf9` | 5.446 | 2 | -0.0228 | `add(scale_l2(body_ratio:last), winsorize(lower_shadow_ratio:last))` | `seed2025_Universe50_2021-2026` |
| `733e1ee89be63c22` | 4.542 | 3 | -0.0257 | `sign(greater(rank(body_ratio:last), scale_maxabs(order_imbalance:std)))` | `seed999_Universe50_2021-2026` |
| `67e057b6996dd831` | 3.844 | 2 | -0.0184 | `sub(signed_rank(lower_shadow_ratio:last), signed_rank(quote_imbalance:std))` | `seed2031_Universe50_2021-2026` |
| `4a363d7701b01de3` | 3.537 | 3 | 0.0250 | `greater(ts_median(ts_median(body_ratio:max, window=3), window=72), zscore(signed_rank(body_ratio:last)))` | `seed999_Universe50_2021-2026` |
| `5d8043c09a65988f` | 2.998 | 2 | -0.0199 | `ts_delta(zscore(body_ratio:last), window=5)` | `seed2025_Universe50_2021-2026` |
| `1b4c001752ea3799` | 2.965 | 1 | -0.0157 | `log(taker_buy_ratio:last)` | `seed777_Universe50_2021-2026` |
| `4ea78d0f421f6e69` | 2.689 | 2 | -0.0070 | `ts_delta(scale_l1(lower_shadow_ratio:last), window=24)` | `seed2025_Universe50_2021-2026` |
| `c1bef8592bb8815b` | 2.630 | 3 | -0.0457 | `ts_decay_linear(add(signed_rank(simple_return:sum), scale_l2(body_ratio:last)), window=2)` | `seed2025_Universe50_2021-2026` |
| `8c573d6aedb43507` | 2.443 | 3 | -0.0323 | `ts_delta(add(signed_rank(simple_return:sum), scale_l2(body_ratio:last)), window=24)` | `seed2025_Universe50_2021-2026` |
| `e1afb0258c4553ae` | 2.133 | 3 | -0.0528 | `signed_sqrt(add(winsorize(log_return:sum), sqrt(simple_return:last)))` | `seed2030_Universe50_2021-2026` |
| `2f29e7ae43ffa449` | 2.024 | 2 | -0.0241 | `ts_delta(signed_rank(simple_return:sum), window=3)` | `seed2027_Universe50_2021-2026` |
| `0a686126b3f1be83` | 1.914 | 3 | -0.0452 | `ts_max(rank(signed_rank(simple_return:sum)), window=5)` | `seed2032_Universe50_2021-2026` |
| `335b0ffc388c0148` | 1.870 | 3 | -0.0346 | `signed_rank(mul(scale_l2(adv:std), demean(log_return:sum)))` | `seed2027_Universe50_2021-2026` |
| `78d60108760fa337` | 1.849 | 3 | 0.0399 | `ts_decay_linear(less(zscore(log_return:sum), signed_rank(quote_volume:last)), window=2)` | `seed2032_Universe50_2021-2026` |
| `34bedde3003ae4de` | 1.820 | 3 | -0.0351 | `sign(ts_decay_linear(zscore(simple_return:sum), window=24))` | `seed2026_Universe50_2021-2026` |
| `448f7802b26b5dec` | 1.775 | 2 | -0.0204 | `less(winsorize(simple_return:last), winsorize(body_ratio:last))` | `seed2031_Universe50_2021-2026` |
| `607a4952eb93a993` | 1.768 | 2 | -0.0172 | `less(zscore(close:min), winsorize(order_imbalance:last))` | `seed888_Universe50_2021-2026` |
| `e4774d40cce706ba` | 1.740 | 2 | -0.0159 | `ts_var(signed_rank(quote_volume:mean), window=24)` | `seed2030_Universe50_2021-2026` |
| `365c07e35fd23cf1` | 1.613 | 3 | -0.0528 | `add(ts_decay_linear(signed_rank(simple_return:sum), window=3), rank(zscore(intrabar_volatility:sum)))` | `seed2029_Universe50_2021-2026` |
| `eabf1393105ad529` | 1.594 | 3 | -0.0182 | `ts_max(less(rank(sell_quote_ratio:std), signed_rank(average_trade_size:min)), window=2)` | `seed314_Universe50_2021-2026` |
| `4187b3ec7b30062b` | 1.591 | 3 | 0.0237 | `ts_delta(greater(scale_maxabs(quote_imbalance:std), signed_rank(simple_return:sum)), window=72)` | `seed2025_Universe50_2021-2026` |
| `34b59161ca1c4156` | 1.542 | 3 | 0.0225 | `rank(mul(scale_l2(sell_quote_ratio:std), scale_l1(average_trade_quote:std)))` | `seed314_Universe50_2021-2026` |
| `5b642835c3a6417d` | 1.512 | 3 | -0.0418 | `greater(sub(zscore(simple_return:sum), scale_l1(upper_shadow_ratio:last)), greater(scale_maxabs(body_ratio:std), signed_rank(simple_return:sum)))` | `seed2025_Universe50_2021-2026` |
| `4229e7966933d549` | 1.508 | 2 | -0.0247 | `ts_rank(signed_rank(log_return:sum), window=8)` | `seed2027_Universe50_2021-2026` |
| `ac6f9095ce98334d` | 1.451 | 3 | -0.0572 | `log(scale_l1(signed_rank(simple_return:mean)))` | `seed2030_Universe50_2021-2026` |
| `9426393db4174111` | 1.441 | 2 | 0.0301 | `greater(signed_rank(simple_return:sum), zscore(log_return:sum))` | `seed2027_Universe50_2021-2026` |
| `45ea3a9505d47410` | 1.377 | 2 | 0.0187 | `add(scale_maxabs(sell_quote_ratio:std), scale_l1(average_trade_quote:std))` | `seed314_Universe50_2021-2026` |
| `c150b2b7ce8a2098` | 1.356 | 2 | -0.0181 | `less(signed_rank(lower_shadow_ratio:last), signed_sqrt(body_ratio:last))` | `seed999_Universe50_2021-2026` |
| `584dd76761581553` | 1.353 | 3 | -0.0320 | `rank(ts_decay_linear(winsorize(log_return:sum), window=72))` | `seed2027_Universe50_2021-2026` |
| `1c0760055d519a47` | 1.325 | 3 | -0.0214 | `add(signed_rank(signed_sqrt(volume:last)), scale_l2(zscore(order_imbalance:last)))` | `seed888_Universe50_2021-2026` |
| `d3d5436b185f17fd` | 1.279 | 2 | 0.0414 | `greater(signed_rank(true_range:min), zscore(simple_return:sum))` | `seed2030_Universe50_2021-2026` |
| `667b5de939b97c41` | 1.250 | 3 | -0.0382 | `mul(signed_log1p(winsorize(log_return:sum)), ts_cov(ts_log_return(log_return:max, window=48), zscore(log_return:sum), window=240))` | `seed2032_Universe50_2021-2026` |
| `09eb22832f4d8dc5` | 1.138 | 3 | -0.0315 | `ts_beta(scale_l2(zscore(intrabar_volatility:sum)), sqrt(winsorize(intrabar_volatility:sum)), window=48)` | `seed555_Universe50_2021-2026` |
| `8e136d00c381dd4b` | 1.110 | 3 | -0.0423 | `ts_max(winsorize(zscore(simple_return:sum)), window=8)` | `seed2026_Universe50_2021-2026` |
| `3d3b2fcb60a90d56` | 1.096 | 2 | 0.0228 | `greater(ts_decay_linear(body_ratio:last, window=24), signed_rank(simple_return:sum))` | `seed2025_Universe50_2021-2026` |
| `0263f1946d7e038d` | 1.063 | 3 | -0.0428 | `ts_decay_linear(scale_maxabs(zscore(log_return:mean)), window=8)` | `seed2027_Universe50_2021-2026` |
| `91255768a2227828` | 1.058 | 2 | -0.0086 | `ts_mean(signed_sqrt(taker_buy_ratio:last), window=8)` | `seed101_Universe50_2021-2026` |
| `75f9e90730c92b77` | 1.033 | 2 | -0.0272 | `mul(less(body_ratio:last, intrabar_volatility:mean), zscore(simple_return:sum))` | `seed1234_Universe50_2021-2026` |
| `db95d13de3f6bea1` | 1.028 | 3 | -0.0072 | `signed_log1p(scale_l2(signed_rank(lower_shadow_ratio:min)))` | `seed2031_Universe50_2021-2026` |
| `e1974dd7c30fb7d7` | 1.008 | 3 | 0.0391 | `greater(abs(ts_regression_residual(quote_volume:min, quote_volume:std, window=2)), ts_decay_linear(demean(log_return:sum), window=12))` | `seed2030_Universe50_2021-2026` |
| `c69dcb2bb37918c1` | 1.007 | 3 | -0.0468 | `add(signed_log1p(signed_rank(simple_return:sum)), ts_max(zscore(log_return:mean), window=24))` | `seed2026_Universe50_2021-2026` |
| `1820c7520c04dfd3` | 0.997 | 2 | 0.0342 | `less(zscore(log_return:mean), signed_rank(log_return:max))` | `seed2026_Universe50_2021-2026` |
| `2e6fa4eee629ee62` | 0.991 | 1 | 0.0164 | `demean(average_trade_quote:std)` | `seed314_Universe50_2021-2026` |
| `e5bbe259a02d3e9d` | 0.966 | 3 | 0.0283 | `ts_zscore(mul(winsorize(simple_return:mean), demean(volume_per_range:min)), window=240)` | `seed2031_Universe50_2021-2026` |
| `e8e61d55fdc07ce3` | 0.959 | 3 | -0.0143 | `abs(rank(ts_argmax(low:last, window=48)))` | `seed314_Universe50_2021-2026` |
| `614db99ee163d0d7` | 0.936 | 2 | -0.0164 | `ts_rank(ts_return(close:last, window=5), window=3)` | `seed42_Universe50_2021-2026` |
| `16afe18655d1406e` | 0.921 | 3 | -0.0185 | `ts_median(less(rank(sell_quote_ratio:std), signed_rank(average_trade_size:min)), window=12)` | `seed314_Universe50_2021-2026` |
| `665047cc3bd5117a` | 0.917 | 3 | -0.0326 | `add(ts_regression_residual(ts_log_return(close:last, window=3), zscore(order_imbalance:std), window=48), scale_l1(signed_log1p(volume:last)))` | `seed888_Universe50_2021-2026` |
| `6d26bd745dccf0ff` | 0.899 | 2 | -0.0321 | `ts_max(signed_rank(log_return:sum), window=48)` | `seed2026_Universe50_2021-2026` |
| `be8eeb62d2764373` | 0.831 | 2 | -0.0376 | `ts_max(sqrt(intrabar_volatility:mean), window=12)` | `seed1234_Universe50_2021-2026` |
| `f3791c4d4e4c707e` | 0.820 | 3 | 0.0089 | `add(ts_decay_linear(scale_maxabs(average_trade_quote:std), window=120), winsorize(zscore(average_trade_size:sum)))` | `seed314_Universe50_2021-2026` |
| `4738c34e6a4b1fb4` | 0.818 | 2 | -0.0231 | `ts_std(winsorize(intrabar_volatility:std), window=5)` | `seed1234_Universe50_2021-2026` |
| `aa8ff2386db81982` | 0.805 | 2 | -0.0138 | `ts_zscore(signed_rank(log_return:sum), window=2)` | `seed2026_Universe50_2021-2026` |
| `fbc9f624326ed173` | 0.781 | 2 | -0.0158 | `rank(ts_mean(taker_buy_ratio:min, window=12))` | `seed101_Universe50_2021-2026` |
| `7aa8b5a2512a0505` | 0.779 | 2 | -0.0273 | `ts_max(signed_rank(intrabar_volatility:mean), window=240)` | `seed2028_Universe50_2021-2026` |
| `eaf8d9cd119c8930` | 0.740 | 3 | -0.0160 | `ts_zscore(scale_l2(scale_maxabs(vwap:min)), window=72)` | `seed2026_Universe50_2021-2026` |
| `ca80e3cfd8248d2f` | 0.723 | 3 | 0.0154 | `greater(sub(ts_mean(close:last, window=5), signed_sqrt(volume:last)), neg(signed_sqrt(taker_buy_ratio:last)))` | `seed101_Universe50_2021-2026` |
| `c85285f038c04492` | 0.710 | 2 | -0.0132 | `less(zscore(close:min), zscore(num_trades:last))` | `seed888_Universe50_2021-2026` |
| `f9fb1d8d0fbb5e80` | 0.687 | 1 | -0.0158 | `ts_mean(taker_buy_ratio:min, window=2)` | `seed101_Universe50_2021-2026` |
| `6a8c42ade0be594f` | 0.687 | 2 | -0.0122 | `ts_return(winsorize(true_range:min), window=120)` | `seed888_Universe50_2021-2026` |
| `8fc22dfe4d171aa9` | 0.682 | 2 | -0.0285 | `ts_delta(winsorize(simple_return:mean), window=12)` | `seed2031_Universe50_2021-2026` |
| `b98a379e30ea1db2` | 0.666 | 2 | 0.0163 | `ts_std(scale_maxabs(average_trade_quote:std), window=72)` | `seed555_Universe50_2021-2026` |
| `b8dcbdeb82bc796f` | 0.648 | 3 | -0.0425 | `abs(ts_median(winsorize(simple_return:max), window=2))` | `seed2032_Universe50_2021-2026` |
| `b98cdb9b30907bab` | 0.642 | 3 | -0.0474 | `sqrt(mul(sqrt(intrabar_volatility:sum), signed_sqrt(body_ratio:mean)))` | `seed2028_Universe50_2021-2026` |
| `6a128047c3c73256` | 0.618 | 2 | -0.0123 | `add(scale_l1(dollar_volume:last), ts_delta(true_range:mean, window=240))` | `seed888_Universe50_2021-2026` |
| `5db18463f0f0bb7e` | 0.573 | 3 | -0.0373 | `signed_log1p(ts_max(rank(intrabar_volatility:last), window=5))` | `seed1234_Universe50_2021-2026` |
| `aaef14b33341039f` | 0.526 | 2 | -0.0219 | `ts_regression_residual(ts_return(close:last, window=5), winsorize(volume:last), window=8)` | `seed42_Universe50_2021-2026` |
| `29edd1ef58ed61bb` | 0.520 | 2 | -0.0283 | `ts_max(winsorize(simple_return:sum), window=120)` | `seed2025_Universe50_2021-2026` |
| `4798608651a870fb` | 0.502 | 3 | -0.0147 | `signed_sqrt(add(zscore(num_trades:last), winsorize(order_imbalance:last)))` | `seed888_Universe50_2021-2026` |
| `4cbf2dae756266f2` | 0.459 | 3 | -0.0107 | `greater(sub(ts_mean(dollar_volume:sum, window=5), signed_sqrt(volume:last)), sub(ts_mean(dollar_volume:sum, window=240), winsorize(volume:last)))` | `seed101_Universe50_2021-2026` |
| `53e9797678f2b8b1` | 0.453 | 3 | 0.0329 | `greater(ts_corr(ts_var(average_trade_quote:mean, window=72), winsorize(average_trade_quote:std), window=24), ts_max(zscore(intrabar_volatility:mean), window=2))` | `seed555_Universe50_2021-2026` |
| `e6ca43d495bd8426` | 0.447 | 3 | -0.0323 | `ts_sum(sub(winsorize(simple_return:sum), greater(simple_return:max, upper_shadow_ratio:max)), window=24)` | `seed2025_Universe50_2021-2026` |
| `3da5f6c525f883ae` | 0.407 | 2 | -0.0143 | `ts_std(scale_l2(volume:sum), window=5)` | `seed777_Universe50_2021-2026` |
| `2ae267ed1d5e6b80` | 0.405 | 1 | -0.0352 | `rank(intrabar_volatility:min)` | `seed2029_Universe50_2021-2026` |
| `7ca73b8f1ccda097` | 0.397 | 2 | 0.0238 | `less(zscore(simple_return:mean), zscore(log_return:sum))` | `seed2027_Universe50_2021-2026` |
| `0014cf24a76cb446` | 0.390 | 2 | -0.0306 | `ts_sum(scale_maxabs(log_return:sum), window=12)` | `seed2026_Universe50_2021-2026` |
| `cae86459a32a3c31` | 0.374 | 1 | -0.0330 | `ts_zscore(close:last, window=24)` | `seed42_Universe50_2021-2026` |
| `534398551cef1445` | 0.346 | 2 | -0.0267 | `ts_var(signed_rank(simple_return:sum), window=5)` | `seed2026_Universe50_2021-2026` |
| `17ce5ed6ce888bcd` | 0.330 | 1 | -0.0360 | `rank(intrabar_volatility:max)` | `seed2029_Universe50_2021-2026` |
| `32d62798338b3b76` | 0.325 | 2 | -0.0249 | `ts_var(signed_sqrt(intrabar_volatility:sum), window=120)` | `seed2028_Universe50_2021-2026` |
| `98fcba0567f6b05b` | 0.313 | 2 | 0.0105 | `ts_regression_residual(ts_regression_residual(volume:max, dollar_volume:max, window=8), winsorize(volume:last), window=8)` | `seed42_Universe50_2021-2026` |
| `c1f08eca3960a07a` | 0.294 | 2 | -0.0269 | `ts_var(ts_log_return(close:last, window=2), window=8)` | `seed42_Universe50_2021-2026` |
| `2f0e7ea82d632d01` | 0.291 | 2 | -0.0085 | `abs(zscore(body_ratio:last))` | `seed2031_Universe50_2021-2026` |
| `da5c022a9e1db81f` | 0.250 | 3 | -0.0176 | `ts_var(ts_return(signed_sqrt(close:min), window=2), window=3)` | `seed888_Universe50_2021-2026` |
| `0f45a99dd64bf108` | 0.204 | 2 | 0.0336 | `neg(rank(intrabar_volatility:last))` | `seed555_Universe50_2021-2026` |
| `a581d16c6f5cf872` | 0.172 | 2 | -0.0269 | `sub(zscore(intrabar_volatility:sum), ts_zscore(trades_per_volume:mean, window=72))` | `seed555_Universe50_2021-2026` |
| `5b3adef0edda4c2c` | 0.157 | 2 | 0.0215 | `mul(ts_median(volume:mean, window=24), ts_regression_residual(volume:max, dollar_volume:max, window=8))` | `seed42_Universe50_2021-2026` |
| `61671c1392a7e237` | 0.146 | 3 | -0.0308 | `demean(ts_return(signed_sqrt(close:min), window=2))` | `seed888_Universe50_2021-2026` |
| `55b20ee7ecb2442b` | 0.143 | 2 | -0.0300 | `ts_cov(ts_log_return(log_return:max, window=48), zscore(log_return:sum), window=240)` | `seed2032_Universe50_2021-2026` |
| `38717ec784906bce` | 0.136 | 3 | 0.0203 | `ts_min(ts_regression_residual(ts_log_return(close:last, window=3), zscore(order_imbalance:std), window=48), window=240)` | `seed888_Universe50_2021-2026` |
| `f210f0d265e8aa09` | 0.128 | 2 | 0.0334 | `mul(signed_rank(simple_return:sum), demean(volume_per_range:min))` | `seed2031_Universe50_2021-2026` |
| `6bba81d7f4d31fa3` | 0.114 | 3 | -0.0186 | `ts_rank(signed_rank(winsorize(intrabar_volatility:sum)), window=120)` | `seed1234_Universe50_2021-2026` |
| `574d3b59a316254a` | 0.111 | 2 | 0.0246 | `ts_min(zscore(simple_return:sum), window=48)` | `seed2031_Universe50_2021-2026` |
| `043c9db587c05627` | 0.096 | 2 | -0.0115 | `ts_min(winsorize(quote_imbalance:last), window=48)` | `seed2031_Universe50_2021-2026` |
| `fc11098b4dd1ceec` | 0.095 | 3 | 0.0170 | `ts_min(ts_log_return(signed_log1p(close:min), window=72), window=240)` | `seed888_Universe50_2021-2026` |
| `8058c4115043e323` | 0.073 | 2 | -0.0088 | `signed_rank(signed_rank(quote_volume:min))` | `seed1234_Universe50_2021-2026` |
| `e82b9acb9995b918` | 0.069 | 2 | 0.0283 | `signed_sqrt(ts_regression_residual(volume:last, dollar_volume:last, window=8))` | `seed42_Universe50_2021-2026` |
| `aa41d406d19c1ac1` | 0.065 | 3 | -0.0180 | `mul(winsorize(ts_delta(close:mean, window=2)), add(winsorize(volume:last), scale_l1(volume:last)))` | `seed101_Universe50_2021-2026` |
| `61c143068700f8dd` | 0.065 | 2 | -0.0346 | `mul(scale_l2(adv:std), demean(log_return:sum))` | `seed2027_Universe50_2021-2026` |
| `c88ccfbba12c3ddf` | 0.013 | 3 | -0.0150 | `scale_maxabs(ts_log_return(signed_log1p(close:min), window=72))` | `seed888_Universe50_2021-2026` |
| `1cc46a1ab88c9402` | -0.019 | 2 | 0.0113 | `ts_rank(ts_regression_residual(volume:last, dollar_volume:last, window=8), window=3)` | `seed42_Universe50_2021-2026` |
| `4977b8914d6bf767` | -0.033 | 3 | -0.0155 | `zscore(mul(sqrt(volume:last), zscore(taker_buy_ratio:last)))` | `seed101_Universe50_2021-2026` |
| `4473ad9e51218438` | -0.077 | 2 | 0.0070 | `ts_std(rank(taker_buy_ratio:mean), window=48)` | `seed777_Universe50_2021-2026` |
| `666783b3e77d3498` | -0.080 | 2 | -0.0214 | `sign(ts_log_return(close:last, window=3))` | `seed42_Universe50_2021-2026` |
| `52f624d15283f48a` | -0.111 | 2 | -0.0140 | `mul(ts_median(volume:mean, window=24), ts_zscore(taker_buy_ratio:last, window=120))` | `seed42_Universe50_2021-2026` |
| `3b193efb001058ad` | -0.117 | 3 | -0.0212 | `ts_var(ts_return(signed_sqrt(close:min), window=240), window=240)` | `seed888_Universe50_2021-2026` |
| `fb88d0bdbbc70bb4` | -0.124 | 2 | 0.0240 | `ts_median(ts_corr(volume:std, dollar_volume:std, window=24), window=24)` | `seed42_Universe50_2021-2026` |
| `56e0bb898194baea` | -0.135 | 2 | -0.0112 | `signed_log1p(rank(taker_buy_ratio:mean))` | `seed777_Universe50_2021-2026` |
| `caa6c98d1a883907` | -0.174 | 2 | -0.0152 | `mul(sub(num_trades:max, true_range:sum), winsorize(volume:last))` | `seed888_Universe50_2021-2026` |
| `e41a4196ef8f1f75` | -0.231 | 3 | -0.0209 | `ts_sum(ts_zscore(signed_rank(simple_return:sum), window=24), window=240)` | `seed2025_Universe50_2021-2026` |
| `ed3b7ca90e3fa617` | -0.231 | 2 | -0.0162 | `less(ts_regression_residual(volume:mean, dollar_volume:mean, window=8), signed_rank(volume:last))` | `seed42_Universe50_2021-2026` |
| `bb6c3a12e9f44fef` | -0.351 | 2 | -0.0126 | `ts_return(signed_sqrt(close:min), window=240)` | `seed888_Universe50_2021-2026` |
| `270eb320be3effe6` | -0.451 | 3 | -0.0056 | `ts_std(less(zscore(simple_return:mean), winsorize(log_return:mean)), window=24)` | `seed2027_Universe50_2021-2026` |
| `76aa41fe2075dbb0` | -0.469 | 3 | -0.0089 | `add(ts_decay_linear(demean(log_return:sum), window=72), ts_std(zscore(dollar_volume:std), window=24))` | `seed2027_Universe50_2021-2026` |
| `1358e730c7b33852` | -0.561 | 2 | 0.0236 | `add(ts_decay_linear(taker_buy_ratio:min, window=12), ts_regression_residual(volume:last, dollar_volume:last, window=24))` | `seed42_Universe50_2021-2026` |
| `b8a81d10fd45d1af` | -0.567 | 3 | 0.0264 | `neg(ts_log_return(signed_log1p(close:min), window=8))` | `seed888_Universe50_2021-2026` |
| `6fd4c8cce218bbb3` | -0.612 | 3 | -0.0162 | `add(ts_regression_residual(ts_log_return(close:last, window=3), zscore(order_imbalance:std), window=48), sqrt(ts_argmin(true_range:min, window=3)))` | `seed888_Universe50_2021-2026` |
| `e7f0c32a35f18465` | -0.677 | 3 | -0.0161 | `signed_rank(ts_zscore(ts_mean(close:last, window=240), window=8))` | `seed777_Universe50_2021-2026` |
| `ca56cfb0225ea8dc` | -0.768 | 3 | -0.0159 | `ts_var(ts_return(signed_sqrt(close:min), window=240), window=3)` | `seed888_Universe50_2021-2026` |
| `69c8124e38fe564c` | -0.835 | 2 | -0.0065 | `ts_min(signed_sqrt(body_ratio:last), window=72)` | `seed2028_Universe50_2021-2026` |