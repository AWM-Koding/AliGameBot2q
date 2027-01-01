// Kaldor RPG — 100% Tugmalar Orqali O'ynaladigan TypeScript Bot (grammY + SQLite)
// WebApp kerak emas! O'rnatish: npm install grammy better-sqlite3 dotenv tsx
import "dotenv/config";
import { Bot, InlineKeyboard, Keyboard } from "grammy";
import Database from "better-sqlite3";

const token = process.env.BOT_TOKEN?.trim();
if (!token) throw new Error(".env faylida BOT_TOKEN ko'rsatilmagan!");

const db = new Database(process.env.DB_PATH?.trim() || "kaldor.db");
db.pragma("foreign_keys = ON");

const hasPlayers = db
  .prepare("SELECT name FROM sqlite_master WHERE type='table' AND name='players'")
  .get();
if (!hasPlayers) {
  throw new Error("Baza yaratilmagan. Ishga tushiring: sqlite3 kaldor.db < schema.sql");
}

db.prepare(
  `INSERT OR IGNORE INTO world_boss_state (id, monster_id, current_hp, max_hp, wave, updated_at)
   VALUES (1, 'boss_ash_wyvern', 4500, 4500, 1, ?)`
).run(Math.floor(Date.now() / 1000));

const bot = new Bot(token);

const adminIds = new Set(
  (process.env.ADMIN_IDS ?? "")
    .split(",")
    .map((x) => x.trim())
    .filter((x) => /^\d+$/.test(x))
);
const isAdmin = (id?: number) => Boolean(id !== undefined && adminIds.has(String(id)));
const nowSec = () => Math.floor(Date.now() / 1000);
const xpForLevel = (lv: number) => Math.round(120 + (lv - 1) * 95 + Math.pow(lv - 1, 1.45) * 45);
const bar = (cur: number, max: number, len = 10) => {
  const f = Math.max(0, Math.min(len, Math.round((cur / Math.max(1, max)) * len)));
  return "█".repeat(f) + "░".repeat(len - f);
};

function mainMenuKb(userId?: number) {
  const kb = new Keyboard()
    .text("⚔️ Jang").text("🐉 Jahon Boss").row()
    .text("👤 Profil").text("🎒 Inventar").row()
    .text("🧪 Davolanish").text("🛒 Do‘kon").row()
    .text("🏪 Bozor").text("🏆 Reyting").row()
    .resized()
    .persistent();
  if (isAdmin(userId)) kb.text("🛡 Admin panel");
  return kb;
}

function logAction(tid: number, category: string, action: string, summary: string, actorId: string | null = null) {
  db.prepare(
    `INSERT INTO player_logs (telegram_id, category, action, summary, delta, actor_id, created_at)
     VALUES (?, ?, ?, ?, NULL, ?, ?)`
  ).run(tid, category, action, summary.slice(0, 240), actorId, nowSec());
}

function ensurePlayer(tid: number, username: string) {
  const existing = db.prepare("SELECT * FROM players WHERE telegram_id = ?").get(tid) as Record<string, number | string> | undefined;
  if (existing) return existing;
  const now = nowSec();
  const clean = (username || "Sayohatchi").trim().slice(0, 20) || "Sayohatchi";
  db.prepare(
    `INSERT INTO players (telegram_id, username, equipped_weapon, equipped_armor, equipped_helm, equipped_relic, last_village_claim, updated_at)
     VALUES (?, ?, 'wpn_rust_blade', 'arm_tunic', 'hlm_hood', 'rel_pebble', ?, ?)`
  ).run(tid, clean, now, now);
  db.prepare("INSERT OR IGNORE INTO inventory (telegram_id, item_id, qty) VALUES (?, 'pot_hp_sm', 4)").run(tid);
  db.prepare("INSERT OR IGNORE INTO inventory (telegram_id, item_id, qty) VALUES (?, 'pot_mp_sm', 3)").run(tid);
  db.prepare("INSERT OR IGNORE INTO player_moderation (telegram_id, updated_at) VALUES (?, ?)").run(tid, now);
  logAction(tid, "session", "register", `Yangi qahramon: ${clean}`);
  return db.prepare("SELECT * FROM players WHERE telegram_id = ?").get(tid) as Record<string, number | string>;
}

function parsePositiveId(raw?: string): number | null {
  if (!raw || !/^\d+$/.test(raw)) return null;
  const n = Number(raw);
  return Number.isSafeInteger(n) && n > 0 ? n : null;
}

