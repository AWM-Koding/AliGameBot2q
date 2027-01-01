"""
Kaldor RPG — 100% Tugmalar Orqali O'ynaladigan Telegram Bot (aiogram v3 + aiosqlite)
WebApp shart emas! O'yinchilar faqat pastki menyu (ReplyKeyboard) va inline tugmalar
orqali jang, jahon boss reydi, do'kon, bozor, inventar, kunlik vazifa, qishloq va
admin paneldan to'liq foydalanadi.

O'rnatish va ishga tushirish:
  pip install "aiogram>=3.4,<4" aiosqlite python-dotenv
  # .env fayliga yozing:
  #   BOT_TOKEN=8510874992:AAGb-hb_Ml03AFScVvtMmYMn5TiZ9GHt4_E
  #   ADMIN_IDS=8480810553
  #   DB_PATH=kaldor.db
  sqlite3 kaldor.db < schema.sql
  python bot.py
"""
import asyncio
import datetime
import json
import logging
import os
import random
import time
import uuid
import aiosqlite
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.types import (
    BotCommand,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
)

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
DB_PATH = os.getenv("DB_PATH", "kaldor.db").strip() or "kaldor.db"
ADMIN_IDS = {
    int(x.strip())
    for x in os.getenv("ADMIN_IDS", "").split(",")
    if x.strip().isdigit()
}

router = Router()

# Admin tugmalari uchun vaqtinchalik holat: admin_id -> {"mode": str, "target_id": int | None}
PENDING_ADMIN: dict[int, dict] = {}

CLASS_LABELS = {
    "knight": "🛡 Ritsar",
    "archer": "🏹 Kamonchi",
    "mage": "🔮 Sehrgar",
}

SLOT_LABELS = {
    "weapon": "⚔️ Qurol",
    "armor": "🛡 Zirh",
    "helm": "🪖 Dubulg‘a",
    "relic": "💎 Tumor",
    "consumable": "🧪 Dori",
}

SLOT_COLUMN = {
    "weapon": "equipped_weapon",
    "armor": "equipped_armor",
    "helm": "equipped_helm",
    "relic": "equipped_relic",
}

CLASS_BASE_STATS = {
    "knight": {"max_hp": 220, "max_mp": 70, "atk": 24, "def": 16, "crit": 12},
    "archer": {"max_hp": 185, "max_mp": 85, "atk": 27, "def": 11, "crit": 20},
    "mage": {"max_hp": 165, "max_mp": 130, "atk": 30, "def": 9, "crit": 16},
}

DAILY_QUESTS = [
    {"id": "q_slay_5", "label": "5 ta yirtqich mag‘lub eting", "field": "monsters_slain", "goal": 5, "gold": 180, "xp": 140},
    {"id": "q_boss_500", "label": "Jahon bossga 500 zarar bering", "field": "boss_damage", "goal": 500, "gold": 240, "xp": 180},
    {"id": "q_trade_1", "label": "Bozorda 1 ta savdo qiling", "field": "trades_done", "goal": 1, "gold": 150, "xp": 110},
]

# ── Yordamchi funksiyalar ─────────────────────────────────────────────────────
def is_admin(user_id: int | None) -> bool:
    return bool(user_id is not None and user_id in ADMIN_IDS)

def parse_int(raw: str) -> int | None:
    try:
        return int(raw.strip())
    except (TypeError, ValueError):
        return None

def xp_for_level(level: int) -> int:
    return int(round(120 + (level - 1) * 95 + ((level - 1) ** 1.45) * 45))

def today_key() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")

def format_utc(ts: int, fmt: str = "%m-%d %H:%M UTC") -> str:
    return datetime.datetime.fromtimestamp(ts, tz=datetime.timezone.utc).strftime(fmt)

def bar(current: int, total: int, size: int = 10) -> str:
    total = max(1, total)
    filled = max(0, min(size, int(round((current / total) * size))))
    return "█" * filled + "░" * (size - filled)

def reply_menu_kb(user_id: int | None) -> ReplyKeyboardMarkup:
    rows = [
        [KeyboardButton(text="⚔️ Jang"), KeyboardButton(text="🐉 Jahon Boss")],
        [KeyboardButton(text="👤 Profil"), KeyboardButton(text="🎒 Inventar")],
        [KeyboardButton(text="🧪 Davolanish"), KeyboardButton(text="🛒 Do‘kon")],
        [KeyboardButton(text="🏪 Bozor"), KeyboardButton(text="🏆 Reyting")],
        [KeyboardButton(text="📅 Kunlik vazifa"), KeyboardButton(text="🏰 Qishloq")],
    ]
    if is_admin(user_id):
        rows.append([KeyboardButton(text="🛡 Admin panel")])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True, is_persistent=True)

async def safe_edit_or_send(target: Message | CallbackQuery, text: str, reply_markup: InlineKeyboardMarkup | None = None):
    if isinstance(target, CallbackQuery) and isinstance(target.message, Message):
        try:
            await target.message.edit_text(text, reply_markup=reply_markup)
            return
        except TelegramBadRequest as exc:
            if "message is not modified" in str(exc).lower():
                return
        await target.message.answer(text, reply_markup=reply_markup)
    elif isinstance(target, Message):
        await target.answer(text, reply_markup=reply_markup)

async def init_db_defaults():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("PRAGMA foreign_keys = ON")
        async with db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='players'"
        ) as cur:
            if not await cur.fetchone():
                raise RuntimeError(
                    f"Baza '{DB_PATH}' yaratilmagan. Avval ishga tushiring: sqlite3 {DB_PATH} < schema.sql"
                )
        await db.execute(
            """INSERT OR IGNORE INTO world_boss_state (id, monster_id, current_hp, max_hp, wave, updated_at)
               VALUES (1, 'boss_ash_wyvern', 4500, 4500, 1, ?)""",
            (int(time.time()),),
        )
        await db.commit()

