import test from 'node:test';
import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

import {
  ALL_HERO_IDS,
  DVBACKUP_FORMAT,
  GUEST_MODE_STORAGE_KEY,
  LOCAL_ACCOUNT_STORAGE_KEY,
  STARTER_HERO_IDS,
  buildDvBackupBundle,
  canonicalJsonStringify,
  computePayloadSha256,
  isGuestModeEnabled,
  loadLocalAccountProgress,
  mergeProgressSnapshots,
  normalizePlayerProgress,
  parseDvBackupText,
  saveLocalAccountProgress,
  setGuestModeEnabled,
} from '../web_account_sync.mjs';
import {
  createAuthStore,
  hashPassword,
  validateEmail,
  validatePassword,
  validateUsername,
  verifyPassword,
} from '../server_auth.mjs';
import { resolveDarkVaultEnv } from '../scripts/env_config.mjs';
import { writeAnnouncementArtifacts } from '../scripts/announce_release.mjs';

test('HERO_CATALOG covers all 22 DarkVault heroes cleanly', () => {
  assert.equal(ALL_HERO_IDS.length, 22);
  assert.deepEqual(STARTER_HERO_IDS, ['isaac', 'magdalene', 'cain']);
  for (const id of ['chrono', 'warden', 'veil', 'seraph', 'maelstrom', 'lost', 'apollyon']) {
    assert.ok(ALL_HERO_IDS.includes(id), `Missing hero ${id}`);
  }
});

test('canonicalJsonStringify & computePayloadSha256 match Python hashlib output', async () => {
  const payload = {
    zeta: [1, { b: 'тест', a: 2 }],
    alpha: 'Кириллица и DarkVault',
    empty: null,
  };
  const canonical = canonicalJsonStringify(payload);
  assert.equal(
    canonical,
    '{"alpha":"Кириллица и DarkVault","empty":null,"zeta":[1,{"a":2,"b":"тест"}]}'
  );
  const actual = await computePayloadSha256(payload);
  const expected = crypto.createHash('sha256').update(canonical, 'utf8').digest('hex');
  assert.equal(actual, expected);
});

test('buildDvBackupBundle and parseDvBackupText perform lossless round-trip and reject tampering', async () => {
  const draft = normalizePlayerProgress(
    {
      accountId: 'acc_alpha20',
      accountName: 'Ашер Пепла',
      accountTag: 'dv-77',
      emblem: 5,
      bestFloor: 9,
      bestWave: 14,
      runs: 18,
      wins: 6,
      coopWins: 2,
      kills: 412,
      bossesKilled: 11,
      unlockedHeroes: ['isaac', 'magdalene', 'cain', 'chrono', 'veil', 'unknown_invalid'],
      achievementsUnlocked: ['first_blood', 'floor_5'],
    },
    'uid_test_1'
  );

  assert.equal(draft.accountTag, 'DV-77');
  assert.ok(!draft.unlockedHeroes.includes('unknown_invalid'));
  assert.ok(draft.unlockedHeroes.includes('chrono'));

  const bundle = await buildDvBackupBundle(draft, 1730000000);
  assert.equal(bundle.format, DVBACKUP_FORMAT);
  assert.equal(bundle.payload.accounts[0].name, 'Ашер Пепла');
  assert.ok(bundle.payload.accounts[0].unlocked_heroes.includes('veil'));

  const parsed = await parseDvBackupText(JSON.stringify(bundle), {
    uid: 'uid_test_1',
    verifyChecksum: true,
  });
  assert.equal(parsed.ok, true, parsed.error || '');
  assert.equal(parsed.progress.accountName, 'Ашер Пепла');
  assert.equal(parsed.progress.accountTag, 'DV-77');
  assert.equal(parsed.progress.bestFloor, 9);
  assert.equal(parsed.progress.bossesKilled, 11);
  assert.ok(parsed.progress.unlockedHeroes.includes('chrono'));
  assert.ok(parsed.progress.achievementsUnlocked.includes('first_blood'));

  // Tamper check
  const tampered = structuredClone(bundle);
  tampered.payload.accounts[0].stats.wins = 999;
  const bad = await parseDvBackupText(JSON.stringify(tampered), { verifyChecksum: true });
  assert.equal(bad.ok, false);
  assert.match(bad.error, /SHA-256/i);
});

