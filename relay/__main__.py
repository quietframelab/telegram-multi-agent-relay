"""Command line: python -m relay {setup,init,demo,pair,doctor,run,queue,retry}"""

import argparse
import shutil
import sys
from pathlib import Path

from . import config as config_mod
from . import demo, display, doctor, pair, setup
from .brain import ApiBrain, CliBrain, EchoBrain
from .redact import Redactor
from .service import Relay
from .store import Audit, Store
from .telegram import Telegram


def single_instance(data_dir):
    """Return an open lock file, or None if another relay already holds it."""
    f = open(Path(data_dir) / "relay.lock", "a+")
    try:
        if sys.platform == "win32":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


def build_brain(cfg):
    if cfg.backend == "echo":
        return EchoBrain()
    if cfg.backend == "cli":
        return CliBrain(cfg.model, cfg.timeout_seconds)
    key = config_mod.secret(cfg, "ANTHROPIC_API_KEY")
    if not key:
        raise config_mod.ConfigError("ANTHROPIC_API_KEY is not set")
    return ApiBrain(key, cfg.model, cfg.effort, cfg.max_tokens, cfg.timeout_seconds)


def need_token(cfg):
    token = config_mod.secret(cfg, "TELEGRAM_BOT_TOKEN")
    if not config_mod.TOKEN_RE.fullmatch(token):
        raise config_mod.ConfigError("TELEGRAM_BOT_TOKEN is missing or not in the expected format")
    return token


def cmd_init(path):
    target = Path(path)
    if target.exists():
        print("%s already exists, left unchanged." % target)
        return 1
    shutil.copyfile(config_mod.PACKAGE_DIR / "config.example.toml", target)
    print("Created %s. Next: python -m relay setup" % target)
    return 0


def cmd_run(cfg):
    if cfg.username == config_mod.PLACEHOLDER_USERNAME:
        raise config_mod.ConfigError("set [bot] username to your own bot's username")
    if cfg.owner_id <= 0:
        raise config_mod.ConfigError("owner_id is not set. Run: python -m relay setup")
    token = need_token(cfg)
    redactor = Redactor([token, config_mod.secret(cfg, "ANTHROPIC_API_KEY")])
    store = Store(cfg.data_path)
    lock = single_instance(cfg.data_path)
    if lock is None:
        print("A relay is already running with this data folder.")
        return 1
    relay = Relay(cfg, store, Telegram(token), build_brain(cfg), Audit(cfg.data_path, redactor), redactor)
    print("Relay running as @%s (backend: %s). Press Ctrl+C to stop." % (cfg.username, cfg.backend))
    waiting = len(store.queue_list())
    if waiting:
        print("%d request(s) waiting for you: python -m relay queue" % waiting)
    try:
        return relay.run()
    except KeyboardInterrupt:
        print("Stopped.")
        return 0
    finally:
        lock.close()


def setup_lock(cfg):
    Store(cfg.data_path)  # makes the data folder
    return single_instance(cfg.data_path)


def cmd_queue(cfg, action, item_id, show_all):
    store = Store(cfg.data_path)
    if action == "list":
        items = store.queue_list(show_all)
        for i in items:
            print(display.item(i))
        if not items:
            print("The queue is empty.")
        return 0
    if item_id is None:
        print("Give the request number, for example: python -m relay queue %s 1" % action)
        return 1
    item = store.queue_get(item_id)
    if not item:
        print("No request #%d." % item_id)
        return 1
    status = {"approve": "approved", "reject": "rejected", "done": "done"}[action]
    if item["status"] in ("rejected", "done"):
        print("Request #%d is already %s." % (item_id, item["status"]))
        return 1
    print(display.item(item))
    store.queue_set(item_id, status)
    Audit(cfg.data_path, Redactor())("decision", item=item_id, status=status)
    print("Request #%d marked %s. Nothing is executed automatically." % (item_id, status))
    return 0


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    parser = argparse.ArgumentParser(prog="python -m relay", description="Telegram Multi-Agent Relay")
    parser.add_argument("--config", default="config.toml", help="path to config.toml (default: ./config.toml)")
    sub = parser.add_subparsers(dest="command", required=True)
    s = sub.add_parser("setup", help="set up from the token in .env: username, owner, group, bot settings")
    s.add_argument("--group", action="store_true", help="also add a group (turns privacy mode off)")
    s.add_argument("--peer", action="append", default=[], metavar="@bot",
                   help="allow another bot in the group and turn on Bot-to-Bot Communication Mode")
    s.add_argument("--keep-privacy", action="store_true", help="with --group: leave privacy mode as it is")
    sub.add_parser("init", help="create config.toml")
    sub.add_parser("demo", help="offline walk-through of the gates")
    sub.add_parser("pair", help="find your ids with a one-time code")
    sub.add_parser("doctor", help="check the setup").add_argument("--offline", action="store_true")
    sub.add_parser("run", help="start the relay")
    sub.add_parser("retry", help="try failed messages again")
    q = sub.add_parser("queue", help="review requests at the computer")
    q.add_argument("action", nargs="?", default="list", choices=["list", "approve", "reject", "done"])
    q.add_argument("id", nargs="?", type=int)
    q.add_argument("--all", action="store_true", help="include rejected and done")
    args = parser.parse_args(argv)
    try:
        if args.command == "setup":
            return setup.run(Path(args.config), args.group, args.peer, args.keep_privacy, lock=setup_lock)
        if args.command == "init":
            return cmd_init(args.config)
        if args.command == "demo":
            return demo.run()
        if args.command == "doctor":
            return doctor.run(args.config, args.offline)
        cfg = config_mod.load(args.config)
        if args.command == "retry":
            print("%d failed message(s) will be tried again by the running relay." % Store(cfg.data_path).retry_failed())
            return 0
        if args.command == "pair":
            return pair.run(cfg, Telegram(need_token(cfg)))
        if args.command == "run":
            return cmd_run(cfg)
        return cmd_queue(cfg, args.action, args.id, args.all)
    except config_mod.ConfigError as e:
        print("Config problem: %s" % e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
