/**
 * DARKVAULT («Подземелье Тьмы») — Telegram Bot Worker (Cloudflare Workers, ES Module)
 *
 * Работает в трёх контекстах:
 * 1) Личные сообщения (меню, инструкции по ОС, баги/идеи, ИИ-ассистент, /post для админа, /reply)
 * 2) Telegram-канал (автопостинг обновлений со скриншотами)
 * 3) Супергруппа с темами / Topics (Iris-модерация, KV варны/репутация/профили, приветствия,
 *    RP-реакции, /topic_id, ответы ИИ при упоминании, с обязательным сохранением message_thread_id)
 *
 * HTTP-эндпоинты:
 * - GET  /                   — проверка статуса воркера (без утечки секретов)
 * - POST /                   — Telegram Webhook
 * - POST /api/publish-update — автопубликация отчёта об обновлении в канал и тему «Обновления»
 */

import {
  BTN,
  LINKS,
  formatUserDisplayName,
  isAdminUser,
  jsonResponse,
  resolveTgWorkerConfig,
  splitMessage,
  timingSafeEqual,
} from "./config.js";
import {
  clearPostDraft,
  clearUserState,
  getUserState,
  isDuplicateUpdate,
  setUserState,
} from "./kv.js";
import {
  callTelegramApi,
  describeTelegramPermissionError,
  sendTelegramMessage,
} from "./telegram_api.js";
import { askGeminiAssistant } from "./ai.js";
import {
  handlePublishUpdateHttp,
  handlePostCallback,
  handleAdminPostDraftInput,
  startAdminPostCommand,
} from "./updates.js";
import { getThreadIdForMsg, handleGroupOrTopicMessage } from "./moderation.js";

export { splitMessage, resolveTgWorkerConfig };

function mainReplyKeyboard() {
  return {
    keyboard: [
      [{ text: BTN.DOWNLOAD }, { text: BTN.SITE_MODS }],
      [{ text: BTN.BUG_IDEA }, { text: BTN.ASK_QUESTION }],
      [{ text: BTN.ABOUT }],
    ],
    resize_keyboard: true,
    is_persistent: true,
  };
}

function cancelReplyKeyboard() {
  return {
    keyboard: [[{ text: BTN.CANCEL }]],
    resize_keyboard: true,
    one_time_keyboard: true,
  };
}

function downloadInlineKeyboard() {
  return {
    inline_keyboard: [
      [
        { text: "🎮 itch.io", url: LINKS.itch },
        { text: "📦 GitHub Releases", url: LINKS.releases },
      ],
      [
        { text: "🌐 Сайт и моды", url: LINKS.site },
        { text: "🐞 Баг или идея", callback_data: "menu:feedback" },
      ],
      [{ text: "⬅️ Главное меню", callback_data: "menu:main" }],
    ],
  };
}

function siteInlineKeyboard(cfg) {
  return {
    inline_keyboard: [
      [{ text: "🌐 Открыть darkvault-1.ai.studio", url: LINKS.site }],
      [
        { text: "📣 Канал ТГ", url: cfg.channelUrl },
        { text: "👥 Группа ВК", url: cfg.vkGroupUrl },
      ],
      [{ text: "💻 GitHub", url: LINKS.github }],
      [{ text: "⬅️ Главное меню", callback_data: "menu:main" }],
    ],
  };
}

function aboutInlineKeyboard() {
  return {
    inline_keyboard: [
      [
        { text: "⬇️ Скачать и запуск", callback_data: "menu:download" },
        { text: "🌐 Сайт и моды", callback_data: "menu:site" },
      ],
      [
        { text: "📖 Энциклопедия", callback_data: "menu:codex" },
        { text: "🔐 NEXT_UPDATE.vault", callback_data: "menu:vault" },
      ],
      [
        { text: "❓ Задать вопрос", callback_data: "menu:ask" },
        { text: "🐞 Баг или идея", callback_data: "menu:feedback" },
      ],
    ],
  };
}

