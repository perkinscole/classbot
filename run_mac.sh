#!/bin/bash
# One command to set up and run Classbot on a Mac (also works on Linux).
#
#     bash run_mac.sh
#
# The first run downloads a few things and takes several minutes. Later runs start quickly.
# After setup the robot itself makes no network connections.
#
# The language model and voice below are only for trying the robot on a laptop. Which ones
# the real robot uses is still undecided (SPEC section 12). To try others:
#
#     CLASSBOT_MODEL=some-model CLASSBOT_VOICE=some-voice bash run_mac.sh

set -uo pipefail
cd "$(dirname "$0")"

MODEL="${CLASSBOT_MODEL:-llama3.2:3b}"
VOICE="${CLASSBOT_VOICE:-en_US-lessac-medium}"

say() { printf '\n==> %s\n' "$*"; }
warn() { printf '\n!!  %s\n' "$*"; }

# --- Python 3.10 or newer ---
PY=""
for candidate in python3.12 python3.11 python3.13 python3.10 python3; do
    if command -v "$candidate" >/dev/null 2>&1 &&
        "$candidate" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
        PY="$candidate"
        break
    fi
done
if [ -z "$PY" ]; then
    warn "Python 3.10 or newer is needed. Install it from https://www.python.org/downloads/"
    warn "(or run: brew install python@3.12), then run this script again."
    exit 1
fi

# --- Classbot and its libraries ---
if [ ! -x .venv/bin/python ]; then
    say "Creating a private Python environment in .venv (using $PY)"
    "$PY" -m venv .venv || exit 1
fi
say "Installing Classbot (the first time takes a few minutes)"
.venv/bin/python -m pip install --quiet --upgrade pip
.venv/bin/python -m pip install --quiet -e ".[sim]" || {
    warn "Installing failed. Check your internet connection and run this script again."
    exit 1
}

# --- Speech-to-text model ---
say "Getting the speech-to-text model"
.venv/bin/python scripts/fetch_models.py ||
    warn "Could not get the speech-to-text model. The robot will not understand speech."

# --- Voice ---
if [ ! -f "models/piper/$VOICE.onnx" ]; then
    say "Getting the voice $VOICE"
    mkdir -p models/piper
    .venv/bin/python -m piper_tts.download_voices "$VOICE" --download-dir models/piper ||
        warn "Could not get the voice."
fi
if [ -f "models/piper/$VOICE.onnx" ]; then
    export CLASSBOT_VOICE__PIPER_VOICE="models/piper/$VOICE.onnx"
else
    warn "No voice, so the robot will be silent."
fi

# --- Language model (Ollama) ---
if command -v ollama >/dev/null 2>&1; then
    if ! ollama list >/dev/null 2>&1; then
        say "Starting Ollama"
        (ollama serve >/dev/null 2>&1 &)
        for _ in 1 2 3 4 5 6 7 8 9 10; do
            ollama list >/dev/null 2>&1 && break
            sleep 1
        done
    fi
    say "Getting the language model $MODEL (about 2 GB the first time)"
    if ollama pull "$MODEL"; then
        export CLASSBOT_BRAIN__MODEL="$MODEL"
    else
        warn "Could not get the language model. The robot will only say canned lines."
    fi
else
    warn "Ollama is not installed, so the robot will only say canned lines."
    warn "Install it from https://ollama.com/download and run this script again."
fi

# --- Camera permission (macOS) ---
# macOS only shows its "allow camera" question when the camera is opened from the main
# thread, which the app does not do. Open it once here so the question appears.
if [ "$(uname -s)" = "Darwin" ]; then
    CAMERA="${CLASSBOT_VISION__CAMERA_INDEX:-0}"
    .venv/bin/python -c "import cv2, sys; c = cv2.VideoCapture(int(sys.argv[1])); ok = c.isOpened(); c.release(); sys.exit(0 if ok else 1)" "$CAMERA" 2>/dev/null ||
        warn "Could not open camera $CAMERA. Allow Terminal under System Settings > Privacy & Security > Camera. The robot still runs, but its eyes will not follow you."
fi

# --- Run ---
say "Starting Classbot. A window with the robot's face will open."
echo "    Say \"robot\" or \"classbot\" to talk to it, while the camera can see your face."
echo "    Space  = start listening without the wake word"
echo "    1 to 8 = preview expressions      Tab = status strip      Esc = quit"
echo "    macOS will ask to let Terminal use the camera and microphone. Allow both,"
echo "    then quit and run this script again if the robot cannot see or hear you."
echo "    The robot never shows the camera picture. Its eyes follow your face instead."
echo "    Wrong camera (for example a nearby iPhone)? Run:"
echo "        CLASSBOT_VISION__CAMERA_INDEX=1 bash run_mac.sh"
# On macOS two libraries each bundle the same graphics code and print a long, harmless
# "objc[...] Class ... is implemented in both" notice. Hide just those lines.
exec .venv/bin/classbot run --profile sim "$@" \
    2> >(grep --line-buffered -v -E '^objc\[[0-9]+\]: Class .* is implemented in both|AVCaptureDeviceTypeExternal is deprecated' >&2)
