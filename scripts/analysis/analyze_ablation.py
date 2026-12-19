#!/usr/bin/env python3
"""Analysis of the manipulation ablation (JCSO R1, reviewer 3 item 3).

Reads results/ablation/<tag>/run_<seed>_dir_<dir>/ (written by run_ablation.sh) and writes
results/ablation/summary/{trial_metrics,condition_summary,contrasts}.csv.

Unit of analysis: one trial = (seed, direction). A trial is *valid* when the run reached the
final step (a manipulation target was found at step 20000), as in 00_build_summary.ipynb.
The valid set is identical across conditions (checked below), so every contrast is paired.

Per-trial metrics
  b             backfire metric of the paper (Eq. backfire):
                log(v_opp_post / v_opp_pre) - log(v_tgt_post / v_tgt_pre),
                pre = steps 19000-19999 (bins 19000..19900), post = bins [39000, 40000], 100-step bins.
  abs_b         |b|: magnitude of the camp asymmetry irrespective of sign.  Needed for the no-shift
                conditions (A, B): there the target direction is only a *label* (the +1 and -1 runs of
                a seed are the same simulation), so signed b flips sign between the two directions
                and its pooled mean is exactly 0 by construction.  |b| of pure noise is NOT 0
                (folded distribution, ~0.8 SD), so |b| must be compared against A (the noise floor)
                and never against the signed b of a manipulated condition.
  b_paper       same, but with the paper's pre window [19000, 20000], which includes the bin
                20000-20099 (already post-onset).  For condition D this reproduces b0e6b032.
                Camps follow notebooks/03: opposite = two bins on the side opposite to the
                target direction, target = two bins on the target side, neutral = middle bin.
                Trials with pre-volume < 1 post/step in the target or opposite camp are dropped
                (same rule as notebook 03) -> dropped identically in every condition because
                the pre-window is identical across conditions (verified).
  b_neutral     log(v_neu_post / v_neu_pre)  (neutral-camp response, for R3-4)
  opp_follower_retention   fraction of the hub's onset opposing-camp followers still
                           following the hub at step 40000, regardless of final opinion
  follower_retention       fraction of all onset followers still following at step 40000
  target_rho_post          mean target posting probability, steps (30000, 40000]
  target_posts_post        number of target posts in steps (20000, 40000]
  opp_impressions          sum over steps (20000, 40000] of posted_t * n_followers_opp_t
                           (posts x opposing followers reached; realised exposure dose)
  target_opinion_end       target opinion at step 40000

Inference: paired differences between conditions per trial, cluster bootstrap over *seeds*
(both directions of a seed resampled together; the two directions share the network, so they
are not independent), percentile 95% CI, B = 10000, fixed RNG seed.
"""
import glob
import os
import re
from pathlib import Path
from xml.etree import ElementTree

import numpy as np
import pandas as pd

ROOT = os.environ.get("ABLATION_ROOT", "results/ablation")
OUT = os.path.join(ROOT, "summary")
CONDITIONS = ["A", "B", "C", "Cprime", "D", "E10", "E20", "E30", "E40"]
PRE = (19000, 20000)
POST = (39000, 40000)
ONSET = 20000
BIN = 100
PRE_MIN = 1.0
B_BOOT = 10000
RNG_SEED = 20261121

# bin index -> camp, by direction (bins are the 5 opinion bins of Writer; width 0.4)
CAMP = {
    1.0: {0: "opp", 1: "opp", 2: "neu", 3: "tgt", 4: "tgt"},
    -1.0: {0: "tgt", 1: "tgt", 2: "neu", 3: "opp", 4: "opp"},
}


def completed_run(run_dir):
    """Distinguish intentional no-target stops from incomplete simulations."""
    end = os.path.join(run_dir, "metrics", "result_40000_40000.csv")
    if os.path.isfile(end):
        return True

    trace = pd.read_csv(os.path.join(run_dir, "target_trace.csv"))
    onset = os.path.join(run_dir, "posts", "post_result_20000_20000.csv")
    if trace.empty and os.path.isfile(onset):
        return False
    raise ValueError(f"Incomplete simulation: {run_dir}")


