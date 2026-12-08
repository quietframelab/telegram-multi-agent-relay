"""Regressions from the second user review. Fake values only."""

import time
import unittest

from relay import config
from relay.redact import MASK, Redactor

from .helpers import ME, OWNER, RelayCase


class LabelledSecrets(unittest.TestCase):
    def test_masked(self):
        for text in ("password: 12345678", "pwd=hunter22", "passphrase is 99887766",
                     "Authorization: Bearer abcdefgh12345678", "hf_" + "a" * 30,
                     "postgres://u:hunter22@db.example.com/x", "see /mnt/data/someone/notes",
                     r"%USERPROFILE%\Documents\notes.txt"):
            self.assertIn(MASK, Redactor()(text), text)

    def test_ordinary_text_is_left_alone(self):
        for text in ("max_tokens: 2000", "https://example.com/a?b=1", "the bearer of bad news", "50% / 50%"):
            self.assertEqual(Redactor()(text), text)


class OldMessagesAreForgottenWhileRunning(RelayCase):
    def age_failed(self):
        with self.store._db() as db:
            db.execute("UPDATE inbox SET status='failed', created=?", (time.time() - 8 * 86400,))

    def test_purge_happens_without_a_restart(self):
        self.relay.step()
        self.say("hello")
        self.age_failed()
        self.relay.step()
        self.assertEqual(self.store.inbox_count("failed"), 1)  # not on every poll
        self.clock.t += 3601
        self.relay.step()
        self.assertEqual(self.store.inbox_count("failed"), 0)


class MessageTemplates(RelayCase):
    def load(self, line):
        self.cfg.path.write_text('[bot]\nusername = "%s"\n[access]\nowner_id = %d\n[chat]\nbackend = "echo"\n'
                                 "[messages]\n%s\n" % (ME, OWNER, line), encoding="utf-8")
        return config.load(self.cfg.path)

    def test_wrong_placeholders_are_refused_at_load(self):
        for line in ('notify = "Request {number}"', 'queued = "{} noted"', 'also_queued = "{who}"', 'notify = "{id"'):
            with self.assertRaises(config.ConfigError, msg=line):
                self.load(line)

    def test_right_placeholders_load(self):
        self.assertEqual(self.load('notify = "#{id} {who}"').msg_notify, "#{id} {who}")


if __name__ == "__main__":
    unittest.main()
