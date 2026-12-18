import { testFirebaseConnection } from "./firebase";
import {
  loadCloudPlayerProgress,
  saveCloudPlayerProgress,
  signInWithGoogleAccount,
  signOutAccount,
  subscribeAuthState,
  syncLocalWithCloudProgress,
} from "./accountCloud";
import {
  buildDvBackupBundle,
  EMBLEM_NAMES_RU,
  HERO_CATALOG_META,
  isGuestModeEnabled,
  loadLocalAccountProgress,
  mergeProgressSnapshots,
  normalizePlayerProgress,
  parseDvBackupText,
  saveLocalAccountProgress,
  setGuestModeEnabled,
} from "../web_account_sync.mjs";

const PORTAL_TOKEN_STORAGE_KEY = "darkvault_portal_token_v1";

interface PortalUser {
  uid: string;
  username: string;
  email: string;
  accountTag: string;
  emblem: number;
  isAdmin?: boolean;
}

type AuthTabId = "register" | "login" | "guest";

function readPortalToken(): string {
  try {
    return window.sessionStorage.getItem(PORTAL_TOKEN_STORAGE_KEY) || "";
  } catch (_) {
    return "";
  }
}

function writePortalToken(token: string) {
  try {
    if (token) {
      window.sessionStorage.setItem(PORTAL_TOKEN_STORAGE_KEY, token);
    } else {
      window.sessionStorage.removeItem(PORTAL_TOKEN_STORAGE_KEY);
    }
  } catch (_) {}
}

const PORTAL_USERNAME_RE = /^[a-zA-Z0-9_.\-а-яА-ЯёЁ]{3,24}$/;
const PORTAL_EMAIL_RE = /^[^\s@<>]{1,64}@[^\s@<>]{1,120}\.[^\s@<>]{2,24}$/;

async function readJsonSafe(res: Response): Promise<{ okJson: boolean; data: Record<string, any> | null }> {
  const raw = await res.text();
  if (!raw.trim()) return { okJson: false, data: null };
  try {
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === "object"
      ? { okJson: true, data: parsed as Record<string, any> }
      : { okJson: false, data: null };
  } catch (_) {
    return { okJson: false, data: null };
  }
}

function formatGoogleAuthError(err: unknown): { message: string; tone: "err" | "muted" } {
  const code =
    err && typeof err === "object" && "code" in err
      ? String((err as { code?: unknown }).code || "")
      : "";
  const msg = err instanceof Error ? err.message : String(err);
  const combined = `${code} ${msg}`;
  if (combined.includes("popup-closed-by-user") || combined.includes("cancelled-popup-request")) {
    return { message: "Вход через Google отменён.", tone: "muted" };
  }
  if (combined.includes("popup-blocked")) {
    return { message: "Браузер заблокировал окно входа Google. Разрешите всплывающие окна.", tone: "err" };
  }
  if (combined.includes("unauthorized-domain")) {
    return { message: "Домен не авторизован для входа Google. Используйте вход по логину/паролю.", tone: "err" };
  }
  if (combined.includes("operation-not-allowed")) {
    return { message: "Вход через Google сейчас отключён. Используйте регистрацию или вход по паролю.", tone: "err" };
  }
  if (combined.includes("network-request-failed")) {
    return { message: "Нет связи с сервером Google. Проверьте интернет или продолжите как гость.", tone: "err" };
  }
  return { message: "Google-вход недоступен. Используйте регистрацию, вход по паролю или гостевой режим.", tone: "err" };
}

