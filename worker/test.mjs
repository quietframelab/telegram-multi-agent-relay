// Run with: node --test worker/test.mjs   (fake values only, no network)
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const source = readFileSync(new URL("./worker.js", import.meta.url));
const worker = (await import("data:text/javascript;base64," + source.toString("base64"))).default;

const BASE = { TG_SECRET: "s", ROUTINE_WEBHOOK_URL: "https://example.invalid/hook", ROUTINE_KEY: "k" };
const OWNER = { ALLOWED_USER_IDS: "1000" };
const GROUP = { ...OWNER, ALLOWED_CHAT_IDS: "1000,-100", BOT_USERNAME: "mybot" };

async function forwarded(env, message, secret = "s") {
  const calls = [];
  const pending = [];
  globalThis.fetch = async (url) => (calls.push(url), new Response("ok"));
  const response = await worker.fetch(
    new Request("https://example.invalid/", {
      method: "POST",
      headers: { "X-Telegram-Bot-Api-Secret-Token": secret },
      body: JSON.stringify({ update_id: 1, message }),
    }),
    { ...BASE, ...env },
    { waitUntil: (p) => pending.push(p) },
  );
  await Promise.all(pending);
  return { count: calls.length, status: response.status };
}

const dm = (from, extra = {}) => ({ text: "hi", from: { id: from }, chat: { id: from, type: "private" }, ...extra });
const grp = (from, text, chat = -100) => ({ text, from: { id: from }, chat: { id: chat, type: "supergroup" } });

test("nothing is forwarded until ALLOWED_USER_IDS is set", async () => {
  assert.equal((await forwarded({}, dm(55))).count, 0);
  assert.equal((await forwarded({ ALLOWED_CHAT_IDS: "55" }, dm(55))).count, 0);
});

test("only allowed senders, private chats unless a chat is listed", async () => {
  assert.equal((await forwarded(OWNER, dm(1000))).count, 1);
  assert.equal((await forwarded(OWNER, dm(55))).count, 0);
  assert.equal((await forwarded(OWNER, dm(71, { from: { id: 71, is_bot: true } }))).count, 0);
  assert.equal((await forwarded(OWNER, grp(1000, "hi @mybot"))).count, 0);
  assert.equal((await forwarded(GROUP, grp(1000, "hi @mybot", -999))).count, 0);
});

test("group messages need an exact mention", async () => {
  assert.equal((await forwarded(GROUP, grp(1000, "hi @mybot"))).count, 1);
  assert.equal((await forwarded(GROUP, grp(1000, "/ask@MyBot now"))).count, 1);
  assert.equal((await forwarded(GROUP, grp(1000, "hi @mybot2"))).count, 0);
  assert.equal((await forwarded(GROUP, grp(1000, "mail foo@mybot today"))).count, 0);
  assert.equal((await forwarded(GROUP, grp(1000, "john.doe@mybot.example"))).count, 0);
  assert.equal((await forwarded(GROUP, grp(1000, "http://x.invalid/ask@mybot"))).count, 0);
  assert.equal((await forwarded(GROUP, grp(1000, "(@mybot) 你好@mybot"))).count, 1);
  assert.equal((await forwarded(GROUP, grp(1000, "please\n/ask@mybot"))).count, 1);
  assert.equal((await forwarded(GROUP, grp(1000, "lunch?"))).count, 0);
});

test("another bot needs its id listed and must mention this bot", async () => {
  const other = (text) => ({ ...grp(71, text), from: { id: 71, is_bot: true } });
  assert.equal((await forwarded(GROUP, other("hi @mybot"))).count, 0);
  const listed = { ...GROUP, ALLOWED_USER_IDS: "1000,71" };
  assert.equal((await forwarded(listed, other("hi @mybot"))).count, 1);
  assert.equal((await forwarded(listed, other("hi all"))).count, 0);
});

test("wrong secret is rejected", async () => {
  const result = await forwarded(OWNER, dm(1000), "wrong");
  assert.deepEqual(result, { count: 0, status: 403 });
});
