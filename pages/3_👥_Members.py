import pandas as pd
import streamlit as st

from racing_pool.utils.data_loader import (
    build_member_driver_matrix,
    build_member_driver_utilization,
    build_member_luck,
    build_member_recommendations,
    build_standings,
    get_race_result_coverage,
    load_drivers_used,
)
from racing_pool.utils.state import (
    get_data_dir,
    render_data_dir_picker,
    require_valid_data,
)

st.set_page_config(page_title="Members - NASCAR Pool", page_icon="👥", layout="wide")

render_data_dir_picker()
data_dir = get_data_dir()

st.title("👥 Members")

if not require_valid_data(data_dir):
    st.stop()

drivers_used = load_drivers_used(data_dir)
all_members = sorted(drivers_used["Name"].unique().tolist())
standings = build_standings(data_dir)

available_races, completed_races = get_race_result_coverage(data_dir)
if available_races < completed_races:
    st.caption(
        f"⚠️ Detailed race-result data (finishing status, driver performance) is available for "
        f"{available_races} of {completed_races} completed races so far. The stats below that "
        "depend on it will fill in as more result files are added."
    )

st.divider()

# --------------------------------------------------------------------------
# Member picker
# --------------------------------------------------------------------------

member = st.selectbox("View stats for", options=all_members)
member_rank = standings[standings["member"] == member]
if not member_rank.empty:
    r = member_rank.iloc[0]
    c1, c2, c3 = st.columns(3)
    c1.metric("Current rank", f"#{int(r['rank'])} of {len(standings)}")
    c2.metric("Total points", f"{r['total_points']:.0f}")
    c3.metric("Avg points / race", f"{r['avg_points']:.2f}")

st.divider()

# --------------------------------------------------------------------------
# Driver usage: unused / 1 left / used up
# --------------------------------------------------------------------------

st.subheader("Your driver usage")
st.caption("Each driver can be picked up to twice this season. Here's where you stand with every driver you've used so far, plus anyone else the pool has picked.")

mine = build_member_driver_matrix(data_dir)
mine = mine[mine["member"] == member].copy()

unused = mine[mine["count"] == 0].sort_values("driver_name")
one_left = mine[mine["count"] == 1].sort_values("driver_name")
used_up = mine[mine["count"] >= 2].sort_values("driver_name")

col1, col2, col3 = st.columns(3)

with col1:
    st.markdown(f"**🟢 Available ({len(unused)})**")
    st.caption("Never picked -- 2 picks left")
    st.dataframe(
        unused[["driver_name"]].rename(columns={"driver_name": "Driver"}),
        hide_index=True, use_container_width=True, height=280,
    )

with col2:
    st.markdown(f"**🟡 1 pick left ({len(one_left)})**")
    st.caption("Picked once so far")
    st.dataframe(
        one_left[["driver_name"]].rename(columns={"driver_name": "Driver"}),
        hide_index=True, use_container_width=True, height=280,
    )

with col3:
    st.markdown(f"**🔴 Used up ({len(used_up)})**")
    st.caption("Picked twice -- can't use again")
    st.dataframe(
        used_up[["driver_name"]].rename(columns={"driver_name": "Driver"}),
        hide_index=True, use_container_width=True, height=280,
    )

st.divider()

# --------------------------------------------------------------------------
# Recommendations
# --------------------------------------------------------------------------

st.subheader("Recommendations for upcoming weeks")
st.caption(
    "Drivers you still have a pick left for, ranked by their average points when picked "
    "by anyone in the pool this season (minimum sample size applied so one lucky pick doesn't skew this)."
)

recs = build_member_recommendations(data_dir, member, top_n=5)
if recs.empty:
    st.info("No qualifying recommendations yet -- check back once more races are scored.")
else:
    display_recs = recs.rename(
        columns={
            "driver_name": "Driver",
            "car_number": "Car #",
            "picks_remaining": "Picks Left",
            "avg_points": "Avg Points When Picked",
            "times_picked": "Pool-wide Picks",
        }
    )
    st.dataframe(display_recs, hide_index=True, use_container_width=True)

st.divider()

# --------------------------------------------------------------------------
# Utilization: picked vs other races
# --------------------------------------------------------------------------

st.subheader("How well did you time your picks?")
st.caption(
    "For each driver you've picked: their average points in the race(s) you had them, vs. "
    "their average points in every other race this season. A positive delta means you caught "
    "them on good weeks."
)

util = build_member_driver_utilization(data_dir, member)
if util.empty:
    st.info("Not enough race-result data yet to compare -- this fills in as more races are added.")
else:
    display_util = util.rename(
        columns={
            "driver_name": "Driver",
            "times_picked": "Times You Picked Them",
            "avg_when_picked": "Avg Pts (Your Picks)",
            "avg_other_races": "Avg Pts (Other Races)",
            "other_races_count": "Other Races Compared",
            "delta": "Delta",
        }
    )
    st.dataframe(
        display_util,
        hide_index=True,
        use_container_width=True,
        column_config={
            "Delta": st.column_config.NumberColumn(
                format="%.2f", help="Your picks' avg minus the driver's avg in every other race."
            )
        },
    )

st.divider()

# --------------------------------------------------------------------------
# Luck leaderboard
# --------------------------------------------------------------------------

st.subheader("Bad luck leaderboard")
st.caption(
    "How many times a member's pick finished with a status other than 'Running' "
    "(wrecked, mechanical trouble, etc.) -- bad luck outside their control, based on races "
    "with result data available."
)

luck = build_member_luck(data_dir)
n_show = st.radio("Show top", [5, 10], index=1, horizontal=True)

top_unlucky = luck.head(n_show).copy()
top_unlucky["You"] = top_unlucky["member"].apply(lambda m: "👈" if m == member else "")

display_luck = top_unlucky.rename(
    columns={
        "member": "Member",
        "races_with_data": "Races Tracked",
        "unlucky_races": "Unlucky Races",
        "unlucky_pct": "Unlucky %",
    }
)[["You", "Member", "Unlucky Races", "Races Tracked", "Unlucky %"]]

st.dataframe(display_luck, hide_index=True, use_container_width=True)

member_luck_row = luck[luck["member"] == member]
if not member_luck_row.empty:
    row = member_luck_row.iloc[0]
    member_rank_luck = (luck["member"] == member).idxmax() + 1 if member in luck["member"].values else None
    st.caption(
        f"**{member}**: {int(row['unlucky_races'])} unlucky race(s) out of "
        f"{int(row['races_with_data'])} tracked ({row['unlucky_pct']:.1f}%)."
    )
