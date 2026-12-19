"""Why do neutral hub-followers read fewer (mostly uncomfortable) posts in D than in A?
Decompose late-window (39000-40000) reads of neutral followers of the target hub by SENDER (the followee
through whom the post arrived): number of distinct senders per viewer, reads per sender, by sender camp
(onset opinion, relative to direction). Output printed + results/ablation_feed150/summary/feed_by_sender_camp.csv"""
import json, numpy as np, pandas as pd
from pathlib import Path
root=Path("results/ablation_feed150"); seeds=json.loads((root/"selected_seeds.json").read_text())["selected"]
rows=[]
for seed in seeds:
  for d in (-1.0,1.0):
    f=f"run_{seed}_dir_{d}"; on=pd.read_csv(root/"D"/f/"feed_onset.csv").set_index("viewer_id"); tgt=int(on.target_id.iloc[0])
    nf=on.index[(on.opinion.abs()<0.2)&(on.follows_target==1)&(on.index!=tgt)]
    camp=pd.Series(np.select([on.opinion*d>0.2,on.opinion*d<-0.2],["target","opposite"],"neutral"),index=on.index); camp[tgt]="hub"
    for arm in "AD":
      t=pd.read_csv(root/arm/f/"feed_trace.csv.gz",usecols=["event","step","viewer_id","author_id","sender_id","comfortable"])
      t=t[(t.event=="read")&t.viewer_id.isin(nf)&(t.step>39000)&(t.step<=40000)&(t.sender_id!=tgt)].copy()
      t["scamp"]=t.sender_id.map(camp)
      t["repost"]=t.sender_id!=t.author_id
      for c,g in t.groupby("scamp"):
        rows.append(dict(seed=seed,dir=d,arm=arm,scamp=c,reads=len(g)/len(nf),comf=g.comfortable.sum()/len(nf),
          senders=g.groupby("viewer_id").sender_id.nunique().sum()/len(nf),repost_reads=g.repost.sum()/len(nf)))
df=pd.DataFrame(rows); df.to_csv(root/"summary/feed_by_sender_camp.csv",index=False)
m=df.groupby(["scamp","arm"])[["reads","comf","senders","repost_reads"]].mean().round(2); print(m)
