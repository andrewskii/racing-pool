# NASCAR Pool Dashboard

A Streamlit dashboard for the season-long driver pool.

## Running it

```bash
pip install -r requirements.txt
streamlit run app.py
```

This opens a browser tab (usually at http://localhost:8501). Share that URL
on your network, or deploy to [Streamlit Community Cloud](https://streamlit.io/cloud)
for members to access remotely.

## Data folder

The app reads from `./data` by default:

```
data/
  map.csv               # race short-name -> result-file-name mapping
  drivers_used.csv       # each member's pick per race
  bonus.csv              # season bonus points per member
  all_scores.csv         # points earned per member, one row per completed race
  nascar_results/
    <race file slug>/
      <slug>_race_results.csv
      <slug>_stage_1.csv
      <slug>_stage_2.csv
```

To point the app at a different folder (e.g. next season's data), use the
**⚙️ Data source (admin)** expander in the sidebar -- no code changes needed.
Sample data (through the Daytona 500) is already included so you can see it
working immediately.

## Structure

- `app.py` -- landing page with a quick season snapshot
- `pages/1_🏆_Standings.py` -- full leaderboard + season points progression chart,
  plus a race-by-race pick/score breakdown
- `utils/data_loader.py` -- all CSV loading & transformation logic (cached),
  reusable by future pages
- `utils/state.py` -- shared data-folder selection logic

## Adding more pages

Streamlit auto-discovers anything dropped into `pages/`, numbered to control
order, e.g. `pages/2_🚗_Drivers.py`. The loader in `utils/data_loader.py`
already has `load_race_results`, `load_stage_results`, and `parse_pick`
helpers ready to build on for things like per-driver usage tracking
(remember: each driver can only be picked twice a season), stage-point
breakdowns, or head-to-head member comparisons.
