# Security notes

## What protects you

1. **Allowlist by numeric id.** People are never matched by username. Messages from anyone else are not stored; the audit log keeps only their numeric ids. Exception: when an allowed sender replies to such a message, up to 200 characters of it are stored with the context and sent to the model.
2. **No tools.** The API backend sends no `tools` field. The CLI backend passes `--tools ""`, `--strict-mcp-config` and an empty `--setting-sources`, passes `--safe-mode`, hands the system prompt over in a file (never on the command line), looks for `claude` on PATH only, runs in an empty temporary folder, and does not give the child process your bot token or API key.
3. **No execution path.** The queue is a list. No code in this version runs a queued request. Only `/do` is certain to be listed; detecting other requests is best-effort. The `queue` command strips control characters and prefixes every line of sender text with `|`.
4. **Owner-only subscription use.** `backend = "cli"` is refused if a group, another person or another bot is configured.

When someone other than you adds to the queue, the relay sends you one private notice with the request number and the sender's name, not their message. Notices are limited per hour, so read the queue itself from time to time.

## What only reduces risk

- Masking of tokens, API keys, passwords and secrets written next to their label, email addresses, local paths, IP addresses. Names and passwords inside URLs and `Bearer` values are masked too. A secret with no recognisable shape or label passes, as do a password shorter than 4 characters and a bare number after "token" or "secret". Paths are masked to the end of the line.
- Keyword checks for action words (English and Traditional Chinese). Other wording and other languages will pass them.
- The prompt telling the model to treat chat text as data.

A model can still give a wrong or manipulated answer. Do not treat a bot's reply as an approval for anything.

## What is stored, in the `data` folder

- `relay.db`: pending messages (text is removed once handled; failed messages keep theirs so they can be retried, and are deleted once 7 days old, checked hourly while the relay runs), the last messages per chat for context, the approval queue (with request text), counters.
- `audit.jsonl`: one line per event, with message text after masking. The program only appends; it is not tamper-proof. Delete or rotate it yourself.

Neither is encrypted. Keep the folder out of cloud-synced locations and public repositories.

## Tokens

- Read from environment variables or from `.env` next to `config.toml`.
- The relay does not write its own tokens to the database or the log, and `doctor` never prints them.
- A secret that someone types into the chat **is** stored unmasked in `relay.db` and sent to the model.
- If a token may have leaked: `/revoke` in @BotFather, then update `.env`. Rotate API keys in your provider's console.

## Data leaving your computer

Messages to and from Telegram, and chat text plus recent context sent to the model provider you chose. Nothing is sent to the authors of this project.

These notes are about the Python relay in `relay/` only. The Worker in `worker/` has none of this; see the warning in [../worker/SKILL.md](../worker/SKILL.md).
