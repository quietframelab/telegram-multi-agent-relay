// telegram-multi-agent-relay: Cloudflare Worker (module syntax)
//
// Telegram webhook  ->  this Worker  ->  Grok Bot routine webhook (wakes your bot)
//
// What it does:
//   1. Accepts only POST requests whose X-Telegram-Bot-Api-Secret-Token header
//      matches env.TG_SECRET (the secret_token you passed to setWebhook).
//   2. Drops every update whose sender is not in ALLOWED_USER_IDS. If
//      ALLOWED_CHAT_IDS is empty only private chats pass; otherwise only the
//      listed chats (list your private chat there too).
//   3. Optionally, in groups, forwards only messages that @mention the bot
//      (or reply to it), so the bot is not woken by every group message.
//   4. Removes quoted or pinned text written by anyone who is not allowed.
//   5. Forwards the Telegram update JSON to env.ROUTINE_WEBHOOK_URL in the
//      background and returns 200 to Telegram straight away.
//
// Configuration (set with `npx wrangler secret put NAME` for secrets, or as
// plain vars in wrangler.jsonc / the dashboard). Never hard-code values here.
//
//   TG_SECRET            (secret, required) same value as setWebhook secret_token.
//                        1-256 chars, only A-Z a-z 0-9 _ -
//   ROUTINE_WEBHOOK_URL  (secret, required) the webhook URL shown on your
//                        Grok Bot routine (webhook trigger).
//   ROUTINE_KEY          (secret, required) the routine's sender key.
//   ROUTINE_AUTH_HEADER  (var, optional) header that carries the key.
//                        Default "Authorization".
//   ROUTINE_AUTH_PREFIX  (var, optional) text put before the key.
//                        Default "Bearer " (note the space). Set to "" for none.
//     -> CHECK THE GROK BOT ROUTINE PANEL / DOCS for the exact header name and
//        format your routine's sender key expects, and set these two to match.
//   ALLOWED_USER_IDS     (var, required) comma list of sender user ids to accept,
//                        e.g. "<OWNER_TELEGRAM_ID>". Empty = NOTHING is forwarded.
//   ALLOWED_CHAT_IDS     (var, optional) comma list of chat ids to accept,
//                        e.g. "<OWNER_TELEGRAM_ID>,<GROUP_CHAT_ID>". Empty = private chats only.
//   BOT_USERNAME         (var, optional) your bot's username without "@".
//                        If set, group messages are forwarded only when they
//                        contain "@<BOT_USERNAME>" or reply to the bot, and
//                        button presses only under the bot's own messages.
//                        Without it the bot's own quoted words are removed too.
//
// The Worker never logs the update body, tokens or keys.

function list(value) {
  return String(value || "")
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
}

// Length-checked constant-time string compare (avoids timing leaks on the secret).
function safeEqual(a, b) {
  const x = new TextEncoder().encode(String(a));
  const y = new TextEncoder().encode(String(b));
  if (x.length !== y.length) return false;
  let diff = 0;
  for (let i = 0; i < x.length; i++) diff |= x[i] ^ y[i];
  return diff === 0;
}

// Pull chat, sender and text out of the update types we care about.
function describe(update) {
  const msg =
    update.message ||
    update.edited_message ||
    update.channel_post ||
    (update.callback_query && update.callback_query.message) ||
    {};
  const from = (update.callback_query && update.callback_query.from) || msg.from || {};
  return {
    msg,
    chat: msg.chat || {},
    from,
    text: String(msg.text || msg.caption || ""),
    isCallback: !!update.callback_query,
  };
}

// A quoted or pinned message may be written by someone who is not allowed to reach the bot.
// Keep it only if its author is allowed or is this bot; otherwise keep nothing but its number.
function scrub(msg, allowedUsers, botName) {
  if (!msg) return;
  const trusted = (m) =>
    !m.sender_chat && !!m.from &&
    (allowedUsers.includes(String(m.from.id)) ||
      (!!botName && !!m.from.is_bot && String(m.from.username || "").toLowerCase() === botName));
  for (const key of ["reply_to_message", "pinned_message"]) {
    if (msg[key] && !trusted(msg[key])) {
      msg[key] = { message_id: msg[key].message_id };
      if (key === "reply_to_message") delete msg.quote;
    }
  }
  if (msg.external_reply) {
    delete msg.external_reply; // a reply to another chat: its author cannot be checked
    delete msg.quote;
  }
}

