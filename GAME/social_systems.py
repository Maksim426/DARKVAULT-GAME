"""
DARKVAULT («Подземелье Тьмы») — интерактивные социальные системы:
- DialogueScene: сцены диалогов с НПС (живой портрет, выбор ответа, обмен, советы).
- ShopChatScene: магазин с каталогом, торгом (-20%) и чатом торговца.
- LanChatOverlay: сетевой чат для LAN-кооператива (клавиша T) с оффлайн-фоллбэком.
"""

from __future__ import annotations

import json
import math
import os
import random
import sys
import time
import pygame

from i18n import get_lang
from items import get_random_item
from npc_visuals import draw_humanoid_npc as draw_npc_visual, draw_npc_portrait
from settings import (
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
    _prune_cache,
    clamp,
    draw_aa_circle,
    draw_aa_ring,
    get_view_width,
    register_render_cache,
)
from sound import play_sound

_FONT_CACHE = register_render_cache({}, text_cache=True)
_DIM_OVERLAY_CACHE = register_render_cache({})
_DIALOGUE_JSON_CACHE = None


def _resolve_dialogue_json_path() -> str:
    base_dir = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    cand = os.path.join(base_dir, "npc_dialogues.json")
    if os.path.exists(cand):
        return cand
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "npc_dialogues.json")


def load_npc_dialogues(force_reload: bool = False) -> dict:
    global _DIALOGUE_JSON_CACHE
    if _DIALOGUE_JSON_CACHE is not None and not force_reload:
        return _DIALOGUE_JSON_CACHE
    path = _resolve_dialogue_json_path()
    data = {}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
        if isinstance(raw, dict) and isinstance(raw.get("npcs"), dict):
            data = raw["npcs"]
    except Exception:
        data = {}
    _DIALOGUE_JSON_CACHE = data
    return data


def _get_dim_overlay(view_w: int, alpha: int):
    key = (int(view_w), int(alpha))
    surf = _DIM_OVERLAY_CACHE.get(key)
    if surf is not None:
        return surf
    _prune_cache(_DIM_OVERLAY_CACHE, 8)
    surf = pygame.Surface((max(1, int(view_w)), SCREEN_HEIGHT), pygame.SRCALPHA)
    surf.fill((6, 6, 6, int(alpha)))
    if pygame.display.get_init() and pygame.display.get_surface() is not None:
        surf = surf.convert_alpha()
    _DIM_OVERLAY_CACHE[key] = surf
    return surf


def get_font(size: int, bold: bool = False):
    key = (max(10, int(size)), bool(bold))
    cached = _FONT_CACHE.get(key)
    if cached is not None:
        return cached
    _prune_cache(_FONT_CACHE, 48)
    try:
        from ui import _load_ui_font
        f = _load_ui_font(key[0], bold=key[1])
    except Exception:
        try:
            f = pygame.font.SysFont("dejavusans,liberationsans,arial,helvetica,sans-serif", key[0], bold=key[1])
        except Exception:
            f = pygame.font.Font(None, key[0])
    _FONT_CACHE[key] = f
    return f


def _is_ru() -> bool:
    try:
        return str(get_lang() or "ru").lower().startswith("ru")
    except Exception:
        return True


def _loc(ru: str, en: str) -> str:
    return ru if _is_ru() else en


def _wrap_text(font, text: str, max_w: int) -> list[str]:
    words = str(text or "").split()
    if not words:
        return [""]
    lines, cur = [], words[0]
    for w in words[1:]:
        cand = cur + " " + w
        if font.size(cand)[0] <= max_w:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def _sanitize_chat(text: str, max_len: int = 140) -> str:
    return "".join(ch for ch in str(text or "") if ch.isprintable() and ch not in ("\r", "\n", "\t")).strip()[:max_len]


EMOTION_META = {
    "neutral": {"ru": "СПОКОЕН", "en": "CALM", "border": 124, "bg": 22},
    "happy": {"ru": "БЛАГОСКЛОНЕН", "en": "PLEASED", "border": 228, "bg": 28},
    "grim": {"ru": "СУРОВ", "en": "GRIM", "border": 92, "bg": 16},
    "angry": {"ru": "ГНЕВ", "en": "WRATH", "border": 248, "bg": 14},
    "mystic": {"ru": "ТАИНСТВО", "en": "MYSTIC", "border": 196, "bg": 24},
    "alert": {"ru": "ТРЕВОГА", "en": "ALERT", "border": 240, "bg": 26},
}


