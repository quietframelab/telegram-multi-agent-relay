---
name: telegram-multi-agent-relay-setup
description: Use when someone wants to set up the self-hosted Python relay that lets people and several AI bots talk in one Telegram chat, with an owner allowlist, loop protection and an approval queue.
---

# Set up the Python relay

Read [../README.md](../README.md) first. Work from the repository root.

## Rules for the assistant doing the setup

- Never ask the user to paste a bot token or API key into the chat. They put it in `.env` themselves.
- Never print or read out the contents of `.env`. `setup` and `doctor` use the token without showing it.
- Ask before choosing the `api` backend: it costs money.
- Use `--group` and `--peer` only when the user asks for a group or names a bot. They change the bot's Telegram settings and the allowlist.

## Steps

1. `python -m relay demo` (offline check).
2. `python -m relay setup`. With no token it creates `config.toml` and `.env` and stops.
3. **The user** gets a token from @BotFather (`/newbot`) and puts it in `.env`.
4. Run `python -m relay setup` again where you can read its output while it waits (up to 5 minutes), and give the user the printed link. **The user** opens it and presses Start. Open the link yourself only if the user asked you to operate their Telegram.
5. For a group: `python -m relay setup --group`, plus `--peer @name` for each other bot. **The user** opens the link and picks the group.
6. `python -m relay run`, in the user's own terminal. Confirm a private message gets an `echo:` reply.
7. Choose the backend.

`setup` ends by running `doctor`; fix what it reports. It does not create a bot, write a token, delete a webhook or start the relay.

## When something fails

| Symptom | Check |
|---|---|
| `Conflict (409)` | Another program uses this token, or a webhook is set. |
| No reply in a group | First: privacy mode ([../docs/groups.md](../docs/groups.md)). No line in `data/audit.jsonl` means the bot never received it. |
| No reply | `data/audit.jsonl` gives the reason for each message received. Failed ones: `python -m relay retry`. |
| `doctor` says UTF-16 | Save the file again as UTF-8. |
| Bots do not hear each other | Each side needs Bot-to-Bot Communication Mode (`setup --peer`) and a way to receive: [../docs/groups.md](../docs/groups.md). |
