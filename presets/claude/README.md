# Chat bot preset for Claude Code and other Claude agents

A ready-made setup of the Python relay for a chat-only Telegram bot answered by a Claude model. Your agent does the setup; you keep the secrets.

> Not affiliated with or endorsed by Anthropic or Telegram.

| File | What it is |
|---|---|
| [skills/telegram-relay-bot/SKILL.md](skills/telegram-relay-bot/SKILL.md) | The instructions your agent follows to install, check and troubleshoot. |
| [config.example.toml](config.example.toml) | Config template. Placeholders only. |
| [prompts/chat.txt](prompts/chat.txt) | How the bot talks with people. |
| [prompts/other_bots.txt](prompts/other_bots.txt) | How it talks with other bots, including loop avoidance. |

The bot can only chat. It has no tools, and nothing sent in Telegram is executed or counts as your approval.

## Steps only you can do

1. In Telegram, open [@BotFather](https://t.me/BotFather), send `/newbot`, and note the bot's **username**. Use a new bot: one token can have only one receiver.
2. In your clone of this repository, create a file named `.env` containing `TELEGRAM_BOT_TOKEN=` followed by your token. Do this in your own editor. **Never paste a token or key into the chat with your agent.**
3. Later, send the pairing code to your bot from your own Telegram account.
4. For a group: change privacy mode or Bot-to-Bot Communication Mode in @BotFather (see [../../docs/groups.md](../../docs/groups.md)).
5. For real answers, choose `api` (you create the key and add `ANTHROPIC_API_KEY=` to `.env`; billed per use) or `cli` (your signed-in `claude` command; you only, in a private chat).

## Give it to your agent

Open your agent in the root of this repository and say:

```
Read presets/claude/skills/telegram-relay-bot/SKILL.md and set up the bot with me.
```

To keep it as a Claude Code skill, copy the folder `presets/claude/skills/telegram-relay-bot` into `.claude/skills/` in this repository.

## What has been tried

- **Tried** on Windows, in a clean copy of the repository, with a fake Telegram and a stand-in model: copying the template, pairing, `doctor`, a private message, a `/do` request, a stranger, the queue, the log command, that the chat prompt reaches the model and that the other-bots prompt loads.
- **Not tried:** a real bot or BotFather, a real API or `claude` command call, how a real model follows these prompts, an agent following the skill from start to finish, Claude Code discovering the copied skill, macOS or Linux.
