"""
DARKVAULT («Подземелье Тьмы») — архитектура игровых режимов, контрактов,
испытаний Стражей, симбиоза, аномалий Бездны и разветвлённых концовок (Alpha 2.3).
"""

import math
import random
import pygame

from enemy import REGULAR_ENEMY_TYPES, create_enemy, draw_enemy_visual
from items import ItemPedestal, Pickup, get_random_item
from bullet import Projectile, RingParticle, SplashParticle
from settings import (
    GAME_MODES,
    PALETTE,
    PLAYABLE_BOTTOM,
    PLAYABLE_LEFT,
    PLAYABLE_RIGHT,
    PLAYABLE_TOP,
    clamp,
    draw_aa_circle,
    draw_aa_ring,
)
from sound import play_sound

# =====================================================================
# 1. FULL MODE CATALOG (ALL 14 MODES)
# =====================================================================

MODE_CATALOG = {
    "classic": {
        "id": "classic",
        "category_ru": "Кампания",
        "category_en": "Campaign",
        "three_words_ru": "Исследуй · Сражайся · Выбери",
        "three_words_en": "Explore · Fight · Choose",
        "difficulty": 2,
        "rules_ru": [
            "5 процедурных ярусов с финальным Стражем и выбором пути на 5-м этаже.",
            "Награда и сложность сбалансированы для прохождения любым героем.",
        ],
        "rules_en": [
            "5 procedural floors culminating in the Abyssal Warden and Dawn Gate.",
            "Balanced difficulty and progression tuned for every Wanderer.",
        ],
        "mechanics_ru": ["Врата Рассвета / Спуск глубже", "Комнаты сделок и святилища"],
        "mechanics_en": ["Dawn Portal / Endless Descent", "Special Chambers & Shrines"],
        "reward_ru": "Открывает классическую летопись побед и героев.",
        "reward_en": "Tracks classic victories and unlocks core heroes.",
    },
    "fading_light": {
        "id": "fading_light",
        "category_ru": "Выживание",
        "category_en": "Survival",
        "three_words_ru": "Береги · Разжигай · Выживай",
        "three_words_en": "Guard · Ignite · Survive",
        "difficulty": 4,
        "rules_ru": [
            "Фонарь неумолимо гаснет — во тьме видимость падает до минимума.",
            "Убийства врагов и жаровни восстанавливают пламя.",
        ],
        "rules_en": [
            "Your lantern drains steadily over time, choking visibility.",
            "Slaying foes and lighting braziers restores your flame.",
        ],
        "mechanics_ru": ["Шкала топлива фонаря", "Опасность кромешной тьмы"],
        "mechanics_en": ["Draining Lantern Gauge", "Darkness Ambush Pressure"],
        "reward_ru": "Особый счётчик побед «Угасающий свет».",
        "reward_en": "Tracks Fading Light mastery victories.",
    },
    "endless_abyss": {
        "id": "endless_abyss",
        "category_ru": "Арена",
        "category_en": "Arena",
        "three_words_ru": "Волны · Реликвии · Боссы",
        "three_words_en": "Waves · Relics · Bosses",
        "difficulty": 4,
        "rules_ru": [
            "Непрерывные волны монстров в едином зале подземелья.",
            "Каждая 5-я волна призывает Стража; чётные волны дают реликвии.",
        ],
        "rules_en": [
            "Endless combat waves inside a single sealed chamber.",
            "Every 5th wave summons a Boss Warden; even waves drop relics.",
        ],
        "mechanics_ru": ["Счётчик волн без дверей", "Ускоренный спавн и боссы"],
        "mechanics_en": ["Endless Wave Escalation", "Periodic Boss Checkpoints"],
        "reward_ru": "Рекорд максимальной волны в таблице лидеров.",
        "reward_en": "Records highest endless wave on leaderboards.",
    },
    "free_roam": {
        "id": "free_roam",
        "category_ru": "Исследование",
        "category_en": "Exploration",
        "three_words_ru": "Тайники · Диалоги · Свобода",
        "three_words_en": "Secrets · Stories · Freedom",
        "difficulty": 2,
        "rules_ru": [
            "Увеличенный лабиринт без жёсткого финала на 5-м ярусе.",
            "Больше монолитов, торговцев, НПС-спутников и тайников.",
        ],
        "rules_en": [
            "Expanded maze without a hard cap at Floor 5.",
            "Higher density of Monoliths, Mystical NPCs, and secret chambers.",
        ],
        "mechanics_ru": ["Бесконечный спуск по этажам", "Богатый лор и события"],
        "mechanics_en": ["Limitless Floor Descent", "Dense Lore & NPC Encounters"],
        "reward_ru": "Идеально для сбора кодекса и присяг.",
        "reward_en": "Ideal for Codex completion and companion quests.",
    },
    "boss_rush": {
        "id": "boss_rush",
        "category_ru": "Испытание",
        "category_en": "Gauntlet",
        "three_words_ru": "Босс · Награда · Повтор",
        "three_words_en": "Boss · Reward · Repeat",
        "difficulty": 5,
        "rules_ru": [
            "Прямая череда схваток со Стражами ярусов без проходных залов.",
            "Награды, сердца и пьедесталы выдаются сразу после каждой победы.",
        ],
        "rules_en": [
            "Direct consecutive duels with Abyssal Wardens, skipping filler rooms.",
            "Relic pedestals and pickups drop immediately after each kill.",
        ],
        "mechanics_ru": ["Арена чистых боссов", "Мгновенная прогрессия этажей"],
        "mechanics_en": ["Pure Boss Gauntlet", "Rapid Floor Escalation"],
        "reward_ru": "Разблокировка достижений и побед Босс-Раша.",
        "reward_en": "Counts toward Boss Rush victory milestones.",
    },
    "chaos_draft": {
        "id": "chaos_draft",
        "category_ru": "Билдострой",
        "category_en": "Draft",
        "three_words_ru": "Выбери · Комбинируй · Ломай",
        "three_words_en": "Pick · Combine · Break",
        "difficulty": 3,
        "rules_ru": [
            "Старт начинается с драфта 1 из 3 случайных реликвий.",
            "Синергии собираются быстрее и агрессивнее с первых секунд.",
        ],
        "rules_en": [
            "Each descent opens with a draft pick of 1 out of 3 random relics.",
            "Build high-synergy loadouts from Room 1.",
        ],
        "mechanics_ru": ["Стартовый экран драфта", "Ускоренный темп сборок"],
        "mechanics_en": ["Opening Draft Modal", "Accelerated Build Variety"],
        "reward_ru": "Учёт драфт-реликвий в статистике профиля.",
        "reward_en": "Tracks drafted relics in account history.",
    },
    "glass_cannon": {
        "id": "glass_cannon",
        "category_ru": "Экстрим",
        "category_en": "Extreme",
        "three_words_ru": "Один · Удар · Победа",
        "three_words_en": "One · Hit · Victory",
        "difficulty": 5,
        "rules_ru": [
            "Максимум 1 красное сердце (2 HP) без сердец души на старте.",
            "Урон x2.6, +35% крита, пробивные снаряды и +18% скорости.",
        ],
        "rules_en": [
            "Capped at 1 Red Heart (2 HP) with zero starting Soul Hearts.",
            "x2.6 Damage, +35% Crit, Piercing shots, and +18% Move Speed.",
        ],
        "mechanics_ru": ["Сверхвысокий урон", "Нулевое право на ошибку"],
        "mechanics_en": ["Overwhelming DPS", "Zero Margin for Error"],
        "reward_ru": "Быстрые забеги с рекордным уроном.",
        "reward_en": "High-speed lethal runs for leaderboard ranks.",
    },
    "eclipse_curse": {
        "id": "eclipse_curse",
        "category_ru": "Тьма",
        "category_en": "Eclipse",
        "three_words_ru": "Мрак · Резонанс · Вспышка",
        "three_words_en": "Gloom · Charge · Flash",
        "difficulty": 4,
        "rules_ru": [
            "Густая мгла снижает базовый свет, но Резонанс растёт в 2.2x быстрее.",
            "Частые вспышки Взрыва Затмения [G] очищают экран от угроз.",
        ],
        "rules_en": [
            "Heavy darkness shrinks ambient light, but Resonance charges 2.2x faster.",
            "Frequent Eclipse Nova triggers [G] shatter enemy waves.",
        ],
        "mechanics_ru": ["Ускоренный Резонанс x2.2", "Мрак и спасение вспышкой"],
        "mechanics_en": ["x2.2 Resonance Charge", "Eclipse Nova Lifeline"],
        "reward_ru": "Мастерство контроля Затмения.",
        "reward_en": "Rewards Resonance mastery in deep darkness.",
    },
    "ricochet_arena": {
        "id": "ricochet_arena",
        "category_ru": "Аркада",
        "category_en": "Arcade",
        "three_words_ru": "Рикошет · Сплит · Скорость",
        "three_words_en": "Bounce · Split · Speed",
        "difficulty": 3,
        "rules_ru": [
            "Все снаряды героя отскакивают и расщепляются (+45% дальность).",
            "Враги получают +25% здоровья и +18% скорости.",
        ],
        "rules_en": [
            "All hero projectiles bounce and split (+45% shot range).",
            "Enemies gain +25% HP and +18% move speed.",
        ],
        "mechanics_ru": ["Авто-рикошет + сплит", "Усиленные быстрые враги"],
        "mechanics_en": ["Built-in Ricochet & Split", "Empowered Swift Foes"],
        "reward_ru": "Динамичная зачистка комнат отскоками.",
        "reward_en": "Kinetic room-clearing through wall angles.",
    },
    "vampire_pact": {
        "id": "vampire_pact",
        "category_ru": "Агрессия",
        "category_en": "Aggression",
        "three_words_ru": "Атакуй · Пей · Нестой",
        "three_words_en": "Strike · Drain · Surge",
        "difficulty": 4,
        "rules_ru": [
            "В активном бою здоровье медленно утекает под действием проклятия.",
            "Каждые 5 убийств восстанавливают здоровье и навсегда повышают урон.",
        ],
        "rules_en": [
            "Health drains slowly during active combat encounters.",
            "Every 5 kills restore half a heart and permanently boost damage.",
        ],
        "mechanics_ru": ["Кровопотеря в бою", "Накопление урона за фраги"],
        "mechanics_en": ["Combat Health Drain", "Permanent Kill Scaling"],
        "reward_ru": "Побеждает только непрерывное наступление.",
        "reward_en": "Relentless offense sustains your lifeblood.",
    },
    # ------------------------------------------------------------------
    # ALPHA 2.3 — 4 ORIGINAL DEEP MODES
    # ------------------------------------------------------------------
    "pact_run": {
        "id": "pact_run",
        "category_ru": "Авторский · Клятвы",
        "category_en": "Signature · Pacts",
        "three_words_ru": "Клятва · Верность · Кара",
        "three_words_en": "Vow · Fidelity · Wrath",
        "difficulty": 4,
        "rules_ru": [
            "Перед каждым ярусом выберите 1 из 3 многоуровневых Контрактов (Tier I–III).",
            "Шкала Верности Клятве (0–100%) награждает за стойкость реликвиями и критом.",
            "Нарушение условия срывает верность, накладывает проклятие и призывает Карателей!",
        ],
        "rules_en": [
            "Draft 1 of 3 multi-tier Floor Contracts (Tier I–III) before each floor.",
            "Oath Fidelity (0–100%) grants milestone relics, crit, and damage buffs.",
            "Breaking a contract fractures fidelity, curses you, and summons Punishers!",
        ],
        "mechanics_ru": ["Драфт контракта этажа", "Шкала Верности 0–100%", "Элитные Каратели"],
        "mechanics_en": ["Floor Contract Draft", "Oath Fidelity 0–100%", "Elite Punisher Waves"],
        "reward_ru": "Путь к концовке «Вознесение Хранителя Клятвы».",
        "reward_en": "Unlocks the «Oathkeeper's Ascension» ending route.",
    },
    "dark_trial": {
        "id": "dark_trial",
        "category_ru": "Авторский · Суд",
        "category_en": "Signature · Judgment",
        "three_words_ru": "Испытание · Победа · Приговор",
        "three_words_en": "Trial · Stagger · Verdict",
        "difficulty": 4,
        "rules_ru": [
            "В зале каждого Стража активируется испытание арены: руны, ловушки реакции или кольцо стойкости.",
            "Завершение испытания в бою оглушает босса и открывает окно сокрушения.",
            "После победы вынесите Моральный Приговор: Пощадить, Подчинить (союзник) или Казнить.",
        ],
        "rules_en": [
            "Every Boss Hall activates an interactive Arena Trial (Sigils, Traps, or Rift Survival).",
            "Completing the Trial mid-fight stuns the Warden and opens a shatter window.",
            "Choose a Moral Judgment after battle: Spare, Subjugate (Spectral Ally), or Execute.",
        ],
        "mechanics_ru": ["Испытания на полу босса", "Оглушение Стража", "3 исхода Суда"],
        "mechanics_en": ["Floor Sigil & Rift Trials", "Boss Stagger Window", "Moral Judgment Modal"],
        "reward_ru": "Открывает концовки «Рассвет Милосердия» или «Железный Тиран».",
        "reward_en": "Branches between «Dawn of Mercy» and «Iron Tyrant» endings.",
    },
    "symbiosis": {
        "id": "symbiosis",
        "category_ru": "Авторский · Симбиоз",
        "category_en": "Signature · Symbiosis",
        "three_words_ru": "Вселись · Слей · Сокруши",
        "three_words_en": "Possess · Merge · Strike",
        "difficulty": 3,
        "rules_ru": [
            "Нажмите [V], чтобы вселиться в ближайшего врага (кроме босса) или сменить носителя.",
            "Тело носителя принимает урон первым и объединяет свои свойства с вашими реликвиями.",
            "[H] запускает импульс носителя; гибель носителя вызывает временную «Ломку».",
        ],
        "rules_en": [
            "Press [V] near a regular enemy to possess it or swap into a new Host body.",
            "Host HP absorbs damage first while merging enemy traits with all your relics.",
            "[H] triggers a Host Burst; losing a host in combat inflicts temporary Withdrawal.",
        ],
        "mechanics_ru": ["Вселение и смена [V]", "Щит ОЗ носителя + черты", "Риск «Ломки» при срыве"],
        "mechanics_en": ["Possess & Swap [V]", "Host Barrier + Trait Merge", "Forced Ejection Withdrawal"],
        "reward_ru": "Открывает концовку «Владыка Симбиоза».",
        "reward_en": "Unlocks the «Symbiotic Sovereign» ending.",
    },
    "abyss_echo": {
        "id": "abyss_echo",
        "category_ru": "Авторский · Аномалии",
        "category_en": "Signature · Anomalies",
        "three_words_ru": "Прогноз · Риск · Награда",
        "three_words_en": "Forecast · Risk · Reward",
        "difficulty": 4,
        "rules_ru": [
            "Комнаты несут случайные аномалии: Инверсия, Тьма фонаря, Скачок времени, Двойники, Взрывное эхо.",
            "HUD заранее прогнозирует аномалии в соседних ещё не открытых комнатах.",
            "[H] Стабилизировать за 5 монет или 1 ключ — либо рискнуть ради награды x2!",
        ],
        "rules_en": [
            "Rooms carry seeded Anomalies: Inversion, Lantern Darkness, Time Surge, Doubles, Volatile Echo.",
            "The HUD forecasts anomalies inside adjacent unexplored rooms.",
            "Press [H] to Stabilize (5 coins or 1 key) — or keep it active for x2 Clear Rewards!",
        ],
        "mechanics_ru": ["5 типов аномалий", "Прогноз соседних залов", "Стабилизация [H] vs Награда x2"],
        "mechanics_en": ["5 Anomaly Types", "Adjacent Room Forecast", "Stabilize [H] vs x2 Risk Loot"],
        "reward_ru": "Открывает концовку «Резонатор Бездны».",
        "reward_en": "Unlocks the «Abyssal Resonator» ending.",
    },
}


