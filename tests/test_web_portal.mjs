import test from 'node:test';
import assert from 'node:assert/strict';
import {
  DEFAULT_MODS,
  parseModMetadata,
  validatePythonLikeSyntax,
  mergeStoredMods,
  filterModsList,
  sanitizeModFilename,
} from '../web_mod_editor.mjs';

test('DEFAULT_MODS includes all 14 game & community mods with valid syntax', () => {
  assert.equal(DEFAULT_MODS.length, 14);
  for (const mod of DEFAULT_MODS) {
    const check = validatePythonLikeSyntax(mod.code);
    assert.equal(check.valid, true, `Syntax errors in ${mod.filename}: ${check.errors.join('; ')}`);
    assert.ok(check.hooks.length >= 1, `Expected at least one hook in ${mod.filename}`);
  }
  for (const fn of [
    'lantern_warden_pact.py',
    'echo_ricochet_arsenal.py',
    'iron_bastion_protocol.py',
    'void_blink_relic.py',
    'alchemist_loot_forge.py',
    'eclipse_resonance_overdrive.py',
    'clockwork_familiar_guild.py',
    'blood_moon_harvester.py',
    'frost_mirror_aegis.py',
  ]) {
    assert.ok(DEFAULT_MODS.some((m) => m.filename === fn), `Missing ${fn} in DEFAULT_MODS`);
  }
});

test('parseModMetadata extracts MOD_NAME/MOD_DESC and MOD_META fields', () => {
  const simple = `MOD_NAME = "Shadow Blade"\nMOD_DESC = "Adds +2 damage"\n`;
  assert.deepEqual(parseModMetadata(simple, 'fallback.py'), {
    title: 'Shadow Blade',
    desc: 'Adds +2 damage',
  });

  const dictMeta = `MOD_META = {\n  "name": "Пак Бездны",\n  "description": "Описание пака",\n}\n`;
  assert.deepEqual(parseModMetadata(dictMeta, 'abyss.py'), {
    title: 'Пак Бездны',
    desc: 'Описание пака',
  });
});

test('validatePythonLikeSyntax detects unclosed brackets, quotes, and DarkVault hooks', () => {
  const good = validatePythonLikeSyntax(
    'def on_register(api):\n    api.add_item({"id": "x"})\n\ndef on_room_enter(api, g, r, p):\n    pass\n'
  );
  assert.equal(good.valid, true);
  assert.deepEqual(good.hooks, ['on_register', 'on_room_enter']);

  const badBracket = validatePythonLikeSyntax('def on_register(api:\n    pass\n');
  assert.equal(badBracket.valid, false);
  assert.ok(badBracket.errors.some((e) => e.includes('незакрытая') || e.includes('лишняя')));

  const badQuote = validatePythonLikeSyntax('MOD_NAME = "unclosed\n');
  assert.equal(badQuote.valid, false);
  assert.ok(badQuote.errors.some((e) => e.includes('кавычка')));

  const empty = validatePythonLikeSyntax('   ');
  assert.equal(empty.valid, false);
});

test('mergeStoredMods keeps user edits and seeds newly added community mods', () => {
  const legacySaved = [
    {
      filename: 'quick_boost_example.py',
      title: 'Quick Boost Edited',
      desc: 'Custom desc',
      enabled: false,
      code: 'MOD_NAME = "Quick Boost Edited"\nMOD_DESC = "Custom desc"\ndef on_register(api): pass\n',
    },
    {
      filename: 'my_custom.py',
      title: 'My Mod',
      desc: 'Desc',
      enabled: true,
      code: 'def on_run_start(api, g, p): pass\n',
    },
  ];
  const merged = mergeStoredMods(legacySaved, DEFAULT_MODS);
  assert.equal(merged.length, 15);
  assert.equal(merged[0].enabled, false);
  assert.equal(merged[0].title, 'Quick Boost Edited');
  assert.ok(merged.some((m) => m.filename === 'abyss_vortex_pack.py'));
  assert.ok(merged.some((m) => m.filename === 'my_custom.py'));
});

