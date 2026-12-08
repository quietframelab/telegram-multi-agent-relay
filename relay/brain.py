"""Chat backends. Every backend is text in, text out: no tools, no files, no commands."""

import json
import os
import subprocess
import tempfile
import urllib.error
import urllib.request

API_URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2026-10-21"
REFUSAL_TEXT = "I can't help with that."


class BrainError(Exception):
    def __init__(self, reason, retryable=True):
        super().__init__(reason)
        self.retryable = retryable


class ApiBrain:
    """Anthropic Messages API over HTTPS. The request never contains a "tools" field."""

    def __init__(self, key, model, effort="low", max_tokens=2000, timeout=90):
        self._key, self.model, self.effort, self.max_tokens, self.timeout = key, model, effort, max_tokens, timeout

    def request_body(self, system, prompt):
        body = {"model": self.model, "max_tokens": self.max_tokens, "system": system,
                "messages": [{"role": "user", "content": prompt}]}
        if self.effort:  # set effort = "" for models that reject it
            body["output_config"] = {"effort": self.effort}
        return body

    def answer(self, system, prompt):
        req = urllib.request.Request(
            API_URL, data=json.dumps(self.request_body(system, prompt)).encode("utf-8"),
            headers={"x-api-key": self._key, "anthropic-version": API_VERSION, "content-type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                reply = json.load(r)
        except urllib.error.HTTPError as e:
            raise BrainError("api http %s" % e.code, retryable=e.code in (408, 409, 429) or e.code >= 500) from None
        except Exception as e:
            raise BrainError("api %s" % type(e).__name__) from None
        return self.parse(reply)

    @staticmethod
    def parse(reply):
        if reply.get("stop_reason") == "refusal":
            return REFUSAL_TEXT
        text = "".join(b.get("text", "") for b in reply.get("content", []) if b.get("type") == "text").strip()
        if not text:
            raise BrainError("empty answer (stop_reason %s)" % reply.get("stop_reason"), retryable=False)
        return text


def find_claude():
    """Look on PATH only. shutil.which also searches the current folder on Windows, where anyone
    could have left a file called claude.cmd."""
    names = ("claude.exe", "claude.cmd") if os.name == "nt" else ("claude",)
    # Compare real paths: the same folder can be reached through a link (on macOS, /var is one).
    here = os.path.normcase(os.path.realpath(os.getcwd()))
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        folder = folder.strip('"')
        if not os.path.isabs(folder) or os.path.normcase(os.path.realpath(folder)) == here:
            continue
        for name in names:
            candidate = os.path.join(folder, name)
            if os.path.isfile(candidate):
                return candidate
    return None


PROMPT_FILE = "system.txt"


class CliBrain:
    """The user's own, unmodified `claude` command with all tools disabled. Owner-only personal use."""

    def __init__(self, model, timeout=90, exe=None):
        self.model, self.timeout, self.exe = model, timeout, exe or find_claude()

    def command(self):
        # No free text on the command line: a .cmd launcher on Windows hands its arguments to cmd.exe, where a
        # quote followed by & would run another program. The prompt goes in a file, the chat text on stdin.
        return [self.exe, "-p", "--model", self.model, "--tools", "", "--safe-mode", "--strict-mcp-config",
                "--setting-sources", "", "--disable-slash-commands", "--no-session-persistence",
                "--system-prompt-file", PROMPT_FILE, "--output-format", "json"]

    def answer(self, system, prompt):
        if not self.exe:
            raise BrainError("claude command not found", retryable=False)
        env = {k: v for k, v in os.environ.items() if k not in ("TELEGRAM_BOT_TOKEN", "ANTHROPIC_API_KEY")}
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            with tempfile.TemporaryDirectory(prefix="relay_cli_") as empty_dir:
                with open(os.path.join(empty_dir, PROMPT_FILE), "w", encoding="utf-8") as f:
                    f.write(system)
                r = subprocess.run(self.command(), input=prompt, capture_output=True, text=True,
                                   encoding="utf-8", errors="replace", cwd=empty_dir, env=env, timeout=self.timeout,
                                   creationflags=flags)
        except subprocess.TimeoutExpired:
            raise BrainError("cli timeout") from None
        except OSError as e:
            raise BrainError("cli %s" % type(e).__name__) from None
        try:
            data = json.loads(r.stdout)
            text = (data.get("result") or "").strip()
        except (ValueError, AttributeError):
            data, text = {}, ""
        if r.returncode != 0 or data.get("is_error") or not text:
            raise BrainError("cli exit %s" % r.returncode)
        return text


class EchoBrain:
    """No model and no cost. For trying the gates and the setup."""

    def answer(self, system, prompt):
        last = prompt.rstrip().splitlines()[-1] if prompt.strip() else ""
        return "echo: " + last[:200]