def get_mode_meta(mode_id):
    return MODE_CATALOG.get(str(mode_id or "classic"), MODE_CATALOG["classic"])


# =====================================================================
# 2. FLOOR CONTRACTS FOR "PACT RUN"
# =====================================================================

FLOOR_CONTRACT_POOL = [
    {
        "id": "pact_iron_step",
        "tier": 1,
        "name_ru": "Клятва Тяжёлой Поступи (Tier I)",
        "name_en": "Pact of Iron Step (Tier I)",
        "rule_ru": "Не использовать рывок [Shift] во время активного боя.",
        "rule_en": "Do not Dash [Shift] during active combat.",
        "rule_key": "no_combat_dash",
        "boon_ru": "+1.4 Урон, +1 Сердце души",
        "boon_en": "+1.4 DMG, +1 Soul Heart",
        "dmg_bonus": 1.4,
        "soul_hp": 2,
        "crit_bonus": 0.05,
        "fidelity_gain": 7.0,
        "fidelity_penalty": 20.0,
    },
    {
        "id": "pact_quiet_powder",
        "tier": 1,
        "name_ru": "Запрет Пепельного Заряда (Tier I)",
        "name_en": "Pact of Silent Powder (Tier I)",
        "rule_ru": "Не устанавливать бомбы [E] на всём ярусе.",
        "rule_en": "Never place Bombs [E] on this floor.",
        "rule_key": "no_bombs",
        "boon_ru": "+0.65 Скорость, +15% темп огня",
        "boon_en": "+0.65 Speed, +15% Fire Rate",
        "speed_bonus": 0.65,
        "fire_delay_mult": 0.85,
        "fidelity_gain": 7.0,
        "fidelity_penalty": 20.0,
    },
    {
        "id": "pact_amber_purse",
        "tier": 2,
        "name_ru": "Договор Полной Казны (Tier II)",
        "name_en": "Pact of the Full Purse (Tier II)",
        "rule_ru": "Держать не менее 10 монет в кошельке (+12 монет на старт).",
        "rule_en": "Keep at least 10 Coins at all times (+12 Coins on seal).",
        "rule_key": "min_10_coins",
        "boon_ru": "+12 Монет, +1.8 Урон, +10% Крит",
        "boon_en": "+12 Coins, +1.8 DMG, +10% Crit",
        "coins_grant": 12,
        "dmg_bonus": 1.8,
        "crit_bonus": 0.10,
        "fidelity_gain": 10.0,
        "fidelity_penalty": 26.0,
    },
    {
        "id": "pact_crimson_fast",
        "tier": 2,
        "name_ru": "Обет Сухой Крови (Tier II)",
        "name_en": "Vow of Crimson Fast (Tier II)",
        "rule_ru": "Не лечить красные сердца на текущем этаже.",
        "rule_en": "Do not heal Red Hearts on this floor.",
        "rule_key": "no_heal_red",
        "boon_ru": "+2.2 Урон, +1 Чёрное сердце",
        "boon_en": "+2.2 DMG, +1 Black Heart",
        "dmg_bonus": 2.2,
        "black_hp": 2,
        "fidelity_gain": 11.0,
        "fidelity_penalty": 28.0,
    },
    {
        "id": "pact_sealed_relics",
        "tier": 3,
        "name_ru": "Печать Безмолвных Реликвий (Tier III)",
        "name_en": "Seal of Mute Relics (Tier III)",
        "rule_ru": "Не активировать реликвию [Space] во время боя.",
        "rule_en": "Never trigger Active Relics [Space] during combat.",
        "rule_key": "no_active_combat",
        "boon_ru": "+3.0 Урон, +20% Крит, +2 Сердца души",
        "boon_en": "+3.0 DMG, +20% Crit, +2 Soul Hearts",
        "dmg_bonus": 3.0,
        "crit_bonus": 0.20,
        "soul_hp": 4,
        "fidelity_gain": 15.0,
        "fidelity_penalty": 34.0,
    },
    {
        "id": "pact_flawless_duel",
        "tier": 3,
        "name_ru": "Высший Зарок Стойкости (Tier III)",
        "name_en": "High Pact of Endurance (Tier III)",
        "rule_ru": "Избегать рывков в бою и беречь верность ради двойной награды.",
        "rule_en": "Refrain from combat dashes to earn elite fidelity scaling.",
        "rule_key": "no_combat_dash",
        "boon_ru": "+2 Макс. сердца, +2.4 Урон, +25% пробивания",
        "boon_en": "+2 Max Hearts, +2.4 DMG, +25% Armor Pierce",
        "max_hp_bonus": 4,
        "dmg_bonus": 2.4,
        "armor_pierce": 0.25,
        "fidelity_gain": 15.0,
        "fidelity_penalty": 34.0,
    },
]


# =====================================================================
# 3. ABYSS ECHO ANOMALIES
# =====================================================================

