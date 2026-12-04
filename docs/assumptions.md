# Modelling assumptions

Every structural assumption the model makes is listed here with the sample
size behind it. The website shows this file. Fitted values live in
`data/params/`. This file records *why*, not *what*. Counts marked (n=…)
are filled in from `data/processed/races.csv` after each export.

## Data scope and sources

| # | Assumption | Basis / sample size |
|---|---|---|
| D1 | Lap data is the TracingInsights copy of FastF1 output, not fetched from F1 directly. | F1 archive requires authentication since Oct 2026. Each race is cross-checked against Jolpica (winner and lap counts), see D6. |
| D2 | Only Grand Prix race sessions are used. Sprints, qualifying and practice are excluded for now. | Sprint stints differ in fuel load and tyre allocation. They may be added later as extra degradation data, labelled. |
| D3 | A track is identified by Jolpica `circuitId`, not by event name. | Event names move between venues (2026 "Bahrain Grand Prix" was run at Sepang). |
| D4 | A race counts as available 6 h after its scheduled start, once Jolpica has results and the lap file is published. | Publication delay. |
| D5 | 2021 Belgian GP is excluded from every fit. | Only safety car laps were run; compound recorded as UNKNOWN. |

## Lap-level definitions

| # | Definition | Basis |
|---|---|---|
| L1 | TrackStatus codes: 1 green, 2 yellow, 4 SC, 5 red, 6 VSC deployed, 7 VSC ending. A lap is flagged if the code appears at any point during it. | FastF1 documentation. |
| L2 | Per-lap weather is the first weather sample (about 1/min) inside the lap window. | FastF1 `Laps.get_weather_data`. |
| L3 | "Ghost" laps (`IsGhostLap`): rows after a driver's last lap with a recorded position, with no lap time and no position. They are flagged, not deleted. | Seen in sample races, for example 2026 Sepang. |
| L4 | A retiree's final in-lap appears in timing data but not in the official lap count, so +1 is accepted for non-classified drivers only. | Sample races 2018 Australia and 2026 Australia. |
| L5 | `GridPosition` 0 means a pit lane start. | Jolpica convention. |
| L6 | 2018 used Pirelli's absolute names (HYPERSOFT…SUPERHARD). From 2019, SOFT/MEDIUM/HARD are relative to each race's three-compound nomination. **Decision (2026-11-22):** 2018 laps are relabelled by rank within each race: the softest dry compound used becomes SOFT, the middle MEDIUM, the hardest HARD. The original label is kept in `CompoundOriginal`. A race is mapped only if exactly three dry compounds appear. Otherwise its laps get no compound and `CompoundMappingOk` = False, and nothing is guessed. Applies to seasons up to 2018 only. Known limitation: at 5 races Pirelli skipped a compound (`NonAdjacentNomination`), so the gap between labels is larger there. Per-track degradation absorbs most of this. | All 21 races in 2018 show exactly 3 dry compounds, all mapped (n = 21,497 dry laps). Non-adjacent: Shanghai, Hockenheim, Hungaroring, Marina Bay, Sochi. |

## Race-level definitions (`races.csv`)

| # | Definition |
|---|---|
| R1 | SC / VSC / red-flag deployments are counted from the session track-status timeline as transitions into code 4 / 6 / 5. An SC straight after a red flag is the restart behind the safety car, not a new deployment, but only if no racing lap was completed in between: after a standing restart a later SC is real (this dropped 3 real deployments before the 2026-11-22 review). |
| R2 | `MixedOrWetRace` = any driver used INTERMEDIATE or WET, or any lap reported rainfall. |
| R3 | Red flag: the race is neutralised and every car on slicks gets a free tyre change. A car with a stop left uses it; others fit a fresh set of the same compound. No pit stop is charged on the red-flag lap. The SC restart after a red flag ("5 → 1 → 4" in the timeline) is not counted as a separate SC deployment in the fitted rates, because the engine adds that restart lap itself. |

## Phase 1 export: what the data contains (export of 2026-11-22)

193 races (2018 R1 to 2026 R20 São Paulo), 213,132 driver-lap rows, 3,898 result rows, 33 circuits.
2026 Las Vegas (R21) was not yet published at export time. Rerun the export to add it.

| Item | Value |
|---|---|
| Laps with `IsAccurate` = True | 85.7% |
| Ghost laps flagged (L3) | 346 |
| Laps with null / UNKNOWN compound | 1,336 / 60 (60 = all of 2021 Spa) |
| Laps deleted by race control | 2,113 |
| Races where a wet compound was used | 23 |
| Races with any rainfall reported | 27 |
| `MixedOrWetRace` (either) | 35 |

### Races where timing data and official results legitimately differ

These are real race events, not data errors. Each one needs a modelling decision:

| Race | What happened | Proposed handling |
|---|---|---|
| 2018 Canada | Chequered flag shown early. Result taken at lap 68 of 70. | Use all laps for pace fitting. Results as official. |
| 2019 Japan | Chequered flag shown early. Result taken at lap 52 of 53. | Same as above. |
| 2019 Canada | Vettel first on the road, 5 s penalty, Hamilton won. | Results as official. Penalties are not simulated. |
| 2024 Belgium | Russell first on the road, disqualified (underweight). | Results as official. |
| 2021 Belgium | Only safety car laps. Official result after 1 lap. Compound UNKNOWN. | **Exclude** from every fit. |
| 2026 Britain | Sainz: 52 timed laps, crossed the line after the winner. Jolpica says "Lapped", 51 laps. | Unexplained. Likely a Jolpica lap count issue. One driver, no effect on fits. |

## Model structure (phase 2)

### Clean-lap filter (dry pace)

| # | Rule | Why |
|---|---|---|
| F1 | Exclude lap 1, pit in-laps and out-laps. | Standing start and pit lane are modelled separately. |
| F2 | Keep laps that were green for the whole lap (TrackStatus exactly "1"), and drop the first lap after any SC/VSC/red. | Neutralised and restart laps are not race pace. |
| F3 | Keep FastF1 `IsAccurate` laps only; drop laps deleted by race control. | Timing sync issues; deleted laps gained time illegally. |
| F4 | Drop every race where wet tyres were used, and any lap with rainfall reported. | Dry pace only. Wet is modelled separately (pooled). |
| F5 | Exclude 2021 Spa entirely (D5). | No green-flag racing. |
| F6 | Dry compounds only, with known tyre age. | |
| F7 | Dirty-air flag: gap to the car ahead at the line under 1.0 s at the start of the lap. | Structural threshold; the size of the penalty is fitted per race. |
| F8 | Outlier laps: one pass removing residuals beyond 4 robust SD of the race fit. | Mistakes, traffic incidents and damage are not representative pace. |
| F9 | Drivers need at least 5 clean laps in a race to get a pace value. | |
| F10 | A compound enters a race fit only with at least 3 driver-stints and 30 laps. | One stint cannot separate tyre pace from driver pace. Found in testing: 3 SOFT laps at 2024 Austin produced a −7.6 s offset. |

