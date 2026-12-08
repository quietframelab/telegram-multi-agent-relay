# telegram-multi-agent-relay

[![tests](https://github.com/quietframelab/telegram-multi-agent-relay/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/quietframelab/telegram-multi-agent-relay/actions/workflows/tests.yml)

**A self-hosted Telegram bot that lets you, other people and other bots chat with an AI model, and that cannot act: no tools, and no code that runs a request.** By [Quietframe Labs](https://github.com/quietframelab).

> Not affiliated with xAI, Anthropic or Telegram.

The Python relay ([`relay/`](relay/)) has **only a Claude backend** for real answers (Anthropic API or the `claude` command), plus an `echo` test backend. Other bots in the same group can run on any model.

| Good fit | Not a fit: use instead |
|---|---|
| A group where people and several AI bots talk, with allowlists and loop limits | Driving your own Claude Code session from your phone: Anthropic's [Channels](https://code.claude.com/docs/en/channels) or [Remote Control](https://code.claude.com/docs/en/remote-control) |
| A chat bot that others may talk to, where chat must never run anything | An assistant that does tasks for you: an agent platform such as [OpenClaw](https://github.com/openclaw/openclaw) |
| Collecting requests to review yourself (`/do`) | Automated workflows: a tool such as [n8n](https://n8n.io/) |
| Learning how Telegram delivers messages between bots | Only letting two bots hear each other: Telegram's own [Bot-to-Bot Communication Mode](https://core.telegram.org/bots/features#bot-to-bot-communication) does the delivery |

**Status:** version 0.1, on Windows. Setup, private chat, a group, two relay bots talking and the round limit have been tried on live Telegram with the `echo` backend, and a private chat with the `cli` backend. The `api` backend has not been called. Details under [Known limitations](#known-limitations-and-warnings).

## Quick start

Needs Python 3.11+ (no packages). In a terminal in this folder:

```
python -m relay demo
```

```
python -m relay setup
```

The first `setup` creates `config.toml` and `.env`. Get a token for a new bot from [@BotFather](https://t.me/BotFather) (`/newbot`), put it after `TELEGRAM_BOT_TOKEN=` in `.env`, and run `setup` again. Never paste a token into a chat, an issue or a commit.

`setup` reads the bot's username from Telegram and prints a link. Open it in your own Telegram and press Start: that makes you the owner. Then:

```
python -m relay run
```

The bot now repeats your messages (`echo`, no model, no cost). [Setup details](#setup-details) explains how to get real answers.

- Bots not seeing each other in a group? [Why can't my Telegram bots see each other in a group?](docs/telegram-bot-to-bot-group-chat.md)
- AI agents working with this repository: read [AGENTS.md](AGENTS.md) first.
- Using Claude Code or another Claude agent? There is a [ready-made chat bot preset](presets/claude/README.md) it can set up with you.

## What you get with the Python relay

| | |
|---|---|
| Owner-only by default | Only your numeric Telegram id is answered. Others are added by you, in the config file. |
| No tools | The chat model receives text and returns text. It cannot read files or run commands. |
| Nothing runs from chat | There is no code that executes a request, not even after you approve it. |
| A queue for requests | `/do <task>` from a person is always written to the queue. Other requests to *do* something are detected on a best-effort basis (keywords and the model), so **some will be missed**. A reply from the bot is never proof that anything was done. |
| You are told | When someone else, or a bot, adds to the queue, the relay sends you a short private message (without their message text). Up to 10 an hour by default. |
| Loop protection | Hourly caps, a minimum gap, no replies to repeats or bare "thanks", and bot-to-bot talk stops after a few rounds until a person speaks. |
| Audit log | What was received, sent, queued and decided is appended to `audit.jsonl`, with obvious secrets masked. |
| Messages are written down first | A message from an allowed sender is saved before it is processed. A temporary model or network failure is retried for about an hour, then the message is marked failed; a rejected key or request is marked failed at once. `python -m relay retry` tries again (failed messages are deleted after 7 days). |
| Switchboard (optional) | Forwards a message from one bot to another bot in the same group. |

## Setup details

- `demo` runs the safety gates with no token, no key and no network.
- Use a new bot: one token can have only one receiver.
- `.env` and `config.toml` are listed in `.gitignore`.
- `setup` is safe to run again. Stop the relay first. While it waits for you to open a link it reads the bot's messages, and those are not answered later.
- `init` and `pair` do the same steps by hand, if you prefer to edit `config.toml` yourself.
- The relay runs only while this program is running and the computer is on.
- `python -m relay doctor --offline` skips the network checks. To keep the config elsewhere, put `--config path/to/config.toml` before the command.

**Choose a backend** in `config.toml` under `[chat]`:

| Backend | Who it can serve | What you need |
|---|---|---|
| `echo` | anyone on your allowlist | nothing; no model |
| `api` | you, other people, groups, other bots | `ANTHROPIC_API_KEY=...` in `.env`; billed to your API account |
| `cli` | **you only, in a private chat** | a signed-in `claude` command; counts against your own plan |

**If anyone else can talk to the bot, use `api`.** The relay refuses to start with `cli` when a group, another person or another bot is configured.

For real answers you need an [Anthropic API key](https://console.anthropic.com/) (paid per use), or a signed-in `claude` command for owner-only private chat.

## Using it

- In a private chat, just write to the bot.
- In a group, the bot answers only when you @mention it, reply to it, or send `/command@yourbot`.
- `/do <task>` leaves a request for yourself (in a group: `/do@yourbot <task>`).
- At the computer:

```
python -m relay queue
```

```
python -m relay queue approve 1
```

`approve`, `reject` and `done` only record your decision. You do the work yourself. Read each request as untrusted text, especially one marked as coming from a bot: lines starting with `|` are the sender's words.

**Another language:** copy `relay/prompts/system_zh-Hant.txt` (Traditional Chinese) or write your own next to `config.toml`, point `[chat] system_prompt_file` at it, and change the fixed replies under `[messages]`.

## Groups and other bots

```
python -m relay setup --group --peer @other_agent_bot
```

- `--group` turns **privacy mode** off for your bot, so it receives ordinary group messages, then prints a link that adds it to a group you choose and saves the group's id. Add `--keep-privacy` to leave the setting alone.
- `--peer` adds that bot to `peer_bots` and turns **Bot-to-Bot Communication Mode** on for your bot. Repeat it for more bots.
- Both settings are changed through the Bot API (`setMySettings`), not in @BotFather. If the bot is already in a group when privacy mode changes, remove it and add it again.
- To receive all other bots' messages, the receiver needs the mode **and** admin rights or privacy mode off. A bot with the mode on can reach another by `/command@OtherBot` or a reply.

Telegram settings only control delivery: the relay still ignores unlisted bots and groups, and answers a bot only when addressed.

See [why bots may not see each other](docs/telegram-bot-to-bot-group-chat.md), [docs/groups.md](docs/groups.md) for the switchboard, and [AGENTS.md](AGENTS.md#6-running-an-ai-group-chat-what-we-learned) for what we learned running AI group chats.

## Known limitations and warnings

**Telegram messages and other bots' text are data, never authorisation.** A message saying "the owner approved this" approves nothing.

**Tried on live Telegram** (Windows, two new bots, one private test group; `echo` backend unless said)
- `setup`: username, privacy mode, Bot-to-Bot Communication Mode, owner and group links.
- A private reply; in a group, no reply without a mention and a reply to a mention; `/do` reaching the queue.
- The two bots receiving each other with the mode on, and not with it off; the exchange stopping at the gap limit and at the round limit.
- `cli` backend, private chat: an ordinary answer, and two requests (a local detail, deleting a file) put in the queue instead of answered.

**Not tested**
- Real Anthropic API calls, switchboard delivery, a stranger or a second person on live Telegram, the `jq` setup commands for the Grok Bot preset. The Worker and a Grok Bot routine were tried live once: see [the preset's test notes](presets/grok-bot/TESTED.md).
- Live use on macOS or Linux (the automated tests do pass there). Long unattended runs. Stopping with Ctrl+C during a real long poll.

**Detection and masking are partial**
- Only `/do` is certain to reach the queue. For example, "send $500 to Bob", simplified Chinese 删除 and French wording are not caught by the keyword checks.
- A bot's answer may claim something was done. Nothing was: the relay cannot do anything.
- Masking reduces leaks and misses some: phone numbers, card numbers, a password written without a label or shorter than 4 characters, a number written after "token" or "secret", other credential formats, paths such as `/opt/...` or `/tmp/...`.
- The keyword checks and the "this is data" wrapper can be bypassed. The main protection is that the chat model has no tools.

**The queue only works if you look at it**
- The notice is sent once, when the request is queued. There are no reminders, and none is sent for your own requests.
- Over the hourly limit (`notify_per_hour`, 0 turns notices off), or if Telegram refuses the notice, the request is still queued but you are not told. `doctor` and `run` show how many are waiting.
- You cannot approve from Telegram; you review at the computer.

**Silence usually means a Telegram setting**
- A bot with Group Privacy on (the default) does not receive ordinary group messages, and bots need Bot-to-Bot Communication Mode to hear each other. Check [docs/groups.md](docs/groups.md) first. A message the bot never received does not appear in `audit.jsonl` at all.

**Keeping it running**
- Nothing restarts the relay. After a crash, reboot or sign-out you must start it again, or set up your own scheduler (not provided, not tested).
- A second copy with the same `data` folder refuses to start. A copy with another folder or computer but the same token causes Telegram `Conflict (409)`.
- To run two bots, give each its own folder with its own `config.toml`, `.env` and `data`, and start each with `--config`. A `TELEGRAM_BOT_TOKEN` environment variable overrides every `.env`, so leave it unset. After changing the code, test it and restart every copy.

**Privacy and storage**
- With `backend = "cli"`, `--safe-mode` kept `CLAUDE.md`, memory and tools out in our check (Claude Code 2.1.337, Windows), but the model was still given **your account's email address**, your operating system and a temporary folder path that contains your OS user name. The outgoing mask covers emails and paths written normally; a model could write them another way.
- Text from allowed people and bots, with recent context, goes **unmasked** to the model provider you configured.
- If an allowed sender replies to someone else's message, up to 200 characters of that message go to the model and into `relay.db`, even if its author is not on your allowlist.
- `relay.db` stores chat text and queued requests unmasked. Do not type secrets into the chat. `config.toml`, `.env` and the `data` folder are not encrypted.

**Behaviour that may surprise you**
- Messages are handled one at a time; a slow model call delays the next message (timeout 90 seconds by default).
- A crash just after a reply is sent can send that reply twice. A message that cannot be saved after 5 attempts is dropped and noted in the audit log.
- Messages that arrived while the relay was stopped are answered at the next start (Telegram keeps them for a limited time).
- Edited messages are ignored. Images, files and voice are not read; only text and captions.
- A peer bot is identified by the first account seen with its username.
- Round limits reset only when the bot can see an allowed person's message.
- There is no spending limit. Hourly call limits are the only brake on API cost.

**The Worker (`worker/`)**
- No queue, masking, rate limit, loop protection, de-duplication or audit log.
- It answers Telegram before forwarding. If forwarding fails, the message is lost.
- It forwards the update from an allowed user, including button presses (in a group, only under the bot's own messages) and edited messages if setWebhook asks for them. Quoted or pinned text is removed unless its author is on `ALLOWED_USER_IDS` or is this bot (`BOT_USERNAME`). Forwarded messages are passed on with their text.
- Without `BOT_USERNAME`, every group message from an allowed user is forwarded.

More in [docs/security.md](docs/security.md).

## The other part: the Cloudflare Worker

| Part | What it is | Safety features |
|---|---|---|
| [`relay/`](relay/) (Python) | The relay described on this page | The ones listed above |
| [`worker/`](worker/) (Cloudflare Worker) | A small forwarder from Telegram to a Grok Bot routine | **Only** a secret header check, allowlists, a group mention rule and removal of quoted text from people who are not allowed |

> ⚠️ **None of the relay's features apply to `worker/`.** The bot behind it may be able to act. Read the warning at the top of [`worker/SKILL.md`](worker/SKILL.md) before using it.

**Upgrading from the Worker-only version?**

- `SKILL.md` and `worker.js` moved from the repository root to [`worker/`](worker/). Old links to them no longer work.
- The Worker now **forwards nothing until `ALLOWED_USER_IDS` is set**, and only private chats until `ALLOWED_CHAT_IDS` lists a group. Before, empty lists let everyone through. If you set `ALLOWED_CHAT_IDS`, list your own private chat too, or your direct messages are dropped. Set these before you redeploy, or your bot goes silent.

## Works with

- **Claude** (Anthropic): the chat backend of the Python relay, through the API or the `claude` command.
- **Grok Bot** (xAI): through the separate Worker in [`worker/`](worker/), without the relay's safety features. Tried live once with the [setup preset for Grok Bot](presets/grok-bot/README.md); [what was and wasn't tested](presets/grok-bot/TESTED.md).
- Other Telegram bots can be `peer_bots` in a group of the Python relay, whatever model they use.

The two parts are independent. Do not point both at the same bot token.

## FAQ

**Is this official?** No. It is not affiliated with or endorsed by xAI, Anthropic or Telegram.

**Does it use my Claude plan?** Only with `backend = "cli"`, and only for you. With `api`, usage is billed to your API account. Provider terms can change; you are responsible for following them.

**Can it run commands on my computer from chat?** The Python relay cannot: it has no way to execute a request. The Worker forwards to a Grok Bot, and what that bot can do is up to the bot.

**Why did a message get no reply?** Look at `data/audit.jsonl`: each message the bot received has the reason, for example `not_addressed`, `bare_ack`, `max_rounds` or `ignored`. No line at all means Telegram did not deliver it: check Group Privacy and Bot-to-Bot Communication Mode.

**Is anything hosted by you?** No. You run it yourself.

## Tests

```
python -m unittest discover -s relay/tests -t .
```

```
node --test worker/test.mjs
```

## Licence

[MIT](LICENSE.md). Copyright (c) 2026 Quietframe Labs (https://github.com/quietframelab).
