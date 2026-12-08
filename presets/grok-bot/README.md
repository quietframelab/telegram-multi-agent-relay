# Telegram Switchboard: a preset for Grok Bot

A ready-to-load setup for a Grok Bot that answers a Telegram bot. It pairs with the Cloudflare Worker in this repo (`../../worker/worker.js`): Telegram calls the Worker, the Worker checks the secret header and allowlists, then forwards the update to a Grok Bot routine's webhook. The woken bot is a switchboard. Its one job is to hand work to your other bots and report back on Telegram. It is instructed never to do the work itself.

> ⚠️ These are **instructions to a bot that may be able to act**, not limits enforced by code. The Python relay's safety features do not apply here. Read [`SAFETY.md`](SAFETY.md) and the warning in [`../../worker/SKILL.md`](../../worker/SKILL.md) first.

How a task travels: Telegram → Worker → the switchboard's webhook routine, which checks the update and answers "passed to …". A routine run can't message other bots, so it wakes the switchboard's main chat with a short note. The main chat hands the task to the other bot, and when that bot answers, the main chat reports it on Telegram.

Why a Worker: a Grok Bot routine webhook is understood to accept only Bearer or HMAC auth, while Telegram authenticates with an `X-Telegram-Bot-Api-Secret-Token` header. The Worker translates one into the other. (Bearer worked in a live run; see `TESTED.md`.)

Not affiliated with or endorsed by Telegram, xAI or Cloudflare.

## Files

| File | What it is |
|---|---|
| `bot-instructions.md` | Name and description text to create the switchboard bot. |
| `webhook-routine-prompt.md` | Saved prompt for the routine with a webhook trigger. |
| `overdue-routine-prompt.md` | Saved prompt for a scheduled routine that tells the owner when another bot is slow or doesn't answer. |
| `LOAD-STEPS.md` | Step-by-step setup, with the steps only you can do marked **[YOU]**. |
| `SAFETY.md` | The safety rules built into the prompt, the Worker settings and the setup. |
| `TESTED.md` | What has and has not been tested, including the bot share/export template. |
| `tools/tg_switchboard.py` | Checks each update (who, repeats, bot limits) and sends the reply. Needs only a shell and Python 3. |
| `test/test_tg_switchboard.py` | Offline tests of the tool and of the commands in the prompt, including hostile reply text through a real shell. |
| `test/worker-local-test.mjs` | Local check of `../../worker/worker.js` with a mocked network. No accounts needed. |

All values are placeholders in `{{DOUBLE_BRACES}}`. The table in `LOAD-STEPS.md` maps each one to the names `../../worker/SKILL.md` and `../../worker/worker.js` use. Never commit real values.

Read `../../AGENTS.md` and the warning at the top of `../../worker/SKILL.md` before you deploy. They list the Worker's limits.

## Licence

Same as the rest of this repository: see [`../../LICENSE.md`](../../LICENSE.md).
