# F1 Strategy Sim: the whole project, and an independent review

Written 29 November 2026, on the morning of the Qatar GP. Part 1 describes
the project. Part 2 is an independent review run on the Fable model, which saw
only the code, data and docs, not my conclusions. Part 3 is the plan that
follows from the review.

---

## Part 1: what the project is

**Goal:** forecast F1 races with honest, well-calibrated probabilities. That
means each driver's chance to win, make the podium and score points, plus the
whole finishing order. Every forecast is checked against races the model never
saw.

Live site: https://its-srd.github.io/f1-strategy-sim/ · Code: https://github.com/its-srd/f1-strategy-sim

### The two models

| | Simulator | ML challenger |
|---|---|---|
| What it is | Statistical parameters fitted in Python (`model/fit_all.py`), plus a TypeScript Monte Carlo engine (`web/src/engine/`) | A ranking model, `model/ml_challenger.py` |
| How it predicts | Simulates 10,000 races lap by lap: tyre wear, pace, starts, overtaking, pit stops, safety cars, rain, retirements | Learns from past results how grid slot, qualifying gap, team form and driver form turn into finishing order (Plackett–Luce), with a separate model for retirements |
| Strength | Can answer strategy what-ifs ("pit on lap 20?"); runs in the browser | Learns straight from results, so it is sharper about who wins |
| Weakness | Too cautious about the pole-sitter (see Part 2) | No strategy, weather or race events; Python only |

The **blend** is the 50/50 average of the two models' probabilities. All three
save a public forecast before each race (`data/forecasts/`), and all three are
scored afterwards (`docs/live_record.md`).

### Data
- Results, qualifying and lap timing for 2018–2026 (`data/processed/`), from
  FastF1, Jolpica-F1 and OpenF1.
- Official starting grids, with penalties applied, are read from OpenF1 when the site loads.

### How it is tested
- The fits are walk-forward: each test race is predicted using only races before it.
- **2024** is used for tuning, **2025** for practice and **2026** as the exam
  (`docs/backtest.md`).
- `model/score_backtest.py` scores each race against a grid-only baseline,
  which predicts that everyone finishes where they started. It uses:
  - Brier skill for win, podium and points chances
  - winner log-loss
  - position log-loss for the whole order
  - Spearman rank correlation
- The error bars come from resampling whole races (the bootstrap).

### Weekend automation (`scripts/weekend.py`)
- After qualifying, it saves the simulator, ML and blend forecasts.
- After the race, it scores all three, refits on the new race and republishes the site.
- Pushes and publishes run only when you approve them.

### What was done in this push (28–29 Nov 2026)
- An independent review was acted on: the yardstick, tyre pooling and several bugs were fixed. Weekend long runs, season volatility and a fitted safety-car reaction were added.
- The site was redesigned as a race-control timing document, including a race replay and lap chart.
- The Qatar GP forecast was saved publicly before the race.
- The ML challenger and the blend were built, tuned, backtested and added to the weekend automation and the Track record page.
- The race replay now starts from the real starting grid.

### Headline results (skill vs the grid baseline; positive = better)

| Season | Model | Win | Podium | Points | Position log-loss (lower = better) |
|---|---|---|---|---|---|
| 2024 (tuning) | Simulator | +1.6% | +1.0% | +25.6% | 2.351 |
| | Blend | +0.4% | +0.9% | +27.0% | 2.345 |
| 2025 (practice) | Simulator | −2.2% | +0.7% | −0.4% | 2.486 |
| | Blend | +2.5% | +3.7% | +3.5% | 2.435 |
| 2026 (exam) | Simulator | −8.7% | +7.1% | +8.5% | 2.373 |
| | Blend | −1.4% | +11.2% | +8.8% | 2.372 |

---

## Part 2: the independent review (Fable)

**Verdict:** the core method is honest. The reviewer found no material case of
the models seeing the future, and every number in the ML tables reproduces
exactly. But the claim that **the blend is a proven improvement is too strong**.
Its gain comes mostly from betting harder on the pole-sitter, which paid off in
2025–26 and not in 2024. The simulator's real weakness is that it is too
cautious about the pole-sitter.

I re-checked the two main numbers myself (✔ = re-checked by me).

### Serious

**1. The 2026 exam was looked at before the ML settings were final.** ✔
- The first ML version was scored on 2026, judged "too cautious at the front",
  and only then were the top-3 fit and the ×1.25 scale added.
- 2026 can therefore no longer prove the blend is better.
- The "32 unseen races" include 2025, the season those two settings were chosen on.
- Including 2024, the blend beats the simulator on win chances in about 92% of
  resamples, not 98%.
- In 2024 alone it is better in only 36%.
- *In plain words: we peeked at the exam before handing in the final answer,
  so a good exam mark no longer proves the model improved.*

