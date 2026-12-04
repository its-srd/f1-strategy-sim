# Backtest: how well does the simulator predict real races?

Run 2026-11-22, updated the same day after a second independent review (summarised in `docs/assumptions.md`). Numbers come from `data/backtest/scores_tune.json`, `scores_dev.json`, `scores_holdout.json`, `strategy_scores.json`, `param_forecast_*.json` and `lap_tyre_check_*.json`.

## How the test works

Each test race is predicted the way it would be in real life, before the race:

1. **Learn only from the past.** Every fitted number (car pace, driver skill,
   tyre wear, safety-car rates, and so on) is refitted using only races
   before the test race.
2. **Start from the real grid.** Qualifying happens before the race, so its
   grid order and lap-time gaps are fair to use.
3. **Simulate 5,000 races per test race** (the website and the live
   forecasts use 10,000), then compare the predicted odds with what
   actually happened.
4. **Compare with a simple baseline that only knows the grid**: how often
   each grid slot has won, made the podium or scored points in the past.
   If the model can't beat "where did they start", it isn't adding anything.

The races are split in two:

| Set | Races | Used for |
|---|---|---|
| Calibration only | 16 dry races of 2023 (rounds 4–22) | Fitted, never simulated or scored: the as-of priors the 2024 pace blend is fitted on |
| Tuning (added after the review) | 18 dry races of 2024 (rounds 4–24) | Fitting the pace blend on as-of priors, testing the overtaking model, choosing the spread |
| Practice | 18 dry races of 2025 (rounds 5–24) | Trying improvements; kept only if the score improved |
| Final exam | 2026 dry races from round 4 (13 at first, 14 once Las Vegas was raced) | Scored at the end of each round of improvements, to check the gains are real |

Wet races are left out because every test race is simulated as dry. Early
rounds are left out because a team needs a few races of a season before its
car can be measured. 2026 Madrid is left out because there was no earlier dry
race at that circuit.

**Known leaks (small):**
- The 2022/2026 "keep or reset" decisions (V1/V2) were made on all the data.
- The structure of the model (filters, equations) was designed while looking
  at all the data.

**Leaks found and fixed (code review, 2026-12-04):**
- The 2024 races had no pace blend fitted on earlier seasons, so they used
  the in-model blend, whose prior already knew each race. 2023 is now fitted
  as calibration data, every season gets a blend from earlier seasons only,
  and the backtest skips any race without one. The 2025 and 2026 blends
  gained 2023 too.
- The ML challenger's overall averages (how much a circuit shuffles the
  grid, the retirement rate) and the centring of one feature were taken over
  all races, future ones included. They now use earlier races only.
- Effect: small. Every score below moved by a percent or two at most; the
  tables show the numbers after the fix.

## How to read the scores

- **Skill vs grid** compares the predicted chances with what happened, using
  the Brier score (average squared error of the probabilities). +10% means
  10% less error than the grid baseline, 0 means equal, negative means worse.
- **Winner score** is how surprised the model was by the real winner
  (log-loss). Lower is better.
- **Full order** is how well the predicted finishing order matches the real
  one (rank correlation; 1 = perfect).
- **PIT inside 80%** checks that the predicted position distributions are
  calibrated: it should be 80%. Below 80% means overconfident, above means
  too cautious. (An earlier "80% range" check used whole-position ranges
  that really hold about 93% of the model's own probability, so its "95%"
  readings did not mean the model was too cautious. The review caught this.)
- **Two harder baselines** for the full order: the pace forecast alone (the
  number the engine is fed, no simulation) and the average of grid rank and
  pace rank. The simulation earns its keep only if it beats the second.

## Results

### Practice races (2025), as the model improved

