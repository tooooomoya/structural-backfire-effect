"""Summarize paired A/D feed traces using viewer cohorts fixed at intervention onset."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd


def select_cohorts(onset, direction):
    target = int(onset["target_id"].iloc[0])
    neutral = onset["opinion"].between(-0.2, 0.2, inclusive="neither")
    follows = onset["follows_target"].eq(1)
    return pd.Series(
        np.select(
            [
                onset.index == target,
                neutral & follows,
                neutral & ~follows,
                follows & (direction * onset["opinion"] <= -0.2),
            ],
            ["excluded", "neutral_followers", "neutral_nonfollowers", "opposing_followers"],
            default="excluded",
        ),
        index=onset.index,
    )


def read_trial(trial, cohorts, target, events, trace):
    reads = trace.loc[trace["event"].eq("read")].copy()
    reads["cohort"] = reads["viewer_id"].map(cohorts)
    reads = reads.loc[reads["cohort"].ne("excluded")].copy()
    reads["route"] = np.select(
        [reads["sender_id"].eq(target) & reads["author_id"].eq(target),
         reads["sender_id"].eq(target)],
        ["hub_original", "hub_repost"],
        default="other",
    )
    reads["window"] = (reads["step"].clip(upper=39999) // 1000) * 1000
    time = aggregate_reads(reads, "window")

    relative = reads["step"] - reads["viewer_id"].map(events)
    before = relative.between(-1000, -1)
    after = relative.between(1, 1000)
    event_reads = reads.loc[(before | after) & reads["cohort"].eq("neutral_followers")].copy()
    event_reads["period"] = np.where(before.loc[event_reads.index], "before", "after")
    event_time = aggregate_reads(event_reads, "period")

    snapshots = []
    for path in sorted(trial.glob("agents/agents_step_*.csv")):
        snapshot = pd.read_csv(path, usecols=["id", "postProb"])
        snapshot["cohort"] = snapshot["id"].map(cohorts)
        snapshot = snapshot.loc[snapshot["cohort"].ne("excluded")]
        summary = snapshot.groupby("cohort")["postProb"].agg(mean_post_probability="mean", users="size")
        snapshots.append(summary.assign(step=int(path.stem.rsplit("_", 1)[-1])).reset_index())
    return time, event_time, pd.concat(snapshots, ignore_index=True)


def aggregate_reads(reads, window):
    counts = reads.groupby(["cohort", window, "route"]).agg(
        reads=("comfortable", "size"),
        comfortable_reads=("comfortable", "sum"),
        distance_sum=("opinion_distance", "sum"),
    ).reset_index()
    counts["cohort_total_reads"] = counts.groupby(["cohort", window])["reads"].transform("sum")
    counts["route_comfort_rate"] = counts["comfortable_reads"] / counts["reads"]
    counts["comfort_rate_contribution"] = counts["comfortable_reads"] / counts["cohort_total_reads"]
    return counts


def paired_contrasts(counts, window, before, after):
    keys = ["condition", "seed", "direction", "cohort", window]
    counts = counts.loc[counts[window].isin([before, after])]
    total = counts.groupby(keys)[["reads", "comfortable_reads"]].sum()
    measures = (total["comfortable_reads"] / total["reads"]).to_frame("comfort_rate")
    by_route = counts.pivot(index=keys, columns="route", values="comfort_rate_contribution")
    for route in ("hub_original", "hub_repost", "other"):
        measures[route] = by_route[route].fillna(0) if route in by_route else 0.0

    rng = np.random.default_rng(42)
    rows = []
    for cohort, group in measures.reset_index().groupby("cohort"):
        for metric in measures.columns:
            wide = group.pivot(index=["seed", "direction"], columns=["condition", window], values=metric)
            cells = [("A", before), ("D", before), ("A", after), ("D", after)]
            wide = wide.reindex(columns=pd.MultiIndex.from_tuples(cells)).dropna()
            if wide.empty:
                continue
            a_before, d_before, a_after, d_after = (wide[cell] for cell in cells)
            for name, differences in (
                ("D_minus_A_after", d_after - a_after),
                ("D_minus_A_change", (d_after - d_before) - (a_after - a_before)),
            ):
                by_seed = differences.groupby("seed").mean().to_numpy()
                bootstrap = rng.choice(by_seed, size=(10000, len(by_seed)), replace=True).mean(axis=1)
                lo, hi = np.quantile(bootstrap, [0.025, 0.975])
                rows.append(dict(cohort=cohort, metric=metric, contrast=name, estimate=by_seed.mean(),
                                 ci_lo=lo, ci_hi=hi, seeds=len(by_seed), trials=len(wide)))
    columns = ["cohort", "metric", "contrast", "estimate", "ci_lo", "ci_hi", "seeds", "trials"]
    return pd.DataFrame(rows, columns=columns)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="directory with A and D trial directories")
    parser.add_argument("seeds", type=Path, help="JSON with the selected seed IDs")
    args = parser.parse_args()
    frames = {name: [] for name in ("feed_by_window", "feed_around_unfollow", "posting_probability", "unfollows")}
    for seed in json.loads(args.seeds.read_text())["selected"]:
        for direction in (-1.0, 1.0):
            folder = f"run_{seed}_dir_{direction}"
            paths = {arm: args.root / arm / folder for arm in ("A", "D")}
            onset = {arm: pd.read_csv(path / "feed_onset.csv").set_index("viewer_id") for arm, path in paths.items()}
            pd.testing.assert_frame_equal(onset["A"], onset["D"])
            cohorts = select_cohorts(onset["D"], direction)
            target = int(onset["D"]["target_id"].iloc[0])

            trace_d = pd.read_csv(paths["D"] / "feed_trace.csv.gz")
            unfollows = trace_d.loc[trace_d["event"].eq("unfollow"), ["viewer_id", "step"]]
            # Use D's first hub-unfollow time in both arms for the paired event windows.
            events = unfollows.groupby("viewer_id")["step"].min()
            # Keep the full before/after windows in the observed range.
            events = events.loc[events.between(20001, 39000)]
            frames["unfollows"].append(
                unfollows.assign(seed=seed, direction=direction, cohort=unfollows["viewer_id"].map(cohorts))
            )
            for arm, path in paths.items():
                trace = trace_d if arm == "D" else pd.read_csv(path / "feed_trace.csv.gz")
                time, around, post = read_trial(path, cohorts, target, events, trace)
                for name, frame in zip(("feed_by_window", "feed_around_unfollow", "posting_probability"), (time, around, post)):
                    frames[name].append(frame.assign(condition=arm, seed=seed, direction=direction))

    output = args.root / "summary"
    output.mkdir(exist_ok=True)
    tables = {name: pd.concat(parts, ignore_index=True) for name, parts in frames.items()}
    tables["feed_window_contrasts"] = paired_contrasts(
        tables["feed_by_window"], "window", 19000, 39000)
    tables["feed_unfollow_contrasts"] = paired_contrasts(
        tables["feed_around_unfollow"], "period", "before", "after")
    for name, table in tables.items():
        table.to_csv(output / f"{name}.csv", index=False)


if __name__ == "__main__":
    main()