ANOMALY_CATALOG = {
    "inversion": {
        "id": "inversion",
        "short_ru": "ИНВ",
        "short_en": "INV",
        "name_ru": "Инверсия Эха",
        "name_en": "Echo Inversion",
        "desc_ru": "Импульсы отталкивания и рикошеты искажены; награда x2 при зачистке.",
        "desc_en": "Kinetic impulses & knockback distort unpredictably; x2 Clear Loot.",
    },
    "lantern_darkness": {
        "id": "lantern_darkness",
        "short_ru": "МГЛ",
        "short_en": "DRK",
        "name_ru": "Тьма Фонаря",
        "name_en": "Lantern Eclipse",
        "desc_ru": "Свет фонаря сжат вдвое; награда x2 за смелость.",
        "desc_en": "Lantern radius shrinks sharply; x2 Clear Loot if unbroken.",
    },
    "time_surge": {
        "id": "time_surge",
        "short_ru": "ХРН",
        "short_en": "SPD",
        "name_ru": "Скачок Времени",
        "name_en": "Chrono Surge",
        "desc_ru": "Темп боя ускорен на +28%; удвоенная добыча.",
        "desc_en": "Combat cadence runs 28% faster; grants x2 Clear Loot.",
    },
    "mirror_doubles": {
        "id": "mirror_doubles",
        "short_ru": "ДВН",
        "short_en": "DBL",
        "name_ru": "Зеркальные Двойники",
        "name_en": "Mirror Doubles",
        "desc_ru": "В зал врывается теневой Двойник; победа удваивает лут.",
        "desc_en": "A phantom Mimic Double joins the room; x2 Clear Loot.",
    },
    "volatile_echoes": {
        "id": "volatile_echoes",
        "short_ru": "ВЗР",
        "short_en": "VOL",
        "name_ru": "Взрывное Эхо",
        "name_en": "Volatile Echoes",
        "desc_ru": "Поверженные враги оставляют ударную волну; награда x2.",
        "desc_en": "Slain foes detonate aftershock rings; x2 Clear Loot.",
    },
}


# =====================================================================
# 4. HOST TRAITS FOR "SYMBIOSIS"
# =====================================================================

def _build_host_profile(enemy):
    etype = str(getattr(enemy, "enemy_type", "gaper"))
    base_hp = max(3, int(round(float(getattr(enemy, "max_hp", 20.0)) / 9.0)))
    hp_cap = int(clamp(base_hp, 3, 8))
    rad = float(getattr(enemy, "radius", 16.0))

    trait = {
        "type": etype,
        "name_ru": etype.replace("_", " ").title(),
        "name_en": etype.replace("_", " ").title(),
        "hp": hp_cap,
        "max_hp": hp_cap,
        "speed_bonus": 0.45,
        "dmg_mult": 1.15,
        "fd_mult": 0.92,
        "flight": False,
        "homing": False,
        "bouncing": False,
        "poison": False,
        "radius": clamp(rad, 13.0, 20.0),
        "burst_kind": "nova",
        "burst_cd": 0.0,
        "burst_max_cd": 115.0,
        "trait_ru": "Симбиоз: +урон и щит ОЗ",
        "trait_en": "Symbiosis: +DMG & Host Shield",
    }

    if etype in ("fly", "pooter", "whispering_phantom", "many_eyed_watcher"):
        trait.update({
            "flight": True,
            "homing": True,
            "speed_bonus": 0.75,
            "fd_mult": 0.86,
            "burst_kind": "homing_salvo",
            "trait_ru": "Полёт + Наведение залпов",
            "trait_en": "Flight + Homing Salvo",
        })
    elif etype in ("spider", "hopper", "ash_stalker", "abyss_leaper", "mirage_stalker"):
        trait.update({
            "speed_bonus": 1.15,
            "dmg_mult": 1.24,
            "burst_kind": "leap_shock",
            "trait_ru": "Рывок-прыжок + Скорость",
            "trait_en": "Feral Speed + Shock Leap",
        })
    elif etype in ("maggot", "clot", "leech", "boil", "thread_serpent"):
        trait.update({
            "poison": True,
            "dmg_mult": 1.20,
            "burst_kind": "venom_nova",
            "trait_ru": "Ядовитый след + Вспышка",
            "trait_en": "Venom Shots + Toxic Nova",
        })
    elif etype in ("bony", "vis", "obsidian_automaton", "chain_warden", "pulse_sentinel"):
        trait.update({
            "max_hp": min(10, hp_cap + 2),
            "hp": min(10, hp_cap + 2),
            "bouncing": True,
            "dmg_mult": 1.28,
            "burst_kind": "iron_ring",
            "trait_ru": "Тяжёлая броня + Рикошет",
            "trait_en": "Heavy Carapace + Ricochet",
        })
    elif etype in ("horf", "mortar_cultist", "cinder_bomber", "vortex_mage", "shadow_weaver", "mimic_double"):
        trait.update({
            "homing": True,
            "bouncing": True,
            "fd_mult": 0.82,
            "dmg_mult": 1.25,
            "burst_kind": "arcane_cross",
            "trait_ru": "Темп магии + Залп крестом",
            "trait_en": "Arcane Cadence + Cross Volley",
        })

    ru_names = {
        "fly": "Пепельная Муха", "spider": "Паук Склепа", "pooter": "Пузырь-Стрелок",
        "gaper": "Пустой Бродяга", "maggot": "Личинка Мглы", "clot": "Сгусток Тьмы",
        "hopper": "Прыгун", "horf": "Зев Бездны", "bony": "Костяной Стрелок",
        "vis": "Монолит Плоти", "boil": "Ядовитый Нарыв", "leech": "Кровосос",
        "shadow_weaver": "Ткач Теней", "whispering_phantom": "Шепчущий Фантом",
        "mimic_double": "Зеркальный Двойник", "many_eyed_watcher": "Многоглазый Страж",
        "ash_stalker": "Пепельный Ловец", "obsidian_automaton": "Обсидиановый Страж",
        "thread_serpent": "Нитяной Змей", "abyss_leaper": "Скакун Бездны",
        "mortar_cultist": "Культист Мортиры", "cinder_bomber": "Угольный Подрывник",
        "pulse_sentinel": "Импульсный Часовой", "mirage_stalker": "Миражный Охотник",
        "vortex_mage": "Маг Вихря", "chain_warden": "Цепной Надзиратель",
    }
    trait["name_ru"] = ru_names.get(etype, trait["name_ru"])
    return trait


# =====================================================================
# 5. BRANCHED ENDINGS CATALOG (5 DISTINCT ENDINGS)
# =====================================================================

ENDINGS_CATALOG = {
    "oathkeeper_ascension": {
        "id": "oathkeeper_ascension",
        "title_ru": "Вознесение Хранителя Клятвы",
        "title_en": "Oathkeeper's Ascension",
        "subtitle_ru": "Концовка I · Несломленная Печать",
        "subtitle_en": "Ending I · The Unbroken Seal",
        "epilogue_ru": (
            "Ни одно искушение Склепа не заставило тебя отступить от слова. "
            "Последняя печать отворилась сама, признав живой эталон верности и стойкости."
        ),
        "epilogue_en": (
            "No temptation in the Vault could bend your sworn word. "
            "The final seal parted on its own, bowing before an unbroken pillar of resolve."
        ),
        "reward_ru": "Награда профиля: Знак Абсолютной Клятвы",
        "reward_en": "Account Unlock: Emblem of the Unbroken Oath",
    },
    "merciful_dawn": {
        "id": "merciful_dawn",
        "title_ru": "Рассвет Милосердия",
        "title_en": "Dawn of Mercy",
        "subtitle_ru": "Концовка II · Свет для Прощённых",
        "subtitle_en": "Ending II · Light for the Spared",
        "epilogue_ru": (
            "Пощадив древних Стражей и выведя союзников живыми из-под каменных сводов, "
            "ты разорвал цикл ненависти. Подземелье впервые встретило рассвет без пепла."
        ),
        "epilogue_en": (
            "By sparing fallen Wardens and guiding allies out alive, you shattered an ancient cycle of spite. "
            "For the first time, dawn broke over stone unstained by ash."
        ),
        "reward_ru": "Награда профиля: Летопись Милосердия",
        "reward_en": "Account Unlock: Chronicle of Mercy",
    },
    "symbiotic_sovereign": {
        "id": "symbiotic_sovereign",
        "title_ru": "Владыка Симбиоза",
        "title_en": "Symbiotic Sovereign",
        "subtitle_ru": "Концовка III · Единый Хор Сосудов",
        "subtitle_en": "Ending III · Chorus of Vessels",
        "epilogue_ru": (
            "Пройдя сквозь десятки чужих оболочек, ты перестал отличать хищника от тени. "
            "Все сущности глубин склонились перед единым разумом, вместившим целый легион."
        ),
        "epilogue_en": (
            "Having worn dozens of living shells, you dissolved the line between hunter and vessel. "
            "Every entity below knelt before a singular mind carrying a whole legion within."
        ),
        "reward_ru": "Награда профиля: Печать Единого Сосуда",
        "reward_en": "Account Unlock: Seal of the Sovereign Vessel",
    },
    "abyssal_resonator": {
        "id": "abyssal_resonator",
        "title_ru": "Резонатор Бездны",
        "title_en": "Abyssal Resonator",
        "subtitle_ru": "Концовка IV · Повелитель Аномалий",
        "subtitle_en": "Ending IV · Master of Anomalies",
        "epilogue_ru": (
            "Вместо бегства от искажений времени и тьмы ты настроил их в унисон со своим шагом. "
            "Каждый разлом пространства стал аккордом, открывшим выход за пределы карты."
        ),
        "epilogue_en": (
            "Instead of fleeing distorted time and darkness, you tuned every anomaly to your stride. "
            "Each spatial fracture sang in harmony, carving open a gate beyond the charted Vault."
        ),
        "reward_ru": "Награда профиля: Ключ Гармонии Разлома",
        "reward_en": "Account Unlock: Rift Harmony Key",
    },
    "iron_tyrant": {
        "id": "iron_tyrant",
        "title_ru": "Железный Тиран Склепа",
        "title_en": "Iron Tyrant of the Vault",
        "subtitle_ru": "Концовка V · Беспощадный Триумф",
        "subtitle_en": "Ending V · Ruthless Dominion",
        "epilogue_ru": (
            "Клинок не дрогнул ни перед клятвами, ни перед мольбами Стражей. "
            "Выжженный дотла трон глубины принял нового владыку — холодного, как сама сталь."
        ),
        "epilogue_en": (
            "Your blade hesitated before neither oath nor Warden's plea. "
            "Scorched clean of mercy, the deepest throne claimed its new sovereign—cold as tempered iron."
        ),
        "reward_ru": "Награда профиля: Клеймо Железного Трона",
        "reward_en": "Account Unlock: Brand of the Iron Throne",
    },
}


