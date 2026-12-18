import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import http from "node:http";
import {
  createBotStore,
  handleIncomingBotUpdate,
  isValidVkDocUrl,
  isBotAdmin,
  resolveSafeDbPath,
} from "../server_bot_core.mjs";

function makeTempDataDir() {
  return fs.mkdtempSync(path.join(os.tmpdir(), "darkvault-bot-test-"));
}

test("createBotStore persists mods, download counts, and support tickets atomically", () => {
  const dir = makeTempDataDir();
  try {
    const store1 = createBotStore(dir);
    assert.equal(store1.listMods({ status: "approved" }).length, 8);

    const bad = store1.publishMod({
      title: "Bad Mod",
      filename: "bad_mod.py",
      authorName: "Tester",
      description: "Dangerous import test",
      code: "import subprocess\ndef on_register(api): pass\n",
    });
    assert.equal(bad.ok, false);

    const good = store1.publishMod(
      {
        title: "Obsidian Heart",
        filename: "obsidian_heart.py",
        authorName: "Maksim",
        category: "item",
        version: "1.3",
        description: "Добавляет обсидиановое сердце в подземелье.",
        code: 'def on_register(api):\n    api.add_item({"id": "obsidian_heart"})\n',
      },
      { source: "web" }
    );
    assert.equal(good.ok, true);
    assert.equal(good.mod.status, "approved");

    store1.recordDownload(good.mod.id);
    const ticketRes = store1.createSupportTicket({
      platform: "web",
      userName: "Maksim",
      subject: "Тест поддержки",
      message: "Как включить мод в Android?",
    });
    assert.equal(ticketRes.ok, true);
    assert.match(ticketRes.ticket.id, /^DV-[A-F0-9]{8}$/);

    // Re-open store from disk to verify persistence
    const store2 = createBotStore(dir);
    assert.equal(store2.listMods({ status: "approved" }).length, 9);
    const reloadedMod = store2.getModByIdOrFilename("obsidian_heart.py");
    assert.equal(reloadedMod.downloads, 1);

    const replied = store2.replySupportTicket(ticketRes.ticket.id, "Скопируйте файл в community_mods", "Dev");
    assert.equal(reloadedMod.title, "Obsidian Heart");
    assert.equal(replied.status, "answered");
    assert.equal(replied.replyText, "Скопируйте файл в community_mods");
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test("handleIncomingBotUpdate supports Telegram & VK download, multi-step publish, and support/admin reply", () => {
  const dir = makeTempDataDir();
  const env = {
    TELEGRAM_ADMIN_CHAT_ID: "999001",
    VK_ADMIN_USER_ID: "777002",
  };
  try {
    const store = createBotStore(dir);

    // 1. Menu and catalog in VK
    const vkStart = handleIncomingBotUpdate(store, { platform: "vk", userId: "1001", chatId: "1001", text: "Начать" }, env);
    assert.ok(vkStart.responses[0].text.includes("ВКонтакте"));

    const vkMods = handleIncomingBotUpdate(store, { platform: "vk", userId: "1001", chatId: "1001", text: "/mods abyss" }, env);
    assert.ok(vkMods.responses[0].text.includes("abyss_vortex_pack.py"));

    // 2. Download mod document in Telegram
    const tgDl = handleIncomingBotUpdate(
      store,
      { platform: "telegram", userId: "5001", chatId: "5001", text: "/download abyss_vortex_pack.py" },
      env
    );
    assert.equal(tgDl.responses[0].document.filename, "abyss_vortex_pack.py");
    assert.ok(tgDl.responses[0].document.content.includes("MOD_META"));

    // 3. Multi-step /publish in Telegram
    const p1 = handleIncomingBotUpdate(store, { platform: "telegram", userId: "5001", chatId: "5001", userName: "Alice", text: "/publish" }, env);
    assert.ok(p1.responses[0].text.includes("шаг 1"));

    const p2 = handleIncomingBotUpdate(store, { platform: "telegram", userId: "5001", chatId: "5001", userName: "Alice", text: "Lunar Lantern" }, env);
    assert.ok(p2.responses[0].text.includes("Шаг 2"));

    const p3 = handleIncomingBotUpdate(
      store,
      { platform: "telegram", userId: "5001", chatId: "5001", userName: "Alice", text: "Освещает комнату и повышает скорость." },
      env
    );
    assert.ok(p3.responses[0].text.includes("Шаг 3"));

    // Security rejection keeps session active so user can fix
    const pBad = handleIncomingBotUpdate(
      store,
      { platform: "telegram", userId: "5001", chatId: "5001", userName: "Alice", text: "import os\ndef on_register(api): pass" },
      env
    );
    assert.ok(pBad.responses[0].text.includes("Не удалось принять мод"));

    // Valid .py document completes publishing
    const pGood = handleIncomingBotUpdate(
      store,
      {
        platform: "telegram",
        userId: "5001",
        chatId: "5001",
        userName: "Alice",
        document: {
          filename: "lunar_lantern.py",
          code: "def on_register(api):\n    api.log('Lunar ready')\n",
        },
      },
      env
    );
    assert.ok(pGood.responses[0].text.includes("опубликован"));
    assert.ok(store.getModByIdOrFilename("lunar_lantern.py"));

    // 4. Support ticket from VK + Admin reply from Telegram
    const sup = handleIncomingBotUpdate(
      store,
      { platform: "vk", userId: "2002", chatId: "2002", userName: "Bob", text: "/support Не запускается кооп" },
      env
    );
    const ticketMatch = sup.responses[0].text.match(/DV-[A-F0-9]{8}/);
    assert.ok(ticketMatch, "Support confirmation should include ticket code");
    const ticketId = ticketMatch[0];

    // Non-admin blocked from /reply
    const nonAdminReply = handleIncomingBotUpdate(
      store,
      { platform: "telegram", userId: "5001", chatId: "5001", text: `/reply ${ticketId} fake` },
      env
    );
    assert.ok(nonAdminReply.responses[0].text.includes("только администратору"));

    // Authorized TG admin replies to VK ticket
    const adminReply = handleIncomingBotUpdate(
      store,
      { platform: "telegram", userId: "999001", chatId: "999001", userName: "Maksim", text: `/reply ${ticketId} Проверьте порт 7777` },
      env
    );
    assert.equal(adminReply.responses.length, 2);
    assert.equal(adminReply.responses[1].targetPlatform, "vk");
    assert.equal(adminReply.responses[1].chatId, "2002");
    assert.ok(adminReply.responses[1].text.includes("Проверьте порт 7777"));
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test("security helpers block unsafe VK URLs, path traversal, and non-admin IDs", () => {
  assert.equal(isValidVkDocUrl("https://psv4.userapi.com/c123/u1/mod.py"), true);
  assert.equal(isValidVkDocUrl("https://vk.com/doc1_2"), true);
  assert.equal(isValidVkDocUrl("http://vk.com/doc1_2"), false);
  assert.equal(isValidVkDocUrl("https://169.254.169.254/latest/meta-data"), false);
  assert.equal(isValidVkDocUrl("https://127.0.0.1/secret"), false);
  assert.equal(isValidVkDocUrl("https://evil.example.com/mod.py"), false);

  const { baseDir, dbPath } = resolveSafeDbPath("data");
  assert.ok(dbPath.startsWith(baseDir + path.sep));

  assert.equal(isBotAdmin("telegram", "123", "123", { TELEGRAM_ADMIN_CHAT_ID: "123" }), true);
  assert.equal(isBotAdmin("telegram", "456", "456", { TELEGRAM_ADMIN_CHAT_ID: "123" }), false);
});

test("Express server API serves mods, support tickets, and authenticates TG/VK webhooks without leaking secrets", async () => {
  const dir = makeTempDataDir();
  const prevEnv = { ...process.env };
  process.env.NODE_ENV = "production";
  process.env.DARKVAULT_DATA_DIR = dir;
  process.env.TELEGRAM_BOT_TOKEN = "";
  process.env.TELEGRAM_WEBHOOK_SECRET = "tg_secret_123";
  process.env.VK_GROUP_TOKEN = "";
  process.env.VK_GROUP_ID = "4242";
  process.env.VK_CONFIRMATION_TOKEN = "vk_confirm_xyz";
  process.env.VK_SECRET = "vk_secret_abc";

  const { createDarkVaultApp } = await import("../server.ts");
  const app = await createDarkVaultApp();
  const server = http.createServer(app);
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));

  try {
    const addr = server.address();
    const base = `http://127.0.0.1:${addr.port}`;

    const metaRes = await fetch(`${base}/api/bots/meta`);
    assert.equal(metaRes.status, 200);
    const metaJson = await metaRes.json();
    assert.equal("token" in metaJson, false);
    assert.equal(metaJson.webhookPaths.telegram, "/api/bots/telegram/webhook");
    assert.equal("vk" in metaJson.webhookPaths, false);

    // Publish & download mod (plus v2 update to test rollback)
    const pubRes = await fetch(`${base}/api/mods`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title: "API Sync Relic",
        filename: "api_sync_relic.py",
        authorName: "Tester",
        category: "item",
        version: "1.0",
        tags: ["релики", "тест"],
        description: "Мод через API для сайта и ботов.",
        code: "def on_register(api):\n    api.log('API sync v1')\n",
      }),
    });
    assert.equal(pubRes.status, 201);
    const pubData = await pubRes.json();
    assert.deepEqual(pubData.mod.tags, ["релики", "тест"]);
    assert.ok(pubData.bundle && pubData.bundle.schema === "darkvault-dvmod-v2");

    const dlRes = await fetch(`${base}/api/mods/${pubData.mod.id}/download`);
    assert.equal(dlRes.status, 200);
    const dlText = await dlRes.text();
    assert.ok(dlText.includes("def on_register(api):"));

    const pkgRes = await fetch(`${base}/api/mods/${pubData.mod.id}/package`);
    assert.equal(pkgRes.status, 200);
    const pkgJson = await pkgRes.json();
    assert.equal(pkgJson.schema, "darkvault-dvmod-v2");
    assert.ok(pkgJson.sha256 && pkgJson.sha256.length === 64);

    const rateRes = await fetch(`${base}/api/mods/${pubData.mod.id}/rate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ stars: 5 }),
    });
    assert.equal(rateRes.status, 200);
    const rateJson = await rateRes.json();
    assert.equal(rateJson.ratingAvg, 5);
    assert.equal(rateJson.ratingCount, 1);

    const rawRes = await fetch(`${base}/api/mods/${pubData.mod.id}/raw`);
    assert.equal(rawRes.status, 200);
    assert.equal(rawRes.headers.get("x-darkvault-filename"), "api_sync_relic.py");
    assert.equal(rawRes.headers.get("access-control-allow-origin"), "*");
    const rawText = await rawRes.text();
    assert.ok(rawText.includes("def on_register(api):"));

    // Register with HttpOnly cookie + NFC Cyrillic normalization + Ghost Run test
    const regRes = await fetch(`${base}/api/auth/register`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        username: "Йожик",
        email: "yozhik@example.com",
        password: "strong_password_1",
        confirmPassword: "strong_password_1",
      }),
    });
    assert.equal(regRes.status, 201);
    const setCookie = regRes.headers.get("set-cookie") || "";
    assert.ok(setCookie.includes("dv_session=") && setCookie.includes("HttpOnly"));
    const cookiePair = setCookie.split(";")[0];

    const meByCookie = await fetch(`${base}/api/auth/me`, { headers: { Cookie: cookiePair } });
    assert.equal(meByCookie.status, 200);

    // Login using NFD decomposed Cyrillic 'Й'
    const nfdLogin = "Йожик".normalize("NFD");
    const loginRes = await fetch(`${base}/api/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ login: nfdLogin, password: "strong_password_1" }),
    });
    assert.equal(loginRes.status, 200);
    const loginJson = await loginRes.json();

    // Update presence & verify rich player card fields
    const presRes = await fetch(`${base}/api/auth/presence`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${loginJson.token}` },
      body: JSON.stringify({ inRun: true, currentMode: "pact_run" }),
    });
    assert.equal(presRes.status, 200);
    const profRes = await fetch(`${base}/api/profiles?q=yoz`, {
      headers: { Authorization: `Bearer ${loginJson.token}` },
    });
    const profAll = await (await fetch(`${base}/api/profiles`)).json();
    const yoz = profAll.profiles.find((p) => p.username === "Йожик");
    assert.ok(yoz && yoz.status === "in_run" && yoz.currentMode === "pact_run" && yoz.level >= 1);
    assert.ok(profRes.status === 200);

    // Update mod -> rollback to v1
    await fetch(`${base}/api/mods`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${loginJson.token}` },
      body: JSON.stringify({
        title: "API Sync Relic",
        filename: "api_sync_relic.py",
        authorName: "Tester",
        category: "item",
        version: "2.0",
        description: "Обновлённый мод через API.",
        code: "def on_register(api):\n    api.log('API sync v2')\n",
      }),
    });
    const rbRes = await fetch(`${base}/api/mods/${pubData.mod.id}/rollback`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${loginJson.token}` },
      body: JSON.stringify({ versionIndex: 0 }),
    });
    assert.equal(rbRes.status, 200);
    const rbJson = await rbRes.json();
    assert.equal(rbJson.mod.version, "1.0");

    // Ghost run rejects test_run and accepts honest run
    const badGhost = await fetch(`${base}/api/ghosts/pact_run`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${loginJson.token}` },
      body: JSON.stringify({ isTestRun: true, samples: [[100, 100, 1], [120, 120, 10]], score: 900 }),
    });
    assert.equal(badGhost.status, 400);
    const okGhost = await fetch(`${base}/api/ghosts/pact_run`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${loginJson.token}` },
      body: JSON.stringify({ hero: "isaac", floor: 3, score: 1500, won: true, samples: [[100, 100, 1], [140, 120, 10]] }),
    });
    assert.equal(okGhost.status, 201);
    const getGhost = await (await fetch(`${base}/api/ghosts/pact_run`)).json();
    assert.equal(getGhost.ghost.score, 1500);

    // Support ticket create & lookup
    const supRes = await fetch(`${base}/api/support`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ authorName: "Maksim", subject: "Bug", message: "Проверка тикета через API" }),
    });
    assert.equal(supRes.status, 201);
    const supJson = await supRes.json();
    const lookupRes = await fetch(`${base}/api/support/${supJson.ticket.id}`);
    assert.equal(lookupRes.status, 200);

    // Telegram webhook secret check
    const tgBad = await fetch(`${base}/api/bots/telegram/webhook`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ update_id: 1 }),
    });
    assert.equal(tgBad.status, 401);

    const tgGood = await fetch(`${base}/api/bots/telegram/webhook`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "x-telegram-bot-api-secret-token": "tg_secret_123",
      },
      body: JSON.stringify({ update_id: 2, message: { chat: { id: 1 }, from: { id: 1 }, text: "/start" } }),
    });
    assert.equal(tgGood.status, 200);

    // VK bot callback endpoint removed
    const vkRemoved = await fetch(`${base}/api/bots/vk/callback`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ type: "confirmation", group_id: 4242 }),
    });
    assert.equal(vkRemoved.status, 404);

    // Simulator endpoint tests
    const simRes = await fetch(`${base}/api/bots/simulate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ platform: "telegram", text: "/start" }),
    });
    assert.equal(simRes.status, 200);
    const simJson = await simRes.json();
    assert.equal(simJson.ok, true);
    assert.ok(simJson.responses.length > 0);
    assert.match(simJson.responses[0].text, /DarkVault Bot/i);

    // Test game knowledge via simulator (e.g. user asking about heroes & artifacts)
    const loreRes = await fetch(`${base}/api/bots/simulate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ platform: "telegram", text: "Сколько всего героев и артефактов в игре?" }),
    });
    assert.equal(loreRes.status, 200);
    const loreJson = await loreRes.json();
    assert.equal(loreJson.ok, true);
    assert.match(loreJson.responses[0].text, /22 героя/i);
    assert.match(loreJson.responses[0].text, /123 артефакта/i);
    assert.match(loreJson.responses[0].text, /66 боссов/i);

    // Test download & launch instructions
    const dlInfoRes = await fetch(`${base}/api/bots/simulate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ platform: "vk", text: "Скачать и запуск" }),
    });
    assert.equal(dlInfoRes.status, 200);
    const dlInfoJson = await dlInfoRes.json();
    assert.equal(dlInfoJson.ok, true);
    assert.match(dlInfoJson.responses[0].text, /Android/i);
    assert.match(dlInfoJson.responses[0].text, /Windows/i);
    assert.match(dlInfoJson.responses[0].text, /Linux/i);
  } finally {
    await new Promise((resolve) => server.close(resolve));
    process.env = prevEnv;
    fs.rmSync(dir, { recursive: true, force: true });
  }
});
