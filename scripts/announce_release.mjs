#!/usr/bin/env node
/**
 * DARKVAULT («Подземелье Тьмы») — автопостинг анонсов обновлений
 * в Telegram-канал и на стену сообщества ВКонтакте.
 *
 * Запускается из GitHub Actions после сборки и публикации релиза
 * (а также вручную: `node scripts/announce_release.mjs [--dry-run]`).
 */

import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { pathToFileURL } from "node:url";
import { DARKVAULT_LINKS, resolveDarkVaultEnv } from "./env_config.mjs";

const VK_API_VERSION = "5.199";
const TG_CAPTION_LIMIT = 1024;
const TG_MESSAGE_LIMIT = 4096;
const MAX_SCREENSHOTS = 4;
const MAX_IMAGE_BYTES = 10 * 1024 * 1024;
const IMAGE_EXTS = new Set([".png", ".jpg", ".jpeg", ".webp"]);

export const SCREENSHOT_SEARCH_DIRS = Object.freeze([
  "screenshots",
  path.join("assets", "screenshots"),
  path.join("docs", "screenshots"),
]);

export function getMimeTypeForImage(filePath) {
  const ext = path.extname(String(filePath || "")).toLowerCase();
  if (ext === ".png") return "image/png";
  if (ext === ".webp") return "image/webp";
  return "image/jpeg";
}

export function isAllowedVkUploadUrl(rawUrl) {
  try {
    const u = new URL(String(rawUrl || ""));
    if (u.protocol !== "https:") return false;
    return /^(?:[a-z0-9-]+\.)?(?:vk\.com|userapi\.com|vk-cdn\.net|vk\.ru)$/i.test(u.hostname);
  } catch (_) {
    return false;
  }
}

export function resolveReleaseVersion({
  releaseVersion = "",
  githubRefName = "",
  githubRef = "",
  githubSha = "",
} = {}) {
  const explicit = String(releaseVersion || "").trim();
  if (explicit) return explicit;
  const ref = String(githubRef || "");
  const refName = String(githubRefName || "").trim();
  if (ref.startsWith("refs/tags/v") && refName) {
    return refName.replace(/^v/i, "");
  }
  const shortSha = String(githubSha || "").trim().slice(0, 7);
  return shortSha ? `alpha-${shortSha}` : "latest";
}

export function collectGitCommits({
  cwd = process.cwd(),
  limit = 10,
  runGit = null,
} = {}) {
  const execGit =
    runGit ||
    ((args) =>
      execFileSync("git", args, {
        cwd,
        encoding: "utf8",
        stdio: ["ignore", "pipe", "ignore"],
      }));

  try {
    let range = "";
    try {
      const prevTag = String(execGit(["describe", "--tags", "--abbrev=0", "HEAD~1"]) || "").trim();
      if (prevTag && /^[a-zA-Z0-9._/-]{1,64}$/.test(prevTag)) {
        range = `${prevTag}..HEAD`;
      }
    } catch (_) {
      range = "";
    }

    const args = ["log", "--no-merges", `-n`, String(Math.max(1, Math.min(30, limit))), "--pretty=format:%h %s"];
    if (range) args.push(range);

    const out = String(execGit(args) || "").trim();
    if (!out && range) {
      const fallbackOut = String(
        execGit(["log", "--no-merges", `-n`, String(Math.max(1, Math.min(30, limit))), "--pretty=format:%h %s"]) || ""
      ).trim();
      return parseCommitLines(fallbackOut);
    }
    return parseCommitLines(out);
  } catch (_) {
    return [];
  }
}

function parseCommitLines(rawLog) {
  return String(rawLog || "")
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => {
      const match = line.match(/^([0-9a-f]{5,12})\s+(.+)$/i);
      if (!match) return { hash: "", subject: line };
      return { hash: match[1], subject: match[2].trim() };
    })
    .filter((c) => c.subject && !/^merge\b/i.test(c.subject));
}

