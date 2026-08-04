"""
Data loading & transformation helpers for the NASCAR Pool Dashboard.

Expected data directory layout
-------------------------------
data/
  map.csv                 -> columns: Name, File
                             ("Name" = short race label used in drivers_used.csv,
                              "File" = filename slug used for the per-race result files)
  drivers_used.csv        -> columns: Name, <race label 1>, <race label 2>, ...
                             one row per pool member, one column per race,
                             cell values look like "19 - Briscoe"
  bonus.csv                -> columns: Name, Bonus Points
  all_scores.csv           -> columns are pool member names (no "Name" column),
                             one row per completed race (in the same order as the
                             race columns in drivers_used.csv), values are the
                             points_earned for that member's pick that week
  nascar_results/
    <File slug>/
      <File slug>_race_results.csv
      <File slug>_stage_1.csv
      <File slug>_stage_2.csv

All loader functions are Streamlit-cached so the app stays snappy even though
these are plain CSV reads.
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd
import streamlit as st

DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent.parent.parent / "data"


# --------------------------------------------------------------------------
# Low level loaders
# --------------------------------------------------------------------------

@st.cache_data(show_spinner=False)
def load_map(data_dir: str) -> pd.DataFrame:
    """Race short-name -> result-file-slug mapping, in season order."""
    path = Path(data_dir) / "map.csv"
    df = pd.read_csv(path)
    df.columns = [c.strip() for c in df.columns]
    return df


@st.cache_data(show_spinner=False)
def load_drivers_used(data_dir: str) -> pd.DataFrame:
    """Wide table: one row per member, one column per race, cell = pick string."""
    path = Path(data_dir) / "drivers_used.csv"
    df = pd.read_csv(path)
    df.columns = [c.strip() for c in df.columns]
    return df


@st.cache_data(show_spinner=False)
def load_bonus(data_dir: str) -> pd.DataFrame:
    path = Path(data_dir) / "bonus.csv"
    df = pd.read_csv(path)
    df.columns = [c.strip() for c in df.columns]
    df["Bonus Points"] = pd.to_numeric(df["Bonus Points"], errors="coerce").fillna(0)
    return df


@st.cache_data(show_spinner=False)
def load_all_scores(data_dir: str) -> pd.DataFrame:
    """
    Wide table: one row per completed race (season order), one column per
    member, cell = points earned that week. No "Name"/race-label column --
    row order lines up positionally with the race columns in drivers_used.csv.
    """
    path = Path(data_dir) / "all_scores.csv"
    df = pd.read_csv(path)
    for col in df.columns:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
    return df


@st.cache_data(show_spinner=False)
def load_race_results(data_dir: str, file_slug: str) -> pd.DataFrame | None:
    path = Path(data_dir) / "nascar_results" / file_slug / f"{file_slug}_race_results.csv"
    if not path.exists():
        return None
    return pd.read_csv(path)


@st.cache_data(show_spinner=False)
def load_stage_results(data_dir: str, file_slug: str, stage: int) -> pd.DataFrame | None:
    path = Path(data_dir) / "nascar_results" / file_slug / f"{file_slug}_stage_{stage}.csv"
    if not path.exists():
        return None
    return pd.read_csv(path)


# --------------------------------------------------------------------------
# Derived / shaped data
# --------------------------------------------------------------------------

def get_race_labels(drivers_used_df: pd.DataFrame) -> list[str]:
    """Race column labels in season order, e.g. ['1. Daytona', '2. Atlanta', ...]."""
    return [c for c in drivers_used_df.columns if c != "Name"]


def get_completed_race_labels(drivers_used_df: pd.DataFrame, all_scores_df: pd.DataFrame) -> list[str]:
    """Only the races that already have a row of results in all_scores.csv."""
    labels = get_race_labels(drivers_used_df)
    return labels[: len(all_scores_df)]


_PICK_RE = re.compile(r"^\s*(\d+)\s*-\s*(.+?)\s*$")


def parse_pick(pick: str) -> tuple[str | None, str | None]:
    """'19 - Briscoe' -> ('19', 'Briscoe'). Returns (None, None) if blank/unparseable."""
    if not isinstance(pick, str) or not pick.strip():
        return None, None
    m = _PICK_RE.match(pick)
    if not m:
        return None, pick.strip()
    return m.group(1), m.group(2)


@st.cache_data(show_spinner=False)
def build_long_scores(data_dir: str) -> pd.DataFrame:
    """
    Tidy, race-by-race score table:
    columns = [race_num, race_label, member, race_points]
    Only includes races that have already happened (i.e. have a row in all_scores.csv).
    """
    drivers_used = load_drivers_used(data_dir)
    all_scores = load_all_scores(data_dir)
    race_labels = get_completed_race_labels(drivers_used, all_scores)

    records = []
    for i, label in enumerate(race_labels):
        row = all_scores.iloc[i]
        for member, points in row.items():
            records.append(
                {
                    "race_num": i + 1,
                    "race_label": label,
                    "member": member,
                    "race_points": points,
                }
            )
    return pd.DataFrame.from_records(records)


@st.cache_data(show_spinner=False)
def build_standings(data_dir: str) -> pd.DataFrame:
    """
    One row per member:
    member, races_scored, season_points (sum of race_points),
    bonus_points, total_points, avg_points, best_race_points, best_race_label
    Sorted by total_points descending, with a 'rank' column (ties share a rank).
    """
    long_scores = build_long_scores(data_dir)
    bonus = load_bonus(data_dir)

    season = (
        long_scores.groupby("member", as_index=False)
        .agg(
            races_scored=("race_points", "count"),
            season_points=("race_points", "sum"),
            avg_points=("race_points", "mean"),
        )
    )

    best_idx = long_scores.groupby("member")["race_points"].idxmax()
    best = long_scores.loc[best_idx, ["member", "race_points", "race_label"]].rename(
        columns={"race_points": "best_race_points", "race_label": "best_race_label"}
    )

    standings = season.merge(best, on="member", how="left")
    standings = standings.merge(
        bonus.rename(columns={"Name": "member", "Bonus Points": "bonus_points"}),
        on="member",
        how="left",
    )
    standings["bonus_points"] = standings["bonus_points"].fillna(0)
    standings["total_points"] = standings["season_points"] + standings["bonus_points"]
    standings["avg_points"] = standings["avg_points"].round(2)

    standings = standings.sort_values("total_points", ascending=False).reset_index(drop=True)
    standings["rank"] = standings["total_points"].rank(method="min", ascending=False).astype(int)

    cols = [
        "rank", "member", "total_points", "season_points", "bonus_points",
        "races_scored", "avg_points", "best_race_points", "best_race_label",
    ]
    return standings[cols]


@st.cache_data(show_spinner=False)
def build_progression(data_dir: str) -> pd.DataFrame:
    """
    Cumulative points per member per race, for plotting progression lines.
    columns = [race_num, race_label, member, race_points, cumulative_points]
    """
    long_scores = build_long_scores(data_dir)
    long_scores = long_scores.sort_values(["member", "race_num"])
    long_scores["cumulative_points"] = long_scores.groupby("member")["race_points"].cumsum()
    return long_scores


@st.cache_data(show_spinner=False)
def build_pick_long(data_dir: str) -> pd.DataFrame:
    """
    One row per (member, completed race) pick, joined with the points that
    pick earned that week.
    columns = [member, race_num, race_label, pick, car_number, driver_name, race_points]
    """
    drivers_used = load_drivers_used(data_dir)
    all_scores = load_all_scores(data_dir)
    race_labels = get_completed_race_labels(drivers_used, all_scores)
    long_scores = build_long_scores(data_dir)

    picks_long = drivers_used.melt(
        id_vars="Name", value_vars=race_labels, var_name="race_label", value_name="pick"
    ).rename(columns={"Name": "member"})

    merged = picks_long.merge(long_scores, on=["member", "race_label"], how="inner")
    parsed = merged["pick"].apply(lambda p: pd.Series(parse_pick(p), index=["car_number", "driver_name"]))
    merged = pd.concat([merged, parsed], axis=1)
    return merged.dropna(subset=["driver_name"])


@st.cache_data(show_spinner=False)
def build_driver_stats(data_dir: str) -> pd.DataFrame:
    """
    One row per driver that's been picked at least once:
    driver_name, car_number (most common one seen), times_picked, unique_members,
    total_points, avg_points, median_points, std_points, best_points, worst_points
    """
    pick_long = build_pick_long(data_dir)

    def mode_or_first(s: pd.Series):
        m = s.mode()
        return m.iloc[0] if not m.empty else s.iloc[0]

    stats = pick_long.groupby("driver_name").agg(
        times_picked=("member", "count"),
        unique_members=("member", "nunique"),
        total_points=("race_points", "sum"),
        avg_points=("race_points", "mean"),
        median_points=("race_points", "median"),
        std_points=("race_points", "std"),
        best_points=("race_points", "max"),
        worst_points=("race_points", "min"),
    ).reset_index()

    car_numbers = pick_long.groupby("driver_name")["car_number"].agg(mode_or_first)
    stats = stats.merge(car_numbers.rename("car_number"), on="driver_name")

    stats["avg_points"] = stats["avg_points"].round(2)
    stats["std_points"] = stats["std_points"].fillna(0).round(2)
    return stats.sort_values("times_picked", ascending=False).reset_index(drop=True)


@st.cache_data(show_spinner=False)
def build_member_driver_matrix(data_dir: str) -> pd.DataFrame:
    """
    Every (member, driver) combination -- including zeros -- with how many
    times that member has picked that driver so far this season.
    columns = [driver_name, member, count]
    """
    pick_long = build_pick_long(data_dir)
    all_members = load_drivers_used(data_dir)["Name"].tolist()

    counts = pick_long.groupby(["driver_name", "member"]).size().reset_index(name="count")

    drivers = pick_long["driver_name"].unique()
    full_index = pd.MultiIndex.from_product([drivers, all_members], names=["driver_name", "member"])
    full = counts.set_index(["driver_name", "member"]).reindex(full_index, fill_value=0).reset_index()
    return full


@st.cache_data(show_spinner=False)
def build_driver_member_distribution(data_dir: str) -> pd.DataFrame:
    """
    For every driver that's been picked at least once, how many pool members
    picked them 0 / 1 / 2(+) times across the completed season so far.
    columns = [driver_name, bucket, num_members, pct]
    'bucket' in {"0 times", "1 time", "2 times"} (3+ folds into "2 times",
    since the pool rule caps a driver at 2 uses -- this just guards against
    bad data rather than being expected).
    """
    full = build_member_driver_matrix(data_dir)
    total_members = load_drivers_used(data_dir)["Name"].nunique()

    bucket_labels = {0: "0 times", 1: "1 time"}
    full = full.copy()
    full["bucket"] = full["count"].clip(upper=2).map(bucket_labels).fillna("2 times")

    dist = full.groupby(["driver_name", "bucket"]).size().reset_index(name="num_members")
    dist["pct"] = dist["num_members"] / total_members * 100
    return dist


# --------------------------------------------------------------------------
# Race-outcome joins (finishing_status, driver_id) -- power the Members page
# --------------------------------------------------------------------------

@st.cache_data(show_spinner=False)
def get_race_result_coverage(data_dir: str) -> tuple[int, int]:
    """(races with a downloaded race_results.csv, total completed races)."""
    map_df = load_map(data_dir)
    drivers_used = load_drivers_used(data_dir)
    all_scores = load_all_scores(data_dir)
    race_labels = get_completed_race_labels(drivers_used, all_scores)
    label_to_slug = dict(zip(map_df["Name"], map_df["File"]))

    available = 0
    for label in race_labels:
        slug = label_to_slug.get(label)
        if slug and load_race_results(data_dir, slug) is not None:
            available += 1
    return available, len(race_labels)


@st.cache_data(show_spinner=False)
def build_pick_outcomes(data_dir: str) -> pd.DataFrame:
    """
    build_pick_long, with driver_id and finishing_status attached from that
    race's race_results.csv (matched on car_number). Rows for races whose
    result file isn't available locally get NaN for both -- callers should
    drop/ignore those rather than treat them as "unlucky" or "unknown driver".
    columns = [..all build_pick_long columns.., driver_id, finishing_status]
    """
    pick_long = build_pick_long(data_dir)
    map_df = load_map(data_dir)
    label_to_slug = dict(zip(map_df["Name"], map_df["File"]))

    frames = []
    for race_label, grp in pick_long.groupby("race_label"):
        slug = label_to_slug.get(race_label)
        rr = load_race_results(data_dir, slug) if slug else None
        grp = grp.copy()
        if rr is not None and "car_number" in rr.columns:
            rr2 = rr[["car_number", "driver_id", "finishing_status"]].copy()
            rr2["car_number"] = rr2["car_number"].astype(str)
            grp["car_number"] = grp["car_number"].astype(str)
            grp = grp.merge(rr2, on="car_number", how="left")
        else:
            grp["driver_id"] = pd.NA
            grp["finishing_status"] = pd.NA
        frames.append(grp)

    if not frames:
        return pick_long.assign(driver_id=pd.NA, finishing_status=pd.NA)
    return pd.concat(frames, ignore_index=True)


@st.cache_data(show_spinner=False)
def build_full_season_driver_results(data_dir: str) -> pd.DataFrame:
    """
    Real per-race results for the whole field (not just pool picks), for
    every completed race whose race_results.csv is available locally.
    columns = [race_label, driver_id, driver_fullname, points_earned, finishing_status]
    """
    map_df = load_map(data_dir)
    drivers_used = load_drivers_used(data_dir)
    all_scores = load_all_scores(data_dir)
    race_labels = get_completed_race_labels(drivers_used, all_scores)
    label_to_slug = dict(zip(map_df["Name"], map_df["File"]))

    frames = []
    for label in race_labels:
        slug = label_to_slug.get(label)
        rr = load_race_results(data_dir, slug) if slug else None
        if rr is None:
            continue
        cols = ["driver_id", "driver_fullname", "points_earned", "finishing_status"]
        if not all(c in rr.columns for c in cols):
            continue
        sub = rr[cols].copy()
        sub["race_label"] = label
        frames.append(sub)

    if not frames:
        return pd.DataFrame(columns=["race_label", "driver_id", "driver_fullname", "points_earned", "finishing_status"])
    return pd.concat(frames, ignore_index=True)


@st.cache_data(show_spinner=False)
def build_member_luck(data_dir: str) -> pd.DataFrame:
    """
    Per member: how many of their picks ended in a non-"Running" finishing
    status (wrecked, engine trouble, etc.) -- i.e. bad luck outside their
    control. Only counts races where the result data is available.
    columns = [member, races_with_data, unlucky_races, unlucky_pct]
    Sorted most-unlucky first.
    """
    outcomes = build_pick_outcomes(data_dir)
    known = outcomes.dropna(subset=["finishing_status"])
    known = known[known["finishing_status"].astype(str).str.strip() != ""]

    if known.empty:
        all_members = load_drivers_used(data_dir)["Name"].tolist()
        return pd.DataFrame(
            {"member": all_members, "races_with_data": 0, "unlucky_races": 0, "unlucky_pct": 0.0}
        )

    known = known.copy()
    known["is_unlucky"] = known["finishing_status"] != "Running"

    summary = known.groupby("member").agg(
        races_with_data=("is_unlucky", "count"),
        unlucky_races=("is_unlucky", "sum"),
    ).reset_index()

    all_members = pd.DataFrame({"member": load_drivers_used(data_dir)["Name"].tolist()})
    summary = all_members.merge(summary, on="member", how="left").fillna(0)
    summary["races_with_data"] = summary["races_with_data"].astype(int)
    summary["unlucky_races"] = summary["unlucky_races"].astype(int)
    summary["unlucky_pct"] = summary.apply(
        lambda r: round(r["unlucky_races"] / r["races_with_data"] * 100, 1) if r["races_with_data"] else 0.0,
        axis=1,
    )
    return summary.sort_values(["unlucky_races", "unlucky_pct"], ascending=False).reset_index(drop=True)


@st.cache_data(show_spinner=False)
def build_member_driver_utilization(data_dir: str, member: str) -> pd.DataFrame:
    """
    For each driver this member has picked: the average points that driver
    earned in the race(s) this member picked them, vs. the average points
    that same driver earned in every *other* completed race this season
    (real results, regardless of who picked them). A positive delta means
    the member caught that driver on unusually good weeks.
    columns = [driver_name, times_picked, avg_when_picked, avg_other_races,
               other_races_count, delta]
    Only covers races/drivers where race_results.csv data is available.
    """
    outcomes = build_pick_outcomes(data_dir)
    full_hist = build_full_season_driver_results(data_dir)

    mine = outcomes[(outcomes["member"] == member)].dropna(subset=["driver_id"])
    if mine.empty or full_hist.empty:
        return pd.DataFrame(
            columns=["driver_name", "times_picked", "avg_when_picked", "avg_other_races", "other_races_count", "delta"]
        )

    rows = []
    for driver_id, grp in mine.groupby("driver_id"):
        driver_name = grp["driver_name"].iloc[0]
        picked_races = set(grp["race_label"])
        avg_when_picked = grp["race_points"].mean()

        other = full_hist[(full_hist["driver_id"] == driver_id) & (~full_hist["race_label"].isin(picked_races))]
        avg_other = other["points_earned"].mean() if not other.empty else None

        rows.append(
            {
                "driver_name": driver_name,
                "times_picked": len(grp),
                "avg_when_picked": round(avg_when_picked, 2),
                "avg_other_races": round(avg_other, 2) if avg_other is not None else None,
                "other_races_count": len(other),
                "delta": round(avg_when_picked - avg_other, 2) if avg_other is not None else None,
            }
        )

    return pd.DataFrame(rows).sort_values("times_picked", ascending=False).reset_index(drop=True)


@st.cache_data(show_spinner=False)
def build_member_recommendations(data_dir: str, member: str, top_n: int = 5) -> pd.DataFrame:
    """
    Drivers this member has 1+ pick remaining for (used 0 or 1 times so
    far), ranked by how well they've performed for the pool when picked.
    Requires a minimum sample size so one lucky single pick doesn't top the
    list. columns = [driver_name, car_number, picks_remaining, avg_points, times_picked]
    """
    matrix = build_member_driver_matrix(data_dir)
    driver_stats = build_driver_stats(data_dir)

    mine = matrix[matrix["member"] == member]
    available = mine[mine["count"] < 2][["driver_name", "count"]].rename(columns={"count": "times_used"})
    available["picks_remaining"] = 2 - available["times_used"]

    merged = available.merge(driver_stats, on="driver_name", how="left")

    min_sample = max(3, int(driver_stats["times_picked"].median())) if not driver_stats.empty else 1
    qualified = merged[merged["times_picked"] >= min_sample]
    if qualified.empty:
        qualified = merged.dropna(subset=["avg_points"])

    top = qualified.sort_values("avg_points", ascending=False).head(top_n)
    return top[["driver_name", "car_number", "picks_remaining", "avg_points", "times_picked"]].reset_index(drop=True)


def data_dir_is_valid(data_dir: str) -> tuple[bool, list[str]]:
    """Check that the required core files exist; return (ok, missing_file_list)."""
    required = ["map.csv", "drivers_used.csv", "bonus.csv", "all_scores.csv"]
    missing = [f for f in required if not (Path(data_dir) / f).exists()]
    return len(missing) == 0, missing