### Lap-time equation (per race, stage A)

`lap time = base + driver/car offset + compound offset + compound wear x tyre age + curvature x age^2 + fuel x lap + fuel2 x lap^2 + dirty air + noise`

| # | Assumption |
|---|---|
| M1 | Fuel burn and track rubbering both fall linearly with lap number and **cannot be separated** within a race. One combined "fuel" term carries both. |
| M1b | Fuel + evolution is linear **plus a lap² term** per race. Tested 2026-11-22: with the lap² term the per-race residual SD fell 0.392 → 0.382 s and compound wear came out in physical order on average (soft 0.064 > medium 0.055 > hard 0.043 % of lap per lap; medium > hard in 63% of races, up from 52%). With linear fuel only, early-stint (often SOFT) wear was biased low. |
| M7 | **This weekend's long runs** (Practice 2; Practice 1 and the Sprint on sprint weekends, `model/practice_wear.py`) join the wear forecast. Per weekend, lap time = run level + wear per compound × tyre age over runs of at least 5 clean laps within 1.5% of the run's median; the race model's fuel-and-track term is added back. Practice overstates race wear (teams push), so it is calibrated on earlier races (race wear ≈ 0.03 + 0.4 × practice) and combined with the track's history by their measured uncertainties. Race-average wear forecast error: 2025 0.036 → 0.032 (% of lap per lap), 2026 0.090 → 0.071; per compound 2025 0.043 → 0.038. The weekend task applies it before qualifying once the session is available; the next refit replaces it with the race's own data. | 94 weekends since 2022. |
| M2 | Wear is linear in tyre age per compound, plus one shared quadratic term per race. A tyre "cliff" beyond the observed stint lengths is not modelled. The simulator caps stints at the 95th percentile of stint lengths run on that compound at that track since 2022 (at least 5 stints, else the pooled 95th percentile). Until the 2026-11-22 review it was the longest stint ever seen, so one outlier (e.g. Monaco HARD 78 laps) set the limit the optimiser pushed against, where the linear wear fit is least reliable. |
| M3 | Wear is the *managed* race wear that teams actually ran, not maximum-attack wear. Race-pace data cannot tell the difference. |
| M4 | Noise is independent lap to lap (SD fitted per race, pooled per track). Standard errors are cluster-robust by driver-stint. |
| M5 | Values are pooled per track in percent of base lap time, then converted to seconds with the track's current base lap. |
| M6 | Recency: each per-track parameter is its era's pooled mean plus a track deviation that carries over from one season to the next by a factor φ and fades back to the pool (mean-reverting AR(1)). φ and the between-track spread are chosen per parameter by one-step-ahead predictive likelihood across tracks, so the data sets how much a track's history counts. A reset year (V1/V2) starts a new era with its own pooled mean, also when projecting a track not yet raced since the reset. Fitted φ: 0 for the soft offset (track history says nothing: every track gets the pool), 0.1 hard offset, about 0.5 for wear slopes and curvature. Until the 2026-11-22 review this was a random walk, which kept an old noisy value as a track's mean for ever and skipped resets when projecting (Montreal soft offset was the 2019 value, −1.40% ± 1.39; now −0.21% ± 0.42). |
| D6 | A race at a circuit whose base lap is under 85% of that circuit's median is a separate layout (2020 Sakhir outer loop = `bahrain_short`). |
| T1 | Track temperature: tested within track across years for wear and fuel slope. No effect is distinguishable from zero (see results), so none is applied. |
| B1 | Base lap time is the latest dry race at the track. If the track has not been raced in 2026, it is scaled by the fitted season-to-season pace ratio across tracks raced in both years. |

### Driver skill vs car (stage B)

| # | Assumption |
|---|---|
| S1 | Driver-race pace (percent) = car[team, race] + skill[driver, season] + noise. Car pace is free per team per race, so skill is identified only from teammate comparisons, chained through drivers who changed teams. |
| S2 | Skill drifts as a random walk between seasons. Drift, extra noise and initial spread are fitted by marginal likelihood. Skill is clean-air race pace, which includes tyre management and team orders. It is not one-lap speed. |
| S3 | Outlier driver-races (\|z\| > 3) are down-weighted (Huber). |
| S4 | A driver in another team's car = that team's 2026 car value at the track + the driver's 2026 skill, with both uncertainties sampled. Car x driver interaction is assumed zero. |
| S5 | 2026 car pace at a track not yet raced in 2026 = the team's 2026 season mean, with SD including its race-to-race spread. Pre-2026 team-track history is not used (V1: regulation change). |

### Race events

