import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { mergeProgressSnapshots, normalizePlayerProgress } from "./web_account_sync.mjs";
import { isBootstrapAdminEmail } from "./web_mod_moderation.mjs";

const USERNAME_RE = /^[a-zA-Z0-9_.\-а-яА-ЯёЁ]{3,24}$/;
const EMAIL_RE = /^[^\s@<>]{1,64}@[^\s@<>]{1,120}\.[^\s@<>]{2,24}$/;
const TOKEN_TTL_MS = 1000 * 60 * 60 * 24 * 14; // 14 days
const ONLINE_THRESHOLD_MS = 5 * 60 * 1000; // 5 minutes

export const DARKVAULT_MODES = Object.freeze([
  "classic",
  "fading_light",
  "endless_abyss",
  "free_roam",
  "boss_rush",
  "chaos_draft",
  "glass_cannon",
  "eclipse_curse",
  "ricochet_arena",
  "vampire_pact",
  "pact_run",
  "dark_trial",
  "symbiosis",
  "abyss_echo",
]);

function b64urlEncode(input) {
  return Buffer.from(input, "utf8")
    .toString("base64")
    .replace(/\+/g, "-")
    .replace(/\//g, "_")
    .replace(/=+$/g, "");
}

function b64urlDecode(str) {
  const padded = String(str || "").replace(/-/g, "+").replace(/_/g, "/");
  const mod = padded.length % 4;
  const fixed = mod === 0 ? padded : padded + "=".repeat(4 - mod);
  return Buffer.from(fixed, "base64").toString("utf8");
}

function atomicWriteJson(filePath, data) {
  const dir = path.dirname(filePath);
  fs.mkdirSync(dir, { recursive: true });
  const tmpPath = `${filePath}.${process.pid}.${Date.now()}.tmp`;
  fs.writeFileSync(tmpPath, JSON.stringify(data, null, 2), "utf8");
  fs.renameSync(tmpPath, filePath);
}

function safeReadJson(filePath, fallback) {
  try {
    if (!fs.existsSync(filePath)) return fallback;
    return JSON.parse(fs.readFileSync(filePath, "utf8"));
  } catch (_) {
    return fallback;
  }
}

function normalizeText(value) {
  return String(value || "").normalize("NFC").trim();
}

export function validateUsername(username) {
  const clean = normalizeText(username);
  if (!clean) {
    return { ok: false, field: "username", error: "Введите логин (3–24 символа)." };
  }
  if (clean.length < 3 || clean.length > 24) {
    return { ok: false, field: "username", error: "Логин должен содержать от 3 до 24 символов." };
  }
  if (!USERNAME_RE.test(clean)) {
    return {
      ok: false,
      field: "username",
      error: "Логин может содержать только буквы, цифры и символы _ . -",
    };
  }
  return { ok: true, value: clean };
}

export function validateEmail(email) {
  const clean = normalizeText(email).toLowerCase();
  if (!clean) {
    return { ok: false, field: "email", error: "Укажите адрес электронной почты." };
  }
  if (clean.length > 120 || !EMAIL_RE.test(clean)) {
    return { ok: false, field: "email", error: "Введите корректный адрес электронной почты." };
  }
  return { ok: true, value: clean };
}

export function validatePassword(password, confirmPassword = null, { requireConfirm = false } = {}) {
  const pwd = typeof password === "string" ? password : "";
  if (!pwd) {
    return { ok: false, field: "password", error: "Введите пароль (минимум 6 символов)." };
  }
  if (pwd.length < 6) {
    return { ok: false, field: "password", error: "Пароль слишком короткий — минимум 6 символов." };
  }
  if (pwd.length > 128) {
    return { ok: false, field: "password", error: "Пароль не должен превышать 128 символов." };
  }
  if (requireConfirm) {
    const conf = typeof confirmPassword === "string" ? confirmPassword : "";
    if (pwd !== conf) {
      return { ok: false, field: "confirmPassword", error: "Пароли не совпадают." };
    }
  }
  return { ok: true, value: pwd };
}

export function hashPassword(password) {
  const salt = crypto.randomBytes(16).toString("hex");
  const derived = crypto.scryptSync(String(password), salt, 64).toString("hex");
  return `scrypt$${salt}$${derived}`;
}

export function verifyPassword(password, storedHash) {
  const parts = String(storedHash || "").split("$");
  if (parts.length !== 3 || parts[0] !== "scrypt") return false;
  const [, salt, hexDigest] = parts;
  if (!salt || !hexDigest) return false;
  try {
    const derived = crypto.scryptSync(String(password || ""), salt, 64);
    const expected = Buffer.from(hexDigest, "hex");
    if (derived.length === 0 || derived.length !== expected.length) return false;
    return crypto.timingSafeEqual(derived, expected);
  } catch (_) {
    return false;
  }
}

export function isUserAdmin(user) {
  if (!user) return false;
  return isBootstrapAdminEmail(user.email) || user.role === "admin";
}

export function publicUserView(user) {
  return {
    uid: user.uid,
    username: user.username,
    email: user.email,
    accountTag: user.accountTag,
    emblem: Number(user.emblem || 0) % 8,
    isAdmin: isUserAdmin(user),
    createdAtMs: Number(user.createdAtMs || 0),
    lastSeenMs: Number(user.lastSeenMs || user.updatedAtMs || user.createdAtMs || 0),
  };
}

function normalizeCareerMeta(raw = {}, prev = {}) {
  const fav = String(raw.favoriteHero ?? prev.favoriteHero ?? "isaac").trim().slice(0, 32) || "isaac";
  const prevEnds = Array.isArray(prev.unlockedEndings) ? prev.unlockedEndings : [];
  const rawEnds = Array.isArray(raw.unlockedEndings) ? raw.unlockedEndings : [];
  const endings = Array.from(
    new Set([...prevEnds, ...rawEnds].map((e) => String(e || "").trim().slice(0, 48)).filter(Boolean))
  ).slice(0, 24);
  const oaths = Math.max(
    Number(prev.oathsCompleted || 0),
    Math.trunc(Number(raw.oathsCompleted || 0)) || 0
  );
  return {
    favoriteHero: fav,
    unlockedEndings: endings,
    oathsCompleted: Math.max(0, Math.min(999999, oaths)),
  };
}

export function createAuthStore(dataDir, { sessionSecret = "" } = {}) {
  const resolvedDir = path.resolve(String(dataDir || "data"));
  const filePath = path.join(resolvedDir, "accounts_auth.json");
  const lbFilePath = path.join(resolvedDir, "leaderboards.json");
  const ghostFilePath = path.join(resolvedDir, "ghost_runs.json");
  const envSecret = String(
    sessionSecret || process.env.DARKVAULT_SESSION_SECRET || process.env.SESSION_SECRET || ""
  ).trim();
  const secretFilePath = path.join(resolvedDir, ".session_secret");
  let signingKey = envSecret;
  if (!signingKey) {
    try {
      if (fs.existsSync(secretFilePath)) {
        const stored = fs.readFileSync(secretFilePath, "utf8").trim();
        if (stored.length >= 32) {
          signingKey = stored;
        }
      }
      if (!signingKey) {
        signingKey = crypto.randomBytes(32).toString("hex");
        fs.mkdirSync(resolvedDir, { recursive: true });
        fs.writeFileSync(secretFilePath, signingKey, { encoding: "utf8", mode: 0o600 });
      }
    } catch (_) {
      signingKey = crypto.randomBytes(32).toString("hex");
    }
  }

  let state = {
    version: 2,
    users: [],
    revokedJtis: [],
  };

  let lbState = {
    version: 1,
    entries: [],
  };

  let ghostState = {
    version: 1,
    byMode: {},
  };

  function ensureSocialFields(u) {
    if (!Array.isArray(u.friends)) u.friends = [];
    if (!Array.isArray(u.friendRequestsIn)) u.friendRequestsIn = [];
    if (!Array.isArray(u.friendRequestsOut)) u.friendRequestsOut = [];
    if (!u.careerMeta || typeof u.careerMeta !== "object") {
      u.careerMeta = { favoriteHero: "isaac", unlockedEndings: [], oathsCompleted: 0 };
    }
    if (!u.lastSeenMs) u.lastSeenMs = Number(u.updatedAtMs || u.createdAtMs || 0);
    if (typeof u.inRun !== "boolean") u.inRun = false;
    if (typeof u.currentMode !== "string") u.currentMode = "classic";
    return u;
  }

  function load() {
    const raw = safeReadJson(filePath, null);
    if (raw && typeof raw === "object") {
      state = {
        version: 2,
        users: Array.isArray(raw.users)
          ? raw.users.filter((u) => u && u.uid && u.username).map((u) => ensureSocialFields(u))
          : [],
        revokedJtis: Array.isArray(raw.revokedJtis) ? raw.revokedJtis.slice(-500) : [],
      };
    }
    const rawLb = safeReadJson(lbFilePath, null);
    if (rawLb && typeof rawLb === "object") {
      lbState = {
        version: 1,
        entries: Array.isArray(rawLb.entries) ? rawLb.entries.filter((e) => e && e.uid && e.mode) : [],
      };
    }
    const rawGhosts = safeReadJson(ghostFilePath, null);
    if (rawGhosts && typeof rawGhosts === "object" && rawGhosts.byMode && typeof rawGhosts.byMode === "object") {
      ghostState = { version: 1, byMode: rawGhosts.byMode };
    }
  }

  function persist() {
    atomicWriteJson(filePath, state);
  }

  function persistLb() {
    atomicWriteJson(lbFilePath, lbState);
  }

  function persistGhosts() {
    atomicWriteJson(ghostFilePath, ghostState);
  }

  load();

  function signToken(user) {
    const now = Date.now();
    const payload = {
      uid: user.uid,
      username: user.username,
      jti: crypto.randomBytes(12).toString("hex"),
      iat: now,
      exp: now + TOKEN_TTL_MS,
    };
    const encoded = b64urlEncode(JSON.stringify(payload));
    const sig = crypto
      .createHmac("sha256", signingKey)
      .update(encoded)
      .digest("base64")
      .replace(/\+/g, "-")
      .replace(/\//g, "_")
      .replace(/=+$/g, "");
    return `${encoded}.${sig}`;
  }

  function verifyToken(token) {
    const raw = String(token || "").trim();
    const parts = raw.split(".");
    if (parts.length !== 2) return null;
    const [encoded, sig] = parts;
    if (!encoded || !sig) return null;
    const expectedSig = crypto
      .createHmac("sha256", signingKey)
      .update(encoded)
      .digest("base64")
      .replace(/\+/g, "-")
      .replace(/\//g, "_")
      .replace(/=+$/g, "");
    const bufA = Buffer.from(sig, "utf8");
    const bufB = Buffer.from(expectedSig, "utf8");
    if (bufA.length === 0 || bufA.length !== bufB.length) return null;
    if (!crypto.timingSafeEqual(bufA, bufB)) return null;
    try {
      const payload = JSON.parse(b64urlDecode(encoded));
      if (!payload || !payload.uid || !payload.jti) return null;
      if (Number(payload.exp || 0) < Date.now()) return null;
      if (state.revokedJtis.includes(payload.jti)) return null;
      return payload;
    } catch (_) {
      return null;
    }
  }

  function makeTag(index) {
    return `DV-${String(Math.max(1, index)).padStart(2, "0")}`;
  }

  function registerUser({
    username,
    email,
    password,
    confirmPassword,
    accountTag = "",
    emblem = 0,
    guestProgress = null,
  } = {}) {
    const uCheck = validateUsername(username);
    if (!uCheck.ok) return { ...uCheck, status: 400 };
    const eCheck = validateEmail(email);
    if (!eCheck.ok) return { ...eCheck, status: 400 };
    const pCheck = validatePassword(password, confirmPassword, { requireConfirm: true });
    if (!pCheck.ok) return { ...pCheck, status: 400 };

    const usernameLower = uCheck.value.toLowerCase();
    const emailLower = eCheck.value;

    if (state.users.some((u) => String(u.usernameLower || u.username.toLowerCase()) === usernameLower)) {
      return {
        ok: false,
        status: 409,
        field: "username",
        error: "Пользователь с таким логином уже зарегистрирован.",
      };
    }
    if (state.users.some((u) => String(u.email || "").toLowerCase() === emailLower)) {
      return {
        ok: false,
        status: 409,
        field: "email",
        error: "Эта почта уже привязана к существующему аккаунту.",
      };
    }

    const now = Date.now();
    const uid = `dv_${crypto.randomUUID().replace(/-/g, "").slice(0, 16)}`;
    const tagClean =
      String(accountTag || "")
        .trim()
        .toUpperCase()
        .replace(/[^A-Z0-9_-]/g, "")
        .slice(0, 10) || makeTag(state.users.length + 1);
    const emblemClean = Math.abs(Math.trunc(Number(emblem || 0))) % 8;

    const baseProgress = normalizePlayerProgress(
      {
        ...(guestProgress && typeof guestProgress === "object" ? guestProgress : {}),
        accountName: uCheck.value.slice(0, 20),
        accountTag: tagClean,
        emblem: emblemClean,
      },
      uid
    );

    const userRecord = ensureSocialFields({
      uid,
      username: uCheck.value,
      usernameLower,
      email: emailLower,
      accountTag: tagClean,
      emblem: emblemClean,
      passwordHash: hashPassword(pCheck.value),
      createdAtMs: now,
      updatedAtMs: now,
      lastSeenMs: now,
      progress: baseProgress,
      careerMeta: normalizeCareerMeta(guestProgress || {}),
    });

    state.users.push(userRecord);
    persist();

    const token = signToken(userRecord);
    return {
      ok: true,
      status: 201,
      user: publicUserView(userRecord),
      token,
      progress: userRecord.progress,
    };
  }

  function loginUser({ login, password, guestProgress = null, mergeGuest = false } = {}) {
    const cleanLogin = normalizeText(login).toLowerCase();
    if (!cleanLogin) {
      return { ok: false, status: 400, field: "login", error: "Введите логин или почту." };
    }
    if (typeof password !== "string" || !password) {
      return { ok: false, status: 400, field: "password", error: "Введите пароль." };
    }

    const user = state.users.find(
      (u) =>
        normalizeText(u.usernameLower || u.username).toLowerCase() === cleanLogin ||
        normalizeText(u.email).toLowerCase() === cleanLogin
    );

    if (!user || !verifyPassword(password, user.passwordHash)) {
      return {
        ok: false,
        status: 401,
        field: "password",
        error: "Неверный логин/почта или пароль.",
      };
    }

    ensureSocialFields(user);
    user.lastSeenMs = Date.now();
    if (mergeGuest && guestProgress && typeof guestProgress === "object") {
      user.progress = mergeProgressSnapshots(guestProgress, user.progress, user.uid);
      user.careerMeta = normalizeCareerMeta(guestProgress, user.careerMeta);
      user.updatedAtMs = Date.now();
    }
    persist();

    const token = signToken(user);
    return {
      ok: true,
      status: 200,
      user: publicUserView(user),
      token,
      progress: normalizePlayerProgress(user.progress || {}, user.uid),
    };
  }

  function authenticateToken(token) {
    const payload = verifyToken(token);
    if (!payload) return null;
    const user = state.users.find((u) => u.uid === payload.uid);
    if (!user) return null;
    ensureSocialFields(user);
    return { payload, user };
  }

  function touchPresence(uid, meta = {}) {
    const user = state.users.find((u) => u.uid === uid);
    if (!user) return null;
    ensureSocialFields(user);
    user.lastSeenMs = Date.now();
    let dirty = false;
    if (typeof meta?.inRun === "boolean") {
      user.inRun = meta.inRun;
      dirty = true;
    }
    if (typeof meta?.currentMode === "string" && DARKVAULT_MODES.includes(meta.currentMode)) {
      user.currentMode = meta.currentMode;
      dirty = true;
    }
    if (dirty) persist();
    return {
      online: true,
      inRun: Boolean(user.inRun),
      currentMode: user.currentMode || "classic",
      lastSeenMs: user.lastSeenMs,
    };
  }

  function revokeToken(token) {
    const payload = verifyToken(token);
    if (!payload?.jti) return false;
    if (!state.revokedJtis.includes(payload.jti)) {
      state.revokedJtis.push(payload.jti);
      if (state.revokedJtis.length > 500) {
        state.revokedJtis = state.revokedJtis.slice(-500);
      }
      persist();
    }
    return true;
  }

  function saveUserProgress(uid, incomingProgress = {}, { merge = true } = {}) {
    const user = state.users.find((u) => u.uid === uid);
    if (!user) return null;
    ensureSocialFields(user);
    const cur = normalizePlayerProgress(user.progress || {}, user.uid);
    const inc = normalizePlayerProgress(incomingProgress || {}, user.uid);
    const next = merge ? mergeProgressSnapshots(inc, cur, user.uid) : inc;
    if (incomingProgress.accountName) {
      next.accountName = String(incomingProgress.accountName).trim().slice(0, 40) || next.accountName;
    }
    if (incomingProgress.accountTag) {
      next.accountTag =
        String(incomingProgress.accountTag).trim().toUpperCase().slice(0, 16) || next.accountTag;
    }
    if (incomingProgress.emblem !== undefined) {
      next.emblem = Math.abs(Math.trunc(Number(incomingProgress.emblem || 0))) % 8;
    }
    user.accountTag = next.accountTag;
    user.emblem = next.emblem;
    user.progress = next;
    user.careerMeta = normalizeCareerMeta(incomingProgress, user.careerMeta);
    user.updatedAtMs = Date.now();
    user.lastSeenMs = Date.now();
    persist();
    return {
      user: publicUserView(user),
      progress: user.progress,
    };
  }

  function syncUserFromClient(uid, body = {}) {
    const user = state.users.find((u) => u.uid === uid);
    if (!user) return null;
    ensureSocialFields(user);
    const accState = (body.accountState && typeof body.accountState === "object" ? body.accountState : null) || {};
    const progBody = (body.progress && typeof body.progress === "object" ? body.progress : null) || {};
    const cmBody = (body.careerMeta && typeof body.careerMeta === "object" ? body.careerMeta : null) || {};
    const st = accState.stats || progBody.stats || {};
    const achs = accState.achievements || progBody.achievements || {};
    const achIds = Array.isArray(achs)
      ? achs
      : typeof achs === "object" && achs !== null
      ? Object.keys(achs)
      : progBody.achievementsUnlocked || [];
    const incomingProgress = {
      accountName: body.displayName || progBody.accountName || body.username || user.progress?.accountName || user.username,
      accountTag: body.tag || progBody.accountTag || user.accountTag,
      emblem: body.emblem ?? progBody.emblem ?? user.emblem,
      runs: st.runs ?? progBody.runs ?? user.progress?.runs,
      wins: st.wins ?? progBody.wins ?? user.progress?.wins,
      coopWins: st.coop_wins ?? progBody.coopWins ?? user.progress?.coopWins,
      bestFloor: st.best_floor ?? progBody.bestFloor ?? user.progress?.bestFloor,
      bestWave: st.best_wave ?? progBody.bestWave ?? user.progress?.bestWave,
      kills: st.kills ?? progBody.kills ?? user.progress?.kills,
      bossesKilled: st.bosses_killed ?? progBody.bossesKilled ?? user.progress?.bossesKilled,
      unlockedHeroes: accState.unlockedHeroes || progBody.unlockedHeroes || user.progress?.unlockedHeroes,
      achievementsUnlocked: achIds.length ? achIds : user.progress?.achievementsUnlocked,
      favoriteHero: accState.favoriteHero ?? cmBody.favoriteHero ?? body.favoriteHero,
      unlockedEndings: accState.unlockedEndings ?? cmBody.unlockedEndings ?? body.unlockedEndings,
      oathsCompleted: st.oaths_completed ?? cmBody.oathsCompleted ?? body.oathsCompleted,
    };
    return saveUserProgress(uid, incomingProgress, { merge: true });
  }

  function buildPublicProfile(user, viewerUser = null, { detailed = false } = {}) {
    ensureSocialFields(user);
    const p = normalizePlayerProgress(user.progress || {}, user.uid);
    const cm = user.careerMeta || {};
    const now = Date.now();
    const lastSeen = Number(user.lastSeenMs || user.updatedAtMs || user.createdAtMs || 0);
    const online = now - lastSeen <= ONLINE_THRESHOLD_MS;

    let friendStatus = "none";
    if (viewerUser) {
      ensureSocialFields(viewerUser);
      if (viewerUser.uid === user.uid) friendStatus = "self";
      else if (viewerUser.friends.includes(user.uid)) friendStatus = "friend";
      else if (viewerUser.friendRequestsOut.includes(user.uid)) friendStatus = "outgoing";
      else if (viewerUser.friendRequestsIn.includes(user.uid)) friendStatus = "incoming";
    }

    const derivedXp =
      (Number(p.wins) || 0) * 120 +
      (Number(p.bestFloor) || 1) * 35 +
      (Number(p.bestWave) || 0) * 20 +
      Math.min(2000, Number(p.kills) || 0) +
      (Number(p.bossesKilled) || 0) * 25 +
      p.achievementsUnlocked.length * 45 +
      (Number(cm.oathsCompleted) || 0) * 30;
    const level = Math.max(1, Math.min(99, 1 + Math.floor(derivedXp / 140)));
    const inRun = online && Boolean(user.inRun);
    const status = inRun ? "in_run" : online ? "online" : "offline";
    const currentMode = DARKVAULT_MODES.includes(user.currentMode) ? user.currentMode : "classic";

    const base = {
      uid: user.uid,
      username: user.username,
      displayName: p.accountName || user.username,
      accountName: p.accountName || user.username,
      accountTag: user.accountTag,
      tag: user.accountTag,
      emblem: Number(user.emblem || 0) % 8,
      online,
      inRun,
      status,
      currentMode,
      level,
      friendsCount: Array.isArray(user.friends) ? user.friends.length : 0,
      lastSeenMs: lastSeen,
      createdAtMs: Number(user.createdAtMs || 0),
      runs: p.runs,
      wins: p.wins,
      coopWins: p.coopWins,
      bestFloor: p.bestFloor,
      bestWave: p.bestWave,
      kills: p.kills,
      bossesKilled: p.bossesKilled,
      favoriteHero: cm.favoriteHero || "isaac",
      unlockedEndings: Array.isArray(cm.unlockedEndings) ? cm.unlockedEndings : [],
      achievementsCount: p.achievementsUnlocked.length,
      oathsCompleted: Number(cm.oathsCompleted || 0),
      friendStatus,
    };
    if (detailed) {
      base.unlockedHeroes = p.unlockedHeroes;
      base.achievementsUnlocked = p.achievementsUnlocked;
      base.recentRunsSummary = p.recentRunsSummary;
    }
    return base;
  }

  function listPublicProfiles(query = "", viewerUid = "") {
    const q = String(query || "").trim().toLowerCase();
    const viewer = viewerUid ? state.users.find((u) => u.uid === viewerUid) || null : null;
    return state.users
      .filter((u) => {
        if (!q) return true;
        const p = u.progress || {};
        return (
          String(u.username || "").toLowerCase().includes(q) ||
          String(p.accountName || "").toLowerCase().includes(q) ||
          String(u.accountTag || "").toLowerCase().includes(q)
        );
      })
      .map((u) => buildPublicProfile(u, viewer))
      .sort((a, b) => Number(b.online) - Number(a.online) || b.wins - a.wins || b.bestFloor - a.bestFloor)
      .slice(0, 60);
  }

  function getPublicProfile(targetUid, viewerUid = "") {
    const target = state.users.find((u) => u.uid === targetUid || u.usernameLower === String(targetUid || "").toLowerCase());
    if (!target) return null;
    const viewer = viewerUid ? state.users.find((u) => u.uid === viewerUid) || null : null;
    return buildPublicProfile(target, viewer, { detailed: true });
  }

  function getFriendsState(uid) {
    const me = state.users.find((u) => u.uid === uid);
    if (!me) return null;
    ensureSocialFields(me);
    const mapUsers = (uids) =>
      uids
        .map((id) => state.users.find((u) => u.uid === id))
        .filter(Boolean)
        .map((u) => buildPublicProfile(u, me));
    return {
      friends: mapUsers(me.friends),
      requestsIn: mapUsers(me.friendRequestsIn),
      requestsOut: mapUsers(me.friendRequestsOut),
    };
  }

  function sendFriendRequest(fromUid, targetRaw) {
    const me = state.users.find((u) => u.uid === fromUid);
    if (!me) return { ok: false, status: 404, error: "Аккаунт не найден." };
    ensureSocialFields(me);

    const key = String(targetRaw || "").trim().replace(/^@/, "").toLowerCase();
    if (!key) return { ok: false, status: 400, error: "Укажите логин, тег или UID игрока." };

    const target = state.users.find(
      (u) =>
        String(u.uid || "").toLowerCase() === key ||
        String(u.usernameLower || u.username.toLowerCase()) === key ||
        String(u.accountTag || "").toLowerCase() === key
    );
    if (!target) {
      return { ok: false, status: 404, error: "Игрок не найден." };
    }
    ensureSocialFields(target);
    if (target.uid === me.uid) {
      return { ok: false, status: 400, error: "Нельзя добавить самого себя в друзья." };
    }
    if (me.friends.includes(target.uid)) {
      return { ok: false, status: 409, error: "Игрок уже находится в вашем списке друзей." };
    }

    // Mutual request -> auto accept!
    if (me.friendRequestsIn.includes(target.uid)) {
      me.friendRequestsIn = me.friendRequestsIn.filter((id) => id !== target.uid);
      target.friendRequestsOut = target.friendRequestsOut.filter((id) => id !== me.uid);
      if (!me.friends.includes(target.uid)) me.friends.push(target.uid);
      if (!target.friends.includes(me.uid)) target.friends.push(me.uid);
      me.lastSeenMs = Date.now();
      persist();
      return { ok: true, status: 200, accepted: true, target: buildPublicProfile(target, me) };
    }

    if (!me.friendRequestsOut.includes(target.uid)) {
      me.friendRequestsOut.push(target.uid);
    }
    if (!target.friendRequestsIn.includes(me.uid)) {
      target.friendRequestsIn.push(me.uid);
    }
    me.lastSeenMs = Date.now();
    persist();
    return { ok: true, status: 201, accepted: false, target: buildPublicProfile(target, me) };
  }

  function respondFriendRequest(uid, requesterUid, action = "accept") {
    const me = state.users.find((u) => u.uid === uid);
    const other = state.users.find((u) => u.uid === requesterUid);
    if (!me || !other) return { ok: false, status: 404, error: "Заявка или игрок не найдены." };
    ensureSocialFields(me);
    ensureSocialFields(other);

    const act = String(action || "accept").toLowerCase();
    me.friendRequestsIn = me.friendRequestsIn.filter((id) => id !== other.uid);
    other.friendRequestsOut = other.friendRequestsOut.filter((id) => id !== me.uid);

    if (act === "accept") {
      if (!me.friends.includes(other.uid)) me.friends.push(other.uid);
      if (!other.friends.includes(me.uid)) other.friends.push(me.uid);
    }
    me.lastSeenMs = Date.now();
    persist();
    return { ok: true, status: 200, action: act };
  }

  function removeFriend(uid, targetUid) {
    const me = state.users.find((u) => u.uid === uid);
    if (!me) return { ok: false, status: 404 };
    ensureSocialFields(me);
    me.friends = me.friends.filter((id) => id !== targetUid);
    me.friendRequestsIn = me.friendRequestsIn.filter((id) => id !== targetUid);
    me.friendRequestsOut = me.friendRequestsOut.filter((id) => id !== targetUid);

    const other = state.users.find((u) => u.uid === targetUid);
    if (other) {
      ensureSocialFields(other);
      other.friends = other.friends.filter((id) => id !== uid);
      other.friendRequestsIn = other.friendRequestsIn.filter((id) => id !== uid);
      other.friendRequestsOut = other.friendRequestsOut.filter((id) => id !== uid);
    }
    persist();
    return { ok: true };
  }

  function submitLeaderboardRun(uid, payload = {}) {
    const user = state.users.find((u) => u.uid === uid);
    if (!user) return { ok: false, status: 401, error: "Пользователь не авторизован." };
    const cheatFlags = Array.isArray(payload.cheatFlags) ? payload.cheatFlags : [];
    if (Boolean(payload.isTestRun) || Boolean(payload.test_run) || cheatFlags.length > 0) {
      return {
        ok: false,
        status: 400,
        rejected: true,
        error: "Тестовые забеги с читами или редактором комнат исключены из честного рейтинга.",
      };
    }
    const mode = DARKVAULT_MODES.includes(payload.mode) ? payload.mode : "classic";
    const hero = String(payload.hero || "isaac").slice(0, 32);
    const floor = Math.max(1, Math.min(999, Math.trunc(Number(payload.floor || 1)) || 1));
    const wave = Math.max(0, Math.min(9999, Math.trunc(Number(payload.wave || 0)) || 0));
    const kills = Math.max(0, Math.min(9999999, Math.trunc(Number(payload.kills || 0)) || 0));
    const won = Boolean(payload.won);
    const score = Math.max(
      0,
      Math.min(
        999999999,
        Math.trunc(Number(payload.score || (won ? 1200 : 0) + floor * 250 + wave * 180 + kills * 4)) || 0
      )
    );
    const now = Date.now();

    const idx = lbState.entries.findIndex((e) => e.uid === uid && e.mode === mode);
    if (idx >= 0) {
      const prev = lbState.entries[idx];
      lbState.entries[idx] = {
        uid,
        mode,
        hero: score >= (prev.score || 0) ? hero : prev.hero || hero,
        score: Math.max(prev.score || 0, score),
        wins: (prev.wins || 0) + (won ? 1 : 0),
        runs: (prev.runs || 0) + 1,
        bestFloor: Math.max(prev.bestFloor || 1, floor),
        bestWave: Math.max(prev.bestWave || 0, wave),
        bestKills: Math.max(prev.bestKills || 0, kills),
        updatedAtMs: now,
      };
      persistLb();
      return { ok: true, entry: lbState.entries[idx] };
    }

    const entry = {
      uid,
      mode,
      hero,
      score,
      wins: won ? 1 : 0,
      runs: 1,
      bestFloor: floor,
      bestWave: wave,
      bestKills: kills,
      updatedAtMs: now,
    };
    lbState.entries.push(entry);
    persistLb();
    return { ok: true, entry };
  }

  function getLeaderboard({ mode = "all", scope = "global", sort = "score", viewerUid = "" } = {}) {
    const modeFilter = mode === "all" || DARKVAULT_MODES.includes(mode) ? mode : "all";
    const sortKey = ["score", "wins", "floor", "kills", "wave"].includes(sort) ? sort : "score";
    const viewer = viewerUid ? state.users.find((u) => u.uid === viewerUid) || null : null;

    let allowedUids = null;
    if (scope === "friends") {
      if (!viewer) return [];
      ensureSocialFields(viewer);
      allowedUids = new Set([viewer.uid, ...viewer.friends]);
    }

    const byUid = new Map();
    const rawEntries = lbState.entries.filter((e) => {
      if (allowedUids && !allowedUids.has(e.uid)) return false;
      if (modeFilter !== "all" && e.mode !== modeFilter) return false;
      return true;
    });

    for (const e of rawEntries) {
      const prev = byUid.get(e.uid);
      if (!prev) {
        byUid.set(e.uid, { ...e });
      } else {
        byUid.set(e.uid, {
          ...prev,
          score: Math.max(prev.score || 0, e.score || 0),
          wins: (prev.wins || 0) + (e.wins || 0),
          runs: (prev.runs || 0) + (e.runs || 0),
          bestFloor: Math.max(prev.bestFloor || 1, e.bestFloor || 1),
          bestWave: Math.max(prev.bestWave || 0, e.bestWave || 0),
          bestKills: Math.max(prev.bestKills || 0, e.bestKills || 0),
          hero: (e.score || 0) > (prev.score || 0) ? e.hero : prev.hero,
          updatedAtMs: Math.max(prev.updatedAtMs || 0, e.updatedAtMs || 0),
        });
      }
    }

    // Fallback to synced profile stats when mode === "all" and no run rows yet for user
    if (modeFilter === "all") {
      for (const u of state.users) {
        if (allowedUids && !allowedUids.has(u.uid)) continue;
        if (byUid.has(u.uid)) continue;
        const p = normalizePlayerProgress(u.progress || {}, u.uid);
        if ((p.runs || 0) === 0 && (p.kills || 0) === 0) continue;
        const derivedScore = p.wins * 1200 + p.bestFloor * 250 + p.bestWave * 180 + p.kills * 2;
        byUid.set(u.uid, {
          uid: u.uid,
          mode: "all",
          hero: (u.careerMeta && u.careerMeta.favoriteHero) || "isaac",
          score: derivedScore,
          wins: p.wins,
          runs: p.runs,
          bestFloor: p.bestFloor,
          bestWave: p.bestWave,
          bestKills: p.kills,
          updatedAtMs: u.updatedAtMs || u.createdAtMs || 0,
        });
      }
    }

    const enriched = [];
    for (const row of byUid.values()) {
      const user = state.users.find((u) => u.uid === row.uid);
      if (!user) continue;
      const prof = buildPublicProfile(user, viewer);
      enriched.push({
        uid: row.uid,
        username: prof.username,
        name: prof.accountName,
        tag: prof.accountTag,
        emblem: prof.emblem,
        online: prof.online,
        mode: row.mode,
        hero: row.hero,
        score: row.score,
        wins: row.wins,
        runs: row.runs,
        best_floor: row.bestFloor,
        bestFloor: row.bestFloor,
        best_wave: row.bestWave,
        bestWave: row.bestWave,
        kills: row.bestKills,
      });
    }

    enriched.sort((a, b) => {
      if (sortKey === "wins") return b.wins - a.wins || b.score - a.score;
      if (sortKey === "floor") return b.bestFloor - a.bestFloor || b.score - a.score;
      if (sortKey === "kills") return b.kills - a.kills || b.score - a.score;
      if (sortKey === "wave") return b.bestWave - a.bestWave || b.score - a.score;
      return b.score - a.score || b.wins - a.wins;
    });

    return enriched.slice(0, 100).map((row, idx) => ({ rank: idx + 1, ...row }));
  }

  function saveGhostRun(uid, modeRaw, payload = {}) {
    const user = state.users.find((u) => u.uid === uid);
    if (!user) return { ok: false, status: 401, error: "Требуется авторизация." };
    const cheatFlags = Array.isArray(payload.cheatFlags) ? payload.cheatFlags : [];
    if (Boolean(payload.isTestRun) || Boolean(payload.test_run) || cheatFlags.length > 0) {
      return { ok: false, status: 400, rejected: true, error: "Тестовые забеги не допускаются в призрачные повторы." };
    }
    const mode = DARKVAULT_MODES.includes(modeRaw) ? modeRaw : "classic";
    const samplesRaw = Array.isArray(payload.samples) ? payload.samples : [];
    if (samplesRaw.length < 2) {
      return { ok: false, status: 400, error: "Недостаточно кадров повтора." };
    }
    const samples = samplesRaw.slice(0, 600).map((s) => [
      Math.max(0, Math.min(2000, Math.round(Number(s?.[0] ?? s?.x ?? 0)))),
      Math.max(0, Math.min(2000, Math.round(Number(s?.[1] ?? s?.y ?? 0)))),
      Math.max(0, Math.min(99999, Math.round(Number(s?.[2] ?? s?.t ?? 0)))),
    ]);
    const score = Math.max(0, Math.min(999999999, Math.trunc(Number(payload.score || 0)) || 0));
    const prev = ghostState.byMode[mode];
    if (prev && Number(prev.score || 0) > score) {
      return { ok: true, replaced: false, ghost: prev };
    }
    const entry = {
      uid: user.uid,
      username: user.username,
      displayName: user.progress?.accountName || user.username,
      mode,
      hero: String(payload.hero || "isaac").slice(0, 32),
      floor: Math.max(1, Math.min(999, Math.trunc(Number(payload.floor || 1)) || 1)),
      score,
      won: Boolean(payload.won),
      samples,
      updatedAtMs: Date.now(),
    };
    ghostState.byMode[mode] = entry;
    persistGhosts();
    return { ok: true, replaced: true, ghost: entry };
  }

  function getBestGhostRun(modeRaw) {
    const mode = DARKVAULT_MODES.includes(modeRaw) ? modeRaw : "classic";
    return ghostState.byMode[mode] || null;
  }

  return {
    filePath,
    lbFilePath,
    ghostFilePath,
    registerUser,
    loginUser,
    authenticateToken,
    touchPresence,
    revokeToken,
    saveUserProgress,
    syncUserFromClient,
    listPublicProfiles,
    getPublicProfile,
    getFriendsState,
    sendFriendRequest,
    respondFriendRequest,
    removeFriend,
    submitLeaderboardRun,
    getLeaderboard,
    saveGhostRun,
    getBestGhostRun,
  };
}

