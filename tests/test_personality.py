"""Joke book, model-requested actions, and how the brain and behavior use them (B4, B6, B7)."""

import asyncio
import random
from dataclasses import replace

import pytest

from classbot.behavior import Behavior
from classbot.brain import Brain
from classbot.brain.actions import (
    Action,
    ActionError,
    ReplyParser,
    instructions,
    parse_action,
    parse_enabled,
)
from classbot.brain.jokes import Joke, JokeBank, JokeError, load_jokes
from classbot.brain.persona import load_canned_lines
from classbot.bus import Bus
from classbot.events import (
    ActionRequested,
    Expression,
    MotionCommand,
    MotionIntent,
    ReplyFinished,
    Say,
    SpeakingFinished,
    SpeakingStarted,
    StateChanged,
    Transcript,
    WakeHeard,
)
from fakes import FULL, FakeLlm, Recorder, wait_until

CONFIG = replace(FULL.brain, model="test-model", reply_timeout_s=0.5)
ENABLED = parse_enabled(CONFIG.actions)
ALL = parse_enabled("tell_joke,set_expression,turn_to_speaker,spin_once,go_idle")
JOKES = load_jokes(FULL.root / CONFIG.jokes_file)
JOKE_LINES = {line for joke in JOKES for line in (joke.setup, joke.punchline)}
CANNED = load_canned_lines(FULL.root / CONFIG.canned_lines_file)

# --- joke book (B4) ---


def test_joke_file_loads_and_has_no_duplicates():
    assert len(JOKES) >= 10
    assert len({joke.setup for joke in JOKES}) == len(JOKES)


def test_no_joke_repeats_until_every_joke_has_been_told():
    bank = JokeBank(JOKES, random.Random(3))
    first_round = [bank.next() for _ in JOKES]
    assert set(first_round) == set(JOKES)
    second_round = [bank.next() for _ in JOKES]
    assert set(second_round) == set(JOKES)
    assert second_round[0] != first_round[-1]  # no repeat across the join either
    assert second_round != first_round


def test_joke_order_differs_between_runs():
    orders = {
        tuple(JokeBank(JOKES, random.Random(seed)).next() for _ in range(5)) for seed in (1, 2, 3)
    }
    assert len(orders) > 1


def test_bad_joke_files_are_errors(tmp_path):
    with pytest.raises(JokeError):
        load_jokes(tmp_path / "none.toml")
    (tmp_path / "empty.toml").write_text("")
    with pytest.raises(JokeError):
        load_jokes(tmp_path / "empty.toml")
    (tmp_path / "half.toml").write_text('[[joke]]\nsetup = "Why?"\n')
    with pytest.raises(JokeError):
        load_jokes(tmp_path / "half.toml")
    with pytest.raises(JokeError):
        JokeBank([])


# --- actions (B7) ---


def test_only_the_five_named_actions_exist():
    assert set(ALL) == {"tell_joke", "set_expression", "turn_to_speaker", "spin_once", "go_idle"}
    with pytest.raises(ActionError):
        parse_enabled("tell_joke,set_speed")


def test_moving_actions_are_off_in_the_default_config():
    assert "turn_to_speaker" not in ENABLED and "spin_once" not in ENABLED


@pytest.mark.parametrize(
    ("tag", "expected"),
    [
        ("tell_joke", Action("tell_joke")),
        (" Tell_Joke ", Action("tell_joke")),
        ("set_expression happy", Action("set_expression", "happy")),
        ("set_expression: confused", Action("set_expression", "confused")),
        ("go_idle", Action("go_idle")),
        ("set_expression grumpy", None),  # not a real expression
        ("set_expression", None),
        ("spin_once", None),  # a real action, but not enabled
        ("set_speed 5", None),  # anything else is ignored
        ("drive forward 2", None),
        ("tell_joke now please", None),
        ("", None),
    ],
)
def test_parse_action(tag, expected):
    assert parse_action(tag, ENABLED) == expected


def test_instructions_list_only_enabled_actions():
    text = instructions(ENABLED)
    assert "[tell_joke]" in text and "[go_idle]" in text and "happy" in text
    assert "spin_once" not in text and "turn_to_speaker" not in text
    assert instructions(()) == ""


