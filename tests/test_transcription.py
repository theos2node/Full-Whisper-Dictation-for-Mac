from queue import Queue
from threading import Event
import unittest

from whisperdictation.transcription import Transcriptions


class TranscriptionTests(unittest.TestCase):
    def setUp(self):
        self.results = Queue()
        self.takes = Transcriptions(self.results.put)
        self.addCleanup(self.takes.close)
        self.takes.begin()

    def test_failure_is_one_result_distinct_from_silence(self):
        def fail():
            raise RuntimeError("model offline")

        with self.assertLogs("whisperdictation", level="ERROR"):
            self.takes.submit(fail)
            failure = self.results.get(timeout=3)
        self.assertIn("model offline", failure.error)
        self.assertTrue(self.takes.is_current(failure))
        self.takes.begin()
        self.takes.submit(lambda: "")
        silence = self.results.get(timeout=3)
        self.assertEqual((silence.text, silence.error), ("", ""))
        self.assertTrue(self.takes.is_current(silence))
        self.assertTrue(self.results.empty())

    def test_old_take_is_history_only_during_a_new_recording(self):
        release = Event()
        self.addCleanup(release.set)

        def slow():
            if not release.wait(3):
                raise TimeoutError()
            return "older"

        self.takes.submit(slow)
        self.takes.begin()
        self.takes.submit(lambda: "newer")
        release.set()
        older = self.results.get(timeout=3)
        newer = self.results.get(timeout=3)
        self.assertEqual([older.text, newer.text], ["older", "newer"])
        self.assertFalse(self.takes.is_current(older))
        self.assertTrue(self.takes.is_current(newer))

    def test_finished_result_waiting_for_ui_is_also_superseded(self):
        self.takes.submit(lambda: "queued")
        result = self.results.get(timeout=3)
        self.takes.begin()
        self.assertFalse(self.takes.is_current(result))
