import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from racing_pool.utils.data_loader import (
    build_progression,
    build_standings,
    get_completed_race_labels,
    load_all_scores,
    load_drivers_used,
    parse_pick,
)
from racing_pool.utils.state import (
    get_data_dir,
    render_data_dir_picker,
    require_valid_data,
)

st.set_page_config(page_title="Standings - NASCAR Pool", page_icon="🏆", layout="wide")

render_data_dir_picker()
data_dir = get_data_dir()

st.title("🏆 Standings")

if not require_valid_data(data_dir):
    st.stop()

standings = build_standings(data_dir)
progression = build_progression(data_dir)
drivers_used = load_drivers_used(data_dir)
all_scores = load_all_scores(data_dir)
race_labels = get_completed_race_labels(drivers_used, all_scores)

if standings.empty:
    st.info("No race results yet -- check back once the first race is scored.")
    st.stop()

# --------------------------------------------------------------------------
# Leaderboard
# --------------------------------------------------------------------------

st.subheader("Season standings")

search = st.text_input("🔎 Find a member", placeholder="Start typing a name...")

table = standings.copy()
if search:
    table = table[table["member"].str.contains(search, case=False, na=False)]

medal = {1: "🥇", 2: "🥈", 3: "🥉"}
table["Rank"] = table["rank"].map(lambda r: medal.get(r, r))

display = table.rename(
    columns={
        "member": "Member",
        "total_points": "Total Points",
        "season_points": "Race Points",
        "bonus_points": "All-Star Bonus",
        "races_scored": "Races",
        "avg_points": "Avg / Race",
        "best_race_points": "Best Race Pts",
        "best_race_label": "Best Race",
    }
)[
    [
        "Rank", "Member", "Total Points", "Race Points", "All-Star Bonus",
        "Races", "Avg / Race", "Best Race Pts", "Best Race",
    ]
]

st.dataframe(
    display,
    hide_index=True,
    use_container_width=True,
    column_config={
        "Total Points": st.column_config.NumberColumn(format="%.0f"),
        "Race Points": st.column_config.NumberColumn(format="%.0f"),
        "Bonus": st.column_config.NumberColumn(format="%.0f"),
        "Avg / Race": st.column_config.NumberColumn(format="%.2f"),
        "Best Race Pts": st.column_config.NumberColumn(format="%.0f"),
    },
    height=min(38 * (len(display) + 1), 740),
)

st.caption(
    f"{len(standings)} members • {len(race_labels)} race"
    f"{'s' if len(race_labels) != 1 else ''} scored so far"
)

st.divider()

# --------------------------------------------------------------------------
# Progression chart
# --------------------------------------------------------------------------

st.subheader("Points progression")

all_members = standings.sort_values("total_points", ascending=False)["member"].tolist()
default_selection = all_members[:5]

col_a, col_b = st.columns([3, 1])
with col_a:
    selected = st.multiselect(
        "Highlight members (search to filter the list)",
        options=all_members,
        default=default_selection,
    )
with col_b:
    metric = st.radio("Show", ["Cumulative points", "Points per race"], index=0)
    show_others = st.checkbox("Show everyone else faintly", value=True)

value_col = "cumulative_points" if metric == "Cumulative points" else "race_points"

fig = go.Figure()

if show_others:
    for member, grp in progression.groupby("member"):
        if member in selected:
            continue
        grp = grp.sort_values("race_num")
        fig.add_trace(
            go.Scatter(
                x=grp["race_label"],
                y=grp[value_col],
                mode="lines",
                line=dict(color="lightgray", width=1),
                opacity=0.5,
                name=member,
                hoverinfo="skip",
                showlegend=False,
            )
        )

palette = [
    "#e6194b", "#3cb44b", "#4363d8", "#f58231", "#911eb4",
    "#42d4f4", "#f032e6", "#bfef45", "#fabed4", "#469990",
]
for i, member in enumerate(selected):
    grp = progression[progression["member"] == member].sort_values("race_num")
    if grp.empty:
        continue
    fig.add_trace(
        go.Scatter(
            x=grp["race_label"],
            y=grp[value_col],
            mode="lines+markers",
            line=dict(color=palette[i % len(palette)], width=3),
            name=member,
            hovertemplate="%{x}<br>%{y:.0f} pts<extra>" + member + "</extra>",
        )
    )

fig.update_layout(
    height=520,
    xaxis_title="Race",
    yaxis_title=metric,
    legend_title="Member",
    hovermode="closest",
    margin=dict(l=10, r=10, t=10, b=10),
)
fig.update_xaxes(tickangle=-45)

st.plotly_chart(fig, use_container_width=True)

if not selected:
    st.info("Pick one or more members above to highlight their line on the chart.")

st.divider()

# --------------------------------------------------------------------------
# Race-by-race detail (optional deep dive)
# --------------------------------------------------------------------------

with st.expander("🔍 See a single race's picks & scoring"):
    if race_labels:
        race_choice = st.selectbox("Race", options=race_labels, index=len(race_labels) - 1)
        race_num = race_labels.index(race_choice) + 1
        race_detail = progression[progression["race_num"] == race_num][["member", "race_points"]]

        picks = drivers_used[["Name", race_choice]].rename(
            columns={"Name": "member", race_choice: "pick"}
        )
        race_detail = race_detail.merge(picks, on="member", how="left")
        race_detail[["Car #", "Driver"]] = race_detail["pick"].apply(
            lambda p: pd.Series(parse_pick(p))
        )
        race_detail = race_detail.sort_values("race_points", ascending=False)
        race_detail = race_detail.rename(columns={"member": "Member", "race_points": "Points"})[
            ["Member", "Car #", "Driver", "Points"]
        ]
        st.dataframe(race_detail, hide_index=True, use_container_width=True)
