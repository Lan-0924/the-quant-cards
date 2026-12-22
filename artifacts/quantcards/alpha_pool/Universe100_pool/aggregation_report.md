# Aggregation Report: Universe100_2021-2026

## Summary Metrics
- **Universe:** `Universe100_2021-2026`
- **Input Candidates:** 471
- **Duplicates Removed:** 65
- **Invalid / Missing IS Sharpe:** 0
- **Missing / Undefined Correlations:** 0
- **Correlation Rejections (Rule B):** 334
- **Replacements (Rule C):** 0
- **Final Retained Alpha Count:** 137

## Retained Alphas
| Alpha ID | IS Sharpe | Depth | IC | Expression | Source Pool |
| :--- | :---: | :---: | :---: | :--- | :--- |
| `703facbc422773ee` | 10.229 | 2 | 0.0358 | `sub(signed_rank(upper_shadow_ratio:last), winsorize(body_ratio:last))` | `seed999_Universe100_2021-2026` |
| `34fa29c39374815d` | 9.143 | 1 | -0.0360 | `rank(body_ratio:last)` | `seed2029_Universe100_2021-2026` |
| `2ba62423704bfa9d` | 7.694 | 2 | -0.0200 | `mul(scale_l2(upper_shadow_ratio:last), scale_l1(quote_imbalance:min))` | `seed2031_Universe100_2021-2026` |
| `5c700f3d39b04040` | 7.540 | 3 | -0.0265 | `mul(rank(demean(lower_shadow_ratio:std)), ts_zscore(scale_maxabs(body_ratio:last), window=12))` | `seed2025_Universe100_2021-2026` |
| `5828ff86cd16248e` | 6.694 | 2 | -0.0224 | `greater(signed_rank(simple_return:sum), zscore(upper_shadow_ratio:last))` | `seed2025_Universe100_2021-2026` |
| `f908217076f67115` | 5.962 | 3 | -0.0274 | `rank(ts_delta(signed_rank(simple_return:last), window=48))` | `seed2025_Universe100_2021-2026` |
| `99e58ddfd4b6892c` | 5.692 | 2 | -0.0250 | `ts_delta(zscore(body_ratio:last), window=12)` | `seed2031_Universe100_2021-2026` |
| `95fb8cfa40ca525e` | 4.797 | 3 | -0.0376 | `greater(ts_zscore(zscore(simple_return:sum), window=24), less(signed_rank(body_ratio:last), scale_l1(taker_buy_ratio:mean)))` | `seed2025_Universe100_2021-2026` |
| `8eebf35ae8c52490` | 4.691 | 3 | -0.0296 | `add(ts_rank(sub(body_ratio:last, quote_imbalance:mean), window=3), mul(scale_maxabs(simple_return:sum), signed_rank(lower_shadow_ratio:last)))` | `seed2031_Universe100_2021-2026` |
| `ab9f3954c81bc966` | 4.288 | 2 | 0.0164 | `rank(winsorize(sell_quote_ratio:last))` | `seed314_Universe100_2021-2026` |
| `d3dafd20ba9034ee` | 4.013 | 2 | -0.0427 | `sub(rank(log_return:sum), scale_maxabs(vwap:min))` | `seed2027_Universe100_2021-2026` |
| `1b1518736cc43dc8` | 3.914 | 3 | -0.0470 | `scale_maxabs(ts_max(rank(simple_return:mean), window=2))` | `seed2029_Universe100_2021-2026` |
| `f0db0fed231085d3` | 3.767 | 2 | -0.0225 | `less(ts_log_return(volume_per_trade:sum, window=8), signed_rank(body_ratio:last))` | `seed2029_Universe100_2021-2026` |
| `bcbb400ede8a7462` | 3.698 | 2 | 0.0201 | `greater(demean(quote_imbalance:min), signed_rank(body_ratio:last))` | `seed2031_Universe100_2021-2026` |
| `d00f4297ff9fadb9` | 3.513 | 2 | -0.0266 | `ts_delta(signed_rank(log_return:sum), window=3)` | `seed2027_Universe100_2021-2026` |
| `b9325d7881ba99f7` | 3.385 | 3 | -0.0460 | `greater(sub(zscore(simple_return:sum), rank(upper_shadow_ratio:last)), less(signed_rank(body_ratio:last), scale_l1(taker_buy_ratio:mean)))` | `seed2025_Universe100_2021-2026` |
| `f0cb0e0ebf80ee58` | 3.314 | 2 | -0.0274 | `ts_delta(signed_rank(simple_return:mean), window=5)` | `seed2025_Universe100_2021-2026` |
| `adeb6458419a30c0` | 3.272 | 2 | 0.0225 | `greater(neg(body_ratio:last), sqrt(taker_buy_ratio:min))` | `seed999_Universe100_2021-2026` |
| `c5b81af9830dd017` | 3.230 | 3 | -0.0467 | `ts_max(rank(scale_maxabs(simple_return:sum)), window=3)` | `seed2032_Universe100_2021-2026` |
| `f5bb38a27cbb8ed6` | 3.212 | 2 | -0.0241 | `ts_rank(signed_rank(simple_return:sum), window=5)` | `seed2029_Universe100_2021-2026` |
| `17c5450350cafe8e` | 2.902 | 3 | -0.0357 | `ts_delta(sub(zscore(simple_return:sum), rank(upper_shadow_ratio:last)), window=24)` | `seed2025_Universe100_2021-2026` |
| `eebf5fb632bfbc3b` | 2.640 | 3 | -0.0228 | `sub(signed_log1p(scale_maxabs(log_return:sum)), neg(abs(taker_buy_ratio:sum)))` | `seed2032_Universe100_2021-2026` |
| `f3c5eaa568a61d62` | 2.626 | 3 | 0.0453 | `greater(sub(sqrt(simple_return:last), zscore(intrabar_volatility:mean)), signed_rank(zscore(body_ratio:last)))` | `seed1234_Universe100_2021-2026` |
| `f58c9b6be2676f6b` | 2.599 | 1 | -0.0382 | `ts_zscore(close:last, window=12)` | `seed42_Universe100_2021-2026` |
| `ef1cf103facb5811` | 2.564 | 3 | -0.0509 | `add(scale_maxabs(signed_rank(intrabar_volatility:sum)), scale_maxabs(zscore(simple_return:mean)))` | `seed2029_Universe100_2021-2026` |
| `9535fe716c28558d` | 2.559 | 2 | -0.0219 | `less(scale_maxabs(lower_shadow_ratio:last), scale_maxabs(body_ratio:last))` | `seed999_Universe100_2021-2026` |
| `6da382815ab0dd94` | 2.519 | 2 | -0.0233 | `ts_return(rank(body_ratio:last), window=72)` | `seed2025_Universe100_2021-2026` |
| `ba23fdc965662e91` | 2.441 | 3 | -0.0183 | `less(ts_var(scale_l2(log_return:sum), window=120), scale_l1(signed_rank(simple_return:sum)))` | `seed2027_Universe100_2021-2026` |
| `23bc3652aa132841` | 2.428 | 2 | -0.0157 | `log(signed_rank(taker_buy_ratio:min))` | `seed777_Universe100_2021-2026` |
| `5769a1a44ac92c4d` | 2.358 | 1 | -0.0242 | `rank(body_ratio:sum)` | `seed999_Universe100_2021-2026` |
| `1cb560749efcbde6` | 2.325 | 2 | -0.0129 | `add(ts_skew(close:max, window=12), winsorize(taker_buy_ratio:min))` | `seed777_Universe100_2021-2026` |
| `11dbed48e947c69a` | 2.216 | 2 | 0.0281 | `less(scale_l1(log_return:sum), scale_l2(vwap:min))` | `seed2026_Universe100_2021-2026` |
| `a706ec8fb4fc4187` | 2.210 | 1 | 0.0178 | `rank(sell_quote_ratio:std)` | `seed314_Universe100_2021-2026` |
| `4b136ef33e5acd67` | 2.192 | 2 | 0.0296 | `less(zscore(simple_return:mean), signed_rank(log_return:sum))` | `seed2027_Universe100_2021-2026` |
| `5f7633eb9f114739` | 2.186 | 3 | -0.0160 | `ts_max(winsorize(zscore(taker_buy_ratio:min)), window=2)` | `seed888_Universe100_2021-2026` |
| `a83b96a203b55ce2` | 2.168 | 2 | -0.0121 | `ts_mean(signed_rank(body_ratio:last), window=8)` | `seed2028_Universe100_2021-2026` |
| `df6cdf3af2be22da` | 2.136 | 2 | -0.0361 | `less(signed_rank(vwap:min), signed_rank(log_return:sum))` | `seed2027_Universe100_2021-2026` |
| `8ceefb0510e8b22a` | 2.093 | 3 | 0.0436 | `neg(winsorize(ts_log_return(close:last, window=3)))` | `seed888_Universe100_2021-2026` |
| `879e057dafd696ec` | 2.068 | 3 | -0.0525 | `scale_l1(add(zscore(intrabar_volatility:sum), scale_maxabs(body_ratio:last)))` | `seed1234_Universe100_2021-2026` |
| `566d69a63eae9f83` | 2.040 | 2 | -0.0491 | `signed_sqrt(sqrt(simple_return:last))` | `seed2030_Universe100_2021-2026` |
| `c420059b28ce958f` | 2.038 | 3 | 0.0440 | `scale_l1(greater(rank(log_return:sum), zscore(simple_return:mean)))` | `seed2027_Universe100_2021-2026` |
| `c8fc86a1aa73c9b1` | 1.968 | 2 | -0.0321 | `ts_decay_linear(rank(log_return:sum), window=24)` | `seed2032_Universe100_2021-2026` |
| `220d53c5f9242814` | 1.915 | 3 | 0.0405 | `less(scale_maxabs(zscore(simple_return:mean)), less(zscore(simple_return:mean), signed_rank(log_return:sum)))` | `seed2027_Universe100_2021-2026` |
| `4f22ea0ef5a9f98c` | 1.910 | 3 | -0.0369 | `ts_max(rank(scale_maxabs(simple_return:sum)), window=24)` | `seed2032_Universe100_2021-2026` |
| `d5810227d6ad4016` | 1.888 | 2 | 0.0138 | `greater(greater(close:sum, volume:min), ts_skew(close:max, window=12))` | `seed777_Universe100_2021-2026` |
| `7378e172ab48d5fb` | 1.839 | 3 | 0.0142 | `signed_rank(sub(zscore(volume_per_trade:std), scale_maxabs(buy_sell_ratio:min)))` | `seed555_Universe100_2021-2026` |
| `329f78a76afda55f` | 1.833 | 2 | 0.0276 | `less(signed_rank(log_return:sum), signed_rank(quote_volume:last))` | `seed2032_Universe100_2021-2026` |
| `736c12b5f465cebf` | 1.817 | 2 | -0.0135 | `add(ts_skew(close:last, window=12), ts_skew(close:last, window=8))` | `seed888_Universe100_2021-2026` |
| `11a6a4e82b450c41` | 1.787 | 3 | -0.0162 | `ts_zscore(scale_maxabs(zscore(simple_return:max)), window=48)` | `seed2025_Universe100_2021-2026` |
| `3a5b7483ab833cb1` | 1.665 | 3 | -0.0160 | `ts_mean(neg(signed_rank(quote_imbalance:max)), window=8)` | `seed2031_Universe100_2021-2026` |
| `b564e8484d27948c` | 1.637 | 3 | -0.0210 | `winsorize(ts_cov(zscore(num_trades:mean), signed_rank(volume:last), window=24))` | `seed888_Universe100_2021-2026` |
| `aa8ff2386db81982` | 1.629 | 2 | -0.0117 | `ts_zscore(signed_rank(log_return:sum), window=2)` | `seed2026_Universe100_2021-2026` |
| `5f1e0fdb30e65861` | 1.596 | 2 | -0.0295 | `ts_delta(scale_maxabs(log_return:sum), window=72)` | `seed2032_Universe100_2021-2026` |
| `95b9f1a23f23104d` | 1.566 | 2 | -0.0328 | `ts_std(zscore(intrabar_volatility:sum), window=5)` | `seed1234_Universe100_2021-2026` |
| `121d8ef1a70e1257` | 1.512 | 2 | -0.0140 | `ts_max(signed_sqrt(taker_buy_ratio:min), window=5)` | `seed888_Universe100_2021-2026` |
| `9e17e5a5637e300d` | 1.494 | 1 | -0.0158 | `rank(num_trades:last)` | `seed888_Universe100_2021-2026` |
| `3503f4e6d93359f8` | 1.488 | 2 | 0.0134 | `add(scale_l1(average_trade_quote:std), scale_l2(buy_quote_ratio:max))` | `seed314_Universe100_2021-2026` |
| `e180304d0e2d8a9a` | 1.487 | 2 | 0.0107 | `ts_var(mul(taker_buy_ratio:max, taker_buy_ratio:last), window=8)` | `seed42_Universe100_2021-2026` |
| `ec00b1d995582dc9` | 1.460 | 3 | -0.0429 | `ts_max(zscore(zscore(simple_return:sum)), window=8)` | `seed2026_Universe100_2021-2026` |
| `6041e38c0329aa96` | 1.437 | 1 | -0.0333 | `ts_zscore(close:last, window=48)` | `seed42_Universe100_2021-2026` |
| `d19cfbb2b73806cb` | 1.433 | 2 | -0.0303 | `ts_delta(scale_maxabs(simple_return:mean), window=48)` | `seed2025_Universe100_2021-2026` |
| `7aa50e9026620ba1` | 1.424 | 2 | -0.0104 | `ts_corr(scale_l2(average_trade_size:min), scale_l1(low:min), window=24)` | `seed314_Universe100_2021-2026` |
| `10bfc4e3ad15319d` | 1.405 | 2 | -0.0136 | `ts_regression_residual(signed_rank(num_trades:last), ts_skew(close:last, window=12), window=48)` | `seed888_Universe100_2021-2026` |
| `fcfbd8a9727582f5` | 1.384 | 2 | -0.0142 | `ts_max(zscore(taker_buy_ratio:min), window=24)` | `seed2029_Universe100_2021-2026` |
| `087cc2735cf99526` | 1.354 | 2 | -0.0190 | `ts_median(scale_l1(buy_sell_ratio:min), window=5)` | `seed555_Universe100_2021-2026` |
| `19ee1aefa2a37de5` | 1.288 | 2 | -0.0162 | `ts_zscore(signed_sqrt(dollar_volume:last), window=240)` | `seed777_Universe100_2021-2026` |
| `369257b97098af86` | 1.283 | 2 | -0.0211 | `mul(scale_l2(taker_buy_ratio:min), signed_log1p(volume:last))` | `seed777_Universe100_2021-2026` |
| `eec8e09b0cb9391d` | 1.278 | 2 | -0.0234 | `add(scale_l1(quote_imbalance:min), sign(body_ratio:mean))` | `seed2031_Universe100_2021-2026` |
| `3ba13909d858b95a` | 1.225 | 3 | -0.0498 | `mul(ts_var(scale_l2(log_return:sum), window=24), rank(zscore(simple_return:mean)))` | `seed2027_Universe100_2021-2026` |
| `565928350cf60222` | 1.219 | 3 | -0.0060 | `abs(zscore(zscore(intrabar_volatility:std)))` | `seed1234_Universe100_2021-2026` |
| `05f1dcd1d30e4998` | 1.043 | 3 | -0.0090 | `ts_delta(scale_maxabs(zscore(quote_imbalance:sum)), window=24)` | `seed2025_Universe100_2021-2026` |
| `c30fc6e3d5265ddd` | 0.972 | 3 | -0.0373 | `mul(sqrt(scale_maxabs(buy_sell_ratio:min)), greater(zscore(intrabar_volatility:sum), scale_maxabs(intrabar_volatility:max)))` | `seed555_Universe100_2021-2026` |
| `096d87acb94894a2` | 0.959 | 2 | -0.0340 | `ts_max(scale_maxabs(log_return:sum), window=24)` | `seed2032_Universe100_2021-2026` |
| `271392147572a1a5` | 0.935 | 2 | -0.0344 | `ts_max(zscore(log_return:sum), window=48)` | `seed2026_Universe100_2021-2026` |
| `583fc445f133e49c` | 0.924 | 2 | -0.0268 | `ts_regression_residual(ts_return(close:last, window=5), ts_rank(volume:mean, window=240), window=12)` | `seed42_Universe100_2021-2026` |
| `8dee16232dbe3ca4` | 0.892 | 3 | 0.0093 | `scale_maxabs(rank(scale_l1(average_trade_quote:std)))` | `seed314_Universe100_2021-2026` |
| `c9057549ca871db1` | 0.887 | 2 | -0.0237 | `mul(scale_maxabs(simple_return:sum), signed_rank(lower_shadow_ratio:last))` | `seed2031_Universe100_2021-2026` |
| `59e2dc231f901bee` | 0.871 | 2 | -0.0054 | `ts_mean(zscore(body_ratio:last), window=24)` | `seed2028_Universe100_2021-2026` |
| `29c28326bcfe569b` | 0.870 | 3 | 0.0181 | `ts_rank(neg(scale_maxabs(intrabar_volatility:mean)), window=120)` | `seed1234_Universe100_2021-2026` |
| `456df8af941ae839` | 0.869 | 2 | -0.0132 | `ts_delta(zscore(intrabar_volatility:sum), window=48)` | `seed555_Universe100_2021-2026` |
| `666783b3e77d3498` | 0.866 | 2 | -0.0221 | `sign(ts_log_return(close:last, window=3))` | `seed42_Universe100_2021-2026` |
| `de8a16ff9d2a9775` | 0.864 | 3 | -0.0388 | `rank(ts_max(scale_l1(body_volatility:mean), window=8))` | `seed2028_Universe100_2021-2026` |
| `5a7d8ab7f5f08fda` | 0.860 | 2 | -0.0318 | `add(zscore(intrabar_volatility:mean), zscore(buy_sell_ratio:sum))` | `seed555_Universe100_2021-2026` |
| `5407dc5b92de3a8f` | 0.854 | 1 | -0.0160 | `rank(volume:last)` | `seed101_Universe100_2021-2026` |
| `39e586b7ae7802ae` | 0.830 | 2 | -0.0278 | `ts_var(scale_maxabs(simple_return:mean), window=5)` | `seed2026_Universe100_2021-2026` |
| `e67dec29b9787110` | 0.804 | 2 | -0.0274 | `ts_decay_linear(scale_maxabs(simple_return:sum), window=72)` | `seed2027_Universe100_2021-2026` |
| `c31e8eb7dd6ad320` | 0.792 | 2 | -0.0280 | `ts_max(signed_rank(simple_return:sum), window=120)` | `seed2025_Universe100_2021-2026` |
| `a9681432fc322659` | 0.789 | 3 | -0.0165 | `ts_std(winsorize(zscore(body_ratio:last)), window=8)` | `seed2025_Universe100_2021-2026` |
| `0e07ddc8040e4f08` | 0.766 | 2 | -0.0379 | `ts_mean(scale_l2(log_return:sum), window=5)` | `seed2026_Universe100_2021-2026` |
| `6a9a441a564736e9` | 0.755 | 2 | -0.0130 | `ts_var(signed_rank(volume:last), window=240)` | `seed777_Universe100_2021-2026` |
| `77e055351ef947d2` | 0.739 | 2 | -0.0088 | `ts_max(signed_rank(taker_buy_ratio:min), window=72)` | `seed777_Universe100_2021-2026` |
| `61fa8699338cdf7e` | 0.712 | 3 | -0.0155 | `mul(add(ts_log_return(dollar_volume:min, window=240), winsorize(taker_buy_ratio:min)), ts_rank(scale_maxabs(dollar_volume:last), window=120))` | `seed777_Universe100_2021-2026` |
| `eedf840141758906` | 0.707 | 3 | -0.0395 | `ts_max(mul(rank(quote_volume:last), scale_l1(log_return:sum)), window=3)` | `seed2032_Universe100_2021-2026` |
| `408e6120e9176b56` | 0.690 | 2 | -0.0413 | `mul(scale_maxabs(intrabar_volatility:mean), zscore(simple_return:sum))` | `seed1234_Universe100_2021-2026` |
| `0f45a99dd64bf108` | 0.686 | 2 | 0.0317 | `neg(rank(intrabar_volatility:last))` | `seed555_Universe100_2021-2026` |
| `0d4dd264369657f9` | 0.681 | 2 | -0.0204 | `ts_cov(zscore(intrabar_volatility:mean), sqrt(volume_per_trade:min), window=72)` | `seed555_Universe100_2021-2026` |
| `97930241807443b4` | 0.674 | 3 | -0.0350 | `scale_l1(rank(zscore(intrabar_volatility:max)))` | `seed555_Universe100_2021-2026` |
| `bc10eaeac76bca37` | 0.669 | 3 | 0.0093 | `ts_max(ts_min(sub(average_trade_quote:std, buy_sell_ratio:std), window=5), window=3)` | `seed555_Universe100_2021-2026` |
| `f8294138ec829f90` | 0.618 | 2 | 0.0197 | `less(signed_rank(intrabar_volatility:sum), rank(quote_per_range:min))` | `seed2029_Universe100_2021-2026` |
| `7197e11dc1a29b8e` | 0.582 | 3 | 0.0169 | `add(signed_sqrt(scale_l2(low:sum)), ts_decay_linear(scale_l2(buy_quote_ratio:max), window=120))` | `seed314_Universe100_2021-2026` |
| `05fb747c3fa063f6` | 0.569 | 2 | -0.0270 | `ts_max(zscore(intrabar_volatility:sum), window=240)` | `seed2029_Universe100_2021-2026` |
| `2c7d468442ddc4a0` | 0.542 | 2 | 0.0248 | `ts_min(signed_rank(simple_return:mean), window=48)` | `seed2031_Universe100_2021-2026` |
| `d5e59a4d2e8e2434` | 0.515 | 2 | -0.0170 | `ts_var(ts_regression_residual(volume:max, dollar_volume:max, window=8), window=8)` | `seed42_Universe100_2021-2026` |
| `e628d82f907019b4` | 0.507 | 3 | -0.0479 | `ts_max(mul(scale_maxabs(intrabar_volatility:mean), zscore(simple_return:sum)), window=2)` | `seed1234_Universe100_2021-2026` |
| `c1f08eca3960a07a` | 0.448 | 2 | -0.0289 | `ts_var(ts_log_return(close:last, window=2), window=8)` | `seed42_Universe100_2021-2026` |
| `461406d13019f5bb` | 0.374 | 2 | 0.0350 | `sub(zscore(trades_per_volume:std), winsorize(intrabar_volatility:sum))` | `seed555_Universe100_2021-2026` |
| `6a128047c3c73256` | 0.336 | 2 | -0.0152 | `add(scale_l1(dollar_volume:last), ts_delta(true_range:mean, window=240))` | `seed888_Universe100_2021-2026` |
| `0d59614c710d32b2` | 0.320 | 1 | -0.0158 | `zscore(num_trades:last)` | `seed888_Universe100_2021-2026` |
| `decd0003db7a8c4a` | 0.307 | 2 | -0.0243 | `mul(ts_min(intrabar_volatility:min, window=120), signed_rank(buy_sell_ratio:min))` | `seed555_Universe100_2021-2026` |
| `bc86b039328c4185` | 0.261 | 2 | -0.0312 | `ts_sum(scale_l1(log_return:sum), window=12)` | `seed2026_Universe100_2021-2026` |
| `48081b8531622b4a` | 0.244 | 3 | -0.0106 | `zscore(rank(ts_regression_residual(high:max, buy_quote_ratio:min, window=5)))` | `seed314_Universe100_2021-2026` |
| `828069c62963cfc4` | 0.231 | 3 | 0.0117 | `log(signed_sqrt(ts_var(sell_quote_ratio:mean, window=72)))` | `seed314_Universe100_2021-2026` |
| `7a93b24bb4f05074` | 0.225 | 3 | 0.0173 | `neg(sub(signed_sqrt(num_trades:last), ts_cov(close:sum, true_range:min, window=24)))` | `seed888_Universe100_2021-2026` |
| `bd28838473b90e8b` | 0.222 | 3 | -0.0164 | `mul(zscore(ts_mean(taker_buy_ratio:min, window=5)), sub(ts_mean(volume:max, window=3), ts_mean(volume:std, window=72)))` | `seed101_Universe100_2021-2026` |
| `f0c465b0226a3046` | 0.220 | 2 | -0.0149 | `ts_var(winsorize(volume:last), window=8)` | `seed888_Universe100_2021-2026` |
| `912ca5420d247dae` | 0.193 | 2 | -0.0282 | `ts_median(signed_sqrt(intrabar_volatility:sum), window=240)` | `seed2028_Universe100_2021-2026` |
| `a22fc2f42089aa7c` | 0.172 | 3 | -0.0179 | `ts_rank(signed_sqrt(ts_regression_residual(high:max, buy_quote_ratio:min, window=5)), window=120)` | `seed314_Universe100_2021-2026` |
| `ccc5cb4e9965f582` | 0.162 | 2 | -0.0372 | `mul(scale_l2(dollar_volume:last), demean(log_return:sum))` | `seed2027_Universe100_2021-2026` |
| `5c2abcb31ee9c69e` | 0.120 | 2 | -0.0171 | `sub(zscore(num_trades:last), ts_cov(close:sum, true_range:min, window=3))` | `seed888_Universe100_2021-2026` |
| `4adc6661ded238ce` | 0.061 | 2 | 0.0238 | `ts_min(zscore(simple_return:mean), window=120)` | `seed2029_Universe100_2021-2026` |
| `ea5e6550f7bd5883` | 0.059 | 3 | 0.0184 | `ts_min(ts_median(ts_log_return(close:last, window=3), window=2), window=240)` | `seed888_Universe100_2021-2026` |
| `1aae62b7ed544866` | 0.018 | 3 | -0.0084 | `ts_max(sign(zscore(volume:min)), window=2)` | `seed888_Universe100_2021-2026` |
| `caa6c98d1a883907` | -0.015 | 2 | -0.0199 | `mul(sub(num_trades:max, true_range:sum), winsorize(volume:last))` | `seed888_Universe100_2021-2026` |
| `d20af7603b08c36e` | -0.048 | 3 | -0.0129 | `zscore(abs(ts_argmax(close:min, window=12)))` | `seed314_Universe100_2021-2026` |
| `456a118a7ed2aafe` | -0.076 | 2 | 0.0219 | `winsorize(ts_regression_residual(volume:max, dollar_volume:max, window=8))` | `seed42_Universe100_2021-2026` |
| `38a3d73decd1f75b` | -0.097 | 2 | -0.0136 | `ts_regression_residual(demean(volume_per_trade:min), mul(intrabar_volatility:mean, intrabar_volatility:sum), window=240)` | `seed555_Universe100_2021-2026` |
| `8e0c895abd73ac70` | -0.150 | 3 | -0.0128 | `ts_return(ts_median(ts_decay_linear(low:mean, window=8), window=8), window=12)` | `seed314_Universe100_2021-2026` |
| `5b3adef0edda4c2c` | -0.154 | 2 | 0.0198 | `mul(ts_median(volume:mean, window=24), ts_regression_residual(volume:max, dollar_volume:max, window=8))` | `seed42_Universe100_2021-2026` |
| `f194c83083326f97` | -0.278 | 2 | -0.0151 | `ts_return(winsorize(true_range:min), window=240)` | `seed888_Universe100_2021-2026` |
| `2241b4b9c5ac9ee3` | -0.315 | 2 | -0.0225 | `ts_zscore(signed_sqrt(close:min), window=240)` | `seed777_Universe100_2021-2026` |
| `e82b9acb9995b918` | -0.317 | 2 | 0.0266 | `signed_sqrt(ts_regression_residual(volume:last, dollar_volume:last, window=8))` | `seed42_Universe100_2021-2026` |
| `fd9ce8528d04b6de` | -0.370 | 2 | 0.0075 | `ts_skew(winsorize(buy_sell_ratio:min), window=48)` | `seed555_Universe100_2021-2026` |
| `4279a1ad0fdd17ab` | -0.382 | 3 | 0.0133 | `ts_mean(ts_argmin(scale_l2(high:mean), window=24), window=2)` | `seed314_Universe100_2021-2026` |
| `0901337c0e694517` | -0.571 | 2 | 0.0214 | `ts_median(ts_corr(volume:max, dollar_volume:max, window=72), window=24)` | `seed42_Universe100_2021-2026` |
| `b5f226fc30b90073` | -0.629 | 2 | -0.0112 | `ts_delta(demean(low:max), window=3)` | `seed314_Universe100_2021-2026` |
| `6e8de7d0e56737e6` | -0.647 | 2 | -0.0106 | `signed_sqrt(ts_regression_residual(high:max, buy_quote_ratio:min, window=5))` | `seed314_Universe100_2021-2026` |
| `a4a4215e72ffd7e3` | -0.814 | 2 | 0.0239 | `add(ts_decay_linear(taker_buy_ratio:min, window=3), ts_regression_residual(volume:last, dollar_volume:last, window=24))` | `seed42_Universe100_2021-2026` |