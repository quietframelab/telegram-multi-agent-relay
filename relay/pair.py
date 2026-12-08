"""`python -m relay pair`: learn your numeric ids by sending a one-time code to the bot."""

import re
import secrets
import time

from .config import read_text_checked
from .telegram import TelegramError

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def new_code():
    return "".join(secrets.choice(ALPHABET) for _ in range(8))


def wait_for_code(tg, code, owner_id=0, seconds=300, clock=time.time, chat_types=None):
    """Return (user_id, chat) for the first message containing the code, or None on timeout."""
    deadline, offset = clock() + seconds, 0
    while clock() < deadline:
        for update in tg.get_updates(offset, 20):
            offset = update["update_id"] + 1
            msg = update.get("message") or {}
            sender, chat = msg.get("from") or {}, msg.get("chat") or {}
            if sender.get("is_bot") or code not in (msg.get("text") or "").upper():
                continue
            if owner_id and sender.get("id") != owner_id:
                continue  # once an owner exists, only the owner can add a group
            if chat_types and chat.get("type") not in chat_types:
                continue
            tg.get_updates(offset, 0)  # confirm, so the code is not answered later
            return sender.get("id"), chat
    return None


def set_owner(path, owner_id):
    """Fill in owner_id only when it is still 0."""
    text = read_text_checked(path)
    new, n = re.subn(r"(?m)^(\s*owner_id\s*=\s*)0\b", r"\g<1>%d" % owner_id, text)
    if n:
        path.write_text(new, encoding="utf-8", newline="\n")
    return bool(n)


def run(cfg, tg, out=print):
    code = new_code()
    out("Send this code to @%s within 5 minutes." % cfg.username)
    out("  Private chat: sets you as the owner.   In a group: shows the group's chat id.")
    out("  Code: %s" % code)
    out("  (In a group, send it as: /pair@%s %s)" % (cfg.username, code))
    try:
        found = wait_for_code(tg, code, cfg.owner_id)
    except TelegramError as e:
        out("Could not read messages: %s" % e)
        return 1
    if not found:
        out("Timed out. Run the command again.")
        return 1
    user_id, chat = found
    if chat.get("type") == "private":
        if set_owner(cfg.path, user_id):
            out("Saved owner_id = %d in %s" % (user_id, cfg.path.name))
        else:
            out("Your user id is %d (owner_id was already set, so the file is unchanged)." % user_id)
    else:
        out("Group chat id: %s  -> add it to [access] allowed_chat_ids" % chat.get("id"))
        out("Your user id:  %s" % user_id)
    return 0
