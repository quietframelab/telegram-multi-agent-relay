"""Loop and cost protection. Counters live in the database, so a restart does not reset them."""

import re


def _norm(text):
    return re.sub(r"\s+", " ", (text or "").lower()).strip()


class Guard:
    def __init__(self, cfg, store, clock):
        self.cfg, self.store, self.clock = cfg, store, clock

    def _window(self, key):
        t = self.clock()
        return [x for x in self.store.get(key, []) if t - x[0] < 3600]

    def admit_human(self):
        used = self._window("used_human")
        if len(used) >= self.cfg.human_calls_per_hour:
            return False
        used.append([self.clock(), ""])
        self.store.put("used_human", used)
        return True

    def admit_notify(self):
        used = self._window("used_notify")
        if len(used) >= self.cfg.notify_per_hour:
            return False
        used.append([self.clock(), ""])
        self.store.put("used_notify", used)
        return True

    def once_per_hour(self, key):
        if self.clock() - self.store.get("told_" + key, 0) < 3600:
            return False
        self.store.put("told_" + key, self.clock())
        return True

    def admit_bot(self, chat_id, text, update_id=None):
        """Return "ok" or the reason this bot message gets no reply. A slot is taken on admission."""
        used = self._window("used_bot")
        if update_id is not None and any(x[2:] == [update_id] for x in used):
            return "ok"  # the same message, read again after a storage failure
        rounds = self.store.get("rounds_%s" % chat_id, 0)
        if len(used) >= self.cfg.bot_replies_per_hour:
            return "hourly_cap"
        if rounds >= self.cfg.max_bot_rounds:
            return "max_rounds"
        if used and self.clock() - used[-1][0] < self.cfg.bot_min_gap_seconds:
            return "too_fast"
        key = "%s|%s" % (chat_id, _norm(text))
        if any(x[1] == key for x in used):
            return "repeat"
        used.append([self.clock(), key, update_id])
        self.store.put("used_bot", used)
        self.store.put("rounds_%s" % chat_id, rounds + 1)
        return "ok"

    def human_spoke(self, chat_id):
        self.store.put("rounds_%s" % chat_id, 0)
        self.store.put("relay_rounds_%s" % chat_id, 0)

    def admit_relay(self, chat_id, text, targets):
        used = self._window("used_relay")
        rounds = self.store.get("relay_rounds_%s" % chat_id, 0)
        if rounds >= self.cfg.max_bot_rounds:
            return "max_rounds"
        if len(used) >= self.cfg.relay_per_hour:
            return "hourly_cap"
        if used and self.clock() - used[-1][0] < self.cfg.relay_min_gap_seconds:
            return "too_fast"
        key = "%s|%s|%s" % (chat_id, _norm(text), ",".join(sorted(targets)))
        if any(x[1] == key for x in used):
            return "repeat"
        used.append([self.clock(), key])
        self.store.put("used_relay", used)
        self.store.put("relay_rounds_%s" % chat_id, rounds + 1)
        return "ok"
