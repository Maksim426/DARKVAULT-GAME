"""
DARKVAULT («Подземелье Тьмы») — интерактивные социальные системы:
- DialogueScene: сцены диалогов с НПС (живой портрет, выбор ответа, обмен, советы).
- ShopChatScene: магазин с каталогом, торгом (-20%) и чатом торговца.
- LanChatOverlay: сетевой чат для LAN-кооператива (клавиша T) с оффлайн-фоллбэком.
"""

from __future__ import annotations

import random
import time
import pygame

from i18n import get_lang
from items import get_random_item
from npc_visuals import draw_humanoid_npc as draw_npc_visual
from settings import SCREEN_HEIGHT, SCREEN_WIDTH, clamp
from sound import play_sound

_FONT_CACHE = {}


def get_font(size: int, bold: bool = False):
    key = (max(10, int(size)), bool(bold))
    cached = _FONT_CACHE.get(key)
    if cached is not None:
        return cached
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
}

SHOP_VARIANTS_TEXT = {
    "keeper_classic": {
        "name": ("Смотритель Лавки", "Vault Merchant"),
        "greet": ("Добро пожаловать. Монеты вперёд — вопросы потом.", "Welcome. Coins first, questions after."),
        "buy": ("Отличный выбор. Пусть послужит в бою!", "Fine choice. May it hold in battle!"),
        "broke": ("Маловато меди, путник. Загляни после зачистки.", "Short on coin, traveler."),
        "haggle_ok": ("Ладно, убедил! Скину 20% на всё в этом зале.", "Alright! 20% off everything in this room."),
        "haggle_no": ("Цена и так честная — внизу дешевле не найдёшь.", "Price is already fair."),
        "tip": ("Если встретишь каменную лавку — переведи дух на [E].", "Spot a stone bench? Rest with [E] to recover."),
    },
    "keeper_greedy": {
        "name": ("Скупой Купец", "Gilded Broker"),
        "greet": ("О, звонкий гость! Всё блестит, всё продаётся.", "Oh, a jingling guest! Everything sells."),
        "buy": ("Прекрасная сделка! Приходи ещё.", "Splendid deal! Come again."),
        "broke": ("Без золота даже тень здесь не подарят.", "Without gold, nothing is free here."),
        "haggle_ok": ("Хваткий ты... ладно, держи скидку 20%!", "Sharp tongue... fine, 20% off!"),
        "haggle_no": ("Торг уместен, но не со мной!", "No discounts on my counter!"),
        "tip": ("Запертые сундуки часто окупают ключ с лихвой.", "Locked chests often pay back their key."),
    },
    "keeper_silent": {
        "name": ("Немой Торговец", "Silent Keeper"),
        "greet": ("...*кивает на прилавок и придвигает весы*...", "...*nods and slides the scales*..."),
        "buy": ("...*молча заворачивает покупку*...", "...*silently wraps your purchase*..."),
        "broke": ("...*отрицательно качает головой*...", "...*shakes head quietly*..."),
        "haggle_ok": ("...*перечёркивает ценники мелом: -20%*...", "...*marks prices down -20%*..."),
        "haggle_no": ("...*закрывает тетрадь*...", "...*shuts the ledger*..."),
        "tip": ("...*рисует в пыли знак пролома в стене*...", "...*traces a broken wall in the dust*..."),
    },
    "keeper_twin": {
        "name": ("Двуликий Лавочник", "Twin-Crown Peddler"),
        "greet": ("Один завышает цену, другой даёт надежду.", "One raises the price, the other sells hope."),
        "buy": ("Обе стороны довольны!", "Both faces approve!"),
        "broke": ("Не хватает монет — вернись богаче.", "Not enough coin — return wealthier."),
        "haggle_ok": ("Брат против, но я даю тебе -20%!", "My twin objects, yet I grant -20%!"),
        "haggle_no": ("Сегодня мы оба едины: скидки нет.", "Both faces agree: no discount."),
        "tip": ("Автоматоны ускоряют союзников — бей их первыми.", "Automatons haste allies — focus them first."),
    },
}


