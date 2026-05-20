import os
import io
import re
import json
import time
import asyncio
import logging
import sqlite3
import tempfile
import subprocess
from datetime import datetime
from urllib.parse import quote, urlparse
from pathlib import Path

import aiohttp
from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup,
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
CPA_REDIRECT_URL = os.getenv("CPA_REDIRECT_URL", "https://filestrue.com/1896917")
FORCE_CHANNELS = [c.strip() for c in os.getenv("FORCE_CHANNELS", "").split(",") if c.strip()]
FREE_DAILY_LIMIT = int(os.getenv("FREE_DAILY_LIMIT", "3"))
REFERRAL_BONUS = int(os.getenv("REFERRAL_BONUS", "2"))
PORT = int(os.getenv("PORT", "8080"))
DOWNLOAD_DIR = "/tmp/downloads"

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("saveit")

os.makedirs(DOWNLOAD_DIR, exist_ok=True)

# ═══════════════════════════════════════════
# i18n
# ═══════════════════════════════════════════
TEXTS = {
    "ar": {
        "welcome": (
            "🎬 *مرحباً بك في تنزيل سوشيال ميديا!*\n\n"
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
        "unlock_cpa": "🎁 أكمل عرض مجاني",
        "unlock_refer": "👥 ادعُ {n} أصدقاء (+{bonus} تحميلات)",
        "must_subscribe": "⚠️ يجب الاشتراك في القناة أولاً:",
        "subscribe_done": "✅ تحققت!",
        "not_subscribed": "❌ لم تشترك بعد.",
        "check_sub": "✅ تحقق من الاشتراك",
        "send_link": "📎 أرسل رابط فيديو لتحميله",
        "invalid_link": "❌ رابط غير مدعوم. أرسل رابط من YouTube, TikTok, Instagram, Twitter, Facebook...",
        "download_fail": "❌ فشل التحميل. جرب رابط آخر أو حاول لاحقاً.",
        "file_too_big": "❌ الملف كبير جداً (أكثر من 50MB). جرب جودة أقل.",
        "stats": "📊 *إحصائياتك:*\n• اليوم: {today}/{limit}\n• الإجمالي: {total}\n• الإحالات: {refs}\n• إضافية: {bonus}",
        "refer_msg": "👥 *رابط الدعوة:*\n`{link}`\n\n• كل {n} أصدقاء = +{bonus} تحميلات\n• إحالاتك: {refs}",
        "new_referral": "🎉 صديق جديد انضم! +{bonus} تحميلات",
        "help": "❓ *الاستخدام:*\n1️⃣ أرسل رابط فيديو\n2️⃣ البوت يحمّل ويرسل\n3️⃣ `/mp3 [رابط]` للصوت\n\n📊 /stats • 👥 /refer • 🌍 /lang",
        "video_caption": "✅ {title}",
        "audio_caption": "🎵 {title}",
    },
    "en": {
        "welcome": (
            "🎬 *Welcome to Social Media Downloader!*\n\n"
            "Send a video link from any platform:\n"
            "• YouTube • TikTok • Instagram\n"
            "• Twitter/X • Facebook • Reddit\n"
            "• Snapchat • Pinterest • and more!\n\n"
            "🎵 `/mp3 [link]` for audio only\n"
            "🌍 /lang to change language\n"
            "👥 /refer for bonus downloads"
        ),
        "choose_lang": "🌍 Choose your language:",
        "lang_set": "✅ Language set to English",
        "downloading": "⏳ Downloading... please wait",
        "limit_reached": "⚠️ *Daily limit reached ({limit} downloads)*\n\n🔓 *Get more:*",
        "unlock_cpa": "🎁 Complete a free offer",
        "unlock_refer": "👥 Invite {n} friends (+{bonus} downloads)",
        "must_subscribe": "⚠️ Subscribe to the channel first:",
        "subscribe_done": "✅ Verified!",
        "not_subscribed": "❌ Not subscribed yet.",
        "check_sub": "✅ Verify",
        "send_link": "📎 Send a video link to download",
        "invalid_link": "❌ Unsupported link. Send a YouTube, TikTok, Instagram, Twitter link...",
        "download_fail": "❌ Download failed. Try another link.",
        "file_too_big": "❌ File too large (>50MB).",
        "stats": "📊 *Stats:*\n• Today: {today}/{limit}\n• Total: {total}\n• Referrals: {refs}\n• Bonus: {bonus}",
        "refer_msg": "👥 *Your invite link:*\n`{link}`\n\n• Every {n} friends = +{bonus} downloads\n• Referrals: {refs}",
        "new_referral": "🎉 New friend joined! +{bonus} downloads",
        "help": "❓ *How to use:*\n1️⃣ Send a video link\n2️⃣ Bot downloads & sends\n3️⃣ `/mp3 [link]` for audio\n\n📊 /stats • 👥 /refer • 🌍 /lang",
        "video_caption": "✅ {title}",
        "audio_caption": "🎵 {title}",
    },
    "fr": {
        "welcome": (
            "🎬 *Bienvenue sur Social Media Downloader !*\n\n"
            "Envoyez un lien vidéo :\n"
            "• YouTube • TikTok • Instagram\n"
            "• Twitter/X • Facebook • Reddit\n"
            "• Snapchat • Pinterest • et plus !\n\n"
            "🎵 `/mp3 [lien]` pour l'audio\n"
            "🌍 /lang pour changer la langue\n"
            "👥 /refer pour des bonus"
        ),
        "choose_lang": "🌍 Choisissez votre langue :",
        "lang_set": "✅ Langue : français",
        "downloading": "⏳ Téléchargement en cours...",
        "limit_reached": "⚠️ *Limite quotidienne atteinte ({limit})*\n\n🔓 *Pour plus :*",
        "unlock_cpa": "🎁 Complétez une offre gratuite",
        "unlock_refer": "👥 Invitez {n} amis (+{bonus})",
        "must_subscribe": "⚠️ Abonnez-vous d'abord :",
        "subscribe_done": "✅ Vérifié !",
        "not_subscribed": "❌ Pas encore abonné.",
        "check_sub": "✅ Vérifier",
        "send_link": "📎 Envoyez un lien vidéo",
        "invalid_link": "❌ Lien non supporté.",
        "download_fail": "❌ Échec. Essayez un autre lien.",
        "file_too_big": "❌ Fichier trop volumineux (>50MB).",
        "stats": "📊 *Stats :*\n• Aujourd'hui : {today}/{limit}\n• Total : {total}\n• Parrainages : {refs}\n• Bonus : {bonus}",
        "refer_msg": "👥 *Lien d'invitation :*\n`{link}`\n\n• {n} amis = +{bonus}\n• Parrainages : {refs}",
        "new_referral": "🎉 Nouvel ami ! +{bonus}",
        "help": "❓ *Utilisation :*\n1️⃣ Envoyez un lien\n2️⃣ Le bot télécharge\n3️⃣ `/mp3 [lien]` audio\n\n📊 /stats • 👥 /refer • 🌍 /lang",
        "video_caption": "✅ {title}",
        "audio_caption": "🎵 {title}",
    },
}

SUPPORTED_DOMAINS = {
    "youtube.com": "youtube", "youtu.be": "youtube", "youtube-nocookie.com": "youtube",
    "tiktok.com": "tiktok", "vm.tiktok.com": "tiktok",
    "instagram.com": "instagram",
    "twitter.com": "twitter", "x.com": "twitter",
    "facebook.com": "facebook", "fb.watch": "facebook", "fb.com": "facebook",
    "reddit.com": "reddit", "v.redd.it": "reddit",
    "snapchat.com": "snapchat",
    "pinterest.com": "pinterest", "pin.it": "pinterest",
    "vimeo.com": "vimeo",
    "dailymotion.com": "dailymotion",
    "twitch.tv": "twitch",
    "soundcloud.com": "soundcloud",
    "bilibili.com": "bilibili",
    "streamable.com": "streamable",
    "tumblr.com": "tumblr",
}

# Platforms where yt-dlp works well from server
YTDLP_PLATFORMS = {"youtube", "vimeo", "dailymotion", "soundcloud", "streamable", "bilibili", "tumblr", "facebook", "twitch"}

# ═══════════════════════════════════════════
# Database
# ═══════════════════════════════════════════
DB_PATH = os.getenv("DB_PATH", "/data/saveit.db")

def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY, username TEXT, first_name TEXT,
            lang TEXT DEFAULT 'ar', referred_by INTEGER,
            bonus_downloads INTEGER DEFAULT 0, total_downloads INTEGER DEFAULT 0,
            created_at TEXT DEFAULT (datetime('now')),
            last_active TEXT DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS downloads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER, url TEXT, platform TEXT, media_type TEXT,
            created_at TEXT DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS daily_usage (
            user_id INTEGER, date TEXT, count INTEGER DEFAULT 0,
            PRIMARY KEY (user_id, date)
        );
    """)
    conn.commit()
    conn.close()

def get_db():
    return sqlite3.connect(DB_PATH)

def get_or_create_user(user_id, username=None, first_name=None):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
    if not c.fetchone():
        c.execute("INSERT INTO users (user_id, username, first_name) VALUES (?, ?, ?)",
                  (user_id, username, first_name))
    else:
        c.execute("UPDATE users SET last_active=datetime('now'), username=?, first_name=? WHERE user_id=?",
                  (username, first_name, user_id))
    conn.commit()
    c.execute("SELECT user_id, username, first_name, lang, referred_by, bonus_downloads, total_downloads FROM users WHERE user_id=?", (user_id,))
    row = c.fetchone()
    conn.close()
    return {"user_id": row[0], "username": row[1], "first_name": row[2],
            "lang": row[3], "referred_by": row[4], "bonus_downloads": row[5], "total_downloads": row[6]}

def set_user_lang(user_id, lang):
    conn = get_db()
    conn.execute("UPDATE users SET lang=? WHERE user_id=?", (lang, user_id))
    conn.commit(); conn.close()

def get_today_usage(user_id):
    today = datetime.utcnow().strftime("%Y-%m-%d")
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT count FROM daily_usage WHERE user_id=? AND date=?", (user_id, today))
    row = c.fetchone(); conn.close()
    return row[0] if row else 0

def increment_usage(user_id, url, platform):
    today = datetime.utcnow().strftime("%Y-%m-%d")
    conn = get_db(); c = conn.cursor()
    c.execute("INSERT INTO daily_usage (user_id, date, count) VALUES (?, ?, 1) ON CONFLICT(user_id, date) DO UPDATE SET count=count+1", (user_id, today))
    c.execute("UPDATE users SET total_downloads=total_downloads+1 WHERE user_id=?", (user_id,))
    c.execute("INSERT INTO downloads (user_id, url, platform, media_type) VALUES (?, ?, ?, 'video')", (user_id, url, platform))
    conn.commit(); conn.close()

def get_referral_count(user_id):
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM users WHERE referred_by=?", (user_id,))
    n = c.fetchone()[0]; conn.close(); return n

def process_referral(new_user_id, referrer_id):
    conn = get_db(); c = conn.cursor()
    c.execute("UPDATE users SET referred_by=? WHERE user_id=?", (referrer_id, new_user_id))
    c.execute("SELECT COUNT(*) FROM users WHERE referred_by=?", (referrer_id,))
    total = c.fetchone()[0]
    if total % 3 == 0:
        c.execute("UPDATE users SET bonus_downloads=bonus_downloads+? WHERE user_id=?", (REFERRAL_BONUS, referrer_id))
    conn.commit(); conn.close(); return total

def get_user_bonus(user_id):
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT bonus_downloads FROM users WHERE user_id=?", (user_id,))
    row = c.fetchone(); conn.close()
    return row[0] if row else 0

def use_bonus(user_id):
    conn = get_db()
    conn.execute("UPDATE users SET bonus_downloads=bonus_downloads-1 WHERE user_id=? AND bonus_downloads>0", (user_id,))
    conn.commit(); conn.close()

def get_total_stats():
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM users"); users = c.fetchone()[0]
    c.execute("SELECT COALESCE(SUM(total_downloads),0) FROM users"); downloads = c.fetchone()[0]
    today = datetime.utcnow().strftime("%Y-%m-%d")
    c.execute("SELECT COUNT(DISTINCT user_id) FROM daily_usage WHERE date=?", (today,)); active = c.fetchone()[0]
    conn.close(); return users, downloads, active

# ═══════════════════════════════════════════
# Helpers
# ═══════════════════════════════════════════
def t(user, key, **kw):
    lang = user.get("lang", "ar") if isinstance(user, dict) else "ar"
    txt = TEXTS.get(lang, TEXTS["ar"]).get(key, TEXTS["ar"].get(key, key))
    return txt.format(**kw) if kw else txt

def extract_url(text):
    urls = re.findall(r'https?://[^\s<>"]+', text or "")
    return urls[0] if urls else None

def detect_platform(url):
    if not url: return None
    domain = urlparse(url).netloc.lower().replace("www.", "")
    for d, name in SUPPORTED_DOMAINS.items():
        if d in domain: return name
    return None

def can_download(user_id):
    return get_today_usage(user_id) < FREE_DAILY_LIMIT or get_user_bonus(user_id) > 0

# ═══════════════════════════════════════════
# Download engines
# ═══════════════════════════════════════════
async def download_media(url, platform, audio_only=False):
    """Master download function — tries best method per platform"""
    log.info(f"Downloading: {url} (platform={platform}, audio={audio_only})")
    
    # Strategy 1: yt-dlp for supported platforms
    if platform in YTDLP_PLATFORMS or platform is None:
        result = await ytdlp_download(url, audio_only)
        if result: return result

    # Strategy 2: Platform-specific APIs
    if platform == "tiktok":
        result = await tiktok_download(url)
        if result: return result
    
    if platform == "twitter":
        result = await twitter_download(url)
        if result: return result
    
    if platform == "instagram":
        result = await instagram_download(url)
        if result: return result
    
    if platform == "reddit":
        result = await reddit_download(url)
        if result: return result
    
    if platform == "pinterest":
        result = await pinterest_download(url)
        if result: return result

    # Strategy 3: Fallback — yt-dlp for anything not tried yet
    if platform not in YTDLP_PLATFORMS:
        result = await ytdlp_download(url, audio_only)
        if result: return result
    
    return None

async def ytdlp_download(url, audio_only=False):
    """Download using yt-dlp subprocess"""
    try:
        uid = f"{int(time.time())}_{os.getpid()}"
        out_template = f"{DOWNLOAD_DIR}/{uid}.%(ext)s"
        
        cmd = [
            "yt-dlp",
            "--no-playlist",
            "--no-warnings",
            "--max-filesize", "49M",
            "-o", out_template,
        ]
        
        if audio_only:
            cmd.extend(["-x", "--audio-format", "mp3", "--audio-quality", "128K"])
        else:
            cmd.extend(["-f", "best[filesize<49M]/best"])
        
        # Get title first
        title = "Video"
        try:
            info_cmd = ["yt-dlp", "--no-warnings", "--dump-json", "--no-download", url]
            info_proc = await asyncio.create_subprocess_exec(
                *info_cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
            )
            info_out, _ = await asyncio.wait_for(info_proc.communicate(), timeout=30)
            if info_out:
                info = json.loads(info_out)
                title = info.get("title", "Video")[:100]
        except:
            pass
        
        cmd.append(url)
        
        proc = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=120)
        
        if proc.returncode != 0:
            log.warning(f"yt-dlp failed: {stderr.decode()[:200]}")
            return None
        
        # Find downloaded file
        for f in Path(DOWNLOAD_DIR).glob(f"{uid}.*"):
            file_size = f.stat().st_size
            if file_size > 49 * 1024 * 1024:
                f.unlink()
                return {"error": "too_big"}
            return {
                "file_path": str(f),
                "title": title,
                "is_audio": audio_only or f.suffix in ('.mp3', '.m4a', '.ogg', '.opus'),
            }
        
        return None
    except asyncio.TimeoutError:
        log.warning("yt-dlp timeout")
        return None
    except Exception as e:
        log.warning(f"yt-dlp error: {e}")
        return None

async def tiktok_download(url):
    """Download TikTok via tikwm API"""
    try:
        async with aiohttp.ClientSession() as session:
            # Method 1: tikwm
            async with session.post(
                "https://www.tikwm.com/api/",
                data={"url": url, "hd": "1"},
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
                timeout=aiohttp.ClientTimeout(total=15)
            ) as resp:
                data = await resp.json()
                if data.get("code") == 0 and data.get("data"):
                    d = data["data"]
                    play_url = d.get("hdplay") or d.get("play")
                    if play_url:
                        file_path = await download_url_to_file(play_url)
                        if file_path:
                            return {
                                "file_path": file_path,
                                "title": (d.get("title") or "TikTok")[:100],
                                "is_audio": False,
                            }
    except Exception as e:
        log.warning(f"TikTok API error: {e}")
    
    # Fallback: yt-dlp
    return await ytdlp_download(url, False)

async def twitter_download(url):
    """Download Twitter/X via fxtwitter or yt-dlp"""
    try:
        # Extract tweet ID
        match = re.search(r'/status/(\d+)', url)
        if match:
            tweet_id = match.group(1)
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    f"https://api.fxtwitter.com/status/{tweet_id}",
                    timeout=aiohttp.ClientTimeout(total=15)
                ) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        tweet = data.get("tweet", {})
                        media = tweet.get("media", {})
                        videos = media.get("videos", [])
                        if videos:
                            video_url = videos[0].get("url")
                            if video_url:
                                file_path = await download_url_to_file(video_url)
                                if file_path:
                                    return {
                                        "file_path": file_path,
                                        "title": (tweet.get("text") or "Twitter")[:100],
                                        "is_audio": False,
                                    }
    except Exception as e:
        log.warning(f"Twitter API error: {e}")
    return await ytdlp_download(url, False)

async def instagram_download(url):
    """Download Instagram — try multiple methods"""
    # Method 1: yt-dlp (works sometimes)
    result = await ytdlp_download(url, False)
    if result: return result
    
    # Method 2: Try ddinstagram
    try:
        # Convert instagram.com to ddinstagram.com
        new_url = url.replace("instagram.com", "ddinstagram.com")
        async with aiohttp.ClientSession() as session:
            async with session.get(new_url, allow_redirects=True, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                if resp.status == 200:
                    text = await resp.text()
                    # Look for video URL in response
                    video_match = re.search(r'<meta property="og:video" content="([^"]+)"', text)
                    if video_match:
                        video_url = video_match.group(1)
                        file_path = await download_url_to_file(video_url)
                        if file_path:
                            return {"file_path": file_path, "title": "Instagram", "is_audio": False}
    except:
        pass
    return None

async def reddit_download(url):
    """Download Reddit video"""
    # Try yt-dlp first
    result = await ytdlp_download(url, False)
    if result: return result
    return None

async def pinterest_download(url):
    """Download Pinterest"""
    return await ytdlp_download(url, False)

async def download_url_to_file(url):
    """Download a URL to a temp file"""
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                url,
                headers={"User-Agent": "Mozilla/5.0"},
                timeout=aiohttp.ClientTimeout(total=120)
            ) as resp:
                if resp.status != 200:
                    return None
                
                content_type = resp.headers.get("Content-Type", "")
                if "video" in content_type:
                    ext = ".mp4"
                elif "audio" in content_type:
                    ext = ".mp3"
                else:
                    ext = ".mp4"
                
                file_path = f"{DOWNLOAD_DIR}/{int(time.time())}_{os.getpid()}{ext}"
                total = 0
                with open(file_path, "wb") as f:
                    async for chunk in resp.content.iter_chunked(8192):
                        total += len(chunk)
                        if total > 49 * 1024 * 1024:
                            f.close()
                            os.unlink(file_path)
                            return None
                        f.write(chunk)
                return file_path
    except Exception as e:
        log.warning(f"Download URL error: {e}")
        return None

# ═══════════════════════════════════════════
# Telegram Handlers
# ═══════════════════════════════════════════
async def check_subscriptions(user_id, context):
    if not FORCE_CHANNELS: return True
    for ch in FORCE_CHANNELS:
        try:
            member = await context.bot.get_chat_member(chat_id=ch, user_id=user_id)
            if member.status in ["left", "kicked"]: return False
        except: pass
    return True

def sub_keyboard(user):
    buttons = []
    for ch in FORCE_CHANNELS:
        ch_name = ch.replace("@", "")
        buttons.append([InlineKeyboardButton(f"📢 @{ch_name}", url=f"https://t.me/{ch_name}")])
    buttons.append([InlineKeyboardButton(t(user, "check_sub"), callback_data="check_sub")])
    return InlineKeyboardMarkup(buttons)

async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    user = get_or_create_user(uid, update.effective_user.username, update.effective_user.first_name)
    
    if context.args and context.args[0].startswith("ref_"):
        try:
            ref_id = int(context.args[0][4:])
            if ref_id != uid and not user.get("referred_by"):
                total = process_referral(uid, ref_id)
                if total % 3 == 0:
                    try:
                        ref_user = get_or_create_user(ref_id)
                        await context.bot.send_message(ref_id, t(ref_user, "new_referral", bonus=REFERRAL_BONUS), parse_mode=ParseMode.MARKDOWN)
                    except: pass
        except: pass
    
    if FORCE_CHANNELS and not await check_subscriptions(uid, context):
        await update.message.reply_text(t(user, "must_subscribe"), reply_markup=sub_keyboard(user), parse_mode=ParseMode.MARKDOWN)
        return
    
    await update.message.reply_text(t(user, "welcome"), parse_mode=ParseMode.MARKDOWN)

async def lang_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    buttons = [[
        InlineKeyboardButton("🇸🇦 العربية", callback_data="lang_ar"),
        InlineKeyboardButton("🇬🇧 English", callback_data="lang_en"),
        InlineKeyboardButton("🇫🇷 Français", callback_data="lang_fr"),
    ]]
    user = get_or_create_user(update.effective_user.id)
    await update.message.reply_text(t(user, "choose_lang"), reply_markup=InlineKeyboardMarkup(buttons))

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = get_or_create_user(update.effective_user.id)
    await update.message.reply_text(t(user, "help"), parse_mode=ParseMode.MARKDOWN)

async def stats_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    user = get_or_create_user(uid)
    text = t(user, "stats", today=get_today_usage(uid), limit=FREE_DAILY_LIMIT, total=user["total_downloads"], refs=get_referral_count(uid), bonus=get_user_bonus(uid))
    if uid == ADMIN_CHAT_ID:
        u, d, a = get_total_stats()
        text += f"\n\n📈 *Admin:*\n• Users: {u}\n• Downloads: {d}\n• Active today: {a}"
    await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN)

async def refer_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    user = get_or_create_user(uid)
    bot_un = (await context.bot.get_me()).username
    await update.message.reply_text(
        t(user, "refer_msg", link=f"https://t.me/{bot_un}?start=ref_{uid}", n=3, bonus=REFERRAL_BONUS, refs=get_referral_count(uid)),
        parse_mode=ParseMode.MARKDOWN)

async def mp3_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    user = get_or_create_user(uid, update.effective_user.username, update.effective_user.first_name)
    url = extract_url(update.message.text or "")
    if not url:
        await update.message.reply_text(t(user, "send_link")); return
    await process_download(update, context, user, url, audio_only=True)

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text: return
    uid = update.effective_user.id
    user = get_or_create_user(uid, update.effective_user.username, update.effective_user.first_name)
    url = extract_url(update.message.text)
    if not url:
        await update.message.reply_text(t(user, "send_link")); return
    platform = detect_platform(url)
    if not platform:
        await update.message.reply_text(t(user, "invalid_link")); return
    await process_download(update, context, user, url, audio_only=False)

async def process_download(update, context, user, url, audio_only=False):
    uid = user["user_id"]
    
    if FORCE_CHANNELS and not await check_subscriptions(uid, context):
        await update.message.reply_text(t(user, "must_subscribe"), reply_markup=sub_keyboard(user), parse_mode=ParseMode.MARKDOWN)
        return
    
    if not can_download(uid):
        bot_un = (await context.bot.get_me()).username
        buttons = [
            [InlineKeyboardButton(t(user, "unlock_cpa"), url=CPA_REDIRECT_URL)],
            [InlineKeyboardButton(t(user, "unlock_refer", n=3, bonus=REFERRAL_BONUS), url=f"https://t.me/{bot_un}?start=ref_{uid}")],
        ]
        await update.message.reply_text(t(user, "limit_reached", limit=FREE_DAILY_LIMIT), reply_markup=InlineKeyboardMarkup(buttons), parse_mode=ParseMode.MARKDOWN)
        return
    
    if get_today_usage(uid) >= FREE_DAILY_LIMIT:
        use_bonus(uid)
    
    platform = detect_platform(url) or "unknown"
    msg = await update.message.reply_text(t(user, "downloading"))
    
    try:
        await context.bot.send_chat_action(chat_id=update.effective_chat.id, action=ChatAction.UPLOAD_VIDEO if not audio_only else ChatAction.UPLOAD_VOICE)
        
        result = await download_media(url, platform, audio_only)
        
        if not result:
            await msg.edit_text(t(user, "download_fail")); return
        
        if isinstance(result, dict) and result.get("error") == "too_big":
            await msg.edit_text(t(user, "file_too_big")); return
        
        file_path = result["file_path"]
        title = result.get("title", "Video")[:100]
        is_audio = result.get("is_audio", audio_only)
        
        file_size = os.path.getsize(file_path)
        if file_size > 49 * 1024 * 1024:
            os.unlink(file_path)
            await msg.edit_text(t(user, "file_too_big")); return
        
        caption_key = "audio_caption" if is_audio else "video_caption"
        caption = t(user, caption_key, title=title)
        
        with open(file_path, "rb") as f:
            if is_audio:
                await update.message.reply_audio(audio=f, caption=caption, parse_mode=ParseMode.MARKDOWN)
            else:
                await update.message.reply_video(video=f, caption=caption, parse_mode=ParseMode.MARKDOWN, supports_streaming=True)
        
        # Cleanup
        try: os.unlink(file_path)
        except: pass
        
        increment_usage(uid, url, platform)
        
        try: await msg.delete()
        except: pass
        
    except Exception as e:
        log.error(f"Download error: {e}")
        try: await msg.edit_text(t(user, "download_fail"))
        except: pass

async def callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    uid = query.from_user.id
    user = get_or_create_user(uid)
    
    if query.data.startswith("lang_"):
        lang = query.data[5:]
        set_user_lang(uid, lang); user["lang"] = lang
        await query.edit_message_text(t(user, "lang_set"))
        await context.bot.send_message(uid, t(user, "welcome"), parse_mode=ParseMode.MARKDOWN)
    elif query.data == "check_sub":
        if await check_subscriptions(uid, context):
            await query.edit_message_text(t(user, "subscribe_done"))
            await context.bot.send_message(uid, t(user, "welcome"), parse_mode=ParseMode.MARKDOWN)
        else:
            await query.answer(t(user, "not_subscribed"), show_alert=True)

async def admin_broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_CHAT_ID: return
    if not context.args:
        await update.message.reply_text("Usage: /broadcast <message>"); return
    text = " ".join(context.args)
    conn = get_db(); c = conn.cursor()
    c.execute("SELECT user_id FROM users"); users = c.fetchall(); conn.close()
    sent = failed = 0
    for (uid,) in users:
        try: await context.bot.send_message(uid, text, parse_mode=ParseMode.MARKDOWN); sent += 1
        except: failed += 1
        await asyncio.sleep(0.05)
    await update.message.reply_text(f"✅ {sent} sent, {failed} failed")

# ═══════════════════════════════════════════
# Web server (health + CPA postback)
# ═══════════════════════════════════════════
from aiohttp import web

async def health(req):
    u, d, a = get_total_stats()
    return web.json_response({"status": "ok", "bot": "تنزيل سوشيال ميديا", "users": u, "downloads": d, "active_today": a})

async def postback(req):
    uid = req.query.get("user_id") or req.query.get("aff_sub")
    if uid:
        try:
            conn = get_db()
            conn.execute("UPDATE users SET bonus_downloads=bonus_downloads+3 WHERE user_id=?", (int(uid),))
            conn.commit(); conn.close()
            log.info(f"CPA postback: +3 for user {uid}")
            return web.Response(text="OK")
        except: pass
    return web.Response(text="FAIL", status=400)

async def run_webserver():
    app = web.Application()
    app.router.add_get("/", health)
    app.router.add_get("/health", health)
    app.router.add_get("/postback", postback)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", PORT).start()
    log.info(f"Web server on port {PORT}")

# ═══════════════════════════════════════════
# Main
# ═══════════════════════════════════════════
def main():
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("lang", lang_cmd))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("stats", stats_cmd))
    app.add_handler(CommandHandler("refer", refer_cmd))
    app.add_handler(CommandHandler("mp3", mp3_cmd))
    app.add_handler(CommandHandler("broadcast", admin_broadcast))
    app.add_handler(CallbackQueryHandler(callback_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    
    log.info("🚀 Starting...")
    
    async def start_all():
        await run_webserver()
        await app.initialize()
        await app.start()
        await app.updater.start_polling(drop_pending_updates=True)
        log.info("✅ Bot running (polling + web)")
        while True: await asyncio.sleep(3600)
    
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try: loop.run_until_complete(start_all())
    except KeyboardInterrupt: log.info("Shutdown")

if __name__ == "__main__":
    main()
