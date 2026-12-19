"""R3-6: choose 50 seeds per robustness condition, nested on the main-experiment seeds.

A seed is eligible for a condition when both directions ran to completion (a manipulation target
existed at the onset step). Each condition keeps the main-experiment seeds that are eligible for it
and fills up to 50 by uniform random draws, without replacement, from its remaining eligible seeds
among the 150 candidates (fixed RNG seed, one stream per condition).
Writes results/robustness_seed150/seed_selection_mainseeds.json.
"""
import glob, json, os, re
import numpy as np
import analyze_ablation as aa

ROOT = "results/robustness_seed150"
MAIN = json.load(open("results/ablation_feed150/selected_seeds.json"))["selected"]
N_SEEDS, RNG_SEED = 50, 20261217
TAGS = ["D", "N500", "N2000", "S5", "S20", "S40", "DL005", "DL02", "DL05"]


def eligible(tag):
    ok = {}
    for d in glob.glob(os.path.join(ROOT, tag, "run_*_dir_*")):
        seed = int(re.match(r"run_(\d+)_dir_", os.path.basename(d)).group(1))
        ok.setdefault(seed, []).append(aa.completed_run(d))
    return sorted(s for s, v in ok.items() if len(v) == 2 and all(v))


out = {}
for i, tag in enumerate(TAGS):
    valid = eligible(tag)
    kept = [s for s in MAIN if s in valid]
    rest = [s for s in valid if s not in kept]
    rng = np.random.default_rng([RNG_SEED, i])
    add = sorted(rng.choice(rest, size=max(0, N_SEEDS - len(kept)), replace=False).tolist()) if rest else []
    out[tag] = {"n_eligible": len(valid), "kept_from_main": len(kept), "added_random": len(add),
                "selected": sorted(kept + add)}
    print(tag, out[tag]["n_eligible"], len(kept), len(add), len(out[tag]["selected"]))
json.dump({"rng_seed": RNG_SEED, "rule": "main seeds eligible for the condition + uniform random fill "
           "from the remaining eligible seeds of the 150 candidates", "conditions": out},
          open(os.path.join(ROOT, "seed_selection_mainseeds.json"), "w"), indent=1)