bot.command("start", async (ctx) => {
  if (!ctx.from) return;
  const p = ensurePlayer(ctx.from.id, ctx.from.first_name);
  await ctx.reply(
    `⚔️ Kaldor RPG ga xush kelibsiz, ${p.username}!\nID: ${ctx.from.id} · Lv ${p.level}\nPastdagi tugmalar bilan darhol o‘ynang:`,
    { reply_markup: mainMenuKb(ctx.from.id) }
  );
});

async function handleBattle(ctx: { from?: { id: number; first_name: string }; reply: (t: string, o?: object) => Promise<unknown> }) {
  if (!ctx.from) return;
  const p = ensurePlayer(ctx.from.id, ctx.from.first_name);
  const mon = db
    .prepare("SELECT * FROM monsters WHERE is_boss = 0 AND level <= ? ORDER BY RANDOM() LIMIT 1")
    .get(Number(p.level) + 2) as Record<string, number | string> | undefined;
  if (!mon) return ctx.reply("Bazada yirtqich topilmadi.");
  const dmgOut = Math.max(12, Math.floor(Number(p.atk) * (1.8 + Math.random() * 0.9) - Number(mon.def) * 0.5));
  const dmgIn = Math.max(4, Math.floor(Number(mon.atk) * (0.55 + Math.random() * 0.5) - Number(p.def) * 0.5));
  let xp = Number(p.xp) + Number(mon.xp_reward);
  let lv = Number(p.level);
  let pts = Number(p.stat_points);
  while (xp >= xpForLevel(lv)) {
    xp -= xpForLevel(lv);
    lv += 1;
    pts += 3;
  }
  const newHp = Math.max(1, Math.min(Number(p.max_hp), Number(p.hp) - dmgIn + 10));
  db.prepare("UPDATE players SET xp=?, level=?, gold=gold+?, hp=?, stat_points=?, monsters_slain=monsters_slain+1, updated_at=? WHERE telegram_id=?")
    .run(xp, lv, Number(mon.gold_reward), newHp, pts, nowSec(), ctx.from.id);
  logAction(ctx.from.id, "combat", "monster_win", `${mon.name} yengildi`);
  const kb = new InlineKeyboard().text("⚔️ Yana jang", "act:battle").text("🧪 Davolanish", "act:heal");
  await ctx.reply(
    `⚔️ G‘alaba! ${mon.name} (Lv ${mon.level})\nZarba: ${dmgOut} | Zarar: -${dmgIn}\n+${mon.xp_reward} XP · +${mon.gold_reward} Oltin\n❤️ HP: ${newHp}/${p.max_hp}${lv > Number(p.level) ? `\n🎉 Yangi daraja: Lv ${lv}!` : ""}`,
    { reply_markup: kb }
  );
}

bot.hears("⚔️ Jang", handleBattle);
bot.callbackQuery("act:battle", async (ctx) => { await ctx.answerCallbackQuery(); await handleBattle(ctx); });

async function handleBoss(ctx: { from?: { id: number; first_name: string }; reply: (t: string, o?: object) => Promise<unknown> }, strike = false) {
  if (!ctx.from) return;
  const p = ensurePlayer(ctx.from.id, ctx.from.first_name);
  let boss = db.prepare("SELECT * FROM world_boss_state WHERE id = 1").get() as { monster_id: string; current_hp: number; max_hp: number; wave: number };
  let note = "";
  if (strike) {
    const hit = Math.max(10, Math.floor(Number(p.atk) * (1.2 + Math.random() * 0.6)));
    const nextHp = Math.max(0, boss.current_hp - hit);
    db.prepare("INSERT INTO raid_damage_log (wave, telegram_id, damage, created_at) VALUES (?, ?, ?, ?)").run(boss.wave, ctx.from.id, hit, nowSec());
    db.prepare("UPDATE players SET boss_damage=boss_damage+?, xp=xp+? WHERE telegram_id=?").run(hit, Math.max(10, Math.floor(hit / 4)), ctx.from.id);
    if (nextHp === 0) {
      const nextWave = boss.wave + 1;
      const nextMax = Math.floor(4500 * (1 + nextWave * 0.25));
      db.prepare("UPDATE world_boss_state SET current_hp=?, max_hp=?, wave=?, updated_at=? WHERE id=1").run(nextMax, nextMax, nextWave, nowSec());
      db.prepare("UPDATE players SET gold=gold+400 WHERE telegram_id=?").run(ctx.from.id);
      note = `🏆 Hal qiluvchi zarba (${hit})! +400 Oltin!\n\n`;
    } else {
      db.prepare("UPDATE world_boss_state SET current_hp=?, updated_at=? WHERE id=1").run(nextHp, nowSec());
      note = `⚡ Bossga ${hit} zarar berdingiz!\n\n`;
    }
    boss = db.prepare("SELECT * FROM world_boss_state WHERE id = 1").get() as typeof boss;
  }
  const kb = new InlineKeyboard().text("⚡ Zarba berish", "raid:hit").text("🔄 Yangilash", "raid:view");
  await ctx.reply(`${note}🐉 JAHON BOSS — To‘lqin #${boss.wave}\nHP: [${bar(boss.current_hp, boss.max_hp, 12)}] ${boss.current_hp.toLocaleString()}/${boss.max_hp.toLocaleString()}`, { reply_markup: kb });
}

