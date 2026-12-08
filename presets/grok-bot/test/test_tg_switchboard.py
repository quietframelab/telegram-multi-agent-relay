"""Offline tests of the switchboard tool against a local server. No Telegram account needed.
Run from the repo root: python -m unittest discover -s presets/grok-bot/test -p "test_*.py"
The here-document tests need a POSIX shell and are skipped on Windows unless BASH points at one."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

PRESET = Path(__file__).resolve().parent.parent
TOOL = PRESET / "tools" / "tg_switchboard.py"
OWNER, GROUP, PEER = 7, -42, 99
BASH = os.environ.get("BASH_FOR_TESTS") or (shutil.which("bash") if os.name != "nt" else None)


class Server(BaseHTTPRequestHandler):
    requests = []

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if self.path.endswith("/getMe"):
            answer = {"ok": True, "result": {"username": "My_Relay_Bot"}}
        else:
            Server.requests.append((self.path, json.loads(body)))
            answer = {"ok": True}
        self.send_response(500 if b"REJECT-ME" in body else 200)
        self.end_headers()
        self.wfile.write(json.dumps(answer).encode())

    def log_message(self, *args):
        pass


class Switchboard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), Server)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        shutil.copy(TOOL, self.dir)
        self.config(owner_ids=[OWNER], chat_ids=[OWNER, GROUP], peer_bot_ids=[PEER], min_gap_seconds=0)
        Server.requests.clear()
        self.env = dict(os.environ, TELEGRAM_BOT_TOKEN="FAKE-TOKEN", PYTHONUTF8="1",
                        TELEGRAM_API_BASE="http://127.0.0.1:%d" % self.server.server_port)

    def tearDown(self):
        self.tmp.cleanup()

    def config(self, **values):
        values.setdefault("bot_username", "my_relay_bot")
        (self.dir / "config.json").write_text(json.dumps(values), encoding="utf-8")

    def run_tool(self, command, text):
        r = subprocess.run([sys.executable, str(self.dir / "tg_switchboard.py"), command], input=text.encode("utf-8"),
                           capture_output=True, env=self.env, timeout=60)
        self.assertNotIn(b"FAKE-TOKEN", r.stdout + r.stderr)
        self.assertEqual(r.stderr, b"")
        return r.returncode, r.stdout.decode("utf-8").strip()

    def claim(self, update, chat=OWNER, sender=OWNER, bot=False, extra="message_id: 5\n"):
        return self.run_tool("claim", "update_id: %d\nchat_id: %d\nsender_id: %d\nsender_is_bot: %s\n%s"
                             % (update, chat, sender, "true" if bot else "false", extra))

    def test_claim_then_send(self):
        self.assertEqual(self.claim(1), (0, "go"))
        self.assertEqual(self.run_tool("send", "update_id: 1\n| 你好 PONG\n|\n| line 3\n"), (0, "sent: HTTP 200"))
        path, payload = Server.requests[0]
        self.assertEqual(path, "/botFAKE-TOKEN/sendMessage")
        self.assertEqual(payload["text"], "你好 PONG\n\nline 3")
        self.assertEqual((payload["chat_id"], payload["reply_parameters"]["message_id"]), (OWNER, 5))

    def test_a_repeated_update_is_skipped_in_a_new_run(self):
        self.assertEqual(self.claim(1)[0], 0)
        self.assertEqual(self.claim(1), (3, "skip: duplicate update"))

    def test_allowlist_is_enforced_by_code(self):
        self.assertEqual(self.claim(1, sender=8)[1], "skip: sender not allowed")
        self.assertEqual(self.claim(2, chat=555)[1], "skip: chat not allowed")
        self.assertEqual(self.claim(3, sender=PEER)[1], "skip: sender not allowed")  # a bot posing as a person
        self.assertEqual(self.run_tool("send", "update_id: 1\n| hi\n")[1], "skip: update was not claimed")
        self.config(owner_ids=[OWNER])
        self.assertEqual(self.claim(4, chat=GROUP)[1], "skip: chat not allowed")
        self.assertEqual(self.claim(5)[0], 0)
        self.assertEqual(Server.requests, [])

    def test_bot_turns_stop_until_an_owner_speaks(self):
        for update in (1, 2, 3):
            self.assertEqual(self.claim(update, GROUP, PEER, True)[0], 0)
            self.assertEqual(self.run_tool("send", "update_id: %d\n| ok\n" % update)[0], 0)
        self.assertEqual(self.claim(4, GROUP, PEER, True)[1], "skip: bot turn limit")
        self.assertEqual(self.claim(5, GROUP)[0], 0)
        self.assertEqual(self.claim(6, GROUP, PEER, True)[0], 0)

    def test_a_lost_state_file_pauses_bots_but_not_the_owner(self):
        (self.dir / "state.json").write_text("not json", encoding="utf-8")
        self.assertEqual(self.claim(1, GROUP, PEER, True)[0], 3)
        self.assertEqual(self.claim(2)[0], 0)

    def test_a_token_of_another_bot_sends_nothing(self):
        self.config(owner_ids=[OWNER], bot_username="a_different_bot")
        self.assertEqual(self.claim(1)[0], 0)
        code, line = self.run_tool("send", "update_id: 1\n| hi\n")
        self.assertEqual(code, 2)
        self.assertIn("another bot", line)
        self.assertEqual(Server.requests, [])

    def test_token_from_a_named_variable(self):
        self.config(owner_ids=[OWNER], token_env="TELEGRAM_BOT_TOKEN_TWO")
        self.env.pop("TELEGRAM_BOT_TOKEN")
        self.claim(1)
        self.assertIn("TELEGRAM_BOT_TOKEN_TWO is not set", self.run_tool("send", "update_id: 1\n| hi\n")[1])
        self.env["TELEGRAM_BOT_TOKEN_TWO"] = "FAKE-TOKEN"
        self.assertEqual(self.run_tool("send", "update_id: 1\n| hi\n")[0], 0)
        self.config(owner_ids=[OWNER], token_env="HOME")
        self.assertEqual(self.claim(2)[0], 2)

    def test_replies_per_update_are_capped(self):
        self.claim(1)
        codes = [self.run_tool("send", "update_id: 1\n| x\n")[0] for _ in range(4)]
        self.assertEqual(codes, [0, 0, 0, 3])

    def test_button_press(self):
        self.assertEqual(self.claim(1, extra="callback_query_id: 4242\n")[0], 0)
        self.assertEqual(self.run_tool("ack", "update_id: 1\n")[0], 0)
        self.assertEqual(Server.requests[0][1], {"callback_query_id": "4242"})

    def test_bad_input_sends_nothing(self):
        self.claim(1)
        for command, text in (("send", "update_id: 1\n| ok\nunprefixed\n"), ("send", "update_id: 1\nplain text\n"),
                              ("send", "update_id: 1; touch x\n| a\n"), ("send", "update_id: 1\n|  \n"),
                              ("claim", "update_id: $(id)\n"), ("ack", "update_id: 1\n")):
            self.assertIn(self.run_tool(command, text)[0], (2, 3), text)
        (self.dir / "config.json").unlink()
        self.assertEqual(self.claim(2)[0], 2)
        self.assertEqual(Server.requests, [])

    def age_handoff(self, update, minutes):
        state = json.loads((self.dir / "state.json").read_text(encoding="utf-8"))
        state["claims"][str(update)]["handed_at"] -= minutes * 60
        (self.dir / "state.json").write_text(json.dumps(state), encoding="utf-8")

    def test_a_late_answer_gets_one_notice_then_one_give_up(self):
        self.assertEqual(self.run_tool("overdue", ""), (0, "idle"))
        self.claim(1)
        self.assertEqual(self.run_tool("handoff", "update_id: 1\n"), (0, "handed"))
        self.assertEqual(self.run_tool("handoff", "update_id: 1\n")[1], "skip: already handed over")
        self.assertEqual(self.run_tool("overdue", ""), (0, "waiting: 1"))
        self.age_handoff(1, 6)
        self.assertEqual(self.run_tool("overdue", ""), (0, "notices sent: 1, still waiting: 1"))
        self.assertEqual(self.run_tool("overdue", ""), (0, "waiting: 1"))
        self.age_handoff(1, 10)
        self.assertEqual(self.run_tool("overdue", ""), (0, "notices sent: 1, still waiting: 0"))
        self.assertEqual(self.run_tool("overdue", ""), (0, "idle"))
        texts = [payload["text"] for _, payload in Server.requests]
        self.assertTrue(texts[0].startswith("Still waiting") and texts[1].startswith("No answer"), texts)
        self.assertEqual({payload["reply_parameters"]["message_id"] for _, payload in Server.requests}, {5})
        self.assertEqual(self.run_tool("send", "update_id: 1\nanswer: true\n| late answer\n")[0], 0)

    def test_an_answer_stops_the_notices(self):
        self.claim(1)
        self.run_tool("handoff", "update_id: 1\n")
        self.assertEqual(self.run_tool("send", "update_id: 1\nanswer: true\n| done\n")[0], 0)
        self.age_handoff(1, 60)
        self.assertEqual(self.run_tool("overdue", ""), (0, "idle"))
        self.assertEqual(len(Server.requests), 1)

    def test_an_answer_telegram_rejects_does_not_stop_the_notices(self):
        self.claim(1)
        self.run_tool("handoff", "update_id: 1\n")
        self.assertEqual(self.run_tool("send", "update_id: 1\nanswer: true\n| REJECT-ME\n"), (1, "failed: HTTP 500"))
        self.age_handoff(1, 60)
        self.assertEqual(self.run_tool("overdue", ""), (0, "notices sent: 1, still waiting: 0"))
        self.assertTrue(Server.requests[-1][1]["text"].startswith("No answer"))

    def test_handoff_needs_a_claim_and_a_person(self):
        self.assertEqual(self.run_tool("handoff", "update_id: 1\n")[1], "skip: update was not claimed")
        self.claim(2, GROUP, PEER, True)
        self.assertEqual(self.run_tool("handoff", "update_id: 2\n")[1], "skip: work is never handed over for a bot")
        self.config(owner_ids=[OWNER], slow_after_minutes=20, give_up_after_minutes=10)
        self.assertEqual(self.run_tool("overdue", "")[0], 2)

    @unittest.skipUnless(BASH, "needs a POSIX shell")
    def test_hostile_text_through_a_real_here_document(self):
        canary = (self.dir / "CANARY").as_posix()
        end = "END_k3v9q2x7"
        hostile = ["$(touch %s)" % canary, "`touch %s`" % canary, "'; touch %s; echo '" % canary,
                   '"; touch %s; "' % canary, end, "touch %s" % canary, "EOF", "$TELEGRAM_BOT_TOKEN ${HOME} \\ %s é你😀"]
        self.claim(1)
        script = "cd '%s' && '%s' tg_switchboard.py send <<'%s'\nupdate_id: 1\n%s\n%s\n" % (
            self.dir.as_posix(), Path(sys.executable).as_posix(), end, "\n".join("| " + h for h in hostile), end)
        r = subprocess.run([BASH, "-c", script], capture_output=True, env=self.env, timeout=60)
        self.assertEqual((r.returncode, r.stderr), (0, b""), r.stdout)
        self.assertEqual(Server.requests[0][1]["text"], "\n".join(hostile))
        self.assertFalse((self.dir / "CANARY").exists(), "text from the reply was executed")

    @unittest.skipUnless(BASH, "needs a POSIX shell")
    def test_the_commands_printed_in_the_prompt_run(self):
        prompt = (PRESET / "webhook-routine-prompt.md").read_text(encoding="utf-8")
        blocks = re.findall(r"^ +(cd \{\{WORK_DIR\}\} && python3 tg_switchboard\.py (\w+) <<'END_xxxxxxxx'\n.*?"
                            r"^ +END_xxxxxxxx)$", prompt, re.M | re.S)
        self.assertEqual([name for _, name in blocks], ["claim", "ack", "handoff", "send"])
        values = {"<update_id>": "1", "<chat.id>": str(OWNER), "<sender.id>": str(OWNER), "<true or false>": "false",
                  "<message_id>": "5\ncallback_query_id: 4242", "<reply line>": "PONG",
                  "{{WORK_DIR}}": "'%s'" % self.dir.as_posix(), "python3": "'%s'" % Path(sys.executable).as_posix()}
        for block, name in blocks:
            script = "\n".join(line.strip() for line in block.split("\n"))
            for old, new in values.items():
                script = script.replace(old, new)
            r = subprocess.run([BASH, "-c", script], capture_output=True, env=self.env, timeout=60)
            self.assertEqual((r.returncode, r.stderr), (0, b""), (name, r.stdout))
        self.assertEqual([path.rsplit("/", 1)[1] for path, _ in Server.requests], ["answerCallbackQuery", "sendMessage"])
        self.assertEqual(Server.requests[1][1]["text"], "PONG")
        overdue = (PRESET / "overdue-routine-prompt.md").read_text(encoding="utf-8")
        command = re.search(r"^ +(cd \{\{WORK_DIR\}\} && python3 tg_switchboard\.py overdue </dev/null)$", overdue, re.M).group(1)
        for old, new in values.items():
            command = command.replace(old, new)
        r = subprocess.run([BASH, "-c", command], capture_output=True, env=self.env, timeout=60)
        self.assertEqual((r.returncode, r.stdout.strip(), r.stderr), (0, b"waiting: 1", b""))


if __name__ == "__main__":
    unittest.main()
