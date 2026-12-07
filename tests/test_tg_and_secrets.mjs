import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";

import tgWorker, { getCodexGuideText, getVaultGuideText } from "../workers/tg/index.js";
import {
  callTelegramApi,
  describeTelegramPermissionError,
  redactToken,
} from "../workers/tg/telegram_api.js";

function makeEnv(overrides = {}) {
  return {
    TELEGRAM_BOT_TOKEN: "999111222:AAFakeTestTokenSecretValue1234567890",
    TELEGRAM_BOT_USERNAME: "darkvaultassistantbot",
    TELEGRAM_ADMIN_ID: "777001",
    TELEGRAM_CHANNEL_ID: "-1009988776655",
    TELEGRAM_GROUP_ID: "-1001122334455",
    TELEGRAM_UPDATES_TOPIC_ID: "42",
    WEBHOOK_SECRET: "unit-test-webhook-secret",
    ...overrides,
  };
}

function makeWebhookRequest(update, secret = "unit-test-webhook-secret") {
  return new Request("https://darkvault.example/", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-Telegram-Bot-Api-Secret-Token": secret,
    },
    body: JSON.stringify(update),
  });
}

test("redactToken masks exact bot token and bot<id>:<secret> patterns", () => {
  const token = "123456789:AAExampleSecretToken9876543210abcd";
  const raw = `fetch failed for https://api.telegram.org/bot${token}/sendMessage (${token})`;
  const safe = redactToken(raw, token);
  assert.equal(safe.includes(token), false);
  assert.equal(safe.includes("[REDACTED_TOKEN]"), true);
});

test("describeTelegramPermissionError returns clear Russian explanations", () => {
  assert.match(describeTelegramPermissionError(403, "Forbidden: bot was kicked"), /Доступ запрещён/i);
  assert.match(
    describeTelegramPermissionError(400, "Bad Request: need administrator rights in the channel chat"),
    /Недостаточно прав/i
  );
  assert.match(describeTelegramPermissionError(400, "Bad Request: chat not found"), /не найден/i);
  assert.match(describeTelegramPermissionError(429, "Too Many Requests"), /лимит/i);
  assert.match(describeTelegramPermissionError(0, "network down"), /Сетевой сбой/i);
});

test("callTelegramApi retries once on HTTP 503 and redacts token on network error", async () => {
  const origFetch = globalThis.fetch;
  const origErr = console.error;
  const logged = [];
  console.error = (...args) => logged.push(args.join(" "));

  const token = "555666777:AAUniqueSecretTokenForRetryCheck9999";
  try {
    let calls = 0;
    globalThis.fetch = async () => {
      calls += 1;
      if (calls === 1) {
        return new Response("upstream error", { status: 503 });
      }
      return new Response(JSON.stringify({ ok: true, result: { message_id: 1 } }), { status: 200 });
    };
    const okRes = await callTelegramApi(
      { botToken: token },
      "sendMessage",
      { chat_id: 1, text: "hi" },
      { retryDelayMs: 5, maxRetries: 1 }
    );
    assert.equal(okRes.ok, true);
    assert.equal(calls, 2);

    globalThis.fetch = async () => {
      throw new Error(`connect failed https://api.telegram.org/bot${token}/sendMessage`);
    };
    const failRes = await callTelegramApi(
      { botToken: token },
      "sendMessage",
      { chat_id: 1, text: "hi" },
      { retryDelayMs: 5, maxRetries: 1 }
    );
    assert.equal(failRes.ok, false);
    assert.equal(failRes.status, 0);
    assert.equal(failRes.rawText.includes(token), false);
    assert.equal(logged.join("\n").includes(token), false);
  } finally {
    globalThis.fetch = origFetch;
    console.error = origErr;
  }
});

