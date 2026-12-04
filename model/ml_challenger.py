"""ML challenger: a learned ranking model that sits next to the simulator.

The simulator builds a race from fitted parts (tyres, pace, overtaking,
safety cars). This model skips the physics and learns the finishing order
directly from about 3,900 past driver-races, using only what is known
before the race:

* this race:  grid slot, dry qualifying gap to pole (%)
* form:       team race pace and driver-vs-teammate pace from earlier races
              (exponentially weighted, season changes discounted, regulation
              resets 2022 and 2026 start from scratch)
* reliability: team and driver retirement rates from earlier races
* track:      how much this circuit has shuffled grid order in earlier years

Two parts:
1. Retirement: logistic regression, P(driver does not finish).
2. Order of the finishers: Plackett-Luce ranking model. Each driver has a
   strength u = features . beta; the winner is drawn with probability
   exp(u_i) / sum exp(u_j), then second from the rest, and so on. beta is
   fitted by maximum likelihood with a small L2 penalty.

Forecasts are Monte Carlo draws (retirements, then a Gumbel-max ordering),
written as predictions_ml.json next to the simulator's predictions.json in
each backtest race folder, in the same format, so model/score_backtest.py
scores both on identical races. A 50/50 blend is written as
predictions_blend.json.

Walk-forward: every race is predicted by a model trained only on races
before it, with every feature (including overall averages) built from
earlier races only. The form half-life was chosen on the 2024 tuning races,
the top-3 fit and the 1.25 sharpening on the 2025 practice races, so only
the 2026 exam is scored with settings it played no part in choosing.

    .venv/bin/python model/ml_challenger.py          # predict + score all splits
    .venv/bin/python model/ml_challenger.py tune     # settings search on 2024 only
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402
import score_backtest as SB  # noqa: E402

BT = C.ROOT / "data" / "backtest"
RESETS = {2022, 2026}           # regulation changes: car form starts again
N_SIMS = 10000

DEFAULTS = {
    "team_hl": 3.0,        # half-life of team pace form, in races (chosen on 2024: 3 > 6 > 12)
    "season_w": 0.5,       # weight of last season's races at the start of a new one
    "team_prior": 2.0,     # pseudo-races of "average" pace (0) the form is shrunk toward
    "drv_hl": 25.0,        # half-life of driver-vs-teammate pace
    "drv_prior": 5.0,
    "l2": 1.0,             # ridge penalty on the ranking weights
    "top_k": 3,            # fit only the first k places of each race (chosen on 2025: 3 beats None/10/5/1)
    "sharp": 1.25,         # multiplier on the fitted strengths at forecast time (chosen on 2025)
}

PL_FEATURES = ["neg_log_grid", "neg_log_grid_x_shuffle", "qgap", "qgap_missing", "team_form", "drv_form",
               "pit_lane"]
DNF_FEATURES = ["const", "team_dnf", "drv_dnf", "track_dnf", "log_grid"]


# ------------------------------------------------------------------ data
def load_tables():
    res = pd.read_csv(C.PROC / "results.csv", dtype={"ClassifiedPosition": str})
    races = pd.read_csv(C.PROC / "races.csv")
    for d in (res, races):
        d["RaceKey"] = d["Year"].astype(str) + "_" + d["Round"].astype(str).str.zfill(2)
    pace = pd.read_csv(C.PROC / "fits" / "driver_race_pace.csv")
    quali = C.load_quali(res)
    return res, races.sort_values(["Year", "Round"]).reset_index(drop=True), pace, quali


def ew_form(seq: list[tuple[int, int, float]], at: tuple[int, int], order: dict, hl: float, season_w: float,
            prior: float, reset: bool = True, mean: float = 0.0) -> float:
    """Exponentially weighted mean of earlier values, shrunk toward `mean`.

    seq: (year, race_index, value) for one team or driver, any order.
    Weight = 0.5 ** (races ago / hl), times season_w for each season change,
    and 0 across a regulation reset (if reset)."""
    year, idx = at
    num, den = prior * mean, prior
    for y, i, v in seq:
        if i >= idx or not np.isfinite(v):
            continue
        if reset and any(year >= r > y for r in RESETS):
            continue
        w = 0.5 ** ((idx - i) / hl) * season_w ** (year - y)
        num += w * v
        den += w
    return num / den


def build_features(res, races, pace, quali, p=DEFAULTS) -> pd.DataFrame:
    order = {k: i for i, k in enumerate(races["RaceKey"])}
    starters = res[~res["Status"].isin(SB.NOT_RACED)].copy()
    starters["race_idx"] = starters["RaceKey"].map(order)
    starters = starters.dropna(subset=["race_idx"])
    starters["race_idx"] = starters["race_idx"].astype(int)
    a = pd.concat([SB.actual(g).reset_index().assign(RaceKey=k) for k, g in starters.groupby("RaceKey")])
    starters = starters.merge(a[["RaceKey", "DriverId", "win", "podium", "points", "dnf", "grid"]],
                              on=["RaceKey", "DriverId"])

    # Pace per race: team = mean of its drivers; driver = gap to teammate.
    pc = pace.merge(starters[["RaceKey", "DriverId", "race_idx"]], on=["RaceKey", "DriverId"])
    pc["team_mean"] = pc.groupby(["RaceKey", "TeamId"])["delta_pct"].transform("mean")
    pc["n_team"] = pc.groupby(["RaceKey", "TeamId"])["delta_pct"].transform("size")
    pc["vs_mate"] = np.where(pc["n_team"] == 2, pc["delta_pct"] - pc["team_mean"], np.nan)
    team_seq = {t: list(zip(g["Year"], g["race_idx"], g["team_mean"]))
                for t, g in pc.drop_duplicates(["RaceKey", "TeamId"]).groupby("TeamId")}
    drv_seq = {d: list(zip(g["Year"], g["race_idx"], g["vs_mate"])) for d, g in pc.groupby("DriverId")}
    team_dnf = {t: list(zip(g["Year"], g["race_idx"], g["dnf"].astype(float)))
                for t, g in starters.groupby("TeamId")}
    drv_dnf = {d: list(zip(g["Year"], g["race_idx"], g["dnf"].astype(float))) for d, g in starters.groupby("DriverId")}

    # Track shuffle: earlier races' grid-to-finish rank correlation (finishers).
    rho = {}
    for k, g in starters[~starters["dnf"]].groupby("RaceKey"):
        if len(g) >= 8:
            rho[k] = g["grid"].rank().corr(g["Position"].rank())
    races = races.assign(rho=races["RaceKey"].map(rho), idx=range(len(races)))
    dnf_rate = starters.groupby("RaceKey")["dnf"].mean()
    races["dnf_rate"] = races["RaceKey"].map(dnf_rate)

    q = quali[~quali["Wet"].astype(bool)][["RaceKey", "DriverId", "GapPct"]]
    starters = starters.merge(q, on=["RaceKey", "DriverId"], how="left")

    rows = []
    for k, g in starters.groupby("RaceKey"):
        r = races.loc[races.RaceKey == k].iloc[0]
        prev = races[(races.CircuitId == r.CircuitId) & (races.idx < r.idx)]
        prev_all = races[races.idx < r.idx]
        # Overall means from earlier races only (no future race may shape a
        # forecast); the constants are used only before any race is known.
        glob_rho = prev_all["rho"].mean() if prev_all["rho"].notna().any() else 0.5
        tdnf_all = prev_all["dnf_rate"].mean() if prev_all["dnf_rate"].notna().any() else 0.15
        # Shrink the circuit's history toward the overall mean (3 pseudo-races).
        trho = (prev["rho"].sum() + 3 * glob_rho) / (prev["rho"].notna().sum() + 3)
        tdnf = (prev["dnf_rate"].sum() + 3 * tdnf_all) / (prev["dnf_rate"].notna().sum() + 3)
        n = len(g)
        gap = g["GapPct"].where(g["GapPct"] < 5.0)        # crashes / no time set: treated as missing
        for (_, d), gp in zip(g.iterrows(), gap):
            at = (int(r.Year), int(r.idx))
            rows.append({
                "RaceKey": k, "Year": int(r.Year), "race_idx": int(r.idx), "DriverId": d.DriverId, "TeamId": d.TeamId,
                "n": n, "grid": int(min(d.grid, n)), "pit_lane": float(d.GridPosition == 0),
                "qgap_raw": gp, "track_rho": trho, "glob_rho": glob_rho, "track_dnf": tdnf,
                "team_form": ew_form(team_seq.get(d.TeamId, []), at, order, p["team_hl"], p["season_w"], p["team_prior"]),
                "drv_form": ew_form(drv_seq.get(d.DriverId, []), at, order, p["drv_hl"], 1.0, p["drv_prior"], reset=False),
                "team_dnf": ew_form(team_dnf.get(d.TeamId, []), at, order, 10, 0.7, 3, mean=tdnf_all),
                "drv_dnf": ew_form(drv_dnf.get(d.DriverId, []), at, order, 30, 1.0, 5, reset=False, mean=tdnf_all),
                "Position": d.Position, "win": d.win, "podium": d.podium, "points": d.points, "dnf": d.dnf,
            })
    f = pd.DataFrame(rows)
    f["neg_log_grid"] = -np.log(f["grid"])
    f["log_grid"] = np.log(f["grid"])
    f["shuffle"] = 1 - f["track_rho"]
    # Centred on the average shuffle known before the race, not on the
    # whole table's mean (which would include later races).
    f["neg_log_grid_x_shuffle"] = f["neg_log_grid"] * (f["shuffle"] - (1 - f["glob_rho"]))
    f["qgap_missing"] = f["qgap_raw"].isna().astype(float)
    med = f.groupby("RaceKey")["qgap_raw"].transform("median")
    f["qgap"] = -f["qgap_raw"].fillna(med * 1.5).fillna(0.0)   # faster = larger; missing = slower than median; wet session = no signal
    f["const"] = 1.0
    return f


# ------------------------------------------------------------------ models
def _pl_data(f: pd.DataFrame):
    out = []
    for _, g in f[~f["dnf"]].groupby("RaceKey"):
        g = g.sort_values("Position")
        if len(g) >= 2:
            out.append(g[PL_FEATURES].to_numpy(float))
    return out


def fit_pl(f: pd.DataFrame, l2: float, mu: np.ndarray, sd: np.ndarray, top_k: int | None = None) -> np.ndarray:
    """Plackett-Luce maximum likelihood. With top_k, only the choices of the
    first k places count (a "top-k" ranking likelihood): the midfield order,
    which is noisy, then no longer flattens the gaps at the front."""
    data = [(x - mu) / sd for x in _pl_data(f)]

    def nll(beta):
        ll, grad = 0.0, np.zeros_like(beta)
        for x in data:
            u = x @ beta
            # log-sum-exp over "this driver and everyone behind": reverse cumulative
            m = u.max()
            e = np.exp(u - m)
            tail = np.cumsum(e[::-1])[::-1]
            k = len(u) if top_k is None else min(top_k, len(u))
            ll += np.sum((u - (m + np.log(tail)))[:k])
            ex = np.cumsum((e[:, None] * x)[::-1], axis=0)[::-1] / tail[:, None]
            grad += (x - ex)[:k].sum(0)
        return -ll + l2 * beta @ beta, -grad + 2 * l2 * beta

    return minimize(nll, np.zeros(len(PL_FEATURES)), jac=True, method="L-BFGS-B").x


def fit_dnf(f: pd.DataFrame, l2: float = 1.0) -> np.ndarray:
    x, y = f[DNF_FEATURES].to_numpy(float), f["dnf"].to_numpy(float)

    def nll(b):
        z = x @ b
        p = 1 / (1 + np.exp(-z))
        ll = np.sum(y * z - np.logaddexp(0, z))
        pen = l2 * b[1:] @ b[1:]
        return -ll + pen, -(x.T @ (y - p)) + 2 * l2 * np.r_[0, b[1:]]

    return minimize(nll, np.zeros(len(DNF_FEATURES)), jac=True, method="L-BFGS-B").x


def simulate(u: np.ndarray, p_dnf: np.ndarray, rng, n_sims=N_SIMS) -> np.ndarray:
    """Position histogram per driver (n+1 bins; the last is 'did not finish')."""
    n = len(u)
    hist = np.zeros((n, n + 1))
    out = rng.random((n_sims, n)) < p_dnf
    g = u + rng.gumbel(size=(n_sims, n))
    g[out] = -np.inf
    order = np.argsort(-g, axis=1)
    pos = np.empty_like(order)
    rows = np.arange(n_sims)[:, None]
    pos[rows, order] = np.arange(n)
    pos = np.where(out, n, pos)          # retired -> last bin
    for i in range(n):
        hist[i] = np.bincount(pos[:, i], minlength=n + 1)[: n + 1]
    return hist / n_sims


def predict_race(f: pd.DataFrame, key: str, sim_pred: dict, p=DEFAULTS, rng=None):
    rng = rng or np.random.default_rng(0)
    idx = f.loc[f.RaceKey == key, "race_idx"].iloc[0]
    train = f[f.race_idx < idx]
    mu = train[PL_FEATURES].mean().to_numpy()
    sd = train[PL_FEATURES].std().replace(0, 1).to_numpy()
    beta = fit_pl(train, p["l2"], mu, sd, p.get("top_k"))
    bd = fit_dnf(train)
    # Same drivers and grid as the simulator's forecast for this race.
    race = f[f.RaceKey == key].set_index("DriverId")
    drivers = [d for d in (x["driver"] for x in sim_pred["drivers"]) if d in race.index]
    race = race.loc[drivers]
    u = p.get("sharp", 1.0) * (((race[PL_FEATURES].to_numpy(float) - mu) / sd) @ beta)
    pd_ = 1 / (1 + np.exp(-(race[DNF_FEATURES].to_numpy(float) @ bd)))
    hist = simulate(u, pd_, rng)
    n = len(drivers)
    sim_by = {x["driver"]: x for x in sim_pred["drivers"]}
    out = []
    for i, d in enumerate(drivers):
        h = hist[i]
        out.append({"driver": d, "team": race.loc[d, "TeamId"], "grid": int(race.loc[d, "grid"]),
                    "win": float(h[0]), "podium": float(h[:3].sum()), "points": float(h[:10].sum()),
                    "dnf": float(h[n]), "pace": sim_by[d].get("pace"), "pos_hist": h.tolist()})
    return {"key": key, "sims": N_SIMS, "drivers": out, "beta": dict(zip(PL_FEATURES, (beta / sd).tolist())),
            "diag": _diag(hist, race["grid"].to_numpy())}


def _diag(hist, grid):
    """Expected grid-to-finish rank correlation is not cheap from a histogram;
    report the mean absolute places moved implied by the distributions."""
    n = len(grid)
    pos = np.arange(1, n + 1)
    fin = hist[:, :n] / np.maximum(hist[:, :n].sum(1, keepdims=True), 1e-9)
    return {"mean_places_moved": float(np.mean([(fin[i] * np.abs(pos - grid[i])).sum() for i in range(n)]))}


def blend(a: dict, b: dict, w: float = 0.5) -> dict:
    """Average two forecasts of the same field. Both must cover exactly the
    same drivers with position histograms of the same length, or the
    retirement bin (the last) would not line up."""
    bb = {x["driver"]: x for x in b["drivers"]}
    da, db = {x["driver"] for x in a["drivers"]}, set(bb)
    if da != db:
        raise ValueError(f"{a.get('key')}: models cover different drivers: only first {sorted(da - db)}, "
                         f"only second {sorted(db - da)}")
    out = []
    for x in a["drivers"]:
        y = bb[x["driver"]]
        if len(x["pos_hist"]) != len(y["pos_hist"]):
            raise ValueError(f"{a.get('key')}: position histograms differ in length for {x['driver']}")
        h =(w * np.array(x["pos_hist"]) + (1 - w) * np.array(y["pos_hist"])).tolist()
        out.append({**x, **{k: w * x[k] + (1 - w) * y[k] for k in ("win", "podium", "points", "dnf")}, "pos_hist": h})
    return {"key": a["key"], "drivers": out, "diag": {}}


# ------------------------------------------------------------------ run
def backtest_keys(prefixes):
    return [d.name for d in sorted(BT.glob("20*_*")) if d.name.startswith(prefixes) and (d / "predictions.json").exists()]


def run(prefixes, p=DEFAULTS, write=True, quiet=False):
    res, races, pace, quali = load_tables()
    f = build_features(res, races, pace, quali, p)
    for key in backtest_keys(prefixes):
        sim = json.loads((BT / key / "predictions.json").read_text())
        ml = predict_race(f, key, sim, p)
        if write:
            (BT / key / "predictions_ml.json").write_text(json.dumps(C._clean(ml)))
            (BT / key / "predictions_blend.json").write_text(json.dumps(C._clean(blend(ml, sim))))
        if not quiet:
            fav = max(ml["drivers"], key=lambda d: d["win"])
            print(f"{key}: favourite {fav['driver']} {fav['win']:.0%}")
    return f


def summary(tag, years, pred_file):
    import contextlib
    import io
    with contextlib.redirect_stdout(io.StringIO()):
        s = SB.score(years=years, tag=tag, pred_file=pred_file)
    m = s["metrics"]
    return {"win": m["win"]["skill_vs_grid"], "podium": m["podium"]["skill_vs_grid"], "points": m["points"]["skill_vs_grid"],
            "dnf": m["dnf"]["skill_vs_grid"], "rank": m["rank_corr"]["model"], "rank_grid": m["rank_corr"]["grid"],
            "pos_ll": m["position_logloss"], "win_ci": m["win"]["skill_ci95"], "fav_won": s["favourite_won"]}


def forecast_live(key: str):
    """Pre-race ML and blend forecasts for a coming race, from the
    simulator's saved forecast (data/forecasts/<key>.json: same official grid)
    and Jolpica-F1 qualifying times. Saved as <key>_ml.json and
    <key>_blend.json; weekend.py's live record only reads <key>.json."""
    from datetime import datetime, timezone
    import requests
    fc_dir = C.ROOT / "data" / "forecasts"
    sim_fc = json.loads((fc_dir / f"{key}.json").read_text())
    year, rnd = sim_fc["year"], sim_fc["round"]
    res, races, pace, quali = load_tables()
    if key in set(res.RaceKey):
        raise SystemExit(f"{key} already has a result: no genuine forecast possible")
    q = requests.get(f"https://api.jolpi.ca/ergast/f1/{year}/{rnd}/qualifying.json", timeout=60).json()
    qr = q["MRData"]["RaceTable"]["Races"][0]["QualifyingResults"]

    def secs(t):
        if not t:
            return None
        m, _, s = t.rpartition(":")
        return (int(m) * 60 if m else 0) + float(s)

    best = {x["Driver"]["driverId"]: min([s for s in (secs(x.get(k)) for k in ("Q1", "Q2", "Q3")) if s] or [np.nan])
            for x in qr}
    pole = np.nanmin(list(best.values()))
    wet = bool(sim_fc.get("wet_qualifying"))
    quali = pd.concat([quali, pd.DataFrame([{"RaceKey": key, "DriverId": d, "GapPct": 100 * (t / pole - 1), "Wet": wet}
                                            for d, t in best.items() if np.isfinite(t)])], ignore_index=True)
    # The coming race as placeholder rows: grid known, outcome unknown. Only
    # races before it are used to fit, so the placeholder outcome is never seen.
    pseudo = pd.DataFrame([{"Year": year, "Round": rnd, "RaceKey": key, "DriverId": d["driver_id"], "TeamId": d["team_id"],
                            "Abbreviation": d["code"], "GridPosition": d["grid"], "Position": np.nan,
                            "ClassifiedPosition": "", "Status": "Finished"} for d in sim_fc["drivers"]])
    res = pd.concat([res, pseudo], ignore_index=True)
    races = pd.concat([races, pd.DataFrame([{"Year": year, "Round": rnd, "RaceKey": key, "CircuitId": sim_fc["track"]}])],
                      ignore_index=True)
    f = build_features(res, races, pace, quali)
    sim_pred = {"drivers": [{**d, "driver": d["driver_id"]} for d in sim_fc["drivers"]]}
    ml = predict_race(f, key, sim_pred)
    bl = blend(ml, sim_pred)
    now = datetime.now(timezone.utc).isoformat()
    meta = {k: sim_fc[k] for k in ("race", "key", "year", "round", "track", "race_start_utc")}
    code = {d["driver_id"]: d["code"] for d in sim_fc["drivers"]}
    for name, pred in (("ml", ml), ("blend", bl)):
        points = [25, 18, 15, 12, 10, 8, 6, 4, 2, 1]
        drivers = [{**{k: v for k, v in d.items() if k not in ("pace", "driver", "team")},
                    "code": code[d["driver"]], "driver_id": d["driver"], "team_id": d.get("team"),
                    "exp_pos": float(np.dot(np.arange(1, len(d["pos_hist"]) + 1), d["pos_hist"])),
                    "exp_points": float(np.dot(points, d["pos_hist"][:10]))} for d in pred["drivers"]]
        (fc_dir / f"{key}_{name}.json").write_text(json.dumps(C._clean({
            **meta, "model": "ML challenger (model/ml_challenger.py)" if name == "ml" else "50/50 blend of simulator and ML challenger",
            "created_utc": now, "drivers": drivers, **({"beta": ml["beta"]} if name == "ml" else {})}), indent=1))
        top = sorted(drivers, key=lambda d: -d["win"])[:4]
        print(f"{name:>5}: " + ", ".join(f"{d['code']} {d['win']:.0%}" for d in top))


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"
    if mode == "forecast":
        forecast_live(sys.argv[2])
        sys.exit(0)
    if mode == "tune":
        print("settings search on the 2024 tuning races only")
        for hl in (3.0, 6.0, 12.0):
            for l2 in (0.3, 3.0):
                p = {**DEFAULTS, "team_hl": hl, "l2": l2}
                run(("2024",), p, quiet=True)
                s = summary(f"ml_tune_hl{hl}_l2{l2}", ("2024",), "predictions_ml.json")
                print(f"team_hl {hl:>4} l2 {l2:>3}: win {s['win']:+.1%} podium {s['podium']:+.1%} "
                      f"points {s['points']:+.1%} rank {s['rank']:.3f} pos_ll {s['pos_ll']:.3f}")
        sys.exit(0)
    run(("2024", "2025", "2026"))
    rows = []
    for split, years in (("tune", ("2024",)), ("dev", ("2025",)), ("holdout", ("2026",))):
        for name, pf in (("simulator", "predictions.json"), ("ml", "predictions_ml.json"), ("blend", "predictions_blend.json")):
            tag = f"{name}_{split}" if name != "simulator" else f"cmp_sim_{split}"
            s = summary(tag, years, pf)
            rows.append({"split": split, "model": name, **{k: v for k, v in s.items() if k != "win_ci"},
                         "win_ci": f"[{s['win_ci'][0]:+.0%}, {s['win_ci'][1]:+.0%}]"})
    t = pd.DataFrame(rows)
    pd.set_option("display.width", 200)
    print(t.to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    (BT / "ml_comparison.json").write_text(json.dumps(C._clean(rows), indent=1))
