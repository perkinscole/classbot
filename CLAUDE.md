# Classbot

Software for a one-meter-tall classroom robot on a Jetson Orin Nano: it drives, shows a face, listens, talks, and greets enrolled people. Runs fully offline.

`SPEC.md` is the source of truth. Read it before starting any task. If a request conflicts with it, say so and ask before changing either the code or the spec.

## Where this code runs

- You are almost always on a development laptop, not on the robot. Assume no robot hardware is attached unless told otherwise.
- Everything must run with `--profile sim`. Every hardware device has an interface with a real and a simulated implementation (SPEC section 4.2). When you add or change a device, update both.
- Never import a Jetson-only or hardware-only library at module top level in shared code. Import it inside the real driver so the sim profile works without it installed.
- The robot gets code by `git pull` on the Jetson. Do not assume you can SSH to it.

## Commands

The repo starts empty. These are the commands the spec defines; create them in milestone 0 and keep this list current.

```
pip install -e ".[sim,dev]"        # laptop setup
classbot run --profile sim         # run the whole app with simulated hardware
bash run_mac.sh                    # one-command laptop setup and run (downloads models first)
classbot teleop --profile sim      # keyboard or gamepad driving, on a map of the simulated room
classbot teleop --profile sim --wander   # the same, and it roams when nobody is driving
classbot doctor                    # device, memory and network checks
pytest                             # tests, sim only, no hardware
ruff check . && ruff format .      # lint and format
```

Before saying a task is done: run `ruff check .` and `pytest`, and start `classbot run --profile sim` once to confirm it boots and exits cleanly. Report what you ran and what happened. If something could only be verified on the robot, say that plainly.

## Architecture rules

- One Python process, `asyncio`. Python 3.10+.
- Modules talk only through typed events on the bus (`src/classbot/events.py`). No module imports another module's internals.
- Only `safety` may command `drive`. Everything else publishes `MotionIntent`. Do not add a shortcut around this, including in tests, demos or teleop.
- Slow work (speech-to-text, text-to-speech, face embedding) goes in a worker thread or subprocess, never on the event loop.
- The language model is reached through Ollama on localhost. It may request only the named actions in SPEC B7. It never sets motor speeds.
- No ROS, no cloud services, no new network calls.
- Tunable numbers go in `config/*.toml`, not in code.

## Safety rules (do not weaken)

These protect children standing next to a meter-tall robot. Do not raise a limit, add a bypass flag, or skip one of these to make a test pass or a demo smoother. If one seems wrong, stop and ask.

- Speed cap, acceleration limit, heartbeat watchdog, obstacle stop, emergency stop and battery cutoffs as in SPEC 5.2.
- No autonomous motion unless a range sensor is reporting (S5).
- Every safety rule has a unit test. A change to `safety.py` without a matching test change is incomplete.

## Privacy rules (do not weaken)

The users are middle-school students.

- Face recognition stays off in the default config.
- Never write camera frames, audio or transcripts to disk outside the explicit debug flag.
- Store only a first name and a face embedding for enrolled people, in `data/people.db`. That file is gitignored and must never be committed, copied into fixtures, or printed in logs.
- No telemetry and no outbound connections at runtime.
- Test fixtures use synthetic or public-domain images and generated audio only. Never real students.

## Content rules

- Jokes come from `data/jokes.toml`. Do not have the model generate joke text.
- Anything the robot can say must be appropriate for ages 11 to 14. This includes canned lines, test strings and example prompts.
- Persona text lives in `config/persona.md`. Do not hard-code personality into Python.

## Working style

- Work one milestone at a time, in the order in SPEC section 11. Do not start a later milestone's features early.
- Keep changes small. One module or one requirement per commit, with the requirement ID in the message (for example `safety: heartbeat watchdog (S3)`).
- Write the test with the code. Kinematics, safety, behavior transitions and the output filter must stay covered.
- Prefer the standard library and the dependencies already in `pyproject.toml`. Ask before adding a dependency, and say whether it works on both the laptop and the Jetson (ARM64, CUDA).
- Do not guess hardware facts: encoder counts, serial ports, device names, model sizes that fit in memory. Put a config value with a clear `TODO: measure on robot` and list it in your summary.
- If you learn something on the robot that the spec gets wrong, update `SPEC.md` and `docs/bringup.md` in the same change.

## Open decisions

Do not decide these yourself. They are listed in SPEC section 12: obstacle sensors, wake-word model or button (the words themselves are set in config), robot name, model choices, encoder resolution, student recognition, tilt sensor, mapping sensors and approach, what "understanding the environment" covers. Build so each can be filled in through config.
