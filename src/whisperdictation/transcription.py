"""Keep transcription work ordered and UI updates scoped to the latest take."""

import logging
from queue import SimpleQueue
from threading import Event, Thread
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class Result:
    take: int
    text: str = ""
    error: str = ""


class Transcriptions:
    def __init__(self, emit: Callable[[Result], None]):
        self._emit = emit
        self._take = 0
        self._closed = Event()
        self._queue: SimpleQueue[tuple[int, Callable[[], str]] | None] = SimpleQueue()
        # A stalled native inference call must not keep the app alive on quit.
        self._worker = Thread(target=self._consume, name="dictation", daemon=True)
        self._worker.start()

    def begin(self) -> None:
        # Invalidate old UI updates immediately, even before the new take ends.
        self._take += 1

    def submit(self, transcribe: Callable[[], str]) -> None:
        if not self._closed.is_set():
            self._queue.put((self._take, transcribe))

    def _consume(self) -> None:
        while True:
            work = self._queue.get()
            if work is None or self._closed.is_set():
                return
            self._run(*work)
            del work

    def _run(self, take: int, transcribe: Callable[[], str]) -> None:
        try:
            result = Result(take, text=transcribe())
        except Exception as exc:
            logging.getLogger("whisperdictation").exception("Transcription failed")
            result = Result(take, error=f"Transcription failed: {exc}")
        if not self._closed.is_set():
            self._emit(result)

    def is_current(self, result: Result) -> bool:
        return result.take == self._take

    def close(self) -> None:
        self._closed.set()
        self._queue.put(None)
