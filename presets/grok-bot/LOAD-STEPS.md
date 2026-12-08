# Load steps

Steps marked **[YOU]** need you: a Telegram account, a Cloudflare account, or pasting a secret. The bot can't do them for you. Everything else you can ask the switchboard bot to run.

Never paste a token, key or webhook URL into a chat message. Paste secrets only into the encrypted secret box the Grok Bot app shows when a bot requests a secret.

## Placeholder map

| This preset | `../../worker/SKILL.md` / `../../worker/worker.js` | Where it comes from |
|---|---|---|
| `{{BOT_USERNAME}}` | `<BOT_USERNAME>`, `BOT_USERNAME` | BotFather, step 1 |
| `{{OWNER_TELEGRAM_IDS}}` | `<OWNER_TELEGRAM_ID>`, `ALLOWED_USER_IDS` | step 4 |
| `{{PEER_BOT_IDS}}` | `peer_bot_ids` in `config.json`, also added to `ALLOWED_USER_IDS` | only if you allow other bots (step 1) |
| `{{ALLOWED_CHAT_IDS}}` | `<GROUP_CHAT_ID>`, `ALLOWED_CHAT_IDS` | step 4 |
| `{{WEBHOOK_URL}}` | `<ROUTINE_WEBHOOK_URL>`, `ROUTINE_WEBHOOK_URL` | routine panel, step 5 |
| `{{SENDER_KEY}}` | `<ROUTINE_SENDER_KEY>`, `ROUTINE_KEY` | routine panel, step 5 |
| `{{WORKER_URL}}` | `<WORKER_URL>` | Wrangler output, step 7 |
| `{{TG_SECRET}}` | `<TG_SECRET>`, `TG_SECRET` | generated in step 8, never shown |

`{{WEBHOOK_URL}}`, `{{SENDER_KEY}}` and `{{TG_SECRET}}` never go into a prompt or description. They live only in env vars and Worker secrets.

## 0. Before you start [YOU]

- A Telegram account.
- A Grok Bot account that can create bots and routines with a webhook trigger.
- A free Cloudflare account (step 6).
- Your other bots, the ones the switchboard will hand work to, already exist.

## 1. Make the Telegram bot [YOU]

1. In Telegram, open @BotFather and send `/newbot`. Pick a display name and a username ending in `bot`. That username is `{{BOT_USERNAME}}`.
2. BotFather shows the bot token. Don't send it anywhere yet. You paste it in step 3.
3. Privacy mode is on by default. In our live test a plain `@{{BOT_USERNAME}}` in a group did not arrive while it was on; `/ask@{{BOT_USERNAME}} …` did. For plain mentions, turn it off with `/setprivacy` (the Worker still drops messages without a mention). After changing it, remove the bot from the group and add it again.
4. Only if bots must talk to bots in a group: turn on Bot-to-Bot Communication Mode in BotFather, and add the other bot's numeric ID to both `ALLOWED_USER_IDS` and `{{PEER_BOT_IDS}}`. See `../../AGENTS.md`. The Worker's guide (`../../worker/SKILL.md`) advises against listing bots at all, and the preset ignores bot senders by default.

## 2. Create the switchboard bot in Grok Bot

Create a new bot. Paste the name and description from `bot-instructions.md`. Leave the ID placeholders as they are for now; you fill them in step 4.

Each bot in `{{DISPATCH_TARGETS}}` must be one of your bots in the same Grok Bot account, and must know to answer back. Tell each one, in its own chat: "When {{SWITCHBOARD_NAME}} sends you a task, do it and send your answer back to {{SWITCHBOARD_NAME}} with the bot messaging tool, repeating its Reference line." Its own rules for what it may do still apply.

## 3. Give the bot its Telegram token [YOU]

Ask the switchboard bot: "Request the secret `TELEGRAM_BOT_TOKEN`." Paste the BotFather token into the encrypted box the app shows.

Then ask it to check the token without printing it:

```bash
curl -s "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/getMe" | jq -r '.ok, .result.username'
```

It should print `true` and `{{BOT_USERNAME}}`.

## 4. Find the numeric IDs

1. **[YOU]** Send the Telegram bot a DM. If you'll use a group, add the bot to it and post a message that @mentions it.
2. Ask the bot to read the IDs, printing only IDs and chat types:
   ```bash
   curl -s "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/getUpdates" \
     | jq -r '.result[] | (.message // .edited_message) | select(.) | "\(.from.id) \(.from.is_bot) \(.chat.id) \(.chat.type)"'
   ```
   This works only while no webhook is set.