test("/codex and /vault return accurate counts and never leak NEXT_UPDATE.vault key", () => {
  const codex = getCodexGuideText();
  assert.match(codex, /22 героя/);
  assert.match(codex, /23 врага/);
  assert.match(codex, /21 НПС/);
  assert.match(codex, /66 боссов/);
  assert.match(codex, /13 залов/);
  assert.match(codex, /123 артефакта/);

  const vault = getVaultGuideText();
  assert.match(vault, /NEXT_UPDATE\.vault/);
  assert.match(vault, /<ВАШ_КЛЮЧ>/);
  assert.equal(vault.includes("OBSIDIAN-CRYPT-9402-VAULT"), false);
});

test("DM admin /channel & /digest, non-admin rejection, and 403 permission error handling", async () => {
  const origFetch = globalThis.fetch;
  const origErr = console.error;
  console.error = () => {};
  const sent = [];
  let failChannelWith403 = false;

  globalThis.fetch = async (url, init) => {
    const method = String(url).split("/").pop();
    const body = init?.body ? JSON.parse(init.body) : {};
    sent.push({ method, body });
    if (method === "sendMessage" && String(body.chat_id) === "-1009988776655" && failChannelWith403) {
      return new Response(
        JSON.stringify({ ok: false, error_code: 403, description: "Forbidden: bot is not a member of the channel chat" }),
        { status: 403 }
      );
    }
    return new Response(JSON.stringify({ ok: true, result: { message_id: sent.length } }), { status: 200 });
  };

  try {
    const env = makeEnv();

    // Non-admin rejected
    await tgWorker.fetch(
      makeWebhookRequest({
        update_id: 9001,
        message: { message_id: 1, chat: { id: 12345, type: "private" }, from: { id: 12345 }, text: "/channel hi" },
      }),
      env
    );
    assert.equal(sent.length, 1);
    assert.equal(String(sent[0].body.chat_id), "12345");
    assert.match(sent[0].body.text, /только администратору/i);

    // Admin /channel success
    sent.length = 0;
    await tgWorker.fetch(
      makeWebhookRequest({
        update_id: 9002,
        message: { message_id: 2, chat: { id: 777001, type: "private" }, from: { id: 777001 }, text: "/channel Новый патч вышел!" },
      }),
      env
    );
    assert.equal(sent.length, 2);
    assert.equal(String(sent[0].body.chat_id), "-1009988776655");
    assert.equal(sent[0].body.text, "Новый патч вышел!");
    assert.match(sent[1].body.text, /успешно опубликован/i);

    // Admin /digest with 403 channel error produces friendly Russian hint
    sent.length = 0;
    failChannelWith403 = true;
    await tgWorker.fetch(
      makeWebhookRequest({
        update_id: 9003,
        message: { message_id: 3, chat: { id: 777001, type: "private" }, from: { id: 777001 }, text: "/digest" },
      }),
      env
    );
    assert.equal(sent.length, 2);
    assert.match(sent[1].body.text, /Доступ запрещён|администратором/i);

    // Channel post /channel_id
    sent.length = 0;
    failChannelWith403 = false;
    await tgWorker.fetch(
      makeWebhookRequest({
        update_id: 9004,
        channel_post: { message_id: 4, chat: { id: -1009988776655, type: "channel" }, text: "/channel_id" },
      }),
      env
    );
    assert.equal(sent.length, 1);
    assert.match(sent[0].body.text, /-1009988776655/);
  } finally {
    globalThis.fetch = origFetch;
    console.error = origErr;
  }
});

