"""Fake data only: made-up ids and bot names, no network."""

import json
import tempfile
import unittest
from pathlib import Path

from relay.config import Config
from relay.demo import FakeTelegram, message
from relay.redact import Redactor
from relay.service import Relay
from relay.store import Audit, Store

OWNER, FRIEND, STRANGER = 1000, 1001, 55
GROUP, OTHER_GROUP = -100200300, -100999
ME = "test_relay_bot"
FAKE_TOKEN = "123456789:" + "A" * 35


class FakeBrain:
    def __init__(self):
        self.calls, self.reply, self.error = [], "sure", None

    def answer(self, system, prompt):
        self.calls.append((system, prompt))
        if self.error:
            raise self.error
        return self.reply


class Clock:
    def __init__(self):
        self.t = 1_000_000.0

    def __call__(self):
        return self.t


class RelayCase(unittest.TestCase):
    overrides = {}

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="relay_test_")
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        values = dict(path=self.tmp / "config.toml", username=ME, owner_id=OWNER, allowed_chat_ids=[GROUP],
                      peer_bots=["alpha_bot", "beta_bot"], bot_min_gap_seconds=0, relay_min_gap_seconds=0)
        values.update(self.overrides)
        self.cfg = Config(**values)
        self.clock, self.brain, self.tg = Clock(), FakeBrain(), FakeTelegram()
        self.start()
        self.n = 0

    def start(self):
        """Build a relay over the same data folder, as a restart would."""
        self.store = Store(self.cfg.data_path)
        redactor = Redactor()
        self.relay = Relay(self.cfg, self.store, self.tg, self.brain, Audit(self.cfg.data_path, redactor), redactor,
                           clock=self.clock)

    def say(self, text, user=OWNER, chat=None, username="", bot=False, reply_to=None):
        self.n += 1
        update = message(self.n, text, user, chat or user, username, bot, reply_to)
        before = len(self.tg.sent)
        self.relay.ingest(update)
        self.relay.process_pending()
        return [s[1] for s in self.tg.sent[before:]]

    def bot(self, text, name="alpha_bot", user=71, chat=GROUP, reply_to=None):
        return self.say(text, user, chat, name, True, reply_to)

    def audit_rows(self):
        path = self.cfg.data_path / "audit.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []
