#!/usr/bin/env python3
"""Plot underlying opinion variance and edge-level opinion disagreement (Fig. 3)."""
from pathlib import Path
import xml.etree.ElementTree as ET

import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from matplotlib.ticker import FixedLocator
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RUNS = ROOT / "results" / "ablation_seed150"
SUMMARY = RUNS / "summary"
OUT_PDF = ROOT / "tex" / "figures" / "opinion_polarization_evolution.pdf"

GEXF_STEPS = [0, 5000, 10000, 15000, 20000, 25000, 30000, 35000, 40000]
N_BOOT = 5000


def load_opinion_variance(seeds: list[int]) -> pd.DataFrame:
    cache = SUMMARY / "opinion_var_500.csv"
    if cache.exists():
        return pd.read_csv(cache)

    rows = []
    for cond in ("A", "D"):
        for s in seeds:
            for d in (1.0, -1.0):
                mdir = RUNS / cond / f"run_{s}_dir_{d:.1f}" / "metrics"
                for start in range(0, 40000, 1000):
                    p = mdir / f"result_{start}_{start + 999}.csv"
                    with p.open() as f:
                        f.readline()
                        for idx_line, line in enumerate(f):
                            if idx_line in (0, 500):
                                parts = line.split(",", 3)
                                rows.append({
                                    "cond": cond, "seed": s, "dir": d,
                                    "step": int(parts[0]), "var": float(parts[1]),
                                })
                p_end = mdir / "result_40000_40000.csv"
                with p_end.open() as f:
                    f.readline()
                    parts = f.readline().split(",", 3)
                    rows.append({
                        "cond": cond, "seed": s, "dir": d,
                        "step": int(parts[0]), "var": float(parts[1]),
                    })
    df = pd.DataFrame(rows)
    SUMMARY.mkdir(parents=True, exist_ok=True)
    df.to_csv(cache, index=False)
    return df


def _parse_gexf_msq(gexf_path: Path) -> float:
    root = ET.parse(gexf_path).getroot()
    ns = {"g": root.tag.split("}")[0].strip("{")} if "}" in root.tag else {}
    p = "g:" if ns else ""
    op_map: dict[int, float] = {}
    for node in root.findall(f".//{p}node", ns):
        nid = int(node.attrib["id"])
        for av in node.findall(f".//{p}attvalue", ns):
            if av.attrib.get("for") == "opinion":
                op_map[nid] = float(av.attrib["value"])
                break
    diffs = np.fromiter(
        (op_map[int(e.attrib["source"])] - op_map[int(e.attrib["target"])] for e in root.findall(f".//{p}edge", ns)),
        dtype=float,
    )
    return float(np.mean(diffs ** 2))


def load_edge_disagreement(seeds: list[int]) -> pd.DataFrame:
    cache = SUMMARY / "edge_disagreement_5000.csv"
    if cache.exists():
        return pd.read_csv(cache)

    rows = []
    for cond in ("A", "D"):
        for s in seeds:
            for d in (1.0, -1.0):
                base = RUNS / cond / f"run_{s}_dir_{d:.1f}" / "GEXF" / "lambda_0.0"
                for st in GEXF_STEPS:
                    rows.append({
                        "cond": cond, "seed": s, "dir": d,
                        "step": st, "msq": _parse_gexf_msq(base / f"step_{st}.gexf"),
                    })
    df = pd.DataFrame(rows)
    SUMMARY.mkdir(parents=True, exist_ok=True)
    df.to_csv(cache, index=False)
    return df


def summarize_seed_bootstrap(df: pd.DataFrame, col: str, rng: np.random.Generator):
    sm = df.groupby(["cond", "step", "seed"])[col].mean().reset_index()
    out = {}
    for cond in ("A", "D"):
        sub = sm[sm["cond"] == cond]
        steps = sorted(sub["step"].unique())
        means, los, his = [], [], []
        for st in steps:
            v = sub[sub["step"] == st][col].to_numpy()
            idx = rng.integers(0, len(v), size=(N_BOOT, len(v)))
            bm = v[idx].mean(axis=1)
            means.append(v.mean())
            los.append(np.percentile(bm, 2.5))
            his.append(np.percentile(bm, 97.5))
        out[cond] = (np.array(steps), np.array(means), np.array(los), np.array(his))
    return out


def main() -> None:
    seeds = [int(x) for x in (RUNS / "seeds.txt").read_text().split()]
    rng = np.random.default_rng(42)

    var_s = summarize_seed_bootstrap(load_opinion_variance(seeds), "var", rng)
    msq_s = summarize_seed_bootstrap(load_edge_disagreement(seeds), "msq", rng)

    plt.rcParams.update({
        "font.size": 10,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "pdf.fonttype": 42,
    })
    fig, axes = plt.subplots(2, 1, figsize=(6.8, 5.4), sharex=True)
    c_manip, c_ctrl = "#1f639a", "#555555"

    ax = axes[0]
    for cond, label, col, ls in [("D", "Manipulation (A)", c_manip, "-"), ("A", "Control (C)", c_ctrl, "--")]:
        st, m, lo, hi = var_s[cond]
        ax.plot(st, m, color=col, ls=ls, lw=2.0, label=label)
        ax.fill_between(st, lo, hi, color=col, alpha=0.18, lw=0)
    ax.axvline(20000, color="#666666", ls="--", lw=1.0)
    ax.text(19400, 0.180, "Onset", ha="right", va="bottom", color="#555555", fontsize=9)
    ax.set_ylabel(r"Opinion variance ($\sigma^2_{\mathrm{opinion}}$)")
    ax.set_title("(a) Underlying opinion distribution variance", loc="left", fontweight="bold", fontsize=10.5)
    ax.grid(axis="y", alpha=0.25)

    handles, labels = ax.get_legend_handles_labels()
    handles.append(Patch(facecolor="#888888", alpha=0.25, edgecolor="none"))
    labels.append("95% CI (seed bootstrap)")
    ax.legend(handles, labels, frameon=False, loc="lower right", fontsize=9)

    ax = axes[1]
    for cond, label, col, ls in [("D", "Manipulation (A)", c_manip, "-"), ("A", "Control (C)", c_ctrl, "--")]:
        st, m, lo, hi = msq_s[cond]
        ax.plot(st, m, color=col, ls=ls, lw=2.0, marker="o", ms=3.5, label=label)
        ax.fill_between(st, lo, hi, color=col, alpha=0.22, lw=0)
    ax.set_yscale("log")
    ax.set_ylim(0.125, 0.68)
    yticks = [0.14, 0.16, 0.20, 0.30, 0.45, 0.60]
    ax.yaxis.set_major_locator(FixedLocator(yticks))
    ax.set_yticklabels([f"{y:.2f}" for y in yticks])
    ax.minorticks_off()
    ax.axvline(20000, color="#666666", ls="--", lw=1.0)
    ax.set_ylabel(r"Mean $(O_i - O_j)^2$ (log scale)")
    ax.set_xlabel("Simulation step")
    ax.set_title("(b) Edge-level opinion disagreement across follow ties", loc="left", fontweight="bold", fontsize=10.5)
    ax.grid(axis="y", alpha=0.25)
    ax.set_xticks(range(0, 40001, 5000))
    ax.set_xticklabels([f"{x:,}" for x in range(0, 40001, 5000)])
    ax.set_xlim(-500, 40500)

    fig.tight_layout()
    OUT_PDF.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT_PDF, bbox_inches="tight")
    print(f"Saved: {OUT_PDF}")


if __name__ == "__main__":
    main()
