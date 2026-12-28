"""Read-only checks on saved supplemental results plus paired stress intervals."""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from src.detection import research_phase_7_3a_bank as bank
from src.detection import research_phase_7_3a_calendar as calendar
from src.detection import research_phase_7_3a_data as data
from src.detection import research_phase_7_3a_metrics as metrics
from src.detection.research_phase_7_2a import digest, read, save
from src.detection.research_phase_7_3a_verify import check_metrics


def load_csv(folder, filename):
    return pd.read_csv(folder / filename, dtype={"consumer_id": str}, float_precision="round_trip")


def gap_intervals(original, altered, rows):
    y = original.target_label.to_numpy()
    _, group = np.unique(original.audit_group, return_inverse=True)
    n = int(group.max()) + 1
    for row in rows.itertuples():
        name = row.gap + "_" + row.model
        clean = metrics.Ranked(y, original[row.model].to_numpy(), original[row.model + "_flag"].to_numpy())
        changed = metrics.Ranked(y, altered[name].to_numpy(), altered[name + "_flag"].to_numpy())
        rng = np.random.default_rng(metrics.SEED)
        samples = []
        for _ in range(metrics.DRAWS):
            w = np.bincount(rng.integers(n, size=n), minlength=n)[group]
            samples.append(np.subtract(changed.draw(w),clean.draw(w)))
        bounds = np.percentile(samples,[2.5,97.5],axis=0)
        unit = np.ones(len(y),int)
        difference = np.subtract(changed.draw(unit), clean.draw(unit))
        np.testing.assert_allclose(difference[0], row.delta_ap, atol=1e-12)
        for j, metric in enumerate(metrics.FIELDS):
            yield dict(gap=row.gap, model=row.model, metric=metric, estimate=difference[j],
                       lo=bounds[0,j],hi=bounds[1,j],draws=metrics.DRAWS)


def review(out):
    controls = out / "calendar_controls"
    gaps = out / "history_gaps"
    for path in (out,controls,gaps):
        if any(digest(path/file) != h for file,h in read(path/"results.json")["outputs"].items()):
            raise ValueError("Changed result tables")
    if read(out / "resources.json")["status"] != "study complete":
        raise ValueError("Incomplete experiments")
    membership, _, _, raw = data.load(out)
    verified = 0
    for cohort,prefix in (("year",""), ("common","matched_")):
        frame = bank.cohort(membership,cohort)
        baseline = load_csv(out,cohort+"_predictions.csv")
        extra = load_csv(controls,prefix+"predictions.csv")
        pd.testing.assert_frame_equal(frame.reset_index(drop=True),baseline[frame.columns])
        pd.testing.assert_frame_equal(baseline[extra.columns[:3]],extra[extra.columns[:3]])
        joined = pd.concat([baseline,extra[[c for c in extra if c not in baseline]]],axis=1)
        rows = load_csv(controls,prefix+"comparison.csv")
        for label,slice_rows in rows.groupby("group"):
            if label in ("seen","unseen"):
                subset = joined[(joined.same_mask_in_train > 0) == (label=="seen")]
            elif label == "all":
                subset = joined
            else:
                subset = joined[joined.phase_7_partition==label]
            check_metrics(slice_rows,subset,cohort)
            verified += len(slice_rows)
    # The second iteration of the loop leaves the common cohort and its matched controls.
    altered = load_csv(gaps,"predictions.csv")
    pd.testing.assert_frame_equal(joined[altered.columns[:3]], altered[altered.columns[:3]])
    rows = load_csv(gaps,"comparison.csv")
    indexed = rows.assign(model=rows.gap + "_" + rows.model)
    check_metrics(indexed[indexed.fold=="all"].drop(columns="fold"),altered,"matched gaps")
    check_metrics(indexed[indexed.fold!="all"],altered,"matched gaps")
    verified += len(rows)
    folder = out / "review"
    folder.mkdir(exist_ok=True)
    intervals = gap_intervals(joined,altered,rows[rows.fold=="all"])
    pd.DataFrame(intervals).to_csv(folder / "paired_gap_changes.csv",index=False)
    keys, clusters, _ = calendar.calendar_groups(frame,np.isfinite(raw[frame.index.to_numpy()]))
    arms = {a:(joined[a].to_numpy(),joined[a+"_flag"].to_numpy()) for a in
            ("365_fixed_72a","365_tree","730_tree","1035_tree","1035_tree_mask","1035_tree_shuffle731")}
    y = frame.target_label.to_numpy()
    points = {a:metrics.measure(y,*v) for a,v in arms.items()}
    intervals = metrics.uncertainty(y,clusters,arms,points)
    pd.DataFrame(intervals).to_csv(folder / "calendar_intervals.csv",index=False)
    summary = dict(supplemental_metric_sets=verified, calendars=int(keys.max()+1),
                   clusters=len(np.unique(clusters)), largest=int(np.bincount(clusters).max()),
                   source=digest(Path(__file__)), outputs={p.name:digest(p) for p in folder.glob("*.csv")})
    save(folder / "review.json",summary)
    print(summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id",required=True)
    with threadpool_limits(limits=bank.THREADS):
        review(data.run_path(parser.parse_args().run_id))
