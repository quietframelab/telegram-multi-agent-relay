"""One crafted message must not stall the relay, which handles one message at a time. Limits are generous."""

import time
import unittest

from relay.redact import Redactor

from .helpers import GROUP, ME, RelayCase

UNITS = ("pwd", "token", "password", "secret-", "api_key ", "a.", "a@", "eyJ.", "1.", "x", "%a", "://a:", "bearer ")


class MaskingIsFast(unittest.TestCase):
    def test_each_hostile_input(self):
        redact = Redactor()
        for unit in UNITS:
            text = (unit * 4000)[:4000]
            start = time.perf_counter()
            redact(text)
            self.assertLess(time.perf_counter() - start, 3, repr(unit))


class WholeMessagePathIsFast(RelayCase):
    def test_person_and_peer_bot(self):
        start = time.perf_counter()
        self.say("pwd" * 1333)
        self.bot("@%s %s" % (ME, "token" * 790), chat=GROUP)
        self.assertLess(time.perf_counter() - start, 10)


if __name__ == "__main__":
    unittest.main()
