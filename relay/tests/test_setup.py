import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from relay import config as config_mod
from relay import doctor, pair
from relay.__main__ import main, single_instance
from relay.brain import REFUSAL_TEXT, ApiBrain, BrainError, CliBrain
from relay.demo import FakeTelegram, message

from .helpers import FAKE_TOKEN


class TempDir(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="relay_test_")
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.path = self.dir / "config.toml"
        clean = {k: v for k, v in os.environ.items() if k not in ("TELEGRAM_BOT_TOKEN", "ANTHROPIC_API_KEY")}
        patcher = mock.patch.dict(os.environ, clean, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(["--config", str(self.path), *args])
        return code, out.getvalue()

    def write(self, text, encoding="utf-8"):
        self.path.write_bytes(text.encode(encoding))


class ConfigFile(TempDir):
    def test_init_creates_a_loadable_owner_only_config(self):
        self.assertEqual(self.cli("init")[0], 0)
        cfg = config_mod.load(self.path)
        self.assertEqual((cfg.backend, cfg.owner_id, cfg.allowed_user_ids, cfg.peer_bots), ("echo", 0, [], []))
        self.assertEqual(self.cli("init")[0], 1)  # never overwrites

    def test_windows_bom_crlf_ok_and_utf16_explained(self):
        self.write('[bot]\r\nusername = "My_Bot"\r\n', "utf-8-sig")
        self.assertEqual(config_mod.load(self.path).username, "my_bot")
        self.write('[bot]\nusername = "my_bot"\n', "utf-16")
        with self.assertRaisesRegex(config_mod.ConfigError, "UTF-16"):
            config_mod.load(self.path)

    def test_typos_and_wrong_types_are_refused(self):
        for body in ('[access]\nowner = 1', '[access]\nowner_id = "1"', '[acess]\nowner_id = 1',
                     '[access]\nallowed_user_ids = ["1"]'):
            self.write('[bot]\nusername = "my_bot"\n' + body)
            with self.assertRaises(config_mod.ConfigError, msg=body):
                config_mod.load(self.path)

    def test_cli_backend_is_owner_only(self):
        for body in ("allowed_chat_ids = [-100]", "allowed_user_ids = [2]", 'peer_bots = ["a_bot"]'):
            self.write('[bot]\nusername="my_bot"\n[access]\nowner_id=1\n%s\n[chat]\nbackend="cli"\n' % body)
            with self.assertRaisesRegex(config_mod.ConfigError, "private chat", msg=body):
                config_mod.load(self.path)
        self.write('[bot]\nusername="my_bot"\n[access]\nowner_id=1\n[chat]\nbackend="cli"\n')
        self.assertEqual(config_mod.load(self.path).backend, "cli")

    def test_dotenv_with_crlf(self):
        self.write('[bot]\nusername = "my_bot"\n')
        (self.dir / ".env").write_bytes(b"\xef\xbb\xbfTELEGRAM_BOT_TOKEN=\"" + FAKE_TOKEN.encode() + b"\"\r\n")
        self.assertEqual(config_mod.secret(config_mod.load(self.path), "TELEGRAM_BOT_TOKEN"), FAKE_TOKEN)


class Commands(TempDir):
    def test_doctor_never_prints_secrets(self):
        self.cli("init")
        (self.dir / ".env").write_text("TELEGRAM_BOT_TOKEN=%s\nANTHROPIC_API_KEY=sk-ant-test-0000000000\n" % FAKE_TOKEN)
        lines = []
        code = doctor.run(self.path, offline=True, out=lines.append)
        text = "\n".join(lines)
        self.assertNotIn(FAKE_TOKEN, text)
        self.assertNotIn("sk-ant-test", text)
        self.assertIn("owner_id", text)
        self.assertEqual(code, 1)  # owner not paired yet

    def test_doctor_passes_a_complete_setup(self):
        self.write('[bot]\nusername="my_bot"\n[access]\nowner_id=1\n[chat]\nbackend="echo"\n')
        (self.dir / ".env").write_text("TELEGRAM_BOT_TOKEN=%s\n" % FAKE_TOKEN)
        self.assertEqual(doctor.run(self.path, offline=True, out=lambda s: None), 0)

    def test_run_refuses_without_owner_or_token(self):
        self.cli("init")
        self.assertIn("username", self.cli("run")[1])  # still the placeholder
        self.write('[bot]\nusername="my_bot"\n')
        self.assertIn("owner_id", self.cli("run")[1])

    def test_doctor_flags_the_placeholder_username(self):
        self.cli("init")
        lines = []
        doctor.run(self.path, offline=True, out=lines.append)
        self.assertTrue([l for l in lines if l.startswith("FAIL") and "username" in l])

    def test_queue_review(self):
        from relay.store import Store
        self.cli("init")
        store = Store(self.dir / "data")
        store.queue_add(1, 5, "bot", "alpha_bot", "do a thing", "keyword")
        self.assertIn("untrusted", self.cli("queue")[1])
        self.assertIn("Nothing is executed", self.cli("queue", "approve", "1")[1])
        self.assertEqual(store.queue_get(1)["status"], "approved")
        self.assertEqual(self.cli("queue", "reject", "9")[0], 1)
        self.assertEqual(self.cli("queue", "done")[0], 1)

    def test_only_one_instance(self):
        first = single_instance(self.dir)
        self.assertIsNotNone(first)
        self.assertIsNone(single_instance(self.dir))
        first.close()

    def test_pairing_code(self):
        self.cli("init")
        tg = FakeTelegram()
        tg.updates = [message(1, "wrong", 7, 7), message(2, "code ABCD2345", 42, 42)]
        self.assertEqual(pair.wait_for_code(tg, "ABCD2345")[0], 42)
        self.assertTrue(pair.set_owner(self.path, 42))
        self.assertEqual(config_mod.load(self.path).owner_id, 42)
        self.assertFalse(pair.set_owner(self.path, 43))
        tg.updates = [message(3, "/pair@my_bot ABCD2345", 7, -100)]
        ticks = iter([0, 0, 999])
        self.assertIsNone(pair.wait_for_code(tg, "ABCD2345", owner_id=42, clock=lambda: next(ticks)))


class Backends(unittest.TestCase):
    def test_api_request_has_no_tools(self):
        body = ApiBrain("k", "claude-haiku-5-5").request_body("sys", "hi")
        self.assertEqual(set(body), {"model", "max_tokens", "system", "messages", "output_config"})
        self.assertNotIn("output_config", ApiBrain("k", "m", effort="").request_body("s", "p"))

    def test_api_call_headers_and_parsing(self):
        reply = {"content": [{"type": "thinking", "thinking": ""}, {"type": "text", "text": "hello"}],
                 "stop_reason": "end_turn"}
        seen = {}

        def fake_open(req, timeout):
            seen["headers"], seen["url"] = dict(req.header_items()), req.full_url
            return contextlib.closing(io.BytesIO(json.dumps(reply).encode()))

        with mock.patch("urllib.request.urlopen", fake_open):
            self.assertEqual(ApiBrain("k", "m").answer("s", "p"), "hello")
        self.assertEqual(seen["url"], "https://api.anthropic.com/v1/messages")
        self.assertEqual(seen["headers"]["Anthropic-version"], "2026-10-21")
        self.assertEqual(ApiBrain.parse({"stop_reason": "refusal", "content": []}), REFUSAL_TEXT)
        with self.assertRaises(BrainError):
            ApiBrain.parse({"stop_reason": "max_tokens", "content": []})

    def test_cli_command_disables_tools(self):
        cmd = CliBrain("haiku", exe="claude").command()
        self.assertEqual(cmd[cmd.index("--tools") + 1], "")
        self.assertIn("--strict-mcp-config", cmd)
        self.assertIn("--safe-mode", cmd)
        self.assertNotIn("--system-prompt", cmd)
        self.assertFalse([c for c in cmd if "dangerously" in c or c == "--allowedTools"])

    def test_cli_child_does_not_get_the_secrets(self):
        result = mock.Mock(returncode=0, stdout=json.dumps({"result": "ok"}))
        with mock.patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": FAKE_TOKEN, "ANTHROPIC_API_KEY": "x"}), \
                mock.patch("subprocess.run", return_value=result) as run:
            self.assertEqual(CliBrain("haiku", exe="claude").answer("s", "p"), "ok")
        env = run.call_args.kwargs["env"]
        self.assertNotIn("TELEGRAM_BOT_TOKEN", env)
        self.assertNotIn("ANTHROPIC_API_KEY", env)
