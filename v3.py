'''@X_Voldemort'''
import os
import re
import json
import time
import uuid
import sqlite3
import datetime as dt
import threading
from typing import Optional, Dict, Any, List, Tuple
import telebot
from telebot import types

BOT_TOKEN = "8283678224:AAFE15AclEohC3HeCIcneVMzqpb8peoLpbY"
DB_PATH = "stonev4.sqlite3"
INITIAL_ADMINS = {7194433458}
DEFAULT_LOG_CHANNEL = "@SuperStarsRu_Payments"  
BANNER_IMAGE_URL = "https://t.me/xSuperStarsRU/2"  # Banner 

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML", threaded=True, num_threads=8)
db_lock = threading.RLock()
state_lock = threading.RLock()
user_state: Dict[int, Dict[str, Any]] = {}

DEFAULT_LANGUAGE = "tk" 
SUPPORTED_LANGUAGES = {"tk": "🇹🇲 Türkmen", "ru": "🇷🇺 Русский", "en": "🇺🇸 English"}

def now_utc() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)

def iso(dtobj: dt.datetime) -> str:
    return dtobj.astimezone(dt.timezone.utc).replace(tzinfo=dt.timezone.utc).isoformat()

def parse_iso(s: str) -> Optional[dt.datetime]:
    if not s:
        return None
    try:
        x = dt.datetime.fromisoformat(s)
        if x.tzinfo is None:
            x = x.replace(tzinfo=dt.timezone.utc)
        return x.astimezone(dt.timezone.utc)
    except Exception:
        return None

def open_db() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH, check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con

def db_exec(sql: str, params: Tuple = ()) -> None:
    with db_lock:
        con = open_db()
        try:
            con.execute(sql, params)
            con.commit()
        finally:
            con.close()

def db_exec_many(sql: str, params: List[Tuple]) -> None:
    with db_lock:
        con = open_db()
        try:
            con.executemany(sql, params)
            con.commit()
        finally:
            con.close()

def db_one(sql: str, params: Tuple = ()) -> Optional[sqlite3.Row]:
    with db_lock:
        con = open_db()
        try:
            cur = con.execute(sql, params)
            return cur.fetchone()
        finally:
            con.close()

def db_all(sql: str, params: Tuple = ()) -> List[sqlite3.Row]:
    with db_lock:
        con = open_db()
        try:
            cur = con.execute(sql, params)
            return cur.fetchall()
        finally:
            con.close()

def init_db() -> None:
    db_exec("""
    CREATE TABLE IF NOT EXISTS settings(
        key TEXT PRIMARY KEY,
        value TEXT
    )
    """)
    db_exec("""
    CREATE TABLE IF NOT EXISTS admins(
        uid INTEGER PRIMARY KEY
    )
    """)
    db_exec("""
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY,
        balance REAL DEFAULT 0,
        ref_by INTEGER,
        invited_cnt INTEGER DEFAULT 0,
        rewarded_ref INTEGER DEFAULT 0,
        last_daily TEXT,
        last_click TEXT,
        banned INTEGER DEFAULT 0,
        created_at TEXT,
        language TEXT DEFAULT 'tk'
    )
    """)
    db_exec("""
    CREATE TABLE IF NOT EXISTS channels(
        username TEXT PRIMARY KEY
    )
    """)
    db_exec("""
    CREATE TABLE IF NOT EXISTS promos(
        code TEXT PRIMARY KEY,
        reward REAL NOT NULL,
        remaining INTEGER NOT NULL,
        created_by INTEGER,
        created_at TEXT
    )
    """)
    db_exec("""
    CREATE TABLE IF NOT EXISTS tasks(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        url TEXT NOT NULL,
        reward REAL NOT NULL,
        type TEXT NOT NULL,
        is_active INTEGER DEFAULT 1,
        created_at TEXT
    )
    """)
    db_exec("""
    CREATE TABLE IF NOT EXISTS user_tasks(
        user_id INTEGER NOT NULL,
        task_id INTEGER NOT NULL,
        PRIMARY KEY (user_id, task_id)
    )
    """)
    db_exec("""
    CREATE TABLE IF NOT EXISTS gifts(
        code TEXT PRIMARY KEY,
        label TEXT NOT NULL,
        cost REAL NOT NULL,
        is_active INTEGER DEFAULT 1
    )
    """)
    db_exec("""
    CREATE TABLE IF NOT EXISTS withdrawals(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        amount REAL NOT NULL,
        contact TEXT NOT NULL,
        status TEXT NOT NULL,
        created_at TEXT,
        gift_code TEXT,
        gift_label TEXT,
        payment_message_id INTEGER
    )
    """)
    db_exec("""
    CREATE TABLE IF NOT EXISTS audit(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        actor INTEGER,
        action TEXT,
        payload TEXT,
        created_at TEXT
    )
    """)

    for uid in INITIAL_ADMINS:
        db_exec("INSERT OR IGNORE INTO admins(uid) VALUES(?)", (int(uid),))

    defaults = {
        "start_text_tk": "Hoş geldiňiz! ✨\nÝumuşlary ýerine ýetirip, dost çagyrsaňyz ýyldyz gazanyp bilersiňiz.\nÝyldyzlary sowgatlara ýa-da pula öwrüp bilersiňiz.",
        "start_text_ru": "Добро пожаловать! ✨\nВыполняйте задания и приглашайте друзей, чтобы зарабатывать звёзды.\nЗвёзды можно обменять на подарки или деньги.",
        "start_text_en": "Welcome! ✨\nComplete tasks and invite friends to earn stars.\nStars can be exchanged for gifts or money.",
        "ref_bonus": "4.0",
        "daily_bonus": "1.0",
        "click_reward": "0.1",
        "click_cooldown_min": "10",
        "log_channel": DEFAULT_LOG_CHANNEL, 
        "withdraw_enabled": "1"
    }
    for k, v in defaults.items():
        db_exec("INSERT OR IGNORE INTO settings(key, value) VALUES(?,?)", (k, v))

    gift_seed = [
        ("bear", "🧸 15⭐", 15.0),
        ("heartbox", "💝 15⭐", 15.0),
        ("gift25", "🎁 25⭐", 25.0),
        ("rose", "🌹 25⭐", 25.0),
        ("cake", "🎂 50⭐", 50.0),
        ("bouquet", "💐 50⭐", 50.0),
        ("rocket", "🚀 50⭐", 50.0),
        ("champ", "🍾 50⭐", 50.0),
        ("cup", "🏆 100⭐", 100.0),
        ("ring", "💍 100⭐", 100.0),
        ("gem", "💎 100⭐", 100.0),
    ]
    rows = [(c, l, float(cost)) for c, l, cost in gift_seed]
    db_exec_many("INSERT OR IGNORE INTO gifts(code, label, cost) VALUES(?,?,?)", rows)
    
    try:
        con = open_db()
        cur = con.cursor()
        
        cur.execute("PRAGMA table_info(withdrawals)")
        existing_columns = [row[1] for row in cur.fetchall()]
        
        if "payment_message_id" not in existing_columns:
            try:
                cur.execute("ALTER TABLE withdrawals ADD COLUMN payment_message_id INTEGER")
                print("✅ withdrawals tablosuna payment_message_id sütunu eklendi")
            except Exception as e:
                print(f"⚠️ payment_message_id sütunu eklenirken hata: {e}")
        
        cur.execute("PRAGMA table_info(users)")
        user_columns = [row[1] for row in cur.fetchall()]
        
        if "language" not in user_columns:
            try:
                cur.execute("ALTER TABLE users ADD COLUMN language TEXT DEFAULT 'tk'")
                print("✅ users tablosuna language sütunu eklendi")
            except Exception as e:
                print(f"⚠️ language sütunu eklenirken hata: {e}")
        
        con.commit()
        con.close()
        
    except Exception as e:
        print(f"⚠️ Tablo kontrol hatası: {e}")

def audit(actor: Optional[int], action: str, payload: Optional[Dict[str, Any]] = None) -> None:
    p = json.dumps(payload or {}, ensure_ascii=False)
    db_exec("INSERT INTO audit(actor, action, payload, created_at) VALUES(?,?,?,?)",
            (actor or 0, action, p, iso(now_utc())))

def get_setting(key: str, default: str = "") -> str:
    row = db_one("SELECT value FROM settings WHERE key=?", (key,))
    return str(row["value"]) if row and row["value"] is not None else default

def set_setting(key: str, value: str) -> None:
    db_exec("INSERT OR REPLACE INTO settings(key, value) VALUES(?,?)", (key, str(value)))

def is_admin(uid: int) -> bool:
    r = db_one("SELECT uid FROM admins WHERE uid=?", (uid,))
    return bool(r)

def admin_list() -> List[int]:
    rows = db_all("SELECT uid FROM admins ORDER BY uid ASC")
    return [int(r["uid"]) for r in rows]

def add_admin(uid: int, actor: Optional[int] = None) -> None:
    db_exec("INSERT OR IGNORE INTO admins(uid) VALUES(?)", (uid,))
    audit(actor, "admin_add", {"uid": uid})

def remove_admin(uid: int, actor: Optional[int] = None) -> None:
    db_exec("DELETE FROM admins WHERE uid=?", (uid,))
    audit(actor, "admin_remove", {"uid": uid})

def fmt_stars(x: float) -> str:
    if float(x).is_integer():
        return f"{int(x)} ⭐"
    s = f"{x:.4f}".rstrip("0").rstrip(".")
    return f"{s} ⭐"

def get_user_language(uid: int) -> str:
    row = db_one("SELECT language FROM users WHERE id=?", (uid,))
    if row and row["language"]:
        lang = str(row["language"])
        if lang in SUPPORTED_LANGUAGES:
            return lang
    return DEFAULT_LANGUAGE

def set_user_language(uid: int, lang: str) -> None:
    if lang in SUPPORTED_LANGUAGES:
        db_exec("UPDATE users SET language=? WHERE id=?", (lang, uid))

def get_start_text(lang: str) -> str:
    return get_setting(f"start_text_{lang}", get_setting("start_text_tk", "Hoş geldiňiz!"))