def parse(*pieces, enabled=ENABLED):
    parser = ReplyParser(enabled)
    return [item for piece in pieces for item in parser.feed(piece)] + parser.flush()


def test_reply_parser_keeps_sentences_and_actions_in_order():
    assert parse("Sure thing! [tell_joke] Hope you liked it.") == [
        "Sure thing!",
        Action("tell_joke"),
        "Hope you liked it.",
    ]


def test_reply_parser_handles_tags_split_across_pieces():
    assert parse("Here we go [tell", "_jo", "ke] bye [go_", "idle]") == [
        "Here we go",
        Action("tell_joke"),
        "bye",
        Action("go_idle"),
    ]


def test_bracketed_text_is_never_spoken_even_when_it_is_not_an_action():
    assert parse("I can [set_speed 9] not do that. [laughs] Sorry.") == [
        "I can not do that.",
        "Sorry.",
    ]
    assert parse("Wait [tell_joke") == ["Wait"]  # an unclosed bracket is dropped


def test_a_long_bracket_is_treated_as_ordinary_text():
    long = "this is far too long to be an action name so it is just words"
    assert parse(f"Well [{long}] okay.") == [f"Well {long}] okay."]


# --- the brain using them ---


def run_brain(llm, *questions, config=CONFIG):
    async def main():
        bus = Bus()
        recorder = Recorder(bus, Say, ReplyFinished, ActionRequested)
        brain = Brain(bus, config, FULL.root, "Testbot", llm, random.Random(1))
        try:
            for question in questions:
                count = len(recorder.of(ReplyFinished))
                bus.publish(Transcript(question, 0.9))
                await wait_until(lambda count=count: len(recorder.of(ReplyFinished)) > count)
        finally:
            brain.close()
            await bus.stop()
        return recorder, brain

    return asyncio.run(main())


def test_system_prompt_has_the_persona_with_the_name_and_the_actions():
    _, brain = run_brain(FakeLlm("Hi."), "hello")
    assert "You are Testbot" in brain.system_prompt
    assert "[tell_joke]" in brain.system_prompt
    assert "spin_once" not in brain.system_prompt


def test_joke_text_comes_from_the_joke_book_not_the_model():
    recorder, brain = run_brain(FakeLlm("Here is one! [tell_joke] Ha ha."), "tell me a joke")
    says = recorder.of(Say)
    assert [s.text for s in says][0] == "Here is one!"
    setup, punchline = says[1], says[2]
    assert Joke(setup.text, punchline.text) in JOKES
    assert punchline.expression == "happy"
    assert says[3].text == "Ha ha."
    # The joke is in the history, so a follow-up like "I don't get it" can be answered.
    assert setup.text in brain.history[-1]["content"]
    assert "[" not in brain.history[-1]["content"]


def test_only_one_joke_per_reply_and_a_different_one_next_time():
    llm = FakeLlm("[tell_joke] [tell_joke]", "[tell_joke]")
    recorder, _ = run_brain(llm, "joke please", "another one")
    texts = [s.text for s in recorder.of(Say)]
    assert len(texts) == 4 and len(set(texts)) == 4
    assert set(texts) <= JOKE_LINES
    assert [e.ok for e in recorder.of(ReplyFinished)] == [True, True]


def test_set_expression_becomes_a_hint_on_what_is_said_next():
    recorder, _ = run_brain(FakeLlm("Hmm. [set_expression confused] I am not sure."), "why")
    assert recorder.of(Say) == [Say("Hmm."), Say("I am not sure.", "confused")]


def test_go_idle_is_passed_on_and_unknown_or_disabled_actions_are_dropped():
    reply = "Goodbye! [go_idle] [spin_once] [set_speed 3] [drive 1 0]"
    recorder, _ = run_brain(FakeLlm(reply), "bye")
    assert recorder.of(ActionRequested) == [ActionRequested("go_idle")]
    assert [s.text for s in recorder.of(Say)] == ["Goodbye!"]


def test_the_brain_never_publishes_motion():
    async def main():
        bus = Bus()
        motion = Recorder(bus, MotionIntent, MotionCommand)
        done = Recorder(bus, ReplyFinished)
        config = replace(
            CONFIG, actions="tell_joke,set_expression,turn_to_speaker,spin_once,go_idle"
        )
        llm = FakeLlm("Whee! [spin_once] [turn_to_speaker] [set_speed 9]")
        brain = Brain(bus, config, FULL.root, "Testbot", llm, random.Random(1))
        bus.publish(Transcript("spin around", 0.9))
        await wait_until(lambda: done.events)
        brain.close()
        await bus.stop()
        return motion.events

    assert asyncio.run(main()) == []


