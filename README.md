# AI Usage Tracker

A local dashboard that tracks the resource usage of the AIs on this computer.

This first version covers the models in [LM Studio](https://lmstudio.ai) on a Mac:

- which models are installed, and which are loaded
- the memory each loaded model uses
- LM Studio's total memory and CPU use, and the Mac's GPU use, as bars, moving graphs, or both
- saved history: the last 5 minutes, hour, 24 hours, 7 days or 30 days

Claude, Grok, Gemini and other AIs are planned, and so is a second computer.

## Run it

You need macOS, Python 3.9 or later, and LM Studio with its local server running (Developer tab, port 1234).

Double-click `AI Usage Tracker.command`, or run:

```bash
python3 app.py
```

The dashboard opens at http://127.0.0.1:8765 and refreshes every 3 seconds. There is nothing else to install.

## How it works

- `lmstudio.py` reads the model list from LM Studio's local API and measures its processes.
- `history.py` saves readings in a SQLite file. Each has a source and a metric, so other AIs can be added.
- `app.py` takes the readings, and serves the page and the numbers only to this computer.
- `index.html` is the dashboard.

It only reads. It never loads models, sees chats, or sends anything off the computer.

A reading is saved every 10 seconds while the tracker runs, even with the page closed. History stays on this computer, in
`~/Library/Application Support/AI Usage Tracker/history.db`. It holds only times and percentages, never chats. Delete that
file to clear it.

Two limits come from what LM Studio and macOS report. GPU use is for the whole Mac, not LM Studio alone. When several
models are loaded, memory per model is an estimate, because LM Studio doesn't say which process runs which model.

## Test

```bash
python3 -m unittest
```
