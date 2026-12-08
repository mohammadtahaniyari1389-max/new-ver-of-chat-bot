# -*- coding: utf-8 -*-
"""
ربات چت ناشناس تلگرام  (aiogram 3 + SQLite)
اجرا:  pip install -r requirements.txt  ->  .env بساز  ->  python bot.py
"""
import asyncio
import html
import logging
import math
import os
import re
import secrets
import time
from collections import deque
from pathlib import Path
from urllib.parse import quote

import aiosqlite
from aiogram import Bot, Dispatcher, F, BaseMiddleware, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    CallbackQuery, FSInputFile, InlineKeyboardButton, InlineKeyboardMarkup,
    KeyboardButton, Message, ReplyKeyboardMarkup, ReplyKeyboardRemove,
)
from aiogram.utils.keyboard import ReplyKeyboardBuilder
from dotenv import load_dotenv

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("anonbot")

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
OWNER_ID = int(os.getenv("OWNER_ID", "0") or 0)
PROXY_URL = os.getenv("PROXY_URL", "").strip() or None
DB_PATH = os.getenv("DB_PATH", "anon.db")
BACKUP_DIR = Path(os.getenv("BACKUP_DIR", "backups"))
if not BOT_TOKEN or not OWNER_ID:
    raise SystemExit("BOT_TOKEN و OWNER_ID را در فایل .env تنظیم کن.")

# ---------------------------------------------------------------- تنظیمات و متن‌های قابل ویرایش
D = {}  # key -> (default, label, kind)   kind: num | text(HTML) | plain


def reg(key, default, label, kind):
    D[key] = (default, label, kind)


# اعداد
reg("cost_gender", "2", "هزینه جستجوی دختر/پسر (سکه)", "num")
reg("cost_request", "1", "هزینه درخواست چت (سکه)", "num")
reg("cost_dm", "0", "هزینه پیام دایرکت (سکه)", "num")
reg("ref_reward", "20", "پاداش دعوت هر دوست (سکه)", "num")
reg("welcome_coins", "5", "سکه هدیه ثبت‌نام", "num")
reg("min_chat_sec", "120", "حداقل مدت چت موفق (ثانیه)", "num")
reg("backup_hours", "12", "فاصله بکاپ خودکار (ساعت)", "num")
reg("min_age", "18", "حداقل سن ثبت‌نام", "num")
reg("filter_links", "1", "فیلتر لینک/آیدی در چت (1 روشن / 0 خاموش)", "num")
reg("protect", "1", "جلوگیری از فوروارد/ذخیره پیام‌ها (1/0)", "num")
# متن‌ها
reg("vip_keyword", "", "کلمه کلیدی سکه نامحدود", "plain")
reg("card_info", "💳 شماره کارت: 0000-0000-0000-0000\nبه نام: ...\n\nمبلغ را واریز کن و عکس رسید را بفرست.", "اطلاعات پرداخت", "text")
reg("welcome", "سلام {name} 👋\nبه ربات چت ناشناس خوش اومدی!\nاز منوی پایین یکی را انتخاب کن 👇", "پیام خوش‌آمد", "text")
reg("help_user", "📖 <b>راهنمای ربات</b>\n\n🔗 <b>وصلم کن به یه ناشناس</b>: جستجوی شانسی رایگانه؛ جستجوی دختر/پسر سکه دارد (فقط اگر چت موفق باشد کسر می‌شود).\n📍 <b>افراد نزدیک</b>: کاربران نزدیک به تو را می‌بینی و می‌توانی درخواست چت بدهی.\n🔎 <b>جستجوی کاربران</b>: با آیدی، استان یا جنسیت.\n👤 <b>پروفایل</b>: مشاهده و ویرایش اطلاعاتت.\n💰 <b>سکه</b>: موجودی، تعرفه و خرید.\n🎁 <b>معرفی به دوستان</b>: با لینک اختصاصی سکه رایگان بگیر.\n📨 <b>لینک ناشناس من</b>: دیگران بدون افشای هویت بهت پیام می‌دهند.\n\nدر چت: ❌ پایان، ⏭ بعدی، 🚨 گزارش.", "راهنمای کاربر", "text")
reg("help_admin", "🛠 <b>راهنمای ادمین</b>\n\n• پنل مدیریت: /panel\n• 🧾 سفارش‌ها: رسید را ببین و تایید/رد کن (تایید = شارژ خودکار + بکاپ)\n• 🚨 گزارش‌ها: بررسی، بن کاربر یا رد گزارش\n• 👥 کاربران: جستجو با آیدی ناشناس، بن/رفع بن\n\n(راهنمای کاربر عادی هم برای تو فعال است.)", "راهنمای ادمین", "text")
reg("help_owner", "👑 <b>راهنمای مالک</b>\n\nهمه‌چیز از /panel قابل تغییر است:\n• ⚙️ قیمت‌ها و اعداد • 📝 همه متن‌ها و دکمه‌ها • 🛍 بسته‌های سکه\n• 👮 ادمین‌ها + لینک دعوت • 👥 مدیریت کاربران (سکه/بن/نامحدود)\n• 📢 ارسال همگانی • 💾 بکاپ • 🔑 کلمه کلیدی سکه نامحدود\n\nمتن‌ها HTML هستند و ایموجی پرمیوم هم در ذخیره حفظ می‌شود (فقط کافیست در همان ربات متن را بفرستی).", "راهنمای مالک", "text")
reg("t_searching", "🔎 در حال جستجو برای یک ناشناس...\nبه محض پیدا شدن وصل می‌شوی.", "متن در حال جستجو", "text")
reg("t_chat_started", "✅ <b>وصل شدی!</b>\nمی‌توانی پیام، عکس، ویس و استیکر بفرستی.", "متن شروع چت", "text")
reg("t_chat_ended", "🔚 چت تمام شد.", "متن پایان چت", "text")
reg("t_no_coin", "😕 سکه کافی نداری. از بخش 💰 سکه شارژ کن یا دوستانت را دعوت کن.", "متن کمبود سکه", "text")
reg("t_banned", "⛔️ دسترسی شما به ربات مسدود شده است.", "متن مسدودی", "text")
reg("t_order_sent", "✅ رسید ثبت شد. بعد از تایید ادمین سکه‌ها اضافه می‌شود.", "متن ثبت سفارش", "text")
reg("t_order_ok", "🎉 پرداخت تایید شد و {coins} سکه اضافه شد.", "متن تایید سفارش", "text")
reg("t_order_no", "❌ سفارش تایید نشد. در صورت اشتباه با پشتیبانی تماس بگیر.", "متن رد سفارش", "text")
reg("t_invite", "🎁 <b>معرفی به دوستان</b>\nهر کسی با لینک تو وارد ربات شود و ثبت‌نام کند، <b>{reward}</b> سکه رایگان می‌گیری!\n\n🔗 لینک تو:\n{link}\n\n👥 دعوت موفق تا امروز: {count}", "متن معرفی دوستان", "text")
reg("t_anon", "📨 <b>لینک ناشناس من</b>\nاین لینک را در استوری/پیج/کانال بگذار؛ هر کس روش بزند می‌تواند ناشناس بهت پیام بدهد و تو هم ناشناس جواب می‌دهی.\n\n🔗 {link}", "متن لینک ناشناس", "text")
# دکمه‌ها
reg("b_connect", "🔗 وصلم کن به یه ناشناس", "دکمه: اتصال به ناشناس", "plain")
reg("b_nearby", "📍 افراد نزدیک", "دکمه: افراد نزدیک", "plain")
reg("b_search", "🔎 جستجوی کاربران", "دکمه: جستجوی کاربران", "plain")
reg("b_help", "📖 راهنما", "دکمه: راهنما", "plain")
reg("b_profile", "👤 پروفایل", "دکمه: پروفایل", "plain")
reg("b_coins", "💰 سکه", "دکمه: سکه", "plain")
reg("b_invite", "🎁 معرفی به دوستان", "دکمه: معرفی", "plain")
reg("b_anon", "📨 لینک ناشناس من", "دکمه: لینک ناشناس", "plain")
reg("b_panel", "🛠 پنل مدیریت", "دکمه: پنل", "plain")
reg("b_end", "❌ پایان چت", "دکمه: پایان چت", "plain")
reg("b_next", "⏭ چت بعدی", "دکمه: چت بعدی", "plain")
reg("b_report", "🚨 گزارش", "دکمه: گزارش حین چت", "plain")
reg("b_partner", "👤 پروفایل طرف", "دکمه: پروفایل طرف مقابل (حین چت)", "plain")

CFG = {}


def T(k):
    return CFG.get(k, D[k][0])


def N(k):
    try:
        return int(T(k))
    except (TypeError, ValueError):
        return int(D[k][0] or 0)


PROVINCES = ["آذربایجان شرقی", "آذربایجان غربی", "اردبیل", "اصفهان", "البرز", "ایلام", "بوشهر", "تهران",
             "چهارمحال و بختیاری", "خراسان جنوبی", "خراسان رضوی", "خراسان شمالی", "خوزستان", "زنجان", "سمنان",
             "سیستان و بلوچستان", "فارس", "قزوین", "قم", "کردستان", "کرمان", "کرمانشاه", "کهگیلویه و بویراحمد",
             "گلستان", "گیلان", "لرستان", "مازندران", "مرکزی", "هرمزگان", "همدان", "یزد", "خارج از کشور"]

# ---------------------------------------------------------------- دیتابیس
db: aiosqlite.Connection
bot: Bot
dp: Dispatcher
storage: MemoryStorage
BOT_USER = ""
LOCK = asyncio.Lock()
EVID = {}  # chat_id -> deque از آخرین پیام‌ها (فقط در حافظه، برای گزارش)

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
 id INTEGER PRIMARY KEY, uid TEXT UNIQUE, name TEXT, gender TEXT, province TEXT, city TEXT, age INTEGER,
 photo TEXT, lat REAL, lon REAL, coins INTEGER DEFAULT 0, unlimited INTEGER DEFAULT 0, banned INTEGER DEFAULT 0,
 is_admin INTEGER DEFAULT 0, last_seen INTEGER, created INTEGER, ref_by INTEGER, ref_paid INTEGER DEFAULT 0,
 welcomed INTEGER DEFAULT 0, profile_done INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS packages(id INTEGER PRIMARY KEY AUTOINCREMENT, coins INTEGER, price TEXT);
CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, target_id INTEGER,
 coins INTEGER, price TEXT, receipt TEXT, status TEXT DEFAULT 'pending', created INTEGER, handled_by INTEGER);
CREATE TABLE IF NOT EXISTS votes(voter INTEGER, target INTEGER, val INTEGER, PRIMARY KEY(voter,target));
CREATE TABLE IF NOT EXISTS blocks(user INTEGER, target INTEGER, PRIMARY KEY(user,target));
CREATE TABLE IF NOT EXISTS contacts(user INTEGER, target INTEGER, PRIMARY KEY(user,target));
CREATE TABLE IF NOT EXISTS reports(id INTEGER PRIMARY KEY AUTOINCREMENT, reporter INTEGER, target INTEGER,
 reason TEXT, evidence TEXT, status TEXT DEFAULT 'pending', created INTEGER);
