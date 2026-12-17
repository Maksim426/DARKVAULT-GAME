import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { mergeProgressSnapshots, normalizePlayerProgress } from "./web_account_sync.mjs";

const USERNAME_RE = /^[a-zA-Z0-9_.\-а-яА-ЯёЁ]{3,24}$/;
const EMAIL_RE = /^[^\s@<>]{1,64}@[^\s@<>]{1,120}\.[^\s@<>]{2,24}$/;
const TOKEN_TTL_MS = 1000 * 60 * 60 * 24 * 14; // 14 days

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

export function validateUsername(username) {
  const clean = String(username || "").trim();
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
  const clean = String(email || "").trim().toLowerCase();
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

export function publicUserView(user) {
  return {
    uid: user.uid,
    username: user.username,
    email: user.email,
    accountTag: user.accountTag,
    emblem: Number(user.emblem || 0) % 8,
    createdAtMs: Number(user.createdAtMs || 0),
  };
}

export function createAuthStore(dataDir, { sessionSecret = "" } = {}) {
  const resolvedDir = path.resolve(String(dataDir || "data"));
  const filePath = path.join(resolvedDir, "accounts_auth.json");
  const signingKey = String(
    sessionSecret || process.env.DARKVAULT_SESSION_SECRET || process.env.SESSION_SECRET || ""
  ).trim() || crypto.randomBytes(32).toString("hex");

  let state = {
    version: 1,
    users: [],
    revokedJtis: [],
  };

  function load() {
    const raw = safeReadJson(filePath, null);
    if (raw && typeof raw === "object") {
      state = {
        version: 1,
        users: Array.isArray(raw.users) ? raw.users.filter((u) => u && u.uid && u.username) : [],
        revokedJtis: Array.isArray(raw.revokedJtis) ? raw.revokedJtis.slice(-500) : [],
      };
    }
  }

  function persist() {
    atomicWriteJson(filePath, state);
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

    const userRecord = {
      uid,
      username: uCheck.value,
      usernameLower,
      email: emailLower,
      accountTag: tagClean,
      emblem: emblemClean,
      passwordHash: hashPassword(pCheck.value),
      createdAtMs: now,
      updatedAtMs: now,
      progress: baseProgress,
    };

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
    const cleanLogin = String(login || "").trim().toLowerCase();
    if (!cleanLogin) {
      return { ok: false, status: 400, field: "login", error: "Введите логин или почту." };
    }
    if (typeof password !== "string" || !password) {
      return { ok: false, status: 400, field: "password", error: "Введите пароль." };
    }

    const user = state.users.find(
      (u) =>
        String(u.usernameLower || u.username.toLowerCase()) === cleanLogin ||
        String(u.email || "").toLowerCase() === cleanLogin
    );

    if (!user || !verifyPassword(password, user.passwordHash)) {
      return {
        ok: false,
        status: 401,
        field: "password",
        error: "Неверный логин/почта или пароль.",
      };
    }

    if (mergeGuest && guestProgress && typeof guestProgress === "object") {
      user.progress = mergeProgressSnapshots(guestProgress, user.progress, user.uid);
      user.updatedAtMs = Date.now();
      persist();
    }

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
    return { payload, user };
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
    const cur = normalizePlayerProgress(user.progress || {}, user.uid);
    const inc = normalizePlayerProgress(incomingProgress || {}, user.uid);
    const next = merge ? mergeProgressSnapshots(inc, cur, user.uid) : inc;
    // Allow explicit profile name/tag/emblem updates from authenticated user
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
    user.updatedAtMs = Date.now();
    persist();
    return {
      user: publicUserView(user),
      progress: user.progress,
    };
  }

  return {
    filePath,
    registerUser,
    loginUser,
    authenticateToken,
    revokeToken,
    saveUserProgress,
  };
}
