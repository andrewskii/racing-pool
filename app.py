import streamlit as st

from racing_pool.utils.data_loader import (
    build_standings,
    get_race_labels,
    load_all_scores,
    load_drivers_used,
    load_map,
)
from racing_pool.utils.state import (
    get_data_dir,
    render_data_dir_picker,
    require_valid_data,
)

st.set_page_config(
    page_title="NASCAR Pool Dashboard",
    page_icon="🏁",
    layout="wide",
)

render_data_dir_picker()
data_dir = get_data_dir()

st.title("🏁 NASCAR Pool Dashboard")

if not require_valid_data(data_dir):
    st.stop()

drivers_used = load_drivers_used(data_dir)
all_scores = load_all_scores(data_dir)
race_map = load_map(data_dir)
standings = build_standings(data_dir)

race_labels = get_race_labels(drivers_used)
races_completed = len(all_scores)
races_total = 36

st.markdown(
    "Welcome! This dashboard tracks everyone's picks and points for the "
    "season-long driver pool. Use the sidebar to jump to a page — "
    "start with **Standings** to see where everyone stacks up."
)

st.divider()

col1, col2, col3, col4 = st.columns(4)
leader = standings.iloc[0] if not standings.empty else None
col1.metric("Races completed", f"{races_completed} / {races_total}")
col2.metric("Members in the pool", f"{len(standings)}")
if leader is not None:
    col3.metric("Current leader", leader["member"])
    col4.metric("Leader's points", f"{leader['total_points']:.0f}")

st.divider()

st.subheader("Top 5 right now")
top5 = standings.head(5)[
    # ["rank", "member", "total_points", "season_points", "bonus_points"]
    ["rank", "member", "total_points"]
]
top5["Points Behind"] = top5["total_points"].iloc[0]-top5["total_points"]
top5 = top5.rename(
    columns={
        "rank": "Rank",
        "member": "Member",
        "total_points": "Total",
        # "season_points": "Race Points",
        # "bonus_points": "All-Star Bonus",
    }
)
st.dataframe(top5, hide_index=True, width="stretch")

st.page_link(
    "pages/1_🏆_Standings.py",
    label="See full standings & season progression →",
    icon="🏆",
)

# if races_completed < races_total:
#     next_race = race_labels[races_completed]
#     st.caption(f"Next up: **{next_race}**")
