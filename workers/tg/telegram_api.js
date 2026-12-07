/**
 * DARKVAULT («Подземелье Тьмы») — обёртки над Telegram Bot API
 * с обязательным сохранением message_thread_id для супергрупп с темами (Topics / Forum).
 */

import {
  TELEGRAM_CAPTION_LIMIT,
  TELEGRAM_CHUNK_LIMIT,
  isSafePublicHttpsUrl,
  splitMessage,
} from "./config.js";

function attachThreadAndReply(payload, { messageThreadId = null, replyToMessageId = null } = {}) {
  if (Number.isInteger(messageThreadId) && messageThreadId > 0) {
    payload.message_thread_id = messageThreadId;
  }
  if (Number.isInteger(replyToMessageId) && replyToMessageId > 0) {
    payload.reply_to_message_id = replyToMessageId;
    payload.allow_sending_without_reply = true;
  }
  return payload;
}

export function redactToken(text, token = "") {
  let out = String(text ?? "");
  if (token && token.length >= 6) {
    out = out.split(token).join("[REDACTED_TOKEN]");
  }
  return out.replace(/bot\d{5,}:[A-Za-z0-9_-]{15,}/g, "bot[REDACTED_TOKEN]");
}

export function describeTelegramPermissionError(status, rawText = "") {
  const low = String(rawText || "").toLowerCase();
  if (status === 0) {
    return "Сетевой сбой при обращении к Telegram API (таймаут или разрыв соединения). Повторите попытку позже.";
  }
  if (status === 401 || low.includes("unauthorized")) {
    return "Ошибка авторизации (401): проверьте секрет TELEGRAM_BOT_TOKEN.";
  }
  if (
    low.includes("not enough rights") ||
    low.includes("need administrator rights") ||
    low.includes("have no rights to send") ||
    low.includes("chat_admin_required")
  ) {
    return "Недостаточно прав (403/400): добавьте бота в администраторы канала или группы с правом публикации сообщений.";
  }
  if (
    status === 403 ||
    low.includes("bot was kicked") ||
    low.includes("bot is not a member") ||
    low.includes("forbidden")
  ) {
    return "Доступ запрещён (403): бот не состоит в канале/группе или был удалён. Добавьте его администратором.";
  }
  if (low.includes("chat not found") || low.includes("channel_invalid")) {
    return "Чат или канал не найден (400): проверьте TELEGRAM_CHANNEL_ID (для канала используйте @username или -100...) и отправьте /channel_id внутри канала.";
  }
  if (low.includes("message thread not found")) {
    return "Тема (Topic) не найдена (400): проверьте TELEGRAM_UPDATES_TOPIC_ID с помощью /topic_id внутри нужной ветки.";
  }
  if (status === 429 || low.includes("too many requests")) {
    return "Превышен лимит запросов Telegram API (429). Подождите немного и повторите отправку.";
  }
  if (status >= 500) {
    return `Временная ошибка серверов Telegram API (HTTP ${status}). Повторите отправку позже.`;
  }
  return `Ошибка Telegram API (HTTP ${status}). Проверьте настройки чата и права бота.`;
}

function shouldRetryStatus(status) {
  return status === 429 || status === 500 || status === 502 || status === 503 || status === 504;
}

function sleepMs(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export async function callTelegramApi(
  cfg,
  method,
  payload,
  { isFormData = false, timeoutMs = 12000, maxRetries = 1, retryDelayMs = 150 } = {}
) {
  if (!cfg.botToken) {
    throw new Error("Missing TELEGRAM_BOT_TOKEN / BOT_TOKEN secret");
  }
  const url = `https://api.telegram.org/bot${cfg.botToken}/${method}`;
  const attempts = isFormData ? 1 : Math.max(1, 1 + Math.min(2, Number(maxRetries) || 0));

  let lastResult = { ok: false, status: 0, data: null, rawText: "network error" };

  for (let attempt = 0; attempt < attempts; attempt += 1) {
    const controller = typeof AbortController === "function" ? new AbortController() : null;
    const timer =
      controller && timeoutMs > 0
        ? setTimeout(() => {
            try {
              controller.abort();
            } catch (_) {}
          }, timeoutMs)
        : null;

    const init = isFormData
      ? { method: "POST", body: payload }
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        };
    if (controller) {
      init.signal = controller.signal;
    }

    try {
      const res = await fetch(url, init);
      const rawText = await res.text().catch(() => "");
      const safeRaw = redactToken(rawText, cfg.botToken);
      let parsed = null;
      try {
        parsed = rawText ? JSON.parse(rawText) : null;
      } catch (_) {}

      const ok = res.ok && (!parsed || parsed.ok !== false);
      lastResult = { ok, status: res.status, data: parsed, rawText: safeRaw };
      if (ok) {
        return lastResult;
      }
      if (attempt + 1 < attempts && shouldRetryStatus(res.status)) {
        await sleepMs(retryDelayMs * (attempt + 1));
        continue;
      }
      console.error(`Telegram API ${method} failed (${res.status}):`, safeRaw.slice(0, 300));
      return lastResult;
    } catch (err) {
      const safeErr = redactToken(err instanceof Error ? err.message : String(err), cfg.botToken);
      lastResult = { ok: false, status: 0, data: null, rawText: safeErr };
      if (attempt + 1 < attempts) {
        await sleepMs(retryDelayMs * (attempt + 1));
        continue;
      }
      console.error(`Telegram API ${method} network error:`, safeErr.slice(0, 300));
      return lastResult;
    } finally {
      if (timer) clearTimeout(timer);
    }
  }

  return lastResult;
}

