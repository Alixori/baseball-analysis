"""
queries.py - Reusable BA/SLG queries against baseball.db.

Each function takes an open SQLite connection plus a team, runs a SQL
aggregation against the batting_events view, and returns a pandas DataFrame.
Both the notebook and the eventual Streamlit app call these.

Quick smoke test from the project root:
    python src/queries.py
"""

from pathlib import Path
import sqlite3
import pandas as pd

# Resolve the DB path relative to this file so it works from any working dir.
ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "baseball.db"


def get_connection(db_path=DB_PATH):
    """Open a connection to the database. Caller is responsible for closing it."""
    return sqlite3.connect(db_path)


def get_teams(conn):
    """
    Return a sorted list of team abbreviations present in the data.
    Use this to populate a dropdown so the UI can only offer valid teams
    (no typos, no 'Yankees' vs 'NYY' mismatches).
    """
    query = """
        SELECT DISTINCT batting_team
        FROM batting_events
        WHERE batting_team IS NOT NULL
        ORDER BY batting_team;
    """
    return pd.read_sql(query, conn)["batting_team"].tolist()


def player_ba_slg(conn, team, min_ab=50):
    """
    BA and SLG per batter for one team. Mirrors old notebook Cell 7.

    The '?' marks are placeholders: the actual values (team, min_ab) are passed
    separately to read_sql and substituted safely by SQLite. This keeps user
    input (like a team picked in Streamlit) from being injected into the SQL.
    """
    query = """
        SELECT batter_name,
               SUM(is_ab)                                     AS AB,
               SUM(is_hit)                                    AS H,
               ROUND(1.0 * SUM(is_hit)      / SUM(is_ab), 3)  AS BA,
               ROUND(1.0 * SUM(total_bases) / SUM(is_ab), 3)  AS SLG
        FROM batting_events
        WHERE batting_team = ? AND is_ab = 1
        GROUP BY batter_name
        HAVING SUM(is_ab) >= ?
        ORDER BY BA DESC;
    """
    return pd.read_sql(query, conn, params=(team, min_ab))


def pitch_ba_slg(conn, team, min_ab=10):
    """
    BA and SLG per batter, broken out by pitch type. Mirrors old Cell 8.
    Same query as player_ba_slg, with pitch_name added to SELECT and GROUP BY.
    """
    query = """
        SELECT batter_name,
               pitch_name,
               SUM(is_ab)                                     AS AB,
               SUM(is_hit)                                    AS H,
               ROUND(1.0 * SUM(is_hit)      / SUM(is_ab), 3)  AS BA,
               ROUND(1.0 * SUM(total_bases) / SUM(is_ab), 3)  AS SLG
        FROM batting_events
        WHERE batting_team = ? AND is_ab = 1
        GROUP BY batter_name, pitch_name
        HAVING SUM(is_ab) >= ?
        ORDER BY batter_name, BA DESC;
    """
    return pd.read_sql(query, conn, params=(team, min_ab))


def batted_ball_stats(conn, team, min_ab=10):
    """
    BA and SLG per batter, broken out by batted-ball type
    (ground_ball / line_drive / fly_ball / popup).

    Filters out rows where batted_ball_type IS NULL -- those are at-bats with no
    launch data (strikeouts), which aren't balls in play and would otherwise form
    a meaningless NULL bucket. Drop that filter if you want a 'no contact' group.
    """
    query = """
        SELECT batter_name,
               batted_ball_type,
               SUM(is_ab)                                     AS AB,
               SUM(is_hit)                                    AS H,
               ROUND(1.0 * SUM(is_hit)      / SUM(is_ab), 3)  AS BA,
               ROUND(1.0 * SUM(total_bases) / SUM(is_ab), 3)  AS SLG
        FROM batting_events
        WHERE batting_team = ? AND is_ab = 1 AND batted_ball_type IS NOT NULL
        GROUP BY batter_name, batted_ball_type
        HAVING SUM(is_ab) >= ?
        ORDER BY batter_name, BA DESC;
    """
    return pd.read_sql(query, conn, params=(team, min_ab))


def contact_stats(conn, team, min_ab=10):
    """
    BA and SLG per batter, broken out by contact quality
    (hard / medium / soft), based on exit velocity (launch_speed).
    Same NULL handling as batted_ball_stats.
    """
    query = """
        SELECT batter_name,
               contact_quality,
               SUM(is_ab)                                     AS AB,
               SUM(is_hit)                                    AS H,
               ROUND(1.0 * SUM(is_hit)      / SUM(is_ab), 3)  AS BA,
               ROUND(1.0 * SUM(total_bases) / SUM(is_ab), 3)  AS SLG
        FROM batting_events
        WHERE batting_team = ? AND is_ab = 1 AND contact_quality IS NOT NULL
        GROUP BY batter_name, contact_quality
        HAVING SUM(is_ab) >= ?
        ORDER BY batter_name, BA DESC;
    """
    return pd.read_sql(query, conn, params=(team, min_ab))


if __name__ == "__main__":
    # Smoke test: eyeball a couple of breakdowns for NYY.
    conn = get_connection()
    try:
        teams = get_teams(conn)
        print(f"{len(teams)} teams available: {', '.join(teams)}\n")

        print("Player BA/SLG (NYY, min 50 AB):")
        print(player_ba_slg(conn, "NYY").to_string(index=False))

        print("\nContact quality (NYY, min 10 AB):")
        print(contact_stats(conn, "NYY").to_string(index=False))
    finally:
        conn.close()