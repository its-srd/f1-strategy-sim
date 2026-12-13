"""Race-weekend automation: forecast, score, retrain. Safe to run any time;
it only does what is due.

1. Score: every saved forecast whose race result is now published is
   compared with what happened (and with the grid-only baseline).
2. Retrain: if a race has finished that the model has not learned from yet,
   run scripts/update.sh (new race + qualifying, refit, rebuild the site).
3. Forecast: for the next race, once the OFFICIAL starting grid (penalties
   applied, from OpenF1) is published and before the race starts, simulate it
   with the current model and save the forecast untouched in data/forecasts/.
   The qualifying order alone is never used: penalties may still change it.
   Right after, the ML challenger (model/ml_challenger.py) forecasts the same
   grid, and the 50/50 blend of the two is saved too (<key>_ml.json,
   <key>_blend.json). All three are scored after the race.
4. Rewrite docs/live_record.md (shown on the site's Track record tab).
5. Publish: if anything changed, commit the results (fitted parameters,
   forecasts, docs) to the GitHub repository and republish the website
   (scripts/publish_site.sh). Set F1SIM_PUBLISH=0 to skip this step.

    .venv/bin/python scripts/weekend.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "model"))
import score_backtest as SB  # noqa: E402  (actual(), grid_baseline())

PARAMS = ROOT / "data" / "params"
FORECASTS = ROOT / "data" / "forecasts"
JOLPICA = "https://api.jolpi.ca/ergast/f1"
OPENF1 = "https://api.openf1.org/v1"
NODE = Path.home() / ".local" / "node" / "bin" / "node"
HTTP = requests.Session()
HTTP.headers["User-Agent"] = "f1-strategy-sim (personal research)"


def get(url: str):
    r = HTTP.get(url, timeout=60)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.json()


def load(name: str):
    return json.loads((PARAMS / name).read_text())


def current_season(target: int, now: datetime) -> int:
    """The season to forecast: this calendar year once its schedule is out
    (fetched here if the race export has not run yet), else the model's."""
    if now.year <= target:
        return target
    cache = ROOT / "data" / "raw" / str(now.year) / "_jolpica_season.json"
    if not cache.exists():
        sys.path.insert(0, str(ROOT / "scripts"))
        try:
            from export_races import jolpica_season
            jolpica_season(now.year)
        except Exception as exc:                      # schedule not published yet
            print(f"  no {now.year} schedule yet ({exc.__class__.__name__})")
            return target
    races = json.loads(cache.read_text()).get("races", {})
    return now.year if races else target


def season_races(year: int) -> list[dict]:
    races = json.loads((ROOT / "data" / "raw" / str(year) / "_jolpica_season.json").read_text())["races"]
    out = []
    for rnd, r in sorted(races.items(), key=lambda kv: int(kv[0])):
        start = datetime.fromisoformat(f"{r['date']}T{r.get('time', '12:00:00Z').replace('Z', '')}").replace(tzinfo=timezone.utc)
        out.append({"year": year, "round": int(rnd), "key": f"{year}_{int(rnd):02d}", "name": r["raceName"],
                    "circuit": r["Circuit"]["circuitId"], "start": start})
    return out


# ------------------------------------------------------------------ forecast
def official_grid(race: dict):
    """OpenF1 starting grid (penalties applied) for the race weekend's
    qualifying session and whether that session was wet, or None if the grid
    is not published yet."""
    d = race["start"].date()
    sessions = get(f"{OPENF1}/sessions?session_name=Qualifying"
                   f"&date_start%3E={d - timedelta(days=4)}&date_start%3C={d + timedelta(days=1)}")
    if not sessions:
        return None
    key = sessions[0]["session_key"]
    grid = get(f"{OPENF1}/starting_grid?session_key={key}")
    if not grid:
        return None
    # Same rule as scripts/export_quali.py: a session where any car ran
    # intermediates or wets is wet, and its gaps are not a pace signal (I4).
    stints = get(f"{OPENF1}/stints?session_key={key}") or []
    wet = any(s.get("compound") in ("INTERMEDIATE", "WET") for s in stints)
    return grid, wet


