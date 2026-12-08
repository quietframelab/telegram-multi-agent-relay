// Run with: node --test worker/test.mjs   (fake values only, no network)
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const source = readFileSync(new URL("./worker.js", import.meta.url));
const worker = (await import("data:text/javascript;base64," + source.toString("base64"))).default;

const BASE = { TG_SECRET: "s", ROUTINE_WEBHOOK_URL: "https://example.invalid/hook", ROUTINE_KEY: "k" };
const OWNER = { ALLOWED_USER_IDS: "1000" };
const GROUP = { ...OWNER, ALLOWED_CHAT_IDS: "1000,-100", BOT_USERNAME: "mybot" };

async function forwarded(env, message, secret = "s", update = { update_id: 1, message }) {
  const calls = [];
  const pending = [];
  globalThis.fetch = async (url, init) => (calls.push(JSON.parse(init.body)), new Response("ok"));
  const response = await worker.fetch(
    new Request("https://example.invalid/", {
      method: "POST",
      headers: { "X-Telegram-Bot-Api-Secret-Token": secret },
      body: JSON.stringify(update),
    }),
    { ...BASE, ...env },
    { waitUntil: (p) => pending.push(p) },
  );
  await Promise.all(pending);
  return { count: calls.length, status: response.status, sent: calls[0] };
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

const press = (from, message) => ({ update_id: 2, callback_query: { id: "c", from: { id: from }, message } });
const bot = (username) => ({ id: 9, is_bot: true, username });

test("in a group a button press counts only under this bot's own message", async () => {
  const on = (author) => press(1000, { ...grp(1000, "pick one"), from: author });
  assert.equal((await forwarded(GROUP, null, "s", on(bot("MyBot")))).count, 1);
  assert.equal((await forwarded(GROUP, null, "s", on(bot("otherbot")))).count, 0);
  assert.equal((await forwarded(GROUP, null, "s", on({ id: 1000 }))).count, 0);
  assert.equal((await forwarded(GROUP, null, "s", press(1000, { chat: { id: -100, type: "supergroup" } }))).count, 0);
  assert.equal((await forwarded(OWNER, null, "s", press(1000, dm(1000)))).count, 1);
});

test("quoted text from someone who is not allowed is not forwarded", async () => {
  const quoting = (author, extra = {}) => dm(1000, {
    reply_to_message: { message_id: 4, from: author, text: "STRANGER-TEXT", caption: "STRANGER-CAPTION" },
    quote: { text: "STRANGER-TEXT" }, ...extra,
  });
  for (const author of [{ id: 55 }, bot("otherbot"), undefined]) {
    const { sent } = await forwarded(GROUP, quoting(author));
    assert.ok(!JSON.stringify(sent).includes("STRANGER"), JSON.stringify(sent));
    assert.deepEqual(sent.update.message.reply_to_message, { message_id: 4 });
  }
  for (const author of [{ id: 1000 }, bot("mybot")]) {
    const { sent } = await forwarded(GROUP, quoting(author));
    assert.equal(sent.update.message.reply_to_message.text, "STRANGER-TEXT");
  }
});

test("external replies, pinned messages and edits are scrubbed too", async () => {
  const other = { message_id: 4, from: { id: 55 }, text: "STRANGER-TEXT" };
  const external = dm(1000, { external_reply: { origin: {} }, quote: { text: "STRANGER-TEXT" } });
  const pinned = dm(1000, { pinned_message: other });
  for (const update of [
    { update_id: 3, message: external },
    { update_id: 4, message: pinned },
    { update_id: 5, edited_message: dm(1000, { reply_to_message: other }) },
    press(1000, dm(1000, { reply_to_message: other })),
  ]) {
    const { count, sent } = await forwarded(OWNER, null, "s", update);
    assert.equal(count, 1);
    assert.ok(!JSON.stringify(sent).includes("STRANGER"), JSON.stringify(sent));
  }
});

test("wrong secret is rejected", async () => {
  const result = await forwarded(OWNER, dm(1000), "wrong");
  assert.deepEqual(result, { count: 0, status: 403, sent: undefined });
});