export function findScreenshotFiles(rootDir = process.cwd(), maxCount = MAX_SCREENSHOTS) {
  const safeRoot = path.resolve(rootDir);
  const found = [];

  for (const relDir of SCREENSHOT_SEARCH_DIRS) {
    const dirPath = path.resolve(safeRoot, relDir);
    if (!dirPath.startsWith(safeRoot + path.sep)) continue;
    if (!fs.existsSync(dirPath)) continue;

    let stat;
    try {
      stat = fs.statSync(dirPath);
    } catch (_) {
      continue;
    }
    if (!stat.isDirectory()) continue;

    const entries = fs
      .readdirSync(dirPath, { withFileTypes: true })
      .filter((e) => e.isFile())
      .map((e) => e.name)
      .sort((a, b) => a.localeCompare(b, "en"));

    for (const filename of entries) {
      if (found.length >= maxCount) break;
      const ext = path.extname(filename).toLowerCase();
      if (!IMAGE_EXTS.has(ext)) continue;

      const absFile = path.resolve(dirPath, filename);
      if (!absFile.startsWith(dirPath + path.sep)) continue;

      try {
        const fstat = fs.statSync(absFile);
        if (fstat.size > 0 && fstat.size <= MAX_IMAGE_BYTES) {
          found.push(absFile);
        }
      } catch (_) {}
    }

    if (found.length > 0) {
      return found.slice(0, maxCount);
    }
  }

  return [];
}

export function buildAnnouncementFooter() {
  return (
    `🎮 Скачать на itch.io: ${DARKVAULT_LINKS.itch}\n` +
    `📦 GitHub Releases (.apk, .exe, Linux): ${DARKVAULT_LINKS.releases}\n` +
    `🌐 Сайт и моды: ${DARKVAULT_LINKS.site}`
  );
}

export function ensureFooterLinks(text) {
  const body = String(text || "").trim();
  const hasItch = body.includes(DARKVAULT_LINKS.itch);
  const hasReleases = body.includes(DARKVAULT_LINKS.releases);
  const hasSite = body.includes(DARKVAULT_LINKS.site);

  if (hasItch && hasReleases && hasSite) {
    return body;
  }

  const missingLines = [];
  if (!hasItch) missingLines.push(`🎮 Скачать на itch.io: ${DARKVAULT_LINKS.itch}`);
  if (!hasReleases) missingLines.push(`📦 GitHub Releases (.apk, .exe, Linux): ${DARKVAULT_LINKS.releases}`);
  if (!hasSite) missingLines.push(`🌐 Сайт и моды: ${DARKVAULT_LINKS.site}`);

  return body ? `${body}\n\n${missingLines.join("\n")}` : missingLines.join("\n");
}

export function buildFallbackAnnouncement({
  version = "latest",
  shortSha = "",
  commits = [],
  releaseNotes = "",
} = {}) {
  const headerTag = shortSha && !String(version).includes(shortSha)
    ? `${version} (${shortSha})`
    : version;

  const lines = [
    `🕯 Вышла новая сборка DARKVAULT («Подземелье Тьмы») — ${headerTag}`,
    "",
    "Во тьме лабиринта стало ещё глубже и опаснее. Что нового в этом обновлении:",
  ];

  if (Array.isArray(commits) && commits.length > 0) {
    for (const c of commits.slice(0, 7)) {
      lines.push(`• ${c.subject}${c.hash ? ` (${c.hash})` : ""}`);
    }
  } else if (String(releaseNotes || "").trim()) {
    const cleanNotes = String(releaseNotes)
      .split(/\r?\n/)
      .map((l) => l.trim())
      .filter((l) => l && !l.startsWith("#"))
      .slice(0, 5);
    if (cleanNotes.length > 0) {
      for (const line of cleanNotes) {
        lines.push(line.startsWith("-") || line.startsWith("•") ? line : `• ${line}`);
      }
    } else {
      lines.push("• Оптимизация производительности, исправления подземелья и обновление сборок под Android, Windows и Linux.");
    }
  } else {
    lines.push("• Оптимизация производительности, улучшения стабильности и свежее обновление сборок.");
  }

  lines.push("", buildAnnouncementFooter());
  return lines.join("\n");
}

