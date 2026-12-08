#!/usr/bin/env python3
"""Checks and sends for the switchboard routine, using only a shell.

A routine run may have no file-writing tool, so everything arrives on standard input through a quoted
here-document:

    python3 tg_switchboard.py claim <<'END_k3v9q2x7'     python3 tg_switchboard.py send <<'END_k3v9q2x7'
    update_id: 1001                                      update_id: 1001
    chat_id: -42                                         | first line of the reply
    sender_id: 7                                         | second line
    sender_is_bot: false                                 END_k3v9q2x7
    message_id: 5
    END_k3v9q2x7

A quoted here-document expands nothing, and it ends only at a line equal to its end word. Header lines are
"name: number" and every reply line starts with "|", so no line of a reply can end it.

Reads config.json and writes state.json next to this file. Reads the token from the environment variable
named by "token_env" (default TELEGRAM_BOT_TOKEN) and checks with Telegram that it belongs to
"bot_username" before sending, because one computer may hold the tokens of several bots.
Prints one short line and never the token or the API address.

Handing work to another bot: "handoff" records when an update was handed over, "send" with the header
"answer: true" marks it answered, and "overdue" (run on a schedule, no input needed) tells the owner, in fixed
wording, when an answer is late and again when it gives up waiting. It prints "idle" when nothing is waiting.

Exit codes: 0 go, sent, handed or checked, 3 skip, 2 bad input or setup, 1 Telegram call failed.
"""

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
API = "https://api.telegram.org"
KEEP_CLAIMS = 200
SENDS_PER_UPDATE = 3
HEADERS = ("update_id", "chat_id", "sender_id", "sender_is_bot", "message_id", "callback_query_id", "answer")
DEFAULTS = {"bot_username": "", "token_env": "TELEGRAM_BOT_TOKEN", "owner_ids": [], "chat_ids": [], "peer_bot_ids": [],
            "max_bot_turns": 3, "max_bot_replies_per_hour": 10, "min_gap_seconds": 30,
            "slow_after_minutes": 5, "give_up_after_minutes": 15}
SLOW_TEXT = "Still waiting for the other bot's answer ({} minutes so far). I'll post it here when it comes."
GIVE_UP_TEXT = ("No answer from the other bot after {} minutes, so I've stopped waiting. If it answers later, "
                "I'll still post it. Ask again if you still need this.")


class Stop(Exception):
    def __init__(self, line, code):
        super().__init__(line)
        self.code = code


def bad(reason):
    return Stop("error: " + reason, 2)


def skip(reason):
    return Stop("skip: " + reason, 3)


def parse(raw):
    """-> (headers, reply text or None)."""
    lines = raw.replace("\r\n", "\n").split("\n")
    while lines and lines[-1] == "":
        lines.pop()
    headers, body = {}, []
    for line in lines:
        if line.startswith("|"):
            body.append(line[2:] if line.startswith("| ") else line[1:])
            continue
        if body:
            raise bad('every reply line must start with "|"')
        name, found, value = line.partition(":")
        name, value = name.strip(), value.strip()
        if not found or name not in HEADERS or name in headers:
            raise bad('expected "name: value" header lines, then reply lines starting with "|"')
        if name in ("sender_is_bot", "answer"):
            if value not in ("true", "false"):
                raise bad(name + " must be true or false")
            headers[name] = value == "true"
        elif name == "callback_query_id":
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value):
                raise bad("callback_query_id has an unexpected format")
            headers[name] = value
        else:
            if not re.fullmatch(r"-?[0-9]{1,19}", value):
                raise bad(name + " must be a whole number")
            headers[name] = int(value)
    return headers, "\n".join(body) if body else None


def need(headers, *names):
    for name in names:
        if name not in headers:
            raise bad("missing " + name)


def load_config():
    try:
        data = json.loads((HERE / "config.json").read_text(encoding="utf-8-sig"))
        cfg = dict(DEFAULTS, **data)
        for key, default in DEFAULTS.items():
            if isinstance(default, list):
                cfg[key] = [int(v) for v in cfg[key]]
            elif isinstance(default, int):
                cfg[key] = int(cfg[key])
            else:
                cfg[key] = str(cfg[key]).strip()
    except (OSError, ValueError, TypeError):
        raise bad("config.json is missing or not valid") from None
    if not 0 < cfg["slow_after_minutes"] <= cfg["give_up_after_minutes"]:
        raise bad("config.json needs 0 < slow_after_minutes <= give_up_after_minutes")
    if not cfg["owner_ids"]:
        raise bad("config.json has no owner_ids")
    cfg["bot_username"] = cfg["bot_username"].lstrip("@").lower()
    if not cfg["bot_username"]:
        raise bad("config.json has no bot_username")
    if not re.fullmatch(r"TELEGRAM_BOT_TOKEN[A-Z0-9_]*", cfg["token_env"]):
        raise bad("token_env must be a name starting with TELEGRAM_BOT_TOKEN")
    return cfg


