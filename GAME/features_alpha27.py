"""DARKVAULT Alpha 2.7 signature gameplay systems:
1. RoomMutationSystem ("Почерк Бездны") — rare deterministic combat room mutations.
2. GhostRecorder / GhostPlayer — honest-run translucent monochrome ghost replay (test/cheat runs excluded).
3. BuildShareCodec (DVB1-...) — compact checksummed share codes for hero/mode/seed/artifacts/oaths/mods.
4. draw_oath_diary_card — compact Pause menu Oath Diary card (violations & risks, zero clutter).
"""

import base64
import hashlib
import json
import math
import os
import random
import pygame

from oaths import OATH_REGISTRY
from settings import (
    PLAYABLE_BOTTOM,
    PLAYABLE_LEFT,
    PLAYABLE_RIGHT,
    PLAYABLE_TOP,
    SCREEN_HEIGHT,
    draw_aa_circle,
    draw_aa_ring,
    get_panel_surf,
    get_view_width,
    render_text_cached,
)


MUTATION_DEFS = {
    "echo_strikes": {
        "id": "echo_strikes",
        "title_ru": "Эхо-удары",
        "title_en": "Echo Strikes",
        "hint_ru": "Повторный импульс урона",
        "hint_en": "Delayed echo blast",
        "interval": 160.0,
    },
    "reverse_telegraph": {
        "id": "reverse_telegraph",
        "title_ru": "Обратный телеграф",
        "title_en": "Reverse Telegraph",
        "hint_ru": "Инверсия вспышек угроз",
        "hint_en": "Inverted flash telegraphs",
        "interval": 110.0,
    },
    "mirror_zones": {
        "id": "mirror_zones",
        "title_ru": "Зеркальные зоны",
        "title_en": "Mirror Zones",
        "hint_ru": "Отражённый урон по центру",
        "hint_en": "Mirrored floor hazards",
        "interval": 180.0,
    },
}