test('filterModsList and sanitizeModFilename behave deterministically', () => {
  const filtered = filterModsList(DEFAULT_MODS, 'Vortex');
  assert.equal(filtered.length, 1);
  assert.equal(filtered[0].filename, 'abyss_vortex_pack.py');

  assert.equal(sanitizeModFilename('My Cool Mod!', ['my_cool_mod.dv']), 'my_cool_mod_2.dv');
  assert.equal(sanitizeModFilename('   ', []), 'custom_mod.dv');
});

test('index.html, metadata.json, and LICENSE are valid and consistent', async () => {
  const fs = await import('node:fs');
  const html = fs.readFileSync(new URL('../index.html', import.meta.url), 'utf8');
  assert.ok(html.includes('web_mod_editor.mjs'), 'index.html should import web_mod_editor.mjs');
  assert.ok(html.includes('<title>') && html.includes('</title>'), 'index.html should contain a title');
  assert.ok(html.includes('</html>'), 'index.html should close html tag');
  for (const asset of [
    'DarkVault.apk',
    'DarkVault.exe',
    'DarkVault-x86_64.AppImage',
    'DarkVault.deb',
    'DarkVault_Setup.sh',
    'DarkVault-Linux.tar.gz',
    '/download/DarkVault"',
  ]) {
    assert.ok(html.includes(asset), `index.html should link to ${asset}`);
  }

  const meta = JSON.parse(fs.readFileSync(new URL('../metadata.json', import.meta.url), 'utf8'));
  assert.ok(typeof meta.name === 'string' && meta.name.length > 0);
  assert.ok(typeof meta.description === 'string' && meta.description.length > 0);

  const license = fs.readFileSync(new URL('../LICENSE', import.meta.url), 'utf8');
  assert.ok(license.includes('Maksim Polienko'), 'LICENSE should preserve copyright holder');
  assert.ok(html.includes('moderation-submit-modal'), 'index.html should contain moderation submit modal');
  assert.ok(html.includes('moderation-review-modal'), 'index.html should contain moderation review modal');
  assert.ok(html.includes('web_mod_moderation.mjs'), 'index.html should import web_mod_moderation.mjs');
});

test('mod moderation validation, security scan, and Firestore payload builder enforce blueprint rules', async () => {
  const {
    SUBMISSION_LIMITS,
    sanitizeSubmissionFilename,
    inspectModSecurity,
    validateModSubmissionPayload,
    createSubmissionDocData,
    buildGameReadyModFile,
  } = await import('../web_mod_moderation.mjs');

  const safeName = sanitizeSubmissionFilename('___My Super Mod!!');
  assert.match(safeName, SUBMISSION_LIMITS.filename.pattern);
  assert.ok(safeName.endsWith('.py'));

  const badSec = inspectModSecurity('import subprocess\ndef on_run_start(api, g, p):\n    subprocess.run(["ls"])\n');
  assert.equal(badSec.safe, false);
  assert.ok(badSec.blockers.length >= 1);

  const goodSec = inspectModSecurity('import math\ndef on_run_start(api, g, p):\n    p.damage += math.sqrt(4)\n');
  assert.equal(goodSec.safe, true);

  const invalidPayload = validateModSubmissionPayload({
    title: 'X',
    filename: 'x.py',
    authorName: '',
    description: 'ok',
    code: 'import os\ndef on_register(api): pass',
  });
  assert.equal(invalidPayload.valid, false);
  assert.ok(invalidPayload.errors.length >= 1);

  const validPayload = validateModSubmissionPayload({
    title: 'Crystal Bolt Relic',
    filename: 'crystal_bolt.py',
    authorName: 'Tester',
    category: 'item',
    version: '1.2',
    description: 'Добавляет заряды с кристальным уроном в комнаты.',
    moderatorNote: 'Tested in coop',
    code: 'def on_register(api):\n    api.add_item({"id": "crystal_bolt", "name": "Crystal Bolt"})\n',
  });
  assert.equal(validPayload.valid, true, validPayload.errors.join('; '));
  assert.deepEqual(validPayload.normalized.hooks, ['on_register']);

  const doc = createSubmissionDocData(validPayload.normalized, { uid: 'user_abc123' });
  assert.equal(doc.authorUid, 'user_abc123');
  assert.equal(doc.status, 'pending');
  assert.equal(doc.reviewComment, '');
  assert.equal(doc.reviewedByUid, '');
  assert.match(doc.id, SUBMISSION_LIMITS.id.pattern);

  const exported = buildGameReadyModFile(doc);
  assert.ok(exported.includes('MOD_META = {'));
  assert.ok(exported.includes('"scope": "global"'));
  assert.ok(exported.includes('def on_register(api):'));
});

