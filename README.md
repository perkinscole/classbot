# Classbot

Software for a one-meter-tall classroom robot on a Jetson Orin Nano. It runs fully offline.
`SPEC.md` is the source of truth for what it does and in what order it gets built.

Status: milestones 5 (drive) and 6 (wander), laptop half. `classbot run --profile sim` opens the
face, turns on the webcam, and can hold a spoken conversation: persona, jokes from the joke book,
an output filter, and a few actions the model can ask for. Driving, the safety rules and roaming
work in a simulated classroom. None of the driving code has run on the robot yet.

## Watch it drive

```
classbot teleop --profile sim            # drive it yourself on a map of a pretend classroom
classbot teleop --profile sim --wander   # let go of the keys and it roams by itself
```

Arrow keys or a gamepad drive while held. `X` or `Space` is the emergency stop and `C` clears it.
The room is described in `config/sim_room.toml`.

Before it can drive for real:

- Calibrate `encoder_counts_per_rev` and check `track_width_m`. The 3D model has the drive wheels
  0.482 m apart and the config says 0.410 m. TODO: measure on robot.
- Write a driver for the range sensors. Until then the robot only moves with a person driving.
- Fit six range sensors: four low on the front, with the outer two turned 15 degrees outward, and
  two at table height. Sensors near the floor look under a desk. Each sensor's distance is
  counted from the front of the base, because the chest sits behind it.
- Fit both lidars, one low and one level at table height, then set their ports, positions and view
  angles in `[lidar]` and switch `driver` to "rplidar" in `config/robot.toml`. That driver has only
  been tested against a pretend serial port.
- With both lidars working it roams in curves. If either one drops out it goes back to straight
  lines and turning on the spot. Nothing looks straight behind it, and nothing sees things whose
  edge is between the lidars' heights, such as a chair seat, except by their legs. In the map
  window the green dots are what the lower lidar sees and the purple ones the upper.
- "Stop" is only heard when the microphone is open (SPEC H1): in a conversation, or as
  "robot, stop" from someone close and facing the robot. Keep the red button within reach.
- Not built yet: the calibration command (D6), and turning to face the person who is talking.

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

## Configuration

`config/default.toml` holds every setting. `config/sim.toml` and `config/robot.toml` override only
what differs. An environment variable named `CLASSBOT_<SECTION>__<KEY>` overrides a single value,
for example `CLASSBOT_HEARING__STT_MODEL=small.en`.

The config directory is found in this order: `--config-dir`, the `CLASSBOT_CONFIG_DIR` environment
variable, `./config`, then the `config/` folder of the source checkout.