| Step | Win | Podium | Points | Winner score | Full order | 80% range | Favourite won |
|---|---|---|---|---|---|---|---|
| Grid-only baseline | 0 | 0 | 0 | 1.125 | 0.661 | – | pole: 67% |
| Starting model | −31% | −16% | −3% | 1.46 | 0.634 | 95% | 28% |
| + recent races count more | −30% | −15% | −3% | 1.43 | 0.638 | 95% | 28% |
| + grid slot read as weekend pace | −21% | −9% | +2% | 1.31 | 0.656 | 95% | 33% |
| + qualifying lap-time gaps | −18% | −11% | +1% | 1.29 | 0.652 | 96% | 44% |
| + rival strategies depend on grid slot | −16% | −8% | +1% | 1.27 | 0.649 | 94% | 44% |
| + rivals pick the quickest of 5 nearby strategies, randomness × 0.35 | −7% | −2% | +2% | 1.12 | 0.647 | 93% | 50% |
| + second-review changes (below), randomness × 0.7 | **−3%** | **+2%** | 0% | **1.03** | 0.648 | PIT 80% | **61%** |
| + open items: weekend long runs, season form spread, fitted SC reaction, cheaper SC stops | −3% | 0% | 0% | 1.04 | 0.648 | PIT 80% | 61% |
| + leak fixes: pace blend from 2023–2024, no in-model fallback | −4% | 0% | +1% | 1.06 | 0.652 | PIT 81% | 50% |

The "80% range" column up to the last row uses the old, faulty measure.
The second-review changes: car pace shared by teammates, tyre values that
fade back to the pooled average, stint caps from what teams usually run, the
pace blend fitted on as-of priors, grid penalties no longer read as slow
pace, three missing safety cars found, and the randomness scale re-chosen
with a proper calibration check.

### Final exam (2026)

| | Win | Podium | Points | Winner score | Full order | PIT inside 80% | Favourite won |
|---|---|---|---|---|---|---|---|
| First scoring (13 races) | −3% | +3% | +6% | 1.21 | 0.703 | – | 69% (9 of 13) |
| After the second review (14 races) | −7% | **+7%** | **+8%** | **1.21** | **0.705** | 76% | **71%** (10 of 14) |
| The same, on the original 13 races | −4% | +8% | +6% | 1.22 | – | – | – |
| After the open items too (14 races) | −9% | +7% | **+9%** | 1.21 | 0.704 | 76% | 71% |
| After the leak fixes (14 races) | −11% | +7% | +8% | 1.23 | 0.703 | 75% | 71% |
| Grid-only baseline (14 races) | 0 | 0 | 0 | 1.55 | 0.646 | – | pole: 71% |

**In plain English:**
- On races it had never seen, the model **beats the grid on podium and
  points chances, on how surprised it is by the winner, and on the full
  order.** The full-order gain is clear of luck; the others are positive but
  within what luck could produce over 14 races.
- **Win chances are level with the baseline**, slightly behind on the
  Brier score. Las Vegas hurt most: Verstappen won from pole with the model
  at 35%, while pole has historically won 53% of the time.
- The exam has now been scored three times with different engine
  versions; the scores barely moved, but it is no longer a pure one-shot
  exam. Every change was chosen on 2024 and 2025 only.
- In 2026 the model is slightly **over**confident (76% inside its central
  80%), the opposite of what the old measure said.

### Is the simulation better than its inputs?

The review's sharpest question. Rank correlation with the real finishing
order:

| Predictor | 2024 (tuning) | 2025 (practice) | 2026 (exam) |
|---|---|---|---|
| Grid only | 0.752 | 0.661 | 0.646 |
| Pace forecast only (no simulation) | 0.791 | 0.629 | 0.712 |
| Grid rank and pace rank, averaged | 0.802 | **0.668** | 0.694 |
| Full simulation | **0.813** | 0.652 | **0.703** |
| Among finishers only: average vs simulation | 0.862 vs **0.873** | **0.793** vs 0.776 | 0.826 vs **0.842** |

(Final configuration, after the leak fixes.) In two of three seasons the
simulation beats the simple average, and among finishers both are now clear
of luck (2024: +0.002 to +0.018; 2026: +0.006 to +0.025); in 2025 the
average beats it (−0.030 to −0.004). Part of the review's gap came from the measure: the
model's expected position mixes in retirement risk, which the baselines
ignore, so finishers are compared separately.

