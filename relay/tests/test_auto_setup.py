"""`setup` against a fake Telegram that "taps" whatever link was just printed."""

import re

from relay import config as config_mod
from relay import setup
from relay.telegram import Telegram, TelegramError

from .helpers import FAKE_TOKEN, FRIEND, GROUP, OWNER, STRANGER
from .test_setup import TempDir

NAME = "test_relay_bot"


class TappingTelegram:
    """Answers each printed link with the messages in `taps`: (sender id, chat id, chat type)."""

    def __init__(self, lines, taps, me=None, webhook="", refuse=()):
        self.lines, self.taps, self.refuse, self.webhook = lines, list(taps), refuse, webhook
        self.me = {"username": "Test_Relay_Bot", "can_read_all_group_messages": False, **(me or {})}
        self.settings, self.update_id = [], 0

    def __call__(self, token):
        return self

    def call(self, method, params=None, timeout=20):
        if method == "getMe":
            return self.me
        if method == "getWebhookInfo":
            return {"url": self.webhook}
        if method == "setMySettings":
            if set(params) & set(self.refuse):
                raise TelegramError(method, 400)
            self.settings.append(params)
            self.me.update(params)
            return True
        raise AssertionError(method)

    def get_updates(self, offset, wait):
        if not wait or not self.taps:
            return []
        code = re.findall(r"\?start(?:group)?=([A-Z0-9]{8})", "\n".join(self.lines))[-1]
        sender, chat, kind = self.taps.pop(0)
        self.update_id += 1
        return [{"update_id": self.update_id, "message": {
            "from": {"id": sender}, "chat": {"id": chat, "type": kind},
            "text": ("/start " if kind == "private" else "/start@%s " % NAME) + code}}]


class AutoSetup(TempDir):
    def run_setup(self, taps, token=True, **kw):
        if token:
            (self.dir / ".env").write_text("TELEGRAM_BOT_TOKEN=%s\n" % FAKE_TOKEN)
        self.lines = []
        fake = {k: kw.pop(k) for k in ("me", "webhook", "refuse") if k in kw}
        self.tg = TappingTelegram(self.lines, taps, **fake)
        # doctor builds its own client; point it at the same fake
        from unittest import mock
        with mock.patch("relay.doctor.Telegram", self.tg):
            return setup.run(self.path, telegram=self.tg, out=self.lines.append, seconds=1, **kw)

    def cfg(self):
        return config_mod.load(self.path)

    def test_without_a_token_it_creates_the_files_and_asks_for_one(self):
        self.assertEqual(self.run_setup([], token=False), 1)
        self.assertEqual((self.dir / ".env").read_text(), "TELEGRAM_BOT_TOKEN=\n")
        self.assertTrue(self.path.exists())
        self.assertEqual(self.tg.settings, [])

    def test_an_existing_env_file_is_never_rewritten(self):
        (self.dir / ".env").write_bytes(b"OTHER=1\r\n")
        self.assertEqual(self.run_setup([], token=False), 1)
        self.assertEqual((self.dir / ".env").read_bytes(), b"OTHER=1\r\n")

    def test_token_only_fills_username_and_owner_without_changing_bot_settings(self):
        self.assertEqual(self.run_setup([(OWNER, OWNER, "private")]), 0, self.lines)
        cfg = self.cfg()
        self.assertEqual((cfg.username, cfg.owner_id, cfg.allowed_chat_ids, cfg.peer_bots), (NAME, OWNER, [], []))
        self.assertEqual(self.tg.settings, [])
        self.assertNotIn(FAKE_TOKEN, "\n".join(self.lines))

    def test_group_and_peer_are_added_only_when_asked(self):
        taps = [(OWNER, OWNER, "private"), (OWNER, GROUP, "supergroup")]
        self.assertEqual(self.run_setup(taps, group=True, peers=["@Alpha_Bot"]), 0, self.lines)
        cfg = self.cfg()
        self.assertEqual((cfg.allowed_chat_ids, cfg.peer_bots), ([GROUP], ["alpha_bot"]))
        self.assertEqual(self.tg.settings, [{"can_read_all_group_messages": True},
                                            {"can_communicate_with_bots": True}])

    def test_running_again_does_not_duplicate_or_ask_for_the_owner_again(self):
        self.run_setup([(OWNER, OWNER, "private"), (OWNER, GROUP, "group")], group=True, peers=["alpha_bot"])
        self.assertEqual(self.run_setup([(OWNER, GROUP, "group")], group=True, peers=["alpha_bot"]), 0)
        self.assertEqual((self.cfg().allowed_chat_ids, self.cfg().peer_bots), ([GROUP], ["alpha_bot"]))
        self.assertNotIn("makes you the owner", "\n".join(self.lines))

    def test_keep_privacy(self):
        self.run_setup([(OWNER, OWNER, "private"), (OWNER, GROUP, "group")], group=True, keep_privacy=True)
        self.assertEqual(self.tg.settings, [])

    def test_a_group_cannot_pair_the_owner_and_a_stranger_cannot_add_a_group(self):
        self.assertEqual(self.run_setup([(STRANGER, GROUP, "group")]), 1)
        self.assertEqual(self.cfg().owner_id, 0)
        taps = [(OWNER, OWNER, "private"), (FRIEND, GROUP, "group")]
        self.assertEqual(self.run_setup(taps, group=True), 1)
        self.assertEqual(self.cfg().allowed_chat_ids, [])

    def test_a_webhook_stops_setup_before_any_change(self):
        self.assertEqual(self.run_setup([], webhook="https://example.invalid/hook", group=True), 1)
        self.assertEqual(self.tg.settings, [])

    def test_refused_setting_names_the_botfather_fallback(self):
        taps = [(OWNER, OWNER, "private")]
        self.run_setup(taps, peers=["alpha_bot"], refuse=("can_communicate_with_bots",))
        self.assertIn("@BotFather", "\n".join(self.lines))

    def test_wrong_bot_and_cli_backend_are_refused(self):
        self.write('[bot]\nusername = "another_bot"\n')
        with self.assertRaisesRegex(config_mod.ConfigError, "belongs to"):
            self.run_setup([])
        self.write('[bot]\nusername = "%s"\n[chat]\nbackend = "cli"\n' % NAME)
        with self.assertRaisesRegex(config_mod.ConfigError, "private chat"):
            self.run_setup([], group=True)
        self.assertEqual(self.tg.settings, [])

    def test_crlf_config_keeps_its_line_endings(self):
        example = (config_mod.PACKAGE_DIR / "config.example.toml").read_text(encoding="utf-8")
        self.path.write_bytes(example.replace("\n", "\r\n").encode())
        self.run_setup([(OWNER, OWNER, "private"), (OWNER, GROUP, "group")], group=True)
        raw = self.path.read_bytes()
        self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n"))
        self.assertEqual(self.cfg().allowed_chat_ids, [GROUP])


class Booleans(TempDir):
    def test_booleans_are_sent_as_json(self):
        import io
        from unittest import mock
        with mock.patch("urllib.request.urlopen", return_value=io.BytesIO(b'{"ok":true,"result":true}')) as call:
            Telegram(FAKE_TOKEN).call("setMySettings", {"can_communicate_with_bots": True})
        self.assertEqual(call.call_args.kwargs["data"], b"can_communicate_with_bots=true")
