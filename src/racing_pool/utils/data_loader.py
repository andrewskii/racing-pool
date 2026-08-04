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
def build_driver_member_distribution(data_dir: str) -> pd.DataFrame:
    """
    For every driver that's been picked at least once, how many pool members
    picked them 0 / 1 / 2(+) times across the completed season so far.
    columns = [driver_name, bucket, num_members, pct]
    'bucket' in {"0 times", "1 time", "2 times"} (3+ folds into "2 times",
    since the pool rule caps a driver at 2 uses -- this just guards against
    bad data rather than being expected).
    """
    pick_long = build_pick_long(data_dir)
    all_members = load_drivers_used(data_dir)["Name"].tolist()
    total_members = len(all_members)

    counts = (
        pick_long.groupby(["driver_name", "member"]).size().reset_index(name="count")
    )

    drivers = pick_long["driver_name"].unique()
    full_index = pd.MultiIndex.from_product([drivers, all_members], names=["driver_name", "member"])
    full = counts.set_index(["driver_name", "member"]).reindex(full_index, fill_value=0).reset_index()

    bucket_labels = {0: "0 times", 1: "1 time"}
    full["bucket"] = full["count"].clip(upper=2).map(bucket_labels).fillna("2 times")

    dist = full.groupby(["driver_name", "bucket"]).size().reset_index(name="num_members")
    dist["pct"] = dist["num_members"] / total_members * 100
    return dist


def data_dir_is_valid(data_dir: str) -> tuple[bool, list[str]]:
    """Check that the required core files exist; return (ok, missing_file_list)."""
    required = ["map.csv", "drivers_used.csv", "bonus.csv", "all_scores.csv"]
    missing = [f for f in required if not (Path(data_dir) / f).exists()]
    return len(missing) == 0, missing
