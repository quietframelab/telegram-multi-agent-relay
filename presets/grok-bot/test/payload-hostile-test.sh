#!/usr/bin/env bash
# Offline check of the reply method in webhook-routine-prompt.md step 7.
# Runs the exact shipped command (only the Telegram base URL is swapped for a local server)
# with hostile reply text, and checks the bytes arrive unchanged and nothing runs.
# Run from the repo root: bash presets/grok-bot/test/payload-hostile-test.sh   (needs bash, python3, curl)
set -u
HERE="$(cd "$(dirname "$0")/.." && pwd)"
T="$(mktemp -d)"; trap 'kill "$SRV" 2>/dev/null; rm -rf "$T"' EXIT
mkdir -p "$T/work/out" "$T/tmp" && cp "$HERE/tools/tg_payload.py" "$T/work/"
cd "$T"
pass=0; fail=0
ok()  { echo "PASS $1"; pass=$((pass+1)); }
bad() { echo "FAIL $1"; fail=$((fail+1)); }

# Local server: saves each request's path, Content-Type and raw body.
python3 - "$T" <<'PY' &
import http.server, sys, os, json
d = sys.argv[1]; n = [0]
class H(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        n[0] += 1
        open(os.path.join(d, "req%d.body" % n[0]), "wb").write(body)
        json.dump({"path": self.path, "ct": self.headers.get("Content-Type")}, open(os.path.join(d, "req%d.meta" % n[0]), "w"))
        self.send_response(200); self.end_headers(); self.wfile.write(b'{"ok":true}')
    def log_message(self, *a): pass
s = http.server.HTTPServer(("127.0.0.1", 0), H)
open(os.path.join(d, "port"), "w").write(str(s.server_port))
s.serve_forever()
PY
SRV=$!
for i in $(seq 50); do [ -s port ] && break; sleep 0.1; done
PORT="$(cat port)"

# Pull the shipped commands out of the prompt, fill {{WORK_DIR}}, swap only the base URL.
cmd() { grep -F "python3 tg_payload.py $1 " "$HERE/webhook-routine-prompt.md" | sed 's/^ *//' \
        | sed "s#{{WORK_DIR}}#$T/work#; s#https://api.telegram.org/bot\${TELEGRAM_BOT_TOKEN}#http://127.0.0.1:$PORT/bot\${TELEGRAM_BOT_TOKEN}#"; }
SEND="$(cmd sendMessage)"; CB="$(cmd answerCallbackQuery)"
[ -n "$SEND" ] && [ -n "$CB" ] && ok "found both fixed commands in the prompt" || bad "fixed commands not found"

# Hostile reply text, written by a file writer (python here), not by the shell.
python3 - "$T" <<'PY'
import json, os, sys
d = sys.argv[1]
hostile = ("He said \"hi\" and 'bye'; $(touch %s/CANARY1) `touch %s/CANARY2`\n"
           "'; touch %s/CANARY3; echo '\n\"; touch %s/CANARY4; \"\nEOF\n$TELEGRAM_BOT_TOKEN ${HOME} \\n \\ \u00e9\u4f60\U0001F600 %%s %%{http_code}"
           ) % (d, d, d, d)
open(os.path.join(d, "hostile.txt"), "w", encoding="utf-8").write(hostile)
open(os.path.join(d, "work/out/reply.txt"), "w", encoding="utf-8").write(hostile)
json.dump({"chat_id": -42, "message_id": 7}, open(os.path.join(d, "work/out/target.json"), "w"))
PY

run() { env -i PATH="$PATH" TMPDIR="$T/tmp" TELEGRAM_BOT_TOKEN="FAKE-TOKEN" bash -c "$1"; }
code="$(run "$SEND" 2>"$T/err1")"
[ "$code" = "200" ] && ok "sendMessage returned 200" || bad "sendMessage code '$code'"
python3 - "$T" <<'PY' && ok "text arrived byte for byte, chat_id/message_id intact" || bad "payload mismatch"
import json, sys, os
d = sys.argv[1]
want = open(os.path.join(d, "hostile.txt"), encoding="utf-8").read()
got = json.loads(open(os.path.join(d, "req1.body"), "rb").read())
assert got["text"] == want, (got["text"], want)
assert got["chat_id"] == -42 and got["reply_parameters"]["message_id"] == 7
PY
python3 -c 'import json,sys; m=json.load(open(sys.argv[1])); assert m["ct"]=="application/json" and m["path"]=="/botFAKE-TOKEN/sendMessage"' "$T/req1.meta" \
  && ok "Content-Type application/json, token only in the URL path" || bad "headers/path"
ls "$T"/CANARY* >/dev/null 2>&1 && bad "a canary file was created (command ran)" || ok "no injected command ran"
[ ! -e work/out/reply.txt ] && [ ! -e work/out/target.json ] && [ -z "$(ls -A "$T/tmp")" ] && ok "reply, target and temp payload files deleted" || bad "files left behind"
grep -q FAKE-TOKEN "$T/err1" && bad "token appeared on stderr" || ok "token not printed"

# Validation: a non-integer chat_id must stop the send before curl.
printf '%s' 'x' > work/out/reply.txt
printf '%s' '{"chat_id": "-42; touch CANARY5", "message_id": 7}' > work/out/target.json
run "$SEND" >/dev/null 2>&1
[ ! -e "$T/req2.body" ] && ok "string chat_id refused, nothing sent" || bad "bad chat_id was sent"

# answerCallbackQuery: good id is sent, hostile id refused.
printf '%s' '{"callback_query_id": "4242"}' > work/out/target.json
code="$(run "$CB" 2>/dev/null)"
[ "$code" = "200" ] && python3 -c 'import json,sys; assert json.load(open(sys.argv[1]))=={"callback_query_id":"4242"}' "$T/req2.body" \
  && ok "answerCallbackQuery sent" || bad "answerCallbackQuery"
printf '%s' '{"callback_query_id": "1$(touch CANARY6)"}' > work/out/target.json
run "$CB" >/dev/null 2>&1
[ ! -e "$T/req3.body" ] && ! ls "$T"/CANARY* >/dev/null 2>&1 && ok "hostile callback id refused, nothing ran" || bad "hostile callback id"

echo; echo "$pass passed, $fail failed"
[ "$fail" -eq 0 ]
