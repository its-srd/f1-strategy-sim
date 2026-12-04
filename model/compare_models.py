"""Paired race-by-race comparison of two forecast files on the backtest races.

The question: is model B (default: the blend) better than model A (default:
the simulator) on the same races, or could the difference be luck?

For every race both models are scored on the same drivers with the same
measures model/score_backtest.py uses (Brier score for win / podium / points,
log-loss of the whole position distribution). The difference B - A is taken
race by race, and the races are resampled with replacement 2,000 times
(a paired bootstrap). "Better in 93% of resamples" means that in 93% of those
re-drawn sets of races B scored better on average. Each season is shown on its
own and all together, so a season that disagrees cannot hide in a pooled
number. Also printed: how much each model backs the pole-sitter, and how often
the pole-sitter won, which is where most of the difference has come from.

    .venv/bin/python model/compare_models.py                       # blend vs simulator
    .venv/bin/python model/compare_models.py predictions.json predictions_ml.json

Writes data/backtest/model_comparison.json. Fixed seed, so the numbers repeat.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402
from score_backtest import OUT, actual  # noqa: E402

SEASONS = ("2024", "2025", "2026")
ROLE = {"2024": "tuning", "2025": "practice (two ML settings chosen here)", "2026": "exam (looked at before the ML settings were final)"}
N_BOOT = 2000


def per_race(file_a: str, file_b: str) -> pd.DataFrame:
    _, res, _ = C.load()
    rows = []
    for d in sorted(OUT.glob("20*_*")):
        if not d.name.startswith(SEASONS) or not (d / file_a).exists() or not (d / file_b).exists():
            continue
        key = json.loads((d / "race.json").read_text())["key"]
        act = actual(res[res.RaceKey == key])
        pa = pd.DataFrame(json.loads((d / file_a).read_text())["drivers"]).set_index("driver")
        pb = pd.DataFrame(json.loads((d / file_b).read_text())["drivers"]).set_index("driver")
        drv = [x for x in pa.index if x in pb.index and x in act.index]
        n = len(pa)
        row = {"race": d.name, "season": d.name[:4]}
        for tag, p in (("a", pa), ("b", pb)):
            for o in ("win", "podium", "points"):
                y = act.loc[drv, o].astype(float).values
                row[f"{tag}_{o}"] = float(((p.loc[drv, o].values - y) ** 2).sum())
            ll = []
            for x in drv:
                pos = n + 1 if act.loc[x, "dnf"] else int(act.loc[x, "Position"])
                ll.append(-np.log(max(p.loc[x, "pos_hist"][min(pos, n + 1) - 1], 1e-4)))
            row[f"{tag}_pos_ll"] = float(np.mean(ll))
        pole = act["grid"].idxmin()
        row.update(pole_won=bool(act.loc[pole, "win"]), a_pole=float(pa.loc[pole, "win"]) if pole in pa.index else np.nan,
                   b_pole=float(pb.loc[pole, "win"]) if pole in pb.index else np.nan)
        rows.append(row)
    return pd.DataFrame(rows)


def paired(df: pd.DataFrame, rng) -> dict:
    out = {"n_races": len(df)}
    idx = rng.integers(0, len(df), (N_BOOT, len(df)))
    for m in ("win", "podium", "points", "pos_ll"):
        diff = (df[f"a_{m}"] - df[f"b_{m}"]).values      # positive = B (lower score) is better
        boot = diff[idx].mean(axis=1)
        out[m] = {"mean_gain": float(diff.mean()), "share_b_better": float((boot > 0).mean()),
                  "ci95": [float(np.quantile(boot, 0.025)), float(np.quantile(boot, 0.975))]}
    out["pole"] = {"a_win_prob": float(df.a_pole.mean()), "b_win_prob": float(df.b_pole.mean()), "pole_won": float(df.pole_won.mean())}
    return out


def main(file_a="predictions.json", file_b="predictions_blend.json"):
    df = per_race(file_a, file_b)
    rng = np.random.default_rng(2026)
    groups = [(s, df[df.season == s]) for s in SEASONS] + [("all", df)]
    result = {"a": file_a, "b": file_b, "n_boot": N_BOOT, "groups": {}}
    print(f"B = {file_b}  vs  A = {file_a}: share of {N_BOOT} race resamples where B is better")
    print(f"{'races':<6} {'n':>3} {'win':>6} {'podium':>7} {'points':>7} {'pos_ll':>7}   pole win chance A / B / actual")
    for name, g in groups:
        if g.empty:
            continue
        r = paired(g, rng)
        result["groups"][name] = r
        p = r["pole"]
        print(f"{name:<6} {r['n_races']:>3} " + " ".join(f"{r[m]['share_b_better']:>6.0%}" for m in ("win", "podium", "points", "pos_ll"))
              + f"   {p['a_win_prob']:.0%} / {p['b_win_prob']:.0%} / {p['pole_won']:.0%}"
              + (f"   ({ROLE[name]})" if name in ROLE else ""))
    (OUT / "model_comparison.json").write_text(json.dumps(result, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:3])
