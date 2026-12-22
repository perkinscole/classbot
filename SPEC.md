# Classbot software spec

Version 0.5 (draft), 2026-12-09

Software for a one-meter-tall classroom robot: it drives around a room, shows a face on a screen, listens, talks back with a sense of humor, and can greet people who have opted in to being recognized. Everything runs on the robot with no internet connection.

"Classbot" is a placeholder name. Rename the package when the robot has a name.

## 1. Goals

1. Drive safely at walking pace in a classroom, by remote control first and on its own later.
2. Hold short spoken conversations with students: answer, joke, react.
3. Show an animated face that reflects what the robot is doing (idle, listening, thinking, talking, confused).
4. Greet enrolled people by name.
5. Run fully offline on the Jetson Orin Nano.
6. Be developed on a laptop. Every hardware device has a simulated stand-in so the whole app runs without the robot.
7. Later, build a map of the room and use it to get around (last milestone, see section 12).

## 2. Non-goals for v1

- Arms, grippers, or servos.
- Cloud services, accounts, or a phone app.
- ROS. The design keeps module boundaries clean enough to move to ROS 2 later if needed.
- Recognizing anyone who has not been enrolled on purpose.

## 3. Hardware the software talks to

| Device | Connection | Used by |
| --- | --- | --- |
| Jetson Orin Nano dev kit (8 GB) | n/a | runs everything |
| RoboClaw 2x7A, two 12 V gearmotors with quadrature encoders | USB serial (`/dev/ttyACM*`) | `drive` |
| Pi Camera v2 (IMX219) | CSI | `vision` |
| USB speakerphone | USB audio (ALSA) | `hearing`, `voice` |
| 5-inch 800x480 screen | DisplayPort via HDMI adapter | `face` |
| 3S LiPo, 11.1 V nominal | read through RoboClaw main-battery voltage | `safety` |
| Six VL53L1X (TOF400C) range sensors through a TCA9548A multiplexer | I2C | `safety` |
| Two Slamtec RPLIDAR C1 lidars, one on the base and one on the chest at table height | USB serial, one adapter each | `lidar` |

Robot geometry, used by `drive`: wheel diameter 85 mm, wheel track 410 mm. Encoder counts per wheel revolution depend on the motor bought and go in config.

Hardware notes to confirm during bring-up:

- The Orin Nano dev kit's camera connectors are 22-pin. The Pi Camera v2 ships with a 15-pin ribbon, so a 15-to-22-pin adapter cable is needed, and the IMX219 has to be enabled with the `jetson-io` tool before it shows up.
- Record the JetPack version on the robot in `docs/bringup.md`. CUDA-enabled builds of the speech and vision libraries are tied to it.

## 4. Architecture

One Python application, one process, `asyncio` event loop. Modules do not call each other directly. They publish and subscribe to typed events on an in-process bus. Anything slow (speech-to-text, text-to-speech, face embedding) runs in a worker thread or subprocess and reports back as an event. The language model runs in Ollama as a separate local service, reached over HTTP on localhost.

```
 hearing ──► transcript ──► brain ──► say ──► voice ──► speaker
    ▲                         │
 wake / face-present          ├──► expression ──► face (screen)
                              └──► motion intent ─┐
 vision ──► person events ──► behavior ───────────┼──► safety ──► drive ──► RoboClaw
 range sensors ──────────────────────────────────►│
 lidars ──► scans ──► behavior (planning only)    │
 battery voltage ────────────────────────────────►┘
```

`safety` sits between every source of motion and the motors. Nothing else may command `drive`.

### 4.1 Modules

