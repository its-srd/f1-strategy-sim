# Live track record

Forecasts saved automatically **before** each race, from the official starting grid, by models that had not seen the race. Each forecast is scored once the result is published, and never changed afterwards. Unlike the backtest, this cannot be tuned after the fact.

Three forecasts per race: the **simulator** (the race engine behind this site), the **ML challenger** (a ranking model learned from past results, `model/ml_challenger.py`), and the **blend**, the average of the two. The challenger and blend start with the 2026 Qatar Grand Prix.

| Race | Model | Saved (UTC) | Favourite | Winner | Forecast for the winner | Winner score | Position score | Win / podium / points vs grid | Order match |
|---|---|---|---|---|---|---|---|---|---|
| Qatar Grand Prix 2026 | Simulator | 2026-11-29T05:52 | RUS 41% | ANT | 35% | 1.06 | 1.96 | +31% / -10% / +11% | 0.88 |
| Qatar Grand Prix 2026 | ML challenger | 2026-11-29T06:59 | RUS 34% | ANT | 22% | 1.53 | 2.11 | +14% / -63% / +2% | 0.87 |
| Qatar Grand Prix 2026 | Blend | 2026-11-29T06:59 | RUS 38% | ANT | 28% | 1.27 | 2.00 | +23% / -30% / +8% | 0.87 |

**So far** (positive = better than the grid baseline):

- **Simulator:** 1 race(s) scored; favourite won 0 of 1; win / podium / points vs grid baseline: +31% / -10% / +11%. Winner score 1.06, position score 1.96 (summed; lower = better).
- **ML challenger:** 1 race(s) scored; favourite won 0 of 1; win / podium / points vs grid baseline: +14% / -63% / +2%. Winner score 1.53, position score 2.11 (summed; lower = better).
- **Blend:** 1 race(s) scored; favourite won 0 of 1; win / podium / points vs grid baseline: +23% / -30% / +8%. Winner score 1.27, position score 2.00 (summed; lower = better).

**The test, fixed in advance** (ML4 in docs/assumptions.md): the blend counts as better than the simulator only if it has the lower winner score *and* the lower position score over the live races, with a paired race resample above 95%, judged after at least 10 races. Until then this is information, not a verdict. Winner score = −log of the chance given to the winner; position score = average −log of the chance given to the place each driver finished (lower = better).