bot.hears("🐉 Jahon Boss", (ctx) => handleBoss(ctx, false));
bot.callbackQuery("raid:view", async (ctx) => { await ctx.answerCallbackQuery(); await handleBoss(ctx, false); });
bot.callbackQuery("raid:hit", async (ctx) => { await ctx.answerCallbackQuery("Zarba!"); await handleBoss(ctx, true); });

bot.hears("👤 Profil", async (ctx) => {
  if (!ctx.from) return;
  const p = ensurePlayer(ctx.from.id, ctx.from.first_name);
  const kb = new InlineKeyboard();
  if (Number(p.stat_points) > 0) kb.text("+ATK", "stat:atk").text("+DEF", "stat:def").text("+HP", "stat:hp").row();
  kb.text("💤 HP/MP to‘ldirish", "act:rest");
  await ctx.reply(
    `👤 ${p.username} (ID: ${ctx.from.id})\nLv ${p.level} · 💰 ${p.gold} Oltin · ✨ Ball: ${p.stat_points}\n❤️ HP: ${p.hp}/${p.max_hp} | 💧 MP: ${p.mp}/${p.max_mp}\n⚔️ ATK: ${p.atk} | 🛡 DEF: ${p.def} | 💥 CRIT: ${p.crit}%`,
    { reply_markup: kb }
  );
});

bot.callbackQuery(/^stat:(atk|def|hp)$/, async (ctx) => {
  const s = ctx.match[1];
  const col = s === "hp" ? "max_hp" : s;
  const inc = s === "hp" ? 18 : s === "atk" ? 3 : 2;
  const res = db.prepare(`UPDATE players SET ${col}=${col}+?, stat_points=stat_points-1 WHERE telegram_id=? AND stat_points>0`).run(inc, ctx.from.id);
  await ctx.answerCallbackQuery(res.changes ? `+${inc} ${s.toUpperCase()}!` : "Bo'sh ball yo'q!");
});

bot.callbackQuery("act:rest", async (ctx) => {
  db.prepare("UPDATE players SET hp=max_hp, mp=max_mp WHERE telegram_id=?").run(ctx.from.id);
  await ctx.answerCallbackQuery("HP va MP to‘liq tiklandi!");
});

async function handleHeal(ctx: { from?: { id: number; first_name: string }; reply: (t: string) => Promise<unknown> }) {
  if (!ctx.from) return;
  const p = ensurePlayer(ctx.from.id, ctx.from.first_name);
  const pot = db.prepare(
    `SELECT inv.item_id, i.name, i.heal_hp, i.heal_mp FROM inventory inv
     JOIN items i ON i.id = inv.item_id WHERE inv.telegram_id=? AND inv.qty>0 AND i.heal_hp>0 LIMIT 1`
  ).get(ctx.from.id) as { item_id: string; name: string; heal_hp: number; heal_mp: number } | undefined;
  if (!pot) return ctx.reply("Inventarda shifo dorisi yo‘q.");
  db.prepare("UPDATE inventory SET qty=qty-1 WHERE telegram_id=? AND item_id=?").run(ctx.from.id, pot.item_id);
  db.prepare("UPDATE players SET hp=MIN(max_hp, hp+?), mp=MIN(max_mp, mp+?) WHERE telegram_id=?").run(pot.heal_hp, pot.heal_mp, ctx.from.id);
  await ctx.reply(`🧪 ${pot.name} ichildi! HP: ${Math.min(Number(p.max_hp), Number(p.hp) + pot.heal_hp)}/${p.max_hp}`);
}