# --- the brain using the output filter (B6) ---


def test_a_blocked_sentence_is_replaced_by_a_deflection_and_the_rest_is_dropped():
    llm = FakeLlm("That is a stupid question. And here is more.", "Hello again.")
    recorder, brain = run_brain(llm, "what is two plus two", "hello")
    first = [s.text for s in recorder.of(Say)][:-1]
    assert len(first) == 1 and first[0] in CANNED["deflection"]
    assert recorder.of(ReplyFinished)[0] == ReplyFinished(True)  # the conversation goes on
    # The blocked exchange is not remembered, so it cannot shape later replies.
    assert [m["content"] for m in brain.history] == ["hello", "Hello again."]


def test_sentences_before_a_blocked_one_are_kept_and_then_the_deflection_is_said():
    recorder, _ = run_brain(FakeLlm("Good question. Well, damn. More words."), "hi")
    texts = [s.text for s in recorder.of(Say)]
    assert texts[0] == "Good question."
    assert len(texts) == 2 and texts[1] in CANNED["deflection"]


def test_a_sentence_that_is_too_long_is_blocked():
    recorder, _ = run_brain(FakeLlm("word " * 200), "talk a lot")
    texts = [s.text for s in recorder.of(Say)]
    assert len(texts) == 1 and texts[0] in CANNED["deflection"]


def test_formatting_marks_are_removed_before_speaking():
    recorder, _ = run_brain(FakeLlm("**Wow!** That is _so_ cool."), "look")
    assert [s.text for s in recorder.of(Say)] == ["Wow! That is so cool."]


def test_the_filter_stopping_a_reply_is_logged_without_the_words(caplog):
    with caplog.at_level("DEBUG"):
        run_brain(FakeLlm("You are stupid."), "my secret question")
    assert "output filter" in caplog.text
    assert "stupid" not in caplog.text and "secret" not in caplog.text


# --- behavior using expression hints and go_idle ---


def play(*events):
    async def main():
        bus = Bus()
        behavior = Behavior(bus)
        recorder = Recorder(bus, StateChanged, Expression)
        for event in events:
            bus.publish(event)
            await bus.drain()
        await bus.stop()
        return behavior.state, [e.name for e in recorder.of(Expression)]

    return asyncio.run(main())


START = [WakeHeard(0.0), Transcript("tell me a joke", 0.9)]


def test_face_shows_the_hinted_expression_while_that_sentence_is_spoken():
    _, expressions = play(
        *START,
        Say("Why did the robot go on vacation?"),
        Say("It needed to recharge its batteries.", "happy"),
        SpeakingStarted(1),
        SpeakingFinished(1),
        SpeakingStarted(2),
        SpeakingFinished(2),
        ReplyFinished(True),
    )
    assert expressions == ["listening", "thinking", "talking", "happy", "listening"]


def test_go_idle_ends_the_conversation_after_the_reply_is_spoken():
    events = [*START, Say("Goodbye!"), ActionRequested("go_idle"), ReplyFinished(True)]
    assert play(*events)[0] == "CONVERSE"  # still saying goodbye
    state, expressions = play(*events, SpeakingStarted(1), SpeakingFinished(1))
    assert state == "IDLE" and expressions[-1] == "idle"


def test_go_idle_does_not_carry_over_to_the_next_conversation():
    first = [*START, Say("Bye!"), ActionRequested("go_idle"), SpeakingFinished(1)]
    first.append(ReplyFinished(True))
    second = [*START, Say("Hello!"), SpeakingFinished(2), ReplyFinished(True)]
    assert play(*first, *second)[0] == "ATTEND"


def test_moving_actions_do_nothing_yet_and_other_names_are_ignored():
    for name in ("spin_once", "turn_to_speaker", "set_speed"):
        events = [*START, Say("Okay."), ActionRequested(name), SpeakingFinished(1)]
        assert play(*events, ReplyFinished(True))[0] == "ATTEND"
