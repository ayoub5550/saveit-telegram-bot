import os
import json
import time
import hashlib
import asyncio
import logging
import sqlite3
from datetime import datetime, timedelta
from urllib.parse import quote, urlparse

import aiohttp
from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup,
    InputMediaVideo, InputMediaAudio
)
from telegram.ext import (
    Application, CommandHandler, MessageHandler, 
    CallbackQueryHandler, filters, ContextTypes
)
from telegram.constants import ParseMode, ChatAction

# ═══════════════════════════════════════════
# Configuration
# ═══════════════════════════════════════════
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_CHAT_ID = int(os.getenv("ADMIN_CHAT_ID", "0"))
CPA_LOCKER_URL = os.getenv("CPA_LOCKER_URL", "https://filestrue.com/script_include.php?id=1896917")
CPA_REDIRECT_URL = os.getenv("CPA_REDIRECT_URL", "https://filestrue.com/1896917")
FORCE_CHANNELS = os.getenv("FORCE_CHANNELS", "").split(",") if os.getenv("FORCE_CHANNELS") else []
FREE_DAILY_LIMIT = int(os.getenv("FREE_DAILY_LIMIT", "3"))
REFERRAL_BONUS = int(os.getenv("REFERRAL_BONUS", "2"))
PORT = int(os.getenv("PORT", "8080"))
WEBHOOK_URL = os.getenv("WEBHOOK_URL", "")
COBALT_API = "https://api.cobalt.tools"

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("saveit")