function getMainMenuText(firstName = "") {
  const greet = firstName ? `Привет, ${firstName}!` : "Привет!";
  return (
    `🕯 ${greet}\n` +
    `Я бот-ассистент и поддержки игры DARKVAULT («Подземелье Тьмы»).\n\n` +
    `Выберите нужный раздел в меню ниже или просто задайте вопрос об игре и установке текстом:`
  );
}

function getDownloadText() {
  return (
    `СКАЧАТЬ И ЗАПУСК DARKVAULT\n\n` +
    `Прямые сборки релизов:\n` +
    `• Android (.APK): https://github.com/Maksim426/DARKVAULT-GAME/releases/latest/download/DarkVault.apk\n` +
    `• Windows (.EXE): https://github.com/Maksim426/DARKVAULT-GAME/releases/latest/download/DarkVault.exe\n` +
    `• Linux (AppImage): https://github.com/Maksim426/DARKVAULT-GAME/releases/latest/download/DarkVault-x86_64.AppImage\n` +
    `• Linux (.deb): https://github.com/Maksim426/DARKVAULT-GAME/releases/latest/download/DarkVault.deb\n` +
    `• Linux (Tar.gz): https://github.com/Maksim426/DARKVAULT-GAME/releases/latest/download/DarkVault-Linux.tar.gz\n\n` +
    `Официальные площадки:\n` +
    `• itch.io: ${LINKS.itch}\n` +
    `• Портал модов: ${LINKS.site}\n` +
    `• GitHub Releases: ${LINKS.releases}\n\n` +
    `Android (DarkVault.apk)\n` +
    `Скачайте DarkVault.apk прямо на телефон, откройте файл и при запросе разрешите установку из неизвестных источников. Распаковка и ПК не нужны.\n\n` +
    `Windows (DarkVault.exe)\n` +
    `Скачайте DarkVault.exe и запустите. Если сработает SmartScreen, нажмите Подробнее -> Выполнить в любом случае.\n\n` +
    `Linux (AppImage / .deb / .tar.gz)\n` +
    `chmod +x ./DarkVault && ./DarkVault\n` +
    `(для AppImage: chmod +x DarkVault-x86_64.AppImage && ./DarkVault-x86_64.AppImage, для .deb: sudo apt install ./DarkVault.deb)\n\n` +
    `Полезные клавиши:\n` +
    `• L — переключение языка (RU / EN)\n` +
    `• F11 / Alt+Enter — полный экран`
  );
}

function getSiteModsText(cfg) {
  return (
    `🌐 САЙТ, МОДЫ И СООБЩЕСТВО DARKVAULT\n\n` +
    `• Портал и моды (.py): ${LINKS.site}\n` +
    `На сайте доступны актуальные сборки, браузерный редактор модов на Python, проверка кода и каталог готовых модификаций.\n\n` +
    `• itch.io: ${LINKS.itch}\n` +
    `• GitHub: ${LINKS.github}\n` +
    `• Telegram-канал новостей: ${cfg.channelUrl}\n` +
    `• Группа ВКонтакте: ${cfg.vkGroupUrl}\n\n` +
    `Чтобы установить пользовательский мод, скачайте .py-файл с портала и поместите его в папку community_mods рядом с игрой (или в папку модов на Android/ПК).`
  );
}

function getAboutText(cfg) {
  return (
    `🗝 О ПРОЕКТЕ DARKVAULT («Подземелье Тьмы») — Alpha 2.0\n\n` +
    `Автор: WeaveNode Lab.\n` +
    `DARKVAULT — процедурный монохромный нуар-рогалик на Python (Pygame + Pillow).\n\n` +
    `⚙️ Технология:\n` +
    `Детальная процедурная графика, 2D-освещение с конусом фонаря и синтезированный звук.\n\n` +
    `📦 Актуальный состав Энциклопедии:\n` +
    `• 22 героя и 123 артефакта\n` +
    `• 23 врага и 66 боссов\n` +
    `• 21 уникальный НПС (распределяются по ярусам без повторов)\n` +
    `• 13 залов, разрушаемые укрытия, лавки и LAN-кооператив с чатом\n\n` +
    `Команды: /codex — справочник, /vault — подсказка по NEXT_UPDATE.vault, /download — сборки.\n` +
    `Сайт: ${LINKS.site}\n` +
    `Исходники: ${LINKS.github}\n` +
    `Группа ВК: ${cfg.vkGroupUrl}`
  );
}

