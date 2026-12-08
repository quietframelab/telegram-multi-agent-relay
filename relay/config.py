"""Load and validate config.toml and secrets. Secrets are never printed or logged."""

import os
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

PLACEHOLDER_USERNAME = "your_relay_bot"
TOKEN_RE = re.compile(r"\d{6,}:[A-Za-z0-9_-]{30,}")
PACKAGE_DIR = Path(__file__).resolve().parent


class ConfigError(Exception):
    pass


@dataclass
class Config:
    path: Path
    username: str = ""
    owner_id: int = 0
    allowed_user_ids: list = field(default_factory=list)
    allowed_chat_ids: list = field(default_factory=list)
    peer_bots: list = field(default_factory=list)
    backend: str = "api"
    model: str = "claude-haiku-5-5"
    effort: str = "low"
    max_tokens: int = 2000
    context_messages: int = 30
    timeout_seconds: int = 90
    human_calls_per_hour: int = 60
    bot_replies_per_hour: int = 20
    bot_min_gap_seconds: int = 10
    max_bot_rounds: int = 4
    notify_per_hour: int = 10
    msg_notify: str = ("Request #{id} from {who} is waiting. Nothing has been done. "
                       "Review it at the computer: python -m relay queue")
    relay_enabled: bool = False
    direct_bots: list = field(default_factory=list)
    relay_per_hour: int = 12
    relay_min_gap_seconds: int = 5
    relay_max_depth: int = 3
    system_prompt_file: str = ""
    bot_prompt_file: str = ""
    data_dir: str = "data"
    msg_queued: str = "Noted as request #{id}. Nothing runs from chat: the owner has to approve it at the computer."
    msg_also_queued: str = "(Also noted as request #{id} for the owner to review at the computer.)"
    msg_failed: str = "I can't answer right now. Please try again later."
    msg_start: str = "Relay is running. Send a message, or /do <task> to leave a request for the owner."
    msg_busy: str = "Hourly reply limit reached. Try again later."

    @property
    def data_path(self):
        p = Path(self.data_dir)
        return p if p.is_absolute() else self.path.parent / p

    def human_ids(self):
        return {self.owner_id, *self.allowed_user_ids} - {0}

    def prompt(self, which):
        custom = self.system_prompt_file if which == "human" else self.bot_prompt_file
        if custom:
            p = Path(custom)
            p = p if p.is_absolute() else self.path.parent / p
        else:
            p = PACKAGE_DIR / "prompts" / ("system_en.txt" if which == "human" else "bots_en.txt")
        try:
            text = p.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError) as e:
            raise ConfigError("cannot read prompt file %s (%s)" % (p.name, type(e).__name__))
        return text.replace("{bot}", self.username).strip()


# toml section -> {toml key: Config attribute}
SCHEMA = {
    "bot": {"username": "username"},
    "access": {k: k for k in ("owner_id", "allowed_user_ids", "allowed_chat_ids", "peer_bots")},
    "chat": {k: k for k in ("backend", "model", "effort", "max_tokens", "context_messages", "timeout_seconds",
                            "system_prompt_file", "bot_prompt_file")},
    "limits": {k: k for k in ("human_calls_per_hour", "bot_replies_per_hour", "bot_min_gap_seconds", "max_bot_rounds",
                              "notify_per_hour")},
    "switchboard": {"enabled": "relay_enabled", "direct_bots": "direct_bots", "per_hour": "relay_per_hour",
                    "min_gap_seconds": "relay_min_gap_seconds", "max_depth": "relay_max_depth"},
    "storage": {"data_dir": "data_dir"},
    "messages": {"queued": "msg_queued", "also_queued": "msg_also_queued", "failed": "msg_failed",
                 "start": "msg_start", "busy": "msg_busy", "notify": "msg_notify"},
}


def read_text_checked(path):
    raw = Path(path).read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        raise ConfigError("%s is saved as UTF-16. Save it again as UTF-8." % Path(path).name)
    try:
        return raw.decode("utf-8-sig")  # tolerates the BOM that some Windows editors add
    except UnicodeDecodeError:
        raise ConfigError("%s is not UTF-8. Save it again as UTF-8." % Path(path).name)


def load(path="config.toml"):
    path = Path(path).resolve()
    if not path.exists():
        raise ConfigError("%s not found. Run: python -m relay init" % path.name)
    try:
        data = tomllib.loads(read_text_checked(path))
    except tomllib.TOMLDecodeError as e:
        raise ConfigError("%s: %s" % (path.name, e))
    cfg = Config(path=path)
    for section, values in data.items():
        if section not in SCHEMA or not isinstance(values, dict):
            raise ConfigError("unknown section [%s]" % section)
        for key, value in values.items():
            if key not in SCHEMA[section]:
                raise ConfigError("unknown key %s in [%s] (check the spelling)" % (key, section))
            attr = SCHEMA[section][key]
            want = type(getattr(cfg, attr))
            if type(value) is not want:
                raise ConfigError("[%s] %s must be %s" % (section, key, want.__name__))
            setattr(cfg, attr, value)
    return validate(cfg)


def validate(cfg):
    cfg.username = cfg.username.lstrip("@").lower()
    if not re.fullmatch(r"[a-z0-9_]{3,}", cfg.username):
        raise ConfigError("[bot] username is required (your bot's username)")
    cfg.peer_bots = [b.lstrip("@").lower() for b in cfg.peer_bots if str(b).strip()]
    cfg.direct_bots = [b.lstrip("@").lower() for b in cfg.direct_bots if str(b).strip()]
    cfg.peer_bots = [b for b in cfg.peer_bots if b != cfg.username]
    for name in ("allowed_user_ids", "allowed_chat_ids"):
        if not all(type(x) is int for x in getattr(cfg, name)):
            raise ConfigError("[access] %s must be a list of numbers" % name)
    if cfg.backend not in ("api", "cli", "echo"):
        raise ConfigError('[chat] backend must be "api", "cli" or "echo"')
    # A misspelt placeholder would otherwise only fail while answering, and silently stop the owner notice.
    for key, fields in (("queued", {"id": 1}), ("also_queued", {"id": 1}), ("notify", {"id": 1, "who": "someone"})):
        try:
            getattr(cfg, "msg_" + key).format(**fields)
        except Exception:
            raise ConfigError("[messages] %s may only use %s" % (key, " and ".join("{%s}" % f for f in fields))) from None
    # The model name ends up on a command line and in a URL.
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", cfg.model):
        raise ConfigError("[chat] model may only contain letters, digits, dot, dash and underscore")
    # A subscription login is for the owner alone. This is enforced here, not only documented.
    if cfg.backend == "cli":
        extra = [n for n, v in (("allowed_user_ids", [u for u in cfg.allowed_user_ids if u != cfg.owner_id]),
                                ("allowed_chat_ids", cfg.allowed_chat_ids), ("peer_bots", cfg.peer_bots),
                                ("switchboard", cfg.relay_enabled)) if v]
        if extra:
            raise ConfigError('backend "cli" only serves the owner in a private chat. Remove %s, '
                              'or use backend "api" with an API key.' % ", ".join(extra))
    return cfg


def load_dotenv(path):
    """Minimal .env reader. Accepts CRLF and BOM. Returns a dict and does not touch os.environ."""
    out = {}
    if not Path(path).exists():
        return out
    for line in read_text_checked(path).splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        out[key.strip()] = value.strip().strip('"').strip("'")
    return out


def secret(cfg, name):
    """Environment variable first, then the .env file next to config.toml."""
    return (os.environ.get(name) or load_dotenv(cfg.path.parent / ".env").get(name) or "").strip()