export async function generateAiAnnouncement({
  apiKey,
  model = "gemini-4-hydrogen",
  version = "latest",
  shortSha = "",
  commits = [],
  releaseNotes = "",
  fetchFn = globalThis.fetch,
}) {
  if (!apiKey || typeof fetchFn !== "function") {
    return {
      text: buildFallbackAnnouncement({ version, shortSha, commits, releaseNotes }),
      usedGemini: false,
    };
  }

  const commitListText =
    commits.length > 0
      ? commits.map((c) => `- ${c.hash ? `[${c.hash}] ` : ""}${c.subject}`).join("\n")
      : "(список коммитов не передан)";

  const prompt = [
    `Ты автор инди-игры DARKVAULT («Подземелье Тьмы») — мрачного монохромного нуар-рогалика про свет фонаря (22 героя, 23 врага, 21 НПС, 66 боссов, 13 залов, 123 артефакта, LAN-кооператив и чат).`,
    `Напиши живой, атмосферный пост-анонс обновления на русском языке для публикации сразу в Telegram-канал и паблик ВКонтакте.`,
    "",
    `Требования к тексту:`,
    `1) Никакого канцелярита и робот-штампов («в данном релизе было реализовано...», «уважаемые пользователи»). Пиши по-человечески, ярко и в меру мрачно в духе DARKVAULT.`,
    `2) Добавь 2–4 уместных эмодзи по делу (например, 🕯, ⚔️, ⚙️, 📦, 🎮).`,
    `3) Укажи версию/хеш сборки: ${version}${shortSha && !String(version).includes(shortSha) ? ` (${shortSha})` : ""}.`,
    `4) Переведи технические коммиты в понятный игроку краткий список из 3–6 пунктов «Что нового» (убери чисто служебный шум или объясни его пользу для игроков).`,
    `5) Не используй Markdown-разметку с ** или # заголовками — только чистый текст, переносы строк и маркеры •, чтобы пост одинаково красиво выглядел и в Telegram, и в VK.`,
    `6) В конце обязательно вставь точный блок ссылок:`,
    `🎮 Скачать на itch.io: ${DARKVAULT_LINKS.itch}`,
    `📦 GitHub Releases (.apk, .exe, Linux): ${DARKVAULT_LINKS.releases}`,
    `🌐 Сайт и моды: ${DARKVAULT_LINKS.site}`,
    `7) Объём поста: от 450 до 920 символов (чтобы поместился под фото).`,
    "",
    `Коммиты сборки:`,
    commitListText,
    releaseNotes ? `\nДоп. заметки релиза:\n${String(releaseNotes).slice(0, 1200)}` : "",
  ]
    .filter(Boolean)
    .join("\n");

  const candidateModels = [model, "gemini-3.5-flash-lite"].filter(
    (m, i, arr) => m && arr.indexOf(m) === i
  );

  for (const currentModel of candidateModels) {
    const endpoint = `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(currentModel)}:generateContent`;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 9000);

    try {
      const res = await fetchFn(endpoint, {
        method: "POST",
        signal: controller.signal,
        headers: {
          "Content-Type": "application/json",
          "x-goog-api-key": apiKey,
          "User-Agent": "darkvault-release-announcer",
        },
        body: JSON.stringify({
          contents: [{ role: "user", parts: [{ text: prompt }] }],
        }),
      });

      if (!res.ok) {
        const errText = await res.text().catch(() => "");
        console.warn(`Gemini announcement error [${currentModel}] (${res.status}): ${errText.slice(0, 200)}`);
        continue;
      }

      const data = await res.json();
      const parts = data?.candidates?.[0]?.content?.parts;
      const generated = Array.isArray(parts)
        ? parts.map((p) => (typeof p?.text === "string" ? p.text : "")).join("").trim()
        : "";

      if (!generated || generated.length < 60) {
        continue;
      }

      const cleaned = generated.replace(/\*\*(.+?)\*\*/g, "$1").trim();
      return {
        text: ensureFooterLinks(cleaned),
        usedGemini: true,
        model: currentModel,
      };
    } catch (err) {
      console.warn(
        `Gemini announcement exception [${currentModel}]: ${err instanceof Error ? err.message : String(err)}`
      );
    } finally {
      clearTimeout(timer);
    }
  }

  return {
    text: buildFallbackAnnouncement({ version, shortSha, commits, releaseNotes }),
    usedGemini: false,
  };
}

