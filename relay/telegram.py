"""Small Telegram Bot API client. Errors carry a status code only, never the URL (it contains the token)."""

import json
import urllib.error
import urllib.parse
import urllib.request


class TelegramError(Exception):
    def __init__(self, method, code, detail=""):
        super().__init__("%s failed: %s %s" % (method, code, detail))
        self.code = code


class Telegram:
    def __init__(self, token):
        self._token = token

    def call(self, method, params=None, timeout=20):
        data = urllib.parse.urlencode(
            {k: json.dumps(v) if isinstance(v, (dict, list, bool)) else v for k, v in (params or {}).items()}).encode()
        try:
            with urllib.request.urlopen("https://api.telegram.org/bot%s/%s" % (self._token, method), data=data,
                                        timeout=timeout) as r:
                body = json.load(r)
        except urllib.error.HTTPError as e:
            raise TelegramError(method, e.code) from None
        except Exception as e:
            raise TelegramError(method, "network", type(e).__name__) from None
        if not body.get("ok"):
            raise TelegramError(method, body.get("error_code", "not_ok"))
        return body.get("result")

    def get_updates(self, offset, wait):
        return self.call("getUpdates", {"offset": offset, "timeout": wait, "allowed_updates": ["message"]}, wait + 15)

    def send(self, chat_id, text, reply_to=None):
        params = {"chat_id": chat_id, "text": text[:3500]}
        if reply_to:
            params["reply_parameters"] = {"message_id": reply_to, "allow_sending_without_reply": True}
        return (self.call("sendMessage", params) or {}).get("message_id")

    def typing(self, chat_id):
        try:
            self.call("sendChatAction", {"chat_id": chat_id, "action": "typing"}, 10)
        except TelegramError:
            pass