class EndingTracker:
    """Tracks moral decisions, mode feats, and selects 1 of 5 branched endings."""

    def __init__(self):
        self.reset()

    def reset(self, mode_id="classic"):
        self.mode_id = str(mode_id or "classic")
        self.kept_oaths = 0
        self.broken_oaths = 0
        self.pact_fidelity = 60.0
        self.pact_contracts_completed = 0
        self.boss_judgments = []
        self.companions_survived = []
        self.hosts_possessed = 0
        self.anomalies_risked = 0
        self.anomalies_stabilized = 0
        self.flawless_floors = 0
        self.resolved_ending_id = ""

    def record_boss_judgment(self, floor_level, boss_key, choice):
        self.boss_judgments.append({
            "floor": int(floor_level),
            "boss": str(boss_key or "warden"),
            "choice": str(choice or "execute"),
        })

    def record_host_possessed(self):
        self.hosts_possessed += 1

    def record_anomaly_outcome(self, risked=True):
        if risked:
            self.anomalies_risked += 1
        else:
            self.anomalies_stabilized += 1

    def sync_from_run(self, mode_manager=None, oath_manager=None, player=None, flawless_floors=0):
        self.flawless_floors = max(self.flawless_floors, int(flawless_floors or 0))
        if oath_manager is not None:
            self.kept_oaths = max(self.kept_oaths, len(getattr(oath_manager, "active_oaths", ())))
            self.broken_oaths = max(self.broken_oaths, len(getattr(oath_manager, "broken_oaths", ())))
        if mode_manager is not None:
            self.mode_id = str(getattr(mode_manager, "mode_id", self.mode_id) or self.mode_id)
            if self.mode_id == "pact_run":
                self.pact_fidelity = float(getattr(mode_manager, "pact_fidelity", self.pact_fidelity))
                self.pact_contracts_completed = max(
                    self.pact_contracts_completed,
                    int(getattr(mode_manager, "pact_contracts_completed", 0)),
                )
                if getattr(mode_manager, "pact_active", None) is not None and not getattr(mode_manager, "pact_violated_floor", False):
                    self.kept_oaths = max(self.kept_oaths, self.pact_contracts_completed + 1)
                self.broken_oaths = max(self.broken_oaths, int(getattr(mode_manager, "pact_violations_count", 0)))
        if player is not None:
            comps = [c for c in getattr(player, "companions", ()) if getattr(c, "alive", False)]
            self.companions_survived = [str(getattr(c, "npc_key", "ally")) for c in comps]

    def resolve_ending(self):
        spare_cnt = sum(1 for j in self.boss_judgments if j.get("choice") == "spare")
        subjugate_cnt = sum(1 for j in self.boss_judgments if j.get("choice") == "subjugate")
        execute_cnt = sum(1 for j in self.boss_judgments if j.get("choice") == "execute")

        if self.mode_id == "symbiosis" or self.hosts_possessed >= 3:
            eid = "symbiotic_sovereign"
        elif self.mode_id == "abyss_echo" or self.anomalies_risked >= 3:
            eid = "abyssal_resonator"
        elif (
            (self.mode_id == "pact_run" and self.pact_fidelity >= 68.0 and self.broken_oaths == 0)
            or (self.kept_oaths >= 2 and self.broken_oaths == 0)
            or (self.mode_id == "pact_run" and self.pact_contracts_completed >= 2 and self.pact_fidelity >= 55.0)
        ):
            eid = "oathkeeper_ascension"
        elif (
            spare_cnt >= 2
            or (spare_cnt >= 1 and spare_cnt >= execute_cnt and spare_cnt >= subjugate_cnt)
            or (len(self.companions_survived) >= 1 and execute_cnt == 0 and self.broken_oaths == 0)
        ):
            eid = "merciful_dawn"
        else:
            eid = "iron_tyrant"

        self.resolved_ending_id = eid
        return ENDINGS_CATALOG[eid]

    def build_ending_summary(self, lang="ru"):
        ru = str(lang or "ru").lower().startswith("ru")
        spec = self.resolve_ending()
        spare_cnt = sum(1 for j in self.boss_judgments if j.get("choice") == "spare")
        sub_cnt = sum(1 for j in self.boss_judgments if j.get("choice") == "subjugate")
        exe_cnt = sum(1 for j in self.boss_judgments if j.get("choice") == "execute")

        bullets = []
        if self.mode_id == "pact_run":
            bullets.append(
                f"Верность Клятве: {int(round(self.pact_fidelity))}% · Контрактов: {self.pact_contracts_completed}"
                if ru
                else f"Oath Fidelity: {int(round(self.pact_fidelity))}% · Contracts: {self.pact_contracts_completed}"
            )
        if self.boss_judgments:
            bullets.append(
                f"Приговоры Стражам — Пощада: {spare_cnt} · Подчинение: {sub_cnt} · Казнь: {exe_cnt}"
                if ru
                else f"Warden Judgments — Spared: {spare_cnt} · Subjugated: {sub_cnt} · Executed: {exe_cnt}"
            )
        if self.hosts_possessed > 0:
            bullets.append(
                f"Симбиотических вселений: {self.hosts_possessed}"
                if ru
                else f"Symbiotic Possessions: {self.hosts_possessed}"
            )
        if self.anomalies_risked > 0 or self.anomalies_stabilized > 0:
            bullets.append(
                f"Аномалии — Риск x2: {self.anomalies_risked} · Стабилизировано: {self.anomalies_stabilized}"
                if ru
                else f"Anomalies — Risked x2: {self.anomalies_risked} · Stabilized: {self.anomalies_stabilized}"
            )
        if self.companions_survived:
            bullets.append(
                f"Выживших спутников: {len(self.companions_survived)}"
                if ru
                else f"Surviving Companions: {len(self.companions_survived)}"
            )
        if not bullets:
            bullets.append(
                f"Пройдено без урона этажей: {self.flawless_floors} · Присяг: {self.kept_oaths}"
                if ru
                else f"Flawless Floors: {self.flawless_floors} · Kept Oaths: {self.kept_oaths}"
            )

        return {
            "id": spec["id"],
            "title": spec["title_ru" if ru else "title_en"],
            "subtitle": spec["subtitle_ru" if ru else "subtitle_en"],
            "epilogue": spec["epilogue_ru" if ru else "epilogue_en"],
            "reward": spec["reward_ru" if ru else "reward_en"],
            "decisions": bullets,
        }

    def build_ending_cutscene_beats(self, lang="ru", hero_name="WANDERER"):
        ru = str(lang or "ru").lower().startswith("ru")
        summary = self.build_ending_summary(lang)
        dec_line = " | ".join(summary["decisions"][:2])
        return [
            {
                "start": 8.0,
                "end": 78.0,
                "speaker": summary["subtitle"].upper(),
                "side": "target",
                "text": summary["epilogue"],
            },
            {
                "start": 80.0,
                "end": 162.0,
                "speaker": str(hero_name or ("СКИТАЛЕЦ" if ru else "WANDERER")).upper(),
                "side": "hero",
                "text": f"{dec_line}. {summary['reward']}.",
            },
        ]

    def to_dict(self):
        return {
            "mode_id": self.mode_id,
            "kept_oaths": self.kept_oaths,
            "broken_oaths": self.broken_oaths,
            "pact_fidelity": round(float(self.pact_fidelity), 2),
            "pact_contracts_completed": self.pact_contracts_completed,
            "boss_judgments": list(self.boss_judgments),
            "companions_survived": list(self.companions_survived),
            "hosts_possessed": self.hosts_possessed,
            "anomalies_risked": self.anomalies_risked,
            "anomalies_stabilized": self.anomalies_stabilized,
            "flawless_floors": self.flawless_floors,
            "resolved_ending_id": self.resolved_ending_id,
        }

    def from_dict(self, data):
        if not isinstance(data, dict):
            self.reset()
            return
        self.mode_id = str(data.get("mode_id", "classic") or "classic")
        self.kept_oaths = int(data.get("kept_oaths", 0))
        self.broken_oaths = int(data.get("broken_oaths", 0))
        self.pact_fidelity = float(clamp(data.get("pact_fidelity", 60.0), 0.0, 100.0))
        self.pact_contracts_completed = int(data.get("pact_contracts_completed", 0))
        self.boss_judgments = list(data.get("boss_judgments", []))
        self.companions_survived = list(data.get("companions_survived", []))
        self.hosts_possessed = int(data.get("hosts_possessed", 0))
        self.anomalies_risked = int(data.get("anomalies_risked", 0))
        self.anomalies_stabilized = int(data.get("anomalies_stabilized", 0))
        self.flawless_floors = int(data.get("flawless_floors", 0))
        self.resolved_ending_id = str(data.get("resolved_ending_id", "") or "")


# =====================================================================
# 6. GAME MODE MANAGER (STATE MACHINE FOR ALL 4 ALPHA 2.3 MODES)
# =====================================================================

