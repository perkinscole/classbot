# Classbot

Software for a one-meter-tall classroom robot on a Jetson Orin Nano. It runs fully offline.
`SPEC.md` is the source of truth for what it does and in what order it gets built.

Status: milestone 2 (vision). `classbot run --profile sim` opens an 800x480 window with the
animated face and turns on the webcam. The eyes follow the nearest face. Faces are only found,
never identified, and no image is saved. The voice loop and personality come next, then driving
once the robot is built.

If there is no webcam the app still runs, and tries the camera again every few seconds.

## Face window keys

| Key | What it does |
| --- | --- |
| `1` to `8` | Preview an expression: idle, listening, thinking, talking, happy, confused, sleepy, alarmed |
| `Tab` | Show or hide the status strip (battery, state, last transcript) |
| `Esc` | Quit |

On a machine with no screen, set `SDL_VIDEODRIVER=dummy` to run without a window.

## Laptop setup

```
pip install -e ".[sim,dev]"
classbot run --profile sim         # runs until Ctrl-C
classbot run --profile sim --duration 2
pytest
ruff check . && ruff format .
```

No robot hardware is needed. The `sim` profile uses simulated devices.

## Configuration

`config/default.toml` holds every setting. `config/sim.toml` and `config/robot.toml` override only
what differs. An environment variable named `CLASSBOT_<SECTION>__<KEY>` overrides a single value,
for example `CLASSBOT_HEARING__STT_MODEL=small.en`.

The config directory is found in this order: `--config-dir`, the `CLASSBOT_CONFIG_DIR` environment
variable, `./config`, then the `config/` folder of the source checkout.
