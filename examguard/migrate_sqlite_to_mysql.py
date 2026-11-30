"""
One-time helper: copy the data from the old SQLite file
(database/examguard.db) into the new MySQL `examguard` database.

    python migrate_sqlite_to_mysql.py

Safe to re-run: rows whose primary key already exists are skipped.
"""

import os
import sqlite3

from database import init_db, get_db

SQLITE_FILE = os.path.join("database", "examguard.db")

# Parents first so foreign keys are satisfied.
TABLES = [
    "candidates", "exam_sessions", "face_events", "browser_events",
    "suspicious_events", "integrity_scores", "alerts", "incident_logs",
    "evidence", "ai_reports",
]


def main():
    if not os.path.exists(SQLITE_FILE):
        print("No SQLite file found at", SQLITE_FILE)
        return

    init_db()

    source = sqlite3.connect(SQLITE_FILE)
    source.row_factory = sqlite3.Row
    target = get_db()

    try:
        for table in TABLES:
            try:
                rows = source.execute(f"SELECT * FROM {table}").fetchall()
            except sqlite3.OperationalError:
                print(f"{table}: not in SQLite, skipped")
                continue

            if not rows:
                print(f"{table}: 0 rows")
                continue

            columns = rows[0].keys()
            column_list = ", ".join(f"`{c}`" for c in columns)
            marks = ", ".join("?" for _ in columns)

            for row in rows:
                target.execute(
                    f"INSERT IGNORE INTO {table} ({column_list}) VALUES ({marks})",
                    tuple(row[c] for c in columns),
                )

            target.commit()
            print(f"{table}: {len(rows)} rows copied")

    finally:
        source.close()
        target.close()


if __name__ == "__main__":
    main()
