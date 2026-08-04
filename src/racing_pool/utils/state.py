"""Small shared helpers so every page agrees on where the data lives."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from racing_pool.utils.data_loader import DEFAULT_DATA_DIR, data_dir_is_valid


def get_data_dir() -> str:
    """
    Resolve the data directory to use this session. Defaults to the bundled
    ./data folder. An admin can override it via the sidebar (see
    render_data_dir_picker) -- handy if you keep a separate folder per season.
    """
    return st.session_state.get("data_dir", str(DEFAULT_DATA_DIR))


def render_data_dir_picker() -> None:
    """
    Sidebar widget (collapsed by default) letting an admin point the app at a
    different data folder without editing code. Most members will never touch this.
    """
    with st.sidebar.expander("⚙️ Data source (admin)", expanded=False):
        current = get_data_dir()
        new_dir = st.text_input("Data folder path", value=current)
        if st.button("Use this folder"):
            st.session_state["data_dir"] = new_dir
            st.cache_data.clear()
            st.rerun()

        ok, missing = data_dir_is_valid(get_data_dir())
        if ok:
            st.success("Data folder looks good ✅")
        else:
            st.error(f"Missing files: {', '.join(missing)}")


def require_valid_data(data_dir: str) -> bool:
    """Show a friendly error and return False if core files are missing."""
    ok, missing = data_dir_is_valid(data_dir)
    if not ok:
        st.error(
            "Couldn't find the pool data. Missing file(s): "
            f"**{', '.join(missing)}** in `{data_dir}`.\n\n"
            "Ask the pool admin to check the data folder (see the "
            "**⚙️ Data source** option in the sidebar)."
        )
    return ok
