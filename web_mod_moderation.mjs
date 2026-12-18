import {
  parseModMetadata,
  validatePythonLikeSyntax,
} from "./web_mod_editor.mjs";

export const ADMIN_BOOTSTRAP_EMAIL = "maksimpoliebko100@gmail.com";
export const ADMIN_BOOTSTRAP_EMAILS = [
  "maksimpoliebko100@gmail.com",
  "sjdnafs@gmail.com",
];

export function isBootstrapAdminEmail(email) {
  const normalized = String(email || "").trim().toLowerCase();
  return ADMIN_BOOTSTRAP_EMAILS.includes(normalized);
}

export const MOD_CATEGORIES = [
  { id: "item", label: "Артефакты и реликвии" },
  { id: "hero", label: "Новые герои" },
  { id: "gameplay", label: "Геймплей и комнаты" },
  { id: "balance", label: "Баланс и хардкор" },
  { id: "coop", label: "Кооператив / LAN" },
  { id: "dialogues", label: "Диалоги (21 NPC)" },
  { id: "oaths", label: "Присяги и контракты" },
  { id: "companions", label: "Компаньоны и ИИ" },
  { id: "rooms", label: "Комнаты и боссы" },
  { id: "other", label: "Другое" },
];

export const MODERATION_STATUS_LABELS = {
  pending: "На проверке",
  changes_requested: "Нужны правки",
  approved: "Одобрен в игру",
  rejected: "Отклонён",
};

export const SUBMISSION_LIMITS = {
  id: { min: 1, max: 128, pattern: /^[a-zA-Z0-9_\-]+$/ },
  authorName: { min: 1, max: 60 },
  title: { min: 2, max: 80 },
  filename: { min: 4, max: 64, pattern: /^[a-z0-9][a-z0-9_\-]{0,58}\.py$/ },
  version: { min: 1, max: 20 },
  description: { min: 4, max: 400 },
  moderatorNote: { min: 0, max: 500 },
  code: { min: 10, max: 65000 },
  reviewComment: { min: 0, max: 600 },
  hooksMax: 12,
};