def t(key: str, uid: int, **kwargs) -> str:
    """Çeviri fonksiyonu"""
    lang = get_user_language(uid)
    
    translations = {
        "tk": {
            "welcome": "Hoş geldiňiz! ✨",
            "join_channels": "🔒 Ilki aşakdaky kanallara agza boluň, soňra «Tassyklat» basyň.",
            "verify": "✅ Tassyklat",
            "checking": "Barlanylýar...",
            "not_member": "Ilki kanallara agza boluň!",
            "join_success": "✅ Hemme kanala agza boldyňyz!",
            "profile": "Profilňiz",
            "balance": "Balans",
            "withdrawn": "Jemi çykarylan",
            "invited": "Çagyrylan dostlar",
            "back": "⬅️ Yzyna",
            "earn": "💸 Ýyldyz Gazan",
            "withdraw": "🎁 Çykar",
            "profile_btn": "👤 Profil",
            "daily_bonus_btn": "🎉 Gündelik Bonus",
            "promo": "🎟 Promokod",
            "top": "🏆 TOP",
            "admin_panel": "🛠 Admin panel",
            "invite_friends": "🤝 Dost çagyrmak",
            "tasks": "🧩 ýumuşlar",
            "clicker": "🖱 Kliker",
            "pending_withdrawals": "💼 Pending çykarmalar",
            "withdrawal_approved": "✅ Çykarma tassyklanyldy",
            "withdrawal_rejected": "❌ Çykarma ret edildi",
            "choose_language": "Dil saýlaň / Выберите язык / Choose language:",
            "language_changed": "✅ Dil üýtgedildi / Язык изменён / Language changed",
            "admin_only": "⛔ Admin dälsiňiz!",
            "admin_panel_title": "🛠 Admin panel",
            "balance_edit": "💳 Balans +/−",
            "balance_add": "➕ Balans goş",
            "balance_sub": "➖ Balans aýyr",
            "enter_amount": "Möçberi giriziň (san):",
            "balance_updated": "✅ Balans üýtgedildi.",
            "insufficient_balance": "❌ Ulanyjynyň balansy ýeterlik däl.",
            "invalid_amount": "❌ Nädogry möçber.",
            "invalid_user_id": "❌ Nädogry ulanyjy ID.",
            "user_not_found": "❌ Ulanyjy tapylmady.",
            "daily_already": "Bugünkü bonusy eýýäm aldyňyz.",
            "daily_received": "+{bonus} alyndy!",
            "click_wait": "⌛ {mins}m {secs}s garaşyň.",
            "click_received": "🖱 +{reward}",
            "task_completed": "Bu ýumuşlary eýýäm ýerine ýetiripsiňiz. 👍",
            "task_reward": "🎉 Ýumuşlar tassyklanyldy. +{reward}",
            "task_not_member": "Kanalara doly agza bolmadyk ýaly. Gaýtadan barlaň.",
            "withdrawal_payment_approved": "✅ TASSYKLANYLDY",
            "withdrawal_payment_rejected": "❌ TASSYKLANMADY",
        },
        "ru": {
            "welcome": "Добро пожаловать! ✨",
            "join_channels": "🔒 Сначала подпишитесь на каналы ниже, затем нажмите «Подтвердить».",
            "verify": "✅ Подтвердить",
            "checking": "Проверяю...",
            "not_member": "Сначала подпишитесь на все каналы!",
            "join_success": "✅ Вы подписались на все каналы!",
            "profile": "Ваш профиль",
            "balance": "Баланс",
            "withdrawn": "Всего выведено",
            "invited": "Приглашённые друзья",
            "back": "⬅️ Назад",
            "earn": "💸 Заработать звёзды",
            "withdraw": "🎁 Вывод",
            "profile_btn": "👤 Профиль",
            "daily_bonus_btn": "🎉 Ежедневный бонус",
            "promo": "🎟 Промокод",
            "top": "🏆 ТОП",
            "admin_panel": "🛠 Панель администратора",
            "invite_friends": "🤝 Пригласить друзей",
            "tasks": "🧩 Задания",
            "clicker": "🖱 Кликер",
            "pending_withdrawals": "💼 Ожидающие выводы",
            "withdrawal_approved": "✅ Вывод подтверждён",
            "withdrawal_rejected": "❌ Вывод отклонён",
            "choose_language": "Dil saýlaň / Выберите язык / Choose language:",
            "language_changed": "✅ Dil üýtgedildi / Язык изменён / Language changed",
            "admin_only": "⛔ Вы не администратор!",
            "admin_panel_title": "🛠 Панель администратора",
            "balance_edit": "💳 Баланс +/−",
            "balance_add": "➕ Добавить баланс",
            "balance_sub": "➖ Уменьшить баланс",
            "enter_amount": "Введите сумму (число):",
            "balance_updated": "✅ Баланс изменён.",
            "insufficient_balance": "❌ Недостаточно баланса у пользователя.",
            "invalid_amount": "❌ Неверная сумма.",
            "invalid_user_id": "❌ Неверный ID пользователя.",
            "user_not_found": "❌ Пользователь не найден.",
            "daily_already": "Вы уже получили сегодняшний бонус.",
            "daily_received": "+{bonus} получено!",
            "click_wait": "⌛ Подождите {mins}м {secs}с.",
            "click_received": "🖱 +{reward}",
            "task_completed": "Вы уже выполнили эти задания. 👍",
            "task_reward": "🎉 Задания подтверждены. +{reward}",
            "task_not_member": "Вы не подписаны на все каналы. Проверьте еще раз.",
            "withdrawal_payment_approved": "✅ ПОДТВЕРЖДЕНО",
            "withdrawal_payment_rejected": "❌ НЕ ПОДТВЕРЖДЕНО",
        },
        "en": {
            "welcome": "Welcome! ✨",
            "join_channels": "🔒 First subscribe to the channels below, then click «Verify».",
            "verify": "✅ Verify",
            "checking": "Checking...",
            "not_member": "Please subscribe to all channels first!",
            "join_success": "✅ You've subscribed to all channels!",
            "profile": "Your Profile",
            "balance": "Balance",
            "withdrawn": "Total Withdrawn",
            "invited": "Invited Friends",
            "back": "⬅️ Back",
            "earn": "💸 Earn Stars",
            "withdraw": "🎁 Withdraw",
            "profile_btn": "👤 Profile",
            "daily_bonus_btn": "🎉 Daily Bonus",
            "promo": "🎟 Promocode",
            "top": "🏆 TOP",
            "admin_panel": "🛠 Admin Panel",
            "invite_friends": "🤝 Invite Friends",
            "tasks": "🧩 Tasks",
            "clicker": "🖱 Clicker",
            "pending_withdrawals": "💼 Pending Withdrawals",
            "withdrawal_approved": "✅ Withdrawal approved",
            "withdrawal_rejected": "❌ Withdrawal rejected",
            "choose_language": "Dil saýlaň / Выберите язык / Choose language:",
            "language_changed": "✅ Dil üýtgedildi / Язык изменён / Language changed",
            "admin_only": "⛔ You are not an admin!",
            "admin_panel_title": "🛠 Admin Panel",
            "balance_edit": "💳 Balance +/−",
            "balance_add": "➕ Add Balance",
            "balance_sub": "➖ Subtract Balance",
            "enter_amount": "Enter amount (number):",
            "balance_updated": "✅ Balance updated.",
            "insufficient_balance": "❌ User has insufficient balance.",
            "invalid_amount": "❌ Invalid amount.",
            "invalid_user_id": "❌ Invalid user ID.",
            "user_not_found": "❌ User not found.",
            "daily_already": "You already received today's bonus.",
            "daily_received": "+{bonus} received!",
            "click_wait": "⌛ Wait {mins}m {secs}s.",
            "click_received": "🖱 +{reward}",
            "task_completed": "You already completed these tasks. 👍",
            "task_reward": "🎉 Tasks confirmed. +{reward}",
            "task_not_member": "Not subscribed to all channels. Check again.",
            "withdrawal_payment_approved": "✅ APPROVED",
            "withdrawal_payment_rejected": "❌ REJECTED",
        }
    }
    
    text = translations.get(lang, {}).get(key, translations["tk"].get(key, key))
    for k, v in kwargs.items():
        text = text.replace(f"{{{k}}}", str(v))
    return text

def ensure_user(uid: int, ref_by: Optional[int] = None) -> None:
    row = db_one("SELECT id FROM users WHERE id=?", (uid,))
    if row:
        return
    rb = None
    if ref_by and ref_by != uid:
        rb = int(ref_by)
    db_exec(
        "INSERT INTO users(id, balance, ref_by, created_at, language) VALUES(?,?,?,?,?)",
        (uid, 0.0, rb, iso(now_utc()), DEFAULT_LANGUAGE)
    )

def is_banned(uid: int) -> bool:
    r = db_one("SELECT banned FROM users WHERE id=?", (uid,))
    return bool(r and int(r["banned"]) == 1)

def get_balance(uid: int) -> float:
    r = db_one("SELECT balance FROM users WHERE id=?", (uid,))
    return float(r["balance"]) if r else 0.0

def add_stars(uid: int, amount: float) -> None:
    db_exec("UPDATE users SET balance = balance + ? WHERE id=?", (float(amount), uid))

def sub_stars(uid: int, amount: float) -> bool:
    bal = get_balance(uid)
    if bal < amount:
        return False
    db_exec("UPDATE users SET balance = balance - ? WHERE id=?", (float(amount), uid))
    return True

def required_channels() -> List[str]:
    rows = db_all("SELECT username FROM channels ORDER BY username ASC")
    return [str(r["username"]) for r in rows]

def normalize_channel_username(x: str) -> Optional[str]:
    x = (x or "").strip()
    if not x:
        return None
    if x.startswith("https://t.me/"):
        x = x.split("https://t.me/", 1)[1].strip("/")
    if x.startswith("t.me/"):
        x = x.split("t.me/", 1)[1].strip("/")
    if not x.startswith("@"):
        x = "@" + x
    if not re.fullmatch(r"@[A-Za-z0-9_]{4,}", x):
        return None
    return x

def check_membership(uid: int, chat_username: str) -> bool:
    try:
        m = bot.get_chat_member(chat_username, uid)
        if getattr(m, "status", "") in ("left", "kicked"):
            return False
        return True
    except Exception:
        return False

def check_all_memberships(uid: int) -> bool:
    chs = required_channels()
    if not chs:
        return True
    for ch in chs:
        if not check_membership(uid, ch):
            return False
    return True

def reward_after_join(uid: int) -> None:
    row = db_one("SELECT ref_by, rewarded_ref FROM users WHERE id=?", (uid,))
    if not row:
        return
    if int(row["rewarded_ref"] or 0) == 1:
        return
    if not check_all_memberships(uid):
        return
    ref_by = row["ref_by"]
    if ref_by:
        ref_bonus = float(get_setting("ref_bonus", "4.0") or "4.0")
        db_exec("UPDATE users SET balance = balance + ?, invited_cnt = invited_cnt + 1 WHERE id=?",
                (ref_bonus, int(ref_by)))
        try:
            lang = get_user_language(int(ref_by))
            msg = {
                "tk": f"🎉 Referalyňyz ähli kanala goşuldy! Size +{fmt_stars(ref_bonus)} berildi.",
                "ru": f"🎉 Ваш реферал присоединился ко всем каналам! Вам начислено +{fmt_stars(ref_bonus)}.",
                "en": f"🎉 Your referral has joined all channels! You received +{fmt_stars(ref_bonus)}."
            }
            bot.send_message(int(ref_by), msg.get(lang, msg["tk"]))
        except Exception:
            pass
    db_exec("UPDATE users SET rewarded_ref=1 WHERE id=?", (uid,))