test('mergeProgressSnapshots unions heroes & achievements and preserves highest stats', () => {
  const local = normalizePlayerProgress({
    accountName: 'Скиталец',
    bestFloor: 4,
    runs: 5,
    wins: 1,
    kills: 80,
    unlockedHeroes: ['isaac', 'magdalene', 'cain', 'samson'],
    achievementsUnlocked: ['a1'],
    recentRunsSummary: ['samson · Ярус 4 · 22 врагов · Поражение'],
  });
  const cloud = normalizePlayerProgress({
    accountName: 'Кайр',
    accountTag: 'DV-09',
    bestFloor: 8,
    runs: 12,
    wins: 4,
    kills: 240,
    unlockedHeroes: ['isaac', 'magdalene', 'cain', 'chrono'],
    achievementsUnlocked: ['a2', 'a1'],
    recentRunsSummary: ['chrono · Ярус 8 · 65 врагов · Победа'],
  });

  const merged = mergeProgressSnapshots(local, cloud, 'cloud_uid');
  assert.equal(merged.uid, 'cloud_uid');
  assert.equal(merged.accountName, 'Кайр');
  assert.equal(merged.bestFloor, 8);
  assert.equal(merged.runs, 12);
  assert.equal(merged.wins, 4);
  assert.ok(merged.unlockedHeroes.includes('samson'));
  assert.ok(merged.unlockedHeroes.includes('chrono'));
  assert.deepEqual(merged.achievementsUnlocked.sort(), ['a1', 'a2']);
  assert.equal(merged.recentRunsSummary.length, 2);
});

test('localStorage persistence and guest mode flag helpers save and restore safely', () => {
  const map = new Map();
  const mockStorage = {
    getItem: (k) => (map.has(k) ? map.get(k) : null),
    setItem: (k, v) => map.set(k, String(v)),
    removeItem: (k) => map.delete(k),
  };

  assert.equal(isGuestModeEnabled(mockStorage), false);
  setGuestModeEnabled(true, mockStorage);
  assert.equal(isGuestModeEnabled(mockStorage), true);
  assert.ok(map.has(GUEST_MODE_STORAGE_KEY));
  setGuestModeEnabled(false, mockStorage);
  assert.equal(isGuestModeEnabled(mockStorage), false);

  const saved = saveLocalAccountProgress(
    {
      accountName: 'Лира',
      accountTag: 'LY-03',
      bestFloor: 6,
      unlockedHeroes: ['isaac', 'magdalene', 'cain', 'bethany'],
    },
    mockStorage
  );
  assert.equal(saved.accountName, 'Лира');
  assert.ok(map.has(LOCAL_ACCOUNT_STORAGE_KEY));

  const loaded = loadLocalAccountProgress(mockStorage);
  assert.equal(loaded.accountName, 'Лира');
  assert.equal(loaded.accountTag, 'LY-03');
  assert.equal(loaded.bestFloor, 6);
  assert.ok(loaded.unlockedHeroes.includes('bethany'));
});