**Track position.** How strongly the grid order survives to the flag
(classified finishers): real 0.80 / 0.76 / 0.77 in 2024 / 2025 / 2026,
simulated 0.81 / 0.78 / 0.84. The review suspected the engine turns pace into
places too readily; the data says the opposite in 2025–2026: the engine
keeps grid order a little more than real races. Making overtaking easier
(tested on 2024) changed nothing beyond noise, so the fitted pass model
stands. What makes real races shuffle more is still open.

### Strategy "what if" check (rebuilt after the review)

Same car, same race, different plans: teammates who ran different
strategies, now including same-compound pairs with stops at least 3 laps
apart. The engine predicts their gap with the real strategies and "blind"
(both on teammate A's plan). Gain = how much closer knowing the strategies
gets to the real gap. Ranges now resample whole races, since pairs from one
race share its safety cars. Three ways of simulating:

| Mode | 2025 (66 pairs, 17 races) | 2026 (29 pairs, 11 races) |
|---|---|---|
| Random safety cars (as on the website) | +0.5 s (−0.6 to +2.0) | −0.8 s (−3.2 to +1.7) |
| The race's real safety cars replayed | +0.3 s (−0.9 to +1.7) | +0.2 s (−2.5 to +2.9) |
| Real safety cars + that race's true tyre values ("oracle") | +0.2 s (−0.8 to +1.3) | +0.9 s (−1.4 to +3.3) |
| After the open items, random safety cars | +0.4 s (−0.9 to +2.0) | −0.4 s (−2.9 to +1.9) |
| After the open items, real safety cars replayed | +0.6 s (−1.0 to +2.3) | **+1.7 s** (−0.5 to +3.6) |

The open items (weekend long runs for wear, the fitted SC reaction, cheaper
SC stops) moved the replayed-safety-car result in 2026 close to a clear
gain, and the model now gets the direction right in 70–86% of pairs where
it predicts more than 5 s. Still not clear of luck.

**In plain English:** knowing the strategies does not measurably improve
the prediction, in either year, **even with perfect tyre knowledge**. The
earlier "worse in 2026" (−2.7 s, range −6.0 to −0.3) does not survive fair
resampling and real safety cars. The honest reading is "no evidence either
way": teammate gaps vary by 17–25 s for reasons the model cannot see
(form, traffic, team orders), while the strategy effects are about 5 s, so
a few dozen pairs cannot settle it. The strategy comparison stays labelled
experimental.

**A test with far more data: lap by lap.** Whenever two teammates both set
a clean lap on the same lap but on different tyres (compound or age), the
as-of tyre model predicts their gap from the tyres alone. Each pair's
average gap is removed, so this measures how well the model tracks the gap
as tyres differ:

| | 2025 (2,782 laps) | 2026 (1,768 laps) |
|---|---|---|
| Error predicting no tyre effect | 0.80 s | 0.90 s |
| Error of the tyre model, before the review | 0.71 s | 0.78 s |
| Error of the tyre model, after | **0.68 s** | 0.77 s |
| ... plus the weekend's long runs | 0.69 s | **0.75 s** |
| Real gap per second of predicted gap (1 = right) | 0.73 | 0.87 |

So the tyre model does carry real information (it explains about 28% of
the lap-to-lap variation of the gap), and the review's changes improved it,
but it overstates tyre differences by about 15–25%.

**Tyre parameter forecasts** (as-of forecast vs the value the race then
showed, % of lap time; "pool" = the cross-track average):

| | 2025 before | 2025 after | 2026 before | 2026 after (same 13 races) |
|---|---|---|---|---|
| Compound offsets: track / pool | 0.446 / 0.357 | **0.358** / 0.361 | 0.373 / 0.278 | **0.291** / 0.292 |
| Wear slopes: track / pool | 0.045 / 0.040 | **0.040** / 0.042 | **0.067** / 0.080 | 0.077 / 0.083 |
| Race-average wear: track | 0.037 | 0.034 | **0.062** | 0.074 |
| ... plus the weekend's long runs (wear slopes / race average) | | **0.036 / 0.032** | | 0.077 / 0.077 (14 races) |

The track's own history now forecasts offsets as well as the pool (before
it was worse). Wear improved in 2025 and got worse in 2026, where race-to-race
wear varies far more than in any earlier season. A race's overall wear level
remains the weak point (±0.03–0.08% of lap time, about ±10–20 s over a
one-stop vs two-stop choice). The review pointed to the only data that
could help: the same weekend's practice long runs. They are now used (M7):
calibrated on earlier races and combined with the track's history, they cut
the race-average wear error by about 10% in 2025 and 20% in 2026 in a
forward-chained test (`model/practice_wear.py`).

