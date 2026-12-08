"""Telegram Multi-Agent Relay: a self-hosted group switchboard with safety gates."""

import sys

if sys.version_info < (3, 11):
    raise SystemExit("Telegram Multi-Agent Relay needs Python 3.11 or newer.")

__version__ = "0.1.0"
