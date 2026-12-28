"""Outcome-blind eligibility and component audit. No model or outcome readers here."""
from dataclasses import dataclass
import hashlib
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import DisjointSet

from src.detection.research_data import history_fingerprint
from src.detection.research_phase_7_2a import FOLDS, ROOT, STUDIES
from src.detection.research_phase_7_3a_data import CALENDAR, eligibility, links, representation

BASE = STUDIES / "phase-6-1-results"
SPLIT = STUDIES / "phase-7-1-foundation/sgcc_frozen_manifest.csv"
A = STUDIES / "phase-7-3a-sequences"
B = STUDIES / "phase-7-3b-masked"
RAW = ROOT / "data/raw"
YEAR_2015 = pd.date_range("2015-01-01", "2015-12-31")
SCOPES = ("12", "02", "01")
COHORTS = ("confirmation", "historical", "external")
KEYS = ["consumer_id", "history_group", "partition", "exclusion"]


def metadata(file: Path, columns):
    # Never ask the CSV reader for a target, an error marker or a prediction.
    if set(columns) - set(KEYS + ["legacy_partition", "component", "phase_7_partition",
                                 "audit_group", "quarantine", "eligible_1035"]):
        raise ValueError("Non-audit field")
    t = pd.read_csv(file, usecols=columns, dtype=str, keep_default_na=False)
    if (t.consumer_id == "").any() or t.consumer_id.duplicated().any():
        raise ValueError("Empty or duplicate consumer key")
    return t.set_index("consumer_id").sort_index()


def manifests():
    a = metadata(SPLIT, KEYS + ["legacy_partition", "component", "phase_7_partition"])
    primary = metadata(BASE / "primary_split.csv", KEYS)
    legacy = metadata(BASE / "historical_seed42_split.csv", ["consumer_id", "partition"])
    if not primary.equals(a[primary.columns]) or not legacy.partition.equals(a.legacy_partition):
        raise ValueError("Historical split disagreement")
    hist = a.partition.eq("holdout") | a.legacy_partition.eq("holdout")
    if not hist.equals(a.phase_7_partition.eq("designated_holdout")):
        raise ValueError("Holdout union changed")
    dev = metadata(A / "membership.csv", ["consumer_id", "phase_7_partition", "history_group",
                                         "component", "quarantine", "audit_group", "eligible_1035"])
    part = a.phase_7_partition.isin(FOLDS)
    if not a.loc[part, ["phase_7_partition", "history_group", "component"]].equals(
            dev[["phase_7_partition", "history_group", "component"]]):
        raise ValueError("Unexpected development lineage")
    if len(dev) != 21445 or dev.quarantine.eq("True").sum() != 281:
        raise ValueError("Development quarantine changed")
    b = metadata(BASE / "external_manifest.csv", KEYS)
    if not b.partition.eq("external").equals(b.exclusion.eq("")):
        raise ValueError("External eligibility disagreement")
    return a, b, dev


def readings(path, manifest, external=False):
    """Project only meter ID and date columns. Verify every final-year fingerprint."""
    dates = YEAR_2015 if external else CALENDAR
    with path.open("rb") as stream:
        fields = stream.readline().decode("ascii").strip().split(",")
    names = fields[1:-1] if external else fields[2:]
    if fields[0] != "CONS_NO" or fields[-1 if external else 1] != (
            "CHK_STATE" if external else "FLAG"):
        raise ValueError("Unexpected raw schema")
    parsed = pd.to_datetime(names, format="%d-%m-%y" if external else "%Y/%m/%d")
    if parsed.has_duplicates or not parsed.difference(dates).empty or list(dates.difference(parsed)) != (
            [] if external else [pd.Timestamp("2016-09-18")]):
        raise ValueError("Unexpected date grid")
    slots = dates.get_indexer(parsed)
    matrix = np.full((len(manifest), len(dates)), np.nan)
    seen = np.zeros(len(manifest), dtype=np.int32)
    invalid = 0
    with pd.read_csv(path, usecols=["CONS_NO", *names], dtype={"CONS_NO": str},
                     chunksize=1000) as reader:
        for batch in reader:
            ids = batch.CONS_NO.fillna("").str.strip()
            keep = ~ids.str.lower().isin(["", "nan", "none"])
            invalid += int((~keep).sum())
            ix = manifest.index.get_indexer(ids[keep])
            if (ix < 0).any():
                raise ValueError("Unknown raw ID")
            x = batch.loc[keep, names].apply(pd.to_numeric, errors="coerce").to_numpy(float)
            matrix[np.ix_(ix, slots)] = np.where(np.isfinite(x), x, np.nan)
            np.add.at(seen, ix, 1)
    if invalid != int(external) or not (seen == 1).all():
        raise ValueError("Missing or duplicate raw record")
    if any(history_fingerprint(x) != k for x, k in zip(matrix[:, -365:], manifest.history_group)):
        raise ValueError("History mismatch")
    if not np.array_equal(np.isfinite(matrix[:, -365:]).sum(1) >= 183, manifest.exclusion.eq("")):
        raise ValueError("Coverage disagreement")
    return matrix


