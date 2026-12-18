/**
 * DARKVAULT («Подземелье Тьмы») — чистый кросс-платформенный модуль
 * синхронизации учётных записей, прогресса и резервных копий `.dvbackup`.
 * Совместим с `GAME/accounts.py` (`darkvault_full_backup_v1`).
 */

export const DVBACKUP_EXTENSION = ".dvbackup";
export const DVBACKUP_FORMAT = "darkvault_full_backup_v1";
export const LOCAL_ACCOUNT_STORAGE_KEY = "darkvault_account_progress_v1";
export const GUEST_MODE_STORAGE_KEY = "darkvault_guest_mode_v1";

export const EMBLEM_NAMES_RU = Object.freeze([
  "Око Бездны",
  "Тень Кинжала",
  "Серп Луны",
  "Корона Пепла",
  "Череп Мастера",
  "Крыло Фантома",
  "Ключ Склепа",
  "Руна Затмения",
]);

export const HERO_CATALOG_META = Object.freeze([
  { id: "isaac", name: "Корвин", starter: true },
  { id: "magdalene", name: "Мира", starter: true },
  { id: "cain", name: "Векс", starter: true },
  { id: "lazarus", name: "Ашер", starter: false },
  { id: "samson", name: "Грим", starter: false },
  { id: "eve", name: "Моргана", starter: false },
  { id: "judas", name: "Кайр", starter: false },
  { id: "bethany", name: "Лира", starter: false },
  { id: "apollyon", name: "Обсидиан", starter: false },
  { id: "keeper", name: "Мидас", starter: false },
  { id: "nocturne", name: "Ноктюрн", starter: false },
  { id: "alchemist", name: "Алхимик", starter: false },
  { id: "lilith", name: "Никс", starter: false },
  { id: "forgotten", name: "Костяной Страж", starter: false },
  { id: "eden", name: "Оракул", starter: false },
  { id: "chrono", name: "Хронос", starter: false },
  { id: "warden", name: "Страж", starter: false },
  { id: "azazel", name: "Морок", starter: false },
  { id: "veil", name: "Вуаль", starter: false },
  { id: "seraph", name: "Серафим", starter: false },
  { id: "maelstrom", name: "Вихрь", starter: false },
  { id: "lost", name: "Фантом", starter: false },
]);

export const STARTER_HERO_IDS = Object.freeze(["isaac", "magdalene", "cain"]);
export const ALL_HERO_IDS = Object.freeze(HERO_CATALOG_META.map((h) => h.id));

/**
 * Сериализует JSON в каноническом виде, идентичном
 * Python `json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))`.
 */
export function canonicalJsonStringify(value) {
  if (value === null || typeof value !== "object") {
    return JSON.stringify(value);
  }
  if (Array.isArray(value)) {
    return "[" + value.map((item) => (item === undefined ? "null" : canonicalJsonStringify(item))).join(",") + "]";
  }
  const keys = Object.keys(value)
    .filter((k) => value[k] !== undefined)
    .sort();
  const parts = [];
  for (const k of keys) {
    parts.push(`${JSON.stringify(k)}:${canonicalJsonStringify(value[k])}`);
  }
  return "{" + parts.join(",") + "}";
}

export async function computePayloadSha256(payloadObj) {
  const canonical = canonicalJsonStringify(payloadObj);
  const bytes = new TextEncoder().encode(canonical);
  const subtle = globalThis.crypto?.subtle;
  if (!subtle) {
    throw new Error("WebCrypto subtle SHA-256 недоступен в текущей среде.");
  }
  const digest = await subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(digest))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

function clampInt(val, min, max, fallback = min) {
  const n = Math.trunc(Number(val));
  if (!Number.isFinite(n)) return fallback;
  return Math.max(min, Math.min(max, n));
}

function sanitizeId(raw, fallback = "main", maxLen = 32) {
  const cleaned = String(raw || "")
    .trim()
    .replace(/[^a-zA-Z0-9_\-]+/g, "_")
    .replace(/^_+|_+$/g, "");
  if (!cleaned) return fallback;
  return cleaned.slice(0, maxLen);
}

