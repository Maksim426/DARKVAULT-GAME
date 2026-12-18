import express from "express";
import type { Request, Response } from "express";
import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";
import { createServer as createViteServer } from "vite";
import {
  MAX_BOT_DOC_BYTES,
  buildModPackageBundle,
  createBotStore,
  handleIncomingBotUpdate,
} from "./server_bot_core.mjs";
import { buildGameReadyModFile, sanitizeSubmissionFilename } from "./web_mod_moderation.mjs";
import { createAuthStore, isUserAdmin, publicUserView } from "./server_auth.mjs";

const PORT = Number(process.env.PORT || 3000);
const IS_PROD = process.env.NODE_ENV === "production";
const DATA_DIR = process.env.DARKVAULT_DATA_DIR || path.resolve("data");
const store = createBotStore(DATA_DIR);
const authStore = createAuthStore(DATA_DIR);

function timingSafeEqualStr(a: string, b: string): boolean {
  const bufA = Buffer.from(String(a || ""), "utf8");
  const bufB = Buffer.from(String(b || ""), "utf8");
  if (bufA.length === 0 || bufA.length !== bufB.length) return false;
  return crypto.timingSafeEqual(bufA, bufB);
}

function formatBotKeyboardForTelegram(keyboard: { buttons?: Array<{ label: string; action?: string; url?: string }> } | undefined) {
  if (!keyboard?.buttons?.length) return undefined;
  const rows: Array<Array<{ text: string; callback_data?: string; url?: string }>> = [];
  for (let i = 0; i < keyboard.buttons.length; i += 2) {
    const chunk = keyboard.buttons.slice(i, i + 2).map((btn) =>
      btn.url ? { text: btn.label, url: btn.url } : { text: btn.label, callback_data: btn.action || "cmd:menu" }
    );
    rows.push(chunk);
  }
  return { inline_keyboard: rows };
}

async function tgApiCall(method: string, payload: Record<string, unknown>) {
  const token = process.env.TELEGRAM_BOT_TOKEN;
  if (!token) return null;
  const res = await fetch(`https://api.telegram.org/bot${token}/${method}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return res.json();
}

async function tgSendDocument(chatId: string, filename: string, content: string, caption = "") {
  const token = process.env.TELEGRAM_BOT_TOKEN;
  if (!token) return null;
  const form = new FormData();
  form.append("chat_id", String(chatId));
  if (caption) form.append("caption", caption.slice(0, 1000));
  form.append("document", new Blob([content], { type: "text/x-python;charset=utf-8" }), filename);
  const res = await fetch(`https://api.telegram.org/bot${token}/sendDocument`, {
    method: "POST",
    body: form,
  });
  return res.json();
}

async function fetchTelegramPyDocument(fileId: string, originalName: string) {
  const token = process.env.TELEGRAM_BOT_TOKEN;
  if (!token || !fileId) return null;
  const infoRes = await fetch(`https://api.telegram.org/bot${token}/getFile?file_id=${encodeURIComponent(fileId)}`);
  const info = (await infoRes.json()) as { ok?: boolean; result?: { file_path?: string; file_size?: number } };
  const filePath = info?.result?.file_path || "";
  if (!info?.ok || !/^[a-zA-Z0-9_/.-]+$/.test(filePath) || filePath.includes("..")) {
    return null;
  }
  if (Number(info.result?.file_size || 0) > MAX_BOT_DOC_BYTES) {
    return null;
  }
  const fileRes = await fetch(`https://api.telegram.org/file/bot${token}/${filePath}`);
  if (!fileRes.ok) return null;
  const buf = Buffer.from(await fileRes.arrayBuffer());
  if (buf.byteLength > MAX_BOT_DOC_BYTES) return null;
  return { filename: sanitizeSubmissionFilename(originalName), code: buf.toString("utf8") };
}

async function dispatchBotSideEffects(
  _sourcePlatform: "telegram",
  result: ReturnType<typeof handleIncomingBotUpdate>
) {
  for (const r of result.responses) {
    if ((r.targetPlatform || "telegram") === "telegram" && process.env.TELEGRAM_BOT_TOKEN) {
      if (r.document) {
        await tgSendDocument(r.chatId, r.document.filename, r.document.content, r.text);
      } else {
        await tgApiCall("sendMessage", {
          chat_id: r.chatId,
          text: r.text,
          ...(r.keyboard ? { reply_markup: formatBotKeyboardForTelegram(r.keyboard) } : {}),
        });
      }
    }
  }

  for (const alert of result.adminAlerts) {
    const tgAdmins = String(
      process.env.TELEGRAM_ADMIN_ID || process.env.TELEGRAM_ADMIN_CHAT_ID || "7119488676"
    )
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    for (const adminChat of tgAdmins) {
      if (process.env.TELEGRAM_BOT_TOKEN) {
        await tgApiCall("sendMessage", {
          chat_id: adminChat,
          text: alert.text,
          ...(alert.modId
            ? {
                reply_markup: {
                  inline_keyboard: [
                    [
                      { text: "Одобрить", callback_data: `adm_approve:${alert.modId}` },
                      { text: "Отклонить", callback_data: `adm_reject:${alert.modId}` },
                    ],
                  ],
                },
              }
            : {}),
        });
      }
    }
  }
}