def weekend_wear(races: list[dict], now: datetime) -> str | None:
    """Before the coming race: add this weekend's long runs to the track's
    tyre wear (model/practice_wear.py). Practice 2 on a normal weekend,
    Practice 1 and then the Sprint on a sprint weekend, from the data
    source's current files; re-run when another session becomes available.
    The next refit after the race replaces it with the race's own data."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import practice_wear as PW
    from export_races import RAW_DIR, TI_RAW, build_laps
    from urllib.parse import quote
    upcoming = [r for r in races if r["start"] > now and r["start"] - now < timedelta(days=4)]
    if not upcoming:
        return None
    race = upcoming[0]
    tracks = load("tracks.json")
    t = tracks.get(race["circuit"])
    if not t or not t.get("pace"):
        return f"{race['name']}: no dry-race parameters, weekend wear skipped"
    done = next((v["weekend"] for k, v in t["pace"].items() if k.startswith("slope_") and (v.get("weekend") or {}).get("race_key") == race["key"]), None)
    stem = RAW_DIR / str(race["year"]) / f"{race['key']}_{race['circuit']}"
    ev = {"year": race["year"], "round": race["round"], "event": race["name"], "circuit_id": race["circuit"], "location": ""}
    got = {}
    for session, tag in (("Practice 2", "fp2"), ("Practice 1", "fp1"), ("Sprint", "sprint")):
        f = Path(f"{stem}_{tag}.csv")
        if not f.exists():
            try:
                r = requests.get(TI_RAW.format(year=race["year"], ref="main",
                                               path=f"{quote(race['name'])}/{quote(session)}/session_laptimes.json"), timeout=60)
            except requests.RequestException:
                continue
            if r.status_code != 200:
                continue
            laps = build_laps(r.json(), ev)
            f.parent.mkdir(parents=True, exist_ok=True)
            laps.to_csv(f, index=False)
        got[tag] = pd.read_csv(f)
    use = ["fp2"] if "fp2" in got else [s for s in ("fp1", "sprint") if s in got]
    if not use or (done and sorted(done.get("sessions", [])) == sorted(use)):
        return None
    laps = pd.concat([PW.long_run_laps(got[s].assign(Stint=got[s]["Stint"].astype(str) + f"_{s}")) for s in use])
    est = PW.fit_weekend(laps) if len(laps) else {}
    if not est:
        return f"{race['name']}: no dry long runs long enough to measure wear ({', '.join(use)})"
    changed = PW.apply_weekend(t, race["key"], lambda y, rd: (y, rd) < (race["year"], race["round"]), est=est, sessions=use)
    if not changed:
        return None
    import common as C
    (PARAMS / "tracks.json").write_text(json.dumps(C._clean(tracks)))
    return f"{race['name']}: wear updated from {', '.join(use)} long runs (" + \
        ", ".join(f"{c[0]} {a:.3f}->{b:.3f}%/lap" for c, (a, b) in changed.items()) + ")"


def build_grid(race: dict) -> dict | None:
    og = official_grid(race)
    if not og:
        return None
    sg, wet_quali = og
    qj = get(f"{JOLPICA}/{race['year']}/{race['round']}/qualifying.json")
    quali = (qj or {}).get("MRData", {}).get("RaceTable", {}).get("Races", [{}])
    quali = quali[0].get("QualifyingResults", []) if quali else []
    drivers, grid_now = load("drivers.json"), load("grid_2026.json")["grid"]
    code_to_id = {}
    for did, d in sorted(drivers.items(), key=lambda kv: kv[1]["last_season"]):
        code_to_id[d["code"]] = did
    # The current grid decides first: two drivers can share a code across
    # seasons, and the one racing now is the one meant.
    for g in grid_now:
        code_to_id[g["code"]] = g["driver_id"]
    number_to_code = {int(g["number"]): g["code"] for g in grid_now if g["number"]}
    best, qpos = {}, {}
    for q in quali:
        number_to_code[int(q["number"])] = q["Driver"]["code"]
        times = [SB_to_s(q.get(k)) for k in ("Q1", "Q2", "Q3")]
        times = [t for t in times if t]
        if times:
            best[q["Driver"]["code"]] = min(times)
        qpos[q["Driver"]["code"]] = int(q["position"])
    team_now = {g["driver_id"]: g["team_id"] for g in grid_now}
    entries, problems = [], []
    for row in sorted(sg, key=lambda x: x["position"]):
        code = number_to_code.get(row["driver_number"])
        did = code_to_id.get(code or "")
        if not did:
            problems.append(f"car #{row['driver_number']} not matched to a driver")
            continue
        lap = best.get(code) or row.get("lap_duration")
        entries.append({"driver_id": did, "code": code, "name": drivers[did]["name"],
                        "team_id": team_now.get(did, drivers[did]["last_team"]), "number": str(row["driver_number"]),
                        "lap": lap})
    if problems:
        print("  grid problems:", "; ".join(problems))
        return None
    pole = min(e["lap"] for e in entries if e["lap"])
    for e in entries:
        e["quali_gap_pct"] = 100 * (e["lap"] / pole - 1) if e["lap"] else None
        e["quali_wet"] = wet_quali
        if e["code"] in qpos:
            e["quali_pos"] = qpos[e["code"]]
    penalties = [f"{e['code']} qualified P{qpos[e['code']]}, starts P{i + 1}"
                 for i, e in enumerate(entries) if e["code"] in qpos and i + 1 > qpos[e["code"]]]
    return {"entries": entries, "penalties": penalties, "wet_quali": wet_quali}


def SB_to_s(t: str | None) -> float | None:
    if not t:
        return None
    m, _, s = t.rpartition(":")
    return (int(m) * 60 if m else 0) + float(s)


def forecast_next(races: list[dict], now: datetime, data_through: dict) -> str | None:
    for race in races:
        if race["start"] <= now:
            continue
        path = FORECASTS / f"{race['key']}.json"
        if path.exists():
            return f"{race['name']}: forecast already saved" + forecast_ml(race)
        if (race["year"], race["round"]) <= (data_through["year"], data_through["round"]):
            return f"{race['name']}: model already contains this race, no genuine forecast possible"
        grid = build_grid(race)
        if not grid:
            return f"{race['name']}: official starting grid not published yet (checked {now:%Y-%m-%d %H:%M} UTC)"
        FORECASTS.mkdir(parents=True, exist_ok=True)
        tmp_in, tmp_out = FORECASTS / f"{race['key']}_input.json", FORECASTS / f"{race['key']}_pred.json"
        tmp_in.write_text(json.dumps({"track": race["circuit"], "grid": [
            {k: e[k] for k in ("driver_id", "code", "name", "team_id", "number", "quali_gap_pct", "quali_wet", "quali_pos") if k in e}
            for e in grid["entries"]]}))
        subprocess.run([str(NODE), "--experimental-strip-types", "scripts/forecast.ts", str(tmp_in), str(tmp_out), "10000"],
                       cwd=ROOT / "web", check=True)
        pred = json.loads(tmp_out.read_text())
        path.write_text(json.dumps({
            "race": race["name"], "key": race["key"], "year": race["year"], "round": race["round"], "track": race["circuit"],
            "race_start_utc": race["start"].isoformat(), "created_utc": now.isoformat(),
            "grid_source": "OpenF1 official starting grid (penalties applied); lap times from Jolpica-F1 qualifying",
            "penalties": grid["penalties"], "wet_qualifying": grid["wet_quali"], **pred}, indent=1))
        tmp_in.unlink(); tmp_out.unlink()
        fav = max(pred["drivers"], key=lambda d: d["win"])
        return f"{race['name']}: forecast saved; favourite {fav['code']} {fav['win']:.0%}" + forecast_ml(race)
    return "no upcoming race this season"


def forecast_ml(race: dict) -> str:
    """ML challenger + blend forecast from the simulator's saved grid, if not
    saved yet. A failure here never blocks the simulator's forecast."""
    if (FORECASTS / f"{race['key']}_ml.json").exists():
        return ""
    try:
        import contextlib
        import io
        import ml_challenger as ML
        with contextlib.redirect_stdout(io.StringIO()):
            ML.forecast_live(race["key"])
        b = json.loads((FORECASTS / f"{race['key']}_blend.json").read_text())
        fav = max(b["drivers"], key=lambda d: d["win"])
        return f"; ML + blend forecast saved, blend favourite {fav['code']} {fav['win']:.0%}"
    except (Exception, SystemExit) as exc:
        return f"; ML forecast failed ({exc.__class__.__name__}: {exc})"