| Module | Responsibility |
| --- | --- |
| `bus` | Async publish/subscribe with typed event dataclasses. |
| `config` | Loads `config/default.toml`, then a profile (`sim.toml` or `robot.toml`), then environment overrides. |
| `drive` | Converts linear and angular velocity into wheel speeds, sends them to the RoboClaw, reads encoders and battery voltage, publishes odometry. |
| `safety` | Speed and acceleration limits, obstacle stop, heartbeat watchdog, low-battery handling, emergency stop. |
| `vision` | Camera capture, face detection, optional recognition of enrolled people. |
| `hearing` | Microphone capture, wake word, voice activity detection, speech-to-text. |
| `brain` | Persona prompt, conversation state, language-model calls, curated joke bank, content filter. |
| `voice` | Text-to-speech and playback. Tells `hearing` when the robot is speaking. |
| `face` | Full-screen animated face driven by expression events. |
| `lidar` | Reads the two lidars and publishes a scan per turn. |
| `behavior` | Top-level state machine: what the robot is doing right now. |
| `teleop` | Keyboard and gamepad driving for testing and demos. |
| `cli` | `classbot run`, `classbot teleop`, `classbot enroll`, `classbot forget`, `classbot doctor`. |

### 4.2 Hardware abstraction

Each device module has an interface and two implementations, picked by config:

| Interface | `robot` profile | `sim` profile |
| --- | --- | --- |
| `MotorController` | RoboClaw over USB | Kinematic simulator that integrates wheel speeds and prints or plots pose |
| `Camera` | CSI camera through GStreamer | Laptop webcam, or a folder of test images |
| `Microphone` / `Speaker` | ALSA device by name | Laptop default audio, or WAV files in and out |
| `Display` | Full-screen 800x480 | 800x480 window |
| `RangeSensor` | Real sensors | Scripted distances |
| `LidarDevice` | RPLIDAR C1 over USB serial | Scans of the simulated room |

`classbot run --profile sim` must work on a laptop with no robot attached. This is the default development loop.

### 4.3 Events

| Event | Published by | Payload |
| --- | --- | --- |
| `MotionIntent` | `behavior`, `teleop` | linear m/s, angular rad/s, source |
| `MotionCommand` | `safety` | limited linear and angular velocity |
| `Odometry` | `drive` | x, y, heading, wheel speeds |
| `BatteryState` | `drive` | volts, level (`ok`, `low`, `critical`) |
| `ObstacleState` | `safety` | nearest distance per sensor, blocked flag |
| `LidarScan` | `lidar` | which lidar, when, where it sits, angle and distance of each echo |
| `EStop` | `safety`, `teleop` | reason, latched flag |
| `PersonSeen` | `vision` | track id, bounding box, distance estimate, name if enrolled |
| `PersonLost` | `vision` | track id |
| `WakeHeard` | `hearing` | timestamp |
| `Transcript` | `hearing` | text, confidence |
| `Say` | `brain`, `behavior` | text, expression hint |
| `SpeakingStarted` / `SpeakingFinished` | `voice` | utterance id |
| `Expression` | `brain`, `behavior` | one of `idle`, `listening`, `thinking`, `talking`, `happy`, `confused`, `sleepy`, `alarmed` |
| `StateChanged` | `behavior` | from, to |
| `ShutdownRequested` | `face`, `cli` | reason |
| `KeyPressed` | `face` | key name |
| `ActionRequested` | `brain` | action name (one of the five in B7) |
| `ListenTimeout` | `hearing` | none: it was listening and nobody spoke |
| `ReplyFinished` | `brain` | ok flag: the last `Say` of a reply has been published |
| `SpeechLevel` | `voice` | loudness of the speech being played, 0 to 1 |

### 4.4 Behavior states

| State | Entered when | What it does |
| --- | --- | --- |
| `IDLE` | startup, or nothing happening | Face idles and blinks. Motors stopped. |
| `WANDER` | enabled and idle for a while | Slow roaming with obstacle avoidance. Off by default until the Wander milestone. In smooth curves while both lidars and the wheel sensors report, remembering what has gone out of view. Otherwise in straight lines, turning on the spot. |
| `ATTEND` | a person is close and facing the robot, or the wake word is heard, or a reply has just been spoken | Stops, turns to face the person, listens. Returns to `IDLE` if nobody speaks. Outside this state `hearing` has the microphone open only to listen for the wake word, and only while a person is close and facing the robot (H1). |
| `CONVERSE` | a transcript arrives | Thinks and speaks, then returns to `ATTEND` to listen for a follow-up. Returns to `IDLE` if the model fails. |
| `TELEOP` | a gamepad or keyboard takes control | Human drives. Speech still works. |
| `LOW_BATTERY` | battery level is `low` | Stops wandering, says it needs charging, face goes sleepy. |
| `STOPPED` | emergency stop is latched | Motors disabled until cleared by a person. |