async function processTelegramUpdate(upd: Record<string, any>) {
  if (!upd || typeof upd !== "object") return;
  if (upd.callback_query) {
    const cq = upd.callback_query;
    const chatId = String(cq.message?.chat?.id || cq.from?.id || "");
    const userId = String(cq.from?.id || chatId);
    const userName = [cq.from?.first_name, cq.from?.last_name].filter(Boolean).join(" ") || cq.from?.username || "Игрок";
    if (cq.id) {
      await tgApiCall("answerCallbackQuery", { callback_query_id: cq.id });
    }
    const res = handleIncomingBotUpdate(store, {
      platform: "telegram",
      userId,
      chatId,
      userName,
      callbackData: String(cq.data || ""),
    });
    await dispatchBotSideEffects("telegram", res);
    return;
  }

  const msg = upd.message;
  if (!msg) return;
  const chatId = String(msg.chat?.id || msg.from?.id || "");
  const userId = String(msg.from?.id || chatId);
  const userName = [msg.from?.first_name, msg.from?.last_name].filter(Boolean).join(" ") || msg.from?.username || "Игрок";

  let docPayload: { filename: string; code: string } | null = null;
  if (msg.document?.file_id && String(msg.document?.file_name || "").toLowerCase().endsWith(".py")) {
    docPayload = await fetchTelegramPyDocument(msg.document.file_id, msg.document.file_name);
  }

  const res = handleIncomingBotUpdate(store, {
    platform: "telegram",
    userId,
    chatId,
    userName,
    text: String(msg.text || msg.caption || ""),
    document: docPayload,
  });
  await dispatchBotSideEffects("telegram", res);
}

function startLongPollingWorkers() {
  if (process.env.TELEGRAM_BOT_TOKEN && String(process.env.TELEGRAM_POLLING || "true").toLowerCase() !== "false") {
    let tgOffset = 0;
    const pollTg = async () => {
      try {
        const token = process.env.TELEGRAM_BOT_TOKEN;
        if (!token) return;
        const res = await fetch(
          `https://api.telegram.org/bot${token}/getUpdates?timeout=20&offset=${tgOffset}`
        );
        const data = (await res.json()) as { ok?: boolean; result?: Array<Record<string, any>> };
        if (data?.ok && Array.isArray(data.result)) {
          for (const upd of data.result) {
            tgOffset = Math.max(tgOffset, Number(upd.update_id || 0) + 1);
            await processTelegramUpdate(upd);
          }
          setTimeout(pollTg, 200);
          return;
        }
      } catch (_) {}
      setTimeout(pollTg, 5000);
    };
    setTimeout(pollTg, 1000);
  }
}

