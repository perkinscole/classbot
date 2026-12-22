"""Hearing tests. All sound is generated tones and silence."""

import asyncio
import wave
from dataclasses import replace

import numpy as np
import pytest

from classbot.bus import Bus
from classbot.events import (
    KeyPressed,
    ListenTimeout,
    PersonLost,
    PersonSeen,
    SpeakingFinished,
    SpeakingStarted,
    StateChanged,
    Transcript,
    WakeHeard,
)
from classbot.hearing import Hearing
from classbot.hearing.capture import WavMicrophone, open_microphone
from classbot.hearing.interface import MicrophoneError, SttError
from classbot.hearing.stt import WhisperTranscriber
from classbot.hearing.vad import DONE, SPEAKING, TIMEOUT, WAITING, UtteranceDetector
from classbot.hearing.wake import WordWake
from fakes import (
    FULL,
    HEARING,
    RATE,
    FakeMicrophone,
    FakeTranscriber,
    Recorder,
    chunks,
    hearing_config,
    silence,
    tone,
    wait_until,
)

# --- voice activity detection (H2) ---


def feed(detector, audio):
    status = detector.status
    for chunk in chunks(audio):
        status = detector.feed(chunk)
        if status in (DONE, TIMEOUT):
            break
    return status


def test_finds_an_utterance_between_silences():
    detector = UtteranceDetector(HEARING)
    assert feed(detector, silence(1.0)) == WAITING
    assert feed(detector, tone(1.0)) == SPEAKING
    assert feed(detector, silence(2.0)) == DONE
    seconds = len(detector.audio()) / RATE
    expected = HEARING.vad_preroll_s + 1.0 + HEARING.vad_end_silence_s
    assert seconds == pytest.approx(expected, abs=0.15)


def test_keeps_the_sound_from_just_before_speech_started():
    detector = UtteranceDetector(HEARING)
    marker = tone(0.06, level=0.001)  # too quiet to count as speech
    feed(detector, np.concatenate([silence(1.0), marker, tone(0.5), silence(2.0)]))
    audio = detector.audio()
    assert np.abs(audio[: int(0.4 * RATE)]).max() > 0  # the marker is in the kept pre-roll


def test_times_out_when_nobody_speaks():
    detector = UtteranceDetector(HEARING)
    assert feed(detector, silence(HEARING.listen_timeout_s - 0.5)) == WAITING
    assert feed(detector, silence(1.0)) == TIMEOUT
    assert len(detector.audio()) == 0


def test_waiting_for_the_wake_word_never_times_out():
    detector = UtteranceDetector(HEARING, wait_forever=True)
    assert feed(detector, silence(HEARING.listen_timeout_s * 3)) == WAITING
    assert feed(detector, tone(1.0)) == SPEAKING
    assert feed(detector, silence(2.0)) == DONE


def test_a_short_click_does_not_start_an_utterance():
    detector = UtteranceDetector(HEARING)
    click = tone(HEARING.chunk_ms / 1000)
    assert feed(detector, np.concatenate([silence(0.5), click, silence(0.5)])) == WAITING


def test_quiet_sound_below_the_threshold_is_not_speech():
    detector = UtteranceDetector(HEARING)
    assert feed(detector, tone(2.0, level=HEARING.vad_threshold * 0.5)) == WAITING


def test_a_short_pause_does_not_end_the_utterance():
    detector = UtteranceDetector(HEARING)
    pause = silence(HEARING.vad_end_silence_s * 0.5)
    assert feed(detector, np.concatenate([tone(0.5), pause, tone(0.5)])) == SPEAKING


def test_utterance_is_cut_off_at_the_maximum_length():
    detector = UtteranceDetector(HEARING)
    assert feed(detector, tone(HEARING.max_utterance_s + 2.0)) == DONE
    assert len(detector.audio()) / RATE == pytest.approx(HEARING.max_utterance_s, abs=0.1)


# --- microphones ---


def write_wav(path, audio, rate=RATE, channels=1):
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(channels)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes((audio * 32767).astype("<i2").tobytes())


def test_wav_microphone_plays_the_file_then_silence(tmp_path):
    write_wav(tmp_path / "in.wav", tone(0.1))
    config = hearing_config(mic_driver="wav", wav_in=str(tmp_path / "in.wav"))
    microphone = open_microphone(config, FULL.root)
    assert isinstance(microphone, WavMicrophone)
    first = microphone.read()
    assert len(first) == RATE * HEARING.chunk_ms // 1000
    assert np.abs(first).max() == pytest.approx(0.3, abs=0.01)
    for _ in range(10):
        last = microphone.read()
    assert np.abs(last).max() == 0
    microphone.close()


