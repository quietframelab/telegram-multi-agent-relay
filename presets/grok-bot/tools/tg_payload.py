#!/usr/bin/env python3
# Build a Telegram Bot API JSON payload from files, never from command-line text.
#
# Usage (every argument is a fixed literal; only file contents vary):
#   python3 tg_payload.py sendMessage         <target.json> <reply.txt> <out.json>
#   python3 tg_payload.py answerCallbackQuery <target.json> -           <out.json>
#
# target.json, written with a file-writing tool (not the shell):
#   sendMessage:         {"chat_id": -42, "message_id": 7}
#   answerCallbackQuery: {"callback_query_id": "4242"}
# reply.txt: the reply text, UTF-8, written with a file-writing tool (not the shell).
#
# Exits non-zero, writing nothing, if any value fails validation.
import json, os, re, sys

def fail(msg):
    sys.stderr.write("tg_payload: " + msg + "\n")
    sys.exit(2)

if len(sys.argv) != 5:
    fail("expected: METHOD TARGET_JSON TEXT_FILE OUT_FILE")
method, target_path, text_path, out_path = sys.argv[1:]

try:
    with open(target_path, encoding="utf-8") as f:
        target = json.load(f)
except Exception:
    fail("target file is missing or not JSON")
if not isinstance(target, dict):
    fail("target must be a JSON object")

def int_field(name):
    v = target.get(name)
    if isinstance(v, bool) or not isinstance(v, int):
        fail(name + " must be an integer")
    return v

if method == "sendMessage":
    try:
        with open(text_path, encoding="utf-8") as f:
            text = f.read()
    except Exception:
        fail("text file is missing or not UTF-8")
    text = text.rstrip("\n")
    if not text.strip():
        fail("text is empty")
    if len(text) > 4096:
        fail("text is longer than 4096 characters")
    payload = {
        "chat_id": int_field("chat_id"),
        "text": text,
        "reply_parameters": {"message_id": int_field("message_id"), "allow_sending_without_reply": True},
    }
elif method == "answerCallbackQuery":
    cid = target.get("callback_query_id")
    if not isinstance(cid, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", cid):
        fail("callback_query_id has an unexpected format")
    payload = {"callback_query_id": cid}
else:
    fail("method must be sendMessage or answerCallbackQuery")

fd = os.open(out_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
with os.fdopen(fd, "w", encoding="utf-8") as f:
    json.dump(payload, f, ensure_ascii=False)