### Other tests after the review

| Question | Answer | What changed |
|---|---|---|
| Is a qualifying gap within Q1/Q2/Q3 a better pace signal? | No: 2025 race-pace error 0.329 vs 0.331% (Q1 for everyone: 0.369) | Nothing |
| What does a stop under SC really cost? | 0.62 of a green stop against nearby cars that stayed out (was 0.77 against the whole field) | P1b |
| Is the randomness scale without qualifying (1.0) right? | Yes: best on both scores over 2024 + 2025 | Nothing |
| Did the 2026 rules change SC / VSC / red-flag rates? | VSC ×2.02 (97% likely), SC no, red ×1.10, by model averaging | R1b |
| Was 2026 more chaotic? | Yes: race pace left unexplained 0.46% vs 0.30%; starts moved cars 2.0 places vs 1.1–1.25 | Race-day form widened 1.47× (I5); the start spread is measured but not used: it did not improve 2024–25 |
| Who pits under a safety car? | Mostly worn tyres with plenty of race left, rarely under a VSC | Fitted decision rule replaces the hand rule (A2b) |

### Wet races (2022–2026)

The tests above use dry races only. This one asks whether the rain model
helps or hurts. It uses the 13 wet races since 2022 that can be tested: not a
season opener, and with an earlier dry race at the same circuit. As before,
every race is predicted by a model fitted only on races before it, from the
real grid with qualifying gaps (4,000 simulations per race and mode).

Each race is simulated three ways:

- **Ignore rain:** the model is told nothing about the weather.
- **Rain window:** what a user would enter. The window is the main spell of
  rain falling, read from the weather station. It starts on lap 1 if the
  race started on wet tyres, and is just lap 1 when the track was wet only
  from rain before the start. The model then dries the track by itself.