## 5. Module requirements

### 5.1 Drive

- D1. Accept velocity commands only from `safety`.
- D2. Convert linear and angular velocity to left and right wheel speeds using wheel diameter and track from config, and command the RoboClaw in closed-loop speed mode using the encoders.
- D3. Use the `basicmicro` Python package for the RoboClaw protocol.
- D4. Publish `Odometry` at 20 Hz and `BatteryState` at 1 Hz.
- D5. On serial error or disconnect, publish `EStop` and keep trying to reconnect.
- D6. Provide a calibration command that drives a set distance and a set rotation so counts-per-revolution and track width can be corrected in config.

### 5.2 Safety

- S1. Maximum linear speed 0.30 m/s and maximum turn rate 1.0 rad/s by default, both in config. The hardware can go faster, so the cap is enforced here and again as a RoboClaw speed limit.
- S2. Limit acceleration and deceleration so a one-meter-tall robot does not rock. Default 0.3 m/s².
- S3. Heartbeat watchdog: if no fresh `MotionIntent` arrives within 300 ms, command zero speed. Also set the RoboClaw's own serial timeout if its firmware supports one, so the motors stop even if the Jetson hangs.
- S4. Obstacle stop: if any forward range sensor reads under 35 cm, forward motion is blocked. Turning in place and reversing stay allowed.
- S5. No autonomous motion at all unless at least one working range sensor is reporting. Teleop is exempt but still speed-limited.
- S6. Emergency stop from the gamepad, the keyboard, and the spoken word "stop". It latches until cleared by a person.
- S7. Battery: `low` at 10.5 V stops wandering. `critical` at 9.9 V stops all motion and announces shutdown. Thresholds in config.
- S8. `safety` is covered by unit tests for every rule above, run against the simulator in CI.

### 5.3 Vision

- V1. Capture at 640x480 or higher, 15 frames per second or better.
- V2. Detect faces and track them between frames. Publish `PersonSeen` and `PersonLost`.
- V3. Estimate rough distance from face size to decide whether someone is close enough to talk to.
- V4. Recognition is a separate, optional stage that is off by default. See section 7.
- V5. Frames are processed in memory and never written to disk, except by an explicit debug command.

### 5.4 Hearing

- H1. Listening is gated. The robot transcribes speech only after the wake word or while a person is close and facing it. It does not transcribe the room continuously. The wake word is found with the same local speech-to-text, so the robot listens for it only while a person is close and facing it. Speech heard then that does not contain the wake word is discarded at once and is never published, logged or stored.
- H2. Voice activity detection finds the start and end of an utterance. Maximum utterance length 15 s.
- H3. Speech-to-text runs locally with a Whisper-family model. Model size is in config; start with `base.en` or `small.en` and measure.
- H4. Half-duplex: while `voice` is speaking, the microphone input is ignored so the robot does not hear itself.
- H5. Audio is held in memory only for the utterance being transcribed and is not saved.

### 5.5 Brain

- B1. Send the transcript, a persona system prompt, and a short rolling history (last 6 turns) to a local model through Ollama. Start with a 3B-class instruction model and measure.
- B2. Persona lives in `config/persona.md` so it can be edited without touching code. `{name}` in the file is replaced by the robot's name from config. It sets the name, tone, humor style, and hard limits.
- B3. Replies are short: one to three sentences, plain words, written to be spoken aloud.
- B4. Jokes come from a curated file, `data/jokes.toml`, picked at random without repeats. The model may introduce or react to a joke, but the joke text itself comes from the file. This keeps jokes reliably classroom-appropriate.
- B5. Stream the model's reply and hand each finished sentence to `voice` right away, so speaking starts before the whole reply is done.
- B6. Output filter: a blocklist and length check on every reply before it is spoken. On a hit, say a canned deflection instead.
- B7. The model can request a small set of robot actions through structured output: `tell_joke`, `set_expression`, `turn_to_speaker`, `spin_once`, `go_idle`. Anything else is ignored. The model never sets motor speeds directly. The model asks for an action by writing its name in square brackets in its reply, for example `[tell_joke]` or `[set_expression happy]`; bracketed text is never spoken. Which actions are offered to the model is set in config, and the two that move the robot stay off until the Drive milestone. The requested action reaches `behavior` as an `ActionRequested` event.
- B8. If the model is unreachable or takes longer than 8 s, say a canned line and return to `IDLE`.
- B9. Conversation history is dropped when the conversation ends. Nothing a student says is stored.

