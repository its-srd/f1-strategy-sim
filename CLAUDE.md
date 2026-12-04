# F1 Strategy Simulator

Python fits race parameters from 2018–2026 F1 data (`model/` → `data/params/*.json`);
a TypeScript Monte Carlo engine in `web/src/engine/` simulates 10,000 races from
them in the browser. `model/ml_challenger.py` is a second, learned model; its
50/50 blend with the simulator is forecast next to it. The site is static and
published to GitHub Pages.

## Commands
- Python: always `.venv/bin/python` (Python 3.9). Install only into `.venv`:
  `.venv/bin/pip install --no-cache-dir -r requirements.txt`
- Node: prefix with `PATH="$HOME/.local/node/bin:$PATH"`, run inside `web/`.
- Refit everything: `.venv/bin/python model/fit_all.py`, then `.venv/bin/python model/report.py`
- Full update after a race weekend: `./scripts/update.sh`
- Backtest: see "Reproduce" in docs/backtest.md (about 25 min). Score: `.venv/bin/python model/score_backtest.py dev|holdout`
- ML challenger + blend: `.venv/bin/python model/ml_challenger.py`; paired comparison: `.venv/bin/python model/compare_models.py`
- Site: `npm run dev` (localhost:5178), `npm run build`, `npm test` (engine invariants)

## Rules
- IMPORTANT: no data leakage. Anything that predicts race R uses only races
  before R: fits, priors, averages, centring constants, shrinkage targets.
  A full-sample mean inside a walk-forward model is leakage too. Leakage makes
  the backtest look better than the real forecasts will be.
- Splits: 2024 = tuning, 2025 = practice, 2026 = exam. Choose settings on
  2024/2025 only. Score 2026 once with them unchanged. Never call a race
  "unseen" if any setting was chosen on it.
- Never edit files in `data/forecasts/` after the race starts: they are the
  proof the forecast was made before the result.
- Every structural choice or tuned setting gets a line with its reason in
  docs/assumptions.md. When backtest numbers change, update docs/backtest.md.
- FastF1 cache is `data/cache/`, set explicitly; never the default location.
- Never commit raw or processed timing data (`data/raw/`, `data/processed/`):
  licensing. The site ships only fitted parameters.
- Ask before running `scripts/publish_site.sh` or `scripts/weekend.py`: both
  can commit and publish. Use `F1SIM_PUBLISH=0` to keep a weekend run local.

## Where things are
- `model/common.py`: data loading, clean-lap filter, Kalman/AR(1) helpers
- `model/fit_all.py`: runs every fit; `TARGET` follows the latest season in the data
- `model/backtest.py`: per-race as-of refits in `data/backtest/<race>/params`
- `model/calibrate_pace.py`: leak-free pace blend → `data/params/calibration.json`
- `scripts/weekend.py`: live forecast → score → retrain → publish loop
- docs/assumptions.md (model choices), docs/backtest.md (results), docs/live_record.md

## Done means
The fit runs, the backtest score is no worse (or the trade-off is written up),
the docs above match the new numbers, and `npm run build` passes.

## Working with the owner
The owner is learning ML. Before using a new ML idea, explain it in plain
English with an F1 example. Write docs and site text in plain English, the way
docs/backtest.md does ("In plain English: ...").