export async function postToTelegramChannel({
  botToken,
  channelId,
  text,
  version = "latest",
  screenshotPaths = [],
  fetchFn = globalThis.fetch,
}) {
  if (!botToken || !channelId) {
    return { ok: false, skipped: true, reason: "TELEGRAM_BOT_TOKEN или TELEGRAM_CHANNEL_ID не задан" };
  }

  const baseUrl = `https://api.telegram.org/bot${botToken}`;
  const validFiles = screenshotPaths.filter((p) => fs.existsSync(p)).slice(0, MAX_SCREENSHOTS);

  const sendPlainMessage = async (msgText) => {
    const res = await fetchFn(`${baseUrl}/sendMessage`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        chat_id: channelId,
        text: String(msgText).slice(0, TG_MESSAGE_LIMIT),
        disable_web_page_preview: true,
      }),
    });
    const json = await res.json().catch(() => ({}));
    if (!res.ok || !json.ok) {
      throw new Error(`Telegram sendMessage failed (${res.status}): ${JSON.stringify(json).slice(0, 250)}`);
    }
    return json;
  };

  if (validFiles.length === 0) {
    const result = await sendPlainMessage(text);
    return { ok: true, mode: "sendMessage", photosSent: 0, result };
  }

  if (validFiles.length === 1) {
    const filePath = validFiles[0];
    const buf = fs.readFileSync(filePath);
    const form = new FormData();
    form.append("chat_id", channelId);
    const captionFits = text.length <= TG_CAPTION_LIMIT;
    if (captionFits) {
      form.append("caption", text);
    } else {
      form.append("caption", `🕯 DARKVAULT — обновление ${version}`);
    }
    form.append("photo", new Blob([buf], { type: getMimeTypeForImage(filePath) }), path.basename(filePath));

    const res = await fetchFn(`${baseUrl}/sendPhoto`, {
      method: "POST",
      body: form,
    });
    const json = await res.json().catch(() => ({}));
    if (!res.ok || !json.ok) {
      throw new Error(`Telegram sendPhoto failed (${res.status}): ${JSON.stringify(json).slice(0, 250)}`);
    }

    if (!captionFits) {
      await sendPlainMessage(text);
      return { ok: true, mode: "sendPhoto+sendMessage", photosSent: 1, result: json };
    }
    return { ok: true, mode: "sendPhoto", photosSent: 1, result: json };
  }

  // 2..4 скриншота: sendMediaGroup
  const captionFits = text.length <= TG_CAPTION_LIMIT;
  const form = new FormData();
  form.append("chat_id", channelId);

  const media = validFiles.map((filePath, idx) => {
    const field = `photo${idx}`;
    const buf = fs.readFileSync(filePath);
    form.append(field, new Blob([buf], { type: getMimeTypeForImage(filePath) }), path.basename(filePath));
    const item = {
      type: "photo",
      media: `attach://${field}`,
    };
    if (idx === 0) {
      item.caption = captionFits ? text : `🕯 DARKVAULT — обновление ${version}`;
    }
    return item;
  });

  form.append("media", JSON.stringify(media));

  const res = await fetchFn(`${baseUrl}/sendMediaGroup`, {
    method: "POST",
    body: form,
  });
  const json = await res.json().catch(() => ({}));
  if (!res.ok || !json.ok) {
    throw new Error(`Telegram sendMediaGroup failed (${res.status}): ${JSON.stringify(json).slice(0, 250)}`);
  }

  if (!captionFits) {
    await sendPlainMessage(text);
    return { ok: true, mode: "sendMediaGroup+sendMessage", photosSent: validFiles.length, result: json };
  }

  return { ok: true, mode: "sendMediaGroup", photosSent: validFiles.length, result: json };
}

async function callVkMethod(token, method, params = {}, fetchFn = globalThis.fetch) {
  const body = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== "") {
      body.set(k, String(v));
    }
  }
  body.set("access_token", token);
  body.set("v", VK_API_VERSION);

  const res = await fetchFn(`https://api.vk.com/method/${encodeURIComponent(method)}`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: body.toString(),
  });
  const json = await res.json().catch(() => ({}));
  if (!res.ok || json.error) {
    const errMsg = json.error ? `${json.error.error_code}: ${json.error.error_msg}` : `HTTP ${res.status}`;
    throw new Error(`VK ${method} error (${errMsg})`);
  }
  return json.response;
}

