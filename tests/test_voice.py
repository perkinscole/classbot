"""Voice tests. All sound is generated."""

import asyncio
import threading
import wave
from dataclasses import replace

import pytest

from classbot.bus import Bus
from classbot.events import Say, SpeakingFinished, SpeakingStarted, SpeechLevel
from classbot.face import Face
from classbot.voice import Voice
from classbot.voice.interface import VoiceError
from classbot.voice.piper import PiperSynthesizer
from classbot.voice.playback import WavSpeaker, loudness, open_speaker, pieces
from fakes import FULL, RATE, FakeSpeaker, FakeSynthesizer, Recorder, tone, wait_until

CONFIG = FULL.voice
MUTE = object()


def run_voice(scenario, synthesizer=None, speaker=None):
    async def main():
        bus = Bus()
        recorder = Recorder(bus, SpeakingStarted, SpeakingFinished, SpeechLevel)
        voice = Voice(
            bus,
            CONFIG,
            FULL.root,
            None if synthesizer is MUTE else synthesizer or FakeSynthesizer(),
            speaker or FakeSpeaker(),
        )
        task = asyncio.create_task(voice.run())
        try:
            await scenario(bus, recorder)
        finally:
            voice.close()
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            await bus.stop()
        return recorder

    return asyncio.run(main())


def test_speaks_each_say_in_order_with_started_and_finished():
    synthesizer, speaker = FakeSynthesizer(), FakeSpeaker()

    async def scenario(bus, recorder):
        bus.publish(Say("Hello there."))
        bus.publish(Say("Nice to meet you."))
        await wait_until(lambda: len(recorder.of(SpeakingFinished)) == 2)

    recorder = run_voice(scenario, synthesizer, speaker)
    order = [e for e in recorder.events if not isinstance(e, SpeechLevel)]
    assert order == [
        SpeakingStarted(1),
        SpeakingFinished(1),
        SpeakingStarted(2),
        SpeakingFinished(2),
    ]
    assert synthesizer.texts == ["Hello there.", "Nice to meet you."]
    assert speaker.played == 2 and speaker.closed


def test_publishes_scaled_loudness_and_ends_each_utterance_at_zero():
    async def scenario(bus, recorder):
        bus.publish(Say("Hello."))
        await wait_until(lambda: recorder.of(SpeakingFinished))
        await bus.drain()

    recorder = run_voice(scenario)
    levels = [e.level for e in recorder.of(SpeechLevel)]
    assert levels == [pytest.approx(min(1.0, 0.2 * CONFIG.level_gain)), 0.0]


def test_urgent_say_interrupts_and_drops_what_was_waiting():
    gate = threading.Event()
    synthesizer, speaker = FakeSynthesizer(), FakeSpeaker(gate)

    async def scenario(bus, recorder):
        bus.publish(Say("This is a long story."))
        bus.publish(Say("With a second part."))
        await wait_until(lambda: recorder.of(SpeakingStarted))
        bus.publish(Say("Stopping.", urgent=True))
        await wait_until(lambda: speaker.interrupted == 1)
        gate.set()
        await wait_until(lambda: len(recorder.of(SpeakingFinished)) == 3)

    recorder = run_voice(scenario, synthesizer, speaker)
    assert synthesizer.texts == ["This is a long story.", "Stopping."]
    assert [e.utterance_id for e in recorder.of(SpeakingStarted)] == [1, 3]
    assert sorted(e.utterance_id for e in recorder.of(SpeakingFinished)) == [1, 2, 3]
    assert speaker.played == 1


def test_without_a_voice_every_say_still_finishes():
    async def scenario(bus, recorder):
        bus.publish(Say("Hello."))
        await wait_until(lambda: recorder.of(SpeakingFinished))

    recorder = run_voice(scenario, synthesizer=MUTE)
    assert recorder.events == [SpeakingFinished(1)]


def test_a_playback_failure_still_finishes_and_the_next_say_works():
    class FlakySpeaker(FakeSpeaker):
        def play(self, audio, sample_rate, on_level, stop):
            if self.played == 0 and not self.interrupted:
                self.interrupted += 1
                raise VoiceError("speaker unplugged")
            super().play(audio, sample_rate, on_level, stop)

    speaker = FlakySpeaker()

    async def scenario(bus, recorder):
        bus.publish(Say("One."))
        bus.publish(Say("Two."))
        await wait_until(lambda: len(recorder.of(SpeakingFinished)) == 2)

    run_voice(scenario, speaker=speaker)
    assert speaker.played == 1


def test_speech_loudness_moves_the_mouth():
    class NullDisplay:
        def poll(self):
            return []

        def draw(self, params, status):
            pass

    async def main():
        bus = Bus()
        face = Face(bus, FULL.face, NullDisplay())
        before = face.animator.frame().mouth_open
        bus.publish(SpeechLevel(0.8))
        await bus.drain()
        for _ in range(FULL.face.fps):
            face.step(1 / FULL.face.fps)
        after = face.animator.frame().mouth_open
        await bus.stop()
        return before, after

    before, after = asyncio.run(main())
    assert after == pytest.approx(before + 0.8, abs=0.01)


def test_pieces_and_loudness():
    audio = tone(0.2)
    parts = list(pieces(audio, RATE, 50))
    assert len(parts) == 4 and sum(len(p) for p in parts) == len(audio)
    assert loudness(parts[0]) == pytest.approx(0.3 / 2**0.5, abs=0.01)
    assert loudness(audio[:0]) == 0.0


def test_wav_speaker_writes_the_robots_speech_to_a_file(tmp_path):
    config = replace(CONFIG, speaker_driver="wav", wav_out=str(tmp_path / "out.wav"))
    speaker = open_speaker(config, FULL.root)
    assert isinstance(speaker, WavSpeaker)
    levels = []
    speaker.play(tone(0.2), RATE, levels.append, threading.Event())
    with wave.open(str(tmp_path / "out.wav"), "rb") as wav:
        assert (wav.getnchannels(), wav.getframerate()) == (1, RATE)
        assert wav.getnframes() == len(tone(0.2))
    assert len(levels) == 4
    with pytest.raises(VoiceError):
        open_speaker(replace(CONFIG, speaker_driver="wav", wav_out=""), FULL.root)


def test_missing_piper_voice_file_is_a_clear_error():
    with pytest.raises(VoiceError, match="Piper voice not found"):
        PiperSynthesizer(replace(CONFIG, piper_voice="models/piper/none.onnx"), FULL.root)
