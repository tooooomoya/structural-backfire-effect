"""Who authors the posts that neutral hub-followers read? Compare A vs D by author camp (fixed at onset).

Cohorts (as in analyze_feed_trace.py): neutral_followers = |opinion|<0.2 at onset and follows the target hub.
Window: steps 39000-39999 (late) and 19000-19999 (pre). Author camp from onset opinion, relative to direction s.
Reports reads per viewer, comfortable reads per viewer, and top-author concentration of the D-A increase.
"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd

root = Path("results/ablation_feed150")
seeds = json.loads((root / "selected_seeds.json").read_text())["selected"]
rows, conc = [], []
for seed in seeds:
    for d in (-1.0, 1.0):
        f = f"run_{seed}_dir_{d}"
        on = pd.read_csv(root / "D" / f / "feed_onset.csv").set_index("viewer_id")
        tgt = int(on.target_id.iloc[0])
        nf = on.index[(on.opinion.abs() < 0.2) & (on.follows_target == 1) & (on.index != tgt)]
        camp = pd.Series(np.select([on.opinion * d > 0.2, on.opinion * d < -0.2], ["target", "opposite"], "neutral"), index=on.index)
        camp[tgt] = "hub"
        per = {}
        for arm in "AD":
            t = pd.read_csv(root / arm / f / "feed_trace.csv.gz")
            t = t[(t.event == "read") & t.viewer_id.isin(nf)]
            for w in (19000, 39000):
                x = t[(t.step > w) & (t.step <= w + 1000)].copy()
                x["acamp"] = x.author_id.astype(int).map(camp).fillna("neutral")
                g = x.groupby("acamp").agg(reads=("comfortable", "size"), comf=("comfortable", "sum"))
                for c, r in g.iterrows():
                    rows.append(dict(seed=seed, dir=d, arm=arm, win=w, camp=c, reads=r.reads / len(nf), comf=r.comf / len(nf)))
                per[(arm, w)] = x.groupby(x.author_id.astype(int)).size()
        inc = per[("D", 39000)].sub(per[("A", 39000)], fill_value=0)
        pos = inc[(inc > 0) & (inc.index != tgt)].sort_values(ascending=False)
        if len(pos):
            conc.append(dict(seed=seed, dir=d, top1=pos.iloc[0] / pos.sum(), top3=pos.iloc[:3].sum() / pos.sum(),
                             n_pos=len(pos), top_camp=camp[pos.index[0]], top_in_neutral=camp[pos.index[0]] == "neutral"))
df = pd.DataFrame(rows)
df.to_csv(root / "summary/feed_by_author_camp.csv", index=False)
rng = np.random.default_rng(42)
w = df[df.win == 39000].pivot_table(index=["seed", "dir", "camp"], columns="arm", values=["reads", "comf"], fill_value=0)
w.columns = [f"{a}_{b}" for a, b in w.columns]; w = w.reset_index()
w["dreads"] = w.reads_D - w.reads_A; w["dcomf"] = w.comf_D - w.comf_A
out = []
for c, g in w.groupby("camp"):
    for m in ("reads_A", "reads_D", "dreads", "comf_A", "comf_D", "dcomf"):
        bys = g.groupby("seed")[m].mean().to_numpy()
        bs = rng.choice(bys, (5000, len(bys))).mean(1)
        out.append((c, m, bys.mean(), *np.quantile(bs, [.025, .975])))
print(pd.DataFrame(out, columns=["author_camp", "metric", "mean_per_viewer", "lo", "hi"]).round(3).to_string())
c = pd.DataFrame(conc); c.to_csv(root / "summary/feed_author_concentration.csv", index=False)
print(c[["top1", "top3", "n_pos"]].describe().round(3)); print(c.top_camp.value_counts())