function sanitizeStringList(list, maxItems, maxItemLen) {
  const out = [];
  const seen = new Set();
  for (const item of Array.isArray(list) ? list : []) {
    const s = String(item || "").trim();
    if (!s || s.length > maxItemLen || seen.has(s)) continue;
    seen.add(s);
    out.push(s);
    if (out.length >= maxItems) break;
  }
  return out;
}

export function createDefaultProgress(uid = "local_player") {
  return {
    uid: sanitizeId(uid, "local_player", 128),
    profileId: "main",
    accountId: "dv_main_01",
    accountName: "Скиталец",
    accountTag: "DV-01",
    emblem: 0,
    bestFloor: 1,
    bestWave: 0,
    runs: 0,
    wins: 0,
    coopWins: 0,
    kills: 0,
    bossesKilled: 0,
    unlockedHeroes: [...STARTER_HERO_IDS],
    achievementsUnlocked: [],
    recentRunsSummary: [],
    activeBackupSha: "",
  };
}

export function normalizePlayerProgress(input = {}, uidOverride = "") {
  const base = createDefaultProgress(uidOverride || input.uid || "local_player");
  const uid = sanitizeId(uidOverride || input.uid || base.uid, base.uid, 128);
  const profileId = sanitizeId(input.profileId || base.profileId, "main", 64);
  const accountId = sanitizeId(input.accountId || base.accountId, base.accountId, 32);
  const accountName = String(input.accountName || base.accountName).trim().slice(0, 40) || "Скиталец";
  const accountTag =
    String(input.accountTag || base.accountTag)
      .trim()
      .toUpperCase()
      .slice(0, 16) || "DV-01";

  const rawHeroes = sanitizeStringList(input.unlockedHeroes, 32, 32).filter((h) => ALL_HERO_IDS.includes(h));
  const heroSet = new Set([...STARTER_HERO_IDS, ...rawHeroes]);

  return {
    uid,
    profileId,
    accountId,
    accountName,
    accountTag,
    emblem: clampInt(input.emblem, 0, 7, 0),
    bestFloor: clampInt(input.bestFloor, 1, 999, 1),
    bestWave: clampInt(input.bestWave, 0, 9999, 0),
    runs: clampInt(input.runs, 0, 999999, 0),
    wins: clampInt(input.wins, 0, 999999, 0),
    coopWins: clampInt(input.coopWins, 0, 999999, 0),
    kills: clampInt(input.kills, 0, 99999999, 0),
    bossesKilled: clampInt(input.bossesKilled, 0, 999999, 0),
    unlockedHeroes: Array.from(heroSet).slice(0, 32),
    achievementsUnlocked: sanitizeStringList(input.achievementsUnlocked, 200, 64),
    recentRunsSummary: sanitizeStringList(input.recentRunsSummary, 12, 120),
    activeBackupSha: String(input.activeBackupSha || "")
      .trim()
      .replace(/[^a-fA-F0-9]/g, "")
      .slice(0, 64),
  };
}

export function mergeProgressSnapshots(localData = {}, cloudData = {}, uidOverride = "") {
  const a = normalizePlayerProgress(localData, uidOverride || localData.uid || cloudData.uid);
  const b = normalizePlayerProgress(cloudData, uidOverride || cloudData.uid || localData.uid);

  const heroSet = new Set([...STARTER_HERO_IDS, ...a.unlockedHeroes, ...b.unlockedHeroes]);
  const achSet = new Set([...a.achievementsUnlocked, ...b.achievementsUnlocked]);
  const runsSet = [];
  for (const item of [...b.recentRunsSummary, ...a.recentRunsSummary]) {
    if (!runsSet.includes(item)) runsSet.push(item);
    if (runsSet.length >= 12) break;
  }

  // Prefer real non-guest name/tag from cloud if local is a guest/default placeholder, or if cloud has >= runs
  const defaultNames = new Set(["Скиталец", "Гость", "Guest", "Wanderer"]);
  const aIsPlaceholder = defaultNames.has(a.accountName) || a.accountTag === "GUEST";
  const bIsPlaceholder = defaultNames.has(b.accountName) || b.accountTag === "GUEST";
  const preferBName =
    (!bIsPlaceholder && aIsPlaceholder) ||
    (!bIsPlaceholder && b.runs >= a.runs);
  return normalizePlayerProgress(
    {
      uid: a.uid,
      profileId: a.profileId,
      accountId: b.accountId || a.accountId,
      accountName: preferBName ? b.accountName : a.accountName,
      accountTag: preferBName ? b.accountTag : a.accountTag,
      emblem: preferBName ? b.emblem : a.emblem,
      bestFloor: Math.max(a.bestFloor, b.bestFloor),
      bestWave: Math.max(a.bestWave, b.bestWave),
      runs: Math.max(a.runs, b.runs),
      wins: Math.max(a.wins, b.wins),
      coopWins: Math.max(a.coopWins, b.coopWins),
      kills: Math.max(a.kills, b.kills),
      bossesKilled: Math.max(a.bossesKilled, b.bossesKilled),
      unlockedHeroes: Array.from(heroSet),
      achievementsUnlocked: Array.from(achSet),
      recentRunsSummary: runsSet,
      activeBackupSha: b.activeBackupSha || a.activeBackupSha,
    },
    a.uid
  );
}