### 5.6 Voice

- VO1. Local text-to-speech with Piper. The voice model is chosen in config.
- VO2. Publish `SpeakingStarted` and `SpeakingFinished` so `face` and `hearing` stay in sync.
- VO3. A new `Say` can interrupt the current one when marked urgent (for example "stop" acknowledgements).

### 5.7 Face

- F1. Full-screen 800x480, 30 frames per second, drawn with Pygame.
- F2. Eyes and mouth are drawn procedurally. Each expression is a set of target parameters, and the face eases between them.
- F7. The face is drawn and moved like a hand-animated cartoon character: large eyes with irises, highlights and lids, brows, cheeks and a mouth with a tongue; changes overshoot slightly and settle, the eyes squash and stretch as they move, and the whole face rises and falls slowly as if breathing. The amounts are set in `[face]`. The face is drawn at a multiple of the screen size and shrunk for smooth edges (`supersample`); TODO: measure on robot that this still holds 30 frames per second, and lower it to 1 if not. The style is original: it must not copy an existing character.
- F3. The mouth moves while speaking, driven by the loudness of the audio being played.
- F4. Blinks and small eye movements at random intervals when idle.
- F5. Eyes look toward the tracked person when one is present.
- F6. A small status strip, hidden by default and shown with a key press: battery volts, state, last transcript.

## 6. Performance targets

These are targets to measure against on the real hardware, not measurements.

| Measure | Target |
| --- | --- |
| End of a student's sentence to the robot's first spoken word | under 3 s |
| Motor stop after an obstacle appears | under 200 ms |
| Face animation | 30 frames per second while the model is generating |
| Total memory in use | under 7 GB of the 8 GB, with no swap thrash |
| Run time on one battery charge | measure and record |

Speech-to-text, the language model, text-to-speech, and face recognition all share 8 GB of memory that is also the GPU's memory. Milestone 3 includes a memory budget table filled in from measurement, and the model sizes in config are chosen from it.

## 7. Privacy

Students are minors and face data is biometric data, so recognition has stricter rules than the rest of the system.

- P1. Recognition is disabled in the default config. Turning it on is a deliberate change.
- P2. Check with the district before enabling recognition for students. Until then, enroll staff only.
- P3. A person is enrolled only by an adult running `classbot enroll --name NAME` with that person present, and for students only with whatever consent the district requires.
- P4. Only the numeric face embedding and a first name are stored, in one local file, `data/people.db`. No photos are kept.
- P5. `classbot forget --name NAME` deletes a person. `classbot forget --all` deletes everyone. Both take effect immediately.
- P6. Faces of people who are not enrolled are detected for eye contact and then discarded. No embedding is computed for storage and nothing is logged about them.
- P7. No audio, video, or transcripts are written to disk in normal operation. A debug flag can log transcripts for development and prints a warning on the face while it is on.
- P8. The robot makes no network connections while running. `classbot doctor` checks this.
- P9. `data/people.db` is in `.gitignore` and must never be committed.

## 8. Repo layout

