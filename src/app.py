"""
app.py - Streamlit UI for the baseball analysis project.

Run from the project root (NOT 'python app.py'):
    streamlit run src/app.py

Lets a user pick a team, a breakdown, and a minimum at-bat threshold,
then shows BA/SLG pulled live from baseball.db via the queries.py functions.
"""

import sqlite3
import streamlit as st

from queries import (
    DB_PATH,
    get_teams,
    player_ba_slg,
    pitch_ba_slg,
    batted_ball_stats,
    contact_stats,
)


# --- Database connection -----------------------------------------------------
# cache_resource keeps ONE connection alive across Streamlit's reruns instead of
# reopening the DB on every widget click. mode=ro opens it read-only so the app
# can never modify your data. check_same_thread=False is required because
# Streamlit may call into the connection from different threads.
@st.cache_resource
def get_db():
    return sqlite3.connect(
        f"file:{DB_PATH}?mode=ro", uri=True, check_same_thread=False
    )


# --- Cached query wrappers ---------------------------------------------------
# cache_data memoizes results keyed on the arguments, so re-picking the same team
# doesn't re-run the SQL. The connection arg is named _conn (leading underscore)
# so Streamlit skips trying to hash it -- connections aren't hashable.
@st.cache_data
def load_teams(_conn):
    return get_teams(_conn)


@st.cache_data
def load_stats(_conn, breakdown, team, min_ab):
    if breakdown == "Overall":
        return player_ba_slg(_conn, team, min_ab)
    if breakdown == "By pitch type":
        return pitch_ba_slg(_conn, team, min_ab)
    if breakdown == "By batted-ball type":
        return batted_ball_stats(_conn, team, min_ab)
    return contact_stats(_conn, team, min_ab)


# --- UI ----------------------------------------------------------------------
st.title("Batter Performance Explorer")
st.caption("BA and SLG by team, pitch type, and contact quality — 2024 Statcast data.")

conn = get_db()

with st.sidebar:
    st.header("Filters")
    team = st.selectbox("Team", load_teams(conn))
    breakdown = st.radio(
        "Breakdown",
        ["Overall", "By pitch type", "By batted-ball type", "By contact quality"],
    )
    min_ab = st.slider("Minimum at-bats", min_value=1, max_value=300, value=30)

df = load_stats(conn, breakdown, team, min_ab)

st.subheader(f"{team} — {breakdown}")

if df.empty:
    st.warning("No players meet that minimum at-bat threshold. Try lowering it.")
else:
    st.dataframe(df, width="stretch", hide_index=True)
    # A quick BA chart, but only for the flat per-player view.
    if breakdown == "Overall":
        st.bar_chart(df.set_index("batter_name")["BA"])