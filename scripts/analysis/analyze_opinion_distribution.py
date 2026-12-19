#!/usr/bin/env python3
"""R3-5: opinion distribution before vs after the manipulation, control (A) vs manipulation (D).

Tracks the SAME agent IDs between the last pre-onset snapshot (step 19,000) and the end
(step 40,000), excluding the manipulated hub, in the 50-seed ablation runs
(results/ablation_seed150). Agents are counted equally (not weighted by posts).

Three camps, as in the paper, are defined relative to the manipulation direction s (+1/-1), with x = s * O:
  opposite x < -0.2 | neutral |x| <= 0.2 | target x > 0.2
The paper does not distinguish moderate from extreme agents within a camp, so neither does this script.

Both directions of a seed run on the same network realization, so they are averaged within seed
and intervals are seed-cluster bootstrap percentile intervals (paired by seed for D - A).
In A there is no shift; its two directions are the same simulation under different labels.

Usage: venv/bin/python analyze_opinion_distribution.py
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RUNS = ROOT / "results" / "ablation_seed150"
OUT = RUNS / "summary"
PRE_STEP, ONSET_STEP, END_STEP = 19000, 20000, 40000
BANDS = ["opposite", "neutral", "target"]
NEUTRAL = 0.2
N_BOOT = 5000
rng = np.random.default_rng(42)


def band(x):
    """Camp index (0 opposite, 1 neutral, 2 target) for the direction-signed opinion x."""
    return np.select([x < -NEUTRAL, x <= NEUTRAL], [0, 1], 2)


def trial(cond, seed, direction):
    run = RUNS / cond / f"run_{seed}_dir_{direction:.1f}" / "agents"
    pre, end, onset = (pd.read_csv(run / f"agents_step_{s}.csv") for s in (PRE_STEP, END_STEP, ONSET_STEP))
    targets = onset.loc[onset["is_target"] == 1, "id"].to_numpy()
    assert len(targets) == 1, (cond, seed, direction)
    # Same IDs, same order in both snapshots; the manipulated hub is excluded from everything.
    assert (pre["id"].to_numpy() == end["id"].to_numpy()).all()
    keep = ~pre["id"].isin(targets).to_numpy()
    b0 = band(direction * pre["opinion"].to_numpy()[keep])
    b1 = band(direction * end["opinion"].to_numpy()[keep])
    rec = {"cond": cond, "seed": seed, "direction": direction, "n": int(keep.sum())}
    for k, name in enumerate(BANDS):
        rec[f"pre_{name}"] = int((b0 == k).sum())
        rec[f"end_{name}"] = int((b1 == k).sum())
    for i, a in enumerate(BANDS):
        for j, c in enumerate(BANDS):
            rec[f"mv_{a}__{c}"] = int(((b0 == i) & (b1 == j)).sum())
    return rec


def seed_mean(df, cols):
    """Average the two directions within seed -> one row per (cond, seed)."""
    return df.groupby(["cond", "seed"])[cols].mean().reset_index()


def boot(values, paired=None):
    """Mean and 95% seed-cluster bootstrap interval of an array over seeds."""
    v = np.asarray(values, float)
    idx = rng.integers(0, len(v), size=(N_BOOT, len(v)))
    m = v[idx].mean(axis=1)
    return v.mean(), *np.percentile(m, [2.5, 97.5])


def main():
    seeds = [int(x) for x in (RUNS / "seeds.txt").read_text().split()]
    rows = [trial(c, s, d) for c in ("A", "D") for s in seeds for d in (1.0, -1.0)]
    df = pd.DataFrame(rows)
    OUT.mkdir(exist_ok=True)
    df.to_csv(OUT / "opinion_distribution_trials.csv", index=False)
    print(f"{len(df)} trials ({df.groupby('cond').size().to_dict()}); agents per trial: {df.n.unique()}")

    metric_cols = ([f"{p}_{b}" for p in ("pre", "end") for b in BANDS] +
                   [c for c in df.columns if c.startswith("mv_")])
    sm = seed_mean(df, metric_cols)
    a = sm[sm.cond == "A"].set_index("seed")[metric_cols]
    d = sm[sm.cond == "D"].set_index("seed")[metric_cols].loc[a.index]

    out = []
    for c in metric_cols:
        for label, v in (("A", a[c]), ("D", d[c]), ("D-A", d[c] - a[c])):
            m, lo, hi = boot(v.to_numpy())
            out.append({"metric": c, "cond": label, "mean": m, "ci_lo": lo, "ci_hi": hi, "n_seeds": len(v)})
    res = pd.DataFrame(out)
    res.to_csv(OUT / "opinion_distribution_summary.csv", index=False)

    show = res[res.metric.str.startswith(("pre_", "end_"))]
    print(show.pivot(index="metric", columns="cond", values="mean").round(2).to_string())
    print("\nD - A, 95% seed-cluster bootstrap interval (camp sizes at the end):")
    print(res[(res.cond == "D-A") & res.metric.str.startswith("end_")].round(2).to_string(index=False))
    print("\nMoves between camps (mean agents per trial; interval for D - A):")
    for a in BANDS:
        for c in BANDS:
            if a == c:
                continue
            x = res[res.metric == f"mv_{a}__{c}"].set_index("cond")
            print(f"  {a:8s} -> {c:8s} A {x.loc['A', 'mean']:6.2f}  D {x.loc['D', 'mean']:6.2f}  "
                  f"D-A {x.loc['D-A', 'mean']:+6.2f} [{x.loc['D-A', 'ci_lo']:+.2f}, {x.loc['D-A', 'ci_hi']:+.2f}]")


if __name__ == "__main__":
    main()