# ═══════════════════════════════════════════
# i18n — Trilingual
# ═══════════════════════════════════════════
TEXTS = {
    "ar": {
        "welcome": (
            "🎬 *مرحباً بك في SaveIt Bot!*\n\n"
            "أرسل رابط فيديو من أي منصة وسأحمّله لك:\n"
            "• YouTube • TikTok • Instagram\n"
            "• Twitter/X • Facebook • Reddit\n"
            "• Snapchat • Pinterest • وأكثر!\n\n"
            "🎵 أرسل `/mp3 [رابط]` لتحويل لـ MP3\n"
            "🌍 غيّر اللغة: /lang\n"
            "👥 ادعُ أصدقاء واحصل على تحميلات إضافية: /refer"
        ),
        "choose_lang": "🌍 اختر لغتك:",
        "lang_set": "✅ تم تغيير اللغة إلى العربية",
        "downloading": "⏳ جاري التحميل... انتظر قليلاً",
        "limit_reached": (
            "⚠️ *وصلت للحد اليومي المجاني ({limit} تحميلات)*\n\n"
            "🔓 *للحصول على تحميلات إضافية:*"
        ),
        "unlock_cpa": "🎁 أكمل عرض مجاني (فوري)",
        "unlock_refer": "👥 ادعُ {n} أصدقاء (+{bonus} تحميلات)",
        "unlock_subscribe": "📢 اشترك في القناة",
        "must_subscribe": "⚠️ يجب الاشتراك في القناة أولاً للاستخدام:",
        "subscribe_done": "✅ تحققت!",
        "not_subscribed": "❌ لم تشترك بعد. اشترك ثم اضغط تحقق.",
        "check_sub": "✅ تحققت من الاشتراك",
        "send_link": "📎 أرسل رابط فيديو لتحميله",
        "invalid_link": "❌ هذا الرابط غير مدعوم. أرسل رابط من YouTube, TikTok, Instagram, Twitter, Facebook...",
        "download_fail": "❌ فشل التحميل. جرب رابط آخر أو حاول لاحقاً.",
        "stats": (
            "📊 *إحصائياتك:*\n"
            "• التحميلات اليوم: {today}/{limit}\n"
            "• إجمالي التحميلات: {total}\n"
            "• الإحالات: {refs}\n"
            "• التحميلات الإضافية: {bonus}"
        ),
        "refer_msg": (
            "👥 *ادعُ أصدقاءك واربح!*\n\n"
            "رابط الدعوة الخاص بك:\n"
            "`{link}`\n\n"
            "• كل {n} أصدقاء = +{bonus} تحميلات إضافية\n"
            "• الإحالات الحالية: {refs}"
        ),
        "new_referral": "🎉 صديق جديد انضم عبر رابطك! +{bonus} تحميلات",
        "help": (
            "❓ *كيف تستخدم SaveIt Bot:*\n\n"
            "1️⃣ أرسل رابط فيديو من أي منصة\n"
            "2️⃣ البوت يحمّل الفيديو ويرسله لك\n"
            "3️⃣ للصوت فقط: `/mp3 [رابط]`\n\n"
            "📊 /stats — إحصائياتك\n"
            "👥 /refer — ادعُ أصدقاء\n"
            "🌍 /lang — تغيير اللغة"
        ),
        "video_sent": "✅ تم! {title}",
        "audio_sent": "🎵 تم! {title}",
        "processing": "🔄 جاري المعالجة...",
    },
    "en": {
        "welcome": (
            "🎬 *Welcome to SaveIt Bot!*\n\n"
            "Send me a video link from any platform:\n"
            "• YouTube • TikTok • Instagram\n"
            "• Twitter/X • Facebook • Reddit\n"
            "• Snapchat • Pinterest • and more!\n\n"
            "🎵 Send `/mp3 [link]` for audio only\n"
            "🌍 Change language: /lang\n"
            "👥 Invite friends for bonus downloads: /refer"
        ),
        "choose_lang": "🌍 Choose your language:",
        "lang_set": "✅ Language set to English",
        "downloading": "⏳ Downloading... please wait",
        "limit_reached": (
            "⚠️ *You reached the free daily limit ({limit} downloads)*\n\n"
            "🔓 *To get more downloads:*"
        ),
        "unlock_cpa": "🎁 Complete a free offer (instant)",
        "unlock_refer": "👥 Invite {n} friends (+{bonus} downloads)",
        "unlock_subscribe": "📢 Subscribe to channel",
        "must_subscribe": "⚠️ You must subscribe to the channel first:",
        "subscribe_done": "✅ Verified!",
        "not_subscribed": "❌ You haven't subscribed yet. Subscribe then tap verify.",
        "check_sub": "✅ Verify subscription",
        "send_link": "📎 Send a video link to download",
        "invalid_link": "❌ Unsupported link. Send a link from YouTube, TikTok, Instagram, Twitter, Facebook...",
        "download_fail": "❌ Download failed. Try another link or try later.",
        "stats": (
            "📊 *Your Stats:*\n"
            "• Downloads today: {today}/{limit}\n"
            "• Total downloads: {total}\n"
            "• Referrals: {refs}\n"
            "• Bonus downloads: {bonus}"
        ),
        "refer_msg": (
            "👥 *Invite friends and earn!*\n\n"
            "Your invite link:\n"
            "`{link}`\n\n"
            "• Every {n} friends = +{bonus} bonus downloads\n"
            "• Current referrals: {refs}"
        ),
        "new_referral": "🎉 A friend joined via your link! +{bonus} downloads",
        "help": (
            "❓ *How to use SaveIt Bot:*\n\n"
            "1️⃣ Send a video link from any platform\n"
            "2️⃣ Bot downloads and sends it to you\n"
            "3️⃣ Audio only: `/mp3 [link]`\n\n"
            "📊 /stats — Your statistics\n"
            "👥 /refer — Invite friends\n"
            "🌍 /lang — Change language"
        ),
        "video_sent": "✅ Done! {title}",
        "audio_sent": "🎵 Done! {title}",
        "processing": "🔄 Processing...",
    },
    "fr": {
        "welcome": (
            "🎬 *Bienvenue sur SaveIt Bot !*\n\n"
            "Envoyez un lien vidéo de n'importe quelle plateforme :\n"
            "• YouTube • TikTok • Instagram\n"
            "• Twitter/X • Facebook • Reddit\n"
            "• Snapchat • Pinterest • et plus !\n\n"
            "🎵 Envoyez `/mp3 [lien]` pour l'audio\n"
            "🌍 Changer la langue : /lang\n"
            "👥 Invitez des amis pour des bonus : /refer"
        ),
        "choose_lang": "🌍 Choisissez votre langue :",
        "lang_set": "✅ Langue changée en français",
        "downloading": "⏳ Téléchargement en cours... patientez",
        "limit_reached": (
            "⚠️ *Limite quotidienne gratuite atteinte ({limit} téléchargements)*\n\n"
            "🔓 *Pour obtenir plus de téléchargements :*"
        ),
        "unlock_cpa": "🎁 Complétez une offre gratuite (instantané)",
        "unlock_refer": "👥 Invitez {n} amis (+{bonus} téléchargements)",
        "unlock_subscribe": "📢 Abonnez-vous à la chaîne",
        "must_subscribe": "⚠️ Vous devez d'abord vous abonner à la chaîne :",
        "subscribe_done": "✅ Vérifié !",
        "not_subscribed": "❌ Vous n'êtes pas encore abonné. Abonnez-vous puis appuyez sur vérifier.",
        "check_sub": "✅ Vérifier l'abonnement",
        "send_link": "📎 Envoyez un lien vidéo à télécharger",
        "invalid_link": "❌ Lien non supporté. Envoyez un lien YouTube, TikTok, Instagram, Twitter, Facebook...",
        "download_fail": "❌ Échec du téléchargement. Essayez un autre lien.",
        "stats": (
            "📊 *Vos statistiques :*\n"
            "• Téléchargements aujourd'hui : {today}/{limit}\n"
            "• Total : {total}\n"
            "• Parrainages : {refs}\n"
            "• Bonus : {bonus}"
        ),
        "refer_msg": (
            "👥 *Invitez des amis et gagnez !*\n\n"
            "Votre lien d'invitation :\n"
            "`{link}`\n\n"
            "• Chaque {n} amis = +{bonus} téléchargements bonus\n"
            "• Parrainages actuels : {refs}"
        ),
        "new_referral": "🎉 Un ami a rejoint via votre lien ! +{bonus} téléchargements",
        "help": (
            "❓ *Comment utiliser SaveIt Bot :*\n\n"
            "1️⃣ Envoyez un lien vidéo\n"
            "2️⃣ Le bot télécharge et vous l'envoie\n"
            "3️⃣ Audio seulement : `/mp3 [lien]`\n\n"
            "📊 /stats — Vos statistiques\n"
            "👥 /refer — Inviter des amis\n"
            "🌍 /lang — Changer la langue"
        ),
        "video_sent": "✅ Terminé ! {title}",
        "audio_sent": "🎵 Terminé ! {title}",
        "processing": "🔄 Traitement en cours...",
    },
}