bot.hears("🧪 Davolanish", handleHeal);
bot.callbackQuery("act:heal", async (ctx) => { await ctx.answerCallbackQuery(); await handleHeal(ctx); });

bot.hears("🎒 Inventar", async (ctx) => {
  if (!ctx.from) return;
  ensurePlayer(ctx.from.id, ctx.from.first_name);
  const rows = db.prepare(
    `SELECT i.id, i.name, inv.qty FROM inventory inv JOIN items i ON i.id = inv.item_id
     WHERE inv.telegram_id=? AND inv.qty>0 LIMIT 12`
  ).all(ctx.from.id) as Array<{ id: string; name: string; qty: number }>;
  await ctx.reply(rows.length ? "🎒 Inventar:\n" + rows.map((r) => `• ${r.name} ×${r.qty}`).join("\n") : "🎒 Sumkangiz bo‘sh.");
});

bot.hears("🛒 Do‘kon", async (ctx) => {
  if (!ctx.from) return;
  const p = ensurePlayer(ctx.from.id, ctx.from.first_name);
  const items = db.prepare("SELECT id, name, price FROM items ORDER BY price ASC LIMIT 6").all() as Array<{ id: string; name: string; price: number }>;
  const kb = new InlineKeyboard();
  for (const it of items) kb.text(`${it.name} (${it.price}g)`, `buy:${it.id}`).row();
  await ctx.reply(`🛒 Do‘kon | 💰 Oltiningiz: ${p.gold}`, { reply_markup: kb });
});

bot.callbackQuery(/^buy:(.+)$/, async (ctx) => {
  const it = db.prepare("SELECT id, name, price FROM items WHERE id=?").get(ctx.match[1]) as { id: string; name: string; price: number } | undefined;
  if (!it) return ctx.answerCallbackQuery("Topilmadi");
  const paid = db.prepare("UPDATE players SET gold=gold-? WHERE telegram_id=? AND gold>=?").run(it.price, ctx.from.id, it.price);
  if (!paid.changes) return ctx.answerCallbackQuery({ text: "Oltin yetarli emas!", show_alert: true });
  db.prepare(`INSERT INTO inventory (telegram_id, item_id, qty) VALUES (?, ?, 1) ON CONFLICT(telegram_id, item_id) DO UPDATE SET qty=qty+1`).run(ctx.from.id, it.id);
  await ctx.answerCallbackQuery(`Sotib olindi: ${it.name}!`);
});

bot.hears("🏪 Bozor", async (ctx) => {
  const rows = db.prepare(
    `SELECT m.id, i.name, m.price_gold FROM market_listings m JOIN items i ON i.id = m.item_id WHERE m.status='active' LIMIT 8`
  ).all() as Array<{ id: string; name: string; price_gold: number }>;
  await ctx.reply(rows.length ? "🏪 Bozor:\n" + rows.map((r) => `• ${r.name} — ${r.price_gold}g`).join("\n") : "🏪 Bozorda hozircha buyum yo‘q.");
});

bot.hears("🏆 Reyting", async (ctx) => {
  const rows = db.prepare("SELECT username, level, boss_damage FROM players ORDER BY level DESC, boss_damage DESC LIMIT 10")
    .all() as Array<{ username: string; level: number; boss_damage: number }>;
  await ctx.reply("🏆 Top-10 Qahramonlar:\n" + (rows.map((r, i) => `${i + 1}. ${r.username} — Lv ${r.level} (${r.boss_damage.toLocaleString()})`).join("\n") || "Hali yo‘q."));
});

bot.hears("🛡 Admin panel", async (ctx) => {
  if (!isAdmin(ctx.from?.id)) return ctx.reply("Ruxsat yo‘q.");
  const kb = new InlineKeyboard().text("📊 Statistika", "adm:stats").text("👥 O‘yinchilar", "adm:players");
  await ctx.reply("🛡 Admin Panel:", { reply_markup: kb });
});