def set_state(uid: int, name: str, data: Optional[Dict[str, Any]] = None) -> None:
    with state_lock:
        user_state[uid] = {"name": name, "data": data or {}, "ts": time.time()}

def clear_state(uid: int) -> None:
    with state_lock:
        user_state.pop(uid, None)

def get_state(uid: int) -> Optional[Dict[str, Any]]:
    with state_lock:
        return user_state.get(uid)

def language_kb() -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=3)
    kb.add(
        types.InlineKeyboardButton("🇹🇲 Türkmen", callback_data="lang:tk"),
        types.InlineKeyboardButton("🇷🇺 Русский", callback_data="lang:ru"),
        types.InlineKeyboardButton("🇺🇸 English", callback_data="lang:en")
    )
    return kb

def main_menu_kb(uid: int) -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton(t("earn", uid), callback_data="u:earn"),
        types.InlineKeyboardButton(t("withdraw", uid), callback_data="u:withdraw")
    )
    kb.add(
        types.InlineKeyboardButton(t("profile_btn", uid), callback_data="u:profile"),
        types.InlineKeyboardButton(t("daily_bonus_btn", uid), callback_data="u:daily")
    )
    kb.add(
        types.InlineKeyboardButton(t("promo", uid), callback_data="u:promo"),
        types.InlineKeyboardButton(t("top", uid), callback_data="u:top")
    )
    kb.add(types.InlineKeyboardButton("🌐 Dil", callback_data="u:language"))
    return kb

def back_kb(uid: int, cb: str = "u:home", text: str = "back") -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup()
    kb.add(types.InlineKeyboardButton(t(text, uid), callback_data=cb))
    return kb

def earn_kb(uid: int) -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=1)
    kb.add(
        types.InlineKeyboardButton(t("invite_friends", uid), callback_data="u:invite"),
        types.InlineKeyboardButton(t("tasks", uid), callback_data="u:tasks"),
        types.InlineKeyboardButton(t("clicker", uid), callback_data="u:clicker"),
        types.InlineKeyboardButton(t("back", uid), callback_data="u:home"),
    )
    return kb

def admin_kb(uid: int) -> types.InlineKeyboardMarkup:
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("✍️ Start mesaj", callback_data="a:set_start"),
        types.InlineKeyboardButton("📊 Statistika", callback_data="a:stats")
    )
    kb.add(
        types.InlineKeyboardButton("👑 Admin goş", callback_data="a:admin_add"),
        types.InlineKeyboardButton("🚫 Admin aýyr", callback_data="a:admin_del")
    )
    kb.add(
        types.InlineKeyboardButton("📢 Kanal goş", callback_data="a:ch_add"),
        types.InlineKeyboardButton("🗑 Kanal aýyr", callback_data="a:ch_del")
    )
    kb.add(
        types.InlineKeyboardButton("📃 Kanallar", callback_data="a:ch_list"),
        types.InlineKeyboardButton("🎟 Promokod goş", callback_data="a:promo_add")
    )
    kb.add(
        types.InlineKeyboardButton("🎟 Promokod sanaw", callback_data="a:promo_list"),
        types.InlineKeyboardButton("🧩 Ýumuş goş", callback_data="a:task_add")
    )
    kb.add(
        types.InlineKeyboardButton("📃 Ýumuş sanaw", callback_data="a:task_list"),
        types.InlineKeyboardButton("🎁 Sowgatlar", callback_data="a:gifts")
    )
    kb.add(
        types.InlineKeyboardButton(t("balance_edit", uid), callback_data="a:bal_edit"),
        types.InlineKeyboardButton("💼 Çykarma (pending)", callback_data="a:w_pending")
    )
    kb.add(
        types.InlineKeyboardButton("⚙️ Bonus sazla", callback_data="a:bonus"),
        types.InlineKeyboardButton("📣 Broadcast", callback_data="a:broadcast")
    )
    kb.add(types.InlineKeyboardButton("⬅️ Ana Menýu", callback_data="u:home"))
    return kb

def join_gate_message(chs: List[str], uid: int) -> Tuple[str, types.InlineKeyboardMarkup]:
    kb = types.InlineKeyboardMarkup(row_width=1)
    for ch in chs:
        url = f"https://t.me/{ch.lstrip('@')}"
        kb.add(types.InlineKeyboardButton(f"➕ Agza bol: {ch}", url=url))
    kb.add(types.InlineKeyboardButton(t("verify", uid), callback_data="u:verify"))
    return (t("join_channels", uid), kb)

def safe_edit(chat_id: int, message_id: int, text: str, reply_markup: Optional[types.InlineKeyboardMarkup] = None) -> None:
    try:
        bot.edit_message_text(text, chat_id=chat_id, message_id=message_id, reply_markup=reply_markup)
    except Exception:
        try:
            bot.send_message(chat_id, text, reply_markup=reply_markup)
        except Exception:
            pass

def user_label(uid: int) -> str:
    try:
        c = bot.get_chat(uid)
        if getattr(c, "username", None):
            return "@" + c.username
        if getattr(c, "first_name", None) or getattr(c, "last_name", None):
            return (c.first_name or "") + (" " + c.last_name if c.last_name else "")
    except Exception:
        pass
    return f"ID:{uid}"

def log_channel() -> str:
    """Log kanalının kullanıcı adını döndürür"""
    channel = get_setting("log_channel", DEFAULT_LOG_CHANNEL)
    if not channel or channel == "0":
        return ""
    
    channel = channel.strip()
    if not channel.startswith("@"):
        channel = "@" + channel
    
    return channel

def notify_admins(text: str, markup: Optional[types.InlineKeyboardMarkup] = None) -> None:
    for aid in admin_list():
        try:
            bot.send_message(aid, text, reply_markup=markup)
        except Exception:
            pass
    
    channel = log_channel()
    if channel:
        try:
            bot.send_message(channel, text, reply_markup=markup)
        except Exception as e:
            print(f"⚠️ Log kanalına gönderilemedi ({channel}): {e}")

def active_gifts() -> List[sqlite3.Row]:
    return db_all("SELECT code, label, cost FROM gifts WHERE is_active=1 ORDER BY cost ASC, label ASC")

def withdraw_enabled() -> bool:
    return str(get_setting("withdraw_enabled", "1") or "1") == "1"

def tasks_active() -> List[sqlite3.Row]:
    return db_all("SELECT id, title, url, reward FROM tasks WHERE is_active=1 ORDER BY id DESC")

def task_done_set(uid: int) -> set:
    rows = db_all("SELECT task_id FROM user_tasks WHERE user_id=?", (uid,))
    return {int(r["task_id"]) for r in rows}

def to_int(x: str) -> Optional[int]:
    try:
        return int(str(x).strip())
    except Exception:
        return None

def to_float(x: str) -> Optional[float]:
    try:
        return float(str(x).strip().replace(",", "."))
    except Exception:
        return None

def set_commands() -> None:
    try:
        bot.set_my_commands([
            types.BotCommand("start", "Başla / Старт / Start"),
            types.BotCommand("help", "Kömek / Помощь / Help"),
            types.BotCommand("admin", "Admin panel"),
            types.BotCommand("testlog", "Test log kanalı"),
        ])
    except Exception:
        pass

def approve_withdrawal(wid: int, admin_id: int):
    """Çykarmany tassyklamak"""
    row = db_one("SELECT * FROM withdrawals WHERE id=?", (wid,))
    if not row:
        return False
    
    db_exec("UPDATE withdrawals SET status='approved' WHERE id=?", (wid,))
    audit(admin_id, "withdraw_approve", {"withdrawal_id": wid})
    
    channel = log_channel()
    if channel and row["payment_message_id"]:
        try:
            bot.edit_message_text(
                chat_id=channel,
                message_id=int(row["payment_message_id"]),
                text=f"✅ <b>TASSYKLANYLDY #{wid}</b>\n\n"
                     f"👤 <b>Ulanyjy:</b> {user_label(int(row['user_id']))}\n"
                     f"🎁 <b>Sowgat:</b> {row['gift_label']}\n"
                     f"💰 <b>Möçber:</b> {fmt_stars(float(row['amount']))}\n"
                     f"📨 <b>Kontakt:</b> {row['contact']}\n"
                     f"👑 <b>Tassyklayan:</b> {user_label(admin_id)}\n"
                     f"🕐 <b>Wagty:</b> {now_utc().strftime('%Y-%m-%d %H:%M:%S')}",
                reply_markup=None
            )
        except Exception as e:
            print(f"Mesaj üýtgetmekde säwlik: {e}")
    
    user_id = int(row["user_id"])
    try:
        lang = get_user_language(user_id)
        msg = {
            "tk": f"✅ Çykarma #{wid} tassyklanyldy! {fmt_stars(float(row['amount']))} sowgadyňyz iberiler.",
            "ru": f"✅ Вывод #{wid} подтверждён! {fmt_stars(float(row['amount']))} будет отправлен.",
            "en": f"✅ Withdrawal #{wid} approved! {fmt_stars(float(row['amount']))} will be sent."
        }
        bot.send_message(user_id, msg.get(lang, msg["tk"]))
    except:
        pass
    
    return True

def reject_withdrawal(wid: int, admin_id: int):
    """Çykarmany ret etmek"""
    row = db_one("SELECT * FROM withdrawals WHERE id=?", (wid,))
    if not row:
        return False
    
    db_exec("UPDATE withdrawals SET status='rejected' WHERE id=?", (wid,))
    add_stars(int(row["user_id"]), float(row["amount"]))
    audit(admin_id, "withdraw_reject", {"withdrawal_id": wid})
    
    channel = log_channel()
    if channel and row["payment_message_id"]:
        try:
            bot.edit_message_text(
                chat_id=channel,
                message_id=int(row["payment_message_id"]),
                text=f"❌ <b>TASSYKLANMADY #{wid}</b>\n\n"
                     f"👤 <b>Ulanyjy:</b> {user_label(int(row['user_id']))}\n"
                     f"🎁 <b>Sowgat:</b> {row['gift_label']}\n"
                     f"💰 <b>Möçber:</b> {fmt_stars(float(row['amount']))}\n"
                     f"📨 <b>Kontakt:</b> {row['contact']}\n"
                     f"👑 <b>Ret eden:</b> {user_label(admin_id)}\n"
                     f"🕐 <b>Wagty:</b> {now_utc().strftime('%Y-%m-%d %H:%M:%S')}",
                reply_markup=None
            )
        except Exception as e:
            print(f"Mesaj üýtgetmekde säwlik: {e}")
    
    user_id = int(row["user_id"])
    try:
        lang = get_user_language(user_id)
        msg = {
            "tk": f"❌ Çykarma #{wid} ret edildi. {fmt_stars(float(row['amount']))} balansyňyza yzyna gaýtaryldy.",
            "ru": f"❌ Вывод #{wid} отклонён. {fmt_stars(float(row['amount']))} возвращено на ваш баланс.",
            "en": f"❌ Withdrawal #{wid} rejected. {fmt_stars(float(row['amount']))} returned to your balance."
        }
        bot.send_message(user_id, msg.get(lang, msg["tk"]))
    except:
        pass
    
    return True

