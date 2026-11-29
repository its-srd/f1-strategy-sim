# Live track record

Forecasts saved automatically **before** each race, from the official starting grid, by models that had not seen the race. Each forecast is scored once the result is published, and never changed afterwards. Unlike the backtest, this cannot be tuned after the fact.

Three forecasts per race: the **simulator** (the race engine behind this site), the **ML challenger** (a ranking model learned from past results, `model/ml_challenger.py`), and the **blend**, the average of the two. The challenger and blend start with the 2026 Qatar Grand Prix.

| Race | Model | Saved (UTC) | Favourite | Winner | Forecast for the winner | Win / podium / points vs grid | Order match |
|---|---|---|---|---|---|---|---|
| Qatar Grand Prix 2026 | Simulator | 2026-11-29T05:52 | RUS 41% | pending | – | – | – |
| Qatar Grand Prix 2026 | ML challenger | 2026-11-29T06:59 | RUS 34% | pending | – | – | – |
| Qatar Grand Prix 2026 | Blend | 2026-11-29T06:59 | RUS 38% | pending | – | – | – |