def load_posts(run_dir):
    fs = glob.glob(os.path.join(run_dir, "posts", "post_result_*.csv"))
    df = pd.concat([pd.read_csv(f) for f in fs]).sort_values("step")
    if not np.array_equal(df["step"].to_numpy(), np.arange(POST[1] + 1)):
        raise ValueError(f"Missing or duplicate steps in post counts: {run_dir}")
    if df[[f"bin_{i}" for i in range(5)]].isna().any().any():
        raise ValueError(f"Missing post-bin counts: {run_dir}")
    return df.set_index("step")


def follower_retention_metrics(run_dir, direction, target_id):
    """Track follower IDs from intervention onset to the end of the run."""
    snapshots = []
    follower_sets = []
    for step in (ONSET, POST[1]):
        paths = list(Path(run_dir).glob(f"GEXF/*/step_{step}.gexf"))
        if len(paths) != 1:
            raise ValueError(f"Expected one GEXF snapshot at step {step}: {run_dir}")
        snapshot = ElementTree.parse(paths[0])
        snapshots.append(snapshot)
        # Stored edges point from follower to followee.
        follower_sets.append({
            edge.get("source") for edge in snapshot.iterfind(".//{*}edge")
            if edge.get("target") == str(target_id)
        })

    onset, end = follower_sets
    onset_snapshot = snapshots[0]
    opinion_attr = next(
        attr.get("id") for attr in onset_snapshot.iterfind(".//{*}attributes[@class='node']/{*}attribute")
        if attr.get("title") == "opinion"
    )
    onset_opinions = {
        node.get("id"): float(node.find(f".//{{*}}attvalue[@for='{opinion_attr}']").get("value"))
        for node in onset_snapshot.iterfind(".//{*}node") if node.get("id") in onset
    }
    opposing = {agent for agent, opinion in onset_opinions.items() if opinion * direction < -0.2}
    return {
        "opp_follower_retention": len(opposing & end) / len(opposing) if opposing else np.nan,
        "follower_retention": len(onset & end) / len(onset) if onset else np.nan,
        "n_opp_followers_onset": len(opposing),
    }


