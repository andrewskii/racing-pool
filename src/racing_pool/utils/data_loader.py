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


def data_dir_is_valid(data_dir: str) -> tuple[bool, list[str]]:
    """Check that the required core files exist; return (ok, missing_file_list)."""
    required = ["map.csv", "drivers_used.csv", "bonus.csv", "all_scores.csv"]
    missing = [f for f in required if not (Path(data_dir) / f).exists()]
    return len(missing) == 0, missing