test('web_local_moderation.mjs supports local anketa CRUD, approval catalog, and JSON export without Firebase', async () => {
  const {
    SUBMISSIONS_STORAGE_KEY,
    getSeededCommunityCatalog,
    getLastAuthorName,
    loadLocalSubmissions,
    createLocalSubmission,
    updateLocalSubmission,
    setLocalSubmissionStatus,
    deleteLocalSubmission,
    getApprovedCatalogMods,
    buildSubmissionAnketaJson,
  } = await import('../web_local_moderation.mjs');

  const store = new Map();
  const mockStorage = {
    getItem: (k) => (store.has(k) ? store.get(k) : null),
    setItem: (k, v) => store.set(k, String(v)),
  };

  const seeds = getSeededCommunityCatalog();
  assert.equal(seeds.length, 8);

  const created = createLocalSubmission(
    {
      title: 'Shadow Relic Anketa',
      filename: 'shadow_relic.py',
      authorName: 'Maksim',
      category: 'item',
      version: '1.1',
      description: 'Добавляет теневую реликвию.',
      moderatorNote: 'Проверено в коопе',
      code: 'def on_register(api):\n    api.add_item({"id": "shadow_relic"})\n',
      hooks: ['on_register'],
    },
    mockStorage
  );
  assert.equal(created.status, 'pending');
  assert.equal(getLastAuthorName(mockStorage), 'Maksim');
  assert.equal(loadLocalSubmissions(mockStorage).length, 1);

  const updated = updateLocalSubmission(
    created.id,
    {
      title: 'Shadow Relic Anketa v2',
      filename: 'shadow_relic.py',
      authorName: 'Maksim',
      category: 'item',
      version: '1.2',
      description: 'Обновлённая теневая реликвия.',
      moderatorNote: '',
      code: 'def on_register(api):\n    api.add_item({"id": "shadow_relic_v2"})\n',
      hooks: ['on_register'],
    },
    mockStorage
  );
  assert.equal(updated.title, 'Shadow Relic Anketa v2');
  assert.equal(updated.version, '1.2');

  const approved = setLocalSubmissionStatus(created.id, 'approved', 'Готово для игры', mockStorage);
  assert.equal(approved.status, 'approved');
  assert.equal(approved.reviewComment, 'Готово для игры');

  const catalog = getApprovedCatalogMods(loadLocalSubmissions(mockStorage));
  assert.equal(catalog.length, 9);
  assert.equal(catalog[0].filename, 'shadow_relic.py');

  const jsonExport = JSON.parse(buildSubmissionAnketaJson(approved));
  assert.equal(jsonExport.schema, 'darkvault-mod-anketa-v1');
  assert.equal(jsonExport.title, 'Shadow Relic Anketa v2');
  assert.equal(jsonExport.author, 'Maksim');
  assert.ok(store.has(SUBMISSIONS_STORAGE_KEY));

  assert.equal(deleteLocalSubmission(created.id, mockStorage), true);
  assert.equal(loadLocalSubmissions(mockStorage).length, 0);
});

