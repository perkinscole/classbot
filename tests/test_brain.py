import asyncio
import json
import random
import threading
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from classbot.brain import Brain
from classbot.brain.llm import LlmError, OllamaClient, SentenceSplitter
from classbot.brain.persona import PersonaError, load_canned_lines, load_persona
from classbot.bus import Bus
from classbot.events import ReplyFinished, Say, StateChanged, Transcript
from fakes import FULL, FakeLlm, Recorder, wait_until

CONFIG = replace(FULL.brain, model="test-model", reply_timeout_s=0.2)
CANNED = load_canned_lines(FULL.root / CONFIG.canned_lines_file)["model_unavailable"]

# --- sentence splitting (B5) ---


def split(*pieces):
    splitter = SentenceSplitter()
    out = [s for piece in pieces for s in splitter.feed(piece)]
    rest = splitter.flush()
    return out + ([rest] if rest else [])


def test_sentences_come_out_as_soon_as_they_are_complete():
    splitter = SentenceSplitter()
    assert splitter.feed("The sky is blue") == []
    assert splitter.feed(". It scatters") == ["The sky is blue."]
    assert splitter.feed(" light! Neat") == ["It scatters light!"]
    assert splitter.flush() == "Neat"
    assert splitter.flush() == ""


def test_splitting_handles_pieces_numbers_and_quotes():
    assert split("Pi is about 3.14 and ", "that is close enough. ", "Right?") == [
        "Pi is about 3.14 and that is close enough.",
        "Right?",
    ]
    assert split('She said "wow!" Then she left.') == ['She said "wow!"', "Then she left."]
    assert split("One. Two. Three.") == ["One.", "Two.", "Three."]
    assert split("   ") == []


# --- persona and canned lines (B2, B8) ---


def test_persona_and_canned_lines_load_from_their_files():
    persona = load_persona(FULL.root / CONFIG.persona_file, "Testbot")
    assert "one to three short sentences" in persona
    assert "You are Testbot" in persona and "{name}" not in persona
    assert len(CANNED) >= 1 and all(isinstance(line, str) and line for line in CANNED)


def test_missing_or_empty_persona_and_bad_canned_lines_are_errors(tmp_path):
    with pytest.raises(PersonaError):
        load_persona(tmp_path / "none.md", "Testbot")
    (tmp_path / "empty.md").write_text("  \n")
    with pytest.raises(PersonaError):
        load_persona(tmp_path / "empty.md", "Testbot")
    (tmp_path / "lines.toml").write_text('model_unavailable = ["Hello."]\n')
    with pytest.raises(PersonaError):
        load_canned_lines(tmp_path / "lines.toml")
    with pytest.raises(PersonaError):
        load_canned_lines(tmp_path / "none.toml")


# --- the module ---


def run_brain(scenario, llm, config=CONFIG):
    async def main():
        bus = Bus()
        recorder = Recorder(bus, Say, ReplyFinished)
        brain = Brain(bus, config, FULL.root, "Testbot", llm, random.Random(1))
        try:
            await scenario(bus, recorder, brain)
        finally:
            brain.close()
            await bus.stop()
        return recorder, brain

    return asyncio.run(main())


async def ask(bus, recorder, text):
    count = len(recorder.of(ReplyFinished))
    bus.publish(Transcript(text, 0.9))
    await wait_until(lambda: len(recorder.of(ReplyFinished)) > count)


def test_reply_is_spoken_one_sentence_at_a_time_then_marked_finished():
    llm = FakeLlm("Plants make food from sunlight. It is called photosynthesis.")

    async def scenario(bus, recorder, brain):
        await ask(bus, recorder, "how do plants eat")

    recorder, _ = run_brain(scenario, llm)
    assert recorder.events == [
        Say("Plants make food from sunlight."),
        Say("It is called photosynthesis."),
        ReplyFinished(True),
    ]
    assert llm.requests[0][0]["role"] == "system"
    assert llm.requests[0][-1] == {"role": "user", "content": "how do plants eat"}


def test_first_sentence_is_said_before_the_model_has_finished():
    class SlowLlm(FakeLlm):
        async def stream(self, messages):
            yield "Here is the start. "
            await self.release.wait()
            yield "Here is the end."

    llm = SlowLlm()

    async def scenario(bus, recorder, brain):
        llm.release = asyncio.Event()
        bus.publish(Transcript("tell me something", 0.9))
        await wait_until(lambda: recorder.of(Say))
        assert recorder.events == [Say("Here is the start.")]
        llm.release.set()
        await wait_until(lambda: recorder.of(ReplyFinished))

    recorder, _ = run_brain(scenario, llm, replace(CONFIG, reply_timeout_s=5))
    assert [s.text for s in recorder.of(Say)] == ["Here is the start.", "Here is the end."]


def test_replies_are_cut_off_after_the_maximum_number_of_sentences():
    llm = FakeLlm("One. Two. Three. Four. Five.")

    async def scenario(bus, recorder, brain):
        await ask(bus, recorder, "count for me")

    recorder, brain = run_brain(scenario, llm)
    assert [s.text for s in recorder.of(Say)] == ["One.", "Two.", "Three."]
    assert brain.history[-1]["content"] == "One. Two. Three."