**2. The blend's gain is mostly "bet more on pole", not new knowledge.** ✔

| Pole-sitter's chance to win | 2024 | 2025 | 2026 |
|---|---|---|---|
| Simulator | 48% | 44% | 39% |
| Blend | 54% | 48% | 45% |
| What happened | 50% | 67% | 71% |

- A plain grid-only ranking model, blended with the simulator, does better on
  win chances than the real blend (+7.9% vs +2.5% in 2025).
- *In plain words: the extra features in the ML model are not what helps. What
  helps is trusting the pole-sitter more, and the simulator doesn't do that enough.*

### Medium

**3. The tuning can't be fully reproduced.**
- The `tune` mode searches penalty values 0.3 and 3.0, but the setting used is 1.0. ✔
- The search that chose top-3 and ×1.25, and the race-by-race bootstrap, are not saved as code.
- Running `tune` overwrites the saved 2024 ML predictions.

**4. ML and blend calibration changes from season to season and isn't reported.**
- In 2026 the blend is more overconfident than the simulator: 73% of outcomes
  fall inside its central 80% range, against 76% for the simulator.
- The ML retirement rate is 14–15% every year, while the real rate moves between 10% and 20%.

**5. The grid baseline is soft on winners.**
- It gives pole about 50%, based on history back to 2018.
- A fitted grid-only model beats it by +5% (2025) and +11% (2026) on win
  chances, so "level with the grid on winners" flatters the simulator.

### Minor
- Two tiny as-of leaks in the ML features. The reviewer tested them: they have no measurable effect.
- Scorer edge cases:
  - 21 drivers who retired but were still classified are scored as DNFs.
  - 2 lapped drivers are scored the other way round.
  - In 2 races, the grid slots are numbered differently after a non-starter.
- The live ML forecast never sets the pit-lane-start flag.
- Out-of-date docs:
  - `backtest.md` says 10,000 sims; the backtest used 5,000.
  - `assumptions.md` gives a spread of 0.35; the code uses 0.7.
  - The calibration notes disagree with each other.
  - The README says the data runs to round 20; it runs to round 21.
- `update.sh` refits after a race but doesn't re-run the rolling backtests, so their tables go stale.
- There are no Python tests.

### Worth keeping
- Walk-forward fitting throughout.
- Public pre-race forecasts with commit timestamps. Qatar was saved at 06:06
  and 10:55 UTC, before the 16:00 start.
- Bootstrap error bars, the extra baselines, and reporting negative results.
- The same races and the same scorer for all three models.
- The simulator's overall calibration is good. The problem is specific to the
  top bins and the pole-sitter.

---

## Part 3: what to improve, in order

1. **Be honest about the claim (2 hours).**
   - Reword `backtest.md` and the README: the blend is "promising, not proven".
   - Treat 2026 as spent; from now on the **live record is the exam**.
   - Pick one main metric in advance (position log-loss plus winner log-loss).
   - Commit the bootstrap script.
2. **Fix the simulator's caution about the pole-sitter.**
   - *Quick version (half a day):* one sharpness setting for win and podium
     chances, fitted only on past seasons.
   - *Proper version (2–3 days):* find the cause in the engine, for example no
     clean-air advantage for the leader, the start model at P1, or the pace
     spread at the front.
   - This is the biggest real gain on offer.
3. **Test on more races.**
   - The ML model can be backtested on 2019–2023 (100+ races) in minutes.
   - The simulator can get 2022–2023 as-of fits.
   - With only 14–18 races per season, a win-skill result is ±20 points, so nothing can be decided from one season.
4. **Let sharpness follow the season**, using an as-of feature such as this
   season's pole-to-win rate.
5. **Combine the models more cleverly than 50/50 (stacking).**
   - Give the ML model the simulator's pace as a feature.
   - Learn separate blend weights for win and for the full order, walk-forward.
6. **Replace the top-3 + ×1.25 patch** with a model that has separate parts for
   the win, the podium and the rest, and add a season-to-date retirement rate.
7. **Better yardsticks.**
   - Bookmaker odds: the toughest baseline there is.
   - A grid baseline built from recent seasons.
8. **Housekeeping.**
   - A leakage test.
   - Make `tune` read-only and commit all search code.
   - Have `update.sh` re-run the backtests after each race.
   - Move the weekend schedule to GitHub Actions, so it runs without the desktop app.
   - Show the ML and blend forecasts and a calibration chart on the site.

Order of work:
1. Items 1 and 8 first; they are cheap and keep the record honest.
2. Then 3, because it gives enough races to decide things.
3. Then 2 and 4, the real accuracy gain, judged on those extra races and on
   live races, never on 2026 again.
