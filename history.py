"""Saves usage readings on this computer, outside the project folder so they never reach the repo."""
import os
import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path

FOLDER = (
    Path(os.environ["LOCALAPPDATA"]) if sys.platform == "win32" else Path.home() / "Library/Application Support"
) / "AI Usage Tracker"
DB = FOLDER / "history.db"
INTERVAL = 10  # seconds between saved readings
POINTS = 300  # most points a graph gets


def connect():
    DB.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB)
    # shortcut: keeps every reading forever, thin out old ones if the file gets too big
    db.execute(
        "CREATE TABLE IF NOT EXISTS readings (time INTEGER, source TEXT, metric TEXT, percent REAL,"
        " PRIMARY KEY (time, source, metric)) WITHOUT ROWID"
    )
    return db


def save(readings, now=None):
    """Save {(source, metric): percent}, such as {("lmstudio", "cpu"): 2.5}. None means no reading."""
    now = int(now or time.time())
    rows = [(now, source, metric, value) for (source, metric), value in readings.items() if value is not None]
    with closing(connect()) as db, db:
        db.executemany("INSERT OR REPLACE INTO readings VALUES (?, ?, ?, ?)", rows)


def read(seconds, now=None):
    """The last `seconds` of readings as {"source/metric": [[time, average, highest], ...]}."""
    now = int(now or time.time())
    step = max(INTERVAL, seconds // POINTS)
    series = {}
    with closing(connect()) as db:
        for source, metric, *point in db.execute(
            "SELECT source, metric, time / :step * :step AS slot, avg(percent), max(percent) FROM readings"
            " WHERE time > :start GROUP BY source, metric, slot ORDER BY slot",
            {"step": step, "start": now - seconds},
        ):
            series.setdefault(f"{source}/{metric}", []).append(point)
    return {"step": step, "series": series}