export default {
  async fetch(request, env, ctx) {
    if (request.method !== "POST") return new Response("ok");

    if (!env.TG_SECRET || !safeEqual(request.headers.get("X-Telegram-Bot-Api-Secret-Token") || "", env.TG_SECRET)) {
      return new Response("forbidden", { status: 403 });
    }

    let update;
    try {
      update = await request.json();
    } catch {
      return new Response("ok"); // malformed body: acknowledge so Telegram does not retry
    }

    const { msg, chat, from, text, isCallback } = describe(update);
    const chatId = String(chat.id ?? "");
    const fromId = String(from.id ?? "");

    // Deny by default: the bot behind this Worker may be able to act, so strangers must never reach it.
    const allowedUsers = list(env.ALLOWED_USER_IDS);
    if (!allowedUsers.length) {
      console.log("relay: ALLOWED_USER_IDS is not set, nothing is forwarded");
      return new Response("ok");
    }
    if (!allowedUsers.includes(fromId)) return new Response("ok");

    const allowedChats = list(env.ALLOWED_CHAT_IDS);
    if (allowedChats.length ? !allowedChats.includes(chatId) : chat.type !== "private") return new Response("ok");

    const isGroup = chat.type === "group" || chat.type === "supergroup";
    const botName = String(env.BOT_USERNAME || "").replace(/^@/, "").toLowerCase();
    if (isGroup && botName && isCallback) {
      // The button version of "mention or reply": only buttons under this bot's own messages.
      const own = !!(msg.from && msg.from.is_bot && String(msg.from.username || "").toLowerCase() === botName);
      if (!own) return new Response("ok");
    } else if (isGroup && botName) {
      // "@mybot" must not match "@mybot2" or the address "foo@mybot", but "/ask@mybot" counts.
      // Usernames only contain a-z, 0-9 and _.
      const at = "@" + botName.replace(/[^a-z0-9_]/g, "") + "(?![a-z0-9_])";
      const mentioned = new RegExp("(?:(?<![a-z0-9_.+-])|(?<=(?:^|\\s)/[a-z0-9_]+))" + at, "i").test(text);
      const rt = msg.reply_to_message || {};
      const repliesToBot = !!(rt.from && rt.from.is_bot && String(rt.from.username || "").toLowerCase() === botName);
      if (!mentioned && !repliesToBot) return new Response("ok");
    }

    if (!env.ROUTINE_WEBHOOK_URL || !env.ROUTINE_KEY) {
      // Misconfigured: say so in logs without printing any value.
      console.log("relay: ROUTINE_WEBHOOK_URL or ROUTINE_KEY is not set");
      return new Response("ok");
    }

    for (const m of [update.message, update.edited_message, update.callback_query && update.callback_query.message]) {
      scrub(m, allowedUsers, botName);
    }

    const headerName = env.ROUTINE_AUTH_HEADER || "Authorization";
    const prefix = env.ROUTINE_AUTH_PREFIX ?? "Bearer ";
    const body = JSON.stringify({
      source: "telegram",
      update_id: update.update_id,
      chat: { id: chat.id ?? null, type: chat.type ?? null },
      sender: { id: from.id ?? null, username: from.username ?? null, is_bot: !!from.is_bot },
      update,
    });

    // Forward in the background so Telegram gets its 200 immediately.
    // ctx.waitUntil keeps the Worker alive (up to 30 s) after the response.
    ctx.waitUntil(
      fetch(env.ROUTINE_WEBHOOK_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json", [headerName]: prefix + env.ROUTINE_KEY },
        body,
      })
        .then((r) => {
          if (!r.ok) console.log("relay: routine webhook returned HTTP " + r.status);
        })
        .catch(() => console.log("relay: routine webhook unreachable"))
    );

    return new Response("ok");
  },
};
