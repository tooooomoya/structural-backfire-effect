#!/usr/bin/env python3
"""Figure fig:doseresponse: association between hub in-degree and b.

Visualizes the data behind Table tab:doseresponse: one panel per heavy-tailed
network, one line per mu, averaged over the 5 epsilon_s values (45 conditions).

The definitions of b, the regime and the within-condition quartiles are copied
from notebooks/05_sensitivity_dose_response.ipynb (dose-response cell). Keep the
two in sync. The script aborts if it does not reproduce the table.

Usage (from anywhere):  venv/bin/python make_fig_dose_response.py
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import yaml
from scipy import stats

ROOT = Path(__file__).resolve().parents[2]
# Aggregates after the seed top-up (run_seed_topup.py): 50 seeds per condition.
# results/summary holds the older sample and does not reproduce the table.
SUMMARY_ROOT = ROOT / "results" / "seed-topup" / "summary"
OUT_PATH = ROOT / "tex" / "figures" / "dose_response_indegree.pdf"

PRE_RANGE = (19000, 19900)
POST_RANGE = (39000, 39900)
MANIP_STEP = 20000
PRE_MIN_THRESHOLD = 1.0
MU_VALUES = [0.7, 0.8, 0.9]
QUARTILES = ["Q1", "Q2", "Q3", "Q4"]

# (topology, network_params) -> column title; only the backfire-active networks.
NETWORKS = {
    ("HolmeKim", (("A", 1), ("m", 2), ("pt", 0.0))): r"HK ($p_t=0.0$)",
    ("HolmeKim", (("A", 1), ("m", 2), ("pt", 0.3))): r"HK ($p_t=0.3$)",
    ("CNNR", (("p", 0.5), ("r", 0.01))): "CNNR",
}

# Table tab:doseresponse as printed in the manuscript: (n, mean b) per quartile.
TABLE_CHECK = {"Q1": (1174, 0.018), "Q2": (1084, 0.023),
               "Q3": (1164, 0.043), "Q4": (1078, 0.149)}


def backfire_per_trial(df_post):
    """b = log(opposite growth) - log(targeted growth), per (seed, target_sign)."""
    records = []
    for (seed, sign), g in df_post.groupby(["seed", "target_sign"]):
        opp = g["far_opposite"] + g["near_opposite"]
        tgt = g["near_target"] + g["far_target"]
        pre = g["step"].between(*PRE_RANGE)
        post = g["step"].between(*POST_RANGE)
        if not pre.any() or not post.any():
            continue
        if opp[pre].mean() < PRE_MIN_THRESHOLD or tgt[pre].mean() < PRE_MIN_THRESHOLD:
            continue
        b = np.log(opp[post].mean() / opp[pre].mean()) - np.log(tgt[post].mean() / tgt[pre].mean())
        records.append({"seed": int(seed), "target_sign": float(sign), "b": b})
    return pd.DataFrame(records)


def load_trials():
    """One row per trial with b and the hub's in-degree at manipulation onset."""
    frames = []
    for cfg_path in sorted(SUMMARY_ROOT.glob("*/*/*/config.yaml")):
        cfg = yaml.safe_load(cfg_path.read_text())
        key = (cfg["topology"], tuple(sorted((cfg.get("network_params") or {}).items())))
        if key not in NETWORKS or cfg["mu"] not in MU_VALUES:
            continue
        cond = cfg_path.parent
        df_b = backfire_per_trial(pd.read_csv(cond / "post_count_100step.csv"))
        hub = pd.read_csv(cond / "target_hub_metrics_5000step.csv")
        hub = hub.loc[hub["step"] == MANIP_STEP, ["seed", "target_sign", "in_degree"]]
        hub = hub.astype({"seed": int, "target_sign": float})
        df = df_b.merge(hub, on=["seed", "target_sign"], how="inner", validate="one_to_one")
        df["network"] = NETWORKS[key]
        df["mu"] = cfg["mu"]
        df["epsilon_s"] = cfg["epsilon_s"]
        df["hash_id"] = cond.name
        frames.append(df)
    return pd.concat(frames, ignore_index=True)


