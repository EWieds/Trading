# Confidence model report

**Decision:** Model NOT used, falling back to per-strategy hit rates: trades approved using model probabilities were not better than the alternatives.

- Model: lightgbm + isotonic calibration, version v1
- Training trades (pre-holdout, all strategies' selected configs): 239397
- Walk-forward folds: 2011–2023 (purged, embargoed)

## Out-of-sample (walk-forward)

- Brier score: model 0.0842 vs strategy base rate 0.0868 → **skill +0.0303**
- Log loss: model 0.2865 vs base 0.2929
- AUC 0.783 · expected calibration error 0.0086 · observed hit rate 0.111

### Calibration (predicted vs observed, deciles)

| Predicted | Observed | Trades |
|---|---|---|
| 0.011 | 0.008 | 56000 |
| 0.055 | 0.071 | 18610 |
| 0.082 | 0.094 | 18244 |
| 0.095 | 0.088 | 19248 |
| 0.111 | 0.106 | 18356 |
| 0.147 | 0.141 | 18870 |
| 0.213 | 0.215 | 18672 |
| 0.390 | 0.362 | 19139 |

## Does it pick better trades? (out-of-sample, after costs)

- All trades: 187139, expectancy +0.032R
- Approved by model: 35, expectancy -0.289R
- Approved by base rate: 402, expectancy -0.138R

## Final holdout (single evaluation)

- Trades 47044 · Brier model 0.0923 vs base 0.0968 → skill +0.0466 · AUC 0.804 · ECE 0.0211

## Per strategy (out-of-sample)

| Strategy | Trades | Brier skill | AUC |
|---|---|---|---|
| bollinger_reversion | 5195 | +0.0163 | 0.601 |
| gap_and_go | 679 | +0.0560 | 0.673 |
| gap_fill | 7478 | +0.2264 | 0.776 |
| market_oversold | 9376 | +0.0123 | 0.595 |
| ml_ranker | 24461 | -0.0001 | 0.557 |
| momentum_rs | 10171 | +0.0063 | 0.543 |
| nr7_breakout | 29907 | -0.0003 | 0.519 |
| pullback_uptrend | 27009 | +0.0022 | 0.564 |
| short_term_reversal | 23077 | +0.0272 | 0.625 |
| trend_breakout | 20157 | -0.0010 | 0.53 |
| volume_breakout | 3460 | +0.0012 | 0.595 |
| zscore_reversion | 26169 | +0.0053 | 0.58 |
