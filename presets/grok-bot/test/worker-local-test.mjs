// Local test of ../../../worker/worker.js with a mocked fetch. No network, no accounts.
// Run from the repository root: node presets/grok-bot/test/worker-local-test.mjs
import { readFileSync } from "node:fs";
const source = readFileSync(new URL("../../../worker/worker.js", import.meta.url));
const w = (await import("data:text/javascript;base64," + source.toString("base64"))).default;

const BASE = { TG_SECRET: "s3cret", ROUTINE_WEBHOOK_URL: "https://routine.invalid/hook", ROUTINE_KEY: "KEY" };
const OWNER = { ALLOWED_USER_IDS: "111" };
const FULL = { ALLOWED_USER_IDS: "111", ALLOWED_CHAT_IDS: "111,-42", BOT_USERNAME: "mybot" };

let pass = 0, fail = 0;
async function run(name, { env = FULL, method = "POST", secret = "s3cret", body, expectStatus = 200, expectForward }) {
  const calls = [], waits = [];
  globalThis.fetch = async (url, init) => { calls.push({ url, init }); return new Response("", { status: 200 }); };
  const headers = { "Content-Type": "application/json" };
  if (secret !== null) headers["X-Telegram-Bot-Api-Secret-Token"] = secret;
  const req = new Request("https://worker.invalid/", { method, headers, body: method === "POST" ? (typeof body === "string" ? body : JSON.stringify(body ?? {})) : undefined });
  const res = await w.fetch(req, { ...BASE, ...env }, { waitUntil: (p) => waits.push(p) });
  await Promise.all(waits);
  let ok = res.status === expectStatus && (calls.length > 0) === expectForward;
  let extra = "";
  if (calls[0]) {
    const b = JSON.parse(calls[0].init.body);
    ok = ok && calls[0].init.headers.Authorization === "Bearer KEY" && b.source === "telegram" && "is_bot" in b.sender;
    extra = ` auth=${calls[0].init.headers.Authorization} is_bot=${b.sender.is_bot} update_id=${b.update_id}`;
  }
  console.log(`${ok ? "PASS" : "FAIL"} ${name}: status=${res.status} forwarded=${calls.length > 0}${extra}`);
  ok ? pass++ : fail++;
}

const dm = (from = 111, chat = from, extra = {}) => ({ update_id: 1, message: { message_id: 5, from: { id: from, is_bot: false }, chat: { id: chat, type: "private" }, text: "hi", ...extra } });
const grp = (text, from = { id: 111, is_bot: false }, extra = {}, chat = -42) => ({ update_id: 2, message: { message_id: 6, from, chat: { id: chat, type: "supergroup" }, text, ...extra } });
const cb = (chat = -42, author = "mybot") => ({ update_id: 4, callback_query: { id: "c", from: { id: 111 }, message: { message_id: 7, from: { id: 9, is_bot: true, username: author }, chat: { id: chat, type: "supergroup" }, text: "" } } });

await run("GET returns 200, no forward", { method: "GET", expectForward: false });
await run("no secret header -> 403", { secret: null, body: dm(), expectStatus: 403, expectForward: false });
await run("wrong secret -> 403", { secret: "nope", body: dm(), expectStatus: 403, expectForward: false });
await run("malformed body -> 200, no forward", { body: "{not json", expectForward: false });
await run("empty allowlists: stranger dropped", { env: {}, body: dm(999), expectForward: false });
await run("empty allowlists: would-be owner dropped too", { env: {}, body: dm(111), expectForward: false });
await run("only ALLOWED_CHAT_IDS set: still nothing forwarded", { env: { ALLOWED_CHAT_IDS: "111" }, body: dm(111), expectForward: false });
await run("owner DM forwarded with Bearer key", { body: dm(), expectForward: true });
await run("stranger DM dropped", { body: dm(999), expectForward: false });
await run("owner in non-listed chat dropped", { body: dm(111, 333), expectForward: false });
await run("no chat list: owner DM forwarded", { env: OWNER, body: dm(), expectForward: true });
await run("no chat list: group message dropped", { env: { ...OWNER, BOT_USERNAME: "mybot" }, body: grp("hey @mybot"), expectForward: false });
await run("group without mention dropped", { body: grp("hello all"), expectForward: false });
await run("group @mention (any case) forwarded", { body: grp("hey @MyBot do x"), expectForward: true });
await run("group /cmd@bot forwarded", { body: grp("/ask@mybot now"), expectForward: true });
await run("group @mybot2 not taken as a mention", { body: grp("hey @mybot2"), expectForward: false });
await run("group caption mention forwarded", { body: { update_id: 9, message: { message_id: 8, from: { id: 111 }, chat: { id: -42, type: "supergroup" }, caption: "pic @mybot" } }, expectForward: true });
await run("group reply-to-bot forwarded", { body: grp("yes", undefined, { reply_to_message: { from: { is_bot: true, username: "mybot" } } }), expectForward: true });
await run("email-like foo@mybot is not a mention", { body: grp("write to foo@mybot"), expectForward: false });
await run("channel post not forwarded", { body: { update_id: 11, channel_post: { message_id: 9, chat: { id: -42, type: "channel" }, text: "@mybot" } }, expectForward: false });
await run("unlisted bot dropped", { body: grp("@mybot hi", { id: 777, is_bot: true }), expectForward: false });
await run("listed bot with mention forwarded, is_bot=true", { env: { ...FULL, ALLOWED_USER_IDS: "111,777" }, body: grp("@mybot hi", { id: 777, is_bot: true }), expectForward: true });
await run("listed bot without mention dropped", { env: { ...FULL, ALLOWED_USER_IDS: "111,777" }, body: grp("hi all", { id: 777, is_bot: true }), expectForward: false });
await run("edited message still forwarded", { body: { update_id: 3, edited_message: dm().message }, expectForward: true });
await run("button press under this bot's message forwarded", { body: cb(), expectForward: true });
await run("button press under another bot's message dropped", { body: cb(-42, "otherbot"), expectForward: false });
await run("button press in non-listed chat dropped", { body: cb(-77), expectForward: false });
await (async () => { const saved = BASE.ROUTINE_KEY; BASE.ROUTINE_KEY = ""; await run("missing ROUTINE_KEY: 200, no forward", { body: dm(), expectForward: false }); BASE.ROUTINE_KEY = saved; })();

console.log(`\n${pass} passed, ${fail} failed`);
if (fail) process.exitCode = 1;
