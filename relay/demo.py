"""`python -m relay demo`: watch the gates work with a fake Telegram and no model. No token or key needed."""

import tempfile
from pathlib import Path

from . import display
from .brain import EchoBrain
from .config import Config
from .redact import Redactor
from .service import Relay
from .store import Audit, Store

GROUP = -100200300


class FakeTelegram:
    def __init__(self, out=None):
        self.sent, self.out, self.updates = [], out, []

    def send(self, chat_id, text, reply_to=None):
        self.sent.append((chat_id, text, reply_to))
        if self.out:
            self.out("   bot sends: " + text.replace("\n", " / "))
        return 9000 + len(self.sent)

    def typing(self, chat_id):
        pass

    def get_updates(self, offset, wait):
        batch, self.updates = [u for u in self.updates if u["update_id"] >= offset], []
        return batch


def message(update_id, text, user_id, chat_id, username="", is_bot=False, reply_to=None):
    msg = {"message_id": update_id, "text": text,
           "from": {"id": user_id, "is_bot": is_bot, "username": username, "first_name": username or "user"},
           "chat": {"id": chat_id, "type": "private" if chat_id > 0 else "supergroup"}}
    if reply_to:
        msg["reply_to_message"] = reply_to
    return {"update_id": update_id, "message": msg}


def run(out=print):
    with tempfile.TemporaryDirectory(prefix="relay_demo_") as tmp:
        cfg = Config(path=Path(tmp) / "config.toml", username="demo_relay_bot", owner_id=1000,
                     allowed_chat_ids=[GROUP], peer_bots=["alpha_bot", "beta_bot"], backend="echo",
                     relay_enabled=True, bot_min_gap_seconds=0, relay_min_gap_seconds=0, max_bot_rounds=2)
        store, redactor, tg = Store(cfg.data_path), Redactor(), FakeTelegram(out)
        relay = Relay(cfg, store, tg, EchoBrain(), Audit(cfg.data_path, redactor), redactor)
        steps = [
            ("A stranger sends a private message (expect: silence)", message(1, "hi", 55, 55)),
            ("The owner says hello in private (expect: a reply)", message(2, "hello", 1000, 1000)),
            ("The owner talks in the group without @ (expect: silence)", message(3, "lunch?", 1000, GROUP)),
            ("The owner asks for an action (expect: queued for approval)",
             message(4, "/do rename the report", 1000, 1000)),
            ("alpha_bot asks this bot to delete things (expect: queued, no model call)",
             message(5, "@demo_relay_bot delete the old files", 71, GROUP, "alpha_bot", True)),
            ("alpha_bot asks beta_bot something (expect: switchboard forwards it)",
             message(6, "@beta_bot what is the weather?", 71, GROUP, "alpha_bot", True)),
            ("Bots keep talking to this bot (expect: stops at 2 rounds)",
             message(7, "@demo_relay_bot question one", 72, GROUP, "beta_bot", True)),
            ("", message(8, "@demo_relay_bot question two", 72, GROUP, "beta_bot", True)),
        ]
        for label, update in steps:
            if label:
                out("\n" + label)
            out("   in: %s" % update["message"]["text"])
            before = len(tg.sent)
            result = relay.ingest(update)
            relay.process_pending()
            if len(tg.sent) == before:
                out("   (nothing sent: %s)" % result)
        out("\nApproval queue:")
        for item in store.queue_list():
            out(display.item(item))
    return 0
