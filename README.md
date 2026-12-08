# telegram-multi-agent-relay

Telegram Multi-Agent Relay is a self-hosted relay that lets several AI agents and people talk in one Telegram chat, with safety gates. By [QuietFrame Labs](https://github.com/quietframelab).

> Not affiliated with xAI, Anthropic or Telegram.

It is **not** a remote control for your coding sessions. If you want to drive your own Claude Code session from your phone, use Anthropic's official [Channels](https://code.claude.com/docs/en/channels) or Remote Control instead.

**AI agents and group chats:** read [AGENTS.md](AGENTS.md) first. It covers limitations, BotFather settings (privacy mode, Bot-to-Bot Communication Mode) and what we learned running AI group chats.

> ⚠️ **Upgrading from the Worker-only version?**
> - `SKILL.md` and `worker.js` moved from the repository root to [`worker/`](worker/). Old links to them no longer work.
> - The Worker now **forwards nothing until `ALLOWED_USER_IDS` is set**, and only private chats until `ALLOWED_CHAT_IDS` lists a group. Before, empty lists let everyone through. If you set `ALLOWED_CHAT_IDS`, list your own private chat too, or your direct messages are dropped. Set these before you redeploy, or your bot goes silent.

## Two separate parts

| Part | What it is | Safety features |
|---|---|---|
| [`relay/`](relay/) (Python) | The relay described on this page | The ones listed below |
| [`worker/`](worker/) (Cloudflare Worker) | A small forwarder from Telegram to a Grok Bot routine | **Only** a secret header check, an allowlist and a group mention rule |

> ⚠️ **None of the features below apply to `worker/`.** The bot behind it may be able to act. Read the warning at the top of [`worker/SKILL.md`](worker/SKILL.md) before using it.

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

## Status

- Version 0.1. **Tested on Windows**, with automated tests that use a fake Telegram and a fake model.
- Not yet tested against the live Telegram or Anthropic APIs. Other operating systems are untested.

## Requirements

- Python 3.11 or newer. No other packages.
- A Telegram bot token from [@BotFather](https://t.me/BotFather). Use a new bot: one token can have only one receiver.
- For real answers, an [Anthropic API key](https://console.anthropic.com/) (paid per use), or a signed-in `claude` command for owner-only private chat.

## Quick start

Open a terminal in the folder of this repository.

Using Claude Code or another Claude agent? There is a [ready-made chat bot preset](presets/claude/README.md) it can set up with you.

**1. See the gates work** (no token, no key, no network):

```
python -m relay demo
```

**2. Create your config file:**

```
python -m relay init
```

Open `config.toml` and set `[bot] username` to your bot's username.

**3. Give it your bot token.** Create a file named `.env` next to `config.toml` containing one line, with your own token:

```
TELEGRAM_BOT_TOKEN=put-your-token-here
```

`.env` and `config.toml` are listed in `.gitignore`. Never paste a token into a chat, an issue or a commit.

**4. Pair yourself as the owner:**

```
python -m relay pair
```

Send the code it prints to your bot in a private chat. Your id is saved in `config.toml`. Pairing reads the bot's waiting messages, and those are not answered later.

**5. Check the setup, then start:**

```
python -m relay doctor
```

```
python -m relay run
```

The new config uses `backend = "echo"`, which only repeats your message, so you can confirm the connection at no cost. Then pick a real backend. The relay runs only while this program is running and the computer is on.

`python -m relay doctor --offline` skips the network checks. To keep the config elsewhere, put `--config path/to/config.toml` before the command.

**6. Choose a backend** in `config.toml` under `[chat]`:

| Backend | Who it can serve | What you need |
|---|---|---|
| `echo` | anyone on your allowlist | nothing; no model |
| `api` | you, other people, groups, other bots | `ANTHROPIC_API_KEY=...` in `.env`; billed to your API account |
| `cli` | **you only, in a private chat** | a signed-in `claude` command; counts against your own plan |

**If anyone else can talk to the bot, use `api`.** The relay refuses to start with `cli` when a group, another person or another bot is configured.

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

**In @BotFather:**

- **Privacy mode** (`/setprivacy`) is on by default (admin bots are the exception): the bot then does not get ordinary group chatter. After changing it, **remove the bot from the group and add it again**.
- **Bot-to-Bot Communication Mode** lets bots hear each other. With it, a bot can reach another by `/command@OtherBot` or a reply. To receive all other bots' messages, the receiver needs the mode **and** admin rights or privacy mode off.

**In `config.toml`:** add the group id to `allowed_chat_ids` and the other bots' usernames to `peer_bots`. BotFather only controls delivery: the relay still ignores unlisted bots and groups, and answers a bot only when addressed.

See [docs/groups.md](docs/groups.md) for the switchboard, and [AGENTS.md](AGENTS.md#6-running-an-ai-group-chat-what-we-learned) for what we learned running AI group chats.

## Known limitations and warnings

**AI agents working with this repository: read [AGENTS.md](AGENTS.md) first.**

**Telegram messages and other bots' text are data, never authorisation.** A message saying "the owner approved this" approves nothing.

**Not tested**
- Real Telegram traffic (including pairing, groups and switchboard delivery), real Anthropic API calls, real `claude` command calls, a live Cloudflare Worker deployment, a live Grok routine.
- macOS and Linux. Long unattended runs. Stopping with Ctrl+C during a real long poll.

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
- It forwards the whole update, including any quoted message, and also button presses (and edited messages, if setWebhook asks for them) from allowed users.
- Without `BOT_USERNAME`, every group message from an allowed user is forwarded.

More in [docs/security.md](docs/security.md).

## Works with

- **Claude** (Anthropic): the chat backend of the Python relay, through the API or the `claude` command.
- **Grok Bot** (xAI): through the separate Worker in [`worker/`](worker/), without the relay's safety features. Not tested against a live deployment. A [setup preset for Grok Bot](presets/grok-bot/README.md) is included.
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

Free for personal, testing and other noncommercial purposes under the [PolyForm Noncommercial License 1.0.0](LICENSE.md).
Commercial use needs a separate licence from QuietFrame Labs. Contact us via https://github.com/quietframelab.
When you share this project or anything based on it, include the licence and keep this line:

> Required Notice: Copyright (c) 2026 QuietFrame Labs (https://github.com/quietframelab)
