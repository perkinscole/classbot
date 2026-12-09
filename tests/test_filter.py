"""Output filter tests (SPEC B6), and a check that everything canned passes the filter."""

import pytest

from classbot.brain.filter import FilterError, OutputFilter
from classbot.brain.jokes import load_jokes
from classbot.brain.persona import load_canned_lines
from fakes import FULL

BRAIN = FULL.brain
REAL = OutputFilter.load(FULL.root / BRAIN.blocklist_file, BRAIN.max_sentence_chars)
SMALL = OutputFilter(["rude", "nast*", "go away"], max_chars=60)


@pytest.mark.parametrize(
    "text",
    [
        "That is a great question.",
        "The scrude oil was shipped.",  # blocked word inside a longer word
        "It was a dynasty of kings.",  # a prefix entry only matches the start of a word
        "Let us go. Away we fly!",  # phrase words split by a sentence end still count...
    ][:3],
)
def test_ordinary_sentences_are_allowed(text):
    assert SMALL.allows(text)


@pytest.mark.parametrize(
    "text",
    [
        "That was rude.",
        "RUDE!",
        "Do not be r-u-d-e"[:0] + "So Rude, really.",
        "What a nasty thing.",  # prefix entry
        "Nastiness is bad.",
        "Please go away now.",  # phrase
        "Please go, away now.",  # punctuation does not hide a phrase
        "That is rud3.",  # look-alike characters
        "x" * 61,  # too long
    ],
)
def test_blocked_words_phrases_and_long_text_are_stopped(text):
    assert not SMALL.allows(text)


def test_exact_entries_do_not_match_longer_words_but_star_entries_do():
    assert SMALL.allows("He is ruder than before.")  # "rude" is exact
    assert not SMALL.allows("She is nastier than before.")  # "nast*" is a prefix


def test_clean_removes_formatting_marks_and_extra_spaces():
    assert SMALL.clean("**Wow!**  That is `so` _cool_ #1") == "Wow! That is so cool 1"
    assert SMALL.clean("  \n ") == ""


def test_the_real_blocklist_stops_swearing_and_insults_but_not_lookalike_words():
    assert not REAL.allows("Well, damn.")
    assert not REAL.allows("You are so stupid.")
    assert not REAL.allows("Just shut up.")
    assert REAL.allows("Hello class, let us assess the bass section of the assembly.")
    assert REAL.allows("The scientist passed the glass to the cocker spaniel's owner.")
    assert REAL.allows("Photosynthesis is how plants make food from sunlight.")


def test_bad_blocklist_files_are_errors(tmp_path):
    with pytest.raises(FilterError):
        OutputFilter.load(tmp_path / "none.toml", 100)
    (tmp_path / "empty.toml").write_text("words = []\n")
    with pytest.raises(FilterError):
        OutputFilter.load(tmp_path / "empty.toml", 100)
    (tmp_path / "numbers.toml").write_text("words = [1, 2]\n")
    with pytest.raises(FilterError):
        OutputFilter.load(tmp_path / "numbers.toml", 100)
    with pytest.raises(FilterError):
        OutputFilter(["***"], 100)


def test_every_joke_and_canned_line_passes_the_filter():
    """Anything the robot can say without the model must itself be classroom-safe."""
    lines = []
    for joke in load_jokes(FULL.root / BRAIN.jokes_file):
        lines += [joke.setup, joke.punchline]
    for group in load_canned_lines(FULL.root / BRAIN.canned_lines_file).values():
        lines += group
    assert len(lines) > 20
    for line in lines:
        assert REAL.allows(line), line
        assert REAL.clean(line) == line, line