export async function postToVkWall({
  userToken = "",
  groupToken = "",
  groupId = "243946710",
  text,
  screenshotPaths = [],
  fetchFn = globalThis.fetch,
}) {
  const postToken = String(userToken || groupToken || "").trim();
  const cleanGroupId = String(groupId || "243946710").replace(/^-/, "");

  if (!postToken) {
    return { ok: false, skipped: true, reason: "Не заданы VK_USER_TOKEN / VK_GROUP_TOKEN" };
  }

  const validFiles = screenshotPaths.filter((p) => fs.existsSync(p)).slice(0, MAX_SCREENSHOTS);
  const photoAttachments = [];
  const uploadWarnings = [];

  if (validFiles.length > 0) {
    const uploadToken = String(userToken || groupToken || "").trim();
    try {
      const srv = await callVkMethod(
        uploadToken,
        "photos.getWallUploadServer",
        { group_id: cleanGroupId },
        fetchFn
      );

      const uploadUrl = srv?.upload_url;
      if (!uploadUrl || !isAllowedVkUploadUrl(uploadUrl)) {
        throw new Error("Получен небезопасный или пустой upload_url от VK");
      }

      for (const filePath of validFiles) {
        const buf = fs.readFileSync(filePath);
        const form = new FormData();
        form.append("photo", new Blob([buf], { type: getMimeTypeForImage(filePath) }), path.basename(filePath));

        const upRes = await fetchFn(uploadUrl, { method: "POST", body: form });
        const upJson = await upRes.json().catch(() => ({}));
        if (!upRes.ok || !upJson?.photo || upJson.photo === "[]") {
          throw new Error(`Не удалось загрузить фото ${path.basename(filePath)} на upload_url VK`);
        }

        const saved = await callVkMethod(
          uploadToken,
          "photos.saveWallPhoto",
          {
            group_id: cleanGroupId,
            server: upJson.server,
            photo: upJson.photo,
            hash: upJson.hash,
          },
          fetchFn
        );

        const firstPhoto = Array.isArray(saved) ? saved[0] : null;
        if (firstPhoto?.owner_id && firstPhoto?.id) {
          photoAttachments.push(`photo${firstPhoto.owner_id}_${firstPhoto.id}`);
        }
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      uploadWarnings.push(`Фото для стены ВК не прикреплены (${msg}). Требуется VK_USER_TOKEN с правами wall,photos.`);
      console.warn(uploadWarnings[0]);
    }
  }

  const wallParams = {
    owner_id: `-${cleanGroupId}`,
    from_group: 1,
    message: text,
  };
  if (photoAttachments.length > 0) {
    wallParams.attachments = photoAttachments.join(",");
  }

  const wallRes = await callVkMethod(postToken, "wall.post", wallParams, fetchFn);
  return {
    ok: true,
    postId: wallRes?.post_id || null,
    photosAttached: photoAttachments.length,
    attachments: photoAttachments,
    warnings: uploadWarnings,
  };
}

export async function runAnnouncement({
  rawEnv = process.env,
  cwd = process.cwd(),
  dryRun = false,
  fetchFn = globalThis.fetch,
  runGit = null,
} = {}) {
  const config = resolveDarkVaultEnv(rawEnv);
  const env = config.env;
  for (const w of config.warnings) {
    console.warn(`[env] ${w}`);
  }
  if (!config.valid) {
    throw new Error(`Ошибка валидации env: ${config.errors.join("; ")}`);
  }

  const version = resolveReleaseVersion({
    releaseVersion: rawEnv.RELEASE_VERSION,
    githubRefName: rawEnv.GITHUB_REF_NAME,
    githubRef: rawEnv.GITHUB_REF,
    githubSha: rawEnv.GITHUB_SHA,
  });
  const shortSha = String(rawEnv.GITHUB_SHA || "").trim().slice(0, 7);

  const commits = collectGitCommits({ cwd, limit: 10, runGit });
  const screenshots = findScreenshotFiles(cwd, MAX_SCREENSHOTS);

  const aiResult = await generateAiAnnouncement({
    apiKey: env.GEMINI_API_KEY,
    model: env.GEMINI_MODEL,
    version,
    shortSha,
    commits,
    releaseNotes: rawEnv.RELEASE_BODY || rawEnv.GITHUB_RELEASE_BODY || "",
    fetchFn,
  });

  if (dryRun) {
    return {
      dryRun: true,
      version,
      commitsCount: commits.length,
      screenshots,
      usedGemini: aiResult.usedGemini,
      text: aiResult.text,
      telegram: { ok: false, skipped: true, reason: "dry-run" },
      vk: { ok: false, skipped: true, reason: "dry-run" },
    };
  }

  let telegramResult;
  try {
    telegramResult = await postToTelegramChannel({
      botToken: env.TELEGRAM_BOT_TOKEN,
      channelId: env.TELEGRAM_CHANNEL_ID,
      text: aiResult.text,
      version,
      screenshotPaths: screenshots,
      fetchFn,
    });
  } catch (err) {
    telegramResult = {
      ok: false,
      error: err instanceof Error ? err.message : String(err),
    };
    console.error(`[Telegram autopost error] ${telegramResult.error}`);
  }

  let vkResult;
  try {
    vkResult = await postToVkWall({
      userToken: env.VK_USER_TOKEN,
      groupToken: env.VK_GROUP_TOKEN,
      groupId: env.VK_GROUP_ID,
      text: aiResult.text,
      screenshotPaths: screenshots,
      fetchFn,
    });
  } catch (err) {
    vkResult = {
      ok: false,
      error: err instanceof Error ? err.message : String(err),
    };
    console.error(`[VK wall autopost error] ${vkResult.error}`);
  }

  return {
    dryRun: false,
    version,
    commitsCount: commits.length,
    screenshots,
    usedGemini: aiResult.usedGemini,
    text: aiResult.text,
    telegram: telegramResult,
    vk: vkResult,
  };
}

export function writeAnnouncementArtifacts(summary, outDir) {
  const safeDir = path.resolve(String(outDir || "data/announcements"));
  fs.mkdirSync(safeDir, { recursive: true });
  const txtPath = path.join(safeDir, "latest_release_announcement.txt");
  const jsonPath = path.join(safeDir, "latest_release_announcement.json");
  fs.writeFileSync(txtPath, String(summary?.text || "") + "\n", "utf8");
  fs.writeFileSync(
    jsonPath,
    JSON.stringify(
      {
        version: summary?.version || "latest",
        usedGemini: Boolean(summary?.usedGemini),
        commitsCount: Number(summary?.commitsCount || 0),
        text: String(summary?.text || ""),
        generatedAtIso: new Date().toISOString(),
      },
      null,
      2
    ),
    "utf8"
  );
  return { txtPath, jsonPath };
}

async function main() {
  const args = process.argv.slice(2);
  const dryRun = args.includes("--dry-run");
  const strict = args.includes("--strict");
  const writeFile = args.includes("--write-file") || Boolean(process.env.ANNOUNCE_OUTPUT_DIR);

  const summary = await runAnnouncement({
    rawEnv: process.env,
    cwd: process.cwd(),
    dryRun,
  });

  if (writeFile) {
    writeAnnouncementArtifacts(summary, process.env.ANNOUNCE_OUTPUT_DIR || "data/announcements");
  }

  console.log(
    JSON.stringify(
      {
        version: summary.version,
        commitsCount: summary.commitsCount,
        screenshotsCount: summary.screenshots.length,
        usedGemini: summary.usedGemini,
        telegram: {
          ok: summary.telegram.ok,
          skipped: Boolean(summary.telegram.skipped),
          mode: summary.telegram.mode || null,
          photosSent: summary.telegram.photosSent || 0,
          reason: summary.telegram.reason || summary.telegram.error || null,
        },
        vk: {
          ok: summary.vk.ok,
          skipped: Boolean(summary.vk.skipped),
          postId: summary.vk.postId || null,
          photosAttached: summary.vk.photosAttached || 0,
          reason: summary.vk.reason || summary.vk.error || null,
          warnings: summary.vk.warnings || [],
        },
      },
      null,
      2
    )
  );

  if (dryRun) {
    console.log("\n--- PREVIEW ---\n" + summary.text);
  }

  if (strict) {
    const failed =
      (!summary.telegram.ok && !summary.telegram.skipped) ||
      (!summary.vk.ok && !summary.vk.skipped);
    if (failed) {
      process.exitCode = 1;
    }
  }
}

const isDirectEntry =
  process.argv[1] &&
  import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href;

if (isDirectEntry) {
  main().catch((err) => {
    console.error("announce_release failed:", err instanceof Error ? err.message : String(err));
    process.exitCode = 1;
  });
}
