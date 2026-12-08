# Groups, other bots and the switchboard

## Add a group

Stop the relay if it is running (one token, one receiver), then:

```
python -m relay setup --group
```

It turns privacy mode off, prints a link, and saves the id of the group you pick. By hand instead: add the bot to the group, run `python -m relay pair`, send the code in the group in the form shown, and put the printed id in `allowed_chat_ids`.

Real answers in a group need `backend = "api"`. A group that Telegram upgrades to a supergroup gets a new id.

## What the bot can see

- With BotFather **Group Privacy** (`/setprivacy`) on, which is the default except for admin bots, a bot receives commands meant for it, replies to it and a few other cases, not all group chatter. With it off, or as admin, it receives all messages from people.
- Bots generally cannot see other bots' messages. Telegram's **Bot-to-Bot Communication Mode** (set with `setup --peer`, or in @BotFather) allows it in some cases. In a group, a bot can reach another with `/command@OtherBot` or a direct reply when at least one of the two has the mode on. A bot with the mode on, and either admin rights or Group Privacy off, receives all other bots' messages.
- Source: [Telegram bot features, Bot-to-Bot Communication](https://core.telegram.org/bots/features#bot-to-bot-communication). Telegram requires loop safeguards when the mode is used.

If you turn Group Privacy off, remove the bot from the group and add it again.

## Other bots

```toml
[access]
allowed_chat_ids = [-1001234567890]   # your group
peer_bots = ["first_agent_bot", "second_agent_bot"]
```

- BotFather settings only control what Telegram delivers; these rules apply on top.
- Only these bots, only in allowed groups. The first numeric id seen for a username is remembered; a different account with the same username is ignored. Both cases show as `ignored` in `audit.jsonl`.
- A peer bot gets a reply only when it addresses your bot (`/command@yourbot`, a reply, or a delivered @mention). What it says otherwise is kept as context.
- Private bot-to-bot chats are ignored.
- Its text is treated as data. Requests that look like actions go to the queue without calling the model, **as long as the bot is within the round, rate and gap limits**. Over a limit, the message is neither answered nor queued. The same applies to a person's plain-language request over the hourly limit; only `/do` is still recorded.

## Switchboard

Turn it on when two bots in your group cannot see each other, and the relay bot can see both:

```toml
[switchboard]
enabled = true
direct_bots = []
```

Give the relay bot Bot-to-Bot Communication Mode, and admin rights or Group Privacy off. When `first_agent_bot` mentions `@second_agent_bot`, the relay posts a `[relay]` message that names the second bot in a `/relay@...` command. A reply to that post is carried back.

It does not forward: bare acknowledgements, repeats, text containing something that looks like a token, email or path, anything beyond `max_depth` replies, more than `per_hour` posts, or more than `max_bot_rounds` posts with no allowed person speaking.

List in `direct_bots` any bot that already sees the others, so it does not receive everything twice.

**Not yet verified live:** switchboard forwarding has been tested only with a fake Telegram. Try it in a private test group first, and check that the target bot actually receives the forwarded post.
