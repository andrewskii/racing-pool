import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from racing_pool.utils.data_loader import (
    build_driver_member_distribution,
    build_driver_stats,
    build_pick_long,
    get_completed_race_labels,
    load_all_scores,
    load_drivers_used,
)
from racing_pool.utils.state import (
    get_data_dir,
    render_data_dir_picker,
    require_valid_data,
)

st.set_page_config(page_title="Drivers - NASCAR Pool", page_icon="🚗", layout="wide")

render_data_dir_picker()
data_dir = get_data_dir()

st.title("🚗 Drivers")

if not require_valid_data(data_dir):
    st.stop()

driver_stats = build_driver_stats(data_dir)
distribution = build_driver_member_distribution(data_dir)
pick_long = build_pick_long(data_dir)
drivers_used = load_drivers_used(data_dir)
all_scores = load_all_scores(data_dir)
race_labels = get_completed_race_labels(drivers_used, all_scores)
total_members = drivers_used["Name"].nunique()

if driver_stats.empty:
    st.info("No picks scored yet -- check back once the first race is scored.")
    st.stop()

st.caption(
    f"Based on {len(race_labels)} completed race"
    f"{'s' if len(race_labels) != 1 else ''} and {total_members} pool members."
)

# --------------------------------------------------------------------------
# Headline metrics
# --------------------------------------------------------------------------

most_picked = driver_stats.sort_values("times_picked", ascending=False).iloc[0]
most_points = driver_stats.sort_values("total_points", ascending=False).iloc[0]
least_points = driver_stats.sort_values("total_points", ascending=True).iloc[0]

# "Most efficient" -- best average return per pick. Require at least a
# handful of picks so one lucky one-off win doesn't dominate.
qualifying = driver_stats[driver_stats["times_picked"] >= max(3, driver_stats["times_picked"].median())]
if qualifying.empty:
    qualifying = driver_stats
most_efficient = qualifying.sort_values("avg_points", ascending=False).iloc[0]

col1, col2, col3, col4 = st.columns(4)
col1.metric(
    "Most selected driver",
    f"#{most_picked['car_number']} {most_picked['driver_name']}",
    f"{int(most_picked['times_picked'])} picks · {int(most_picked['unique_members'])} members",
)
col2.metric(
    "Most total points contributed",
    f"#{most_points['car_number']} {most_points['driver_name']}",
    f"{most_points['total_points']:.0f} pts total",
)
col3.metric(
    "Least total points contributed",
    f"#{least_points['car_number']} {least_points['driver_name']}",
    f"{least_points['total_points']:.0f} pts total",
)
col4.metric(
    "Most efficient pick",
    f"#{most_efficient['car_number']} {most_efficient['driver_name']}",
    f"{most_efficient['avg_points']:.1f} avg pts/pick",
    help=f"Among drivers picked at least {int(qualifying['times_picked'].min())} times, "
         "to avoid one lucky single pick skewing the result.",
)

st.caption(
    "Note: 'most/least total points contributed' is a raw sum, so it's influenced by how "
    "often a driver was picked -- see 'Most efficient pick' for a per-pick comparison, "
    "or the full table below to sort however you like."
)

st.divider()

# --------------------------------------------------------------------------
# 100% stacked bar: how often has each driver been picked, per member
# --------------------------------------------------------------------------

st.subheader("How often has each driver been picked?")
st.caption(
    "For each driver, the share of pool members who picked them 0, 1, or 2 times "
    "this season (each member gets 2 uses of a driver max)."
)

sort_option = st.radio(
    "Sort drivers by",
    ["Most picked twice", "Most picked at all", "Alphabetical"],
    horizontal=True,
)

driver_order = driver_stats.copy()
if sort_option == "Most picked at all":
    driver_order = driver_order.sort_values("times_picked", ascending=True)
elif sort_option == "Alphabetical":
    driver_order = driver_order.sort_values("driver_name", ascending=False)
else:
    twice_pct = (
        distribution[distribution["bucket"] == "2 times"]
        .set_index("driver_name")["pct"]
        .reindex(driver_order["driver_name"])
        .fillna(0)
    )
    driver_order = driver_order.assign(_twice_pct=twice_pct.values).sort_values("_twice_pct", ascending=True)

n_drivers = len(driver_order)
show_n = st.slider(
    "Number of drivers to show", min_value=5, max_value=n_drivers,
    value=min(20, n_drivers), step=1,
)
ordered_names = driver_order["driver_name"].tail(show_n).tolist()  # tail = highest per sort, plotted bottom-up

bucket_colors = {"0 times": "#e0e0e0", "1 time": "#4363d8", "2 times": "#e6194b"}
fig = go.Figure()
for bucket in ["0 times", "1 time", "2 times"]:
    sub = distribution[distribution["bucket"] == bucket].set_index("driver_name").reindex(ordered_names)
    fig.add_trace(
        go.Bar(
            y=ordered_names,
            x=sub["pct"],
            name=bucket,
            orientation="h",
            marker_color=bucket_colors[bucket],
            hovertemplate="%{y}<br>" + bucket + ": %{x:.1f}%<extra></extra>",
        )
    )
fig.update_layout(
    barmode="stack",
    height=max(320, 28 * show_n),
    xaxis_title="% of pool members",
    yaxis_title=None,
    legend_title="Times picked",
    margin=dict(l=10, r=10, t=10, b=10),
)
fig.update_xaxes(range=[0, 100])

st.plotly_chart(fig, use_container_width=True)

st.divider()

# --------------------------------------------------------------------------
# Full driver stats table
# --------------------------------------------------------------------------

st.subheader("Full driver breakdown")

search = st.text_input("🔎 Filter drivers", placeholder="Start typing a driver's name...")
table = driver_stats.copy()
if search:
    table = table[table["driver_name"].str.contains(search, case=False, na=False)]

display = table.rename(
    columns={
        "driver_name": "Driver",
        "car_number": "Car #",
        "times_picked": "Times Picked",
        "unique_members": "Unique Members",
        "total_points": "Total Points",
        "avg_points": "Avg Points/Pick",
        "median_points": "Median",
        "std_points": "Std Dev",
        "best_points": "Best Pick",
        "worst_points": "Worst Pick",
    }
)[
    [
        "Driver", "Car #", "Times Picked", "Unique Members", "Total Points",
        "Avg Points/Pick", "Median", "Std Dev", "Best Pick", "Worst Pick",
    ]
]
# just for display
display["Car #"] = display["Car #"].astype(int)
st.dataframe(
    display,
    hide_index=True,
    use_container_width=True,
    height=min(38 * (len(display) + 1), 600),
)

st.divider()

# --------------------------------------------------------------------------
# Per-driver deep dive
# --------------------------------------------------------------------------

with st.expander("🔍 See one driver's full pick history"):
    driver_choice = st.selectbox(
        "Driver",
        options=driver_stats.sort_values("driver_name")["driver_name"].tolist(),
    )
    detail = pick_long[pick_long["driver_name"] == driver_choice][
        ["member", "race_label", "race_points"]
    ].sort_values(["member", "race_label"])
    detail = detail.rename(
        columns={"member": "Member", "race_label": "Race", "race_points": "Points Earned"}
    )
    st.dataframe(detail, hide_index=True, use_container_width=True)
