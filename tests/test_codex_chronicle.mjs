import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {
  HEROES_DATA,
  RELICS_DATA,
  BOSSES_DATA,
  MODES_DATA,
  CHRONICLE_CHAPTERS,
} from '../web_codex_data.mjs';

test('HEROES_DATA includes all 22 game heroes with valid stats and descriptions', () => {
  assert.equal(HEROES_DATA.length, 22, 'Expected exactly 22 heroes in roster');
  const ids = new Set();
  let starters = 0;

  for (const h of HEROES_DATA) {
    assert.ok(h.id && typeof h.id === 'string', 'Hero must have valid string id');
    assert.ok(!ids.has(h.id), `Duplicate hero id: ${h.id}`);
    ids.add(h.id);

    assert.ok(h.name && typeof h.name === 'string', `Hero ${h.id} missing name`);
    assert.ok(h.title && typeof h.title === 'string', `Hero ${h.id} missing title`);
    assert.ok(h.desc && typeof h.desc === 'string', `Hero ${h.id} missing desc`);
    assert.ok(typeof h.hp === 'number' && h.hp >= 0, `Hero ${h.id} invalid hp`);
    assert.ok(typeof h.speed === 'number' && h.speed > 0, `Hero ${h.id} invalid speed`);
    assert.ok(typeof h.damage === 'number' && h.damage > 0, `Hero ${h.id} invalid damage`);
    assert.ok(typeof h.tier === 'number' && h.tier >= 1 && h.tier <= 5, `Hero ${h.id} invalid tier`);

    if (h.starter) starters++;
  }

  assert.equal(starters, 3, 'Expected exactly 3 starter heroes (Corvin, Mira, Vex)');
  for (const expectedId of [
    'isaac', 'magdalene', 'cain', 'lazarus', 'samson', 'eve', 'judas',
    'bethany', 'apollyon', 'keeper', 'nocturne', 'alchemist', 'lilith',
    'forgotten', 'eden', 'chrono', 'warden', 'azazel', 'veil', 'seraph',
    'maelstrom', 'lost'
  ]) {
    assert.ok(ids.has(expectedId), `Missing hero in roster: ${expectedId}`);
  }
});

test('RELICS_DATA contains all 123 relics with unique keys and categories', () => {
  assert.equal(RELICS_DATA.length, 123, 'Expected exactly 123 relics');
  const ids = new Set();

  for (const r of RELICS_DATA) {
    assert.ok(r.id && typeof r.id === 'string', 'Relic must have valid id');
    assert.ok(!ids.has(r.id), `Duplicate relic id: ${r.id}`);
    ids.add(r.id);

    assert.ok(r.name && typeof r.name === 'string', `Relic ${r.id} missing name`);
    assert.ok(r.desc && typeof r.desc === 'string', `Relic ${r.id} missing desc`);
    assert.ok(['passive', 'active'].includes(r.type), `Relic ${r.id} invalid type ${r.type}`);
    assert.ok(typeof r.cat === 'string', `Relic ${r.id} missing category`);
  }
});

test('BOSSES_DATA covers 66 bosses across all 5 floors', () => {
  assert.equal(BOSSES_DATA.length, 66, 'Expected exactly 66 bosses');
  const keys = new Set();
  const floorCounts = { 1: 0, 2: 0, 3: 0, 4: 0, 5: 0 };

  for (const b of BOSSES_DATA) {
    assert.ok(b.key && typeof b.key === 'string', 'Boss must have valid key');
    assert.ok(!keys.has(b.key), `Duplicate boss key: ${b.key}`);
    keys.add(b.key);

    assert.ok(b.name && typeof b.name === 'string', `Boss ${b.key} missing name`);
    assert.ok(typeof b.hp === 'number' && b.hp > 0, `Boss ${b.key} invalid hp`);
    assert.ok(b.floor >= 1 && b.floor <= 5, `Boss ${b.key} invalid floor ${b.floor}`);
    floorCounts[b.floor] = (floorCounts[b.floor] || 0) + 1;
  }

  for (let f = 1; f <= 5; f++) {
    assert.ok(floorCounts[f] >= 5, `Floor ${f} must have at least 5 bosses`);
  }
});

test('MODES_DATA contains 14 game modes with commands and rules', () => {
  assert.equal(MODES_DATA.length, 14, 'Expected exactly 14 modes');
  for (const m of MODES_DATA) {
    assert.ok(m.id && typeof m.id === 'string');
    assert.ok(m.name && typeof m.name === 'string');
    assert.ok(m.badge && typeof m.badge === 'string');
    assert.ok(m.desc && typeof m.desc === 'string');
    assert.ok(m.rules && typeof m.rules === 'string');
    assert.ok(m.cmd && m.cmd.startsWith('/mode '));
  }
});

test('CHRONICLE_CHAPTERS contains 16 atmospheric lore chapters', () => {
  assert.equal(CHRONICLE_CHAPTERS.length, 16, 'Expected 16 chapters');
  for (const ch of CHRONICLE_CHAPTERS) {
    assert.ok(ch.id && typeof ch.id === 'string');
    assert.ok(ch.title && typeof ch.title === 'string');
    assert.ok(ch.body && ch.body.length > 50, `Chapter ${ch.id} body too short`);
  }
});

test('index.html has 5 portal tabs, animated canvas elements, cutscene modal, and zero emojis', () => {
  const html = fs.readFileSync(new URL('../index.html', import.meta.url), 'utf8');

  // Verify exactly 5 tabs
  assert.ok(html.includes('id="tab-btn-editor"'));
  assert.ok(html.includes('id="tab-btn-codex"'));
  assert.ok(html.includes('id="tab-btn-chronicle"'));
  assert.ok(html.includes('id="tab-btn-my"'));
  assert.ok(html.includes('id="tab-btn-approved"'));
  assert.ok(!html.includes('id="tab-btn-bots"'), 'tab-btn-bots must be removed');
  assert.ok(!html.includes('id="panel-bots"'), 'panel-bots must be removed');

  // Verify interactive animated components
  assert.ok(html.includes('id="hero-main-canvas"'), 'hero-main-canvas must exist');
  assert.ok(html.includes('id="chronicle-vis-canvas"'), 'chronicle-vis-canvas must exist');
  assert.ok(html.includes('id="cutscene-modal"'), 'cutscene-modal must exist');
  assert.ok(html.includes('id="cutscene-boss-canvas"'), 'cutscene-boss-canvas must exist');
  assert.ok(html.includes('id="console-log-box"'), 'console-log-box must exist');

  // Verify account-linked support replaced unauthenticated floating button
  assert.ok(!html.includes('id="support-fab"'), 'Floating support button should be removed');
  assert.ok(!html.includes('id="support-popover"'), 'Floating support popover should be removed');
  assert.ok(html.includes('id="acc-support-card"'), 'Account-linked support card must exist');

  // Verify zero emojis
  const emojiRegex = /[\uD83C-\uDBFF\uDC00-\uDFFF]+/g;
  const match = html.match(emojiRegex);
  assert.equal(match, null, `Found emojis in index.html: ${JSON.stringify(match)}`);
});