/**
 * Разбирает `.dvbackup` (`darkvault_full_backup_v1`) или `accounts.json` из игры DarkVault.
 */
export async function parseDvBackupText(rawText, { uid = "local_player", verifyChecksum = true } = {}) {
  let parsed;
  try {
    parsed = JSON.parse(String(rawText || ""));
  } catch (_) {
    return { ok: false, error: "Файл не является корректным JSON / .dvbackup." };
  }
  if (!parsed || typeof parsed !== "object") {
    return { ok: false, error: "Пустое содержимое файла." };
  }

  let payload = parsed;
  let checksumShort = "";

  if (parsed.format === DVBACKUP_FORMAT) {
    if (!parsed.payload || typeof parsed.payload !== "object") {
      return { ok: false, error: "В файле .dvbackup отсутствует секция payload." };
    }
    const actualSha = await computePayloadSha256(parsed.payload);
    if (verifyChecksum && parsed.sha256 && parsed.sha256 !== actualSha) {
      return { ok: false, error: "Контрольная сумма SHA-256 не совпадает (файл повреждён)." };
    }
    payload = parsed.payload;
    checksumShort = actualSha.slice(0, 64);
  } else if (!Array.isArray(parsed.accounts)) {
    return { ok: false, error: "Неизвестный формат файла (ожидается .dvbackup или accounts.json)." };
  }

  const accounts = Array.isArray(payload.accounts) ? payload.accounts : [];
  if (accounts.length === 0) {
    return { ok: false, error: "Внутри файла не найдено ни одного профиля игрока." };
  }

  const active = accounts.find((a) => a && a.id === payload.active_id) || accounts[0];
  const st = active?.stats && typeof active.stats === "object" ? active.stats : {};
  const achMap = active?.achievements && typeof active.achievements === "object" ? active.achievements : {};
  const runsRaw = Array.isArray(active?.recent_runs) ? active.recent_runs : [];

  const unlockedSet = new Set(STARTER_HERO_IDS);
  for (const h of Array.isArray(st.heroes_won) ? st.heroes_won : []) {
    if (ALL_HERO_IDS.includes(h)) unlockedSet.add(h);
  }
  if (st.runs_by_hero && typeof st.runs_by_hero === "object") {
    for (const h of Object.keys(st.runs_by_hero)) {
      if (ALL_HERO_IDS.includes(h)) unlockedSet.add(h);
    }
  }
  // Respect explicit unlocked_heroes if exported by newer builds
  for (const h of Array.isArray(active?.unlocked_heroes) ? active.unlocked_heroes : []) {
    if (ALL_HERO_IDS.includes(h)) unlockedSet.add(h);
  }

  const recentRunsSummary = runsRaw.slice(0, 12).map((r) => {
    const hero = String(r?.hero || "isaac");
    const floor = clampInt(r?.floor, 1, 999, 1);
    const kills = clampInt(r?.kills, 0, 999999, 0);
    const res = r?.won ? "Победа" : "Поражение";
    return `${hero} · Ярус ${floor} · ${kills} врагов · ${res}`.slice(0, 120);
  });

  const progress = normalizePlayerProgress(
    {
      uid,
      profileId: "main",
      accountId: active.id || "dv_main_01",
      accountName: active.name || "Скиталец",
      accountTag: active.tag || "DV-01",
      emblem: active.emblem ?? 0,
      bestFloor: st.best_floor ?? 1,
      bestWave: st.best_wave ?? 0,
      runs: st.runs ?? 0,
      wins: st.wins ?? 0,
      coopWins: st.coop_wins ?? 0,
      kills: st.kills ?? 0,
      bossesKilled: st.bosses_killed ?? 0,
      unlockedHeroes: Array.from(unlockedSet),
      achievementsUnlocked: Object.keys(achMap),
      recentRunsSummary,
      activeBackupSha: checksumShort,
    },
    uid
  );

  return {
    ok: true,
    progress,
    accountsCount: accounts.length,
    savesCount: payload.saves && typeof payload.saves === "object" ? Object.keys(payload.saves).length : 0,
  };
}

