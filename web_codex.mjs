import {
  HEROES_DATA,
  RELICS_DATA,
  BOSSES_DATA,
  MODES_DATA,
  CHRONICLE_CHAPTERS,
} from "./web_codex_data.mjs";

// Helper for copying text with visual feedback
async function copyToClipboard(text, btnEl, defaultText = "Копировать") {
  let copied = false;
  try {
    if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
      await navigator.clipboard.writeText(text);
      copied = true;
    }
  } catch (_) {}
  if (!copied) {
    try {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.cssText = "position:fixed;left:-9999px;top:-9999px;opacity:0;";
      document.body.appendChild(ta);
      ta.select();
      copied = document.execCommand("copy");
      ta.remove();
    } catch (_) {}
  }
  if (btnEl) {
    btnEl.textContent = copied ? "Скопировано!" : "Ошибка буфера";
    setTimeout(() => {
      btnEl.textContent = defaultText;
    }, 1800);
  }
  return copied;
}

// ==========================================
// AUDIO SYNTHESIZER FOR CHRONICLE (Web Audio API)
// ==========================================
class ChronicleAudioManager {
  constructor() {
    this.ctx = null;
    this.droneOsc1 = null;
    this.droneOsc2 = null;
    this.noiseNode = null;
    this.masterGain = null;
    this.isPlaying = false;
  }

  ensureContext() {
    if (!this.ctx) {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (AudioCtx) {
        this.ctx = new AudioCtx();
      }
    }
    if (this.ctx && this.ctx.state === "suspended") {
      this.ctx.resume().catch(() => {});
    }
    return this.ctx;
  }

  toggle() {
    if (this.isPlaying) {
      this.stop();
      return false;
    }
    this.start();
    return true;
  }

  start() {
    const ctx = this.ensureContext();
    if (!ctx) return;
    if (this.isPlaying) return;

    try {
      this.masterGain = ctx.createGain();
      this.masterGain.gain.setValueAtTime(0.001, ctx.currentTime);
      this.masterGain.gain.exponentialRampToValueAtTime(0.2, ctx.currentTime + 1.2);
      this.masterGain.connect(ctx.destination);

      // Low drone (55 Hz root, dark ambient)
      this.droneOsc1 = ctx.createOscillator();
      this.droneOsc1.type = "sine";
      this.droneOsc1.frequency.setValueAtTime(55, ctx.currentTime);

      const filter1 = ctx.createBiquadFilter();
      filter1.type = "lowpass";
      filter1.frequency.setValueAtTime(180, ctx.currentTime);
      this.droneOsc1.connect(filter1);
      filter1.connect(this.masterGain);
      this.droneOsc1.start();

      // Sub-harmonic drone (110 Hz with subtle vibrato)
      this.droneOsc2 = ctx.createOscillator();
      this.droneOsc2.type = "triangle";
      this.droneOsc2.frequency.setValueAtTime(110, ctx.currentTime);

      const filter2 = ctx.createBiquadFilter();
      filter2.type = "bandpass";
      filter2.frequency.setValueAtTime(220, ctx.currentTime);
      filter2.Q.setValueAtTime(3.0, ctx.currentTime);

      const gain2 = ctx.createGain();
      gain2.gain.setValueAtTime(0.12, ctx.currentTime);

      this.droneOsc2.connect(filter2);
      filter2.connect(gain2);
      gain2.connect(this.masterGain);
      this.droneOsc2.start();

      // Vintage magnetic tape hiss buffer
      const bufferSize = ctx.sampleRate * 2;
      const noiseBuffer = ctx.createBuffer(1, bufferSize, ctx.sampleRate);
      const output = noiseBuffer.getChannelData(0);
      for (let i = 0; i < bufferSize; i++) {
        output[i] = (Math.random() * 2 - 1) * 0.035;
      }

      this.noiseNode = ctx.createBufferSource();
      this.noiseNode.buffer = noiseBuffer;
      this.noiseNode.loop = true;

      const noiseFilter = ctx.createBiquadFilter();
      noiseFilter.type = "lowpass";
      noiseFilter.frequency.setValueAtTime(800, ctx.currentTime);

      this.noiseNode.connect(noiseFilter);
      noiseFilter.connect(this.masterGain);
      this.noiseNode.start();

      this.isPlaying = true;
    } catch (_) {}
  }

  stop() {
    if (!this.isPlaying) return;
    try {
      if (this.masterGain && this.ctx) {
        this.masterGain.gain.exponentialRampToValueAtTime(0.0001, this.ctx.currentTime + 0.4);
        setTimeout(() => {
          this.droneOsc1?.stop();
          this.droneOsc2?.stop();
          this.noiseNode?.stop();
          this.droneOsc1 = null;
          this.droneOsc2 = null;
          this.noiseNode = null;
          this.masterGain = null;
          this.isPlaying = false;
        }, 420);
      } else {
        this.isPlaying = false;
      }
    } catch (_) {
      this.isPlaying = false;
    }
  }

  playTapeClick() {
    const ctx = this.ensureContext();
    if (!ctx) return;
    try {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "square";
      osc.frequency.setValueAtTime(440, ctx.currentTime);
      osc.frequency.exponentialRampToValueAtTime(80, ctx.currentTime + 0.05);

      gain.gain.setValueAtTime(0.08, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.05);

      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + 0.06);
    } catch (_) {}
  }

  playSlashSound() {
    const ctx = this.ensureContext();
    if (!ctx) return;
    try {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sawtooth";
      osc.frequency.setValueAtTime(320, ctx.currentTime);
      osc.frequency.exponentialRampToValueAtTime(90, ctx.currentTime + 0.12);

      gain.gain.setValueAtTime(0.15, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.12);

      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + 0.13);
    } catch (_) {}
  }
}

const chronicleAudio = new ChronicleAudioManager();

