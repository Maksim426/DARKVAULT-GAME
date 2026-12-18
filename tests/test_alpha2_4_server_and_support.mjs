import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import http from "node:http";
import { ADMIN_BOOTSTRAP_EMAIL, MOD_CATEGORIES } from "../web_mod_moderation.mjs";

function makeTempDir() {
  return fs.mkdtempSync(path.join(os.tmpdir(), "darkvault-a24-srv-"));
}

async function startTestServer(dataDir) {
  process.env.NODE_ENV = "production";
  process.env.DARKVAULT_DATA_DIR = dataDir;
  const { createDarkVaultApp } = await import(`../server.ts?t=${Date.now()}_${Math.random()}`);
  const app = await createDarkVaultApp();
  const server = http.createServer(app);
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const addr = server.address();
  return {
    server,
    base: `http://127.0.0.1:${addr.port}`,
  };
}

async function registerUser(base, { username, email, password }) {
  const res = await fetch(`${base}/api/auth/register`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, email, password, confirmPassword: password }),
  });
  const data = await res.json();
  return { status: res.status, data };
}

test("Alpha 2.4 expanded mod categories, public career profiles, and bidirectional friends", async () => {
  const dir = makeTempDir();
  const { server, base } = await startTestServer(dir);
  try {
    for (const expectedCat of ["dialogues", "oaths", "companions", "rooms"]) {
      assert.ok(
        MOD_CATEGORIES.some((c) => c.id === expectedCat),
        `MOD_CATEGORIES should contain ${expectedCat}`
      );
    }

    // Publish mod in dialogues category and filter by ?category=dialogues
    const modRes = await fetch(`${base}/api/mods`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title: "NPC Whisper Expansion",
        filename: "npc_whisper_pack.py",
        authorName: "Lorekeeper",
        category: "dialogues",
        version: "2.4",
        description: "Добавляет расширенные реплики для 21 NPC.",
        code: "MOD_NAME = 'NPC Whisper'\ndef on_register(api):\n    api.log('dialogue ok')\n",
      }),
    });
    assert.equal(modRes.status, 201);

    const catRes = await fetch(`${base}/api/mods?category=dialogues`);
    assert.equal(catRes.status, 200);
    const catJson = await catRes.json();
    assert.ok(catJson.mods.some((m) => m.filename === "npc_whisper_pack.py"));

    // Register two players
    const u1 = await registerUser(base, {
      username: "AlphaKnight",
      email: "knight@darkvault.local",
      password: "Password123!",
    });
    const u2 = await registerUser(base, {
      username: "ShadowSeer",
      email: "seer@darkvault.local",
      password: "Password123!",
    });
    assert.equal(u1.status, 201);
    assert.equal(u2.status, 201);

    // Sync career stats on u1
    const syncRes = await fetch(`${base}/api/auth/sync`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${u1.data.token}`,
      },
      body: JSON.stringify({
        careerMeta: {
          favoriteHero: "azazel",
          unlockedEndings: ["monolith_breaker", "oath_keeper"],
          oathsCompleted: 3,
        },
        progress: {
          accountName: "AlphaKnight",
          stats: { runs: 4, wins: 2, best_floor: 5, kills: 120 },
          achievements: { oath_clean_run: 1700000000 },
        },
      }),
    });
    assert.equal(syncRes.status, 200);

    // Public profiles hide email/passwordHash and expose career stats
    const profRes = await fetch(`${base}/api/profiles?q=AlphaKnight`);
    assert.equal(profRes.status, 200);
    const profJson = await profRes.json();
    assert.equal(profJson.profiles.length, 1);
    const p1 = profJson.profiles[0];
    assert.equal("email" in p1, false);
    assert.equal("passwordHash" in p1, false);
    assert.equal(p1.favoriteHero, "azazel");
    assert.equal(p1.oathsCompleted, 3);
    assert.deepEqual(p1.unlockedEndings, ["monolith_breaker", "oath_keeper"]);

    // Friend request from u1 -> u2, then accept by u2
    const frReq = await fetch(`${base}/api/friends/request`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${u1.data.token}`,
      },
      body: JSON.stringify({ target: "ShadowSeer" }),
    });
    assert.ok(frReq.status === 200 || frReq.status === 201);

    const u2FriendsBefore = await (
      await fetch(`${base}/api/friends`, { headers: { Authorization: `Bearer ${u2.data.token}` } })
    ).json();
    assert.equal(u2FriendsBefore.requestsIn.length, 1);
    assert.equal(u2FriendsBefore.requestsIn[0].uid, u1.data.user.uid);

    const frAcc = await fetch(`${base}/api/friends/respond`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${u2.data.token}`,
      },
      body: JSON.stringify({ uid: u1.data.user.uid, action: "accept" }),
    });
    assert.equal(frAcc.status, 200);

    const u1FriendsAfter = await (
      await fetch(`${base}/api/friends`, { headers: { Authorization: `Bearer ${u1.data.token}` } })
    ).json();
    assert.equal(u1FriendsAfter.friends.length, 1);
    assert.equal(u1FriendsAfter.friends[0].username, "ShadowSeer");

    // Delete friend works bidirectionally
    const frDel = await fetch(`${base}/api/friends/${u2.data.user.uid}`, {
      method: "DELETE",
      headers: { Authorization: `Bearer ${u1.data.token}` },
    });
    assert.equal(frDel.status, 200);
    const u2FriendsAfter = await (
      await fetch(`${base}/api/friends`, { headers: { Authorization: `Bearer ${u2.data.token}` } })
    ).json();
    assert.equal(u2FriendsAfter.friends.length, 0);
  } finally {
    await new Promise((resolve) => server.close(resolve));
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test("Alpha 2.4 honest leaderboards reject test/cheat runs and support scope=friends", async () => {
  const dir = makeTempDir();
  const { server, base } = await startTestServer(dir);
  try {
    const u1 = await registerUser(base, {
      username: "HonestHero",
      email: "honest@darkvault.local",
      password: "Password123!",
    });
    const u2 = await registerUser(base, {
      username: "StrangerHero",
      email: "stranger@darkvault.local",
      password: "Password123!",
    });
    const u3 = await registerUser(base, {
      username: "FriendHero",
      email: "friend@darkvault.local",
      password: "Password123!",
    });

    // Make u1 & u3 mutual friends
    await fetch(`${base}/api/friends/request`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${u1.data.token}` },
      body: JSON.stringify({ target: "FriendHero" }),
    });
    await fetch(`${base}/api/friends/respond`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${u3.data.token}` },
      body: JSON.stringify({ uid: u1.data.user.uid, action: "accept" }),
    });

    // Cheat / test run strictly rejected
    const badLb = await fetch(`${base}/api/leaderboards`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${u1.data.token}` },
      body: JSON.stringify({ mode: "pact_run", floor: 5, kills: 200, won: true, isTestRun: true }),
    });
    assert.equal(badLb.status, 400);
    const badJson = await badLb.json();
    assert.equal(badJson.rejected, true);

    const badFlagsLb = await fetch(`${base}/api/leaderboards`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${u1.data.token}` },
      body: JSON.stringify({ mode: "pact_run", floor: 5, kills: 200, won: true, cheatFlags: ["god"] }),
    });
    assert.equal(badFlagsLb.status, 400);

    // Honest runs accepted for u2 and u3
    const goodU2 = await fetch(`${base}/api/leaderboards`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${u2.data.token}` },
      body: JSON.stringify({ mode: "pact_run", hero: "cain", floor: 5, kills: 150, won: true, score: 3200 }),
    });
    assert.equal(goodU2.status, 201);

    const goodU3 = await fetch(`${base}/api/leaderboards`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${u3.data.token}` },
      body: JSON.stringify({ mode: "pact_run", hero: "isaac", floor: 4, kills: 90, won: false, score: 1800 }),
    });
    assert.equal(goodU3.status, 201);

    // Unauthenticated scope=friends returns 401
    const unauthFriends = await fetch(`${base}/api/leaderboards?scope=friends&mode=pact_run`);
    assert.equal(unauthFriends.status, 401);

    // Authenticated scope=friends returns u3 (friend) and excludes u2 (stranger)
    const friendsLb = await (
      await fetch(`${base}/api/leaderboards?scope=friends&mode=pact_run`, {
        headers: { Authorization: `Bearer ${u1.data.token}` },
      })
    ).json();
    assert.equal(friendsLb.entries.length, 1);
    assert.equal(friendsLb.entries[0].username, "FriendHero");

    // Global returns both
    const globalLb = await (await fetch(`${base}/api/leaderboards?scope=global&mode=pact_run`)).json();
    assert.equal(globalLb.entries.length, 2);
  } finally {
    await new Promise((resolve) => server.close(resolve));
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test("Alpha 2.4 account-linked two-way support tickets enforce ownership and admin permissions", async () => {
  const dir = makeTempDir();
  const { server, base } = await startTestServer(dir);
  try {
    const player = await registerUser(base, {
      username: "TicketPlayer",
      email: "ticketuser@darkvault.local",
      password: "Password123!",
    });
    const admin = await registerUser(base, {
      username: "VaultAdmin",
      email: ADMIN_BOOTSTRAP_EMAIL,
      password: "AdminPassword123!",
    });

    // Unauthenticated /api/support/my fails with 401
    const unauthMy = await fetch(`${base}/api/support/my`);
    assert.equal(unauthMy.status, 401);

    // Non-admin /api/support/all fails with 403
    const nonAdminAll = await fetch(`${base}/api/support/all`, {
      headers: { Authorization: `Bearer ${player.data.token}` },
    });
    assert.equal(nonAdminAll.status, 403);

    // Player creates ticket with category & crashLog
    const createRes = await fetch(`${base}/api/support`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${player.data.token}`,
      },
      body: JSON.stringify({
        platform: "game_client",
        category: "bug",
        subject: "Boss Phase Freeze",
        message: "Игра замерла при переходе во вторую фазу.",
        crashLog: "RuntimeError: test trace line 42",
      }),
    });
    assert.equal(createRes.status, 201);
    const created = await createRes.json();
    assert.equal(created.ticket.category, "bug");
    assert.equal(created.ticket.hasCrashLog, true);
    const tid = created.ticket.id;

    // Player cannot set status to in_progress
    const playerInProg = await fetch(`${base}/api/support/${tid}/status`, {
      method: "PATCH",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${player.data.token}`,
      },
      body: JSON.stringify({ status: "in_progress" }),
    });
    assert.equal(playerInProg.status, 403);

    // Admin fetches all queue, marks in_progress, and replies as admin
    const adminQueue = await fetch(`${base}/api/support/all?category=bug`, {
      headers: { Authorization: `Bearer ${admin.data.token}` },
    });
    assert.equal(adminQueue.status, 200);
    const qJson = await adminQueue.json();
    assert.ok(qJson.tickets.some((t) => t.id === tid));

    const adminStatus = await fetch(`${base}/api/support/${tid}/status`, {
      method: "PATCH",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${admin.data.token}`,
      },
      body: JSON.stringify({ status: "in_progress" }),
    });
    assert.equal(adminStatus.status, 200);

    const adminReply = await fetch(`${base}/api/support/${tid}/reply`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${admin.data.token}`,
      },
      body: JSON.stringify({ message: "Мы изучили crash_log.txt и готовим фикс." }),
    });
    assert.equal(adminReply.status, 200);

    // Player sees two-way thread and can follow up + close ticket
    const playerReply = await fetch(`${base}/api/support/${tid}/reply`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${player.data.token}`,
      },
      body: JSON.stringify({ message: "Спасибо, жду обновление!" }),
    });
    assert.equal(playerReply.status, 200);

    const myRes = await fetch(`${base}/api/support/my`, {
      headers: { Authorization: `Bearer ${player.data.token}` },
    });
    assert.equal(myRes.status, 200);
    const myJson = await myRes.json();
    const myTkt = myJson.tickets.find((t) => t.id === tid);
    assert.ok(myTkt);
    assert.equal(myTkt.status, "in_progress");
    assert.equal(myTkt.messages.length, 3);

    const closeRes = await fetch(`${base}/api/support/${tid}/status`, {
      method: "PATCH",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${player.data.token}`,
      },
      body: JSON.stringify({ status: "closed" }),
    });
    assert.equal(closeRes.status, 200);
    assert.equal((await closeRes.json()).ticket.status, "closed");
  } finally {
    await new Promise((resolve) => server.close(resolve));
    fs.rmSync(dir, { recursive: true, force: true });
  }
});