# ------------------------------------------------------------------ score
def forecast_files():
    """Saved forecasts: the simulator's <key>.json, and the challenger's
    <key>_ml.json and blend <key>_blend.json."""
    return sorted(p for p in FORECASTS.glob("20??_??*.json")
                  if p.stem.count("_") == 1 or p.stem.endswith(("_ml", "_blend")))

def score_pending() -> list[str]:
    done = []
    res_hist = pd.read_csv(ROOT / "data" / "processed" / "results.csv", dtype={"ClassifiedPosition": str})
    res_hist["RaceKey"] = res_hist["Year"].astype(str) + "_" + res_hist["Round"].astype(str).str.zfill(2)
    for path in forecast_files():
        f = json.loads(path.read_text())
        if "score" in f:
            continue
        rj = get(f"{JOLPICA}/{f['year']}/{f['round']}/results.json")
        races = (rj or {}).get("MRData", {}).get("RaceTable", {}).get("Races", [])
        if not races:
            continue
        rows = pd.DataFrame([{"DriverId": None, "Abbreviation": r["Driver"]["code"], "Position": int(r["position"]),
                              "ClassifiedPosition": r["positionText"], "Status": r["status"],
                              "GridPosition": int(r["grid"])} for r in races[0]["Results"]])
        act = SB.actual(rows.assign(DriverId=rows["Abbreviation"]))
        pred = pd.DataFrame(f["drivers"]).set_index("code")
        n = len(pred)
        before = res_hist[(res_hist.Year < f["year"]) | ((res_hist.Year == f["year"]) & (res_hist.Round < f["round"]))]
        base = SB.grid_baseline(before, set(before.RaceKey), n)
        common = [c for c in pred.index if c in act.index]
        m = {}
        for o in ("win", "podium", "points"):
            y = act.loc[common, o].astype(float).values
            pm = pred.loc[common, o].values
            pg = base.loc[pred.loc[common, "grid"].clip(upper=n).values, o].values
            if o == "win":
                pg = pg / pg.sum()
            m[o] = {"brier_model": float(np.mean((pm - y) ** 2)), "brier_grid": float(np.mean((pg - y) ** 2))}
        winner = act.index[act["win"]][0] if act["win"].any() else None
        actual_pos = {c: (int(act.loc[c, "Position"]) if not act.loc[c, "dnf"] else n + 1) for c in common}
        rank = pd.Series({c: pred.loc[c, "exp_pos"] for c in common}).corr(pd.Series(actual_pos), method="spearman")
        fav = pred["win"].idxmax()
        f["score"] = {"winner": winner, "p_winner": float(pred.loc[winner, "win"]) if winner in pred.index else None,
                      "favourite": fav, "favourite_won": fav == winner, "rank_corr": float(rank), "metrics": m,
                      "actual": {c: actual_pos[c] for c in common}, "scored_utc": datetime.now(timezone.utc).isoformat()}
        path.write_text(json.dumps(f, indent=1))
        done.append(f"{f['race']} ({MODEL_NAME[model_of(path)]}): scored; winner {winner} (forecast {f['score']['p_winner']:.0%}), favourite {fav} "
                    f"{'won' if fav == winner else 'did not win'}")
    return done


