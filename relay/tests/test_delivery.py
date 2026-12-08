from relay.brain import BrainError
from relay.demo import message
from relay.telegram import TelegramError

from .helpers import ME, OWNER, RelayCase


class Delivery(RelayCase):
    def test_message_survives_a_stop_before_it_is_answered(self):
        self.relay.ingest(message(1, "hello", OWNER, OWNER))
        self.start()  # process ended before answering
        self.relay.process_pending()
        self.assertEqual([s[1] for s in self.tg.sent], ["sure"])

    def test_model_outage_is_retried_later(self):
        self.brain.error = BrainError("api http 529")
        self.assertEqual(self.say("hello"), [])
        self.brain.error = None
        self.clock.t += 11
        self.relay.process_pending()
        self.assertEqual([s[1] for s in self.tg.sent], ["sure"])

    def test_gives_up_and_tells_the_person(self):
        self.brain.error = BrainError("api http 401", retryable=False)
        self.assertEqual(self.say("hello"), [self.cfg.msg_failed])
        self.assertEqual(self.store.inbox_count("failed"), 1)

    def test_a_bot_never_gets_an_error_message(self):
        self.brain.error = BrainError("boom", retryable=False)
        self.assertEqual(self.bot("@%s hello there?" % ME), [])

    def test_failed_send_does_not_call_the_model_twice(self):
        real = self.tg.send

        def down(*args):
            raise TelegramError("sendMessage", "network")

        self.tg.send = down
        self.say("hello")
        self.tg.send = real
        self.clock.t += 11
        self.relay.process_pending()
        self.assertEqual(len(self.brain.calls), 1)
        self.assertEqual([s[1] for s in self.tg.sent], ["sure"])

    def test_offset_advances_and_context_is_sent(self):
        self.tg.updates = [message(7, "my cat is called Miso", OWNER, OWNER)]
        self.relay.step()
        self.assertEqual(self.store.get("offset"), 8)
        self.n = 8
        self.say("what is my cat called?")
        self.assertIn("Miso", self.brain.calls[-1][1])

    def test_quoted_message_reaches_the_model(self):
        quoted = {"message_id": 1, "text": "the draft says blue", "from": {"first_name": "Someone"}}
        self.say("fix this", reply_to=quoted)
        self.assertIn("the draft says blue", self.brain.calls[0][1])

    def test_quoted_action_words_do_not_queue(self):
        quoted = {"message_id": 1, "text": "delete everything", "from": {"first_name": "Someone"}}
        self.say("translate this", reply_to=quoted)
        self.assertEqual(self.store.queue_list(), [])

    def test_conflict_stops_the_relay(self):
        def conflict(offset, wait):
            raise TelegramError("getUpdates", 409)

        self.tg.get_updates = conflict
        said = []
        self.assertEqual(self.relay.run(log=said.append, sleep=lambda s: None), 2)
        self.assertIn("409", said[0])
