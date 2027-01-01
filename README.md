# Kaldor RPG — Tugmalar Orqali O'ynaladigan Telegram Bot

WebApp yoki HTTPS domen kerak EMAS — o'yin to'liq Telegram ichidagi pastki
menyu (ReplyKeyboard) va inline tugmalar orqali ishlaydi!

1. Telegram da @BotFather ga kirib yangi bot yarating va BOT_TOKEN oling.

2. Loyiha papkasida .env fayl yarating:
   BOT_TOKEN=123456:ABCDEF_sizning_tokeningiz
   ADMIN_IDS=123456789
   DB_PATH=kaldor.db

3. SQLite bazani yarating (24 ta yirtqich va 48 ta buyum bilan):
   sqlite3 kaldor.db < schema.sql

4. Python botni ishga tushirish (tavsiya etiladi — eng to'liq versiya):
   pip install "aiogram>=3.4,<4" aiosqlite python-dotenv
   python bot.py

   Yoki TypeScript (grammY) botni ishga tushirish:
   npm install grammy better-sqlite3 dotenv tsx
   npx tsx bot.ts

5. Tugmalar va imkoniyatlar:
   - O'yinchilar uchun: ⚔️ Jang, 🐉 Jahon Boss, 👤 Profil (stat kuchaytirish + sinf),
     🎒 Inventar (kiyish, ichish, NPC ga sotish, bozorga qo'yish), 🧪 Davolanish,
     🛒 Do'kon, 🏪 Bozor, 🏆 Reyting, 📅 Kunlik vazifa, 🏰 Qishloq.
   - Adminlar uchun (faqat ADMIN_IDS dagilar ko'radi): 🛡 Admin panel
     (Statistika, O'yinchilar ro'yxati, ID bo'yicha qidirish, +500g/-500g, +1 Daraja,
     HP dori berish, Ban/Unban, Mute/Unmute, Ogohlantirish, Xabar, Loglar, Reset, Broadcast).
