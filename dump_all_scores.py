from pathlib import Path

import pandas as pd
import streamlit as st


@st.cache_data
def calculate_standings():
    map_df = pd.read_csv("data/map.csv")
    name_to_file = {}
    for _, row in map_df.iterrows():
        name_to_file[row["Name"]] = row["File"]

    # du_df = load_drivers_used()
    du_df = pd.read_csv("data/drivers_used.csv")
    # scores from all races
    scores = {n: [] for n in du_df.Name}
    for ind, col in enumerate(du_df.columns):
        if col == "Name":
            continue
        fpath = (
            Path("data/nascar_results")
            / f"{name_to_file[col]}/{name_to_file[col]}_race_results.csv"
        )
        results_df = pd.read_csv(fpath)
        for _, row in du_df.iterrows():
            name = row["Name"]
            try:
                driver_num = int(row[col].split("-")[0].strip())
                race_points = results_df.query("car_number == @driver_num")[
                    "points_earned"
                ].iloc[0]
            except AttributeError:
                scores[name].append(0)
                continue

            part_time_driver = False
            if race_points == 0:  # part time driver
                part_time_driver = True
                finishing_position = results_df.query("car_number == @driver_num")[
                    "finishing_position"
                ].iloc[0]
                if finishing_position == 1:
                    race_points += 55
                else:
                    tmp_points = 35
                    for i in range(finishing_position):
                        tmp_points -= 1
                    # can't earn less than 1
                    race_points += max([tmp_points, 1])
            if part_time_driver:
                s1_fpath = fpath.as_posix().replace("race_results", "stage_1")
                s2_fpath = fpath.as_posix().replace("race_results", "stage_2")
                stage_points = 0
                for stage_path in [s1_fpath, s2_fpath]:
                    stage_df = pd.read_csv(stage_path)
                    if driver_num in stage_df["car_number"].values:
                        pos = stage_df.query("car_number == @driver_num")[
                            "finishing_position"
                        ].iloc[0]
                        stage_points += 11 - pos
                race_points += stage_points
            # scores[name] += race_points
            scores[name].append(race_points)
            # else no pick
    df = pd.DataFrame()
    df["Name"] = scores.keys()
    df["Points"] = [sum(s) for s in scores.values()]
    # add bonus points
    bonus_df = pd.read_csv("data/bonus.csv")
    df = pd.merge(df, bonus_df, on="Name", how="left")
    df["Points"] += df["Bonus Points"]
    del df["Bonus Points"]
    df.sort_values(by="Points", ascending=False).reset_index(drop=True)
    return (df, pd.DataFrame(scores))


df, all_scores_df = calculate_standings()
all_scores_df.to_csv("all_scores.csv", index=False)
