"""Talks to the language model in Ollama on this machine, and splits replies into sentences.

Uses the standard library's HTTP client directly: it never goes through a proxy, and the
address must be this machine (SPEC P8).
"""

from __future__ import annotations

import asyncio
import http.client
import json
import re
import socket
import threading
from collections.abc import AsyncIterator
from typing import Protocol
from urllib.parse import urlsplit

from classbot.config import BrainConfig

LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}

Message = dict[str, str]


class LlmError(Exception):
    """The model could not be reached or answered with an error."""


class LlmClient(Protocol):
    async def warm_up(self) -> None:
        """Load the model so the first reply is not slow. Raises LlmError if it cannot."""

    def stream(self, messages: list[Message]) -> AsyncIterator[str]:
        """Yield the reply a piece at a time. Raises LlmError on failure."""


class OllamaClient:
    def __init__(self, config: BrainConfig) -> None:
        url = urlsplit(config.ollama_url)
        if url.scheme != "http" or url.hostname not in LOCAL_HOSTS:
            raise LlmError(
                f"[brain] ollama_url must be http on this machine, not {config.ollama_url!r}"
            )
        self._host = url.hostname
        self._port = url.port or 11434
        self._config = config
        self._open: set[http.client.HTTPConnection] = set()
        self._lock = threading.Lock()

    async def warm_up(self) -> None:
        def load() -> None:
            body = {"model": self._config.model}
            for _ in self._post("/api/generate", body, self._config.warmup_timeout_s):
                pass

        await asyncio.to_thread(load)

    async def stream(self, messages: list[Message]) -> AsyncIterator[str]:
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[str | Exception | None] = asyncio.Queue()
        stop = threading.Event()

        def put(item: str | Exception | None) -> None:
            try:
                loop.call_soon_threadsafe(queue.put_nowait, item)
            except RuntimeError:  # the loop has closed
                pass

        def worker() -> None:
            body = {"model": self._config.model, "messages": messages, "stream": True}
            try:
                for item in self._post("/api/chat", body, self._config.reply_timeout_s, stop):
                    text = item.get("message", {}).get("content", "")
                    if text:
                        put(text)
                    if item.get("done"):
                        break
                put(None)
            except LlmError as exc:
                put(exc)

        task = loop.run_in_executor(None, worker)
        try:
            while True:
                item = await queue.get()
                if item is None:
                    return
                if isinstance(item, Exception):
                    raise item
                yield item
        finally:
            stop.set()
            self.close()
            task.cancel()

    def close(self) -> None:
        """Cut off any request in progress so its thread ends at once."""
        with self._lock:
            connections = list(self._open)
        for connection in connections:
            sock = connection.sock
            if sock is not None:
                try:
                    sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

    def _post(self, path: str, body: dict, timeout: float, stop: threading.Event | None = None):
        """Runs in a worker thread. Yields each line of the answer as a dict."""
        connection = http.client.HTTPConnection(self._host, self._port, timeout=timeout)
        with self._lock:
            self._open.add(connection)
        try:
            connection.request("POST", path, json.dumps(body), {"Content-Type": "application/json"})
            response = connection.getresponse()
            if response.status != 200:
                detail = response.read(500).decode("utf-8", "replace").strip()
                raise LlmError(f"Ollama answered {response.status}: {detail}")
            for line in response:
                if stop is not None and stop.is_set():
                    return
                if not line.strip():
                    continue
                item = json.loads(line)
                if "error" in item:
                    raise LlmError(f"Ollama error: {item['error']}")
                yield item
        except (OSError, http.client.HTTPException, ValueError) as exc:
            if stop is not None and stop.is_set():
                return
            where = f"{self._host}:{self._port}"
            raise LlmError(f"Ollama at {where}: {type(exc).__name__}: {exc}") from exc
        finally:
            with self._lock:
                self._open.discard(connection)
            connection.close()


_SENTENCE_END = re.compile(r"""[.!?]+["')\]]*\s+""")


class SentenceSplitter:
    """Collects streamed text and hands back each sentence as soon as it is complete (B5)."""

    def __init__(self) -> None:
        self._buffer = ""

    def feed(self, text: str) -> list[str]:
        self._buffer += text
        sentences = []
        while True:
            match = _SENTENCE_END.search(self._buffer)
            if match is None:
                return sentences
            sentence = self._buffer[: match.end()].strip()
            self._buffer = self._buffer[match.end() :]
            if sentence:
                sentences.append(sentence)

    def flush(self) -> str:
        """Whatever is left once the stream has ended."""
        rest, self._buffer = self._buffer.strip(), ""
        return rest


async def sentences(pieces: AsyncIterator[str]) -> AsyncIterator[str]:
    """Turn a stream of text pieces into a stream of whole sentences."""
    splitter = SentenceSplitter()
    try:
        async for piece in pieces:
            for sentence in splitter.feed(piece):
                yield sentence
        rest = splitter.flush()
        if rest:
            yield rest
    finally:
        close = getattr(pieces, "aclose", None)
        if close is not None:
            await close()