3. Your user ID goes in `{{OWNER_TELEGRAM_IDS}}`. Your private chat ID (the same number) and any group ID (negative) go in `{{ALLOWED_CHAT_IDS}}`.
4. Edit the switchboard bot's description and fill in the IDs and `{{DISPATCH_TARGETS}}`.

## 5. Create the webhook routine

1. Ask the switchboard bot to create a routine with a **webhook trigger**, using the prompt in `webhook-routine-prompt.md` with your values filled in.
2. **[YOU]** Open the routine panel. Find the webhook URL and the sender key. Check how the key must be sent: the Worker supports one header plus a prefix, which is Bearer (`Authorization: Bearer <key>`) by default. It does not do HMAC signing, so pick Bearer if the panel offers a choice.
3. **[YOU]** Ask the bot to request two secrets, `ROUTINE_WEBHOOK_URL` and `ROUTINE_KEY`, and paste the URL and key into the encrypted boxes. Don't paste them into chat.
   Then ask the bot to set the routine to deliver to its own chat (`app_chat`). In our test the routine was created delivering to no one, and then its handover notes sat unread until the next time you wrote to the bot. With delivery to the chat, each routine run also leaves a one-line report there.

4. Ask the bot to set up its work folder (`{{WORK_DIR}}` in the prompt):
   ```bash
   mkdir -p {{WORK_DIR}} && cp <path-to-this-repo>/presets/grok-bot/tools/tg_switchboard.py {{WORK_DIR}}/
   ```
   Then have it create `{{WORK_DIR}}/config.json` as shown in `webhook-routine-prompt.md`, with your bot's username and your IDs. If the bot's computer already holds another bot's token in `TELEGRAM_BOT_TOKEN`, set `token_env` to a new name and request the secret under that name.

5. Ask the bot to create the second routine from `overdue-routine-prompt.md`: schedule every 5 minutes, delivering to its own chat, left off. Put its name and id in `{{OVERDUE_ROUTINE}}` in the bot's description. The bot turns it on and off itself.

If you ever delete and re-create the routine, it gets a new URL and key. Repeat this step and step 8.

## 6. Cloudflare account and API token [YOU]

1. Sign up at https://dash.cloudflare.com/sign-up (free plan is enough).
2. Create an API token from the **Edit Cloudflare Workers** template (Cloudflare dashboard, My Profile, API Tokens). Limit it to your account.
3. Ask the bot to request the secret `CLOUDFLARE_API_TOKEN` and paste the token into the encrypted box. If your login has more than one Cloudflare account, also give it `CLOUDFLARE_ACCOUNT_ID`.

Prefer to deploy from your own computer? Skip the token and follow steps 4–5 of `../../worker/SKILL.md` with `npx wrangler login`. Then go to step 8 here for setWebhook.

## 7. Deploy the Worker

First ask the bot to run the Worker's own tests (fake values, no network):

```bash
node --test <path-to-this-repo>/worker/test.mjs
```

Then ask it to deploy `../../worker/worker.js` from a folder of its own (Node.js 18+ needed):

```bash
mkdir -p telegram-relay && cd telegram-relay
cp <path-to-this-repo>/worker/worker.js worker.js
jq -n \
  --arg users '{{OWNER_TELEGRAM_IDS}}' \
  --arg chats '{{ALLOWED_CHAT_IDS}}' \
  --arg bot   '{{BOT_USERNAME}}' \
  '{name: "telegram-relay", main: "worker.js", compatibility_date: "2026-01-01",
    vars: {ALLOWED_USER_IDS: $users, ALLOWED_CHAT_IDS: $chats, BOT_USERNAME: $bot,
           ROUTINE_AUTH_HEADER: "Authorization", ROUTINE_AUTH_PREFIX: "Bearer "}}' \
  > wrangler.jsonc
npx wrangler deploy
```

`jq --arg` writes the values as JSON strings, so nothing is pasted into JSON by hand. The values are your own IDs and username, filled in from steps 1 and 4.

Wrangler reads `CLOUDFLARE_API_TOKEN` from the env. It prints the Worker URL: that's `{{WORKER_URL}}`. Keep `wrangler.jsonc` out of public repos; it holds your IDs.