test("Supergroup topic /codex preserves message_thread_id and regular chat causes zero spam", async () => {
  const origFetch = globalThis.fetch;
  const sent = [];
  globalThis.fetch = async (url, init) => {
    const method = String(url).split("/").pop();
    const body = init?.body ? JSON.parse(init.body) : {};
    sent.push({ method, body });
    return new Response(JSON.stringify({ ok: true, result: { message_id: 10 } }), { status: 200 });
  };

  try {
    const env = makeEnv();
    await tgWorker.fetch(
      makeWebhookRequest({
        update_id: 9101,
        message: {
          message_id: 50,
          message_thread_id: 42,
          chat: { id: -1001122334455, type: "supergroup", is_forum: true },
          from: { id: 222, first_name: "Alex" },
          text: "/codex@darkvaultassistantbot",
        },
      }),
      env
    );
    assert.equal(sent.length, 1);
    assert.equal(sent[0].body.message_thread_id, 42);
    assert.equal(sent[0].body.reply_to_message_id, 50);
    assert.match(sent[0].body.text, /ЭНЦИКЛОПЕДИЯ DARKVAULT/);

    // Plain message in group: bot must NOT spam
    sent.length = 0;
    await tgWorker.fetch(
      makeWebhookRequest({
        update_id: 9102,
        message: {
          message_id: 51,
          message_thread_id: 42,
          chat: { id: -1001122334455, type: "supergroup", is_forum: true },
          from: { id: 222, first_name: "Alex" },
          text: "всем привет, дошёл до 5 зала сегодня",
        },
      }),
      env
    );
    assert.equal(sent.length, 0);
  } finally {
    globalThis.fetch = origFetch;
  }
});

test("scripts/sync_studio_secrets.py writes 0600 private file, updates .gitignore, never prints values, pushes via stdin only", () => {
  const pyCheck = `
import os, stat, tempfile, pathlib, subprocess, sys
from unittest import mock
sys.path.insert(0, os.path.abspath("scripts"))
import sync_studio_secrets as sss

with tempfile.TemporaryDirectory() as tmp:
    root = pathlib.Path(tmp)
    (root / ".gitignore").write_text("node_modules/\\n", encoding="utf-8")
    (root / ".env").write_text("BOT_TOKEN=fake_tg_tok_ABC123\\nBUTLER_API_KEY=fake_butler_XYZ789\\n", encoding="utf-8")
    (root / "secrets.json").write_text('{"CLOUDFLARE_API_TOKEN":"fake_cf_tok_555"}', encoding="utf-8")

    # Run CLI with --no-push and verify ZERO secret values appear in stdout/stderr
    env = dict(os.environ)
    env["GEMINI_API_KEY"] = "fake_gemini_ENV999"
    proc = subprocess.run(
        [sys.executable, os.path.abspath("scripts/sync_studio_secrets.py"), "--root", str(root), "--no-push"],
        capture_output=True, text=True, env=env, check=True,
    )
    combined = proc.stdout + proc.stderr
    for leaked in ("fake_tg_tok_ABC123", "fake_butler_XYZ789", "fake_cf_tok_555", "fake_gemini_ENV999"):
        assert leaked not in combined, f"SECRET LEAKED IN OUTPUT: {leaked}"
    assert "TELEGRAM_BOT_TOKEN" in proc.stdout
    assert "BUTLER_API_KEY" in proc.stdout
    assert "CLOUDFLARE_API_TOKEN" in proc.stdout
    assert "GEMINI_API_KEY" in proc.stdout

    priv = root / ".studio_secrets.private.env"
    assert priv.exists()
    mode = stat.S_IMODE(priv.stat().st_mode)
    assert mode == 0o600, f"Expected 0600, got {oct(mode)}"

    gi = (root / ".gitignore").read_text(encoding="utf-8")
    assert ".studio_secrets.private.env" in gi

    # Verify push_secrets_to_github passes values ONLY via stdin, never argv
    captured = []
    def fake_run(cmd, **kwargs):
        captured.append((cmd, kwargs))
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
    with mock.patch("shutil.which", return_value="/usr/bin/gh"), mock.patch("subprocess.run", side_effect=fake_run):
        res = sss.push_secrets_to_github({"TELEGRAM_BOT_TOKEN": "fake_tg_tok_ABC123"}, "owner/repo")
    assert res["TELEGRAM_BOT_TOKEN"] == "OK"
    assert len(captured) == 1
    cmd, kwargs = captured[0]
    assert "fake_tg_tok_ABC123" not in " ".join(cmd)
    assert kwargs.get("input") == "fake_tg_tok_ABC123"
    assert kwargs.get("shell") is not True

print("SECRETS_SYNC_TEST_OK")
`;
  const out = execFileSync("python3", ["-c", pyCheck], { encoding: "utf-8" });
  assert.match(out, /SECRETS_SYNC_TEST_OK/);
});