function initAccountPortal() {
  const elHeaderBtn = document.getElementById("btn-header-account") as HTMLButtonElement | null;
  const elSignInBtn = document.getElementById("btn-account-signin") as HTMLButtonElement | null;
  const elSignOutBtn = document.getElementById("btn-account-signout") as HTMLButtonElement | null;
  const elPortalSignOutBtn = document.getElementById("btn-portal-signout") as HTMLButtonElement | null;
  const elOpenAuthBtn = document.getElementById("btn-acc-open-auth") as HTMLButtonElement | null;
  const elGuestModeBtn = document.getElementById("btn-acc-guest-mode") as HTMLButtonElement | null;
  const elGuestBanner = document.getElementById("acc-guest-banner");
  const elBindGuestBtn = document.getElementById("btn-acc-bind-guest") as HTMLButtonElement | null;
  const elSyncBtn = document.getElementById("btn-account-sync") as HTMLButtonElement | null;
  const elAuthBadge = document.getElementById("acc-auth-status");
  const elFeedback = document.getElementById("acc-action-status");

  const elNameInput = document.getElementById("acc-name-input") as HTMLInputElement | null;
  const elTagInput = document.getElementById("acc-tag-input") as HTMLInputElement | null;
  const elEmblemSelect = document.getElementById("acc-emblem-select") as HTMLSelectElement | null;
  const elSaveProfileBtn = document.getElementById("btn-acc-save-profile") as HTMLButtonElement | null;
  const elExportBtn = document.getElementById("btn-acc-export-backup") as HTMLButtonElement | null;
  const elImportInput = document.getElementById("acc-import-backup-input") as HTMLInputElement | null;

  const elStatFloor = document.getElementById("acc-stat-floor");
  const elStatWave = document.getElementById("acc-stat-wave");
  const elStatRuns = document.getElementById("acc-stat-runs");
  const elStatKills = document.getElementById("acc-stat-kills");
  const elStatHeroes = document.getElementById("acc-stat-heroes");
  const elStatAchs = document.getElementById("acc-stat-achs");
  const elHeroGrid = document.getElementById("acc-heroes-grid");
  const elRecentRuns = document.getElementById("acc-recent-runs");
  const elReadinessBox = document.getElementById("acc-system-readiness");

  // Auth modal DOM
  const elAuthModal = document.getElementById("auth-modal");
  const elCloseAuthModal = document.getElementById("btn-close-auth-modal") as HTMLButtonElement | null;
  const elCancelAuthModal = document.getElementById("btn-cancel-auth-modal") as HTMLButtonElement | null;
  const elAuthModalGoogleBtn = document.getElementById("btn-auth-google") as HTMLButtonElement | null;
  const elAuthModalStatus = document.getElementById("auth-modal-status");

  const elTabReg = document.getElementById("auth-tab-register") as HTMLButtonElement | null;
  const elTabLogin = document.getElementById("auth-tab-login") as HTMLButtonElement | null;
  const elTabGuest = document.getElementById("auth-tab-guest") as HTMLButtonElement | null;
  const elPanelReg = document.getElementById("auth-panel-register") as HTMLFormElement | null;
  const elPanelLogin = document.getElementById("auth-panel-login") as HTMLFormElement | null;
  const elPanelGuest = document.getElementById("auth-panel-guest");

  const elRegUser = document.getElementById("reg-username-input") as HTMLInputElement | null;
  const elRegEmail = document.getElementById("reg-email-input") as HTMLInputElement | null;
  const elRegPass = document.getElementById("reg-password-input") as HTMLInputElement | null;
  const elRegConfirm = document.getElementById("reg-confirm-input") as HTMLInputElement | null;
  const elRegMergeGuest = document.getElementById("reg-merge-guest") as HTMLInputElement | null;
  const elRegSubmitBtn = document.getElementById("btn-auth-register") as HTMLButtonElement | null;

  const elRegUserErr = document.getElementById("reg-username-err");
  const elRegEmailErr = document.getElementById("reg-email-err");
  const elRegPassErr = document.getElementById("reg-password-err");
  const elRegConfirmErr = document.getElementById("reg-confirm-err");

  const elLoginIdent = document.getElementById("login-ident-input") as HTMLInputElement | null;
  const elLoginPass = document.getElementById("login-password-input") as HTMLInputElement | null;
  const elLoginMergeGuest = document.getElementById("login-merge-guest") as HTMLInputElement | null;
  const elLoginSubmitBtn = document.getElementById("btn-auth-login") as HTMLButtonElement | null;

  const elLoginIdentErr = document.getElementById("login-ident-err");
  const elLoginPassErr = document.getElementById("login-password-err");

  const elGuestEnterBtn = document.getElementById("btn-auth-guest") as HTMLButtonElement | null;

  // Friends & Public Profiles DOM
  const elFriendsRefreshBtn = document.getElementById("btn-acc-friends-refresh") as HTMLButtonElement | null;
  const elFriendsGuestNote = document.getElementById("acc-friends-guest-note");
  const elProfileSearchInput = document.getElementById("acc-profile-search") as HTMLInputElement | null;
  const elProfileSearchBtn = document.getElementById("btn-acc-profile-search") as HTMLButtonElement | null;
  const elFriendTargetInput = document.getElementById("acc-friend-target-input") as HTMLInputElement | null;
  const elFriendAddBtn = document.getElementById("btn-acc-friend-add") as HTMLButtonElement | null;
  const elFriendsStatus = document.getElementById("acc-friends-status");
  const elRequestsList = document.getElementById("acc-requests-list");
  const elFriendsList = document.getElementById("acc-friends-list");
  const elProfilesList = document.getElementById("acc-profiles-list");
  const elPublicProfileBox = document.getElementById("acc-public-profile-box");

  // Honest 14-Mode Leaderboard DOM
  const elLbScopeGlobal = document.getElementById("lb-scope-global") as HTMLButtonElement | null;
  const elLbScopeFriends = document.getElementById("lb-scope-friends") as HTMLButtonElement | null;
  const elLbRefreshBtn = document.getElementById("btn-lb-refresh") as HTMLButtonElement | null;
  const elLbModeSelect = document.getElementById("lb-mode-select") as HTMLSelectElement | null;
  const elLbSortSelect = document.getElementById("lb-sort-select") as HTMLSelectElement | null;
  const elLbStatusLine = document.getElementById("lb-status-line");
  const elLbBody = document.getElementById("acc-leaderboard-body");

  // Account-Linked Support Tickets DOM
  const elSupportRefreshBtn = document.getElementById("btn-acc-support-refresh") as HTMLButtonElement | null;
  const elSupportGuestNote = document.getElementById("acc-support-guest-note");
  const elSupportCategory = document.getElementById("acc-support-category") as HTMLSelectElement | null;
  const elSupportSubject = document.getElementById("acc-support-subject") as HTMLInputElement | null;
  const elSupportMessage = document.getElementById("acc-support-message") as HTMLTextAreaElement | null;
  const elSupportCrashlog = document.getElementById("acc-support-crashlog") as HTMLTextAreaElement | null;
  const elSupportSubmitBtn = document.getElementById("btn-acc-support-submit") as HTMLButtonElement | null;
  const elSupportStatus = document.getElementById("acc-support-status");
  const elSupportTicketsList = document.getElementById("acc-support-tickets-list");
  const elSupportThreadTitle = document.getElementById("acc-support-thread-title");
  const elSupportThreadMessages = document.getElementById("acc-support-thread-messages");
  const elSupportReplyInput = document.getElementById("acc-support-reply-input") as HTMLInputElement | null;
  const elSupportReplyBtn = document.getElementById("btn-acc-support-reply") as HTMLButtonElement | null;
  const elSupportCloseBtn = document.getElementById("btn-acc-support-close") as HTMLButtonElement | null;
  const elSupportAdminBox = document.getElementById("acc-support-admin-box");
  const elSupportAdminStatusFilter = document.getElementById("acc-support-admin-status") as HTMLSelectElement | null;
  const elSupportAdminList = document.getElementById("acc-support-admin-list");

  if (!elAuthBadge || !elNameInput || !elTagInput || !elEmblemSelect || !elHeroGrid) {
    return;
  }

  let currentUser: { uid: string; displayName: string | null; email: string | null } | null = null;
  let portalUser: PortalUser | null = null;
  let portalToken = readPortalToken();
  let guestMode = isGuestModeEnabled();
  let currentProgress = loadLocalAccountProgress();
  let cloudConnected = false;
  let lastBotMeta: Record<string, any> | null = null;

  let lbScope: "global" | "friends" = "global";
  let myTickets: Array<Record<string, any>> = [];
  let adminTickets: Array<Record<string, any>> = [];
  let selectedTicketId = "";

  if (elEmblemSelect.options.length === 0) {
    EMBLEM_NAMES_RU.forEach((label, idx) => {
      const opt = document.createElement("option");
      opt.value = String(idx);
      opt.textContent = label;
      elEmblemSelect.appendChild(opt);
    });
  }

  const setFeedback = (msg: string, tone: "ok" | "err" | "muted" = "muted") => {
    if (!elFeedback) return;
    elFeedback.textContent = msg;
    elFeedback.style.color =
      tone === "ok" ? "var(--ok)" : tone === "err" ? "var(--err)" : "var(--muted)";
  };

  const setModalStatus = (msg: string, tone: "ok" | "err" | "muted" = "muted") => {
    if (!elAuthModalStatus) return;
    elAuthModalStatus.textContent = msg;
    elAuthModalStatus.style.color =
      tone === "ok" ? "var(--ok)" : tone === "err" ? "var(--err)" : "var(--muted)";
  };

  const clearFormErrors = () => {
    for (const el of [
      elRegUserErr,
      elRegEmailErr,
      elRegPassErr,
      elRegConfirmErr,
      elLoginIdentErr,
      elLoginPassErr,
    ]) {
      if (el) el.textContent = "";
    }
    setModalStatus("", "muted");
  };

  const switchAuthTab = (tab: AuthTabId) => {
    const map: Array<[AuthTabId, HTMLButtonElement | null, HTMLElement | null]> = [
      ["register", elTabReg, elPanelReg],
      ["login", elTabLogin, elPanelLogin],
      ["guest", elTabGuest, elPanelGuest],
    ];
    for (const [id, btn, panel] of map) {
      const active = id === tab;
      if (btn) btn.setAttribute("aria-selected", active ? "true" : "false");
      if (panel) panel.hidden = !active;
    }
    clearFormErrors();
  };

  const openAuthModal = (tab: AuthTabId = "register", note = "") => {
    if (!elAuthModal) return;
    switchAuthTab(tab);
    if (note) setModalStatus(note, "muted");
    elAuthModal.classList.add("open");
    if (tab === "register") {
      setTimeout(() => elRegUser?.focus(), 20);
    } else if (tab === "login") {
      setTimeout(() => elLoginIdent?.focus(), 20);
    } else {
      setTimeout(() => elGuestEnterBtn?.focus(), 20);
    }
  };

  const closeAuthModal = () => {
    elAuthModal?.classList.remove("open");
    clearFormErrors();
  };

  const hasRemoteAccount = () => !guestMode && (Boolean(currentUser) || Boolean(portalUser && portalToken));

  const renderReadinessGrid = () => {
    if (!elReadinessBox) return;
    const caps = lastBotMeta?.capabilities || {};
    const syncText = guestMode
      ? "Гостевой режим (только локально)"
      : portalUser
      ? `Портал DarkVault (@${portalUser.username})`
      : cloudConnected
      ? "Firebase + Портал"
      : "Локальный профиль + .dvbackup";

    const items = [
      {
        label: "Учётная запись и синхронизация",
        value: syncText,
      },
      {
        label: "Telegram бот",
        value:
          caps.telegram === "live"
            ? "Подключено (Telegram)"
            : "Автономный симулятор портала",
      },
      {
        label: "Генератор ответов и анонсов",
        value: caps.ai === "gemini" ? "Gemini API" : "Встроенный шаблонный движок",
      },
      {
        label: "Поддержка игроков",
        value: "Очередь тикетов на сервере (/api/support)",
      },
    ];

    elReadinessBox.replaceChildren();
    for (const item of items) {
      const box = document.createElement("div");
      box.className = "contact-box";
      const k = document.createElement("span");
      k.className = "contact-label";
      k.textContent = item.label;
      const v = document.createElement("span");
      v.className = "contact-value";
      v.textContent = item.value;
      box.append(k, v);
      elReadinessBox.appendChild(box);
    }
  };

  const renderProgress = () => {
    const p = currentProgress;
    elNameInput.value = p.accountName;
    elTagInput.value = p.accountTag;
    elEmblemSelect.value = String(p.emblem);

    if (elStatFloor) elStatFloor.textContent = `Ярус ${p.bestFloor}`;
    if (elStatWave) elStatWave.textContent = `${p.bestWave}`;
    if (elStatRuns) elStatRuns.textContent = `${p.runs} / ${p.wins}`;
    if (elStatKills) elStatKills.textContent = `${p.kills} / ${p.bossesKilled}`;
    if (elStatHeroes) elStatHeroes.textContent = `${p.unlockedHeroes.length} / ${HERO_CATALOG_META.length}`;
    if (elStatAchs) elStatAchs.textContent = `${p.achievementsUnlocked.length}`;

    if (guestMode) {
      elAuthBadge.textContent = `Гостевой режим: ${p.accountName} [${p.accountTag}] · только локально (без синхронизации)`;
      if (elHeaderBtn) elHeaderBtn.textContent = `Гость: ${p.accountName}`;
      if (elGuestBanner) elGuestBanner.hidden = false;
      if (elOpenAuthBtn) elOpenAuthBtn.hidden = false;
      if (elGuestModeBtn) elGuestModeBtn.hidden = true;
      if (elSignInBtn) elSignInBtn.hidden = false;
      if (elSignOutBtn) elSignOutBtn.hidden = true;
      if (elPortalSignOutBtn) elPortalSignOutBtn.hidden = true;
      if (elSyncBtn) elSyncBtn.disabled = true;
    } else if (portalUser && portalToken) {
      elAuthBadge.textContent = `Аккаунт DarkVault: @${portalUser.username} · [${p.accountTag}] · Синхронизация активна`;
      if (elHeaderBtn) elHeaderBtn.textContent = `@${portalUser.username} [${p.accountTag}]`;
      if (elGuestBanner) elGuestBanner.hidden = true;
      if (elOpenAuthBtn) elOpenAuthBtn.hidden = true;
      if (elGuestModeBtn) elGuestModeBtn.hidden = false;
      if (elSignInBtn) elSignInBtn.hidden = Boolean(currentUser);
      if (elSignOutBtn) elSignOutBtn.hidden = !currentUser;
      if (elPortalSignOutBtn) elPortalSignOutBtn.hidden = false;
      if (elSyncBtn) elSyncBtn.disabled = false;
    } else if (currentUser) {
      const name = currentUser.displayName || p.accountName;
      elAuthBadge.textContent = `Облачный профиль Google: ${name} · [${p.accountTag}] · Синхронизировано`;
      if (elHeaderBtn) elHeaderBtn.textContent = `${p.accountName} [${p.accountTag}]`;
      if (elGuestBanner) elGuestBanner.hidden = true;
      if (elOpenAuthBtn) elOpenAuthBtn.hidden = false;
      if (elGuestModeBtn) elGuestModeBtn.hidden = false;
      if (elSignInBtn) elSignInBtn.hidden = true;
      if (elSignOutBtn) elSignOutBtn.hidden = false;
      if (elPortalSignOutBtn) elPortalSignOutBtn.hidden = true;
      if (elSyncBtn) elSyncBtn.disabled = false;
    } else {
      elAuthBadge.textContent = `Локальный профиль: ${p.accountName} [${p.accountTag}] · войдите, зарегистрируйтесь или выберите гостевой режим`;
      if (elHeaderBtn) elHeaderBtn.textContent = "Войти / Гость";
      if (elGuestBanner) elGuestBanner.hidden = true;
      if (elOpenAuthBtn) elOpenAuthBtn.hidden = false;
      if (elGuestModeBtn) elGuestModeBtn.hidden = false;
      if (elSignInBtn) elSignInBtn.hidden = false;
      if (elSignOutBtn) elSignOutBtn.hidden = true;
      if (elPortalSignOutBtn) elPortalSignOutBtn.hidden = true;
      if (elSyncBtn) elSyncBtn.disabled = true;
    }

    elHeroGrid.replaceChildren();
    const unlockedSet = new Set(p.unlockedHeroes);
    for (const hero of HERO_CATALOG_META) {
      const card = document.createElement("button");
      card.type = "button";
      const unlocked = unlockedSet.has(hero.id);
      card.className = `acc-hero-tile ${unlocked ? "unlocked" : "locked"}`;
      card.setAttribute("aria-pressed", unlocked ? "true" : "false");
      card.title = hero.starter
        ? `${hero.name} — стартовый герой`
        : `${hero.name} — нажмите, чтобы отметить или синхронизировать через .dvbackup`;

      const nameEl = document.createElement("span");
      nameEl.className = "acc-hero-name";
      nameEl.textContent = hero.name;

      const statusEl = document.createElement("span");
      statusEl.className = "acc-hero-state";
      statusEl.textContent = hero.starter ? "Старт" : unlocked ? "Открыт" : "Закрыт";

      card.append(nameEl, statusEl);
      if (!hero.starter) {
        card.addEventListener("click", async () => {
          const next = new Set(currentProgress.unlockedHeroes);
          if (next.has(hero.id)) {
            next.delete(hero.id);
          } else {
            next.add(hero.id);
          }
          await persistProgress(
            {
              ...currentProgress,
              unlockedHeroes: Array.from(next),
            },
            `Список героев обновлён (${Array.from(next).length}/22)`
          );
        });
      }
      elHeroGrid.appendChild(card);
    }

    if (elRecentRuns) {
      elRecentRuns.replaceChildren();
      if (p.recentRunsSummary.length === 0) {
        const empty = document.createElement("div");
        empty.className = "meta";
        empty.textContent = "История забегов появится после импорта файла .dvbackup из игры.";
        elRecentRuns.appendChild(empty);
      } else {
        for (const line of p.recentRunsSummary) {
          const row = document.createElement("div");
          row.className = "acc-run-row";
          row.textContent = line;
          elRecentRuns.appendChild(row);
        }
      }
    }

    renderReadinessGrid();
    syncSocialSectionLocks();
  };

  const isPortalAuthed = () => !guestMode && Boolean(portalUser && portalToken);

  const setFriendsStatus = (msg: string, tone: "ok" | "err" | "muted" = "muted") => {
    if (!elFriendsStatus) return;
    elFriendsStatus.textContent = msg;
    elFriendsStatus.style.color =
      tone === "ok" ? "var(--ok)" : tone === "err" ? "var(--err)" : "var(--muted)";
  };

  const setSupportStatus = (msg: string, tone: "ok" | "err" | "muted" = "muted") => {
    if (!elSupportStatus) return;
    elSupportStatus.textContent = msg;
    elSupportStatus.style.color =
      tone === "ok" ? "var(--ok)" : tone === "err" ? "var(--err)" : "var(--muted)";
  };

  const syncSocialSectionLocks = () => {
    const authed = isPortalAuthed();
    if (elFriendsGuestNote) elFriendsGuestNote.hidden = authed;
    if (elFriendAddBtn) elFriendAddBtn.disabled = !authed;
    if (elFriendTargetInput) elFriendTargetInput.disabled = !authed;
    if (elSupportGuestNote) elSupportGuestNote.hidden = authed;
    if (elSupportSubmitBtn) elSupportSubmitBtn.disabled = !authed;
    if (elSupportReplyBtn) elSupportReplyBtn.disabled = !authed || !selectedTicketId;
    if (elSupportCloseBtn) elSupportCloseBtn.disabled = !authed || !selectedTicketId;
    if (elSupportAdminBox) {
      elSupportAdminBox.hidden = !(authed && Boolean(portalUser?.isAdmin));
    }
    if (elLbScopeGlobal && elLbScopeFriends) {
      elLbScopeGlobal.className = lbScope === "global" ? "btn btn-primary btn-sm" : "btn btn-secondary btn-sm";
      elLbScopeFriends.className = lbScope === "friends" ? "btn btn-primary btn-sm" : "btn btn-secondary btn-sm";
      elLbScopeFriends.disabled = !authed;
    }
  };

  const openPublicProfileDrawer = async (uid: string) => {
    if (!elPublicProfileBox) return;
    try {
      const headers: Record<string, string> = {};
      if (portalToken && !guestMode) headers.Authorization = `Bearer ${portalToken}`;
      const res = await fetch(`/api/profiles/${encodeURIComponent(uid)}`, { headers });
      const data = await res.json();
      if (!res.ok || !data?.profile) return;
      const pr = data.profile;
      elPublicProfileBox.hidden = false;
      elPublicProfileBox.replaceChildren();

      const formatPresenceText = (p: any) => {
        if (p?.inRun || p?.status === "in_run") {
          const modeLabel = String(p.currentMode || "classic").replace(/_/g, " ");
          return `В ЗАБЕГЕ · ${modeLabel}`;
        }
        return p?.online ? "ONLINE" : "OFFLINE";
      };

      const header = document.createElement("div");
      header.style.cssText = "display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;";
      const title = document.createElement("strong");
      title.textContent = `${pr.displayName} (@${pr.username}) [${pr.accountTag}] · Ур. ${pr.level || 1}`;
      const badge = document.createElement("span");
      badge.className = `presence-badge ${pr.online ? "online" : ""}`;
      badge.textContent = formatPresenceText(pr);
      header.append(title, badge);

      const stats = document.createElement("div");
      stats.className = "meta";
      stats.textContent = `Лучший ярус: ${pr.bestFloor} · Волна: ${pr.bestWave} · Спуски/Победы: ${pr.runs}/${pr.wins} · Герой: ${pr.favoriteHero} · Достижения: ${pr.achievementsCount} · Друзья: ${pr.friendsCount ?? 0} · Присяги: ${pr.oathsCompleted || 0}`;

      const endings = document.createElement("div");
      endings.className = "meta";
      const endList = Array.isArray(pr.unlockedEndings) && pr.unlockedEndings.length > 0 ? pr.unlockedEndings.join(", ") : "пока нет";
      endings.textContent = `Открытые концовки: ${endList}`;

      elPublicProfileBox.append(header, stats, endings);
    } catch (_) {}
  };

  const refreshFriendsAndProfiles = async () => {
    const q = (elProfileSearchInput?.value || "").trim();
    const headers: Record<string, string> = {};
    if (isPortalAuthed()) headers.Authorization = `Bearer ${portalToken}`;

    if (elProfilesList) {
      try {
        const res = await fetch(`/api/profiles?q=${encodeURIComponent(q)}`, { headers, credentials: "same-origin" });
        const data = await res.json();
        const profiles = Array.isArray(data?.profiles) ? data.profiles : [];
        elProfilesList.replaceChildren();
        if (profiles.length === 0) {
          const empty = document.createElement("div");
          empty.className = "meta";
          empty.textContent = "Профили не найдены.";
          elProfilesList.appendChild(empty);
        } else {
          for (const pr of profiles) {
            const row = document.createElement("div");
            row.className = "social-row player-card";

            const emblem = document.createElement("div");
            emblem.className = "player-emblem";
            const glyphs = ["◈", "◇", "✦", "◎", "▲", "▣", "❖", "⬡"];
            emblem.textContent = glyphs[Math.abs(Number(pr.emblem || 0)) % glyphs.length];

            const main = document.createElement("div");
            main.className = "social-row-main";
            const line1 = document.createElement("div");
            line1.style.cssText = "display:flex;align-items:center;gap:8px;flex-wrap:wrap;";
            const nm = document.createElement("strong");
            nm.style.fontSize = "13.5px";
            nm.textContent = `${pr.displayName} (@${pr.username})`;
            const lvl = document.createElement("span");
            lvl.className = "meta";
            lvl.textContent = `[${pr.accountTag}] · Ур. ${pr.level || 1}`;
            const pres = document.createElement("span");
            pres.className = `presence-badge ${pr.online ? "online" : ""}`;
            pres.textContent = pr.inRun || pr.status === "in_run"
              ? `В ЗАБЕГЕ · ${String(pr.currentMode || "classic").replace(/_/g, " ")}`
              : pr.online
              ? "ONLINE"
              : "OFFLINE";
            line1.append(nm, lvl, pres);

            const sub = document.createElement("span");
            sub.className = "meta";
            sub.textContent = `Ярус ${pr.bestFloor} · Побед: ${pr.wins} · Достижений: ${pr.achievementsCount} · Друзей: ${pr.friendsCount ?? 0} · Режим: ${String(pr.currentMode || "classic").replace(/_/g, " ")}`;
            main.append(line1, sub);

            const btns = document.createElement("div");
            btns.className = "player-card-actions";
            const profBtn = document.createElement("button");
            profBtn.type = "button";
            profBtn.className = "btn btn-secondary btn-sm";
            profBtn.textContent = "Профиль";
            profBtn.addEventListener("click", () => openPublicProfileDrawer(pr.uid));
            btns.appendChild(profBtn);

            if (isPortalAuthed() && pr.friendStatus === "none") {
              const addBtn = document.createElement("button");
              addBtn.type = "button";
              addBtn.className = "btn btn-primary btn-sm";
              addBtn.textContent = "В друзья";
              addBtn.addEventListener("click", () => sendFriendRequestTo(pr.uid));
              btns.appendChild(addBtn);
            } else if (pr.friendStatus && pr.friendStatus !== "none" && pr.friendStatus !== "self") {
              const tag = document.createElement("span");
              tag.className = "meta";
              tag.textContent =
                pr.friendStatus === "friend"
                  ? "В друзьях"
                  : pr.friendStatus === "outgoing"
                  ? "Заявка отправлена"
                  : "Входящая заявка";
              btns.appendChild(tag);
            }
            row.append(emblem, main, btns);
            elProfilesList.appendChild(row);
          }
        }
      } catch (_) {
        setFriendsStatus("Не удалось загрузить каталог профилей (оффлайн).", "muted");
      }
    }

    if (!isPortalAuthed()) {
      if (elRequestsList) {
        elRequestsList.replaceChildren();
        const empty = document.createElement("div");
        empty.className = "meta";
        empty.textContent = "Войдите в аккаунт для заявок.";
        elRequestsList.appendChild(empty);
      }
      if (elFriendsList) {
        elFriendsList.replaceChildren();
        const empty = document.createElement("div");
        empty.className = "meta";
        empty.textContent = "Список друзей скрыт в гостевом режиме.";
        elFriendsList.appendChild(empty);
      }
      return;
    }

    try {
      const res = await fetch("/api/friends", { headers });
      const data = await res.json();
      if (!res.ok || !data?.ok) return;
      const friends = Array.isArray(data.friends) ? data.friends : [];
      const reqIn = Array.isArray(data.requestsIn) ? data.requestsIn : [];
      const reqOut = Array.isArray(data.requestsOut) ? data.requestsOut : [];

      if (elRequestsList) {
        elRequestsList.replaceChildren();
        if (reqIn.length === 0 && reqOut.length === 0) {
          const empty = document.createElement("div");
          empty.className = "meta";
          empty.textContent = "Активных заявок нет.";
          elRequestsList.appendChild(empty);
        } else {
          for (const u of reqIn) {
            const row = document.createElement("div");
            row.className = "social-row";
            const txt = document.createElement("span");
            txt.className = "meta";
            txt.textContent = `Входящая от @${u.username} [${u.accountTag}]`;
            const act = document.createElement("div");
            act.style.cssText = "display:flex;gap:6px;";
            const accBtn = document.createElement("button");
            accBtn.type = "button";
            accBtn.className = "btn btn-primary btn-sm";
            accBtn.textContent = "Принять";
            accBtn.addEventListener("click", () => respondFriendRequestTo(u.uid, "accept"));
            const decBtn = document.createElement("button");
            decBtn.type = "button";
            decBtn.className = "btn btn-secondary btn-sm";
            decBtn.textContent = "Отклонить";
            decBtn.addEventListener("click", () => respondFriendRequestTo(u.uid, "decline"));
            act.append(accBtn, decBtn);
            row.append(txt, act);
            elRequestsList.appendChild(row);
          }
          for (const u of reqOut) {
            const row = document.createElement("div");
            row.className = "social-row";
            const txt = document.createElement("span");
            txt.className = "meta";
            txt.textContent = `Исходящая к @${u.username} [${u.accountTag}]`;
            row.appendChild(txt);
            elRequestsList.appendChild(row);
          }
        }
      }

      if (elFriendsList) {
        elFriendsList.replaceChildren();
        if (friends.length === 0) {
          const empty = document.createElement("div");
          empty.className = "meta";
          empty.textContent = "Пока нет друзей.";
          elFriendsList.appendChild(empty);
        } else {
          for (const f of friends) {
            const row = document.createElement("div");
            row.className = "social-row";
            const main = document.createElement("div");
            main.className = "social-row-main";
            const head = document.createElement("div");
            head.style.cssText = "display:flex;align-items:center;gap:8px;flex-wrap:wrap;";
            const nm = document.createElement("strong");
            nm.style.fontSize = "13.5px";
            nm.textContent = `${f.displayName} (@${f.username})`;
            const badge = document.createElement("span");
            badge.className = `presence-badge ${f.online ? "online" : ""}`;
            badge.textContent = f.online ? "ONLINE" : "OFFLINE";
            head.append(nm, badge);
            const meta = document.createElement("span");
            meta.className = "meta";
            meta.textContent = `Ярус ${f.bestFloor} · Побед ${f.wins}`;
            main.append(head, meta);

            const rmBtn = document.createElement("button");
            rmBtn.type = "button";
            rmBtn.className = "btn btn-danger btn-sm";
            rmBtn.textContent = "Удалить";
            rmBtn.addEventListener("click", () => removeFriendById(f.uid));
            row.append(main, rmBtn);
            elFriendsList.appendChild(row);
          }
        }
      }
    } catch (_) {}
  };

  const sendFriendRequestTo = async (target: string) => {
    if (!isPortalAuthed()) {
      setFriendsStatus("Войдите в аккаунт для добавления друзей.", "err");
      return;
    }
    const clean = target.trim();
    if (!clean) return;
    try {
      const res = await fetch("/api/friends/request", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${portalToken}`,
        },
        body: JSON.stringify({ target: clean }),
      });
      const data = await res.json();
      if (!res.ok || !data?.ok) {
        setFriendsStatus(data?.error || "Не удалось отправить заявку.", "err");
        return;
      }
      if (elFriendTargetInput) elFriendTargetInput.value = "";
      setFriendsStatus(data.accepted ? "Взаимная заявка принята!" : "Заявка в друзья отправлена.", "ok");
      await refreshFriendsAndProfiles();
    } catch (_) {
      setFriendsStatus("Сервер недоступен (оффлайн).", "err");
    }
  };

  const respondFriendRequestTo = async (uid: string, action: "accept" | "decline") => {
    if (!isPortalAuthed()) return;
    try {
      const res = await fetch("/api/friends/respond", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${portalToken}`,
        },
        body: JSON.stringify({ uid, action }),
      });
      if (res.ok) {
        setFriendsStatus(action === "accept" ? "Игрок добавлен в друзья." : "Заявка отклонена.", "ok");
        await refreshFriendsAndProfiles();
        await refreshLeaderboard();
      }
    } catch (_) {}
  };

  const removeFriendById = async (uid: string) => {
    if (!isPortalAuthed()) return;
    try {
      const res = await fetch(`/api/friends/${encodeURIComponent(uid)}`, {
        method: "DELETE",
        headers: { Authorization: `Bearer ${portalToken}` },
      });
      if (res.ok) {
        setFriendsStatus("Игрок удалён из списка друзей.", "muted");
        await refreshFriendsAndProfiles();
        await refreshLeaderboard();
      }
    } catch (_) {}
  };

  const refreshLeaderboard = async () => {
    if (!elLbBody) return;
    const mode = elLbModeSelect?.value || "all";
    const sort = elLbSortSelect?.value || "score";
    const activeScope = lbScope === "friends" && !isPortalAuthed() ? "global" : lbScope;
    if (activeScope !== lbScope) {
      lbScope = "global";
      syncSocialSectionLocks();
    }
    try {
      const headers: Record<string, string> = {};
      if (isPortalAuthed()) headers.Authorization = `Bearer ${portalToken}`;
      const res = await fetch(
        `/api/leaderboards?mode=${encodeURIComponent(mode)}&scope=${encodeURIComponent(activeScope)}&sort=${encodeURIComponent(sort)}`,
        { headers }
      );
      const data = await res.json();
      const entries = Array.isArray(data?.entries) ? data.entries : [];
      if (elLbStatusLine) {
        elLbStatusLine.textContent = `Записей: ${entries.length} · Область: ${activeScope === "friends" ? "Друзья" : "Глобальный рейтинг"}`;
      }
      elLbBody.replaceChildren();
      if (entries.length === 0) {
        const tr = document.createElement("tr");
        const td = document.createElement("td");
        td.colSpan = 7;
        td.style.color = "var(--muted)";
        td.textContent = "Пока нет честных забегов по выбранному фильтру.";
        tr.appendChild(td);
        elLbBody.appendChild(tr);
        return;
      }
      for (const row of entries) {
        const tr = document.createElement("tr");
        const cells = [
          String(row.rank || "-"),
          `${row.name || row.username} [${row.tag || "DV-01"}]`,
          String(row.mode || mode),
          String(row.hero || "isaac"),
          String(row.score || 0),
          `${row.bestFloor || 1} / ${row.bestWave || 0}`,
          String(row.wins || 0),
        ];
        for (const text of cells) {
          const td = document.createElement("td");
          td.textContent = text;
          tr.appendChild(td);
        }
        elLbBody.appendChild(tr);
      }
    } catch (_) {
      if (elLbStatusLine) {
        elLbStatusLine.textContent = "Таблица лидеров недоступна в оффлайне.";
      }
    }
  };

  const renderTicketThread = (ticket: Record<string, any> | null) => {
    if (!elSupportThreadMessages || !elSupportThreadTitle) return;
    elSupportThreadMessages.replaceChildren();
    if (!ticket) {
      elSupportThreadTitle.textContent = "Выберите тикет для просмотра переписки";
      syncSocialSectionLocks();
      return;
    }
    selectedTicketId = String(ticket.id || "");
    elSupportThreadTitle.textContent = `${ticket.id} · [${ticket.category || "bug"}] · Статус: ${ticket.status} · ${ticket.subject}`;
    const msgs = Array.isArray(ticket.messages) ? ticket.messages : [];
    for (const m of msgs) {
      const box = document.createElement("div");
      box.className = `support-msg-item ${m.senderRole === "admin" ? "admin" : ""}`;
      const head = document.createElement("div");
      head.className = "meta";
      head.textContent = `${m.senderRole === "admin" ? "[ПОДДЕРЖКА] " : ""}${m.authorName || "Игрок"}`;
      const body = document.createElement("div");
      body.textContent = String(m.text || "");
      box.append(head, body);
      elSupportThreadMessages.appendChild(box);
    }
    if (ticket.hasCrashLog) {
      const crashNote = document.createElement("div");
      crashNote.className = "meta";
      crashNote.textContent = ticket.crashLog
        ? `Прикреплён crash_log.txt:\n${String(ticket.crashLog).slice(0, 600)}`
        : "Прикреплён crash_log.txt";
      crashNote.style.whiteSpace = "pre-wrap";
      elSupportThreadMessages.appendChild(crashNote);
    }
    syncSocialSectionLocks();
  };

  const selectTicketById = async (ticketId: string) => {
    selectedTicketId = ticketId;
    try {
      const headers: Record<string, string> = {};
      if (isPortalAuthed()) headers.Authorization = `Bearer ${portalToken}`;
      const res = await fetch(`/api/support/${encodeURIComponent(ticketId)}`, { headers });
      const data = await res.json();
      if (res.ok && data?.ticket) {
        renderTicketThread(data.ticket);
        return;
      }
    } catch (_) {}
    const localMatch = [...myTickets, ...adminTickets].find((t) => t.id === ticketId) || null;
    renderTicketThread(localMatch);
  };

  const refreshSupportTickets = async () => {
    if (!elSupportTicketsList) return;
    if (!isPortalAuthed()) {
      myTickets = [];
      adminTickets = [];
      selectedTicketId = "";
      elSupportTicketsList.replaceChildren();
      const empty = document.createElement("div");
      empty.className = "meta";
      empty.textContent = "Войдите в аккаунт для доступа к тикетам.";
      elSupportTicketsList.appendChild(empty);
      renderTicketThread(null);
      return;
    }

    try {
      const res = await fetch("/api/support/my", {
        headers: { Authorization: `Bearer ${portalToken}` },
      });
      const data = await res.json();
      myTickets = res.ok && Array.isArray(data?.tickets) ? data.tickets : [];
    } catch (_) {
      myTickets = [];
    }

    elSupportTicketsList.replaceChildren();
    if (myTickets.length === 0) {
      const empty = document.createElement("div");
      empty.className = "meta";
      empty.textContent = "Обращений по аккаунту пока нет.";
      elSupportTicketsList.appendChild(empty);
    } else {
      for (const t of myTickets) {
        const row = document.createElement("div");
        row.className = "social-row";
        const main = document.createElement("div");
        main.className = "social-row-main";
        const title = document.createElement("strong");
        title.style.fontSize = "13px";
        title.textContent = `${t.id} · ${t.subject}`;
        const meta = document.createElement("span");
        meta.className = "meta";
        meta.textContent = `Категория: ${t.category || "bug"} · Статус: ${t.status}${t.hasCrashLog ? " · crash_log" : ""}`;
        main.append(title, meta);
        const openBtn = document.createElement("button");
        openBtn.type = "button";
        openBtn.className = "btn btn-secondary btn-sm";
        openBtn.textContent = "Открыть";
        openBtn.addEventListener("click", () => selectTicketById(t.id));
        row.append(main, openBtn);
        elSupportTicketsList.appendChild(row);
      }
      if (!selectedTicketId || !myTickets.some((t) => t.id === selectedTicketId)) {
        selectTicketById(myTickets[0].id);
      } else {
        selectTicketById(selectedTicketId);
      }
    }

    if (portalUser?.isAdmin && elSupportAdminList) {
      try {
        const stFilter = elSupportAdminStatusFilter?.value || "all";
        const res = await fetch(`/api/support/all?status=${encodeURIComponent(stFilter)}`, {
          headers: { Authorization: `Bearer ${portalToken}` },
        });
        const data = await res.json();
        adminTickets = res.ok && Array.isArray(data?.tickets) ? data.tickets : [];
      } catch (_) {
        adminTickets = [];
      }
      elSupportAdminList.replaceChildren();
      for (const t of adminTickets) {
        const row = document.createElement("div");
        row.className = "social-row";
        const main = document.createElement("div");
        main.className = "social-row-main";
        const title = document.createElement("strong");
        title.style.fontSize = "13px";
        title.textContent = `${t.id} · ${t.userName} · ${t.subject}`;
        const meta = document.createElement("span");
        meta.className = "meta";
        meta.textContent = `Категория: ${t.category || "bug"} · Статус: ${t.status}`;
        main.append(title, meta);

        const acts = document.createElement("div");
        acts.style.cssText = "display:flex;gap:6px;flex-wrap:wrap;";
        const viewBtn = document.createElement("button");
        viewBtn.type = "button";
        viewBtn.className = "btn btn-secondary btn-sm";
        viewBtn.textContent = "Переписка";
        viewBtn.addEventListener("click", () => selectTicketById(t.id));
        const progBtn = document.createElement("button");
        progBtn.type = "button";
        progBtn.className = "btn btn-secondary btn-sm";
        progBtn.textContent = "В работе";
        progBtn.addEventListener("click", () => updateTicketStatus(t.id, "in_progress"));
        const closeBtn = document.createElement("button");
        closeBtn.type = "button";
        closeBtn.className = "btn btn-danger btn-sm";
        closeBtn.textContent = "Закрыть";
        closeBtn.addEventListener("click", () => updateTicketStatus(t.id, "closed"));
        acts.append(viewBtn, progBtn, closeBtn);
        row.append(main, acts);
        elSupportAdminList.appendChild(row);
      }
    }
  };

  const updateTicketStatus = async (ticketId: string, status: string) => {
    if (!isPortalAuthed() || !ticketId) return;
    try {
      const res = await fetch(`/api/support/${encodeURIComponent(ticketId)}/status`, {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${portalToken}`,
        },
        body: JSON.stringify({ status }),
      });
      if (res.ok) {
        setSupportStatus(`Статус ${ticketId} изменён на ${status}.`, "ok");
        await refreshSupportTickets();
      }
    } catch (_) {}
  };

  const refreshPortalSocialPanels = async () => {
    syncSocialSectionLocks();
    await Promise.all([
      refreshFriendsAndProfiles(),
      refreshLeaderboard(),
      refreshSupportTickets(),
    ]);
  };

  const syncWithPortalServer = async (progressSnapshot: Record<string, unknown>, mergeRemote = true) => {
    if (!portalToken || guestMode) return null;
    const res = await fetch("/api/auth/progress", {
      method: "PUT",
      credentials: "same-origin",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${portalToken}`,
      },
      body: JSON.stringify({
        progress: progressSnapshot,
        merge: mergeRemote,
      }),
    });
    if (res.status === 401) {
      portalToken = "";
      portalUser = null;
      writePortalToken("");
      throw new Error("Сессия аккаунта истекла.");
    }
    const { data } = await readJsonSafe(res);
    if (!res.ok || !data?.ok) {
      throw new Error(data?.error || `Не удалось синхронизировать с сервером (HTTP ${res.status}).`);
    }
    return normalizePlayerProgress(data.progress, data.user?.uid || currentProgress.uid);
  };

  const persistProgress = async (nextDraft: Record<string, unknown>, reason: string) => {
    const targetUid = guestMode
      ? "guest_local"
      : portalUser?.uid || currentUser?.uid || currentProgress.uid || "local_player";
    currentProgress = saveLocalAccountProgress(normalizePlayerProgress(nextDraft, targetUid));
    renderProgress();

    if (guestMode || !hasRemoteAccount()) {
      setFeedback(
        guestMode ? `${reason} (гостевой режим: сохранено только локально)` : `${reason} (сохранено локально)`,
        "ok"
      );
      return;
    }

    const syncedTo: string[] = [];
    if (portalUser && portalToken) {
      try {
        const srvProgress = await syncWithPortalServer(currentProgress, false);
        if (srvProgress) {
          currentProgress = saveLocalAccountProgress(srvProgress);
          syncedTo.push("сервер");
        }
      } catch (_) {}
    }
    if (currentUser) {
      try {
        currentProgress = await saveCloudPlayerProgress(currentUser.uid, currentProgress);
        syncedTo.push("облако Google");
      } catch (_) {}
    }
    renderProgress();
    if (syncedTo.length > 0) {
      setFeedback(`${reason} (сохранено локально и в ${syncedTo.join(" + ")})`, "ok");
    } else {
      setFeedback(`${reason} (сохранено локально; удалённый сервер недоступен)`, "muted");
    }
  };

  const activateGuestMode = async () => {
    if (portalToken) {
      try {
        await fetch("/api/auth/logout", {
          method: "POST",
          headers: { Authorization: `Bearer ${portalToken}` },
        });
      } catch (_) {}
    }
    portalToken = "";
    portalUser = null;
    writePortalToken("");
    if (currentUser) {
      try {
        await signOutAccount();
      } catch (_) {}
    }
    guestMode = setGuestModeEnabled(true);
    currentProgress = saveLocalAccountProgress(
      normalizePlayerProgress(
        {
          ...currentProgress,
          accountName: currentProgress.accountName || "Гость",
          accountTag: currentProgress.accountTag === "DV-01" ? "GUEST" : currentProgress.accountTag,
        },
        "guest_local"
      )
    );
    closeAuthModal();
    renderProgress();
    refreshPortalSocialPanels();
    setFeedback("Включён гостевой режим. Прогресс хранится локально без синхронизации.", "ok");
  };

  elSaveProfileBtn?.addEventListener("click", async () => {
    const cleanName = elNameInput.value.trim() || "Скиталец";
    const cleanTag = elTagInput.value.trim().toUpperCase() || "DV-01";
    const emblemIdx = Number(elEmblemSelect.value || 0);
    await persistProgress(
      {
        ...currentProgress,
        accountName: cleanName,
        accountTag: cleanTag,
        emblem: emblemIdx,
      },
      "Профиль обновлён"
    );
  });

  elExportBtn?.addEventListener("click", async () => {
    try {
      const bundle = await buildDvBackupBundle(currentProgress);
      const blob = new Blob([JSON.stringify(bundle, null, 2)], {
        type: "application/json;charset=utf-8",
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      const safeTag = currentProgress.accountTag.replace(/[^a-zA-Z0-9_-]/g, "_");
      a.href = url;
      a.download = `darkvault_${safeTag}.dvbackup`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 300);
      setFeedback(`Файл ${a.download} выгружен (SHA-256: ${bundle.sha256.slice(0, 10)}).`, "ok");
    } catch (err) {
      setFeedback(err instanceof Error ? err.message : "Не удалось сформировать .dvbackup.", "err");
    }
  });

  elImportInput?.addEventListener("change", async () => {
    const file = elImportInput.files?.[0];
    if (!file) return;
    try {
      const raw = await file.text();
      const parsed = await parseDvBackupText(raw, {
        uid: guestMode ? "guest_local" : portalUser?.uid || currentUser?.uid || currentProgress.uid,
        verifyChecksum: true,
      });
      if (!parsed.ok) {
        setFeedback(parsed.error || "Не удалось прочитать резервную копию.", "err");
        return;
      }
      await persistProgress(
        parsed.progress,
        `Импортировано профилей: ${parsed.accountsCount}, сохранений: ${parsed.savesCount}`
      );
    } catch (_) {
      setFeedback("Ошибка чтения файла .dvbackup.", "err");
    } finally {
      elImportInput.value = "";
    }
  });

  elSignInBtn?.addEventListener("click", async () => {
    elSignInBtn.disabled = true;
    try {
      setFeedback("Открываем окно входа Google...", "muted");
      const user = await signInWithGoogleAccount();
      guestMode = setGuestModeEnabled(false);
      currentUser = { uid: user.uid, displayName: user.displayName, email: user.email };
      renderProgress();
      setFeedback("Вход через Google выполнен.", "ok");
    } catch (err) {
      const formatted = formatGoogleAuthError(err);
      setFeedback(formatted.message, formatted.tone);
    } finally {
      elSignInBtn.disabled = false;
    }
  });

  elAuthModalGoogleBtn?.addEventListener("click", async () => {
    elAuthModalGoogleBtn.disabled = true;
    try {
      setModalStatus("Открываем окно входа Google...", "muted");
      const user = await signInWithGoogleAccount();
      guestMode = setGuestModeEnabled(false);
      currentUser = { uid: user.uid, displayName: user.displayName, email: user.email };
      closeAuthModal();
      renderProgress();
      setFeedback("Вход через Google выполнен.", "ok");
    } catch (err) {
      const formatted = formatGoogleAuthError(err);
      setModalStatus(formatted.message, formatted.tone);
    } finally {
      elAuthModalGoogleBtn.disabled = false;
    }
  });

  elSignOutBtn?.addEventListener("click", async () => {
    await signOutAccount();
    setFeedback("Вы вышли из Google-аккаунта; локальный прогресс сохранён.", "muted");
  });

  elPortalSignOutBtn?.addEventListener("click", async () => {
    if (portalToken) {
      try {
        await fetch("/api/auth/logout", {
          method: "POST",
          credentials: "same-origin",
          headers: portalToken ? { Authorization: `Bearer ${portalToken}` } : {},
        });
      } catch (_) {}
    }
    portalToken = "";
    portalUser = null;
    writePortalToken("");
    renderProgress();
    refreshPortalSocialPanels();
    setFeedback("Вы вышли из аккаунта DarkVault; локальная копия сохранена.", "muted");
  });

  elSyncBtn?.addEventListener("click", async () => {
    if (guestMode || !hasRemoteAccount()) {
      setFeedback("В гостевом режиме синхронизация отключена. Зарегистрируйтесь или войдите в аккаунт.", "err");
      return;
    }
    try {
      setFeedback("Синхронизация прогресса...", "muted");
      if (portalUser && portalToken) {
        const mergedSrv = await syncWithPortalServer(currentProgress, true);
        if (mergedSrv) {
          currentProgress = saveLocalAccountProgress(mergedSrv);
        }
      }
      if (currentUser) {
        currentProgress = saveLocalAccountProgress(
          await syncLocalWithCloudProgress(currentUser.uid, currentProgress)
        );
      }
      renderProgress();
      setFeedback("Прогресс успешно синхронизирован.", "ok");
    } catch (err) {
      setFeedback(err instanceof Error ? err.message : "Не удалось синхронизировать прогресс.", "err");
    }
  });

  elOpenAuthBtn?.addEventListener("click", () => {
    openAuthModal(guestMode ? "register" : "login");
  });

  elBindGuestBtn?.addEventListener("click", () => {
    if (elRegMergeGuest) elRegMergeGuest.checked = true;
    openAuthModal("register", "Создайте аккаунт, чтобы сохранить и синхронизировать гостевой прогресс.");
  });

  elGuestModeBtn?.addEventListener("click", () => {
    activateGuestMode();
  });

  elGuestEnterBtn?.addEventListener("click", () => {
    activateGuestMode();
  });

  elTabReg?.addEventListener("click", () => switchAuthTab("register"));
  elTabLogin?.addEventListener("click", () => switchAuthTab("login"));
  elTabGuest?.addEventListener("click", () => switchAuthTab("guest"));

  elCloseAuthModal?.addEventListener("click", closeAuthModal);
  elCancelAuthModal?.addEventListener("click", closeAuthModal);
  elAuthModal?.addEventListener("click", (e) => {
    if (e.target === elAuthModal) closeAuthModal();
  });
  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && elAuthModal?.classList.contains("open")) {
      closeAuthModal();
    }
  });

  elPanelReg?.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearFormErrors();

    const username = (elRegUser?.value || "").trim();
    const email = (elRegEmail?.value || "").trim().toLowerCase();
    const password = elRegPass?.value || "";
    const confirm = elRegConfirm?.value || "";

    let hasErr = false;
    if (!PORTAL_USERNAME_RE.test(username)) {
      if (elRegUserErr) elRegUserErr.textContent = "Логин: 3–24 символа (буквы, цифры, _, ., -).";
      hasErr = true;
    }
    if (email.length > 120 || !PORTAL_EMAIL_RE.test(email)) {
      if (elRegEmailErr) elRegEmailErr.textContent = "Укажите корректный email.";
      hasErr = true;
    }
    if (password.length < 6 || password.length > 128) {
      if (elRegPassErr) elRegPassErr.textContent = "Пароль должен содержать минимум 6 символов.";
      hasErr = true;
    }
    if (password !== confirm) {
      if (elRegConfirmErr) elRegConfirmErr.textContent = "Пароли не совпадают.";
      hasErr = true;
    }
    if (hasErr) {
      setModalStatus("Проверьте заполнение полей регистрации.", "err");
      return;
    }

    if (elRegSubmitBtn) elRegSubmitBtn.disabled = true;
    setModalStatus("Создаём учётную запись...", "muted");
    try {
      const mergeGuest = Boolean(elRegMergeGuest?.checked);
      const res = await fetch("/api/auth/register", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          username,
          email,
          password,
          confirmPassword: confirm,
          accountTag: currentProgress.accountTag === "GUEST" ? "DV-01" : currentProgress.accountTag,
          emblem: currentProgress.emblem,
          guestProgress: mergeGuest ? currentProgress : undefined,
        }),
      });
      const { okJson, data } = await readJsonSafe(res);
      if (!res.ok || !okJson || !data?.ok) {
        const msg =
          data?.error ||
          (res.ok && !okJson
            ? "Сервер вернул некорректный ответ. Убедитесь, что портал запущен с backend API."
            : `Ошибка регистрации (HTTP ${res.status}).`);
        if (data?.field === "username" && elRegUserErr) elRegUserErr.textContent = msg;
        if (data?.field === "email" && elRegEmailErr) elRegEmailErr.textContent = msg;
        if (data?.field === "password" && elRegPassErr) elRegPassErr.textContent = msg;
        if ((data?.field === "confirmPassword" || data?.field === "confirm") && elRegConfirmErr) {
          elRegConfirmErr.textContent = msg;
        }
        setModalStatus(msg, "err");
        return;
      }
      guestMode = setGuestModeEnabled(false);
      portalUser = data.user;
      portalToken = data.token;
      writePortalToken(portalToken);
      if (data.progress) {
        currentProgress = saveLocalAccountProgress(
          normalizePlayerProgress(data.progress, portalUser?.uid || "local_player")
        );
      }
      if (elRegPass) elRegPass.value = "";
      if (elRegConfirm) elRegConfirm.value = "";
      closeAuthModal();
      renderProgress();
      refreshPortalSocialPanels();
      document.getElementById("tab-btn-account")?.click();
      setFeedback(`Аккаунт @${portalUser?.username} создан и синхронизирован.`, "ok");
    } catch (_) {
      setModalStatus("Сервер регистрации сейчас недоступен. Вы можете продолжить в гостевом режиме.", "err");
    } finally {
      if (elRegSubmitBtn) elRegSubmitBtn.disabled = false;
    }
  });

  elPanelLogin?.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearFormErrors();

    const login = (elLoginIdent?.value || "").trim();
    const password = elLoginPass?.value || "";

    let hasErr = false;
    if (!login) {
      if (elLoginIdentErr) elLoginIdentErr.textContent = "Введите логин или email.";
      hasErr = true;
    }
    if (!password) {
      if (elLoginPassErr) elLoginPassErr.textContent = "Введите пароль.";
      hasErr = true;
    }
    if (hasErr) {
      setModalStatus("Заполните логин и пароль.", "err");
      return;
    }

    if (elLoginSubmitBtn) elLoginSubmitBtn.disabled = true;
    setModalStatus("Проверяем данные входа...", "muted");
    try {
      const mergeGuest = Boolean(elLoginMergeGuest?.checked);
      const res = await fetch("/api/auth/login", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          login,
          password,
          mergeGuest,
          guestProgress: mergeGuest ? currentProgress : undefined,
        }),
      });
      const { okJson, data } = await readJsonSafe(res);
      if (!res.ok || !okJson || !data?.ok) {
        const msg =
          data?.error ||
          (res.ok && !okJson
            ? "Сервер вернул некорректный ответ. Убедитесь, что портал запущен с backend API."
            : res.status === 401
            ? "Неверный логин/почта или пароль."
            : `Не удалось выполнить вход (HTTP ${res.status}).`);
        if (data?.field === "login" && elLoginIdentErr) elLoginIdentErr.textContent = msg;
        if (data?.field === "password" && elLoginPassErr) elLoginPassErr.textContent = msg;
        setModalStatus(msg, "err");
        return;
      }
      guestMode = setGuestModeEnabled(false);
      portalUser = data.user;
      portalToken = data.token;
      writePortalToken(portalToken);
      if (data.progress) {
        currentProgress = saveLocalAccountProgress(
          mergeGuest
            ? mergeProgressSnapshots(currentProgress, data.progress, portalUser?.uid || "local_player")
            : normalizePlayerProgress(data.progress, portalUser?.uid || "local_player")
        );
      }
      if (elLoginPass) elLoginPass.value = "";
      closeAuthModal();
      renderProgress();
      refreshPortalSocialPanels();
      document.getElementById("tab-btn-account")?.click();
      setFeedback(`Вы вошли как @${portalUser?.username}. Прогресс синхронизирован.`, "ok");
    } catch (_) {
      setModalStatus("Не удалось подключиться к серверу входа.", "err");
    } finally {
      if (elLoginSubmitBtn) elLoginSubmitBtn.disabled = false;
    }
  });

  if (elHeaderBtn) {
    elHeaderBtn.addEventListener("click", () => {
      document.getElementById("tab-btn-account")?.click();
      document.getElementById("panel-account")?.scrollIntoView({ behavior: "smooth", block: "start" });
      if (!hasRemoteAccount()) {
        openAuthModal(guestMode ? "register" : "login");
      }
    });
  }

  subscribeAuthState(async (user) => {
    currentUser = user ? { uid: user.uid, displayName: user.displayName, email: user.email } : null;
    if (user && !guestMode) {
      try {
        const cloud = await loadCloudPlayerProgress(user.uid);
        if (cloud) {
          currentProgress = saveLocalAccountProgress(
            await syncLocalWithCloudProgress(user.uid, currentProgress)
          );
        } else {
          const initial = normalizePlayerProgress(
            {
              ...currentProgress,
              accountName:
                currentProgress.accountName === "Скиталец" && user.displayName
                  ? user.displayName.slice(0, 20)
                  : currentProgress.accountName,
            },
            user.uid
          );
          currentProgress = saveLocalAccountProgress(
            await saveCloudPlayerProgress(user.uid, initial)
          );
        }
        setFeedback("Облачный аккаунт подключён и синхронизирован.", "ok");
      } catch (_) {
        setFeedback("Вы вошли в аккаунт; данные хранятся локально до подключения к сети.", "muted");
      }
    }
    renderProgress();
  });

  const restorePortalSession = async () => {
    if (guestMode) return;
    try {
      const headers: Record<string, string> = {};
      if (portalToken) headers.Authorization = `Bearer ${portalToken}`;
      const res = await fetch("/api/auth/me", { headers, credentials: "same-origin" });
      if (res.status === 401 || res.status === 403) {
        portalToken = "";
        portalUser = null;
        writePortalToken("");
        renderProgress();
        return;
      }
      if (!res.ok) return;
      const { okJson, data } = await readJsonSafe(res);
      if (okJson && data?.ok && data.user) {
        portalUser = data.user;
        if (data.progress) {
          currentProgress = saveLocalAccountProgress(
            mergeProgressSnapshots(currentProgress, data.progress, portalUser?.uid || "local_player")
          );
        }
        renderProgress();
        refreshPortalSocialPanels();
      }
    } catch (_) {}
  };

  const refreshSystemReadiness = async () => {
    try {
      const res = await fetch("/api/bots/meta");
      if (res.ok) lastBotMeta = await res.json();
    } catch (_) {}
    renderReadinessGrid();
  };

  // Wire Friends, Leaderboards & Account-Linked Support Events
  elFriendsRefreshBtn?.addEventListener("click", () => refreshFriendsAndProfiles());
  elProfileSearchBtn?.addEventListener("click", () => refreshFriendsAndProfiles());
  elProfileSearchInput?.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      refreshFriendsAndProfiles();
    }
  });
  elFriendAddBtn?.addEventListener("click", () => {
    sendFriendRequestTo(elFriendTargetInput?.value || "");
  });

  elLbScopeGlobal?.addEventListener("click", () => {
    lbScope = "global";
    syncSocialSectionLocks();
    refreshLeaderboard();
  });
  elLbScopeFriends?.addEventListener("click", () => {
    if (!isPortalAuthed()) return;
    lbScope = "friends";
    syncSocialSectionLocks();
    refreshLeaderboard();
  });
  elLbModeSelect?.addEventListener("change", () => refreshLeaderboard());
  elLbSortSelect?.addEventListener("change", () => refreshLeaderboard());
  elLbRefreshBtn?.addEventListener("click", () => refreshLeaderboard());

  elSupportRefreshBtn?.addEventListener("click", () => refreshSupportTickets());
  elSupportAdminStatusFilter?.addEventListener("change", () => refreshSupportTickets());
  elSupportSubmitBtn?.addEventListener("click", async () => {
    if (!isPortalAuthed()) {
      setSupportStatus("Для создания тикета требуется вход в аккаунт.", "err");
      return;
    }
    const category = elSupportCategory?.value || "bug";
    const subject = (elSupportSubject?.value || "").trim() || "Обращение в поддержку DarkVault";
    const message = (elSupportMessage?.value || "").trim();
    const crashLog = (elSupportCrashlog?.value || "").trim();
    if (message.length < 5) {
      setSupportStatus("Опишите проблему (минимум 5 символов).", "err");
      return;
    }
    elSupportSubmitBtn.disabled = true;
    setSupportStatus("Отправляем тикет...", "muted");
    try {
      const res = await fetch("/api/support", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${portalToken}`,
        },
        body: JSON.stringify({
          platform: "web",
          category,
          subject,
          message,
          crashLog,
        }),
      });
      const data = await res.json();
      if (!res.ok || !data?.ok) {
        setSupportStatus(data?.error || "Не удалось создать тикет.", "err");
        return;
      }
      if (elSupportMessage) elSupportMessage.value = "";
      if (elSupportCrashlog) elSupportCrashlog.value = "";
      selectedTicketId = data.ticket?.id || "";
      setSupportStatus(`Тикет создан: ${selectedTicketId}`, "ok");
      await refreshSupportTickets();
    } catch (_) {
      setSupportStatus("Ошибка соединения с сервером.", "err");
    } finally {
      elSupportSubmitBtn.disabled = !isPortalAuthed();
    }
  });

  elSupportReplyBtn?.addEventListener("click", async () => {
    if (!isPortalAuthed() || !selectedTicketId) return;
    const text = (elSupportReplyInput?.value || "").trim();
    if (!text) return;
    try {
      const res = await fetch(`/api/support/${encodeURIComponent(selectedTicketId)}/reply`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${portalToken}`,
        },
        body: JSON.stringify({
          message: text,
          asAdmin: Boolean(portalUser?.isAdmin),
        }),
      });
      const data = await res.json();
      if (res.ok && data?.ok) {
        if (elSupportReplyInput) elSupportReplyInput.value = "";
        setSupportStatus("Сообщение отправлено.", "ok");
        await refreshSupportTickets();
      } else {
        setSupportStatus(data?.error || "Не удалось отправить ответ.", "err");
      }
    } catch (_) {
      setSupportStatus("Сервер недоступен.", "err");
    }
  });

  elSupportCloseBtn?.addEventListener("click", async () => {
    if (selectedTicketId) {
      await updateTicketStatus(selectedTicketId, "closed");
    }
  });

  renderProgress();
  restorePortalSession().finally(() => refreshPortalSocialPanels());
  testFirebaseConnection()
    .then((probe) => {
      cloudConnected = probe.ok;
      refreshSystemReadiness();
    })
    .catch(() => refreshSystemReadiness());
}

initAccountPortal();