```
classbot/
├── README.md
├── SPEC.md
├── pyproject.toml
├── config/
│   ├── default.toml
│   ├── sim.toml
│   ├── robot.toml
│   └── persona.md
├── data/
│   ├── jokes.toml
│   ├── canned_lines.toml
│   └── blocklist.toml
├── src/classbot/
│   ├── __main__.py
│   ├── cli.py
│   ├── bus.py
│   ├── events.py
│   ├── config.py
│   ├── behavior.py
│   ├── safety.py
│   ├── teleop.py
│   ├── lidar/        (interface, rplidar.py, sim.py)
│   ├── drive/        (interface, roboclaw.py, sim.py, kinematics.py)
│   ├── vision/       (interface, csi.py, webcam.py, detect.py, recognize.py)
│   ├── hearing/      (interface, capture.py, wake.py, vad.py, stt.py)
│   ├── brain/        (llm.py, persona.py, jokes.py, filter.py, actions.py)
│   ├── voice/        (interface, piper.py, playback.py)
│   └── face/         (renderer.py, expressions.py)
├── tests/
│   ├── test_kinematics.py
│   ├── test_safety.py
│   ├── test_behavior.py
│   ├── test_filter.py
│   └── fixtures/
├── scripts/
│   ├── install_jetson.sh
│   └── classbot.service
└── docs/
    ├── bringup.md
    ├── wiring.md
    └── memory_budget.md
```

## 9. Configuration

`config/default.toml`, with `sim.toml` and `robot.toml` overriding only what differs:

```toml
[robot]
name = "Classbot"
wheel_diameter_m = 0.085
track_width_m = 0.410
encoder_counts_per_rev = 0        # set during calibration

[drive]
driver = "sim"                    # "sim" or "roboclaw"
port = "/dev/ttyACM0"
address = 128

[safety]
max_linear_mps = 0.30
max_angular_rps = 1.0
max_accel_mps2 = 0.3
heartbeat_timeout_ms = 300
obstacle_stop_m = 0.35
battery_low_v = 10.5
battery_critical_v = 9.9

[vision]
driver = "webcam"                 # "webcam", "csi", "images"
recognition_enabled = false

[hearing]
wake = "word"                     # or "key" for push to talk only
wake_words = "robot, classbot, class bot"
stt_model = "base.en"
max_utterance_s = 15

[brain]
ollama_url = "http://127.0.0.1:11434"
model = ""                        # chosen in milestone 3
history_turns = 6
reply_timeout_s = 8

[voice]
piper_voice = ""                  # chosen in milestone 3

[face]
fullscreen = false
width = 800
height = 480

[behavior]
wander_enabled = false
```

## 10. Development and deployment

- Python 3.10 or newer. Dependencies in `pyproject.toml` with two extras: `[sim]` for laptops and `[jetson]` for the robot.
- `ruff` for lint and format, `pytest` for tests. CI runs lint and tests on every push using the `sim` profile. No hardware is needed for CI.
- On the Jetson, `scripts/install_jetson.sh` installs system packages, Ollama, the speech models, and a `systemd` service that starts the robot on boot with the face full screen.
- Deploy by `git pull` on the Jetson followed by a service restart.
- `classbot doctor` checks each device, reports which are found, checks free memory, and confirms that no outbound network connection is open.

## 11. Milestones

Each milestone ends with something you can demonstrate.

The robot is not built yet, so the talking and seeing parts come first and are built and shown on a laptop with the `sim` profile. Each of those milestones also lists a robot check, which stays open until the hardware exists. The moving parts come after the robot is built.

| # | Name | Done on the laptop when | Robot check at bring-up |
| --- | --- | --- | --- |
| 0 | Skeleton | Repo, bus, config, and CLI exist. `classbot run --profile sim` starts and exits cleanly. CI is green. | n/a |
| 1 | Face | The face runs in an 800x480 window, shows every expression, and blinks. | Runs full screen at 30 frames per second. |
| 2 | Vision | The webcam detects and tracks faces, `PersonSeen` and `PersonLost` are published, and the face follows a person with its eyes. Recognition stays off. | Same with the CSI camera. |
| 3 | Voice loop | Wake word (or its stand-in), speech-to-text, model, and speech out work end to end with laptop audio. | Memory budget and time to first word are measured and written down. Model sizes are chosen from them. |
| 4 | Personality | Persona file, joke bank, output filter, and model-requested actions work. A ten-minute session with test questions produces no reply that fails review. | Repeat the session on the robot. |
| 5 | Drive | Simulator and RoboClaw drivers work. Speed cap, acceleration limit, watchdog, and emergency stop pass their tests. | Gamepad teleop drives the real base. Safety rules pass a hands-on check. Calibration is recorded. |
| 6 | Wander | Wander logic works against scripted range sensors in the simulator. | Range sensors installed and read. The robot roams a cleared room for ten minutes with no contact and stops for a foot placed in front of it every time in twenty tries. |
| 7 | Greetings | Enroll, forget, and recognition work for staff. Enrolled people are greeted by name at most once per session. | District guidance on students is recorded in `docs/`. |
| 8 | Mapping | To be specified before work starts (see section 12). | The robot builds a map of a room and drives to a point on it. |