class DialogueScene:
    def __init__(self):
        self.active = False
        self.npc_key = "pale_wanderer"
        self.target_obj = None
        self.selected_idx = 0
        self.lines = []
        self.options = []
        self.age = 0.0
        self.trade_done = False
        self.option_rects = []
        self.close_rect = pygame.Rect(0, 0, 0, 0)

    def open(self, npc_key: str, target_obj=None, floor_level: int = 1):
        self.npc_key = npc_key if npc_key in NPC_DIALOGUE_DB else "pale_wanderer"
        self.target_obj = target_obj
        self.active = True
        self.selected_idx = 0
        self.age = 0.0
        self.trade_done = bool(getattr(target_obj, "_dlg_traded", False)) if target_obj is not None else False
        prof = NPC_DIALOGUE_DB[self.npc_key]
        self.lines = [_loc(*prof["greeting"])]
        if floor_level >= 3:
            self.lines.append(_loc(f"(Ярус {floor_level} — воздух тяжелеет.)", f"(Floor {floor_level} — air grows heavy.)"))
        self._rebuild_options()
        play_sound("chat_ping")

    def close(self):
        self.active = False
        self.target_obj = None
        self.option_rects = []

    def _rebuild_options(self):
        prof = NPC_DIALOGUE_DB[self.npc_key]
        opts = [("lore", _loc("Спросить совет о подземелье", "Ask for dungeon advice"))]
        if not self.trade_done:
            opts.append(("trade", _loc(*prof["gift_hint"])))
        opts.append(("quest_tip", _loc("Узнать о залах и опасностях", "Ask about chambers & threats")))
        opts.append(("leave", _loc("Уйти [ESC]", "Leave [ESC]")))
        self.options = opts
        self.selected_idx = max(0, min(self.selected_idx, len(self.options) - 1))

    def _execute_option(self, idx: int, player, room):
        if not self.active or idx < 0 or idx >= len(self.options):
            return
        act, _ = self.options[idx]
        prof = NPC_DIALOGUE_DB[self.npc_key]
        if act == "leave":
            self.close()
            return
        if act == "lore":
            self.lines.append(_loc(*prof["lore"]))
            play_sound("chat_ping")
        elif act == "quest_tip":
            fl = int(getattr(room, "floor_level", 1) or 1)
            pool = (
                [
                    f"На ярусе {fl} ищи сундуки, останки павших и каменные лавки для отдыха.",
                    "Поломанные стены и ящики держат выстрелы, но со временем разрушаются.",
                    "В магазине можно поторговаться с хранителем на скидку 20%.",
                ]
                if _is_ru()
                else [
                    f"On floor {fl}, look for chests, fallen remains, and stone benches.",
                    "Broken walls and crates absorb shots before shattering.",
                    "Inside shops you can haggle for a 20% discount.",
                ]
            )
            self.lines.append(random.choice(pool))
            play_sound("chat_ping")
        elif act == "trade" and not self.trade_done and player is not None:
            ck, cv = prof["gift_cost"]
            paid = False
            if ck == "coins" and player.coins >= cv:
                player.coins -= cv
                paid = True
            elif ck == "keys" and player.keys >= cv:
                player.keys -= cv
                paid = True
            elif ck == "hp" and (player.hp + player.soul_hp + player.black_hp) > cv:
                if player.hp > cv:
                    player.hp -= cv
                elif player.soul_hp >= cv:
                    player.soul_hp -= cv
                else:
                    player.black_hp = max(0, player.black_hp - cv)
                paid = True
            if not paid:
                self.lines.append(_loc("Недостаточно ресурсов для обмена.", "Not enough resources."))
                play_sound("hit")
            else:
                rk, rv = prof["gift_reward"]
                if rk == "heal":
                    if player.max_hp > 0:
                        player.hp = min(player.max_hp, player.hp + rv)
                    else:
                        player.soul_hp += rv
                elif rk == "soul":
                    player.soul_hp += rv
                elif rk == "key":
                    player.keys += rv
                elif rk == "bomb":
                    player.bombs += rv
                elif rk == "shadow_pact":
                    player.room_dmg_bonus = float(getattr(player, "room_dmg_bonus", 0.0)) + 1.0
                    player.bombs += 1
                elif rk == "coins_key":
                    player.coins += rv
                    player.keys += 1
                elif rk == "charge":
                    for a_it in getattr(player, "active_items", ()):
                        if isinstance(a_it, dict):
                            a_it["charge"] = int(a_it.get("max_charge", 4))
                elif rk == "relic_gamble":
                    if random.random() < 0.42:
                        it = get_random_item()
                        player.apply_item(it)
                        nm = it.get("name_ru") if _is_ru() else it.get("name", "Relic")
                        self.lines.append(_loc(f"Получен артефакт: {nm}!", f"Relic acquired: {nm}!"))
                    else:
                        player.keys += 1
                        player.bombs += 1
                        player.soul_hp += 2
                        self.lines.append(_loc("Получены ключ, бомба и сердце души!", "Got a key, bomb, and soul heart!"))
                else:
                    roll = random.choice(["heal", "key", "bomb", "soul"])
                    if roll == "heal" and player.max_hp > 0:
                        player.hp = min(player.max_hp, player.hp + 2)
                    elif roll == "key":
                        player.keys += 1
                    elif roll == "bomb":
                        player.bombs += 1
                    else:
                        player.soul_hp += 2
                self.trade_done = True
                if self.target_obj is not None:
                    self.target_obj._dlg_traded = True
                self.lines.append(_loc(*prof["gift_reply"]))
                play_sound("haggle_ok")
                self._rebuild_options()
        if len(self.lines) > 6:
            self.lines = self.lines[-6:]

    def handle_event(self, event, player, room, mouse_pos=None) -> bool:
        if not self.active:
            return False
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.close()
            elif event.key in (pygame.K_UP, pygame.K_w):
                self.selected_idx = (self.selected_idx - 1) % max(1, len(self.options))
            elif event.key in (pygame.K_DOWN, pygame.K_s):
                self.selected_idx = (self.selected_idx + 1) % max(1, len(self.options))
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE, pygame.K_e):
                self._execute_option(self.selected_idx, player, room)
            elif pygame.K_1 <= event.key <= pygame.K_4:
                i = event.key - pygame.K_1
                if i < len(self.options):
                    self.selected_idx = i
                    self._execute_option(i, player, room)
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
            for i, rc in enumerate(self.option_rects):
                if rc.collidepoint(mouse_pos):
                    self.selected_idx = i
                    self._execute_option(i, player, room)
                    return True
            return True
        return False

    def update(self, dt: float = 1.0):
        if self.active:
            self.age += 0.06 * dt

    def draw(self, screen):
        if not self.active:
            return
        dim = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
        dim.fill((6, 6, 6, 152))
        screen.blit(dim, (0, 0))
        bw, bh = 760, 316
        bx, by = (SCREEN_WIDTH - bw) // 2, SCREEN_HEIGHT - bh - 42
        box = pygame.Rect(bx, by, bw, bh)
        pygame.draw.rect(screen, (14, 14, 14), box, border_radius=8)
        pygame.draw.rect(screen, (228, 228, 228), box, 2, border_radius=8)
        pbox = pygame.Rect(bx + 20, by + 22, 136, 162)
        pygame.draw.rect(screen, (22, 22, 22), pbox, border_radius=6)
        pygame.draw.rect(screen, (124, 124, 124), pbox, 1, border_radius=6)
        draw_npc_visual(screen, self.npc_key, pbox.centerx, pbox.centery + 22, scale=2.1, age=self.age)
        prof = NPC_DIALOGUE_DB[self.npc_key]
        ft, fs, fb, fo = get_font(20, bold=True), get_font(13), get_font(15), get_font(15, bold=True)
        screen.blit(ft.render(_loc(*prof["name"]).upper(), True, (248, 248, 248)), (pbox.right + 20, by + 20))
        screen.blit(fs.render(_loc(*prof["role"]), True, (166, 166, 166)), (pbox.right + 20, by + 44))
        self.close_rect = pygame.Rect(box.right - 38, by + 14, 24, 24)
        pygame.draw.rect(screen, (36, 36, 36), self.close_rect, border_radius=4)
        pygame.draw.rect(screen, (176, 176, 176), self.close_rect, 1, border_radius=4)
        xs = fs.render("X", True, (242, 242, 242))
        screen.blit(xs, (self.close_rect.centerx - xs.get_width() // 2, self.close_rect.centery - xs.get_height() // 2))
        tx, ty, max_tw = pbox.right + 20, by + 70, box.right - pbox.right - 44
        rows = [wl for ln in self.lines[-3:] for wl in _wrap_text(fb, ln, max_tw)][-5:]
        for ri, wl in enumerate(rows):
            lum = 244 if ri >= len(rows) - 2 else 168
            screen.blit(fb.render(wl, True, (lum, lum, lum)), (tx, ty + ri * 21))
        self.option_rects = []
        for i, (_, label) in enumerate(self.options):
            rc = pygame.Rect(bx + 20, by + 196 + i * 28, bw - 40, 24)
            self.option_rects.append(rc)
            sel = i == self.selected_idx
            pygame.draw.rect(screen, (46, 46, 46) if sel else (20, 20, 20), rc, border_radius=4)
            pygame.draw.rect(screen, (246, 246, 246) if sel else (76, 76, 76), rc, 1, border_radius=4)
            screen.blit(fo.render(f"[{i + 1}] {label}", True, (254, 254, 254) if sel else (202, 202, 202)), (rc.x + 10, rc.y + 3))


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
        dim = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
        dim.fill((6, 6, 6, 162))
        screen.blit(dim, (0, 0))
        w, h = 880, 438
        bx, by = (SCREEN_WIDTH - w) // 2, (SCREEN_HEIGHT - h) // 2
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
            for i, m in enumerate(recent):
                alpha = int(clamp((1.0 - max(0.0, (now - m["ts"]) - 4.5) / 2.5) * 210, 0, 210))
                ts = ft.render(f"[{m['sender']}] {m['text']}"[:54], True, (182, 182, 182) if m["system"] else (242, 242, 242))
                bg = pygame.Surface((ts.get_width() + 14, 18), pygame.SRCALPHA)
                bg.fill((10, 10, 10, int(alpha * 0.72)))
                screen.blit(bg, (bx, by + i * 20))
                screen.blit(ts, (bx + 7, by + i * 20 + 1))
            return
        bh = 212
        by = SCREEN_HEIGHT - bh - 18
        panel = pygame.Surface((bw, bh), pygame.SRCALPHA)
        panel.fill((12, 12, 12, 224))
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