MODEL_NAME = {"sim": "Simulator", "ml": "ML challenger", "blend": "Blend"}


def model_of(path: Path) -> str:
    return "ml" if path.stem.endswith("_ml") else "blend" if path.stem.endswith("_blend") else "sim"


def live_measures(f: dict) -> tuple[float, float] | None:
    """The two measures fixed in advance for the live test (ML4 in
    docs/assumptions.md), lower = better: winner score = -log(chance given to
    the winner); position score = average over drivers of -log(chance given to
    the place they finished, retirement as the last bin), as in
    model/score_backtest.py. Computed from the saved file, which is not changed."""
    s = f.get("score")
    if not s or s.get("p_winner") is None:
        return None
    ll = [-np.log(max(d["pos_hist"][min(s["actual"][d["code"]], len(d["pos_hist"])) - 1], 1e-4))
          for d in f["drivers"] if d["code"] in s["actual"]]
    return float(-np.log(max(s["p_winner"], 1e-4))), float(np.mean(ll))


def write_live_record() -> bool:
    files = forecast_files()
    rows = [(model_of(p), json.loads(p.read_text())) for p in files]
    rows.sort(key=lambda r: (r[1]["key"], list(MODEL_NAME).index(r[0])))
    L = ["# Live track record", "",
         "Forecasts saved automatically **before** each race, from the official starting grid, by models "
         "that had not seen the race. Each forecast is scored once the result is published, and never changed "
         "afterwards. Unlike the backtest, this cannot be tuned after the fact.", "",
         "Three forecasts per race: the **simulator** (the race engine behind this site), the **ML challenger** "
         "(a ranking model learned from past results, `model/ml_challenger.py`), and the **blend**, the average of "
         "the two. The challenger and blend start with the 2026 Qatar Grand Prix.", ""]
    if not rows:
        L += ["No forecasts saved yet. The first one is made once the next race's official starting grid is published.", ""]
    else:
        L += ["| Race | Model | Saved (UTC) | Favourite | Winner | Forecast for the winner | Winner score | Position score | Win / podium / points vs grid | Order match |",
              "|---|---|---|---|---|---|---|---|---|---|"]
        sk = {m: {o: [] for o in ("win", "podium", "points")} for m in MODEL_NAME}
        for m, f in rows:
            fav = max(f["drivers"], key=lambda d: d["win"])
            s = f.get("score")
            head = f"| {f['race']} {f['year']} | {MODEL_NAME[m]} | {f['created_utc'][:16]} | {fav['code']} {fav['win']:.0%} |"
            if not s:
                L.append(f"{head} pending | – | – | – | – | – |")
                continue
            for o in sk[m]:
                sk[m][o].append(s["metrics"][o])
            skill = " / ".join(f"{1 - s['metrics'][o]['brier_model'] / s['metrics'][o]['brier_grid']:+.0%}" for o in ("win", "podium", "points"))
            lm = live_measures(f)
            ws, ps = (f"{lm[0]:.2f}", f"{lm[1]:.2f}") if lm else ("–", "–")
            L.append(f"{head} {s['winner']} | {s['p_winner']:.0%} | {ws} | {ps} | {skill} | {s['rank_corr']:.2f} |")
        so_far = []
        for m in MODEL_NAME:
            scored = [f for mm, f in rows if mm == m and f.get("score")]
            if not scored:
                continue
            tot = " / ".join(f"{1 - np.mean([x['brier_model'] for x in sk[m][o]]) / np.mean([x['brier_grid'] for x in sk[m][o]]):+.0%}"
                             for o in sk[m])
            lm = [x for x in (live_measures(f) for f in scored) if x]
            meas = (f" Winner score {sum(x[0] for x in lm):.2f}, position score {sum(x[1] for x in lm):.2f} (summed; lower = better)."
                    if lm else "")
            so_far.append(f"- **{MODEL_NAME[m]}:** {len(scored)} race(s) scored; favourite won "
                          f"{sum(f['score']['favourite_won'] for f in scored)} of {len(scored)}; win / podium / points vs grid baseline: {tot}.{meas}")
        if so_far:
            L += ["", "**So far** (positive = better than the grid baseline):", "", *so_far, "",
                  "**The test, fixed in advance** (ML4 in docs/assumptions.md): the blend counts as better than the simulator "
                  "only if it has the lower winner score *and* the lower position score over the live races, with a paired "
                  "race resample above 95%, judged after at least 10 races. Until then this is information, not a verdict. "
                  "Winner score = −log of the chance given to the winner; position score = average −log of the chance "
                  "given to the place each driver finished (lower = better)."]
        L += [""]
    out = ROOT / "docs" / "live_record.md"
    text = "\n".join(L) + "\n"
    changed = not out.exists() or out.read_text() != text
    out.write_text(text)
    return changed


