"""Download the speech-to-text model named in the config. Run once while online.

    python scripts/fetch_models.py [--profile sim]

The robot never downloads anything while it is running (SPEC P8), so models have to be
fetched ahead of time. This script is the only part of the project that uses the network.

It does not fetch a Piper voice or a language model, because which ones to use is still an
open decision (SPEC section 12 item 4). To get them:

    python -m piper_tts.download_voices VOICE_NAME --download-dir models/piper
    ollama pull MODEL_NAME

then set [voice] piper_voice and [brain] model in the config.
"""

import argparse

from classbot.config import load_config


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--profile", default="sim")
    args = parser.parse_args()
    config = load_config(args.profile)

    from faster_whisper import download_model

    path = download_model(config.hearing.stt_model)
    print(f"speech-to-text model {config.hearing.stt_model!r} is ready in {path}")


if __name__ == "__main__":
    main()