export function getCodexGuideText() {
  return (
    `📖 ЭНЦИКЛОПЕДИЯ DARKVAULT\n\n` +
    `Полный внутриигровой архив доступен прямо в главном меню игры:\n` +
    `• 22 героя — стартовые характеристики, снаряжение и уникальные пассивки.\n` +
    `• 23 врага — уникальные силуэты, телеграфы атак и поведение по залам.\n` +
    `• 21 НПС — торговцы, хранители, алхимики и проводники (не повторяются на одном ярусе).\n` +
    `• 66 боссов — многофазные сражения, рывки, лучевые и радиальные паттерны.\n` +
    `• 13 залов — от первых катакомб до глубин Хранилища.\n` +
    `• 123 артефакта — синергии, проклятые реликвии и усиления забега.\n\n` +
    `💡 Подсказки:\n` +
    `• На ПК подходите к останкам, сундукам, скамьям и НПС и жмите E.\n` +
    `• На Android используйте сенсорную кнопку USE (подсвечивается рядом с объектом).\n` +
    `• Пользовательские моды (.py) кладите в папку community_mods.\n\n` +
    `Портал и редактор модов: ${LINKS.site}`
  );
}

export function getVaultGuideText() {
  return (
    `🔐 ФАЙЛ NEXT_UPDATE.vault\n\n` +
    `В корне репозитория и релизов лежит зашифрованный контейнер NEXT_UPDATE.vault с планом следующего обновления DARKVAULT.\n\n` +
    `Как расшифровать (если у вас есть ключ доступа):\n` +
    `python3 scripts/vault_cipher.py decrypt --input NEXT_UPDATE.vault --output roadmap.json --key <ВАШ_КЛЮЧ>\n\n` +
    `Ключ и детали шифрования намеренно не хранятся в коде бота и не публикуются в открытых сообщениях. Следите за анонсами в официальном канале.`
  );
}

export function getChannelDigestText(cfg) {
  return (
    `🕯 ДАЙДЖЕСТ DARKVAULT («Подземелье Тьмы») — Alpha 2.0\n` +
    `Автор: WeaveNode Lab\n\n` +
    `Актуальный контент подземелья:\n` +
    `• 22 героя • 23 врага • 21 НПС\n` +
    `• 66 боссов • 13 залов • 123 артефакта\n\n` +
    `Сборки (Android .apk / Windows .exe / Linux):\n` +
    `• GitHub Releases: ${LINKS.releases}\n` +
    `• itch.io: ${LINKS.itch}\n` +
    `• Портал и моды (.py): ${LINKS.site}\n\n` +
    `Нашли баг или хотите предложить идею? Напишите боту @${cfg.botUsername} в ЛС (/bug).`
  );
}

function getFeedbackPromptText() {
  return (
    `🐞 БАГ ИЛИ ИДЕЯ ДЛЯ DARKVAULT\n\n` +
    `Напишите следующим сообщением описание проблемы или предложение. Можно прикрепить скриншот или лог — я учту вложения и перешлю всё разработчику.\n\n` +
    `Желательно указать платформу: Android, Windows или Linux.\n` +
    `Для отмены отправьте /cancel или нажмите «${BTN.CANCEL}».`
  );
}

function getAskPromptText() {
  return (
    `❓ ЗАДАТЬ ВОПРОС ПО DARKVAULT\n\n` +
    `Напишите любой вопрос, и я постараюсь помочь:\n` +
    `• Как установить на Android (.apk), Windows (.exe) или Linux?\n` +
    `• Как добавить мод (.py) в игру?\n` +
    `• Герои, артефакты, боссы, режимы или любые общие вопросы.\n\n` +
    `Для возврата в меню нажмите «${BTN.CANCEL}» или отправьте /cancel.`
  );
}

