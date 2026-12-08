"""Outgoing mask. It reduces accidental leaks; it cannot guarantee that nothing sensitive gets through.

It prefers to mask too much: a path is masked to the end of its line, because folder names contain spaces.
"""

import ipaddress
import re

MASK = "[redacted]"
_REST = r"[^\r\n\"'<>|]*"

PATTERNS = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)"),
    re.compile(r"\d{6,}:[A-Za-z0-9_-]{30,}"),                              # Telegram bot token
    re.compile(r"\b(?:sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}"
               r"|xai-[A-Za-z0-9]{20,}|xox[abeoprs]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_-]{30,}|(?:AKIA|ASIA)[0-9A-Z]{16})"),
    re.compile(r"\beyJ[\w-]{6,}\.[\w-]{6,}\.[\w-]{6,}"),                    # JSON web token
    re.compile(r"\bhf_[A-Za-z0-9]{20,}"),
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{16,}"),
    re.compile(r"(?i)\b[a-z][a-z0-9+.-]*://[^\s/:@\"']*:[^\s/@\"']+@[^\s/\"']+"),  # user:password@host in a URL
    # "password: x" (digits too), then "AWS_SECRET_ACCESS_KEY=x", "api key is x" (a bare number is a count)
    # The lookbehind starts a try only at the beginning of a word; without it one long word takes minutes.
    re.compile(r"(?i)(?<![\w-])[\w-]*(?:password|passwd|passphrase|pwd)[\w-]*[\"']?(?:\s*[:=：]\s*|\s+is\s+)"
               r"[\"']?[^\s\"']{4,}"),
    re.compile(r"(?i)(?<![\w-])[\w-]*(?:secret|token|api[ _-]?key|access[ _-]?key)[\w-]*[\"']?"
               r"(?:\s*[:=：]\s*|\s+is\s+)[\"']?(?!\d+\b)[^\s\"']{4,}"),
    re.compile(r"(?:密碼|密码|金鑰)\s*(?:[:=：]|係|是)\s*[A-Za-z0-9!-~]{4,}"),
    re.compile(r"(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+"),               # email
    re.compile(r"(?<![A-Za-z])[A-Za-z]:[\\/]" + _REST),                     # C:\... and C:/...
    re.compile(r"(?<!\\)\\\\[\w.$-]+\\" + _REST),                           # \\server\share
    re.compile(r"(?<![\w:/.])(?:~|/(?:home|Users|root|etc|var|mnt))/" + _REST),
    re.compile(r"%[A-Za-z_][A-Za-z0-9_()]*%[\\/]" + _REST),                  # %USERPROFILE%\...
    re.compile(r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b"),
    re.compile(r"(?i)\blocalhost(?::\d+)?\b|\b[\w-]+\.[\w-]+\.ts\.net\b"),
]
IPV6 = re.compile(r"(?<![\w:])(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4}(?![\w:])")


def _ipv6(match):
    value = match.group(0)
    if len(value) < 3 or not any(c.isalnum() for c in value):
        return value
    try:
        ipaddress.IPv6Address(value)
    except ValueError:
        return value  # a time such as 12:30:45
    return MASK


class Redactor:
    def __init__(self, secrets=()):
        self.secrets = [s for s in secrets if s and len(s) >= 8]

    def __call__(self, text):
        text = text or ""
        for s in self.secrets:
            text = text.replace(s, MASK)
        for p in PATTERNS:
            text = p.sub(MASK, text)
        return IPV6.sub(_ipv6, text)

    def found(self, text):
        return self(text) != (text or "")