def group_ids(union, n):
    # Canonical representatives independent of union order.
    members = [union[i] for i in range(n)]
    minimum = {}
    return np.array([minimum.setdefault(c, i) for i, c in enumerate(members)])


def audit_links(a, b, dev, xa, xb):
    """Use the uncapped four-block search. Never use a cross-source link to pool data."""
    n, m = len(a), len(b)
    union = DisjointSet(range(n + m))
    for groups, positions in [(a.groupby("component").indices, np.arange(n)),
                              (dev.groupby("audit_group").indices, a.index.get_indexer(dev.index))]:
        for group in groups.values():
            for pos in group[1:]:
                union.merge(positions[group[0]], positions[pos])
    source = np.arange(n + m) >= n
    for i in np.flatnonzero(b.index.isin(a.index)):
        union.merge(n + i, a.index.get_loc(b.index[i]))
    details = {"literal_cross_source_ids": int(b.index.isin(a.index).sum())}
    relative = np.vstack([xa[:, -365:], xb])
    folds = a.phase_7_partition.isin(FOLDS).to_numpy()
    retained = a.index.isin(dev.index[dev.quarantine.eq("False")])
    # Every <=3-mismatch pair on 730 or 1035 raw or signed-log days must also
    # match on the final 365. Include normalized 365 as an extra guard.
    for mode in ("raw", "absolute", "shape"):
        x = relative if mode == "raw" else representation(relative, mode)
        stats, _ = links(x, source, np.arange(n + m), union.merge)
        g = group_ids(union, n + m)[:n]
        for role in ("confirmation", "designated_holdout"):
            rows = a.phase_7_partition.eq(role).to_numpy() & a.exclusion.eq("").to_numpy()
            stats[role] = {"linked_to_all_development": int((rows & np.isin(g, g[folds])).sum()),
                           "linked_to_retained_development": int((rows & np.isin(g, g[retained])).sum()),
                           "exact_final_year_with_development": int((rows & a.history_group.isin(
                               a.history_group[folds])).sum())}
        details["relative_" + mode] = stats
    del relative, x
    # External 2015 coincides with part of SGCC's long window. This search
    # flags external collisions only. Unrelated A rows keep their own groups.
    aligned = np.vstack([xa[:, CALENDAR.year == 2015], xb])
    cross = DisjointSet(range(n + m))
    for mode in ("raw", "absolute"):
        x = aligned if mode == "raw" else representation(aligned, mode)
        stats, _ = links(x, source, np.arange(n + m), cross.merge)
        details["aligned_" + mode] = stats
    aligned_ids = group_ids(cross, n + m)
    groups = group_ids(union, n + m)
    return groups[:n], groups[n:], aligned_ids[n:] < n, details


def route(cohort, member):
    key = f"gridguard-7.7/{cohort}/{member}".encode()
    return SCOPES[int.from_bytes(hashlib.sha256(key).digest()[:8], "big") % len(SCOPES)]