def check_against_table(df):
    n_cond = df["hash_id"].nunique()
    if n_cond != 45:
        raise RuntimeError(f"expected 45 conditions, found {n_cond}")
    for q, (n_ref, mean_ref) in TABLE_CHECK.items():
        sub = df.loc[df["q"] == q, "b"]
        print(f"{q}: n={len(sub)}, mean b={sub.mean():+.3f}")
        if len(sub) != n_ref or round(sub.mean(), 3) != mean_ref:
            raise RuntimeError(f"{q} does not match Table tab:doseresponse")


def cell_estimate(sub):
    """Mean b and 95% t half-width for one condition x quartile.

    The two manipulation directions of a seed share the network realization, so
    they are averaged within seed first (effective n = number of seeds). The
    plotted mean is therefore seed-weighted and can differ slightly from a
    trial-weighted mean when only one direction of a seed falls in the quartile.
    """
    s = sub.groupby("seed")["b"].mean()
    half = stats.t.ppf(0.975, len(s) - 1) * s.sem()
    return s.mean(), half


def plot(df):
    """One panel per network, one line per mu, averaged over epsilon_s.

    Each epsilon_s condition contributes the same seed design. A point is the mean
    over seeds of the seed's average b across epsilon_s cells and directions, so
    the CI is clustered by seed (seeds are reused across conditions).
    """
    plt.rcParams.update({"font.size": 8, "pdf.fonttype": 42})
    networks = list(NETWORKS.values())
    colors = plt.cm.viridis([0.0, 0.45, 0.8])
    markers = ["o", "s", "^"]

    fig, axes = plt.subplots(1, len(networks), figsize=(6.8, 2.6), sharey=True)
    x = np.arange(len(QUARTILES))
    for ax, network in zip(axes, networks):
        for k, mu in enumerate(MU_VALUES):
            line = df[(df["network"] == network) & (df["mu"] == mu)]
            est = [cell_estimate(line[line["q"] == q]) for q in QUARTILES]
            mean, half = map(np.array, zip(*est))
            print(f"{network} mu={mu}: " + ", ".join(f"{m:+.3f}+-{h:.3f}" for m, h in zip(mean, half)))
            ax.errorbar(x + (k - 1) * 0.08, mean, yerr=half, color=colors[k], marker=markers[k],
                        ms=3.5, lw=1.1, elinewidth=0.8, capsize=1.5,
                        label=rf"$\mu_{{stub}}={mu}$")
        ax.axhline(0, color="gray", lw=0.6, ls=":")
        ax.set_title(network)
        ax.set_xticks(x, QUARTILES)
        ax.set_xlabel("Hub in-degree quartile")
    axes[0].set_ylabel(r"mean $b$")

    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=len(MU_VALUES), frameon=False)
    fig.tight_layout(rect=(0, 0, 1, 0.91))
    # CreationDate=None keeps the PDF byte-identical across reruns.
    fig.savefig(OUT_PATH, metadata={"CreationDate": None})
    print(f"saved {OUT_PATH}")


def report_epsilon_spread(df):
    """Q4 - Q1 across epsilon_s: the numbers quoted in the figure caption."""
    t = df.pivot_table(index="epsilon_s", columns="q", values="b", observed=True)
    print("Q4-Q1 by epsilon_s (pooled):", (t["Q4"] - t["Q1"]).round(3).to_dict())
    t = df.pivot_table(index=["network", "mu", "epsilon_s"], columns="q", values="b", observed=True)
    print("Q4-Q1 range across epsilon_s within each panel line:")
    print((t["Q4"] - t["Q1"]).groupby(level=[0, 1]).agg(["min", "max"]).round(3))


def main():
    df = load_trials()
    # Quartiles are formed within each condition, so differences in in-degree
    # scale between networks/parameters do not drive the trend.
    df["q"] = df.groupby("hash_id")["in_degree"].transform(
        lambda s: pd.qcut(s, 4, labels=QUARTILES))
    check_against_table(df)

    means = pd.DataFrame(  # seed-weighted, as plotted
        {h: [cell_estimate(g[g["q"] == q])[0] for q in QUARTILES]
         for h, g in df.groupby("hash_id")}, index=QUARTILES).T
    n_mono = int((means.diff(axis=1).iloc[:, 1:] > 0).all(axis=1).sum())
    print(f"Q4 > Q1: {(means['Q4'] > means['Q1']).sum()}/45; strictly monotone: {n_mono}/45")
    report_epsilon_spread(df)
    plot(df)


if __name__ == "__main__":
    main()