class RoomMutationSystem:
    """Rolls rare monochrome combat room mutations ("Почерк Бездны") with clear floor cues."""

    def __init__(self):
        self.active_by_coord = {}
        self.current_id = ""
        self.current_timer = 0.0
        self.pending_echoes = []
        self.roll_chance = 0.24

    def reset(self):
        self.active_by_coord.clear()
        self.current_id = ""
        self.current_timer = 0.0
        self.pending_echoes.clear()

    def set_forced(self, mutation_id, coord=(0, 0)):
        mid = str(mutation_id or "").strip().lower()
        if mid in ("off", "none", "clear", "0"):
            self.active_by_coord.pop(coord, None)
            self.current_id = ""
            self.pending_echoes.clear()
            return ""
        if mid not in MUTATION_DEFS:
            return None
        self.active_by_coord[coord] = mid
        self.current_id = mid
        self.current_timer = 0.0
        self.pending_echoes.clear()
        return mid

    def on_enter_room(self, room, coord, floor_level=1, seed_val=0):
        self.pending_echoes.clear()
        self.current_timer = 0.0
        if room is None or getattr(room, "room_type", "normal") not in ("normal", "curse", "sacrifice", "boss"):
            self.current_id = ""
            return ""
        if coord in self.active_by_coord:
            self.current_id = self.active_by_coord[coord]
            return self.current_id
        # Deterministic per-room roll so revisiting or sharing seeds feels consistent
        rng = random.Random(f"dv_mut:{seed_val}:{floor_level}:{coord[0]}:{coord[1]}")
        alive_foes = any(getattr(e, "alive", False) for e in getattr(room, "enemies", ())) or any(
            getattr(b, "alive", False) for b in getattr(room, "bosses", ())
        )
        if not alive_foes or coord == (0, 0):
            self.active_by_coord[coord] = ""
            self.current_id = ""
            return ""
        if rng.random() < self.roll_chance:
            mid = rng.choice(tuple(MUTATION_DEFS.keys()))
            self.active_by_coord[coord] = mid
            self.current_id = mid
            return mid
        self.active_by_coord[coord] = ""
        self.current_id = ""
        return ""

    def label(self, lang="ru"):
        spec = MUTATION_DEFS.get(self.current_id)
        if not spec:
            return ""
        return spec["title_en"] if lang == "en" else spec["title_ru"]

    def hint(self, lang="ru"):
        spec = MUTATION_DEFS.get(self.current_id)
        if not spec:
            return ""
        return spec["hint_en"] if lang == "en" else spec["hint_ru"]

    def update(self, room, player, dt=1.0):
        if not self.current_id or room is None or player is None:
            return
        alive_foes = [e for e in getattr(room, "enemies", ()) if getattr(e, "alive", False)] + [
            b for b in getattr(room, "bosses", ()) if getattr(b, "alive", False)
        ]
        if not alive_foes:
            self.pending_echoes.clear()
            return
        self.current_timer += dt

        if self.current_id == "echo_strikes":
            kept = []
            for ec in self.pending_echoes:
                ec["timer"] -= dt
                if ec["timer"] <= 0.0:
                    dmg = max(1.8, float(player.get_effective_damage()) * 0.65)
                    for foe in alive_foes:
                        if math.hypot(foe.x - ec["x"], foe.y - ec["y"]) <= ec["radius"] + float(getattr(foe, "radius", 14.0)):
                            try:
                                foe.take_damage(dmg, 0.0, 0.0, armor_pierce=0.25)
                            except TypeError:
                                foe.take_damage(dmg)
                else:
                    kept.append(ec)
            self.pending_echoes = kept
            if self.current_timer >= MUTATION_DEFS["echo_strikes"]["interval"]:
                self.current_timer = 0.0
                tgt = min(alive_foes, key=lambda f: (f.x - player.x) ** 2 + (f.y - player.y) ** 2)
                self.pending_echoes.append({"x": float(tgt.x), "y": float(tgt.y), "timer": 34.0, "radius": 44.0, "kind": "echo"})

        elif self.current_id == "mirror_zones":
            cx = (PLAYABLE_LEFT + PLAYABLE_RIGHT) * 0.5
            cy = (PLAYABLE_TOP + PLAYABLE_BOTTOM) * 0.5
            if self.current_timer >= MUTATION_DEFS["mirror_zones"]["interval"]:
                self.current_timer = 0.0
                mx = max(PLAYABLE_LEFT + 44, min(PLAYABLE_RIGHT - 44, cx + (cx - player.x)))
                my = max(PLAYABLE_TOP + 44, min(PLAYABLE_BOTTOM - 44, cy + (cy - player.y)))
                self.pending_echoes.append({"x": mx, "y": my, "timer": 48.0, "radius": 48.0, "kind": "mirror"})
            kept = []
            for mz in self.pending_echoes:
                mz["timer"] -= dt
                if mz["timer"] <= 0.0:
                    dmg = max(2.2, float(player.get_effective_damage()) * 0.85)
                    for foe in alive_foes:
                        if math.hypot(foe.x - mz["x"], foe.y - mz["y"]) <= mz["radius"] + float(getattr(foe, "radius", 14.0)):
                            try:
                                foe.take_damage(dmg, 0.0, 0.0, armor_pierce=0.30)
                            except TypeError:
                                foe.take_damage(dmg)
                else:
                    kept.append(mz)
            self.pending_echoes = kept

        elif self.current_id == "reverse_telegraph":
            if self.current_timer >= MUTATION_DEFS["reverse_telegraph"]["interval"]:
                self.current_timer = 0.0

    def draw_floor_cues(self, screen):
        if not self.current_id:
            return
        cx = (PLAYABLE_LEFT + PLAYABLE_RIGHT) // 2
        cy = (PLAYABLE_TOP + PLAYABLE_BOTTOM) // 2
        if self.current_id == "mirror_zones":
            pygame.draw.aaline(screen, (68, 68, 72), (cx, PLAYABLE_TOP + 12), (cx, PLAYABLE_BOTTOM - 12))
            pygame.draw.aaline(screen, (52, 52, 56), (PLAYABLE_LEFT + 12, cy), (PLAYABLE_RIGHT - 12, cy))
        elif self.current_id == "reverse_telegraph":
            phase = 0.5 + 0.5 * math.sin(self.current_timer * 0.14)
            lum = int(20 + 50 * phase)
            draw_aa_ring(screen, (lum, lum, lum), cx, cy, 92 + int(phase * 18), 1)
        for ec in self.pending_echoes:
            x, y = int(round(ec["x"])), int(round(ec["y"]))
            rad = int(round(ec["radius"]))
            max_t = 48.0 if ec["kind"] == "mirror" else 34.0
            ratio = max(0.0, min(1.0, 1.0 - ec["timer"] / max_t))
            inner = max(6, int(rad * ratio))
            col = (244, 244, 244) if ec["kind"] == "echo" else (210, 210, 214)
            draw_aa_ring(screen, col, x, y, rad, 1)
            draw_aa_ring(screen, (252, 252, 252), x, y, inner, 1)

    def draw_hud_badge(self, screen, font, lang="ru"):
        if not self.current_id:
            return
        vw = get_view_width()
        title = self.label(lang)
        hint = self.hint(lang)
        text = f"ПОЧЕРК БЕЗДНЫ: {title} · {hint}" if lang != "en" else f"ABYSS SIGN: {title} · {hint}"
        surf = render_text_cached(font, text, (236, 236, 238))
        bx = vw // 2 - surf.get_width() // 2 - 10
        by = 62
        bw = surf.get_width() + 20
        bh = surf.get_height() + 8
        bg = get_panel_surf(bw, bh, 6, 170, 10, 14)
        screen.blit(bg, (bx, by))
        screen.blit(surf, (bx + 10, by + 4))