def test_wav_microphone_rejects_missing_or_wrong_format_files(tmp_path):
    with pytest.raises(MicrophoneError):
        open_microphone(hearing_config(mic_driver="wav", wav_in=""), FULL.root)
    with pytest.raises(MicrophoneError):
        open_microphone(
            hearing_config(mic_driver="wav", wav_in=str(tmp_path / "no.wav")), FULL.root
        )
    write_wav(tmp_path / "fast.wav", tone(0.1), rate=44100)
    with pytest.raises(MicrophoneError, match="16-bit mono"):
        open_microphone(
            hearing_config(mic_driver="wav", wav_in=str(tmp_path / "fast.wav")), FULL.root
        )


def test_whisper_never_downloads_and_says_how_to_get_the_model():
    transcriber = WhisperTranscriber(replace(HEARING, stt_model="no-such-model-for-tests"))
    with pytest.raises(SttError, match="fetch_models"):
        transcriber.load()


# --- the module (H1, H4, H5) ---

ATTEND = StateChanged("IDLE", "ATTEND")
IDLE = StateChanged("ATTEND", "IDLE")
SPEECH = np.concatenate([silence(0.3), tone(0.6), silence(1.5)])


def run_hearing(scenario, microphone_factory, transcriber, config=HEARING):
    async def main():
        bus = Bus()
        recorder = Recorder(bus, Transcript, ListenTimeout, WakeHeard)
        hearing = Hearing(bus, config, FULL.root, microphone_factory, transcriber)
        task = asyncio.create_task(hearing.run())
        try:
            await scenario(bus, recorder)
        finally:
            hearing.close()
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            await bus.stop()
        return recorder

    return asyncio.run(main())


def test_talk_key_publishes_wake_heard_and_other_keys_do_not():
    async def scenario(bus, recorder):
        bus.publish(KeyPressed("tab"))
        bus.publish(KeyPressed(HEARING.talk_key))
        await bus.drain()

    recorder = run_hearing(scenario, FakeMicrophone, FakeTranscriber())
    assert len(recorder.of(WakeHeard)) == 1


def test_microphone_stays_closed_until_the_robot_is_attending():
    FakeMicrophone.opened = 0

    async def scenario(bus, recorder):
        await asyncio.sleep(0.05)
        assert FakeMicrophone.opened == 0
        bus.publish(ATTEND)
        await wait_until(lambda: FakeMicrophone.opened == 1)

    run_hearing(scenario, FakeMicrophone, FakeTranscriber())


def test_an_utterance_becomes_a_transcript_and_the_microphone_is_closed():
    microphones = []

    def factory():
        microphones.append(FakeMicrophone(SPEECH))
        return microphones[-1]

    transcriber = FakeTranscriber("what is the tallest mountain")

    async def scenario(bus, recorder):
        bus.publish(ATTEND)
        await wait_until(lambda: recorder.of(Transcript))
        await asyncio.sleep(0.05)

    recorder = run_hearing(scenario, factory, transcriber)
    assert recorder.of(Transcript) == [Transcript("what is the tallest mountain", 0.9)]
    expected = 0.3 + 0.6 + HEARING.vad_end_silence_s  # lead-in, speech, closing pause
    assert transcriber.heard_seconds[0] == pytest.approx(expected, abs=0.2)
    assert len(microphones) == 1 and microphones[0].closed  # not reopened after the transcript


def test_silence_ends_with_listen_timeout():
    async def scenario(bus, recorder):
        bus.publish(ATTEND)
        await wait_until(lambda: recorder.of(ListenTimeout))

    recorder = run_hearing(scenario, FakeMicrophone, FakeTranscriber())
    assert recorder.of(Transcript) == []


def test_sound_with_no_words_is_ignored_and_listening_continues():
    sounds = [SPEECH, SPEECH]
    transcriber = FakeTranscriber("", "hello there")

    async def scenario(bus, recorder):
        bus.publish(ATTEND)
        await wait_until(lambda: recorder.of(Transcript))

    recorder = run_hearing(scenario, lambda: FakeMicrophone(sounds.pop(0)), transcriber)
    assert [t.text for t in recorder.of(Transcript)] == ["hello there"]
    assert recorder.of(ListenTimeout) == []


