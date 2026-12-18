import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";
import { DEFAULT_MODS, parseModMetadata, validatePythonLikeSyntax } from "./web_mod_editor.mjs";
import {
  SUBMISSION_LIMITS,
  sanitizeSubmissionFilename,
  validateModSubmissionPayload,
  buildGameReadyModFile,
  getCategoryLabel,
  getStatusLabel,
  generateSubmissionId,
} from "./web_mod_moderation.mjs";

const COMMUNITY_SEED_FILENAMES = new Set([
  "abyss_vortex_pack.py",
  "coop_sync_blessings.py",
  "stealth_phantom_challenge.py",
  "lantern_warden_pact.py",
  "echo_ricochet_arsenal.py",
  "iron_bastion_protocol.py",
  "void_blink_relic.py",
  "alchemist_loot_forge.py",
]);

export const MAX_BOT_DOC_BYTES = 64 * 1024;
export const SUPPORT_TICKET_PATTERN = /^DV-[A-F0-9]{8}$/;

function inferSeedCategory(filename) {
  const fn = String(filename || "").toLowerCase();
  if (fn.includes("coop")) return "coop";
  if (fn.includes("bastion")) return "hero";
  if (fn.includes("relic") || fn.includes("arsenal") || fn.includes("forge")) return "item";
  return "gameplay";
}