class GameModeManager:
    """Handles runtime mechanics for Pact Run, Dark Trial, Symbiosis, and Abyss Echo."""

    def __init__(self):
        self.reset("classic")

    def reset(self, mode_id="classic"):
        self.mode_id = str(mode_id or "classic")

        # --- Pact Run ---
        self.pact_fidelity = 60.0
        self.pact_active = None
        self.pact_violated_floor = False
        self.pact_violations_count = 0
        self.pact_contracts_completed = 0
        self.pact_milestones = set()
        self.pact_draft_options = []
        self.pact_draft_idx = 0
        self.pact_draft_hover = -1
        self.pact_pending_floor = 1

        # --- Dark Trial ---
        self.boss_trial = None
        self.pending_judgment = None
        self.judgment_idx = 0
        self.judgment_hover = -1
        self.trial_enemy_dmg_mult = 1.0
        self.trial_enemy_hp_mult = 1.0
        self.trial_hostility_shift = 0  # negative = spared calmness, positive = ruthless escalation

        # --- Symbiosis ---
        self.sym_host = None
        self.sym_withdrawal_timer = 0.0
        self.sym_possess_cd = 0.0
        self.sym_possess_count = 0

        # --- Abyss Echo ---
        self.room_anomalies = {}  # {(x,y): {"id", "stabilized", "risk_active", "claimed", "mirror_spawned"}}

    def is_special_mode(self):
        return self.mode_id in ("pact_run", "dark_trial", "symbiosis", "abyss_echo")

    # -----------------------------------------------------------------
    # A. PACT RUN
    # -----------------------------------------------------------------
    def prepare_pact_draft(self, floor_level=1):
        self.pact_pending_floor = int(floor_level)
        # Guarantee tier diversity (one Tier 1, one Tier 2, one Tier 3)
        t1 = [c for c in FLOOR_CONTRACT_POOL if c["tier"] == 1]
        t2 = [c for c in FLOOR_CONTRACT_POOL if c["tier"] == 2]
        t3 = [c for c in FLOOR_CONTRACT_POOL if c["tier"] == 3]
        opts = [
            dict(random.choice(t1)),
            dict(random.choice(t2)),
            dict(random.choice(t3)),
        ]
        self.pact_draft_options = opts
        self.pact_draft_idx = 0
        self.pact_draft_hover = -1
        return opts

    def select_pact_contract(self, idx, players, lang="ru"):
        if not self.pact_draft_options:
            return None
        cidx = int(clamp(idx, 0, len(self.pact_draft_options) - 1))
        chosen = dict(self.pact_draft_options[cidx])
        self.pact_active = chosen
        self.pact_violated_floor = False
        self.pact_draft_options = []
        self.pact_draft_idx = 0

        for cp in (players or ()):
            if cp is None:
                continue
            if chosen.get("dmg_bonus"):
                cp.damage = round(cp.damage + float(chosen["dmg_bonus"]), 2)
            if chosen.get("speed_bonus"):
                cp.speed = round(cp.speed + float(chosen["speed_bonus"]), 2)
            if chosen.get("crit_bonus"):
                cp.crit_chance = min(0.85, float(getattr(cp, "crit_chance", 0.0)) + float(chosen["crit_bonus"]))
            if chosen.get("max_hp_bonus"):
                bonus_hp = int(chosen["max_hp_bonus"])
                cp.max_hp += bonus_hp
                cp.hp = min(cp.max_hp, cp.hp + bonus_hp)
            if chosen.get("soul_hp"):
                cp.soul_hp += int(chosen["soul_hp"])
            if chosen.get("black_hp"):
                cp.black_hp += int(chosen["black_hp"])
            if chosen.get("coins_grant"):
                cp.coins += int(chosen["coins_grant"])
            if chosen.get("fire_delay_mult"):
                cp.fire_delay = max(4.0, round(cp.fire_delay * float(chosen["fire_delay_mult"]), 2))
            if chosen.get("armor_pierce"):
                cp._oath_ap_bonus = float(getattr(cp, "_oath_ap_bonus", 0.0)) + float(chosen["armor_pierce"])
        play_sound("item")
        return chosen

    def check_pact_violation(self, event_name, player, room, floor_level=1, lang="ru"):
        if self.mode_id != "pact_run" or self.pact_active is None or self.pact_violated_floor:
            return None
        rk = self.pact_active.get("rule_key")
        violated = False
        if rk == "no_combat_dash" and event_name == "combat_dash":
            violated = True
        elif rk == "no_bombs" and event_name == "place_bomb":
            violated = True
        elif rk == "no_heal_red" and event_name == "heal_red":
            violated = True
        elif rk == "min_10_coins" and event_name == "coins_update" and int(getattr(player, "coins", 0)) < 10:
            violated = True
        elif rk == "no_active_combat" and event_name == "active_used_combat":
            violated = True

        if not violated:
            return None

        self.pact_violated_floor = True
        self.pact_violations_count += 1
        pen = float(self.pact_active.get("fidelity_penalty", 22.0))
        self.pact_fidelity = clamp(self.pact_fidelity - pen, 0.0, 100.0)

        if player is not None:
            player.damage = max(1.5, round(player.damage - float(self.pact_active.get("dmg_bonus", 0.0)), 2))
            if hasattr(player, "apply_combat_debuff"):
                player.apply_combat_debuff("sealed", 150.0)
                if self.pact_fidelity < 35.0:
                    player.apply_combat_debuff("snared", 120.0)

        from oaths import spawn_oath_punisher
        spawned = 0
        if room is not None:
            spawn_oath_punisher(player, room, floor_level=floor_level)
            spawned += 1
            if self.pact_fidelity < 35.0:
                spawn_oath_punisher(player, room, floor_level=floor_level + 1)
                spawned += 1

        play_sound("hurt")
        ru = str(lang or "ru").lower().startswith("ru")
        return {
            "hdr": "КОНТРАКТ НАРУШЕН!" if ru else "CONTRACT VIOLATED!",
            "sub": (
                f"Верность -{int(pen)}% · Карателей: {spawned}"
                if ru
                else f"Fidelity -{int(pen)}% · Punishers: {spawned}"
            ),
        }

    def on_pact_room_cleared(self, room, players, lang="ru"):
        if self.mode_id != "pact_run" or self.pact_active is None:
            return None
        if self.pact_violated_floor:
            return None

        ru = str(lang or "ru").lower().startswith("ru")
        is_boss = bool(room is not None and getattr(room, "room_type", "") == "boss")
        gain = float(self.pact_active.get("fidelity_gain", 8.0))
        if is_boss:
            gain *= 1.8
            self.pact_contracts_completed += 1
        self.pact_fidelity = clamp(self.pact_fidelity + gain, 0.0, 100.0)

        banner = None
        if self.pact_fidelity >= 75.0 and "m75" not in self.pact_milestones:
            self.pact_milestones.add("m75")
            for cp in (players or ()):
                if cp is not None:
                    cp.damage = round(cp.damage + 1.0, 2)
                    cp.soul_hp += 2
            banner = (
                ("ВЕРНОСТЬ КЛЯТВЕ 75%!" if ru else "OATH FIDELITY 75%!"),
                ("+1.0 Урон и +1 Сердце души" if ru else "+1.0 DMG & +1 Soul Heart"),
            )
        elif self.pact_fidelity >= 95.0 and "m95" not in self.pact_milestones:
            self.pact_milestones.add("m95")
            for cp in (players or ()):
                if cp is not None:
                    cp.crit_chance = min(0.85, float(getattr(cp, "crit_chance", 0.0)) + 0.15)
                    if hasattr(cp, "recharge_active"):
                        cp.recharge_active(full=True)
            if room is not None and len(getattr(room, "pedestals", ())) == 0:
                cx = (PLAYABLE_LEFT + PLAYABLE_RIGHT) // 2
                cy = (PLAYABLE_TOP + PLAYABLE_BOTTOM) // 2
                seen = set(players[0].collected_ids) if players else set()
                room.pedestals.append(ItemPedestal(cx, cy - 28, get_random_item(seen, "passive")))
            banner = (
                ("ВЫСШАЯ СТОЙКОСТЬ 95%!" if ru else "SUPREME FIDELITY 95%!"),
                ("+15% Крит и Дар Хранилища" if ru else "+15% Crit & Vault Boon"),
            )
        return banner

    # -----------------------------------------------------------------
    # B. DARK TRIAL (BOSS TRIALS + MORAL JUDGMENT)
    # -----------------------------------------------------------------
    def start_boss_trial(self, room, floor_level=1, lang="ru"):
        if self.mode_id != "dark_trial" or room is None:
            return None
        cx = (PLAYABLE_LEFT + PLAYABLE_RIGHT) * 0.5
        cy = (PLAYABLE_TOP + PLAYABLE_BOTTOM) * 0.5
        kinds = ("sigil_puzzle", "reaction_traps", "survival_gauntlet")
        kind = kinds[(int(floor_level) - 1) % len(kinds)]

        trial = {
            "kind": kind,
            "completed": False,
            "failed": False,
            "timer": 0.0,
            "step": 0,
            "hits": 0,
            "needed": 3,
            "survive_ticks": 0.0,
            "survive_target": 320.0,
            "sigils": [],
            "ring_x": cx,
            "ring_y": cy,
            "ring_r": 94.0,
            "trap_cd": 0.0,
            "active_node": None,
        }

        if kind == "sigil_puzzle":
            offsets = [(-220.0, -90.0), (220.0, -90.0), (0.0, 125.0)]
            random.shuffle(offsets)
            for idx, (ox, oy) in enumerate(offsets):
                trial["sigils"].append({
                    "order": idx + 1,
                    "x": clamp(cx + ox, PLAYABLE_LEFT + 70, PLAYABLE_RIGHT - 70),
                    "y": clamp(cy + oy, PLAYABLE_TOP + 70, PLAYABLE_BOTTOM - 70),
                    "lit": False,
                })
        elif kind == "reaction_traps":
            trial["active_node"] = {
                "x": cx - 160.0,
                "y": cy,
                "timer": 185.0,
                "max_timer": 185.0,
            }

        self.boss_trial = trial
        return trial

    def _complete_boss_trial(self, trial, room, players, bosses, particles, lang="ru"):
        trial["completed"] = True
        play_sound("item")
        cx = (PLAYABLE_LEFT + PLAYABLE_RIGHT) * 0.5
        cy = (PLAYABLE_TOP + PLAYABLE_BOTTOM) * 0.5
        particles.append(RingParticle(cx, cy, 160, (250, 250, 250), 22, width=3))
        for b in bosses:
            if getattr(b, "alive", False):
                b.weaken_timer = max(float(getattr(b, "weaken_timer", 0.0)), 220.0)
                b.freeze_timer = max(float(getattr(b, "freeze_timer", 0.0)), 140.0)
                sched = getattr(b, "scheduler", None)
                if sched is not None and hasattr(sched, "phase_state"):
                    sched.phase_state = "recovery"
                    sched.phase_timer = max(float(getattr(sched, "phase_timer", 0.0)), 120.0)
                    sched.phase_max = max(float(getattr(sched, "phase_max", 120.0)), 120.0)
                b.take_damage(max(8.0, float(getattr(b, "max_hp", 100.0)) * 0.14))
        if room is not None:
            room.pickups.append(Pickup(cx, cy + 32, "soul_heart"))
        ru = str(lang or "ru").lower().startswith("ru")
        return (
            "ИСПЫТАНИЕ ТЬМЫ ПРОЙДЕНО!" if ru else "DARK TRIAL COMPLETED!",
            "Страж оглушён · Награда за стойкость" if ru else "Warden Staggered · Bonus Drop",
        )

    def update_boss_trial(self, room, players, bosses, particles, dt=1.0, room_took_damage=False, lang="ru"):
        tr_d = self.boss_trial
        if self.mode_id != "dark_trial" or tr_d is None or tr_d.get("completed"):
            return None
        alive_bosses = [b for b in (bosses or ()) if getattr(b, "alive", False)]
        if not alive_bosses:
            return None
        alive_p = [p for p in (players or ()) if p is not None and not p.is_dead()]
        if not alive_p:
            return None

        tr_d["timer"] += dt
        kind = tr_d["kind"]
        if kind == "sigil_puzzle":
            next_ord = tr_d["step"] + 1
            for sig in tr_d["sigils"]:
                if sig["lit"] or sig["order"] != next_ord:
                    continue
                for cp in alive_p:
                    if math.hypot(cp.x - sig["x"], cp.y - sig["y"]) <= cp.radius + 24.0:
                        sig["lit"] = True
                        tr_d["step"] += 1
                        play_sound("door")
                        particles.append(RingParticle(sig["x"], sig["y"], 36, (246, 246, 246), 14, width=2))
                        break
            if tr_d["step"] >= len(tr_d["sigils"]):
                return self._complete_boss_trial(tr_d, room, alive_p, alive_bosses, particles, lang=lang)

        elif kind == "reaction_traps":
            node = tr_d.get("active_node")
            if node is None:
                return None
            node["timer"] -= dt
            hit = False
            for cp in alive_p:
                if math.hypot(cp.x - node["x"], cp.y - node["y"]) <= cp.radius + 26.0:
                    hit = True
                    break
            if hit:
                tr_d["hits"] += 1
                play_sound("pickup")
                particles.append(RingParticle(node["x"], node["y"], 40, (250, 250, 250), 14, width=2))
                if tr_d["hits"] >= tr_d["needed"]:
                    return self._complete_boss_trial(tr_d, room, alive_p, alive_bosses, particles, lang=lang)
                node["x"] = random.uniform(PLAYABLE_LEFT + 90, PLAYABLE_RIGHT - 90)
                node["y"] = random.uniform(PLAYABLE_TOP + 90, PLAYABLE_BOTTOM - 90)
                node["timer"] = 185.0
            elif node["timer"] <= 0.0:
                particles.append(RingParticle(node["x"], node["y"], 64, (220, 220, 220), 16, width=2))
                node["x"] = random.uniform(PLAYABLE_LEFT + 90, PLAYABLE_RIGHT - 90)
                node["y"] = random.uniform(PLAYABLE_TOP + 90, PLAYABLE_BOTTOM - 90)
                node["timer"] = 185.0

        elif kind == "survival_gauntlet":
            rx, ry, rr = tr_d["ring_x"], tr_d["ring_y"], tr_d["ring_r"]
            inside = any(math.hypot(cp.x - rx, cp.y - ry) <= rr + cp.radius * 0.4 for cp in alive_p)
            if inside:
                tr_d["survive_ticks"] += dt
            else:
                tr_d["survive_ticks"] = max(0.0, tr_d["survive_ticks"] - dt * 0.4)
            if tr_d["survive_ticks"] >= tr_d["survive_target"]:
                return self._complete_boss_trial(tr_d, room, alive_p, alive_bosses, particles, lang=lang)
        return None

    def draw_boss_trial_floor(self, surface, time_acc=0.0, font_tiny=None):
        tr_d = self.boss_trial
        if self.mode_id != "dark_trial" or tr_d is None or tr_d.get("completed"):
            return
        kind = tr_d["kind"]
        pulse = 0.5 + 0.5 * math.sin(time_acc * 0.14)
        if kind == "sigil_puzzle":
            next_ord = tr_d["step"] + 1
            pts_chain = [(int(s["x"]), int(s["y"])) for s in tr_d["sigils"]]
            if len(pts_chain) >= 2:
                pygame.draw.aalines(surface, (92, 92, 92), True, pts_chain)
            for sig in tr_d["sigils"]:
                sx, sy = int(sig["x"]), int(sig["y"])
                lit = bool(sig["lit"])
                is_next = sig["order"] == next_ord
                lum = 250 if lit else (232 if is_next else 112)
                rr = 26 + int(4 * pulse if is_next else 0)
                draw_aa_ring(surface, (lum, lum, lum), sx, sy, rr, 2 if (lit or is_next) else 1)
                dia = [(sx, sy - rr - 4), (sx + rr + 4, sy), (sx, sy + rr + 4), (sx - rr - 4, sy)]
                pygame.draw.aalines(surface, (148, 148, 148) if is_next else (84, 84, 84), True, dia)
                if lit:
                    draw_aa_circle(surface, (236, 236, 236), sx, sy, 11)
                if font_tiny is not None:
                    lbl = font_tiny.render(str(sig["order"]), True, (18, 18, 18) if lit else (lum, lum, lum))
                    surface.blit(lbl, (sx - lbl.get_width() // 2, sy - lbl.get_height() // 2))
        elif kind == "reaction_traps":
            node = tr_d.get("active_node")
            if node is not None:
                nx, ny = int(node["x"]), int(node["y"])
                ratio = clamp(node["timer"] / max(1.0, node["max_timer"]), 0.0, 1.0)
                draw_aa_ring(surface, (248, 248, 248), nx, ny, 28, 2)
                draw_aa_ring(surface, (192, 192, 192), nx, ny, int(10 + 36 * ratio), 1)
                for k in range(4):
                    a = time_acc * 0.06 + k * (math.pi * 0.5)
                    pygame.draw.line(surface, (226, 226, 226), (int(nx + math.cos(a) * 18), int(ny + math.sin(a) * 18)), (int(nx + math.cos(a) * 34), int(ny + math.sin(a) * 34)), 2)
                if font_tiny is not None:
                    lbl = font_tiny.render(f"{tr_d['hits']}/{tr_d['needed']}", True, (246, 246, 246))
                    surface.blit(lbl, (nx - lbl.get_width() // 2, ny - lbl.get_height() // 2))
        elif kind == "survival_gauntlet":
            rx, ry, rr = int(tr_d["ring_x"]), int(tr_d["ring_y"]), int(tr_d["ring_r"])
            draw_aa_ring(surface, (228, 228, 228), rx, ry, rr, 2)
            draw_aa_ring(surface, (132, 132, 132), rx, ry, rr + 6, 1)
            prog = clamp(tr_d["survive_ticks"] / max(1.0, tr_d["survive_target"]), 0.0, 1.0)
            draw_aa_ring(surface, (248, 248, 248), rx, ry, max(8, int(rr * prog)), 1)
            for k in range(8):
                a = time_acc * 0.02 + k * (math.pi * 0.25)
                pygame.draw.line(surface, (144, 144, 144), (int(rx + math.cos(a) * (rr - 8)), int(ry + math.sin(a) * (rr - 8))), (int(rx + math.cos(a) * (rr + 6)), int(ry + math.sin(a) * (rr + 6))), 1)

    def prepare_boss_judgment(self, boss_key, floor_level):
        self.pending_judgment = {
            "boss_key": str(boss_key or "monstro"),
            "floor_level": int(floor_level),
        }
        self.judgment_idx = 0
        self.judgment_hover = -1
        return self.pending_judgment

    def apply_boss_judgment(self, choice_idx, player, room, ending_tracker=None, lang="ru"):
        choices = ("spare", "subjugate", "execute")
        c_key = choices[int(clamp(choice_idx, 0, 2))]
        pj = self.pending_judgment or {"boss_key": "monstro", "floor_level": 1}
        floor_lv = int(pj.get("floor_level", 1))
        b_key = str(pj.get("boss_key", "monstro"))
        self.pending_judgment = None

        ru = str(lang or "ru").lower().startswith("ru")
        if ending_tracker is not None:
            ending_tracker.record_boss_judgment(floor_lv, b_key, c_key)

        msg_hdr = ""
        msg_sub = ""
        if c_key == "spare":
            self.trial_hostility_shift -= 1
            if player is not None:
                player.hp = min(player.max_hp, player.hp + 2)
                player.soul_hp += 2
                player.active_effects["shield"] = max(float(player.active_effects.get("shield", 0.0)), 600.0)
            msg_hdr = "СТРАЖ ПОЩАЖЁН" if ru else "WARDEN SPARED"
            msg_sub = "+1 Сердце, +1 Душа и Щит милосердия" if ru else "+1 Heart, +1 Soul & Mercy Shield"
        elif c_key == "subjugate":
            if player is not None:
                player.damage = round(player.damage + 0.6, 2)
                player.soul_hp += 2
                from companion_ai import MAX_COMPANIONS, NpcCompanion, find_free_companion_pos, reindex_companions
                cur_room = getattr(player, "current_room", None)
                active_comps = reindex_companions(player)
                existing_shade = next((c for c in active_comps if c.npc_key == "pale_wanderer"), None)
                if existing_shade is not None:
                    existing_shade.spec = dict(existing_shade.spec)
                    existing_shade.spec["name_ru"] = "Тень Стража"
                    existing_shade.spec["name_en"] = "Warden Shade"
                    existing_shade.spec["dmg_mult"] = max(1.0, float(existing_shade.spec.get("dmg_mult", 0.85)) * (1.05 + 0.05 * floor_lv))
                    existing_shade.spec["spectral"] = True
                    existing_shade.room_ref = cur_room
                else:
                    if len(player.companions) >= MAX_COMPANIONS:
                        player.companions.pop(0)
                    occ = [(c.x, c.y) for c in player.companions if getattr(c, "alive", False)]
                    sx, sy = find_free_companion_pos(player, cur_room, slot_index=len(player.companions), occupied=occ)
                    comp = NpcCompanion(
                        "pale_wanderer",
                        sx,
                        sy,
                        command="guard",
                        slot_index=len(player.companions),
                        room_ref=cur_room,
                    )
                    comp.spec = dict(comp.spec)
                    comp.spec["name_ru"] = "Тень Стража"
                    comp.spec["name_en"] = "Warden Shade"
                    comp.spec["dmg_mult"] = max(1.0, float(comp.spec.get("dmg_mult", 0.85)) * (1.05 + 0.05 * floor_lv))
                    comp.spec["spectral"] = True
                    player.companions.append(comp)
                    reindex_companions(player)
            msg_hdr = "ДУХ ПОДЧИНЁН" if ru else "SPIRIT SUBJUGATED"
            msg_sub = "Призван спектральный Страж-союзник и +0.6 Урон" if ru else "Summoned Spectral Warden Ally & +0.6 DMG"
        else:  # execute
            self.trial_hostility_shift += 1
            self.trial_enemy_hp_mult = min(1.55, self.trial_enemy_hp_mult + 0.12)
            self.trial_enemy_dmg_mult = min(1.45, self.trial_enemy_dmg_mult + 0.08)
            if player is not None:
                player.damage = round(player.damage + 1.6, 2)
                player.crit_chance = min(0.85, float(getattr(player, "crit_chance", 0.0)) + 0.12)
                player.black_hp += 4
                player.coins += 10
            msg_hdr = "ПРИГОВОР: КАЗНЬ" if ru else "VERDICT: EXECUTED"
            msg_sub = "+1.6 Урон, +12% Крит, +2 Чёрных, +10м (Враги злее)" if ru else "+1.6 DMG, +12% Crit, +2 Black, +10c (Foes Fiercer)"

        play_sound("item")
        return {"choice": c_key, "hdr": msg_hdr, "sub": msg_sub}

    # -----------------------------------------------------------------
    # C. SYMBIOSIS
    # -----------------------------------------------------------------
    def try_symbiosis_action(self, player, room, enemies, shots, particles, ending_tracker=None, lang="ru"):
        if self.mode_id != "symbiosis" or player is None or player.is_dead():
            return (False, "")
        ru = str(lang or "ru").lower().startswith("ru")
        if self.sym_possess_cd > 0.0 and self.sym_host is None:
            return (False, "Симбиоз перезаряжается" if ru else "Symbiosis recharging")

        # Find nearest living non-boss enemy within range
        cand = None
        best_d = 155.0
        for e in (enemies or ()):
            if not getattr(e, "alive", False):
                continue
            d = math.hypot(e.x - player.x, e.y - player.y)
            if d <= best_d:
                best_d = d
                cand = e

        if cand is not None:
            # Possess or Swap directly into new host
            prof = _build_host_profile(cand)
            cand.alive = False
            self.sym_host = prof
            self.sym_withdrawal_timer = 0.0
            self.sym_possess_cd = 18.0
            self.sym_possess_count += 1
            if ending_tracker is not None:
                ending_tracker.record_host_possessed()
            player.x = clamp(cand.x, PLAYABLE_LEFT + 22, PLAYABLE_RIGHT - 22)
            player.y = clamp(cand.y, PLAYABLE_TOP + 22, PLAYABLE_BOTTOM - 22)
            player.invuln_timer = max(player.invuln_timer, 32.0)
            particles.append(RingParticle(player.x, player.y, 44, (248, 248, 248), 16, width=2))
            play_sound("teleport")
            h_nm = prof["name_ru"] if ru else prof["name_en"]
            t_nm = prof["trait_ru"] if ru else prof["trait_en"]
            return (True, f"{h_nm} ({t_nm})")

        if self.sym_host is not None:
            # Clean voluntary eject
            old_name = self.sym_host["name_ru"] if ru else self.sym_host["name_en"]
            self.sym_host = None
            self.sym_possess_cd = 20.0
            player.invuln_timer = max(player.invuln_timer, 24.0)
            particles.append(RingParticle(player.x, player.y, 38, (224, 224, 224), 14, width=2))
            play_sound("teleport")
            return (True, f"{'Выход из сосуда' if ru else 'Ejected Host'}: {old_name}")

        return (False, "Нет врага рядом для вселения" if ru else "No enemy nearby to possess")

    def trigger_symbiosis_burst(self, player, room, enemies, shots, particles, lang="ru"):
        if self.mode_id != "symbiosis" or self.sym_host is None or player is None:
            return (False, "")
        ru = str(lang or "ru").lower().startswith("ru")
        if self.sym_host["burst_cd"] > 0.0:
            return (False, "Импульс перезаряжается" if ru else "Host burst cooling down")
        self.sym_host["burst_cd"] = float(self.sym_host.get("burst_max_cd", 110.0))
        bkind = self.sym_host.get("burst_kind", "nova")
        dmg = max(2.5, player.get_effective_damage() * 1.15)
        cnt = 8 if bkind in ("nova", "venom_nova", "iron_ring") else 4
        base_a = player.face_angle
        for i in range(cnt):
            ang = (base_a + i * (math.pi * 2.0 / cnt)) if cnt >= 6 else (base_a + (i - 1.5) * 0.24)
            shots.append(
                Projectile(
                    player.x,
                    player.y,
                    math.cos(ang) * 7.8,
                    math.sin(ang) * 7.8,
                    damage=dmg,
                    max_range=290.0,
                    radius=7.0,
                    homing=bool(self.sym_host.get("homing") or player.has_homing),
                    bouncing=bool(self.sym_host.get("bouncing") or player.has_bouncing),
                    poison=bool(self.sym_host.get("poison") or player.has_poison),
                    spectral=True,
                    owner_x=player.x,
                    owner_y=player.y,
                )
            )
        particles.append(RingParticle(player.x, player.y, 56, (246, 246, 246), 16, width=2))
        play_sound("shoot")
        return (True, "Импульс Симбиоза!" if ru else "Symbiotic Surge!")

    def intercept_symbiosis_damage(self, player, amount=1, particles=None, lang="ru"):
        """If Host is active, absorbs hit first; host reaching 0 causes Forced Ejection + Withdrawal."""
        if self.mode_id != "symbiosis" or self.sym_host is None or player is None:
            return None  # Fall through to normal player damage
        if player.invuln_timer > 0 or player.has_effect("godmode") or player.has_effect("shield"):
            return False

        dmg = max(1, int(amount))
        self.sym_host["hp"] = max(0, int(self.sym_host["hp"]) - dmg)
        player.invuln_timer = 36.0
        player.hurt_flash = 10.0
        play_sound("hurt")
        if particles is not None:
            particles.append(RingParticle(player.x, player.y, 34, (238, 238, 238), 12, width=2))

        if self.sym_host["hp"] <= 0:
            self.sym_host = None
            self.sym_withdrawal_timer = 165.0
            self.sym_possess_cd = 75.0
            # Minor withdrawal shock (avoid lethal blow unless already at 1 total)
            total_hp = player.hp + player.soul_hp + player.black_hp
            if total_hp > 1:
                if player.black_hp > 0:
                    player.black_hp -= 1
                elif player.soul_hp > 0:
                    player.soul_hp -= 1
                elif player.hp > 1:
                    player.hp -= 1
            if particles is not None:
                particles.append(RingParticle(player.x, player.y, 64, (245, 245, 245), 18, width=3))
        return True

    def update_symbiosis(self, player, dt=1.0):
        if self.mode_id != "symbiosis":
            return
        if self.sym_possess_cd > 0.0:
            self.sym_possess_cd = max(0.0, self.sym_possess_cd - dt)
        if self.sym_withdrawal_timer > 0.0:
            self.sym_withdrawal_timer = max(0.0, self.sym_withdrawal_timer - dt)
        if self.sym_host is not None and self.sym_host.get("burst_cd", 0.0) > 0.0:
            self.sym_host["burst_cd"] = max(0.0, self.sym_host["burst_cd"] - dt)

    def draw_symbiosis_player_overlay(self, surface, player, time_acc=0.0):
        if self.mode_id != "symbiosis" or player is None:
            return
        if self.sym_host is not None:
            hx, hy = int(player.x), int(player.y)
            r = int(self.sym_host.get("radius", 16.0))
            draw_aa_ring(surface, (246, 246, 246), hx, hy, r + 9 + int(2 * math.sin(time_acc * 0.2)), 2)
            draw_enemy_visual(surface, self.sym_host["type"], hx, hy, r + 2, age=time_acc * 0.14, flash=(player.hurt_flash > 0))
            return True  # Handled hero visual via possessed host vessel
        if self.sym_withdrawal_timer > 0.0:
            draw_aa_ring(surface, (148, 148, 148), int(player.x), int(player.y), int(player.radius + 7), 1)
        return False

    # -----------------------------------------------------------------
    # D. ABYSS ECHO
    # -----------------------------------------------------------------
    def assign_floor_anomalies(self, rooms, floor_level=1, seed=None):
        self.room_anomalies = {}
        if self.mode_id != "abyss_echo" or not rooms:
            return
        rng = random.Random(f"{seed or 'echo'}:{floor_level}")
        a_keys = list(ANOMALY_CATALOG.keys())
        for coord, rm in sorted(rooms.items()):
            rtype = getattr(rm, "room_type", "normal")
            if rtype in ("start", "shop", "library", "treasure"):
                continue
            if rtype in ("normal", "boss", "miniboss", "curse") and (rtype != "normal" or rng.random() < 0.72):
                ak = rng.choice(a_keys)
                self.room_anomalies[coord] = {
                    "id": ak,
                    "stabilized": False,
                    "risk_active": True,
                    "claimed": False,
                    "mirror_spawned": False,
                }

    def get_room_anomaly(self, coord):
        return self.room_anomalies.get(coord)

    def get_neighbor_forecasts(self, rooms, current_coord, lang="ru"):
        if self.mode_id != "abyss_echo" or not rooms:
            return []
        ru = str(lang or "ru").lower().startswith("ru")
        cx, cy = current_coord
        dirs = (("N", (cx, cy - 1)), ("S", (cx, cy + 1)), ("W", (cx - 1, cy)), ("E", (cx + 1, cy)))
        forecasts = []
        cur_rm = rooms.get(current_coord)
        door_dirs = set(getattr(cur_rm, "doors", {}).keys()) if cur_rm is not None else set()
        for d_name, nb in dirs:
            if d_name not in door_dirs:
                continue
            an = self.room_anomalies.get(nb)
            if an is None:
                continue
            spec = ANOMALY_CATALOG.get(an["id"], {})
            tag = spec.get("short_ru" if ru else "short_en", "?")
            st = "OK" if an.get("stabilized") else tag
            forecasts.append(f"{d_name}:{st}")
        return forecasts

    def on_enter_echo_room(self, coord, room, floor_level=1):
        if self.mode_id != "abyss_echo" or room is None:
            return None
        an = self.room_anomalies.get(coord)
        if an is None or an.get("stabilized") or not an.get("risk_active"):
            return None
        if an["id"] == "mirror_doubles" and not an.get("mirror_spawned") and not getattr(room, "cleared", False):
            an["mirror_spawned"] = True
            cx = (PLAYABLE_LEFT + PLAYABLE_RIGHT) * 0.5
            cy = (PLAYABLE_TOP + PLAYABLE_BOTTOM) * 0.5
            room.enemies.append(create_enemy("mimic_double", cx + 90.0, cy - 40.0, floor_level, getattr(room, "floor_modifier", None)))
        return ANOMALY_CATALOG.get(an["id"])

    def stabilize_current_anomaly(self, coord, player, particles=None, ending_tracker=None, lang="ru"):
        if self.mode_id != "abyss_echo" or player is None:
            return (False, "")
        ru = str(lang or "ru").lower().startswith("ru")
        an = self.room_anomalies.get(coord)
        if an is None:
            return (False, "В зале нет аномалии" if ru else "No anomaly here")
        if an.get("stabilized"):
            return (False, "Уже стабилизировано" if ru else "Already stabilized")
        if player.coins >= 5:
            player.coins -= 5
            cost_lbl = "5м" if ru else "5c"
        elif player.keys >= 1:
            player.keys -= 1
            cost_lbl = "1 кл." if ru else "1 key"
        else:
            return (False, "Нужно 5 монет или 1 ключ" if ru else "Requires 5 coins or 1 key")

        an["stabilized"] = True
        an["risk_active"] = False
        if ending_tracker is not None:
            ending_tracker.record_anomaly_outcome(risked=False)
        if particles is not None:
            particles.append(RingParticle(player.x, player.y, 70, (242, 242, 242), 18, width=2))
        play_sound("haggle_ok")
        spec = ANOMALY_CATALOG.get(an["id"], {})
        anm = spec.get("name_ru" if ru else "name_en", "Anomaly")
        return (True, f"{'Стабилизировано' if ru else 'Stabilized'} ({cost_lbl}): {anm}")

    def on_echo_room_cleared(self, coord, room, player, ending_tracker=None, lang="ru"):
        if self.mode_id != "abyss_echo" or room is None:
            return None
        an = self.room_anomalies.get(coord)
        if an is None or an.get("claimed") or an.get("stabilized") or not an.get("risk_active"):
            return None
        an["claimed"] = True
        if ending_tracker is not None:
            ending_tracker.record_anomaly_outcome(risked=True)
        cx = (PLAYABLE_LEFT + PLAYABLE_RIGHT) // 2
        cy = (PLAYABLE_TOP + PLAYABLE_BOTTOM) // 2
        # Duplicate existing drops or grant bonus double cache
        room.pickups.append(Pickup(cx - 26, cy + 16, random.choice(["nickel", "soul_heart", "key", "bomb"])))
        room.pickups.append(Pickup(cx + 26, cy + 16, random.choice(["coin", "heart", "battery"])))
        ru = str(lang or "ru").lower().startswith("ru")
        return (
            "НАГРАДА АНОМАЛИИ x2!" if ru else "ANOMALY REWARD x2!",
            "Риск Эха Бездны удвоил добычу зала" if ru else "Abyss Echo risk doubled chamber loot",
        )

    # -----------------------------------------------------------------
    # COMBINED STAT & HUD HELPERS
    # -----------------------------------------------------------------
    def apply_player_runtime_modifiers(self, player):
        if player is None:
            return
        player._mode_dmg_mult = 1.0
        player._mode_speed_mult = 1.0
        player._mode_fd_mult = 1.0
        player._mode_flight = False
        player._mode_homing = False
        player._mode_bouncing = False
        player._mode_poison = False

        if self.mode_id == "symbiosis":
            if self.sym_host is not None:
                player._mode_dmg_mult = float(self.sym_host.get("dmg_mult", 1.15))
                player._mode_speed_mult = 1.0 + float(self.sym_host.get("speed_bonus", 0.4)) * 0.14
                player._mode_fd_mult = float(self.sym_host.get("fd_mult", 0.92))
                player._mode_flight = bool(self.sym_host.get("flight", False))
                player._mode_homing = bool(self.sym_host.get("homing", False))
                player._mode_bouncing = bool(self.sym_host.get("bouncing", False))
                player._mode_poison = bool(self.sym_host.get("poison", False))
            elif self.sym_withdrawal_timer > 0.0:
                player._mode_speed_mult = 0.78

    def get_room_sim_dt_mult(self, coord):
        if self.mode_id != "abyss_echo":
            return 1.0
        an = self.room_anomalies.get(coord)
        if an and not an.get("stabilized") and an.get("risk_active") and an.get("id") == "time_surge":
            return 1.28
        return 1.0

    def get_room_lantern_mult(self, coord):
        if self.mode_id != "abyss_echo":
            return 1.0
        an = self.room_anomalies.get(coord)
        if an and not an.get("stabilized") and an.get("risk_active") and an.get("id") == "lantern_darkness":
            return 0.56
        return 1.0

    def get_hud_summary(self, current_coord, rooms, lang="ru"):
        ru = str(lang or "ru").lower().startswith("ru")
        if self.mode_id == "pact_run":
            fid = int(round(self.pact_fidelity))
            if self.pact_active:
                nm = self.pact_active["name_ru" if ru else "name_en"]
                rl = self.pact_active["rule_ru" if ru else "rule_en"]
                st = ("НАРУШЕН" if ru else "BROKEN") if self.pact_violated_floor else ("АКТИВЕН" if ru else "ACTIVE")
                return {
                    "title": f"{'ВЕРНОСТЬ КЛЯТВЕ' if ru else 'OATH FIDELITY'}: {fid}% [{st}]",
                    "line": f"{nm}: {rl}",
                    "ratio": self.pact_fidelity / 100.0,
                }
            return {
                "title": f"{'ВЕРНОСТЬ КЛЯТВЕ' if ru else 'OATH FIDELITY'}: {fid}%",
                "line": "Ожидание контракта яруса" if ru else "Awaiting floor contract",
                "ratio": self.pact_fidelity / 100.0,
            }

        if self.mode_id == "dark_trial":
            tr_d = self.boss_trial
            if tr_d is not None and not tr_d.get("completed"):
                k = tr_d["kind"]
                if k == "sigil_puzzle":
                    msg = f"{'Руны пола' if ru else 'Floor Sigils'}: {tr_d['step']}/{len(tr_d['sigils'])}"
                    ratio = tr_d["step"] / max(1, len(tr_d["sigils"]))
                elif k == "reaction_traps":
                    msg = f"{'Печати реакции' if ru else 'Reaction Seals'}: {tr_d['hits']}/{tr_d['needed']}"
                    ratio = tr_d["hits"] / max(1, tr_d["needed"])
                else:
                    pct = int(100 * clamp(tr_d["survive_ticks"] / max(1.0, tr_d["survive_target"]), 0.0, 1.0))
                    msg = f"{'Кольцо Стойкости' if ru else 'Rift Survival'}: {pct}%"
                    ratio = pct / 100.0
                return {
                    "title": "ИСПЫТАНИЕ ТЬМЫ" if ru else "DARK TRIAL",
                    "line": msg,
                    "ratio": ratio,
                }
            return {
                "title": "СУД ТЬМЫ" if ru else "TRIAL OF DARKNESS",
                "line": (
                    f"Исход битв · Сдвиг: {self.trial_hostility_shift:+d}"
                    if ru
                    else f"Warden Judgments · Shift: {self.trial_hostility_shift:+d}"
                ),
                "ratio": None,
            }

        if self.mode_id == "symbiosis":
            if self.sym_host is not None:
                hnm = self.sym_host["name_ru" if ru else "name_en"]
                trt = self.sym_host["trait_ru" if ru else "trait_en"]
                hp, mhp = self.sym_host["hp"], max(1, self.sym_host["max_hp"])
                return {
                    "title": f"{'НОСИТЕЛЬ' if ru else 'HOST'}: {hnm} ({hp}/{mhp})",
                    "line": f"[V] {'Смена/Выход' if ru else 'Swap/Eject'} · [H] {'Импульс' if ru else 'Surge'} · {trt}",
                    "ratio": hp / float(mhp),
                }
            if self.sym_withdrawal_timer > 0.0:
                sec = int(math.ceil(self.sym_withdrawal_timer / 60.0))
                return {
                    "title": f"{'ЛОМКА СИМБИОЗА' if ru else 'HOST WITHDRAWAL'} ({sec}s)",
                    "line": "[V] Вселиться в ослабленного врага" if ru else "[V] Possess nearby enemy",
                    "ratio": 0.0,
                }
            return {
                "title": "СИМБИОЗ: ГОТОВ" if ru else "SYMBIOSIS: READY",
                "line": "[V] Вселиться в врага · Черты + Реликвии" if ru else "[V] Possess enemy · Traits + Relics",
                "ratio": 1.0 if self.sym_possess_cd <= 0.0 else 0.35,
            }

        if self.mode_id == "abyss_echo":
            an = self.room_anomalies.get(current_coord)
            nb = self.get_neighbor_forecasts(rooms, current_coord, lang=lang)
            nb_str = (" · " + " ".join(nb[:3])) if nb else ""
            if an is not None:
                spec = ANOMALY_CATALOG.get(an["id"], {})
                anm = spec.get("name_ru" if ru else "name_en", "Anomaly")
                if an.get("stabilized"):
                    return {
                        "title": f"{'ЭХО СТАБИЛЬНО' if ru else 'ECHO STABLE'}: {anm}",
                        "line": f"{'Аномалия снята' if ru else 'Anomaly cleared'}{nb_str}",
                        "ratio": 0.0,
                    }
                return {
                    "title": f"{'АНОМАЛИЯ (x2 ЛУТ)' if ru else 'ANOMALY (x2 LOOT)'}: {anm}",
                    "line": f"[H] {'Стабилиз. (5м/1кл)' if ru else 'Stabilize (5c/1k)'}{nb_str}",
                    "ratio": 1.0,
                }
            return {
                "title": "ЭХО БЕЗДНЫ" if ru else "ABYSS ECHO",
                "line": (f"{'Прогноз' if ru else 'Forecast'}:{nb_str}" if nb_str else ("Безопасный зал" if ru else "Calm chamber")),
                "ratio": None,
            }

        return None

    # -----------------------------------------------------------------
    # SERIALIZATION
    # -----------------------------------------------------------------
    def to_dict(self):
        anomalies_ser = {}
        for k, v in self.room_anomalies.items():
            try:
                anomalies_ser[f"{int(k[0])},{int(k[1])}"] = dict(v)
            except Exception:
                pass
        return {
            "mode_id": self.mode_id,
            "pact_fidelity": round(float(self.pact_fidelity), 2),
            "pact_active": dict(self.pact_active) if self.pact_active else None,
            "pact_violated_floor": bool(self.pact_violated_floor),
            "pact_violations_count": int(self.pact_violations_count),
            "pact_contracts_completed": int(self.pact_contracts_completed),
            "pact_milestones": sorted(self.pact_milestones),
            "trial_enemy_dmg_mult": float(self.trial_enemy_dmg_mult),
            "trial_enemy_hp_mult": float(self.trial_enemy_hp_mult),
            "trial_hostility_shift": int(self.trial_hostility_shift),
            "sym_host": dict(self.sym_host) if self.sym_host else None,
            "sym_withdrawal_timer": float(self.sym_withdrawal_timer),
            "sym_possess_cd": float(self.sym_possess_cd),
            "sym_possess_count": int(self.sym_possess_count),
            "room_anomalies": anomalies_ser,
        }

    def from_dict(self, data):
        if not isinstance(data, dict):
            self.reset()
            return
        self.reset(data.get("mode_id", "classic"))
        self.pact_fidelity = float(clamp(data.get("pact_fidelity", 60.0), 0.0, 100.0))
        self.pact_active = dict(data["pact_active"]) if isinstance(data.get("pact_active"), dict) else None
        self.pact_violated_floor = bool(data.get("pact_violated_floor", False))
        self.pact_violations_count = int(data.get("pact_violations_count", 0))
        self.pact_contracts_completed = int(data.get("pact_contracts_completed", 0))
        self.pact_milestones = set(data.get("pact_milestones", ()))
        self.trial_enemy_dmg_mult = float(clamp(data.get("trial_enemy_dmg_mult", 1.0), 0.5, 2.5))
        self.trial_enemy_hp_mult = float(clamp(data.get("trial_enemy_hp_mult", 1.0), 0.5, 2.5))
        self.trial_hostility_shift = int(data.get("trial_hostility_shift", 0))
        self.sym_host = dict(data["sym_host"]) if isinstance(data.get("sym_host"), dict) else None
        self.sym_withdrawal_timer = float(clamp(data.get("sym_withdrawal_timer", 0.0), 0.0, 600.0))
        self.sym_possess_cd = float(clamp(data.get("sym_possess_cd", 0.0), 0.0, 300.0))
        self.sym_possess_count = int(data.get("sym_possess_count", 0))
        raw_an = data.get("room_anomalies")
        if isinstance(raw_an, dict):
            for k_str, val in raw_an.items():
                if not isinstance(val, dict):
                    continue
                try:
                    parts = str(k_str).split(",")
                    self.room_anomalies[(int(parts[0]), int(parts[1]))] = dict(val)
                except Exception:
                    pass