## 12. Open questions

1. **Obstacle sensing.** Decided by the owner in December 2026: six VL53L1X range sensors, four low across the front and two at table height, and two RPLIDAR C1 lidars, one low on the base and one level at table height on the chest. The range sensors are what `safety` stops for (S4, S5). The lidars only help plan where to roam, and no safety rule depends on them. Nothing looks straight behind. Still open: a driver for the range sensors, whether to add a bumper switch, and where each part really sits. TODO: measure on robot: the `[lidar]` positions, view angles and serial ports, and the outline in `[robot]`.
2. **Wake word.** Decided for now: saying "robot" or "classbot" wakes it (`wake_words` in config), found by speech-to-text while a person is close and facing the robot. The key in the face window still works as push to talk. Still open: whether the finished robot also gets a trained wake-word model (which could work without a face in view) or a push-to-talk button on the chest.
3. **Robot name and persona.** Needed for `persona.md`, the wake word, and the package name.
4. **Model choices.** Which language model, speech-to-text size, and voice fit together in 8 GB is decided by measurement in milestone 3.
5. **Encoder resolution.** The motors ordered are 100:1 37D gearmotors with 64 CPR encoders and 6 mm D-shafts. Expected about 6,533 counts per wheel revolution (64 x 102.08, from Pololu's figures for this gearbox). TODO: measure on robot during calibration (D6); the config value stays 0 until then.
6. **Student recognition.** Whether the district allows it at all, and under what consent process.
7. **Tip-over.** Whether to add a tilt sensor that cuts the motors if the robot leans past a set angle.
8. **Mapping.** Sensor decided: a Slamtec RPLIDAR C1 (360-degree 2D lidar, USB) is owned and a second one has been decided on (item 1). Still open: which mapping approach. This also needs its own safety rules before the robot may drive itself to a place.
9. **Understanding the environment.** What this should mean beyond finding faces: for example naming objects it sees, or describing the room when asked. A model that does this has to fit in the same 8 GB as everything else.
10. **Status lights.** The owner wants lights inside the head that react to what the robot is doing (for example pulsing while it thinks). Needs an addressable light strip, a way to drive it from the Jetson, and a `lights` device with real and simulated drivers that follows the same events as the face. Not started. Until then a plain USB-powered strip is used, which the software does not control.
11. **Curriculum knowledge base.** The owner teaches middle-school computer science and wants the robot to know the course material from his lesson repositories, and each week's homework. Open points: how the material gets onto the robot (it must be copied in ahead of time; no network calls at runtime), how the brain looks it up within the 8 GB memory budget, and how homework for the week is entered. It holds lesson content only: never student names, grades or student work. Not started.
12. **Body shell.** The frame is 2020 aluminum extrusion with an outer shell and clear polycarbonate around the head so students can see the computer. The current shell design ("retro": a 3D-printed skeleton with 1 mm aluminum sheets screwed on as the skin; skirt around the base, 360 x 260 mm body around the masts, head with clear windows) is in `hardware/` with an assembly manual; it is drawn from the built frame's measurements and has not been printed or cut. The earlier all-printed tiled design is kept in `hardware/tiled/`. Every sheet edge must sit in a printed step, under the lid or under rubber trim. Sizes that depend on bought parts not yet measured are marked `TODO measure` in `hardware/robot.scad`. The December 2026 3D model puts one lidar on the front of the base lid and one on a shelf on the chest sheet; neither has been built. The shell must leave the Jetson's fan open to air, must not block the camera, microphone or range sensors, and must have no sharp edges or pinch points.
