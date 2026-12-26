# Classbot

Software for a one-meter-tall classroom robot on a Jetson Orin Nano. It runs fully offline.
`SPEC.md` is the source of truth for what it does and in what order it gets built.

Status: milestone 4 (personality), laptop half. `classbot run --profile sim` opens the face,
turns on the webcam, and can hold a spoken conversation: persona, jokes from the joke book, an
output filter, and a few actions the model can ask for. Driving comes once the robot is built.

## Quick start on a Mac

```
bash run_mac.sh
```

That one command sets everything up (the first run downloads models and takes a while) and
opens the robot's face in its own window. Install [Ollama](https://ollama.com/download) first
if you want it to answer questions; without it the robot only says canned lines.

Known on macOS (Apple silicon):

- OpenCV 5.1 is killed by macOS as soon as it loads (invalid code signature), so the project
  stays on OpenCV 4.
- If the camera light is off, the app may be using a nearby iPhone as camera 0. Run
  `CLASSBOT_VISION__CAMERA_INDEX=1 bash run_mac.sh` to use the next camera.
- The robot never shows the camera picture. The eyes following your face is the sign it works.

Before the robot talks with students: read `config/persona.md`, `data/jokes.toml` and
`data/blocklist.toml`, add your district's word list to the blocklist, and do the review in
`docs/personality_review.md`.

## Talking to it

1. Sit where the camera can see your face, within about two meters (the eyes follow you).
2. Say "robot" or "classbot", with your question if you like: "Robot, how far is the moon?"
   Pressing `Space` in the face window also works, and does not need the camera.
3. If you only said the wake word, the face changes to listening. Ask your question. It stops
   listening when you pause.
4. It thinks, answers out loud, then listens again for a follow-up. No wake word needed.
5. If nobody speaks for a few seconds it goes back to idle.

The microphone is open only in a conversation, or to listen for the wake word while someone is
close and facing the robot. Anything heard without the wake word is thrown away at once. Nothing
heard or said is saved or logged. To turn the wake word off and use `Space` only, set
`wake = "key"` under `[hearing]` in `config/default.toml`. The wake words are `wake_words` there.

## One-time setup for speech

Each part is optional. The app starts without any of them and logs a warning saying what is
missing. Which models the robot will use is not decided yet (SPEC section 12), so the config
ships with the language model and voice blank. Set them for your laptop in `config/sim.toml` or
with environment variables. The names below are examples only.

```
# Speech-to-text: fetch the model named in [hearing] stt_model. Needs the internet once.
python scripts/fetch_models.py

# Voice: download a Piper voice, then point the config at its .onnx file.
python -m piper_tts.download_voices en_US-lessac-medium --download-dir models/piper
export CLASSBOT_VOICE__PIPER_VOICE=models/piper/en_US-lessac-medium.onnx

# Language model: install Ollama, pull a small model, then name it in the config.
ollama pull llama3.2:3b
export CLASSBOT_BRAIN__MODEL=llama3.2:3b
```

On Linux the microphone and speaker also need PortAudio: `sudo apt install libportaudio2`.

If the microphone never notices you, or never stops listening, adjust `[hearing] vad_threshold`
(lower for a quiet microphone, higher for a noisy room).

## Face window keys

| Key | What it does |
| --- | --- |
| `Space` | Start listening without the wake word |
| `1` to `8` | Preview an expression: idle, listening, thinking, talking, happy, confused, sleepy, alarmed |
| `Tab` | Show or hide the status strip (battery, state, last transcript) |
| `Esc` | Quit |

The webcam finds faces so the eyes can follow the nearest one. Faces are only found, never
identified, and no image is saved. If there is no webcam the app still runs.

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

## Testing the lidar

Plug the RPLIDAR C1's USB adapter into a Mac, a Linux laptop or the Jetson, then:

```
python3 scripts/lidar_view.py          # finds it, starts it, opens a live map in the browser
python3 scripts/lidar_view.py --demo   # the same view with pretend data, no lidar needed
```

It shows a map from above, the nearest thing, and checks on the speed and data. It needs only
`pyserial`, and offers to install a private copy the first time. If it cannot tell which port is
the lidar, `--list` shows them and `--port` picks one. Press Ctrl-C to stop the lidar. Nothing it
sees is saved. It was written from Slamtec's datasheet and protocol. A real C1 answers it
and spins; the live map has not been confirmed on one yet.

## Configuration

`config/default.toml` holds every setting. `config/sim.toml` and `config/robot.toml` override only
what differs. An environment variable named `CLASSBOT_<SECTION>__<KEY>` overrides a single value,
for example `CLASSBOT_HEARING__STT_MODEL=small.en`.

The config directory is found in this order: `--config-dir`, the `CLASSBOT_CONFIG_DIR` environment
variable, `./config`, then the `config/` folder of the source checkout.
