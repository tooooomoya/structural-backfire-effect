"""R3-6 robustness analysis: N, S_fol, Delta around the baseline cell (= ablation D).

Metrics are the ablation-analysis metrics (analyze_ablation.trial_metrics, same windows and
estimator): b, lr_opp, lr_tgt, opp_follower_retention, b_neutral, plus the share of trials with b>0.
Inference: per-condition level = mean over valid trials, cluster bootstrap over seeds (both
directions of a seed resampled together). For S_fol and Delta, resample shared
seeds jointly with D and keep each condition's valid trials. For N, each arm uses
a different-sized network and is resampled independently.
B = 10000, fixed RNG seed. Writes results/robustness/summary/{trial_metrics,condition_summary,contrasts}.csv
"""
import glob, json, os, re
import numpy as np
import pandas as pd
import analyze_ablation as aa

ROOT = os.environ.get("ROBUSTNESS_ROOT", "results/robustness")
# Optional: restrict every condition (baseline D included) to the seeds listed in a JSON file
# ({"selected": [...]}), e.g. the main-experiment seeds, so that all arms share one seed set.
SEED_FILE = os.environ.get("ROBUSTNESS_SEEDS")
OUT = os.path.join(ROOT, os.environ.get("ROBUSTNESS_OUT", "summary"))
_SEL = json.load(open(SEED_FILE)) if SEED_FILE else None
# per-condition seed sets ({"conditions": {tag: {"selected": [...]}}}) or one common set ({"selected": [...]})
SEEDS = ({t: set(v["selected"]) for t, v in _SEL["conditions"].items()} if _SEL and "conditions" in _SEL
         else {} if _SEL is None else {"*": set(_SEL["selected"])})
BASELINE_ROOT = ROOT if SEEDS else "results/ablation"
# (tag, factor, level, run-dir root). Baseline D comes from the ablation run.
CONDS = [("N500", "N", 500, ROOT), ("D", "baseline", None, BASELINE_ROOT), ("N2000", "N", 2000, ROOT),
         ("S5", "S_fol", 5, ROOT), ("S20", "S_fol", 20, ROOT), ("S40", "S_fol", 40, ROOT),
         ("DL005", "Delta", 0.005, ROOT), ("DL02", "Delta", 0.02, ROOT), ("DL05", "Delta", 0.05, ROOT)]
METRICS = ["b", "lr_opp", "lr_tgt", "b_neutral", "opp_follower_retention", "b_pos"]
B, SEED = aa.B_BOOT, 20261124


def collect():
    rows = []
    for tag, factor, level, root in CONDS:
        dirs = sorted(glob.glob(os.path.join(root, tag, "run_*_dir_*")))
        n_launched = len(dirs)
        for d in dirs:
            m = re.match(r"run_(\d+)_dir_(-?[\d.]+)$", os.path.basename(d))
            seed, direction = int(m.group(1)), float(m.group(2))
            if SEEDS and seed not in SEEDS.get(tag, SEEDS.get("*", set())):
                continue
            if not aa.completed_run(d):
                continue  # no target at step 20000 -> stopped early
            r = aa.trial_metrics(d, direction)
            rows.append({"condition": tag, "factor": factor, "level": level, "seed": seed,
                         "direction": direction, "n_launched": n_launched, **r})
    df = pd.DataFrame(rows)
    df["b_pos"] = (df.b > 0).astype(float).where(df.b.notna())
    return df


def seed_sums(g, col):
    g = g.dropna(subset=[col]).groupby("seed")[col].agg(["sum", "count"])
    return g["sum"].to_numpy(), g["count"].to_numpy()


def boot_mean(s, c, rng):
    idx = rng.integers(0, len(s), size=(B, len(s)))
    return s[idx].sum(axis=1) / c[idx].sum(axis=1)


def contrast_draws(g, baseline, col, factor, rng):
    if factor == "N":
        return boot_mean(*seed_sums(g, col), rng) - boot_mean(*seed_sums(baseline, col), rng)

    by_seed = g.dropna(subset=[col]).groupby("seed")[col].agg(["sum", "count"])
    base = baseline.dropna(subset=[col]).groupby("seed")[col].agg(["sum", "count"])
    seeds = by_seed.index.union(base.index)
    idx = rng.integers(0, len(seeds), size=(B, len(seeds)))

    def mean_for_draws(group):
        group = group.reindex(seeds, fill_value=0)
        sums = group["sum"].to_numpy()[idx].sum(axis=1)
        counts = group["count"].to_numpy()[idx].sum(axis=1)
        return np.divide(sums, counts, out=np.full(B, np.nan), where=counts > 0)

    return mean_for_draws(by_seed) - mean_for_draws(base)


def main():
    os.makedirs(OUT, exist_ok=True)
    df = collect()
    df.to_csv(os.path.join(OUT, "trial_metrics.csv"), index=False)
    rng = np.random.default_rng(SEED)
    rows, con = [], []
    for tag, factor, level, _ in CONDS:
        g = df[df.condition == tag]
        for col in METRICS:
            s, c = seed_sums(g, col)
            bs = boot_mean(s, c, rng)
            rows.append({"condition": tag, "factor": factor, "level": level, "metric": col,
                         "mean": g[col].mean(), "ci_lo": np.percentile(bs, 2.5), "ci_hi": np.percentile(bs, 97.5),
                         "n_trials": int(g[col].notna().sum()), "n_seeds": len(s)})
    summ = pd.DataFrame(rows)
    summ.to_csv(os.path.join(OUT, "condition_summary.csv"), index=False)
    gD = df[df.condition == "D"]
    for tag, factor, level, _ in CONDS:
        if tag == "D":
            continue
        g = df[df.condition == tag]
        for col in METRICS:
            d = contrast_draws(g, gD, col, factor, rng)
            con.append({"condition": tag, "factor": factor, "level": level, "metric": col,
                        "diff_vs_D": g[col].mean() - gD[col].mean(),
                        "ci_lo": np.nanpercentile(d, 2.5), "ci_hi": np.nanpercentile(d, 97.5)})
    pd.DataFrame(con).to_csv(os.path.join(OUT, "contrasts.csv"), index=False)

    pd.set_option("display.width", 200)
    launched = df.groupby("condition").agg(valid_trials=("seed", "size"), valid_seeds=("seed", "nunique"),
                                           b_valid=("b_valid", "sum"))
    print(launched.reindex([c[0] for c in CONDS]))
    for col in ["b", "lr_opp", "lr_tgt", "opp_follower_retention", "b_pos"]:
        t = summ[summ.metric == col].set_index("condition").reindex([c[0] for c in CONDS])
        print(f"\n{col}"); print(t[["level", "mean", "ci_lo", "ci_hi", "n_trials", "n_seeds"]].round(3).to_string())
    print("\nb: contrast vs D (seed cluster bootstrap)")
    print(pd.DataFrame(con).query("metric=='b'")[["condition", "diff_vs_D", "ci_lo", "ci_hi"]].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