| # | Assumption |
|---|---|
| P1 | Green pit loss = in-lap + out-lap − 2 x the driver's median clean lap within ±5 laps. Per-stop variation is sampled from the empirical residual distribution. **P1b:** under SC/VSC the cost is measured against nearby cars (within 2 places before the stop) that stayed out: the change in gap from the lap before the stop to the end of the out-lap. Those cars met the safety car at the same point; the earlier whole-field reference mixed cars at racing speed with cars already behind it. Result: an SC stop costs 0.62 of a green stop (quartiles 0.28–0.92; was 0.77, 0.43–1.23), a VSC stop 0.73 (was 0.84). |
| R1 | SC / VSC / red rates: Poisson per race with a Gamma prior fitted across all dry races (empirical Bayes). Timing within the race and duration are pooled empirical distributions. **R1b:** the 2026 rules' effect on each rate is model-averaged: "no change" (the old rate) against "changed" (a new rate, Gamma prior at the old rate with one race of weight), weighted by how well each explains the races since the change, even prior odds. Now: VSC ×2.02 (97% likely a real change), SC ×1.00, red ×1.10. Predicting each 2026 race from the ones before it, this scored level with the old "apply if the 95% CI excludes 1" rule (−60.1 vs −59.8 log units over 54 predictions) without a hand-set threshold; shrinking the ratio like an ordinary season-to-season change scored worse and was dropped. |
| R2 | Wet races scale rates by the pooled wet/dry ratio. |
| R3 | Red flag: neutralises the race and allows a free tyre change (2018-present rules). |
| R4 | Retirement probability per car = target-season team rate (beta-binomial EB) x track ratio (EB), spread over race distance by the empirical lap distribution. Mechanical and incident causes are not separated (241 Jolpica statuses are just "Retired"). |
| R5 | Lap-1 position change: empirical distribution by grid slot, with spread scaled per track (EB). |
| R6 | Sporting rules that change legal strategies are coded explicitly (`web/src/engine/setup.ts` `SPORTING_RULES`), not inferred from data: two-stop tracks like Bahrain and Catalunya look the same in the data as a rule would. Currently: Monaco minimum two stops (introduced 2025), on by default with a toggle, because its 2026 status cannot be confirmed from the data. |
| O1 | Overtaking: a pass on a lap is a logistic function of pace advantage, gap (pairs within 3.0 s) and their interaction, with a track intercept (CV-penalised) and era offsets. No pass = the car behind is held up, and pays the dirty-air penalty if within 1 s. |
| W1 | Wet: a single wetness state (inter lap ratio) per lap, pooled across tracks. Driver wet effects are EB-shrunk toward 0. |
| W1b | Driver wet effects are measured (W1) but **not used** in the simulation: in the wet-race backtest (13 races, as-of fits) they made predictions worse than ignoring rain (rank correlation 0.557 vs 0.616). They are identified only against team-mates, so long-standing pairs get equal and opposite values (Verstappen +0.8% slower, Pérez 0.8% faster). Setting `wet_driver_effects` in `data/params/calibration.json`. |
| W2 | Comparing compounds on a wet lap needs at least 2 cars on each compound. |
| W3 | Slick pace vs wetness: a line through two fitted points: slicks match dry pace when inters run at their dried-track level, and slicks equal inters at the switch crossover. The fitted slope from laps with both compounds running has the wrong sign and a CI including 0, so it is not used. |
| W4 | Rain onset is not predictable from the rainfall flag (fitted effect not distinguishable from zero), so wetness comes from observed wet races. **Rain chance:** a spell, if it comes, replays a real wet spell lap for lap (its rise, peak and drying), cut off at the flag. **Rain window (W4b):** it rains for exactly those laps. The track gets wet over the observed median ramp (laps from dry to peak in real spells), holds a level drawn from the peaks of real wet spells (rain intensity is not observed) with a smooth AR(1) wobble at the fitted persistence and SD, then dries at the fitted rate after the window. A window that starts on lap 1 means it rained before the start: the track is already at that level on lap 1 (no ramp). |
| W5 | When the track dries, every car (yours included) switches to the dry compound with the lowest expected time for the remaining laps, adding one stop only if no compound's observed stint cap covers the distance. The two-compound rule does not apply once wet tyres have been used (sporting regulations). |
| W6 | Rain radar: every team sees the next 3 laps of wetness (structural choice). Nobody fits fresh slicks (planned stop, SC stop, back from wet tyres, or a red-flag free change) if wet tyres will be needed within those laps. A tyre switch happens only if the new tyre stays the best choice for the 3-lap window, so there are no pit stops for a 1–2 lap flicker. The default call switches on the lap the other tyre becomes faster: the crossover was measured from when real teams switched, so no extra confirmation lag is added. Retirement rates take the wet multiplier only in races where it actually rains. |
| W7 | Your wet-weather call: switch up to 3 laps early (within the radar) or up to 3 laps late, relative to the default call, and optionally never use full wets. It applies to both directions (onto wet tyres and back to slicks). The site compares your call with the default call on the same simulated races (paired) and shows the difference with ±2 SE. **Checked indirectly** (docs/backtest.md, wet races): in real races each lap later than the field cost about 0.5 places (95% CI 0.03–1.0, 23 field-wide tyre changes); the model's effect is about 5 times that (Silverstone from P3: 1 lap early +1.7 places, 1 lap late −3.3), because the slick penalty past the crossover (W3) is assumed. The site shows the real figure next to the model's: the direction is supported by real races, the size is overstated. |
| W8 | Wet start: tyre choice at the start is free, so when wet tyres are the faster family on lap 1 every car starts on them (instead of running lap 1 on slicks and stopping). Planned dry stops wait until the crossover, where W5 re-plans the slick stints. Structural rule, not fitted. |
| W9 | A swap between intermediates and full wets must pay for its stop: the gain per lap, over the expected life of a change in conditions (1 / (1 − ρ) laps, ρ = fitted persistence), must beat the green-flag pit loss. Their crossover is a lap-time equality, unlike the slick/inter crossover, which comes from when teams switched and so already includes the stop. Without this rule cars swapped back and forth every few laps (about 1 swap per car; real races 0.28, model now 0.26). |
| W10 | Real teams spread their switch laps around the field's median (`model/wet_switch.py`: half on the median lap, SD 1.1 laps, 401 switches in 23 transitions). Measured and exported (`global.wet.switch_timing`), but rivals do **not** use it by default: on top of the too-steep W3 penalty it made wet predictions slightly worse (`rival_switch_spread` in calibration.json). |


### Simulation engine (phase 3)