export async function createDarkVaultApp() {
  const app = express();
  app.disable("x-powered-by");
  app.use(express.json({ limit: "256kb" }));
  app.use((err: unknown, _req: Request, res: Response, next: express.NextFunction) => {
    if (err instanceof SyntaxError && "body" in (err as object)) {
      res.status(400).json({ ok: false, error: "Некорректный JSON-запрос." });
      return;
    }
    next(err);
  });

  const allowedOriginsEnv = new Set(
    String(process.env.DARKVAULT_ALLOWED_ORIGINS || "")
      .split(",")
      .map((s) => s.trim().replace(/\/+$/, ""))
      .filter(Boolean)
  );
  const isAllowedAuthOrigin = (req: Request): string => {
    const origin = String(req.header("origin") || "").trim().replace(/\/+$/, "");
    if (!origin) return "";
    if (allowedOriginsEnv.has(origin)) return origin;
    try {
      const parsed = new URL(origin);
      const reqHost = String(req.header("host") || "").trim().toLowerCase();
      if (reqHost && parsed.host.toLowerCase() === reqHost) return origin;
      if (
        (parsed.hostname === "localhost" || parsed.hostname === "127.0.0.1") &&
        (parsed.protocol === "http:" || parsed.protocol === "https:")
      ) {
        return origin;
      }
    } catch (_) {}
    return "";
  };

  app.use("/api", (req: Request, res: Response, next) => {
    if (req.path.startsWith("/auth")) {
      const allowedOrigin = isAllowedAuthOrigin(req);
      if (allowedOrigin) {
        res.setHeader("Access-Control-Allow-Origin", allowedOrigin);
        res.setHeader("Vary", "Origin");
      }
      res.setHeader("Access-Control-Allow-Methods", "GET, POST, PUT, OPTIONS");
      res.setHeader("Access-Control-Allow-Headers", "Content-Type, Authorization");
    } else {
      res.setHeader("Access-Control-Allow-Origin", "*");
      res.setHeader("Access-Control-Allow-Methods", "GET, POST, PUT, PATCH, DELETE, OPTIONS");
      res.setHeader("Access-Control-Allow-Headers", "Content-Type, Authorization");
    }
    if (req.method === "OPTIONS") {
      res.status(204).end();
      return;
    }
    next();
  });

  // Health & public non-secret bot metadata
  app.get("/api/health", (_req: Request, res: Response) => {
    res.json({
      ok: true,
      modsCount: store.listMods({ status: "approved" }).length,
      openTicketsCount: store.listOpenSupportTickets().length,
      bots: {
        telegram: Boolean(process.env.TELEGRAM_BOT_TOKEN),
      },
    });
  });

  app.get("/api/bots/meta", (_req: Request, res: Response) => {
    const rawTgUser = String(process.env.TELEGRAM_BOT_USERNAME || "darkvault_assistant_bot").replace(/^@/, "").trim();
    const safeTgUser = /^[a-zA-Z0-9_]{3,64}$/.test(rawTgUser) ? rawTgUser : "darkvault_assistant_bot";

    res.json({
      telegramConfigured: Boolean(process.env.TELEGRAM_BOT_TOKEN),
      capabilities: {
        ai: Boolean(process.env.GEMINI_API_KEY) ? "gemini" : "template_engine",
        telegram: Boolean(process.env.TELEGRAM_BOT_TOKEN) ? "live" : "local_simulator",
        cloudAccounts: true,
        portalAuth: true,
        localSupportInbox: true,
      },
      telegramUsername: safeTgUser ? `@${safeTgUser}` : "",
      telegramUrl: safeTgUser ? `https://t.me/${safeTgUser}` : "",
      telegramChannelUrl: "https://t.me/darkvault_game",
      siteUrl: "https://darkvault-1.ai.studio/",
      webhookPaths: {
        telegram: "/api/bots/telegram/webhook",
      },
    });
  });

  // Portal & Game Account Authentication API (Registration, Login, HttpOnly Cookie + Bearer, Progress Sync)
  const SESSION_COOKIE_NAME = "dv_session";
  const parseCookieToken = (req: Request): string => {
    const rawCookie = String(req.header("cookie") || "");
    if (!rawCookie) return "";
    for (const part of rawCookie.split(";")) {
      const idx = part.indexOf("=");
      if (idx <= 0) continue;
      const k = part.slice(0, idx).trim();
      if (k === SESSION_COOKIE_NAME) {
        try {
          return decodeURIComponent(part.slice(idx + 1).trim());
        } catch (_) {
          return part.slice(idx + 1).trim();
        }
      }
    }
    return "";
  };

  const extractBearerToken = (req: Request): string => {
    const authHdr = String(req.header("authorization") || "").trim();
    if (authHdr.toLowerCase().startsWith("bearer ")) {
      return authHdr.slice(7).trim();
    }
    return parseCookieToken(req);
  };

  const isHttpsReq = (req: Request): boolean => {
    const xfProto = String(req.header("x-forwarded-proto") || "").toLowerCase();
    return Boolean(req.secure || xfProto.includes("https"));
  };

  const setSessionCookie = (req: Request, res: Response, token: string) => {
    const maxAgeSec = 60 * 60 * 24 * 14;
    const secure = isHttpsReq(req) ? "; Secure" : "";
    const sameSite = isHttpsReq(req) ? "SameSite=None" : "SameSite=Lax";
    res.setHeader(
      "Set-Cookie",
      `${SESSION_COOKIE_NAME}=${encodeURIComponent(token)}; Path=/; HttpOnly; ${sameSite}; Max-Age=${maxAgeSec}${secure}`
    );
  };

  const clearSessionCookie = (req: Request, res: Response) => {
    const secure = isHttpsReq(req) ? "; Secure" : "";
    const sameSite = isHttpsReq(req) ? "SameSite=None" : "SameSite=Lax";
    res.setHeader(
      "Set-Cookie",
      `${SESSION_COOKIE_NAME}=; Path=/; HttpOnly; ${sameSite}; Max-Age=0${secure}`
    );
  };

  app.use("/api/auth", (req: Request, res: Response, next) => {
    const allowedOrigin = isAllowedAuthOrigin(req);
    if (allowedOrigin) {
      res.setHeader("Access-Control-Allow-Origin", allowedOrigin);
      res.setHeader("Access-Control-Allow-Credentials", "true");
      res.setHeader("Vary", "Origin");
    }
    res.setHeader("Access-Control-Allow-Methods", "GET, POST, PUT, OPTIONS");
    res.setHeader("Access-Control-Allow-Headers", "Content-Type, Authorization");
    if (req.method === "OPTIONS") {
      res.status(204).end();
      return;
    }
    next();
  });

  app.post("/api/auth/register", (req: Request, res: Response) => {
    const body = req.body && typeof req.body === "object" ? req.body : {};
    const result = authStore.registerUser({
      username: body.username,
      email: body.email,
      password: body.password,
      confirmPassword: body.confirmPassword ?? body.password,
      accountTag: body.accountTag,
      emblem: body.emblem,
      guestProgress: body.guestProgress,
    });
    if (!result.ok) {
      res.status(result.status || 400).json({
        ok: false,
        field: result.field || "",
        error: result.error || "Не удалось зарегистрировать аккаунт.",
      });
      return;
    }
    setSessionCookie(req, res, result.token);
    res.status(201).json({
      ok: true,
      user: result.user,
      token: result.token,
      progress: result.progress,
    });
  });

  app.post("/api/auth/login", (req: Request, res: Response) => {
    const body = req.body && typeof req.body === "object" ? req.body : {};
    const result = authStore.loginUser({
      login: body.login ?? body.username ?? body.email,
      password: body.password,
      guestProgress: body.guestProgress,
      mergeGuest: Boolean(body.mergeGuest),
    });
    if (!result.ok) {
      res.status(result.status || 401).json({
        ok: false,
        field: result.field || "",
        error: result.error || "Не удалось выполнить вход.",
      });
      return;
    }
    setSessionCookie(req, res, result.token);
    res.json({
      ok: true,
      user: result.user,
      token: result.token,
      progress: result.progress,
    });
  });

  app.post("/api/auth/logout", (req: Request, res: Response) => {
    const token = extractBearerToken(req);
    if (token) {
      authStore.revokeToken(token);
    }
    clearSessionCookie(req, res);
    res.json({ ok: true });
  });

  app.get("/api/auth/me", (req: Request, res: Response) => {
    const token = extractBearerToken(req);
    const auth = authStore.authenticateToken(token);
    if (!auth) {
      res.status(401).json({ ok: false, error: "Требуется авторизация." });
      return;
    }
    authStore.touchPresence(auth.user.uid);
    res.json({
      ok: true,
      user: publicUserView(auth.user),
      progress: auth.user.progress,
    });
  });

  app.post("/api/auth/presence", (req: Request, res: Response) => {
    const token = extractBearerToken(req);
    const auth = authStore.authenticateToken(token);
    if (!auth) {
      res.status(401).json({ ok: false, error: "Требуется авторизация." });
      return;
    }
    const body = req.body && typeof req.body === "object" ? req.body : {};
    const presence = authStore.touchPresence(auth.user.uid, {
      inRun: typeof body.inRun === "boolean" ? body.inRun : undefined,
      currentMode: typeof body.currentMode === "string" ? body.currentMode : undefined,
    });
    res.json({ ok: true, presence });
  });

  const handleSaveAuthProgress = (req: Request, res: Response) => {
    const token = extractBearerToken(req);
    const auth = authStore.authenticateToken(token);
    if (!auth) {
      res.status(401).json({ ok: false, error: "Сессия истекла или недействительна." });
      return;
    }
    const body = req.body && typeof req.body === "object" ? req.body : {};
    const incoming = body.progress && typeof body.progress === "object" ? body.progress : body;
    const saved = authStore.saveUserProgress(auth.user.uid, incoming, {
      merge: body.merge !== false,
    });
    if (!saved) {
      res.status(404).json({ ok: false, error: "Аккаунт не найден." });
      return;
    }
    res.json({ ok: true, user: saved.user, progress: saved.progress });
  };

  app.put("/api/auth/progress", handleSaveAuthProgress);
  app.post("/api/auth/progress", handleSaveAuthProgress);

  app.post("/api/auth/sync", (req: Request, res: Response) => {
    const token = extractBearerToken(req);
    const auth = authStore.authenticateToken(token);
    if (!auth) {
      res.status(401).json({ ok: false, error: "Требуется авторизация." });
      return;
    }
    const body = req.body && typeof req.body === "object" ? req.body : {};
    const saved = authStore.syncUserFromClient(auth.user.uid, body);
    if (!saved) {
      res.status(404).json({ ok: false, error: "Аккаунт не найден." });
      return;
    }
    res.json({ ok: true, user: saved.user, progress: saved.progress });
  });

  // Public Career Profiles & Friends API
  app.get("/api/profiles", (req: Request, res: Response) => {
    const token = extractBearerToken(req);
    const auth = token ? authStore.authenticateToken(token) : null;
    if (auth) authStore.touchPresence(auth.user.uid);
    const q = String(req.query.q || "");
    const profiles = authStore.listPublicProfiles(q, auth?.user?.uid || "");
    res.json({ ok: true, profiles });
  });

  app.get("/api/profiles/:uid", (req: Request, res: Response) => {
    const token = extractBearerToken(req);
    const auth = token ? authStore.authenticateToken(token) : null;
    if (auth) authStore.touchPresence(auth.user.uid);
    const profile = authStore.getPublicProfile(String(req.params.uid || ""), auth?.user?.uid || "");
    if (!profile) {
      res.status(404).json({ ok: false, error: "Профиль не найден." });
      return;
    }
    res.json({ ok: true, profile });
  });

  app.get("/api/friends", (req: Request, res: Response) => {
    const token = extractBearerToken(req);
    const auth = authStore.authenticateToken(token);
    if (!auth) {
      res.status(401).json({ ok: false, error: "Требуется авторизация." });
      return;
    }
    authStore.touchPresence(auth.user.uid);
    const friendsState = authStore.getFriendsState(auth.user.uid);
    res.json({ ok: true, ...(friendsState || { friends: [], requestsIn: [], requestsOut: [] }) });
  });

  app.post("/api/friends/request", (req: Request, res: Response) => {
    const token = extractBearerToken(req);
    const auth = authStore.authenticateToken(token);
    if (!auth) {
      res.status(401).json({ ok: false, error: "Требуется авторизация." });
      return;
    }
    const body = req.body && typeof req.body === "object" ? req.body : {};
    const out = authStore.sendFriendRequest(auth.user.uid, body.target ?? body.uid ?? body.username);
    if (!out.ok) {
      res.status(out.status || 400).json({ ok: false, error: out.error || "Ошибка запроса в друзья." });
      return;
    }
    res.status(out.status || 200).json(out);
  });

  app.post("/api/friends/respond", (req: Request, res: Response) => {
    const token = extractBearerToken(req);
    const auth = authStore.authenticateToken(token);
    if (!auth) {
      res.status(401).json({ ok: false, error: "Требуется авторизация." });
      return;
    }
    const body = req.body && typeof req.body === "object" ? req.body : {};
    const out = authStore.respondFriendRequest(auth.user.uid, body.uid, body.action || "accept");
    if (!out.ok) {
      res.status(out.status || 400).json({ ok: false, error: out.error || "Ошибка ответа на заявку." });
      return;
    }
    res.json(out);
  });

  app.delete("/api/friends/:uid", (req: Request, res: Response) => {
    const token = extractBearerToken(req);
    const auth = authStore.authenticateToken(token);
    if (!auth) {
      res.status(401).json({ ok: false, error: "Требуется авторизация." });
      return;
    }
    authStore.removeFriend(auth.user.uid, String(req.params.uid || ""));
    res.json({ ok: true });
  });

  // Honest 14-Mode Leaderboard API (Cheat/Test runs strictly rejected)
  app.get("/api/leaderboards", (req: Request, res: Response) => {
    const token = extractBearerToken(req);
    const auth = token ? authStore.authenticateToken(token) : null;
    if (auth) authStore.touchPresence(auth.user.uid);
    const mode = String(req.query.mode || "all");
    const scope = String(req.query.scope || "global");
    const sort = String(req.query.sort || "score");
    if (scope === "friends" && !auth) {
      res.status(401).json({ ok: false, error: "Войдите в аккаунт, чтобы видеть рейтинг друзей." });
      return;
    }
    const entries = authStore.getLeaderboard({
      mode,
      scope,
      sort,
      viewerUid: auth?.user?.uid || "",
    });
    res.json({ ok: true, mode, scope, sort, entries });
  });

  app.post("/api/leaderboards", (req: Request, res: Response) => {
    const token = extractBearerToken(req);
    const auth = authStore.authenticateToken(token);
    if (!auth) {
      res.status(401).json({ ok: false, error: "Авторизуйтесь для отправки рекордов." });
      return;
    }
    const body = req.body && typeof req.body === "object" ? req.body : {};
    const out = authStore.submitLeaderboardRun(auth.user.uid, body);
    if (!out.ok) {
      res.status(out.status || 400).json({ ok: false, rejected: Boolean(out.rejected), error: out.error });
      return;
    }
    res.status(201).json({ ok: true, entry: out.entry });
  });

  // Honest Ghost Runs API (Test/cheat runs strictly rejected)
  app.get("/api/ghosts/:mode", (req: Request, res: Response) => {
    const ghost = authStore.getBestGhostRun(String(req.params.mode || "classic"));
    res.json({ ok: true, ghost });
  });

  app.post("/api/ghosts/:mode", (req: Request, res: Response) => {
    const token = extractBearerToken(req);
    const auth = authStore.authenticateToken(token);
    if (!auth) {
      res.status(401).json({ ok: false, error: "Требуется авторизация для загрузки призрачного повтора." });
      return;
    }
    const out = authStore.saveGhostRun(auth.user.uid, String(req.params.mode || "classic"), req.body || {});
    if (!out.ok) {
      res.status(out.status || 400).json({ ok: false, rejected: Boolean(out.rejected), error: out.error });
      return;
    }
    res.status(201).json(out);
  });

  // Shared mods catalog API (used by website, game client, and Telegram bot)
  app.get("/api/mods", (req: Request, res: Response) => {
    const q = String(req.query.q || "");
    const category = String(req.query.category || "all");
    const list = store.listMods({ status: "approved", query: q, category }).map((m) => ({
      id: m.id,
      title: m.title,
      filename: m.filename,
      authorName: m.authorName,
      category: m.category,
      version: m.version,
      description: m.description,
      moderatorNote: m.moderatorNote || "",
      tags: Array.isArray(m.tags) ? m.tags : [],
      hooks: m.hooks,
      code: m.code,
      status: m.status,
      source: m.source,
      sourceUserId: m.sourceUserId || "",
      downloads: m.downloads || 0,
      ratingAvg: Number(m.ratingAvg || 0),
      ratingCount: Number(m.ratingCount || 0),
      historyCount: Number(m.historyCount || 0),
      manifestValid: Boolean(m.manifestValid !== false),
      packageSha256: m.packageSha256 || "",
      createdAtMs: m.createdAtMs,
      updatedAtMs: m.updatedAtMs,
    }));
    res.json({ mods: list });
  });

  app.get("/api/mods/:id/download", (req: Request, res: Response) => {
    const idParam = String(req.params.id || "");
    const mod = store.getModByIdOrFilename(idParam);
    if (!mod || mod.status !== "approved") {
      res.status(404).json({ error: "Мод не найден в общем каталоге." });
      return;
    }
    store.recordDownload(mod.id);
    const safeFilename = sanitizeSubmissionFilename(mod.filename);
    const content = buildGameReadyModFile(mod);
    res.setHeader("Content-Type", "text/x-python; charset=utf-8");
    res.setHeader("Content-Disposition", `attachment; filename="${safeFilename}"`);
    res.send(content);
  });

  app.get("/api/mods/:id/package", (req: Request, res: Response) => {
    const idParam = String(req.params.id || "");
    const mod = store.getModByIdOrFilename(idParam);
    if (!mod || mod.status !== "approved") {
      res.status(404).json({ error: "Мод не найден в общем каталоге." });
      return;
    }
    store.recordDownload(mod.id);
    const bundle = buildModPackageBundle(mod);
    const pkgName = bundle.filename.replace(/\.py$/i, "") + ".dvmod";
    res.setHeader("Content-Type", "application/json; charset=utf-8");
    res.setHeader("Content-Disposition", `attachment; filename="${pkgName}"`);
    res.setHeader("X-DarkVault-Sha256", bundle.sha256);
    res.send(JSON.stringify(bundle, null, 2));
  });

  app.get("/api/mods/:id/raw", (req: Request, res: Response) => {
    const idParam = String(req.params.id || "");
    const mod = store.getModByIdOrFilename(idParam);
    if (!mod || mod.status !== "approved") {
      res.status(404).type("text/plain; charset=utf-8").send("Mod not found");
      return;
    }
    const safeFilename = sanitizeSubmissionFilename(mod.filename);
    const content = buildGameReadyModFile(mod);
    res.setHeader("Content-Type", "text/plain; charset=utf-8");
    res.setHeader("X-DarkVault-Filename", safeFilename);
    res.send(content);
  });

  app.post("/api/mods/:id/rate", (req: Request, res: Response) => {
    const token = extractBearerToken(req);
    const auth = token ? authStore.authenticateToken(token) : null;
    const body = req.body && typeof req.body === "object" ? req.body : {};
    const voterKey = auth?.user?.uid || `ip_${crypto.createHash("sha256").update(String(req.ip || "anon")).digest("hex").slice(0, 12)}`;
    const out = store.rateMod(String(req.params.id || ""), voterKey, body.stars ?? body.rating);
    if (!out.ok) {
      res.status(out.status || 400).json({ ok: false, error: out.error });
      return;
    }
    res.json({
      ok: true,
      id: out.mod.id,
      ratingAvg: out.mod.ratingAvg,
      ratingCount: out.mod.ratingCount,
    });
  });

  app.post("/api/mods/:id/rollback", (req: Request, res: Response) => {
    const token = extractBearerToken(req);
    const auth = authStore.authenticateToken(token);
    if (!auth) {
      res.status(401).json({ ok: false, error: "Требуется авторизация для отката версии мода." });
      return;
    }
    const body = req.body && typeof req.body === "object" ? req.body : {};
    const out = store.rollbackMod(String(req.params.id || ""), {
      actorUid: auth.user.uid,
      isAdmin: isUserAdmin(auth.user),
      versionIndex: Number(body.versionIndex || 0),
    });
    if (!out.ok) {
      res.status(out.status || 400).json({ ok: false, error: out.error });
      return;
    }
    res.json({ ok: true, mod: out.mod });
  });

  app.post("/api/mods", (req: Request, res: Response) => {
    const token = extractBearerToken(req);
    const auth = token ? authStore.authenticateToken(token) : null;
    const body = req.body && typeof req.body === "object" ? { ...req.body } : {};
    if (auth && !body.authorName) {
      body.authorName = auth.user.username;
    }
    const result = store.publishMod(body, {
      source: auth ? "game_or_web_auth" : "web",
      sourceUserId: auth?.user?.uid || "web_portal",
    });
    if (!result.ok) {
      res.status(400).json({ error: result.errors?.[0] || "Некорректные данные мода.", errors: result.errors });
      return;
    }
    res.status(201).json({ ok: true, mod: result.mod, bundle: buildModPackageBundle(result.mod) });
  });

  // Account-Linked Two-Way Support Tickets API
  app.get("/api/support", (_req: Request, res: Response) => {
    const tickets = store.listOpenSupportTickets().slice(0, 25).map((t) => ({
      id: t.id,
      platform: t.platform,
      category: t.category || "bug",
      userName: t.userName,
      subject: t.subject,
      status: t.status,
      hasCrashLog: Boolean(t.hasCrashLog || t.crashLog),
      createdAtMs: t.createdAtMs,
    }));
    res.json({ tickets });
  });

  app.get("/api/support/my", (req: Request, res: Response) => {
    const token = extractBearerToken(req);
    const auth = authStore.authenticateToken(token);
    if (!auth) {
      res.status(401).json({ ok: false, error: "Войдите в аккаунт для просмотра ваших тикетов." });
      return;
    }
    const tickets = store.listUserSupportTickets(auth.user.uid).map((t) => ({
      id: t.id,
      platform: t.platform,
      category: t.category || "bug",
      userName: t.userName,
      authorTag: t.authorTag || auth.user.accountTag,
      subject: t.subject,
      message: t.message,
      status: t.status,
      hasCrashLog: Boolean(t.hasCrashLog || t.crashLog),
      messages: Array.isArray(t.messages) ? t.messages : [],
      createdAtMs: t.createdAtMs,
      updatedAtMs: t.updatedAtMs,
    }));
    res.json({ ok: true, tickets });
  });

  app.get("/api/support/all", (req: Request, res: Response) => {
    const token = extractBearerToken(req);
    const auth = authStore.authenticateToken(token);
    if (!auth || !isUserAdmin(auth.user)) {
      res.status(403).json({ ok: false, error: "Доступ только для администратора." });
      return;
    }
    const status = String(req.query.status || "all");
    const category = String(req.query.category || "all");
    const tickets = store.listAllSupportTickets({ status, category }).slice(0, 100);
    res.json({ ok: true, tickets });
  });

  app.post("/api/support", async (req: Request, res: Response) => {
    const token = extractBearerToken(req);
    const auth = token ? authStore.authenticateToken(token) : null;
    const body = req.body && typeof req.body === "object" ? req.body : {};
    const created = store.createSupportTicket({
      platform: body.platform === "game_client" ? "game_client" : "web",
      userId: auth?.user?.uid || "",
      userName: auth?.user?.progress?.accountName || auth?.user?.username || body.authorName,
      authorTag: auth?.user?.accountTag || body.authorTag || "",
      category: body.category || "bug",
      subject: body.subject,
      message: body.message,
      crashLog: body.crashLog || "",
    });
    if (!created.ok) {
      res.status(400).json({ ok: false, error: created.error });
      return;
    }

    const alertText =
      `[SUPPORT] ${created.ticket.id} (${String(created.ticket.category || "bug").toUpperCase()}) от ${created.ticket.userName}\n` +
      `Тема: ${created.ticket.subject}\n` +
      `${created.ticket.message}\n\nОтветить: /reply ${created.ticket.id} <ваш ответ>`;

    await dispatchBotSideEffects("telegram", {
      responses: [],
      adminAlerts: [{ ticketId: created.ticket.id, text: alertText }],
    });

    res.status(201).json({
      ok: true,
      ticket: {
        id: created.ticket.id,
        category: created.ticket.category,
        status: created.ticket.status,
        subject: created.ticket.subject,
        hasCrashLog: created.ticket.hasCrashLog,
        messages: created.ticket.messages,
        createdAtMs: created.ticket.createdAtMs,
      },
    });
  });

  app.get("/api/support/:ticketId", (req: Request, res: Response) => {
    const token = extractBearerToken(req);
    const auth = token ? authStore.authenticateToken(token) : null;
    const ticket = store.getSupportTicket(String(req.params.ticketId || ""));
    if (!ticket) {
      res.status(404).json({ ok: false, error: "Обращение с таким кодом не найдено." });
      return;
    }
    const canViewCrash = !ticket.userId || (auth && (auth.user.uid === ticket.userId || isUserAdmin(auth.user)));
    res.json({
      ok: true,
      ticket: {
        id: ticket.id,
        platform: ticket.platform,
        category: ticket.category || "bug",
        userName: ticket.userName,
        subject: ticket.subject,
        message: ticket.message,
        status: ticket.status,
        hasCrashLog: Boolean(ticket.hasCrashLog || ticket.crashLog),
        crashLog: canViewCrash ? ticket.crashLog || "" : "",
        messages: Array.isArray(ticket.messages) ? ticket.messages : [],
        replyText: ticket.replyText,
        repliedBy: ticket.repliedBy,
        repliedAtMs: ticket.repliedAtMs,
        createdAtMs: ticket.createdAtMs,
        updatedAtMs: ticket.updatedAtMs,
      },
    });
  });

  app.post("/api/support/:ticketId/reply", (req: Request, res: Response) => {
    const token = extractBearerToken(req);
    const auth = authStore.authenticateToken(token);
    if (!auth) {
      res.status(401).json({ ok: false, error: "Требуется авторизация." });
      return;
    }
    const ticket = store.getSupportTicket(String(req.params.ticketId || ""));
    if (!ticket) {
      res.status(404).json({ ok: false, error: "Тикет не найден." });
      return;
    }
    const admin = isUserAdmin(auth.user);
    if (ticket.userId && ticket.userId !== auth.user.uid && !admin) {
      res.status(403).json({ ok: false, error: "Нет прав для ответа в этом тикете." });
      return;
    }
    const body = req.body && typeof req.body === "object" ? req.body : {};
    const msg = String(body.message || body.text || "").trim();
    if (!msg) {
      res.status(400).json({ ok: false, error: "Введите текст сообщения." });
      return;
    }
    const senderRole = admin && body.asAdmin !== false && ticket.userId !== auth.user.uid ? "admin" : admin && body.asAdmin === true ? "admin" : "user";
    const updated = store.addSupportMessage(ticket.id, {
      senderRole,
      authorName: auth.user.progress?.accountName || auth.user.username,
      text: msg,
    });
    if (!updated) {
      res.status(400).json({ ok: false, error: "Не удалось добавить сообщение." });
      return;
    }
    res.json({ ok: true, ticket: updated });
  });

  app.patch("/api/support/:ticketId/status", (req: Request, res: Response) => {
    const token = extractBearerToken(req);
    const auth = authStore.authenticateToken(token);
    if (!auth) {
      res.status(401).json({ ok: false, error: "Требуется авторизация." });
      return;
    }
    const ticket = store.getSupportTicket(String(req.params.ticketId || ""));
    if (!ticket) {
      res.status(404).json({ ok: false, error: "Тикет не найден." });
      return;
    }
    const admin = isUserAdmin(auth.user);
    if (ticket.userId !== auth.user.uid && !admin) {
      res.status(403).json({ ok: false, error: "Недостаточно прав." });
      return;
    }
    const status = String((req.body && req.body.status) || "").trim().toLowerCase();
    if (!admin && status === "in_progress") {
      res.status(403).json({ ok: false, error: "Только администратор может менять статус на «В работе»." });
      return;
    }
    const updated = store.updateSupportTicketStatus(ticket.id, status);
    if (!updated) {
      res.status(400).json({ ok: false, error: "Некорректный статус." });
      return;
    }
    res.json({ ok: true, ticket: updated });
  });

  // Local Bot Simulator endpoint for web portal testing (Telegram only)
  app.post("/api/bots/simulate", (req: Request, res: Response) => {
    const body = req.body && typeof req.body === "object" ? req.body : {};
    const userId = String(body.userId || "sim_user_123");
    const chatId = String(body.chatId || userId);
    const userName = String(body.userName || "Тестер");
    const text = String(body.text || "").trim();
    const callbackData = String(body.callbackData || "").trim();

    const result = handleIncomingBotUpdate(store, {
      platform: "telegram",
      userId,
      chatId,
      userName,
      text,
      callbackData,
    });

    res.json({
      ok: true,
      responses: result.responses,
      adminAlerts: result.adminAlerts,
    });
  });

  // Telegram Bot Webhook endpoint
  app.post("/api/bots/telegram/webhook", async (req: Request, res: Response) => {
    const expectedSecret = process.env.TELEGRAM_WEBHOOK_SECRET || "";
    if (expectedSecret) {
      const provided = req.header("x-telegram-bot-api-secret-token") || "";
      if (!timingSafeEqualStr(provided, expectedSecret)) {
        res.status(401).json({ ok: false });
        return;
      }
    }
    try {
      await processTelegramUpdate(req.body);
      res.json({ ok: true });
    } catch (_) {
      res.status(500).json({ ok: false });
    }
  });

  // Serve plain-text LICENSE and README.md cleanly in both dev and production
  app.get(["/LICENSE", "/README.md"], (req: Request, res: Response, next) => {
    const file = req.path.slice(1);
    const resolved = path.resolve(file);
    if (resolved.startsWith(path.resolve(".") + path.sep) && fs.existsSync(resolved)) {
      res.setHeader("Content-Type", "text/plain; charset=utf-8");
      res.send(fs.readFileSync(resolved, "utf8"));
      return;
    }
    next();
  });

  app.use("/api", (_req: Request, res: Response) => {
    res.status(404).json({ ok: false, error: "Маршрут API не найден." });
  });

  if (!IS_PROD) {
    const vite = await createViteServer({
      server: { middlewareMode: true, hmr: false },
      appType: "spa",
    });
    app.use(vite.middlewares);
  } else {
    const distDir = path.resolve("dist");
    app.use(express.static(distDir));
    app.use((_req: Request, res: Response) => {
      res.sendFile(path.join(distDir, "index.html"));
    });
  }

  return app;
}

const isDirectEntry =
  process.argv[1] &&
  path.resolve(process.argv[1]) === path.resolve(new URL(import.meta.url).pathname);

if (isDirectEntry) {
  createDarkVaultApp()
    .then((app) => {
      app.listen(PORT, "0.0.0.0", () => {
        console.log(`DarkVault server listening on http://0.0.0.0:${PORT}`);
        startLongPollingWorkers();
      });
    })
    .catch((err) => {
      console.error("Failed to start DarkVault server:", err instanceof Error ? err.message : String(err));
      process.exit(1);
    });
}