test('server_auth validates, hashes with scrypt, issues HMAC tokens, merges guest progress, and revokes on logout', () => {
  assert.equal(validateUsername('ab').ok, false);
  assert.equal(validateEmail('bad').ok, false);
  assert.equal(validatePassword('12345').ok, false);
  assert.equal(validatePassword('123456', '654321', { requireConfirm: true }).ok, false);

  const hashed = hashPassword('VaultPass!22');
  assert.ok(hashed.startsWith('scrypt$'));
  assert.equal(verifyPassword('VaultPass!22', hashed), true);
  assert.equal(verifyPassword('wrong', hashed), false);

  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'dv_auth_'));
  try {
    const store = createAuthStore(tmpDir, { sessionSecret: 'test_secret_key_for_unit_tests' });
    const reg = store.registerUser({
      username: 'NoirWalker',
      email: 'noir@vault.local',
      password: 'Password123',
      confirmPassword: 'Password123',
      guestProgress: {
        bestFloor: 7,
        kills: 150,
        unlockedHeroes: ['isaac', 'magdalene', 'cain', 'chrono'],
      },
    });
    assert.equal(reg.ok, true);
    assert.equal(reg.status, 201);
    assert.equal(reg.user.username, 'NoirWalker');
    assert.equal(reg.progress.bestFloor, 7);
    assert.ok(reg.progress.unlockedHeroes.includes('chrono'));
    assert.equal('passwordHash' in reg.user, false);

    // Duplicate rejections
    const dupU = store.registerUser({
      username: 'noirwalker',
      email: 'other@vault.local',
      password: 'Password123',
      confirmPassword: 'Password123',
    });
    assert.equal(dupU.ok, false);
    assert.equal(dupU.status, 409);
    assert.equal(dupU.field, 'username');

    const dupE = store.registerUser({
      username: 'AnotherUser',
      email: 'NOIR@vault.local',
      password: 'Password123',
      confirmPassword: 'Password123',
    });
    assert.equal(dupE.ok, false);
    assert.equal(dupE.status, 409);
    assert.equal(dupE.field, 'email');

    // Wrong password rejected
    const badLogin = store.loginUser({ login: 'noir@vault.local', password: 'nope' });
    assert.equal(badLogin.ok, false);
    assert.equal(badLogin.status, 401);

    // Email login + token verify + progress save + logout revoke
    const okLogin = store.loginUser({ login: 'noir@vault.local', password: 'Password123' });
    assert.equal(okLogin.ok, true);
    const authed = store.authenticateToken(okLogin.token);
    assert.ok(authed);
    assert.equal(authed.user.username, 'NoirWalker');

    const saved = store.saveUserProgress(authed.user.uid, { bestFloor: 10, wins: 3 });
    assert.equal(saved.progress.bestFloor, 10);
    assert.equal(saved.progress.wins, 3);

    store.revokeToken(okLogin.token);
    assert.equal(store.authenticateToken(okLogin.token), null);

    // Guest placeholder with more runs must NOT overwrite registered name/tag
    const mergedSafe = mergeProgressSnapshots(
      { accountName: 'Гость', accountTag: 'GUEST', runs: 5, bestFloor: 9 },
      { accountName: 'NoirWalker', accountTag: 'DV-01', runs: 0, bestFloor: 1 },
      'uid_reg'
    );
    assert.equal(mergedSafe.accountName, 'NoirWalker');
    assert.equal(mergedSafe.accountTag, 'DV-01');
    assert.equal(mergedSafe.runs, 5);
    assert.equal(mergedSafe.bestFloor, 9);

    // Persistent session secret survives store restart when env secret is unset
    const restartStoreA = createAuthStore(tmpDir);
    const rReg = restartStoreA.registerUser({
      username: 'PersistHero',
      email: 'persist@vault.local',
      password: 'Password123',
      confirmPassword: 'Password123',
    });
    assert.equal(rReg.ok, true);
    const restartStoreB = createAuthStore(tmpDir);
    assert.ok(restartStoreB.authenticateToken(rReg.token));
    assert.ok(fs.existsSync(path.join(tmpDir, '.session_secret')));
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

test('resolveDarkVaultEnv capabilities and announcement artifact fallback work with zero optional secrets', () => {
  const res = resolveDarkVaultEnv({});
  assert.equal(res.valid, true);
  assert.deepEqual(res.capabilities, {
    aiMode: 'template_engine',
    telegramMode: 'local_simulator',
    vkMode: 'local_simulator',
    itchMode: 'github_releases_only',
    webhookSecurityMode: 'local_dev',
    vkSecurityMode: 'confirmation_only',
  });

  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'dv_ann_'));
  try {
    const written = writeAnnouncementArtifacts(
      {
        version: '2.0.0-alpha',
        usedGemini: false,
        commitsCount: 2,
        text: 'DARKVAULT Alpha 2.0 release test',
      },
      tmpDir
    );
    assert.ok(fs.existsSync(written.txtPath));
    assert.ok(fs.existsSync(written.jsonPath));
    const json = JSON.parse(fs.readFileSync(written.jsonPath, 'utf8'));
    assert.equal(json.version, '2.0.0-alpha');
    assert.equal(json.usedGemini, false);
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});
