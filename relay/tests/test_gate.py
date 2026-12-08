import unittest

from relay import gate

from .helpers import FRIEND, GROUP, ME, OTHER_GROUP, OWNER, STRANGER, RelayCase


class Access(RelayCase):
    def test_owner_private_chat_is_answered(self):
        self.assertEqual(self.say("hello"), ["sure"])

    def test_strangers_are_silent_and_their_text_is_not_stored(self):
        self.assertEqual(self.say("secret words", user=STRANGER), [])
        self.assertEqual(self.say("secret words @" + ME, user=STRANGER, chat=GROUP), [])
        self.assertEqual(self.brain.calls, [])
        self.assertNotIn("secret words", (self.cfg.data_path / "audit.jsonl").read_text(encoding="utf-8"))
        self.assertNotIn(b"secret words", (self.cfg.data_path / "relay.db").read_bytes())

    def test_username_does_not_grant_access(self):
        self.assertEqual(self.say("hi", user=STRANGER, username="owner"), [])

    def test_default_allowlist_is_owner_only(self):
        self.assertEqual(self.cfg.human_ids(), {OWNER})
        self.assertEqual(self.say("hi", user=FRIEND), [])

    def test_other_groups_are_ignored(self):
        self.assertEqual(self.say("hi @" + ME, chat=OTHER_GROUP), [])

    def test_group_needs_mention_or_reply(self):
        self.assertEqual(self.say("lunch?", chat=GROUP), [])
        self.assertEqual(self.say("hi @%s2" % ME, chat=GROUP), [])
        self.assertEqual(self.say("hi @" + ME, chat=GROUP), ["sure"])
        mine = {"message_id": 1, "text": "x", "from": {"is_bot": True, "username": ME}}
        self.assertEqual(self.say("and then?", chat=GROUP, reply_to=mine), ["sure"])
        self.assertEqual(self.say("/help@other_bot", chat=GROUP, reply_to=mine), [])

    def test_leading_mention_of_another_bot(self):
        self.assertEqual(self.say("@alpha_bot quiz @%s please" % ME, chat=GROUP), [])
        self.assertEqual(self.say("@alpha_bot @%s both of you" % ME, chat=GROUP), ["sure"])

    def test_bots_only_in_allowed_group_and_pinned(self):
        self.assertEqual(self.bot("@%s hi there" % ME, name="random_bot"), [])
        self.assertEqual(self.bot("@%s hi there" % ME, chat=OTHER_GROUP), [])
        self.assertEqual(self.bot("@%s what is 2+2?" % ME), ["sure"])
        self.assertEqual(self.bot("@%s what is 3+3?" % ME, user=999), [])  # same name, new account

    def test_edited_messages_and_duplicates(self):
        self.assertEqual(self.relay.ingest({"update_id": 500, "edited_message": {"text": "hi"}}), "skipped")
        self.say("hello")
        self.n -= 1
        self.assertEqual(self.say("hello"), [])  # same update_id delivered again


class Words(unittest.TestCase):
    def test_bare_acknowledgements(self):
        for text in ("收到，多謝！", "ok thanks!", "Got it 👍", "@alpha_bot noted"):
            self.assertTrue(gate.is_bare_ack(text), text)
        self.assertFalse(gate.is_bare_ack("ok, what time is it?"))

    def test_command(self):
        self.assertEqual(gate.command("/do@My_Bot  fix it\nplease"), ("do", "my_bot", "fix it\nplease"))
        self.assertIsNone(gate.command("hello /do"))