def test_does_not_listen_while_the_robot_is_speaking():
    FakeMicrophone.opened = 0

    async def scenario(bus, recorder):
        bus.publish(SpeakingStarted(7))
        bus.publish(ATTEND)
        await asyncio.sleep(0.05)
        assert FakeMicrophone.opened == 0
        bus.publish(SpeakingFinished(6))  # some other utterance: still speaking
        await asyncio.sleep(0.05)
        assert FakeMicrophone.opened == 0
        bus.publish(SpeakingFinished(7))
        await wait_until(lambda: FakeMicrophone.opened == 1)

    run_hearing(scenario, FakeMicrophone, FakeTranscriber())


def test_leaving_attend_stops_listening_and_drops_the_sound():
    microphones = []
    endless = np.concatenate([tone(60.0)])

    def factory():
        microphones.append(FakeMicrophone(endless))
        return microphones[-1]

    transcriber = FakeTranscriber("should not be heard")
    config = hearing_config(max_utterance_s=1000.0)

    async def scenario(bus, recorder):
        bus.publish(ATTEND)
        await wait_until(lambda: microphones)
        bus.publish(IDLE)
        await wait_until(lambda: microphones[0].closed)
        await asyncio.sleep(0.05)

    recorder = run_hearing(scenario, factory, transcriber, config)
    assert recorder.events == []
    assert transcriber.heard_seconds == []


@pytest.mark.parametrize("failure", ["cannot open", "stops working", "no speech-to-text"])
def test_a_broken_microphone_or_missing_model_gives_up_instead_of_crashing(failure):
    def factory():
        if failure == "cannot open":
            raise MicrophoneError("no microphone")
        return FakeMicrophone(SPEECH, fail=failure == "stops working")

    class BrokenTranscriber(FakeTranscriber):
        def load(self):
            raise SttError("model not found")

        def transcribe(self, audio):
            raise SttError("model not found")

    transcriber = BrokenTranscriber() if failure == "no speech-to-text" else FakeTranscriber("hi")

    async def scenario(bus, recorder):
        for _ in range(2):  # and it can try again next time
            count = len(recorder.of(ListenTimeout))
            bus.publish(ATTEND)
            await wait_until(lambda count=count: len(recorder.of(ListenTimeout)) > count)

    recorder = run_hearing(scenario, factory, transcriber)
    assert recorder.of(Transcript) == []


# --- wake word (H1) ---


@pytest.mark.parametrize(
    ("heard", "rest"),
    [
        ("Hey robot.", ""),
        ("Robot, how far is the moon?", "how far is the moon"),
        ("Okay, Classbot! Tell me a joke.", "tell me a joke"),
        ("Hey, class bot, what's two plus two?", "what's two plus two"),
        ("um so robot", ""),
        ("What time is lunch?", None),
        ("I like robots.", None),  # only the whole word counts
        ("", None),
    ],
)
def test_wake_word_is_found_and_taken_out_of_what_was_said(heard, rest):
    assert WordWake(HEARING).match(heard) == rest


def test_wake_words_come_from_config_and_cannot_be_empty():
    assert WordWake(hearing_config(wake_words="Sparky")).match("hi sparky") == ""
    assert WordWake(hearing_config(wake_words="Sparky")).match("hey robot") is None
    with pytest.raises(ValueError):
        WordWake(hearing_config(wake_words=" , "))


def seen(track_id=1, distance_m=1.0):
    return PersonSeen(track_id, (0.4, 0.3, 0.2, 0.3), distance_m)


def test_wake_listening_needs_a_person_close_by():
    FakeMicrophone.opened = 0

    async def scenario(bus, recorder):
        await asyncio.sleep(0.05)
        assert FakeMicrophone.opened == 0  # nobody there: the microphone is closed
        bus.publish(seen(distance_m=HEARING.wake_distance_m + 1.0))
        await asyncio.sleep(0.05)
        assert FakeMicrophone.opened == 0  # too far away
        bus.publish(seen(distance_m=1.0))
        await wait_until(lambda: FakeMicrophone.opened == 1)

    run_hearing(scenario, FakeMicrophone, FakeTranscriber())


