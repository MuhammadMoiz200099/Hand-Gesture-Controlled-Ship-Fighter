# Hand-Motion Ship Fighter 🚀✋

A Python ship-shooter where you control the ship by moving your hand in front of your webcam.

- **Hand right → ship right**
- **Hand left → ship left**
- **Hand up → ship up**
- **Hand down → ship down**

## Why it's smooth & fast

1. **Threaded hand tracking** — `hand_tracker.py` runs OpenCV capture and MediaPipe hand
   detection on a background thread. The game loop never waits for the camera.
2. **Decoupled FPS** — the game targets up to 240 FPS with vsync; the camera/tracker
   typically runs at 30–60 FPS. The game just reads the latest hand position every frame.
3. **Frame-rate independent exponential smoothing** — the ship glides toward the
   target hand position with `exp_smooth()` using `dt`, so motion is buttery at any FPS.
4. **MediaPipe model_complexity = 0** (the fastest model) and a single hand only.
5. **Camera buffer size = 1** so we always read the freshest frame.

## Install

```bash
cd "/Users/msiddique/Documents/GAMES "
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

> macOS: the first run will prompt for **Camera permission** for your terminal/IDE.

## Run

```bash
python game.py
```

### Keys
| Key | Action |
|-----|--------|
| Hand motion | Move ship (auto-fires) |
| `SPACE` | Manual extra shot |
| `P` | Toggle webcam preview window |
| `F` | Toggle fullscreen |
| `R` | Restart after Game Over |
| `ESC` / `Q` | Quit |

## Tuning

In `game.py`:

- `SHIP_SMOOTHING` — higher = snappier, lower = floatier (default `18.0`).
- `DEAD_ZONE` — ignore tiny hand jitter (default `0.02`).
- `TARGET_FPS` — game frame cap.
- `AUTO_FIRE_EVERY`, `ENEMY_SPAWN_EVERY` — gameplay pacing.

In `hand_tracker.py`:

- `cap_width / cap_height / cap_fps` — lower resolution = higher detection FPS.
- `model_complexity` — keep at `0` for max speed.

## Files

- `hand_tracker.py` — threaded webcam + MediaPipe hand detector.
- `game.py` — Pygame ship game (entry point).
- `requirements.txt` — dependencies.


Developed by Anas Siddique