@bot.callback_query_handler(func=lambda c: c.data.startswith("admin_action:"))
def on_admin_action(c: types.CallbackQuery):
    """Admin butonlaryna basylanda"""
    uid = c.from_user.id
    if not is_admin(uid):
        try:
            bot.answer_callback_query(c.id, "⛔ Admin dälsiňiz!", show_alert=True)
        except:
            pass
        return
    
    data = c.data
    if data.startswith("admin_action:approve:"):
        wid = int(data.split(":")[2])
        approve_withdrawal(wid, uid)
        try:
            bot.answer_callback_query(c.id, "✅ Tassyklanyldy!")
        except:
            pass
        
    elif data.startswith("admin_action:reject:"):
        wid = int(data.split(":")[2])
        reject_withdrawal(wid, uid)
        try:
            bot.answer_callback_query(c.id, "❌ Ret edildi!")
        except:
            pass

@bot.message_handler(commands=["help"])
def cmd_help(m: types.Message) -> None:
    if is_banned(m.from_user.id):
        return
    lang = get_user_language(m.from_user.id)
    help_texts = {
        "tk": "Komandalar: /start, /help, /admin (adminler üçin).",
        "ru": "Команды: /start, /help, /admin (для админов).",
        "en": "Commands: /start, /help, /admin (for admins)."
    }
    bot.reply_to(m, help_texts.get(lang, help_texts["tk"]))

@bot.message_handler(commands=["testlog"])
def cmd_testlog(m: types.Message) -> None:
    if not is_admin(m.from_user.id):
        bot.reply_to(m, "⛔ Admin dälsiňiz!")
        return
    
    channel = log_channel()
    bot.reply_to(m, f"📋 Log kanalı: {channel}")
    
    if channel:
        try:
            msg = bot.send_message(channel, "✅ Test mesajı - Bot log kanalına yazabiliyor!")
            bot.reply_to(m, f"✅ Test mesajı gönderildi! Mesaj ID: {msg.message_id}")
        except Exception as e:
            bot.reply_to(m, f"❌ Hata: {type(e).__name__}: {str(e)}")
    else:
        bot.reply_to(m, "❌ Log kanalı ayarlanmamış!")

@bot.message_handler(commands=["admin"])
def cmd_admin(m: types.Message) -> None:
    if is_banned(m.from_user.id):
        return
    if not is_admin(m.from_user.id):
        bot.reply_to(m, t("admin_only", m.from_user.id))
        return
    bot.reply_to(m, t("admin_panel_title", m.from_user.id), reply_markup=admin_kb(m.from_user.id))

@bot.message_handler(commands=["start"])
def cmd_start(m: types.Message) -> None:
    if is_banned(m.from_user.id):
        return
    ref = None
    payload = (m.text or "").split(maxsplit=1)
    if len(payload) == 2:
        ref = to_int(payload[1])
    ensure_user(m.from_user.id, ref_by=ref)
    
    lang = get_user_language(m.from_user.id)
    
    chs = required_channels()
    if chs and not check_all_memberships(m.from_user.id):
        text, kb = join_gate_message(chs, m.from_user.id)
        try:
            bot.send_photo(
                m.chat.id,
                BANNER_IMAGE_URL,
                caption=text,
                reply_markup=kb
            )
        except Exception:
            bot.send_message(m.chat.id, text, reply_markup=kb)
        return
    
    start_text = get_start_text(lang)
    
    try:
        bot.send_photo(
            m.chat.id, 
            BANNER_IMAGE_URL,
            caption=start_text,
            reply_markup=main_menu_kb(m.from_user.id)
        )
    except Exception:
        bot.send_message(m.chat.id, start_text, reply_markup=main_menu_kb(m.from_user.id))

