"""
build_db.py - Load the Statcast CSV into a local SQLite database.

Run once per season, after fetch_data.py has produced the CSV:
    python src/build_db.py

Creates data/baseball.db with:
  - statcast        : the raw pull, one row per pitch
  - players         : (mlbam_id, name) lookup, built from the batter IDs in the data
  - batting_events  : a VIEW adding hit / at-bat / total-base flags, batting team,
                      batter name, and batted-ball / contact-quality buckets,
                      filtered to at-bat-ending pitches only
"""

from pathlib import Path
import sqlite3
import pandas as pd
from pybaseball import playerid_reverse_lookup

# Resolve paths relative to the project root so this runs no matter where you
# launch it from (project root, src/, etc.). __file__ is this script's path.
ROOT = Path(__file__).resolve().parent.parent
CSV_PATH = ROOT / "data" / "statcast_2024.csv"
DB_PATH = ROOT / "data" / "baseball.db"


def main():
    print(f"Reading {CSV_PATH} ...")
    # low_memory=False avoids dtype warnings on the wide, mixed-type Statcast CSV
    data = pd.read_csv(CSV_PATH, low_memory=False)
    print(f"  {len(data):,} rows loaded")

    conn = sqlite3.connect(DB_PATH)
    try:
        # 1) Raw data -> statcast table. if_exists="replace" makes re-runs clean.
        print("Writing statcast table ...")
        data.to_sql("statcast", conn, if_exists="replace",
                    index=False, chunksize=10_000)

        # 2) players table: look up names for the batter IDs actually present.
        print("Looking up batter names ...")
        batter_ids = data["batter"].dropna().astype(int).unique().tolist()
        names = playerid_reverse_lookup(batter_ids, key_type="mlbam")
        players = pd.DataFrame({
            "mlbam_id": names["key_mlbam"],
            "name": names["name_first"].str.strip() + " " + names["name_last"].str.strip(),
        })
        players.to_sql("players", conn, if_exists="replace", index=False)
        print(f"  {len(players):,} players")

        # 3) batting_events view: derived flags + team + batter name + buckets.
        #    This bakes in your Cell 3-6 logic so analysis queries stay short.
        #    launch_angle / launch_speed are only filled on balls in play, so the
        #    NULL branch keeps strikeouts/walks out of the contact buckets.
        print("Creating batting_events view ...")
        conn.executescript("""
            DROP VIEW IF EXISTS batting_events;
            CREATE VIEW batting_events AS
            SELECT
                s.*,
                CASE WHEN s.events IN ('single','double','triple','home_run')
                     THEN 1 ELSE 0 END AS is_hit,
                CASE WHEN s.events IN ('single','double','triple','home_run','strikeout',
                                       'field_out','grounded_into_double_play','force_out',
                                       'field_error','double_play','triple_play')
                     THEN 1 ELSE 0 END AS is_ab,
                CASE s.events WHEN 'single'   THEN 1
                              WHEN 'double'   THEN 2
                              WHEN 'triple'   THEN 3
                              WHEN 'home_run' THEN 4
                              ELSE 0 END AS total_bases,
                CASE WHEN s.inning_topbot = 'Bot' THEN s.home_team
                     ELSE s.away_team END AS batting_team,
                CASE WHEN s.launch_angle IS NULL THEN NULL
                     WHEN s.launch_angle < 10 THEN 'ground_ball'
                     WHEN s.launch_angle < 25 THEN 'line_drive'
                     WHEN s.launch_angle < 50 THEN 'fly_ball'
                     ELSE 'popup' END AS batted_ball_type,
                CASE WHEN s.launch_speed IS NULL THEN NULL
                     WHEN s.launch_speed >= 95 THEN 'hard'
                     WHEN s.launch_speed >= 80 THEN 'medium'
                     ELSE 'soft' END AS contact_quality,
                p.name AS batter_name
            FROM statcast s
            LEFT JOIN players p ON s.batter = p.mlbam_id
            WHERE s.events IS NOT NULL;
        """)

        # Optional: index on batter speeds up the join on big pulls.
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_statcast_batter ON statcast(batter);"
        )

        conn.commit()

        # Sanity check
        n = conn.execute("SELECT COUNT(*) FROM batting_events;").fetchone()[0]
        print(f"Done. batting_events has {n:,} at-bat-ending rows -> {DB_PATH}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()