function detectGamePlatformFromText(text) {
  const low = String(text || "").toLowerCase();
  const hits = [];
  if (/(?:^|[\s,.;:!?])(android|apk|андроид|телефон|samsung|xiaomi|redmi|poco)(?=$|[\s,.;:!?])/i.test(low)) hits.push("Android");
  if (/(?:^|[\s,.;:!?])(windows|win10|win11|exe|виндовс|винда|пк)(?=$|[\s,.;:!?])/i.test(low)) hits.push("Windows");
  if (/(?:^|[\s,.;:!?])(linux|ubuntu|debian|arch|appimage|tar\.gz|линукс|hyprland)(?=$|[\s,.;:!?])/i.test(low)) hits.push("Linux");
  return hits.length > 0 ? hits.join(", ") : "не указана в тексте";
}

function inspectTelegramAttachments(msg) {
  const types = [];
  let count = 0;
  if (Array.isArray(msg.photo) && msg.photo.length > 0) {
    count += 1;
    types.push("фото");
  }
  if (msg.document) {
    count += 1;
    types.push(msg.document.file_name ? `документ (${msg.document.file_name})` : "документ");
  }
  if (msg.video) {
    count += 1;
    types.push("видео");
  }
  if (msg.animation) {
    count += 1;
    types.push("GIF/анимация");
  }
  if (msg.voice) {
    count += 1;
    types.push("голосовое");
  }
  if (msg.audio) {
    count += 1;
    types.push("аудио");
  }
  if (msg.video_note) {
    count += 1;
    types.push("видеосообщение");
  }
  if (msg.sticker) {
    count += 1;
    types.push("стикер");
  }
  return { count, summary: count > 0 ? `${count} (${types.join(", ")})` : "0" };
}

function normalizeMenuAction(rawText, callbackData = "") {
  const cb = String(callbackData || "").trim();
  if (cb === "menu:main") return "menu";
  if (cb === "menu:download") return "download";
  if (cb === "menu:site") return "site";
  if (cb === "menu:feedback") return "feedback";
  if (cb === "menu:about") return "about";
  if (cb === "menu:codex") return "codex";
  if (cb === "menu:vault") return "vault";
  if (cb === "menu:ask") return "ask";
  if (cb === "menu:cancel") return "cancel";

  const text = String(rawText || "").trim();
  const low = text.toLowerCase().replace(/^(\/[a-z0-9_]+)@[a-z0-9_]+/i, "$1");
  if (low === "/start" || low.startsWith("/start ") || low === "/menu" || low === "меню" || low === "главное меню") {
    return "menu";
  }
  if (low === "/cancel" || low === "отмена" || low === BTN.CANCEL.toLowerCase()) {
    return "cancel";
  }
  if (
    text === BTN.DOWNLOAD ||
    low === "/download" ||
    low === "/apk" ||
    low === "/exe" ||
    low === "/linux" ||
    low === "/builds" ||
    low === "/releases" ||
    low === "скачать" ||
    low === "скачать и запуск" ||
    low === "apk" ||
    low === "exe"
  ) {
    return "download";
  }
  if (text === BTN.SITE_MODS || low === "/mods" || low === "/site" || low === "сайт и моды") {
    return "site";
  }
  if (text === BTN.BUG_IDEA || low === "/bug" || low === "/idea" || low === "/feedback" || low === "баг или идея") {
    return "feedback";
  }
  if (text === BTN.ASK_QUESTION || low === "/ask" || low === "/help" || low === "задать вопрос") {
    return "ask";
  }
  if (text === BTN.ABOUT || low === "/about" || low === "о проекте") {
    return "about";
  }
  if (low === "/codex" || low === "/wiki" || low === "/encyclopedia" || low === "энциклопедия" || low === "кодекс") {
    return "codex";
  }
  if (low === "/vault" || low === "/roadmap" || low === "/next_update" || low === "сейф") {
    return "vault";
  }
  return null;
}