class State:
    """state.json under a lock file, so two runs at once cannot both claim an update."""

    def __init__(self):
        self.path, self.lock = HERE / "state.json", HERE / "state.lock"

    def __enter__(self):
        deadline = time.time() + 15
        while True:
            try:
                os.close(os.open(self.lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
                break
            except FileExistsError:
                try:
                    if time.time() - self.lock.stat().st_mtime > 60:  # left behind by a run that died
                        self.lock.unlink()
                        continue
                except FileNotFoundError:
                    continue
                if time.time() > deadline:
                    raise bad("state is locked by another run") from None
                time.sleep(0.2)
        self.data = {"claims": {}, "chats": {}}
        try:
            if self.path.exists():
                loaded = json.loads(self.path.read_text(encoding="utf-8"))
                self.data = {"claims": dict(loaded["claims"]), "chats": dict(loaded["chats"])}
        except (OSError, ValueError, KeyError, TypeError):
            self.data["bots_paused_until"] = time.time() + 3600  # counters were lost
        return self.data

    def __exit__(self, kind, value, trace):
        try:
            if kind is None or issubclass(kind, Stop):
                claims = self.data["claims"]
                for old in list(claims)[:-KEEP_CLAIMS]:
                    del claims[old]
                tmp = self.path.with_suffix(".tmp")
                tmp.write_text(json.dumps(self.data), encoding="utf-8")
                os.replace(tmp, self.path)
        finally:
            self.lock.unlink(missing_ok=True)


def chat_record(state, chat_id):
    return state["chats"].setdefault(str(chat_id), {"turns": 0, "bot_replies": []})


def check_bot_limits(state, cfg, chat_id, now):
    record = chat_record(state, chat_id)
    recent = record["bot_replies"] = [t for t in record["bot_replies"] if now - t < 3600]
    if now < state.get("bots_paused_until", 0):
        raise skip("bot replies paused after the state file was lost")
    if record["turns"] >= cfg["max_bot_turns"]:
        raise skip("bot turn limit")
    if len(recent) >= cfg["max_bot_replies_per_hour"]:
        raise skip("bot hourly limit")
    if recent and now - recent[-1] < cfg["min_gap_seconds"]:
        raise skip("bot replies too close together")


def claim(headers, cfg, now):
    need(headers, "update_id", "chat_id", "sender_id", "sender_is_bot")
    chat, sender, is_bot = headers["chat_id"], headers["sender_id"], headers["sender_is_bot"]
    if sender not in cfg["peer_bot_ids" if is_bot else "owner_ids"]:
        raise skip("sender not allowed")
    # No chat list means private chats with an owner only (their chat id equals their user id).
    if chat not in (cfg["chat_ids"] or cfg["owner_ids"]):
        raise skip("chat not allowed")
    if "message_id" not in headers and "callback_query_id" not in headers:
        raise bad("missing message_id")
    with State() as state:
        key = str(headers["update_id"])
        if key in state["claims"]:
            raise skip("duplicate update")
        state["claims"][key] = {"chat_id": chat, "is_bot": is_bot, "sends": 0,
                                "message_id": headers.get("message_id"),
                                "callback_query_id": headers.get("callback_query_id")}
        if is_bot:
            check_bot_limits(state, cfg, chat, now)
        else:
            chat_record(state, chat)["turns"] = 0
    return "go"


def request(token, method, payload):
    """-> (HTTP status, parsed answer or None)."""
    base = os.environ.get("TELEGRAM_API_BASE", "")
    base = base if base.startswith("http://127.0.0.1:") else API  # the override is for local tests only
    req = urllib.request.Request("%s/bot%s/%s" % (base, token, method), data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as reply:
            try:
                return reply.status, json.loads(reply.read())
            except ValueError:
                return reply.status, None
    except urllib.error.HTTPError as e:
        raise Stop("failed: HTTP %s" % e.code, 1) from None
    except Exception as e:  # the message of a network error can contain the address, so only its type
        raise Stop("failed: %s" % type(e).__name__, 1) from None


def verified_token(cfg):
    token = os.environ.get(cfg["token_env"], "").strip()
    if not token:
        raise bad(cfg["token_env"] + " is not set")
    answer = request(token, "getMe", {})[1]
    try:
        name = answer["result"]["username"].lower()
    except (KeyError, TypeError, AttributeError):
        raise Stop("failed: Telegram did not say which bot the token is for", 1) from None
    if name != cfg["bot_username"]:
        raise bad("%s belongs to another bot, not @%s. Nothing was sent" % (cfg["token_env"], cfg["bot_username"]))
    return token


def claimed(state, headers):
    need(headers, "update_id")
    entry = state["claims"].get(str(headers["update_id"]))
    if not entry:
        raise skip("update was not claimed")
    return entry


def send(headers, text, cfg, now):
    if not text or not text.strip():
        raise bad("the reply is empty")
    if len(text) > 4096:
        raise bad("the reply is longer than 4096 characters")
    token = verified_token(cfg)
    with State() as state:
        entry = claimed(state, headers)
        if entry["sends"] >= SENDS_PER_UPDATE:
            raise skip("reply limit for this update")
        if entry["is_bot"]:
            check_bot_limits(state, cfg, entry["chat_id"], now)
            record = chat_record(state, entry["chat_id"])
            record["turns"] += 1
            record["bot_replies"].append(now)
        entry["sends"] += 1
    status = reply_to(token, entry, text)
    if headers.get("answer"):  # only once Telegram took it: a failed send must still get the overdue notices
        with State() as state:
            claimed(state, headers)["answered"] = True
    return "sent: HTTP %s" % status


def reply_to(token, entry, text):
    payload = {"chat_id": entry["chat_id"], "text": text}
    if entry["message_id"] is not None:
        payload["reply_parameters"] = {"message_id": entry["message_id"], "allow_sending_without_reply": True}
    return request(token, "sendMessage", payload)[0]


def handoff(headers, now):
    with State() as state:
        entry = claimed(state, headers)
        if entry["is_bot"]:
            raise skip("work is never handed over for a bot")
        if "handed_at" in entry:
            raise skip("already handed over")
        entry.update(handed_at=now, answered=False, notices=0)
    return "handed"


def overdue(cfg, now):
    """Sends at most two fixed notices per handed-over update: late, then giving up."""
    slow, give_up = cfg["slow_after_minutes"] * 60, cfg["give_up_after_minutes"] * 60
    due = []
    with State() as state:
        for key, entry in state["claims"].items():
            if "handed_at" not in entry or entry["answered"]:
                continue
            waited = now - entry["handed_at"]
            if entry["notices"] < 2 and waited >= give_up:
                due.append((key, 2, GIVE_UP_TEXT.format(cfg["give_up_after_minutes"])))
            elif entry["notices"] < 1 and waited >= slow:
                due.append((key, 1, SLOW_TEXT.format(int(waited // 60))))
        waiting = sum(1 for e in state["claims"].values()
                      if "handed_at" in e and not e["answered"] and e["notices"] < 2)
    if not due:
        return "idle" if not waiting else "waiting: %d" % waiting
    token = verified_token(cfg)
    sent = 0
    for key, level, text in due:
        with State() as state:
            entry = state["claims"].get(key)
            if not entry or entry["answered"] or entry["notices"] >= level:
                continue  # answered or handled by another run meanwhile
            entry["notices"] = level
        reply_to(token, entry, text)
        sent += 1
        if level == 2:
            waiting -= 1
    return "notices sent: %d, still waiting: %d" % (sent, max(waiting, 0))


def ack(headers, cfg):
    token = verified_token(cfg)
    with State() as state:
        entry = claimed(state, headers)
    if not entry["callback_query_id"]:
        raise skip("not a button press")
    return "sent: HTTP %s" % request(token, "answerCallbackQuery",
                                    {"callback_query_id": entry["callback_query_id"]})[0]


def main(argv, raw, now=None):
    now = time.time() if now is None else now
    try:
        if argv not in (["claim"], ["send"], ["ack"], ["handoff"], ["overdue"]):
            raise bad("use: tg_switchboard.py claim|send|ack|handoff|overdue")
        headers, text = parse(raw)
        cfg = load_config()
        if argv == ["claim"]:
            line = claim(headers, cfg, now)
        elif argv == ["send"]:
            line = send(headers, text, cfg, now)
        elif argv == ["handoff"]:
            line = handoff(headers, now)
        elif argv == ["overdue"]:
            line = overdue(cfg, now)
        else:
            line = ack(headers, cfg)
    except Stop as e:
        print(e)
        return e.code
    print(line)
    return 0


if __name__ == "__main__":
    try:
        stdin = sys.stdin.buffer.read().decode("utf-8")
    except UnicodeDecodeError:
        print("error: input is not UTF-8")
        sys.exit(2)
    sys.exit(main(sys.argv[1:], stdin))
