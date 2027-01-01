-- Kaldor RPG Telegram Bot Database Schema (SQLite)
-- 100% tugmalar orqali o'ynaladigan bot uchun to'liq baza (24 yirtqich, 48 buyum).

CREATE TABLE IF NOT EXISTS players (
  telegram_id        INTEGER PRIMARY KEY,
  username           TEXT NOT NULL,
  hero_class         TEXT NOT NULL DEFAULT 'knight',
  level              INTEGER NOT NULL DEFAULT 1,
  xp                 INTEGER NOT NULL DEFAULT 0,
  gold               INTEGER NOT NULL DEFAULT 160,
  hp                 INTEGER NOT NULL DEFAULT 210,
  max_hp             INTEGER NOT NULL DEFAULT 210,
  mp                 INTEGER NOT NULL DEFAULT 75,
  max_mp             INTEGER NOT NULL DEFAULT 75,
  atk                INTEGER NOT NULL DEFAULT 24,
  def                INTEGER NOT NULL DEFAULT 14,
  crit               INTEGER NOT NULL DEFAULT 12,
  stat_points        INTEGER NOT NULL DEFAULT 2,
  boss_damage        INTEGER NOT NULL DEFAULT 0,
  monsters_slain     INTEGER NOT NULL DEFAULT 0,
  village_level      INTEGER NOT NULL DEFAULT 1,
  last_village_claim INTEGER NOT NULL DEFAULT 0,
  avatar_frame       TEXT NOT NULL DEFAULT 'iron',
  avatar_emblem      TEXT NOT NULL DEFAULT 'sword',
  avatar_cloak       TEXT NOT NULL DEFAULT '#9E322D',
  avatar_title       TEXT NOT NULL DEFAULT 'Sanctum Wanderer',
  equipped_weapon    TEXT,
  equipped_armor     TEXT,
  equipped_helm      TEXT,
  equipped_relic     TEXT,
  updated_at         INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS items (
  id               TEXT PRIMARY KEY,
  name             TEXT NOT NULL,
  slot             TEXT NOT NULL,
  rarity           TEXT NOT NULL,
  level_req        INTEGER NOT NULL,
  price            INTEGER NOT NULL,
  bonus_atk        INTEGER NOT NULL DEFAULT 0,
  bonus_def        INTEGER NOT NULL DEFAULT 0,
  bonus_hp         INTEGER NOT NULL DEFAULT 0,
  bonus_mp         INTEGER NOT NULL DEFAULT 0,
  bonus_crit       INTEGER NOT NULL DEFAULT 0,
  heal_hp          INTEGER NOT NULL DEFAULT 0,
  heal_mp          INTEGER NOT NULL DEFAULT 0,
  description      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS monsters (
  id               TEXT PRIMARY KEY,
  name             TEXT NOT NULL,
  biome            TEXT NOT NULL,
  level            INTEGER NOT NULL,
  max_hp           INTEGER NOT NULL,
  atk              INTEGER NOT NULL,
  def              INTEGER NOT NULL,
  xp_reward        INTEGER NOT NULL,
  gold_reward      INTEGER NOT NULL,
  is_boss          INTEGER NOT NULL DEFAULT 0,
  special_name     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS inventory (
  telegram_id      INTEGER NOT NULL,
  item_id          TEXT NOT NULL,
  qty              INTEGER NOT NULL DEFAULT 1,
  PRIMARY KEY (telegram_id, item_id),
  FOREIGN KEY (telegram_id) REFERENCES players(telegram_id) ON DELETE CASCADE,
  FOREIGN KEY (item_id) REFERENCES items(id)
);

CREATE TABLE IF NOT EXISTS market_listings (
  id               TEXT PRIMARY KEY,
  seller_id        INTEGER NOT NULL,
  item_id          TEXT NOT NULL,
  qty              INTEGER NOT NULL DEFAULT 1,
  price_gold       INTEGER NOT NULL,
  status           TEXT NOT NULL DEFAULT 'active',
  created_at       INTEGER NOT NULL,
  FOREIGN KEY (seller_id) REFERENCES players(telegram_id),
  FOREIGN KEY (item_id) REFERENCES items(id)
);

CREATE TABLE IF NOT EXISTS world_boss_state (
  id               INTEGER PRIMARY KEY CHECK (id = 1),
  monster_id       TEXT NOT NULL,
  current_hp       INTEGER NOT NULL,
  max_hp           INTEGER NOT NULL,
  wave             INTEGER NOT NULL DEFAULT 1,
  updated_at       INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS raid_damage_log (
  id               INTEGER PRIMARY KEY AUTOINCREMENT,
  wave             INTEGER NOT NULL,
  telegram_id      INTEGER NOT NULL,
  damage           INTEGER NOT NULL,
  created_at       INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS daily_progress (
  telegram_id      INTEGER NOT NULL,
  date_key         TEXT NOT NULL,
  monsters_slain   INTEGER NOT NULL DEFAULT 0,
  boss_damage      INTEGER NOT NULL DEFAULT 0,
  trades_done      INTEGER NOT NULL DEFAULT 0,
  claimed_json     TEXT NOT NULL DEFAULT '[]',
  PRIMARY KEY (telegram_id, date_key)
);

CREATE TABLE IF NOT EXISTS player_logs (
  id               INTEGER PRIMARY KEY AUTOINCREMENT,
  telegram_id      INTEGER NOT NULL,
  category         TEXT NOT NULL,
  action           TEXT NOT NULL,
  summary          TEXT NOT NULL,
  delta            TEXT,
  actor_id         TEXT,
  created_at       INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_player_logs_user ON player_logs(telegram_id, created_at DESC);

CREATE TABLE IF NOT EXISTS player_moderation (
  telegram_id      INTEGER PRIMARY KEY,
  banned           INTEGER NOT NULL DEFAULT 0,
  ban_reason       TEXT NOT NULL DEFAULT '',
  muted_until      INTEGER,
  mute_reason      TEXT NOT NULL DEFAULT '',
  warnings         INTEGER NOT NULL DEFAULT 0,
  updated_at       INTEGER NOT NULL,
  FOREIGN KEY (telegram_id) REFERENCES players(telegram_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS player_messages (
  id               INTEGER PRIMARY KEY AUTOINCREMENT,
  telegram_id      INTEGER NOT NULL,
  kind             TEXT NOT NULL,
  body             TEXT NOT NULL,
  sender           TEXT NOT NULL DEFAULT 'Admin',
  created_at       INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS admin_ideas (
  id               TEXT PRIMARY KEY,
  title            TEXT NOT NULL,
  description      TEXT NOT NULL,
  category         TEXT NOT NULL,
  created_at       INTEGER NOT NULL
);

-- Seed 24 Monsters
INSERT OR IGNORE INTO monsters
  (id, name, biome, level, max_hp, atk, def, xp_reward, gold_reward, is_boss, special_name)
VALUES
('mon_ash_imp', 'Cinder Stalker', 'ashlands', 1, 160, 16, 4, 55, 34, 0, 'Coal Snap'),
('mon_ash_guard', 'Scorched Footman', 'ashlands', 2, 230, 20, 6, 75, 46, 0, 'Basalt Bash'),
('mon_ash_shade', 'Gatehouse Lanternist', 'ashlands', 3, 310, 26, 8, 100, 62, 0, 'Soot Thrust'),
('mon_ash_drake', 'Crag Drakelet', 'ashlands', 3, 380, 30, 10, 130, 84, 0, 'Ash Breath'),
('mon_ash_ram', 'Forge Colossus', 'ashlands', 4, 490, 35, 13, 165, 110, 0, 'Anvil Drop'),
('boss_ash_wyvern', 'Ignis, Ash Wyvern', 'ashlands', 5, 820, 42, 15, 340, 260, 1, 'Cinder Tempest'),
('mon_snc_acolyte', 'Crypt Lantern-Bearer', 'sanctum', 5, 560, 41, 15, 210, 135, 0, 'Pale Reap'),
('mon_snc_pillar', 'Moss Sentinel', 'sanctum', 6, 690, 46, 19, 255, 165, 0, 'Quake Fist'),
('mon_snc_viper', 'Vault Skirmisher', 'sanctum', 6, 740, 52, 18, 280, 180, 0, 'Damp Fang'),
('mon_snc_warden', 'Silent Halberdier', 'sanctum', 7, 880, 58, 21, 330, 215, 0, 'Soul Sweep'),
('mon_snc_brute', 'Runestone Juggernaut', 'sanctum', 8, 1060, 63, 25, 390, 250, 0, 'Glyph Crush'),
('boss_snc_golem', 'Talos, Rune Colossus', 'sanctum', 8, 1580, 70, 28, 620, 460, 1, 'Sanctum Shatter'),
('mon_frs_wisp', 'Rime Lanternist', 'frostspire', 9, 1180, 74, 25, 460, 310, 0, 'Glacial Thrust'),
('mon_frs_drake', 'Borealis Wyvern', 'frostspire', 9, 1320, 81, 26, 510, 345, 0, 'Sleet Dive'),
('mon_frs_titan', 'Glacier Bulwark', 'frostspire', 10, 1560, 86, 32, 580, 390, 0, 'Permafrost Slam'),
('mon_frs_knight', 'Vespera Revenant', 'frostspire', 10, 1690, 94, 31, 640, 430, 0, 'Frost Guillotine'),
('mon_frs_brood', 'Spire Matriarch', 'frostspire', 11, 1920, 102, 34, 720, 490, 0, 'Hailstorm Wing'),
('boss_frs_wraith', 'Vaelor, Spectral Warden', 'frostspire', 12, 2680, 112, 38, 1080, 780, 1, 'Lantern Judgment'),
('mon_rft_reaper', 'Riftbound Stalker', 'rift', 12, 2350, 116, 38, 840, 560, 0, 'Void Scythe'),
('mon_rft_colossus', 'Brimstone Goliath', 'rift', 13, 2780, 125, 44, 940, 640, 0, 'Core Eruption'),
('mon_rft_drake', 'Eclipse Drake', 'rift', 13, 3050, 134, 43, 1050, 710, 0, 'Solar Flare'),
('mon_rft_keeper', 'Arch-Warden Echo', 'rift', 14, 3420, 145, 46, 1180, 810, 0, 'Rift Verdict'),
('mon_rft_titan', 'Obsidian Monarch', 'rift', 15, 3980, 154, 52, 1350, 950, 0, 'Cataclysm Fist'),
('boss_rft_sovereign', 'Kaldor, Elder Ash Wyvern', 'rift', 16, 5600, 172, 55, 2200, 1600, 1, 'Abyssal Supernova');

-- Seed 48 Items
INSERT OR IGNORE INTO items
  (id, name, slot, rarity, level_req, price, bonus_atk, bonus_def, bonus_hp, bonus_mp, bonus_crit, heal_hp, heal_mp, description)
VALUES
('wpn_rust_blade', 'Weathered Shortsword', 'weapon', 'common', 1, 45, 7, 0, 0, 0, 0, 0, 0, 'Reliable iron blade issued to new sanctum recruits.'),
('wpn_ash_bow', 'Ashwood Recurve', 'weapon', 'common', 1, 50, 6, 0, 0, 0, 3, 0, 0, 'Balanced timber bow tuned for rapid firing.'),
('wpn_iron_sabre', 'Guild Iron Sabre', 'weapon', 'uncommon', 2, 110, 12, 0, 0, 0, 2, 0, 0, 'Curved guard steel favored by caravan escorts.'),
('wpn_rune_wand', 'Carved Birch Wand', 'weapon', 'uncommon', 2, 125, 11, 0, 0, 20, 0, 0, 0, 'Channels steady sanctum mana without strain.'),
('wpn_basalt_mace', 'Basalt Maul', 'weapon', 'rare', 4, 240, 20, 4, 0, 0, 0, 0, 0, 'Chipped from a fallen colossus. Heavy impact.'),
('wpn_frost_spear', 'Frostspire Pike', 'weapon', 'rare', 5, 280, 24, 0, 0, 0, 5, 0, 0, 'Chilled steel head that pierces scaled hides.'),
('wpn_ember_fang', 'Emberfang Greatsword', 'weapon', 'epic', 6, 520, 34, 0, 30, 0, 8, 0, 0, 'Forged in wyvern coals; radiates warm fury.'),
('wpn_wraith_halberd', 'Lanternkeeper Halberd', 'weapon', 'epic', 7, 610, 38, 0, 0, 28, 6, 0, 0, 'Tarnished polearm carried by spectral wardens.'),
('wpn_star_bow', 'Whispering Longbow', 'weapon', 'epic', 8, 690, 42, 0, 0, 0, 12, 0, 0, 'String hums cleanly even in gale winds.'),
('wpn_dawn_staff', 'Sanctum Dawnstaff', 'weapon', 'legendary', 10, 1250, 54, 0, 0, 55, 10, 0, 0, 'A golden conduit bound with ancient ring runes.'),
('wpn_obsidian_edge', 'Obsidian Sovereign', 'weapon', 'legendary', 11, 1480, 64, 0, 60, 0, 14, 0, 0, 'Cleft from volcanic glass and tempered in blood.'),
('wpn_kaldor_axe', 'Kaldor Warcleaver', 'weapon', 'legendary', 12, 1650, 70, 10, 90, 0, 0, 0, 0, 'Heirloom broadaxe of the citadel founders.'),
('arm_tunic', 'Traveler Linen Coat', 'armor', 'common', 1, 40, 0, 5, 20, 0, 0, 0, 0, 'Quilted padding over weathered canvas.'),
('arm_leather', 'Stitched Brigandine', 'armor', 'uncommon', 2, 105, 0, 9, 40, 0, 0, 0, 0, 'Light riveted plates built for agile footwork.'),
('arm_chain', 'Sanctum Chainmail', 'armor', 'uncommon', 3, 155, 0, 13, 55, 0, 0, 0, 0, 'Interlocking steel links oiled against dampness.'),
('arm_moss_plate', 'Mossbound Cuirass', 'armor', 'rare', 4, 250, 0, 18, 85, 0, 0, 0, 0, 'Stone-hard chestplate etched with vigor runes.'),
('arm_frost_cloak', 'Frostweave Mantle', 'armor', 'rare', 5, 295, 0, 16, 70, 25, 0, 0, 0, 'Fur-lined cloak woven with insulating threads.'),
('arm_ash_plate', 'Cindersteel Plate', 'armor', 'epic', 6, 540, 6, 26, 130, 0, 0, 0, 0, 'Blackened steel resistant to wyvern flame.'),
('arm_warden_robe', 'Spectral Vestments', 'armor', 'epic', 7, 620, 0, 22, 100, 48, 0, 0, 0, 'Flowing slate robes steeped in lantern mist.'),
('arm_dragonscale', 'Wyvernscale Hauberk', 'armor', 'legendary', 9, 1180, 12, 36, 195, 0, 0, 0, 0, 'Overlapping obsidian scales lighter than iron.'),
('arm_citadel_aegis', 'Citadel Bastion Plate', 'armor', 'legendary', 11, 1420, 0, 44, 240, 0, 0, 0, 0, 'Masterwork full plate inlaid with antique gold.'),
('arm_rift_shroud', 'Riftwalker Shroud', 'armor', 'legendary', 12, 1580, 0, 38, 180, 60, 10, 0, 0, 'Wards the bearer against crushing void blows.'),
('hlm_hood', 'Canvas Scout Hood', 'helm', 'common', 1, 35, 0, 3, 15, 0, 0, 0, 0, 'Keeps ash and rain out of your eyes.'),
('hlm_cap', 'Iron Kettle Helm', 'helm', 'uncommon', 2, 90, 0, 6, 28, 0, 0, 0, 0, 'Broad-brimmed steel cap common among guards.'),
('hlm_cowl', 'Rune-Seam Cowl', 'helm', 'rare', 4, 210, 0, 9, 0, 24, 3, 0, 0, 'Subtle geometric sigils clear the mind.'),
('hlm_visor', 'Ashland Barbute', 'helm', 'rare', 5, 245, 0, 13, 48, 0, 0, 0, 0, 'Narrow-slit helm forged for close duels.'),
('hlm_horned', 'Obsidian Crest Helm', 'helm', 'epic', 7, 490, 5, 18, 82, 0, 0, 0, 0, 'Crowned with carved basalt ridges.'),
('hlm_halo', 'Warden Iron Diadem', 'helm', 'epic', 8, 560, 0, 15, 0, 35, 6, 0, 0, 'Sharpens focus under crushing blows.'),
('hlm_crown_gold', 'Gilded Sovereign Crown', 'helm', 'legendary', 10, 1120, 12, 24, 110, 0, 5, 0, 0, 'Symbol of the Sanctum High Champion.'),
('hlm_wyvern_skull', 'Ashen Drake Visage', 'helm', 'legendary', 12, 1390, 0, 28, 140, 0, 8, 0, 0, 'Sculpted from the brow plate of an elder drake.'),
('rel_pebble', 'Warm Hearth Charm', 'relic', 'common', 1, 40, 0, 0, 25, 10, 0, 0, 0, 'A smooth river stone radiating steady warmth.'),
('rel_band', 'Brass Guild Signet', 'relic', 'uncommon', 2, 120, 4, 0, 0, 0, 3, 0, 0, 'Grants favor with Sanctum traders.'),
('rel_amber', 'Ember Tear Pendant', 'relic', 'rare', 4, 260, 8, 0, 30, 0, 4, 0, 0, 'Traps a flicker of eternal citadel fire.'),
('rel_rune_ring', 'Teal Glyph Band', 'relic', 'rare', 5, 290, 6, 4, 0, 36, 0, 0, 0, 'Pulses softly when casting spells.'),
('rel_lantern', 'Warden Pocket Lantern', 'relic', 'epic', 7, 580, 12, 0, 0, 20, 9, 0, 0, 'Reveals weak seams in monster armor.'),
('rel_colossus_core', 'Runestone Heart', 'relic', 'epic', 8, 650, 0, 12, 120, 0, 0, 0, 0, 'Heavy pulsing core of a fallen guardian.'),
('rel_kaldor_seal', 'Seal of Kaldor', 'relic', 'legendary', 10, 1300, 20, 14, 110, 0, 8, 0, 0, 'Royal wax-and-gold crest bearing ancient might.'),
('rel_eclipse_eye', 'Ashen Eclipse Eye', 'relic', 'legendary', 12, 1620, 26, 0, 0, 45, 14, 0, 0, 'Bends fate toward decisive critical strikes.'),
('pot_hp_sm', 'Crimson Vial', 'consumable', 'common', 1, 22, 0, 0, 0, 0, 0, 95, 0, 'Restores 95 HP immediately in battle.'),
('pot_hp_md', 'Ruby Draught', 'consumable', 'uncommon', 1, 52, 0, 0, 0, 0, 0, 220, 0, 'Restores 220 HP immediately in battle.'),
('pot_hp_lg', 'Sanctum Vitality Elixir', 'consumable', 'rare', 1, 110, 0, 0, 0, 0, 0, 460, 35, 'Restores 460 HP and 35 MP.'),
('pot_mp_sm', 'Teal Mana Tonic', 'consumable', 'common', 1, 26, 0, 0, 0, 0, 0, 0, 60, 'Restores 60 MP immediately.'),
('pot_mp_lg', 'Astral Conduit Flask', 'consumable', 'rare', 1, 95, 0, 0, 0, 0, 0, 120, 130, 'Restores 130 MP and 120 HP.'),
('pot_feast', 'Citadel War Ration', 'consumable', 'epic', 1, 195, 0, 0, 0, 0, 0, 750, 150, 'Full vigor surge: restores 750 HP and 150 MP.'),
('mat_ash_shard', 'Ember Ash Shard', 'material', 'common', 1, 18, 0, 0, 0, 0, 0, 0, 0, 'Warm mineral prized by citadel smiths.'),
('mat_rune_dust', 'Sanctum Rune Dust', 'material', 'uncommon', 1, 38, 0, 0, 0, 0, 0, 0, 0, 'Shimmering powder scraped from obelisks.'),
('mat_wyvern_scale', 'Obsidian Wyvern Scale', 'material', 'rare', 1, 95, 0, 0, 0, 0, 0, 0, 0, 'Dense fire-tempered scale traded at high gold.'),
('mat_soul_wick', 'Lantern Wraith Wick', 'material', 'epic', 1, 180, 0, 0, 0, 0, 0, 0, 0, 'Rare catalyst sought after in guild auctions.');