const DANGEROUS_PATTERNS = [
  { re: /\b(?:import\s+subprocess|from\s+subprocess\b)/m, msg: "Запрещён модуль subprocess (запуск внешних процессов)." },
  { re: /\b(?:import\s+os|from\s+os\b|os\.system|os\.popen|os\.remove|os\.unlink)\b/m, msg: "Запрещён прямой доступ к модулю os." },
  { re: /\b(?:import\s+socket|from\s+socket\b|import\s+urllib|import\s+requests)\b/m, msg: "Запрещены сетевые модули (socket/urllib/requests)." },
  { re: /\b(?:import\s+shutil|from\s+shutil\b|import\s+ctypes|from\s+ctypes\b)\b/m, msg: "Запрещены системные модули (shutil/ctypes)." },
  { re: /(?:^|[^A-Za-z0-9_])(?:eval|exec|__import__|compile)\s*\(/m, msg: "Запрещено динамическое выполнение кода (eval/exec/__import__)." },
  { re: /(?:^|[^A-Za-z0-9_])open\s*\(/m, msg: "Запрещён прямой доступ к файловой системе через open()." },
];

export function getCategoryLabel(categoryId) {
  const found = MOD_CATEGORIES.find((c) => c.id === categoryId);
  return found ? found.label : "Другое";
}

export function getStatusLabel(status) {
  return MODERATION_STATUS_LABELS[status] || "На проверке";
}

export function sanitizeSubmissionFilename(rawName) {
  let stem = String(rawName || "")
    .trim()
    .toLowerCase()
    .replace(/\.py$/i, "")
    .replace(/[^a-z0-9_-]+/g, "_")
    .replace(/^[_-]+|[_-]+$/g, "");
  if (!stem || !/^[a-z0-9]/.test(stem)) {
    stem = stem ? `mod_${stem}` : "community_mod";
  }
  stem = stem.slice(0, 58).replace(/[_-]+$/g, "") || "community_mod";
  return `${stem}.py`;
}

export function generateSubmissionId(filename) {
  const base = String(filename || "mod")
    .replace(/\.py$/i, "")
    .replace(/[^a-zA-Z0-9_-]+/g, "_")
    .replace(/^_+|_+$/g, "")
    .slice(0, 40) || "mod";
  const rand = Math.random().toString(36).slice(2, 8);
  const stamp = Date.now().toString(36);
  const candidate = `sub_${base}_${stamp}_${rand}`.slice(0, 120);
  return candidate.replace(/[^a-zA-Z0-9_-]/g, "_");
}

export function inspectModSecurity(code) {
  const src = String(code || "");
  const blockers = [];
  const warnings = [];
  for (const rule of DANGEROUS_PATTERNS) {
    if (rule.re.test(src)) {
      blockers.push(rule.msg);
    }
  }
  if (!/\bdef\s+on_[a-z_]+\s*\(/m.test(src)) {
    warnings.push("Не найден ни один хук DarkVault (on_register, on_player_init, on_run_start и др.).");
  }
  return {
    safe: blockers.length === 0,
    blockers,
    warnings,
  };
}

export function validateModSubmissionPayload(input) {
  const raw = input && typeof input === "object" ? input : {};
  const errors = [];

  const code = String(raw.code || "").replace(/\r\n/g, "\n");
  const syntax = validatePythonLikeSyntax(code);
  const security = inspectModSecurity(code);
  const meta = parseModMetadata(code, raw.filename || "community_mod.py");

  const title = String(raw.title ?? meta.title ?? "").trim().slice(0, SUBMISSION_LIMITS.title.max);
  const filename = sanitizeSubmissionFilename(raw.filename || title);
  const authorName = String(raw.authorName || "").trim().slice(0, SUBMISSION_LIMITS.authorName.max);
  const category = MOD_CATEGORIES.some((c) => c.id === raw.category) ? raw.category : "gameplay";
  const version = String(raw.version || "1.0").trim().slice(0, SUBMISSION_LIMITS.version.max) || "1.0";
  const description = String(raw.description ?? meta.desc ?? "").trim().slice(0, SUBMISSION_LIMITS.description.max);
  const moderatorNote = String(raw.moderatorNote || "").trim().slice(0, SUBMISSION_LIMITS.moderatorNote.max);

  if (authorName.length < SUBMISSION_LIMITS.authorName.min) {
    errors.push("Укажите имя или никнейм автора.");
  }
  if (title.length < SUBMISSION_LIMITS.title.min) {
    errors.push("Название мода должно содержать минимум 2 символа.");
  }
  if (!SUBMISSION_LIMITS.filename.pattern.test(filename) || filename.length > SUBMISSION_LIMITS.filename.max) {
    errors.push("Имя файла должно состоять из латиницы, цифр, '_' или '-' и заканчиваться на .py.");
  }
  if (description.length < SUBMISSION_LIMITS.description.min) {
    errors.push("Добавьте краткое описание мода (минимум 4 символа).");
  }
  if (code.trim().length < SUBMISSION_LIMITS.code.min) {
    errors.push("Исходный код мода слишком короткий (минимум 10 символов).");
  }
  if (code.length > SUBMISSION_LIMITS.code.max) {
    errors.push("Размер кода мода превышает лимит 65 000 символов.");
  }
  if (!syntax.valid) {
    errors.push(syntax.errors[0] || "Ошибка синтаксиса Python.");
  }
  if (!security.safe) {
    errors.push(security.blockers[0]);
  }

  const hooks = syntax.hooks
    .map((h) => String(h).slice(0, 40))
    .filter((h) => h.length > 0)
    .slice(0, SUBMISSION_LIMITS.hooksMax);

  return {
    valid: errors.length === 0,
    errors,
    syntax,
    security,
    normalized: {
      authorName,
      title,
      filename,
      category,
      version,
      description,
      moderatorNote,
      code,
      hooks,
    },
  };
}

export function createSubmissionDocData(validatedNormalized, user, existingId = null) {
  const id = existingId && SUBMISSION_LIMITS.id.pattern.test(existingId)
    ? existingId
    : generateSubmissionId(validatedNormalized.filename);

  return {
    id,
    authorUid: String(user.uid),
    authorName: validatedNormalized.authorName,
    title: validatedNormalized.title,
    filename: validatedNormalized.filename,
    category: validatedNormalized.category,
    version: validatedNormalized.version,
    description: validatedNormalized.description,
    moderatorNote: validatedNormalized.moderatorNote,
    code: validatedNormalized.code,
    hooks: Array.isArray(validatedNormalized.hooks) ? validatedNormalized.hooks.slice(0, 12) : [],
    status: "pending",
    reviewComment: "",
    reviewedByUid: "",
  };
}

export function buildGameReadyModFile(submission) {
  const code = String(submission?.code || "").trimEnd();
  if (!code) return "";
  if (/\bMOD_META\s*=/.test(code) || /\bMOD_NAME\s*=/.test(code)) {
    return `${code}\n`;
  }
  const safeId = String(submission?.filename || "community_mod.py")
    .replace(/\.py$/i, "")
    .replace(/[^a-zA-Z0-9_-]+/g, "_")
    .toLowerCase();
  const esc = (v) => String(v || "").replace(/\\/g, "\\\\").replace(/"/g, '\\"').replace(/\r?\n/g, " ");
  const header = [
    `# DarkVault Approved Community Mod`,
    `MOD_META = {`,
    `    "id": "${esc(safeId)}",`,
    `    "name": "${esc(submission?.title || safeId)}",`,
    `    "version": "${esc(submission?.version || "1.0")}",`,
    `    "author": "${esc(submission?.authorName || "Community")}",`,
    `    "scope": "global",`,
    `    "description": "${esc(submission?.description || "Community mod for DarkVault.")}",`,
    `}`,
    ``,
  ].join("\n");
  return `${header}\n${code}\n`;
}

export function isSubmissionTerminalForAuthor(status) {
  return status === "approved" || status === "rejected";
}
