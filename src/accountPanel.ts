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
        label: "Telegram / VK боты",
        value:
          caps.telegram === "live" || caps.vk === "live"
            ? `Подключено (${[caps.telegram === "live" ? "TG" : null, caps.vk === "live" ? "VK" : null].filter(Boolean).join(" · ")})`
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
  };

  const syncWithPortalServer = async (progressSnapshot: Record<string, unknown>, mergeRemote = true) => {
    if (!portalToken || guestMode) return null;
    const res = await fetch("/api/auth/progress", {
      method: "PUT",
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
    const data = await res.json();
    if (!res.ok || !data?.ok) {
      throw new Error(data?.error || "Не удалось синхронизировать с сервером.");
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
    try {
      setFeedback("Открываем окно входа Google...", "muted");
      await signInWithGoogleAccount();
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      if (msg.includes("popup-closed")) {
        setFeedback("Вход отменён пользователем.", "muted");
      } else {
        setFeedback("Не удалось выполнить вход (используется локальный профиль).", "err");
      }
    }
  });

  elAuthModalGoogleBtn?.addEventListener("click", async () => {
    try {
      setModalStatus("Открываем окно входа Google...", "muted");
      guestMode = setGuestModeEnabled(false);
      await signInWithGoogleAccount();
      closeAuthModal();
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      if (msg.includes("popup-closed")) {
        setModalStatus("Вход через Google отменён.", "muted");
      } else {
        setModalStatus("Google-вход недоступен. Используйте регистрацию или гостевой режим.", "err");
      }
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
          headers: { Authorization: `Bearer ${portalToken}` },
        });
      } catch (_) {}
    }
    portalToken = "";
    portalUser = null;
    writePortalToken("");
    renderProgress();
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
    openAuthModal(guestMode ? "register" : "register");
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
    if (!/^[a-zA-Z0-9_.\-а-яА-ЯёЁ]{3,24}$/.test(username)) {
      if (elRegUserErr) elRegUserErr.textContent = "Логин: 3–24 символа (буквы, цифры, _, ., -).";
      hasErr = true;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email)) {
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
      const data = await res.json();
      if (!res.ok || !data?.ok) {
        const msg = data?.error || "Ошибка регистрации.";
        if (data?.field === "username" && elRegUserErr) elRegUserErr.textContent = msg;
        if (data?.field === "email" && elRegEmailErr) elRegEmailErr.textContent = msg;
        if (data?.field === "password" && elRegPassErr) elRegPassErr.textContent = msg;
        if (data?.field === "confirmPassword" && elRegConfirmErr) elRegConfirmErr.textContent = msg;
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
    if (login.length < 3) {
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
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          login,
          password,
          mergeGuest,
          guestProgress: mergeGuest ? currentProgress : undefined,
        }),
      });
      const data = await res.json();
      if (!res.ok || !data?.ok) {
        const msg = data?.error || "Неверный логин или пароль.";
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
    if (!portalToken || guestMode) return;
    try {
      const res = await fetch("/api/auth/me", {
        headers: { Authorization: `Bearer ${portalToken}` },
      });
      if (!res.ok) {
        portalToken = "";
        portalUser = null;
        writePortalToken("");
        renderProgress();
        return;
      }
      const data = await res.json();
      if (data?.ok && data.user) {
        portalUser = data.user;
        if (data.progress) {
          currentProgress = saveLocalAccountProgress(
            mergeProgressSnapshots(currentProgress, data.progress, portalUser?.uid || "local_player")
          );
        }
        renderProgress();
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

  renderProgress();
  restorePortalSession();
  testFirebaseConnection()
    .then((probe) => {
      cloudConnected = probe.ok;
      refreshSystemReadiness();
    })
    .catch(() => refreshSystemReadiness());
}

initAccountPortal();