def clearance(a, ga, gb, aligned):
    part = a.phase_7_partition
    exposed = np.isin(ga, ga[part.isin(FOLDS)])
    confirm = part.eq("confirmation").to_numpy()
    hist = part.eq("designated_holdout").to_numpy()
    collision = np.isin(ga, np.intersect1d(ga[confirm], ga[hist]))
    contaminated = np.isin(gb, ga) | np.isin(gb, gb[aligned])
    return exposed, collision, contaminated


@dataclass
class Track:
    cohort: str
    width: int
    ids: np.ndarray
    groups: np.ndarray
    scopes: np.ndarray
    raw: np.ndarray
    calendar: pd.DatetimeIndex
    coverage: dict

    @property
    def name(self):
        return f"{self.cohort}_{self.width}"

    def fingerprint(self):
        h = hashlib.sha256()
        for row in zip(self.ids, self.groups, self.scopes, strict=True):
            h.update((",".join(row) + "\n").encode("ascii"))
        return h.hexdigest()


def track(cohort, width, manifest, matrix, groups, eligible, coverage):
    pos = np.flatnonzero(eligible)
    ids = manifest.index.to_numpy()
    names = ids[pd.Series(np.arange(len(ids))).groupby(groups).transform("min").to_numpy()[pos]]
    scopes = np.array([route(cohort, k) for k in names])
    dates = YEAR_2015 if cohort == "external" else CALENDAR
    return Track(cohort, width, ids[pos], names, scopes, matrix[pos, -width:], dates[-365:], coverage)


def build():
    a, b, dev = manifests()
    xa = readings(RAW / "data.csv", a)
    xb = readings(RAW / "Electricity_Theft_Data.csv", b, True)
    ga, gb, aligned, links_report = audit_links(a, b, dev, xa, xb)
    exposed, collision, contaminated = clearance(a, ga, gb, aligned)
    masks = {w: ok for w, _, _, ok in eligibility(xa)}
    if not np.array_equal(masks[1035][a.index.get_indexer(dev.index)], dev.eligible_1035.eq("True")):
        raise ValueError("Long-window eligibility drift")
    report = dict(links=links_report, tracks={}, historical={}, development_exclusions=281,
                  eligible_external_aligned_links=int((aligned & b.exclusion.eq("")).sum()),
                  eligible_external_relative_links=int((np.isin(gb, ga) & b.exclusion.eq("")).sum()))
    tracks = []
    for name in COHORTS:
        external = name == "external"
        frame, values, groups = (b, xb, gb) if external else (a, xa, ga)
        designated = (np.ones(len(b), dtype=bool) if external else a.phase_7_partition.eq(
            "confirmation" if name == "confirmation" else "designated_holdout").to_numpy())
        eligible = designated & frame.exclusion.eq("").to_numpy()
        blocked = contaminated if external else exposed | collision
        for width in ((365,) if external else (365, 1035)):
            enough = eligible if external else eligible & masks[width]
            keep = enough & ~blocked
            total = int(designated.sum()) + int(external)  # includes B's invalid ID
            coverage = dict(source_rows=total, valid_ids=int(designated.sum()),
                            year_eligible=int(eligible.sum()), history_eligible=int(enough.sum()),
                            linked_excluded=int((enough & blocked).sum()), retained=int(keep.sum()),
                            fraction=float(keep.sum() / total))
            if not external:
                coverage.update(development_links=int((enough & exposed).sum()),
                                confirmation_historical_links=int((enough & collision).sum()))
            t = track(name, width, frame, values, groups, keep, coverage)
            tracks.append(t)
            report["tracks"][t.name] = dict(**coverage, components=len(set(t.groups)),
                roster=t.fingerprint(), scopes={s: int((t.scopes == s).sum()) for s in SCOPES})
            if name == "historical":
                old, new = a.legacy_partition.eq("holdout"), a.partition.eq("holdout")
                report["historical"][str(width)] = {
                    k: int((keep & mask).sum()) for k, mask in
                    [("legacy_only", old & ~new), ("both", old & new), ("phase6_only", new & ~old)]}
    return tracks, report