NPC_DIALOGUE_DB = {
    "pale_wanderer": {
        "name": ("Бледный Странник", "Pale Wanderer"),
        "role": ("Хроникёр Подземелья", "Crypt Chronicler"),
        "greeting": ("Ты ещё держишься на ногах. Стены помнят каждого, кто доверился тишине.", "Still standing. These walls remember everyone who trusted the silence."),
        "lore": ("На глубоких ярусах рикошеты опасны не меньше врагов. Используй проломы и колонны как укрытие.", "On deeper floors ricochets are as lethal as foes. Use broken walls and pillars for cover."),
        "gift_hint": ("Поделиться припасом (3 монеты -> +1 сердце)", "Share supplies (3 coins -> +1 heart)"),
        "gift_cost": ("coins", 3),
        "gift_reward": ("heal", 2),
        "gift_reply": ("Возьми этот настой. Он согреет до следующего зала.", "Take this tonic. It will carry you onward."),
    },
    "silent_shadow": {
        "name": ("Безмолвная Тень", "Silent Shadow"),
        "role": ("Лазутчик Разлома", "Rift Stalker"),
        "greeting": ("...тише. Кто стреляет впустую, первым слышит эхо своей пули.", "...quiet. Those who waste fire meet their own echo first."),
        "lore": ("Призраки и Ткачи выдают точку телепорта ромбом на полу. Бей туда заранее.", "Phantoms and Weavers mark their blink spot with a floor diamond. Aim ahead."),
        "gift_hint": ("Сделка тени (1 ключ -> +1.0 урона в зале и 1 бомба)", "Shadow deal (1 key -> +1.0 room dmg & 1 bomb)"),
        "gift_cost": ("keys", 1),
        "gift_reward": ("shadow_pact", 1),
        "gift_reply": ("Ключ принят. Лезвие стало острее.", "Key accepted. Your edge grows sharper."),
    },
    "ancient_oracle": {
        "name": ("Древний Оракул", "Ancient Oracle"),
        "role": ("Провидец Пепла", "Ash Seer"),
        "greeting": ("Три фазы у каждой гибели. Кто видит телеграф — переживёт шторм.", "Every ruin has three phases. He who reads the telegraph survives."),
        "lore": ("В залах скрыты останки павших, сундуки и каменные лавки — осматривай их на [E].", "Halls hide fallen remains, chests, and stone benches — inspect them with [E]."),
        "gift_hint": ("Пророчество (4 монеты -> +1 сердце души)", "Prophecy (4 coins -> +1 soul heart)"),
        "gift_cost": ("coins", 4),
        "gift_reward": ("soul", 2),
        "gift_reply": ("Пепел расступается. Пусть этот щит бережёт тебя.", "The ash parts. May this ward guard you."),
    },
    "lore_monolith": {
        "name": ("Монолит Хроник", "Lore Monolith"),
        "role": ("Древняя Скрижаль", "Ancient Slab"),
        "greeting": ("Холодный камень вибрирует рунами Первого Хранилища.", "Cold stone hums with First Vault runes."),
        "lore": ("Кто читает ритм залов — переживает даже бездну.", "He who reads the rhythm of chambers endures even the abyss."),
        "gift_hint": ("Коснуться рун", "Touch runes"),
        "gift_cost": ("coins", 0),
        "gift_reward": ("charge", 1),
        "gift_reply": ("Камень откликнулся белым сиянием.", "The slab answers with white radiance."),
    },
    "coin_beggar": {
        "name": ("Монетный Нищий", "Coin Beggar"),
        "role": ("Собиратель меди", "Copper Scavenger"),
        "greeting": ("Звякни монеткой, путник! В обломках я нахожу полезные вещи.", "Spare a coin, traveler! I pull useful scraps from the rubble."),
        "lore": ("Ломай ящики и поломанные стены выстрелами — внутри часто звенят монеты и ключи.", "Break crates and cracked walls with shots — coins and keys hide inside."),
        "gift_hint": ("Подать 2 монеты (случайный припас)", "Give 2 coins (random supply)"),
        "gift_cost": ("coins", 2),
        "gift_reward": ("random_supply", 1),
        "gift_reply": ("Благодарю! Держи, что нашёл в проломе.", "Thank you! Take what I found in the breach."),
    },
    "devil_beggar": {
        "name": ("Тёмный Нищий", "Dark Beggar"),
        "role": ("Меняла крови", "Blood Broker"),
        "greeting": ("Кровь весит больше золота. Разменяешь полсердца на мощь?", "Blood weighs more than gold. Trade half a heart for power?"),
        "lore": ("Проклятые сундуки кусаются, но их добыча способна перевернуть бой.", "Cursed chests bite, yet their loot can turn a fight around."),
        "gift_hint": ("Кровавый обмен (0.5 сердца -> 5 монет и 1 ключ)", "Blood trade (0.5 heart -> 5 coins & 1 key)"),
        "gift_cost": ("hp", 1),
        "gift_reward": ("coins_key", 5),
        "gift_reply": ("Щедрая плата. Пользуйся с умом.", "A generous toll. Spend it wisely."),
    },
    "key_master": {
        "name": ("Мастер Ключей", "Key Master"),
        "role": ("Хранитель замков", "Locksmith"),
        "greeting": ("Запертый сундук — не преграда, а обещание.", "A locked chest is not a barrier, it is a promise."),
        "lore": ("Всегда держи один ключ про запас для запертых сундуков.", "Always keep a spare key for locked vault chests."),
        "gift_hint": ("Купить отмычку (4 монеты -> +1 ключ)", "Buy a lockpick (4 coins -> +1 key)"),
        "gift_cost": ("coins", 4),
        "gift_reward": ("key", 1),
        "gift_reply": ("Держи. Откроет любой засов на этом ярусе.", "Here. Fits any bolt on this floor."),
    },
    "bomb_bum": {
        "name": ("Подрывник", "Bomb Scavenger"),
        "role": ("Мастер пороха", "Powderwright"),
        "greeting": ("Видишь светлый камень с трещиной? Один заряд — и он твой!", "See a pale cracked stone? One charge and it's yours!"),
        "lore": ("Взрывы сносят поломанные стены и открывают тайные двери.", "Explosions clear broken walls and blast open secret doors."),
        "gift_hint": ("Выменять заряд (4 монеты -> +1 бомба)", "Trade for charge (4 coins -> +1 bomb)"),
        "gift_cost": ("coins", 4),
        "gift_reward": ("bomb", 1),
        "gift_reply": ("Только не урони на ногу!", "Just don't drop it on your boot!"),
    },
    "rotten_beggar": {
        "name": ("Собиратель Спор", "Spore Collector"),
        "role": ("Алхимик гнили", "Rot Alchemist"),
        "greeting": ("Даже из пепла и плесени можно сварить пользу.", "Even ash and mold yield something useful."),
        "lore": ("Бойся пузырников вблизи — перед залпом они сжимаются.", "Watch Boils up close — they compress before bursting."),
        "gift_hint": ("Обменять 3 монеты (случайный припас)", "Trade 3 coins (random supply)"),
        "gift_cost": ("coins", 3),
        "gift_reward": ("random_supply", 1),
        "gift_reply": ("Свежая склянка, почти не дымится.", "Fresh vial, barely smoking."),
    },
    "battery_bum": {
        "name": ("Сборщик Батарей", "Cell Tinker"),
        "role": ("Техник разряда", "Arc Technician"),
        "greeting": ("Искры бегают по стенам. Нужен заряд для артефакта?", "Sparks crawl along the stone. Need relic charge?"),
        "lore": ("Дуговые боеприпасы перебрасывают разряд в узких проходах.", "Arc cells jump to nearby foes in choke points."),
        "gift_hint": ("Зарядить активку (3 монеты -> полный заряд)", "Recharge active (3 coins -> full charge)"),
        "gift_cost": ("coins", 3),
        "gift_reward": ("charge", 1),
        "gift_reply": ("Готово! Катушка гудит как новая.", "Done! Coil hums like new."),
    },
    "relic_beggar": {
        "name": ("Искатель Реликвий", "Relic Seeker"),
        "role": ("Антиквар Склепа", "Vault Antiquarian"),
        "greeting": ("123 артефакта — и ни один не случаен.", "123 relics — and none are accidental."),
        "lore": ("Собирай артефакты с общими тегами ради синергий.", "Pair relics with matching tags for synergy bonuses."),
        "gift_hint": ("Испытать удачу (7 монет -> шанс артефакта)", "Try luck (7 coins -> relic chance)"),
        "gift_cost": ("coins", 7),
        "gift_reward": ("relic_gamble", 1),
        "gift_reply": ("Посмотрим, что сегодня отдаст Хранилище.", "Let us see what the Vault yields today."),
    },
    "blood_bank_keeper": {
        "name": ("Хранитель Крови", "Blood Bank Keeper"),
        "role": ("Лекарь Сделок", "Crimson Broker"),
        "greeting": ("Капля живой крови здесь дороже горсти меди.", "A drop of living blood is worth more than copper here."),
        "lore": ("Жертвенные залы и проклятые сундуки платят тем, кто умеет считать пульс.", "Sacrifice halls and cursed chests reward those who count their pulse."),
        "gift_hint": ("Сдать кровь (-0.5 HP -> +7 монет)", "Donate blood (-0.5 HP -> +7 coins)"),
        "gift_cost": ("hp", 1),
        "gift_reward": ("coins", 7),
        "gift_reply": ("Чистая сделка. Трать монеты с умом, пока сердце бьётся.", "Clean trade. Spend the coin wisely while your heart beats."),
    },
    "shopkeeper": {
        "name": ("Смотритель Лавки", "Shopkeeper"),
        "role": ("Купец Хранилища", "Vault Merchant"),
        "greeting": ("Прилавок открыт, путник.", "The counter is open, traveler."),
        "lore": ("Поторгуйся в витрине ради скидки -20%.", "Haggle inside the shop for 20% off."),
        "gift_hint": ("Открыть магазин", "Open shop"),
        "gift_cost": ("coins", 0),
        "gift_reward": ("coins", 0),
        "gift_reply": ("Смотри на прилавок.", "Browse the counter."),
    },
    "slot_machine": {
        "name": ("Автомат Удачи", "Slot Machine"),
        "role": ("Механизм Азарта", "Fortune Contraption"),
        "greeting": ("Три барабана ждут звонкую монету.", "Three reels await a brass coin."),
        "lore": ("Удача влияет на шанс редкого приза.", "Luck boosts rare prize odds."),
        "gift_hint": ("Крутить барабан", "Spin reels"),
        "gift_cost": ("coins", 1),
        "gift_reward": ("random_supply", 1),
        "gift_reply": ("Барабаны щёлкнули!", "The reels click into place!"),
    },
    "blood_donation": {
        "name": ("Алтарь Крови", "Blood Donation"),
        "role": ("Насос Жертв", "Crimson Pump"),
        "greeting": ("Медный насос гудит в тишине.", "A brass pump hums in silence."),
        "lore": ("Сдавай кровь лишь с запасом сердец.", "Donate only when your pulse can spare it."),
        "gift_hint": ("Сдать кровь", "Donate blood"),
        "gift_cost": ("hp", 1),
        "gift_reward": ("coins", 3),
        "gift_reply": ("Монеты звенят на полу.", "Coins clatter onto the floor."),
    },
    "fortune_teller": {
        "name": ("Прорицатель Судьбы", "Fortune Teller"),
        "role": ("Зеркальный Автоматон", "Mirror Automaton"),
        "greeting": ("Маятник читает твой следующий шаг.", "The pendulum reads your next step."),
        "lore": ("Открытые тайники меняют ход забега.", "Revealed secrets reshape a run."),
        "gift_hint": ("Узнать судьбу", "Read fortune"),
        "gift_cost": ("coins", 1),
        "gift_reward": ("soul", 1),
        "gift_reply": ("Знак судьбы явлен.", "An omen appears."),
    },
    "restock_machine": {
        "name": ("Машина Обновления", "Restock Machine"),
        "role": ("Сортировщик Товаров", "Stock Shuffler"),
        "greeting": ("Шестерни готовы сменить витрину.", "Gears stand ready to shuffle pedestals."),
        "lore": ("Обновляй слабые реликвии ради нужных тегов.", "Cycle weak relics for synergy tags."),
        "gift_hint": ("Обновить товары", "Restock goods"),
        "gift_cost": ("coins", 3),
        "gift_reward": ("random_supply", 1),
        "gift_reply": ("Товары обновлены.", "Pedestals refreshed."),
    },
    "crane_game": {
        "name": ("Кран Реликвий", "Crane Game"),
        "role": ("Железный Захват", "Iron Claw"),
        "greeting": ("Реликвия мерцает под стеклом.", "A relic gleams beneath the dome."),
        "lore": ("Три монеты за шанс выхватить артефакт.", "Three coins for a shot at the prize."),
        "gift_hint": ("Запустить клешню", "Drop the claw"),
        "gift_cost": ("coins", 3),
        "gift_reward": ("relic_gamble", 1),
        "gift_reply": ("Трос натянулся!", "The cable pulls taut!"),
    },
    "donation_box": {
        "name": ("Ящик Пожертвований", "Donation Box"),
        "role": ("Сейф Казначея", "Treasurer Vault"),
        "greeting": ("Чёрная сталь принимает звонкую медь.", "Blackened steel welcomes spare coins."),
        "lore": ("Каждая монета повышает твою Удачу.", "Every coin raises your Luck."),
        "gift_hint": ("Пожертвовать монету", "Donate coin"),
        "gift_cost": ("coins", 1),
        "gift_reward": ("random_supply", 1),
        "gift_reply": ("Вклад принят.", "Deposit accepted."),
    },
    "confessional": {
        "name": ("Исповедальня", "Confessional"),
        "role": ("Алтарь Искупления", "Altar of Atonement"),
        "greeting": ("Решётка исповедальни хранит любой обет.", "The lattice holds every whispered vow."),
        "lore": ("Здесь можно снять проклятие Нарушителя Присяги.", "Oathbreaker curses are cleansed here."),
        "gift_hint": ("Покаяться", "Confess"),
        "gift_cost": ("coins", 1),
        "gift_reward": ("heal", 1),
        "gift_reply": ("Тишина дарует покой.", "Silence grants peace."),
    },
    "computer_terminal": {
        "name": ("Архивный Терминал", "Archive Terminal"),
        "role": ("Синтезатор Потока", "Wave Console"),
        "greeting": ("Луч ЭЛТ-экрана пульсирует в такт Хранилищу.", "The CRT beam pulses with the Vault."),
        "lore": ("Переключай аудиотреки и сканируй артефакты.", "Cycle audio waves and scan artifacts."),
        "gift_hint": ("Переключить поток", "Toggle stream"),
        "gift_cost": ("coins", 0),
        "gift_reward": ("charge", 1),
        "gift_reply": ("Сигнал переключён.", "Signal switched."),
    },
}