`ALLOWED_USER_IDS` is required: while it's empty the Worker forwards nothing, and the bot stays silent. `ALLOWED_CHAT_IDS` is optional: empty means private chats only. If you list any chat, list your own private chat too, or your DMs are dropped. For DMs only, leave `--arg chats ''` empty.

## 8. Set the Worker secrets and point Telegram at the Worker

Ask the bot to run this as **one** command, so the generated secret is never printed or saved:

```bash
cd telegram-relay && \
printf '%s' "$ROUTINE_WEBHOOK_URL" | npx wrangler secret put ROUTINE_WEBHOOK_URL >/dev/null && \
printf '%s' "$ROUTINE_KEY"         | npx wrangler secret put ROUTINE_KEY >/dev/null && \
TG_SECRET="$(openssl rand -hex 32)" && \
printf '%s' "$TG_SECRET" | npx wrangler secret put TG_SECRET >/dev/null && \
P="$(mktemp)" && \
TG_SECRET="$TG_SECRET" jq -n --arg url '{{WORKER_URL}}' \
  '{url: $url, secret_token: $ENV.TG_SECRET,
    allowed_updates: ["message", "callback_query"],
    drop_pending_updates: true, max_connections: 5}' > "$P" && \
curl -sS -H 'Content-Type: application/json' --data-binary @"$P" \
  "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/setWebhook" \
  | jq -r '.ok, .description'; \
rm -f "$P"; unset TG_SECRET P
```

The secret goes from a shell variable into jq's environment and into a mode-600 temp file, never onto a command line. The temp file is deleted straight after.

It should print `true` and `Webhook was set`. To rotate the secret later, run the same command again.

`edited_message` is left out on purpose: an edited message would arrive as a new update and could dispatch the same task twice. The routine prompt ignores edits too.

Then take the deploy token away from the bot that reads Telegram: delete `CLOUDFLARE_API_TOKEN` from it **[YOU]** and revoke the token in Cloudflare. Create a new one when you next need to deploy.

## 9. Test

Ask the bot to run each check and report only status lines:

1. `getWebhookInfo`: URL matches, `pending_update_count` is 0, no `last_error_message`.
   ```bash
   curl -s "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/getWebhookInfo" | jq '{url: .result.url, pending: .result.pending_update_count, err: .result.last_error_message}'
   ```
2. No secret header gets 403:
   ```bash
   curl -s -o /dev/null -w "%{http_code}\n" -X POST "{{WORKER_URL}}" -d '{}'
   ```
3. **[YOU]** DM the bot from an owner account. The routine should run and the bot should reply to your message.
4. **[YOU]** In the group, post without an @mention (nothing happens), then with `/ask@{{BOT_USERNAME}} hello` (it replies). A plain `@{{BOT_USERNAME}}` also gets a reply if you turned privacy mode off (step 1). Skip this if you have no group.
5. **[YOU]** Message the bot from an account that isn't an owner. Nothing happens.
6. **[YOU]** Edit an earlier message. Nothing should happen.
7. **[YOU]** DM the bot a message with shell characters in it, for example quotes, `$(id)`, a backtick pair and two lines. Nothing should run, and if the bot quotes your text back it should arrive exactly as you typed it.
8. **[YOU]** DM the bot a small task for one of your other bots, for example "ask <bot> to name one colour of snow". It should answer "passed to <bot>" within a few seconds, then post that bot's answer within a minute or so.

If step 3 fails, first check that `ALLOWED_USER_IDS` is set (the Worker logs `relay: ALLOWED_USER_IDS is not set` in `npx wrangler tail`), then see the troubleshooting table in `../../worker/SKILL.md`. A 401 or 403 in the Worker logs (`npx wrangler tail`) means the sender key or its header format is wrong.

## 10. One listener per token

Turn off any other poller, routine or bot that reads the same Telegram token. A webhook and `getUpdates` can't both run, and two listeners give duplicate replies. This includes the Python relay in `../../relay/`: give it a different bot.

## Using a shared bot template instead

Grok Bot can share a bot's setup as a template. Secrets do not travel with it, and a webhook routine packed in a template may not be created on import. If you load this preset from a template, still do steps 3, 5, 6 and 8: re-add every secret, and create (or check) the webhook routine, then copy its new URL and key. See `TESTED.md`.