- **Real conditions:** hindsight. The real lap-by-lap conditions (the best
  tyre's lap time compared with dry pace) are replayed.

**First run: the rain model made predictions worse.** With the rain window the
rank correlation fell to 0.557 (the grid alone gets 0.589), winner score
1.92 (grid 1.74), and the model's favourite won 2 of 13 races. Replaying the
real conditions was worse still (0.535, 2.10).

**Cause: the driver wet-skill effects.** Each driver's wet effect is measured
against their team-mate only, so a pair that stayed together gets equal and
opposite values. Verstappen came out 0.8% slower in the wet than his dry pace
says, and Pérez 0.8% faster. That is about the gap between two teams, and it
is contradicted by these very races (Verstappen won 6 of the 13). Switched off,
the rain model recovers. Keeping a random wet effect per driver, without the
measured values, was also worse than none. So the engine no longer uses
driver wet effects (`wet_driver_effects: false` in
`data/params/calibration.json`, rule W1b).

**Results after the fixes** (rerun with the final engine after the second
review):

| Mode | Win (vs grid) | Points (vs grid) | Full order (grid 0.589) | Winner score (grid 1.74) | Favourite won |
|---|---|---|---|---|---|
| Ignore rain | +9% | +3% | 0.629 | 1.43 | 6 of 13 |
| Rain window | +8% | +3% | 0.619 | 1.50 | 6 of 13 |
| Real conditions | +10% | +3% | 0.615 | 1.43 | 6 of 13 |

The 95% ranges are wide (win from about −8% to +25%; full order −0.02 to
+0.08 vs the grid). With 13 races, **the rain model predicts the finishing
order about as well as ignoring rain: no better, no worse.** All three modes
beat the grid baseline slightly, and none of those gaps is statistically
clear. Note these fixes were chosen on the same 13 races (there are no
others), so treat them as a development result, not an exam.

**Tyre behaviour against reality** (rain window mode):

- Going onto wet tyres: right in 11 of 12 races with a switch, because cars
  now start on wet tyres when the track is wet at the start (rule W8). The
  exception is Silverstone 2024: drizzle was flagged from lap 18, but the
  field switched on lap 27 (model: lap 19).
- Back to slicks: off by about 9 laps on average (median 8; from 25 laps
  early at Silverstone 2025, where a second shower kept the real field on
  intermediates, to 10 laps late at Zandvoort 2023). The model has one
  drying rate for every track.
- Swaps between intermediates and full wets: real drivers made 0.28 per car on
  average. Before the fix the model made about 1 per car, swapping back and
  forth every few laps in steady rain. Now it requires a swap to pay for its
  pit stop (rule W9): 0.26 per car.

**Your wet-weather call (switch early or late)** can only be checked
indirectly. Over 23 field-wide tyre changes in real wet races (401 driver
switches since 2018), each lap later than the field cost about 0.5 places
(95% CI 0.03 to 1.0). Real teams also spread their switches over several laps
(half on the median lap, standard deviation 1.1 laps). The model's effect is
about 5 times larger (at least 2.4 times, given that range): from P3 at
Silverstone with rain on laps 15–30, one lap early gains 1.7 places (+4.3
points) and one lap late loses 3.3 places (−4.0 points). The cause is the
assumed rate at which slicks lose time once the track is past the crossover
(rule W3: the data could not fit it). Giving rivals the real spread of switch
laps (rule W10) made predictions slightly worse on top of that too-steep penalty,
so it stays off until that slope is calibrated. The website shows the
real-race figure next to the model's number.

### ML challenger and blend (added 29 Nov 2026)

A second, independent model (`model/ml_challenger.py`) skips the race
engine and learns the finishing order straight from about 3,900 past
driver-races. It uses only what is known before the race: grid slot, dry
qualifying gap, and team and driver race-pace form, retirement rates and
how much the circuit shuffles the grid, all from earlier races. Retirements
come from a logistic model. The finishing order comes from a Plackett–Luce
ranking model fitted on the first 3 places of each race (fitting the whole
order let the noisy midfield flatten the gaps at the front), with its
strengths scaled by 1.25. Each race is predicted by a model trained only on
races before it, on exactly the races and with the same scorer as the
simulator above. The **blend** is the average of the two models'
probabilities.

Choices: the form half-life (3 races) on 2024; the top-3 fit and the 1.25
scale on 2025, out of 15 combinations. **The 2026 exam is no longer a clean
test of the ML model or the blend:** it was scored with a first version
(whole-order fit, no scaling), that result was seen ("too cautious at the
front"), and only then were the top-3 fit and the 1.25 scale added. They
were chosen on 2025, but the decision to look for them came from the exam.
For the ML model and the blend, 2026 now counts as a second practice
season, not as an exam. The simulator's 2026 numbers are unaffected.

| Races | Model | Win | Podium | Points | Position score | Full order |
|---|---|---|---|---|---|---|
| 2024 (tuning) | Simulator | +2% | +1% | +26% | 2.351 | 0.813 |
| | ML challenger | −4% | −3% | +27% | 2.439 | 0.809 |
| | Blend | +1% | +1% | +27% | **2.344** | 0.813 |
| 2025 (practice) | Simulator | −4% | 0% | +1% | 2.466 | 0.652 |
| | ML challenger | +5% | +4% | +4% | 2.471 | 0.669 |
| | Blend | +2% | +4% | +4% | **2.429** | 0.661 |
| 2026 (exam) | Simulator | −11% | +7% | +8% | 2.368 | 0.703 |
| | ML challenger | 0% | +10% | +7% | 2.455 | 0.705 |
| | Blend | −3% | **+11%** | +9% | **2.364** | 0.705 |

Win / podium / points are Brier skill against the grid-only baseline.
Position score is the log-loss of the whole position distribution,
retirement included (lower is better).

Blend against simulator, paired race by race, every season shown
(`model/compare_models.py`, 2,000 resamples of races, fixed seed; share of
resamples in which the blend scores better):

| Races | Win | Podium | Points | Position score | Pole-sitter's win chance: simulator / blend / what happened |
|---|---|---|---|---|---|
| 2024 (18, tuning) | 36% | 46% | 91% | 72% | 48% / 54% / 50% |
| 2025 (18, two ML settings chosen here) | 93% | 93% | 93% | 98% | 43% / 47% / 67% |
| 2026 (14, seen before the settings were final) | 96% | 97% | 59% | 55% | 38% / 45% / 71% |
| All 50 | 94% | 94% | 95% | 94% | 43% / 49% / 62% |

An independent review on 29 Nov 2026 (`docs/project-review.md`) checked
these numbers and found where the gain comes from. A plain grid-only
ranking model, blended with the simulator, did better on win chances than
the real blend (+7.9% against +2.5% in 2025). So the help comes from trusting
the pole-sitter more, not from the ML model's other features. The simulator
gives the pole-sitter less than they win, and the gap has widened as 2025
and 2026 turned into seasons where pole usually won.

**In plain English: promising, not proven.** The blend scores better than
the simulator in 2025 and 2026, mostly because it backs the pole-sitter more.
That paid off in seasons where pole won two races in three, and not in 2024,
where pole won half the time and the simulator was already about right
(there the blend is better on wins in only 36% of resamples). Every 2025 and
2026 race was used, directly or indirectly, to shape the ML settings, so
none of these races can prove the blend is better.

**The exam from now on is the live record.** From the 2026 Qatar Grand Prix,
all three forecasts are saved before each race with settings fixed on
29 Nov 2026, and scored afterwards. Decided in advance, so the result can't
be chosen after the fact:
- **Main measures:** position score (log-loss of the whole finishing
  distribution) and winner log-loss, both summed over the live races. The
  blend is called better only if it is ahead on both, with a paired race
  resample above 95%.
- **Settings are frozen:** no ML or blend setting changes during the
  test. A change starts a new, separately counted live record.
- **When to judge:** after at least 10 live races, which will be early in
  2027. Until then, read the live record as information, not a verdict.

The simulator's own weakness that this exposes, too little confidence in
the pole-sitter, is next on the list (`docs/project-review.md`, Part 3).

## What the improvements were

| Code | Change | Why the data supported it |
|---|---|---|
| I1 | Within a season, a team's recent races count more (car pace drifts race to race). | Predicting each next race improved by 35 log-likelihood units over equal weights (91 team-seasons). |
| I2 | Qualifying behind where a car's pace says it should is slower race pace that weekend: 0.040% of lap time per place. Uses the qualifying position, so grid penalties and pit-lane starts no longer count as slowness. | Refitted after the review on the priors the engine really has (991 driver-races, 2023–2025). |
| I4 | When dry qualifying times are known, race pace = 0.66 × season form + 0.31 × qualifying gap. | Refitted after the review the same way; the weights barely moved. |
| A1b | Rival strategies are drawn from drivers who started within 2 places (widened until at least 5 examples). | Teams choose strategies by grid position. |
| A1c | Each rival draws 5 such strategies and runs the quickest under this year's tyre model. | Practice score improved from best-of-1 up to 5; 8 and 12 were no better. |
| I3 | With qualifying known, pace randomness is scaled by 0.7 (0.35 before the review). Without it, the full fitted spread is kept. | Re-chosen on 2024 + 2025 with proper scores after the review found the old coverage check was faulty. |
| E1 | Teammates share one car-pace draw. | The car is one team quantity; the old per-car draw doubled the noise in the teammate gap. |
| M6 | Tyre values per track fade back to the cross-track average (mean-reverting) instead of drifting freely. | The track's own history forecast compound offsets worse than the average; now level with it, and lap-level tyre predictions improved in both seasons. |

## What this means for the website

- The website has two modes. **After qualifying** (paste the real grid and
  best laps) is the mode tested here. **Before qualifying** (you set the
  grid, and the model doesn't know this weekend's pace) was much weaker in
  the practice test: win −27% vs grid, winner score 1.35. Use it for
  "what if I started P5" questions, not for predicting a real race.
- Treat win and podium odds as honest but modest: over 14 unseen races they
  matched (win) or beat (podium, points, winner score) simply trusting the
  grid. The full predicted order beat the grid clearly.
- Treat strategy comparisons as experimental, especially differences under
  about 5 seconds.
- In the wet, the rain model gets tyre choices broadly right but does not
  predict the order better than ignoring rain. Its wet-weather call advice
  points the right way (earlier is better, as in real races) but overstates
  the effect about 5 times.
- The wet-race work left dry races exactly as they were (checked by
  rerunning the exam with and without it).

## Reproduce

```bash
.venv/bin/python scripts/export_quali.py                   # qualifying times (once)
.venv/bin/python scripts/build_processed.py
.venv/bin/python model/backtest.py fit 2023                 # calibration-only fits: priors for the 2024 pace blend
.venv/bin/python model/backtest.py fit 2024                 # tuning fits (~10 min each season)
.venv/bin/python model/backtest.py fit 2025 --redo
.venv/bin/python model/calibrate_pace.py                    # pace blend on as-of priors (I2, I4)
cd web && PATH="$HOME/.local/node/bin:$PATH" node --experimental-strip-types scripts/backtest-sim.ts 5000 2025
cd .. && .venv/bin/python model/score_backtest.py dev       # `tune` for 2024
# final exam: the same with 2026 and `score_backtest.py holdout`
.venv/bin/python model/param_forecast_check.py              # tyre parameter forecasts vs what each race showed
.venv/bin/python model/lap_tyre_check.py                    # lap-level teammate tyre test
.venv/bin/python model/strategy_pairs.py
cd web && PATH="$HOME/.local/node/bin:$PATH" node --experimental-strip-types scripts/strategy-check.ts 1000
cd .. && .venv/bin/python model/score_strategy.py
# ML challenger + blend: walk-forward predictions next to the simulator's, scored on all three splits (~8 min)
.venv/bin/python model/ml_challenger.py                     # `tune` for the 2024 settings search
.venv/bin/python model/compare_models.py                    # blend vs simulator, paired by race, per season
# after-review tests
.venv/bin/python scripts/export_practice.py                 # weekend long runs (Practice 2 / Sprint)
.venv/bin/python model/practice_wear.py                     # measure them; practice_wear.evaluate() for the test
.venv/bin/python model/backtest.py practice                 # add each race's long runs to its as-of wear
.venv/bin/python model/backtest.py sc-reaction              # as-of SC reaction fit
.venv/bin/python model/backtest.py start-season             # as-of start spread (measured only)
.venv/bin/python scripts/export_quali_segments.py && .venv/bin/python model/quali_gap_test.py
# wet races
cd .. && .venv/bin/python model/backtest.py wet             # as-of fits, ~1 min per race
.venv/bin/python model/backtest.py wet-races                # real conditions, rain windows, switch timing
cd web && PATH="$HOME/.local/node/bin:$PATH" node --experimental-strip-types scripts/backtest-wet.ts 4000
cd .. && .venv/bin/python model/score_backtest.py wet
.venv/bin/python model/wet_switch.py                        # real switch timing and its effect
```