// ==========================================
// INTERACTIVE CODEX IMPLEMENTATION
// ==========================================
export function initInteractiveCodex() {
  const panelCodex = document.getElementById("panel-codex");
  if (!panelCodex) return;

  let activeSubtab = "heroes";
  let selectedHeroId = HEROES_DATA[0]?.id || "isaac";
  let activeHeroFilter = "all";
  let heroSearchQuery = "";
  let activeRelicFilter = "all";
  let relicSearchQuery = "";
  let activeBossFloor = 1;

  // Subnavigation tabs
  const subnavBtns = panelCodex.querySelectorAll(".codex-subtab-btn");
  const subpanels = {
    heroes: document.getElementById("codex-subpanel-heroes"),
    relics: document.getElementById("codex-subpanel-relics"),
    bosses: document.getElementById("codex-subpanel-bosses"),
    modes: document.getElementById("codex-subpanel-modes"),
    console: document.getElementById("codex-subpanel-console"),
  };

  function switchSubtab(nextTab) {
    activeSubtab = subpanels[nextTab] ? nextTab : "heroes";
    subnavBtns.forEach((btn) => {
      btn.classList.toggle("active", btn.getAttribute("data-subtab") === activeSubtab);
    });
    Object.entries(subpanels).forEach(([k, panel]) => {
      if (panel) panel.hidden = k !== activeSubtab;
    });
  }

  subnavBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      switchSubtab(btn.getAttribute("data-subtab"));
    });
  });

  // ----------------------------------------
  // HEROES SECTION & INTERACTIVE LIGHT CANVAS
  // ----------------------------------------
  const elHeroGrid = document.getElementById("codex-hero-grid");
  const elHeroSearch = document.getElementById("codex-hero-search");
  const heroFilterBtns = panelCodex.querySelectorAll(".codex-hero-filter");

  const elInspName = document.getElementById("hero-insp-name");
  const elInspTitle = document.getElementById("hero-insp-title");
  const elInspTier = document.getElementById("hero-insp-tier");
  const elInspDesc = document.getElementById("hero-insp-desc");
  const elInspGear = document.getElementById("hero-insp-gear");
  const elInspTrait = document.getElementById("hero-insp-trait");
  const elInspUnlockRow = document.getElementById("hero-insp-unlock-row");
  const elInspUnlock = document.getElementById("hero-insp-unlock");
  const elStatsBox = document.getElementById("hero-stats-box");
  const heroCanvas = document.getElementById("hero-main-canvas");

  let heroAnimationId = null;
  let canvasMouse = { x: 170, y: 95, targetX: 170, targetY: 95 };
  let attackAnim = { active: false, time: 0 };
  let particles = Array.from({ length: 26 }, () => ({
    x: Math.random() * 340,
    y: Math.random() * 190,
    vx: (Math.random() - 0.5) * 0.4,
    vy: -0.3 - Math.random() * 0.4,
    size: 1 + Math.random() * 1.8,
    alpha: 0.15 + Math.random() * 0.4,
  }));

  function updateHeroInspector(hero) {
    if (!hero) return;
    elInspName.textContent = hero.name;
    elInspTitle.textContent = hero.title;
    elInspTier.textContent = `${hero.starter ? "Стартовый" : "Разблокируемый"} · Ярус ${hero.tier}`;
    elInspDesc.textContent = hero.desc;
    elInspGear.textContent = hero.gear || "Стартовый набор";
    elInspTrait.textContent = hero.trait || "Особая тактика";

    if (hero.starter) {
      elInspUnlockRow.style.display = "none";
    } else {
      elInspUnlockRow.style.display = "block";
      elInspUnlock.textContent = `Пройдите ярус ${Math.max(1, hero.tier - 1)} или победите Стража.`;
    }

    // Render animated stat bars
    const stats = [
      { label: "Здоровье (HP)", val: hero.hp, max: 8, unit: "ед." },
      { label: "Скорость", val: hero.speed, max: 5.2, unit: "м/с" },
      { label: "Базовый урон", val: hero.damage, max: 5.5, unit: "pts" },
      { label: "Скорострельность", val: (24 - hero.delay) * 0.5, max: 10, unit: "выстр/с" },
      { label: "Удача", val: hero.luck, max: 2, unit: "pts" },
    ];

    elStatsBox.replaceChildren();
    for (const st of stats) {
      const wrap = document.createElement("div");
      wrap.style.cssText = "display:flex; flex-direction:column; gap:3px;";

      const header = document.createElement("div");
      header.style.cssText = "display:flex; justify-content:space-between; font-size:12px;";
      header.innerHTML = `<span style="color:#aaa;">${st.label}</span><strong style="color:#fff;">${st.val} ${st.unit}</strong>`;

      const barBg = document.createElement("div");
      barBg.className = "hero-stat-bar-bg";

      const barFill = document.createElement("div");
      barFill.className = "hero-stat-bar-fill";
      const pct = Math.min(100, Math.max(10, Math.round((st.val / st.max) * 100)));
      barFill.style.width = "0%";
      setTimeout(() => {
        barFill.style.width = `${pct}%`;
      }, 50);

      barBg.appendChild(barFill);
      wrap.append(header, barBg);
      elStatsBox.appendChild(wrap);
    }
  }

  function renderHeroGrid() {
    elHeroGrid.replaceChildren();
    const filtered = HEROES_DATA.filter((h) => {
      const matchFilter =
        activeHeroFilter === "all" ||
        (activeHeroFilter === "starter" && h.starter) ||
        (activeHeroFilter === "unlockable" && !h.starter);
      const q = heroSearchQuery.toLowerCase().trim();
      const matchQuery =
        !q ||
        h.name.toLowerCase().includes(q) ||
        h.title.toLowerCase().includes(q) ||
        h.desc.toLowerCase().includes(q);
      return matchFilter && matchQuery;
    });

    if (filtered.length === 0) {
      const empty = document.createElement("div");
      empty.className = "meta";
      empty.style.padding = "20px";
      empty.textContent = "Герои по запросу не найдены";
      elHeroGrid.appendChild(empty);
      return;
    }

    for (const hero of filtered) {
      const card = document.createElement("div");
      card.className = `codex-hero-card ${hero.id === selectedHeroId ? "active" : ""}`;
      card.setAttribute("role", "button");
      card.setAttribute("tabindex", "0");
      card.setAttribute("aria-label", `${hero.name} · ${hero.title}`);

      // Small canvas avatar
      const miniCanvas = document.createElement("canvas");
      miniCanvas.className = "hero-mini-canvas";
      miniCanvas.width = 44;
      miniCanvas.height = 44;
      drawMiniHeroAvatar(miniCanvas, hero);

      const info = document.createElement("div");
      info.className = "hero-card-info";

      const name = document.createElement("div");
      name.className = "hero-card-name";
      name.textContent = hero.name;

      const title = document.createElement("div");
      title.className = "hero-card-title";
      title.textContent = hero.title;

      info.append(name, title);
      card.append(miniCanvas, info);

      card.addEventListener("click", () => {
        selectedHeroId = hero.id;
        elHeroGrid.querySelectorAll(".codex-hero-card").forEach((c) => c.classList.remove("active"));
        card.classList.add("active");
        updateHeroInspector(hero);
      });

      card.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          card.click();
        }
      });

      elHeroGrid.appendChild(card);
    }
  }

  function drawMiniHeroAvatar(cvs, hero) {
    const ctx = cvs.getContext("2d");
    if (!ctx) return;
    ctx.fillStyle = "#0c0c0e";
    ctx.fillRect(0, 0, 44, 44);

    ctx.save();
    ctx.translate(22, 22);

    // Dark body silhouette
    ctx.fillStyle = "#222226";
    ctx.beginPath();
    ctx.arc(0, 4, 13, 0, Math.PI * 2);
    ctx.fill();

    // Head
    ctx.fillStyle = "#44444c";
    ctx.beginPath();
    ctx.arc(0, -6, 9, 0, Math.PI * 2);
    ctx.fill();

    // Glowing eyes
    ctx.fillStyle = hero.starter ? "#ffffff" : "#cccccc";
    ctx.shadowColor = "#ffffff";
    ctx.shadowBlur = 6;
    ctx.fillRect(-4, -7, 2.5, 2);
    ctx.fillRect(1.5, -7, 2.5, 2);

    ctx.restore();
  }

  // Interactive hero canvas animation loop
  if (heroCanvas) {
    const ctx = heroCanvas.getContext("2d");

    heroCanvas.addEventListener("mousemove", (e) => {
      const rect = heroCanvas.getBoundingClientRect();
      canvasMouse.targetX = ((e.clientX - rect.left) / rect.width) * heroCanvas.width;
      canvasMouse.targetY = ((e.clientY - rect.top) / rect.height) * heroCanvas.height;
    });

    heroCanvas.addEventListener("mouseleave", () => {
      canvasMouse.targetX = heroCanvas.width * 0.5;
      canvasMouse.targetY = heroCanvas.height * 0.5;
    });

    heroCanvas.addEventListener("click", () => {
      attackAnim.active = true;
      attackAnim.time = 0;
      chronicleAudio.playSlashSound();
    });

    let startTime = performance.now();

    function renderHeroCanvas(timestamp) {
      if (!panelCodex || panelCodex.hidden || subpanels.heroes.hidden) {
        heroAnimationId = requestAnimationFrame(renderHeroCanvas);
        return;
      }

      const elapsed = (timestamp - startTime) * 0.001;
      canvasMouse.x += (canvasMouse.targetX - canvasMouse.x) * 0.12;
      canvasMouse.y += (canvasMouse.targetY - canvasMouse.y) * 0.12;

      ctx.clearRect(0, 0, heroCanvas.width, heroCanvas.height);

      // Deep dark stone floor
      ctx.fillStyle = "#09090b";
      ctx.fillRect(0, 0, heroCanvas.width, heroCanvas.height);

      // Flagstone grid
      ctx.strokeStyle = "rgba(255, 255, 255, 0.03)";
      ctx.lineWidth = 1;
      const gridSize = 32;
      for (let x = 0; x < heroCanvas.width; x += gridSize) {
        ctx.beginPath();
        ctx.moveTo(x, 0);
        ctx.lineTo(x, heroCanvas.height);
        ctx.stroke();
      }
      for (let y = 0; y < heroCanvas.height; y += gridSize) {
        ctx.beginPath();
        ctx.moveTo(0, y);
        ctx.lineTo(heroCanvas.width, y);
        ctx.stroke();
      }

      const currentHero = HEROES_DATA.find((h) => h.id === selectedHeroId) || HEROES_DATA[0];

      // Lantern Light Cone pointing from hero to mouse
      const heroX = heroCanvas.width * 0.5;
      const heroY = heroCanvas.height * 0.55;

      const angle = Math.atan2(canvasMouse.y - heroY, canvasMouse.x - heroX);
      const flicker = 1 + Math.sin(elapsed * 12) * 0.04 + Math.sin(elapsed * 23) * 0.02;

      ctx.save();
      const grad = ctx.createRadialGradient(heroX, heroY, 15, heroX, heroY, 140 * flicker);
      grad.addColorStop(0, "rgba(255, 255, 255, 0.35)");
      grad.addColorStop(0.35, "rgba(255, 255, 255, 0.15)");
      grad.addColorStop(0.7, "rgba(255, 255, 255, 0.04)");
      grad.addColorStop(1, "rgba(0, 0, 0, 0)");

      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.moveTo(heroX, heroY);
      ctx.arc(heroX, heroY, 170 * flicker, angle - 0.75, angle + 0.75);
      ctx.closePath();
      ctx.fill();
      ctx.restore();

      // Floating ash particles
      ctx.fillStyle = "rgba(220, 220, 220, 0.4)";
      for (const p of particles) {
        p.x += p.vx + Math.sin(elapsed + p.y * 0.05) * 0.2;
        p.y += p.vy;
        if (p.y < 0) {
          p.y = heroCanvas.height;
          p.x = Math.random() * heroCanvas.width;
        }
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.size, 0, Math.PI * 2);
        ctx.fill();
      }

      // Hero Ground Shadow
      ctx.save();
      ctx.fillStyle = "rgba(0, 0, 0, 0.65)";
      ctx.beginPath();
      ctx.ellipse(heroX, heroY + 28, 26, 8, 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();

      // Hero Character
      const bob = Math.sin(elapsed * 3) * 2;
      ctx.save();
      ctx.translate(heroX, heroY + bob);

      // Cloak
      ctx.fillStyle = "#1e1e24";
      ctx.beginPath();
      ctx.moveTo(-16, 12);
      ctx.quadraticCurveTo(0, -6, 16, 12);
      ctx.lineTo(20, 26);
      ctx.quadraticCurveTo(0, 30, -20, 26);
      ctx.closePath();
      ctx.fill();

      // Torso / armor
      ctx.fillStyle = "#33333d";
      ctx.beginPath();
      ctx.roundRect(-11, 2, 22, 20, 5);
      ctx.fill();

      // Head / Hood
      ctx.fillStyle = "#4a4a58";
      ctx.beginPath();
      ctx.arc(0, -10, 13, 0, Math.PI * 2);
      ctx.fill();

      // Face shadow
      ctx.fillStyle = "#111115";
      ctx.beginPath();
      ctx.arc(0, -9, 9, 0, Math.PI * 2);
      ctx.fill();

      // Glowing Eyes
      ctx.fillStyle = "#ffffff";
      ctx.shadowColor = "#ffffff";
      ctx.shadowBlur = 8;
      const eyeOffset = Math.cos(angle) * 2;
      ctx.fillRect(-5 + eyeOffset, -11, 3, 2.5);
      ctx.fillRect(2 + eyeOffset, -11, 3, 2.5);
      ctx.shadowBlur = 0;

      // Hero distinct gear preview
      if (currentHero.id === "forgotten") {
        // Scythe
        ctx.strokeStyle = "#dddddd";
        ctx.lineWidth = 2.5;
        ctx.beginPath();
        ctx.moveTo(14, 20);
        ctx.lineTo(24, -22);
        ctx.stroke();
        ctx.beginPath();
        ctx.arc(24, -22, 14, Math.PI * 1.1, Math.PI * 1.9);
        ctx.stroke();
      } else if (currentHero.id === "seraph" || currentHero.id === "azazel") {
        // Wings
        ctx.fillStyle = currentHero.id === "seraph" ? "rgba(255, 255, 255, 0.5)" : "rgba(80, 80, 90, 0.7)";
        ctx.beginPath();
        ctx.ellipse(-22, -4, 16, 8, -0.4, 0, Math.PI * 2);
        ctx.ellipse(22, -4, 16, 8, 0.4, 0, Math.PI * 2);
        ctx.fill();
      } else {
        // Lantern in hand
        ctx.fillStyle = "#888888";
        ctx.fillRect(16, 8, 5, 8);
        ctx.fillStyle = "#ffffff";
        ctx.shadowColor = "#ffffff";
        ctx.shadowBlur = 10;
        ctx.fillRect(17, 10, 3, 4);
        ctx.shadowBlur = 0;
      }

      ctx.restore();

      // Attack Animation (Slash Arc)
      if (attackAnim.active) {
        attackAnim.time += 0.07;
        const progress = attackAnim.time;

        ctx.save();
        ctx.translate(heroX, heroY);
        ctx.rotate(angle);

        ctx.strokeStyle = `rgba(255, 255, 255, ${Math.max(0, 1 - progress)})`;
        ctx.lineWidth = 4 * (1 - progress * 0.5);
        ctx.shadowColor = "#ffffff";
        ctx.shadowBlur = 14;

        ctx.beginPath();
        ctx.arc(0, 0, 45 + progress * 20, -0.6, 0.6);
        ctx.stroke();

        ctx.restore();

        if (progress >= 1) {
          attackAnim.active = false;
        }
      }

      heroAnimationId = requestAnimationFrame(renderHeroCanvas);
    }

    heroAnimationId = requestAnimationFrame(renderHeroCanvas);
  }

  // Filter and search events for heroes
  heroFilterBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      activeHeroFilter = btn.getAttribute("data-filter") || "all";
      heroFilterBtns.forEach((b) => b.classList.toggle("active", b === btn));
      renderHeroGrid();
    });
  });

  elHeroSearch?.addEventListener("input", (e) => {
    heroSearchQuery = e.target.value;
    renderHeroGrid();
  });

  const initialHero = HEROES_DATA.find((h) => h.id === selectedHeroId) || HEROES_DATA[0];
  updateHeroInspector(initialHero);
  renderHeroGrid();

  // ----------------------------------------
  // RELICS SECTION & GLYPH CANVASES (123 Items)
  // ----------------------------------------
  const elRelicGrid = document.getElementById("codex-relic-grid");
  const elRelicSearch = document.getElementById("codex-relic-search");
  const relicFilterBtns = panelCodex.querySelectorAll(".codex-relic-filter");

  function drawRelicGlyph(cvs, relic) {
    const ctx = cvs.getContext("2d");
    if (!ctx) return;
    ctx.clearRect(0, 0, 36, 36);
    ctx.fillStyle = "#111114";
    ctx.fillRect(0, 0, 36, 36);

    ctx.save();
    ctx.translate(18, 18);
    ctx.strokeStyle = "#ffffff";
    ctx.fillStyle = "#ffffff";
    ctx.lineWidth = 1.6;
    ctx.lineJoin = "round";
    ctx.lineCap = "round";

    const id = relic.id;
    if (id.includes("heart") || id.includes("blood")) {
      // Sacred heart glyph
      ctx.beginPath();
      ctx.moveTo(0, 7);
      ctx.bezierCurveTo(-9, 0, -9, -9, 0, -5);
      ctx.bezierCurveTo(9, -9, 9, 0, 0, 7);
      ctx.fill();
    } else if (id.includes("blade") || id.includes("sword") || id.includes("dagger")) {
      // Dagger
      ctx.beginPath();
      ctx.moveTo(0, -10);
      ctx.lineTo(4, 2);
      ctx.lineTo(0, 4);
      ctx.lineTo(-4, 2);
      ctx.closePath();
      ctx.fill();
      ctx.strokeRect(-5, 4, 10, 2);
      ctx.fillRect(-1.5, 6, 3, 5);
    } else if (id.includes("hourglass") || id.includes("clock")) {
      // Hourglass
      ctx.beginPath();
      ctx.moveTo(-6, -9);
      ctx.lineTo(6, -9);
      ctx.lineTo(-6, 9);
      ctx.lineTo(6, 9);
      ctx.closePath();
      ctx.stroke();
    } else if (id.includes("shield") || id.includes("aegis")) {
      // Shield
      ctx.beginPath();
      ctx.moveTo(0, -9);
      ctx.lineTo(8, -5);
      ctx.lineTo(6, 4);
      ctx.lineTo(0, 9);
      ctx.lineTo(-6, 4);
      ctx.lineTo(-8, -5);
      ctx.closePath();
      ctx.stroke();
    } else if (id.includes("eye") || id.includes("sight")) {
      // Eye
      ctx.beginPath();
      ctx.arc(0, 0, 4, 0, Math.PI * 2);
      ctx.fill();
      ctx.beginPath();
      ctx.ellipse(0, 0, 9, 5, 0, 0, Math.PI * 2);
      ctx.stroke();
    } else {
      // Geometric runic sigil
      ctx.beginPath();
      ctx.arc(0, 0, 8, 0, Math.PI * 2);
      ctx.stroke();
      ctx.beginPath();
      ctx.moveTo(0, -8);
      ctx.lineTo(0, 8);
      ctx.moveTo(-8, 0);
      ctx.lineTo(8, 0);
      ctx.stroke();
    }

    ctx.restore();
  }

  function renderRelicsGrid() {
    elRelicGrid.replaceChildren();
    const query = relicSearchQuery.toLowerCase().trim();

    const filtered = RELICS_DATA.filter((r) => {
      const matchFilter = activeRelicFilter === "all" || r.cat === activeRelicFilter;
      const matchQuery =
        !query ||
        r.name.toLowerCase().includes(query) ||
        r.id.toLowerCase().includes(query) ||
        r.desc.toLowerCase().includes(query);
      return matchFilter && matchQuery;
    });

    if (filtered.length === 0) {
      const empty = document.createElement("div");
      empty.className = "meta";
      empty.style.padding = "20px";
      empty.textContent = "Реликвии не найдены";
      elRelicGrid.appendChild(empty);
      return;
    }

    for (const relic of filtered) {
      const card = document.createElement("div");
      card.className = "relic-card";

      const glyphCanvas = document.createElement("canvas");
      glyphCanvas.className = "relic-glyph-canvas";
      glyphCanvas.width = 36;
      glyphCanvas.height = 36;
      drawRelicGlyph(glyphCanvas, relic);

      const body = document.createElement("div");
      body.className = "relic-card-body";

      const titleRow = document.createElement("div");
      titleRow.className = "relic-title-row";

      const name = document.createElement("span");
      name.className = "relic-name";
      name.textContent = relic.name;

      const tag = document.createElement("span");
      tag.className = "mod-tag";
      tag.textContent = relic.type === "active" ? "Активный" : "Пассивный";

      titleRow.append(name, tag);

      const desc = document.createElement("p");
      desc.className = "relic-desc";
      desc.textContent = relic.desc;

      const actionRow = document.createElement("div");
      actionRow.className = "relic-action-row";

      const cmdSpan = document.createElement("span");
      cmdSpan.className = "relic-cmd-preview";
      cmdSpan.textContent = `/give ${relic.id}`;

      const copyBtn = document.createElement("button");
      copyBtn.type = "button";
      copyBtn.className = "btn btn-secondary btn-sm";
      copyBtn.textContent = "Копировать";
      copyBtn.addEventListener("click", () => {
        copyToClipboard(`/give ${relic.id}`, copyBtn, "Копировать");
      });

      actionRow.append(cmdSpan, copyBtn);
      body.append(titleRow, desc, actionRow);
      card.append(glyphCanvas, body);
      elRelicGrid.appendChild(card);
    }
  }

  relicFilterBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      activeRelicFilter = btn.getAttribute("data-filter") || "all";
      relicFilterBtns.forEach((b) => b.classList.toggle("active", b === btn));
      renderRelicsGrid();
    });
  });

  elRelicSearch?.addEventListener("input", (e) => {
    relicSearchQuery = e.target.value;
    renderRelicsGrid();
  });

  renderRelicsGrid();

  // ----------------------------------------
  // BOSSES SECTION & CUTSCENE MODAL
  // ----------------------------------------
  const elBossGrid = document.getElementById("codex-boss-grid");
  const bossFloorBtns = panelCodex.querySelectorAll(".codex-floor-filter");
  const cutsceneModal = document.getElementById("cutscene-modal");
  const elCutsceneBossName = document.getElementById("cutscene-boss-name");
  const elCutsceneBossSubtitle = document.getElementById("cutscene-boss-subtitle");
  const cutsceneBossCanvas = document.getElementById("cutscene-boss-canvas");
  const btnCloseCutscene = document.getElementById("btn-close-cutscene");

  let cutsceneAnimId = null;

  function _hashBossKey(str) {
    let h = 2166136261;
    const s = String(str || "boss");
    for (let i = 0; i < s.length; i++) {
      h ^= s.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    return h >>> 0;
  }

  function _polyPath(ctx, pts) {
    ctx.beginPath();
    ctx.moveTo(pts[0][0], pts[0][1]);
    for (let i = 1; i < pts.length; i++) ctx.lineTo(pts[i][0], pts[i][1]);
    ctx.closePath();
  }

  function _diamondPath(ctx, cx, cy, rx, ry) {
    _polyPath(ctx, [
      [cx, cy - ry],
      [cx + rx, cy],
      [cx, cy + ry],
      [cx - rx, cy],
    ]);
  }

  function _drawPolyRing(ctx, rad, sides, ang) {
    const pts = [];
    for (let i = 0; i < sides; i++) {
      const a = ang + (i * Math.PI * 2) / sides;
      pts.push([Math.cos(a) * rad, Math.sin(a) * rad]);
    }
    _polyPath(ctx, pts);
    ctx.stroke();
  }

  function drawAngularBossCanvas(ctx, boss, scale, t = 0) {
    const h = _hashBossKey(boss?.key || boss?.name);
    const arch = h % 5; // 0: archfiend, 1: behemoth, 2: seraph, 3: arachnid, 4: cathedral
    const pulse = 1 + Math.sin(t * 3.4) * 0.045;
    const s = scale * pulse;
    const flap = Math.sin(t * 4.2) * 0.18;

    // Rotating angular phase aura ring
    ctx.strokeStyle = "rgba(255,255,255,0.28)";
    ctx.lineWidth = Math.max(1, s * 0.045);
    _drawPolyRing(ctx, s * 1.28, arch % 2 === 0 ? 6 : 8, t * 0.45);

    // Side wings / scythe legs / cannons
    ctx.fillStyle = "#1b1b22";
    ctx.strokeStyle = "#5a5a68";
    ctx.lineWidth = Math.max(1, s * 0.055);
    if (arch === 0 || arch === 2) {
      for (const side of [-1, 1]) {
        _polyPath(ctx, [
          [side * s * 0.36, -s * 0.14],
          [side * s * (1.26 + flap * 0.3), -s * (0.72 + flap)],
          [side * s * 1.12, s * 0.16],
          [side * s * 0.56, s * 0.24],
        ]);
        ctx.fill();
        ctx.stroke();
      }
    } else if (arch === 3) {
      for (const side of [-1, 1]) {
        for (let li = 0; li < 4; li++) {
          const by = (li - 1.5) * s * 0.26;
          const wig = Math.sin(t * 5 + li * 1.3 + side) * s * 0.1;
          ctx.beginPath();
          ctx.moveTo(side * s * 0.36, by);
          ctx.lineTo(side * s * 0.92, by - s * 0.32 + wig);
          ctx.lineTo(side * s * 1.24, by + s * 0.36 + wig);
          ctx.stroke();
        }
      }
    } else if (arch === 4) {
      for (let i = 0; i < 4; i++) {
        const a = t * 0.7 + (i * Math.PI) / 2;
        ctx.fillStyle = "#d8d8e2";
        _diamondPath(ctx, Math.cos(a) * s * 1.08, Math.sin(a) * s * 1.08, s * 0.15, s * 0.15);
        ctx.fill();
      }
    }

    // Main multi-part angular hull (zero circular primitives)
    ctx.fillStyle = "#22222b";
    ctx.strokeStyle = "#8a8a98";
    ctx.lineWidth = Math.max(1.2, s * 0.06);
    if (arch === 1) {
      // Split-jaw monolith behemoth
      const gap = s * (0.08 + Math.max(0, Math.sin(t * 2.5)) * 0.16);
      _polyPath(ctx, [
        [-s * 0.86, -gap * 0.2],
        [-s * 0.68, -s * 0.78],
        [s * 0.68, -s * 0.78],
        [s * 0.86, -gap * 0.2],
        [s * 0.42, -gap * 0.5],
        [-s * 0.42, -gap * 0.5],
      ]);
      ctx.fill();
      ctx.stroke();
      _polyPath(ctx, [
        [-s * 0.78, gap * 0.5],
        [s * 0.78, gap * 0.5],
        [s * 0.58, s * 0.82],
        [0, s * 0.94],
        [-s * 0.58, s * 0.82],
      ]);
      ctx.fill();
      ctx.stroke();
    } else if (arch === 4) {
      const oct = [];
      for (let i = 0; i < 8; i++) {
        const a = Math.PI / 8 + (i * Math.PI) / 4;
        oct.push([Math.cos(a) * s * 0.86, Math.sin(a) * s * 0.86]);
      }
      _polyPath(ctx, oct);
      ctx.fill();
      ctx.stroke();
    } else {
      _polyPath(ctx, [
        [0, -s * 0.92],
        [s * 0.76, -s * 0.42],
        [s * 0.62, s * 0.54],
        [0, s * 0.92],
        [-s * 0.62, s * 0.54],
        [-s * 0.76, -s * 0.42],
      ]);
      ctx.fill();
      ctx.stroke();
    }

    // Angular crown / horns
    ctx.fillStyle = "#c8c8d4";
    if ((h >> 3) % 2 === 0) {
      for (const side of [-1, 1]) {
        _polyPath(ctx, [
          [side * s * 0.28, -s * 0.68],
          [side * s * 0.82, -s * 1.18],
          [side * s * 0.52, -s * 0.52],
        ]);
        ctx.fill();
      }
    } else {
      _polyPath(ctx, [
        [-s * 0.48, -s * 0.68],
        [-s * 0.56, -s * 1.12],
        [-s * 0.18, -s * 0.86],
        [0, -s * 1.24],
        [s * 0.18, -s * 0.86],
        [s * 0.56, -s * 1.12],
        [s * 0.48, -s * 0.68],
      ]);
      ctx.fill();
    }

    // Glowing angular diamond slit-eyes
    ctx.fillStyle = "#ffffff";
    ctx.shadowColor = "#ffffff";
    ctx.shadowBlur = Math.max(4, s * 0.35);
    const eyeMode = (h >> 5) % 3;
    if (eyeMode === 0) {
      _diamondPath(ctx, -s * 0.28, -s * 0.18, s * 0.18, s * 0.08);
      ctx.fill();
      _diamondPath(ctx, s * 0.28, -s * 0.18, s * 0.18, s * 0.08);
      ctx.fill();
    } else if (eyeMode === 1) {
      _diamondPath(ctx, 0, -s * 0.16, s * 0.44, s * 0.11);
      ctx.fill();
    } else {
      _diamondPath(ctx, -s * 0.28, -s * 0.12, s * 0.15, s * 0.07);
      ctx.fill();
      _diamondPath(ctx, s * 0.28, -s * 0.12, s * 0.15, s * 0.07);
      ctx.fill();
      _diamondPath(ctx, 0, -s * 0.34, s * 0.12, s * 0.14);
      ctx.fill();
    }
    ctx.shadowBlur = 0;
  }

  function drawBossMiniPortrait(cvs, boss) {
    const ctx = cvs.getContext("2d");
    if (!ctx) return;
    ctx.fillStyle = "#101014";
    ctx.fillRect(0, 0, 48, 48);
    ctx.save();
    ctx.translate(24, 25);
    drawAngularBossCanvas(ctx, boss, 14.5, 0);
    ctx.restore();
  }

  function renderBossGrid() {
    elBossGrid.replaceChildren();
    const floorBosses = BOSSES_DATA.filter((b) => b.floor === activeBossFloor);

    for (const boss of floorBosses) {
      const card = document.createElement("div");
      card.className = "boss-card";

      const top = document.createElement("div");
      top.style.cssText = "display:flex; justify-content:space-between; align-items:flex-start; gap:10px;";

      const info = document.createElement("div");
      const name = document.createElement("h4");
      name.className = "boss-name";
      name.textContent = boss.name;

      const sub = document.createElement("div");
      sub.className = "boss-sub";
      sub.textContent = boss.title || "Страж Бездны";

      info.append(name, sub);

      const avatar = document.createElement("canvas");
      avatar.className = "boss-avatar-canvas";
      avatar.width = 48;
      avatar.height = 48;
      drawBossMiniPortrait(avatar, boss);

      top.append(info, avatar);

      const hpWrap = document.createElement("div");
      hpWrap.className = "boss-hp-bar";
      const hpFill = document.createElement("div");
      hpFill.className = "boss-hp-fill";
      hpFill.style.width = "100%";
      hpWrap.appendChild(hpFill);

      const footer = document.createElement("div");
      footer.style.cssText = "display:flex; justify-content:space-between; align-items:center; margin-top:4px;";

      const hpText = document.createElement("span");
      hpText.className = "meta";
      hpText.textContent = `Здоровье: ${boss.hp} HP`;

      const cutsceneBtn = document.createElement("button");
      cutsceneBtn.type = "button";
      cutsceneBtn.className = "btn btn-secondary btn-sm";
      cutsceneBtn.textContent = "Кат-сцена";
      cutsceneBtn.addEventListener("click", () => openBossCutscene(boss));

      footer.append(hpText, cutsceneBtn);
      card.append(top, hpWrap, footer);
      elBossGrid.appendChild(card);
    }
  }

  function openBossCutscene(boss) {
    if (!cutsceneModal) return;
    elCutsceneBossName.textContent = boss.name;
    elCutsceneBossSubtitle.textContent = `«${boss.quote || boss.title || "Тьма поглотит твой свет"}»`;
    cutsceneModal.classList.add("open");

    // Animate angular multi-part boss cutscene portrait
    if (cutsceneBossCanvas) {
      const ctx = cutsceneBossCanvas.getContext("2d");
      let start = performance.now();

      function animateCutscene(time) {
        if (!cutsceneModal.classList.contains("open")) return;
        const t = (time - start) * 0.001;

        ctx.clearRect(0, 0, cutsceneBossCanvas.width, cutsceneBossCanvas.height);
        ctx.save();
        ctx.translate(64, 66);
        drawAngularBossCanvas(ctx, boss, 36, t);
        ctx.restore();
        cutsceneAnimId = requestAnimationFrame(animateCutscene);
      }

      cancelAnimationFrame(cutsceneAnimId);
      cutsceneAnimId = requestAnimationFrame(animateCutscene);
    }
  }

  function closeBossCutscene() {
    cutsceneModal?.classList.remove("open");
    cancelAnimationFrame(cutsceneAnimId);
  }

  btnCloseCutscene?.addEventListener("click", closeBossCutscene);
  cutsceneModal?.addEventListener("click", (e) => {
    if (e.target === cutsceneModal) closeBossCutscene();
  });
  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && cutsceneModal?.classList.contains("open")) {
      closeBossCutscene();
    }
  });

  bossFloorBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      activeBossFloor = parseInt(btn.getAttribute("data-floor") || "1", 10);
      bossFloorBtns.forEach((b) => b.classList.toggle("active", b === btn));
      renderBossGrid();
    });
  });

  renderBossGrid();

  // ----------------------------------------
  // MODES SECTION (10 Game Modes)
  // ----------------------------------------
  const elModesGrid = document.getElementById("codex-modes-grid");
  if (elModesGrid) {
    elModesGrid.replaceChildren();
    for (const m of MODES_DATA) {
      const card = document.createElement("article");
      card.className = "card";
      card.style.cssText = "display:flex; flex-direction:column; justify-content:space-between; gap:10px;";

      const top = document.createElement("div");
      const titleRow = document.createElement("div");
      titleRow.style.cssText = "display:flex; justify-content:space-between; align-items:center; margin-bottom:4px;";

      const h3 = document.createElement("h3");
      h3.style.cssText = "font-size:16px; margin:0; text-transform:uppercase; letter-spacing:0.04em;";
      h3.textContent = m.name;

      const badge = document.createElement("span");
      badge.className = "mod-tag";
      badge.textContent = m.badge;

      titleRow.append(h3, badge);

      const desc = document.createElement("p");
      desc.style.cssText = "font-size:13px; color:var(--muted); line-height:1.5; margin-bottom:8px;";
      desc.textContent = m.desc;

      const rules = document.createElement("div");
      rules.className = "mod-note-box";
      rules.style.fontSize = "12px";
      rules.textContent = m.rules;

      top.append(titleRow, desc, rules);

      const bot = document.createElement("div");
      bot.style.cssText = "display:flex; justify-content:space-between; align-items:center; margin-top:8px;";

      const codeSpan = document.createElement("code");
      codeSpan.style.cssText = "font-size:11.5px;";
      codeSpan.textContent = m.cmd;

      const copyBtn = document.createElement("button");
      copyBtn.type = "button";
      copyBtn.className = "btn btn-secondary btn-sm";
      copyBtn.textContent = "Выбрать режим";
      copyBtn.addEventListener("click", () => {
        copyToClipboard(m.cmd, copyBtn, "Выбрать режим");
      });

      bot.append(codeSpan, copyBtn);
      card.append(top, bot);
      elModesGrid.appendChild(card);
    }
  }

  // ----------------------------------------
  // DEVELOPER CONSOLE SIMULATOR
  // ----------------------------------------
  const elConsoleLog = document.getElementById("console-log-box");
  const elConsoleInput = document.getElementById("console-input");
  const btnConsoleSend = document.getElementById("btn-console-send");
  const btnConsoleClear = document.getElementById("btn-console-clear");
  const quickPills = document.getElementById("console-quick-pills");

  function logConsole(text, type = "normal") {
    if (!elConsoleLog) return;
    const line = document.createElement("div");
    const time = new Date().toTimeString().slice(0, 8);
    const prefix = document.createElement("span");
    prefix.style.color = "#666";
    prefix.style.marginRight = "6px";
    prefix.textContent = `[${time}]`;

    line.appendChild(prefix);

    const msg = document.createElement("span");
    if (type === "err") msg.style.color = "var(--err)";
    else if (type === "ok") msg.style.color = "var(--ok)";
    else if (type === "cmd") msg.style.color = "var(--accent)";
    else msg.style.color = "#d0d0d0";

    msg.textContent = text;
    line.appendChild(msg);

    elConsoleLog.appendChild(line);
    elConsoleLog.scrollTop = elConsoleLog.scrollHeight;
  }

  function executeConsoleCommand(raw) {
    const trimmed = raw.trim();
    if (!trimmed) return;
    logConsole(`> ${trimmed}`, "cmd");
    elConsoleInput.value = "";

    const parts = trimmed.split(/\s+/);
    const cmd = parts[0].toLowerCase();
    const arg1 = parts[1];
    const arg2 = parts[2];

    if (cmd === "/help") {
      logConsole("Доступные команды DarkVault:", "ok");
      logConsole("  /god [1|0]          - режим бога и бесконечные ресурсы");
      logConsole("  /heal               - полное восстановление HP");
      logConsole("  /give <item_id>     - выдать любой из 123 артефактов");
      logConsole("  /boss <key>         - призвать Стража на арену");
      logConsole("  /speed <float>      - изменить скорость бега (напр. 4.5)");
      logConsole("  /damage <float>     - изменить урон (напр. 6.0)");
      logConsole("  /tp <x> <y>         - телепортация по координатам комнаты");
      logConsole("  /mode <name>        - переключить игровой режим");
      logConsole("  /clear              - очистить вывод");
    } else if (cmd === "/god") {
      const state = arg1 === "0" ? "ДЕАКТИВИРОВАН" : "АКТИВИРОВАН";
      logConsole(`РЕЖИМ БОГА: ${state} (Неуязвимость, бесконечные бомбы и ключи)`, "ok");
    } else if (cmd === "/heal") {
      logConsole("ЗДОРОВЬЕ ВОССТАНОВЛЕНО: 12/12 HP. Сердца заполнены.", "ok");
    } else if (cmd === "/give") {
      if (!arg1) {
        logConsole("Синтаксис: /give <item_id>. Пример: /give eclipse_shard", "err");
        return;
      }
      const relic = RELICS_DATA.find((r) => r.id.toLowerCase() === arg1.toLowerCase());
      if (relic) {
        logConsole(`ПОЛУЧЕН АРТЕФАКТ: ${relic.name} (${relic.id}) - ${relic.desc}`, "ok");
      } else {
        logConsole(`ВЫДАН ПОЛЬЗОВАТЕЛЬСКИЙ ПРЕДМЕТ: ${arg1}`, "ok");
      }
    } else if (cmd === "/boss") {
      if (!arg1) {
        logConsole("Синтаксис: /boss <boss_key>. Пример: /boss shade_weaver", "err");
        return;
      }
      const b = BOSSES_DATA.find((x) => x.key.toLowerCase() === arg1.toLowerCase());
      const bossName = b ? b.name : arg1;
      logConsole(`ПРИЗЫВ БОССА: ${bossName} материализуется в центре зала!`, "ok");
    } else if (cmd === "/speed") {
      const s = parseFloat(arg1) || 4.5;
      logConsole(`СКОРОСТЬ ИГРОКА УСТАНОВЛЕНА: ${s.toFixed(2)} м/с`, "ok");
    } else if (cmd === "/damage") {
      const d = parseFloat(arg1) || 5.0;
      logConsole(`БАЗОВЫЙ УРОН УСТАНОВЛЕН: ${d.toFixed(2)} pts`, "ok");
    } else if (cmd === "/tp") {
      const x = parseInt(arg1, 10) || 0;
      const y = parseInt(arg2, 10) || 0;
      logConsole(`ТЕЛЕПОРТАЦИЯ: перемещение в координаты комнаты [${x}, ${y}]`, "ok");
    } else if (cmd === "/mode") {
      if (!arg1) {
        logConsole("Синтаксис: /mode <mode_name>. Доступны: classic, fading_light, endless_abyss...", "err");
        return;
      }
      logConsole(`ПЕРЕКЛЮЧЕНИЕ РЕЖИМА: ${arg1}. Состояние мира перезагружено.`, "ok");
    } else if (cmd === "/clear") {
      elConsoleLog.replaceChildren();
    } else {
      logConsole(`Неизвестная команда "${cmd}". Введите /help для списка.`, "err");
    }
  }

  btnConsoleSend?.addEventListener("click", () => executeConsoleCommand(elConsoleInput.value));
  elConsoleInput?.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      executeConsoleCommand(elConsoleInput.value);
    }
  });

  btnConsoleClear?.addEventListener("click", () => {
    elConsoleLog?.replaceChildren();
  });

  quickPills?.addEventListener("click", (e) => {
    const btn = e.target.closest("button[data-cmd]");
    if (btn) {
      executeConsoleCommand(btn.getAttribute("data-cmd"));
    }
  });

  logConsole("Терминал отладки DarkVault v2.4 готов к работе.", "ok");
  logConsole('Введите команду или выберите быстрый пресет сверху. Справка: /help', "normal");
}