class GhostRunSystem:
    """Records best honest run silhouette per mode and plays it back with toggle support."""

    def __init__(self, data_dir):
        self.data_dir = str(data_dir or ".")
        self.file_path = os.path.join(self.data_dir, "ghost_runs.json")
        self.enabled = True
        self.recording = []
        self.tick = 0
        self.sample_acc = 0.0
        self.current_mode = "classic"
        self.current_hero = "isaac"
        self.best_by_mode = self._load()
        self.playback_samples = []
        self.playback_meta = None
        self._ghost_surf = None

    def _load(self):
        try:
            if os.path.exists(self.file_path):
                with open(self.file_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict) and isinstance(data.get("by_mode"), dict):
                    return data["by_mode"]
        except Exception:
            pass
        return {}

    def _save(self):
        try:
            os.makedirs(self.data_dir, exist_ok=True)
            tmp = f"{self.file_path}.tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"version": 1, "by_mode": self.best_by_mode}, f, ensure_ascii=False)
            os.replace(tmp, self.file_path)
        except Exception:
            pass

    def toggle(self):
        self.enabled = not self.enabled
        return self.enabled

    def start_run(self, mode, hero_id="isaac"):
        self.current_mode = str(mode or "classic")
        self.current_hero = str(hero_id or "isaac")
        self.recording = []
        self.tick = 0
        self.sample_acc = 0.0
        best = self.best_by_mode.get(self.current_mode)
        if isinstance(best, dict) and isinstance(best.get("samples"), list):
            self.playback_samples = best["samples"]
            self.playback_meta = best
        else:
            self.playback_samples = []
            self.playback_meta = None

    def record_frame(self, player, dt=1.0, is_test_run=False, cheat_flags=None):
        if player is None:
            return
        self.tick += 1
        if is_test_run or (cheat_flags and len(cheat_flags) > 0):
            return
        self.sample_acc += max(0.1, float(dt))
        if self.sample_acc >= 8.0 and len(self.recording) < 600:
            self.sample_acc = 0.0
            self.recording.append([int(round(player.x)), int(round(player.y)), int(self.tick)])

    def finish_run(self, score, floor_level=1, won=False, is_test_run=False, cheat_flags=None):
        if is_test_run or (cheat_flags and len(cheat_flags) > 0):
            return None
        if len(self.recording) < 2:
            return None
        sc = max(0, int(score or 0))
        prev = self.best_by_mode.get(self.current_mode)
        if isinstance(prev, dict) and int(prev.get("score", 0)) > sc:
            return None
        entry = {
            "mode": self.current_mode,
            "hero": self.current_hero,
            "floor": max(1, int(floor_level or 1)),
            "score": sc,
            "won": bool(won),
            "samples": list(self.recording),
        }
        self.best_by_mode[self.current_mode] = entry
        self.playback_samples = entry["samples"]
        self.playback_meta = entry
        self._save()
        return entry

    def get_ghost_pos(self):
        if not self.enabled or len(self.playback_samples) < 2:
            return None
        t = self.tick
        samples = self.playback_samples
        if t <= samples[0][2]:
            return (samples[0][0], samples[0][1])
        if t >= samples[-1][2]:
            return None
        for i in range(len(samples) - 1):
            a = samples[i]
            b = samples[i + 1]
            if a[2] <= t <= b[2]:
                span = max(1, b[2] - a[2])
                u = (t - a[2]) / span
                return (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u)
        return None

    def draw_ghost(self, screen, font=None):
        pos = self.get_ghost_pos()
        if pos is None:
            return
        gx, gy = int(round(pos[0])), int(round(pos[1]))
        if self._ghost_surf is None:
            surf = pygame.Surface((40, 48), pygame.SRCALPHA)
            pygame.draw.ellipse(surf, (235, 235, 235, 58), (10, 22, 20, 20))
            pygame.draw.circle(surf, (245, 245, 245, 86), (20, 14), 8)
            pygame.draw.circle(surf, (255, 255, 255, 110), (20, 14), 8, 1)
            pygame.draw.line(surf, (240, 240, 240, 65), (14, 38), (26, 38), 1)
            self._ghost_surf = surf
        screen.blit(self._ghost_surf, (gx - 20, gy - 24))
        if font is not None:
            tag = render_text_cached(font, "GHOST", (195, 195, 200))
            screen.blit(tag, (gx - tag.get_width() // 2, gy - 36))


class BuildShareCodec:
    """Encodes/decodes short checksummed DVB1-... share codes for hero, mode, seed, artifacts, oaths, and mods."""

    PREFIX = "DVB1-"

    @staticmethod
    def encode(hero="isaac", mode="classic", seed="", artifacts=None, oaths=None, mods=None):
        payload = {
            "h": str(hero or "isaac")[:24],
            "m": str(mode or "classic")[:24],
            "s": str(seed or "")[:24],
            "a": [str(x)[:32] for x in list(artifacts or [])[:16]],
            "o": [str(x)[:24] for x in list(oaths or [])[:6]],
            "d": [str(x)[:40] for x in list(mods or [])[:12]],
        }
        raw = json.dumps(payload, separators=(",", ":"), sort_keys=True, ensure_ascii=False).encode("utf-8")
        digest = hashlib.sha256(raw).hexdigest()[:6].upper()
        b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
        return f"{BuildShareCodec.PREFIX}{b64}.{digest}"

    @staticmethod
    def decode(code_str):
        text = str(code_str or "").strip()
        if not text.startswith(BuildShareCodec.PREFIX):
            return (False, "Код должен начинаться с DVB1-")
        body = text[len(BuildShareCodec.PREFIX):]
        if "." not in body:
            return (False, "Неверный формат кода билда.")
        b64, sig = body.rsplit(".", 1)
        pad = "=" * ((4 - len(b64) % 4) % 4)
        try:
            raw = base64.urlsafe_b64decode(b64 + pad)
            expected = hashlib.sha256(raw).hexdigest()[:6].upper()
            if expected != sig.strip().upper():
                return (False, "Контрольная сумма кода билда не совпадает.")
            data = json.loads(raw.decode("utf-8"))
        except Exception:
            return (False, "Не удалось разобрать код билда.")
        if not isinstance(data, dict):
            return (False, "Повреждённые данные кода билда.")
        return (
            True,
            {
                "hero": str(data.get("h", "isaac"))[:24],
                "mode": str(data.get("m", "classic"))[:24],
                "seed": str(data.get("s", ""))[:24],
                "artifacts": [str(x)[:32] for x in (data.get("a") or [])[:16]],
                "oaths": [str(x)[:24] for x in (data.get("o") or [])[:6]],
                "mods": [str(x)[:40] for x in (data.get("d") or [])[:12]],
            },
        )


def draw_oath_diary_card(screen, ui, oath_manager, mutation_sys=None, ghost_sys=None, touch_active=False, lang="ru"):
    """Draws a compact monochrome 'Дневник Присяг' card beside the Pause panel without clutter."""
    if oath_manager is None:
        return
    vw = get_view_width()
    phone = ui._phone_mode(touch_active)
    pw, ph = (480, 548) if phone else (418, 474)
    pause_right = vw // 2 + pw // 2
    card_w = 270
    # Place neatly to the right of Pause panel when space allows, else skip overlay to avoid overlap
    if pause_right + 18 + card_w > vw - 10:
        return
    cx = pause_right + 18
    cy = SCREEN_HEIGHT // 2 - ph // 2
    active = sorted(getattr(oath_manager, "active_oaths", ()))
    broken = sorted(getattr(oath_manager, "broken_oaths", ()))
    cursed = sorted(getattr(oath_manager, "cursed_oaths", ()))
    punishers = int(getattr(oath_manager, "punishers_spawned", 0))

    lines = []
    for oid in active[:3]:
        sp = OATH_REGISTRY.get(oid, {})
        nm = sp.get("name_en" if lang == "en" else "name_ru", oid)
        rl = sp.get("rule_en" if lang == "en" else "rule_ru", "")
        lines.append(((240, 240, 242), f"• {nm}", rl[:34]))
    for oid in broken[:2]:
        sp = OATH_REGISTRY.get(oid, {})
        nm = sp.get("name_en" if lang == "en" else "name_ru", oid)
        mark = "ПРОКЛЯТИЕ" if oid in cursed else "НАРУШЕНА"
        lines.append(((170, 170, 178), f"× {nm}", mark))

    card_h = 118 + max(1, len(lines)) * 38 + (30 if mutation_sys and mutation_sys.current_id else 0)
    card_h = min(ph, max(168, card_h))
    screen.blit(get_panel_surf(card_w, card_h, 10, 232, 130, 10), (cx, cy))

    hdr = "ДНЕВНИК ПРИСЯГ" if lang != "en" else "OATH DIARY"
    screen.blit(render_text_cached(ui.font_med, hdr, (245, 245, 245)), (cx + 14, cy + 12))
    meta_txt = (
        f"Активно: {len(active)} · Нарушено: {len(broken)} · Карателей: {punishers}"
        if lang != "en"
        else f"Active: {len(active)} · Broken: {len(broken)} · Punishers: {punishers}"
    )
    screen.blit(render_text_cached(ui.font_small, meta_txt, (168, 168, 176)), (cx + 14, cy + 38))
    pygame.draw.line(screen, (62, 62, 68), (cx + 14, cy + 58), (cx + card_w - 14, cy + 58), 1)

    y_cur = cy + 68
    if not lines:
        empty_t = "Присяги не приняты." if lang != "en" else "No active oaths."
        screen.blit(render_text_cached(ui.font_small, empty_t, (140, 140, 148)), (cx + 14, y_cur + 4))
        y_cur += 32
    else:
        for col, t1, t2 in lines:
            screen.blit(render_text_cached(ui.font_small, t1, col), (cx + 14, y_cur))
            if t2:
                screen.blit(render_text_cached(ui.font_small, t2, (132, 132, 140)), (cx + 22, y_cur + 17))
            y_cur += 38

    if mutation_sys is not None and mutation_sys.current_id:
        mut_t = f"Почерк: {mutation_sys.label(lang)}" if lang != "en" else f"Sign: {mutation_sys.label(lang)}"
        screen.blit(render_text_cached(ui.font_small, mut_t, (220, 220, 226)), (cx + 14, y_cur + 2))
        y_cur += 24
    if ghost_sys is not None:
        gt = ("Призрак: ВКЛ" if ghost_sys.enabled else "Призрак: ВЫКЛ") if lang != "en" else ("Ghost: ON" if ghost_sys.enabled else "Ghost: OFF")
        screen.blit(render_text_cached(ui.font_small, gt, (160, 160, 168)), (cx + 14, min(cy + card_h - 24, y_cur + 4)))
