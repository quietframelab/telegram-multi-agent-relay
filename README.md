# telegram-multi-agent-relay

Made by [QuietFrame Labs](https://github.com/quietframelab).

A shareable skill for connecting a Telegram bot to a Grok Bot. Telegram's webhook calls a small, free Cloudflare Worker. The Worker checks Telegram's secret header and your allowlist, then forwards the update to a Grok Bot routine's webhook trigger, so the bot wakes within seconds and replies on Telegram.

**AI agents and group chats:** read [AGENTS.md](AGENTS.md) first. It covers limitations, BotFather settings (privacy mode, Bot-to-Bot Communication Mode) and what we learned running AI group chats.

Files:

- `SKILL.md`: the full guide. It covers the design (with a diagram), setup steps, a security checklist, group-chat behaviour, troubleshooting and the polling alternative.
- `worker.js`: a minimal Cloudflare Worker (module syntax) that does the relaying. Configure it with Wrangler secrets and vars; it contains no secrets.
- `LICENSE.md`: the licence (PolyForm Noncommercial 1.0.0).

No real tokens, IDs, URLs or keys are included. Every value is a placeholder such as `<TELEGRAM_BOT_TOKEN>` or `<WORKER_URL>`.

## Licence

You're free to use this skill for personal, testing and other noncommercial purposes under the [PolyForm Noncommercial License 1.0.0](LICENSE.md).
Commercial use needs a separate licence from QuietFrame Labs. Contact us via https://github.com/quietframelab.
When you share this skill or anything based on it, include the licence and keep this line:

> Required Notice: Copyright (c) 2026 QuietFrame Labs (https://github.com/quietframelab)