| # | Assumption | Basis |
|---|---|---|
| E1 | Every simulated race draws its own car pace, driver skill, wear, offsets, fuel, dirty-air effect and pit loss from their fitted uncertainty, so the probabilities include parameter uncertainty, not just race luck. Car pace is drawn **once per team** and shared by its two cars (review 2026-11-22: it was drawn per car, which roughly doubled the noise in the teammate gap). Car and skill for a driver in their own seat of the target season are drawn **jointly** with their posterior correlation (about −0.4 to −0.6: they are identified only through teammates); a driver moved to another car is drawn independently. Each car also gets a race-day form draw N(0, tau²), with tau the fitted race-to-race noise of the skill model. | S1–S4 |
| E2 | Rival grid: cars are ordered by sampled race pace (car + skill + form). Qualifying is not modelled. Your car starts at the slot you choose. | No qualifying model fitted. |
| E3 | A grid driver with no dry race in the data gets the prior: average skill, SD = the fitted spread of a first season. Labelled on the page. | e.g. one-off wet start |
| I1 | Within a season, car pace is a level that drifts race to race (random walk) plus track-to-track scatter. Drift and scatter are fitted by how well each race predicts the next across all 91 team-seasons. The website and backtest use the latest level, not the season average. | Predictive score +35 log-likelihood units over equal weights. |
| I2 | When qualifying gaps cannot be used (wet session, times missing), each place between where a car **qualified** (before penalties) and where its pace predicts costs a fitted 0.040% of lap time, and race-day form spread shrinks accordingly. Pit-lane starters get no shift. Fitted on the priors the engine really has before each race (`model/calibrate_pace.py`, 2023–2025 backtest races), forward-chained: each season is scored with the value fitted on earlier seasons only (2024: 0.036% from 2023; 2025: 0.042% from 2023–2024). Until the 2026-11-22 review it used the starting slot, so a grid penalty also made a car slower. | 991 driver-races; in-model fit 0.038% on 3,047. |
| I3 | With real qualifying known, car/skill/form spread is scaled by **0.7** (was 0.35). Without it, the full fitted spread is kept (1.0, re-tested after the review the same way and confirmed: best on both scores). Chosen on the 2024 + 2025 backtest races by the log score of the actual finishing position and of the winner, both best at 0.7 (`data/params/calibration.json`). The old 0.35 came from a coverage check that counted the 10th–90th percentile range of whole positions as 80% when it holds about 93%; with a proper (randomised PIT) check, 0.7 puts 80.8% (2024) and 79.6% (2025) of outcomes inside the central 80%. | 2026 exam: 75.6%, slightly overconfident. |
| I4 | When dry qualifying gaps are known, race pace = 0.66 × season form + 0.31 × qualifying gap (centred on the field), plus form noise with SD 0.29%. Fitted on the priors the engine really has before each race (`model/calibrate_pace.py`: car form and skill from earlier races only, 2023–2025 backtest races; 2023 is fitted only for this), forward-chained (2024 tuning used 0.67 / 0.24 from 2023, 2025 practice 0.69 / 0.28 from 2023–2024). Until the 2026-12-04 code review the 2024 races had no forward fit and fell back to the in-model one. The review suspected the in-model fit (0.61 / 0.32) leaned too much on season form because that skill already knew the race; measured on as-of priors it does not: the weights barely move, only the leftover form spread is smaller (0.29% vs 0.35%). Qualifying gaps beyond 4 robust SD (crashes, no time set) and wet sessions are ignored. Tested (review 2.4, `model/quali_gap_test.py`): a gap from each driver's last segment scaled to Q3 track conditions predicted 2025 race pace no better (0.329 vs 0.331% error) and Q1 times for everyone clearly worse (0.369), so the session-best gap stays. | 991 driver-races; in-model fit on 2,795. |
| I5 | **This season's race-day form spread.** How much race pace form and qualifying leave unexplained is measured on the season's earlier races (as-of priors, `model/calibrate_pace.py`) and blended with the long-run value by the driver-races so far (half weight at 60, about 3 races); race-day form is widened by the ratio. 2024: 0.29%, 2025: 0.31%, **2026: 0.46%**, so 2026 forecasts now use 1.47× the form spread. The backtest of each race uses the ratio as it stood before that race. | Neutral on 2025 (ratio about 1.1); it corrects the 2026 overconfidence only slightly (PIT 75.6% → 75.9%). |
| I6 | This season's start spread (lap-1 position changes against the pooled spread, `global.start.season`) is **measured but not used**. 2026 starts moved cars much more (2.0 places vs 1.1–1.25 in 2024–25), but scaling the start model by the season's ratio did not improve the 2024–25 scores (2025 position score 2.4858 vs 2.4688). | Kept as information. |
| U2 | Seasons follow the data: the parameters describe the latest season with a race in the data, the calendar is the newest exported schedule, and the weekend task fetches a new season's schedule itself. In 2027 the switch is automatic; on the first weekend, drivers or teams with no data yet cannot be forecast (the task says so) until the first race is in. Names such as `grid_2026.json` and `era_2026` are kept: the first means the target season, the second really is the 2026 rules. | |
| U1 | Website modes. **Before qualifying:** you set your grid slot, rivals start in order of expected pace, and the model knows season form only (full pace spread). **After qualifying:** the grid is loaded and cross-checked automatically: the official race result's grid once the race has run, otherwise OpenF1's official starting grid (penalties applied), otherwise the qualifying order (flagged "penalties not confirmed"). Every driver moved back from their qualifying position, or starting from the pit lane, is listed on screen. Lap times are each driver's best Q1/Q2/Q3 lap (Jolpica-F1), the same definition the model was fitted on. The engine uses I2/I4 with the backtested spread (0.7, I3). Moving your driver's slot is a what-if that changes **track position only**. For a race already run, the real result is shown next to the prediction, labelled as a genuine forecast or as hindsight, depending on whether the model has learned from that race (`meta.data_through`). | Backtest: after qualifying was far stronger (practice win −7% vs −27%). Las Vegas 2026 showed why the official grid matters: before retraining, the model gave Verstappen 42% from the official grid (he won), but only 22% from the qualifying order, where Antonelli's 5-place penalty was missing. |
| A1 | Rival strategies are sampled from the planned green-flag strategies teams actually ran at the track since 2022 (18-inch tyres). Excluded: sequences with a stop under SC/VSC/red flag (reactions the engine models itself) and sequences with a stint of 2 laps or less (damage, punctures). Optimiser candidates use stints of at least 3 laps for the same reason. | Counts per track in `tracks.json` → `strategies.dropped`. |
| A1b | Rival strategies are drawn from drivers who started within 2 places of the car's grid slot (widened until at least 5 examples). | Backtest: real teams choose strategies by grid position. |
| A1c | Each rival draws 5 such strategies and runs the one with the lowest expected time under this year's tyre model. 5 was chosen on the 2025 practice races. | Backtest: 1 → 5 improved every score; 8 and 12 did not. |
| A2 | SC/VSC reaction (**A2b, fitted**, `model/sc_reaction.py`): when a neutralisation starts, a car pits if most real teams in its situation did. A logistic fit on 1,879 car decisions at 108 SCs/VSCs since 2022: tyre age relative to the usual stint length (+4.6 ± 0.4), share of the race still to run (+1.5 ± 0.4), still owing a compound change (+0.3 ± 0.2, not significant), VSC instead of SC (−2.1 ± 0.1); a third of cars pit. A car that pits brings its next planned stop forward, or with no stop left takes a cheap extra stop onto the best dry compound. A coin flip per car at the fitted probability shuffled the field more than real races (2.7 places moved vs 2.4) and worsened the 2025 scores; deciding by the fitted probability matched the real shuffling and scored level with the old hand rule (max(3 laps, 35% of the stint)), which it replaces. You can switch it off for your car. | 2025 position score 2.4688 vs 2.4704 (old rule). |
| G1 | After lap 1 the field is spaced by the empirical gap distribution at the line after lap 1. The leader loses the measured median lap-1 time against lap 2. | 3,169 lap-1 gaps; 168 leaders. |
| G2 | A car that fails to pass is placed behind at a gap drawn from the empirical gaps of faster cars that did not pass (within 1.5 s). Under SC/red the field runs as a queue behind the leader, re-compressed every lap at the empirical restart gaps. Cars that stay out keep their order; a car that pits under SC/VSC re-joins by its actual time and can lose places. Quantile tables are sampled across their levels, with linearly extended tails. | 21,000 held pairs. |
| O2 | At most one pass attempt per car per lap, against the car directly ahead. Position changes in pit cycles are resolved by time, not by the pass model. Lapping and blue flags are not modelled. | |
| O3 | The fitted pass model is used as is (`pass_logit_shift` 0 in calibration.json). Tested on the 2024 races: shifting its log-odds by 0 to +2 changed the order and position scores only within noise, and the simulated grid-to-finish rank correlation matched the real one (0.808 vs 0.803). In 2025 and 2026 the simulation keeps grid order somewhat more than real races (0.79 vs 0.76 and 0.85 vs 0.77), an open question. | |
| PM1 | Pace mode: push / conserve shift pace by ±1 SD of teammates' managed stint-pace variation (skill gap removed) and change wear by the measured trade-off. The trade-off is estimated with independent stint halves (pace from the first half, wear from the second), because estimating both from the same laps biases it negative (naive −0.049 vs split −0.018). **What-if only** (independent review 2026-11-22): both numbers describe how teammates' stints differ, which includes traffic, damage and team orders, not a pace a driver can choose; the wear slope is also biased toward zero because the pace difference it is regressed on is noisy. With these values push gains about 8 s over a 25-lap stint for 1.6 s of wear, so it looks nearly free. The site labels it accordingly. | 1,496 teammate stint pairs; CI in `global.json`. |
| C1 | Points: 2025+ system (25-18-15-12-10-8-6-4-2-1, no fastest-lap point). | |
| C2 | Retirements are independent of the safety-car process (both are fitted separately), so any link between them is not reproduced. | |

