"""`python -m relay doctor`: check the setup. Secrets are tested but never printed."""

import json
import subprocess
import sys
import urllib.error
import urllib.request

from . import config as config_mod
from .brain import API_VERSION, find_claude
from .store import Store
from .telegram import Telegram, TelegramError

SYNC_HINTS = ("onedrive", "google drive", "my drive", "dropbox", "icloud")


def run(path, offline=False, out=print):
    results = []

    def check(ok, label, hint="", warn=False):
        mark = "OK  " if ok else ("WARN" if warn else "FAIL")
        results.append(mark)
        out("%s  %s%s" % (mark, label, "" if ok or not hint else " -> " + hint))
        return ok

    check(sys.version_info >= (3, 11), "Python %d.%d" % sys.version_info[:2], "Python 3.11 or newer is required")
    try:
        cfg = config_mod.load(path)
        cfg.prompt("human"), cfg.prompt("bot")
        check(True, "config file loads (backend: %s)" % cfg.backend)
        token = config_mod.secret(cfg, "TELEGRAM_BOT_TOKEN")
        key = config_mod.secret(cfg, "ANTHROPIC_API_KEY")
    except config_mod.ConfigError as e:
        check(False, "config", str(e))
        return 1

    check(cfg.username != config_mod.PLACEHOLDER_USERNAME, "bot username is set",
          "set [bot] username in config.toml to your own bot's username")
    check(cfg.owner_id > 0, "owner_id is set", "run: python -m relay pair")
    has_token = check(bool(config_mod.TOKEN_RE.fullmatch(token)), "TELEGRAM_BOT_TOKEN present and well formed",
                      "set the environment variable or put it in .env next to config.toml")
    if cfg.backend == "api":
        check(bool(key), "ANTHROPIC_API_KEY present", "set it, or use backend \"cli\" (owner only) or \"echo\"")
    elif cfg.backend == "cli":
        exe = find_claude()
        if check(bool(exe), "claude command found", "install Claude Code and sign in") and not offline:
            try:
                r = subprocess.run([exe, "auth", "status"], capture_output=True, timeout=30)
                check(r.returncode == 0, "claude is signed in", "run `claude` and sign in")
            except (OSError, subprocess.TimeoutExpired):
                check(False, "claude sign-in could not be checked", warn=True)
    else:
        check(False, 'backend "echo" only repeats messages', "switch to \"api\" or \"cli\" for real answers", warn=True)

    try:
        store = Store(cfg.data_path)
        failed = store.inbox_count("failed")
        check(True, "data folder is writable")
        check(not failed, "no failed messages", "%d failed; see audit.jsonl, then: python -m relay retry" % failed, warn=True)
        waiting = len(store.queue_list())
        check(not waiting, "no requests waiting", "%d waiting: python -m relay queue" % waiting, warn=True)
    except Exception as e:
        check(False, "data folder", type(e).__name__)
    check(not any(h in str(cfg.data_path).lower() for h in SYNC_HINTS), "data folder is not in a cloud-synced folder",
          "set [storage] data_dir to a local folder", warn=True)

    if cfg.allowed_chat_ids:
        out("NOTE  groups: after changing privacy mode in @BotFather (/setprivacy), remove the bot from the group "
            "and add it again")
    if cfg.peer_bots:
        check(bool(cfg.allowed_chat_ids), "peer_bots have an allowed group",
              "allowed_chat_ids is empty, so every other bot is ignored", warn=True)
        out("NOTE  other bots: Bot-to-Bot Communication Mode cannot be read back from here. `python -m relay setup "
            "--peer @name` turns it on (or use @BotFather). To receive all their messages the bot also needs admin "
            "rights or privacy mode off. The relay answers a listed bot only when addressed. See docs/groups.md")
    if offline:
        out("      (offline: Telegram and model checks skipped)")
    else:
        if has_token:
            tg = Telegram(token)
            try:
                me = tg.call("getMe")
                check((me.get("username") or "").lower() == cfg.username, "token belongs to @%s" % cfg.username,
                      "it belongs to @%s" % me.get("username"))
                if cfg.allowed_chat_ids:
                    check(bool(me.get("can_read_all_group_messages")), "bot can read all group messages",
                          "privacy mode is on; unless the bot is a group admin it misses ordinary messages and other "
                          "bots' messages (`setup --group` turns it off, then re-add the bot)", warn=True)
                check(not (tg.call("getWebhookInfo") or {}).get("url"), "no webhook is set",
                      "long polling cannot run while a webhook is set (deleteWebhook)")
            except TelegramError as e:
                check(False, "Telegram connection", str(e))
        if cfg.backend == "api" and key:
            req = urllib.request.Request("https://api.anthropic.com/v1/models/" + cfg.model,
                                         headers={"x-api-key": key, "anthropic-version": API_VERSION})
            try:  # a model lookup is not billed
                with urllib.request.urlopen(req, timeout=20) as r:
                    json.load(r)
                check(True, "API key accepted and model %s exists" % cfg.model)
            except urllib.error.HTTPError as e:
                check(False, "API check", "HTTP %s" % e.code)
            except Exception as e:
                check(False, "API check", type(e).__name__)
    failed = results.count("FAIL")
    out("%d problem(s), %d warning(s)" % (failed, results.count("WARN")))
    return 1 if failed else 0