bot.callbackQuery("adm:stats", async (ctx) => {
  if (!isAdmin(ctx.from?.id)) return ctx.answerCallbackQuery("Ruxsat yo‘q");
  const total = (db.prepare("SELECT COUNT(*) AS c FROM players").get() as { c: number }).c;
  const banned = (db.prepare("SELECT COUNT(*) AS c FROM player_moderation WHERE banned=1").get() as { c: number }).c;
  await ctx.answerCallbackQuery();
  await ctx.reply(`📊 O‘yinchilar: ${total} | Bloklanganlar: ${banned}`);
});

bot.callbackQuery("adm:players", async (ctx) => {
  if (!isAdmin(ctx.from?.id)) return ctx.answerCallbackQuery("Ruxsat yo‘q");
  const rows = db.prepare("SELECT telegram_id, username, level FROM players ORDER BY updated_at DESC LIMIT 8")
    .all() as Array<{ telegram_id: number; username: string; level: number }>;
  const kb = new InlineKeyboard();
  for (const r of rows) kb.text(`${r.username} Lv ${r.level}`, `adm:p:${r.telegram_id}`).row();
  await ctx.answerCallbackQuery();
  await ctx.reply("👥 O‘yinchini tanlang:", { reply_markup: kb });
});

bot.callbackQuery(/^adm:p:(\d+)$/, async (ctx) => {
  if (!isAdmin(ctx.from?.id)) return ctx.answerCallbackQuery("Ruxsat yo‘q");
  const tid = parsePositiveId(ctx.match[1]);
  if (!tid) return ctx.answerCallbackQuery();
  const p = db.prepare("SELECT * FROM players WHERE telegram_id=?").get(tid) as Record<string, number | string> | undefined;
  if (!p) return ctx.answerCallbackQuery("Topilmadi");
  const kb = new InlineKeyboard()
    .text("+500 Oltin", `adm:g:${tid}:500`).text("Ban", `adm:ban:${tid}`).row()
    .text("Unban", `adm:unban:${tid}`).text("Reset", `adm:rst:${tid}`);
  await ctx.answerCallbackQuery();
  await ctx.reply(`ID: ${tid} | ${p.username} | Lv ${p.level} | ${p.gold}g`, { reply_markup: kb });
});

bot.callbackQuery(/^adm:g:(\d+):(-?\d+)$/, async (ctx) => {
  if (!isAdmin(ctx.from?.id)) return ctx.answerCallbackQuery("Ruxsat yo‘q");
  const tid = Number(ctx.match[1]), amt = Number(ctx.match[2]);
  db.prepare("UPDATE players SET gold=MAX(0, gold+?) WHERE telegram_id=?").run(amt, tid);
  logAction(tid, "admin", "gold_adjust", `Admin oltin: ${amt >= 0 ? "+" : ""}${amt}g`, String(ctx.from?.id));
  await ctx.answerCallbackQuery(`Oltin yangilandi (${amt >= 0 ? "+" : ""}${amt}g)`);
});

bot.callbackQuery(/^adm:ban:(\d+)$/, async (ctx) => {
  if (!isAdmin(ctx.from?.id)) return ctx.answerCallbackQuery("Ruxsat yo‘q");
  const tid = Number(ctx.match[1]);
  db.prepare(`INSERT INTO player_moderation (telegram_id, banned, ban_reason, updated_at) VALUES (?, 1, 'Admin', ?) ON CONFLICT(telegram_id) DO UPDATE SET banned=1, updated_at=excluded.updated_at`).run(tid, nowSec());
  await ctx.answerCallbackQuery("Bloklandi!");
});

bot.callbackQuery(/^adm:unban:(\d+)$/, async (ctx) => {
  if (!isAdmin(ctx.from?.id)) return ctx.answerCallbackQuery("Ruxsat yo‘q");
  db.prepare("UPDATE player_moderation SET banned=0, ban_reason='', updated_at=? WHERE telegram_id=?").run(nowSec(), Number(ctx.match[1]));
  await ctx.answerCallbackQuery("Blokdan chiqarildi!");
});

bot.callbackQuery(/^adm:rst:(\d+)$/, async (ctx) => {
  if (!isAdmin(ctx.from?.id)) return ctx.answerCallbackQuery("Ruxsat yo‘q");
  db.prepare("UPDATE players SET level=1, xp=0, gold=160, stat_points=2, boss_damage=0, monsters_slain=0, updated_at=? WHERE telegram_id=?").run(nowSec(), Number(ctx.match[1]));
  await ctx.answerCallbackQuery("Reset qilindi!");
});

bot.start();