@bot.callback_query_handler(func=lambda c: True)
def on_cb(c: types.CallbackQuery) -> None:
    uid = c.from_user.id
    if is_banned(uid):
        try:
            bot.answer_callback_query(c.id, "Bloklandy.")
        except Exception:
            pass
        return

    data = c.data or ""
    
    if data.startswith("admin_action:"):
        on_admin_action(c)
        return
    
    if data.startswith("lang:"):
        lang_code = data.split(":", 1)[1]
        if lang_code in SUPPORTED_LANGUAGES:
            set_user_language(uid, lang_code)
            try:
                bot.answer_callback_query(c.id, t("language_changed", uid))
            except Exception:
                pass
            start_text = get_start_text(lang_code)
            
            final_kb = main_menu_kb(uid)
            
            try:
                bot.edit_message_caption(
                    chat_id=c.message.chat.id,
                    message_id=c.message.message_id,
                    caption=start_text,
                    reply_markup=final_kb
                )
            except:
                try:
                    bot.send_photo(
                        c.message.chat.id,
                        BANNER_IMAGE_URL,
                        caption=start_text,
                        reply_markup=final_kb
                    )
                except:
                    bot.send_message(c.message.chat.id, start_text, reply_markup=final_kb)
        return

    if data == "u:language":
        safe_edit(c.message.chat.id, c.message.message_id, 
                 t("choose_language", uid), 
                 reply_markup=language_kb())
        try:
            bot.answer_callback_query(c.id)
        except Exception:
            pass
        return

    if data == "u:home":
        chs = required_channels()
        if chs and not check_all_memberships(uid):
            text, kb = join_gate_message(chs, uid)
            safe_edit(c.message.chat.id, c.message.message_id, text, reply_markup=kb)
            try:
                bot.answer_callback_query(c.id)
            except Exception:
                pass
            return
            
        lang = get_user_language(uid)
        start_text = get_start_text(lang)
        final_kb = main_menu_kb(uid) 
        
        try:
            bot.edit_message_caption(
                chat_id=c.message.chat.id,
                message_id=c.message.message_id,
                caption=start_text,
                reply_markup=final_kb
            )
        except Exception:
            try:
                bot.send_photo(
                    c.message.chat.id,
                    BANNER_IMAGE_URL,
                    caption=start_text,
                    reply_markup=final_kb
                )
            except Exception:
                bot.send_message(c.message.chat.id, start_text, reply_markup=final_kb)
        try:
            bot.answer_callback_query(c.id)
        except Exception:
            pass
        return

    if data == "u:verify":
        chs = required_channels()
        if not chs:
            ok = True
        else:
            ok = check_all_memberships(uid)
            
        if ok:
            reward_after_join(uid)
            lang = get_user_language(uid)
            start_text = get_start_text(lang)
            final_kb = main_menu_kb(uid)  
            
            try:
                bot.edit_message_caption(
                    chat_id=c.message.chat.id,
                    message_id=c.message.message_id,
                    caption=start_text,
                    reply_markup=final_kb
                )
            except Exception:
                try:
                    bot.send_photo(
                        c.message.chat.id,
                        BANNER_IMAGE_URL,
                        caption=start_text,
                        reply_markup=final_kb
                    )
                except Exception:
                    bot.send_message(c.message.chat.id, start_text, reply_markup=final_kb)
        else:
            try:
                bot.answer_callback_query(c.id, t("not_member", uid), show_alert=True)
            except Exception:
                pass
        return

    if data == "u:profile":
        ensure_user(uid, None)
        bal = get_balance(uid)
        wd = db_one("SELECT COALESCE(SUM(amount),0) AS s FROM withdrawals WHERE user_id=? AND status='approved'", (uid,))
        wd_total = float(wd["s"]) if wd else 0.0
        inv = db_one("SELECT invited_cnt FROM users WHERE id=?", (uid,))
        invited = int(inv["invited_cnt"]) if inv else 0
        me = bot.get_me()
        ref_link = f"https://t.me/{me.username}?start={uid}"
        lang = get_user_language(uid)
        
        profile_texts = {
            "tk": f"<b>Profilňiz</b>\n🆔 ID: <code>{uid}</code>\n🐻 Balans: <b>{fmt_stars(bal)}</b>\n💸 Jemi çykarylan: <b>{fmt_stars(wd_total)}</b>\n👥 Çagyrylan dostlar: <b>{invited}</b>\n🔗 Referal: {ref_link}",
            "ru": f"<b>Ваш профиль</b>\n🆔 ID: <code>{uid}</code>\n🐻 Баланс: <b>{fmt_stars(bal)}</b>\n💸 Всего выведено: <b>{fmt_stars(wd_total)}</b>\n👥 Приглашённые друзья: <b>{invited}</b>\n🔗 Реферальная ссылка: {ref_link}",
            "en": f"<b>Your Profile</b>\n🆔 ID: <code>{uid}</code>\n🐻 Balance: <b>{fmt_stars(bal)}</b>\n💸 Total Withdrawn: <b>{fmt_stars(wd_total)}</b>\n👥 Invited Friends: <b>{invited}</b>\n🔗 Referral: {ref_link}"
        }
        
        safe_edit(c.message.chat.id, c.message.message_id, profile_texts.get(lang, profile_texts["tk"]), reply_markup=back_kb(uid))
        try:
            bot.answer_callback_query(c.id)
        except Exception:
            pass
        return

    if data == "u:earn":
        safe_edit(c.message.chat.id, c.message.message_id, 
                 t("earn", uid) + "?", 
                 reply_markup=earn_kb(uid))
        try:
            bot.answer_callback_query(c.id)
        except Exception:
            pass
        return

    if data == "u:invite":
        me = bot.get_me()
        ref_link = f"https://t.me/{me.username}?start={uid}"
        ref_bonus = float(get_setting("ref_bonus", "4.0") or "4.0")
        lang = get_user_language(uid)
        
        invite_texts = {
            "tk": f"🤝 <b>Dost çagyrmak</b>\nSiziň çakylyk baglanyşygyňyz:\n{ref_link}\n\n⚠️ Baýrak diňe täze ulanyjy ÄHLI mejbury kanallara goşulsa berilýär.\nReferal bonus: +{fmt_stars(ref_bonus)}",
            "ru": f"🤝 <b>Приглашение друзей</b>\nВаша реферальная ссылка:\n{ref_link}\n\n⚠️ Бонус начисляется только если новый пользователь подпишется на ВСЕ обязательные каналы.\nРеферальный бонус: +{fmt_stars(ref_bonus)}",
            "en": f"🤝 <b>Invite Friends</b>\nYour referral link:\n{ref_link}\n\n⚠️ Bonus is given only if the new user subscribes to ALL mandatory channels.\nReferral bonus: +{fmt_stars(ref_bonus)}"
        }
        
        safe_edit(c.message.chat.id, c.message.message_id, invite_texts.get(lang, invite_texts["tk"]), reply_markup=back_kb(uid, "u:earn"))
        try:
            bot.answer_callback_query(c.id)
        except Exception:
            pass
        return

    if data == "u:tasks":
        rows = tasks_active()
        kb = types.InlineKeyboardMarkup(row_width=1)
        done = task_done_set(uid)
        for r in rows:
            title = str(r["title"])
            url = str(r["url"])
            reward = float(r["reward"])
            suffix = " ✅" if int(r["id"]) in done else ""
            kb.add(types.InlineKeyboardButton(f"{title} (+{int(reward)}⭐){suffix}", url=url))
        if rows:
            kb.add(types.InlineKeyboardButton("✅ Tassyklat", callback_data="u:task_verify"))
        kb.add(types.InlineKeyboardButton(t("back", uid), callback_data="u:earn"))
        safe_edit(c.message.chat.id, c.message.message_id, "🧩 Ýumuşlar: kanala agza bol we Tassyklat bas. (Her ýumuş 1 sapar!)", reply_markup=kb)
        try:
            bot.answer_callback_query(c.id)
        except Exception:
            pass
        return

    if data == "u:task_verify":
        ok_req = check_all_memberships(uid)
        rows = tasks_active()
        done = task_done_set(uid)
        reward_total = 0.0
        new_done: List[int] = []
        ok_tasks = True
        for r in rows:
            tid = int(r["id"])
            url = str(r["url"])
            reward = float(r["reward"])
            uname = url.strip()
            if "t.me/" in uname:
                uname = "@" + uname.split("t.me/", 1)[1].strip("/").split("/", 1)[0]
            uname = normalize_channel_username(uname) or ""
            if not uname:
                ok_tasks = False
                continue
            if not check_membership(uid, uname):
                ok_tasks = False
            else:
                if tid not in done:
                    reward_total += reward
                    new_done.append(tid)
        if ok_req and ok_tasks:
            if reward_total > 0:
                add_stars(uid, reward_total)
                db_exec_many("INSERT OR IGNORE INTO user_tasks(user_id, task_id) VALUES(?,?)",
                             [(uid, tid) for tid in new_done])
            reward_after_join(uid)
            if reward_total == 0:
                try:
                    bot.answer_callback_query(c.id, t("task_completed", uid), show_alert=True)
                except Exception:
                    pass
            else:
                try:
                    bot.answer_callback_query(c.id, t("task_reward", uid, reward=fmt_stars(reward_total)), show_alert=True)
                except Exception:
                    pass
        else:
            try:
                bot.answer_callback_query(c.id, t("task_not_member", uid), show_alert=True)
            except Exception:
                pass
        return

    if data == "u:clicker":
        cooldown_min = int(float(get_setting("click_cooldown_min", "10") or "10"))
        reward = float(get_setting("click_reward", "0.1") or "0.1")
        row = db_one("SELECT last_click FROM users WHERE id=?", (uid,))
        last = parse_iso(str(row["last_click"] or "")) if row else None
        now = now_utc()
        if last:
            left = last + dt.timedelta(minutes=cooldown_min) - now
            if left.total_seconds() > 0:
                mins = int(left.total_seconds() // 60)
                secs = int(left.total_seconds() % 60)
                try:
                    bot.answer_callback_query(c.id, t("click_wait", uid, mins=mins, secs=secs), show_alert=True)
                except Exception:
                    pass
                return
        add_stars(uid, reward)
        db_exec("UPDATE users SET last_click=? WHERE id=?", (iso(now), uid))
        try:
            bot.answer_callback_query(c.id, t("click_received", uid, reward=fmt_stars(reward)), show_alert=True)
        except Exception:
            pass
        return

    if data == "u:daily":
        bonus = float(get_setting("daily_bonus", "1.0") or "1.0")
        today = now_utc().date().isoformat()
        row = db_one("SELECT last_daily FROM users WHERE id=?", (uid,))
        last = str(row["last_daily"] or "") if row else ""
        if last == today:
            try:
                bot.answer_callback_query(c.id, t("daily_already", uid), show_alert=True)
            except Exception:
                pass
            return
        add_stars(uid, bonus)
        db_exec("UPDATE users SET last_daily=? WHERE id=?", (today, uid))
        try:
            bot.answer_callback_query(c.id, t("daily_received", uid, bonus=fmt_stars(bonus)), show_alert=True)
        except Exception:
            pass
        return

    if data == "u:promo":
        set_state(uid, "promo_redeem", {})
        safe_edit(c.message.chat.id, c.message.message_id, "🎟 Promokodyňyzy ýazyň:", reply_markup=back_kb(uid))
        try:
            bot.answer_callback_query(c.id)
        except Exception:
            pass
        return

    if data == "u:top":
        rows = db_all("SELECT id, balance FROM users WHERE banned=0 ORDER BY balance DESC LIMIT 10")
        lines = []
        for i, r in enumerate(rows, start=1):
            lines.append(f"{i}) {user_label(int(r['id']))} — {fmt_stars(float(r['balance']))}")
        txt = "🏆 TOP ulanyjylar\n" + ("\n".join(lines) if lines else "— ýok —")
        safe_edit(c.message.chat.id, c.message.message_id, txt, reply_markup=back_kb(uid))
        try:
            bot.answer_callback_query(c.id)
        except Exception:
            pass
        return

    if data == "u:withdraw":
        if not withdraw_enabled():
            safe_edit(c.message.chat.id, c.message.message_id, "⛔ Çykarma wagtlaýyn öçürilen.", reply_markup=back_kb(uid))
            try:
                bot.answer_callback_query(c.id)
            except Exception:
                pass
            return
        gifts = active_gifts()
        if not gifts:
            safe_edit(c.message.chat.id, c.message.message_id, "🎁 Házirki wagtda elýeterli sowgat ýok.", reply_markup=back_kb(uid))
            try:
                bot.answer_callback_query(c.id)
            except Exception:
                pass
            return
            
        kb = types.InlineKeyboardMarkup(row_width=2)
        buttons = []
        for g in gifts:
            buttons.append(types.InlineKeyboardButton(str(g["label"]), callback_data=f"u:gift:{g['code']}"))
        
        for i in range(0, len(buttons), 2):
            if i + 1 < len(buttons):
                kb.add(buttons[i], buttons[i+1])
            else:
                kb.add(buttons[i])
                
        kb.add(types.InlineKeyboardButton(t("back", uid), callback_data="u:home"))
        bal = get_balance(uid)
        safe_edit(c.message.chat.id, c.message.message_id,
                  f"🎁 Çykarjak sowgadyňyzy saýlaň.\nℹ️ Balansyňyz: <b>{fmt_stars(bal)}</b>",
                  reply_markup=kb)
        try:
            bot.answer_callback_query(c.id)
        except Exception:
            pass
        return

    if data.startswith("u:gift:"):
        code = data.split(":", 2)[2]
        g = db_one("SELECT code, label, cost FROM gifts WHERE code=? AND is_active=1", (code,))
        if not g:
            try:
                bot.answer_callback_query(c.id, "Tapylmady.", show_alert=True)
            except Exception:
                pass
            return
        cost = float(g["cost"])
        bal = get_balance(uid)
        if bal < cost:
            try:
                bot.answer_callback_query(c.id, f"Balans ýeterlik däl. Gerek {int(cost)}⭐", show_alert=True)
            except Exception:
                pass
            return
            
        set_state(uid, "withdraw_contact", {"gift_code": str(g["code"]), "gift_label": str(g["label"]), "amount": cost})
        safe_edit(c.message.chat.id, c.message.message_id,
                  f"🎁 <b>{g['label']}</b> sowgaty üçin talap döretmek\n"
                  f"💰 Bahasy: <b>{fmt_stars(cost)}</b>\n"
                  f"📊 Balansyňyz: <b>{fmt_stars(bal)}</b>\n\n"
                  f"📨 <b>Habarlaşmak üçin kontaktňyzy ýazyň:</b>\n"
                  f"(Telegram nik, telefon belgi ýa-da beýleki kontakt)",
                  reply_markup=back_kb(uid, "u:withdraw"))
        try:
            bot.answer_callback_query(c.id)
        except Exception:
            pass
        return

    if data == "a:panel":
        if not is_admin(uid):
            try:
                bot.answer_callback_query(c.id, t("admin_only", uid), show_alert=True)
            except Exception:
                pass
            return
        safe_edit(c.message.chat.id, c.message.message_id, t("admin_panel_title", uid), reply_markup=admin_kb(uid))
        try:
            bot.answer_callback_query(c.id)
        except Exception:
            pass
        return

    if data.startswith("a:") and not is_admin(uid):
        try:
            bot.answer_callback_query(c.id, t("admin_only", uid), show_alert=True)
        except Exception:
            pass
        return

    if data == "a:set_start":
        set_state(uid, "admin_set_start", {})
        safe_edit(c.message.chat.id, c.message.message_id,
                  "✍️ Täze /start tekstini iberiň (HTML bolýar). Format: lang:text\nMysal: tk:Hoş geldiňiz!\nru:Добро пожаловать!\nen:Welcome!",
                  reply_markup=back_kb(uid, "a:panel"))
        try:
            bot.answer_callback_query(c.id)
        except Exception:
            pass
        return

    if data == "a:admin_add":
        set_state(uid, "admin_add_admin", {})
        safe_edit(c.message.chat.id, c.message.message_id, "👑 Goşuljak admin ID giriziň:", reply_markup=back_kb(uid, "a:panel"))
        try:
            bot.answer_callback_query(c.id)
        except Exception:
            pass
        return

    if data == "a:admin_del":
        set_state(uid, "admin_del_admin", {})
        safe_edit(c.message.chat.id, c.message.message_id, "🚫 Aýrylajak admin ID giriziň:", reply_markup=back_kb(uid, "a:panel"))
        try:
            bot.answer_callback_query(c.id)
        except Exception:
            pass
        return

    if data == "a:ch_add":
        set_state(uid, "admin_ch_add", {})
        safe_edit(c.message.chat.id, c.message.message_id, "📢 Kanal username: @kanal (ýa-da t.me/kanal)", reply_markup=back_kb(uid, "a:panel"))
        try:
            bot.answer_callback_query(c.id)
        except Exception:
            pass
        return

    if data == "a:ch_del":
        chs = required_channels()
        if not chs:
            try:
                bot.answer_callback_query(c.id, "Kanal ýok.", show_alert=True)
            except Exception:
                pass
            return
        kb = types.InlineKeyboardMarkup(row_width=1)
        for ch in chs:
            kb.add(types.InlineKeyboardButton(f"❌ {ch}", callback_data=f"a:ch_del_do:{ch}"))
        kb.add(types.InlineKeyboardButton("⬅️ Yzyna", callback_data="a:panel"))
        safe_edit(c.message.chat.id, c.message.message_id, "Aýyrjak kanaly saýlaň:", reply_markup=kb)
        try:
            bot.answer_callback_query(c.id)
        except Exception:
            pass
        return

    if data.startswith("a:ch_del_do:"):
        ch = data.split(":", 2)[2]
        db_exec("DELETE FROM channels WHERE username=?", (ch,))
        audit(uid, "channel_remove", {"username": ch})
        safe_edit(c.message.chat.id, c.message.message_id, "✅ Pozuldy.", reply_markup=admin_kb(uid))
        try:
            bot.answer_callback_query(c.id)
        except Exception:
            pass
        return

    if data == "a:ch_list":
        chs = required_channels()
        txt = "📢 <b>Mejbury kanallar</b>\n" + ("\n".join(chs) if chs else "— ýok —")
        safe_edit(c.message.chat.id, c.message.message_id, txt, reply_markup=admin_kb(uid))
        try:
            bot.answer_callback_query(c.id)
        except Exception:
            pass
        return

    if data == "a:promo_add":
        set_state(uid, "admin_promo_add", {})
        safe_edit(c.message.chat.id, c.message.message_id,
                  "🎟 Format: <code>KOD REWARD COUNT</code>\nMysal: <code>NEW2026 5 100</code>",
                  reply_markup=back_kb(uid, "a:panel"))
        try:
            bot.answer_callback_query(c.id)
        except Exception:
            pass
        return

    if data == "a:promo_list":
        rows = db_all("SELECT code, reward, remaining, created_at FROM promos ORDER BY created_at DESC LIMIT 50")
        if not rows:
            txt = "🎟 <b>Promokodlar</b>\n— ýok —"
        else:
            lines = [f"{r['code']}: {fmt_stars(float(r['reward']))}, galan: {int(r['remaining'])}" for r in rows]
            txt = "🎟 <b>Promokodlar</b>\n" + "\n".join(lines)
        safe_edit(c.message.chat.id, c.message.message_id, txt, reply_markup=admin_kb(uid))
        try:
            bot.answer_callback_query(c.id)
        except Exception:
            pass
        return

    if data == "a:task_add":
        set_state(uid, "admin_task_add_title", {})
        safe_edit(c.message.chat.id, c.message.message_id, "🧩 Ýumuş adyny ýazyň:", reply_markup=back_kb(uid, "a:panel"))
        try:
            bot.answer_callback_query(c.id)
        except Exception:
            pass
        return

    if data == "a:task_list":
        rows = db_all("SELECT id, title, reward, is_active FROM tasks ORDER BY id DESC LIMIT 80")
        if not rows:
            try:
                bot.answer_callback_query(c.id, "Ýumuş ýok.", show_alert=True)
            except Exception:
                pass
            return
        kb = types.InlineKeyboardMarkup(row_width=3)
        lines = []
        for i, r in enumerate(rows, start=1):
            tid = int(r["id"])
            title = str(r["title"])
            reward = float(r["reward"])
            active = int(r["is_active"]) == 1
            tag = "ON" if active else "OFF"
            lines.append(f"{i}) {title} – {int(reward)}⭐ (#{tid}) [{tag}]")
            kb.add(
                types.InlineKeyboardButton(f"🗑 #{tid}", callback_data=f"a:task_del:{tid}"),
                types.InlineKeyboardButton(f"🔁 #{tid}", callback_data=f"a:task_toggle:{tid}")
            )
        kb.add(types.InlineKeyboardButton("⬅️ Yzyna", callback_data="a:panel"))
        safe_edit(c.message.chat.id, c.message.message_id, "🧩 Ýumuşlar:\n" + "\n".join(lines), reply_markup=kb)
        try:
            bot.answer_callback_query(c.id)
        except Exception:
            pass
        return

    if data.startswith("a:task_del:"):
        tid = int(data.split(":")[2])
        db_exec("DELETE FROM tasks WHERE id=?", (tid,))
        audit(uid, "task_delete", {"id": tid})
        safe_edit(c.message.chat.id, c.message.message_id, "✅ Pozuldy.", reply_markup=admin_kb(uid))
        try:
            bot.answer_callback_query(c.id)
        except Exception:
            pass
        return

    if data.startswith("a:task_toggle:"):
        tid = int(data.split(":")[2])
        r = db_one("SELECT is_active FROM tasks WHERE id=?", (tid,))
        if not r:
            try:
                bot.answer_callback_query(c.id, "Tapylmady.", show_alert=True)
            except Exception:
                pass
            return
        newv = 0 if int(r["is_active"]) == 1 else 1
        db_exec("UPDATE tasks SET is_active=? WHERE id=?", (newv, tid))
        audit(uid, "task_toggle", {"id": tid, "is_active": newv})
        safe_edit(c.message.chat.id, c.message.message_id, "✅ Üýtgedildi.", reply_markup=admin_kb(uid))
        try:
            bot.answer_callback_query(c.id)
        except Exception:
            pass
        return

    if data == "a:bal_edit":
        set_state(uid, "admin_bal_uid", {})
        safe_edit(c.message.chat.id, c.message.message_id, "💳 Ulanyjy ID giriziň:", reply_markup=back_kb(uid, "a:panel"))
        try:
            bot.answer_callback_query(c.id)
        except Exception:
            pass
        return

    if data == "a:w_pending":
        rows = db_all("SELECT id, user_id, amount, contact, gift_label, created_at, payment_message_id FROM withdrawals WHERE status='pending' ORDER BY id DESC LIMIT 20")
        if not rows:
            safe_edit(c.message.chat.id, c.message.message_id, t("pending_withdrawals", uid), reply_markup=admin_kb(uid))
            try:
                bot.answer_callback_query(c.id)
            except Exception:
                pass
            return
        kb = types.InlineKeyboardMarkup(row_width=2)
        txt_lines = [t("pending_withdrawals", uid)]
        for r in rows:
            wid = int(r["id"])
            txt_lines.append(f"#{wid} • {user_label(int(r['user_id']))} • {fmt_stars(float(r['amount']))} • {r['gift_label'] or ''}")
            kb.add(
                types.InlineKeyboardButton(f"✅ #{wid}", callback_data=f"a:w_ok:{wid}"),
                types.InlineKeyboardButton(f"❌ #{wid}", callback_data=f"a:w_no:{wid}")
            )
        kb.add(types.InlineKeyboardButton("⬅️ Yzyna", callback_data="a:panel"))
        safe_edit(c.message.chat.id, c.message.message_id, "\n".join(txt_lines), reply_markup=kb)
        try:
            bot.answer_callback_query(c.id)
        except Exception:
            pass
        return

    if data.startswith("a:w_ok:"):
        wid = int(data.split(":")[2])
        approve_withdrawal(wid, uid)
        safe_edit(c.message.chat.id, c.message.message_id, f"✅ Tassyklanyldy: #{wid}", reply_markup=admin_kb(uid))
        try:
            bot.answer_callback_query(c.id)
        except Exception:
            pass
        return

    if data.startswith("a:w_no:"):
        wid = int(data.split(":")[2])
        reject_withdrawal(wid, uid)
        safe_edit(c.message.chat.id, c.message.message_id, f"❌ Ret edildi: #{wid}", reply_markup=admin_kb(uid))
        try:
            bot.answer_callback_query(c.id)
        except Exception:
            pass
        return

    if data == "a:gifts":
        rows = db_all("SELECT code, label, cost, is_active FROM gifts ORDER BY cost ASC")
        kb = types.InlineKeyboardMarkup(row_width=3)
        txt_lines = ["🎁 Sowgatlar"]
        for r in rows:
            code = str(r["code"])
            label = str(r["label"])
            cost = float(r["cost"])
            active = int(r["is_active"]) == 1
            tag = "ON" if active else "OFF"
            txt_lines.append(f"{label} – {fmt_stars(cost)} (#{code}) [{tag}]")
            kb.add(
                types.InlineKeyboardButton(f"🗑 {code}", callback_data=f"a:gift_del:{code}"),
                types.InlineKeyboardButton(f"🔁 {code}", callback_data=f"a:gift_toggle:{code}")
            )
        kb.add(types.InlineKeyboardButton("➕ Sowgat goş", callback_data="a:gift_add"))
        kb.add(types.InlineKeyboardButton("⬅️ Yzyna", callback_data="a:panel"))
        safe_edit(c.message.chat.id, c.message.message_id, "\n".join(txt_lines), reply_markup=kb)
        try:
            bot.answer_callback_query(c.id)
        except Exception:
            pass
        return

    if data.startswith("a:gift_del:"):
        code = data.split(":", 2)[2]
        db_exec("DELETE FROM gifts WHERE code=?", (code,))
        audit(uid, "gift_delete", {"code": code})
        safe_edit(c.message.chat.id, c.message.message_id, "✅ Pozuldy.", reply_markup=admin_kb(uid))
        try:
            bot.answer_callback_query(c.id)
        except Exception:
            pass
        return

    if data.startswith("a:gift_toggle:"):
        code = data.split(":", 2)[2]
        r = db_one("SELECT is_active FROM gifts WHERE code=?", (code,))
        if not r:
            try:
                bot.answer_callback_query(c.id, "Tapylmady.", show_alert=True)
            except Exception:
                pass
            return
        newv = 0 if int(r["is_active"]) == 1 else 1
        db_exec("UPDATE gifts SET is_active=? WHERE code=?", (newv, code))
        audit(uid, "gift_toggle", {"code": code, "is_active": newv})
        safe_edit(c.message.chat.id, c.message.message_id, "✅ Üýtgedildi.", reply_markup=admin_kb(uid))
        try:
            bot.answer_callback_query(c.id)
        except Exception:
            pass
        return

    if data == "a:gift_add":
        set_state(uid, "admin_gift_add", {})
        safe_edit(c.message.chat.id, c.message.message_id,
                  "🎁 Format: <code>CODE LABEL COST</code>\nMysal: <code>bear 🧸 15⭐ 15</code>\nCODE – unikal kod (english), LABEL – görkezilen tekst, COST – yzyldyz sany.",
                  reply_markup=back_kb(uid, "a:gifts"))
        try:
            bot.answer_callback_query(c.id)
        except Exception:
            pass
        return

    if data == "a:bonus":
        kb = types.InlineKeyboardMarkup(row_width=2)
        items = [
            ("ref_bonus", "Referal bonus"),
            ("daily_bonus", "Gündelik bonus"),
            ("click_reward", "Klik başy"),
            ("click_cooldown_min", "Klik aralygy (minut)"),
            ("log_channel", "Log kanalı") 
        ]
        for k, v in items:
            val = get_setting(k, "0")
            kb.add(types.InlineKeyboardButton(f"{v}: {val}", callback_data=f"a:bonus_set:{k}"))
        kb.add(types.InlineKeyboardButton("⬅️ Yzyna", callback_data="a:panel"))
        safe_edit(c.message.chat.id, c.message.message_id, "⚙️ Bonus sazlamalary:", reply_markup=kb)
        try:
            bot.answer_callback_query(c.id)
        except Exception:
            pass
        return

    if data.startswith("a:bonus_set:"):
        key = data.split(":", 2)[2]
        set_state(uid, "admin_bonus_set", {"key": key})
        cur = get_setting(key, "0")
        safe_edit(c.message.chat.id, c.message.message_id,
                  f"⚙️ {key} üçin täze bahany ýazyň.\nJogaby: {cur}",
                  reply_markup=back_kb(uid, "a:bonus"))
        try:
            bot.answer_callback_query(c.id)
        except Exception:
            pass
        return

    if data == "a:stats":
        total_users = db_one("SELECT COUNT(*) as c FROM users")["c"] or 0
        total_balance = db_one("SELECT SUM(balance) as s FROM users")["s"] or 0.0
        total_withdrawn = db_one("SELECT COALESCE(SUM(amount),0) as s FROM withdrawals WHERE status='approved'")["s"] or 0.0
        active_tasks = db_one("SELECT COUNT(*) as c FROM tasks WHERE is_active=1")["c"] or 0
        pending_wd = db_one("SELECT COUNT(*) as c FROM withdrawals WHERE status='pending'")["c"] or 0
        txt = (
            f"📊 <b>Statistika</b>\n"
            f"👥 Jemi ulanyjylar: <b>{total_users}</b>\n"
            f"⭐ Jemi balans: <b>{fmt_stars(float(total_balance))}</b>\n"
            f"💸 Jemi çykarylan: <b>{fmt_stars(float(total_withdrawn))}</b>\n"
            f"🧩 Aktiw ýumuşlar: <b>{active_tasks}</b>\n"
            f"⏳ Garaşýan çykarma: <b>{pending_wd}</b>"
        )
        safe_edit(c.message.chat.id, c.message.message_id, txt, reply_markup=admin_kb(uid))
        try:
            bot.answer_callback_query(c.id)
        except Exception:
            pass
        return

    if data == "a:broadcast":
        set_state(uid, "admin_broadcast", {})
        safe_edit(c.message.chat.id, c.message.message_id,
                  "📣 <b>Broadcast</b>\n\n"
                  "HTML formatda habaryňyzy iberiň.\n"
                  "✅ 1 – Habary görkezmek\n"
                  "✅ 2 – Tassyklamak\n"
                  "✅ 3 – Ugratmak",
                  reply_markup=back_kb(uid, "a:panel"))
        try:
            bot.answer_callback_query(c.id)
        except Exception:
            pass
        return

    try:
        bot.answer_callback_query(c.id)
    except Exception:
        pass

@bot.message_handler(func=lambda m: True, content_types=["text"])
def on_message(m: types.Message) -> None:
    uid = m.from_user.id
    if is_banned(uid):
        return
    
    ensure_user(uid, None)
    state = get_state(uid)
    
    if m.text and m.text.strip() in ["🇹🇲 Türkmen", "🇷🇺 Русский", "🇺🇸 English"]:
        lang_map = {"🇹🇲 Türkmen": "tk", "🇷🇺 Русский": "ru", "🇺🇸 English": "en"}
        lang_code = lang_map.get(m.text.strip())
        if lang_code:
            set_user_language(uid, lang_code)
            bot.reply_to(m, t("language_changed", uid))
        return
    
    if not state:
        if m.text and m.text.startswith("/admin"):
            if not is_admin(uid):
                bot.reply_to(m, t("admin_only", uid))
                return
            bot.reply_to(m, t("admin_panel_title", uid), reply_markup=admin_kb(uid))
            return
            
        chs = required_channels()
        if chs and not check_all_memberships(uid):
            text, kb = join_gate_message(chs, uid)
            bot.send_message(m.chat.id, text, reply_markup=kb)
            return
        
        lang = get_user_language(uid)
        start_text = get_start_text(lang)
        try:
            bot.send_photo(
                m.chat.id,
                BANNER_IMAGE_URL,
                caption=start_text,
                reply_markup=main_menu_kb(uid)
            )
        except Exception:
            bot.send_message(m.chat.id, start_text, reply_markup=main_menu_kb(uid))
        return
    
    state_name = state.get("name", "")
    data = state.get("data", {})
    
    if state_name == "promo_redeem":
        code = (m.text or "").strip().upper()
        clear_state(uid)
        if not re.fullmatch(r"[A-Z0-9_]{3,}", code):
            bot.reply_to(m, "❌ Nädogry promokod formaty.")
            return
        row = db_one("SELECT reward, remaining FROM promos WHERE code=?", (code,))
        if not row:
            bot.reply_to(m, "❌ Promokod ýok ýa-da gutardy.")
            return
        reward = float(row["reward"])
        remaining = int(row["remaining"])
        if remaining <= 0:
            bot.reply_to(m, "❌ Promokod gutardy.")
            return
        add_stars(uid, reward)
        db_exec("UPDATE promos SET remaining=remaining-1 WHERE code=?", (code,))
        audit(uid, "promo_redeem", {"code": code, "reward": reward})
        bot.reply_to(m, f"✅ +{fmt_stars(reward)} berildi! Galan: {remaining-1}")
        return
    
    elif state_name == "withdraw_contact":
        contact = (m.text or "").strip()
        gift_code = data.get("gift_code", "")
        gift_label = data.get("gift_label", "")
        amount = float(data.get("amount", 0))
        clear_state(uid)
        
        if not contact or len(contact) < 3:
            bot.reply_to(m, "❌ Nädogry kontakt.")
            return
        
        if not sub_stars(uid, amount):
            bot.reply_to(m, f"❌ Balans ýeterlik däl. Gerek {fmt_stars(amount)}.")
            return
        
        wid = db_one("SELECT COALESCE(MAX(id),0)+1 as nid FROM withdrawals")["nid"] or 1
        
        channel = log_channel()
        payment_message_id = None
        
        if channel:
            u_text = user_label(uid)
            try:
                full_name = u_text
                try:
                    chat = bot.get_chat(uid)
                    full_name = (chat.first_name or "") + (" " + chat.last_name if chat.last_name else "")
                except:
                    pass
                
                kb = types.InlineKeyboardMarkup(row_width=2)
                kb.add(
                    types.InlineKeyboardButton("✅ Tassyklamak", callback_data=f"admin_action:approve:{wid}"),
                    types.InlineKeyboardButton("❌ Ret etmek", callback_data=f"admin_action:reject:{wid}")
                )
                
                payment_msg = bot.send_message(
                    channel,
                    f"🆕 <b>NEW WITHDRAWAL #{wid}</b>\n\n"
                    f"👤 <b>Ulanyjy:</b> {u_text}\n"
                    f"📛 <b>Ady:</b> {full_name}\n"
                    f"🆔 <b>ID:</b> <code>{uid}</code>\n"
                    f"🎁 <b>Sowgat:</b> {gift_label}\n"
                    f"💰 <b>Möçber:</b> {fmt_stars(amount)}\n"
                    f"📨 <b>Kontakt:</b> {contact}\n"
                    f"🕐 <b>Wagty:</b> {now_utc().strftime('%Y-%m-%d %H:%M:%S')}",
                    reply_markup=kb
                )
                payment_message_id = payment_msg.message_id
                print(f"✅ Log kanalına ({channel}) gönderildi. Mesaj ID: {payment_message_id}")
            except Exception as e:
                print(f"❌ Log kanalına ({channel}) gönderilemedi: {type(e).__name__}: {str(e)}")
        else:
            print("⚠️ Log kanalı ayarlanmamış!")
        
        db_exec(
            "INSERT INTO withdrawals(user_id, amount, contact, status, created_at, gift_code, gift_label, payment_message_id) VALUES(?,?,?,?,?,?,?,?)",
            (uid, amount, contact, "pending", iso(now_utc()), gift_code, gift_label, payment_message_id)
        )
        audit(uid, "withdraw_create", {"gift_code": gift_code, "amount": amount, "contact": contact})
        
        lang = get_user_language(uid)
        success_msgs = {
            "tk": f"✅ Talap #{wid} döredildi! Adminler ýakyn wagtda işleýärler.\nSowgat: {gift_label}\nKontakt: {contact}",
            "ru": f"✅ Запрос #{wid} создан! Админы обработают его в ближайшее время.\nПодарок: {gift_label}\nКонтакт: {contact}",
            "en": f"✅ Request #{wid} created! Admins will process it soon.\nGift: {gift_label}\nContact: {contact}"
        }
        bot.reply_to(m, success_msgs.get(lang, success_msgs["tk"]))
        return
    
    if not is_admin(uid):
        clear_state(uid)
        bot.reply_to(m, t("admin_only", uid))
        return
    
    if state_name == "admin_set_start":
        text = (m.text or "").strip()
        clear_state(uid)
        if not text:
            bot.reply_to(m, "❌ Tekst ýok.")
            return
        
        lines = text.split("\n")
        for line in lines:
            parts = line.strip().split(":", 1)
            if len(parts) == 2:
                lang_code = parts[0].strip().lower()
                if lang_code in SUPPORTED_LANGUAGES:
                    set_setting(f"start_text_{lang_code}", parts[1].strip())
        
        bot.reply_to(m, "✅ Başlangyç tekstleri sazlanyldy.", reply_markup=admin_kb(uid))
        return
    
    elif state_name == "admin_add_admin":
        uid2 = to_int(m.text)
        clear_state(uid)
        if not uid2:
            bot.reply_to(m, "❌ Nädogry ID.")
            return
        add_admin(uid2, uid)
        bot.reply_to(m, f"✅ Admin goşuldy: {uid2}", reply_markup=admin_kb(uid))
        return
    
    elif state_name == "admin_del_admin":
        uid2 = to_int(m.text)
        clear_state(uid)
        if not uid2:
            bot.reply_to(m, "❌ Nädogry ID.")
            return
        remove_admin(uid2, uid)
        bot.reply_to(m, f"✅ Admin aýryldy: {uid2}", reply_markup=admin_kb(uid))
        return
    
    elif state_name == "admin_ch_add":
        ch = normalize_channel_username(m.text)
        clear_state(uid)
        if not ch:
            bot.reply_to(m, "❌ Nädogry kanal username.")
            return
        db_exec("INSERT OR IGNORE INTO channels(username) VALUES(?)", (ch,))
        audit(uid, "channel_add", {"username": ch})
        bot.reply_to(m, f"✅ Kanal goşuldy: {ch}", reply_markup=admin_kb(uid))
        return
    
    elif state_name == "admin_promo_add":
        parts = (m.text or "").strip().split()
        clear_state(uid)
        if len(parts) != 3:
            bot.reply_to(m, "❌ Format: KOD REWARD COUNT")
            return
        code = parts[0].upper()
        reward = to_float(parts[1])
        count = to_int(parts[2])
        if not reward or not count:
            bot.reply_to(m, "❌ REWARD we COUNT san bolmaly.")
            return
        db_exec(
            "INSERT OR REPLACE INTO promos(code, reward, remaining, created_by, created_at) VALUES(?,?,?,?,?)",
            (code, float(reward), int(count), uid, iso(now_utc()))
        )
        audit(uid, "promo_add", {"code": code, "reward": reward, "remaining": count})
        bot.reply_to(m, f"✅ Promokod goşuldy: {code}", reply_markup=admin_kb(uid))
        return
    
    elif state_name == "admin_task_add_title":
        title = (m.text or "").strip()
        if not title:
            bot.reply_to(m, "❌ Ady ýok.")
            return
        set_state(uid, "admin_task_add_url", {"title": title})
        bot.reply_to(m, "🔗 Kanal URL ýazyň:")
        return
    
    elif state_name == "admin_task_add_url":
        url = (m.text or "").strip()
        title = data.get("title", "")
        if not url:
            bot.reply_to(m, "❌ URL ýok.")
            return
        set_state(uid, "admin_task_add_reward", {"title": title, "url": url})
        bot.reply_to(m, "💰 Berjek ýyldyz sanyny ýazyň (san):")
        return
    
    elif state_name == "admin_task_add_reward":
        reward = to_float(m.text)
        title = data.get("title", "")
        url = data.get("url", "")
        clear_state(uid)
        if not reward:
            bot.reply_to(m, "❌ Nädogry san.")
            return
        db_exec(
            "INSERT INTO tasks(title, url, reward, type, created_at) VALUES(?,?,?,?,?)",
            (title, url, float(reward), "channel", iso(now_utc()))
        )
        audit(uid, "task_add", {"title": title, "url": url, "reward": reward})
        bot.reply_to(m, f"✅ Ýumuş goşuldy: {title}", reply_markup=admin_kb(uid))
        return
    
    elif state_name == "admin_bal_uid":
        uid2 = to_int(m.text)
        if not uid2:
            bot.reply_to(m, t("invalid_user_id", uid))
            return
        urow = db_one("SELECT id FROM users WHERE id=?", (uid2,))
        if not urow:
            bot.reply_to(m, t("user_not_found", uid))
            return
        set_state(uid, "admin_bal_uid_confirm", {"uid2": uid2})
        bot.reply_to(m, f"👤 {user_label(uid2)}\n{t('enter_amount', uid)}")
        return
    
    elif state_name == "admin_bal_uid_confirm":
        uid2 = data.get("uid2", 0)
        amount = to_float(m.text)
        clear_state(uid)
        if not uid2 or not amount:
            bot.reply_to(m, t("invalid_amount", uid))
            return
        
        set_state(uid, "admin_bal_operation", {"uid2": uid2, "amount": abs(amount)})
        kb = types.InlineKeyboardMarkup(row_width=2)
        kb.add(
            types.InlineKeyboardButton(t("balance_add", uid), callback_data="a:bal_op:add"),
            types.InlineKeyboardButton(t("balance_sub", uid), callback_data="a:bal_op:sub")
        )
        bot.reply_to(m, f"{t('enter_amount', uid)}: {fmt_stars(abs(amount))}", reply_markup=kb)
        return
    
    elif state_name == "admin_bonus_set":
        key = data.get("key", "")
        val = (m.text or "").strip()
        clear_state(uid)
        if not key or not val:
            bot.reply_to(m, "❌ Nädogry baha.")
            return
        set_setting(key, val)
        audit(uid, "bonus_set", {"key": key, "value": val})
        bot.reply_to(m, f"✅ {key} = {val}", reply_markup=admin_kb(uid))
        return
    
    elif state_name == "admin_gift_add":
        parts = (m.text or "").strip().split(maxsplit=2)
        clear_state(uid)
        if len(parts) < 3:
            bot.reply_to(m, "❌ Format: CODE LABEL COST")
            return
        code = parts[0].strip()
        label = parts[1].strip()
        cost = to_float(parts[2])
        if not cost:
            bot.reply_to(m, "❌ COST san bolmaly.")
            return
        db_exec("INSERT OR REPLACE INTO gifts(code, label, cost) VALUES(?,?,?)", (code, label, float(cost)))
        audit(uid, "gift_add", {"code": code, "label": label, "cost": cost})
        bot.reply_to(m, f"✅ Sowgat goşuldy: {label}", reply_markup=admin_kb(uid))
        return
    
    elif state_name == "admin_broadcast":
        text = m.text or ""
        if text.strip() in ["1", "2", "3"]:
            step = int(text.strip())
            if step == 1:
                if "broadcast_preview" not in data:
                    bot.reply_to(m, "❌ Ilki habary iberiň.")
                    return
                preview = data["broadcast_preview"]
                bot.reply_to(m, f"📝 <b>Preview:</b>\n\n{preview}\n\n<i>Dowam etmek üçin 2 ýazyň.</i>", parse_mode="HTML")
                return
            elif step == 2:
                if "broadcast_preview" not in data:
                    bot.reply_to(m, "❌ Ilki habary iberiň.")
                    return
                preview = data["broadcast_preview"]
                set_state(uid, "admin_broadcast_confirm", {"text": preview})
                bot.reply_to(m, f"✅ <b>Habary tassyklamak üçin 3 ýazyň.</b>\n\n{preview}", parse_mode="HTML")
                return
            elif step == 3:
                if state_name != "admin_broadcast_confirm":
                    bot.reply_to(m, "❌ Ilki 2-nji ädim.")
                    return
                broadcast_text = data.get("text", "")
                if not broadcast_text:
                    bot.reply_to(m, "❌ Habar ýok.")
                    return
                
                clear_state(uid)
                bot.reply_to(m, "⏳ Habar ugradylýar...")
                
                rows = db_all("SELECT id FROM users WHERE banned=0")
                total = len(rows)
                success = 0
                fail = 0
                for r in rows:
                    try:
                        bot.send_message(int(r["id"]), broadcast_text, parse_mode="HTML")
                        success += 1
                    except Exception:
                        fail += 1
                    time.sleep(0.05) 
                
                audit(uid, "broadcast", {"total": total, "success": success, "fail": fail})
                bot.reply_to(m, f"✅ Ugradyldy: {success}/{total} (ýalňyş: {fail})", reply_markup=admin_kb(uid))
                return
        else:
            set_state(uid, "admin_broadcast", {"broadcast_preview": text})
            bot.reply_to(m, f"✅ Habar aldy. Preview üçin 1 ýazyň.")
            return

    clear_state(uid)
    chs = required_channels()
    if chs and not check_all_memberships(uid):
        text, kb = join_gate_message(chs, uid)
        bot.send_message(m.chat.id, text, reply_markup=kb)
        return
    
    lang = get_user_language(uid)
    start_text = get_start_text(lang)
    try:
        bot.send_photo(
            m.chat.id,
            BANNER_IMAGE_URL,
            caption=start_text,
            reply_markup=main_menu_kb(uid)
        )
    except Exception:
        bot.send_message(m.chat.id, start_text, reply_markup=main_menu_kb(uid))

@bot.callback_query_handler(func=lambda c: c.data.startswith("a:bal_op:"))
def on_bal_op(c: types.CallbackQuery) -> None:
    uid = c.from_user.id
    if not is_admin(uid):
        try:
            bot.answer_callback_query(c.id, t("admin_only", uid), show_alert=True)
        except Exception:
            pass
        return
    
    op = c.data.split(":")[2] 
    state = get_state(uid)
    if not state or state.get("name") != "admin_bal_operation":
        try:
            bot.answer_callback_query(c.id, "State ýok.", show_alert=True)
        except Exception:
            pass
        return
    
    uid2 = state.get("data", {}).get("uid2", 0)
    amount = state.get("data", {}).get("amount", 0.0)
    clear_state(uid)
    
    if not uid2 or not amount:
        try:
            bot.answer_callback_query(c.id, "Nädogry maglumat.", show_alert=True)
        except Exception:
            pass
        return
    
    if op == "add":
        add_stars(uid2, amount)
        audit(uid, "balance_add", {"user_id": uid2, "amount": amount})
        try:
            bot.answer_callback_query(c.id, f"+{fmt_stars(amount)} goşuldy.", show_alert=True)
        except Exception:
            pass
    elif op == "sub":
        if get_balance(uid2) < amount:
            try:
                bot.answer_callback_query(c.id, t("insufficient_balance", uid), show_alert=True)
            except Exception:
                pass
            return
        sub_stars(uid2, amount)
        audit(uid, "balance_sub", {"user_id": uid2, "amount": amount})
        try:
            bot.answer_callback_query(c.id, f"-{fmt_stars(amount)} aýryldy.", show_alert=True)
        except Exception:
            pass
    
    try:
        safe_edit(c.message.chat.id, c.message.message_id, t("admin_panel_title", uid), reply_markup=admin_kb(uid))
    except Exception:
        pass

def main() -> None:
    print("✅ Bot işleýär...")
    init_db()
    set_commands()
    try:
        bot.infinity_polling(timeout=30, long_polling_timeout=30)
    except Exception as e:
        print(f"Polling hatasy: {e}")
        time.sleep(5)
        main()

if __name__ == "__main__":
    main()
#@X_Voldemort