def test_history_is_sent_with_the_next_question_and_keeps_only_the_last_turns():
    llm = FakeLlm(*[f"Answer {i}." for i in range(5)])

    async def scenario(bus, recorder, brain):
        for i in range(5):
            await ask(bus, recorder, f"question {i}")

    _, brain = run_brain(scenario, llm)
    second = llm.requests[1]
    assert [m["content"] for m in second[1:]] == ["question 0", "Answer 0.", "question 1"]
    assert len(brain.history) == CONFIG.history_turns
    assert len(llm.requests[-1]) == 1 + CONFIG.history_turns + 1
    assert brain.history[-1] == {"role": "assistant", "content": "Answer 4."}


def test_history_is_dropped_when_the_conversation_ends():
    llm = FakeLlm("Hello to you.", "I do not know your name.")

    async def scenario(bus, recorder, brain):
        await ask(bus, recorder, "hello")
        assert len(brain.history) == 2
        bus.publish(StateChanged("ATTEND", "IDLE"))
        await bus.drain()
        assert brain.history == []
        await ask(bus, recorder, "do you remember me")

    run_brain(scenario, llm)
    assert [m["role"] for m in llm.requests[1]] == ["system", "user"]


@pytest.mark.parametrize("reply", [LlmError("connection refused"), "hang", ""])
def test_model_failure_timeout_or_empty_reply_gives_a_canned_line(reply):
    async def scenario(bus, recorder, brain):
        await ask(bus, recorder, "are you there")

    recorder, brain = run_brain(scenario, FakeLlm(reply))
    says = recorder.of(Say)
    assert len(says) == 1 and says[0].text in CANNED
    assert recorder.events[-1] == ReplyFinished(False)
    assert brain.history == []


def test_no_model_set_gives_a_canned_line_and_never_calls_out():
    async def scenario(bus, recorder, brain):
        await ask(bus, recorder, "hello")

    recorder, _ = run_brain(scenario, None, replace(CONFIG, model=""))
    assert recorder.of(Say)[0].text in CANNED


def test_nothing_heard_or_said_is_logged(caplog):
    async def scenario(bus, recorder, brain):
        await ask(bus, recorder, "my secret question")
        await ask(bus, recorder, "another secret question")

    with caplog.at_level("DEBUG"):
        run_brain(scenario, FakeLlm("A secret answer.", LlmError("refused")))
    assert "secret" not in caplog.text
    assert "refused" in caplog.text


# --- the Ollama client, against a pretend Ollama on this machine ---


class PretendOllama(BaseHTTPRequestHandler):
    requests: list = []
    mode = "ok"

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        type(self).requests.append((self.path, body))
        if self.mode == "missing":
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b'{"error":"model not found"}')
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.end_headers()
        if self.path == "/api/generate":
            lines = [{"done": True}]
        elif self.mode == "error":
            lines = [{"error": "out of memory"}]
        else:
            lines = [
                {"message": {"role": "assistant", "content": "Hello "}, "done": False},
                {"message": {"role": "assistant", "content": "there."}, "done": False},
                {"message": {"role": "assistant", "content": ""}, "done": True},
            ]
        for line in lines:
            self.wfile.write(json.dumps(line).encode() + b"\n")
            self.wfile.flush()

    def log_message(self, *args):
        pass


@pytest.fixture
def ollama():
    PretendOllama.requests = []
    PretendOllama.mode = "ok"
    server = ThreadingHTTPServer(("127.0.0.1", 0), PretendOllama)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield replace(CONFIG, ollama_url=f"http://127.0.0.1:{server.server_port}", reply_timeout_s=5)
    server.shutdown()
    server.server_close()


async def collect(client, messages):
    return [piece async for piece in client.stream(messages)]


def test_ollama_client_streams_the_reply(ollama):
    messages = [{"role": "user", "content": "hello"}]
    pieces = asyncio.run(collect(OllamaClient(ollama), messages))
    assert pieces == ["Hello ", "there."]
    path, body = PretendOllama.requests[0]
    assert path == "/api/chat"
    assert body == {"model": "test-model", "messages": messages, "stream": True}


def test_ollama_client_warm_up_loads_the_model(ollama):
    asyncio.run(OllamaClient(ollama).warm_up())
    assert PretendOllama.requests == [("/api/generate", {"model": "test-model"})]


@pytest.mark.parametrize("mode", ["missing", "error"])
def test_ollama_errors_become_llm_errors(ollama, mode):
    PretendOllama.mode = mode
    with pytest.raises(LlmError):
        asyncio.run(collect(OllamaClient(ollama), []))


def test_ollama_not_running_is_an_llm_error():
    config = replace(CONFIG, ollama_url="http://127.0.0.1:9")  # nothing listens here
    with pytest.raises(LlmError):
        asyncio.run(collect(OllamaClient(config), []))
    with pytest.raises(LlmError):
        asyncio.run(OllamaClient(config).warm_up())


@pytest.mark.parametrize(
    "url",
    ["http://example.com:11434", "https://127.0.0.1:11434", "http://192.168.1.20:11434", ""],
)
def test_ollama_must_be_on_this_machine(url):
    with pytest.raises(LlmError, match="this machine"):
        OllamaClient(replace(CONFIG, ollama_url=url))


def test_brain_works_end_to_end_with_the_ollama_client(ollama):
    async def scenario(bus, recorder, brain):
        await ask(bus, recorder, "hello")

    recorder, _ = run_brain(scenario, OllamaClient(ollama), ollama)
    assert recorder.events == [Say("Hello there."), ReplyFinished(True)]
