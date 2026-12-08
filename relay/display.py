"""Show untrusted text in a terminal so that it cannot pretend to be part of the program's own output."""

import unicodedata

PREFIX = "      | "
WIDTH = 68


def clean(text):
    """One line, no control or invisible formatting characters (ANSI escapes, right-to-left overrides...)."""
    text = "".join(" " if c.isspace() else c for c in (text or "")
                   if c.isspace() or unicodedata.category(c)[0] != "C")
    return " ".join(text.split())


def block(text):
    """Every printed line starts with PREFIX. Lines are wrapped here, so the terminal never wraps them itself."""
    out = []
    for raw in (text or "").splitlines() or [""]:
        line, used = "", 0
        for char in clean(raw):
            width = 2 if unicodedata.east_asian_width(char) in "WF" else 1
            if used + width > WIDTH:
                out.append(PREFIX + line)
                line, used = "", 0
            line, used = line + char, used + width
        if line:
            out.append(PREFIX + line)
    return "\n".join(out or [PREFIX])


def item(i):
    who = "a BOT - untrusted" if i["source"] == "bot" else "a person on your allowlist"
    return "#%d  %s  %s  from %s\n      sender: %s\n      why: %s\n%s" % (
        i["id"], i["status"], i["created"], who, clean(i["requester"])[:50], clean(i["note"])[:60], block(i["text"]))
