"""Realized comfortable-read rate of opposing-camp viewers (fixed at onset), split by following the target hub.
Windows 19000-19999 (pre) and 39000-39999 (late); A vs D; seed-cluster bootstrap CI (paired by seed)."""
import json, numpy as np, pandas as pd
from pathlib import Path
root=Path("results/ablation_feed150"); seeds=json.loads((root/"selected_seeds.json").read_text())["selected"]
rows=[]
for s in seeds:
  for d in (-1.0,1.0):
    f=f"run_{s}_dir_{d}"; on=pd.read_csv(root/"D"/f/"feed_onset.csv").set_index("viewer_id"); tgt=int(on.target_id.iloc[0])
    opp=(on.opinion*d<=-0.2)&(on.index!=tgt)
    coh={"opp_followers":on.index[opp&(on.follows_target==1)],"opp_nonfollowers":on.index[opp&(on.follows_target==0)]}
    for arm in "AD":
      t=pd.read_csv(root/arm/f/"feed_trace.csv.gz",usecols=["event","step","viewer_id","comfortable"]); t=t[t.event=="read"]
      for c,ids in coh.items():
        for w in (19000,39000):
          x=t[t.viewer_id.isin(ids)&(t.step>w)&(t.step<=w+1000)]
          rows.append(dict(seed=s,dir=d,arm=arm,cohort=c,win=w,reads=len(x),comf=x.comfortable.sum(),n=len(ids)))
df=pd.DataFrame(rows); df.to_csv(root/"summary/feed_opposing_by_following.csv",index=False)
df["rate"]=df.comf/df.reads
rng=np.random.default_rng(42)
print(df.groupby(["cohort","arm","win"])[["n","reads","rate"]].mean().round(3))
for c,g in df.groupby("cohort"):
  p=g.pivot_table(index=["seed","dir"],columns=["arm","win"],values="rate").dropna()
  for name,v in (("D-A late",p[("D",39000)]-p[("A",39000)]),("D change - A change",(p[("D",39000)]-p[("D",19000)])-(p[("A",39000)]-p[("A",19000)]))):
    b=v.groupby("seed").mean().to_numpy(); bs=rng.choice(b,(5000,len(b))).mean(1)
    print(c,name,round(b.mean(),3),np.quantile(bs,[.025,.975]).round(3))
