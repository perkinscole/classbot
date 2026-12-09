"""Voice tests. All sound is generated."""

import asyncio
import threading
import wave
from dataclasses import replace

import numpy as np
import pytest

from classbot.bus import Bus
from classbot.events import Say, SpeakingFinished, SpeakingStarted, SpeechLevel
from classbot.face import Face
from classbot.voice import Voice
from classbot.voice.interface import VoiceError
from classbot.voice.piper import PiperSynthesizer
from classbot.voice.playback import (
    SoundDeviceSpeaker,
    WavSpeaker,
    faded,
    loudness,
    open_speaker,
    pieces,
)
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
    # The waiting sentence may already have been turned into sound, but it is never played.
    assert "Stopping." in synthesizer.texts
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


class FakeOutputStream:
    """Stands in for sounddevice.OutputStream and records what would be played."""

    opened: list = []

    def __init__(self, samplerate, channels, dtype, device):
        self.samplerate = samplerate
        self.writes = []
        self.started = self.aborted = self.closed = False
        type(self).opened.append(self)

    def start(self):
        self.started = True

    def write(self, data):
        assert self.started and not self.closed
        self.writes.append(data.copy())

    def abort(self):
        self.aborted = True

    def close(self):
        self.closed = True


@pytest.fixture
def fake_sounddevice(monkeypatch):
    import sys
    import types

    FakeOutputStream.opened = []
    module = types.ModuleType("sounddevice")
    module.OutputStream = FakeOutputStream
    module.PortAudioError = type("PortAudioError", (Exception,), {})
    monkeypatch.setitem(sys.modules, "sounddevice", module)
    return module


def play(speaker, audio, stop=None):
    speaker.play(audio, RATE, lambda level: None, stop or threading.Event())


def test_speaker_plays_a_silent_lead_in_before_the_first_sound(fake_sounddevice):
    speaker = SoundDeviceSpeaker(CONFIG)
    play(speaker, tone(0.2))
    (stream,) = FakeOutputStream.opened
    lead_in, first = stream.writes[0], stream.writes[1]
    assert len(lead_in) == RATE * CONFIG.lead_in_ms // 1000
    assert abs(lead_in).max() == 0 and abs(first).max() > 0
    assert sum(len(w) for w in stream.writes[1:]) == len(tone(0.2))  # nothing is cut off


def test_speaker_stays_open_between_sentences_with_no_second_lead_in(fake_sounddevice):
    speaker = SoundDeviceSpeaker(CONFIG)
    play(speaker, tone(0.2))
    play(speaker, tone(0.2))
    (stream,) = FakeOutputStream.opened  # one stream for both sentences
    silent = [w for w in stream.writes if abs(w).max() == 0]
    assert len(silent) == 1
    speaker.close()
    assert stream.closed


def test_speaker_plays_the_lead_in_again_after_a_quiet_spell(fake_sounddevice):
    speaker = SoundDeviceSpeaker(replace(CONFIG, lead_in_idle_s=0.0))
    play(speaker, tone(0.2))
    play(speaker, tone(0.2))
    silent = [w for w in FakeOutputStream.opened[0].writes if abs(w).max() == 0]
    assert len(silent) == 2


def test_interrupting_the_speaker_drops_the_rest_and_the_next_sentence_still_plays(
    fake_sounddevice,
):
    speaker = SoundDeviceSpeaker(CONFIG)
    stop = threading.Event()
    stop.set()
    play(speaker, tone(0.2), stop)
    first = FakeOutputStream.opened[0]
    assert first.aborted and first.closed
    assert all(abs(w).max() == 0 for w in first.writes)  # only the lead-in got out
    play(speaker, tone(0.2))
    assert len(FakeOutputStream.opened) == 2 and not FakeOutputStream.opened[1].closed


def test_a_sound_device_error_becomes_a_voice_error_and_the_speaker_recovers(fake_sounddevice):
    speaker = SoundDeviceSpeaker(CONFIG)

    def broken(self, data):
        raise fake_sounddevice.PortAudioError("device unplugged")

    original, FakeOutputStream.write = FakeOutputStream.write, broken
    try:
        with pytest.raises(VoiceError):
            play(speaker, tone(0.2))
    finally:
        FakeOutputStream.write = original
    play(speaker, tone(0.2))
    assert len(FakeOutputStream.opened) == 2


def test_fade_starts_and_ends_at_silence_and_leaves_the_original_alone():
    audio = np.full(RATE, 0.5, np.float32)
    out = faded(audio, RATE, 10)
    count = RATE * 10 // 1000
    assert len(out) == len(audio)
    assert out[0] == 0 and out[-1] == 0
    assert np.all(np.diff(out[:count]) > 0) and np.all(np.diff(out[-count:]) < 0)
    assert np.all(out[count:-count] == 0.5)
    assert audio[0] == 0.5
    assert len(faded(np.zeros(3, np.float32), RATE, 10)) == 3  # shorter than the fade
    assert np.array_equal(faded(audio, RATE, 0), audio)


def test_speaker_fades_each_sentence(fake_sounddevice):
    speaker = SoundDeviceSpeaker(CONFIG)
    play(speaker, np.full(RATE // 5, 0.5, np.float32))
    sound = np.concatenate(FakeOutputStream.opened[0].writes[1:])
    assert sound[0] == 0 and sound[-1] == 0 and sound.max() == 0.5


def test_the_next_sentence_is_made_ready_while_this_one_plays():
    gate = threading.Event()
    synthesizer = FakeSynthesizer()

    async def scenario(bus, recorder):
        bus.publish(Say("First sentence."))
        bus.publish(Say("Second sentence."))
        await wait_until(lambda: recorder.of(SpeakingStarted))
        await wait_until(lambda: len(synthesizer.texts) == 2)  # ready before the first ends
        assert recorder.of(SpeakingFinished) == []
        gate.set()
        await wait_until(lambda: len(recorder.of(SpeakingFinished)) == 2)

    recorder = run_voice(scenario, synthesizer, FakeSpeaker(gate))
    order = [(type(e), e.utterance_id) for e in recorder.events if not isinstance(e, SpeechLevel)]
    assert order == [
        (SpeakingStarted, 1),
        (SpeakingFinished, 1),
        (SpeakingStarted, 2),
        (SpeakingFinished, 2),
    ]