test('index.html wires Account & Progress tab, local moderation, and Vite LICENSE middleware', async () => {
  const fs = await import('node:fs');
  const html = fs.readFileSync(new URL('../index.html', import.meta.url), 'utf8');
  assert.ok(html.includes('tab-btn-account'), 'index.html should include Account tab button');
  assert.ok(html.includes('panel-account'), 'index.html should include Account & Progress panel');
  assert.ok(html.includes('./src/accountPanel.ts'), 'index.html should mount src/accountPanel.ts');
  assert.ok(html.includes('web_local_moderation.mjs'), 'index.html should import web_local_moderation.mjs');

  assert.ok(html.includes('https://darkvault-1.ai.studio/'), 'index.html should reference canonical site URL');
  assert.ok(html.includes('https://maksim426.itch.io/darkvault-game'), 'index.html should link to itch.io');
  assert.ok(html.includes('https://appteka.store/app/7cer345981?from=search&ret=%2Fsearch%3Fq%3Ddarkvault'), 'index.html should link to Appteka');
  assert.ok(html.includes('https://trashbox.ru/topics/227824/darkvault-podzemele-tmy-procedurnyj-monohromnyj-nuar-rogalik-na-python-pygame'), 'index.html should link to Trashbox');

  const readme = fs.readFileSync(new URL('../README.md', import.meta.url), 'utf8');
  assert.ok(readme.includes('https://darkvault-1.ai.studio/'), 'README.md should include official website URL');
  assert.ok(readme.includes('https://maksim426.itch.io/darkvault-game'), 'README.md should link to itch.io');
  assert.ok(readme.includes('https://appteka.store/app/7cer345981?from=search&ret=%2Fsearch%3Fq%3Ddarkvault'), 'README.md should link to Appteka');
  assert.ok(readme.includes('https://trashbox.ru/topics/227824/darkvault-podzemele-tmy-procedurnyj-monohromnyj-nuar-rogalik-na-python-pygame'), 'README.md should link to Trashbox');

  const viteCfg = fs.readFileSync(new URL('../vite.config.ts', import.meta.url), 'utf8');
  assert.ok(viteCfg.includes('/LICENSE'), 'vite.config.ts should serve /LICENSE cleanly');
  assert.ok(viteCfg.includes('configureServer'), 'vite.config.ts should register dev middleware');
  assert.ok(viteCfg.includes('allowedHosts: true'), 'vite.config.ts should allow custom and preview hosts');

  assert.ok(html.includes('tab-btn-codex'), 'index.html should include Codex tab');
  assert.ok(html.includes('tab-btn-chronicle'), 'index.html should include Chronicle tab');
  assert.ok(html.includes('/api/support'), 'index.html should connect support form to /api/support');
  assert.ok(html.includes('buildShareModCode'), 'index.html should build DVMOD share codes');
  assert.ok(html.includes('/raw`'), 'index.html should build raw .py game links');
  assert.ok(!html.includes('id="support-fab"'), 'index.html should remove unauthenticated floating support button');
  assert.ok(!html.includes('id="support-popover"'), 'index.html should remove unauthenticated floating support popover');
  assert.ok(html.includes('id="acc-support-card"'), 'index.html should include account-linked support card');
  assert.ok(html.includes('id="acc-friends-card"'), 'index.html should include account-linked friends card');
  assert.ok(html.includes('id="acc-leaderboard-card"'), 'index.html should include account-linked leaderboard card');
  assert.ok(html.includes('id="lb-mode-select"'), 'index.html should include leaderboard mode filter');
  assert.ok(html.includes('id="acc-support-category"'), 'index.html should include support ticket category selector');
  assert.ok(html.includes('.dvmod'), 'index.html should support .dvmod mod files');
  for (const authId of [
    'id="auth-modal"',
    'id="auth-tab-register"',
    'id="auth-tab-login"',
    'id="auth-tab-guest"',
    'id="reg-username-input"',
    'id="reg-email-input"',
    'id="reg-password-input"',
    'id="reg-confirm-input"',
    'id="btn-auth-register"',
    'id="btn-auth-login"',
    'id="btn-auth-guest"',
    'id="acc-guest-banner"',
    'id="btn-acc-bind-guest"',
  ]) {
    assert.ok(html.includes(authId), `index.html should contain ${authId}`);
  }
});