def trial_metrics(run_dir, direction):
    trace = pd.read_csv(os.path.join(run_dir, "target_trace.csv"))
    if not np.array_equal(trace["step"].to_numpy(), np.arange(ONSET, POST[1] + 1)):
        raise ValueError(f"Missing or duplicate steps in target trace: {run_dir}")
    posts = load_posts(run_dir)

    camps = CAMP[direction]
    v = {c: posts[[f"bin_{i}" for i, k in camps.items() if k == c]].sum(axis=1) for c in ("opp", "tgt", "neu")}
    # Same estimator as notebooks/03 (and 00_build_summary): per-camp volume is first averaged in
    # 100-step bins (label = bin start), then the window mean is taken over the bins whose label
    # lies in the (inclusive) window. Verified to reproduce the archived b0e6b032 volumes exactly.
    v = {c: x.groupby(x.index // BIN * BIN).mean() for c, x in v.items()}
    # Primary pre/post windows: 10 equal 100-step bins each (19000..19900 = steps 19000-19999,
    # 39000..39900 = steps 39000-39999), excluding the single-step bin 40000 so every step has equal weight.
    pre = {c: v[c].loc[PRE[0]:PRE[1] - BIN].mean() for c in v}
    pre_paper = {c: v[c].loc[PRE[0]:PRE[1]].mean() for c in v}
    post = {c: v[c].loc[POST[0]:POST[1] - BIN].mean() for c in v}

    t = trace.set_index("step")
    after = t.loc[ONSET + 1:]
    target_id = int(t.loc[ONSET, "target_id"])
    out = {
        "target_id": target_id,
        "pre_opp": pre["opp"], "pre_tgt": pre["tgt"], "pre_neu": pre["neu"],
        "post_opp": post["opp"], "post_tgt": post["tgt"], "post_neu": post["neu"],
        **follower_retention_metrics(run_dir, direction, target_id),
        "target_rho_post": t.loc[30001:40000, "postProb"].mean(),
        "target_posts_post": after["posted"].sum(),
        "opp_impressions": (after["posted"] * after["n_followers_opp"]).sum(),
        "target_opinion_end": t.loc[40000, "opinion"],
    }
    ok = pre["opp"] >= PRE_MIN and pre["tgt"] >= PRE_MIN
    out["b_valid"] = bool(ok)
    if ok:
        out["b"] = np.log(post["opp"] / pre["opp"]) - np.log(post["tgt"] / pre["tgt"])
        out["b_paper"] = (np.log(post["opp"] / pre_paper["opp"])
                          - np.log(post["tgt"] / pre_paper["tgt"]))
        out["b_neutral"] = np.log(post["neu"] / pre["neu"])
        # Per-camp log ratios (b = lr_opp - lr_tgt). In A/B the direction label is arbitrary, so
        # the pooled lr_opp and lr_tgt coincide there; they still show the common-mode change.
        out["lr_opp"] = np.log(post["opp"] / pre["opp"])
        out["lr_tgt"] = np.log(post["tgt"] / pre["tgt"])
        out["abs_b"] = abs(out["b"])
    else:
        out["b"] = out["b_paper"] = out["b_neutral"] = out["abs_b"] = out["lr_opp"] = out["lr_tgt"] = np.nan
    return out


NEUTRAL_FEED_METRICS = {
    "cRateMean_2": "neutral_comfort_rate_change",
    "highComfortRateNum_2": "neutral_high_comfort_count_change",
    "postProbMean_2": "neutral_post_probability_change",
}


def neutral_feed_changes(run_dir):
    """R3-4 compares the pre-onset and terminal 1,000-step intervals."""
    def means(start):
        path = os.path.join(run_dir, "metrics", f"result_{start}_{start + 999}.csv")
        frame = pd.read_csv(path, usecols=["step", *NEUTRAL_FEED_METRICS])
        if not np.array_equal(frame["step"].to_numpy(), np.arange(start, start + 1000)):
            raise ValueError(f"Unexpected steps in {path}")
        return frame[list(NEUTRAL_FEED_METRICS)].mean().rename(NEUTRAL_FEED_METRICS)

    return (means(POST[0]) - means(PRE[0])).to_dict()


def polarization_changes(run_dir, target_id):
    """Opinion-distribution change, with equal weight per agent (R3-5)."""
    snapshots = [
        pd.read_csv(os.path.join(run_dir, "agents", f"agents_step_{step}.csv"))
        .set_index("id").sort_index()["opinion"]
        for step in (PRE[0], POST[1])
    ]
    pre, post = snapshots
    if not pre.index.is_unique or not pre.index.equals(post.index) or target_id not in pre.index:
        raise ValueError(f"Mismatched agent snapshots: {run_dir}")
    return {
        "opinion_variance_change": post.var(ddof=0) - pre.var(ddof=0),
        "opinion_variance_no_hub_change": (
            post.drop(target_id).var(ddof=0) - pre.drop(target_id).var(ddof=0)
        ),
        "extreme_share_change": (post.abs() >= 0.6).mean() - (pre.abs() >= 0.6).mean(),
        "neutral_share_change": (post.abs() < 0.2).mean() - (pre.abs() < 0.2).mean(),
    }


POLARIZATION_METRICS = [
    "opinion_variance_change", "opinion_variance_no_hub_change",
    "extreme_share_change", "neutral_share_change",
]


def collect():
    rows = []
    for tag in CONDITIONS:
        for d in sorted(glob.glob(os.path.join(ROOT, tag, "run_*_dir_*"))):
            m = re.match(r"run_(\d+)_dir_(-?[\d.]+)$", os.path.basename(d))
            seed, direction = int(m.group(1)), float(m.group(2))
            if not completed_run(d):
                continue  # no manipulation target at step 20000 -> run stopped early
            trial = trial_metrics(d, direction)
            rows.append({"condition": tag, "seed": seed, "direction": direction,
                         **trial, **polarization_changes(d, trial["target_id"]),
                         **neutral_feed_changes(d)})
    return pd.DataFrame(rows)


def cluster_boot_diff(df_x, df_y, col, rng):
    """Paired difference x - y per trial; bootstrap over seeds. Returns (mean, lo, hi, n_trials, n_seeds)."""
    m = df_x.merge(df_y, on=["seed", "direction"], suffixes=("_x", "_y"))
    m = m.dropna(subset=[f"{col}_x", f"{col}_y"])
    m["d"] = m[f"{col}_x"] - m[f"{col}_y"]
    per_seed = m.groupby("seed")["d"].agg(["sum", "count"])
    s, c = per_seed["sum"].to_numpy(), per_seed["count"].to_numpy()
    n = len(s)
    idx = rng.integers(0, n, size=(B_BOOT, n))
    boot = s[idx].sum(axis=1) / c[idx].sum(axis=1)
    return m["d"].mean(), *np.percentile(boot, [2.5, 97.5]), len(m), n


def main():
    os.makedirs(OUT, exist_ok=True)
    df = collect()
    # --- integrity checks: identical valid set and identical pre-window across conditions ---
    keys = {c: set(zip(g.seed, g.direction)) for c, g in df.groupby("condition")}
    if set(keys) != set(CONDITIONS) or len({frozenset(k) for k in keys.values()}) != 1:
        raise ValueError("Missing condition or mismatched valid trial sets")
    if df.duplicated(["condition", "seed", "direction"]).any():
        raise ValueError("Duplicate trials")
    pre_columns = ["pre_opp", "pre_tgt", "pre_neu", "target_id"]
    for col in pre_columns:
        pre = df.pivot(index=["seed", "direction"], columns="condition", values=col)
        if not np.allclose(pre.sub(pre["D"], axis=0), 0):
            raise ValueError(f"Pre-intervention {col} differs across ablation conditions")
    df.to_csv(os.path.join(OUT, "trial_metrics.csv"), index=False)
    print(f"valid trials per condition: {len(keys['D'])}; "
          f"b-valid: {int(df[df.condition == 'D'].b_valid.sum())}")

    rng = np.random.default_rng(RNG_SEED)
    metrics = ["b", "lr_opp", "lr_tgt", "abs_b", "b_paper", "b_neutral", "opp_follower_retention", "follower_retention",
               "target_rho_post", "target_posts_post", "opp_impressions", "target_opinion_end"]

    # --- per-condition summary (mean and cluster-bootstrap CI of the level) ---
    rows = []
    for tag in CONDITIONS:
        g = df[df.condition == tag]
        for col in metrics:
            gg = g.dropna(subset=[col])
            per_seed = gg.groupby("seed")[col].agg(["sum", "count"])
            s, c = per_seed["sum"].to_numpy(), per_seed["count"].to_numpy()
            idx = rng.integers(0, len(s), size=(B_BOOT, len(s)))
            boot = s[idx].sum(axis=1) / c[idx].sum(axis=1)
            rows.append({"condition": tag, "metric": col, "mean": gg[col].mean(),
                         "ci_lo": np.percentile(boot, 2.5), "ci_hi": np.percentile(boot, 97.5),
                         "n_trials": len(gg), "n_seeds": len(s)})
    summ = pd.DataFrame(rows)
    summ.to_csv(os.path.join(OUT, "condition_summary.csv"), index=False)

    # --- paired contrasts ---
    contrasts = {
        "shift effect, rho free      (C - A)": ("C", "A"),
        "shift effect, rho = 0.5     (D - B)": ("D", "B"),
        "rho boost, no shift         (B - A)": ("B", "A"),
        "rho boost, shift            (D - C)": ("D", "C"),
        "rho boost vs frozen         (D - Cprime)": ("D", "Cprime"),
        "free vs frozen rho, shift   (C - Cprime)": ("C", "Cprime"),
        "dose: rho 0.5 vs 0.1        (D - E10)": ("D", "E10"),
        "dose: rho 0.5 vs 0.2        (D - E20)": ("D", "E20"),
        "dose: rho 0.5 vs 0.3        (D - E30)": ("D", "E30"),
        "dose: rho 0.5 vs 0.4        (D - E40)": ("D", "E40"),
    }
    rows = []
    for name, (x, y) in contrasts.items():
        for col in metrics:
            if col in ("b", "b_paper") and {x, y} <= {"A", "B"}:
                continue  # both sides antisymmetric by construction: pooled mean is 0, uninformative
            mean, lo, hi, nt, ns = cluster_boot_diff(df[df.condition == x], df[df.condition == y], col, rng)
            rows.append({"contrast": name, "metric": col, "diff": mean, "ci_lo": lo, "ci_hi": hi,
                         "n_trials": nt, "n_seeds": ns, "excludes_0": (lo > 0) or (hi < 0)})
    # interaction (difference of differences): (D - B) - (C - A), computed on per-trial values
    wide = {c: df[df.condition == c].set_index(["seed", "direction"]) for c in ["A", "B", "C", "D"]}
    for col in metrics:
        inter = (wide["D"][col] - wide["B"][col]) - (wide["C"][col] - wide["A"][col])
        inter = inter.dropna().rename("d").reset_index()
        per_seed = inter.groupby("seed")["d"].agg(["sum", "count"])
        s, c = per_seed["sum"].to_numpy(), per_seed["count"].to_numpy()
        idx = rng.integers(0, len(s), size=(B_BOOT, len(s)))
        boot = s[idx].sum(axis=1) / c[idx].sum(axis=1)
        lo, hi = np.percentile(boot, [2.5, 97.5])
        rows.append({"contrast": "interaction shift x rho ((D-B)-(C-A))", "metric": col,
                     "diff": inter["d"].mean(), "ci_lo": lo, "ci_hi": hi, "n_trials": len(inter),
                     "n_seeds": len(s), "excludes_0": (lo > 0) or (hi < 0)})
    # Add the Fig. 1 intervention versus control contrasts for R3-4 and R3-5.
    for col in ["b_neutral", *NEUTRAL_FEED_METRICS.values(), *POLARIZATION_METRICS]:
        mean, lo, hi, nt, ns = cluster_boot_diff(df[df.condition == "D"], df[df.condition == "A"], col, rng)
        rows.append({"contrast": "full intervention (D - A)", "metric": col,
                     "diff": mean, "ci_lo": lo, "ci_hi": hi,
                     "n_trials": nt, "n_seeds": ns, "excludes_0": (lo > 0) or (hi < 0)})
    con = pd.DataFrame(rows)
    con.to_csv(os.path.join(OUT, "contrasts.csv"), index=False)

    pd.set_option("display.width", 200, "display.max_columns", 20)
    print("\n== condition means (b, opp_follower_retention, target_rho_post, opp_impressions) ==")
    print(summ[summ.metric.isin(["b", "b_neutral", "opp_follower_retention", "target_rho_post", "opp_impressions"])]
          .pivot(index="condition", columns="metric", values="mean").loc[CONDITIONS].round(3))
    print("\n== paired contrasts on b ==")
    print(con[con.metric == "b"][["contrast", "diff", "ci_lo", "ci_hi", "n_seeds"]].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