async def log_action(
    db: aiosqlite.Connection,
    telegram_id: int,
    category: str,
    action: str,
    summary: str,
    actor_id: str | None = None,
    delta: dict | None = None,
):
    await db.execute(
        """INSERT INTO player_logs (telegram_id, category, action, summary, delta, actor_id, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (
            int(telegram_id),
            category[:32],
            action[:48],
            summary[:240],
            json.dumps(delta) if delta is not None else None,
            actor_id,
            int(time.time()),
        ),
    )

async def get_moderation(db: aiosqlite.Connection, tg_id: int) -> dict:
    async with db.execute(
        "SELECT banned, ban_reason, muted_until, mute_reason, warnings FROM player_moderation WHERE telegram_id = ?",
        (tg_id,),
    ) as cur:
        row = await cur.fetchone()
    if not row:
        return {"banned": 0, "ban_reason": "", "muted_until": None, "mute_reason": "", "warnings": 0}
    return dict(row)

async def ensure_player(db: aiosqlite.Connection, tg_id: int, username: str):
    clean_name = (username or "Sayohatchi").strip()[:20] or "Sayohatchi"
    async with db.execute("SELECT * FROM players WHERE telegram_id = ?", (tg_id,)) as cur:
        row = await cur.fetchone()
    if row:
        return row
    now = int(time.time())
    await db.execute(
        """INSERT INTO players (
             telegram_id, username, equipped_weapon, equipped_armor, equipped_helm, equipped_relic,
             last_village_claim, updated_at
           )
           VALUES (?, ?, 'wpn_rust_blade', 'arm_tunic', 'hlm_hood', 'rel_pebble', ?, ?)""",
        (tg_id, clean_name, now, now),
    )
    await db.execute("INSERT OR IGNORE INTO inventory (telegram_id, item_id, qty) VALUES (?, 'pot_hp_sm', 4)", (tg_id,))
    await db.execute("INSERT OR IGNORE INTO inventory (telegram_id, item_id, qty) VALUES (?, 'pot_mp_sm', 3)", (tg_id,))
    await db.execute("INSERT OR IGNORE INTO player_moderation (telegram_id, updated_at) VALUES (?, ?)", (tg_id, now))
    await log_action(db, tg_id, "session", "register", f"Yangi qahramon qo'shildi: {clean_name}")
    await db.commit()
    async with db.execute("SELECT * FROM players WHERE telegram_id = ?", (tg_id,)) as cur:
        return await cur.fetchone()

async def compute_effective_stats(db: aiosqlite.Connection, p) -> dict:
    atk = p["atk"]
    defense = p["def"]
    max_hp = p["max_hp"]
    max_mp = p["max_mp"]
    crit = p["crit"]
    eq_ids = [p["equipped_weapon"], p["equipped_armor"], p["equipped_helm"], p["equipped_relic"]]
    for iid in eq_ids:
        if not iid:
            continue
        async with db.execute(
            "SELECT bonus_atk, bonus_def, bonus_hp, bonus_mp, bonus_crit FROM items WHERE id = ?",
            (iid,),
        ) as cur:
            it = await cur.fetchone()
        if it:
            atk += it["bonus_atk"]
            defense += it["bonus_def"]
            max_hp += it["bonus_hp"]
            max_mp += it["bonus_mp"]
            crit += it["bonus_crit"]
    return {
        "atk": atk,
        "def": defense,
        "max_hp": max_hp,
        "max_mp": max_mp,
        "crit": min(85, crit),
    }

# ── O'yin ekranlari ───────────────────────────────────────────────────────────
async def show_profile(target: Message | CallbackQuery, user_id: int, first_name: str):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        p = await ensure_player(db, user_id, first_name)
        st = await compute_effective_stats(db, p)
        eq_names = {}
        for slot, col in SLOT_COLUMN.items():
            iid = p[col]
            if iid:
                async with db.execute("SELECT name FROM items WHERE id = ?", (iid,)) as cur:
                    row = await cur.fetchone()
                eq_names[slot] = row["name"] if row else iid
            else:
                eq_names[slot] = "Bo‘sh"

    need_xp = xp_for_level(p["level"])
    text = (
        f"👤 {p['username']}  (ID: {user_id})\n"
        f"Sinf: {CLASS_LABELS.get(p['hero_class'], p['hero_class'])} · Lv {p['level']}\n"
        f"XP: [{bar(p['xp'], need_xp)}] {p['xp']}/{need_xp}\n"
        f"❤️ HP: {min(p['hp'], st['max_hp'])}/{st['max_hp']}  |  💧 MP: {min(p['mp'], st['max_mp'])}/{st['max_mp']}\n"
        f"⚔️ ATK: {st['atk']}  |  🛡 DEF: {st['def']}  |  💥 CRIT: {st['crit']}%\n"
        f"💰 Oltin: {p['gold']:,}  |  ✨ Bo‘sh ball: {p['stat_points']}\n"
        f"🐉 Boss zarari: {p['boss_damage']:,}  |  ☠️ Yirtqichlar: {p['monsters_slain']}\n\n"
        f"Kiyilgan jihozlar:\n"
        f"• Qurol: {eq_names['weapon']}\n"
        f"• Zirh: {eq_names['armor']}\n"
        f"• Dubulg‘a: {eq_names['helm']}\n"
        f"• Tumor: {eq_names['relic']}"
    )
    rows = []
    if p["stat_points"] > 0:
        rows.append([
            InlineKeyboardButton(text="+ATK", callback_data="stat:atk"),
            InlineKeyboardButton(text="+DEF", callback_data="stat:def"),
            InlineKeyboardButton(text="+HP", callback_data="stat:hp"),
            InlineKeyboardButton(text="+CRIT", callback_data="stat:crit"),
        ])
    rows.append([
        InlineKeyboardButton(text="💤 Dam olish (HP/MP 100%)", callback_data="act:rest"),
        InlineKeyboardButton(text="🔄 Sinfni tanlash", callback_data="cls:menu"),
    ])
    rows.append([
        InlineKeyboardButton(text="⚔️ Jang", callback_data="act:battle"),
        InlineKeyboardButton(text="🎒 Inventar", callback_data="act:inv"),
    ])
    await safe_edit_or_send(target, text, InlineKeyboardMarkup(inline_keyboard=rows))

async def show_class_menu(target: Message | CallbackQuery):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🛡 Ritsar (Kuchli HP/DEF)", callback_data="cls:set:knight")],
        [InlineKeyboardButton(text="🏹 Kamonchi (Yuqori CRIT)", callback_data="cls:set:archer")],
        [InlineKeyboardButton(text="🔮 Sehrgar (Katta ATK/MP)", callback_data="cls:set:mage")],
        [InlineKeyboardButton(text="⬅️ Profilga qaytish", callback_data="act:profile")],
    ])
    await safe_edit_or_send(target, "Qahramon sinfini tanlang:", kb)

async def run_battle(target: Message | CallbackQuery, user_id: int, first_name: str):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        p = await ensure_player(db, user_id, first_name)
        mod = await get_moderation(db, user_id)
        if mod["banned"]:
            await safe_edit_or_send(target, f"🚫 Akkauntingiz bloklangan. Sabab: {mod['ban_reason'] or 'Admin qarori'}")
            return
        st = await compute_effective_stats(db, p)
        cur_hp = min(p["hp"], st["max_hp"])
        if cur_hp <= 15:
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🧪 Davolanish", callback_data="act:heal"), InlineKeyboardButton(text="💤 Dam olish", callback_data="act:rest")]
            ])
            await safe_edit_or_send(target, f"❤️ HP juda kam ({cur_hp}/{st['max_hp']}). Avval davolaning yoki dam oling!", kb)
            return

        async with db.execute(
            "SELECT * FROM monsters WHERE is_boss = 0 AND level <= ? ORDER BY RANDOM() LIMIT 1",
            (p["level"] + 2,),
        ) as cur:
            mon = await cur.fetchone()
        if not mon:
            await safe_edit_or_send(target, "Bazada yirtqich topilmadi. Avval schema.sql yuklang.")
            return

        is_crit = random.randint(1, 100) <= st["crit"]
        dmg_out = max(12, int((st["atk"] * random.uniform(1.8, 2.7) * (1.75 if is_crit else 1.0)) - mon["def"] * 0.6))
        dmg_in = max(4, int(mon["atk"] * random.uniform(0.55, 1.05) - st["def"] * 0.55))
        won = dmg_out >= mon["max_hp"] * 0.35 or cur_hp > dmg_in

        now = int(time.time())
        if won:
            new_xp = p["xp"] + mon["xp_reward"]
            new_lv = p["level"]
            stat_pts = p["stat_points"]
            while new_xp >= xp_for_level(new_lv):
                new_xp -= xp_for_level(new_lv)
                new_lv += 1
                stat_pts += 3
            new_gold = p["gold"] + mon["gold_reward"]
            new_hp = max(1, min(st["max_hp"], cur_hp - dmg_in + 10))
            new_mp = min(st["max_mp"], p["mp"] + 8)
            drop_text = ""
            if random.random() < 0.32:
                async with db.execute(
                    "SELECT id, name FROM items WHERE level_req <= ? ORDER BY RANDOM() LIMIT 1",
                    (p["level"] + 1,),
                ) as cur:
                    drop = await cur.fetchone()
                if drop:
                    await db.execute(
                        """INSERT INTO inventory (telegram_id, item_id, qty) VALUES (?, ?, 1)
                           ON CONFLICT(telegram_id, item_id) DO UPDATE SET qty = qty + 1""",
                        (user_id, drop["id"]),
                    )
                    drop_text = f"\n🎁 O‘lja tushdi: {drop['name']}"
            await db.execute(
                """UPDATE players SET xp=?, level=?, gold=?, hp=?, mp=?, stat_points=?,
                   monsters_slain=monsters_slain+1, updated_at=? WHERE telegram_id=?""",
                (new_xp, new_lv, new_gold, new_hp, new_mp, stat_pts, now, user_id),
            )
            await db.execute(
                """INSERT INTO daily_progress (telegram_id, date_key, monsters_slain)
                   VALUES (?, ?, 1)
                   ON CONFLICT(telegram_id, date_key) DO UPDATE SET monsters_slain=monsters_slain+1""",
                (user_id, today_key()),
            )
            await log_action(
                db, user_id, "combat", "monster_win",
                f"Mag‘lub etildi: {mon['name']} (Lv {mon['level']})",
                delta={"gold": mon["gold_reward"], "xp": mon["xp_reward"]},
            )
            await db.commit()
            crit_tag = "💥 CRIT! " if is_crit else ""
            lv_note = f"\n🎉 Yangi daraja! Lv {new_lv} (+3 stat ball)" if new_lv > p["level"] else ""
            text = (
                f"⚔️ G‘alaba! {mon['name']} (Lv {mon['level']}) yengildi!\n"
                f"{crit_tag}Sizning zarbangiz: {dmg_out}  |  Olingan zarar: -{dmg_in}\n"
                f"Mukofot: +{mon['xp_reward']} XP · +{mon['gold_reward']} Oltin{drop_text}{lv_note}\n"
                f"❤️ HP: {new_hp}/{st['max_hp']}  |  💧 MP: {new_mp}/{st['max_mp']}"
            )
        else:
            new_hp = max(1, cur_hp - dmg_in)
            await db.execute("UPDATE players SET hp=?, updated_at=? WHERE telegram_id=?", (new_hp, now, user_id))
            await db.commit()
            text = (
                f"💀 {mon['name']} (Lv {mon['level']}) ustun keldi!\n"
                f"Olingan zarar: -{dmg_in}  |  ❤️ HP: {new_hp}/{st['max_hp']}\n"
                f"Davolaning yoki kuchliroq jihoz kiyib qayta urinib ko‘ring."
            )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⚔️ Yana jang", callback_data="act:battle"), InlineKeyboardButton(text="🧪 Davolanish", callback_data="act:heal")],
        [InlineKeyboardButton(text="👤 Profil", callback_data="act:profile"), InlineKeyboardButton(text="🐉 Jahon Boss", callback_data="act:raid_view")],
    ])
    await safe_edit_or_send(target, text, kb)

async def show_boss(target: Message | CallbackQuery, user_id: int, first_name: str, extra_line: str = ""):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        p = await ensure_player(db, user_id, first_name)
        st = await compute_effective_stats(db, p)
        async with db.execute("SELECT * FROM world_boss_state WHERE id = 1") as cur:
            boss = await cur.fetchone()
        if not boss:
            await db.execute(
                "INSERT INTO world_boss_state (id, monster_id, current_hp, max_hp, wave, updated_at) VALUES (1, 'boss_ash_wyvern', 4500, 4500, 1, ?)",
                (int(time.time()),),
            )
            await db.commit()
            async with db.execute("SELECT * FROM world_boss_state WHERE id = 1") as cur:
                boss = await cur.fetchone()
        async with db.execute(
            """SELECT p.username, SUM(r.damage) AS total
               FROM raid_damage_log r JOIN players p ON p.telegram_id = r.telegram_id
               WHERE r.wave = ? GROUP BY r.telegram_id ORDER BY total DESC LIMIT 5""",
            (boss["wave"],),
        ) as cur:
            top = await cur.fetchall()

    top_lines = [f"  {i+1}. {r['username']} — {r['total']:,}" for i, r in enumerate(top)] or ["  Hali hech kim zarba bermadi"]
    head = (extra_line + "\n\n") if extra_line else ""
    text = (
        f"{head}🐉 JAHON BOSS — To‘lqin #{boss['wave']} ({boss['monster_id']})\n"
        f"HP: [{bar(boss['current_hp'], boss['max_hp'], 12)}] {boss['current_hp']:,}/{boss['max_hp']:,}\n"
        f"💧 Sizning MP: {min(p['mp'], st['max_mp'])}/{st['max_mp']}\n\n"
        f"🏆 Ushbu to‘lqindagi eng kuchlilar:\n" + "\n".join(top_lines)
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⚡ Zarba berish", callback_data="raid:hit"), InlineKeyboardButton(text="💥 Kuchli (15 MP)", callback_data="raid:power")],
        [InlineKeyboardButton(text="🧪 Davolanish", callback_data="act:heal"), InlineKeyboardButton(text="🔄 Yangilash", callback_data="act:raid_view")],
    ])
    await safe_edit_or_send(target, text, kb)

async def run_raid_hit(target: Message | CallbackQuery, user_id: int, first_name: str, power: bool = False):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        p = await ensure_player(db, user_id, first_name)
        mod = await get_moderation(db, user_id)
        if mod["banned"]:
            await safe_edit_or_send(target, f"🚫 Akkauntingiz bloklangan. Sabab: {mod['ban_reason'] or 'Admin qarori'}")
            return
        if power and p["mp"] < 15:
            await show_boss(target, user_id, first_name, "💧 Kuchli zarba uchun kamida 15 MP kerak!")
            return
        st = await compute_effective_stats(db, p)
        async with db.execute("SELECT * FROM world_boss_state WHERE id = 1") as cur:
            boss = await cur.fetchone()
        if not boss:
            await db.execute(
                "INSERT INTO world_boss_state (id, monster_id, current_hp, max_hp, wave, updated_at) VALUES (1, 'boss_ash_wyvern', 4500, 4500, 1, ?)",
                (int(time.time()),),
            )
            await db.commit()
            async with db.execute("SELECT * FROM world_boss_state WHERE id = 1") as cur:
                boss = await cur.fetchone()

        is_crit = random.randint(1, 100) <= (st["crit"] + (12 if power else 0))
        mult = 2.0 if power else 1.2
        hit = max(10, int((st["atk"] * random.uniform(mult - 0.15, mult + 0.3)) * (1.85 if is_crit else 1.0)))
        new_hp = max(0, boss["current_hp"] - hit)
        new_mp = max(0, p["mp"] - (15 if power else 0))
        now = int(time.time())
        await db.execute("INSERT INTO raid_damage_log (wave, telegram_id, damage, created_at) VALUES (?, ?, ?, ?)", (boss["wave"], user_id, hit, now))
        await db.execute(
            "UPDATE players SET boss_damage = boss_damage + ?, xp = xp + ?, mp = ?, updated_at = ? WHERE telegram_id = ?",
            (hit, max(10, hit // 4), new_mp, now, user_id),
        )
        await db.execute(
            """INSERT INTO daily_progress (telegram_id, date_key, boss_damage)
               VALUES (?, ?, ?)
               ON CONFLICT(telegram_id, date_key) DO UPDATE SET boss_damage=boss_damage+?""",
            (user_id, today_key(), hit, hit),
        )
        if new_hp == 0:
            next_wave = boss["wave"] + 1
            next_max = int(4500 * (1 + next_wave * 0.25))
            await db.execute("UPDATE world_boss_state SET current_hp=?, max_hp=?, wave=?, updated_at=? WHERE id=1", (next_max, next_max, next_wave, now))
            await db.execute("UPDATE players SET gold = gold + 400 WHERE telegram_id = ?", (user_id,))
            await log_action(db, user_id, "combat", "boss_kill", f"Jahon boss (to‘lqin {boss['wave']}) yengildi", delta={"gold": 400, "dmg": hit})
            msg_line = f"🏆 HAL QILUVCHI ZARBA ({hit})! Jahon Boss mag‘lub etildi! +400 Oltin. To‘lqin #{next_wave} boshlandi!"
        else:
            await db.execute("UPDATE world_boss_state SET current_hp=?, updated_at=? WHERE id=1", (new_hp, now))
            await log_action(db, user_id, "combat", "boss_hit", f"Bossga {hit} zarar", delta={"dmg": hit})
            tag = "💥 CRIT " if is_crit else ("🔥 KUCHLI " if power else "⚡ ")
            msg_line = f"{tag}Bossga {hit:,} zarar yetkazdingiz!"
        await db.commit()
    await show_boss(target, user_id, first_name, msg_line)

async def run_heal(target: Message | CallbackQuery, user_id: int, first_name: str):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        p = await ensure_player(db, user_id, first_name)
        st = await compute_effective_stats(db, p)
        async with db.execute(
            """SELECT inv.item_id, inv.qty, i.name, i.heal_hp, i.heal_mp
               FROM inventory inv JOIN items i ON i.id = inv.item_id
               WHERE inv.telegram_id = ? AND inv.qty > 0 AND (i.heal_hp > 0 OR i.heal_mp > 0)
               ORDER BY i.heal_hp DESC LIMIT 1""",
            (user_id,),
        ) as cur:
            pot = await cur.fetchone()
        if not pot:
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🛒 Dori sotib olish", callback_data="shop:cat:consumable")],
                [InlineKeyboardButton(text="💤 Bepul dam olish", callback_data="act:rest")],
            ])
            await safe_edit_or_send(target, "Inventarda shifo dorisi yo‘q.", kb)
            return
        new_hp = min(st["max_hp"], p["hp"] + pot["heal_hp"])
        new_mp = min(st["max_mp"], p["mp"] + pot["heal_mp"])
        await db.execute("UPDATE inventory SET qty = qty - 1 WHERE telegram_id = ? AND item_id = ?", (user_id, pot["item_id"]))
        await db.execute("DELETE FROM inventory WHERE telegram_id = ? AND item_id = ? AND qty <= 0", (user_id, pot["item_id"]))
        await db.execute("UPDATE players SET hp = ?, mp = ?, updated_at = ? WHERE telegram_id = ?", (new_hp, new_mp, int(time.time()), user_id))
        await log_action(db, user_id, "inventory", "potion_use", f"Ichildi: {pot['name']}")
        await db.commit()
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⚔️ Jang", callback_data="act:battle"), InlineKeyboardButton(text="🐉 Jahon Boss", callback_data="act:raid_view")]
    ])
    await safe_edit_or_send(target, f"🧪 {pot['name']} ichildi!\n❤️ HP: {new_hp}/{st['max_hp']}  |  💧 MP: {new_mp}/{st['max_mp']}", kb)

async def show_inventory(target: Message | CallbackQuery, user_id: int, first_name: str):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        await ensure_player(db, user_id, first_name)
        async with db.execute(
            """SELECT i.id, i.name, i.slot, i.rarity, i.price, inv.qty
               FROM inventory inv JOIN items i ON i.id = inv.item_id
               WHERE inv.telegram_id = ? AND inv.qty > 0
               ORDER BY i.slot, i.price DESC LIMIT 12""",
            (user_id,),
        ) as cur:
            rows = await cur.fetchall()
    if not rows:
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🛒 Do‘konga o‘tish", callback_data="shop:menu")],
            [InlineKeyboardButton(text="⚔️ Jang qilish", callback_data="act:battle")],
        ])
        await safe_edit_or_send(target, "🎒 Sumkangiz bo‘sh.", kb)
        return
    lines = [f"• {r['name']} ×{r['qty']} ({SLOT_LABELS.get(r['slot'], r['slot'])})" for r in rows]
    buttons = [
        [InlineKeyboardButton(text=f"{r['name']} ×{r['qty']}", callback_data=f"inv:item:{r['id']}")]
        for r in rows[:10]
    ]
    buttons.append([InlineKeyboardButton(text="🛒 Do‘kon", callback_data="shop:menu"), InlineKeyboardButton(text="👤 Profil", callback_data="act:profile")])
    await safe_edit_or_send(target, "🎒 Inventar (amal tanlash uchun buyumni bosing):\n\n" + "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=buttons))

async def show_inv_item(target: CallbackQuery, user_id: int, item_id: str):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """SELECT i.*, inv.qty FROM inventory inv JOIN items i ON i.id = inv.item_id
               WHERE inv.telegram_id = ? AND inv.item_id = ? AND inv.qty > 0""",
            (user_id, item_id),
        ) as cur:
            it = await cur.fetchone()
    if not it:
        await safe_edit_or_send(target, "Buyum topilmadi.", InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Inventar", callback_data="act:inv")]]))
        return
    sell_val = max(1, int(it["price"] * 0.55))
    text = (
        f"📦 {it['name']} (×{it['qty']})\n"
        f"Tur: {SLOT_LABELS.get(it['slot'], it['slot'])} · Nadirlik: {it['rarity']}\n"
        f"ATK+{it['bonus_atk']} DEF+{it['bonus_def']} HP+{it['bonus_hp']} MP+{it['bonus_mp']} CRIT+{it['bonus_crit']}%\n"
        f"NPC narxi: {sell_val} Oltin\n"
        f"{it['description']}"
    )
    rows = []
    if it["slot"] == "consumable":
        rows.append([InlineKeyboardButton(text="🧪 Ichish / Ishlatish", callback_data=f"inv:use:{item_id}")])
    elif it["slot"] in SLOT_COLUMN:
        rows.append([InlineKeyboardButton(text="⚔️ Kiyish", callback_data=f"inv:equip:{item_id}")])
    rows.append([
        InlineKeyboardButton(text=f"💰 NPC ga sotish (+{sell_val}g)", callback_data=f"inv:sellnpc:{item_id}"),
        InlineKeyboardButton(text="🏪 Bozorga qo‘yish", callback_data=f"inv:listmenu:{item_id}"),
    ])
    rows.append([InlineKeyboardButton(text="⬅️ Inventarga qaytish", callback_data="act:inv")])
    await safe_edit_or_send(target, text, InlineKeyboardMarkup(inline_keyboard=rows))

async def show_shop_menu(target: Message | CallbackQuery, user_id: int, first_name: str):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        p = await ensure_player(db, user_id, first_name)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⚔️ Qurollar", callback_data="shop:cat:weapon"), InlineKeyboardButton(text="🛡 Zirhlar", callback_data="shop:cat:armor")],
        [InlineKeyboardButton(text="🪖 Dubulg‘alar", callback_data="shop:cat:helm"), InlineKeyboardButton(text="💎 Tumorlar", callback_data="shop:cat:relic")],
        [InlineKeyboardButton(text="🧪 Dorilar", callback_data="shop:cat:consumable")],
    ])
    await safe_edit_or_send(target, f"🛒 Qirollik Do‘koni\n💰 Oltiningiz: {p['gold']:,}\n\nBo‘limni tanlang:", kb)

async def show_shop_category(target: CallbackQuery, user_id: int, slot: str):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        p = await ensure_player(db, user_id, target.from_user.first_name or "Sayohatchi")
        async with db.execute(
            "SELECT * FROM items WHERE slot = ? ORDER BY price ASC LIMIT 10",
            (slot,),
        ) as cur:
            items = await cur.fetchall()
    lines = [
        f"• {it['name']} — {it['price']}g (ATK+{it['bonus_atk']} DEF+{it['bonus_def']} HP+{it['bonus_hp']})"
        for it in items
    ]
    rows = [
        [InlineKeyboardButton(text=f"🛒 {it['name']} ({it['price']}g)", callback_data=f"shop:buy:{it['id']}")]
        for it in items
    ]
    rows.append([InlineKeyboardButton(text="⬅️ Bo‘limlar", callback_data="shop:menu")])
    await safe_edit_or_send(
        target,
        f"{SLOT_LABELS.get(slot, slot)} | 💰 Oltiningiz: {p['gold']:,}\n\n" + "\n".join(lines),
        InlineKeyboardMarkup(inline_keyboard=rows),
    )

async def show_market(target: Message | CallbackQuery):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """SELECT m.id, i.name, m.price_gold, p.username, m.seller_id
               FROM market_listings m
               JOIN items i ON i.id = m.item_id
               JOIN players p ON p.telegram_id = m.seller_id
               WHERE m.status = 'active' ORDER BY m.created_at DESC LIMIT 10"""
        ) as cur:
            rows = await cur.fetchall()
    if not rows:
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🎒 Buyum qo‘yish (Inventar)", callback_data="act:inv")],
            [InlineKeyboardButton(text="🔄 Yangilash", callback_data="act:market")],
        ])
        await safe_edit_or_send(target, "🏪 Bozorda hozircha sotuvdagi buyumlar yo‘q.\nInventardan buyum tanlab bozorga qo‘yishingiz mumkin.", kb)
        return
    lines = [f"• {r['name']} — {r['price_gold']}g ({r['username']})" for r in rows]
    buttons = [
        [InlineKeyboardButton(text=f"🛍 {r['name']} — {r['price_gold']}g", callback_data=f"mkt:buy:{r['id']}")]
        for r in rows
    ]
    buttons.append([InlineKeyboardButton(text="🔄 Yangilash", callback_data="act:market"), InlineKeyboardButton(text="🎒 Buyum qo‘yish", callback_data="act:inv")])
    await safe_edit_or_send(target, "🏪 O‘yinchilar Bozori:\n\n" + "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=buttons))

async def show_daily(target: Message | CallbackQuery, user_id: int, first_name: str):
    key = today_key()
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        await ensure_player(db, user_id, first_name)
        async with db.execute(
            "SELECT * FROM daily_progress WHERE telegram_id = ? AND date_key = ?",
            (user_id, key),
        ) as cur:
            row = await cur.fetchone()
    prog = dict(row) if row else {"monsters_slain": 0, "boss_damage": 0, "trades_done": 0, "claimed_json": "[]"}
    claimed = set(json.loads(prog.get("claimed_json") or "[]"))
    lines = [f"📅 Kunlik Vazifalar ({key} UTC):\n"]
    buttons = []
    for q in DAILY_QUESTS:
        val = min(q["goal"], prog.get(q["field"], 0))
        done = val >= q["goal"]
        is_claimed = q["id"] in claimed
        mark = "✅" if is_claimed else ("🎁" if done else "▫️")
        lines.append(f"{mark} {q['label']} — {val}/{q['goal']} (+{q['gold']}g, +{q['xp']} XP)")
        if done and not is_claimed:
            buttons.append([InlineKeyboardButton(text=f"🎁 Olish: {q['label']}", callback_data=f"daily:claim:{q['id']}")])
    buttons.append([InlineKeyboardButton(text="⚔️ Jang", callback_data="act:battle"), InlineKeyboardButton(text="🔄 Yangilash", callback_data="act:daily")])
    await safe_edit_or_send(target, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=buttons))

async def show_village(target: Message | CallbackQuery, user_id: int, first_name: str):
    now = int(time.time())
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        p = await ensure_player(db, user_id, first_name)
    lvl = max(1, p["village_level"])
    last_claim = p["last_village_claim"] or now
    elapsed_hours = max(0.0, min(24.0, (now - last_claim) / 3600.0))
    ready_gold = int(elapsed_hours * 50 * lvl)
    up_cost = lvl * 300
    text = (
        f"🏰 Qishlog‘ingiz — Daraja {lvl}\n"
        f"Soatlik daromad: +{50 * lvl} Oltin / soat\n"
        f"Yig‘ishga tayyor: {ready_gold} Oltin\n"
        f"Keyingi daraja narxi: {up_cost} Oltin\n"
        f"💰 Oltiningiz: {p['gold']:,}"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"💰 Oltin yig‘ish ({ready_gold}g)", callback_data="vil:claim")],
        [InlineKeyboardButton(text=f"⬆️ Qishloqni kuchaytirish ({up_cost}g)", callback_data="vil:upgrade")],
    ])
    await safe_edit_or_send(target, text, kb)

async def show_top(target: Message | CallbackQuery):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT username, level, boss_damage, gold FROM players ORDER BY level DESC, boss_damage DESC LIMIT 10"
        ) as cur:
            rows = await cur.fetchall()
    lines = [
        f"{idx + 1}. {r['username']} · Lv {r['level']} · {r['boss_damage']:,} zarar · {r['gold']}g"
        for idx, r in enumerate(rows)
    ]
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔄 Yangilash", callback_data="act:top")]])
    await safe_edit_or_send(target, "🏆 Kaldor Top-10 Qahramonlar:\n\n" + ("\n".join(lines) or "Hali o‘yinchilar yo‘q."), kb)

# ── Admin Inline Panel ────────────────────────────────────────────────────────
async def show_admin_menu(target: Message | CallbackQuery):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Statistika", callback_data="adm:stats"), InlineKeyboardButton(text="👥 O‘yinchilar", callback_data="adm:players:0")],
        [InlineKeyboardButton(text="🔎 ID orqali qidirish", callback_data="adm:find")],
        [InlineKeyboardButton(text="📢 Hammaga xabar", callback_data="adm:broadcast")],
    ])
    await safe_edit_or_send(target, "🛡 Admin Panel (tugmalar orqali boshqaruv):", kb)

async def show_admin_player(target: Message | CallbackQuery, tid: int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM players WHERE telegram_id = ?", (tid,)) as cur:
            p = await cur.fetchone()
        if not p:
            await safe_edit_or_send(target, f"O‘yinchi (ID: {tid}) topilmadi.", InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Admin panel", callback_data="adm:menu")]]))
            return
        mod = await get_moderation(db, tid)
    muted_str = format_utc(mod["muted_until"]) if mod["muted_until"] else "Yo‘q"
    text = (
        f"👤 ID: {tid} | {p['username']}\n"
        f"Sinf: {p['hero_class']} · Lv {p['level']} · Oltin: {p['gold']:,}\n"
        f"Boss zarari: {p['boss_damage']:,} · Yirtqichlar: {p['monsters_slain']}\n"
        f"🚫 Ban: {'Ha' if mod['banned'] else 'Yo‘q'} ({mod['ban_reason'] or '-'})\n"
        f"🔇 Mute: {muted_str} · ⚠️ Ogohlantirish: {mod['warnings']}"
    )
    ban_btn = InlineKeyboardButton(text="✅ Unban", callback_data=f"adm:unban:{tid}") if mod["banned"] else InlineKeyboardButton(text="🚫 Ban", callback_data=f"adm:ban:{tid}")
    mute_btn = InlineKeyboardButton(text="🔊 Unmute", callback_data=f"adm:unmute:{tid}") if (mod["muted_until"] and mod["muted_until"] > int(time.time())) else InlineKeyboardButton(text="🔇 Mute 60m", callback_data=f"adm:mute60:{tid}")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💰 +500g", callback_data=f"adm:gold:{tid}:500"), InlineKeyboardButton(text="💸 -500g", callback_data=f"adm:gold:{tid}:-500")],
        [InlineKeyboardButton(text="⬆️ +1 Daraja", callback_data=f"adm:lvl:{tid}:1"), InlineKeyboardButton(text="🎁 HP Dori ×3", callback_data=f"adm:item:{tid}:pot_hp_sm:3")],
        [ban_btn, mute_btn],
        [InlineKeyboardButton(text="⚠️ Ogohlantirish", callback_data=f"adm:warnprompt:{tid}"), InlineKeyboardButton(text="📩 Xabar yuborish", callback_data=f"adm:dmprompt:{tid}")],
        [InlineKeyboardButton(text="📜 Loglar", callback_data=f"adm:logs:{tid}"), InlineKeyboardButton(text="♻️ Reset", callback_data=f"adm:reset:{tid}")],
        [InlineKeyboardButton(text="⬅️ O‘yinchilar", callback_data="adm:players:0")],
    ])
    await safe_edit_or_send(target, text, kb)

# ── Komanda va ReplyKeyboard handlerlari ──────────────────────────────────────
@router.message(Command("start"))
async def cmd_start(msg: Message):
    if not msg.from_user:
        return
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        p = await ensure_player(db, msg.from_user.id, msg.from_user.first_name or "Sayohatchi")
    text = (
        f"⚔️ Kaldor RPG ga xush kelibsiz, {p['username']}!\n"
        f"ID: {msg.from_user.id} · {CLASS_LABELS.get(p['hero_class'], p['hero_class'])} · Lv {p['level']}\n\n"
        "Pastdagi tugmalar orqali darhol o‘ynang — hech qanday WebApp yoki buyruq yozish shart emas!"
    )
    await msg.answer(text, reply_markup=reply_menu_kb(msg.from_user.id))
    await show_profile(msg, msg.from_user.id, msg.from_user.first_name or "Sayohatchi")

@router.message(Command("cancel"))
async def cmd_cancel(msg: Message):
    if not msg.from_user:
        return
    if msg.from_user.id in PENDING_ADMIN:
        PENDING_ADMIN.pop(msg.from_user.id, None)
        await msg.answer("Bekor qilindi.", reply_markup=reply_menu_kb(msg.from_user.id))

@router.message(F.text == "⚔️ Jang")
@router.message(Command("battle"))
async def btn_battle(msg: Message):
    if msg.from_user:
        await run_battle(msg, msg.from_user.id, msg.from_user.first_name or "Sayohatchi")

@router.message(F.text == "🐉 Jahon Boss")
@router.message(Command("raid"))
async def btn_raid(msg: Message):
    if msg.from_user:
        await show_boss(msg, msg.from_user.id, msg.from_user.first_name or "Sayohatchi")

@router.message(F.text == "👤 Profil")
@router.message(Command("profile"))
async def btn_profile(msg: Message):
    if msg.from_user:
        await show_profile(msg, msg.from_user.id, msg.from_user.first_name or "Sayohatchi")

@router.message(F.text == "🎒 Inventar")
@router.message(Command("inv"))
async def btn_inv(msg: Message):
    if msg.from_user:
        await show_inventory(msg, msg.from_user.id, msg.from_user.first_name or "Sayohatchi")

@router.message(F.text == "🧪 Davolanish")
@router.message(Command("heal"))
async def btn_heal(msg: Message):
    if msg.from_user:
        await run_heal(msg, msg.from_user.id, msg.from_user.first_name or "Sayohatchi")

@router.message(F.text == "🛒 Do‘kon")
@router.message(Command("shop"))
async def btn_shop(msg: Message):
    if msg.from_user:
        await show_shop_menu(msg, msg.from_user.id, msg.from_user.first_name or "Sayohatchi")

@router.message(F.text == "🏪 Bozor")
@router.message(Command("market"))
async def btn_market(msg: Message):
    if msg.from_user:
        await show_market(msg)

@router.message(F.text == "🏆 Reyting")
@router.message(Command("top"))
async def btn_top(msg: Message):
    if msg.from_user:
        await show_top(msg)

@router.message(F.text == "📅 Kunlik vazifa")
@router.message(Command("daily"))
async def btn_daily(msg: Message):
    if msg.from_user:
        await show_daily(msg, msg.from_user.id, msg.from_user.first_name or "Sayohatchi")

@router.message(F.text == "🏰 Qishloq")
@router.message(Command("village"))
async def btn_village(msg: Message):
    if msg.from_user:
        await show_village(msg, msg.from_user.id, msg.from_user.first_name or "Sayohatchi")

@router.message(F.text == "🛡 Admin panel")
@router.message(Command("admin"))
async def btn_admin(msg: Message):
    if not msg.from_user or not is_admin(msg.from_user.id):
        if msg.from_user:
            await msg.answer("Ruxsat yo‘q.")
        return
    await show_admin_menu(msg)

# ── Inline Callback Handler ───────────────────────────────────────────────────
@router.callback_query()
async def on_callback(cb: CallbackQuery):
    if not cb.from_user or not cb.data:
        await cb.answer()
        return
    uid = cb.from_user.id
    fname = cb.from_user.first_name or "Sayohatchi"
    data = cb.data
    parts = data.split(":")

    # Umumiy o'yin tugmalari
    if data == "act:battle":
        await cb.answer("Jang boshlandi!")
        await run_battle(cb, uid, fname)
    elif data == "act:raid_view":
        await cb.answer()
        await show_boss(cb, uid, fname)
    elif data == "raid:hit":
        await cb.answer("Zarba!")
        await run_raid_hit(cb, uid, fname, power=False)
    elif data == "raid:power":
        await cb.answer("Kuchli zarba!")
        await run_raid_hit(cb, uid, fname, power=True)
    elif data == "act:heal":
        await cb.answer()
        await run_heal(cb, uid, fname)
    elif data == "act:rest":
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            p = await ensure_player(db, uid, fname)
            st = await compute_effective_stats(db, p)
            await db.execute("UPDATE players SET hp=?, mp=?, updated_at=? WHERE telegram_id=?", (st["max_hp"], st["max_mp"], int(time.time()), uid))
            await db.commit()
        await cb.answer("HP va MP to‘liq tiklandi!")
        await show_profile(cb, uid, fname)
    elif data == "act:profile":
        await cb.answer()
        await show_profile(cb, uid, fname)
    elif data == "act:inv":
        await cb.answer()
        await show_inventory(cb, uid, fname)
    elif data == "act:market":
        await cb.answer()
        await show_market(cb)
    elif data == "act:top":
        await cb.answer()
        await show_top(cb)
    elif data == "act:daily":
        await cb.answer()
        await show_daily(cb, uid, fname)
    elif data == "cls:menu":
        await cb.answer()
        await show_class_menu(cb)
    elif len(parts) == 3 and parts[0] == "cls" and parts[1] == "set" and parts[2] in CLASS_BASE_STATS:
        cls = parts[2]
        base = CLASS_BASE_STATS[cls]
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                """UPDATE players SET hero_class=?, max_hp=?, hp=?, max_mp=?, mp=?, atk=?, def=?, crit=?, updated_at=?
                   WHERE telegram_id=?""",
                (cls, base["max_hp"], base["max_hp"], base["max_mp"], base["max_mp"], base["atk"], base["def"], base["crit"], int(time.time()), uid),
            )
            await db.commit()
        await cb.answer(f"Sinf o‘zgardi: {CLASS_LABELS[cls]}")
        await show_profile(cb, uid, fname)
    elif len(parts) == 2 and parts[0] == "stat":
        stat = parts[1]
        col_map = {
            "atk": ("atk", 3),
            "def": ("def", 2),
            "hp": ("max_hp", 18),
            "crit": ("crit", 2),
        }
        if stat in col_map:
            col, inc = col_map[stat]
            async with aiosqlite.connect(DB_PATH) as db:
                cur = await db.execute(
                    f"UPDATE players SET {col} = {col} + ?, stat_points = stat_points - 1, updated_at = ? WHERE telegram_id = ? AND stat_points > 0",
                    (inc, int(time.time()), uid),
                )
                await db.commit()
                if cur.rowcount == 0:
                    await cb.answer("Bo‘sh ball yo‘q!", show_alert=True)
                    return
            await cb.answer(f"+{inc} {stat.upper()} qo‘shildi!")
            await show_profile(cb, uid, fname)
    elif len(parts) == 3 and parts[0] == "inv" and parts[1] == "item":
        await cb.answer()
        await show_inv_item(cb, uid, parts[2])
    elif len(parts) == 3 and parts[0] == "inv" and parts[1] == "use":
        item_id = parts[2]
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            p = await ensure_player(db, uid, fname)
            st = await compute_effective_stats(db, p)
            async with db.execute(
                """SELECT i.name, i.heal_hp, i.heal_mp, inv.qty FROM inventory inv
                   JOIN items i ON i.id = inv.item_id WHERE inv.telegram_id=? AND inv.item_id=? AND inv.qty>0""",
                (uid, item_id),
            ) as cur:
                it = await cur.fetchone()
            if not it:
                await cb.answer("Buyum qolmagan.", show_alert=True)
                return
            await db.execute("UPDATE inventory SET qty=qty-1 WHERE telegram_id=? AND item_id=?", (uid, item_id))
            await db.execute("DELETE FROM inventory WHERE telegram_id=? AND item_id=? AND qty<=0", (uid, item_id))
            await db.execute(
                "UPDATE players SET hp=MIN(?, hp+?), mp=MIN(?, mp+?), updated_at=? WHERE telegram_id=?",
                (st["max_hp"], it["heal_hp"], st["max_mp"], it["heal_mp"], int(time.time()), uid),
            )
            await log_action(db, uid, "inventory", "item_use", f"Ishlatildi: {it['name']}")
            await db.commit()
        await cb.answer(f"{it['name']} ishlatildi!")
        await show_inventory(cb, uid, fname)
    elif len(parts) == 3 and parts[0] == "inv" and parts[1] == "equip":
        item_id = parts[2]
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            p = await ensure_player(db, uid, fname)
            async with db.execute(
                """SELECT i.slot, i.name FROM inventory inv JOIN items i ON i.id = inv.item_id
                   WHERE inv.telegram_id=? AND inv.item_id=? AND inv.qty>0""",
                (uid, item_id),
            ) as cur:
                it = await cur.fetchone()
            if not it or it["slot"] not in SLOT_COLUMN:
                await cb.answer("Bu buyumni kiyib bo‘lmaydi.", show_alert=True)
                return
            col = SLOT_COLUMN[it["slot"]]
            old_id = p[col]
            await db.execute("UPDATE inventory SET qty=qty-1 WHERE telegram_id=? AND item_id=?", (uid, item_id))
            await db.execute("DELETE FROM inventory WHERE telegram_id=? AND item_id=? AND qty<=0", (uid, item_id))
            if old_id:
                await db.execute(
                    """INSERT INTO inventory (telegram_id, item_id, qty) VALUES (?, ?, 1)
                       ON CONFLICT(telegram_id, item_id) DO UPDATE SET qty = qty + 1""",
                    (uid, old_id),
                )
            await db.execute(f"UPDATE players SET {col}=?, updated_at=? WHERE telegram_id=?", (item_id, int(time.time()), uid))
            await log_action(db, uid, "inventory", "equip", f"Kiyildi: {it['name']}")
            await db.commit()
        await cb.answer(f"Kiyildi: {it['name']}!")
        await show_profile(cb, uid, fname)
    elif len(parts) == 3 and parts[0] == "inv" and parts[1] == "sellnpc":
        item_id = parts[2]
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                """SELECT i.name, i.price, inv.qty FROM inventory inv JOIN items i ON i.id = inv.item_id
                   WHERE inv.telegram_id=? AND inv.item_id=? AND inv.qty>0""",
                (uid, item_id),
            ) as cur:
                it = await cur.fetchone()
            if not it:
                await cb.answer("Buyum topilmadi.", show_alert=True)
                return
            payout = max(1, int(it["price"] * 0.55))
            await db.execute("UPDATE inventory SET qty=qty-1 WHERE telegram_id=? AND item_id=?", (uid, item_id))
            await db.execute("DELETE FROM inventory WHERE telegram_id=? AND item_id=? AND qty<=0", (uid, item_id))
            await db.execute("UPDATE players SET gold=gold+?, updated_at=? WHERE telegram_id=?", (payout, int(time.time()), uid))
            await log_action(db, uid, "trade", "npc_sell", f"NPC ga sotildi: {it['name']} (+{payout}g)", delta={"gold": payout})
            await db.commit()
        await cb.answer(f"Sotildi: +{payout} Oltin!")
        await show_inventory(cb, uid, fname)
    elif len(parts) == 3 and parts[0] == "inv" and parts[1] == "listmenu":
        item_id = parts[2]
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="50 Oltin", callback_data=f"mkt:list:{item_id}:50"), InlineKeyboardButton(text="150 Oltin", callback_data=f"mkt:list:{item_id}:150")],
            [InlineKeyboardButton(text="500 Oltin", callback_data=f"mkt:list:{item_id}:500"), InlineKeyboardButton(text="1200 Oltin", callback_data=f"mkt:list:{item_id}:1200")],
            [InlineKeyboardButton(text="⬅️ Ortga", callback_data=f"inv:item:{item_id}")],
        ])
        await cb.answer()
        await safe_edit_or_send(cb, "Bozor narxini tugma bilan tanlang:", kb)
    elif len(parts) == 4 and parts[0] == "mkt" and parts[1] == "list":
        item_id = parts[2]
        price = parse_int(parts[3])
        if not price or price <= 0:
            await cb.answer("Noto‘g‘ri narx", show_alert=True)
            return
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            mod = await get_moderation(db, uid)
            if mod["banned"] or (mod["muted_until"] and mod["muted_until"] > int(time.time())):
                await cb.answer("Savdo vaqtincha cheklangan.", show_alert=True)
                return
            cur = await db.execute("UPDATE inventory SET qty=qty-1 WHERE telegram_id=? AND item_id=? AND qty>0", (uid, item_id))
            if cur.rowcount == 0:
                await cb.answer("Buyum yo‘q.", show_alert=True)
                return
            await db.execute("DELETE FROM inventory WHERE telegram_id=? AND item_id=? AND qty<=0", (uid, item_id))
            lid = uuid.uuid4().hex[:8]
            await db.execute(
                "INSERT INTO market_listings (id, seller_id, item_id, qty, price_gold, created_at) VALUES (?, ?, ?, 1, ?, ?)",
                (lid, uid, item_id, price, int(time.time())),
            )
            await log_action(db, uid, "trade", "market_list", f"Bozorga qo‘yildi: {item_id} ({price}g)", delta={"price": price})
            await db.commit()
        await cb.answer(f"Bozorga qo‘yildi ({price}g)!")
        await show_market(cb)
    elif len(parts) == 3 and parts[0] == "mkt" and parts[1] == "buy":
        lid = parts[2]
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            buyer = await ensure_player(db, uid, fname)
            mod = await get_moderation(db, uid)
            if mod["banned"]:
                await cb.answer("Bloklangan akkaunt.", show_alert=True)
                return
            async with db.execute("SELECT * FROM market_listings WHERE id=? AND status='active'", (lid,)) as cur:
                listing = await cur.fetchone()
            if not listing:
                await cb.answer("Allaqachon sotilgan.", show_alert=True)
                await show_market(cb)
                return
            if listing["seller_id"] == uid:
                await cb.answer("O‘z buyumingizni sotib ola olmaysiz.", show_alert=True)
                return
            if buyer["gold"] < listing["price_gold"]:
                await cb.answer("Oltin yetarli emas.", show_alert=True)
                return
            cur_upd = await db.execute("UPDATE market_listings SET status='sold' WHERE id=? AND status='active'", (lid,))
            if cur_upd.rowcount == 0:
                await cb.answer("Allaqachon sotilgan.", show_alert=True)
                return
            await db.execute("UPDATE players SET gold=gold-? WHERE telegram_id=?", (listing["price_gold"], uid))
            await db.execute("UPDATE players SET gold=gold+? WHERE telegram_id=?", (listing["price_gold"], listing["seller_id"]))
            await db.execute(
                """INSERT INTO inventory (telegram_id, item_id, qty) VALUES (?, ?, ?)
                   ON CONFLICT(telegram_id, item_id) DO UPDATE SET qty=qty+excluded.qty""",
                (uid, listing["item_id"], listing["qty"]),
            )
            await db.execute(
                """INSERT INTO daily_progress (telegram_id, date_key, trades_done)
                   VALUES (?, ?, 1)
                   ON CONFLICT(telegram_id, date_key) DO UPDATE SET trades_done=trades_done+1""",
                (uid, today_key()),
            )
            await log_action(db, uid, "trade", "market_buy", f"Sotib olindi: {listing['item_id']} ({listing['price_gold']}g)")
            await log_action(db, listing["seller_id"], "trade", "market_sell", f"Sotildi: {listing['item_id']} (+{listing['price_gold']}g)")
            await db.commit()
        await cb.answer("Sotib olindi!")
        await show_market(cb)
    elif data == "shop:menu":
        await cb.answer()
        await show_shop_menu(cb, uid, fname)
    elif len(parts) == 3 and parts[0] == "shop" and parts[1] == "cat":
        await cb.answer()
        await show_shop_category(cb, uid, parts[2])
    elif len(parts) == 3 and parts[0] == "shop" and parts[1] == "buy":
        item_id = parts[2]
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            await ensure_player(db, uid, fname)
            async with db.execute("SELECT id, name, slot, price FROM items WHERE id=?", (item_id,)) as cur:
                it = await cur.fetchone()
            if not it:
                await cb.answer("Buyum topilmadi.", show_alert=True)
                return
            cur_pay = await db.execute(
                "UPDATE players SET gold=gold-?, updated_at=? WHERE telegram_id=? AND gold>=?",
                (it["price"], int(time.time()), uid, it["price"]),
            )
            if cur_pay.rowcount == 0:
                await cb.answer("Oltin yetarli emas!", show_alert=True)
                return
            await db.execute(
                """INSERT INTO inventory (telegram_id, item_id, qty) VALUES (?, ?, 1)
                   ON CONFLICT(telegram_id, item_id) DO UPDATE SET qty=qty+1""",
                (uid, it["id"]),
            )
            await log_action(db, uid, "trade", "shop_buy", f"Do‘kondan olindi: {it['name']} (-{it['price']}g)", delta={"gold": -it["price"]})
            await db.commit()
        await cb.answer(f"Sotib olindi: {it['name']}!")
        await show_shop_category(cb, uid, it["slot"])
    elif len(parts) == 3 and parts[0] == "daily" and parts[1] == "claim":
        qid = parts[2]
        quest = next((q for q in DAILY_QUESTS if q["id"] == qid), None)
        if not quest:
            await cb.answer()
            return
        key = today_key()
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM daily_progress WHERE telegram_id=? AND date_key=?", (uid, key)) as cur:
                row = await cur.fetchone()
            if not row:
                await cb.answer("Hali bajarilmagan.", show_alert=True)
                return
            claimed = json.loads(row["claimed_json"] or "[]")
            if qid in claimed:
                await cb.answer("Allaqachon olingan.", show_alert=True)
                return
            if row[quest["field"]] < quest["goal"]:
                await cb.answer("Vazifa hali tugallanmagan.", show_alert=True)
                return
            claimed.append(qid)
            await db.execute("UPDATE daily_progress SET claimed_json=? WHERE telegram_id=? AND date_key=?", (json.dumps(claimed), uid, key))
            await db.execute("UPDATE players SET gold=gold+?, xp=xp+?, updated_at=? WHERE telegram_id=?", (quest["gold"], quest["xp"], int(time.time()), uid))
            await db.commit()
        await cb.answer(f"+{quest['gold']}g va +{quest['xp']} XP olindi!")
        await show_daily(cb, uid, fname)
    elif data == "vil:claim":
        now = int(time.time())
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            p = await ensure_player(db, uid, fname)
            lvl = max(1, p["village_level"])
            last = p["last_village_claim"] or now
            hours = max(0.0, min(24.0, (now - last) / 3600.0))
            gain = int(hours * 50 * lvl)
            if gain < 10:
                await cb.answer("Hali yetarli oltin yig‘ilmagan (kamida 10g).", show_alert=True)
                return
            await db.execute("UPDATE players SET gold=gold+?, last_village_claim=?, updated_at=? WHERE telegram_id=?", (gain, now, now, uid))
            await db.commit()
        await cb.answer(f"+{gain} Oltin yig‘ildi!")
        await show_village(cb, uid, fname)
    elif data == "vil:upgrade":
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            p = await ensure_player(db, uid, fname)
            lvl = max(1, p["village_level"])
            cost = lvl * 300
            cur_pay = await db.execute(
                "UPDATE players SET gold=gold-?, village_level=village_level+1, updated_at=? WHERE telegram_id=? AND gold>=?",
                (cost, int(time.time()), uid, cost),
            )
            if cur_pay.rowcount == 0:
                await cb.answer(f"{cost} Oltin kerak!", show_alert=True)
                return
            await db.commit()
        await cb.answer(f"Qishloq Lv {lvl + 1} ga ko‘tarildi!")
        await show_village(cb, uid, fname)
    # ── Admin Tugmalari ───────────────────────────────────────────────────────
    elif data.startswith("adm:"):
        if not is_admin(uid):
            await cb.answer("Ruxsat yo‘q.", show_alert=True)
            return
        if data == "adm:menu":
            await cb.answer()
            await show_admin_menu(cb)
        elif data == "adm:stats":
            async with aiosqlite.connect(DB_PATH) as db:
                total_p = (await (await db.execute("SELECT COUNT(*) FROM players")).fetchone())[0]
                banned_p = (await (await db.execute("SELECT COUNT(*) FROM player_moderation WHERE banned=1")).fetchone())[0]
                logs_c = (await (await db.execute("SELECT COUNT(*) FROM player_logs")).fetchone())[0]
                mkt_c = (await (await db.execute("SELECT COUNT(*) FROM market_listings WHERE status='active'")).fetchone())[0]
                boss = await (await db.execute("SELECT wave, current_hp, max_hp FROM world_boss_state WHERE id=1")).fetchone()
            await cb.answer()
            text = (
                f"📊 Server Statistikasi:\n"
                f"👥 Jami o‘yinchilar: {total_p}\n"
                f"🚫 Bloklanganlar: {banned_p}\n"
                f"📜 Loglar soni: {logs_c}\n"
                f"🏪 Faol bozor lotlari: {mkt_c}\n"
                f"🐉 Boss to‘lqin: #{boss[0] if boss else 1} ({boss[1] if boss else 0}/{boss[2] if boss else 0})"
            )
            await safe_edit_or_send(cb, text, InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Admin panel", callback_data="adm:menu")]]))
        elif len(parts) == 3 and parts[1] == "players":
            page = max(0, parse_int(parts[2]) or 0)
            offset = page * 8
            async with aiosqlite.connect(DB_PATH) as db:
                db.row_factory = aiosqlite.Row
                rows = await (await db.execute(
                    "SELECT telegram_id, username, level, gold FROM players ORDER BY updated_at DESC LIMIT 8 OFFSET ?",
                    (offset,),
                )).fetchall()
            btns = [
                [InlineKeyboardButton(text=f"{r['username']} · Lv {r['level']} ({r['telegram_id']})", callback_data=f"adm:view:{r['telegram_id']}")]
                for r in rows
            ]
            nav = []
            if page > 0:
                nav.append(InlineKeyboardButton(text="◀️ Oldingi", callback_data=f"adm:players:{page - 1}"))
            if len(rows) == 8:
                nav.append(InlineKeyboardButton(text="Keyingi ▶️", callback_data=f"adm:players:{page + 1}"))
            if nav:
                btns.append(nav)
            btns.append([InlineKeyboardButton(text="⬅️ Admin panel", callback_data="adm:menu")])
            await cb.answer()
            await safe_edit_or_send(cb, "👥 O‘yinchini tanlang:", InlineKeyboardMarkup(inline_keyboard=btns))
        elif len(parts) == 3 and parts[1] == "view":
            tid = parse_int(parts[2])
            if tid:
                await cb.answer()
                await show_admin_player(cb, tid)
        elif data == "adm:find":
            PENDING_ADMIN[uid] = {"mode": "find", "target_id": None}
            await cb.answer()
            await safe_edit_or_send(cb, "O‘yinchining Telegram ID raqamini yuboring (bekor qilish: /cancel):")
        elif data == "adm:broadcast":
            PENDING_ADMIN[uid] = {"mode": "broadcast", "target_id": None}
            await cb.answer()
            await safe_edit_or_send(cb, "Barcha o‘yinchilarga yuboriladigan xabar matnini yozing (/cancel):")
        elif len(parts) == 4 and parts[1] == "gold":
            tid, amt = parse_int(parts[2]), parse_int(parts[3])
            if tid and amt is not None:
                async with aiosqlite.connect(DB_PATH) as db:
                    await db.execute("UPDATE players SET gold=MAX(0, gold+?), updated_at=? WHERE telegram_id=?", (amt, int(time.time()), tid))
                    await log_action(db, tid, "admin", "gold_adjust", f"Admin oltin: {amt:+d}g", actor_id=str(uid), delta={"gold": amt})
                    await db.commit()
                await cb.answer(f"{amt:+d}g bajarildi!")
                await show_admin_player(cb, tid)
        elif len(parts) == 4 and parts[1] == "lvl":
            tid, inc = parse_int(parts[2]), parse_int(parts[3])
            if tid and inc:
                async with aiosqlite.connect(DB_PATH) as db:
                    await db.execute("UPDATE players SET level=MIN(200, level+?), stat_points=stat_points+?, updated_at=? WHERE telegram_id=?", (inc, inc * 3, int(time.time()), tid))
                    await log_action(db, tid, "admin", "level_add", f"Admin +{inc} daraja berdi", actor_id=str(uid))
                    await db.commit()
                await cb.answer(f"+{inc} daraja berildi!")
                await show_admin_player(cb, tid)
        elif len(parts) == 5 and parts[1] == "item":
            tid, item_id, qty = parse_int(parts[2]), parts[3], max(1, min(99, parse_int(parts[4]) or 1))
            if tid:
                async with aiosqlite.connect(DB_PATH) as db:
                    await db.execute(
                        """INSERT INTO inventory (telegram_id, item_id, qty) VALUES (?, ?, ?)
                           ON CONFLICT(telegram_id, item_id) DO UPDATE SET qty=qty+excluded.qty""",
                        (tid, item_id, qty),
                    )
                    await log_action(db, tid, "admin", "item_add", f"Berildi: {item_id} x{qty}", actor_id=str(uid))
                    await db.commit()
                await cb.answer(f"{item_id} ×{qty} berildi!")
                await show_admin_player(cb, tid)
        elif len(parts) == 3 and parts[1] == "ban":
            tid = parse_int(parts[2])
            if tid:
                async with aiosqlite.connect(DB_PATH) as db:
                    await db.execute(
                        """INSERT INTO player_moderation (telegram_id, banned, ban_reason, updated_at) VALUES (?, 1, 'Admin panel', ?)
                           ON CONFLICT(telegram_id) DO UPDATE SET banned=1, ban_reason='Admin panel', updated_at=excluded.updated_at""",
                        (tid, int(time.time())),
                    )
                    await log_action(db, tid, "admin", "ban", "Admin blokladi", actor_id=str(uid))
                    await db.commit()
                await cb.answer("Bloklandi!")
                await show_admin_player(cb, tid)
        elif len(parts) == 3 and parts[1] == "unban":
            tid = parse_int(parts[2])
            if tid:
                async with aiosqlite.connect(DB_PATH) as db:
                    await db.execute("UPDATE player_moderation SET banned=0, ban_reason='', updated_at=? WHERE telegram_id=?", (int(time.time()), tid))
                    await log_action(db, tid, "admin", "unban", "Blokdan chiqarildi", actor_id=str(uid))
                    await db.commit()
                await cb.answer("Blokdan chiqarildi!")
                await show_admin_player(cb, tid)
        elif len(parts) == 3 and parts[1] == "mute60":
            tid = parse_int(parts[2])
            if tid:
                until = int(time.time()) + 3600
                async with aiosqlite.connect(DB_PATH) as db:
                    await db.execute(
                        """INSERT INTO player_moderation (telegram_id, muted_until, mute_reason, updated_at) VALUES (?, ?, 'Admin mute', ?)
                           ON CONFLICT(telegram_id) DO UPDATE SET muted_until=excluded.muted_until, mute_reason='Admin mute', updated_at=excluded.updated_at""",
                        (tid, until, int(time.time())),
                    )
                    await log_action(db, tid, "admin", "mute", "60 daqiqa mute", actor_id=str(uid))
                    await db.commit()
                await cb.answer("60 daqiqaga mute qilindi!")
                await show_admin_player(cb, tid)
        elif len(parts) == 3 and parts[1] == "unmute":
            tid = parse_int(parts[2])
            if tid:
                async with aiosqlite.connect(DB_PATH) as db:
                    await db.execute("UPDATE player_moderation SET muted_until=NULL, mute_reason='', updated_at=? WHERE telegram_id=?", (int(time.time()), tid))
                    await log_action(db, tid, "admin", "unmute", "Mute olib tashlandi", actor_id=str(uid))
                    await db.commit()
                await cb.answer("Mute yechildi!")
                await show_admin_player(cb, tid)
        elif len(parts) == 3 and parts[1] in ("warnprompt", "dmprompt"):
            tid = parse_int(parts[2])
            if tid:
                PENDING_ADMIN[uid] = {"mode": "warn" if parts[1] == "warnprompt" else "dm", "target_id": tid}
                await cb.answer()
                label = "ogohlantirish" if parts[1] == "warnprompt" else "xabar"
                await safe_edit_or_send(cb, f"ID {tid} ga yuboriladigan {label} matnini yozing (/cancel):")
        elif len(parts) == 3 and parts[1] == "logs":
            tid = parse_int(parts[2])
            if tid:
                async with aiosqlite.connect(DB_PATH) as db:
                    db.row_factory = aiosqlite.Row
                    rows = await (await db.execute(
                        "SELECT category, summary, created_at FROM player_logs WHERE telegram_id=? ORDER BY created_at DESC LIMIT 12",
                        (tid,),
                    )).fetchall()
                lines = [f"[{format_utc(r['created_at'], '%m-%d %H:%M')}] ({r['category']}) {r['summary']}" for r in rows]
                await cb.answer()
                await safe_edit_or_send(
                    cb,
                    f"📜 Loglar (ID {tid}):\n\n" + ("\n".join(lines) or "Loglar yo‘q."),
                    InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ O‘yinchiga qaytish", callback_data=f"adm:view:{tid}")]]),
                )
        elif len(parts) == 3 and parts[1] == "reset":
            tid = parse_int(parts[2])
            if tid:
                async with aiosqlite.connect(DB_PATH) as db:
                    await db.execute(
                        "UPDATE players SET level=1, xp=0, gold=160, stat_points=2, boss_damage=0, monsters_slain=0, village_level=1, updated_at=? WHERE telegram_id=?",
                        (int(time.time()), tid),
                    )
                    await log_action(db, tid, "admin", "reset", "Qahramon noldan tiklandi", actor_id=str(uid))
                    await db.commit()
                await cb.answer("Noldan tiklandi!")
                await show_admin_player(cb, tid)
        else:
            await cb.answer()
    else:
        await cb.answer()

# ── Admin Slash Buyruqlari (ixtiyoriy tezkor boshqaruv) ───────────────────────
@router.message(Command("user"))
async def cmd_user(msg: Message):
    if not msg.from_user or not is_admin(msg.from_user.id):
        return
    parts = (msg.text or "").split()
    tid = parse_int(parts[1]) if len(parts) >= 2 else None
    if not tid or tid <= 0:
        await msg.answer("Foydalanish: /user <telegram_id>")
        return
    await show_admin_player(msg, tid)

@router.message(Command("givegold"))
async def cmd_givegold(msg: Message):
    if not msg.from_user or not is_admin(msg.from_user.id):
        return
    parts = (msg.text or "").split()
    tid = parse_int(parts[1]) if len(parts) >= 3 else None
    amt = parse_int(parts[2]) if len(parts) >= 3 else None
    if not tid or tid <= 0 or amt is None:
        await msg.answer("Foydalanish: /givegold <telegram_id> <miqdor>")
        return
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("UPDATE players SET gold=MAX(0, gold+?), updated_at=? WHERE telegram_id=?", (amt, int(time.time()), tid))
        if cur.rowcount == 0:
            await msg.answer("O‘yinchi topilmadi.")
            return
        await log_action(db, tid, "admin", "gold_adjust", f"Admin oltin: {amt:+d}g", actor_id=str(msg.from_user.id), delta={"gold": amt})
        await db.commit()
    await msg.answer(f"ID {tid} oltini yangilandi ({amt:+d}g).")

# Admin matnli so'rovlarini ushlab olish (ID qidirish, ogohlantirish, xabar, broadcast)
@router.message(F.text)
async def handle_pending_admin_text(msg: Message):
    if not msg.from_user or not is_admin(msg.from_user.id):
        return
    state = PENDING_ADMIN.get(msg.from_user.id)
    if not state:
        return
    text = (msg.text or "").strip()
    if not text:
        return
    PENDING_ADMIN.pop(msg.from_user.id, None)
    mode = state["mode"]
    tid = state["target_id"]
    now = int(time.time())

    if mode == "find":
        found_id = parse_int(text)
        if not found_id or found_id <= 0:
            await msg.answer("Noto‘g‘ri ID raqam.")
            return
        await show_admin_player(msg, found_id)
    elif mode == "warn" and tid:
        body = text[:220]
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                """INSERT INTO player_moderation (telegram_id, warnings, updated_at) VALUES (?, 1, ?)
                   ON CONFLICT(telegram_id) DO UPDATE SET warnings=warnings+1, updated_at=excluded.updated_at""",
                (tid, now),
            )
            await db.execute(
                "INSERT INTO player_messages (telegram_id, kind, body, sender, created_at) VALUES (?, 'warning', ?, ?, ?)",
                (tid, body, f"Admin {msg.from_user.id}", now),
            )
            await log_action(db, tid, "admin", "warn", f"Ogohlantirish: {body}", actor_id=str(msg.from_user.id))
            await db.commit()
        try:
            if msg.bot:
                await msg.bot.send_message(tid, f"⚠️ Admin ogohlantirishi: {body}")
        except Exception:
            pass
        await msg.answer(f"ID {tid} ga ogohlantirish yuborildi.")
    elif mode == "dm" and tid:
        body = text[:280]
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "INSERT INTO player_messages (telegram_id, kind, body, sender, created_at) VALUES (?, 'dm', ?, ?, ?)",
                (tid, body, f"Admin {msg.from_user.id}", now),
            )
            await log_action(db, tid, "admin", "dm", f"Xabar: {body}", actor_id=str(msg.from_user.id))
            await db.commit()
        try:
            if msg.bot:
                await msg.bot.send_message(tid, f"📩 Admin xabari: {body}")
        except Exception:
            pass
        await msg.answer(f"ID {tid} ga xabar yuborildi.")
    elif mode == "broadcast":
        body = text[:400]
        sent = 0
        async with aiosqlite.connect(DB_PATH) as db:
            rows = await (await db.execute("SELECT telegram_id FROM players")).fetchall()
        for (player_id,) in rows:
            try:
                if msg.bot:
                    await msg.bot.send_message(player_id, f"📢 Kaldor yangiligi:\n{body}")
                    sent += 1
            except Exception:
                pass
        await msg.answer(f"Xabar {sent} ta o‘yinchiga yuborildi.")

async def main():
    if not BOT_TOKEN:
        raise RuntimeError(".env faylida BOT_TOKEN ko‘rsatilmagan!")
    await init_db_defaults()
    bot = Bot(token=BOT_TOKEN)
    await bot.set_my_commands([
        BotCommand(command="start", description="O‘yinni boshlash va tugmalarni ochish"),
        BotCommand(command="battle", description="Yirtqich bilan jang"),
        BotCommand(command="raid", description="Jahon Boss reydi"),
        BotCommand(command="profile", description="Qahramon profili"),
        BotCommand(command="inv", description="Inventar"),
        BotCommand(command="shop", description="Qirollik do‘koni"),
        BotCommand(command="market", description="O‘yinchilar bozori"),
        BotCommand(command="top", description="Top-10 reyting"),
        BotCommand(command="admin", description="Admin panel"),
    ])
    dp = Dispatcher()
    dp.include_router(router)
    logging.info("Kaldor RPG tugmali Telegram bot ishga tushdi!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
