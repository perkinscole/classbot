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

# --- Run ---
say "Starting Classbot. A window with the robot's face will open."
echo "    Space  = talk to it (press once, then speak)"
echo "    1 to 8 = preview expressions      Tab = status strip      Esc = quit"
echo "    macOS will ask to let Terminal use the camera and microphone. Allow both,"
echo "    then quit and run this script again if the robot cannot see or hear you."
exec .venv/bin/classbot run --profile sim "$@"