export async function sendTelegramMessage(cfg, chatId, text, replyMarkupOrOpts = undefined, maybeOpts = undefined) {
  let replyMarkup = undefined;
  let opts = {};
  if (maybeOpts && typeof maybeOpts === "object") {
    replyMarkup = replyMarkupOrOpts;
    opts = maybeOpts;
  } else if (
    replyMarkupOrOpts &&
    typeof replyMarkupOrOpts === "object" &&
    ("messageThreadId" in replyMarkupOrOpts ||
      "replyToMessageId" in replyMarkupOrOpts ||
      "parseMode" in replyMarkupOrOpts ||
      "replyMarkup" in replyMarkupOrOpts)
  ) {
    opts = replyMarkupOrOpts;
    replyMarkup = opts.replyMarkup;
  } else {
    replyMarkup = replyMarkupOrOpts;
  }

  const chunks = splitMessage(text, TELEGRAM_CHUNK_LIMIT);
  let lastResult = null;
  for (let i = 0; i < chunks.length; i += 1) {
    const isFirst = i === 0;
    const isLast = i === chunks.length - 1;
    const body = {
      chat_id: chatId,
      text: chunks[i],
      disable_web_page_preview: true,
    };
    if (opts.parseMode) body.parse_mode = opts.parseMode;
    attachThreadAndReply(body, {
      messageThreadId: opts.messageThreadId ?? null,
      replyToMessageId: isFirst ? (opts.replyToMessageId ?? null) : null,
    });
    if (isLast && replyMarkup) {
      body.reply_markup = replyMarkup;
    }
    lastResult = await callTelegramApi(cfg, "sendMessage", body);
  }
  return lastResult;
}

function base64ToUint8Array(base64Str) {
  const clean = String(base64Str || "").replace(/^data:[^;]+;base64,/, "").trim();
  const bin = atob(clean);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i += 1) {
    bytes[i] = bin.charCodeAt(i);
  }
  return bytes;
}

export function normalizeScreenshotsInput(screenshots = []) {
  if (!Array.isArray(screenshots)) return [];
  const normalized = [];

  for (const item of screenshots) {
    if (normalized.length >= 4) break;
    if (typeof item === "string") {
      const s = item.trim();
      if (!s) continue;
      if (s.startsWith("http://") || s.startsWith("https://")) {
        if (isSafePublicHttpsUrl(s)) {
          normalized.push({ kind: "ref", media: s });
        }
        continue;
      }
      if (/^[a-zA-Z0-9_-]{10,200}$/.test(s)) {
        normalized.push({ kind: "ref", media: s });
      }
      continue;
    }

    if (item && typeof item === "object") {
      if (typeof item.file_id === "string" && /^[a-zA-Z0-9_-]{10,200}$/.test(item.file_id.trim())) {
        normalized.push({ kind: "ref", media: item.file_id.trim() });
        continue;
      }
      if (typeof item.url === "string" && isSafePublicHttpsUrl(item.url)) {
        normalized.push({ kind: "ref", media: item.url.trim() });
        continue;
      }
      if (typeof item.data === "string" && item.data.trim()) {
        const mimeType = typeof item.mimeType === "string" && /^image\/(png|jpeg|jpg|webp)$/i.test(item.mimeType)
          ? item.mimeType.toLowerCase()
          : "image/png";
        const ext = mimeType.includes("png") ? "png" : mimeType.includes("webp") ? "webp" : "jpg";
        const filename = typeof item.filename === "string" && item.filename.trim()
          ? item.filename.trim().replace(/[^a-zA-Z0-9._-]/g, "_")
          : `screenshot_${normalized.length + 1}.${ext}`;
        normalized.push({
          kind: "blob",
          bytes: base64ToUint8Array(item.data),
          mimeType,
          filename,
        });
      }
    }
  }

  return normalized;
}