// ==========================================
// INTERACTIVE CHRONICLE IMPLEMENTATION
// ==========================================
export function initInteractiveChronicle() {
  const panelChronicle = document.getElementById("panel-chronicle");
  if (!panelChronicle) return;

  let activeChapterIdx = 0;
  let typeTimer = null;
  let isTyping = false;

  const elChapterNav = document.getElementById("chronicle-chapter-nav");
  const elProgressBadge = document.getElementById("chronicle-progress-badge");
  const elTerminalTitle = document.getElementById("chronicle-terminal-title");
  const elTextContent = document.getElementById("chronicle-text-content");
  const elCursor = document.getElementById("chronicle-cursor");
  const elReelId = document.getElementById("chronicle-reel-id");

  const btnAudio = document.getElementById("btn-chronicle-audio");
  const btnReplay = document.getElementById("btn-chronicle-replay");
  const btnInstant = document.getElementById("btn-chronicle-instant");
  const btnPrev = document.getElementById("btn-chronicle-prev");
  const btnNext = document.getElementById("btn-chronicle-next");
  const visCanvas = document.getElementById("chronicle-vis-canvas");

  function renderChapterNav() {
    elChapterNav.replaceChildren();
    CHRONICLE_CHAPTERS.forEach((ch, idx) => {
      const item = document.createElement("div");
      item.className = `chronicle-chapter-item ${idx === activeChapterIdx ? "active" : ""}`;
      item.setAttribute("role", "button");
      item.setAttribute("tabindex", "0");

      const num = document.createElement("span");
      num.className = "chapter-num";
      num.textContent = String(idx + 1).padStart(2, "0");

      const title = document.createElement("span");
      title.className = "chapter-title";
      title.textContent = ch.title;

      item.append(num, title);
      item.addEventListener("click", () => selectChapter(idx));
      item.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          selectChapter(idx);
        }
      });
      elChapterNav.appendChild(item);
    });
  }

  function streamText(fullText, instant = false) {
    clearTimeout(typeTimer);
    elTextContent.textContent = "";
    elCursor.style.display = "inline-block";

    if (instant) {
      elTextContent.textContent = fullText;
      isTyping = false;
      return;
    }

    isTyping = true;
    let charIdx = 0;

    function step() {
      if (charIdx < fullText.length) {
        elTextContent.textContent = fullText.slice(0, charIdx + 1);
        charIdx++;
        typeTimer = setTimeout(step, 14);
      } else {
        isTyping = false;
      }
    }
    step();
  }

  function selectChapter(idx) {
    if (idx < 0 || idx >= CHRONICLE_CHAPTERS.length) return;
    activeChapterIdx = idx;
    chronicleAudio.playTapeClick();

    const ch = CHRONICLE_CHAPTERS[idx];
    elProgressBadge.textContent = `Глава ${idx + 1} из ${CHRONICLE_CHAPTERS.length}`;
    elTerminalTitle.textContent = ch.title;
    elReelId.textContent = `БОБИНА ${String.fromCharCode(65 + Math.floor(idx / 4))} · КАССЕТА ${String(idx + 1).padStart(2, "0")}`;

    renderChapterNav();
    streamText(ch.body, false);

    btnPrev.disabled = activeChapterIdx === 0;
    btnNext.disabled = activeChapterIdx === CHRONICLE_CHAPTERS.length - 1;
  }

  btnAudio?.addEventListener("click", () => {
    const playing = chronicleAudio.toggle();
    btnAudio.textContent = playing ? "Терминал: Звук Вкл" : "Терминал: Звук Выкл";
    btnAudio.classList.toggle("btn-primary", playing);
    btnAudio.classList.toggle("btn-secondary", !playing);
  });

  btnReplay?.addEventListener("click", () => {
    streamText(CHRONICLE_CHAPTERS[activeChapterIdx].body, false);
  });

  btnInstant?.addEventListener("click", () => {
    streamText(CHRONICLE_CHAPTERS[activeChapterIdx].body, true);
  });

  btnPrev?.addEventListener("click", () => {
    if (activeChapterIdx > 0) selectChapter(activeChapterIdx - 1);
  });

  btnNext?.addEventListener("click", () => {
    if (activeChapterIdx < CHRONICLE_CHAPTERS.length - 1) selectChapter(activeChapterIdx + 1);
  });

  // Animated Oscillogram Waveform
  if (visCanvas) {
    const ctx = visCanvas.getContext("2d");
    let startTime = performance.now();

    function renderWaveform(now) {
      if (!panelChronicle || panelChronicle.hidden) {
        requestAnimationFrame(renderWaveform);
        return;
      }

      const t = (now - startTime) * 0.001;
      const w = visCanvas.width;
      const h = visCanvas.height;

      ctx.clearRect(0, 0, w, h);
      ctx.fillStyle = "#0c0c0e";
      ctx.fillRect(0, 0, w, h);

      // Fine grid
      ctx.strokeStyle = "rgba(255, 255, 255, 0.05)";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(0, h * 0.5);
      ctx.lineTo(w, h * 0.5);
      ctx.stroke();

      for (let x = 0; x < w; x += 32) {
        ctx.beginPath();
        ctx.moveTo(x, 0);
        ctx.lineTo(x, h);
        ctx.stroke();
      }

      // Dynamic waveform
      const isSoundOn = chronicleAudio.isPlaying;
      const amp = isSoundOn ? 18 : 6;

      ctx.strokeStyle = isSoundOn ? "#ffffff" : "rgba(255, 255, 255, 0.4)";
      ctx.lineWidth = isSoundOn ? 2 : 1.2;
      ctx.shadowColor = "#ffffff";
      ctx.shadowBlur = isSoundOn ? 8 : 2;

      ctx.beginPath();
      for (let x = 0; x < w; x += 2) {
        const freq1 = Math.sin(x * 0.04 + t * 4);
        const freq2 = Math.cos(x * 0.08 - t * 2.5) * 0.5;
        const noise = (Math.random() - 0.5) * (isSoundOn ? 3.5 : 0.8);
        const y = h * 0.5 + (freq1 + freq2) * amp + noise;

        if (x === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.stroke();
      ctx.shadowBlur = 0;

      // Frequency spectrum bars at bottom
      if (isSoundOn) {
        ctx.fillStyle = "rgba(255, 255, 255, 0.15)";
        const barCount = 28;
        const barWidth = w / barCount;
        for (let i = 0; i < barCount; i++) {
          const barH = (Math.sin(i * 0.4 + t * 6) * 0.5 + 0.5) * 20 + Math.random() * 6;
          ctx.fillRect(i * barWidth + 2, h - barH, barWidth - 4, barH);
        }
      }

      requestAnimationFrame(renderWaveform);
    }

    requestAnimationFrame(renderWaveform);
  }

  selectChapter(0);
}
