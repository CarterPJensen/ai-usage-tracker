#!/bin/sh
# Double-click in Finder to start the tracker.
cd "$(dirname "$0")" && exec python3 app.py