/**
 * Создаёт полностью валидный файл `.dvbackup` (`darkvault_full_backup_v1`),
 * который игра (`GAME/accounts.py`) сможет импортировать и объединить.
 */
export async function buildDvBackupBundle(progressInput = {}, nowSec = Math.floor(Date.now() / 1000)) {
  const p = normalizePlayerProgress(progressInput);
  const achievements = {};
  for (const achId of p.achievementsUnlocked) {
    achievements[achId] = nowSec;
  }
  const runsByHero = {};
  for (const h of p.unlockedHeroes) {
    runsByHero[h] = STARTER_HERO_IDS.includes(h) ? 0 : 1;
  }

  const accountObj = {
    id: p.accountId,
    name: p.accountName.slice(0, 20),
    tag: p.accountTag.slice(0, 10),
    emblem: p.emblem,
    created_at: nowSec,
    updated_at: nowSec,
    unlocked_heroes: p.unlockedHeroes,
    stats: {
      runs: p.runs,
      wins: p.wins,
      coop_wins: p.coopWins,
      kills: p.kills,
      bosses_killed: p.bossesKilled,
      best_floor: p.bestFloor,
      best_wave: p.bestWave,
      heroes_won: p.wins > 0 ? p.unlockedHeroes.slice(0, 5) : [],
      runs_by_hero: runsByHero,
    },
    achievements,
    recent_runs: [],
    pending_daily_bonus: null,
  };

  const payload = {
    active_id: accountObj.id,
    accounts: [accountObj],
    saves: {},
    mods_config: {},
    mods_files: {},
    shared_seeds: [],
    quests_state: null,
  };

  const sha256 = await computePayloadSha256(payload);
  return {
    format: DVBACKUP_FORMAT,
    exported_at: nowSec,
    app: "DarkVault",
    sha256,
    payload,
  };
}

export function loadLocalAccountProgress(storage = globalThis.localStorage) {
  try {
    const raw = storage?.getItem?.(LOCAL_ACCOUNT_STORAGE_KEY);
    if (!raw) return createDefaultProgress("local_player");
    const parsed = JSON.parse(raw);
    return normalizePlayerProgress(parsed, parsed?.uid || "local_player");
  } catch (_) {
    return createDefaultProgress("local_player");
  }
}

export function saveLocalAccountProgress(progress, storage = globalThis.localStorage) {
  const norm = normalizePlayerProgress(progress, progress?.uid || "local_player");
  try {
    storage?.setItem?.(LOCAL_ACCOUNT_STORAGE_KEY, JSON.stringify(norm));
  } catch (_) {}
  return norm;
}

export function isGuestModeEnabled(storage = globalThis.localStorage) {
  try {
    return storage?.getItem?.(GUEST_MODE_STORAGE_KEY) === "1";
  } catch (_) {
    return false;
  }
}

export function setGuestModeEnabled(enabled, storage = globalThis.localStorage) {
  try {
    if (enabled) {
      storage?.setItem?.(GUEST_MODE_STORAGE_KEY, "1");
    } else {
      storage?.removeItem?.(GUEST_MODE_STORAGE_KEY);
    }
  } catch (_) {}
  return Boolean(enabled);
}

