# AI Usage Tracker

A local dashboard that tracks the resource usage of the AIs on this computer.

This first version covers the models in [LM Studio](https://lmstudio.ai) on a Mac:

- which models are installed, and which are loaded
- the memory each loaded model uses
- LM Studio's total memory and CPU use, and the Mac's GPU use, as bars, moving graphs, or both
- saved history: the last 5 minutes, hour, 24 hours, 7 days or 30 days

Claude, Grok, Gemini and other AIs are planned. So are a Windows PC as a second computer, and apps for iPhone and Windows.

## Install the Mac app

You need an Apple silicon Mac with macOS 14.5 or later, Apple's Command Line Tools (`xcode-select --install`), and LM Studio
with its local server running (Developer tab, port 1234).

```bash
./mac/build.sh
```

Open `dist/AI Usage Tracker.dmg` and drag the app to Applications. Closing the window keeps the tracker recording, and
quitting the app stops it. The app isn't notarized by Apple, so a Mac that downloads it blocks the first open until you allow
it in System Settings > Privacy & Security.

## Run it without the app

Double-click `AI Usage Tracker.command`, or run `python3 app.py`. The same dashboard opens in your browser at
http://127.0.0.1:8765. Both ways share one saved history.

## See it on your phone

[Tailscale](https://tailscale.com) can show the dashboard to your own devices on any network, without putting it on the public
internet. Sign in to Tailscale on the Mac and the phone, then run this once on the Mac:

```bash
tailscale serve --bg --http=80 8765
```

`tailscale serve status` shows the address. Open it on the phone, then use Share > Add to Home Screen in Safari for an icon.
The Mac must be awake with the tracker running. To turn this off, run
`tailscale serve --http=80 off`.

Anyone allowed to reach the Mac on your Tailscale network can see the dashboard. The address starts with `http`, but Tailscale
encrypts the connection between the devices.

## How it works

- `lmstudio.py` reads the model list from LM Studio's local API and measures its processes.
- `history.py` saves readings in a SQLite file. Each has a source and a metric, so other AIs can be added.
- `app.py` takes the readings, and serves the page and the numbers only to this computer, and to your Tailscale devices if you turn that on.
- `index.html` is the dashboard.
- `mac/main.swift` is the Mac app: a window for the dashboard that starts and stops the tracker.

It only reads. It never loads models, sees chats, or sends anything to an outside service.

A reading is saved every 10 seconds while the tracker runs, even with the page closed. History stays on this computer, in
`~/Library/Application Support/AI Usage Tracker/history.db`. It holds only times and percentages, never chats. Delete that
file to clear it.

Two limits come from what LM Studio and macOS report. GPU use is for the whole Mac, not LM Studio alone. When several
models are loaded, memory per model is an estimate, because LM Studio doesn't say which process runs which model.

## Test

```bash
python3 -m unittest
```
