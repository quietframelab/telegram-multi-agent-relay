# Tested and not tested

"Tested" here means it was actually run, with the result shown. Everything else is under "Not tested".

Offline tests ran on Windows. One live run (Telegram, a deployed Cloudflare Worker, a real Grok Bot routine) was done on 2026-12-08. The Worker is `worker/worker.js` and the reply tool is `tools/tg_switchboard.py`, both as they are in this repository. If either changes, re-run the tests.

## Tried live (2026-12-08, one new bot, one owner, one private test group)

- The Worker was deployed with Wrangler from a Windows computer. GET got 200, a POST without the secret header got 403.
- The routine accepted the Worker's `Authorization: Bearer <key>`.
- The routine run had a shell and no file-writing tool. It ran `tg_switchboard.py` on the Grok Bot computer.
- A private message got an answer, sent as a reply to it.
- The same update posted to the Worker twice got one answer, so `state.json` was kept between runs.
- In the group with privacy mode on: `/ask@bot …` got an answer. A plain `@bot …` never reached the Worker. A message without a mention got nothing.
- In the group with privacy mode off (bot removed and added again): a plain `@bot …` got an answer. A message without a mention reached the Worker and got nothing.
- One `/start@bot` got no answer, and later one `/ask@bot` in a group was skipped: the run did not count the command as a mention. Step 3 of the prompt now says that it does.

Handing work to a second bot (same day, private chat, a second test bot in the same Grok Bot account):
- A routine run's tools were: ListSections, Read, RecallMemory, Screenshot, Shell, Skill, UpdateMemory, WakeParent, ReportOutcome, UpdateRoutine, WebSearch, WebFetch, GetDynamicTools, CallDynamicTool. None of them, dynamic tools included, could message another bot. The bot's main chat can (SendToAgent).
- With the routine delivering to no one, WakeParent notes were muted: they reached the main chat only with the owner's next message, so nothing was handed over on its own.
- In a run that called WakeParent first and then sent "passed to …", the send was cut off ("Aborted") and never reached Telegram; the task itself still went through. The prompt now sends first and calls WakeParent last.
- With the routine delivering to the bot's chat, two runs in a row went through with no help: "passed to …" after 8–10 seconds, the other bot's answer on Telegram after 27–31 seconds.
- After the two fixes below (send before WakeParent; `/ask@bot` counts as a mention), one run in the group and one in the private chat: "passed to …" after 6–7 seconds, the answer after 26–27 seconds.
Telling the owner when the other bot fails or doesn't answer (same day, private chat; for the test, "slow" and "give up" were set to 1 and 6 minutes, later 1 and 12):
- The other bot was told to report a failure: the owner got "Relay Test Worker couldn't answer this one." on Telegram straight away.
- The other bot was told not to answer: with give-up at 6 minutes, the first overdue check came after 6 minutes, so it sent "No answer from the other bot after 6 minutes, so I've stopped waiting. …" (twice, two separate tasks).
- With give-up at 12 minutes: "Still waiting for the other bot's answer (4 minutes so far). …" about 5 minutes after the task, then "No answer … after 12 minutes …" about 15 minutes after it.
- Each time, once nothing was left waiting, the overdue routine woke the main chat with "OVERDUE CHECK IDLE" and the main chat switched the routine off. Before that wake-up was added, the routine's plain report did not reach the main chat, and the routine stayed on.

Two bots on the list (same day, private chat, a third test bot added to the same Grok Bot account): one task named "worker 2", the next named "the test worker", sent 27 seconds apart. Each went to the bot it named, and each answer reached Telegram once, 32 and 30 seconds after its task. The two runs overlapped and did not mix up their answers.

- An earlier try sent a reply with another bot's token, held on the same Grok Bot computer. The tool now asks Telegram whose token it has before sending; the refusal itself has only been run in the offline tests.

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
- **`presets/grok-bot/test/test_tg_switchboard.py`** (the reply tool, against a local server on 127.0.0.1, Python 3.11, Git Bash; on Windows set `BASH_FOR_TESTS` to Git Bash's `bash.exe` or two tests are skipped): `python -m unittest discover -s presets/grok-bot/test -p "test_*.py"`. 16 tests, 16 passed:
  - Reply text with quotes, `$(…)`, backticks, quote-breaking sequences, an `EOF` line, the end word itself, `$TELEGRAM_BOT_TOKEN`, newlines and non-ASCII characters arrived byte for byte through a real bash here-document, and none of the injected commands ran.
  - The commands as printed in `webhook-routine-prompt.md` run as written.
  - Strangers, chats that aren't listed, unlisted bots and repeated updates are skipped. The reply goes to the chat that was claimed. The limits for bot senders hold.
  - A token belonging to another bot sends nothing. The token never appears in the output.
  - A handed-over task that gets no answer gets one "still waiting" notice, then one "stopped waiting" notice, and nothing more. An answer stops the notices; an answer that Telegram rejects does not. Only a claimed update from a person can be handed over.

## Not tested

- **Live:** a stranger or a second person, an edited message, a message full of shell characters, a button press, a reply to the bot's message.
- **The notices at their real defaults** (5 and 15 minutes). Live, they ran with 1/6 and 1/12. An overdue check runs every 5 minutes, so a notice comes up to 5 minutes after its time.
- **A late answer after the give-up notice.** The code still posts it; not seen live.
- **Bot senders and their loop limits** on a real Grok Bot. Bot-to-bot messaging through a live Worker is untested.
- **The `jq` commands in `LOAD-STEPS.md` steps 7 and 8.** The contributor reports running them offline; they were not re-run here. The live run set the webhook with a different script.
- **Deploying the Worker from the Grok Bot computer** with `CLOUDFLARE_API_TOKEN`.
- **Calling the routine webhook straight from Telegram returns 401.** Reported, not reproduced.
- **The app notification for approvals.** How the switchboard alerts the owner depends on your Grok Bot app.
- **Timing claims** in `../../worker/SKILL.md`: "wakes within seconds" and "fastest polling interval is 5 minutes".
- **Grok Bot's share/export bot template.** A template copies a bot's setup, but secrets don't travel with it, and routines packed in a template are reported not to be created on import. Not verified end to end for this preset. Even with a template, you must re-add every secret (`TELEGRAM_BOT_TOKEN`, `ROUTINE_WEBHOOK_URL`, `ROUTINE_KEY`, `CLOUDFLARE_API_TOKEN`), create or check the webhook routine, and use its new URL and key. That's why this preset ships as plain files.
