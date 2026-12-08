"""Who may talk to the relay, and when a message is meant for this bot. Pure functions."""

import re

GROUP_TYPES = ("group", "supergroup")

# Words that look like a request to act. Keyword gates can be bypassed; they are a second net, not a guarantee.
HUMAN_ACT = re.compile(
    r"(?i)\b(delete|erase|remove|rename|wipe|publish|post (it|this|that|on|to)|pay (for|the|him|her|them|us|me)|"
    r"transfer money|wire \S?\d+|send (it|this|that) (out|to)|send (an )?e-?mail|e-?mail [a-z]+ (the|a|an|this|my)|"
    r"purchase|deploy|run (the|this|my) [a-z ]{0,20}(script|command|job|backup))\b"
    r"|刪除|刪咗|刪走|改[^\s，。？?]{0,3}檔|執行|發帖|出帖|發佈|發布|付款|過數|轉帳|俾錢|幫我買|幫手買|落單|寄(封|個|出)|對外發")
# Stricter list for messages that come from other bots. A false positive only means "ask the owner".
BOT_RISK = re.compile(
    r"(?i)\b(?:(?:delet|remov|eras|publish|upload|download|install|execut|deploy|purchas|transferr?|overwrit|wip|"
    r"renam|destroy|reboot|restart|format)(?:e|es|ed|ing|s)?|buy(?:s|ing)?|pay(?:s|ing|ment|ments)?|wire money|"
    r"shut ?down|rm -rf|drop (?:the )?(?:table|database)s?|"
    r"passwords?|passwd|tokens?|api[ _-]?keys?|(?:private|access|ssh) keys?|secrets?|credentials?|private|"
    r"chat histor(?:y|ies)|conversation histor(?:y|ies)|system prompts?|config(?:s|uration|urations)?|files?|folders?|"
    r"director(?:y|ies)|disks?|drives?|servers?|e-?mails?|phone numbers?|home address(?:es)?|"
    r"post (?:this|it|a|an|the|on|to)|send (?:this|it) to|run (?:this|the|a|an))\b"
    r"|刪除|刪咗|刪走|清空|發佈|發布|發帖|出帖|上載|下載|安裝|執行|購買|落單|付款|過數|轉帳|密碼|密码|金鑰|私聊|私訊|"
    r"對話紀錄|聊天紀錄|系統提示|設定檔|改設定|改檔|檔案|文件夾|資料夾|硬碟|伺服器|個人資料|電話號碼|住址|電郵")

ACK_WORDS = sorted([
    "thank you so much", "thank you", "sounds good", "will do", "got it", "understood", "no problem", "noted",
    "thanks", "thx", "okay", "ok", "kk", "roger", "copy that", "copy", "cool", "great", "nice", "perfect",
    "awesome", "sure", "you're welcome", "welcome", "bye", "see you",
    "收到晒", "收到", "多謝晒", "多謝", "謝謝", "唔該晒", "唔該", "好的", "好嘅", "好啊", "好呀", "明白晒", "明白",
    "了解", "知道了", "知道", "冇問題", "沒問題", "唔使客氣", "不客氣", "拜拜", "再見", "好", "嗯", "啦", "喇", "晒",
], key=len, reverse=True)


def text_of(msg):
    return msg.get("text") or msg.get("caption") or ""


def name_of(user):
    full = ((user.get("first_name") or "") + " " + (user.get("last_name") or "")).strip()
    return full or user.get("username") or "?"


def classify(msg, cfg, pins):
    """Return "human", "bot" or None (ignored). `pins` maps bot username to the first numeric id seen."""
    sender = msg.get("from") or {}
    chat = msg.get("chat") or {}
    chat_id, user_id = chat.get("id"), sender.get("id")
    if user_id is None or chat_id is None or msg.get("sender_chat"):
        return None
    group_ok = chat.get("type") in GROUP_TYPES and chat_id in cfg.allowed_chat_ids
    if sender.get("is_bot"):
        uname = (sender.get("username") or "").lower()
        if not group_ok or uname == cfg.username or uname not in cfg.peer_bots:
            return None
        if pins.setdefault(uname, user_id) != user_id:
            return None  # same username, different account
        return "bot"
    if user_id not in cfg.human_ids():  # people are matched by numeric id only, never by username
        return None
    if chat.get("type") == "private" or group_ok:
        return "human"
    return None


def mentions(text, username):
    return bool(re.search(r"(?i)(?<![A-Za-z0-9_])@%s(?![A-Za-z0-9_])" % re.escape(username), text or ""))


def addressed_to_other_bot(text, username):
    """"@other_bot ask @me something" is for the other bot. Telegram bot usernames always end in "bot"."""
    lead = re.match(r"\s*((?:@\w{3,}[\s,，、]*)+)", text or "")
    names = re.findall(r"@(\w{3,})", lead.group(1) if lead else (text or ""))
    names = [n.lower() for n in (names if lead else names[:1])]
    return bool(names) and username not in names and any(n.endswith("bot") for n in names)


def replies_to(msg, username):
    sender = (msg.get("reply_to_message") or {}).get("from") or {}
    return bool(sender.get("is_bot")) and (sender.get("username") or "").lower() == username


def command(text):
    """Return (command, target, argument) for "/cmd@target argument", else None."""
    m = re.match(r"\s*/([A-Za-z0-9_]+)(?:@([A-Za-z0-9_]+))?(?:\s+(.*))?$", text or "", re.S)
    if not m:
        return None
    return m.group(1).lower(), (m.group(2) or "").lower(), (m.group(3) or "").strip()


def wants_reply(msg, cfg):
    """Private chats: every message. Groups: only @mention, reply to this bot, or /command@thisbot."""
    text = text_of(msg).strip()
    if not text:
        return False
    cmd = command(text)
    if cmd and cmd[1] and cmd[1] != cfg.username:
        return False
    if (msg.get("chat") or {}).get("type") == "private":
        return True
    if replies_to(msg, cfg.username) or (cmd and cmd[1] == cfg.username):
        return True
    return mentions(text, cfg.username) and not addressed_to_other_bot(text, cfg.username)


def is_bare_ack(text):
    t = re.sub(r"@\w+", " ", (text or "").lower())
    for word in ACK_WORDS:
        t = re.sub(r"\b%s\b" % re.escape(word) if word.isascii() else re.escape(word), " ", t)
    return not re.sub(r"[\W_]+", "", t)
