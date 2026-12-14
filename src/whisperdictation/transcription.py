"""Keep transcription work ordered and UI updates scoped to the latest take."""

import logging
from concurrent.futures import ThreadPoolExecutor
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
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="dictation")
        self._take = 0

    def begin(self) -> None:
        # Invalidate old UI updates immediately, even before the new take ends.
        self._take += 1

    def submit(self, transcribe: Callable[[], str]) -> None:
        self._executor.submit(self._run, self._take, transcribe)

    def _run(self, take: int, transcribe: Callable[[], str]) -> None:
        try:
            result = Result(take, text=transcribe())
        except Exception as exc:
            logging.getLogger("whisperdictation").exception("Transcription failed")
            result = Result(take, error=f"Transcription failed: {exc}")
        self._emit(result)

    def is_current(self, result: Result) -> bool:
        return result.take == self._take

    def close(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)