/**
 * Отправляет пост (0, 1 или 2–4 скриншота + текст) в канал или тему группы.
 * Если текст длиннее 1024 символов при наличии медиа — сначала отправляет медиа,
 * затем полный текст через sendMessage с disable_web_page_preview: true.
 */
export async function sendPostToTarget(cfg, { chatId, messageThreadId = null, text, screenshots = [], version = "latest" }) {
  const cleanText = String(text || "").trim();
  const mediaItems = normalizeScreenshotsInput(screenshots);
  const captionFits = cleanText.length > 0 && cleanText.length <= TELEGRAM_CAPTION_LIMIT;

  if (mediaItems.length === 0) {
    const res = await sendTelegramMessage(cfg, chatId, cleanText, { messageThreadId });
    return { ok: Boolean(res?.ok), mode: "sendMessage", photosSent: 0, error: res?.ok ? null : res?.rawText };
  }

  if (mediaItems.length === 1) {
    const item = mediaItems[0];
    const caption = captionFits ? cleanText : `🕯 DARKVAULT — обновление ${version}`;
    let res;
    if (item.kind === "blob") {
      const form = new FormData();
      form.append("chat_id", String(chatId));
      if (Number.isInteger(messageThreadId) && messageThreadId > 0) {
        form.append("message_thread_id", String(messageThreadId));
      }
      form.append("caption", caption);
      form.append("photo", new Blob([item.bytes], { type: item.mimeType }), item.filename);
      res = await callTelegramApi(cfg, "sendPhoto", form, { isFormData: true });
    } else {
      const payload = attachThreadAndReply(
        {
          chat_id: chatId,
          photo: item.media,
          caption,
        },
        { messageThreadId }
      );
      res = await callTelegramApi(cfg, "sendPhoto", payload);
    }

    if (!res.ok) {
      return { ok: false, mode: "sendPhoto", photosSent: 0, error: res.rawText || `HTTP ${res.status}` };
    }

    if (!captionFits) {
      const msgRes = await sendTelegramMessage(cfg, chatId, cleanText, { messageThreadId });
      return {
        ok: Boolean(msgRes?.ok),
        mode: "sendPhoto+sendMessage",
        photosSent: 1,
        error: msgRes?.ok ? null : msgRes?.rawText,
      };
    }

    return { ok: true, mode: "sendPhoto", photosSent: 1, error: null };
  }

  // 2..4 скриншота: sendMediaGroup
  const hasBlob = mediaItems.some((m) => m.kind === "blob");
  let res;

  if (hasBlob) {
    const form = new FormData();
    form.append("chat_id", String(chatId));
    if (Number.isInteger(messageThreadId) && messageThreadId > 0) {
      form.append("message_thread_id", String(messageThreadId));
    }
    const mediaPayload = mediaItems.map((m, idx) => {
      let mediaRef;
      if (m.kind === "blob") {
        const field = `photo${idx}`;
        form.append(field, new Blob([m.bytes], { type: m.mimeType }), m.filename);
        mediaRef = `attach://${field}`;
      } else {
        mediaRef = m.media;
      }
      const entry = { type: "photo", media: mediaRef };
      if (idx === 0 && captionFits) {
        entry.caption = cleanText;
      }
      return entry;
    });
    form.append("media", JSON.stringify(mediaPayload));
    res = await callTelegramApi(cfg, "sendMediaGroup", form, { isFormData: true });
  } else {
    const mediaPayload = mediaItems.map((m, idx) => {
      const entry = { type: "photo", media: m.media };
      if (idx === 0 && captionFits) {
        entry.caption = cleanText;
      }
      return entry;
    });
    const payload = attachThreadAndReply(
      {
        chat_id: chatId,
        media: mediaPayload,
      },
      { messageThreadId }
    );
    res = await callTelegramApi(cfg, "sendMediaGroup", payload);
  }

  if (!res.ok) {
    return { ok: false, mode: "sendMediaGroup", photosSent: 0, error: res.rawText || `HTTP ${res.status}` };
  }

  if (!captionFits) {
    const msgRes = await sendTelegramMessage(cfg, chatId, cleanText, { messageThreadId });
    return {
      ok: Boolean(msgRes?.ok),
      mode: "sendMediaGroup+sendMessage",
      photosSent: mediaItems.length,
      error: msgRes?.ok ? null : msgRes?.rawText,
    };
  }

  return { ok: true, mode: "sendMediaGroup", photosSent: mediaItems.length, error: null };
}

export async function getChatMemberStatus(cfg, chatId, userId) {
  const res = await callTelegramApi(cfg, "getChatMember", {
    chat_id: chatId,
    user_id: Number(userId) || userId,
  });
  if (!res.ok || !res.data?.result) return null;
  return res.data.result;
}
