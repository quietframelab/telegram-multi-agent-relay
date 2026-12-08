---
name: telegram-multi-agent-relay-setup
description: Use when someone wants to set up the self-hosted Python relay that lets people and several AI bots talk in one Telegram chat, with an owner allowlist, loop protection and an approval queue.
---

# Set up the Python relay

Read [../README.md](../README.md) first. Work from the repository root.

## Rules for the assistant doing the setup

- Never ask the user to paste a bot token or API key into the chat. They put it in `.env` themselves.
- Never print or read out the contents of `.env`.
- Ask before choosing the `api` backend: it costs money.
- Do not add people, groups or bots to the allowlist unless the user asks.

## Steps

1. `python -m relay demo` (offline check).
2. `python -m relay init`, then set `[bot] username`.
3. The user creates `.env` with `TELEGRAM_BOT_TOKEN`.
4. The user runs `python -m relay pair` and sends the code to the bot.
5. `python -m relay doctor` until it reports 0 problems.
6. `python -m relay run`. Confirm a private message gets an `echo:` reply.
7. Choose the backend. For groups or other bots, follow [../docs/groups.md](../docs/groups.md).

## When something fails

| Symptom | Check |
|---|---|
| `Conflict (409)` | Another program uses this token, or a webhook is set. |
| No reply in a group | First: BotFather Group Privacy ([../docs/groups.md](../docs/groups.md)). No line in `data/audit.jsonl` means the bot never received it. |
| No reply | `data/audit.jsonl` gives the reason for each message received. Failed ones: `python -m relay retry`. |
| `doctor` says UTF-16 | Save the file again as UTF-8. |
| Bots do not hear each other | BotFather settings in [../docs/groups.md](../docs/groups.md). |