def main() -> int:
    now = datetime.now(timezone.utc)
    meta = load("meta.json")
    year = current_season(meta["target_season"], now)
    races = season_races(year)
    report = [f"weekend run {now:%Y-%m-%d %H:%M} UTC"]
    FORECASTS.mkdir(parents=True, exist_ok=True)

    report += score_pending()

    # Retrain when a race has finished (result published) that the model lacks.
    dt = meta["data_through"]
    finished = [r for r in races if r["start"] + timedelta(hours=6) < now and (r["year"], r["round"]) > (dt["year"], dt["round"])]
    published = finished and ((get(f"{JOLPICA}/{year}/{finished[0]['round']}/results.json") or {})
                              .get("MRData", {}).get("RaceTable", {}).get("Races"))
    if published:
        report.append(f"retraining with {', '.join(r['name'] for r in finished)}")
        subprocess.run(["./scripts/update.sh"], cwd=ROOT, check=True)
        meta = load("meta.json")
        rebuilt = True
    else:
        rebuilt = False

    wear = weekend_wear(races, now)
    if wear:
        report.append(wear)
    report.append(forecast_next(races, now, meta["data_through"]))

    changed = write_live_record() or bool(wear and "updated" in wear)
    if changed and not rebuilt:
        subprocess.run([str(NODE.parent / "npm"), "run", "build"], cwd=ROOT / "web", check=True,
                       env={**os.environ, "PATH": f"{NODE.parent}:{os.environ.get('PATH', '/usr/bin:/bin')}"}, stdout=subprocess.DEVNULL)
        report.append("live record updated, site rebuilt")
    if (changed or rebuilt) and os.environ.get("F1SIM_PUBLISH", "1") == "1":
        report.append(publish(report[1:]))
    print("\n".join(report))
    return 0


def publish(what: list[str]) -> str:
    """Commit the run's results to the repository and republish the site."""
    git = lambda *a: subprocess.run(["git", *a], cwd=ROOT, check=True, capture_output=True, text=True)
    # Only the files this script produces: anything else placed in docs/ is
    # not published without a person looking at it.
    git("add", "data/params", "data/forecasts", "docs/live_record.md", "docs/assumptions.md")
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT).returncode == 0:
        return "nothing new to publish"
    msg = "Weekend update: " + "; ".join(what)[:300] + "\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\n"
    git("commit", "-q", "-m", msg)
    git("push", "-q")
    subprocess.run(["./scripts/publish_site.sh"], cwd=ROOT, check=True, capture_output=True)
    return "results committed to GitHub and website republished"


if __name__ == "__main__":
    sys.exit(main())
