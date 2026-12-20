# Tuningbird

A Flappy Bird style game you control with your voice. A high note keeps the bird high, a low note keeps it low, and everything in between works smoothly.

Play in your browser: https://sebasman15.github.io/toonvogel/

## Run the desktop version

Double-click `start.bat` (Python 3.10 or newer), or:

```powershell
py -3 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python main.py
```

The first time, you sing your lowest and highest comfortable notes. Those become the bottom and top of the screen. You start, continue and play again by holding a note.

## Web version

The `docs/` folder holds the same game in JavaScript, with no build step or dependencies. Browsers only allow the microphone over https, so put the folder on an https host such as GitHub Pages (branch `main`, folder `/docs`). To try it locally:

```powershell
.venv\Scripts\python -m http.server 8731 --bind 127.0.0.1 --directory docs
```

After changing anything in `docs/`, raise every `?v=` number in `index.html`, `app.js` and `art.js` to the same new value. Otherwise browsers may mix old and new files.

Sound is only processed in the browser. Settings and best scores stay on the player's device.

## Settings

| Setting | What it does |
| --- | --- |
| Distance between pipes | Horizontal space between the pipes |
| Gap size | Vertical height of the gap |
| Gap height variation | How much the gaps move up and down; 0% is always centred |
| Speed | How fast the pipes come towards you |
| Bird response | High is direct, low is calmer |
| Microphone sensitivity | Raise it for a soft voice, lower it for background noise |
| When silent | The bird sinks slowly, or hovers |

The best score is kept for each combination of the first four settings.

Keys: Esc pauses or goes back, F11 is full screen (desktop version).

## If your voice is not picked up well

- Sing a steady sound ("aaa" or "ooo"). Whispering and blowing have no pitch.
- Does a long note drop out? Turn off noise suppression or audio enhancements for the microphone in Windows.
- Music from your speakers also steers the bird.

## Tests

```powershell
.venv\Scripts\python -m unittest
node --test test_web.mjs
```