@pytest.mark.parametrize("leaves", [PersonLost(1), seen(distance_m=50.0)])
def test_wake_listening_stops_when_the_person_leaves(leaves):
    microphones = []

    def factory():
        microphones.append(FakeMicrophone())
        return microphones[-1]

    async def scenario(bus, recorder):
        bus.publish(seen())
        await wait_until(lambda: microphones)
        bus.publish(leaves)
        await wait_until(lambda: microphones[0].closed)
        await asyncio.sleep(0.05)

    run_hearing(scenario, factory, FakeTranscriber())
    assert len(microphones) == 1


def test_talk_that_is_not_the_wake_word_is_dropped():
    sounds = [SPEECH, SPEECH]
    transcriber = FakeTranscriber("did you do the homework", "no not yet")

    async def scenario(bus, recorder):
        bus.publish(seen())
        await wait_until(lambda: len(transcriber.heard_seconds) == 2)
        await asyncio.sleep(0.05)

    recorder = run_hearing(
        scenario, lambda: FakeMicrophone(sounds.pop(0) if sounds else None), transcriber
    )
    assert recorder.events == []


def test_the_wake_word_alone_wakes_the_robot_and_it_listens_for_the_question():
    sounds = [SPEECH, SPEECH]
    transcriber = FakeTranscriber("Hey robot.", "why is the sky blue")

    async def scenario(bus, recorder):
        bus.publish(seen())
        await wait_until(lambda: recorder.of(Transcript))

    recorder = run_hearing(
        scenario, lambda: FakeMicrophone(sounds.pop(0) if sounds else None), transcriber
    )
    assert [type(e) for e in recorder.events] == [WakeHeard, Transcript]
    assert recorder.of(Transcript) == [Transcript("why is the sky blue", 0.9)]


def test_a_question_said_with_the_wake_word_is_answered_at_once():
    transcriber = FakeTranscriber("Robot, how far is the moon?")

    async def scenario(bus, recorder):
        bus.publish(seen())
        await wait_until(lambda: recorder.of(Transcript))
        await asyncio.sleep(0.05)

    recorder = run_hearing(scenario, lambda: FakeMicrophone(SPEECH), transcriber)
    assert [type(e) for e in recorder.events] == [WakeHeard, Transcript]
    assert recorder.of(Transcript) == [Transcript("how far is the moon", 0.9)]
    assert len(transcriber.heard_seconds) == 1  # it stopped listening to think


def test_robot_stop_reaches_safety_however_short_it_is():
    async def main():
        bus = Bus()
        recorder = Recorder(bus, WakeHeard, Transcript)
        hearing = Hearing(
            bus,
            hearing_config(),
            FULL.root,
            lambda: FakeMicrophone(SPEECH),
            FakeTranscriber("Robot, stop!"),
            stop_word=FULL.safety.stop_word,
        )
        task = asyncio.create_task(hearing.run())
        bus.publish(StateChanged("IDLE", "WANDER"))  # it also listens while roaming
        bus.publish(seen())
        await wait_until(lambda: recorder.of(Transcript))
        hearing.close()
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        await bus.stop()
        assert "stop" in recorder.of(Transcript)[0].text

    asyncio.run(main())


def test_with_the_talk_key_only_the_microphone_stays_closed_when_idle():
    FakeMicrophone.opened = 0

    async def scenario(bus, recorder):
        bus.publish(seen())
        await asyncio.sleep(0.05)

    run_hearing(scenario, FakeMicrophone, FakeTranscriber(), hearing_config(wake="key"))
    assert FakeMicrophone.opened == 0


def test_does_not_listen_for_the_wake_word_while_the_robot_is_speaking():
    FakeMicrophone.opened = 0

    async def scenario(bus, recorder):
        bus.publish(SpeakingStarted(3))
        bus.publish(seen())
        await asyncio.sleep(0.05)
        assert FakeMicrophone.opened == 0
        bus.publish(SpeakingFinished(3))
        await wait_until(lambda: FakeMicrophone.opened == 1)

    run_hearing(scenario, FakeMicrophone, FakeTranscriber())


def test_a_broken_microphone_while_waiting_is_retried_without_events():
    attempts = []

    def factory():
        attempts.append(1)
        raise MicrophoneError("no microphone")

    async def scenario(bus, recorder):
        bus.publish(seen())
        await wait_until(lambda: len(attempts) >= 2)

    recorder = run_hearing(scenario, factory, FakeTranscriber(), hearing_config(mic_retry_s=0.01))
    assert recorder.events == []