function normalizeModTags(rawTags, category = "other", hooks = []) {
  const list = Array.isArray(rawTags)
    ? rawTags
    : typeof rawTags === "string"
    ? rawTags.split(/[,;#]+/)
    : [];
  const cleaned = [];
  for (const item of list) {
    const tag = String(item || "")
      .trim()
      .toLowerCase()
      .replace(/[^a-z0-9а-яё_\-]/gi, "")
      .slice(0, 18);
    if (tag && !cleaned.includes(tag)) cleaned.push(tag);
    if (cleaned.length >= 6) break;
  }
  if (!cleaned.length) {
    const catTag = String(category || "other").toLowerCase();
    if (catTag && catTag !== "other") cleaned.push(catTag);
    if (Array.isArray(hooks) && hooks.includes("on_register")) cleaned.push("items");
    if (Array.isArray(hooks) && hooks.some((h) => String(h).includes("room"))) cleaned.push("rooms");
  }
  return cleaned.slice(0, 6);
}

export function computeModPackageSha256(code = "") {
  return crypto.createHash("sha256").update(String(code || ""), "utf8").digest("hex");
}

export function buildModPackageBundle(mod) {
  const readyCode = buildGameReadyModFile(mod);
  const sha256 = computeModPackageSha256(readyCode);
  return {
    schema: "darkvault-dvmod-v2",
    id: mod.id,
    filename: sanitizeSubmissionFilename(mod.filename),
    title: mod.title,
    authorName: mod.authorName,
    category: mod.category || "other",
    version: mod.version || "1.0",
    description: mod.description || "",
    tags: normalizeModTags(mod.tags, mod.category, mod.hooks),
    hooks: Array.isArray(mod.hooks) ? mod.hooks : [],
    sha256,
    manifestValid: Boolean(readyCode && Array.isArray(mod.hooks)),
    createdAtMs: Number(mod.createdAtMs || 0),
    updatedAtMs: Number(mod.updatedAtMs || Date.now()),
    code: readyCode,
  };
}

function enrichModRecord(m) {
  const ratingsMap = m.ratingsByUser && typeof m.ratingsByUser === "object" ? m.ratingsByUser : {};
  const vals = Object.values(ratingsMap)
    .map((v) => Math.max(1, Math.min(5, Math.round(Number(v) || 0))))
    .filter((v) => v >= 1 && v <= 5);
  const ratingCount = vals.length > 0 ? vals.length : Math.max(0, Number(m.ratingCount) || 0);
  const ratingSum = vals.length > 0 ? vals.reduce((a, b) => a + b, 0) : Math.max(0, Number(m.ratingSum) || 0);
  const ratingAvg = ratingCount > 0 ? Math.round((ratingSum / ratingCount) * 10) / 10 : 0;
  const tags = normalizeModTags(m.tags, m.category, m.hooks);
  const history = Array.isArray(m.history) ? m.history : [];
  const packageSha256 = m.packageSha256 || computeModPackageSha256(m.code || "");
  return {
    ...m,
    tags,
    ratingCount,
    ratingSum,
    ratingAvg,
    historyCount: history.length,
    manifestValid: Boolean(m.code && Array.isArray(m.hooks)),
    packageSha256,
  };
}

function createSeededMods() {
  return DEFAULT_MODS.filter((m) => COMMUNITY_SEED_FILENAMES.has(m.filename)).map((m) => {
    const syn = validatePythonLikeSyntax(m.code);
    const verMatch = m.code.match(/["']version["']\s*:\s*["']([^"'\n]+)["']/);
    const authorMatch = m.code.match(/["']author["']\s*:\s*["']([^"'\n]+)["']/);
    const category = inferSeedCategory(m.filename);
    return {
      id: `seed_${m.filename.replace(/\.py$/i, "")}`,
      authorName: authorMatch ? authorMatch[1] : "DarkVault",
      title: m.title,
      filename: m.filename,
      category,
      version: verMatch ? verMatch[1] : "1.0",
      description: m.desc,
      moderatorNote: "",
      tags: normalizeModTags([], category, syn.hooks),
      code: m.code,
      hooks: syn.hooks,
      status: "approved",
      source: "seed",
      sourceUserId: "darkvault_official",
      reviewComment: "",
      createdAtMs: 1,
      updatedAtMs: 1,
      downloads: 0,
      ratingsByUser: {},
      history: [],
      packageSha256: computeModPackageSha256(m.code),
      isSeed: true,
    };
  });
}

export function resolveSafeDbPath(dataDir = path.resolve("data")) {
  const baseDir = path.resolve(dataDir);
  const target = path.resolve(baseDir, "darkvault_bot_db.json");
  if (!target.startsWith(baseDir + path.sep)) {
    throw new Error("Unsafe database path");
  }
  return { baseDir, dbPath: target };
}

export function createBotStore(dataDir = path.resolve("data")) {
  const { baseDir, dbPath } = resolveSafeDbPath(dataDir);

  function loadState() {
    let parsed = null;
    try {
      if (fs.existsSync(dbPath)) {
        const raw = fs.readFileSync(dbPath, "utf8");
        parsed = JSON.parse(raw);
      }
    } catch (_) {
      parsed = null;
    }

    const existingMods = Array.isArray(parsed?.mods) ? parsed.mods : [];
    const seenIds = new Set(existingMods.map((m) => String(m?.id || "")));
    const seeded = createSeededMods().filter((s) => !seenIds.has(s.id));
    const mods = [...existingMods, ...seeded].filter(
      (m) => m && typeof m === "object" && typeof m.id === "string" && typeof m.code === "string"
    );
    const tickets = Array.isArray(parsed?.tickets)
      ? parsed.tickets.filter((t) => t && typeof t === "object" && typeof t.id === "string")
      : [];
    const sessions =
      parsed?.sessions && typeof parsed.sessions === "object" && !Array.isArray(parsed.sessions)
        ? parsed.sessions
        : {};

    return { mods, tickets, sessions };
  }

  function saveState(state) {
    fs.mkdirSync(baseDir, { recursive: true });
    const tmpPath = path.resolve(baseDir, `darkvault_bot_db.${process.pid}.${Date.now()}.tmp`);
    if (!tmpPath.startsWith(baseDir + path.sep)) {
      throw new Error("Unsafe temp database path");
    }
    const payload = JSON.stringify(
      {
        mods: Array.isArray(state.mods) ? state.mods : [],
        tickets: Array.isArray(state.tickets) ? state.tickets : [],
        sessions: state.sessions && typeof state.sessions === "object" ? state.sessions : {},
      },
      null,
      2
    );
    fs.writeFileSync(tmpPath, payload, "utf8");
    fs.renameSync(tmpPath, dbPath);
  }

  function listMods({ status = "approved", query = "", category = "all" } = {}) {
    const state = loadState();
    const q = String(query || "").trim().toLowerCase();
    const cat = String(category || "all").trim().toLowerCase();
    return state.mods
      .map(enrichModRecord)
      .filter((m) => (status === "all" ? true : m.status === status))
      .filter((m) => (cat === "all" || !cat ? true : String(m.category || "other").toLowerCase() === cat))
      .filter((m) => {
        if (!q) return true;
        return (
          String(m.title || "").toLowerCase().includes(q) ||
          String(m.filename || "").toLowerCase().includes(q) ||
          String(m.description || "").toLowerCase().includes(q) ||
          String(m.authorName || "").toLowerCase().includes(q) ||
          (Array.isArray(m.tags) && m.tags.some((t) => String(t).toLowerCase().includes(q)))
        );
      })
      .sort((a, b) => (b.updatedAtMs || b.createdAtMs || 0) - (a.updatedAtMs || a.createdAtMs || 0));
  }

  function getModByIdOrFilename(idOrName) {
    const key = String(idOrName || "").trim().toLowerCase();
    if (!key) return null;
    const state = loadState();
    const found =
      state.mods.find(
        (m) => String(m.id || "").toLowerCase() === key || String(m.filename || "").toLowerCase() === key
      ) || null;
    return found ? enrichModRecord(found) : null;
  }

  function recordDownload(modId) {
    const state = loadState();
    let found = null;
    state.mods = state.mods.map((m) => {
      if (m.id !== modId) return m;
      found = { ...m, downloads: (Number(m.downloads) || 0) + 1 };
      return found;
    });
    if (found) saveState(state);
    return found ? enrichModRecord(found) : null;
  }

  function rateMod(modId, userKey, starsRaw) {
    const stars = Math.round(Number(starsRaw));
    if (!Number.isFinite(stars) || stars < 1 || stars > 5) {
      return { ok: false, status: 400, error: "Оценка должна быть от 1 до 5." };
    }
    const cleanKey = String(userKey || "anon").trim().slice(0, 80) || "anon";
    const state = loadState();
    let found = null;
    state.mods = state.mods.map((m) => {
      if (m.id !== modId && String(m.filename || "").toLowerCase() !== String(modId || "").toLowerCase()) {
        return m;
      }
      const nextRatings = {
        ...(m.ratingsByUser && typeof m.ratingsByUser === "object" ? m.ratingsByUser : {}),
        [cleanKey]: stars,
      };
      found = { ...m, ratingsByUser: nextRatings };
      return found;
    });
    if (!found) return { ok: false, status: 404, error: "Мод не найден." };
    saveState(state);
    return { ok: true, mod: enrichModRecord(found) };
  }

  function rollbackMod(modId, { actorUid = "", isAdmin = false, versionIndex = 0 } = {}) {
    const state = loadState();
    const idx = state.mods.findIndex(
      (m) => m.id === modId || String(m.filename || "").toLowerCase() === String(modId || "").toLowerCase()
    );
    if (idx < 0) return { ok: false, status: 404, error: "Мод не найден." };
    const mod = state.mods[idx];
    const owner = String(mod.sourceUserId || "");
    if (!isAdmin && owner && owner !== "web_portal" && actorUid !== owner) {
      return { ok: false, status: 403, error: "Откатить версию может только автор или администратор." };
    }
    const history = Array.isArray(mod.history) ? [...mod.history] : [];
    const targetIdx = Math.max(0, Math.min(history.length - 1, Math.trunc(Number(versionIndex) || 0)));
    if (!history.length || !history[targetIdx]) {
      return { ok: false, status: 400, error: "Для этого мода нет сохранённых предыдущих версий." };
    }
    const snap = history.splice(targetIdx, 1)[0];
    const currentSnapshot = {
      title: mod.title,
      version: mod.version,
      description: mod.description,
      tags: normalizeModTags(mod.tags, mod.category, mod.hooks),
      code: mod.code,
      hooks: mod.hooks,
      updatedAtMs: mod.updatedAtMs,
    };
    const nextHistory = [currentSnapshot, ...history].slice(0, 5);
    const restored = {
      ...mod,
      title: snap.title || mod.title,
      version: snap.version || mod.version,
      description: snap.description || mod.description,
      tags: normalizeModTags(snap.tags || mod.tags, mod.category, snap.hooks || mod.hooks),
      code: snap.code || mod.code,
      hooks: Array.isArray(snap.hooks) ? snap.hooks : mod.hooks,
      packageSha256: computeModPackageSha256(snap.code || mod.code),
      history: nextHistory,
      updatedAtMs: Date.now(),
    };
    state.mods[idx] = restored;
    saveState(state);
    return { ok: true, mod: enrichModRecord(restored) };
  }

  function publishMod(rawInput, meta = {}) {
    const check = validateModSubmissionPayload(rawInput);
    if (!check.valid) {
      return { ok: false, errors: check.errors };
    }
    const state = loadState();
    const now = Date.now();
    const requireModeration = String(meta.requireModeration ?? process.env.BOT_REQUIRE_MODERATION ?? "false").toLowerCase() === "true";
    const status = meta.forceStatus || (requireModeration ? "pending" : "approved");
    const norm = check.normalized;
    const tags = normalizeModTags(rawInput?.tags, norm.category, norm.hooks);

    const existingIdx = state.mods.findIndex(
      (m) => !m.isSeed && String(m.filename || "").toLowerCase() === norm.filename.toLowerCase()
    );
    const existing = existingIdx >= 0 ? state.mods[existingIdx] : null;
    const history = existing
      ? [
          {
            title: existing.title,
            version: existing.version,
            description: existing.description,
            tags: normalizeModTags(existing.tags, existing.category, existing.hooks),
            code: existing.code,
            hooks: existing.hooks,
            updatedAtMs: existing.updatedAtMs || now,
          },
          ...(Array.isArray(existing.history) ? existing.history : []),
        ].slice(0, 5)
      : [];

    const record = {
      id: existing ? existing.id : generateSubmissionId(norm.filename),
      title: norm.title,
      filename: norm.filename,
      authorName: norm.authorName,
      category: norm.category,
      version: norm.version,
      description: norm.description,
      moderatorNote: norm.moderatorNote || "",
      tags,
      code: norm.code,
      hooks: norm.hooks,
      status,
      source: String(meta.source || "web"),
      sourceUserId: String(meta.sourceUserId || existing?.sourceUserId || ""),
      sourceChatId: String(meta.sourceChatId || existing?.sourceChatId || ""),
      reviewComment: existing ? existing.reviewComment || "" : "",
      createdAtMs: existing ? existing.createdAtMs || now : now,
      updatedAtMs: now,
      downloads: existing ? Number(existing.downloads) || 0 : 0,
      ratingsByUser: existing?.ratingsByUser && typeof existing.ratingsByUser === "object" ? existing.ratingsByUser : {},
      history,
      packageSha256: computeModPackageSha256(norm.code),
      isSeed: false,
    };

    if (existingIdx >= 0) {
      state.mods[existingIdx] = record;
    } else {
      state.mods.unshift(record);
    }
    saveState(state);
    return { ok: true, mod: enrichModRecord(record) };
  }

  function setModStatus(modId, status, reviewComment = "") {
    if (!["pending", "approved", "changes_requested", "rejected"].includes(status)) {
      return null;
    }
    const state = loadState();
    let updated = null;
    state.mods = state.mods.map((m) => {
      if (m.id !== modId) return m;
      updated = {
        ...m,
        status,
        reviewComment: String(reviewComment || "").trim().slice(0, SUBMISSION_LIMITS.reviewComment.max),
        updatedAtMs: Date.now(),
      };
      return updated;
    });
    if (updated) saveState(state);
    return updated ? enrichModRecord(updated) : null;
  }

  function createSupportTicket({
    platform = "web",
    userId = "",
    chatId = "",
    userName = "Игрок",
    authorTag = "",
    category = "bug",
    subject = "Обращение в поддержку",
    message = "",
    crashLog = "",
  }) {
    const cleanName = String(userName || "").trim().slice(0, 60) || "Игрок";
    const cleanSubject = String(subject || "").trim().slice(0, 120) || "Поддержка DarkVault";
    const cleanMessage = String(message || "").trim().slice(0, 2000);
    if (cleanMessage.length < 5) {
      return { ok: false, error: "Опишите проблему или вопрос (минимум 5 символов)." };
    }
    const cleanCat = ["bug", "account", "mods", "report"].includes(String(category || "").toLowerCase())
      ? String(category).toLowerCase()
      : "bug";
    const cleanCrashLog = String(crashLog || "").trim().slice(0, 16384);
    const now = Date.now();
    const ticketId = `DV-${crypto.randomBytes(4).toString("hex").toUpperCase()}`;
    const ticket = {
      id: ticketId,
      platform: ["telegram", "vk", "web", "game_client"].includes(platform) ? platform : "web",
      userId: String(userId || "").slice(0, 80),
      chatId: String(chatId || "").slice(0, 80),
      userName: cleanName,
      authorTag: String(authorTag || "").trim().slice(0, 16),
      category: cleanCat,
      subject: cleanSubject,
      message: cleanMessage,
      crashLog: cleanCrashLog,
      hasCrashLog: Boolean(cleanCrashLog),
      status: "open",
      replyText: "",
      repliedBy: "",
      repliedAtMs: 0,
      messages: [
        {
          id: `msg_${crypto.randomBytes(4).toString("hex")}`,
          senderRole: "user",
          authorName: cleanName,
          text: cleanMessage,
          createdAtMs: now,
        },
      ],
      createdAtMs: now,
      updatedAtMs: now,
    };
    const state = loadState();
    state.tickets.unshift(ticket);
    if (state.tickets.length > 500) {
      state.tickets = state.tickets.slice(0, 500);
    }
    saveState(state);
    return { ok: true, ticket };
  }

  function getSupportTicket(ticketId) {
    const key = String(ticketId || "").trim().toUpperCase();
    if (!SUPPORT_TICKET_PATTERN.test(key)) return null;
    const state = loadState();
    const found = state.tickets.find((t) => t.id === key);
    if (!found) return null;
    if (!Array.isArray(found.messages) || !found.messages.length) {
      found.messages = [
        {
          id: "msg_init",
          senderRole: "user",
          authorName: found.userName || "Игрок",
          text: found.message || "",
          createdAtMs: found.createdAtMs || 0,
        },
      ];
      if (found.replyText) {
        found.messages.push({
          id: "msg_reply",
          senderRole: "admin",
          authorName: found.repliedBy || "Администратор",
          text: found.replyText,
          createdAtMs: found.repliedAtMs || found.updatedAtMs || 0,
        });
      }
    }
    return found;
  }

  function listOpenSupportTickets() {
    const state = loadState();
    return state.tickets.filter((t) => t.status === "open" || t.status === "in_progress");
  }

  function listUserSupportTickets(userId) {
    const uid = String(userId || "").trim();
    if (!uid) return [];
    const state = loadState();
    return state.tickets
      .filter((t) => String(t.userId || "") === uid)
      .sort((a, b) => (b.updatedAtMs || b.createdAtMs || 0) - (a.updatedAtMs || a.createdAtMs || 0));
  }

  function listAllSupportTickets({ status = "all", category = "all" } = {}) {
    const state = loadState();
    return state.tickets
      .filter((t) => (status === "all" || !status ? true : t.status === status))
      .filter((t) => (category === "all" || !category ? true : (t.category || "bug") === category))
      .sort((a, b) => (b.updatedAtMs || b.createdAtMs || 0) - (a.updatedAtMs || a.createdAtMs || 0));
  }

  function replySupportTicket(ticketId, replyText, repliedBy = "Администратор") {
    const key = String(ticketId || "").trim().toUpperCase();
    const cleanReply = String(replyText || "").trim().slice(0, 1500);
    if (!SUPPORT_TICKET_PATTERN.test(key) || !cleanReply) return null;
    const state = loadState();
    let updated = null;
    const now = Date.now();
    state.tickets = state.tickets.map((t) => {
      if (t.id !== key) return t;
      const msgs = Array.isArray(t.messages) && t.messages.length
        ? [...t.messages]
        : [{ id: "msg_init", senderRole: "user", authorName: t.userName || "Игрок", text: t.message || "", createdAtMs: t.createdAtMs || now }];
      msgs.push({
        id: `msg_${crypto.randomBytes(4).toString("hex")}`,
        senderRole: "admin",
        authorName: String(repliedBy || "Администратор").slice(0, 60),
        text: cleanReply,
        createdAtMs: now,
      });
      updated = {
        ...t,
        status: "answered",
        replyText: cleanReply,
        repliedBy: String(repliedBy || "Администратор").slice(0, 60),
        repliedAtMs: now,
        messages: msgs,
        updatedAtMs: now,
      };
      return updated;
    });
    if (updated) saveState(state);
    return updated;
  }

  function addSupportMessage(ticketId, { senderRole = "user", authorName = "Игрок", text = "", nextStatus = "" } = {}) {
    const key = String(ticketId || "").trim().toUpperCase();
    const cleanText = String(text || "").trim().slice(0, 2000);
    if (!SUPPORT_TICKET_PATTERN.test(key) || !cleanText) return null;
    const role = senderRole === "admin" ? "admin" : "user";
    const state = loadState();
    let updated = null;
    const now = Date.now();
    state.tickets = state.tickets.map((t) => {
      if (t.id !== key) return t;
      const msgs = Array.isArray(t.messages) && t.messages.length
        ? [...t.messages]
        : [{ id: "msg_init", senderRole: "user", authorName: t.userName || "Игрок", text: t.message || "", createdAtMs: t.createdAtMs || now }];
      msgs.push({
        id: `msg_${crypto.randomBytes(4).toString("hex")}`,
        senderRole: role,
        authorName: String(authorName || "Игрок").slice(0, 60),
        text: cleanText,
        createdAtMs: now,
      });
      let status = t.status || "open";
      if (nextStatus && ["open", "in_progress", "closed", "answered"].includes(nextStatus)) {
        status = nextStatus;
      } else if (role === "admin" && status === "open") {
        status = "in_progress";
      } else if (role === "user" && (status === "closed" || status === "answered")) {
        status = "open";
      }
      updated = {
        ...t,
        status,
        ...(role === "admin"
          ? {
              replyText: cleanText,
              repliedBy: String(authorName || "Администратор").slice(0, 60),
              repliedAtMs: now,
            }
          : {}),
        messages: msgs,
        updatedAtMs: now,
      };
      return updated;
    });
    if (updated) saveState(state);
    return updated;
  }

  function updateSupportTicketStatus(ticketId, status) {
    const key = String(ticketId || "").trim().toUpperCase();
    const st = String(status || "").trim().toLowerCase();
    if (!SUPPORT_TICKET_PATTERN.test(key) || !["open", "in_progress", "closed", "answered"].includes(st)) {
      return null;
    }
    const state = loadState();
    let updated = null;
    state.tickets = state.tickets.map((t) => {
      if (t.id !== key) return t;
      updated = { ...t, status: st, updatedAtMs: Date.now() };
      return updated;
    });
    if (updated) saveState(state);
    return updated;
  }

  function getSession(platform, userId) {
    const state = loadState();
    const key = `${platform}:${userId}`;
    return state.sessions[key] || { step: "idle", draft: {} };
  }

  function setSession(platform, userId, session) {
    const state = loadState();
    const key = `${platform}:${userId}`;
    if (!session || session.step === "idle") {
      delete state.sessions[key];
    } else {
      state.sessions[key] = {
        step: session.step,
        draft: session.draft || {},
        updatedAtMs: Date.now(),
      };
    }
    saveState(state);
  }

  return {
    dbPath,
    listMods,
    getModByIdOrFilename,
    recordDownload,
    rateMod,
    rollbackMod,
    publishMod,
    setModStatus,
    createSupportTicket,
    getSupportTicket,
    listOpenSupportTickets,
    listUserSupportTickets,
    listAllSupportTickets,
    replySupportTicket,
    addSupportMessage,
    updateSupportTicketStatus,
    getSession,
    setSession,
  };
}

export function isValidVkDocUrl(rawUrl) {
  try {
    const parsed = new URL(String(rawUrl || ""));
    if (parsed.protocol !== "https:") return false;
    return /^(?:[a-z0-9-]+\.)?(?:vk\.com|userapi\.com|vkuser\.net)$/i.test(parsed.hostname);
  } catch (_) {
    return false;
  }
}

export function isBotAdmin(platform, userId, chatId, env = process.env) {
  const uid = String(userId || "").trim();
  const cid = String(chatId || "").trim();
  if (platform === "telegram") {
    const admins = String(env.TELEGRAM_ADMIN_CHAT_ID || "")
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    return admins.some((id) => id === uid || id === cid);
  }
  if (platform === "vk") {
    const admins = String(env.VK_ADMIN_USER_ID || "")
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    return admins.some((id) => id === uid || id === cid);
  }
  return false;
}

export function formatModCatalogMessage(mods, query = "") {
  if (!mods.length) {
    return query
      ? `По запросу «${query}» моды не найдены.`
      : "Каталог модов пока пуст. Отправьте /publish, чтобы добавить первый мод!";
  }
  const lines = [
    query ? `Моды по запросу «${query}»:` : `Каталог модов DarkVault (${mods.length}):`,
    "",
  ];
  for (const mod of mods.slice(0, 8)) {
    lines.push(`- ${mod.title} (${mod.filename}) — v${mod.version}`);
    lines.push(`  Автор: ${mod.authorName} · ${getCategoryLabel(mod.category)} · Скачиваний: ${mod.downloads || 0}`);
    lines.push(`  ${mod.description}`);
    lines.push(`  Скачать: /download ${mod.filename}`);
  }
  return lines.join("\n");
}

export function handleIncomingBotUpdate(store, update, env = process.env) {
  const platform = update.platform === "vk" ? "vk" : "telegram";
  const userId = String(update.userId || "");
  const chatId = String(update.chatId || userId);
  const userName = String(update.userName || "Игрок").trim() || "Игрок";
  const text = String(update.text || "").trim();
  const callbackData = String(update.callbackData || "").trim();
  const doc = update.document || null;
  const adminUser = isBotAdmin(platform, userId, chatId, env);

  const siteUrl = "https://darkvault-1.ai.studio/";
  const tgChannelUrl = "https://t.me/darkvault_game";
  const responses = [];
  const adminAlerts = [];

  const mainKeyboard = {
    type: "main",
    buttons: [
      { label: "Скачать и запуск", action: "cmd:download_info" },
      { label: "Сайт и моды", action: "cmd:site" },
      { label: "О проекте", action: "cmd:about" },
      { label: "Баг или идея", action: "cmd:support" },
      { label: "Каталог модов", action: "cmd:mods" },
      { label: "Опубликовать мод", action: "cmd:publish" },
      { label: "Канал Telegram", url: tgChannelUrl },
      { label: "Сайт DarkVault", url: siteUrl },
    ],
  };

  function reply(msgText, extra = {}) {
    responses.push({ chatId, text: msgText, ...extra });
  }

  function normalizeCommand(raw) {
    const low = raw.toLowerCase().trim();
    if (
      raw === "/start" ||
      raw === "/menu" ||
      raw === "/help" ||
      low === "начать" ||
      low === "меню" ||
      low === "помощь" ||
      callbackData === "cmd:menu"
    ) {
      return "menu";
    }
    if (raw === "/cancel" || low === "отмена" || callbackData === "cmd:cancel") {
      return "cancel";
    }
    if (
      raw.startsWith("/download_info") ||
      raw.startsWith("/apk") ||
      raw.startsWith("/exe") ||
      raw.startsWith("/linux") ||
      raw.startsWith("/builds") ||
      raw.startsWith("/releases") ||
      callbackData === "cmd:download_info" ||
      low === "скачать и запуск" ||
      low === "apk" ||
      low === "exe" ||
      low === "linux" ||
      low === "сборки" ||
      low === "запуск" ||
      low === "управление" ||
      low.includes("как скачать") ||
      low.includes("как запустить") ||
      low.includes("горячие клавиши") ||
      low.includes("клавиши")
    ) {
      return "download_info";
    }
    if (
      raw.startsWith("/about") ||
      callbackData === "cmd:about" ||
      low === "о проекте" ||
      low.includes("сколько") ||
      low.includes("геро") ||
      low.includes("артефакт") ||
      low.includes("босс") ||
      low.includes("лор") ||
      low.includes("фонар") ||
      low.includes("свет") ||
      low.includes("освещен") ||
      low.includes("движок") ||
      low.includes("что за игра")
    ) {
      return "about";
    }
    if (
      raw.startsWith("/site") ||
      callbackData === "cmd:site" ||
      low === "сайт и моды" ||
      low.includes("community_mods") ||
      low.includes("как установить мод")
    ) {
      return "site_mods";
    }
    if (
      raw.startsWith("/mods") ||
      raw.startsWith("/catalog") ||
      low === "каталог" ||
      low === "каталог модов" ||
      callbackData === "cmd:mods"
    ) {
      return "mods";
    }
    if (raw.startsWith("/download") || low.startsWith("скачать ") || callbackData.startsWith("dl:")) {
      return "download";
    }
    if (raw === "/publish" || low === "опубликовать" || low === "опубликовать мод" || callbackData === "cmd:publish") {
      return "publish";
    }
    if (
      raw.startsWith("/support") ||
      low === "поддержка" ||
      low === "баг или идея" ||
      low === "баг" ||
      low === "идея" ||
      low.includes("сообщить о баге") ||
      callbackData === "cmd:support"
    ) {
      return "support";
    }
    if (raw.startsWith("/ticket")) {
      return "ticket";
    }
    if (raw.startsWith("/reply")) {
      return "admin_reply";
    }
    if (raw.startsWith("/approve") || callbackData.startsWith("adm_approve:")) {
      return "admin_approve";
    }
    if (raw.startsWith("/reject") || callbackData.startsWith("adm_reject:")) {
      return "admin_reject";
    }
    if (raw === "/pending" || raw === "/tickets") {
      return raw.slice(1);
    }
    return null;
  }

  const cmd = normalizeCommand(text);

  if (cmd === "cancel") {
    store.setSession(platform, userId, { step: "idle" });
    reply("Текущее действие отменено. Возвращаю главное меню.", { keyboard: mainKeyboard });
    return { responses, adminAlerts };
  }

  if (cmd === "menu") {
    store.setSession(platform, userId, { step: "idle" });
    reply(
      `DarkVault Bot (${platform === "telegram" ? "Telegram" : "ВКонтакте"})\n\n` +
        `Главные разделы:\n` +
        `- Скачать и запуск — инструкции для Android, Windows, Linux и управление\n` +
        `- Сайт и моды — портал, веб-редактор и каталог для игры\n` +
        `- О проекте — 22 героя, 123 артефакта, 66 боссов, механики и лор\n` +
        `- Баг или идея — прямое обращение разработчику\n\n` +
        `Команды:\n` +
        `- /mods [поиск] — каталог модов и скачивание .py\n` +
        `- /download <файл.py> — скачать мод для папки community_mods/\n` +
        `- /publish — опубликовать свой мод (.py файл или код)\n` +
        `- /support <сообщение> — написать в поддержку\n` +
        `- /ticket <DV-...> — проверить ответ по обращению\n` +
        (adminUser ? `\nАдмин-команды: /pending · /tickets · /reply <DV-...> <текст> · /approve <id> · /reject <id>\n` : "") +
        `\nКанал Telegram: ${tgChannelUrl}\nПортал: ${siteUrl}`,
      { keyboard: mainKeyboard }
    );
    return { responses, adminAlerts };
  }

  if (cmd === "download_info") {
    store.setSession(platform, userId, { step: "idle" });
    reply(
      `СКАЧАТЬ И ЗАПУСК DARKVAULT\n\n` +
        `Официальные площадки:\n` +
        `- itch.io: https://maksim426.itch.io/darkvault-game\n` +
        `- Сайт и сборки: ${siteUrl}\n` +
        `- Релизы GitHub: https://github.com/Maksim426/DARKVAULT-GAME/releases/latest\n` +
        `- Канал Telegram: ${tgChannelUrl}\n\n` +
        `Android (DarkVault.apk):\n` +
        `Скачайте DarkVault.apk прямо на телефон и подтвердите установку (при необходимости разрешите установку из неизвестных источников). Распаковка и ПК не нужны. Поддерживается сенсорное мультитач-управление и автоподстройка под экраны 19.5:9, 20:9, 21:9.\n\n` +
        `Windows (DarkVault.exe):\n` +
        `Скачайте DarkVault.exe и запустите. Если Windows Defender SmartScreen покажет предупреждение, нажмите «Подробнее» → «Выполнить в любом случае».\n\n` +
        `Linux (DarkVault-Linux.tar.gz):\n` +
        `Распакуйте архив DarkVault-Linux.tar.gz, затем в терминале выполните:\n` +
        `chmod +x ./DarkVault\n` +
        `./DarkVault\n` +
        `Также в релизах доступны AppImage и .deb пакеты.\n\n` +
        `Управление в игре:\n` +
        `- L — переключение языка (RU / EN)\n` +
        `- F11 или Alt+Enter — полноэкранный режим\n` +
        `- Стрелки / WASD — перемещение\n` +
        `- Пробел / J — атака и взаимодействие`,
      { keyboard: mainKeyboard }
    );
    return { responses, adminAlerts };
  }

  if (cmd === "about") {
    store.setSession(platform, userId, { step: "idle" });
    reply(
      `О ПРОЕКТЕ DARKVAULT («Подземелье Тьмы»)\n\n` +
        `DARKVAULT — процедурный монохромный нуар-рогалик на Python (Pygame + Pillow).\n\n` +
        `Технология без внешних ассетов:\n` +
        `Вся графика, 2D-освещение с конусом фонаря и звук (волновой синтез PCM) генерируются программным кодом на лету — без внешних спрайтов и аудиофайлов.\n\n` +
        `Масштаб и наполнение игры:\n` +
        `- 22 героя со своими параметрами и стартовыми реликвиями\n` +
        `- 123 артефакта с уникальными пассивными и активными свойствами\n` +
        `- 66 боссов и 23 типа опасных врагов подземелья\n` +
        `- 7 игровых режимов (включая хардкор, бесконечный спуск и испытания)\n` +
        `- Встроенный редактор комнат, консоль разработчика и лор из 12 глав\n` +
        `- Поддержка модов на Python (.py) в папке community_mods/\n\n` +
        `Канал Telegram: ${tgChannelUrl}\n` +
        `Исходники: https://github.com/Maksim426/DARKVAULT-GAME`,
      { keyboard: mainKeyboard }
    );
    return { responses, adminAlerts };
  }

  if (cmd === "site_mods") {
    store.setSession(platform, userId, { step: "idle" });
    reply(
      `САЙТ И МОДЫ DARKVAULT\n\n` +
        `Официальный портал: ${siteUrl}\n\n` +
        `На сайте доступны:\n` +
        `- Онлайн-редактор модов на Python с валидацией синтаксиса и хуков\n` +
        `- Каталог готовых скриптов и анкет модификаций\n` +
        `- Скачивание готовых файлов для папки community_mods рядом с игрой\n` +
        `- Интерактивный симулятор ботов и тикеты поддержки\n\n` +
        `Чтобы установить мод в игру, поместите .py-файл в папку community_mods/ и включите его в меню модов.`,
      { keyboard: mainKeyboard }
    );
    return { responses, adminAlerts };
  }

  if (cmd === "mods") {
    store.setSession(platform, userId, { step: "idle" });
    const query = text
      .replace(/^\/(mods|catalog)\s*/i, "")
      .replace(/^(каталог|каталог модов)\s*/i, "")
      .trim();
    const mods = store.listMods({ status: "approved", query });
    const modButtons = mods.slice(0, 6).map((m) => ({
      label: `${m.title} (${m.filename})`,
      action: `dl:${m.id}`,
    }));
    reply(formatModCatalogMessage(mods, query), {
      keyboard: modButtons.length ? { type: "mods", buttons: modButtons } : mainKeyboard,
    });
    return { responses, adminAlerts };
  }

  if (cmd === "download") {
    const target = callbackData.startsWith("dl:")
      ? callbackData.slice(3).trim()
      : text.replace(/^\/download\s*/i, "").replace(/^скачать\s*/i, "").trim();
    if (!target) {
      reply("Укажите имя файла или ID мода, например: /download abyss_vortex_pack.py");
      return { responses, adminAlerts };
    }
    const mod = store.getModByIdOrFilename(target);
    if (!mod || mod.status !== "approved") {
      reply(`Мод «${target}» не найден в одобренном каталоге. Посмотрите список через /mods.`);
      return { responses, adminAlerts };
    }
    store.recordDownload(mod.id);
    const pyContent = buildGameReadyModFile(mod);
    reply(
      `Мод «${mod.title}» (v${mod.version})\nАвтор: ${mod.authorName}\n${mod.description}\n\nСкопируйте файл в папку GAME/community_mods/ или GAME/mods/ и включите его в меню модов игры.`,
      { document: { filename: mod.filename, content: pyContent }, keyboard: mainKeyboard }
    );
    return { responses, adminAlerts };
  }

  if (cmd === "publish") {
    store.setSession(platform, userId, { step: "await_mod_title", draft: {} });
    reply(
      `Публикация мода в DarkVault (шаг 1 из 3)\n\nВведите название мода (от 3 до 80 символов).\nДля отмены напишите /cancel.`
    );
    return { responses, adminAlerts };
  }

  if (cmd === "support") {
    const inlineMsg = text
      .replace(/^\/support\s*/i, "")
      .replace(/^(поддержка|баг или идея|баг|идея)\s*/i, "")
      .trim();
    if (inlineMsg.length >= 5) {
      const created = store.createSupportTicket({
        platform,
        userId,
        chatId,
        userName,
        subject: `Обращение из ${platform === "telegram" ? "Telegram" : "ВК"}`,
        message: inlineMsg,
      });
      if (!created.ok) {
        reply(created.error);
        return { responses, adminAlerts };
      }
      store.setSession(platform, userId, { step: "idle" });
      reply(
        `Обращение ${created.ticket.id} зарегистрировано.\nРазработчик получил сообщение. Вы также можете проверить статус командой:\n/ticket ${created.ticket.id}`,
        { keyboard: mainKeyboard }
      );
      adminAlerts.push({
        ticketId: created.ticket.id,
        text: `Новое обращение ${created.ticket.id} (${platform.toUpperCase()}) от ${userName}:\n${created.ticket.message}\n\nОтветить: /reply ${created.ticket.id} <ваш ответ>`,
      });
      return { responses, adminAlerts };
    }
    store.setSession(platform, userId, { step: "await_support_msg", draft: {} });
    reply("Опишите ваш вопрос, баг или предложение одним сообщением (минимум 5 символов). Для отмены: /cancel.");
    return { responses, adminAlerts };
  }

  if (cmd === "ticket") {
    const idArg = text.replace(/^\/ticket\s*/i, "").trim().toUpperCase();
    const ticket = store.getSupportTicket(idArg);
    if (!ticket) {
      reply("Обращение не найдено. Укажите корректный код, например: /ticket DV-1A2B3C4D");
      return { responses, adminAlerts };
    }
    reply(
      `Обращение ${ticket.id}\nСтатус: ${ticket.status === "answered" ? "Есть ответ" : "Открыто"}\nВопрос: ${ticket.message}` +
        (ticket.replyText ? `\n\nОтвет разработчика:\n${ticket.replyText}` : "\n\nОжидайте ответа разработчика.")
    );
    return { responses, adminAlerts };
  }

  if (cmd === "admin_reply") {
    if (!adminUser) {
      reply("Команда доступна только администратору бота.");
      return { responses, adminAlerts };
    }
    const rest = text.replace(/^\/reply\s*/i, "").trim();
    const match = rest.match(/^(DV-[A-Fa-f0-9]{8})\s+([\s\S]+)$/);
    if (!match) {
      reply("Формат: /reply DV-1A2B3C4D Текст ответа");
      return { responses, adminAlerts };
    }
    const updated = store.replySupportTicket(match[1], match[2], userName);
    if (!updated) {
      reply(`Тикет ${match[1].toUpperCase()} не найден.`);
      return { responses, adminAlerts };
    }
    reply(`Ответ на тикет ${updated.id} сохранен.`);
    if ((updated.platform === "telegram" || updated.platform === "vk") && updated.chatId) {
      responses.push({
        targetPlatform: updated.platform,
        chatId: updated.chatId,
        text: `Ответ поддержки по обращению ${updated.id}:\n${updated.replyText}`,
      });
    }
    return { responses, adminAlerts };
  }

  if (cmd === "pending") {
    if (!adminUser) {
      reply("Команда доступна только администратору бота.");
      return { responses, adminAlerts };
    }
    const pending = store.listMods({ status: "pending" });
    if (!pending.length) {
      reply("Модов на проверке сейчас нет.");
      return { responses, adminAlerts };
    }
    const lines = ["Моды на проверке:"];
    for (const m of pending.slice(0, 10)) {
      lines.push(`- ${m.id} — ${m.title} (${m.filename}) от ${m.authorName}\n  /approve ${m.id} | /reject ${m.id} причина`);
    }
    reply(lines.join("\n"));
    return { responses, adminAlerts };
  }

  if (cmd === "tickets") {
    if (!adminUser) {
      reply("Команда доступна только администратору бота.");
      return { responses, adminAlerts };
    }
    const open = store.listOpenSupportTickets();
    if (!open.length) {
      reply("Открытых обращений в поддержку нет.");
      return { responses, adminAlerts };
    }
    const lines = ["Открытые обращения:"];
    for (const t of open.slice(0, 10)) {
      lines.push(`- ${t.id} (${t.platform}) от ${t.userName}: ${t.message}\n  /reply ${t.id} ответ`);
    }
    reply(lines.join("\n"));
    return { responses, adminAlerts };
  }

  if (cmd === "admin_approve" || cmd === "admin_reject") {
    if (!adminUser) {
      reply("Команда доступна только администратору бота.");
      return { responses, adminAlerts };
    }
    let modId = "";
    let reason = "";
    if (callbackData.startsWith("adm_approve:") || callbackData.startsWith("adm_reject:")) {
      modId = callbackData.split(":")[1] || "";
    } else {
      const parts = text.replace(/^\/(approve|reject)\s*/i, "").trim().split(/\s+/);
      modId = parts[0] || "";
      reason = parts.slice(1).join(" ");
    }
    const nextStatus = cmd === "admin_approve" ? "approved" : "rejected";
    const updated = store.setModStatus(modId, nextStatus, reason);
    if (!updated) {
      reply(`Мод ${modId} не найден.`);
      return { responses, adminAlerts };
    }
    reply(`Мод «${updated.title}» (${updated.filename}): ${getStatusLabel(updated.status)}.`);
    if ((updated.source === "telegram" || updated.source === "vk") && updated.sourceChatId) {
      responses.push({
        targetPlatform: updated.source,
        chatId: updated.sourceChatId,
        text: `Статус вашего мода «${updated.title}» обновлен: ${getStatusLabel(updated.status)}${reason ? `\nКомментарий: ${reason}` : ""}`,
      });
    }
    return { responses, adminAlerts };
  }

  // Handle interactive multi-step session
  const session = store.getSession(platform, userId);

  if (session.step === "await_support_msg") {
    const created = store.createSupportTicket({
      platform,
      userId,
      chatId,
      userName,
      subject: `Обращение из ${platform === "telegram" ? "Telegram" : "ВК"}`,
      message: text,
    });
    if (!created.ok) {
      reply(`${created.error} Попробуйте ещё раз или напишите /cancel.`);
      return { responses, adminAlerts };
    }
    store.setSession(platform, userId, { step: "idle" });
    reply(
      `Обращение ${created.ticket.id} отправлено в поддержку.\nСтатус можно проверить командой /ticket ${created.ticket.id}`,
      { keyboard: mainKeyboard }
    );
    adminAlerts.push({
      ticketId: created.ticket.id,
      text: `Новое обращение ${created.ticket.id} (${platform.toUpperCase()}) от ${userName}:\n${created.ticket.message}\n\nОтветить: /reply ${created.ticket.id} <ответ>`,
    });
    return { responses, adminAlerts };
  }

  if (session.step === "await_mod_title") {
    if (text.length < SUBMISSION_LIMITS.title.min || text.length > SUBMISSION_LIMITS.title.max) {
      reply(`Название должно быть от ${SUBMISSION_LIMITS.title.min} до ${SUBMISSION_LIMITS.title.max} символов.`);
      return { responses, adminAlerts };
    }
    store.setSession(platform, userId, {
      step: "await_mod_desc",
      draft: { title: text, filename: sanitizeSubmissionFilename(text) },
    });
    reply("Шаг 2 из 3: Введите краткое описание мода (от 10 до 400 символов).");
    return { responses, adminAlerts };
  }

  if (session.step === "await_mod_desc") {
    if (text.length < SUBMISSION_LIMITS.description.min || text.length > SUBMISSION_LIMITS.description.max) {
      reply(`Описание должно быть от ${SUBMISSION_LIMITS.description.min} до ${SUBMISSION_LIMITS.description.max} символов.`);
      return { responses, adminAlerts };
    }
    store.setSession(platform, userId, {
      step: "await_mod_code",
      draft: { ...session.draft, description: text },
    });
    reply(
      "Шаг 3 из 3: Пришлите файл мода (.py) вложением или отправьте Python-код текстовым сообщением."
    );
    return { responses, adminAlerts };
  }

  if (session.step === "await_mod_code" || (doc && doc.code)) {
    const codeText = doc && doc.code ? doc.code : text;
    const inferredMeta = parseModMetadata(codeText, doc?.filename || session.draft?.filename || "community_mod.py");
    const draftTitle = session.draft?.title || inferredMeta.title;
    const draftDesc = session.draft?.description || inferredMeta.desc;
    const draftFilename = sanitizeSubmissionFilename(doc?.filename || session.draft?.filename || draftTitle);

    const res = store.publishMod(
      {
        title: draftTitle,
        filename: draftFilename,
        authorName: userName,
        category: "gameplay",
        version: "1.0",
        description: draftDesc,
        moderatorNote: `Опубликовано через ${platform === "telegram" ? "Telegram" : "ВК"}`,
        code: codeText,
      },
      {
        source: platform,
        sourceUserId: userId,
        sourceChatId: chatId,
        requireModeration: String(env.BOT_REQUIRE_MODERATION || "false").toLowerCase() === "true",
      }
    );

    if (!res.ok) {
      reply(`Не удалось принять мод:\n- ${res.errors.join("\n- ")}\n\nИсправьте код и пришлите снова, или напишите /cancel.`);
      return { responses, adminAlerts };
    }

    store.setSession(platform, userId, { step: "idle" });
    const mod = res.mod;
    const isApproved = mod.status === "approved";
    reply(
      isApproved
        ? `Мод «${mod.title}» (${mod.filename}) проверен и опубликован в каталог DarkVault.\nСкачать в любое время: /download ${mod.filename}`
        : `Мод «${mod.title}» (${mod.filename}) сохранен и отправлен на проверку (${mod.id}).`,
      { keyboard: mainKeyboard }
    );
    adminAlerts.push({
      modId: mod.id,
      text:
        `Новый мод (${platform.toUpperCase()}): ${mod.title} (${mod.filename})\n` +
        `Автор: ${mod.authorName} · Статус: ${getStatusLabel(mod.status)}\n` +
        `Хуки: ${mod.hooks.join(", ") || "нет"}\n` +
        `Управление: /approve ${mod.id} | /reject ${mod.id} причина`,
    });
    return { responses, adminAlerts };
  }

  reply(
    `Не распознал команду. Выберите действие или введите /mods, /publish, /support, «Скачать и запуск» или «О проекте».`,
    { keyboard: mainKeyboard }
  );
  return { responses, adminAlerts };
}