async function handleAction(env, cfg, chatId, userId, firstName, action, opts = {}) {
  const isGroup = Boolean(opts.messageThreadId);
  const sendOpts = opts.messageThreadId ? { messageThreadId: opts.messageThreadId } : {};

  if (action === "menu") {
    await clearUserState(env, userId);
    await sendTelegramMessage(cfg, chatId, getMainMenuText(firstName), isGroup ? undefined : mainReplyKeyboard(), sendOpts);
    return;
  }
  if (action === "cancel") {
    const prev = await getUserState(env, userId);
    if (prev?.mode === "awaiting_post") {
      await clearPostDraft(env, userId);
    }
    await clearUserState(env, userId);
    const msg = prev
      ? "Действие отменено. Возвращаю главное меню."
      : "Вы в главном меню DARKVAULT.";
    await sendTelegramMessage(cfg, chatId, msg, isGroup ? undefined : mainReplyKeyboard(), sendOpts);
    return;
  }
  if (action === "download") {
    await clearUserState(env, userId);
    await sendTelegramMessage(cfg, chatId, getDownloadText(), downloadInlineKeyboard(), sendOpts);
    return;
  }
  if (action === "site") {
    await clearUserState(env, userId);
    await sendTelegramMessage(cfg, chatId, getSiteModsText(cfg), siteInlineKeyboard(cfg), sendOpts);
    return;
  }
  if (action === "about") {
    await clearUserState(env, userId);
    await sendTelegramMessage(cfg, chatId, getAboutText(cfg), aboutInlineKeyboard(), sendOpts);
    return;
  }
  if (action === "codex") {
    await clearUserState(env, userId);
    await sendTelegramMessage(cfg, chatId, getCodexGuideText(), isGroup ? undefined : aboutInlineKeyboard(), sendOpts);
    return;
  }
  if (action === "vault") {
    await clearUserState(env, userId);
    await sendTelegramMessage(cfg, chatId, getVaultGuideText(), isGroup ? undefined : aboutInlineKeyboard(), sendOpts);
    return;
  }
  if (action === "ask") {
    await setUserState(env, userId, { mode: "awaiting_question", createdAt: Date.now() });
    await sendTelegramMessage(cfg, chatId, getAskPromptText(), isGroup ? undefined : cancelReplyKeyboard(), sendOpts);
    return;
  }
  if (action === "feedback") {
    await setUserState(env, userId, { mode: "awaiting_feedback", createdAt: Date.now() });
    await sendTelegramMessage(cfg, chatId, getFeedbackPromptText(), isGroup ? undefined : cancelReplyKeyboard(), sendOpts);
  }
}

async function handleFeedbackSubmission(env, cfg, msg, userId, chatId) {
  const from = msg.from || {};
  const fullName = formatUserDisplayName(from);
  const username = from.username ? `@${from.username}` : "без @username";
  const bodyText = String(msg.text || msg.caption || "").trim();
  const attachments = inspectTelegramAttachments(msg);
  const osGuess = detectGamePlatformFromText(bodyText);
  const moderationLine = cfg.requireModeration
    ? `• Модерация: Требуется проверка модератором (BOT_REQUIRE_MODERATION=true)\n`
    : `• Модерация: Без премодерации\n`;

  const adminReport =
    `📩 НОВОЕ ОБРАЩЕНИЕ ПО DARKVAULT (Telegram)\n` +
    `• Отправитель: ${fullName} (${username})\n` +
    `• ID пользователя: ${userId} (чат: ${chatId})\n` +
    `• Платформа мессенджера: Telegram (@${cfg.botUsername})\n` +
    `• Упомянутая ОС: ${osGuess}\n` +
    `• Вложений: ${attachments.summary}\n` +
    moderationLine +
    `\n💬 Сообщение:\n${bodyText || "(без текста — отправлено только вложение)"}\n\n` +
    `Ответить игроку: /reply ${chatId} <текст ответа>`;

  for (const adminId of cfg.adminIds) {
    await sendTelegramMessage(cfg, adminId, adminReport);
    if (attachments.count > 0 && msg.message_id) {
      await callTelegramApi(cfg, "copyMessage", {
        chat_id: adminId,
        from_chat_id: chatId,
        message_id: msg.message_id,
      });
    }
  }

  await clearUserState(env, userId);
  let userReply;
  if (cfg.requireModeration) {
    userReply =
      "✅ Спасибо! Ваше обращение отправлено на модерацию администратору. После проверки ответ придёт прямо в этот чат.";
  } else if (cfg.adminIds.length > 0) {
    userReply =
      "✅ Спасибо! Ваше обращение отправлено разработчику. Если потребуется уточнение, ответ придёт прямо в этот чат.";
  } else {
    userReply = "✅ Сообщение принято. Возвращаю главное меню.";
  }
  await sendTelegramMessage(cfg, chatId, userReply, mainReplyKeyboard());
}

