/**
 * DARKVAULT («Подземелье Тьмы») — централизованное чтение и валидация переменных окружения.
 * Поддерживает безопасные дефолты для необязательных параметров и строгую проверку типов.
 * Никогда не логирует и не возвращает значения секретов в сообщениях об ошибках.
 */

export const DARKVAULT_DEFAULTS = Object.freeze({
  GEMINI_MODEL: "gemini-4-hydrogen",
  TELEGRAM_BOT_USERNAME: "darkvault_assistant_bot",
  TELEGRAM_WEBHOOK_URL: "https://darkvaultassistantbot.maksimpoliebko100.workers.dev/",
  TELEGRAM_ADMIN_ID: "7119488676",
  TELEGRAM_CHANNEL_ID: "",
  VK_GROUP_ID: "243946710",
  VK_GROUP_URL: "https://vk.com/club243946710",
  VK_CONFIRMATION: "0375280e",
  VK_ADMIN_USER_ID: "886852151",
  BOT_REQUIRE_MODERATION: false,
});

export const DARKVAULT_LINKS = Object.freeze({
  itch: "https://maksim426.itch.io/darkvault-game",
  site: "https://darkvault-1.ai.studio/",
  github: "https://github.com/Maksim426/DARKVAULT-GAME",
  releases: "https://github.com/Maksim426/DARKVAULT-GAME/releases/latest",
  vk: "https://vk.com/club243946710",
  tgChannel: "https://t.me/darkvault_game",
});

export function parseBoolEnv(value, fallback = false) {
  if (value === undefined || value === null || String(value).trim() === "") {
    return fallback;
  }
  const normalized = String(value).trim().toLowerCase();
  if (normalized === "true" || normalized === "1" || normalized === "yes" || normalized === "on") {
    return true;
  }
  if (normalized === "false" || normalized === "0" || normalized === "no" || normalized === "off") {
    return false;
  }
  return fallback;
}

export function isValidBoolString(value) {
  if (value === undefined || value === null || String(value).trim() === "") return true;
  const normalized = String(value).trim().toLowerCase();
  return ["true", "false", "1", "0", "yes", "no", "on", "off"].includes(normalized);
}