SUPPORTED_DOMAINS = [
    "youtube.com", "youtu.be", "youtube-nocookie.com",
    "tiktok.com", "vm.tiktok.com",
    "instagram.com",
    "twitter.com", "x.com",
    "facebook.com", "fb.watch", "fb.com",
    "reddit.com",
    "snapchat.com",
    "pinterest.com", "pin.it",
    "vimeo.com",
    "dailymotion.com",
    "twitch.tv",
    "soundcloud.com",
    "bilibili.com",
    "tumblr.com",
    "streamable.com",
    "v.redd.it",
]

# ═══════════════════════════════════════════
# Database
# ═══════════════════════════════════════════
DB_PATH = os.getenv("DB_PATH", "/data/saveit.db")

def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            lang TEXT DEFAULT 'ar',
            referred_by INTEGER,
            bonus_downloads INTEGER DEFAULT 0,
            total_downloads INTEGER DEFAULT 0,
            created_at TEXT DEFAULT (datetime('now')),
            last_active TEXT DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS downloads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            url TEXT,
            platform TEXT,
            media_type TEXT,
            created_at TEXT DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS daily_usage (
            user_id INTEGER,
            date TEXT,
            count INTEGER DEFAULT 0,
            PRIMARY KEY (user_id, date)
        );
    """)
    conn.commit()
    conn.close()
    log.info("Database initialized")

def get_db():
    return sqlite3.connect(DB_PATH)

def get_or_create_user(user_id, username=None, first_name=None):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
    row = c.fetchone()
    if not row:
        c.execute(
            "INSERT INTO users (user_id, username, first_name) VALUES (?, ?, ?)",
            (user_id, username, first_name)
        )
        conn.commit()
    else:
        c.execute(
            "UPDATE users SET last_active=datetime('now'), username=?, first_name=? WHERE user_id=?",
            (username, first_name, user_id)
        )
        conn.commit()
    c.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
    row = c.fetchone()
    conn.close()
    return {
        "user_id": row[0], "username": row[1], "first_name": row[2],
        "lang": row[3], "referred_by": row[4], "bonus_downloads": row[5],
        "total_downloads": row[6]
    }

def set_user_lang(user_id, lang):
    conn = get_db()
    conn.execute("UPDATE users SET lang=? WHERE user_id=?", (lang, user_id))
    conn.commit()
    conn.close()

def get_today_usage(user_id):
    today = datetime.utcnow().strftime("%Y-%m-%d")
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT count FROM daily_usage WHERE user_id=? AND date=?", (user_id, today))
    row = c.fetchone()
    conn.close()
    return row[0] if row else 0

def increment_usage(user_id, url, platform):
    today = datetime.utcnow().strftime("%Y-%m-%d")
    conn = get_db()
    c = conn.cursor()
    c.execute(
        "INSERT INTO daily_usage (user_id, date, count) VALUES (?, ?, 1) "
        "ON CONFLICT(user_id, date) DO UPDATE SET count=count+1",
        (user_id, today)
    )
    c.execute(
        "UPDATE users SET total_downloads=total_downloads+1 WHERE user_id=?",
        (user_id,)
    )
    c.execute(
        "INSERT INTO downloads (user_id, url, platform, media_type) VALUES (?, ?, ?, 'video')",
        (user_id, url, platform)
    )
    conn.commit()
    conn.close()

def get_referral_count(user_id):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM users WHERE referred_by=?", (user_id,))
    count = c.fetchone()[0]
    conn.close()
    return count

def process_referral(new_user_id, referrer_id):
    conn = get_db()
    c = conn.cursor()
    c.execute("UPDATE users SET referred_by=? WHERE user_id=?", (referrer_id, new_user_id))
    # Every 3 referrals give bonus
    c.execute("SELECT COUNT(*) FROM users WHERE referred_by=?", (referrer_id,))
    total_refs = c.fetchone()[0]
    if total_refs % 3 == 0:
        c.execute(
            "UPDATE users SET bonus_downloads=bonus_downloads+? WHERE user_id=?",
            (REFERRAL_BONUS, referrer_id)
        )
    conn.commit()
    conn.close()
    return total_refs

def get_user_bonus(user_id):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT bonus_downloads FROM users WHERE user_id=?", (user_id,))
    row = c.fetchone()
    conn.close()
    return row[0] if row else 0

def use_bonus(user_id):
    conn = get_db()
    conn.execute("UPDATE users SET bonus_downloads=bonus_downloads-1 WHERE user_id=? AND bonus_downloads>0", (user_id,))
    conn.commit()
    conn.close()

def get_total_stats():
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM users")
    users = c.fetchone()[0]
    c.execute("SELECT COALESCE(SUM(total_downloads),0) FROM users")
    downloads = c.fetchone()[0]
    today = datetime.utcnow().strftime("%Y-%m-%d")
    c.execute("SELECT COUNT(DISTINCT user_id) FROM daily_usage WHERE date=?", (today,))
    active_today = c.fetchone()[0]
    conn.close()
    return users, downloads, active_today

# ═══════════════════════════════════════════
# Helpers
# ═══════════════════════════════════════════
def t(user, key, **kwargs):
    lang = user.get("lang", "ar") if isinstance(user, dict) else "ar"
    text = TEXTS.get(lang, TEXTS["ar"]).get(key, TEXTS["ar"].get(key, key))
    return text.format(**kwargs) if kwargs else text

def extract_url(text):
    import re
    urls = re.findall(r'https?://[^\s<>"]+', text)
    return urls[0] if urls else None

def detect_platform(url):
    if not url:
        return None
    domain = urlparse(url).netloc.lower().replace("www.", "")
    for d in SUPPORTED_DOMAINS:
        if d in domain:
            name = d.split(".")[0]
            if name == "youtu": name = "youtube"
            if name == "vm": name = "tiktok"
            if name == "fb": name = "facebook"
            if name == "pin": name = "pinterest"
            if name == "v": name = "reddit"
            return name
    return None

def can_download(user_id):
    today_count = get_today_usage(user_id)
    if today_count < FREE_DAILY_LIMIT:
        return True
    bonus = get_user_bonus(user_id)
    if bonus > 0:
        return True
    return False

# ═══════════════════════════════════════════
# Video Download via cobalt.tools + fallbacks
# ═══════════════════════════════════════════
async def download_video(url, audio_only=False):
    """Try multiple download methods"""
    # Method 1: cobalt.tools API
    result = await try_cobalt(url, audio_only)
    if result:
        return result
    
    # Method 2: alternative API
    result = await try_alternative_api(url, audio_only)
    if result:
        return result
    
    return None

async def try_cobalt(url, audio_only=False):
    try:
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        payload = {
            "url": url,
            "downloadMode": "audio" if audio_only else "auto",
            "filenameStyle": "pretty",
        }
        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"{COBALT_API}/", json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=30)
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    if data.get("status") == "tunnel" or data.get("status") == "redirect":
                        return {
                            "url": data.get("url"),
                            "filename": data.get("filename", "video.mp4"),
                            "title": data.get("filename", "Video"),
                        }
                    elif data.get("status") == "picker":
                        # Multiple options, pick first video
                        picker = data.get("picker", [])
                        if picker:
                            item = picker[0]
                            return {
                                "url": item.get("url"),
                                "filename": "video.mp4",
                                "title": "Video",
                            }
    except Exception as e:
        log.warning(f"Cobalt failed: {e}")
    return None

async def try_alternative_api(url, audio_only=False):
    """Fallback: use alldownloader API"""
    try:
        encoded = quote(url, safe='')
        api_url = f"https://co.wuk.sh/api/json"
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        payload = {"url": url, "isAudioOnly": audio_only}
        async with aiohttp.ClientSession() as session:
            async with session.post(api_url, json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=30)) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    if data.get("url"):
                        return {"url": data["url"], "filename": "video.mp4", "title": "Video"}
    except Exception as e:
        log.warning(f"Alternative API failed: {e}")
    return None

async def download_file_to_bytes(url):
    """Download file from URL to bytes"""
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=120)) as resp:
                if resp.status == 200:
                    data = await resp.read()
                    content_type = resp.headers.get("Content-Type", "")
                    return data, content_type
    except Exception as e:
        log.warning(f"Download file failed: {e}")
    return None, None

# ═══════════════════════════════════════════
# Channel subscription check
# ═══════════════════════════════════════════
async def check_subscriptions(user_id, context):
    if not FORCE_CHANNELS:
        return True
    for channel in FORCE_CHANNELS:
        channel = channel.strip()
        if not channel:
            continue
        try:
            member = await context.bot.get_chat_member(chat_id=channel, user_id=user_id)
            if member.status in ["left", "kicked"]:
                return False
        except Exception:
            pass
    return True

# ═══════════════════════════════════════════
# Handlers
# ═══════════════════════════════════════════
async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    user = get_or_create_user(uid, update.effective_user.username, update.effective_user.first_name)
    
    # Check referral
    if context.args and context.args[0].startswith("ref_"):
        try:
            referrer_id = int(context.args[0].replace("ref_", ""))
            if referrer_id != uid and not user.get("referred_by"):
                total = process_referral(uid, referrer_id)
                if total % 3 == 0:
                    try:
                        ref_user = get_or_create_user(referrer_id)
                        await context.bot.send_message(
                            referrer_id,
                            t(ref_user, "new_referral", bonus=REFERRAL_BONUS),
                            parse_mode=ParseMode.MARKDOWN
                        )
                    except:
                        pass
        except:
            pass
    
    # Check channel subscription
    if FORCE_CHANNELS:
        is_sub = await check_subscriptions(uid, context)
        if not is_sub:
            buttons = []
            for ch in FORCE_CHANNELS:
                ch = ch.strip()
                if ch:
                    ch_name = ch.replace("@", "")
                    buttons.append([InlineKeyboardButton(
                        t(user, "unlock_subscribe") + f" @{ch_name}",
                        url=f"https://t.me/{ch_name}"
                    )])
            buttons.append([InlineKeyboardButton(
                t(user, "check_sub"), callback_data="check_sub"
            )])
            await update.message.reply_text(
                t(user, "must_subscribe"),
                reply_markup=InlineKeyboardMarkup(buttons),
                parse_mode=ParseMode.MARKDOWN
            )
            return
    
    await update.message.reply_text(
        t(user, "welcome"),
        parse_mode=ParseMode.MARKDOWN
    )

async def lang_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = get_or_create_user(update.effective_user.id)
    buttons = [
        [
            InlineKeyboardButton("🇸🇦 العربية", callback_data="lang_ar"),
            InlineKeyboardButton("🇬🇧 English", callback_data="lang_en"),
            InlineKeyboardButton("🇫🇷 Français", callback_data="lang_fr"),
        ]
    ]
    await update.message.reply_text(
        t(user, "choose_lang"),
        reply_markup=InlineKeyboardMarkup(buttons)
    )

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = get_or_create_user(update.effective_user.id)
    await update.message.reply_text(t(user, "help"), parse_mode=ParseMode.MARKDOWN)

async def stats_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    user = get_or_create_user(uid)
    today = get_today_usage(uid)
    refs = get_referral_count(uid)
    bonus = get_user_bonus(uid)
    
    # Admin gets global stats
    text = t(user, "stats", today=today, limit=FREE_DAILY_LIMIT, total=user["total_downloads"], refs=refs, bonus=bonus)
    
    if uid == ADMIN_CHAT_ID:
        total_users, total_dl, active = get_total_stats()
        text += (
            f"\n\n📈 *Admin Panel:*\n"
            f"• Total users: {total_users}\n"
            f"• Total downloads: {total_dl}\n"
            f"• Active today: {active}"
        )
    
    await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN)

async def refer_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    user = get_or_create_user(uid)
    bot_username = (await context.bot.get_me()).username
    link = f"https://t.me/{bot_username}?start=ref_{uid}"
    refs = get_referral_count(uid)
    await update.message.reply_text(
        t(user, "refer_msg", link=link, n=3, bonus=REFERRAL_BONUS, refs=refs),
        parse_mode=ParseMode.MARKDOWN
    )

async def mp3_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    user = get_or_create_user(uid, update.effective_user.username, update.effective_user.first_name)
    
    text = update.message.text or ""
    url = extract_url(text)
    if not url:
        await update.message.reply_text(t(user, "send_link"))
        return
    
    await process_download(update, context, user, url, audio_only=True)

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return
    
    uid = update.effective_user.id
    user = get_or_create_user(uid, update.effective_user.username, update.effective_user.first_name)
    
    text = update.message.text.strip()
    url = extract_url(text)
    
    if not url:
        platform = detect_platform(text)
        if not platform:
            await update.message.reply_text(t(user, "send_link"))
            return
        url = text
    
    platform = detect_platform(url)
    if not platform:
        await update.message.reply_text(t(user, "invalid_link"))
        return
    
    await process_download(update, context, user, url, audio_only=False)

async def process_download(update, context, user, url, audio_only=False):
    uid = user["user_id"]
    
    # Check channel subscription
    if FORCE_CHANNELS:
        is_sub = await check_subscriptions(uid, context)
        if not is_sub:
            buttons = []
            for ch in FORCE_CHANNELS:
                ch = ch.strip()
                if ch:
                    ch_name = ch.replace("@", "")
                    buttons.append([InlineKeyboardButton(
                        t(user, "unlock_subscribe") + f" @{ch_name}",
                        url=f"https://t.me/{ch_name}"
                    )])
            buttons.append([InlineKeyboardButton(
                t(user, "check_sub"), callback_data="check_sub"
            )])
            await update.message.reply_text(
                t(user, "must_subscribe"),
                reply_markup=InlineKeyboardMarkup(buttons),
                parse_mode=ParseMode.MARKDOWN
            )
            return
    
    # Check daily limit
    if not can_download(uid):
        bot_username = (await context.bot.get_me()).username
        buttons = [
            [InlineKeyboardButton(
                t(user, "unlock_cpa"),
                url=CPA_REDIRECT_URL
            )],
            [InlineKeyboardButton(
                t(user, "unlock_refer", n=3, bonus=REFERRAL_BONUS),
                url=f"https://t.me/{bot_username}?start=ref_{uid}"
            )],
        ]
        if FORCE_CHANNELS:
            for ch in FORCE_CHANNELS:
                ch = ch.strip()
                if ch:
                    ch_name = ch.replace("@", "")
                    buttons.append([InlineKeyboardButton(
                        t(user, "unlock_subscribe"),
                        url=f"https://t.me/{ch_name}"
                    )])
        
        await update.message.reply_text(
            t(user, "limit_reached", limit=FREE_DAILY_LIMIT),
            reply_markup=InlineKeyboardMarkup(buttons),
            parse_mode=ParseMode.MARKDOWN
        )
        return
    
    # Use bonus if over free limit
    today_count = get_today_usage(uid)
    if today_count >= FREE_DAILY_LIMIT:
        use_bonus(uid)
    
    platform = detect_platform(url) or "unknown"
    
    # Send downloading message
    msg = await update.message.reply_text(t(user, "downloading"))
    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action=ChatAction.UPLOAD_VIDEO)
    
    try:
        result = await download_video(url, audio_only)
        
        if not result or not result.get("url"):
            await msg.edit_text(t(user, "download_fail"))
            return
        
        # Download the file
        file_data, content_type = await download_file_to_bytes(result["url"])
        
        if not file_data:
            await msg.edit_text(t(user, "download_fail"))
            return
        
        title = result.get("title", "Video")[:100]
        
        # Check file size (Telegram limit: 50MB for bots)
        if len(file_data) > 49 * 1024 * 1024:
            # Send as document for large files
            await msg.edit_text(t(user, "processing"))
            import io
            if audio_only:
                await update.message.reply_audio(
                    audio=io.BytesIO(file_data),
                    filename=result.get("filename", "audio.mp3"),
                    caption=t(user, "audio_sent", title=title),
                    parse_mode=ParseMode.MARKDOWN,
                )
            else:
                await update.message.reply_document(
                    document=io.BytesIO(file_data),
                    filename=result.get("filename", "video.mp4"),
                    caption=t(user, "video_sent", title=title),
                    parse_mode=ParseMode.MARKDOWN,
                )
        else:
            import io
            if audio_only or "audio" in (content_type or ""):
                await update.message.reply_audio(
                    audio=io.BytesIO(file_data),
                    filename=result.get("filename", "audio.mp3"),
                    caption=t(user, "audio_sent", title=title),
                    parse_mode=ParseMode.MARKDOWN,
                )
            else:
                await update.message.reply_video(
                    video=io.BytesIO(file_data),
                    filename=result.get("filename", "video.mp4"),
                    caption=t(user, "video_sent", title=title),
                    parse_mode=ParseMode.MARKDOWN,
                    supports_streaming=True,
                )
        
        # Record usage
        increment_usage(uid, url, platform)
        
        # Delete "downloading" message
        try:
            await msg.delete()
        except:
            pass
            
    except Exception as e:
        log.error(f"Download error: {e}")
        await msg.edit_text(t(user, "download_fail"))

async def callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id
    user = get_or_create_user(uid)
    data = query.data
    
    if data.startswith("lang_"):
        lang = data.replace("lang_", "")
        set_user_lang(uid, lang)
        user["lang"] = lang
        await query.edit_message_text(t(user, "lang_set"))
        # Send welcome after language change
        await context.bot.send_message(
            uid, t(user, "welcome"), parse_mode=ParseMode.MARKDOWN
        )
    
    elif data == "check_sub":
        is_sub = await check_subscriptions(uid, context)
        if is_sub:
            await query.edit_message_text(t(user, "subscribe_done"))
            await context.bot.send_message(
                uid, t(user, "welcome"), parse_mode=ParseMode.MARKDOWN
            )
        else:
            await query.answer(t(user, "not_subscribed"), show_alert=True)

# ═══════════════════════════════════════════
# Admin commands
# ═══════════════════════════════════════════
async def admin_broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid != ADMIN_CHAT_ID:
        return
    
    if not context.args:
        await update.message.reply_text("Usage: /broadcast <message>")
        return
    
    text = " ".join(context.args)
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT user_id FROM users")
    users = c.fetchall()
    conn.close()
    
    sent, failed = 0, 0
    for (user_id,) in users:
        try:
            await context.bot.send_message(user_id, text, parse_mode=ParseMode.MARKDOWN)
            sent += 1
        except:
            failed += 1
        await asyncio.sleep(0.05)  # Rate limiting
    
    await update.message.reply_text(f"✅ Broadcast done: {sent} sent, {failed} failed")

# ═══════════════════════════════════════════
# Web server for health + CPA postback
# ═══════════════════════════════════════════
from aiohttp import web

async def health_handler(request):
    users, downloads, active = get_total_stats()
    return web.json_response({
        "status": "ok",
        "bot": "SaveIt Bot",
        "users": users,
        "downloads": downloads,
        "active_today": active,
    })

async def postback_handler(request):
    """CPA postback: when user completes offer, give bonus"""
    user_id = request.query.get("user_id") or request.query.get("aff_sub")
    if user_id:
        try:
            uid = int(user_id)
            conn = get_db()
            conn.execute(
                "UPDATE users SET bonus_downloads=bonus_downloads+3 WHERE user_id=?",
                (uid,)
            )
            conn.commit()
            conn.close()
            log.info(f"CPA postback: +3 downloads for user {uid}")
            return web.Response(text="OK")
        except:
            pass
    return web.Response(text="FAIL", status=400)

async def run_webserver():
    app = web.Application()
    app.router.add_get("/", health_handler)
    app.router.add_get("/health", health_handler)
    app.router.add_get("/postback", postback_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT)
    await site.start()
    log.info(f"Web server started on port {PORT}")

# ═══════════════════════════════════════════
# Main
# ═══════════════════════════════════════════
def main():
    init_db()
    
    app = Application.builder().token(BOT_TOKEN).build()
    
    # Commands
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("lang", lang_cmd))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("stats", stats_cmd))
    app.add_handler(CommandHandler("refer", refer_cmd))
    app.add_handler(CommandHandler("mp3", mp3_cmd))
    app.add_handler(CommandHandler("broadcast", admin_broadcast))
    
    # Callbacks
    app.add_handler(CallbackQueryHandler(callback_handler))
    
    # Messages (links)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    
    log.info("🚀 SaveIt Bot starting...")
    
    if WEBHOOK_URL:
        # Webhook mode (for Fly.io)
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(run_webserver())
        app.run_webhook(
            listen="0.0.0.0",
            port=PORT + 1,
            url_path=f"/webhook/{BOT_TOKEN}",
            webhook_url=f"{WEBHOOK_URL}/webhook/{BOT_TOKEN}",
        )
    else:
        # Polling mode with web server
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        
        async def start_all():
            await run_webserver()
            await app.initialize()
            await app.start()
            await app.updater.start_polling(drop_pending_updates=True)
            log.info("✅ Bot is running with polling + web server")
            # Keep running
            while True:
                await asyncio.sleep(3600)
        
        try:
            loop.run_until_complete(start_all())
        except KeyboardInterrupt:
            log.info("Shutting down...")

if __name__ == "__main__":
    main()