CREATE TABLE IF NOT EXISTS chats(id INTEGER PRIMARY KEY AUTOINCREMENT, a INTEGER, b INTEGER, started INTEGER,
 ended INTEGER, paid_a INTEGER DEFAULT 0, paid_b INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS queue(user INTEGER PRIMARY KEY, want TEXT, since INTEGER);
CREATE TABLE IF NOT EXISTS tokens(token TEXT PRIMARY KEY, created INTEGER, used INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS anon_links(token TEXT PRIMARY KEY, frm INTEGER, to_ INTEGER);
CREATE TABLE IF NOT EXISTS chat_requests(frm INTEGER, to_ INTEGER, cost INTEGER, created INTEGER, PRIMARY KEY(frm,to_));
CREATE TABLE IF NOT EXISTS forced_channels(id INTEGER PRIMARY KEY AUTOINCREMENT, channel_id TEXT UNIQUE, join_url TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS scheduled_posts(id INTEGER PRIMARY KEY AUTOINCREMENT, body TEXT NOT NULL, channel_id TEXT NOT NULL, send_at INTEGER NOT NULL, sent INTEGER DEFAULT 0, created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS connected_destinations(chat_id TEXT PRIMARY KEY, title TEXT NOT NULL, chat_type TEXT NOT NULL, username TEXT, connected_at INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS ix_users_seen ON users(last_seen);
CREATE INDEX IF NOT EXISTS ix_chats_a ON chats(a, ended);
CREATE INDEX IF NOT EXISTS ix_chats_b ON chats(b, ended);
"""


async def q1(sql, a=()):
    async with db.execute(sql, a) as c:
        return await c.fetchone()


async def qa(sql, a=()):
    async with db.execute(sql, a) as c:
        return await c.fetchall()


async def ex(sql, a=()):
    c = await db.execute(sql, a)
    await db.commit()
    return c


async def get_user(uid):
    return await q1("SELECT * FROM users WHERE id=?", (uid,))


async def by_code(code):
    return await q1("SELECT * FROM users WHERE uid=?", ((code or "").strip().lower().lstrip("@"),))


async def is_admin(uid):
    if uid == OWNER_ID:
        return True
    r = await q1("SELECT is_admin FROM users WHERE id=?", (uid,))
    return bool(r and r["is_admin"])


async def admin_ids():
    ids = {r["id"] for r in await qa("SELECT id FROM users WHERE is_admin=1")}
    ids.add(OWNER_ID)
    return ids


async def create_user(tg, ref_by=None):
    row = await get_user(tg.id)
    if row:
        return row, False
    for _ in range(10):
        code = "u" + secrets.token_hex(4)
        try:
            await ex("INSERT INTO users(id,uid,name,last_seen,created,ref_by) VALUES(?,?,?,?,?,?)",
                     (tg.id, code, (tg.first_name or "کاربر")[:20], int(time.time()), int(time.time()), ref_by))
            break
        except aiosqlite.IntegrityError:
            continue
    return await get_user(tg.id), True


async def charge(uid, amount):
    """کسر سکه. برمی‌گرداند: مقدار کسر شده (۰ برای نامحدود/رایگان) یا None اگر سکه کافی نیست."""
    if amount <= 0:
        return 0
    u = await get_user(uid)
    if not u:
        return None
    if u["unlimited"]:
        return 0
    cur = await ex("UPDATE users SET coins=coins-? WHERE id=? AND coins>=?", (amount, uid, amount))
    return amount if cur.rowcount else None


async def add_coins(uid, n):
    await ex("UPDATE users SET coins=MAX(0,coins+?) WHERE id=?", (n, uid))


async def is_blocked(a, b):
    return bool(await q1("SELECT 1 FROM blocks WHERE (user=? AND target=?) OR (user=? AND target=?)", (a, b, b, a)))


ACTIVE = {}  # uid -> چت فعال (در حافظه برای سرعت)
BANNED = set()
SEEN = {}


async def active_chat(uid):
    return ACTIVE.get(uid)


# ---------------------------------------------------------------- ابزارها
_DIG = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def to_int(s):
    try:
        return int(str(s).translate(_DIG).strip().replace(",", ""))
    except ValueError:
        return None


def esc(s):
    return html.escape(str(s if s is not None else ""))


def gtxt(g):
    return "👦 پسر" if g == "m" else "👧 دختر" if g == "f" else "—"


def seen_txt(ts):
    if not ts:
        return "نامشخص"
    d = int(time.time()) - ts
    if d < 120:
        return "🟢 آنلاین"
    if d < 3600:
        return f"⚪️ آخرین بازدید: {d // 60} دقیقه پیش"
    if d < 86400:
        return f"⚪️ آخرین بازدید: {d // 3600} ساعت پیش"
    return f"⚪️ آخرین بازدید: {d // 86400} روز پیش"


def haversine(lat1, lon1, lat2, lon2):
    p = math.pi / 180
    a = (math.sin((lat2 - lat1) * p / 2) ** 2 +
         math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lon2 - lon1) * p / 2) ** 2)
    return 12742 * math.asin(math.sqrt(a))


def dist_txt(km):
    if km < 1:
        return "کمتر از ۱ کیلومتر"
    return f"{km:.1f} کیلومتر" if km < 10 else f"{round(km)} کیلومتر"


def coins_txt(u):
    return "♾ نامحدود" if u["unlimited"] else f"{u['coins']:,}"


def ib(text, data=None, url=None):
    return InlineKeyboardButton(text=text, callback_data=data, url=url)


def kb(rows):
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def safe(coro):
    try:
        return await coro
    except TelegramAPIError as e:
        log.warning("telegram error: %s", e)
        return None


async def show(cb: CallbackQuery, text, markup=None):
    try:
        await cb.message.edit_text(text, reply_markup=markup)
    except TelegramBadRequest:
        await safe(cb.message.answer(text, reply_markup=markup))


async def clear_state(uid):
    key = StorageKey(bot_id=bot.id, chat_id=uid, user_id=uid)
    await storage.set_state(key, None)
    await storage.set_data(key, {})


def link(prefix, code):
    return f"https://t.me/{BOT_USER}?start={prefix}_{code}"


# ---------------------------------------------------------------- کیبوردها
async def main_kb(uid):
    b = ReplyKeyboardBuilder()
    b.row(KeyboardButton(text=T("b_connect")))
    b.row(KeyboardButton(text=T("b_nearby")), KeyboardButton(text=T("b_search")))
    b.row(KeyboardButton(text=T("b_profile")), KeyboardButton(text=T("b_coins")))
    b.row(KeyboardButton(text=T("b_invite")), KeyboardButton(text=T("b_anon")))
    row = [KeyboardButton(text=T("b_help"))]
    if await is_admin(uid):
        row.append(KeyboardButton(text=T("b_panel")))
    b.row(*row)
    return b.as_markup(resize_keyboard=True)


def chat_kb():
    b = ReplyKeyboardBuilder()
    b.row(KeyboardButton(text=T("b_end")), KeyboardButton(text=T("b_next")))
    b.row(KeyboardButton(text=T("b_partner")), KeyboardButton(text=T("b_report")))
    return b.as_markup(resize_keyboard=True)


def prov_kb(prefix):
    rows, row = [], []
    for i, p in enumerate(PROVINCES):
        row.append(ib(p, f"{prefix}:{i}"))
        if len(row) == 3:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    return kb(rows)


# ---------------------------------------------------------------- Middleware (ضد اسپم / بن / آخرین بازدید)
class Guard(BaseMiddleware):
    def __init__(self):
        self.hits = {}

    async def __call__(self, handler, event, data):
        tg = data.get("event_from_user")
        if tg is None:
            return await handler(event, data)
        now = time.time()
        h = [t for t in self.hits.get(tg.id, []) if now - t < 10]
        h.append(now)
        self.hits[tg.id] = h
        if len(self.hits) > 20000:
            self.hits.clear()
        if len(h) > 15:
            return
        if tg.id != OWNER_ID and await forced_channels_missing(tg.id):
            if isinstance(event, CallbackQuery) and event.data == "force:check":
                return await handle_force_check(event)
            if isinstance(event, CallbackQuery):
                await safe(event.answer("ابتدا در کانال‌های زیر عضو شو.", show_alert=True))
            elif isinstance(event, Message):
                await send_force_prompt(event.chat.id)
            return
        if tg.id in BANNED and tg.id != OWNER_ID:
            if len(h) <= 2:
                if isinstance(event, CallbackQuery):
                    await safe(event.answer(re.sub("<.*?>", "", T("t_banned")), show_alert=True))
                else:
                    await safe(event.answer(T("t_banned")))
            return
        if now - SEEN.get(tg.id, 0) > 30:  # آخرین بازدید: حداکثر هر ۳۰ ثانیه یک بار نوشته می‌شود
            SEEN[tg.id] = now
            await ex("UPDATE users SET last_seen=? WHERE id=?", (int(now), tg.id))
        return await handler(event, data)


# ---------------------------------------------------------------- States
class Reg(StatesGroup):
    name = State(); gender = State(); age = State(); province = State(); city = State(); photo = State(); location = State()


class Near(StatesGroup):
    loc = State()


class Srch(StatesGroup):
    code = State()


class Buy(StatesGroup):
    receipt = State()


class Vip(StatesGroup):
    key = State()


class DM(StatesGroup):
    msg = State()


class AnonS(StatesGroup):
    send = State(); reply = State()


class Rep(StatesGroup):
    reason = State()


class Pan(StatesGroup):
    setval = State(); pkadd = State(); usercode = State(); coins = State(); broadcast = State()
    force_channel = State(); force_url = State()
    post_body = State(); post_channel = State(); post_time = State()


router = Router()
connect_router = Router()  # اتصال سریع گروه/کانال با دستور /connect
first = Router()  # دستورها و دکمه‌های منو (اولویت بالاتر از stateها)
chat_router = Router()

# ================================================================ اتصال سریع گروه و کانال با /connect
async def _connect_destination(chat, reply_target=None):
    """ذخیره گروه/کانال؛ ربات باید در مقصد دسترسی ادمین داشته باشد."""
    me = await bot.get_me()
    try:
        bot_member = await bot.get_chat_member(chat.id, me.id)
        if getattr(bot_member, "status", "") not in ("administrator", "creator"):
            if reply_target:
                await reply_target.answer("⚠️ برای اتصال، ابتدا ربات را در این مقصد ادمین کنید و دوباره /connect را بفرستید.")
            return False
    except TelegramAPIError:
        if reply_target:
            await reply_target.answer("⚠️ به این مقصد دسترسی ندارم. ربات را اضافه و ادمین کنید، سپس دوباره /connect را بفرستید.")
        return False

    title = chat.title or chat.username or str(chat.id)
    username = getattr(chat, "username", None)
    await ex(
        "INSERT INTO connected_destinations(chat_id,title,chat_type,username,connected_at) VALUES(?,?,?,?,?) "
        "ON CONFLICT(chat_id) DO UPDATE SET title=excluded.title,chat_type=excluded.chat_type,username=excluded.username,connected_at=excluded.connected_at",
        (str(chat.id), title, chat.type, username, int(time.time()))
    )
    destination = f"@{username}" if username else str(chat.id)
    notice = (
        "✅ <b>این مقصد با موفقیت به ربات وصل شد.</b>\n\n"
        "از این به بعد می‌توانی از پنل مالک، پیام‌های زمان‌بندی‌شده را برای همین مقصد تنظیم کنی.\n"
        f"شناسه مقصد: <code>{esc(destination)}</code>"
    )
    if reply_target:
        await reply_target.answer(notice)
    try:
        await bot.send_message(OWNER_ID, f"🔗 مقصد جدید متصل شد: <b>{esc(title)}</b>\nنوع: <code>{esc(chat.type)}</code>\nشناسه: <code>{chat.id}</code>\nبرای استفاده در زمان‌بندی، همین شناسه را وارد کن.")
    except TelegramAPIError:
        pass
    return True


@connect_router.channel_post(Command("connect"))
async def connect_channel_command(m: Message):
    await _connect_destination(m.chat, m)


@connect_router.message(Command("connect"), F.chat.type.in_({"group", "supergroup"}))
async def connect_group_command(m: Message):
    if not m.from_user:
        return
    try:
        member = await bot.get_chat_member(m.chat.id, m.from_user.id)
    except TelegramAPIError:
        return await m.answer("⚠️ نمی‌توانم دسترسی ادمین شما را بررسی کنم. ربات را ادمین گروه کنید.")
    if getattr(member, "status", "") not in ("administrator", "creator"):
        return await m.answer("⛔️ فقط ادمین گروه می‌تواند دستور اتصال را اجرا کند.")
    await _connect_destination(m.chat, m)


# ================================================================ ثبت‌نام / پروفایل
STEPS = ["name", "gender", "age", "province", "city", "photo", "location"]


async def ask(uid, step):
    if step == "name":
        await bot.send_message(uid, "✍️ یک <b>اسم مستعار</b> برای خودت بنویس:", reply_markup=ReplyKeyboardRemove())
    elif step == "gender":
        await bot.send_message(uid, "🚻 جنسیتت؟", reply_markup=kb([[ib("👦 پسر", "g:m"), ib("👧 دختر", "g:f")]]))
    elif step == "age":
        await bot.send_message(uid, "🎂 سنت را به عدد بفرست:")
    elif step == "province":
        await bot.send_message(uid, "🗺 استانت را انتخاب کن:", reply_markup=prov_kb("prov"))
    elif step == "city":
        await bot.send_message(uid, "🏙 اسم شهرت را بنویس:")
    elif step == "photo":
        await bot.send_message(uid, "🖼 یک عکس پروفایل بفرست (اختیاری):", reply_markup=kb([[ib("⏭ بدون عکس / رد کردن", "pskip")]]))
    elif step == "location":
        k = ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text="📍 ارسال موقعیت من", request_location=True)],
                                          [KeyboardButton(text="⏭ رد کردن")]], resize_keyboard=True)
        await bot.send_message(uid, "📍 برای نمایش «افراد نزدیک» موقعیتت را بفرست (اختیاری).\nفقط فاصله تقریبی نمایش داده می‌شود، نه مکان دقیق.", reply_markup=k)


async def advance(uid, state: FSMContext, step):
    data = await state.get_data()
    if data.get("edit"):
        await state.clear()
        await bot.send_message(uid, "✅ ذخیره شد.", reply_markup=await main_kb(uid))
        await send_own_profile(uid)
        return
    i = STEPS.index(step) + 1
    if i < len(STEPS):
        await state.set_state(getattr(Reg, STEPS[i]))
        await ask(uid, STEPS[i])
    else:
        await finish_reg(uid, state)


async def finish_reg(uid, state: FSMContext):
    await state.clear()
    await ex("UPDATE users SET profile_done=1 WHERE id=?", (uid,))
    u = await get_user(uid)
    if not u["welcomed"]:
        await ex("UPDATE users SET welcomed=1 WHERE id=?", (uid,))
        await add_coins(uid, N("welcome_coins"))
    if u["ref_by"] and not u["ref_paid"]:
        await ex("UPDATE users SET ref_paid=1 WHERE id=?", (uid,))
        rw = N("ref_reward")
        await add_coins(u["ref_by"], rw)
        await safe(bot.send_message(u["ref_by"], f"🎉 یک دوست با لینک تو ثبت‌نام کرد و <b>{rw}</b> سکه گرفتی!"))
    await bot.send_message(uid, T("welcome").replace("{name}", esc(u["name"])), reply_markup=await main_kb(uid))


async def start_registration(m, state: FSMContext):
    await create_user(m.from_user)
    await state.clear()
    await state.set_state(Reg.name)
    await state.update_data(edit=False)
    await m.answer("👋 برای شروع پروفایلت را کامل کن.")
    await ask(m.from_user.id, "name")


async def ready(m: Message, state: FSMContext):
    u = await get_user(m.from_user.id)
    if not u or not u["profile_done"]:
        await start_registration(m, state)
        return None
    return u


@router.message(Reg.name)
async def reg_name(m: Message, state: FSMContext):
    t = (m.text or "").strip()
    if not 2 <= len(t) <= 20:
        return await m.answer("اسم باید بین ۲ تا ۲۰ حرف باشد.")
    await ex("UPDATE users SET name=? WHERE id=?", (t, m.from_user.id))
    await advance(m.from_user.id, state, "name")


@router.callback_query(Reg.gender, F.data.startswith("g:"))
async def reg_gender(cb: CallbackQuery, state: FSMContext):
    await cb.answer()
    await ex("UPDATE users SET gender=? WHERE id=?", (cb.data[2:], cb.from_user.id))
    await advance(cb.from_user.id, state, "gender")


@router.message(Reg.age)
async def reg_age(m: Message, state: FSMContext):
    a = to_int(m.text or "")
    if a is None or not N("min_age") <= a <= 80:
        return await m.answer(f"سن باید عددی بین {N('min_age')} تا ۸۰ باشد.")
    await ex("UPDATE users SET age=? WHERE id=?", (a, m.from_user.id))
    await advance(m.from_user.id, state, "age")


@router.callback_query(Reg.province, F.data.startswith("prov:"))
async def reg_prov(cb: CallbackQuery, state: FSMContext):
    await cb.answer()
    i = to_int(cb.data[5:])
    if i is None or not 0 <= i < len(PROVINCES):
        return
    await ex("UPDATE users SET province=? WHERE id=?", (PROVINCES[i], cb.from_user.id))
    await advance(cb.from_user.id, state, "province")


@router.message(Reg.city)
async def reg_city(m: Message, state: FSMContext):
    t = (m.text or "").strip()
    if not 2 <= len(t) <= 30:
        return await m.answer("اسم شهر معتبر بنویس.")
    await ex("UPDATE users SET city=? WHERE id=?", (t, m.from_user.id))
    await advance(m.from_user.id, state, "city")


@router.message(Reg.photo, F.photo)
async def reg_photo(m: Message, state: FSMContext):
    await ex("UPDATE users SET photo=? WHERE id=?", (m.photo[-1].file_id, m.from_user.id))
    await advance(m.from_user.id, state, "photo")


@router.callback_query(Reg.photo, F.data == "pskip")
async def reg_photo_skip(cb: CallbackQuery, state: FSMContext):
    await cb.answer()
    await advance(cb.from_user.id, state, "photo")


@router.message(Reg.location, F.location)
async def reg_loc(m: Message, state: FSMContext):
    await ex("UPDATE users SET lat=?,lon=? WHERE id=?", (m.location.latitude, m.location.longitude, m.from_user.id))
    await advance(m.from_user.id, state, "location")


@router.message(Reg.location)
async def reg_loc_skip(m: Message, state: FSMContext):
    await advance(m.from_user.id, state, "location")


def own_profile_kb():
    return kb([[ib("📍 موقعیت مکانی من", "pme:loc"), ib("❤️ لایک‌کننده‌ها", "pme:likers")],
               [ib("🚫 بلاک‌شده‌ها", "pme:blocked"), ib("📇 مخاطب‌ها", "pme:contacts")],
               [ib("✏️ ویرایش اطلاعات", "pme:edit")],
               [ib("🗑 حذف اکانت", "pme:del")]])


async def send_profile(chat_id, u, text, markup):
    if u["photo"]:
        r = await safe(bot.send_photo(chat_id, u["photo"], caption=text, reply_markup=markup))
        if r:
            return
    await safe(bot.send_message(chat_id, text, reply_markup=markup))


async def send_own_profile(uid):
    u = await get_user(uid)
    likes = (await q1("SELECT COUNT(*) c FROM votes WHERE target=? AND val=1", (uid,)))["c"]
    t = (f"👤 <b>{esc(u['name'])}</b>\n🚻 جنسیت: {gtxt(u['gender'])}\n🗺 استان: {esc(u['province'])}\n"
         f"🏙 شهر: {esc(u['city'])}\n🎂 سن: {u['age']}\n❤️ لایک‌ها: {likes}\n{seen_txt(u['last_seen'])}\n"
         f"🆔 آیدی: <code>{u['uid']}</code>")
    await send_profile(uid, u, t, own_profile_kb())


@first.message(lambda m: m.text == T("b_profile"))
async def menu_profile(m: Message, state: FSMContext):
    await state.clear()
    if await ready(m, state):
        await send_own_profile(m.from_user.id)


@router.callback_query(F.data.startswith("pme:"))
async def own_profile_cb(cb: CallbackQuery, state: FSMContext):
    await cb.answer()
    uid, act = cb.from_user.id, cb.data[4:]
    u = await get_user(uid)
    if not u:
        return
    if act == "loc":
        if u["lat"] is None:
            return await cb.message.answer("هنوز موقعیتی ثبت نکردی. از ✏️ ویرایش اطلاعات → 📍 موقعیت اضافه کن.")
        await cb.message.answer_location(u["lat"], u["lon"])
    elif act in ("likers", "contacts", "blocked"):
        if act == "likers":
            rows = await qa("SELECT u.* FROM votes v JOIN users u ON u.id=v.voter WHERE v.target=? AND v.val=1 AND u.profile_done=1 LIMIT 30", (uid,))
            title, pre = "❤️ لایک‌کننده‌ها", "pv"
        elif act == "contacts":
            rows = await qa("SELECT u.* FROM contacts c JOIN users u ON u.id=c.target WHERE c.user=? AND u.profile_done=1 LIMIT 50", (uid,))
            title, pre = "📇 مخاطب‌ها", "pv"
        else:
            rows = await qa("SELECT u.* FROM blocks c JOIN users u ON u.id=c.target WHERE c.user=? LIMIT 50", (uid,))
            title, pre = "🚫 بلاک‌شده‌ها (برای رفع بلاک بزن)", "unb"
        if not rows:
            return await cb.message.answer(f"{title}\n\nلیست خالی است.")
        await cb.message.answer(title, reply_markup=kb([[ib(f"{gtxt(r['gender'])[:1]} {r['name']}", f"{pre}:{r['uid']}")] for r in rows]))
    elif act == "edit":
        rows = [[ib("✍️ نام", "pe:name"), ib("🚻 جنسیت", "pe:gender"), ib("🎂 سن", "pe:age")],
                [ib("🗺 استان", "pe:province"), ib("🏙 شهر", "pe:city")],
                [ib("🖼 عکس", "pe:photo"), ib("📍 موقعیت", "pe:location")]]
        await cb.message.answer("کدام را ویرایش کنم؟", reply_markup=kb(rows))
    elif act == "del":
        await cb.message.answer("⚠️ مطمئنی؟ اطلاعات پروفایلت پاک می‌شود (سکه‌هات می‌ماند).",
                                reply_markup=kb([[ib("✅ بله، حذف کن", "pdel:yes"), ib("❌ انصراف", "pdel:no")]]))


@router.callback_query(F.data.startswith("pe:"))
async def edit_field(cb: CallbackQuery, state: FSMContext):
    await cb.answer()
    step = cb.data[3:]
    if step not in STEPS:
        return
    await state.set_state(getattr(Reg, step))
    await state.update_data(edit=True)
    await ask(cb.from_user.id, step)


@router.callback_query(F.data.startswith("pdel:"))
async def delete_account(cb: CallbackQuery):
    await cb.answer()
    if cb.data != "pdel:yes":
        return await show(cb, "انصراف داده شد.")
    uid = cb.from_user.id
    c = await active_chat(uid)
    if c:
        await end_chat(c, uid)
    await ex("DELETE FROM queue WHERE user=?", (uid,))
    await ex("DELETE FROM blocks WHERE user=? OR target=?", (uid, uid))
    await ex("DELETE FROM contacts WHERE user=? OR target=?", (uid, uid))
    await ex("DELETE FROM votes WHERE voter=? OR target=?", (uid, uid))
    await ex("UPDATE users SET profile_done=0,photo=NULL,lat=NULL,lon=NULL,province=NULL,city=NULL,age=NULL,gender=NULL WHERE id=?", (uid,))
    await show(cb, "🗑 حساب حذف شد. هر وقت خواستی با /start دوباره ثبت‌نام کن.")


# ---------------------------------------------------------------- پروفایل دیگران
async def other_profile(viewer_id, code, chat_id):
    t = await by_code(code)
    v = await get_user(viewer_id)
    if not t or not t["profile_done"] or t["id"] == viewer_id or await is_blocked(viewer_id, t["id"]):
        return await safe(bot.send_message(chat_id, "کاربر پیدا نشد."))
    likes = (await q1("SELECT COUNT(*) c FROM votes WHERE target=? AND val=1", (t["id"],)))["c"]
    txt = (f"👤 <b>{esc(t['name'])}</b>\n🚻 {gtxt(t['gender'])}\n🗺 استان: {esc(t['province'])}\n🏙 شهر: {esc(t['city'])}\n"
           f"🎂 سن: {t['age']}\n❤️ لایک‌ها: {likes}\n{seen_txt(t['last_seen'])}\n🆔 آیدی: <code>{t['uid']}</code>")
    if v and v["lat"] is not None and t["lat"] is not None:
        txt += f"\n📏 فاصله از شما: {dist_txt(haversine(v['lat'], v['lon'], t['lat'], t['lon']))}"
    c = t["uid"]
    in_con = await q1("SELECT 1 FROM contacts WHERE user=? AND target=?", (viewer_id, t["id"]))
    blk = await q1("SELECT 1 FROM blocks WHERE user=? AND target=?", (viewer_id, t["id"]))
    rows = [[ib("💰 خرید سکه برای او", f"gift:{c}"), ib(f"💬 درخواست چت ({N('cost_request')} سکه)", f"creq:{c}")],
            [ib("✉️ پیام دایرکت", f"dm:{c}"), ib("🚨 گزارش", f"rep:{c}")],
            [ib("🔓 رفع بلاک" if blk else "🚫 بلاک", f"unb:{c}" if blk else f"blk:{c}"),
             ib("➖ حذف از مخاطبین" if in_con else "➕ افزودن به مخاطبین", f"unc:{c}" if in_con else f"con:{c}")],
            [ib("👍 امتیاز مثبت", f"vote:+:{c}"), ib("👎 امتیاز منفی", f"vote:-:{c}")]]
    await send_profile(chat_id, t, txt, kb(rows))


@router.callback_query(F.data.startswith("pv:"))
async def cb_pv(cb: CallbackQuery):
    await cb.answer()
    u = await get_user(cb.from_user.id)
    if u and u["profile_done"]:
        await other_profile(cb.from_user.id, cb.data[3:], cb.message.chat.id)


@router.callback_query(F.data.startswith("vote:"))
async def cb_vote(cb: CallbackQuery):
    _, sign, code = cb.data.split(":", 2)
    t = await by_code(code)
    if not t or t["id"] == cb.from_user.id:
        return await cb.answer("نامعتبر")
    await ex("INSERT INTO votes(voter,target,val) VALUES(?,?,?) ON CONFLICT(voter,target) DO UPDATE SET val=excluded.val",
             (cb.from_user.id, t["id"], 1 if sign == "+" else -1))
    await cb.answer("✅ امتیاز ثبت شد", show_alert=True)


@router.callback_query(F.data.startswith(("blk:", "unb:", "con:", "unc:")))
async def cb_rel(cb: CallbackQuery):
    act, code = cb.data.split(":", 1)
    t = await by_code(code)
    if not t or t["id"] == cb.from_user.id:
        return await cb.answer("نامعتبر")
    me = cb.from_user.id
    if act == "blk":
        await ex("INSERT OR IGNORE INTO blocks VALUES(?,?)", (me, t["id"]))
        await ex("DELETE FROM contacts WHERE user=? AND target=?", (me, t["id"]))
        c = await active_chat(me)
        if c and t["id"] in (c["a"], c["b"]):
            await end_chat(c, me)
        msg = "🚫 بلاک شد"
    elif act == "unb":
        await ex("DELETE FROM blocks WHERE user=? AND target=?", (me, t["id"]))
        msg = "🔓 بلاک برداشته شد"
    elif act == "con":
        await ex("INSERT OR IGNORE INTO contacts VALUES(?,?)", (me, t["id"]))
        msg = "➕ به مخاطبین اضافه شد"
    else:
        await ex("DELETE FROM contacts WHERE user=? AND target=?", (me, t["id"]))
        msg = "➖ از مخاطبین حذف شد"
    await cb.answer(msg, show_alert=True)


# ---------------------------------------------------------------- گزارش
async def create_report(reporter, target, reason, evidence=""):
    cur = await ex("INSERT INTO reports(reporter,target,reason,evidence,created) VALUES(?,?,?,?,?)",
                   (reporter, target, reason[:500], evidence[:3000], int(time.time())))
    rid = cur.lastrowid
    t = await get_user(target)
    for aid in await admin_ids():
        await safe(bot.send_message(aid, f"🚨 گزارش جدید #{rid} علیه <code>{t['uid'] if t else '?'}</code>",
                                    reply_markup=kb([[ib("🔍 بررسی", f"rv:{rid}")]])))
    return rid


@router.callback_query(F.data.startswith("rep:"))
async def cb_rep(cb: CallbackQuery, state: FSMContext):
    await cb.answer()
    t = await by_code(cb.data[4:])
    if not t or t["id"] == cb.from_user.id:
        return
    await state.set_state(Rep.reason)
    await state.update_data(target=t["id"])
    await cb.message.answer("🚨 دلیل گزارش را بنویس (برای انصراف /cancel):")


@router.message(Rep.reason)
async def rep_reason(m: Message, state: FSMContext):
    if not m.text:
        return await m.answer("لطفاً دلیل را به صورت متن بنویس.")
    d = await state.get_data()
    await state.clear()
    await create_report(m.from_user.id, d["target"], m.text)
    await m.answer("✅ گزارش ثبت شد. ممنون!", reply_markup=await main_kb(m.from_user.id))


@first.message(Command("cancel"))
async def cancel(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("لغو شد.", reply_markup=await main_kb(m.from_user.id))


# ---------------------------------------------------------------- پیام دایرکت
@router.callback_query(F.data.startswith("dm:"))
async def cb_dm(cb: CallbackQuery, state: FSMContext):
    await cb.answer()
    me = await get_user(cb.from_user.id)
    t = await by_code(cb.data[3:])
    if not me or not me["profile_done"]:
        return await cb.message.answer("اول پروفایلت را کامل کن: /start")
    if not t or t["id"] == me["id"] or await is_blocked(me["id"], t["id"]):
        return await cb.message.answer("امکان ارسال پیام نیست.")
    await state.set_state(DM.msg)
    await state.update_data(target=t["id"])
    cost = N("cost_dm")
    extra = f"\n💰 هزینه: {cost} سکه" if cost else ""
    await cb.message.answer(f"✉️ پیامت را برای <b>{esc(t['name'])}</b> بفرست (متن/عکس/ویس/...).{extra}\nبرای انصراف /cancel")


@router.message(DM.msg)
async def dm_send(m: Message, state: FSMContext):
    d = await state.get_data()
    me, t = await get_user(m.from_user.id), await get_user(d["target"])
    await state.clear()
    if not t or await is_blocked(me["id"], t["id"]) or t["banned"]:
        return await m.answer("امکان ارسال نیست.", reply_markup=await main_kb(me["id"]))
    if await charge(me["id"], N("cost_dm")) is None:
        return await m.answer(T("t_no_coin"), reply_markup=await main_kb(me["id"]))
    rk = kb([[ib("↩️ پاسخ", f"dm:{me['uid']}"), ib("👤 پروفایل", f"pv:{me['uid']}")],
             [ib("🚫 بلاک", f"blk:{me['uid']}"), ib("🚨 گزارش", f"rep:{me['uid']}")]])
    ok = await safe(bot.send_message(t["id"], f"✉️ پیام دایرکت از <b>{esc(me['name'])}</b>:"))
    if ok:
        await safe(bot.copy_message(t["id"], m.chat.id, m.message_id, reply_markup=rk, protect_content=bool(N("protect"))))
        await m.answer("✅ ارسال شد.", reply_markup=await main_kb(me["id"]))
    else:
        await add_coins(me["id"], N("cost_dm"))
        await m.answer("ارسال نشد (کاربر ربات را بسته).", reply_markup=await main_kb(me["id"]))


# ================================================================ لینک ناشناس
async def deliver_anon(sender, target, m: Message, header):
    token = secrets.token_hex(6)
    await ex("INSERT INTO anon_links VALUES(?,?,?)", (token, sender, target))
    if await is_blocked(sender, target):
        return True  # بی‌صدا
    rk = kb([[ib("💬 پاسخ ناشناس", f"ar:{token}"), ib("🚫 بلاک", f"ab:{token}")]])
    if await safe(bot.send_message(target, header)):
        await safe(bot.copy_message(target, m.chat.id, m.message_id, reply_markup=rk, protect_content=bool(N("protect"))))
        return True
    return False


@router.message(AnonS.send)
async def anon_send(m: Message, state: FSMContext):
    d = await state.get_data()
    t = await get_user(d["target"])
    if not t:
        return await state.clear()
    ok = await deliver_anon(m.from_user.id, t["id"], m, "📨 <b>پیام ناشناس جدید</b>")
    await m.answer("✅ ارسال شد. می‌توانی پیام دیگری بفرستی یا /cancel" if ok else "ارسال نشد.")


@router.callback_query(F.data.startswith("ar:"))
async def anon_reply_start(cb: CallbackQuery, state: FSMContext):
    await cb.answer()
    r = await q1("SELECT * FROM anon_links WHERE token=?", (cb.data[3:],))
    if not r or r["to_"] != cb.from_user.id:
        return
    await state.set_state(AnonS.reply)
    await state.update_data(target=r["frm"])
    await cb.message.answer("💬 پاسخ ناشناست را بفرست (انصراف: /cancel):")


@router.message(AnonS.reply)
async def anon_reply(m: Message, state: FSMContext):
    d = await state.get_data()
    await state.clear()
    ok = await deliver_anon(m.from_user.id, d["target"], m, "📨 <b>پاسخ ناشناس به پیام تو</b>")
    await m.answer("✅ پاسخ ارسال شد." if ok else "ارسال نشد.", reply_markup=await main_kb(m.from_user.id))


@router.callback_query(F.data.startswith("ab:"))
async def anon_block(cb: CallbackQuery):
    r = await q1("SELECT * FROM anon_links WHERE token=?", (cb.data[3:],))
    if not r or r["to_"] != cb.from_user.id:
        return await cb.answer()
    await ex("INSERT OR IGNORE INTO blocks VALUES(?,?)", (r["to_"], r["frm"]))
    await cb.answer("🚫 این فرستنده بلاک شد", show_alert=True)


@first.message(lambda m: m.text == T("b_anon"))
async def menu_anon(m: Message, state: FSMContext):
    await state.clear()
    u = await ready(m, state)
    if u:
        await m.answer(T("t_anon").replace("{link}", link("anon", u["uid"])), disable_web_page_preview=True)


# ================================================================ معرفی به دوستان
@first.message(lambda m: m.text == T("b_invite"))
async def menu_invite(m: Message, state: FSMContext):
    await state.clear()
    u = await ready(m, state)
    if not u:
        return
    cnt = (await q1("SELECT COUNT(*) c FROM users WHERE ref_by=? AND ref_paid=1", (u["id"],)))["c"]
    lk = link("ref", u["uid"])
    txt = T("t_invite").replace("{link}", lk).replace("{reward}", str(N("ref_reward"))).replace("{count}", str(cnt))
    share = f"https://t.me/share/url?url={quote(lk)}&text={quote('بیا چت ناشناس 😎')}"
    await m.answer(txt, reply_markup=kb([[ib("📤 اشتراک‌گذاری", url=share)]]), disable_web_page_preview=True)


# ================================================================ سکه / خرید / کلمه کلیدی
@first.message(lambda m: m.text == T("b_coins"))
async def menu_coins(m: Message, state: FSMContext):
    await state.clear()
    u = await ready(m, state)
    if u:
        await send_coins(m.from_user.id, u)


async def send_coins(chat_id, u):
    pk = await qa("SELECT * FROM packages ORDER BY coins")
    txt = f"💰 <b>سکه‌های من:</b> {coins_txt(u)}\n\n🛍 <b>تعرفه:</b>\n"
    txt += "\n".join(f"• {p['coins']} سکه — {esc(p['price'])}" for p in pk) or "فعلاً بسته‌ای تعریف نشده."
    rows = [[ib(f"🛒 {p['coins']} سکه — {p['price']}", f"buy:{p['id']}:0")] for p in pk]
    rows.append([ib("🔑 ثبت کلمه کلیدی", "vip")])
    await bot.send_message(chat_id, txt, reply_markup=kb(rows))


@router.callback_query(F.data.startswith("gift:"))
async def cb_gift(cb: CallbackQuery):
    await cb.answer()
    t = await by_code(cb.data[5:])
    if not t:
        return
    pk = await qa("SELECT * FROM packages ORDER BY coins")
    rows = [[ib(f"🎁 {p['coins']} سکه — {p['price']}", f"buy:{p['id']}:{t['uid']}")] for p in pk]
    await cb.message.answer(f"💰 خرید سکه برای <b>{esc(t['name'])}</b> — بسته را انتخاب کن:", reply_markup=kb(rows) if rows else None)


@router.callback_query(F.data.startswith("buy:"))
async def cb_buy(cb: CallbackQuery, state: FSMContext):
    await cb.answer()
    _, pid, code = cb.data.split(":", 2)
    p = await q1("SELECT * FROM packages WHERE id=?", (to_int(pid),))
    if not p:
        return
    target = cb.from_user.id
    if code != "0":
        t = await by_code(code)
        if not t:
            return
        target = t["id"]
    await state.set_state(Buy.receipt)
    await state.update_data(pkg=p["id"], target=target)
    await cb.message.answer(f"🛒 {p['coins']} سکه — {esc(p['price'])}\n\n{T('card_info')}\n\n📸 بعد از پرداخت، <b>عکس رسید</b> را همین‌جا بفرست (انصراف: /cancel)")


@router.message(Buy.receipt, F.photo)
async def buy_receipt(m: Message, state: FSMContext):
    d = await state.get_data()
    await state.clear()
    p = await q1("SELECT * FROM packages WHERE id=?", (d["pkg"],))
    if not p:
        return await m.answer("بسته معتبر نیست.")
    cur = await ex("INSERT INTO orders(user_id,target_id,coins,price,receipt,created) VALUES(?,?,?,?,?,?)",
                   (m.from_user.id, d["target"], p["coins"], p["price"], m.photo[-1].file_id, int(time.time())))
    oid = cur.lastrowid
    await m.answer(T("t_order_sent"), reply_markup=await main_kb(m.from_user.id))
    await notify_order(oid)


@router.message(Buy.receipt)
async def buy_receipt_bad(m: Message):
    await m.answer("لطفاً عکس رسید را بفرست (یا /cancel).")


async def order_caption(o):
    b, t = await get_user(o["user_id"]), await get_user(o["target_id"])
    s = f"🧾 <b>سفارش #{o['id']}</b>\n👤 خریدار: {esc(b['name'])} (<code>{b['uid']}</code>)\n"
    if o["target_id"] != o["user_id"]:
        s += f"🎁 گیرنده: {esc(t['name'])} (<code>{t['uid']}</code>)\n"
    return s + f"💰 {o['coins']} سکه — {esc(o['price'])}\nوضعیت: {o['status']}"


async def notify_order(oid):
    o = await q1("SELECT * FROM orders WHERE id=?", (oid,))
    k = kb([[ib("✅ تایید و شارژ", f"ord:ok:{oid}"), ib("❌ رد", f"ord:no:{oid}")]])
    for aid in await admin_ids():
        await safe(bot.send_photo(aid, o["receipt"], caption=await order_caption(o), reply_markup=k))


@router.callback_query(F.data.startswith("ord:"))
async def cb_order(cb: CallbackQuery):
    if not await is_admin(cb.from_user.id):
        return await cb.answer("⛔️", show_alert=True)
    _, act, oid = cb.data.split(":")
    oid = to_int(oid)
    status = "approved" if act == "ok" else "rejected"
    cur = await ex("UPDATE orders SET status=?,handled_by=? WHERE id=? AND status='pending'", (status, cb.from_user.id, oid))
    o = await q1("SELECT * FROM orders WHERE id=?", (oid,))
    if not cur.rowcount:
        return await cb.answer("این سفارش قبلاً بررسی شده.", show_alert=True)
    await cb.answer("انجام شد")
    if act == "ok":
        await add_coins(o["target_id"], o["coins"])
        await safe(bot.send_message(o["target_id"], T("t_order_ok").replace("{coins}", str(o["coins"]))))
        if o["target_id"] != o["user_id"]:
            await safe(bot.send_message(o["user_id"], "✅ سکه برای گیرنده شارژ شد."))
        await make_backup("payment")
    else:
        await safe(bot.send_message(o["user_id"], T("t_order_no")))
    await safe(cb.message.edit_caption(caption=await order_caption(o) + f"\n\nتوسط: {cb.from_user.id}"))


@router.callback_query(F.data == "vip")
async def cb_vip(cb: CallbackQuery, state: FSMContext):
    await cb.answer()
    await state.set_state(Vip.key)
    await cb.message.answer("🔑 کلمه کلیدی را بفرست (انصراف: /cancel):")


VIP_TRIES = {}


@router.message(Vip.key)
async def vip_key(m: Message, state: FSMContext):
    now = time.time()
    tries = [t for t in VIP_TRIES.get(m.from_user.id, []) if now - t < 3600]
    if len(tries) >= 5:
        return await m.answer("⏳ تعداد تلاش زیاد بود. بعداً امتحان کن.")
    kw = T("vip_keyword")
    if kw and secrets.compare_digest((m.text or "").strip().encode(), kw.encode()):
        await state.clear()
        await ex("UPDATE users SET unlimited=1 WHERE id=?", (m.from_user.id,))
        return await m.answer("🎉 تبریک! سکه‌هات <b>نامحدود</b> شد ♾", reply_markup=await main_kb(m.from_user.id))
    tries.append(now)
    VIP_TRIES[m.from_user.id] = tries
    await m.answer("❌ کلمه اشتباه است.")


# ================================================================ اتصال به ناشناس
MATCH_SQL = """SELECT q.user, q.want FROM queue q JOIN users u ON u.id=q.user
WHERE q.user != ? AND (?='any' OR u.gender=?) AND (q.want='any' OR q.want=?)
AND NOT EXISTS(SELECT 1 FROM blocks b WHERE (b.user=? AND b.target=q.user) OR (b.user=q.user AND b.target=?))
ORDER BY q.since LIMIT 1"""


@first.message(lambda m: m.text == T("b_connect"))
async def menu_connect(m: Message, state: FSMContext):
    await state.clear()
    if not await ready(m, state):
        return
    c = N("cost_gender")
    await m.answer("چه کسی را می‌خواهی؟", reply_markup=kb([
        [ib("🎲 جستجوی شانسی (رایگان)", "srch:any")],
        [ib(f"👧 دختر ({c} سکه)", "srch:f"), ib(f"👦 پسر ({c} سکه)", "srch:m")]]))


@router.callback_query(F.data.startswith("srch:"))
async def cb_search(cb: CallbackQuery, state: FSMContext):
    await cb.answer()
    await state.clear()
    await search_flow(cb.from_user.id, cb.data[5:], cb.message.chat.id)


async def search_flow(uid, want, chat_id):
    u = await get_user(uid)
    if not u or not u["profile_done"] or want not in ("any", "f", "m"):
        return await safe(bot.send_message(chat_id, "اول پروفایلت را کامل کن: /start"))
    if await active_chat(uid):
        return await safe(bot.send_message(chat_id, "تو الان در چت هستی."))
    if await q1("SELECT 1 FROM queue WHERE user=?", (uid,)):
        return await safe(bot.send_message(chat_id, "در حال جستجو هستی...", reply_markup=kb([[ib("❌ لغو جستجو", "sc:cancel")]])))
    cost = N("cost_gender") if want != "any" else 0
    if cost and not u["unlimited"] and u["coins"] < cost:
        return await safe(bot.send_message(chat_id, T("t_no_coin"), reply_markup=kb([[ib("💰 خرید سکه", "openshop")]])))
    res = await try_match(u, want, cost)
    if res:
        return
    await ex("INSERT OR REPLACE INTO queue VALUES(?,?,?)", (uid, want, int(time.time())))
    await safe(bot.send_message(chat_id, T("t_searching"), reply_markup=kb([[ib("❌ لغو جستجو", "sc:cancel")]])))


async def try_match(u, want, cost):
    uid = u["id"]
    async with LOCK:
        while True:
            c = await q1(MATCH_SQL, (uid, want, want, u["gender"], uid, uid))
            if not c:
                return False
            oid = c["user"]
            o = await get_user(oid)
            ocost = N("cost_gender") if c["want"] != "any" else 0
            pay_me = await charge(uid, cost)
            if pay_me is None:
                return False
            pay_o = await charge(oid, ocost)
            if pay_o is None:
                await add_coins(uid, pay_me)
                await ex("DELETE FROM queue WHERE user=?", (oid,))
                await safe(bot.send_message(oid, T("t_no_coin")))
                continue
            if not o or o["banned"] or await active_chat(oid):
                await add_coins(uid, pay_me)
                await add_coins(oid, pay_o)
                await ex("DELETE FROM queue WHERE user=?", (oid,))
                continue
            await ex("DELETE FROM queue WHERE user IN (?,?)", (uid, oid))
            await start_chat(uid, oid, pay_me, pay_o)
            return True


async def start_chat(a, b, paid_a, paid_b):
    cur = await ex("INSERT INTO chats(a,b,started,paid_a,paid_b) VALUES(?,?,?,?,?)", (a, b, int(time.time()), paid_a, paid_b))
    EVID[cur.lastrowid] = deque(maxlen=15)
    row = await q1("SELECT * FROM chats WHERE id=?", (cur.lastrowid,))
    ACTIVE[a] = ACTIVE[b] = row
    for me, other in ((a, b), (b, a)):
        await clear_state(me)
        o = await get_user(other)
        txt = f"{T('t_chat_started')}\n\n👤 طرف مقابل: {gtxt(o['gender'])} • {o['age']} ساله"
        await safe(bot.send_message(me, txt, reply_markup=chat_kb()))


@router.callback_query(F.data == "sc:cancel")
async def cb_cancel_search(cb: CallbackQuery):
    await ex("DELETE FROM queue WHERE user=?", (cb.from_user.id,))
    await cb.answer("لغو شد")
    await show(cb, "🔎 جستجو لغو شد.")


@router.callback_query(F.data == "openshop")
async def cb_openshop(cb: CallbackQuery):
    await cb.answer()
    u = await get_user(cb.from_user.id)
    if u:
        await send_coins(cb.message.chat.id, u)


async def end_chat(c, by=None):
    now = int(time.time())
    cur = await ex("UPDATE chats SET ended=? WHERE id=? AND ended IS NULL", (now, c["id"]))
    if not cur.rowcount:
        return
    ACTIVE.pop(c["a"], None)
    ACTIVE.pop(c["b"], None)
    dur = now - c["started"]
    ok = dur >= N("min_chat_sec")
    refunds = {}
    if not ok:
        for uid, paid in ((c["a"], c["paid_a"]), (c["b"], c["paid_b"])):
            if paid:
                await add_coins(uid, paid)
                refunds[uid] = paid
    for uid in (c["a"], c["b"]):
        other = c["b"] if uid == c["a"] else c["a"]
        who = "تو چت را تمام کردی." if uid == by else "طرف مقابل چت را تمام کرد."
        txt = f"{T('t_chat_ended')}\n{who}\n⏱ مدت: {dur // 60} دقیقه و {dur % 60} ثانیه"
        if uid in refunds:
            txt += f"\n💰 {refunds[uid]} سکه برگشت داده شد (چت کوتاه بود)."
        await safe(bot.send_message(uid, txt, reply_markup=await main_kb(uid)))
        o = await get_user(other)
        if o:
            cc = o["uid"]
            await safe(bot.send_message(uid, "نظرت درباره این کاربر؟", reply_markup=kb([
                [ib("👍", f"vote:+:{cc}"), ib("👎", f"vote:-:{cc}"), ib("➕ مخاطب", f"con:{cc}")],
                [ib("🚫 بلاک", f"blk:{cc}"), ib("🚨 گزارش", f"rep:{cc}")]])))
    EVID.pop(c["id"], None)


async def in_chat_filter(m: Message) -> bool:
    return (m.chat.type == "private" and m.from_user is not None
            and await active_chat(m.from_user.id) is not None)


LINK_RE = re.compile(r"(@\w{3,}|t\.me/|telegram\.me/|https?://|www\.|\.com\b|\.ir\b)", re.I)


@chat_router.message()
async def chat_relay(m: Message):
    uid = m.from_user.id
    c = await active_chat(uid)
    if not c:
        return
    t = m.text or ""
    if t in (T("b_end"), "/end", "/stop"):
        return await end_chat(c, uid)
    if t == T("b_next"):
        await end_chat(c, uid)
        return await search_flow(uid, "any", m.chat.id)
    partner = c["b"] if c["a"] == uid else c["a"]
    if t == T("b_partner"):
        p = await get_user(partner)
        return await other_profile(uid, p["uid"], m.chat.id) if p else None
    if t == T("b_report"):
        ev = "\n".join(f"{'گزارش‌دهنده' if s == uid else 'متهم'}: {x}" for s, x in EVID.get(c["id"], []))
        await create_report(uid, partner, "گزارش حین چت", ev)
        return await m.answer("🚨 گزارش برای ادمین‌ها ارسال شد. می‌توانی چت را تمام کنی یا بلاک کنی.")
    if t.startswith("/"):
        return await m.answer("در چت هستی. برای خروج «پایان چت» یا /end را بزن.")
    if m.contact or m.location or m.venue:
        return await m.answer("⚠️ ارسال مخاطب/موقعیت در چت ناشناس مجاز نیست.")
    txt = m.text or m.caption or ""
    if N("filter_links"):
        bad = bool(LINK_RE.search(txt)) or any(e.type in ("url", "text_link", "mention", "email", "phone_number")
                                                for e in (m.entities or m.caption_entities or []))
        if bad:
            return await m.answer("⚠️ ارسال لینک/آیدی/شماره در چت ناشناس مجاز نیست.")
    try:
        await bot.copy_message(partner, m.chat.id, m.message_id, protect_content=bool(N("protect")))
    except TelegramAPIError:
        await end_chat(c, None)
        return
    if c["id"] in EVID:
        EVID[c["id"]].append((uid, (txt or f"[{m.content_type}]")[:200]))


# ================================================================ افراد نزدیک
@first.message(lambda m: m.text == T("b_nearby"))
async def menu_nearby(m: Message, state: FSMContext):
    await state.clear()
    u = await ready(m, state)
    if not u:
        return
    if u["lat"] is None:
        await state.set_state(Near.loc)
        k = ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text="📍 ارسال موقعیت من", request_location=True)],
                                          [KeyboardButton(text="↩️ بازگشت")]], resize_keyboard=True)
        return await m.answer("برای دیدن افراد نزدیک اول موقعیتت را بفرست:", reply_markup=k)
    await send_nearby(m.chat.id, u, "all")


@router.message(Near.loc, F.location)
async def near_loc(m: Message, state: FSMContext):
    await state.clear()
    await ex("UPDATE users SET lat=?,lon=? WHERE id=?", (m.location.latitude, m.location.longitude, m.from_user.id))
    await m.answer("✅ موقعیت ثبت شد.", reply_markup=await main_kb(m.from_user.id))
    await send_nearby(m.chat.id, await get_user(m.from_user.id), "all")


@router.message(Near.loc)
async def near_back(m: Message, state: FSMContext):
    await state.clear()
    await m.answer("بازگشت", reply_markup=await main_kb(m.from_user.id))


async def send_nearby(chat_id, u, g, edit_cb=None):
    sql = ("SELECT * FROM users WHERE id!=? AND profile_done=1 AND banned=0 AND lat IS NOT NULL "
           "AND id NOT IN (SELECT target FROM blocks WHERE user=?) AND id NOT IN (SELECT user FROM blocks WHERE target=?)")
    args = [u["id"], u["id"], u["id"]]
    if g in ("m", "f"):
        sql += " AND gender=?"
        args.append(g)
    rows = await qa(sql, args)
    res = sorted(((haversine(u["lat"], u["lon"], r["lat"], r["lon"]), r) for r in rows), key=lambda x: x[0])[:20]
    flt = [ib(("✅ " if g == "all" else "") + "همه", "near:all"), ib(("✅ " if g == "f" else "") + "👧 دختر", "near:f"),
           ib(("✅ " if g == "m" else "") + "👦 پسر", "near:m")]
    btn = [[ib(f"{gtxt(r['gender'])[:1]} {r['name']} • {r['age']} ساله • {dist_txt(d)} • {'🟢' if time.time() - (r['last_seen'] or 0) < 120 else '⚪️'}", f"pv:{r['uid']}")] for d, r in res]
    txt = "📍 <b>افراد نزدیک</b>\nروی هر نفر بزن تا پروفایل و گزینه درخواست چت را ببینی." if res else "📍 فعلاً کسی نزدیک تو پیدا نشد."
    markup = kb([flt] + btn)
    if edit_cb:
        return await show(edit_cb, txt, markup)
    await safe(bot.send_message(chat_id, txt, reply_markup=markup))


@router.callback_query(F.data.startswith("near:"))
async def cb_near(cb: CallbackQuery):
    await cb.answer()
    u = await get_user(cb.from_user.id)
    if u and u["profile_done"] and u["lat"] is not None:
        await send_nearby(cb.message.chat.id, u, cb.data[5:], edit_cb=cb)


# ---------------------------------------------------------------- درخواست چت
@router.callback_query(F.data.startswith("creq:"))
async def cb_creq(cb: CallbackQuery):
    me = await get_user(cb.from_user.id)
    t = await by_code(cb.data[5:])
    if not me or not me["profile_done"]:
        return await cb.answer("اول پروفایلت را کامل کن", show_alert=True)
    if not t or t["id"] == me["id"] or t["banned"] or await is_blocked(me["id"], t["id"]):
        return await cb.answer("امکان‌پذیر نیست", show_alert=True)
    if await active_chat(me["id"]):
        return await cb.answer("تو در چت هستی", show_alert=True)
    if await active_chat(t["id"]):
        return await cb.answer("این کاربر الان در چت است", show_alert=True)
    if await q1("SELECT 1 FROM chat_requests WHERE frm=? AND to_=?", (me["id"], t["id"])):
        return await cb.answer("قبلاً درخواست دادی؛ منتظر پاسخ باش", show_alert=True)
    cost = await charge(me["id"], N("cost_request"))
    if cost is None:
        return await cb.answer("سکه کافی نداری 💰", show_alert=True)
    ok = await safe(bot.send_message(t["id"], f"💬 <b>{esc(me['name'])}</b> ({gtxt(me['gender'])} • {me['age']} ساله) درخواست چت داده.",
                                     reply_markup=kb([[ib("✅ قبول", f"rq:y:{me['uid']}"), ib("❌ رد", f"rq:n:{me['uid']}")],
                                                      [ib("👤 پروفایل", f"pv:{me['uid']}")]])))
    if not ok:
        await add_coins(me["id"], cost)
        return await cb.answer("ارسال نشد", show_alert=True)
    await ex("INSERT INTO chat_requests VALUES(?,?,?,?)", (me["id"], t["id"], cost, int(time.time())))
    await cb.answer("✅ درخواست ارسال شد", show_alert=True)


@router.callback_query(F.data.startswith("rq:"))
async def cb_rq(cb: CallbackQuery):
    _, act, code = cb.data.split(":")
    fr = await by_code(code)
    me = cb.from_user.id
    if not fr:
        return await cb.answer()
    r = await q1("SELECT * FROM chat_requests WHERE frm=? AND to_=?", (fr["id"], me))
    if not r:
        return await cb.answer("این درخواست منقضی شده", show_alert=True)
    await ex("DELETE FROM chat_requests WHERE frm=? AND to_=?", (fr["id"], me))
    await cb.answer()
    if act == "n":
        await add_coins(fr["id"], r["cost"])
        await safe(bot.send_message(fr["id"], "❌ درخواست چتت رد شد و سکه‌ات برگشت."))
        return await show(cb, "❌ رد شد.")
    if await active_chat(fr["id"]) or await active_chat(me):
        await add_coins(fr["id"], r["cost"])
        return await show(cb, "امکان شروع چت نیست (یکی از طرفین در چت دیگری است).")
    await ex("DELETE FROM queue WHERE user IN (?,?)", (fr["id"], me))
    await show(cb, "✅ قبول شد.")
    await start_chat(fr["id"], me, 0, 0)


# ================================================================ جستجوی کاربران
def search_kb():
    return kb([[ib("🆔 با آیدی", "su:id"), ib("🗺 بر اساس استان", "su:prov")],
               [ib("👧 دخترها", "su:f"), ib("👦 پسرها", "su:m")], [ib("🟢 آنلاین‌ها", "su:on")]])


@first.message(lambda m: m.text == T("b_search"))
async def menu_search(m: Message, state: FSMContext):
    await state.clear()
    if await ready(m, state):
        await m.answer("🔎 چطور جستجو کنم؟", reply_markup=search_kb())


async def list_users(cb, where, args, title):
    me = cb.from_user.id
    sql = (f"SELECT * FROM users WHERE id!=? AND profile_done=1 AND banned=0 AND {where} "
           "AND id NOT IN (SELECT target FROM blocks WHERE user=?) AND id NOT IN (SELECT user FROM blocks WHERE target=?) "
           "ORDER BY last_seen DESC LIMIT 20")
    rows = await qa(sql, [me] + list(args) + [me, me])
    if not rows:
        return await cb.message.answer("کاربری پیدا نشد.")
    btn = [[ib(f"{gtxt(r['gender'])[:1]} {r['name']} • {r['age']} • {r['province']} • {'🟢' if time.time() - (r['last_seen'] or 0) < 120 else '⚪️'}", f"pv:{r['uid']}")] for r in rows]
    await cb.message.answer(title, reply_markup=kb(btn))


@router.callback_query(F.data.startswith("su:"))
async def cb_su(cb: CallbackQuery, state: FSMContext):
    await cb.answer()
    act = cb.data[3:]
    u = await get_user(cb.from_user.id)
    if not u or not u["profile_done"]:
        return
    if act == "id":
        await state.set_state(Srch.code)
        await cb.message.answer("🆔 آیدی ناشناس کاربر را بفرست (مثل u1a2b3c4d):")
    elif act == "prov":
        await cb.message.answer("استان را انتخاب کن:", reply_markup=prov_kb("psr"))
    elif act in ("m", "f"):
        await list_users(cb, "gender=?", (act,), f"نتایج {gtxt(act)}:")
    elif act == "on":
        await list_users(cb, "last_seen>?", (int(time.time()) - 120,), "🟢 کاربران آنلاین:")


@router.callback_query(F.data.startswith("psr:"))
async def cb_psr(cb: CallbackQuery):
    await cb.answer()
    i = to_int(cb.data[4:])
    if i is not None and 0 <= i < len(PROVINCES):
        await list_users(cb, "province=?", (PROVINCES[i],), f"کاربران {PROVINCES[i]}:")


@router.message(Srch.code)
async def srch_code(m: Message, state: FSMContext):
    await state.clear()
    await other_profile(m.from_user.id, m.text or "", m.chat.id)


# ================================================================ راهنما
@first.message(lambda m: m.text == T("b_help"))
async def menu_help(m: Message, state: FSMContext):
    await state.clear()
    k = m.from_user.id
    key = "help_owner" if k == OWNER_ID else "help_admin" if await is_admin(k) else "help_user"
    await m.answer(T(key))


# ================================================================ /start
@first.message(CommandStart())
async def cmd_start(m: Message, command: CommandObject, state: FSMContext):
    await state.clear()
    arg = (command.args or "").strip()
    uid = m.from_user.id
    ref_by = None
    if arg.startswith("ref_"):
        r = await by_code(arg[4:])
        if r and r["id"] != uid:
            ref_by = r["id"]
    u, created = await create_user(m.from_user, ref_by)

    if arg.startswith("adm_"):
        tk = await q1("SELECT * FROM tokens WHERE token=? AND used=0 AND created>?", (arg[4:], int(time.time()) - 86400))
        if tk:
            await ex("UPDATE tokens SET used=1 WHERE token=?", (tk["token"],))
            await ex("UPDATE users SET is_admin=1 WHERE id=?", (uid,))
            await m.answer("👮 تو به عنوان <b>ادمین</b> اضافه شدی! /panel", reply_markup=await main_kb(uid))
            await safe(bot.send_message(OWNER_ID, f"👮 {esc(m.from_user.full_name)} با لینک دعوت ادمین شد."))
        else:
            await m.answer("این لینک دعوت نامعتبر یا منقضی است.")
    if arg.startswith("anon_"):
        t = await by_code(arg[5:])
        if not t:
            return await m.answer("لینک نامعتبر است.")
        if t["id"] == uid:
            return await m.answer("این لینک ناشناس خودته 😄 برای دوستانت بفرست.")
        await state.set_state(AnonS.send)
        await state.update_data(target=t["id"])
        await m.answer(f"📨 داری به <b>{esc(t['name'])}</b> پیام ناشناس می‌فرستی.\nپیامت را بفرست (متن/عکس/ویس/...)؛ هویتت پنهان می‌ماند.\nپایان: /cancel")
        return
    u = await get_user(uid)
    if not u["profile_done"]:
        return await start_registration(m, state)
    await m.answer(T("welcome").replace("{name}", esc(u["name"])), reply_markup=await main_kb(uid))


# ================================================================ پنل مدیریت
def panel_kb(owner):
    rows = [[ib("📊 آمار", "adm:stats"), ib("🧾 سفارش‌ها", "adm:ord")],
            [ib("🚨 گزارش‌ها", "adm:rep"), ib("👥 کاربران", "adm:usr")]]
    if owner:
        rows += [[ib("⚙️ قیمت‌ها و اعداد", "adm:set"), ib("📝 متن‌ها و دکمه‌ها", "adm:txt:0")],
                 [ib("🛍 بسته‌های سکه", "adm:pk"), ib("👮 ادمین‌ها", "adm:admins")],
                 [ib("📢 ارسال همگانی", "adm:bc"), ib("💾 بکاپ الان", "adm:bk")],
                 [ib("🔑 کلمه کلیدی نامحدود", "adm:vip")],
                 [ib("📢 عضویت اجباری", "adm:force"), ib("🗓 ارسال زمان‌بندی‌شده", "adm:posts")]]
    return kb(rows)


@first.message(Command("panel"))
@first.message(lambda m: m.text == T("b_panel"))
async def cmd_panel(m: Message, state: FSMContext):
    await state.clear()
    if not await is_admin(m.from_user.id):
        return
    await m.answer("🛠 <b>پنل مدیریت</b>", reply_markup=panel_kb(m.from_user.id == OWNER_ID))


def back_kb():
    return kb([[ib("🔙 پنل", "adm:home")]])


@router.callback_query(F.data.startswith("adm:"))
async def cb_adm(cb: CallbackQuery, state: FSMContext):
    uid = cb.from_user.id
    if not await is_admin(uid):
        return await cb.answer("⛔️", show_alert=True)
    owner = uid == OWNER_ID
    parts = cb.data.split(":")
    sec = parts[1]
    await cb.answer()
    if sec == "home":
        await state.clear()
        return await show(cb, "🛠 <b>پنل مدیریت</b>", panel_kb(owner))
    if sec == "force":
        channels = await qa("SELECT * FROM forced_channels ORDER BY id")
        btn = [[ib(f"🗑 {r['channel_id']}", f"force:del:{r['id']}")] for r in channels]
        btn += [[ib("➕ افزودن کانال", "force:add")], [ib("🔙 پنل", "adm:home")]]
        return await show(cb, "📢 <b>عضویت اجباری</b>\nکانال‌ها را اضافه کن. ربات باید در هر کانال ادمین باشد.", kb(btn))
    if sec == "posts":
        posts = await qa("SELECT * FROM scheduled_posts ORDER BY send_at DESC LIMIT 20")
        btn = [[ib(f"#{r['id']} • {'ارسال‌شده' if r['sent'] else jalali_time_str(r['send_at'])}", f"post:del:{r['id']}")] for r in posts]
        btn += [[ib("➕ ساخت پیام زمان‌بندی‌شده", "post:add")], [ib("🔙 پنل", "adm:home")]]
        return await show(cb, "🗓 <b>ارسال محتوای زمان‌بندی‌شده</b>\nبرای حذف هر پیام روی آن بزن.", kb(btn))
    if sec == "stats":
        now = int(time.time())
        s = {
            "کل کاربران": (await q1("SELECT COUNT(*) c FROM users"))["c"],
            "پروفایل کامل": (await q1("SELECT COUNT(*) c FROM users WHERE profile_done=1"))["c"],
            "آنلاین (۵ دقیقه)": (await q1("SELECT COUNT(*) c FROM users WHERE last_seen>?", (now - 300,)))["c"],
            "چت فعال": (await q1("SELECT COUNT(*) c FROM chats WHERE ended IS NULL"))["c"],
            "در صف جستجو": (await q1("SELECT COUNT(*) c FROM queue"))["c"],
            "سفارش در انتظار": (await q1("SELECT COUNT(*) c FROM orders WHERE status='pending'"))["c"],
            "گزارش در انتظار": (await q1("SELECT COUNT(*) c FROM reports WHERE status='pending'"))["c"],
            "کل سکه فروخته‌شده": (await q1("SELECT COALESCE(SUM(coins),0) c FROM orders WHERE status='approved'"))["c"],
        }
        return await show(cb, "📊 <b>آمار</b>\n\n" + "\n".join(f"• {k}: {v}" for k, v in s.items()), back_kb())
    if sec == "ord":
        rows = await qa("SELECT * FROM orders WHERE status='pending' ORDER BY id LIMIT 15")
        if not rows:
            return await show(cb, "🧾 سفارش در انتظاری نیست.", back_kb())
        btn = [[ib(f"#{o['id']} • {o['coins']} سکه • {o['price']}", f"ordv:{o['id']}")] for o in rows]
        return await show(cb, "🧾 سفارش‌های در انتظار:", kb(btn + [[ib("🔙 پنل", "adm:home")]]))
    if sec == "rep":
        rows = await qa("SELECT * FROM reports WHERE status='pending' ORDER BY id LIMIT 15")
        if not rows:
            return await show(cb, "🚨 گزارشی در انتظار نیست.", back_kb())
        btn = [[ib(f"#{r['id']} • {r['reason'][:30]}", f"rv:{r['id']}")] for r in rows]
        return await show(cb, "🚨 گزارش‌های در انتظار:", kb(btn + [[ib("🔙 پنل", "adm:home")]]))
    if sec == "usr":
        await state.set_state(Pan.usercode)
        return await show(cb, "👥 آیدی ناشناس کاربر را بفرست (مثل u1a2b3c4d):", back_kb())
    # ---- فقط مالک
    if not owner:
        return await cb.answer("⛔️ فقط مالک", show_alert=True)
    if sec == "set":
        btn = [[ib(f"{lbl}: {T(k)}"[:60], f"set:{k}")] for k, (_, lbl, kind) in D.items() if kind == "num"]
        return await show(cb, "⚙️ <b>قیمت‌ها و اعداد</b> — برای تغییر روی هر مورد بزن:", kb(btn + [[ib("🔙 پنل", "adm:home")]]))
    if sec == "txt":
        keys = [k for k, v in D.items() if v[2] != "num" and k != "vip_keyword"]
        p = to_int(parts[2]) or 0
        per = 8
        chunk = keys[p * per:(p + 1) * per]
        btn = [[ib(D[k][1], f"set:{k}")] for k in chunk]
        nav = []
        if p > 0:
            nav.append(ib("⬅️ قبلی", f"adm:txt:{p - 1}"))
        if (p + 1) * per < len(keys):
            nav.append(ib("بعدی ➡️", f"adm:txt:{p + 1}"))
        return await show(cb, f"📝 <b>متن‌ها و دکمه‌ها</b> (صفحه {p + 1})", kb(btn + ([nav] if nav else []) + [[ib("🔙 پنل", "adm:home")]]))
    if sec == "pk":
        pk = await qa("SELECT * FROM packages ORDER BY coins")
        btn = [[ib(f"🗑 {p['coins']} سکه — {p['price']}", f"pkdel:{p['id']}")] for p in pk]
        btn.append([ib("➕ افزودن بسته", "pkadd")])
        btn.append([ib("🔙 پنل", "adm:home")])
        return await show(cb, "🛍 <b>بسته‌های سکه</b> (برای حذف روی بسته بزن)", kb(btn))
    if sec == "admins":
        rows = await qa("SELECT * FROM users WHERE is_admin=1")
        btn = [[ib(f"🗑 {r['name']} ({r['uid']})", f"rmadm:{r['uid']}")] for r in rows]
        btn.append([ib("🔗 ساخت لینک دعوت ادمین", "admlink")])
        btn.append([ib("🔙 پنل", "adm:home")])
        return await show(cb, "👮 <b>ادمین‌ها</b>", kb(btn))
    if sec == "bc":
        await state.set_state(Pan.broadcast)
        return await show(cb, "📢 پیام همگانی را بفرست (هر نوع محتوا). انصراف: /cancel", back_kb())
    if sec == "bk":
        await make_backup("manual")
        return await cb.message.answer("💾 بکاپ ارسال شد.")
    if sec == "vip":
        return await show(cb, f"🔑 کلمه کلیدی فعلی:\n<code>{esc(T('vip_keyword'))}</code>\n\nهر کس در 💰 سکه → «ثبت کلمه کلیدی» این را بفرستد، سکه‌اش نامحدود می‌شود.",
                          kb([[ib("✏️ تغییر کلمه", "set:vip_keyword")], [ib("🔙 پنل", "adm:home")]]))


# ================================================================ قابلیت‌های افزوده: عضویت اجباری و انتشار زمان‌بندی‌شده
async def forced_channels_missing(uid):
    rows = await qa("SELECT channel_id FROM forced_channels")
    if not rows:
        return False
    for row in rows:
        try:
            member = await bot.get_chat_member(row["channel_id"], uid)
            if member.status in ("left", "kicked"):
                return True
        except TelegramAPIError:
            return True
    return False


async def send_force_prompt(chat_id):
    rows = await qa("SELECT * FROM forced_channels ORDER BY id")
    buttons = [[ib("عضویت در کانال", url=r["join_url"])] for r in rows]
    buttons.append([ib("✅ بررسی عضویت", "force:check")])
    await safe(bot.send_message(chat_id, "🔒 برای استفاده از ربات، ابتدا در کانال‌های زیر عضو شو و سپس عضویتت را بررسی کن:", reply_markup=kb(buttons)))


async def handle_force_check(cb):
    if await forced_channels_missing(cb.from_user.id):
        return await cb.answer("هنوز در همه کانال‌ها عضو نشده‌ای.", show_alert=True)
    await cb.answer("عضویت تأیید شد.")
    try:
        await cb.message.delete()
    except TelegramAPIError:
        pass
    u = await get_user(cb.from_user.id)
    if u and u["profile_done"]:
        await bot.send_message(cb.from_user.id, T("welcome").replace("{name}", esc(u["name"])), reply_markup=await main_kb(cb.from_user.id))
    elif u:
        await bot.send_message(cb.from_user.id, "عضویت تأیید شد. برای ادامه ثبت‌نام /start را بزن.")
    else:
        await bot.send_message(cb.from_user.id, "عضویت تأیید شد. برای شروع /start را بزن.")


@router.callback_query(F.data == "force:check")
async def force_check_cb(cb: CallbackQuery):
    await handle_force_check(cb)


@router.callback_query(F.data == "force:add")
async def force_add_cb(cb: CallbackQuery, state: FSMContext):
    if cb.from_user.id != OWNER_ID:
        return await cb.answer("⛔️")
    await cb.answer()
    await state.set_state(Pan.force_channel)
    await cb.message.answer("آیدی کانال را بفرست (مثلاً @mychannel یا -1001234567890). ربات باید ادمین کانال باشد.")


@router.message(Pan.force_channel)
async def force_channel_msg(m: Message, state: FSMContext):
    if m.from_user.id != OWNER_ID:
        return
    channel = (m.text or "").strip()
    if not channel:
        return await m.answer("آیدی کانال معتبر نیست.")
    await state.update_data(force_channel=channel)
    await state.set_state(Pan.force_url)
    await m.answer("لینک عضویت کانال را بفرست (مثلاً https://t.me/mychannel).")


@router.message(Pan.force_url)
async def force_url_msg(m: Message, state: FSMContext):
    if m.from_user.id != OWNER_ID:
        return
    url = (m.text or "").strip()
    if not url.startswith(("https://t.me/", "http://t.me/")):
        return await m.answer("لینک باید با https://t.me/ شروع شود.")
    data = await state.get_data()
    try:
        await bot.get_chat(data["force_channel"])
        await ex("INSERT INTO forced_channels(channel_id,join_url) VALUES(?,?) ON CONFLICT(channel_id) DO UPDATE SET join_url=excluded.join_url", (data["force_channel"], url))
    except TelegramAPIError:
        return await m.answer("کانال پیدا نشد یا ربات به آن دسترسی ندارد. آیدی و ادمین بودن ربات را بررسی کن.")
    await state.clear()
    await m.answer("✅ کانال عضویت اجباری ذخیره شد.", reply_markup=await main_kb(m.from_user.id))


@router.callback_query(F.data.startswith("force:del:"))
async def force_del_cb(cb: CallbackQuery):
    if cb.from_user.id != OWNER_ID:
        return await cb.answer("⛔️")
    await ex("DELETE FROM forced_channels WHERE id=?", (to_int(cb.data.rsplit(":", 1)[1]),))
    await cb.answer("کانال حذف شد.", show_alert=True)
    rows = await qa("SELECT * FROM forced_channels ORDER BY id")
    btn = [[ib(f"🗑 {r['channel_id']}", f"force:del:{r['id']}")] for r in rows]
    btn += [[ib("➕ افزودن کانال", "force:add")], [ib("🔙 پنل", "adm:home")]]
    await show(cb, "📢 <b>عضویت اجباری</b>", kb(btn))


@router.callback_query(F.data == "post:add")
async def post_add_cb(cb: CallbackQuery, state: FSMContext):
    if cb.from_user.id != OWNER_ID:
        return await cb.answer("⛔️")
    await cb.answer()
    await state.set_state(Pan.post_body)
    await cb.message.answer("متن پیام را بفرست. این متن با دکمه ورود به ربات در کانال منتشر می‌شود (HTML پشتیبانی می‌شود).")


@router.message(Pan.post_body)
async def post_body_msg(m: Message, state: FSMContext):
    if m.from_user.id != OWNER_ID or not m.text:
        return await m.answer("فعلاً برای پیام زمان‌بندی‌شده متن ارسال کن.")
    await state.update_data(post_body=m.html_text)
    await state.set_state(Pan.post_channel)
    await m.answer("آیدی کانال مقصد را بفرست (مثلاً @mychannel یا -100...). ربات باید در کانال ادمین باشد.")


@router.message(Pan.post_channel)
async def post_channel_msg(m: Message, state: FSMContext):
    if m.from_user.id != OWNER_ID:
        return
    channel = (m.text or "").strip()
    try:
        await bot.get_chat(channel)
    except TelegramAPIError:
        return await m.answer("کانال در دسترس نیست. آیدی را بررسی کن و ربات را ادمین کانال کن.")
    await state.update_data(post_channel=channel)
    await state.set_state(Pan.post_time)
    await m.answer("زمان ارسال را به وقت تهران و به شمسی بفرست:\n<code>1405-09-20 18:30</code>\nفرمت: سال-ماه-روز ساعت:دقیقه")


@router.message(Pan.post_time)
async def post_time_msg(m: Message, state: FSMContext):
    if m.from_user.id != OWNER_ID:
        return
    from datetime import datetime
    from zoneinfo import ZoneInfo
    import jdatetime

    raw = (m.text or "").strip()
    try:
        # تاریخ ورودی جلالی است؛ آن را به میلادی تبدیل می‌کنیم و سپس
        # ساعت تهران را به timestamp تبدیل می‌کنیم تا مقایسه دقیق باشد.
        match = re.fullmatch(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})\s+(\d{1,2}):(\d{2})", raw)
        if not match:
            raise ValueError("invalid format")
        jy, jm, jd, hour, minute = map(int, match.groups())
        gregorian_date = jdatetime.date(jy, jm, jd).togregorian()
        dt = datetime(gregorian_date.year, gregorian_date.month, gregorian_date.day,
                      hour, minute, tzinfo=ZoneInfo("Asia/Tehran"))
        send_at = int(dt.timestamp())
    except (ValueError, OverflowError):
        return await m.answer("فرمت تاریخ یا ساعت درست نیست. تاریخ را شمسی و به شکل زیر بفرست:\n<code>1405-09-20 18:30</code>")

    if send_at <= int(time.time()):
        return await m.answer("این زمان در گذشته است. تاریخ و ساعت شمسیِ آینده را به وقت تهران وارد کن؛ مثلاً <code>1405-09-20 18:30</code>.")
    data = await state.get_data()
    await ex("INSERT INTO scheduled_posts(body,channel_id,send_at,created) VALUES(?,?,?,?)", (data["post_body"], data["post_channel"], send_at, int(time.time())))
    await state.clear()
    await m.answer("✅ پیام زمان‌بندی شد. هنگام انتشار، دکمه ورود به ربات به آن اضافه می‌شود.", reply_markup=await main_kb(m.from_user.id))

def jalali_time_str(stamp: int) -> str:
    """نمایش timestamp بر اساس تقویم شمسی و ساعت تهران."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    import jdatetime
    dt = datetime.fromtimestamp(int(stamp), ZoneInfo("Asia/Tehran"))
    return jdatetime.datetime.fromgregorian(datetime=dt).strftime("%Y-%m-%d %H:%M")


@router.callback_query(F.data.startswith("post:del:"))
async def post_del_cb(cb: CallbackQuery):
    if cb.from_user.id != OWNER_ID:
        return await cb.answer("⛔️")
    await ex("DELETE FROM scheduled_posts WHERE id=? AND sent=0", (to_int(cb.data.rsplit(":", 1)[1]),))
    await cb.answer("پیام زمان‌بندی‌شده حذف شد.", show_alert=True)
    posts = await qa("SELECT * FROM scheduled_posts ORDER BY send_at DESC LIMIT 20")
    btn = [[ib(f"#{r['id']} • {'ارسال‌شده' if r['sent'] else jalali_time_str(r['send_at'])}", f"post:del:{r['id']}")] for r in posts]
    btn += [[ib("➕ ساخت پیام زمان‌بندی‌شده", "post:add")], [ib("🔙 پنل", "adm:home")]]
    await show(cb, "🗓 <b>ارسال محتوای زمان‌بندی‌شده</b>", kb(btn))


async def publish_due_posts():
    rows = await qa("SELECT * FROM scheduled_posts WHERE sent=0 AND send_at<=? ORDER BY send_at LIMIT 10", (int(time.time()),))
    for row in rows:
        try:
            markup = kb([[ib("🤖 ورود به ربات", url=f"https://t.me/{BOT_USER}?start=channel")]])
            await bot.send_message(row["channel_id"], row["body"], reply_markup=markup)
            await ex("UPDATE scheduled_posts SET sent=1 WHERE id=?", (row["id"],))
        except TelegramAPIError as e:
            log.warning("scheduled post %s failed: %s", row["id"], e)
            await ex("UPDATE scheduled_posts SET sent=1 WHERE id=?", (row["id"],))
            await safe(bot.send_message(OWNER_ID, f"⚠️ ارسال پیام زمان‌بندی‌شده #{row['id']} ناموفق بود: {esc(e)}"))


@router.callback_query(F.data.startswith("ordv:"))
async def cb_ordv(cb: CallbackQuery):
    if not await is_admin(cb.from_user.id):
        return await cb.answer("⛔️")
    await cb.answer()
    o = await q1("SELECT * FROM orders WHERE id=?", (to_int(cb.data[5:]),))
    if o:
        await safe(bot.send_photo(cb.from_user.id, o["receipt"], caption=await order_caption(o),
                                  reply_markup=kb([[ib("✅ تایید و شارژ", f"ord:ok:{o['id']}"), ib("❌ رد", f"ord:no:{o['id']}")]])))


@router.callback_query(F.data.startswith("rv:"))
async def cb_rv(cb: CallbackQuery):
    if not await is_admin(cb.from_user.id):
        return await cb.answer("⛔️")
    await cb.answer()
    r = await q1("SELECT * FROM reports WHERE id=?", (to_int(cb.data[3:]),))
    if not r:
        return
    a, t = await get_user(r["reporter"]), await get_user(r["target"])
    txt = (f"🚨 <b>گزارش #{r['id']}</b> ({r['status']})\nاز: <code>{a['uid'] if a else '?'}</code>\n"
           f"علیه: <code>{t['uid'] if t else '?'}</code>\nدلیل: {esc(r['reason'])}")
    if r["evidence"]:
        txt += f"\n\n📋 آخرین پیام‌ها:\n{esc(r['evidence'])}"
    code = t["uid"] if t else "x"
    await cb.message.answer(txt[:4000], reply_markup=kb([[ib("⛔️ بن کاربر", f"ub:{code}"), ib("🔍 کارت کاربر", f"uinfo:{code}")],
                                                         [ib("✅ بستن گزارش", f"rd:{r['id']}")]]))


@router.callback_query(F.data.startswith("rd:"))
async def cb_rd(cb: CallbackQuery):
    if not await is_admin(cb.from_user.id):
        return await cb.answer("⛔️")
    await ex("UPDATE reports SET status='done' WHERE id=?", (to_int(cb.data[3:]),))
    await cb.answer("✅ بسته شد", show_alert=True)


async def user_card(viewer, u):
    owner = viewer == OWNER_ID
    txt = (f"👤 <b>{esc(u['name'])}</b> (<code>{u['uid']}</code>)\n{gtxt(u['gender'])} • {u['age']} • {esc(u['province'])}/{esc(u['city'])}\n"
           f"💰 {coins_txt(u)} | {'⛔️ بن' if u['banned'] else '✅ فعال'} | {'👮 ادمین' if u['is_admin'] else 'کاربر'}\n{seen_txt(u['last_seen'])}")
    if owner:
        txt += f"\nTG: <code>{u['id']}</code>"
    c = u["uid"]
    rows = [[ib("✅ رفع بن" if u["banned"] else "⛔️ بن", f"ub:{c}")]]
    if owner:
        rows.append([ib("💰 تغییر سکه", f"uc:{c}"), ib("♾ نامحدود " + ("خاموش" if u["unlimited"] else "روشن"), f"uu:{c}")])
        rows.append([ib("👮 " + ("حذف ادمین" if u["is_admin"] else "ادمین کردن"), f"ua:{c}")])
    return txt, kb(rows)


@router.message(Pan.usercode)
async def pan_usercode(m: Message, state: FSMContext):
    if not await is_admin(m.from_user.id):
        return
    await state.clear()
    u = await by_code(m.text or "")
    if not u:
        return await m.answer("کاربر پیدا نشد.")
    txt, k = await user_card(m.from_user.id, u)
    await m.answer(txt, reply_markup=k)


@router.callback_query(F.data.startswith(("ub:", "uc:", "uu:", "ua:", "uinfo:")))
async def cb_user_ops(cb: CallbackQuery, state: FSMContext):
    viewer = cb.from_user.id
    if not await is_admin(viewer):
        return await cb.answer("⛔️", show_alert=True)
    act, code = cb.data.split(":", 1)
    u = await by_code(code)
    if not u:
        return await cb.answer("پیدا نشد")
    owner = viewer == OWNER_ID
    if act in ("uc", "uu", "ua") and not owner:
        return await cb.answer("⛔️ فقط مالک", show_alert=True)
    if act == "ub":
        if u["id"] == OWNER_ID or (u["is_admin"] and not owner):
            return await cb.answer("نمی‌توانی این کاربر را بن کنی", show_alert=True)
        nb = 0 if u["banned"] else 1
        await ex("UPDATE users SET banned=? WHERE id=?", (nb, u["id"]))
        (BANNED.add if nb else BANNED.discard)(u["id"])
        if nb:
            await ex("DELETE FROM queue WHERE user=?", (u["id"],))
            c = await active_chat(u["id"])
            if c:
                await end_chat(c, None)
    elif act == "uu":
        await ex("UPDATE users SET unlimited=? WHERE id=?", (0 if u["unlimited"] else 1, u["id"]))
    elif act == "ua":
        await ex("UPDATE users SET is_admin=? WHERE id=?", (0 if u["is_admin"] else 1, u["id"]))
    elif act == "uc":
        await cb.answer()
        await state.set_state(Pan.coins)
        await state.update_data(target=u["id"])
        return await cb.message.answer("عدد را بفرست: مثبت = اضافه، منفی = کم (مثلاً 50 یا -10):")
    await cb.answer("انجام شد")
    u = await by_code(code)
    txt, k = await user_card(viewer, u)
    await show(cb, txt, k)


@router.message(Pan.coins)
async def pan_coins(m: Message, state: FSMContext):
    if m.from_user.id != OWNER_ID:
        return
    n = to_int(m.text or "")
    d = await state.get_data()
    await state.clear()
    if n is None:
        return await m.answer("عدد نامعتبر.")
    await add_coins(d["target"], n)
    u = await get_user(d["target"])
    await m.answer(f"✅ انجام شد. موجودی جدید: {coins_txt(u)}")
    await safe(bot.send_message(d["target"], f"💰 موجودی سکه‌ات توسط مدیریت تغییر کرد: {coins_txt(u)}"))


# ---- تنظیمات (فقط مالک)
@router.callback_query(F.data.startswith("set:"))
async def cb_set(cb: CallbackQuery, state: FSMContext):
    if cb.from_user.id != OWNER_ID:
        return await cb.answer("⛔️", show_alert=True)
    key = cb.data[4:]
    if key not in D:
        return await cb.answer()
    await cb.answer()
    await state.set_state(Pan.setval)
    await state.update_data(key=key)
    kind = D[key][2]
    hint = "عدد بفرست." if kind == "num" else "متن جدید را بفرست (HTML و ایموجی پرمیوم پشتیبانی می‌شود)." if kind == "text" else "متن ساده بفرست."
    await cb.message.answer(f"✏️ <b>{D[key][1]}</b>\n\nمقدار فعلی:\n<pre>{esc(T(key))}</pre>\n{hint}\n/cancel برای انصراف",
                            reply_markup=kb([[ib("♻️ بازگشت به پیش‌فرض", f"setr:{key}")]]))


@router.message(Pan.setval)
async def pan_setval(m: Message, state: FSMContext):
    if m.from_user.id != OWNER_ID:
        return
    key = (await state.get_data()).get("key")
    if key not in D or not m.text:
        return await m.answer("متن معتبر بفرست.")
    kind = D[key][2]
    if kind == "num":
        v = to_int(m.text)
        if v is None or v < 0:
            return await m.answer("یک عدد صحیح (۰ یا بیشتر) بفرست.")
        val = str(v)
    elif kind == "text":
        val = m.html_text
    else:
        val = m.text.strip()
    await state.clear()
    await ex("INSERT INTO settings(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (key, val))
    CFG[key] = val
    await m.answer("✅ ذخیره شد.", reply_markup=await main_kb(m.from_user.id))


@router.callback_query(F.data.startswith("setr:"))
async def cb_setr(cb: CallbackQuery, state: FSMContext):
    if cb.from_user.id != OWNER_ID:
        return await cb.answer("⛔️")
    key = cb.data[5:]
    if key in D and key != "vip_keyword":
        await ex("DELETE FROM settings WHERE k=?", (key,))
        CFG.pop(key, None)
    await state.clear()
    await cb.answer("♻️ پیش‌فرض برگشت", show_alert=True)


@router.callback_query(F.data == "pkadd")
async def cb_pkadd(cb: CallbackQuery, state: FSMContext):
    if cb.from_user.id != OWNER_ID:
        return await cb.answer("⛔️")
    await cb.answer()
    await state.set_state(Pan.pkadd)
    await cb.message.answer("بسته جدید را این‌طور بفرست:\n<code>تعداد سکه | قیمت</code>\nمثال: <code>50 | 120,000 تومان</code>")


@router.message(Pan.pkadd)
async def pan_pkadd(m: Message, state: FSMContext):
    if m.from_user.id != OWNER_ID:
        return
    parts = (m.text or "").split("|", 1)
    n = to_int(parts[0]) if len(parts) == 2 else None
    if not n or n <= 0 or not parts[1].strip():
        return await m.answer("فرمت اشتباه است. مثال: 50 | 120,000 تومان")
    await state.clear()
    await ex("INSERT INTO packages(coins,price) VALUES(?,?)", (n, parts[1].strip()[:50]))
    await m.answer("✅ بسته اضافه شد.")


@router.callback_query(F.data.startswith("pkdel:"))
async def cb_pkdel(cb: CallbackQuery):
    if cb.from_user.id != OWNER_ID:
        return await cb.answer("⛔️")
    await ex("DELETE FROM packages WHERE id=?", (to_int(cb.data[6:]),))
    await cb.answer("🗑 حذف شد", show_alert=True)


@router.callback_query(F.data == "admlink")
async def cb_admlink(cb: CallbackQuery):
    if cb.from_user.id != OWNER_ID:
        return await cb.answer("⛔️")
    await cb.answer()
    tk = secrets.token_urlsafe(12)
    await ex("INSERT INTO tokens(token,created) VALUES(?,?)", (tk, int(time.time())))
    await cb.message.answer(f"🔗 لینک دعوت ادمین (یک‌بار مصرف، ۲۴ ساعت اعتبار):\n{link('adm', tk)}", disable_web_page_preview=True)


@router.callback_query(F.data.startswith("rmadm:"))
async def cb_rmadm(cb: CallbackQuery):
    if cb.from_user.id != OWNER_ID:
        return await cb.answer("⛔️")
    u = await by_code(cb.data[6:])
    if u:
        await ex("UPDATE users SET is_admin=0 WHERE id=?", (u["id"],))
    await cb.answer("👮 ادمین حذف شد", show_alert=True)


# ---- ارسال همگانی
@router.message(Pan.broadcast)
async def pan_broadcast(m: Message, state: FSMContext):
    if m.from_user.id != OWNER_ID:
        return
    await state.clear()
    n = (await q1("SELECT COUNT(*) c FROM users WHERE banned=0"))["c"]
    await m.answer(f"ارسال برای {n} کاربر؟", reply_markup=kb([[ib("✅ ارسال", f"bcgo:{m.message_id}"), ib("❌ لغو", "adm:home")]]))


@router.callback_query(F.data.startswith("bcgo:"))
async def cb_bcgo(cb: CallbackQuery):
    if cb.from_user.id != OWNER_ID:
        return await cb.answer("⛔️")
    await cb.answer("شروع شد")
    await show(cb, "📢 ارسال شروع شد...")
    asyncio.create_task(do_broadcast(cb.message.chat.id, to_int(cb.data[5:])))


async def do_broadcast(chat_id, msg_id):
    ok = bad = 0
    for r in await qa("SELECT id FROM users WHERE banned=0"):
        try:
            await bot.copy_message(r["id"], chat_id, msg_id)
            ok += 1
        except TelegramAPIError:
            bad += 1
        await asyncio.sleep(0.05)
    await safe(bot.send_message(chat_id, f"📢 پایان ارسال همگانی. موفق: {ok} | ناموفق: {bad}"))


# ================================================================ بکاپ و کارهای پس‌زمینه
async def make_backup(reason):
    BACKUP_DIR.mkdir(exist_ok=True)
    path = BACKUP_DIR / f"backup_{time.strftime('%Y%m%d_%H%M%S')}.db"
    await db.commit()
    await db.execute(f"VACUUM INTO '{path.as_posix()}'")
    await ex("INSERT INTO settings(k,v) VALUES('_last_backup',?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (str(int(time.time())),))
    await safe(bot.send_document(OWNER_ID, FSInputFile(path), caption=f"💾 بکاپ ({reason}) — {time.strftime('%Y-%m-%d %H:%M')}"))
    old = sorted(BACKUP_DIR.glob("backup_*.db"))[:-10]
    for f in old:
        f.unlink(missing_ok=True)


async def maintenance():
    while True:
        try:
            now = int(time.time())
            await publish_due_posts()
            for r in await qa("SELECT user FROM queue WHERE since<?", (now - 180,)):
                await ex("DELETE FROM queue WHERE user=?", (r["user"],))
                await safe(bot.send_message(r["user"], "⌛️ کسی پیدا نشد. دوباره امتحان کن (جستجوی شانسی سریع‌تر است)."))
            for r in await qa("SELECT * FROM chat_requests WHERE created<?", (now - 600,)):
                await ex("DELETE FROM chat_requests WHERE frm=? AND to_=?", (r["frm"], r["to_"]))
                await add_coins(r["frm"], r["cost"])
                await safe(bot.send_message(r["frm"], "⌛️ درخواست چتت بی‌پاسخ ماند و سکه‌ات برگشت."))
            row = await q1("SELECT v FROM settings WHERE k='_last_backup'")
            last = int(row["v"]) if row else 0
            if now - last >= max(1, N("backup_hours")) * 3600:
                await make_backup("auto")
        except Exception:
            log.exception("maintenance error")
        await asyncio.sleep(60)


# ================================================================ اجرا
async def main():
    global db, bot, dp, storage, BOT_USER
    db = await aiosqlite.connect(DB_PATH)
    db.row_factory = aiosqlite.Row
    await db.execute("PRAGMA journal_mode=WAL")
    await db.execute("PRAGMA synchronous=NORMAL")
    await db.execute("PRAGMA temp_store=MEMORY")
    await db.execute("PRAGMA cache_size=-20000")
    await db.executescript(SCHEMA)
    await db.commit()
    for r in await qa("SELECT k,v FROM settings"):
        if r["k"] in D:
            CFG[r["k"]] = r["v"]
    if not T("vip_keyword"):
        kw = "VIP-" + secrets.token_hex(4).upper()
        CFG["vip_keyword"] = kw
        await ex("INSERT OR REPLACE INTO settings VALUES('vip_keyword',?)", (kw,))
        print("🔑 کلمه کلیدی سکه نامحدود:", kw)
    if not await q1("SELECT 1 FROM packages"):
        for c, p in ((10, "30,000 تومان"), (30, "80,000 تومان"), (100, "250,000 تومان")):
            await ex("INSERT INTO packages(coins,price) VALUES(?,?)", (c, p))
    session = AiohttpSession(proxy=PROXY_URL) if PROXY_URL else AiohttpSession()
    bot = Bot(BOT_TOKEN, session=session, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    storage = MemoryStorage()
    dp = Dispatcher(storage=storage)
    guard = Guard()
    dp.message.outer_middleware(guard)
    dp.callback_query.outer_middleware(guard)
    router.message.filter(F.chat.type == "private")
    first.message.filter(F.chat.type == "private")
    chat_router.message.filter(in_chat_filter)
    dp.include_router(connect_router)  # دستور اتصال در گروه‌ها و کانال‌ها
    dp.include_router(chat_router)  # اول: وقتی کاربر در چت است همه پیام‌ها رله می‌شوند
    dp.include_router(first)
    dp.include_router(router)
    BOT_USER = (await bot.get_me()).username
    # چت‌های ناتمام قبلی بعد از ری‌استارت حفظ می‌شوند؛ حافظه‌ی شواهد گزارش خالی شروع می‌شود
    for c in await qa("SELECT * FROM chats WHERE ended IS NULL"):
        EVID[c["id"]] = deque(maxlen=15)
        ACTIVE[c["a"]] = ACTIVE[c["b"]] = c
    BANNED.update(r["id"] for r in await qa("SELECT id FROM users WHERE banned=1"))
    asyncio.create_task(maintenance())
    log.info("ربات @%s روشن شد", BOT_USER)
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        await db.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
