# Tested and not tested

"Tested" here means it was actually run, with the result shown. Everything else is under "Not tested".

The Worker tested is `worker/worker.js` as it is in this repository, offline, on Windows. If it changes, re-run the tests. No part of this preset has been run on a real Grok Bot.

## Tested

- **`worker/test.mjs`** (the Worker's own tests, fake values, no network), Node.js 24: `node --test worker/test.mjs`. 8 tests, 8 passed.
- **`presets/grok-bot/test/worker-local-test.mjs`** (this preset's check of `worker/worker.js` with a mocked network), Node.js 24: `node presets/grok-bot/test/worker-local-test.mjs`. 28 cases, 28 passed:
  - GET gets 200, no forward. A missing or wrong `X-Telegram-Bot-Api-Secret-Token` gets 403. A malformed body gets 200, no forward.
  - With no allowlists set, nothing is forwarded: a stranger is dropped, and so is everyone else. Setting only `ALLOWED_CHAT_IDS` still forwards nothing.
  - An owner's DM is forwarded with `Authorization: Bearer <key>`, plus `source`, `update_id` and `sender.is_bot`. A stranger's DM, or an owner in a chat that isn't listed, is dropped.
  - With no `ALLOWED_CHAT_IDS`, an owner's DM is forwarded and a group message is dropped.
  - In a group: no mention is dropped. `@MyBot` (any letter case), `/ask@mybot`, a mention in a caption, and a reply to the bot are forwarded. `@mybot2` and an email-like `foo@mybot` are not taken as mentions.
  - A bot not in `ALLOWED_USER_IDS` is dropped. A listed bot is forwarded with `is_bot: true` only when it mentions this bot.
  - The Worker still forwards an edited message if Telegram sends one (so the routine must ignore it).
  - In a group, a button press is forwarded only under this bot's own message, and never in a chat that isn't listed.
  - With `ROUTINE_KEY` missing: 200, no forward.

  None of this touches Cloudflare, Telegram or Grok Bot.
- **The reply method in `webhook-routine-prompt.md` step 7** (`presets/grok-bot/test/payload-hostile-test.sh`, run in Git Bash on Windows with curl and `python3` pointing at Python 3.11, against a local server on 127.0.0.1). The test pulls the two fixed commands out of the prompt file and swaps only the Telegram base URL. 10 checks, 10 passed:
  - Reply text with double and single quotes, `$(…)`, backticks, quote-breaking `'; … ; '` and `"; … ; "` sequences, a bare `EOF` line, `$TELEGRAM_BOT_TOKEN`, `${HOME}`, backslashes, `%s`, newlines and non-ASCII characters arrived byte for byte.
  - None of the injected `touch` commands ran.
  - `Content-Type` was `application/json`. The token appeared only in the URL path and not on stderr.
  - The reply file, target file and temp payload file were all deleted.
  - A string `chat_id` and a hostile `callback_query_id` were refused before anything was sent. A valid `answerCallbackQuery` was sent.

## Not tested

- **The `jq` commands in `LOAD-STEPS.md` steps 7 and 8.** The contributor reports running them offline; they were not re-run here.
- **The reply test and `tg_payload.py` on the Linux computer a Grok Bot uses.**
- **End to end**: Telegram → Worker → routine → reply on Telegram. Not run with this preset or with the Worker's guide.
- **Deploying the Worker to Cloudflare**, from a Grok Bot computer with `CLOUDFLARE_API_TOKEN` or from your own computer, and the one-command secret and setWebhook step in `LOAD-STEPS.md`.
- **Calling the routine webhook straight from Telegram returns 401.** Reported, not reproduced.
- **The sender key format.** The Worker defaults to `Authorization: Bearer <key>`. Routine webhooks are said to take Bearer or HMAC; the Worker can't do HMAC. Check your routine panel.
- **Whether a routine run can keep a state file between runs**, which the `update_id` dedupe and loop counters rely on. If it can't, retried updates are not caught and bot senders are ignored.
- **The bot-sender loop limits in the prompt.** The idea comes from a separate polling setup described in `../../AGENTS.md`; these prompt rules have not been run. Bot-to-bot messaging through a live Worker is untested.
- **Whether a Grok Bot routine run has a file-writing tool** that writes reply text without going through the shell. The step 7 method depends on it. If there isn't one, the prompt tells the bot not to reply.
- **The app notification for approvals.** How the switchboard alerts the owner depends on your Grok Bot app.
- **Timing claims** in `../../worker/SKILL.md`: "wakes within seconds" and "fastest polling interval is 5 minutes".
- **Grok Bot's share/export bot template.** A template copies a bot's setup, but secrets don't travel with it, and routines packed in a template are reported not to be created on import. Not verified end to end for this preset. Even with a template, you must re-add every secret (`TELEGRAM_BOT_TOKEN`, `ROUTINE_WEBHOOK_URL`, `ROUTINE_KEY`, `CLOUDFLARE_API_TOKEN`), create or check the webhook routine, and use its new URL and key. That's why this preset ships as plain files.