export function parseIdList(value, fallback = "") {
  const raw = value !== undefined && value !== null && String(value).trim() !== "" ? String(value) : String(fallback || "");
  return raw
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

export function normalizeTelegramUsername(value, fallback = DARKVAULT_DEFAULTS.TELEGRAM_BOT_USERNAME) {
  const raw = String(value ?? "").trim().replace(/^@+/, "");
  if (!raw) return fallback;
  return /^[a-zA-Z0-9_]{3,64}$/.test(raw) ? raw : null;
}

export function normalizeTelegramChannelId(value) {
  const raw = String(value ?? "").trim();
  if (!raw) return "";
  if (/^@[a-zA-Z0-9_]{4,64}$/.test(raw)) return raw;
  if (/^-100\d{5,20}$/.test(raw) || /^-?\d{5,20}$/.test(raw)) return raw;
  // Support t.me/channel links passed accidentally as channel ID
  const tmeMatch = raw.match(/^https?:\/\/t\.me\/([a-zA-Z0-9_]{4,64})\/?$/i);
  if (tmeMatch) return `@${tmeMatch[1]}`;
  return null;
}

export function validateHttpsUrl(value, allowedHostRegex, fallback = "") {
  const raw = String(value ?? "").trim();
  if (!raw) return fallback;
  try {
    const u = new URL(raw);
    if (u.protocol !== "https:") return null;
    if (allowedHostRegex && !allowedHostRegex.test(u.hostname)) return null;
    return u.toString();
  } catch (_) {
    return null;
  }
}

function readFirstNonEmpty(rawEnv, keys, fallback = "") {
  for (const key of keys) {
    const val = rawEnv?.[key];
    if (val !== undefined && val !== null && String(val).trim() !== "") {
      return String(val).trim();
    }
  }
  return fallback;
}

/**
 * Читает и валидирует переменные окружения DARKVAULT с безопасными дефолтами.
 * @param {Record<string, unknown>} rawEnv
 * @param {{ required?: string[] }} options
 */
export function resolveDarkVaultEnv(rawEnv = process.env, options = {}) {
  const required = Array.isArray(options.required) ? options.required : [];
  const errors = [];
  const warnings = [];

  const geminiApiKey = readFirstNonEmpty(rawEnv, ["GEMINI_API_KEY"], "");
  const rawGeminiModel = readFirstNonEmpty(rawEnv, ["GEMINI_MODEL"], DARKVAULT_DEFAULTS.GEMINI_MODEL);
  const geminiModel = /^[a-zA-Z0-9._-]{3,80}$/.test(rawGeminiModel)
    ? rawGeminiModel
    : (warnings.push("Некорректный GEMINI_MODEL — использовано значение по умолчанию."), DARKVAULT_DEFAULTS.GEMINI_MODEL);

  const telegramBotToken = readFirstNonEmpty(rawEnv, ["TELEGRAM_BOT_TOKEN", "BOT_TOKEN"], "");
  const rawTgUser = readFirstNonEmpty(rawEnv, ["TELEGRAM_BOT_USERNAME"], DARKVAULT_DEFAULTS.TELEGRAM_BOT_USERNAME);
  const telegramBotUsername = normalizeTelegramUsername(rawTgUser);
  if (!telegramBotUsername) {
    errors.push("TELEGRAM_BOT_USERNAME должен содержать корректный username бота (латиница, цифры, _).");
  }

  const rawWebhookUrl = readFirstNonEmpty(rawEnv, ["TELEGRAM_WEBHOOK_URL"], DARKVAULT_DEFAULTS.TELEGRAM_WEBHOOK_URL);
  const telegramWebhookUrl = validateHttpsUrl(rawWebhookUrl, null, DARKVAULT_DEFAULTS.TELEGRAM_WEBHOOK_URL);
  if (!telegramWebhookUrl) {
    errors.push("TELEGRAM_WEBHOOK_URL должен быть корректным HTTPS URL.");
  }

  const telegramWebhookSecret = readFirstNonEmpty(rawEnv, ["TELEGRAM_WEBHOOK_SECRET", "WEBHOOK_SECRET"], "");
  const telegramAdminId = readFirstNonEmpty(
    rawEnv,
    ["TELEGRAM_ADMIN_ID", "TELEGRAM_ADMIN_CHAT_ID", "ADMIN_ID"],
    DARKVAULT_DEFAULTS.TELEGRAM_ADMIN_ID
  );
  const telegramAdminIds = parseIdList(telegramAdminId, DARKVAULT_DEFAULTS.TELEGRAM_ADMIN_ID);
  for (const id of telegramAdminIds) {
    if (!/^-?\d{4,20}$/.test(id)) {
      errors.push("TELEGRAM_ADMIN_ID должен состоять из числовых Telegram ID (через запятую).");
      break;
    }
  }

  const rawChannelId = readFirstNonEmpty(rawEnv, ["TELEGRAM_CHANNEL_ID"], DARKVAULT_DEFAULTS.TELEGRAM_CHANNEL_ID);
  const telegramChannelId = normalizeTelegramChannelId(rawChannelId);
  if (telegramChannelId === null) {
    errors.push("TELEGRAM_CHANNEL_ID должен быть в формате @channel_username или числового ID (-100...).");
  }

  const vkGroupToken = readFirstNonEmpty(rawEnv, ["VK_GROUP_TOKEN"], "");
  const vkUserToken = readFirstNonEmpty(rawEnv, ["VK_USER_TOKEN"], "");
  const vkGroupId = readFirstNonEmpty(rawEnv, ["VK_GROUP_ID"], DARKVAULT_DEFAULTS.VK_GROUP_ID).replace(/^-/, "");
  if (!/^\d{1,20}$/.test(vkGroupId)) {
    errors.push("VK_GROUP_ID должен быть положительным числовым идентификатором сообщества ВКонтакте.");
  }

  const rawVkUrl = readFirstNonEmpty(rawEnv, ["VK_GROUP_URL"], DARKVAULT_DEFAULTS.VK_GROUP_URL);
  const vkGroupUrl = validateHttpsUrl(rawVkUrl, /^(?:www\.)?vk\.com$/i, DARKVAULT_DEFAULTS.VK_GROUP_URL);
  if (!vkGroupUrl) {
    errors.push("VK_GROUP_URL должен быть корректным HTTPS URL на домене vk.com.");
  }

  const vkConfirmation = readFirstNonEmpty(
    rawEnv,
    ["VK_CONFIRMATION", "VK_CONFIRMATION_TOKEN"],
    DARKVAULT_DEFAULTS.VK_CONFIRMATION
  );
  if (!vkConfirmation) {
    errors.push("VK_CONFIRMATION не может быть пустым.");
  }

  const vkSecret = readFirstNonEmpty(rawEnv, ["VK_SECRET"], "");
  const vkAdminUserId = readFirstNonEmpty(rawEnv, ["VK_ADMIN_USER_ID", "ADMIN_VK_ID"], DARKVAULT_DEFAULTS.VK_ADMIN_USER_ID);
  const vkAdminIds = parseIdList(vkAdminUserId, DARKVAULT_DEFAULTS.VK_ADMIN_USER_ID);
  for (const id of vkAdminIds) {
    if (!/^\d{1,20}$/.test(id)) {
      errors.push("VK_ADMIN_USER_ID должен состоять из числовых ID пользователей ВКонтакте.");
      break;
    }
  }

  const rawModeration = rawEnv?.BOT_REQUIRE_MODERATION;
  if (!isValidBoolString(rawModeration)) {
    warnings.push("BOT_REQUIRE_MODERATION имеет нестандартное значение — применено false по умолчанию.");
  }
  const botRequireModeration = parseBoolEnv(rawModeration, DARKVAULT_DEFAULTS.BOT_REQUIRE_MODERATION);

  const butlerApiKey = readFirstNonEmpty(rawEnv, ["BUTLER_API_KEY", "ITCH_API_KEY", "ITCHIO_API_KEY"], "");

  const env = {
    GEMINI_API_KEY: geminiApiKey,
    GEMINI_MODEL: geminiModel,
    TELEGRAM_BOT_TOKEN: telegramBotToken,
    TELEGRAM_BOT_USERNAME: telegramBotUsername || DARKVAULT_DEFAULTS.TELEGRAM_BOT_USERNAME,
    TELEGRAM_WEBHOOK_URL: telegramWebhookUrl || DARKVAULT_DEFAULTS.TELEGRAM_WEBHOOK_URL,
    TELEGRAM_WEBHOOK_SECRET: telegramWebhookSecret,
    TELEGRAM_ADMIN_ID: telegramAdminId,
    TELEGRAM_ADMIN_IDS: telegramAdminIds,
    TELEGRAM_CHANNEL_ID: telegramChannelId || "",
    VK_GROUP_TOKEN: vkGroupToken,
    VK_USER_TOKEN: vkUserToken,
    VK_GROUP_ID: vkGroupId,
    VK_GROUP_URL: vkGroupUrl || DARKVAULT_DEFAULTS.VK_GROUP_URL,
    VK_CONFIRMATION: vkConfirmation,
    VK_SECRET: vkSecret,
    VK_ADMIN_USER_ID: vkAdminUserId,
    VK_ADMIN_IDS: vkAdminIds,
    BOT_REQUIRE_MODERATION: botRequireModeration,
    BUTLER_API_KEY: butlerApiKey,
  };

  for (const key of required) {
    const val = env[key];
    if (val === undefined || val === null || String(val).trim() === "") {
      errors.push(`Отсутствует обязательная переменная окружения: ${key}`);
    }
  }

  if (!geminiApiKey) {
    warnings.push("GEMINI_API_KEY не задан — для анонсов и ответов ботов используется шаблонный режим.");
  }

  const capabilities = {
    aiMode: geminiApiKey ? "gemini" : "template_engine",
    telegramMode: telegramBotToken ? "live" : "local_simulator",
    vkMode: vkGroupToken ? "live" : "local_simulator",
    itchMode: butlerApiKey ? "butler_auto" : "github_releases_only",
    webhookSecurityMode: telegramWebhookSecret ? "token_verified" : "local_dev",
    vkSecurityMode: vkSecret ? "secret_verified" : "confirmation_only",
  };

  return {
    valid: errors.length === 0,
    errors,
    warnings,
    capabilities,
    env,
  };
}

export function assertValidEnv(rawEnv = process.env, required = []) {
  const result = resolveDarkVaultEnv(rawEnv, { required });
  if (!result.valid) {
    throw new Error(result.errors.join("; "));
  }
  return result;
}