function isGroupChatMessage(msg) {
  if (!msg?.chat) return false;
  if (msg.chat.type === "group" || msg.chat.type === "supergroup") return true;
  if (msg.chat.is_forum) return true;
  if (typeof msg.chat.id === "number" && msg.chat.id < 0 && msg.chat.type !== "channel") return true;
  return false;
}

async function processTelegramUpdate(env, cfg, update) {
  if (!update || typeof update !== "object") return;
  if (await isDuplicateUpdate(env, update.update_id)) return;

  if (update.callback_query) {
    const cq = update.callback_query;
    if (cq.id) {
      await callTelegramApi(cfg, "answerCallbackQuery", { callback_query_id: cq.id });
    }
    const chatId = String(cq.message?.chat?.id || cq.from?.id || "");
    const userId = String(cq.from?.id || chatId);
    const firstName = String(cq.from?.first_name || "").trim();
    const messageThreadId = cq.message ? getThreadIdForMsg(cq.message) : null;
    if (!chatId) return;

    const cbData = String(cq.data || "").trim();
    if (cbData.startsWith("post:")) {
      await handlePostCallback(env, cfg, userId, chatId, cbData);
      return;
    }

    const action = normalizeMenuAction("", cbData);
    if (action) {
      await handleAction(env, cfg, chatId, userId, firstName, action, { messageThreadId });
    }
    return;
  }

  // Посты в канале (например, проверка ID канала или обычные публикации)
  if (update.channel_post) {
    const cp = update.channel_post;
    const cpText = String(cp.text || "").trim().toLowerCase();
    if (cpText === "/channel_id" || cpText === "/topic_id") {
      await sendTelegramMessage(
        cfg,
        String(cp.chat.id),
        `📣 ID этого канала (TELEGRAM_CHANNEL_ID): ${cp.chat.id}`
      );
    }
    return;
  }

  const msg = update.message;
  if (!msg || !msg.chat) return;

  // В супергруппах (включая темы / Topics) — без спама на обычный чат,
  // отвечаем только на явные справочные команды, модерацию или @упоминание/reply.
  if (isGroupChatMessage(msg)) {
    const groupText = String(msg.text || "").trim();
    const botMentionCmd = groupText.match(/^\/(codex|wiki|encyclopedia|vault|roadmap)(?:@([a-zA-Z0-9_]+))?$/i);
    if (
      botMentionCmd &&
      (!botMentionCmd[2] || botMentionCmd[2].toLowerCase() === String(cfg.botUsername || "").toLowerCase())
    ) {
      const threadId = getThreadIdForMsg(msg);
      const replyOpts = {
        ...(threadId ? { messageThreadId: threadId } : {}),
        ...(msg.message_id ? { replyToMessageId: msg.message_id } : {}),
      };
      const cmd = botMentionCmd[1].toLowerCase();
      const body = cmd === "vault" || cmd === "roadmap" ? getVaultGuideText() : getCodexGuideText();
      await sendTelegramMessage(cfg, String(msg.chat.id), body, replyOpts);
      return;
    }
    await handleGroupOrTopicMessage(env, cfg, msg);
    return;
  }

  // --- Личные сообщения (ЛС) ---
  const chatId = String(msg.chat.id);
  const userId = String(msg.from?.id || chatId);
  const firstName = String(msg.from?.first_name || "").trim();
  const rawText = String(msg.text || msg.caption || "").trim();

  // Команда администратора для ответа пользователю: /reply <chat_id> <текст>
  if (rawText.startsWith("/reply ") && isAdminUser(cfg, userId, chatId)) {
    const match = rawText.match(/^\/reply\s+(-?\d+)\s+([\s\S]+)$/);
    if (!match) {
      await sendTelegramMessage(cfg, chatId, "Формат: /reply <chat_id> <текст ответа>");
      return;
    }
    const [, targetChatId, replyBody] = match;
    await sendTelegramMessage(
      cfg,
      targetChatId,
      `💬 Ответ разработчика DARKVAULT:\n\n${replyBody.trim()}`,
      mainReplyKeyboard()
    );
    await sendTelegramMessage(cfg, chatId, `✅ Ответ отправлен пользователю ${targetChatId}.`);
    return;
  }

  // Команда администратора /post [текст] для ручной публикации обновления со скриншотами
  const postCmdMatch = rawText.match(/^\/post(?:@[a-zA-Z0-9_]+)?(?:\s+([\s\S]+))?$/i);
  if (postCmdMatch) {
    await startAdminPostCommand(env, cfg, msg, userId, chatId, postCmdMatch[1] || "");
    return;
  }

  // Прямой анонс в канал (только для администратора): /channel <текст>
  const channelCmdMatch = rawText.match(/^\/channel(?:@[a-zA-Z0-9_]+)?(?:\s+([\s\S]+))?$/i);
  if (channelCmdMatch) {
    if (!isAdminUser(cfg, userId, chatId)) {
      await sendTelegramMessage(cfg, chatId, "⛔ Команда /channel доступна только администратору бота.");
      return;
    }
    if (!cfg.channelId) {
      await sendTelegramMessage(
        cfg,
        chatId,
        "⚠️ Канал не настроен: задайте секрет TELEGRAM_CHANNEL_ID (узнать ID можно командой /channel_id внутри канала)."
      );
      return;
    }
    const postBody = String(channelCmdMatch[1] || "").trim();
    if (!postBody) {
      await sendTelegramMessage(cfg, chatId, "Формат: /channel <текст анонса для канала>");
      return;
    }
    const res = await sendTelegramMessage(cfg, cfg.channelId, postBody);
    if (res?.ok) {
      await sendTelegramMessage(cfg, chatId, "✅ Анонс успешно опубликован в Telegram-канал.");
    } else {
      const hint = describeTelegramPermissionError(res?.status ?? 0, res?.rawText || "");
      await sendTelegramMessage(cfg, chatId, `⚠️ Не удалось опубликовать в канал.\n${hint}`);
    }
    return;
  }

  // Публикация структурированного дайджеста в канал (только для администратора): /digest
  if (/^\/digest(?:@[a-zA-Z0-9_]+)?$/i.test(rawText)) {
    if (!isAdminUser(cfg, userId, chatId)) {
      await sendTelegramMessage(cfg, chatId, "⛔ Команда /digest доступна только администратору бота.");
      return;
    }
    if (!cfg.channelId) {
      await sendTelegramMessage(
        cfg,
        chatId,
        "⚠️ Канал не настроен: задайте секрет TELEGRAM_CHANNEL_ID (команда /channel_id внутри канала)."
      );
      return;
    }
    const res = await sendTelegramMessage(cfg, cfg.channelId, getChannelDigestText(cfg));
    if (res?.ok) {
      await sendTelegramMessage(cfg, chatId, "✅ Дайджест DARKVAULT опубликован в канал.");
    } else {
      const hint = describeTelegramPermissionError(res?.status ?? 0, res?.rawText || "");
      await sendTelegramMessage(cfg, chatId, `⚠️ Не удалось опубликовать дайджест в канал.\n${hint}`);
    }
    return;
  }

  // Подсказка по /topic_id, если вызвали в ЛС
  if (/^\/topic_id(?:@[a-zA-Z0-9_]+)?$/i.test(rawText)) {
    await sendTelegramMessage(
      cfg,
      chatId,
      "Отправьте /topic_id прямо внутри нужной темы супергруппы (например, в ветке «Обновления»), чтобы получить TELEGRAM_GROUP_ID и TELEGRAM_UPDATES_TOPIC_ID."
    );
    return;
  }

  const action = normalizeMenuAction(rawText);
  if (action) {
    await handleAction(env, cfg, chatId, userId, firstName, action);
    return;
  }

  const state = await getUserState(env, userId);
  if (state?.mode === "awaiting_post" && isAdminUser(cfg, userId, chatId)) {
    await handleAdminPostDraftInput(env, cfg, msg, userId, chatId, rawText);
    return;
  }

  if (state?.mode === "awaiting_feedback") {
    await handleFeedbackSubmission(env, cfg, msg, userId, chatId);
    return;
  }

  if (rawText) {
    const aiAnswer = await askGeminiAssistant(cfg, rawText);
    if (aiAnswer) {
      if (state?.mode === "awaiting_question") {
        await clearUserState(env, userId);
      }
      await sendTelegramMessage(cfg, chatId, aiAnswer, mainReplyKeyboard());
      return;
    }
  }

  if (state?.mode === "awaiting_question") {
    await clearUserState(env, userId);
  }

  const fallbackText = cfg.geminiApiKey
    ? `Сейчас ИИ-ассистент временно недоступен. Пожалуйста, воспользуйтесь кнопками меню ниже или нажмите «${BTN.BUG_IDEA}», чтобы написать разработчику напрямую.`
    : `Я помогу скачать DARKVAULT, найти моды или передать сообщение разработчику.\n\nВыберите раздел в меню ниже или нажмите «${BTN.BUG_IDEA}», если хотите задать вопрос автору игры напрямую.`;
  await sendTelegramMessage(cfg, chatId, fallbackText, mainReplyKeyboard());
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    const cfg = resolveTgWorkerConfig(env);

    if (request.method === "GET") {
      return jsonResponse({
        ok: true,
        service: "darkvault-telegram-worker",
        botUsername: cfg.botUsername,
        webhookUrl: cfg.webhookUrl,
        kvEnabled: Boolean(env?.BOT_KV),
        geminiEnabled: Boolean(cfg.geminiApiKey),
        requireModeration: cfg.requireModeration,
        channelConfigured: Boolean(cfg.channelId),
        groupConfigured: Boolean(cfg.groupId),
        updatesTopicId: cfg.updatesTopicId,
        path: url.pathname,
      });
    }

    if (request.method !== "POST") {
      return new Response("Method Not Allowed", { status: 405 });
    }

    // Защищённый HTTP-эндпоинт автопубликации обновлений (GitHub Actions / CI)
    if (url.pathname === "/api/publish-update") {
      return handlePublishUpdateHttp(request, env, cfg);
    }

    if (cfg.webhookSecret) {
      const providedSecret = request.headers.get("X-Telegram-Bot-Api-Secret-Token") || "";
      if (!timingSafeEqual(providedSecret, cfg.webhookSecret)) {
        return new Response("Unauthorized", { status: 401 });
      }
    }

    let update;
    try {
      update = await request.json();
    } catch (_) {
      return new Response("Bad Request", { status: 400 });
    }

    const work = processTelegramUpdate(env, cfg, update).catch((err) => {
      console.error("Telegram Worker unhandled error:", err instanceof Error ? err.message : String(err));
    });

    if (ctx && typeof ctx.waitUntil === "function") {
      ctx.waitUntil(work);
    } else {
      await work;
    }

    return jsonResponse({ ok: true });
  },
};
