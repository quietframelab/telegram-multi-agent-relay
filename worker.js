// telegram-multi-agent-relay: Cloudflare Worker (module syntax)
//
// Telegram webhook  ->  this Worker  ->  Grok Bot routine webhook (wakes your bot)
//
// What it does:
//   1. Accepts only POST requests whose X-Telegram-Bot-Api-Secret-Token header
//      matches env.TG_SECRET (the secret_token you passed to setWebhook).
//   2. Optionally drops updates from chats / users that are not allowlisted.
//   3. Optionally, in groups, forwards only messages that @mention the bot
//      (or reply to it), so the bot is not woken by every group message.
//   4. Forwards the Telegram update JSON to env.ROUTINE_WEBHOOK_URL in the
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
//   ALLOWED_CHAT_IDS     (var, optional) comma list of chat ids to accept,
//                        e.g. "<OWNER_TELEGRAM_ID>,<GROUP_CHAT_ID>". Empty = any chat.
//   ALLOWED_USER_IDS     (var, optional) comma list of sender user ids to accept,
//                        e.g. "<OWNER_TELEGRAM_ID>". Empty = any sender.
//   BOT_USERNAME         (var, optional) your bot's username without "@".
//                        If set, group messages are forwarded only when they
//                        contain "@<BOT_USERNAME>" or reply to the bot.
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

    const allowedChats = list(env.ALLOWED_CHAT_IDS);
    if (allowedChats.length && !allowedChats.includes(chatId)) return new Response("ok");

    const allowedUsers = list(env.ALLOWED_USER_IDS);
    if (allowedUsers.length && !allowedUsers.includes(fromId)) return new Response("ok");

    const isGroup = chat.type === "group" || chat.type === "supergroup";
    const botName = String(env.BOT_USERNAME || "").replace(/^@/, "").toLowerCase();
    if (isGroup && botName && !isCallback) {
      const mentioned = text.toLowerCase().includes("@" + botName);
      const rt = msg.reply_to_message || {};
      const repliesToBot = !!(rt.from && rt.from.is_bot && String(rt.from.username || "").toLowerCase() === botName);
      if (!mentioned && !repliesToBot) return new Response("ok");
    }

    if (!env.ROUTINE_WEBHOOK_URL || !env.ROUTINE_KEY) {
      // Misconfigured: say so in logs without printing any value.
      console.log("relay: ROUTINE_WEBHOOK_URL or ROUTINE_KEY is not set");
      return new Response("ok");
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