class DialogueScene:
    def __init__(self):
        self.active = False
        self.npc_key = "pale_wanderer"
        self.target_obj = None
        self.node_id = "start"
        self.emotion = "neutral"
        self.voice_sound = "chat_ping"
        self.selected_idx = 0
        self.lines = []
        self.full_text = ""
        self.typed_chars = 0
        self._type_accum = 0.0
        self._last_blip_char = 0
        self.visible_choices = []
        self.options = []
        self.age = 0.0
        self.trade_done = False
        self.option_rects = []
        self.close_rect = pygame.Rect(0, 0, 0, 0)
        self.text_rect = pygame.Rect(0, 0, 0, 0)
        self._player_ref = None
        self._room_ref = None
        self._oath_manager = None
        self.floor_level = 1
        self.pending_oath_cutscene = None
        self.request_open_shop = None
        self.pending_oath_events = []

    def _get_npc_data(self, npc_key: str) -> dict:
        db = load_npc_dialogues()
        if npc_key in db:
            return db[npc_key]
        fb = NPC_DIALOGUE_DB.get(npc_key, NPC_DIALOGUE_DB["pale_wanderer"])
        return {
            "name": list(fb["name"]),
            "role": list(fb["role"]),
            "voice_sound": "chat_ping",
            "nodes": {
                "start": {
                    "emotion": "neutral",
                    "text_ru": fb["greeting"][0],
                    "text_en": fb["greeting"][1],
                    "choices": [
                        {"label_ru": fb["lore"][0][:36], "label_en": fb["lore"][1][:36], "next": "lore"},
                        {"label_ru": "Уйти [ESC]", "label_en": "Leave [ESC]", "next": "__close__"},
                    ],
                },
                "lore": {
                    "emotion": "mystic",
                    "text_ru": fb["lore"][0],
                    "text_en": fb["lore"][1],
                    "choices": [{"label_ru": "Уйти [ESC]", "label_en": "Leave [ESC]", "next": "__close__"}],
                },
            },
        }

    def open(self, npc_key: str, target_obj=None, floor_level: int = 1, player=None, oath_manager=None, room=None):
        db = load_npc_dialogues()
        if npc_key in db or npc_key in NPC_DIALOGUE_DB:
            self.npc_key = npc_key
        else:
            self.npc_key = "pale_wanderer"
        self.target_obj = target_obj
        self.floor_level = int(floor_level or 1)
        self._player_ref = player
        self._room_ref = room
        self._oath_manager = oath_manager
        self.active = True
        self.selected_idx = 0
        self.age = 0.0
        self.pending_oath_cutscene = None
        self.request_open_shop = None
        self.pending_oath_events = []
        self.trade_done = bool(getattr(target_obj, "_dlg_traded", False)) if target_obj is not None else False
        prof = self._get_npc_data(self.npc_key)
        self.voice_sound = str(prof.get("voice_sound", "chat_ping"))
        self._enter_node("start")
        play_sound("chat_ping", min_interval=0.1)

    def close(self):
        self.active = False
        self.target_obj = None
        self.option_rects = []

    def is_typing(self) -> bool:
        return self.typed_chars < len(self.full_text)

    def finish_typing(self):
        self.typed_chars = len(self.full_text)

    def _enter_node(self, node_id: str):
        prof = self._get_npc_data(self.npc_key)
        nodes = prof.get("nodes", {})
        if node_id not in nodes:
            node_id = "start"
        self.node_id = node_id
        node = nodes.get(node_id, {})
        self.emotion = str(node.get("emotion", "neutral"))
        if self.emotion not in EMOTION_META:
            self.emotion = "neutral"
        txt = _loc(str(node.get("text_ru", "")), str(node.get("text_en", "")))
        if node_id == "start" and self.floor_level >= 3 and self.npc_key in ("pale_wanderer", "silent_shadow", "ancient_oracle"):
            txt += " " + _loc(f"(Ярус {self.floor_level})", f"(Floor {self.floor_level})")
        self.full_text = txt
        self.lines = [txt]
        self.typed_chars = 0
        self._type_accum = 0.0
        self._last_blip_char = 0
        self.selected_idx = 0
        self._rebuild_options(self._player_ref, self._oath_manager)

    def _once_claimed_set(self, player) -> set:
        if player is not None:
            if not hasattr(player, "_dlg_once_keys"):
                player._dlg_once_keys = set()
            return player._dlg_once_keys
        if self.target_obj is not None:
            if not hasattr(self.target_obj, "_dlg_once_keys"):
                self.target_obj._dlg_once_keys = set()
            return self.target_obj._dlg_once_keys
        return set()

    def _check_requirement(self, req: dict | None, player, oath_manager=None) -> tuple[bool, bool, str]:
        """Returns (visible, enabled, lock_hint)."""
        if not req:
            return (True, True, "")
        ru = _is_ru()
        if "once_key" in req:
            if str(req["once_key"]) in self._once_claimed_set(player):
                return (False, False, "")
        if req.get("not_recruited"):
            comps = getattr(player, "companions", ()) if player is not None else ()
            if any(getattr(c, "alive", False) and c.npc_key == self.npc_key for c in comps):
                return (False, False, "")
        if "no_oath" in req:
            oid = str(req["no_oath"])
            if oath_manager is not None and (oid in getattr(oath_manager, "active_oaths", ()) or oid in getattr(oath_manager, "broken_oaths", ())):
                return (False, False, "")
        if req.get("has_curse"):
            if oath_manager is None or not oath_manager.has_curse():
                return (False, False, "")

        # Checks that keep choice visible with lock hint if unsatisfied
        if "any_items" in req:
            owned = set(getattr(player, "collected_ids", ())) if player is not None else set()
            if not any(it in owned for it in req["any_items"]):
                hint = str(req.get("label_ru" if ru else "label_en", "Нужен артефакт" if ru else "Requires artifact"))
                return (True, False, hint)
        if "min_items" in req:
            cnt = len(getattr(player, "collected_ids", ())) if player is not None else 0
            if cnt < int(req["min_items"]):
                hint = str(req.get("label_ru" if ru else "label_en", f"Нужно {req['min_items']} арт." if ru else f"Need {req['min_items']} relics"))
                return (True, False, hint)
        if "coins" in req:
            if player is None or int(getattr(player, "coins", 0)) < int(req["coins"]):
                return (True, False, f"{req['coins']} м." if ru else f"{req['coins']}c")
        if "keys" in req:
            if player is None or int(getattr(player, "keys", 0)) < int(req["keys"]):
                return (True, False, f"{req['keys']} кл." if ru else f"{req['keys']} key")
        if "bombs" in req:
            if player is None or int(getattr(player, "bombs", 0)) < int(req["bombs"]):
                return (True, False, f"{req['bombs']} бм." if ru else f"{req['bombs']} bomb")
        if "hp" in req:
            total_hp = int(getattr(player, "hp", 0) + getattr(player, "soul_hp", 0) + getattr(player, "black_hp", 0)) if player is not None else 0
            if total_hp < int(req["hp"]):
                return (True, False, "Мало HP" if ru else "Low HP")
        return (True, True, "")

    def _rebuild_options(self, player=None, oath_manager=None):
        prof = self._get_npc_data(self.npc_key)
        node = prof.get("nodes", {}).get(self.node_id, {})
        raw_choices = node.get("choices", [])
        self.visible_choices = []
        self.options = []
        for ch in raw_choices:
            vis, enabled, hint = self._check_requirement(ch.get("req"), player, oath_manager or self._oath_manager)
            if not vis:
                continue
            label = _loc(str(ch.get("label_ru", "")), str(ch.get("label_en", "")))
            item = dict(ch)
            item["_enabled"] = enabled
            item["_lock_hint"] = hint
            item["_label"] = label
            self.visible_choices.append(item)
            self.options.append((str(ch.get("next", "")), label))
        self.selected_idx = max(0, min(self.selected_idx, max(0, len(self.visible_choices) - 1)))

    def _deduct_cost(self, player, cost_pair, extra_coins=0) -> bool:
        if player is None:
            return False
        if not cost_pair:
            if extra_coins > 0:
                if player.coins < extra_coins:
                    return False
                player.coins -= extra_coins
                self.pending_oath_events.append("coins_update")
            return True
        ck, cv = cost_pair[0], int(cost_pair[1])
        if ck == "coins":
            need = cv + int(extra_coins)
            if player.coins < need:
                return False
            player.coins -= need
            self.pending_oath_events.append("coins_update")
            return True
        if ck == "keys":
            if player.keys < cv or player.coins < int(extra_coins):
                return False
            player.keys -= cv
            if extra_coins > 0:
                player.coins -= int(extra_coins)
                self.pending_oath_events.append("coins_update")
            return True
        if ck == "bombs":
            if player.bombs < cv or player.coins < int(extra_coins):
                return False
            player.bombs -= cv
            if extra_coins > 0:
                player.coins -= int(extra_coins)
                self.pending_oath_events.append("coins_update")
            return True
        if ck == "hp":
            tot = player.hp + player.soul_hp + player.black_hp
            if tot <= cv:
                return False
            rem = cv
            if player.hp > rem:
                player.hp -= rem
            else:
                if player.hp > 1:
                    used = player.hp - 1
                    player.hp = 1
                    rem -= used
                if player.soul_hp >= rem:
                    player.soul_hp -= rem
                else:
                    rem -= player.soul_hp
                    player.soul_hp = 0
                    player.black_hp = max(0, player.black_hp - rem)
            return True
        return True

    def _run_action(self, action: dict | None, player, room, oath_manager=None) -> bool:
        if not action:
            return True
        atype = str(action.get("type", ""))
        om = oath_manager or self._oath_manager

        if atype == "trade" and player is not None:
            if not self._deduct_cost(player, action.get("cost"), extra_coins=int(action.get("extra_coins", 0))):
                play_sound("hit")
                return False
            rk, rv = action.get("reward", ["coins", 0])
            rv = int(rv)
            if rk == "heal":
                if player.max_hp > 0:
                    before = player.hp
                    player.hp = min(player.max_hp, player.hp + rv)
                    if player.hp > before:
                        self.pending_oath_events.append("heal_red")
                else:
                    player.soul_hp += rv
            elif rk == "soul":
                player.soul_hp += rv
            elif rk == "key":
                player.keys += rv
            elif rk == "bomb":
                player.bombs += rv
            elif rk == "coins":
                player.coins += rv
            elif rk == "coins_key":
                player.coins += rv
                player.keys += 1
            elif rk == "shadow_pact":
                player.room_dmg_bonus = float(getattr(player, "room_dmg_bonus", 0.0)) + 1.0
                player.bombs += 1
            elif rk == "charge":
                if hasattr(player, "recharge_active"):
                    player.recharge_active(True)
            elif rk == "rotten_pack":
                from bullet import BlueFly
                for i in range(2):
                    if len(player.allies) < 12:
                        player.allies.append(BlueFly(player.x + (i - 0.5) * 20, player.y + 18, player.get_effective_damage() * 1.4))
                player.soul_hp += 1
            elif rk == "relic_gamble":
                if random.random() < 0.45:
                    it = get_random_item(getattr(player, "collected_ids", ()))
                    player.apply_item(it)
                else:
                    player.keys += 1
                    player.bombs += 1
                    player.soul_hp += 2
            else:
                roll = random.choice(["soul", "key", "bomb", "coins"])
                if roll == "key":
                    player.keys += 1
                elif roll == "bomb":
                    player.bombs += 1
                elif roll == "coins":
                    player.coins += 3
                else:
                    player.soul_hp += 2
            self.trade_done = True
            if self.target_obj is not None:
                self.target_obj._dlg_traded = True
            play_sound("haggle_ok")
            return True

        if atype == "recruit" and player is not None:
            if not self._deduct_cost(player, action.get("cost"), extra_coins=int(action.get("extra_coins", 0))):
                play_sound("hit")
                return False
            from companion_ai import recruit_npc_companion
            src = None if self.npc_key == "shopkeeper" else self.target_obj
            recruit_npc_companion(player, self.npc_key, room=room, source_obj=src)
            play_sound("haggle_ok")
            return True

        if atype == "pledge_oath" and player is not None:
            oid = str(action.get("oath_id", ""))
            if om is not None:
                ok, _ = om.pledge(oid, player, lang="en" if not _is_ru() else "ru")
                if ok:
                    self.pending_oath_cutscene = (oid, self.npc_key, self.target_obj)
                    return True
                return False
            self.pending_oath_cutscene = (oid, self.npc_key, self.target_obj)
            return True

        if atype == "oracle_reveal" and player is not None:
            if not self._deduct_cost(player, action.get("cost")):
                play_sound("hit")
                return False
            player.compass_reveal = True
            player.soul_hp += 1
            play_sound("haggle_ok")
            return True

        if atype == "monolith_awaken" and player is not None:
            self._once_claimed_set(player).add("monolith_awaken")
            if self.target_obj is not None and hasattr(self.target_obj, "interact"):
                self.target_obj.interact(player)
            else:
                player.lantern_fuel = min(1.5, float(getattr(player, "lantern_fuel", 1.0)) + 0.5)
                if hasattr(player, "add_charge"):
                    player.add_charge(1)
            play_sound("pickup")
            return True

        if atype == "grant_bundle" and player is not None:
            ok_key = action.get("once_key")
            if ok_key:
                self._once_claimed_set(player).add(str(ok_key))
            if action.get("soul"):
                player.soul_hp += int(action["soul"])
            if action.get("fuel"):
                player.lantern_fuel = min(1.6, float(getattr(player, "lantern_fuel", 1.0)) + float(action["fuel"]))
            if action.get("dmg"):
                player.damage = round(player.damage + float(action["dmg"]), 2)
            if action.get("compass"):
                player.compass_reveal = True
            if action.get("combo") and hasattr(player, "combo"):
                player.combo.set_value(max(player.combo.count, int(action["combo"])))
            if action.get("range"):
                player.range_px += float(action["range"])
            if action.get("charge") and hasattr(player, "add_charge"):
                player.add_charge(int(action["charge"]))
            play_sound("item")
            return True

        if atype == "machine_use" and player is not None:
            kind = str(action.get("kind", self.npc_key))
            is_free = bool(action.get("free", False))
            if self.target_obj is not None and hasattr(self.target_obj, "interact"):
                self.target_obj.cooldown = 0.0
                if is_free:
                    player.coins += 1
                res = self.target_obj.interact(player, room)
                if not res:
                    if is_free:
                        player.coins = max(0, player.coins - 1)
                    play_sound("hit")
                    return False
                if kind == "confessional":
                    self.pending_oath_events.append("heal_red")
                elif kind in ("slot_machine", "fortune_teller", "restock_machine", "crane_game", "donation_box"):
                    self.pending_oath_events.append("coins_update")
                play_sound("pickup")
                return True
            # Fallback if dialogue opened without live Machine instance (e.g. direct call)
            if not is_free and not self._deduct_cost(player, ["coins", 1]):
                return False
            player.luck += 0.2
            play_sound("pickup")
            return True

        if atype == "cleanse_curse" and player is not None:
            if not self._deduct_cost(player, action.get("cost")):
                play_sound("hit")
                return False
            if om is not None:
                om.cleanse_curses(player, lang="en" if not _is_ru() else "ru")
            return True

        if atype == "toggle_terminal_audio":
            if self.target_obj is not None and hasattr(self.target_obj, "cycle_track"):
                self.target_obj.cooldown = 0.0
                self.target_obj.cycle_track()
            play_sound("computer_beep")
            return True

        return True

    def _execute_option(self, idx: int, player, room, oath_manager=None):
        if not self.active or idx < 0 or idx >= len(self.visible_choices):
            return
        ch = self.visible_choices[idx]
        if not ch.get("_enabled", True):
            play_sound("hit", min_interval=0.12)
            return
        self._player_ref = player or self._player_ref
        self._room_ref = room or self._room_ref
        self._oath_manager = oath_manager or self._oath_manager
        ok = self._run_action(ch.get("action"), self._player_ref, self._room_ref, self._oath_manager)
        if not ok:
            self._rebuild_options(self._player_ref, self._oath_manager)
            return
        nxt = str(ch.get("next", "__close__"))
        if nxt == "__open_shop__":
            self.request_open_shop = self.target_obj
            self.close()
            return
        if nxt == "__close__" or not nxt:
            self.close()
            return
        self._enter_node(nxt)

    def handle_event(self, event, player, room, mouse_pos=None, oath_manager=None) -> bool:
        if not self.active:
            return False
        self._player_ref = player or self._player_ref
        self._room_ref = room or self._room_ref
        if oath_manager is not None:
            self._oath_manager = oath_manager

        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.close()
            elif event.key in (pygame.K_UP, pygame.K_w):
                self.selected_idx = (self.selected_idx - 1) % max(1, len(self.visible_choices))
            elif event.key in (pygame.K_DOWN, pygame.K_s):
                self.selected_idx = (self.selected_idx + 1) % max(1, len(self.visible_choices))
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE, pygame.K_e):
                if self.is_typing():
                    self.finish_typing()
                else:
                    self._execute_option(self.selected_idx, self._player_ref, self._room_ref, self._oath_manager)
            elif pygame.K_1 <= event.key <= pygame.K_6:
                i = event.key - pygame.K_1
                if i < len(self.visible_choices):
                    self.finish_typing()
                    self.selected_idx = i
                    self._execute_option(i, self._player_ref, self._room_ref, self._oath_manager)
            return True
        if event.type == pygame.MOUSEMOTION and mouse_pos is not None:
            for i, rc in enumerate(self.option_rects):
                if rc.collidepoint(mouse_pos):
                    self.selected_idx = i
                    break
            return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and mouse_pos is not None:
            if self.close_rect.collidepoint(mouse_pos):
                self.close()
                return True
            if self.text_rect.collidepoint(mouse_pos) and self.is_typing():
                self.finish_typing()
                return True
            for i, rc in enumerate(self.option_rects):
                if rc.collidepoint(mouse_pos):
                    self.finish_typing()
                    self.selected_idx = i
                    self._execute_option(i, self._player_ref, self._room_ref, self._oath_manager)
                    return True
            return True
        return False

    def update(self, dt: float = 1.0):
        if not self.active:
            return
        self.age += 0.06 * dt
        if self.typed_chars < len(self.full_text):
            self._type_accum += 0.92 * dt
            add = int(self._type_accum)
            if add > 0:
                self._type_accum -= add
                self.typed_chars = min(len(self.full_text), self.typed_chars + add)
                if self.typed_chars >= self._last_blip_char + 3:
                    ch = self.full_text[max(0, self.typed_chars - 1)]
                    if ch not in (" ", "\n", ".", ","):
                        self._last_blip_char = self.typed_chars
                        play_sound(self.voice_sound, min_interval=0.055)

    def _draw_emotion_overlay(self, screen, pbox: pygame.Rect, emo: str):
        # Subtle monochrome emotion halo + sigil icon in portrait corner
        cx, cy = pbox.right - 16, pbox.y + 16
        if emo == "happy":
            draw_aa_ring(screen, (238, 238, 238), cx, cy, 7, 1)
            pygame.draw.arc(screen, (242, 242, 242), (cx - 4, cy - 3, 8, 6), math.pi * 1.1, math.pi * 1.9, 1)
        elif emo == "angry":
            draw_aa_ring(screen, (246, 246, 246), cx, cy, 7, 1)
            pygame.draw.line(screen, (250, 250, 250), (cx - 4, cy - 3), (cx, cy), 2)
            pygame.draw.line(screen, (250, 250, 250), (cx + 4, cy - 3), (cx, cy), 2)
        elif emo == "grim":
            draw_aa_ring(screen, (148, 148, 148), cx, cy, 7, 1)
            pygame.draw.line(screen, (186, 186, 186), (cx - 4, cy + 1), (cx + 4, cy + 1), 1)
        elif emo == "mystic":
            r = int(6 + 2 * math.sin(self.age * 2.4))
            draw_aa_ring(screen, (226, 226, 226), cx, cy, r, 1)
            draw_aa_circle(screen, (246, 246, 246), cx, cy, 2.0)
        elif emo == "alert":
            pygame.draw.line(screen, (250, 250, 250), (cx, cy - 5), (cx, cy + 1), 2)
            draw_aa_circle(screen, (250, 250, 250), cx, cy + 4, 1.4)

    def draw(self, screen):
        if not self.active:
            return
        vw = get_view_width()
        screen.blit(_get_dim_overlay(vw, 158), (0, 0))
        n_opts = max(2, len(self.visible_choices))
        bw = 786
        bh = 204 + n_opts * 29 + 14
        bx, by = (vw - bw) // 2, max(28, SCREEN_HEIGHT - bh - 34)
        box = pygame.Rect(bx, by, bw, bh)
        pygame.draw.rect(screen, (13, 13, 14), box, border_radius=8)
        pygame.draw.rect(screen, (230, 230, 230), box, 2, border_radius=8)

        em = EMOTION_META.get(self.emotion, EMOTION_META["neutral"])
        pbox = pygame.Rect(bx + 20, by + 20, 140, 166)
        pygame.draw.rect(screen, (em["bg"], em["bg"], em["bg"]), pbox, border_radius=6)
        pygame.draw.rect(screen, (em["border"], em["border"], em["border"]), pbox, 1, border_radius=6)
        visual_key = self.npc_key
        if self.npc_key == "shopkeeper" and self.target_obj is not None and hasattr(self.target_obj, "variant"):
            visual_key = self.target_obj.variant
        draw_npc_portrait(screen, visual_key, pbox.centerx, pbox.centery, scale=1.0, age=self.age, emotion=self.emotion)
        self._draw_emotion_overlay(screen, pbox, self.emotion)

        # Tiny Hero portrait emblem on bottom-left corner of portrait box showing active protagonist
        if self._player_ref is not None:
            try:
                from cutscene import draw_hero_portrait
                hero_badge = pygame.Rect(pbox.x + 4, pbox.bottom - 38, 34, 34)
                pygame.draw.rect(screen, (14, 14, 16), hero_badge, border_radius=4)
                pygame.draw.rect(screen, (156, 156, 156), hero_badge, 1, border_radius=4)
                draw_hero_portrait(screen, getattr(self._player_ref, "hero_id", "isaac"), hero_badge.centerx, hero_badge.centery + 3, scale=0.45, age=self.age)
            except Exception:
                pass

        prof = self._get_npc_data(self.npc_key)
        nm_pair = prof.get("name", ["NPC", "NPC"])
        rl_pair = prof.get("role", ["", ""])
        ft, fs, fb, fo = get_font(20, bold=True), get_font(12, bold=True), get_font(15), get_font(14, bold=True)
        screen.blit(ft.render(_loc(nm_pair[0], nm_pair[1]).upper(), True, (248, 248, 248)), (pbox.right + 18, by + 18))

        emo_lbl = _loc(em["ru"], em["en"])
        role_line = f"{_loc(rl_pair[0], rl_pair[1])}  ·  [{emo_lbl}]"
        screen.blit(fs.render(role_line, True, (176, 176, 176)), (pbox.right + 18, by + 44))

        self.close_rect = pygame.Rect(box.right - 38, by + 14, 24, 24)
        pygame.draw.rect(screen, (36, 36, 36), self.close_rect, border_radius=4)
        pygame.draw.rect(screen, (176, 176, 176), self.close_rect, 1, border_radius=4)
        xs = fs.render("X", True, (242, 242, 242))
        screen.blit(xs, (self.close_rect.centerx - xs.get_width() // 2, self.close_rect.centery - xs.get_height() // 2))

        tx, ty, max_tw = pbox.right + 18, by + 68, box.right - pbox.right - 40
        self.text_rect = pygame.Rect(tx - 4, ty - 4, max_tw + 8, 114)
        shown_txt = self.full_text[: self.typed_chars]
        rows = _wrap_text(fb, shown_txt, max_tw)[:5]
        for ri, wl in enumerate(rows):
            caret = "_" if (ri == len(rows) - 1 and self.is_typing() and int(self.age * 4.0) % 2 == 0) else ""
            screen.blit(fb.render(wl + caret, True, (242, 242, 242)), (tx, ty + ri * 21))

        self.option_rects = []
        opt_y0 = by + 198
        for i, ch in enumerate(self.visible_choices):
            rc = pygame.Rect(bx + 20, opt_y0 + i * 29, bw - 40, 25)
            self.option_rects.append(rc)
            sel = i == self.selected_idx
            enabled = bool(ch.get("_enabled", True))
            bg_c = (48, 48, 48) if (sel and enabled) else ((26, 26, 26) if sel else (18, 18, 20))
            br_c = (248, 248, 248) if (sel and enabled) else ((136, 136, 136) if enabled else (62, 62, 62))
            tx_c = (254, 254, 254) if (sel and enabled) else ((208, 208, 208) if enabled else (112, 112, 112))
            pygame.draw.rect(screen, bg_c, rc, border_radius=4)
            pygame.draw.rect(screen, br_c, rc, 1, border_radius=4)
            lbl = ch.get("_label", "")
            screen.blit(fo.render(f"[{i + 1}] {lbl}", True, tx_c), (rc.x + 10, rc.y + 4))
            hint = ch.get("_lock_hint", "")
            if not enabled and hint:
                hs = fs.render(f"[{hint}]", True, (132, 132, 132))
                screen.blit(hs, (rc.right - hs.get_width() - 10, rc.y + 5))


SHOP_VARIANTS_TEXT = {
    "keeper_classic": {
        "name": ("Смотритель Лавки", "Vault Merchant"),
        "greet": ("Прилавок чист, цены честны. Выбирай с умом, путник.", "Clean ledger, fair toll. Choose wisely, wanderer."),
        "broke": ("Монет не хватает. Возвращайся, когда обыщешь зал.", "Short on coin. Check the rubble and come back."),
        "buy": ("Записано в гроссбух. Удачного спуска!", "Entered into the ledger. Safe descent!"),
        "haggle_ok": ("Ладно... за твою выдержку скину 20%.", "Very well... for your resolve, 20% off the counter."),
        "haggle_no": ("Книга не терпит торга. Цены остаются прежними.", "The ledger forbids further markdowns. Prices hold."),
        "tip": ("Храни один ключ для запертого сундука и не трать бомбы впустую.", "Save one key for locked chests and spend bombs deliberately."),
    },
    "keeper_greedy": {
        "name": ("Скупщик Пепла", "Ash Broker"),
        "greet": ("Звякни золотом! Редкие реликвии сами в руки не падают.", "Let coins clink! Rare relics never tumble in for free."),
        "broke": ("Пустые карманы — пустая витрина. Сперва добудь медь.", "Empty pockets buy empty shelves. Bring copper first."),
        "buy": ("Сделка закрыта! Приноси ещё монет со следующего яруса.", "Deal struck! Bring heavier coin from the floor below."),
        "haggle_ok": ("Чёрт с тобой... минус 20%, только не шуми у кассы.", "Curse your charm... 20% off, just move along."),
        "haggle_no": ("Ни гроша вниз! Это товар высшего пепла.", "Not a single brass chip off! Premium Vault stock."),
        "tip": ("Присяга Золотой Весы удваивает твой шанс разбогатеть в лавке.", "The Pact of the Gilded Scale cuts my shelf tolls in half."),
    },
    "keeper_silent": {
        "name": ("Безмолвный Аптекарь", "Silent Apothecary"),
        "greet": ("...повязки на глазах не мешают считать медь. Бери нужное.", "...blindfolds never dull a merchant's count. Take what aids you."),
        "broke": ("...недостаточно звона на чаше весов.", "...too light upon the scale."),
        "buy": ("...печать поставлена. Пусть этот дар продлит твой пульс.", "...seal set. May this ware steady your pulse."),
        "haggle_ok": ("...тихий кивок. Скидка двадцать процентов принята.", "...a quiet nod. Twenty percent spared."),
        "haggle_no": ("...весы застыли. Цена неизменна.", "...the balance will not tip."),
        "tip": ("Свежие перевязки спасают от карателей, если не связан обетом.", "Bandages save a run — unless your Oath forbids crimson aid."),
    },
    "keeper_twin": {
        "name": ("Двуликие Казначеи", "Twin Treasurers"),
        "greet": ("Один ведёт счёт, другой гасит тень. Что положить на стол?", "One keeps the tally, one trims the wick. What catches your eye?"),
        "broke": ("Мало монет для двоих смотрителей.", "Too few coins for two keepers."),
        "buy": ("Мы оба одобряем выбор!", "We both approve that choice!"),
        "haggle_ok": ("Один сказал «нет», другой уступил — итого минус 20%!", "One said no, the other yielded — twenty percent off!"),
        "haggle_no": ("В этот раз оба голоса против скидки.", "Both voices stand firm against a discount."),
        "tip": ("Осматривай стены лавки перед боссом — каждая реликвия меняет бой.", "Check every shelf before the warden; one relic turns a fight."),
    },
}


class ShopChatScene:
    def __init__(self):
        self.active = False
        self.variant = "keeper_classic"
        self.shopkeeper = None
        self.age = 0.0
        self.chat_log = []
        self.haggle_tried = False
        self.discount_mult = 1.0
        self.selected_idx = 0
        self.item_rects = []
        self.btn_rects = {}
        self.close_rect = pygame.Rect(0, 0, 0, 0)

    def open(self, shopkeeper, room):
        self.shopkeeper = shopkeeper
        v = getattr(shopkeeper, "variant", "keeper_classic")
        self.variant = v if v in SHOP_VARIANTS_TEXT else "keeper_classic"
        self.active = True
        self.age = 0.0
        self.selected_idx = 0
        self.haggle_tried = bool(getattr(room, "_shop_haggle_tried", False))
        self.discount_mult = float(getattr(room, "_shop_discount", 1.0))
        meta = SHOP_VARIANTS_TEXT[self.variant]
        self.chat_log = [(_loc(*meta["name"]), _loc(*meta["greet"]))]
        play_sound("chat_ping")

    def close(self):
        self.active = False
        self.shopkeeper = None

    def _get_stock(self, room, player):
        mult = self.discount_mult * (0.5 if getattr(player, "has_steam_sale", False) else 1.0)
        stock = []
        if room is not None:
            for ped in getattr(room, "pedestals", ()):
                if getattr(ped, "taken", False) or getattr(ped, "price", 0) <= 0:
                    continue
                it = ped.item
                nm = (it.get("name_ru") if _is_ru() else it.get("name")) or it.get("id", "Item")
                stock.append(("pedestal", ped, str(nm), max(1, int(round(ped.price * mult))), _loc("Артефакт", "Relic")))
            for pk in getattr(room, "pickups", ()):
                if not getattr(pk, "alive", True) or getattr(pk, "price", 0) <= 0:
                    continue
                stock.append(("pickup", pk, str(pk.kind).replace("_", " ").upper(), max(1, int(round(pk.price * mult))), _loc("Припас", "Supply")))
        stock.append(("service_heal", None, _loc("Перевязка (+1 сердце)", "Bandage (+1 heart)"), max(1, int(round(4 * mult))), _loc("Услуга", "Service")))
        stock.append(("service_key", None, _loc("Запасной ключ (+1)", "Spare Key (+1)"), max(1, int(round(5 * mult))), _loc("Услуга", "Service")))
        stock.append(("service_bomb", None, _loc("Пороховой заряд (+1)", "Powder Charge (+1)"), max(1, int(round(5 * mult))), _loc("Услуга", "Service")))
        return stock

    def _say(self, speaker: str, text: str):
        self.chat_log.append((speaker, text))
        if len(self.chat_log) > 8:
            self.chat_log = self.chat_log[-8:]

    def _try_buy(self, idx: int, player, room):
        stock = self._get_stock(room, player)
        if idx < 0 or idx >= len(stock):
            return
        meta = SHOP_VARIANTS_TEXT[self.variant]
        kn = _loc(*meta["name"])
        kind, obj, label, price, _ = stock[idx]
        if player.coins < price:
            self._say(_loc("Вы", "You"), _loc(f"Беру «{label}»...", f"Taking {label}..."))
            self._say(kn, _loc(*meta["broke"]))
            play_sound("hit")
            return
        if kind == "service_heal" and player.max_hp > 0 and player.hp >= player.max_hp:
            self._say(kn, _loc("Ты уже здоров!", "Already at full health!"))
            return
        player.coins -= price
        if kind == "pedestal" and obj is not None:
            player.apply_item(obj.item)
            obj.taken = True
        elif kind == "pickup" and obj is not None:
            pk = obj.kind
            if pk == "heart" and player.max_hp > 0:
                player.hp = min(player.max_hp, player.hp + 2)
            elif pk == "soul_heart":
                player.soul_hp += 2
            elif pk == "bomb":
                player.bombs += 1
            elif pk == "key":
                player.keys += 1
            elif pk == "nickel":
                player.coins += 5
            elif pk == "battery":
                for a_it in getattr(player, "active_items", ()):
                    if isinstance(a_it, dict):
                        a_it["charge"] = int(a_it.get("max_charge", 4))
            obj.alive = False
        elif kind == "service_heal":
            if player.max_hp > 0:
                player.hp = min(player.max_hp, player.hp + 2)
            else:
                player.soul_hp += 2
        elif kind == "service_key":
            player.keys += 1
        elif kind == "service_bomb":
            player.bombs += 1
        self._say(_loc("Вы", "You"), _loc(f"Покупаю «{label}» ({price}м).", f"Bought {label} ({price}c)."))
        self._say(kn, _loc(*meta["buy"]))
        play_sound("item")

    def _try_haggle(self, room):
        meta = SHOP_VARIANTS_TEXT[self.variant]
        kn = _loc(*meta["name"])
        if self.haggle_tried:
            self._say(kn, _loc("Мы уже обсудили цены.", "Prices are settled."))
            return
        self.haggle_tried = True
        if room is not None:
            room._shop_haggle_tried = True
        self._say(_loc("Вы", "You"), _loc("Уступишь постоянному путнику?", "How about a discount?"))
        if random.random() < 0.58:
            self.discount_mult = 0.80
            if room is not None:
                room._shop_discount = 0.80
            self._say(kn, _loc(*meta["haggle_ok"]))
            play_sound("haggle_ok")
        else:
            self._say(kn, _loc(*meta["haggle_no"]))
            play_sound("hit")

    def _ask_tip(self):
        meta = SHOP_VARIANTS_TEXT[self.variant]
        self._say(_loc("Вы", "You"), _loc("Что слышно на этом ярусе?", "Any tips for this floor?"))
        self._say(_loc(*meta["name"]), _loc(*meta["tip"]))
        play_sound("chat_ping")

    def handle_event(self, event, player, room, mouse_pos=None) -> bool:
        if not self.active:
            return False
        stock = self._get_stock(room, player)
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.close()
            elif event.key in (pygame.K_UP, pygame.K_w):
                self.selected_idx = (self.selected_idx - 1) % max(1, len(stock))
            elif event.key in (pygame.K_DOWN, pygame.K_s):
                self.selected_idx = (self.selected_idx + 1) % max(1, len(stock))
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_e):
                self._try_buy(self.selected_idx, player, room)
            elif event.key == pygame.K_h:
                self._try_haggle(room)
            elif event.key == pygame.K_q:
                self._ask_tip()
            return True
        if event.type == pygame.MOUSEMOTION and mouse_pos is not None:
            for i, rc in enumerate(self.item_rects):
                if rc.collidepoint(mouse_pos):
                    self.selected_idx = i
                    break
            return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and mouse_pos is not None:
            if self.close_rect.collidepoint(mouse_pos):
                self.close()
                return True
            for i, rc in enumerate(self.item_rects):
                if rc.collidepoint(mouse_pos):
                    self.selected_idx = i
                    self._try_buy(i, player, room)
                    return True
            for k, rc in self.btn_rects.items():
                if rc.collidepoint(mouse_pos):
                    if k == "haggle":
                        self._try_haggle(room)
                    elif k == "tip":
                        self._ask_tip()
                    elif k == "close":
                        self.close()
                    return True
            return True
        return False

    def update(self, dt: float = 1.0):
        if self.active:
            self.age += 0.06 * dt

    def draw(self, screen, player, room):
        if not self.active:
            return
        vw = get_view_width()
        screen.blit(_get_dim_overlay(vw, 162), (0, 0))
        w, h = 880, 438
        bx, by = (vw - w) // 2, (SCREEN_HEIGHT - h) // 2
        panel = pygame.Rect(bx, by, w, h)
        pygame.draw.rect(screen, (13, 13, 13), panel, border_radius=8)
        pygame.draw.rect(screen, (232, 232, 232), panel, 2, border_radius=8)
        fh, ft, fb = get_font(20, bold=True), get_font(14), get_font(14, bold=True)
        meta = SHOP_VARIANTS_TEXT[self.variant]
        disc = "  [-20%]" if self.discount_mult < 0.99 else ""
        screen.blit(fh.render(f"{_loc(*meta['name']).upper()}{disc}", True, (250, 250, 250)), (bx + 22, by + 16))
        cs = fb.render(_loc(f"МОНЕТЫ: {player.coins}", f"COINS: {player.coins}"), True, (236, 236, 236))
        screen.blit(cs, (panel.right - cs.get_width() - 56, by + 20))
        self.close_rect = pygame.Rect(panel.right - 38, by + 14, 24, 24)
        pygame.draw.rect(screen, (36, 36, 36), self.close_rect, border_radius=4)
        pygame.draw.rect(screen, (176, 176, 176), self.close_rect, 1, border_radius=4)
        xs = ft.render("X", True, (240, 240, 240))
        screen.blit(xs, (self.close_rect.centerx - xs.get_width() // 2, self.close_rect.centery - xs.get_height() // 2))

        left_r = pygame.Rect(bx + 20, by + 54, 430, h - 76)
        pygame.draw.rect(screen, (19, 19, 19), left_r, border_radius=6)
        pygame.draw.rect(screen, (72, 72, 72), left_r, 1, border_radius=6)
        screen.blit(fb.render(_loc("ТОВАРЫ И УСЛУГИ (Enter / клик)", "GOODS & SERVICES (Enter / click)"), True, (190, 190, 190)), (left_r.x + 12, left_r.y + 8))
        stock = self._get_stock(room, player)
        self.selected_idx = max(0, min(self.selected_idx, max(0, len(stock) - 1)))
        self.item_rects = []
        for i, (_, _, label, price, tag) in enumerate(stock[:9]):
            rc = pygame.Rect(left_r.x + 10, left_r.y + 34 + i * 35, left_r.w - 20, 30)
            self.item_rects.append(rc)
            sel, ok = i == self.selected_idx, player.coins >= price
            pygame.draw.rect(screen, (46, 46, 46) if sel else (26, 26, 26), rc, border_radius=4)
            pygame.draw.rect(screen, (246, 246, 246) if sel else (68, 68, 68), rc, 1, border_radius=4)
            screen.blit(fb.render(label[:28], True, (252, 252, 252) if ok else (126, 126, 126)), (rc.x + 10, rc.y + 6))
            pt = f"{price} м." if _is_ru() else f"{price}c"
            ps = fb.render(f"[{tag}] {pt}", True, (244, 244, 244) if ok else (112, 112, 112))
            screen.blit(ps, (rc.right - ps.get_width() - 10, rc.y + 6))

        right_r = pygame.Rect(left_r.right + 16, by + 54, w - left_r.w - 56, h - 76)
        pygame.draw.rect(screen, (19, 19, 19), right_r, border_radius=6)
        pygame.draw.rect(screen, (72, 72, 72), right_r, 1, border_radius=6)
        pbox = pygame.Rect(right_r.x + 12, right_r.y + 10, 92, 102)
        pygame.draw.rect(screen, (26, 26, 26), pbox, border_radius=5)
        pygame.draw.rect(screen, (118, 118, 118), pbox, 1, border_radius=5)
        draw_npc_visual(screen, self.variant, pbox.centerx, pbox.centery + 18, scale=1.55, age=self.age)
        screen.blit(fb.render(_loc("ЧАТ ТОРГОВЦА", "MERCHANT CHAT"), True, (226, 226, 226)), (pbox.right + 12, right_r.y + 16))
        screen.blit(ft.render(_loc("[H] Торг  [Q] Совет", "[H] Haggle  [Q] Advice"), True, (152, 152, 152)), (pbox.right + 12, right_r.y + 38))
        screen.blit(ft.render(_loc("[ESC] Выход", "[ESC] Exit"), True, (132, 132, 132)), (pbox.right + 12, right_r.y + 58))
        ca = pygame.Rect(right_r.x + 12, pbox.bottom + 12, right_r.w - 24, right_r.bottom - pbox.bottom - 64)
        pygame.draw.rect(screen, (12, 12, 12), ca, border_radius=4)
        pygame.draw.rect(screen, (54, 54, 54), ca, 1, border_radius=4)
        rows = [(spk, wl) for spk, msg in self.chat_log[-6:] for wl in _wrap_text(ft, f"{spk}: {msg}", ca.w - 14)][-9:]
        for ri, (spk, wl) in enumerate(rows):
            col = (192, 192, 192) if spk in ("Вы", "You") else (244, 244, 244)
            screen.blit(ft.render(wl, True, col), (ca.x + 8, ca.y + 6 + ri * 19))

        by_btn = right_r.bottom - 40
        bw_btn = (right_r.w - 36) // 3
        self.btn_rects = {
            "haggle": pygame.Rect(right_r.x + 12, by_btn, bw_btn, 28),
            "tip": pygame.Rect(right_r.x + 18 + bw_btn, by_btn, bw_btn, 28),
            "close": pygame.Rect(right_r.x + 24 + bw_btn * 2, by_btn, bw_btn, 28),
        }
        lbls = {
            "haggle": _loc("Торг (-20%)", "Haggle") if not self.haggle_tried else _loc("Закрыт", "Settled"),
            "tip": _loc("Совет", "Advice"),
            "close": _loc("Уйти", "Leave"),
        }
        for k, rc in self.btn_rects.items():
            dis = k == "haggle" and self.haggle_tried
            pygame.draw.rect(screen, (22, 22, 22) if dis else (38, 38, 38), rc, border_radius=4)
            pygame.draw.rect(screen, (64, 64, 64) if dis else (186, 186, 186), rc, 1, border_radius=4)
            ls = fb.render(lbls[k], True, (110, 110, 110) if dis else (246, 246, 246))
            screen.blit(ls, (rc.centerx - ls.get_width() // 2, rc.centery - ls.get_height() // 2))


class LanChatOverlay:
    def __init__(self):
        self.open = False
        self.input_text = ""
        self.messages = []
        self.cursor_t = 0.0

    def push_message(self, sender: str, text: str, system: bool = False):
        clean = _sanitize_chat(text, 140)
        if not clean:
            return
        self.messages.append({"sender": _sanitize_chat(sender, 24) or "Player", "text": clean, "ts": time.monotonic(), "system": bool(system)})
        if len(self.messages) > 40:
            self.messages = self.messages[-40:]

    def poll_network(self, lan_host=None, lan_client=None):
        if lan_host is not None and hasattr(lan_host, "consume_chat_messages"):
            for item in lan_host.consume_chat_messages():
                self.push_message(item.get("sender", "P2"), item.get("text", ""))
                play_sound("chat_ping")
        if lan_client is not None and hasattr(lan_client, "consume_chat_messages"):
            for item in lan_client.consume_chat_messages():
                self.push_message(item.get("sender", "Host"), item.get("text", ""))
                play_sound("chat_ping")

    def toggle(self):
        self.open = not self.open
        if not self.open:
            self.input_text = ""

    def submit(self, sender_name: str, lan_host=None, lan_client=None):
        clean = _sanitize_chat(self.input_text, 140)
        self.input_text = ""
        if not clean:
            self.open = False
            return
        sent_net = False
        if lan_host is not None and getattr(lan_host, "running", False) and getattr(lan_host, "client_connected", False):
            lan_host.send_chat(clean, sender=sender_name)
            sent_net = True
        elif lan_client is not None and getattr(lan_client, "connected", False):
            lan_client.send_chat(clean, sender=sender_name)
            sent_net = True
        self.push_message(sender_name, clean)
        if not sent_net:
            self.push_message("SYS", _loc("Оффлайн-режим: сохранено локально.", "Offline mode: saved locally."), system=True)
        play_sound("chat_ping")
        self.open = False

    def handle_event(self, event, sender_name: str, lan_host=None, lan_client=None) -> bool:
        if not self.open:
            return False
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.open = False
                self.input_text = ""
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.submit(sender_name, lan_host=lan_host, lan_client=lan_client)
            elif event.key == pygame.K_BACKSPACE:
                self.input_text = self.input_text[:-1]
            else:
                ch = getattr(event, "unicode", "")
                if ch and ch.isprintable() and ch not in ("\r", "\n", "\t") and len(self.input_text) < 140:
                    self.input_text += ch
            return True
        return False

    def update(self, dt: float = 1.0):
        self.cursor_t += 0.08 * dt

    def draw(self, screen, lan_host=None, lan_client=None):
        now = time.monotonic()
        ft, fh = get_font(13), get_font(12, bold=True)
        bx, bw = 16, 380
        if not self.open:
            recent = [m for m in self.messages[-4:] if (now - m["ts"]) < 7.0]
            if not recent:
                return
            by = SCREEN_HEIGHT - 46 - len(recent) * 20
            bg_row = getattr(self, "_toast_bg", None)
            for i, m in enumerate(recent):
                alpha = int(clamp((1.0 - max(0.0, (now - m["ts"]) - 4.5) / 2.5) * 210, 0, 210))
                ts = ft.render(f"[{m['sender']}] {m['text']}"[:54], True, (182, 182, 182) if m["system"] else (242, 242, 242))
                rw = ts.get_width() + 14
                if bg_row is None or bg_row.get_width() != rw:
                    bg_row = pygame.Surface((rw, 18), pygame.SRCALPHA)
                    self._toast_bg = bg_row
                bg_row.fill((10, 10, 10, int(alpha * 0.72)))
                screen.blit(bg_row, (bx, by + i * 20))
                screen.blit(ts, (bx + 7, by + i * 20 + 1))
            return
        bh = 212
        by = SCREEN_HEIGHT - bh - 18
        panel = getattr(self, "_chat_panel", None)
        if panel is None:
            panel = pygame.Surface((bw, bh), pygame.SRCALPHA)
            panel.fill((12, 12, 12, 224))
            self._chat_panel = panel
        screen.blit(panel, (bx, by))
        pygame.draw.rect(screen, (214, 214, 214), (bx, by, bw, bh), 1, border_radius=6)
        if lan_host is not None and getattr(lan_host, "running", False):
            st = _loc("LAN ХОСТ · P2 OK", "LAN HOST · P2 OK") if getattr(lan_host, "client_connected", False) else _loc("LAN ХОСТ · ОЖИДАНИЕ", "LAN HOST · WAITING")
        elif lan_client is not None and getattr(lan_client, "connected", False):
            st = _loc(f"LAN КЛИЕНТ · {lan_client.ping_ms}мс", f"LAN CLIENT · {lan_client.ping_ms}ms")
        else:
            st = _loc("ОФФЛАЙН (локальный чат)", "OFFLINE (local chat)")
        screen.blit(fh.render(f"CHAT  ·  {st}", True, (212, 212, 212)), (bx + 10, by + 7))
        pygame.draw.line(screen, (66, 66, 66), (bx + 8, by + 25), (bx + bw - 8, by + 25), 1)
        rows = [(m["system"], wl) for m in self.messages[-12:] for wl in _wrap_text(ft, (f"{m['sender']}: " if not m["system"] else "• ") + m["text"], bw - 22)][-8:]
        for ri, (is_sys, wl) in enumerate(rows):
            screen.blit(ft.render(wl, True, (156, 156, 156) if is_sys else (244, 244, 244)), (bx + 10, by + 30 + ri * 17))
        ir = pygame.Rect(bx + 8, by + bh - 34, bw - 16, 26)
        pygame.draw.rect(screen, (24, 24, 24), ir, border_radius=4)
        pygame.draw.rect(screen, (238, 238, 238), ir, 1, border_radius=4)
        caret = "|" if int(self.cursor_t * 2.0) % 2 == 0 else ""
        disp = (self.input_text + caret)[-46:] if self.input_text else _loc("Введите сообщение... (Enter)", "Type message... (Enter)")
        screen.blit(ft.render(disp, True, (252, 252, 252) if self.input_text else (122, 122, 122)), (ir.x + 8, ir.y + 5))