### Independent code review (2026-11-22)

A separate review of the engine and fitting code found nine defects, all fixed:
- Pit stops under SC/VSC lost no places: the queue was built in the pre-stop order.
- Driver-offset SEs were 2-3x too large: they used the raw dummy coefficient, not the contrast against the race mean. Re-fitting raised the fitted race-to-race noise tau from 0.207% to 0.269%.
- Car and skill were drawn independently, and race-day form was missing.
- Wet retirement multiplier was applied in dry races.
- Quantile tails were never sampled (about 0.5 s of pit loss missing).
- Rain at the end of a race was squeezed into the remaining laps instead of cut off.
- Red-flag restarts were counted as SC deployments.
- Two red-flag tyre-change edge cases.
- Rivals fitted fresh slicks just before rain.

### Second independent review (2026-11-22; the review itself is kept locally)

A second review (a separate model reading all the code and the saved
backtests) made 29 points. Each claim was checked against the code or data
before acting. What was done with each:

| Point | Verdict | What changed |
|---|---|---|
| 1.1 "80%" coverage mis-measured | Confirmed (the range holds 93% of the model's own probability) | Scored as observed vs nominal, plus a randomised PIT check whose target is exactly 80%. The "too cautious" conclusion was wrong. |
| 1.2 Resets skipped when projecting a track | Confirmed (Montreal soft offset was the 2019 value) | Fixed inside the new mean-reverting pooling (M6). |
| 1.3 Car pace drawn per car, not per team | Confirmed | One car draw per team (E1). |
| 1.4 Live forecasts treat qualifying as dry | Confirmed | `weekend.py` reads the session's tyres from OpenF1, same rule as the model's data. |
| 1.5 Grid effect punishes penalties and pit-lane starts | Confirmed | Uses qualifying position; pit-lane starters skipped (I2). |
| 1.6 Pace blend fitted with skill that knows the race | Mechanism confirmed, effect refuted | Refitted on as-of priors: weights barely change (I4). The refit is used anyway. |
| 1.7 Strategy check prices real SC stops as green stops | Confirmed | Real neutralisations replayed; reactive pairs scored apart. |
| 1.8 Best of six alternatives reported with its selection bias | Confirmed | The chosen alternative is re-measured on fresh races. |
| 1.9 Push is a nearly free 0.37% | Confirmed | Labelled what-if only (PM1). |
| 1.10 Stint cap = longest ever; SC after a red flag; era test hard-coded; pit-lane starter order; RNG streams | All confirmed; RNG streams cost precision only | Cap = 95th percentile since 2022 (M2); SC rule fixed (R1, 3 deployments recovered); era test covers 2026 onward; pit-lane starters by qualifying. RNG streams left as they are. |
| 2.1 The simulation adds nothing beyond its pace input | Partly confirmed | 2025: the grid + pace average beats it (also among finishers). 2024 and 2026: the simulation beats it among finishers. Part of the gap was the measure: expected position mixed retirement risk into the order. |
| 2.2 Track tyre history worse than the pool; random walk the wrong shape | Confirmed | Mean-reverting pooling (M6). Offsets now level with the pool in both seasons; 2025 wear better, 2026 wear worse. |
| 2.3 Optimiser drawn to unreliable long stints | Confirmed | Stint cap (M2). |
| 2.4 Qualifying gap blunt across Q1–Q3 | Tested, no gain | Segment-adjusted and Q1-only gaps predicted race pace no better (I4). |
| 2.5 SC stop cost measured against a mixed reference | Confirmed | Measured against nearby cars that stayed out: 0.62 of a green stop, was 0.77 (P1b). |
| 3 README overclaims; hand-chosen values | Agreed | README reworded; tuned settings listed with their evidence in calibration.json. Two hand rules replaced by fits: the SC/VSC reaction (A2b) and the 2026 rate ratio (R1b). Still hand-chosen and listed: the 3-lap rain radar (W6), traffic and pass-window thresholds (F7, O1), the reset threshold of 2 log-likelihood units (V1/V2), the stint-cap quantile (M2) and the season blend weight of 60 driver-races (I5). |
| 4 Strategy validation too weak | Confirmed | Rebuilt: resampled by race, clean vs reactive, oracle run, real SC replay, same-compound pairs, lap-level tyre test (`docs/backtest.md`). |
| 5 Code quality | Partly done | Invariant tests (`npm test`), `pipefail` in update.sh, weekend.py publishes only its own files, fit "done" marker, dead code removed, driver-code matching. Later: the race function split into named lap phases (outputs checked byte-identical on 48 backtest files), and a parameter check (`web/src/engine/validate.ts`) run by `npm test` and shown on the site if a parameter file is broken. |

## Backtest summary (full report: docs/backtest.md, "Track record" tab)

Predicting races it had never seen, from the real grid and qualifying, with only earlier data. The baseline knows only each grid slot's history.

| Set | Win | Podium | Points | Winner score (grid) | Full order (grid) | Favourite won |
|---|---|---|---|---|---|---|
| Practice: 18 races of 2025, before the second review | −7% | −2% | +2% | 1.11 (1.125) | 0.649 (0.661) | 50% |
| Practice: the same races after it | −3% | +2% | 0% | 1.03 (1.125) | 0.648 (0.661) | 61% |
| Practice: after the open items too | −3% | 0% | 0% | 1.04 (1.125) | 0.648 (0.661) | 61% |
| Exam: 2026, first scoring (13 races) | −3% | +3% | +6% | 1.21 (1.62) | 0.703 (0.663) | 69% |
| Exam: 2026 after the review (14 races, Las Vegas added) | −7% | +7% | +8% | 1.21 (1.55) | 0.705 (0.646) | 71% |
| Exam: after the open items too | −9% | +7% | +9% | 1.21 (1.55) | 0.704 (0.646) | 71% |

Percentages: Brier skill against the grid baseline (positive = better). The strategy "what if" comparison is **not validated**: on teammates who ran different strategies, knowing the strategies did not measurably improve the predicted gap in either season, even with each race's true tyre values; the test cannot see effects of this size. The tyre model passes a lap-level test (docs/backtest.md).

## ML challenger and blend (`model/ml_challenger.py`)

| ID | Choice | Reason / evidence |
|---|---|---|
| ML1 | Plackett–Luce ranking model, refitted before every race on earlier races only, with grid, qualifying gap, team and driver form, and track shuffle as inputs; retirements from a separate logistic model. | Learns the finishing order straight from results, as an independent check on the simulator. |
| ML2 | Fitted on the first 3 places of each race, strengths scaled by 1.25 at forecast time. | Chosen on 2025 out of 15 combinations, after the first version looked too cautious at the front on the 2026 exam. That look means 2026 no longer counts as unseen for the ML model or the blend (docs/backtest.md). |
| ML3 | Blend = 50/50 average of the simulator's and the ML model's probabilities. | Not tuned. The review found the best weight differs by measure and by season, so a tuned weight would be fitted to noise on 50 races. |
| ML4 | **Frozen from 29 Nov 2026 for the live test.** Main measures fixed in advance: position score and winner log-loss over the live races; the blend counts as better only if it is ahead on both, with a paired race resample above 95%, after at least 10 live races. Any setting change starts a new, separately counted record. | Fixing the test in advance stops the result from being chosen after the fact. The backtest can't decide it, because every 2025–26 race helped shape the settings. |

## Validation tests (results in the generated section below)

| # | Test | Why |
|---|---|---|
| V1 | Fit with and without a break at 2026; compare how well each predicts the next season (one-step-ahead) for every per-track parameter, and the marginal likelihood for skill. | 2026 regulation change (new power units, active aero). Not assumed to transfer. |
| V2 | The same with a break at 2022. | 2022 switch from 13-inch to 18-inch tyres. Earlier data is kept or dropped per parameter based on this result. |

<!-- AUTO:START -->

_Generated 2026-11-22T20:41 UTC by `model/report.py` from `data/params/`. Do not edit by hand._

## Fitted results

### Data used

194 races (2018 Australian Grand Prix to 2026 Las Vegas Grand Prix), 214,121 driver-laps. Dry-pace fits use 149,627 clean laps from 170 dry races. 2,674 outlier laps and 848 laps on thinly-run compounds were removed (F8, F10).

| Clean-lap rule (applied in order) | Laps removed |
|---|---|
| excluded race (2021 Spa) | 60 |
| ghost lap | 349 |
| no lap time | 133 |
| lap 1 | 3,757 |
| pit in or out lap | 13,175 |
| not green for the whole lap | 20,114 |
| first lap after SC/VSC/red | 3,460 |
| FastF1 IsAccurate false | 193 |
| deleted by race control | 1,732 |
| race where wet tyres were used | 18,104 |
| rainfall reported on lap | 2,555 |
| not a dry compound / no tyre age | 862 |
| no driver identity | 0 |

### Driver skill vs car pace

Mixed model on 3,272 driver-race pace values. Fitted: extra race-to-race noise tau = 0.269%, year-to-year skill drift omega = 0.092% per season (the recency weighting), spread of skill at a driver's first season sigma0 = 0.213%. 9 outlier driver-races were down-weighted.

Current grid, skill projected to 2026 (negative = faster than the average driver; ±1 SD):

| Driver | Skill % | SD % | Dry races fitted | Wet adj. % (pooled) |
|---|---|---|---|---|
| Max Verstappen | -0.861 | 0.120 | 160 | +0.44 ± 0.19 (14 wet races) |
| Sergio Pérez | -0.392 | 0.143 | 142 | +0.20 ± 0.21 (10 wet races) |
| Lando Norris | -0.352 | 0.170 | 148 | +0.00 ± 0.20 (14 wet races) |
| Pierre Gasly | -0.314 | 0.132 | 159 | +0.36 ± 0.16 (11 wet races) |
| Charles Leclerc | -0.278 | 0.138 | 160 | -0.21 ± 0.23 (12 wet races) |
| Carlos Sainz | -0.230 | 0.136 | 160 | -0.11 ± 0.23 (11 wet races) |
| Isack Hadjar | -0.191 | 0.126 | 35 | +0.46 ± 0.19 (2 wet races) |
| Lewis Hamilton | -0.186 | 0.138 | 165 | -0.18 ± 0.23 (13 wet races) |
| Andrea Kimi Antonelli | -0.181 | 0.150 | 38 | +0.29 ± 0.27 (3 wet races) |
| Fernando Alonso | -0.178 | 0.162 | 129 | -0.59 ± 0.18 (11 wet races) |
| Alexander Albon | -0.177 | 0.136 | 125 | -0.25 ± 0.24 (8 wet races) |
| Nico Hülkenberg | -0.176 | 0.152 | 115 | -0.27 ± 0.19 (8 wet races) |
| Oliver Bearman | -0.116 | 0.131 | 39 | +0.06 ± 0.17 (5 wet races) |
| Oscar Piastri | -0.053 | 0.171 | 76 | -0.08 ± 0.21 (9 wet races) |
| George Russell | -0.032 | 0.148 | 148 | -0.48 ± 0.24 (11 wet races) |
| Gabriel Bortoleto | -0.014 | 0.154 | 35 | -1.20 ± 0.20 (3 wet races) |
| Arvid Lindblad | -0.010 | 0.128 | 18 | +0.92 ± 0.30 (1 wet races) |
| Franco Colapinto | +0.003 | 0.134 | 41 | +0.39 ± 0.20 (2 wet races) |
| Liam Lawson | +0.068 | 0.122 | 46 | +0.35 ± 0.17 (5 wet races) |
| Lance Stroll | +0.077 | 0.162 | 159 | -0.61 ± 0.19 (12 wet races) |
| Rafael Camara | +0.081 | 0.189 | 1 | +0.93 ± 0.33 (1 wet races) |
| Valtteri Bottas | +0.272 | 0.148 | 146 | +0.59 ± 0.37 (10 wet races) |

2026 car pace (team-season mean, percent of lap time; negative = faster):

| Team | Car % | SD % | 2026 races | Retirement rate 2026 (EB) |
|---|---|---|---|---|
| Mercedes | -1.065 | 0.260 | 18 | 0.117 (4/42) |
| Ferrari | -0.936 | 0.260 | 18 | 0.117 (4/42) |
| McLaren | -0.823 | 0.262 | 17 | 0.124 (4/39) |
| Red Bull | -0.371 | 0.259 | 18 | 0.153 (6/42) |
| RB F1 Team | -0.037 | 0.258 | 18 | 0.101 (3/41) |
| Alpine F1 Team | +0.052 | 0.259 | 18 | 0.135 (5/42) |
| Audi | +0.216 | 0.261 | 18 | 0.121 (4/40) |
| Haas F1 Team | +0.568 | 0.259 | 18 | 0.171 (7/42) |
| Williams | +0.946 | 0.263 | 18 | 0.215 (9/40) |
| Aston Martin | +1.531 | 0.268 | 17 | 0.424 (21/42) |
| Cadillac F1 Team | +1.764 | 0.260 | 17 | 0.340 (16/41) |

### Validation V1 (2026 rules) and V2 (2022 18-inch tyres)

Score = one-step-ahead predictive log-likelihood (per-track parameters) or marginal likelihood (skill). A break is used only when it beats carry-over by more than 2 units.

| Quantity | V2: break - carry (2022) | Decision | V1: break - carry (2026) | Decision | n obs after 2026 |
|---|---|---|---|---|---|
| fuel | +4.3 | break | +1.6 | carry_over | 18 |
| fuel2 | +4.7 | break | -0.6 | carry_over | 18 |
| traffic | +8.6 | break | -8.0 | carry_over | 18 |
| curve | +4.5 | break | +0.3 | carry_over | 18 |
| slope_SOFT | +5.2 | break | -0.5 | carry_over | 15 |
| slope_MEDIUM | +10.0 | break | -1.7 | carry_over | 18 |
| slope_HARD | +3.7 | break | -0.3 | carry_over | 14 |
| offset_SOFT | -0.0 | carry_over | +0.1 | carry_over | 15 |
| offset_HARD | +4.2 | break | +0.1 | carry_over | 14 |
| sigma | +1.0 | carry_over | -7.9 | carry_over | 18 |
| driver skill | -7.1 | carry_over | -5.9 | carry_over | – |

Team order correlation with the previous season (team-season mean car pace): 2019: 0.92, 2020: 0.79, 2021: 0.92, 2022: 0.73, 2023: 0.76, 2024: 0.64, 2025: 0.94, 2026: 0.71. Car pace is never carried across seasons. It is fitted per team per race.

### Pooled lap-time parameters

| Parameter | Pooled mean (% of lap) | Between-track SD | Drift per season | Tracks | Breaks used |
|---|---|---|---|---|---|
| fuel | -0.0633 | 0.0383 | 0.0341 | 31 | 2022 |
| fuel2 | 0.0000 | 0.0005 | 0.0005 | 31 | 2022 |
| traffic | 0.2763 | 0.2144 | 0.1413 | 31 | 2022 |
| curve | -0.0001 | 0.0011 | 0.0009 | 31 | 2022 |
| slope_SOFT | 0.0876 | 0.0748 | 0.0663 | 31 | 2022 |
| slope_MEDIUM | 0.0690 | 0.0555 | 0.0478 | 31 | 2022 |
| slope_HARD | 0.0536 | 0.0538 | 0.0428 | 31 | 2022 |
| offset_SOFT | -0.2106 | 0.4205 | 0.4185 | 31 | – |
| offset_HARD | 0.2382 | 0.2935 | 0.2897 | 31 | 2022 |
| sigma | 0.4143 | 0.1497 | 0.1136 | 31 | – |

Track temperature (within-track, across years): slope_SOFT: +0.00031 ± 0.00079 %/°C (n=105); slope_MEDIUM: +0.00039 ± 0.00051 %/°C (n=162); slope_HARD: +0.00056 ± 0.00056 %/°C (n=145); fuel: +0.00043 ± 0.00030 %/°C (n=165). **No effect is distinguishable from zero**, so the simulator applies none (T1).

### 2026 calendar tracks

Wear in seconds per lap of tyre age (net of fuel). Source `track` = fitted at that track and shrunk toward the pool; `pooled` = no data at that track.

| Track | Dry races | Base lap s | Wear S / M / H (s/lap) | Pit loss s | SC / VSC per race | Overtake difficulty | Notes |
|---|---|---|---|---|---|---|---|
| Australian Grand Prix | 6 | 86.19 | +0.064 / +0.023 / +0.053 | 21.8 | 0.75 / 0.69 | -0.28 |  |
| Chinese Grand Prix | 5 | 98.99 | +0.103 / +0.120 / +0.036 | 23.0 | 0.75 / 0.57 | 0.65 |  |
| Japanese Grand Prix | 6 | 96.73 | +0.072 / +0.039 / +0.028 | 23.4 | 0.75 / 0.56 | -0.05 |  |
| Miami Grand Prix | 5 | 94.76 | +0.004 / +0.043 / +0.030 | 19.6 | 0.75 / 0.58 | 0.51 |  |
| Canadian Grand Prix | 5 | 78.23 | +0.069 / +0.066 / +0.026 | 19.7 | 0.75 / 0.59 | -0.50 |  base scaled from 2025 |
| Monaco Grand Prix | 6 | 78.82 | -0.054 / -0.034 / -0.021 | 21.8 | 0.75 / 0.56 | -3.53 | negative net wear: SOFT, MEDIUM, HARD |
| Barcelona Grand Prix | 9 | 83.78 | +0.224 / +0.191 / +0.146 | 23.8 | 0.75 / 0.54 | 0.44 |  |
| Austrian Grand Prix | 11 | 73.61 | +0.050 / +0.057 / +0.038 | 21.3 | 0.75 / 0.58 | 0.62 |  |
| British Grand Prix | 8 | 96.07 | +0.081 / +0.078 / +0.105 | 21.3 | 0.75 / 0.55 | 0.25 |  |
| Belgian Grand Prix | 7 | 111.95 | +0.099 / +0.116 / +0.084 | 19.7 | 0.75 / 0.56 | 0.34 |  |
| Hungarian Grand Prix | 7 | 86.86 | +0.070 / +0.075 / +0.081 | 22.1 | 0.75 / 0.58 | -0.46 |  |
| Dutch Grand Prix | 5 | 77.93 | +0.050 / +0.080 / +0.050 | 19.6 | 0.75 / 0.58 | -0.93 |  |
| Italian Grand Prix | 9 | 87.89 | +0.047 / +0.011 / +0.003 | 25.3 | 0.75 / 0.62 | 0.24 |  |
| Spanish Grand Prix | 1 | 102.68 | +0.029 / +0.064 / -0.011 | 26.6 | 0.75 / 0.60 | -1.26 | negative net wear: HARD |
| Azerbaijan Grand Prix | 8 | 110.56 | -0.038 / -0.019 / +0.040 | 21.4 | 0.75 / 0.58 | -0.29 | negative net wear: SOFT, MEDIUM |
| Bahrain Grand Prix in Malaysia | 0 | – | – | – | – | – | No dry race at this circuit (2026 race was wet). Not simulated. |
| Singapore Grand Prix | 6 | 100.37 | +0.002 / -0.003 / +0.049 | 24.1 | 0.75 / 0.58 | -0.68 | negative net wear: MEDIUM |
| United States Grand Prix | 8 | 102.63 | +0.085 / +0.090 / +0.077 | 21.7 | 0.75 / 0.60 | 0.90 |  |
| Mexico City Grand Prix | 8 | 82.37 | +0.032 / +0.036 / +0.037 | 23.5 | 0.75 / 0.66 | 0.24 |  |
| Brazilian Grand Prix | 6 | 75.84 | +0.085 / +0.066 / +0.083 | 22.1 | 0.75 / 0.60 | -0.25 |  base scaled from 2025 |
| Las Vegas Grand Prix | 4 | 100.68 | -0.044 / -0.050 / +0.035 | 22.3 | 0.75 / 0.61 | 0.55 | negative net wear: SOFT, MEDIUM |
| Qatar Grand Prix | 4 | 90.09 | +0.074 / +0.046 / +0.025 | 27.0 | 0.75 / 0.58 | -0.24 |  base scaled from 2025 |
| Abu Dhabi Grand Prix | 8 | 91.57 | +0.083 / +0.090 / +0.066 | 22.7 | 0.75 / 0.57 | 0.92 |  base scaled from 2025 |

\* pooled value. Overtake difficulty = track intercept in the pass model (lower = harder; 0 = pooled average).

### Safety car, VSC, red flag

| Type | Deployments | Rate per dry race | Variance/mean | Between-track difference detected | Wet ratio (95% CI) | 2026 vs earlier (95% CI) | 2026 ratio applied |
|---|---|---|---|---|---|---|---|
| SC | 153 | 0.755 | 0.91 | **no**: every track gets the pooled rate | 1.29 (0.87–1.89) | 1.02 (0.62–1.70) | no |
| VSC | 121 | 0.591 | 1.03 | yes | 1.34 (0.88–2.06) | 2.13 (1.37–3.31) | yes |
| RED | 28 | 0.126 | 1.67 | yes | 1.64 (0.69–3.87) | 1.42 (0.49–4.12) | no |

Lap time under SC = 1.497 x clean lap (n=4,299), under VSC = 1.344 x (n=337). Pit stop cost vs cars staying out: under SC 0.62 x green loss (n=393), under VSC 0.73 x (n=290). Green-flag stops measured: 3,629.

### Retirements and starts

Retirement rate by season: 2018: 0.195 (82/420), 2019: 0.136 (57/419), 2020: 0.165 (56/339), 2021: 0.138 (58/420), 2022: 0.166 (73/439), 2023: 0.136 (59/435), 2024: 0.103 (49/476), 2025: 0.107 (51/476), 2026: 0.183 (83/453). 14% of retirements happen on lap 1. Wet races 0.160 vs dry 0.144. Cause (mechanical vs incident) is not modelled: Jolpica reports 241 retirements as plain 'Retired' (R4).

Lap-1 position change: empirical distribution per grid slot from 3,137 dry starts; per-track spread scaled by an EB-shrunk ratio (between-track SD of log spread = 0.28).

### Overtaking

71,434 close-following pairs (within 3.0 s), 4,042 passes. Pace advantage coefficient 1.94 ± 0.07 per s/lap; gap -4.47 ± 0.11 per s; interaction 0.65 ± 0.08. Track penalty chosen by 5-fold CV: 1. Era offsets: 2018-21 -0.41 ± 0.20, 2022-25 -0.37 ± 0.20, 2026 -0.31 ± 0.20.

Calibration (mean predicted vs observed pass rate by decile of prediction): 0.000/0.001, 0.000/0.001, 0.000/0.001, 0.000/0.001, 0.001/0.004, 0.004/0.005, 0.013/0.009, 0.033/0.026, 0.091/0.082, 0.424/0.436.

### Wet weather (pooled across all tracks; labelled pooled on the site)

23 races used wet tyres; 18 have a dry race at the same track to normalise against.

* Slick/inter crossover from when teams switch tyres: inter lap ratio 1.151 (95% CI 1.106–1.170; 12 races). Fitted from laps with both tyre types running: 1.136 (CI 0.997–1.377; 31 laps). The slope is not identified (W3).
* Inter/full-wet crossover: inter ratio 1.258 (CI 1.134–1.330; 28 laps, 5 races).
* Drying: inter ratio relaxes with rho = 0.925 per lap (CI 0.858–0.962) toward 1.121 (inters on a dried track). Rainfall flag effect: +0.0045 (CI -0.0036–+0.0134): **not distinguishable from zero**, so rain onset is replayed from the 18 observed wet-race trajectories (W4).
* Driver wet skill: 121 teammate pairs in 14 races; between-driver SD beyond dry skill = 0.65%. Per-driver values are heavily shrunk (see table above).

<!-- AUTO:END -->
