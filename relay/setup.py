"""`python -m relay setup`: everything the Bot API allows, from a token the user has put in .env.

What is left to a person: getting the token from @BotFather, putting it in .env, and tapping a link
(which proves who the owner is, or picks the group). The token is used here but never printed.
"""

import re

from . import config as config_mod
from . import doctor, pair
from .telegram import Telegram, TelegramError

GROUPS = ("group", "supergroup")


def create_files(path, out):
    """Create config.toml and an empty .env. Existing files are never touched."""
    if not path.exists():
        path.write_bytes((config_mod.PACKAGE_DIR / "config.example.toml").read_bytes())
        out("Created %s" % path.name)
    env = path.parent / ".env"
    if not env.exists() and not config_mod.os.environ.get("TELEGRAM_BOT_TOKEN"):
        env.write_text("TELEGRAM_BOT_TOKEN=\n", encoding="utf-8", newline="\n")
        out("Created %s" % env)


def set_username(path, username):
    text = config_mod.read_text_checked(path)
    new, n = re.subn(r'(?m)^([ \t]*username[ \t]*=[ \t]*)"%s"' % config_mod.PLACEHOLDER_USERNAME,
                     lambda m: '%s"%s"' % (m.group(1), username), text)
    if n:
        path.write_text(new, encoding="utf-8", newline="")
    return bool(n)


def add_to_list(path, key, literal):
    """Add one entry to a one-line TOML list. False if the file has no such line to edit."""
    text = config_mod.read_text_checked(path)
    m = re.search(r"(?m)^([ \t]*%s[ \t]*=[ \t]*)\[([^\]\r\n]*)\]" % key, text)
    if not m:
        return False
    items = [i.strip() for i in m.group(2).split(",") if i.strip()]
    if literal not in items:
        items.append(literal)
        new = text[:m.start()] + m.group(1) + "[%s]" % ", ".join(items) + text[m.end():]
        path.write_text(new, encoding="utf-8", newline="")
    return True


def switch_on(tg, setting, label, fallback, out):
    try:
        tg.call("setMySettings", {setting: True})
    except TelegramError as e:
        out("Could not turn %s (%s). Do it in @BotFather: %s" % (label, e.code, fallback))
        return False
    out("Turned %s (setMySettings)." % label)
    return True


def tap_link(tg, cfg, parameter, chat_types, instruction, out, seconds):
    code = pair.new_code()
    out("")
    out(instruction)
    out("  https://t.me/%s?%s=%s" % (cfg.username, parameter, code))
    out("  Waiting up to %d minutes..." % (seconds // 60))
    return pair.wait_for_code(tg, code, cfg.owner_id, seconds, chat_types=chat_types)


def run(path, group=False, peers=(), keep_privacy=False, telegram=Telegram, out=print, seconds=300, lock=None):
    path = path.resolve()
    peers = [p.lstrip("@").lower() for p in peers]
    bad = [p for p in peers if not re.fullmatch(r"[a-z0-9_]{3,}", p)]
    if bad:
        raise config_mod.ConfigError("--peer needs a bot username, got %r" % bad[0])
    create_files(path, out)
    cfg = config_mod.load(path)
    if cfg.backend == "cli" and (group or peers):
        raise config_mod.ConfigError('backend "cli" only serves the owner in a private chat; '
                                     'set "echo" or "api" before adding a group or bot')
    token = config_mod.secret(cfg, "TELEGRAM_BOT_TOKEN")
    if not config_mod.TOKEN_RE.fullmatch(token):
        out("")
        out("One step for you: get a token from @BotFather (/newbot) and put it after")
        out("TELEGRAM_BOT_TOKEN= in %s" % (path.parent / ".env"))
        out("Then run this command again. Do not paste the token into a chat.")
        return 1

    held = lock(cfg) if lock else True
    if held is None:
        out("The relay is running with this data folder. Stop it first, then run setup again.")
        return 1
    try:
        tg = telegram(token)
        me = tg.call("getMe")
        name = (me.get("username") or "").lower()
        if cfg.username == config_mod.PLACEHOLDER_USERNAME:
            if not set_username(path, name):
                raise config_mod.ConfigError('set [bot] username = "%s" yourself' % name)
            out("Saved username = %s" % name)
            cfg = config_mod.load(path)
        elif cfg.username != name:
            raise config_mod.ConfigError("the token belongs to @%s but the config says @%s" % (name, cfg.username))
        if (tg.call("getWebhookInfo") or {}).get("url"):
            out("This bot has a webhook, so something else is receiving its messages. Use a new bot.")
            return 1

        # Settings come before the group link: a privacy change does not reach groups the bot is already in.
        if group and not keep_privacy and not me.get("can_read_all_group_messages"):
            if switch_on(tg, "can_read_all_group_messages", "privacy mode off",
                         "/setprivacy -> Disable", out):
                out("The bot can now receive every message in its groups. If it is already in one, "
                    "remove it and add it again.")
        if peers:
            switch_on(tg, "can_communicate_with_bots", "Bot-to-Bot Communication Mode on",
                      "bot settings -> Bot-to-Bot Communication Mode", out)

        if cfg.owner_id <= 0:
            found = tap_link(tg, cfg, "start", ("private",),
                             "Open this link in your own Telegram and press Start. It makes you the owner:",
                             out, seconds)
            if not found:
                out("Timed out. Run setup again for a new link.")
                return 1
            if not pair.set_owner(path, found[0]):
                raise config_mod.ConfigError("set [access] owner_id = %d yourself" % found[0])
            out("Saved owner_id = %d" % found[0])
            cfg = config_mod.load(path)

        if group:
            found = tap_link(tg, cfg, "startgroup", GROUPS,
                             "Open this link and choose the group (only you, the owner, can do this):",
                             out, seconds)
            if not found:
                out("Timed out. Run setup --group again for a new link.")
                return 1
            chat_id = found[1].get("id")
            if not add_to_list(path, "allowed_chat_ids", str(int(chat_id))):
                raise config_mod.ConfigError("add %s to [access] allowed_chat_ids yourself" % chat_id)
            out("Added group %s to allowed_chat_ids" % chat_id)

        for peer in peers:
            if not add_to_list(path, "peer_bots", '"%s"' % peer):
                raise config_mod.ConfigError('add "%s" to [access] peer_bots yourself' % peer)
            out("Added @%s to peer_bots" % peer)
    except TelegramError as e:
        hint = " The token was rejected: check it in .env." if e.code == 401 else \
            " Another program is using this bot: stop it, or use a new bot." if e.code == 409 else ""
        out("Telegram: %s.%s" % (e, hint))
        return 1
    finally:
        if hasattr(held, "close"):
            held.close()

    out("")
    failed = doctor.run(path, out=out)
    if not failed:
        out("Next: python -m relay run")
    return failed
