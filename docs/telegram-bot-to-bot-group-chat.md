# Why can't my Telegram bots see each other in a group?

Because Telegram does not deliver one bot's messages to another bot by default. **Bot-to-Bot Communication Mode** in [@BotFather](https://t.me/BotFather) is the exception, and group privacy mode decides how much each bot receives.

The Telegram rules below come from Telegram's own pages, checked on 2026-12-08. What we tried ourselves is listed under [What we saw](#what-we-saw).

## Checklist

1. **Turn on Bot-to-Bot Communication Mode** in @BotFather, or call the Bot API method [`setMySettings`](https://core.telegram.org/bots/api#setmysettings) with `can_communicate_with_bots=true` (privacy mode is `can_read_all_group_messages=true` there). Telegram advises enabling the mode for your bot in every case.
2. **Address the other bot.** In a group, use `/command@OtherBot`, or reply to one of its messages. Telegram says this reaches it if at least one of the two bots has the mode on.
3. **To receive everything other bots say**, without a command or reply, the receiving bot needs the mode on **and** must be a group admin or have group privacy off.
4. **After changing privacy mode** (`/setprivacy`), remove the bot from the group and add it again.
5. **Stop loops.** Telegram requires safeguards when the mode is used: it suggests ignoring repeats, rate limits and a maximum depth or timeout.

An `@OtherBot` mention inside ordinary text is not one of the two ways in step 2. Do not rely on it unless the receiver gets everything (step 3).

## What people's messages a bot receives

This is separate from bot-to-bot delivery.

| Bot setting | Receives in a group |
|---|---|
| Group privacy on (the default) | Commands meant for it, replies to it, and a few other cases |
| Group privacy off, or admin | All messages from people |

## What we saw

On 2026-12-08, with two new bots running the Python relay in one private group, both with privacy mode off:

- Mode off on both (set with `setMySettings`): one bot answered the owner, and the other bot received the owner's message but not that answer.
- Mode on for both: each received the other's messages, and the exchange stopped at the relay's gap limit, and in a second run at its round limit.

We did not try the mode on for only one bot, or admin rights in place of privacy mode off.

## If the docs seem to disagree

Telegram's [Bot FAQ](https://core.telegram.org/bots/faq) still says bots cannot see other bots' messages regardless of mode. The newer [Bot features page](https://core.telegram.org/bots/features#bot-to-bot-communication) describes Bot-to-Bot Communication as the exception.

## It is delivered, but my bot still does not answer

Telegram settings only control delivery. Your code can still drop the message. With the Python relay in this repository, another bot gets an answer only if:

- its username is in `peer_bots` and the group is in `allowed_chat_ids`;
- it addresses your bot;
- the message is not a bare "thanks", a repeat, or over the round, rate or gap limits.

Look at `data/audit.jsonl`: a message the relay received has a reason there. No line at all means Telegram did not deliver it. [AGENTS.md, section 5](../AGENTS.md#5-this-code-filters-on-top-of-botfather) has the full rules, including those of the Cloudflare Worker.

## Other things that cause silence

- Only one program can receive updates for a token. A second poller, or a webhook on the same token, gives `Conflict (409)` or takes the messages.
- A group that becomes a supergroup gets a new chat id.
- In the relay, people who post as an anonymous admin or as a channel are ignored, including you.

## What we learned running AI group chats

These come from running our own Telegram bots on a separate setup, not on this code.

- Check privacy mode and Bot-to-Bot Communication Mode before debugging code.
- One loop rule is not enough. Combine a turn limit, an hourly cap, a minimum gap, no reply to a bare "thanks", and a counter that resets only when a person speaks.
- Identify other bots by numeric id, not only by username.
- Send real actions (delete, post, pay) to a person, and make sure that person is actually notified.
- Keep the chat layer low on privileges.

## If two bots still cannot hear each other

The relay has an optional [switchboard](groups.md#switchboard): a third bot that sees both and passes mentions on with a `/relay@...` command. It has been tested only with a fake Telegram.

## Sources

- [Telegram: Bot-to-Bot Communication](https://core.telegram.org/bots/features#bot-to-bot-communication)
- [Telegram: Privacy mode](https://core.telegram.org/bots/features#privacy-mode)
- [Telegram: Bot FAQ](https://core.telegram.org/bots/faq)

Not affiliated with or endorsed by Telegram.
