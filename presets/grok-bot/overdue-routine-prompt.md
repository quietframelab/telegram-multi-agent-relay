# Overdue check routine

A second routine on the switchboard bot. It tells the owner on Telegram when a bot that was handed a task is slow or never answers. A routine run can't switch routines on or off, so the switchboard's main chat does it: it turns this routine on when it hands a task over, and off when the routine wakes it with "OVERDUE CHECK IDLE" (a plain run report does not wake the main chat; WakeParent does). So it does not run all day.

Create it with a **schedule** trigger, every 5 minutes (the shortest Grok Bot allows), delivering to the bot's own chat (`app_chat`), and leave it off. Its name and id go in `{{OVERDUE_ROUTINE}}` in `bot-instructions.md`. The wording of the notices is fixed in `tools/tg_switchboard.py`; the routine writes none of its own.

## Prompt

```
Run exactly this one command, and nothing else:
   cd {{WORK_DIR}} && python3 tg_switchboard.py overdue </dev/null
It sends any notices itself. Do not change any routine.
If the printed line is "idle" or ends with "still waiting: 0", then, as the very last thing in the run,
call WakeParent with exactly: OVERDUE CHECK IDLE
Otherwise do not call WakeParent.
Never echo the token, print the environment or show the Telegram API address.
Say nothing in this run's own output beyond the line the command printed.
```

## What the owner sees

With the defaults (`slow_after_minutes` 5, `give_up_after_minutes` 15 in `config.json`), and checks every 5 minutes:

- 5 to 10 minutes after the hand-over, if no answer yet: "Still waiting for the other bot's answer (N minutes so far). …"
- 15 to 20 minutes after, if still none: "No answer from the other bot after 15 minutes, so I've stopped waiting. …"
- An answer that comes later is still posted.

A failure the other bot reports, or a hand-over that fails, is posted straight away by the main chat; it does not wait for this check.
