import os
import re
import gc
import sys
import json
import math
import time
import random
import asyncio
import tempfile
import subprocess
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Tuple

import requests
import gspread
from google.oauth2.service_account import Credentials
import edge_tts
from PIL import Image, ImageDraw, ImageFont, ImageFilter

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT_AVAILABLE = True
except Exception:
    PLAYWRIGHT_AVAILABLE = False

# ---------------------------------------------------------
# 1. ENVIRONMENT & LONG-VIDEO CONFIGURATION (16:9)
# ---------------------------------------------------------
GOOGLE_SERVICE_ACCOUNT_JSON = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
SPREADSHEET_ID = os.environ.get("SPREADSHEET_ID", "").strip()
TOPIC_ID = os.environ.get("TOPIC_ID", "").strip()
MAX_VIDEOS = int(os.environ.get("MAX_VIDEOS", "1") or "1")
VOICE_NAME = os.environ.get("VOICE_NAME", "bn-BD-NabanitaNeural").strip()
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()

GITHUB_TOKEN = (os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or "").strip()
GITHUB_REPOSITORY = (os.environ.get("GITHUB_REPOSITORY") or os.environ.get("GH_REPO") or "").strip()
GITHUB_RUN_NUMBER = os.environ.get("GITHUB_RUN_NUMBER", "1").strip()

BRAND_NAME = "হোম বিডি ইনফো"
BRAND_NAME_EN = "HomeBDinfo"

BGM_FILE = "bgm.mp3"
LOGO_FILE = "logo.png"

# Raw topic-matched footage reserved for the opening hook (set per video in main()).
HOOK_FOOTAGE_CLIP = ""

BGM_VOICE_VOLUME = 0.40
BGM_OUTRO_VOLUME = 0.52

VIDEO_WIDTH = 1920
VIDEO_HEIGHT = 1080
FPS = 30
HOOK_DURATION = 5.0
COVER_DURATION = 0.5
OUTRO_DURATION = 5.0

OUTPUT_DIR = "output"
WORK_DIR_ROOT = "work_long_video"
os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(WORK_DIR_ROOT, exist_ok=True)

BENGALI_FONT_PATHS = [
    "/usr/share/fonts/truetype/noto/NotoSansBengali-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansBengali-SemiBold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansBengali-Regular.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansBengali-Bold.ttf",
]
LATIN_FONT_PATHS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]


def find_font(paths: List[str], size: int) -> ImageFont.FreeTypeFont:
    for p in paths:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    for root, _, files in os.walk("/usr/share/fonts"):
        for f in files:
            if "Bengali" in f and f.endswith((".ttf", ".otf")):
                try:
                    return ImageFont.truetype(os.path.join(root, f), size)
                except Exception:
                    pass
    return ImageFont.load_default()


# ---------------------------------------------------------
# 2. TELEGRAM STREAMING PLAYER & GITHUB RELEASE HELPERS
# ---------------------------------------------------------
def tg_escape(text: str) -> str:
    return (
        str(text or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def send_telegram_message(text: str, reply_markup: dict = None, disable_preview: bool = False):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return None
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
        payload = {
            "chat_id": TELEGRAM_CHAT_ID,
            "text": text[:4000],
            "parse_mode": "HTML",
            "disable_web_page_preview": disable_preview,
        }
        if reply_markup:
            payload["reply_markup"] = reply_markup
        res = requests.post(url, json=payload, timeout=25)
        if res.ok:
            return res.json()
        print(f"Telegram sendMessage warning ({res.status_code}): {res.text[:400]}")
    except Exception as exc:
        print(f"Telegram sendMessage error: {exc}")
    return None


def upload_release_asset(mp4_path: str, thumb_path: str, topic_id: str) -> dict:
    file_name = os.path.basename(mp4_path)
    tag_name = f"long-{topic_id}-r{GITHUB_RUN_NUMBER}-{int(time.time())}"
    release_title = f"{BRAND_NAME_EN} Long Video: {topic_id} (Run #{GITHUB_RUN_NUMBER})"

    if not GITHUB_TOKEN or not GITHUB_REPOSITORY:
        return {
            "tag": tag_name,
            "release_id": "",
            "release_url": "",
            "asset_url": "",
        }

    headers = {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    create_url = f"https://api.github.com/repos/{GITHUB_REPOSITORY}/releases"
    payload = {
        "tag_name": tag_name,
        "name": release_title,
        "body": f"Automated 16:9 long video release for Topic ID {topic_id} • {BRAND_NAME_EN}.",
        "draft": False,
        "prerelease": False,
    }

    try:
        r = requests.post(create_url, headers=headers, json=payload, timeout=30)
        if r.status_code not in (200, 201):
            print(f"GitHub release create warning ({r.status_code}): {r.text[:400]}")
            return {"tag": tag_name, "release_id": "", "release_url": "", "asset_url": ""}

        rel_data = r.json()
        release_id = str(rel_data.get("id", ""))
        release_url = str(rel_data.get("html_url", ""))
        upload_url = str(rel_data.get("upload_url", "")).split("{")[0]

        with open(mp4_path, "rb") as f:
            up_res = requests.post(
                f"{upload_url}?name={requests.utils.quote(file_name)}",
                headers={"Authorization": f"Bearer {GITHUB_TOKEN}", "Content-Type": "video/mp4"},
                data=f,
                timeout=300,
            )

        asset_url = f"https://github.com/{GITHUB_REPOSITORY}/releases/download/{tag_name}/{file_name}"
        if up_res.status_code in (200, 201):
            asset_url = str(up_res.json().get("browser_download_url") or asset_url)
        else:
            print(f"GitHub asset upload warning ({up_res.status_code}): {up_res.text[:400]}")

        if thumb_path and os.path.exists(thumb_path):
            thumb_name = os.path.basename(thumb_path)
            with open(thumb_path, "rb") as tf:
                requests.post(
                    f"{upload_url}?name={requests.utils.quote(thumb_name)}",
                    headers={"Authorization": f"Bearer {GITHUB_TOKEN}", "Content-Type": "image/jpeg"},
                    data=tf,
                    timeout=90,
                )

        return {
            "tag": tag_name,
            "release_id": release_id,
            "release_url": release_url,
            "asset_url": asset_url,
        }
    except Exception as exc:
        print(f"Release upload exception: {exc}")
        return {"tag": tag_name, "release_id": "", "release_url": "", "asset_url": ""}


def _compress_for_telegram_streaming(src_mp4: str, dst_mp4: str, max_mb: float = 48.0):
    try:
        subprocess.run(
            [
                "ffmpeg", "-y", "-threads", "2", "-i", src_mp4,
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "26",
                "-b:v", "1400k", "-maxrate", "1700k", "-bufsize", "2800k",
                "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2",
                dst_mp4,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if os.path.exists(dst_mp4) and (os.path.getsize(dst_mp4) / (1024 * 1024)) <= max_mb:
            return dst_mp4
    except Exception as exc:
        print(f"Telegram stream compression warning: {exc}")
    return src_mp4


def send_four_button_approval(
    topic_id: str,
    title: str,
    mp4_path: str,
    thumb_path: str,
    release_info: dict,
    duration_sec: float,
    work_dir: str = "",
):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return

    size_mb = os.path.getsize(mp4_path) / (1024 * 1024) if os.path.exists(mp4_path) else 0.0
    mins = int(duration_sec // 60)
    secs = int(duration_sec % 60)

    asset_url = release_info.get("asset_url", "")
    release_url = release_info.get("release_url", "")

    caption_lines = [
        f"🎬 <b>নতুন ১৬:৯ লং ভিডিও তৈরি হয়েছে • {tg_escape(BRAND_NAME_EN)}</b>",
        "",
        f"📌 <b>Topic ID:</b> <code>{tg_escape(topic_id)}</code>",
        f"📝 <b>Title:</b> {tg_escape(title)}",
        f"⏱ <b>Duration:</b> {mins}m {secs}s | <b>Size:</b> {size_mb:.1f} MB",
    ]
    if asset_url:
        caption_lines.append(f"📦 <b>GitHub MP4:</b> <a href='{tg_escape(asset_url)}'>Download / Direct File</a>")
    if release_url:
        caption_lines.append(f"🏷 <b>Release:</b> <a href='{tg_escape(release_url)}'>Open GitHub Release</a>")
    caption_lines.append("")
    caption_lines.append("▶️ ডাউনলোড ছাড়াই টেলিগ্রাম প্লেয়ারে ভিডিওটি প্লে করে দেখুন। প্রয়োজনে Edit Script চাপুন, অথবা নিচের অনুমোদন বাটন ব্যবহার করুন:")
    caption = "\n".join(caption_lines)

    markup = {
        "inline_keyboard": [
            [
                {"text": "✅ এখনই পাবলিশ", "callback_data": f"LONG_APPROVE_{topic_id}"},
                {"text": "⏰ সিডিউল পাবলিশ", "callback_data": f"LONG_SCHEDULE_{topic_id}"},
            ],
            [
                {"text": "🔄 রিজেনারেট", "callback_data": f"LONG_REGEN_{topic_id}"},
                {"text": "❌ বাতিল (ডিলিট)", "callback_data": f"LONG_REJECT_{topic_id}"},
            ],
            [
                {"text": "✏️ Edit Script", "callback_data": f"LONG_EDIT_{topic_id}"},
            ],
        ]
    }

    send_video_url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendVideo"
    stream_candidate = mp4_path

    if os.path.exists(mp4_path) and size_mb > 49.0 and work_dir:
        compact_mp4 = os.path.join(work_dir, f"tg_stream_{topic_id}.mp4")
        stream_candidate = _compress_for_telegram_streaming(mp4_path, compact_mp4, max_mb=48.5)

    stream_size_mb = os.path.getsize(stream_candidate) / (1024 * 1024) if os.path.exists(stream_candidate) else 999.0

    if os.path.exists(stream_candidate) and stream_size_mb <= 49.5:
        files = {"video": open(stream_candidate, "rb")}
        if thumb_path and os.path.exists(thumb_path):
            files["thumbnail"] = open(thumb_path, "rb")
        try:
            res = requests.post(
                send_video_url,
                data={
                    "chat_id": TELEGRAM_CHAT_ID,
                    "caption": caption[:1024],
                    "parse_mode": "HTML",
                    "width": str(VIDEO_WIDTH),
                    "height": str(VIDEO_HEIGHT),
                    "duration": str(int(round(duration_sec))),
                    "supports_streaming": "true",
                    "reply_markup": json.dumps(markup),
                },
                files=files,
                timeout=300,
            )
            if res.ok and res.json().get("ok"):
                print("✅ Sent streaming video player directly to Telegram.")
                return
            print(f"Telegram sendVideo file warning ({res.status_code}): {res.text[:400]}")
        except Exception as exc:
            print(f"Telegram sendVideo file upload error: {exc}")
        finally:
            for f_obj in files.values():
                try:
                    f_obj.close()
                except Exception:
                    pass

    if asset_url:
        try:
            res = requests.post(
                send_video_url,
                json={
                    "chat_id": TELEGRAM_CHAT_ID,
                    "video": asset_url,
                    "caption": caption[:1024],
                    "parse_mode": "HTML",
                    "width": VIDEO_WIDTH,
                    "height": VIDEO_HEIGHT,
                    "duration": int(round(duration_sec)),
                    "supports_streaming": True,
                    "reply_markup": markup,
                },
                timeout=120,
            )
            if res.ok and res.json().get("ok"):
                print("✅ Sent streaming video via GitHub release URL to Telegram.")
                return
            print(f"Telegram sendVideo URL warning ({res.status_code}): {res.text[:400]}")
        except Exception as exc:
            print(f"Telegram sendVideo URL error: {exc}")

    if thumb_path and os.path.exists(thumb_path):
        try:
            with open(thumb_path, "rb") as ph:
                p_res = requests.post(
                    f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendPhoto",
                    data={
                        "chat_id": TELEGRAM_CHAT_ID,
                        "caption": caption[:1024],
                        "parse_mode": "HTML",
                        "reply_markup": json.dumps(markup),
                    },
                    files={"photo": ph},
                    timeout=90,
                )
                if p_res.ok and p_res.json().get("ok"):
                    print("✅ Sent preview photo + 4 approval buttons to Telegram.")
                    return
        except Exception as exc:
            print(f"Telegram sendPhoto fallback error: {exc}")

    send_telegram_message(caption, reply_markup=markup, disable_preview=False)


# ---------------------------------------------------------
# 3. GOOGLE SHEETS HELPERS
# ---------------------------------------------------------
def get_google_sheet():
    if not GOOGLE_SERVICE_ACCOUNT_JSON or not SPREADSHEET_ID:
        raise RuntimeError("GOOGLE_SERVICE_ACCOUNT_JSON এবং SPREADSHEET_ID সেট করা নেই।")

    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive",
    ]
    creds_dict = json.loads(GOOGLE_SERVICE_ACCOUNT_JSON)
    creds = Credentials.from_service_account_info(creds_dict, scopes=scopes)
    client = gspread.authorize(creds)
    return client.open_by_key(SPREADSHEET_ID)


def get_or_create_worksheet(spreadsheet, title: str, headers: list):
    try:
        ws = spreadsheet.worksheet(title)
    except gspread.WorksheetNotFound:
        ws = spreadsheet.add_worksheet(title=title, rows=200, cols=max(len(headers), 12))
        ws.append_row(headers)
        return ws

    existing_top = ws.row_values(1)
    if not existing_top:
        ws.append_row(headers)
    elif len(existing_top) < len(headers):
        for idx in range(len(existing_top), len(headers)):
            ws.update_cell(1, idx + 1, headers[idx])
    return ws


def col_index_map(headers: list) -> dict:
    return {str(h).strip(): i for i, h in enumerate(headers)}


# ---------------------------------------------------------
# 4. VOICEOVER, SCRIPT CLEANING & NATURAL PROSODY ENGINE
# ---------------------------------------------------------
META_HEADING_PREFIX_RE = re.compile(
    r"^(?:ভিডিও\s*স্ক্রিপ্ট|স্ক্রিপ্ট|হুক|ইন্ট্রো|ইনট্রোডাকশন|ভূমিকা|মূল\s*আলোচনা|মূল\s*বিষয়|উপসংহার|শেষ\s*কথা|সিটিএ|নোট|টিপস|"
    r"video\s*script|script|hook|intro|introduction|main\s*discussion|body|conclusion|outro|cta|note)\s*[:\-–—]+\s*",
    flags=re.IGNORECASE,
)

META_HEADING_STANDALONE_RE = re.compile(
    r"^(?:ভিডিও\s*স্ক্রিপ্ট|স্ক্রিপ্ট|হুক|ইন্ট্রো|ইনট্রোডাকশন|ভূমিকা|মূল\s*আলোচনা|মূল\s*বিষয়|উপসংহার|শেষ\s*কথা|সিটিএ|"
    r"video\s*script|script|hook|intro|introduction|main\s*discussion|body|conclusion|outro|cta)\s*[:\-–—]*\s*$",
    flags=re.IGNORECASE,
)

SALAM_FIX_PATTERNS = [
    (
        re.compile(
            r"\bআসসালামু\s*(?:ওয়া\s*)?আলাইকুম(?:ু|ওয়া\s*রাহমাতুল্লাহু(?:\s*ওয়া\s*বারাকাতুহু)?|রাহমাতুল্লাহু)?\b",
            flags=re.IGNORECASE,
        ),
        "আসসালামু আলাইকুম",
    ),
    (
        re.compile(
            r"\bআসসালামুয়ালাইকুম(?:ু|ওয়া\s*রাহমাতুল্লাহু(?:\s*ওয়া\s*বারাকাতুহু)?)?\b",
            flags=re.IGNORECASE,
        ),
        "আসসালামু আলাইকুম",
    ),
    (
        re.compile(
            r"\bআসসালামুআলাইকুম(?:ু|ওয়া\s*রাহমাতুল্লাহু(?:\s*ওয়া\s*বারাকাতুহু)?)?\b",
            flags=re.IGNORECASE,
        ),
        "আসসালামু আলাইকুম",
    ),
    (
        re.compile(
            r"\bআসসালামু\s*আলাইকুম\s+ও\s+রাহমাতুল্লাহু\s+ওয়া\s+বারাকাতুহু\b",
            flags=re.IGNORECASE,
        ),
        "আসসালামু আলাইকুম",
    ),
]


def normalize_salam_and_headings(text: str) -> str:
    t = str(text or "")
    for pat, repl in SALAM_FIX_PATTERNS:
        t = pat.sub(repl, t)

    cleaned_lines = []
    for raw_line in t.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        stripped_prefix = re.sub(r"^(?:[\*\-•▸►]+|\d+[\.\)\:])\s*", "", line).strip()
        if META_HEADING_STANDALONE_RE.match(stripped_prefix):
            continue
        stripped_prefix = META_HEADING_PREFIX_RE.sub("", stripped_prefix).strip()
        stripped_prefix = re.sub(
            r"(?:(?<=^)|(?<=[।!?\.:\s]))(?:ভিডিও\s*স্ক্রিপ্ট|হুক|ইন্ট্রো|ভূমিকা|মূল\s*আলোচনা|উপসংহার|video\s*script|hook|intro|introduction|main\s*discussion|conclusion|outro)\s*[:\-–—]\s*",
            "",
            stripped_prefix,
            flags=re.IGNORECASE,
        ).strip()
        if stripped_prefix:
            cleaned_lines.append(stripped_prefix)

    joined = " ".join(cleaned_lines)
    for pat, repl in SALAM_FIX_PATTERNS:
        joined = pat.sub(repl, joined)
    return re.sub(r"\s+", " ", joined).strip()


def _spell_domain_for_tts(domain_str: str) -> str:
    parts = [p.strip() for p in domain_str.strip().split(".") if p.strip()]
    if not parts:
        return BRAND_NAME
    spoken = []
    for part in parts:
        low = part.lower()
        if low in ("www", "http", "https"):
            continue
        elif low == "gov":
            spoken.append("গভ")
        elif low == "bd":
            spoken.append("বিডি")
        elif low == "com":
            spoken.append("কম")
        elif low == "org":
            spoken.append("ওআরজি")
        elif re.fullmatch(r"[a-z]{1,4}", low):
            spoken.append(" ".join(list(low)))
        else:
            spoken.append(part)
    return " ডট ".join(spoken) if spoken else BRAND_NAME


def strip_visual_stage_directions(text: str) -> str:
    t = str(text or "").strip()
    # Keep spoken explanations in parentheses (for example, এনআইডি (জাতীয় পরিচয়পত্র)).
    # Remove square/curly production notes and a small set of explicit performance cues only.
    t = re.sub(r"\[[^\]]*\]|\{[^\}]*\}", " ", t)
    t = re.sub(
        r"\((?:বিরতি|দীর্ঘ বিরতি|হাসি|হেসে|কণ্ঠস্বর নিচু|কণ্ঠস্বর উঁচু|পজ)\)",
        " ", t, flags=re.IGNORECASE,
    )
    cleaned_lines = []
    for ln in t.splitlines():
        s = ln.strip()
        if not s:
            continue
        if re.match(
            r"^(?:দৃশ্য|সিন|ভিডিও\s*দৃশ্য|ক্যামেরা|শট|ভিজ্যুয়াল|গ্রাফিক|ব্যাকগ্রাউন্ড|scene|shot|visual|b-?roll|cut\s*to)\s*[:\-–—]?",
            s,
            flags=re.IGNORECASE,
        ):
            after = re.sub(
                r"^(?:দৃশ্য|সিন|ভিডিও\s*দৃশ্য|ক্যামেরা|শট|ভিজ্যুয়াল|গ্রাফিক|ব্যাকগ্রাউন্ড|scene|shot|visual|b-?roll|cut\s*to)\s*[:\-–—]?\s*\d*\s*[:\-–—]?\s*",
                "",
                s,
                flags=re.IGNORECASE,
            ).strip()
            if not after or len(after.split()) <= 6:
                continue
            s = after
        cleaned_lines.append(s)

    normalized = normalize_salam_and_headings("\n".join(cleaned_lines))
    return normalized.strip()


def clean_voiceover_script(text: str) -> str:
    t = strip_visual_stage_directions(text)
    t = re.sub(r"হোন\s*বিডি\s*ইনফো(?:\s*ডট\s*কম)?", BRAND_NAME, t, flags=re.IGNORECASE)
    t = re.sub(r"সঠিক\s*জ্ঞানী", "সঠিক জ্ঞান", t)
    t = re.sub(r"```[\s\S]*?```", " ", t)
    t = re.sub(
        r"(?:হোম\s*বিডি\s*ইনফো\s*(?:ডট\s*কম)?|HomeBDinfo|HomeBDInfo)\s*\(?homebdinfo\.com\)?",
        BRAND_NAME,
        t,
        flags=re.IGNORECASE,
    )
    t = re.sub(r"https?://(?:www\.)?homebdinfo\.com\S*", BRAND_NAME, t, flags=re.IGNORECASE)
    t = re.sub(r"(?:www\.)?homebdinfo\.com", BRAND_NAME, t, flags=re.IGNORECASE)

    # Spell common service acronyms in Bengali so the bn-BD voice does not guess them.
    # Longer forms are handled first to avoid partial replacements.
    spoken_terms = {
        r"\be\s*[-–]?\s*TIN\b": "ই টিন",
        r"\bDBID\b": "ডি বি আই ডি",
        r"\bNID\b": "এন আই ডি",
        r"\bOTP\b": "ও টি পি",
        r"\bSMS\b": "এস এম এস",
        r"\bPDF\b": "পি ডি এফ",
        r"\bURL\b": "ইউ আর এল",
        r"\bBRTA\b": "বি আর টি এ",
        r"\bBRTC\b": "বি আর টি সি",
        r"\bNBR\b": "এন বি আর",
        r"\bG2P\b": "জি টু পি",
        r"\bG2C\b": "জি টু সি",
        r"\bG2B\b": "জি টু বি",
    }
    for pattern, spoken in spoken_terms.items():
        t = re.sub(pattern, spoken, t, flags=re.IGNORECASE)

    t = re.sub(
        r"https?://[A-Za-z0-9\-._~:/?#\[\]@!$&'()*+,;=]+",
        lambda m: _spell_domain_for_tts(re.sub(r"^https?://", "", m.group(0)).split("/")[0]),
        t,
    )
    t = re.sub(
        r"\b(?:[a-z0-9-]+\.)+(?:gov\.bd|com\.bd|org\.bd|edu\.bd|bd|com|org|net|info)\b",
        lambda m: _spell_domain_for_tts(m.group(0)),
        t,
        flags=re.IGNORECASE,
    )
    t = re.sub(r"[🌀-🫿☀-➿\uFE0E\uFE0F\u200D*_~`#|\^=+<>/]", " ", t)
    t = re.sub(r"\s*[—–-]\s*", ", ", t)
    t = normalize_salam_and_headings(t)
    t = re.sub(r"\s+", " ", t).strip()
    return t or f"{BRAND_NAME} এর বিশেষ আলোচনায় আপনাকে স্বাগতম।"


def split_clauses_for_tts(script: str) -> List[Dict]:
    raw_sentences = [p.strip() for p in re.split(r"(?<=[।!?\.])\s+", script) if p.strip()]
    if not raw_sentences:
        raw_sentences = [script]

    clauses = []
    total_s = len(raw_sentences)
    for s_idx, sent in enumerate(raw_sentences):
        if len(sent) > 210:
            sub_parts = [sp.strip() for sp in re.split(r"(?<=[,;:])\s+", sent) if sp.strip()]
        else:
            sub_parts = [sent]

        if not sub_parts:
            sub_parts = [sent]

        merged = []
        for sp in sub_parts:
            if not merged:
                merged.append(sp)
            elif len(merged[-1]) + len(sp) + 1 <= 210 and (len(sp) < 52 or len(merged[-1]) < 52):
                merged[-1] = f"{merged[-1]} {sp}".strip()
            else:
                merged.append(sp)

        for c_idx, clause_txt in enumerate(merged):
            clauses.append(
                {
                    "text": clause_txt,
                    "sent_idx": s_idx,
                    "total_sents": total_s,
                    "is_hook": (s_idx == 0 and c_idx == 0),
                    "is_sentence_end": (c_idx == len(merged) - 1),
                }
            )
    return clauses


def _has_important_number_or_date(text: str) -> bool:
    if re.search(r"(?:\d+|[০-৯]+)", text):
        return True
    date_or_time_words = [
        "তারিখ", "সাল", "মাস", "দিন", "বছর", "সময়সীমা", "শেষ তারিখ", "আগামী",
        "জানুয়ারি", "ফেব্রুয়ারি", "মার্চ", "এপ্রিল", "মে", "জুন", "জুলাই",
        "আগস্ট", "সেপ্টেম্বর", "অক্টোবর", "নভেম্বর", "ডিসেম্বর",
        "টাকা", "শতাংশ", "ধাপ", "কার্যদিবস", "ঘণ্টা", "মিনিট",
    ]
    return any(w in text for w in date_or_time_words)


def get_natural_human_prosody(clause_info: Dict) -> Tuple[str, str, float]:
    txt = clause_info["text"]
    s_idx = clause_info["sent_idx"]
    total_s = clause_info["total_sents"]
    is_end = clause_info["is_sentence_end"]
    has_num_date = _has_important_number_or_date(txt)

    pause = 0.30 if is_end else 0.12
    if has_num_date:
        pause += 0.14 if is_end else 0.08

    if s_idx == 0 and not is_end:
        return "+0%", "+0Hz", max(0.14, pause)
    if "?" in txt or any(w in txt for w in ["কীভাবে", "কেন", "কী", "কত", "কখন"]):
        return "+0%", "+1Hz", pause + 0.04
    if s_idx >= max(1, total_s - 1) and is_end:
        return "-1%", "-1Hz", max(0.38, pause + 0.04)

    if has_num_date:
        return "-1%", "+0Hz", min(0.55, pause)

    if is_end:
        return "+0%", "+0Hz", pause
    return "+0%", "+0Hz", 0.11


async def _synthesize_phrase(text: str, out_path: str, rate: str, pitch: str, voice: str = VOICE_NAME):
    last_error = None
    for attempt in range(1, 4):
        try:
            if os.path.exists(out_path):
                os.remove(out_path)
            comm = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
            await comm.save(out_path)
            if os.path.exists(out_path) and os.path.getsize(out_path) > 100:
                return
            raise RuntimeError("TTS returned an empty or incomplete audio segment")
        except Exception as exc:
            last_error = exc
            if attempt < 3:
                await asyncio.sleep(1.5 * attempt)
    raise RuntimeError(f"TTS failed after 3 attempts: {last_error}")


def split_kinetic_chunks(sentence: str, max_chars: int = 54) -> List[str]:
    words = sentence.split()
    chunks, cur, cur_len = [], [], 0
    for w in words:
        if cur and cur_len + len(w) + 1 > max_chars:
            chunks.append(" ".join(cur))
            cur = [w]
            cur_len = len(w)
        else:
            cur.append(w)
            cur_len += len(w) + (1 if cur_len > 0 else 0)
    if cur:
        chunks.append(" ".join(cur))
    if len(chunks) >= 2 and len(chunks[-1]) <= 6:
        chunks[-2] = f"{chunks[-2]} {chunks[-1]}".strip()
        chunks.pop()
    return chunks


def _ensure_valid_pcm_wav(src_wav: str, dst_wav: str, min_dur: float = 0.15):
    try:
        subprocess.run(
            [
                "ffmpeg", "-y", "-threads", "2", "-i", src_wav,
                "-af", f"apad=pad_dur={min_dur:.2f}",
                "-acodec", "pcm_s16le", "-ar", "44100", "-ac", "2", dst_wav,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        subprocess.run(
            [
                "ffmpeg", "-y", "-threads", "2",
                "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
                "-t", f"{min_dur:.2f}",
                "-acodec", "pcm_s16le", "-ar", "44100", "-ac", "2", dst_wav,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )


def _concat_wav_files_via_list(wav_files: List[str], out_wav: str, work_dir: str):
    valid_files = [wf for wf in wav_files if wf and os.path.exists(wf) and os.path.getsize(wf) > 44]
    if not valid_files:
        _ensure_valid_pcm_wav("", out_wav, min_dur=1.0)
        return

    normalized_files = []
    for i, vf in enumerate(valid_files):
        norm_f = os.path.join(work_dir, f"norm_seg_{i}_{int(time.time()*1000)%100000}.wav")
        _ensure_valid_pcm_wav(vf, norm_f, min_dur=0.15)
        normalized_files.append(norm_f)

    list_txt = os.path.join(work_dir, f"concat_list_{int(time.time()*1000)%100000}.txt")
    with open(list_txt, "w", encoding="utf-8") as lf:
        for nf in normalized_files:
            abs_nf = os.path.abspath(nf).replace(chr(92), "/")
            lf.write(f"file '{abs_nf}'\n")

    subprocess.run(
        [
            "ffmpeg", "-y", "-threads", "2",
            "-f", "concat", "-safe", "0", "-i", list_txt,
            "-acodec", "pcm_s16le", "-ar", "44100", "-ac", "2", out_wav,
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    for tmp_f in normalized_files + [list_txt]:
        if tmp_f and os.path.exists(tmp_f):
            try:
                os.remove(tmp_f)
            except Exception:
                pass


def generate_natural_voiceover(script: str, work_dir: str) -> Tuple[str, List[Dict]]:
    cleaned = clean_voiceover_script(script)
    clauses = split_clauses_for_tts(cleaned)

    segment_files = []
    kinetic_segments = []
    current_time = 0.0

    for idx, c_info in enumerate(clauses):
        clause_text = c_info["text"]
        rate, pitch, end_pause = get_natural_human_prosody(c_info)

        raw_mp3 = os.path.join(work_dir, f"tts_{idx}.mp3")
        raw_wav = os.path.join(work_dir, f"tts_raw_{idx}.wav")
        wav_seg = os.path.join(work_dir, f"tts_{idx}.wav")

        tts_ok = False
        try:
            asyncio.run(_synthesize_phrase(clause_text, raw_mp3, rate, pitch, voice=VOICE_NAME))
            if os.path.exists(raw_mp3) and os.path.getsize(raw_mp3) > 100:
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-threads", "2", "-i", raw_mp3,
                        "-acodec", "pcm_s16le", "-ar", "44100", "-ac", "2", raw_wav,
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                _ensure_valid_pcm_wav(raw_wav, wav_seg, min_dur=0.20)
                tts_ok = os.path.exists(wav_seg) and os.path.getsize(wav_seg) > 44
        except Exception as exc:
            print(f"ERROR: TTS segment {idx} could not be generated: {exc}")

        for tmp_f in (raw_mp3, raw_wav):
            if os.path.exists(tmp_f):
                try:
                    os.remove(tmp_f)
                except Exception:
                    pass

        if not tts_ok:
            excerpt = clause_text[:100].replace("\n", " ")
            raise RuntimeError(
                f"Voiceover generation stopped: speech segment {idx + 1}/{len(clauses)} is missing. "
                f"No silent substitute was inserted. Text: {excerpt}"
            )

        probe = subprocess.run(
            [
                "ffprobe", "-v", "error", "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1", wav_seg,
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        try:
            dur = max(0.20, float(probe.stdout.strip()))
        except Exception:
            dur = 0.50

        segment_files.append(wav_seg)

        clause_start = current_time
        current_time += dur

        chunks = split_kinetic_chunks(clause_text, max_chars=54)
        total_chars = sum(len(c) for c in chunks) or 1
        t_cursor = clause_start
        for c_i, ch in enumerate(chunks):
            ch_dur = dur * (len(ch) / total_chars)
            kinetic_segments.append(
                {
                    "text": ch,
                    "start": t_cursor,
                    "end": t_cursor + ch_dur + (end_pause if c_i == len(chunks) - 1 else 0.0),
                    "is_hook": (c_info["is_hook"] and c_i == 0),
                }
            )
            t_cursor += ch_dur

        if end_pause > 0:
            sil_wav = os.path.join(work_dir, f"sil_{idx}.wav")
            subprocess.run(
                [
                    "ffmpeg", "-y", "-threads", "2", "-f", "lavfi",
                    "-i", "anullsrc=r=44100:cl=stereo", "-t", f"{end_pause:.2f}",
                    "-acodec", "pcm_s16le", "-ar", "44100", "-ac", "2", sil_wav,
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            if os.path.exists(sil_wav) and os.path.getsize(sil_wav) > 44:
                segment_files.append(sil_wav)
                current_time += end_pause

    if not segment_files:
        fallback_wav = os.path.join(work_dir, "fallback_voice.wav")
        _ensure_valid_pcm_wav("", fallback_wav, min_dur=3.0)
        segment_files.append(fallback_wav)

    raw_concat_wav = os.path.join(work_dir, "voiceover_raw.wav")
    final_voice_wav = os.path.join(work_dir, "voiceover_full.wav")

    _concat_wav_files_via_list(segment_files, raw_concat_wav, work_dir)

    subprocess.run(
        [
            "ffmpeg", "-y", "-threads", "2", "-i", raw_concat_wav,
            "-af", (
                "highpass=f=75,"
                "equalizer=f=180:t=q:w=1.0:g=1.0,"
                "equalizer=f=420:t=q:w=1.1:g=-0.7,"
                "equalizer=f=2800:t=q:w=1.0:g=0.7,"
                "equalizer=f=6500:t=q:w=1.2:g=-1.0,"
                "acompressor=threshold=-20dB:ratio=1.6:attack=18:release=190:makeup=1.2,"
                "loudnorm=I=-16:TP=-1.5:LRA=10"
            ),
            "-acodec", "pcm_s16le", "-ar", "44100", "-ac", "2", final_voice_wav,
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    for cleanup_f in segment_files + [raw_concat_wav]:
        if cleanup_f and os.path.exists(cleanup_f):
            try:
                os.remove(cleanup_f)
            except Exception:
                pass

    return final_voice_wav, kinetic_segments


# ---------------------------------------------------------
# 5. TYPOGRAPHY, WATERMARK, HOOK, THUMBNAIL & OUTRO (1920x1080)
# ---------------------------------------------------------
MIXED_TOKEN_PATTERN = re.compile(
    r"[A-Za-z0-9]+(?:[-–—./:][A-Za-z0-9]+)*|[@|•]+|[^A-Za-z0-9@|•]+"
)
LATIN_TOKEN_PATTERN = re.compile(r"^[A-Za-z0-9]+(?:[-–—./:][A-Za-z0-9]+)*$")

RED_HIGHLIGHT_WORDS = {
    "নিষিদ্ধ", "বাতিল", "জরিমানা", "সতর্ক", "সতর্কতা", "ঝুঁকি", "অবৈধ", "দণ্ড",
    "ভুল", "বদ্ধ", "বন্ধ", "বিলম্ব", "সমস্যা", "আটক", "কঠিন", "জরুরি", "সীমাবদ্ধ",
    "চূড়ান্ত", "শেষ", "নয়", "নেই", "হারাবেন", "পাবেন না", "বাধ্যতামূলক",
}
GREEN_HIGHLIGHT_WORDS = {
    "সঠিক", "নির্ভুল", "সহজ", "বিনামূল্যে", "ফ্রি", "অনলাইন", "সফল", "বৈধ",
    "সুবিধা", "নিশ্চিত", "দ্রুত", "স্বয়ংক্রিয়", "অনুমোদিত", "সমাধান", "নতুন",
    "আপডেট", "পূর্ণাঙ্গ", "সহজেই", "কার্যকর", "প্রমাণিত", "স্বীকৃত",
}


def _get_highlight_color(token: str, default_fill=(15, 23, 42, 255)):
    t_clean = token.strip().lower()
    if not t_clean:
        return default_fill
    if re.search(r"(?:\d+|[০-৯]+)", t_clean):
        return (22, 163, 74, 255)
    for rw in RED_HIGHLIGHT_WORDS:
        if rw in t_clean:
            return (220, 38, 38, 255)
    for gw in GREEN_HIGHLIGHT_WORDS:
        if gw in t_clean:
            return (22, 163, 74, 255)
    return default_fill


def render_mixed_text_line(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    text: str,
    bn_font: ImageFont.FreeTypeFont,
    en_font: ImageFont.FreeTypeFont,
    fill=(15, 23, 42, 255),
    stroke_width: int = 0,
    stroke_fill=(255, 255, 255, 255),
):
    tokens = MIXED_TOKEN_PATTERN.findall(text)
    cursor_x = x
    for tok in tokens:
        is_latin = bool(LATIN_TOKEN_PATTERN.match(tok))
        fnt = en_font if is_latin else bn_font
        draw.text((cursor_x, y), tok, font=fnt, fill=fill, stroke_width=stroke_width, stroke_fill=stroke_fill)
        bbox = draw.textbbox((0, 0), tok, font=fnt)
        cursor_x += bbox[2] - bbox[0]


def render_two_tone_text_line(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    text: str,
    bn_font: ImageFont.FreeTypeFont,
    en_font: ImageFont.FreeTypeFont,
    base_fill=(15, 23, 42, 255),
    stroke_width: int = 0,
    stroke_fill=(255, 255, 255, 255),
):
    tokens = MIXED_TOKEN_PATTERN.findall(text)
    cursor_x = x
    for tok in tokens:
        is_latin = bool(LATIN_TOKEN_PATTERN.match(tok))
        fnt = en_font if is_latin else bn_font
        col = _get_highlight_color(tok, default_fill=base_fill)
        draw.text((cursor_x, y), tok, font=fnt, fill=col, stroke_width=stroke_width, stroke_fill=stroke_fill)
        bbox = draw.textbbox((0, 0), tok, font=fnt)
        cursor_x += bbox[2] - bbox[0]


def measure_mixed_text_width(
    draw: ImageDraw.ImageDraw,
    text: str,
    bn_font: ImageFont.FreeTypeFont,
    en_font: ImageFont.FreeTypeFont,
) -> int:
    tokens = MIXED_TOKEN_PATTERN.findall(text)
    total_w = 0
    for tok in tokens:
        is_latin = bool(LATIN_TOKEN_PATTERN.match(tok))
        fnt = en_font if is_latin else bn_font
        bbox = draw.textbbox((0, 0), tok, font=fnt)
        total_w += bbox[2] - bbox[0]
    return total_w


def wrap_text_by_pixel(
    draw: ImageDraw.ImageDraw,
    text: str,
    bn_font: ImageFont.FreeTypeFont,
    en_font: ImageFont.FreeTypeFont,
    max_width: int,
) -> List[str]:
    words = text.split()
    lines, cur = [], []
    for w in words:
        test = " ".join(cur + [w])
        if cur and measure_mixed_text_width(draw, test, bn_font, en_font) > max_width:
            lines.append(" ".join(cur))
            cur = [w]
        else:
            cur.append(w)
    if cur:
        lines.append(" ".join(cur))
    return lines


def _draw_soft_drop_shadow(
    base_rgba: Image.Image,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    radius: int = 32,
    offset_y: int = 12,
    shadow_alpha: int = 38,
) -> Image.Image:
    shadow_layer = Image.new("RGBA", (VIDEO_WIDTH, VIDEO_HEIGHT), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(shadow_layer)
    sdraw.rounded_rectangle(
        [x0, y0 + offset_y, x1, y1 + offset_y],
        radius=radius,
        fill=(15, 23, 42, shadow_alpha),
    )
    shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(radius=14))
    return Image.alpha_composite(base_rgba, shadow_layer)


def _draw_green_checkmark(draw: ImageDraw.ImageDraw, cx: int, cy: int, size: int = 24):
    r = size
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(22, 163, 74, 32), outline=(22, 163, 74, 220), width=2)
    p1 = (cx - int(r * 0.42), cy + int(r * 0.04))
    p2 = (cx - int(r * 0.08), cy + int(r * 0.40))
    p3 = (cx + int(r * 0.46), cy - int(r * 0.36))
    draw.line([p1, p2, p3], fill=(22, 163, 74, 255), width=max(3, size // 6))


def _extract_clip_frame(clip_path: str, work_dir: str, offset_sec: float = 0.5) -> Optional[Image.Image]:
    if not clip_path or not os.path.exists(clip_path) or os.path.getsize(clip_path) < 1024:
        return None
    frame_png = os.path.join(work_dir, f"frame_{int(time.time()*1000)}_{os.getpid()}.png")
    try:
        subprocess.run(
            [
                "ffmpeg", "-y", "-threads", "2",
                "-ss", f"{max(0.0, offset_sec):.2f}",
                "-i", clip_path, "-vframes", "1", frame_png,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if os.path.exists(frame_png) and os.path.getsize(frame_png) > 0:
            im = Image.open(frame_png).convert("RGBA").resize((VIDEO_WIDTH, VIDEO_HEIGHT), Image.Resampling.LANCZOS)
            os.remove(frame_png)
            return im
    except Exception:
        if os.path.exists(frame_png):
            try:
                os.remove(frame_png)
            except Exception:
                pass
    return None


def _build_pastel_gradient_bokeh_base() -> Image.Image:
    c_mint = (209, 250, 229)
    c_sky = (224, 242, 254)
    c_peach = (255, 237, 213)

    bg = Image.new("RGBA", (VIDEO_WIDTH, VIDEO_HEIGHT), (240, 253, 250, 255))
    draw = ImageDraw.Draw(bg)

    for y in range(0, VIDEO_HEIGHT, 4):
        py = y / float(VIDEO_HEIGHT)
        if py < 0.55:
            t = py / 0.55
            r = int(c_mint[0] + (c_sky[0] - c_mint[0]) * t)
            g = int(c_mint[1] + (c_sky[1] - c_mint[1]) * t)
            b = int(c_mint[2] + (c_sky[2] - c_mint[2]) * t)
        else:
            t = (py - 0.55) / 0.45
            r = int(c_sky[0] + (c_peach[0] - c_sky[0]) * t)
            g = int(c_sky[1] + (c_peach[1] - c_sky[1]) * t)
            b = int(c_sky[2] + (c_peach[2] - c_sky[2]) * t)
        draw.rectangle([0, y, VIDEO_WIDTH, y + 4], fill=(r, g, b, 255))

    wash = Image.new("RGBA", (VIDEO_WIDTH, VIDEO_HEIGHT), (0, 0, 0, 0))
    wdraw = ImageDraw.Draw(wash)
    wdraw.ellipse([-140, -140, 680, 620], fill=(209, 250, 229, 145))
    wdraw.ellipse([1220, -120, 2080, 640], fill=(224, 242, 254, 155))
    wdraw.ellipse([540, 560, 1460, 1260], fill=(255, 237, 213, 150))
    wash = wash.filter(ImageFilter.GaussianBlur(radius=45))
    bg = Image.alpha_composite(bg, wash)

    bokeh_layer = Image.new("RGBA", (VIDEO_WIDTH, VIDEO_HEIGHT), (0, 0, 0, 0))
    bdraw = ImageDraw.Draw(bokeh_layer)
    rng = random.Random(20261204)
    bokeh_palette = [
        (255, 255, 255, 120),
        (167, 243, 208, 105),
        (186, 230, 253, 110),
        (254, 215, 170, 105),
    ]
    for _ in range(28):
        rad = rng.randint(18, 68)
        cx = rng.randint(60, VIDEO_WIDTH - 60)
        cy = rng.randint(50, VIDEO_HEIGHT - 50)
        col = rng.choice(bokeh_palette)
        bdraw.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=col)

    bokeh_layer = bokeh_layer.filter(ImageFilter.GaussianBlur(radius=6))
    return Image.alpha_composite(bg, bokeh_layer)


def _build_cinematic_backdrop_16x9(seed_clip: Optional[str], work_dir: str) -> Image.Image:
    pastel_base = _build_pastel_gradient_bokeh_base()
    if seed_clip and os.path.exists(seed_clip):
        im = _extract_clip_frame(seed_clip, work_dir, offset_sec=0.5)
        if im is not None:
            soft_clip = im.convert("RGB").filter(ImageFilter.GaussianBlur(radius=14)).convert("RGBA")
            im.close()
            soft_clip.putalpha(62)
            return Image.alpha_composite(pastel_base, soft_clip)
    return pastel_base


def create_minimal_watermark_png(out_path: str):
    """Render strictly a clean transparent logo watermark (no brand name text or pill badge)."""
    w, h = 112, 84
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))

    if os.path.exists(LOGO_FILE):
        try:
            raw_logo = Image.open(LOGO_FILE).convert("RGBA")
            bbox = raw_logo.getbbox()
            if bbox:
                raw_logo = raw_logo.crop(bbox)

            max_w, max_h = 92, 68
            ratio = min(
                max_w / float(max(1, raw_logo.width)),
                max_h / float(max(1, raw_logo.height)),
            )
            lw = max(24, int(round(raw_logo.width * ratio)))
            lh = max(24, int(round(raw_logo.height * ratio)))
            resized_logo = raw_logo.resize((lw, lh), Image.Resampling.LANCZOS)

            r_ch, g_ch, b_ch, a_ch = resized_logo.split()
            if a_ch.getextrema()[0] >= 250:
                soft_a = a_ch.point(lambda v: int(v * 0.65))
            else:
                soft_a = a_ch.point(lambda v: int(v * 0.78))
            clean_logo = Image.merge("RGBA", (r_ch, g_ch, b_ch, soft_a))

            px = (w - lw) // 2
            py = (h - lh) // 2
            img.paste(clean_logo, (px, py), clean_logo)

            raw_logo.close()
            resized_logo.close()
            clean_logo.close()
        except Exception:
            pass

    img.save(out_path, "PNG")


def create_clean_subtitle_png(text: str, is_hook: bool, out_path: str):
    """Render clean, broadcast-style Bengali captions for 16:9 long-form video."""
    canvas_w, canvas_h = 1760, 176
    img = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    clean_sub = strip_visual_stage_directions(text)
    if not clean_sub:
        img.save(out_path, "PNG")
        return

    font_size = 35 if is_hook else 33
    if len(clean_sub) > 68:
        font_size = 29

    bn_font = find_font(BENGALI_FONT_PATHS, font_size)
    en_font = find_font(LATIN_FONT_PATHS, font_size - 1)
    lines = wrap_text_by_pixel(draw, clean_sub, bn_font, en_font, 1510)[:2]

    line_h = font_size + 13
    total_h = len(lines) * line_h
    start_y = (canvas_h - total_h) // 2
    max_line_w = max(
        (measure_mixed_text_width(draw, ln, bn_font, en_font) for ln in lines),
        default=480,
    )
    pad_x, pad_y = 34, 13

    box_x0 = max(26, (canvas_w - max_line_w) // 2 - pad_x)
    box_x1 = min(canvas_w - 26, (canvas_w + max_line_w) // 2 + pad_x)
    box_y0 = max(8, start_y - pad_y)
    box_y1 = min(canvas_h - 8, start_y + total_h + pad_y - 2)

    draw.rounded_rectangle(
        [box_x0 + 3, box_y0 + 5, box_x1 + 3, box_y1 + 5],
        radius=18,
        fill=(0, 0, 0, 75),
    )
    draw.rounded_rectangle(
        [box_x0, box_y0, box_x1, box_y1],
        radius=18,
        fill=(8, 15, 28, 218),
        outline=(255, 255, 255, 48),
        width=1,
    )
    accent_y0 = box_y0 + 13
    accent_y1 = max(accent_y0 + 8, box_y1 - 13)
    draw.rounded_rectangle(
        [box_x0 + 8, accent_y0, box_x0 + 13, accent_y1],
        radius=3,
        fill=(34, 197, 94, 235),
    )

    for i, ln in enumerate(lines):
        lw = measure_mixed_text_width(draw, ln, bn_font, en_font)
        lx = (canvas_w - lw) // 2 + 3
        ly = start_y + i * line_h
        render_mixed_text_line(
            draw, lx, ly, ln, bn_font, en_font,
            fill=(255, 255, 255, 255),
            stroke_width=0,
        )
    img.save(out_path, "PNG")


def _smooth_ease_out(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1.0 - ((1.0 - x) ** 3)


def _detect_topic_domain(title: str, script: str, keywords: str) -> str:
    txt = f"{title} {script[:1800]} {keywords}".lower()

    # More specific domains first so broad words such as "office" do not
    # accidentally classify unrelated videos.
    groups = [
        ("land_law", ["জমি", "ভূমি", "খতিয়ান", "খতিয়ান", "নামজারি", "পর্চা", "দলিল", "দখল", "জরিপ", "মৌজা", "দাগ নম্বর", "মামলা", "আদালত", "আইনজীবী", "আইনি", "দেওয়ানি", "ফৌজদারি", "court", "lawyer", "property deed", "land survey"]),
        ("travel_passport", ["ভ্রমণ", "ট্রাভেল", "পর্যটন", "ট্যুর", "পাসপোর্ট", "ভিসা", "বিমানবন্দর", "ফ্লাইট", "হোটেল", "ট্রেন", "বাসযাত্রা", "travel", "tourism", "airport", "passport", "visa"]),
        ("health_family", ["স্বাস্থ্য", "চিকিৎসা", "হাসপাতাল", "ডাক্তার", "রোগ", "ওষুধ", "শিশু", "বাচ্চা", "পরিবার", "health", "doctor", "hospital", "medicine"]),
        ("agriculture", ["কৃষি", "কৃষক", "ফসল", "ধান", "সবজি", "গরু", "খামার", "মৎস্য", "মাছচাষ", "সার", "বীজ", "agriculture", "farmer", "farming", "crop"]),
        ("business", ["ব্যবসা", "উদ্যোক্তা", "ই-কমার্স", "ইকমার্স", "দোকান", "ট্রেড লাইসেন্স", "কোম্পানি", "ব্যবসা নিবন্ধন", "business", "entrepreneur", "ecommerce", "trade license"]),
        ("finance_govt", ["ট্যাক্স", "আয়কর", "আয়কর", "রিটার্ন", "ভ্যাট", "ব্যাংক", "ঋণ", "সঞ্চয়", "বীমা", "বিমা", "টাকা", "finance", "bank", "tax", "loan"]),
        ("government_services", ["সরকারি সেবা", "নাগরিক সেবা", "জন্ম নিবন্ধন", "এনআইডি", "জাতীয় পরিচয়", "জাতীয় পরিচয়", "স্মার্ট কার্ড", "অনলাইন আবেদন", "ই-সেবা", "সেবা", "আবেদন", "ফরম", "নিবন্ধন", "লাইসেন্স", "সরকারি", "government", "public service", "online application"]),
        ("technology", ["প্রযুক্তি", "মোবাইল", "স্মার্টফোন", "কম্পিউটার", "অ্যাপ", "সফটওয়্যার", "ইন্টারনেট", "ফেসবুক", "গুগল", "technology", "smartphone", "software", "internet", "app"]),
        ("lifestyle", ["লাইফস্টাইল", "জীবনযাপন", "রেসিপি", "রান্না", "খাবার", "পুষ্টি", "ঘর", "বাড়ি", "বাড়ি", "পরিচ্ছন্নতা", "ফ্যাশন", "lifestyle", "recipe", "cooking", "food", "home"]),
        ("education_career", ["শিক্ষা", "পরীক্ষা", "ভর্তি", "স্কুল", "কলেজ", "বিশ্ববিদ্যালয়", "বিশ্ববিদ্যালয়", "চাকরি", "ক্যারিয়ার", "ক্যারিয়ার", "education", "exam", "student", "career"]),
        ("islam", ["ইসলাম", "ইসলামিক", "নামাজ", "সালাত", "রোজা", "যাকাত", "ফরজ", "ফারায়েজ", "ফারায়েজ", "কোরআন", "হাদিস", "islam", "quran", "hadith"]),
    ]
    for domain, terms in groups:
        if any(term in txt for term in terms):
            return domain
    return "general_info"


def _derive_search_keywords(keywords: str, title: str, script: str) -> List[str]:
    domain = _detect_topic_domain(title, script, keywords)
    query_map = {
        "land_law": [
            "land surveyor measuring rural property boundary",
            "cadastral land map close up",
            "property deed and legal documents on desk",
            "land registration office paperwork",
            "lawyer consultation reviewing property documents",
            "court building exterior Bangladesh",
            "survey equipment measuring plot of land",
            "rural land boundary dispute farmland",
        ],
        "travel_passport": [
            "airport departure terminal travelers",
            "passport visa documents close up",
            "airplane takeoff travel",
            "tourist scenic destination Bangladesh",
            "hotel check in reception",
            "train journey landscape Bangladesh",
            "travel planning map luggage",
        ],
        "government_services": [
            "citizen service center government office Bangladesh",
            "person filling official application form",
            "national identity card document close up",
            "birth registration certificate paperwork",
            "government service desk computer operator",
            "person using laptop online government portal",
            "official document verification desk",
        ],
        "health_family": [
            "doctor consultation patient clinic",
            "family health care at home",
            "healthy meal preparation kitchen",
            "pharmacist medicine information counter",
            "parent caring for child at home",
            "medical professional explaining report",
        ],
        "agriculture": [
            "Bangladesh farmer working in green paddy field",
            "rice crop field close up",
            "agricultural officer inspecting crops",
            "vegetable farming rural Bangladesh",
            "dairy farm cattle feeding",
            "farmer checking crop leaves",
            "irrigation water in farmland",
        ],
        "business": [
            "small business owner managing shop",
            "entrepreneur working on ecommerce laptop",
            "small business packaging online orders",
            "trade license paperwork office",
            "customer service retail shop",
            "business owner using digital payment",
        ],
        "finance_govt": [
            "person reviewing tax documents calculator",
            "bank customer service counter",
            "financial paperwork calculator desk",
            "person using mobile banking smartphone",
            "accountant reviewing financial statements",
            "small business bookkeeping ledger",
        ],
        "technology": [
            "person using smartphone mobile application close up",
            "computer software user interface workspace",
            "digital technology network laptop",
            "person setting up smartphone",
            "cybersecurity professional computer screen",
            "technology support desk",
        ],
        "lifestyle": [
            "home cooking fresh ingredients kitchen",
            "family preparing meal together",
            "home organization daily routine",
            "healthy food preparation close up",
            "home gardening plants balcony",
            "traditional Bangladeshi food preparation",
        ],
        "education_career": [
            "student studying at desk notebook",
            "classroom teacher explaining lesson",
            "career interview professional office",
            "university campus students walking",
            "exam preparation books desk",
        ],
        "islam": [
            "mosque architecture peaceful exterior",
            "person reading religious book respectfully",
            "Islamic geometric architecture detail",
            "prayer hall interior wide shot",
            "Ramadan lantern dates table",
        ],
        "general_info": [
            "Bangladesh city daily life documentary",
            "person researching documents at desk",
            "public information service office",
            "community people everyday life",
            "modern office work close up",
        ],
    }

    ordered = list(query_map.get(domain, query_map["general_info"]))

    # Prioritize footage for the actual subtopics named in this particular script.
    # These mappings are intentionally conservative: they describe supporting
    # visuals, not claims or facts to be inserted into the narration.
    script_text = f"{title} {script}".lower()
    focus_queries = {
        "land_law": [
            (("বেদখল", "দখল", "সীমানা", "জবরদখল"), ["surveyor inspecting rural land boundary", "property boundary markers farmland"]),
            (("দলিল", "রেজিস্ট্রি", "কবলা"), ["property deed legal document close up", "land registry office document processing"]),
            (("খতিয়ান", "খতিয়ান", "পর্চা", "দাগ নম্বর", "মৌজা"), ["cadastral land record map close up", "land ownership record documents"]),
            (("মামলা", "আদালত", "আইনজীবী", "নোটিশ"), ["lawyer reviewing property dispute documents", "court building exterior legal case"]),
            (("জরিপ", "মাপজোক", "সার্ভে"), ["land surveyor measuring plot with surveying equipment", "survey tripod field measurement"]),
        ],
        "government_services": [
            (("জন্ম নিবন্ধন", "জন্মসনদ"), ["birth certificate application paperwork", "citizen service desk document verification"]),
            (("এনআইডি", "জাতীয় পরিচয়", "জাতীয় পরিচয়"), ["national identity card document close up", "citizen identity verification service"]),
            (("অনলাইন", "ওয়েবসাইট", "ওয়েবসাইট", "আবেদন"), ["person completing online government application on laptop", "official public service portal computer screen"]),
            (("লাইসেন্স", "নিবন্ধন", "সনদ"), ["official license certificate paperwork", "government service counter document processing"]),
        ],
        "travel_passport": [
            (("ভিসা", "পাসপোর্ট"), ["passport and visa documents close up", "airport immigration document check"]),
            (("বিমান", "বিমানবন্দর", "ফ্লাইট"), ["airport departure hall airplane boarding"]),
            (("হোটেল", "থাকা", "ভ্রমণ"), ["hotel check in travel luggage", "tourist scenic destination travel"]),
        ],
        "lifestyle": [
            (("রেসিপি", "রান্না", "পিঠা", "আচার"), ["traditional Bangladeshi home cooking food preparation", "close up cooking fresh ingredients"]),
            (("পুষ্টি", "খাবার", "ফল", "সবজি"), ["healthy food ingredients nutrition meal preparation"]),
            (("ঘর", "পরিচ্ছন্নতা", "গোছানো"), ["home organization cleaning daily routine"]),
        ],
        "agriculture": [
            (("ধান", "ফসল", "চাষ"), ["Bangladesh farmer inspecting rice crop field", "green paddy field agricultural work"]),
            (("গরু", "দুগ্ধ", "খামার"), ["dairy farmer caring for cattle farm"]),
            (("সার", "বীজ", "সেচ"), ["farmer applying fertilizer seed planting irrigation"]),
        ],
        "finance_govt": [
            (("রিটার্ন", "আয়কর", "আয়কর", "ট্যাক্স"), ["person reviewing income tax return documents calculator"]),
            (("ব্যাংক", "মোবাইল ব্যাংকিং", "লেনদেন"), ["mobile banking payment smartphone close up", "bank customer service counter"]),
            (("ঋণ", "কিস্তি", "সুদ"), ["small business loan paperwork financial consultation"]),
        ],
    }
    for triggers, related_queries in focus_queries.get(domain, []):
        if any(term in script_text for term in triggers):
            for query in reversed(related_queries):
                if query not in ordered:
                    ordered.insert(0, query)

    # Include concise English phrases already present in the supplied scene plan,
    # but keep the curated topic-specific queries first.
    for item in re.split(r"[,;|\n]+", str(keywords or "")):
        item = item.strip()
        if item and re.search(r"[A-Za-z]", item) and len(item) <= 70 and item.lower() not in [x.lower() for x in ordered]:
            ordered.append(item)
    return ordered[:9]


def _expand_diverse_stock_queries(keywords: str, title: str, script: str) -> List[str]:
    # Curated visual queries are deliberately topic-specific. Do not add generic
    # library/student footage to legal, land, travel, health or lifestyle videos.
    return _derive_search_keywords(keywords, title, script)[:9]


def create_hook_banner_clip(
    title: str,
    hook_line: str,
    seed_clip: Optional[str],
    out_mp4: str,
    work_dir: str,
    duration: float = HOOK_DURATION,
):
    safe_dur = max(1.5, float(duration))
    n_frames = max(1, int(round(safe_dur * 15)))
    hook_frames_dir = os.path.join(work_dir, "hook_anim_frames")
    os.makedirs(hook_frames_dir, exist_ok=True)

    bg = _build_cinematic_backdrop_16x9(seed_clip, work_dir)
    scrim = Image.new("RGBA", (VIDEO_WIDTH, VIDEO_HEIGHT), (8, 15, 30, 92))
    backdrop = Image.alpha_composite(bg, scrim)
    bg.close()
    scrim.close()

    # Decode topic-matched raw footage into moving frames for the opening hook.
    hook_bg_dir = os.path.join(work_dir, "hook_bg_frames")
    os.makedirs(hook_bg_dir, exist_ok=True)
    hook_bg_pattern = os.path.join(hook_bg_dir, "bg_%04d.png")
    hook_bg_count = 0
    if seed_clip and os.path.isfile(seed_clip) and os.path.getsize(seed_clip) > 1024:
        try:
            subprocess.run(
                [
                    "ffmpeg", "-y", "-threads", "2", "-i", seed_clip,
                    "-vf",
                    f"scale={int(VIDEO_WIDTH*1.12)}:{int(VIDEO_HEIGHT*1.12)}:force_original_aspect_ratio=increase,"
                    f"crop={VIDEO_WIDTH}:{VIDEO_HEIGHT},fps=15,eq=contrast=1.08:saturation=1.12",
                    "-an", "-t", f"{safe_dur:.2f}", hook_bg_pattern,
                ],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            hook_bg_count = sum(
                1 for fn in os.listdir(hook_bg_dir)
                if fn.lower().endswith(".png") and fn.startswith("bg_")
            )
        except Exception as exc:
            print(f"Hook footage decode warning; using fallback backdrop: {exc}")
            hook_bg_count = 0

    clean_title = re.sub(
        r"^(?:বিশেষ\s*প্রতিবেদন|মূল\s*পয়েন্ট|পয়েন্ট|হুক|ইন্ট্রো)\s*[:\-–—•|]*\s*",
        "",
        re.sub(r"#\w+|https?://\S+", "", strip_visual_stage_directions(title)).strip(),
        flags=re.IGNORECASE,
    ).strip()
    bn_t = find_font(BENGALI_FONT_PATHS, 56)
    en_t = find_font(LATIN_FONT_PATHS, 52)

    clean_hook = re.sub(
        r"^(?:বিশেষ\s*প্রতিবেদন|মূল\s*পয়েন্ট|পয়েন্ট|হুক|ইন্ট্রো)\s*[:\-–—•|]*\s*",
        "",
        re.sub(r"[•✔*#]+|https?://\S+", "", strip_visual_stage_directions(hook_line)).strip(),
        flags=re.IGNORECASE,
    ).strip()
    bn_h = find_font(BENGALI_FONT_PATHS, 38)
    en_h = find_font(LATIN_FONT_PATHS, 36)

    bn_ticker = find_font(BENGALI_FONT_PATHS, 24)
    en_ticker = find_font(LATIN_FONT_PATHS, 24)

    probe_draw = ImageDraw.Draw(backdrop)
    t_lines = wrap_text_by_pixel(probe_draw, clean_title, bn_t, en_t, VIDEO_WIDTH - 420)[:2]
    h_lines = wrap_text_by_pixel(probe_draw, clean_hook, bn_h, en_h, VIDEO_WIDTH - 440)[:2]

    card_w = 1560
    card_h = 110 + len(t_lines) * 76 + 38 + len(h_lines) * 54 + 62
    card_x0 = (VIDEO_WIDTH - card_w) // 2
    card_y0 = max(115, (VIDEO_HEIGHT - card_h) // 2 - 25)
    card_x1 = card_x0 + card_w
    card_y1 = card_y0 + card_h

    domain_tag_map = {
        "land_law": "আইন, ভূমি ও বাস্তব নির্দেশনা • বিশেষ বিশ্লেষণ",
        "health_family": "পরিবার, স্বাস্থ্য ও সুরক্ষা গাইড • করণীয়",
        "travel_passport": "ভ্রমণ, পাসপোর্ট ও নিয়মাবলি • আপডেট",
        "finance_govt": "অর্থ, নিয়ম ও গুরুত্বপূর্ণ তথ্য • বিশ্লেষণ",
        "education_career": "শিক্ষা, ক্যারিয়ার ও প্রস্তুতি • গাইডলাইন",
        "general_info": "সঠিক নিয়ম, তথ্য ও ব্যবহারিক করণীয়",
    }
    hook_domain = _detect_topic_domain(clean_title, clean_hook, "")
    accent_map = {
        "land_law": ((22, 163, 74), (74, 222, 128)),
        "health_family": ((13, 148, 136), (45, 212, 191)),
        "travel_passport": ((37, 99, 235), (96, 165, 250)),
        "finance_govt": ((217, 119, 6), (251, 191, 36)),
        "education_career": ((124, 58, 237), (192, 132, 252)),
        "general_info": ((220, 38, 38), (74, 222, 128)),
    }
    accent_primary, accent_soft = accent_map.get(hook_domain, ((220, 38, 38), (74, 222, 128)))

    for f_idx in range(n_frames):
        t_sec = f_idx / 15.0
        e_card = _smooth_ease_out(min(1.0, t_sec / 0.35))
        e_title = _smooth_ease_out(max(0.0, min(1.0, (t_sec - 0.14) / 0.40)))
        e_hook = _smooth_ease_out(max(0.0, min(1.0, (t_sec - 0.32) / 0.45)))
        pulse = 0.5 + 0.5 * math.sin(2.0 * math.pi * t_sec * 1.4)

        bg_frame_path = os.path.join(hook_bg_dir, f"bg_{f_idx + 1:04d}.png")
        if hook_bg_count and os.path.isfile(bg_frame_path):
            try:
                moving_bg = Image.open(bg_frame_path).convert("RGBA")
                moving_scrim = Image.new("RGBA", (VIDEO_WIDTH, VIDEO_HEIGHT), (8, 15, 30, 92))
                frame = Image.alpha_composite(moving_bg, moving_scrim)
                moving_bg.close()
                moving_scrim.close()
            except Exception:
                frame = backdrop.copy()
        else:
            frame = backdrop.copy()
        y_shift = int((1.0 - e_card) * 28)
        frame = _draw_soft_drop_shadow(frame, card_x0, card_y0 + y_shift, card_x1, card_y1 + y_shift, radius=34, offset_y=14, shadow_alpha=54)
        draw = ImageDraw.Draw(frame)

        draw.rounded_rectangle(
            [card_x0, card_y0 + y_shift, card_x1, card_y1 + y_shift],
            radius=34,
            fill=(255, 255, 255, 252),
            outline=(*accent_primary, int(180 + 70 * pulse)),
            width=3,
        )
        draw.rounded_rectangle(
            [card_x0 + 18, card_y0 + y_shift + 24, card_x0 + 32, card_y1 + y_shift - 24],
            radius=7,
            fill=(*accent_primary, 255),
        )

        cur_y = card_y0 + y_shift + 42 + int((1.0 - e_title) * 16)
        for ln in t_lines:
            lw = measure_mixed_text_width(draw, ln, bn_t, en_t)
            render_two_tone_text_line(draw, (VIDEO_WIDTH - lw) // 2, cur_y, ln, bn_t, en_t, base_fill=(15, 23, 42, 255))
            cur_y += 76

        bar_full_w = card_x1 - card_x0 - 220
        bar_active_w = max(48, int(bar_full_w * min(1.0, (t_sec / max(0.5, safe_dur)) * 1.35)))
        bar_x0 = (VIDEO_WIDTH - bar_full_w) // 2
        bar_y = cur_y + 4
        draw.rounded_rectangle([bar_x0, bar_y, bar_x0 + bar_full_w, bar_y + 7], radius=3, fill=(226, 232, 240, 255))
        draw.rounded_rectangle([bar_x0, bar_y, bar_x0 + bar_active_w, bar_y + 7], radius=3, fill=(22, 163, 74, 255))
        cur_y += 30 + int((1.0 - e_hook) * 16)

        for hl in h_lines:
            hw = measure_mixed_text_width(draw, hl, bn_h, en_h)
            hook_row_x = (VIDEO_WIDTH - hw) // 2
            _draw_green_checkmark(draw, hook_row_x - 32, cur_y + 23, size=19)
            render_two_tone_text_line(draw, hook_row_x + 4, cur_y, hl, bn_h, en_h, base_fill=(30, 41, 59, 255))
            cur_y += 54

        ticker_h = 46
        ty0 = VIDEO_HEIGHT - ticker_h - 14
        draw.rounded_rectangle([90, ty0, VIDEO_WIDTH - 90, ty0 + ticker_h], radius=12, fill=(15, 23, 42, 240))
        t_label = domain_tag_map.get(hook_domain, "সঠিক নিয়ম, তথ্য ও ব্যবহারিক করণীয়")
        render_mixed_text_line(draw, 116, ty0 + 10, t_label, bn_ticker, en_ticker, fill=(*accent_soft, 255))

        fp = os.path.join(hook_frames_dir, f"hook_{f_idx:04d}.png")
        frame.convert("RGB").save(fp, "PNG")
        del frame, draw

    backdrop.close()
    subprocess.run(
        [
            "ffmpeg", "-y", "-threads", "2",
            "-framerate", "15",
            "-i", os.path.join(hook_frames_dir, "hook_%04d.png"),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-pix_fmt", "yuv420p", "-r", str(FPS), "-t", f"{safe_dur:.2f}", out_mp4,
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    for fn in os.listdir(hook_bg_dir):
        fp = os.path.join(hook_bg_dir, fn)
        if os.path.isfile(fp):
            try:
                os.remove(fp)
            except Exception:
                pass
    try:
        os.rmdir(hook_bg_dir)
    except Exception:
        pass

    for fn in os.listdir(hook_frames_dir):
        fp = os.path.join(hook_frames_dir, fn)
        if os.path.exists(fp):
            os.remove(fp)
    if os.path.exists(hook_frames_dir):
        os.rmdir(hook_frames_dir)
    gc.collect()


def create_thumbnail_motion_clip(
    title: str,
    visual_clips: List[str],
    out_mp4: str,
    work_dir: str,
    duration: float = 4.0,
):
    safe_dur = max(1.5, float(duration))
    n_frames = max(1, int(round(safe_dur * FPS)))
    thumb_frames_dir = os.path.join(work_dir, "thumb_motion_frames")
    os.makedirs(thumb_frames_dir, exist_ok=True)

    seed_clip = visual_clips[0] if visual_clips else None
    base_bg = _build_cinematic_backdrop_16x9(seed_clip, work_dir)
    scrim = Image.new("RGBA", (VIDEO_WIDTH, VIDEO_HEIGHT), (255, 255, 255, 58))
    backdrop = Image.alpha_composite(base_bg, scrim)
    base_bg.close()
    scrim.close()

    logo_img = None
    if os.path.exists(LOGO_FILE):
        try:
            raw_logo = Image.open(LOGO_FILE).convert("RGBA")
            lw = 112
            lh = int(raw_logo.height * (lw / raw_logo.width))
            logo_img = raw_logo.resize((lw, lh), Image.Resampling.LANCZOS)
            raw_logo.close()
        except Exception:
            logo_img = None

    clean_title = re.sub(r"#\w+|https?://\S+", "", strip_visual_stage_directions(title)).strip()
    bn_t = find_font(BENGALI_FONT_PATHS, 62)
    en_t = find_font(LATIN_FONT_PATHS, 56)
    bn_sub = find_font(BENGALI_FONT_PATHS, 30)
    en_sub = find_font(LATIN_FONT_PATHS, 28)

    probe_draw = ImageDraw.Draw(backdrop)
    lines = wrap_text_by_pixel(probe_draw, clean_title, bn_t, en_t, VIDEO_WIDTH - 280)[:3]
    sub_line = "গুরুত্বপূর্ণ তথ্য, নিয়ম ও করণীয় গাইড"

    line_h = 86
    box_pad_y = 40
    box_h = len(lines) * line_h + box_pad_y * 2 + 48
    box_y0 = max(220, (VIDEO_HEIGHT - box_h) // 2 + 10)
    box_y1 = box_y0 + box_h

    for f_idx in range(n_frames):
        t_sec = f_idx / FPS
        e_card = _smooth_ease_out(min(1.0, t_sec / 0.35))
        e_txt = _smooth_ease_out(max(0.0, min(1.0, (t_sec - 0.12) / 0.40)))
        pulse = 0.5 + 0.5 * math.sin(2.0 * math.pi * (t_sec / max(1.0, safe_dur)))

        y_off = int((1.0 - e_card) * 24)
        frame = backdrop.copy()
        draw = ImageDraw.Draw(frame)

        beam_x = int(-320 + ((VIDEO_WIDTH + 640) * (t_sec / safe_dur)))
        beam = Image.new("RGBA", (VIDEO_WIDTH, VIDEO_HEIGHT), (0, 0, 0, 0))
        bdraw = ImageDraw.Draw(beam)
        bdraw.polygon(
            [(beam_x, 0), (beam_x + 220, 0), (beam_x + 80, VIDEO_HEIGHT), (beam_x - 140, VIDEO_HEIGHT)],
            fill=(255, 255, 255, 36),
        )
        beam = beam.filter(ImageFilter.GaussianBlur(radius=24))
        frame = Image.alpha_composite(frame, beam)
        beam.close()

        if logo_img is not None:
            lw, lh = logo_img.size
            frame = _draw_soft_drop_shadow(frame, 76, 54, 76 + lw + 22, 54 + lh + 22, radius=70, offset_y=8, shadow_alpha=35)
            draw = ImageDraw.Draw(frame)
            draw.ellipse([76, 54, 76 + lw + 22, 54 + lh + 22], fill=(255, 255, 255, 252), outline=(226, 232, 240, 255), width=2)
            frame.paste(logo_img, (87, 65), logo_img)

        frame = _draw_soft_drop_shadow(frame, 76, box_y0 + y_off, VIDEO_WIDTH - 76, box_y1 + y_off, radius=34, offset_y=14, shadow_alpha=44)
        draw = ImageDraw.Draw(frame)
        draw.rounded_rectangle(
            [76, box_y0 + y_off, VIDEO_WIDTH - 76, box_y1 + y_off],
            radius=34,
            fill=(255, 255, 255, 250),
            outline=(226, 232, 240, 255),
            width=2,
        )

        acc_full_w = VIDEO_WIDTH - 360
        acc_active_w = int(acc_full_w * min(1.0, 0.25 + 0.75 * e_txt))
        acc_x0 = (VIDEO_WIDTH - acc_full_w) // 2
        acc_y = box_y0 + y_off + 24
        draw.rounded_rectangle([acc_x0, acc_y, acc_x0 + acc_full_w, acc_y + 6], radius=3, fill=(226, 232, 240, 255))
        acc_col = (22, 163, 74, int(210 + 45 * pulse))
        draw.rounded_rectangle([acc_x0, acc_y, acc_x0 + acc_active_w, acc_y + 6], radius=3, fill=acc_col)

        cur_y = box_y0 + y_off + 46 + int((1.0 - e_txt) * 12)
        for idx, ln in enumerate(lines):
            lw = measure_mixed_text_width(draw, ln, bn_t, en_t)
            lx = (VIDEO_WIDTH - lw) // 2
            render_two_tone_text_line(draw, lx, cur_y, ln, bn_t, en_t, base_fill=(15, 23, 42, 255))
            cur_y += line_h

        sw = measure_mixed_text_width(draw, sub_line, bn_sub, en_sub)
        render_two_tone_text_line(draw, (VIDEO_WIDTH - sw) // 2, cur_y + 6, sub_line, bn_sub, en_sub, base_fill=(22, 163, 74, 255))

        fp = os.path.join(thumb_frames_dir, f"tframe_{f_idx:04d}.png")
        frame.convert("RGB").save(fp, "PNG")
        del frame, draw

    if logo_img is not None:
        logo_img.close()
    backdrop.close()

    subprocess.run(
        [
            "ffmpeg", "-y", "-threads", "2",
            "-framerate", str(FPS),
            "-i", os.path.join(thumb_frames_dir, "tframe_%04d.png"),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-pix_fmt", "yuv420p", "-t", f"{safe_dur:.2f}", out_mp4,
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    for fn in os.listdir(thumb_frames_dir):
        fp = os.path.join(thumb_frames_dir, fn)
        if os.path.exists(fp):
            os.remove(fp)
    if os.path.exists(thumb_frames_dir):
        os.rmdir(thumb_frames_dir)
    gc.collect()


def create_thumbnail_jpg(
    title: str,
    visual_clips: List[str],
    out_jpg: str,
    work_dir: str,
):
    seed_clip = visual_clips[0] if visual_clips else None
    canvas = _build_cinematic_backdrop_16x9(seed_clip, work_dir)
    overlay = Image.new("RGBA", (VIDEO_WIDTH, VIDEO_HEIGHT), (255, 255, 255, 42))
    canvas = Image.alpha_composite(canvas, overlay)
    draw = ImageDraw.Draw(canvas)

    if os.path.exists(LOGO_FILE):
        try:
            logo = Image.open(LOGO_FILE).convert("RGBA")
            lw = 116
            lh = int(logo.height * (lw / logo.width))
            logo = logo.resize((lw, lh), Image.Resampling.LANCZOS)
            canvas = _draw_soft_drop_shadow(canvas, 76, 56, 76 + lw + 24, 56 + lh + 24, radius=70, offset_y=8, shadow_alpha=35)
            draw = ImageDraw.Draw(canvas)
            draw.ellipse([76, 56, 76 + lw + 24, 56 + lh + 24], fill=(255, 255, 255, 252), outline=(226, 232, 240, 255), width=2)
            canvas.paste(logo, (88, 68), logo)
        except Exception:
            pass

    clean_title = re.sub(r"#\w+|https?://\S+", "", strip_visual_stage_directions(title)).strip()
    bn_t = find_font(BENGALI_FONT_PATHS, 64)
    en_t = find_font(LATIN_FONT_PATHS, 58)
    lines = wrap_text_by_pixel(draw, clean_title, bn_t, en_t, VIDEO_WIDTH - 260)[:3]

    line_h = 90
    box_pad_y = 44
    box_h = len(lines) * line_h + box_pad_y * 2
    box_y0 = max(240, (VIDEO_HEIGHT - box_h) // 2)
    box_y1 = box_y0 + box_h

    canvas = _draw_soft_drop_shadow(canvas, 76, box_y0, VIDEO_WIDTH - 76, box_y1, radius=34, offset_y=14, shadow_alpha=42)
    draw = ImageDraw.Draw(canvas)

    draw.rounded_rectangle(
        [76, box_y0, VIDEO_WIDTH - 76, box_y1],
        radius=34,
        fill=(255, 255, 255, 248),
        outline=(226, 232, 240, 255),
        width=2,
    )

    for idx, ln in enumerate(lines):
        lw = measure_mixed_text_width(draw, ln, bn_t, en_t)
        lx = (VIDEO_WIDTH - lw) // 2
        ly = box_y0 + box_pad_y + idx * line_h
        render_two_tone_text_line(draw, lx, ly, ln, bn_t, en_t, base_fill=(15, 23, 42, 255))

    canvas.convert("RGB").save(out_jpg, "JPEG", quality=94)
    del canvas, overlay
    gc.collect()


def build_animated_outro_clip(out_mp4: str, work_dir: str, duration: float = OUTRO_DURATION):
    frames_dir = os.path.join(work_dir, "outro_frames")
    os.makedirs(frames_dir, exist_ok=True)
    n_frames = max(1, int(round(duration * FPS)))

    logo_src = None
    if os.path.exists(LOGO_FILE):
        try:
            logo_src = Image.open(LOGO_FILE).convert("RGBA")
        except Exception:
            logo_src = None

    bn_badge = find_font(BENGALI_FONT_PATHS, 24)
    en_badge = find_font(LATIN_FONT_PATHS, 24)
    bn_h1 = find_font(BENGALI_FONT_PATHS, 48)
    en_h1 = find_font(LATIN_FONT_PATHS, 44)
    bn_sub = find_font(BENGALI_FONT_PATHS, 36)
    en_sub = find_font(LATIN_FONT_PATHS, 34)
    bn_brand = find_font(BENGALI_FONT_PATHS, 42)
    en_brand = find_font(LATIN_FONT_PATHS, 42)

    backdrop_base = _build_pastel_gradient_bokeh_base()

    for f_idx in range(n_frames):
        t = f_idx / FPS
        ease_h1 = _smooth_ease_out(min(1.0, t / 0.45))
        ease_sub = _smooth_ease_out(max(0.0, min(1.0, (t - 0.25) / 0.45)))
        ease_dom = _smooth_ease_out(max(0.0, min(1.0, (t - 0.45) / 0.45)))

        img = backdrop_base.copy()
        card_x0, card_y0 = 180, 165
        card_x1, card_y1 = VIDEO_WIDTH - 180, VIDEO_HEIGHT - 155
        img = _draw_soft_drop_shadow(img, card_x0, card_y0, card_x1, card_y1, radius=36, offset_y=14, shadow_alpha=42)
        draw = ImageDraw.Draw(img)

        draw.rounded_rectangle(
            [card_x0, card_y0, card_x1, card_y1],
            radius=36,
            fill=(255, 255, 255, 248),
            outline=(226, 232, 240, 255),
            width=2,
        )

        badge_txt = "www.homebdinfo.com  |  সঠিক তথ্য, সহজ জীবন"
        bw_badge_txt = measure_mixed_text_width(draw, badge_txt, bn_badge, en_badge)
        badge_w = max(360, bw_badge_txt + 56)
        badge_h = 44
        bx_top = (VIDEO_WIDTH - badge_w) // 2
        by_top = card_y0 - (badge_h // 2)
        draw.rounded_rectangle([bx_top, by_top, bx_top + badge_w, by_top + badge_h], radius=22, fill=(15, 23, 42, 255))
        render_mixed_text_line(draw, bx_top + (badge_w - bw_badge_txt) // 2, by_top + 8, badge_txt, bn_badge, en_badge, fill=(255, 255, 255, 255))

        ring_cx, ring_cy = VIDEO_WIDTH // 2, card_y0 + 128
        draw.ellipse([ring_cx - 70, ring_cy - 70, ring_cx + 70, ring_cy + 70], outline=(22, 163, 74, 210), width=3)
        draw.ellipse([ring_cx - 58, ring_cy - 58, ring_cx + 58, ring_cy + 58], fill=(240, 253, 244, 255))
        if logo_src is not None:
            lw = 86
            lh = int(logo_src.height * (lw / logo_src.width))
            rlogo = logo_src.resize((lw, lh), Image.Resampling.LANCZOS)
            img.paste(rlogo, (ring_cx - lw // 2, ring_cy - lh // 2), rlogo)

        h1 = "নিয়মিত সঠিক ও নির্ভুল তথ্য পেতে"
        w1 = measure_mixed_text_width(draw, h1, bn_h1, en_h1)
        h1_y = int(ring_cy + 90 + (1.0 - ease_h1) * 16)
        render_two_tone_text_line(draw, (VIDEO_WIDTH - w1) // 2, h1_y, h1, bn_h1, en_h1, base_fill=(15, 23, 42, 255))

        h2 = "লাইক, কমেন্ট, শেয়ার ও সাবস্ক্রাইব করুন"
        w2 = measure_mixed_text_width(draw, h2, bn_sub, en_sub)
        h2_y = int(h1_y + 68 + (1.0 - ease_sub) * 14)
        _draw_green_checkmark(draw, (VIDEO_WIDTH - w2) // 2 - 32, h2_y + 22, size=18)
        render_two_tone_text_line(draw, (VIDEO_WIDTH - w2) // 2 + 4, h2_y, h2, bn_sub, en_sub, base_fill=(22, 163, 74, 255))

        blw = measure_mixed_text_width(draw, BRAND_NAME_EN, bn_brand, en_brand)
        bw, bh = max(540, blw + 90), 78
        bscale = 0.96 + 0.04 * ease_dom
        cbw, cbh = int(bw * bscale), int(bh * bscale)
        bx0 = (VIDEO_WIDTH - cbw) // 2
        by0 = int(h2_y + 72 + (1.0 - ease_dom) * 14 + (bh - cbh) // 2)
        draw.rounded_rectangle([bx0, by0, bx0 + cbw, by0 + cbh], radius=22, fill=(15, 23, 42, 255))
        render_mixed_text_line(draw, (VIDEO_WIDTH - blw) // 2, by0 + 14, BRAND_NAME_EN, bn_brand, en_brand, fill=(255, 255, 255, 255))

        frame_path = os.path.join(frames_dir, f"outro_{f_idx:04d}.png")
        img.convert("RGB").save(frame_path, "PNG")
        del img, draw

    if logo_src is not None:
        logo_src.close()
    backdrop_base.close()

    subprocess.run(
        [
            "ffmpeg", "-y", "-threads", "2",
            "-framerate", str(FPS),
            "-i", os.path.join(frames_dir, "outro_%04d.png"),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-pix_fmt", "yuv420p", "-t", f"{duration:.2f}", out_mp4,
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    for fn in os.listdir(frames_dir):
        fp = os.path.join(frames_dir, fn)
        if os.path.exists(fp):
            os.remove(fp)
    if os.path.exists(frames_dir):
        os.rmdir(frames_dir)
    gc.collect()


# ---------------------------------------------------------
# 6. HOMEBDINFO LIVE AD-FREE SCREENSHOT, STOCK & KEY-POINT CARDS
# ---------------------------------------------------------
def _extract_animated_frames_from_clip(
    clip_path: Optional[str],
    work_dir: str,
    target_count: int = 12,
    out_w: int = 640,
    out_h: int = 360,
    prefix: str = "subclip",
) -> List[Image.Image]:
    frames_out: List[Image.Image] = []
    if not clip_path or not os.path.exists(clip_path) or os.path.getsize(clip_path) < 1024:
        return frames_out

    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", clip_path],
        capture_output=True, text=True
    )
    try:
        cdur = max(0.5, float(probe.stdout.strip()))
    except Exception:
        cdur = 5.0

    tmp_dir = os.path.join(work_dir, f"{prefix}_{int(time.time()*1000)}_{random.randint(100,999)}")
    os.makedirs(tmp_dir, exist_ok=True)
    try:
        fps_sample = max(1.0, min(4.0, target_count / max(0.5, cdur)))
        subprocess.run(
            [
                "ffmpeg", "-y", "-threads", "2",
                "-i", clip_path,
                "-vf", f"fps={fps_sample:.2f},scale={out_w}:{out_h}:force_original_aspect_ratio=increase,crop={out_w}:{out_h}",
                "-vframes", str(max(1, target_count)),
                os.path.join(tmp_dir, "f_%03d.png"),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        for fn in sorted(os.listdir(tmp_dir)):
            fp = os.path.join(tmp_dir, fn)
            if os.path.exists(fp) and os.path.getsize(fp) > 0:
                with Image.open(fp) as im:
                    frames_out.append(im.convert("RGBA"))
            try:
                os.remove(fp)
            except Exception:
                pass
    except Exception:
        pass
    finally:
        if os.path.exists(tmp_dir):
            try:
                os.rmdir(tmp_dir)
            except Exception:
                pass

    return frames_out


def create_motion_footage_clip(
    clip_path: str,
    work_dir: str,
    clip_idx: int,
    duration: int = 6,
) -> Optional[str]:
    if not clip_path or not os.path.exists(clip_path) or os.path.getsize(clip_path) < 1024:
        return None
    try:
        out_mp4 = os.path.join(work_dir, f"motion_footage_16x9_{clip_idx}.mp4")
        safe_dur = max(2, int(duration))
        total_frames = max(1, safe_dur * FPS)
        zoom_dir = clip_idx % 3
        if zoom_dir == 0:
            z_expr = f"min(1.08,1.0+0.08*(on/{max(1, total_frames - 1)}))"
            x_expr = "iw/2-(iw/zoom/2)"
            y_expr = "ih/2-(ih/zoom/2)"
        elif zoom_dir == 1:
            z_expr = f"max(1.0,1.07-0.07*(on/{max(1, total_frames - 1)}))"
            x_expr = f"(iw-iw/zoom)*((on)/{max(1, total_frames - 1)})"
            y_expr = "ih/2-(ih/zoom/2)"
        else:
            z_expr = f"min(1.07,1.0+0.07*(on/{max(1, total_frames - 1)}))"
            x_expr = "iw/2-(iw/zoom/2)"
            y_expr = f"(ih-ih/zoom)*((on)/{max(1, total_frames - 1)})"

        vf_chain = (
            f"scale=2112:1188:force_original_aspect_ratio=increase,"
            f"crop=2112:1188,"
            f"zoompan=z='{z_expr}':x='{x_expr}':y='{y_expr}':d={total_frames}:s={VIDEO_WIDTH}x{VIDEO_HEIGHT}:fps={FPS},"
            f"eq=brightness=0.03:contrast=1.08:saturation=1.08,"
            f"drawbox=x=0:y=ih-8:w='iw*(t/{safe_dur:.2f})':h=8:color=#22C55E@0.85:t=fill,"
            f"format=yuv420p"
        )
        subprocess.run(
            [
                "ffmpeg", "-y", "-threads", "2",
                "-stream_loop", "-1", "-i", clip_path,
                "-vf", vf_chain,
                "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                "-r", str(FPS), "-t", f"{safe_dur:.2f}", out_mp4,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if os.path.exists(out_mp4) and os.path.getsize(out_mp4) > 1024:
            return out_mp4
    except Exception:
        pass
    return clip_path


def _encode_lightweight_motion_clip_16x9(image_path: str, out_mp4: str, duration: float = 9):
    safe_dur = max(0.75, float(duration))
    total_frames = max(1, int(round(safe_dur * FPS)))
    zoom_expr = f"min(1.09,1.0+0.09*(on/{max(1, total_frames - 1)}))"
    x_expr = "iw/2-(iw/zoom/2)"
    y_expr = "ih/2-(ih/zoom/2)"

    try:
        subprocess.run(
            [
                "ffmpeg", "-y", "-threads", "2", "-loop", "1", "-i", image_path,
                "-vf", (
                    f"scale=2112:1188:force_original_aspect_ratio=increase,"
                    f"crop=2112:1188,"
                    f"zoompan=z='{zoom_expr}':x='{x_expr}':y='{y_expr}':d={total_frames}:s={VIDEO_WIDTH}x{VIDEO_HEIGHT}:fps={FPS},"
                    f"format=yuv420p"
                ),
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                "-r", str(FPS), "-t", f"{safe_dur:.2f}", out_mp4,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if os.path.exists(out_mp4) and os.path.getsize(out_mp4) > 1024:
            return
    except Exception as exc:
        print(f"Warning: zoompan fallback to smooth scale-crop: {exc}")

    subprocess.run(
        [
            "ffmpeg", "-y", "-threads", "2", "-loop", "1", "-i", image_path,
            "-vf", (
                f"scale={VIDEO_WIDTH}:{VIDEO_HEIGHT}:force_original_aspect_ratio=increase,"
                f"crop={VIDEO_WIDTH}:{VIDEO_HEIGHT},format=yuv420p"
            ),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-r", str(FPS), "-t", f"{safe_dur:.2f}", out_mp4,
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def _encode_smooth_scroll_browser_clip(tall_framed_png: str, out_mp4: str, duration: int = 10):
    safe_dur = max(2, int(duration))
    total_frames = max(1, safe_dur * FPS)
    try:
        with Image.open(tall_framed_png) as im:
            iw, ih = im.size
        if ih <= VIDEO_HEIGHT + 20:
            _encode_lightweight_motion_clip_16x9(tall_framed_png, out_mp4, duration=safe_dur)
            return

        max_scroll_y = max(0, ih - VIDEO_HEIGHT)
        scroll_expr = f"min({max_scroll_y},{max_scroll_y}*(on/{max(1, total_frames - 1)}))"
        subprocess.run(
            [
                "ffmpeg", "-y", "-threads", "2", "-loop", "1", "-i", tall_framed_png,
                "-vf", (
                    f"crop={VIDEO_WIDTH}:{VIDEO_HEIGHT}:0:'{scroll_expr}',"
                    f"scale={VIDEO_WIDTH}:{VIDEO_HEIGHT},format=yuv420p"
                ),
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                "-r", str(FPS), "-t", f"{safe_dur:.2f}", out_mp4,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if os.path.exists(out_mp4) and os.path.getsize(out_mp4) > 1024:
            return
    except Exception as exc:
        print(f"Warning: browser smooth scroll fallback: {exc}")
    _encode_lightweight_motion_clip_16x9(tall_framed_png, out_mp4, duration=safe_dur)


def _find_matching_homebdinfo_article(title: str, keywords: str = "", script: str = "") -> Optional[Dict]:
    feed_url = "https://www.homebdinfo.com/feeds/posts/default?alt=json"
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"}
    try:
        resp = requests.get(feed_url, headers=headers, timeout=20)
        resp.raise_for_status()
        data = resp.json()
        entries = data.get("feed", {}).get("entry", []) or []
        if not entries:
            return None

        query_terms = set()
        for src in (title, keywords, script[:400]):
            for tok in re.findall(r"[\u0980-\u09FF]{2,}|[A-Za-z0-9]{3,}", str(src or "").lower()):
                if tok not in {"homebdinfo", "www", "com", "https", "http", "ভিডিও", "গাইড", "নিয়ম"}:
                    query_terms.add(tok)

        best_entry = None
        best_score = -1

        for entry in entries:
            e_title = str(entry.get("title", {}).get("$t", "") or "").strip()
            e_content = str(entry.get("content", {}).get("$t", "") or entry.get("summary", {}).get("$t", "") or "")
            e_plain = re.sub(r"<[^>]+>", " ", e_content).lower()
            e_title_low = e_title.lower()

            e_url = ""
            for lnk in entry.get("link", []) or []:
                if lnk.get("rel") == "alternate" and lnk.get("href"):
                    e_url = str(lnk.get("href")).strip()
                    break

            if not e_url:
                continue

            score = 0
            for qt in query_terms:
                if qt in e_title_low:
                    score += 5
                elif qt in e_plain:
                    score += 2

            if score > best_score:
                best_score = score
                best_entry = {"title": e_title, "url": e_url, "score": score}

        # Only use a clearly related article. Never insert an arbitrary first-feed post.
        if best_entry and best_entry["score"] >= 5:
            return best_entry
        print("ℹ️ No sufficiently relevant HomeBDinfo article; using stock/motion visuals instead.")
    except Exception as exc:
        print(f"Warning: HomeBDinfo feed lookup error: {exc}")
    return None


def _wrap_page_in_modern_browser_frame(
    raw_shot_png: str,
    page_url: str,
    article_title: str,
    framed_out_png: str,
):
    with Image.open(raw_shot_png) as shot_im:
        shot_rgb = shot_im.convert("RGBA")

    inner_w = VIDEO_WIDTH - 120
    scale_ratio = inner_w / float(max(1, shot_rgb.width))
    scaled_h = int(round(shot_rgb.height * scale_ratio))
    max_inner_h = 2200
    if scaled_h > max_inner_h:
        scaled_h = max_inner_h
    shot_resized = shot_rgb.resize((inner_w, scaled_h), Image.Resampling.LANCZOS)

    top_bar_h = 64
    frame_pad_top = 42
    frame_pad_bottom = 42
    total_h = max(VIDEO_HEIGHT, frame_pad_top + top_bar_h + scaled_h + frame_pad_bottom)

    canvas = _build_pastel_gradient_bokeh_base()
    if total_h > VIDEO_HEIGHT:
        extended = Image.new("RGBA", (VIDEO_WIDTH, total_h), (240, 253, 250, 255))
        extended.paste(canvas, (0, 0))
        ext_draw = ImageDraw.Draw(extended)
        ext_draw.rectangle([0, VIDEO_HEIGHT - 1, VIDEO_WIDTH, total_h], fill=(224, 242, 254, 255))
        canvas = extended

    fx0 = 60
    fy0 = frame_pad_top
    fx1 = VIDEO_WIDTH - 60
    fy1 = fy0 + top_bar_h + scaled_h

    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle([fx0 + 6, fy0 + 12, fx1 + 6, fy1 + 12], radius=24, fill=(15, 23, 42, 35))
    draw.rounded_rectangle([fx0, fy0, fx1, fy1], radius=24, fill=(255, 255, 255, 255), outline=(203, 213, 225, 255), width=2)

    draw.rounded_rectangle([fx0, fy0, fx1, fy0 + top_bar_h], radius=24, fill=(241, 245, 249, 255))
    draw.rectangle([fx0, fy0 + top_bar_h - 16, fx1, fy0 + top_bar_h], fill=(241, 245, 249, 255))
    draw.line([(fx0, fy0 + top_bar_h), (fx1, fy0 + top_bar_h)], fill=(226, 232, 240, 255), width=2)

    for idx_dot, dot_col in enumerate([(239, 68, 68, 255), (245, 158, 11, 255), (34, 197, 94, 255)]):
        dcx = fx0 + 28 + idx_dot * 24
        dcy = fy0 + top_bar_h // 2
        draw.ellipse([dcx - 7, dcy - 7, dcx + 7, dcy + 7], fill=dot_col)

    url_bar_x0 = fx0 + 115
    url_bar_x1 = fx1 - 36
    url_bar_y0 = fy0 + 13
    url_bar_y1 = fy0 + top_bar_h - 13
    draw.rounded_rectangle(
        [url_bar_x0, url_bar_y0, url_bar_x1, url_bar_y1],
        radius=19,
        fill=(255, 255, 255, 255),
        outline=(203, 213, 225, 255),
        width=1,
    )

    en_url_font = find_font(LATIN_FONT_PATHS, 22)
    bn_title_font = find_font(BENGALI_FONT_PATHS, 21)
    display_url = page_url if page_url else "https://www.homebdinfo.com/"
    render_mixed_text_line(
        draw,
        url_bar_x0 + 20,
        url_bar_y0 + 7,
        f"🔒 {display_url}",
        bn_title_font,
        en_url_font,
        fill=(22, 163, 74, 255),
    )

    content_y = fy0 + top_bar_h
    canvas.paste(shot_resized, (fx0, content_y), shot_resized)
    canvas.convert("RGB").save(framed_out_png, "PNG")
    shot_rgb.close()
    shot_resized.close()
    canvas.close()


def _is_cloudflare_or_bot_verification(page) -> bool:
    """Detect challenge/interstitial pages; do not attempt to bypass them."""
    try:
        title = str(page.title() or "").lower()
    except Exception:
        title = ""
    try:
        body_text = str(page.locator("body").inner_text(timeout=4000) or "").lower()
    except Exception:
        body_text = ""
    try:
        current_url = str(page.url or "").lower()
    except Exception:
        current_url = ""

    markers = (
        "just a moment", "checking your browser", "verify you are human",
        "verify you are a human", "performing security verification",
        "enable javascript and cookies to continue", "cf-chl-",
        "challenge-platform", "cloudflare ray id",
    )
    combined = " ".join((title, body_text[:12000], current_url))
    marker_hits = sum(1 for marker in markers if marker in combined)
    challenge_elements = False
    try:
        challenge_elements = page.locator(
            "#cf-challenge-running, #challenge-running, "
            "iframe[src*='challenges.cloudflare.com'], "
            "[class*='cf-turnstile'], [id*='cf-challenge']"
        ).count() > 0
    except Exception:
        pass
    return challenge_elements or marker_hits >= 2 or (
        marker_hits >= 1 and ("cloudflare" in current_url or "cdn-cgi" in current_url)
    )


def capture_homebdinfo_adfree_screenshot_clip(
    title: str,
    keywords: str,
    script: str,
    work_dir: str,
    duration: int = 10,
) -> Optional[str]:
    if not PLAYWRIGHT_AVAILABLE:
        print("ℹ️ Playwright not installed; skipping live HomeBDinfo screenshot.")
        return None

    article = _find_matching_homebdinfo_article(title=title, keywords=keywords, script=script)
    if not article or not article.get("url"):
        print("ℹ️ No matching HomeBDinfo article found in feed.")
        return None

    target_url = article["url"]
    article_title = article.get("title", BRAND_NAME_EN)
    print(f"🌐 Capturing ad-free HomeBDinfo article: {target_url}")

    raw_png = os.path.join(work_dir, "homebdinfo_raw_shot.png")
    framed_png = os.path.join(work_dir, "homebdinfo_browser_frame.png")
    out_clip = os.path.join(work_dir, "homebdinfo_live_clip_16x9.mp4")

    cleanup_js = """
    () => {
        const selectors = [
            'ins.adsbygoogle',
            '.adsbygoogle',
            'iframe[id^="google_ads"]',
            'iframe[src*="googlesyndication"]',
            'iframe[src*="doubleclick"]',
            'iframe[src*="adservice"]',
            '.widget.HTML',
            '.HTML .widget-content',
            'aside',
            '.sidebar',
            '#sidebar',
            '.sidebar-wrapper',
            'footer',
            '#footer',
            '.footer',
            '.footer-wrapper',
            '.cookie-consent',
            '.popup',
            '.modal',
            '[class*="popup"]',
            '[class*="modal"]',
            '[id*="popup"]',
            '[id*="ad-"]',
            '[class*="ad-banner"]',
            '[class*="adsense"]'
        ];
        selectors.forEach(sel => {
            document.querySelectorAll(sel).forEach(el => {
                try { el.remove(); } catch (e) {}
            });
        });
        const style = document.createElement('style');
        style.innerHTML = `
            ins.adsbygoogle, iframe[id^="google_ads"], .widget.HTML, aside, .sidebar, footer, #footer, .popup, .modal {
                display: none !important;
                visibility: hidden !important;
                opacity: 0 !important;
                height: 0 !important;
                width: 0 !important;
                pointer-events: none !important;
            }
            body, .main-outer, .content-outer, .post-outer, .post-body {
                background: #ffffff !important;
                max-width: 100% !important;
                width: 100% !important;
                margin: 0 auto !important;
            }
        `;
        document.head.appendChild(style);
    }
    """

    browser = None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=["--no-sandbox", "--disable-dev-shm-usage"],
            )
            context = browser.new_context(
                viewport={"width": 1440, "height": 960},
                ignore_https_errors=True,
                locale="bn-BD",
                timezone_id="Asia/Dhaka",
                device_scale_factor=1,
            )
            page = context.new_page()
            page.set_default_timeout(25000)
            response = page.goto(target_url, wait_until="domcontentloaded", timeout=35000)
            page.wait_for_timeout(1800)

            if response is not None and response.status >= 400:
                print(f"ℹ️ Article screenshot skipped: HTTP {response.status}.")
                browser.close()
                browser = None
                return None
            if _is_cloudflare_or_bot_verification(page):
                print("⚠️ Cloudflare/bot verification detected. Screenshot skipped; fallback visuals will be used.")
                browser.close()
                browser = None
                return None

            try:
                page.locator("article, .post-body, .post-body-container, main").first.wait_for(
                    state="visible", timeout=7000
                )
            except Exception:
                pass
            if _is_cloudflare_or_bot_verification(page):
                print("⚠️ Verification/interstitial appeared during page load. Screenshot skipped.")
                browser.close()
                browser = None
                return None

            page.evaluate(cleanup_js)
            page.wait_for_timeout(350)
            page.screenshot(path=raw_png, full_page=True, animations="disabled")
            if _is_cloudflare_or_bot_verification(page):
                if os.path.exists(raw_png):
                    os.remove(raw_png)
                print("⚠️ Verification page detected after render. Screenshot discarded.")
                browser.close()
                browser = None
                return None
            browser.close()
            browser = None

        if not os.path.exists(raw_png) or os.path.getsize(raw_png) < 1024:
            return None

        _wrap_page_in_modern_browser_frame(raw_png, target_url, article_title, framed_png)
        if os.path.exists(raw_png):
            os.remove(raw_png)

        if not os.path.exists(framed_png) or os.path.getsize(framed_png) < 1024:
            return None

        _encode_smooth_scroll_browser_clip(framed_png, out_clip, duration=duration)
        if os.path.exists(framed_png):
            os.remove(framed_png)

        if os.path.exists(out_clip) and os.path.getsize(out_clip) > 1024:
            print("✅ Created ad-free HomeBDinfo live browser clip.")
            return out_clip
    except Exception as exc:
        print(f"Warning: HomeBDinfo live screenshot failed: {exc}")
        if browser is not None:
            try:
                browser.close()
            except Exception:
                pass
        for tmp_p in (raw_png, framed_png, out_clip):
            if os.path.exists(tmp_p):
                try:
                    os.remove(tmp_p)
                except Exception:
                    pass
    return None


def _is_intro_or_salam_only(text: str) -> bool:
    s = strip_visual_stage_directions(text).strip()
    if not s:
        return True
    if "?" in s:
        return True
    intro_patterns = [
        r"^(?:আসসালামু\s*আলাইকুম|সালাম|স্বাগতম|নমস্কার|আজকের\s*ভিডিওতে|আজকে\s*আমরা|ভিডিওটি\s*শুরু\s*করছি|আশা\s*করি\s*ভালো\s*আছেন)",
    ]
    if any(re.match(p, s, flags=re.IGNORECASE) for p in intro_patterns) and len(s.split()) <= 16:
        return True
    if len(s) < 16 or len(s.split()) <= 2:
        return True
    return False


def _extract_substantive_points(script: str, max_points: int = 24) -> List[str]:
    cleaned = clean_voiceover_script(script)
    clauses = [c["text"].strip() for c in split_clauses_for_tts(cleaned) if c.get("text", "").strip()]

    points: List[str] = []
    seen_norm = set()

    for cl in clauses:
        if _is_intro_or_salam_only(cl):
            continue
        norm_key = re.sub(r"[^\w\u0980-\u09FF]+", "", cl.lower())
        if not norm_key or norm_key in seen_norm:
            continue
        seen_norm.add(norm_key)
        points.append(cl)
        if len(points) >= max_points:
            break

    return points


def _build_card_subheadline(main_headline: str, points: List[str], clip_idx: int) -> str:
    joined = " ".join(points)
    topic_rules = [
        (["৬ মাস", "ছয় মাস", "৯ ধারা", "সময়সীমা", "সময়", "দিন", "তারিখ"], "সময়সীমা ও আইনি ধারা"),
        (["১৪৪", "১৪৫", "ফৌজদারি", "পুলিশ", "শান্তি", "শৃঙ্খলা"], "আইনশৃঙ্খলা ও প্রশাসনিক ব্যবস্থা"),
        (["জাল", "দলিল", "রেজিস্ট্রি", "বাতিল", "এজাহার", "থানা"], "নথি যাচাই ও আইনি প্রতিকার"),
        (["খতিয়ান", "পর্চা", "নামজারি", "মিউটেশন", "কাগজ", "নথি", "প্রমাণ"], "প্রয়োজনীয় নথি ও তথ্য যাচাই"),
        (["সার্ভে", "মাপ", "সাক্ষ্য", "প্রতিবেশী", "নোটিশ", "আইনজীবী"], "যাচাই-বাছাই ও আইনি পদক্ষেপ"),
        (["ই-নামজারি", "অনলাইন", "ডিজিটাল", "সীমানা", "সাইনবোর্ড", "চাষাবাদ"], "ডিজিটাল সেবা ও সুরক্ষা কৌশল"),
        (["আপস", "লেনদেন", "দেওয়ানি", "আদালত", "মালিকানা", "দখল"], "সমাধান, অধিকার ও করণীয়"),
    ]
    fallback_titles = [
        "মূল নির্দেশনা ও নিয়মাবলি",
        "প্রয়োজনীয় তথ্য ও যাচাই",
        "সতর্কতা ও করণীয় পদক্ষেপ",
        "বাস্তব সমাধান ও পরামর্শ",
        "গুরুত্বপূর্ণ দিকনির্দেশনা",
        "ভুল এড়িয়ে চলার উপায়",
    ]
    chosen = None
    for keys, sub_h in topic_rules:
        if any(k in joined for k in keys):
            chosen = sub_h
            break
    if not chosen:
        chosen = fallback_titles[clip_idx % len(fallback_titles)]
    chosen = re.sub(
        r"^(?:বিশেষ\s*প্রতিবেদন|মূল\s*পয়েন্ট|পয়েন্ট\s*#?\d*|হুক|ইন্ট্রো)\s*[:\-–—•|]*\s*",
        "",
        chosen,
        flags=re.IGNORECASE,
    ).strip()
    return chosen or "বাস্তব নির্দেশনা ও করণীয়"


def _shorten_card_point(point_text: str, max_words: int = 12) -> str:
    s = re.sub(r"https?://\S+", "", strip_visual_stage_directions(point_text)).strip()
    s = re.sub(r"\s+", " ", s)
    words = s.split()
    if len(words) <= max_words:
        return s
    trimmed = " ".join(words[:max_words]).rstrip("،,;:—–-")
    return f"{trimmed}।"


def create_dynamic_topic_graphic_clip(
    headline: str,
    bullet_points: List[str],
    work_dir: str,
    clip_idx: int,
    duration: int = 8,
    bg_footage_clip: Optional[str] = None,
) -> Optional[str]:
    try:
        card_frames_dir = os.path.join(work_dir, f"tv_card_frames_{clip_idx}")
        os.makedirs(card_frames_dir, exist_ok=True)
        clip_mp4 = os.path.join(work_dir, f"motion_card_16x9_{clip_idx}.mp4")

        safe_dur = max(3, int(duration))
        anim_fps = 12
        n_frames = max(1, safe_dur * anim_fps)

        layout_mode = clip_idx % 4
        card_domain = _detect_topic_domain(headline, " ".join(bullet_points), "")
        accent_by_domain = {
            "land_law": (180, 120, 45),             # deed / land-record amber
            "government_services": (22, 163, 74),  # HomeBD green
            "travel_passport": (14, 116, 144),     # travel teal
            "health_family": (13, 148, 136),       # calm medical teal
            "agriculture": (101, 145, 45),         # agriculture green
            "business": (37, 99, 235),             # business blue
            "finance_govt": (37, 99, 235),         # finance blue
            "technology": (79, 70, 229),           # technology indigo
            "lifestyle": (194, 91, 54),             # warm lifestyle terracotta
            "education_career": (124, 58, 237),    # education violet
            "islam": (20, 120, 85),                # deep green
            "general_info": (22, 163, 74),
        }
        card_accent = accent_by_domain.get(card_domain, (22, 163, 74))

        base_bg = _build_cinematic_backdrop_16x9(bg_footage_clip, work_dir)
        veil_alpha = 148 if layout_mode == 1 else 78
        veil_col = (15, 23, 42, veil_alpha) if layout_mode == 1 else (255, 255, 255, veil_alpha)
        veil = Image.new("RGBA", (VIDEO_WIDTH, VIDEO_HEIGHT), veil_col)
        backdrop = Image.alpha_composite(base_bg, veil)
        base_bg.close()
        veil.close()

        pip_frames = _extract_animated_frames_from_clip(
            bg_footage_clip,
            work_dir=work_dir,
            target_count=min(16, max(4, n_frames // 2)),
            out_w=640,
            out_h=380,
            prefix=f"card_pip_{clip_idx}",
        )

        clean_head = _build_card_subheadline(headline, bullet_points, clip_idx)
        bn_h = find_font(BENGALI_FONT_PATHS, 46)
        en_h = find_font(LATIN_FONT_PATHS, 42)
        bn_pt = find_font(BENGALI_FONT_PATHS, 34)
        en_pt = find_font(LATIN_FONT_PATHS, 32)

        probe_draw = ImageDraw.Draw(backdrop)
        h_lines = wrap_text_by_pixel(probe_draw, clean_head, bn_h, en_h, 1120)[:2]

        valid_pts = []
        seen_pt = set()
        for p in bullet_points:
            sp = _shorten_card_point(p, max_words=11)
            if _is_intro_or_salam_only(sp):
                continue
            pkey = re.sub(r"[^\w\u0980-\u09FF]+", "", sp.lower())
            if not pkey or pkey in seen_pt:
                continue
            seen_pt.add(pkey)
            valid_pts.append(sp)
            if len(valid_pts) >= 2:
                break

        for f_i in range(n_frames):
            t_sec = f_i / float(anim_fps)
            prog = min(1.0, max(0.0, t_sec / max(0.5, float(safe_dur))))
            e_panel = _smooth_ease_out(min(1.0, t_sec / 0.70))
            e_head = _smooth_ease_out(max(0.0, min(1.0, (t_sec - 0.18) / 0.52)))
            e_pt1 = _smooth_ease_out(max(0.0, min(1.0, (t_sec - 0.42) / 0.52)))
            e_pt2 = _smooth_ease_out(max(0.0, min(1.0, (t_sec - 0.82) / 0.52)))
            pt_eases = [e_pt1, e_pt2]

            orb_drift = int(18 * math.sin(2.0 * math.pi * t_sec * 0.45))
            frame = backdrop.copy()
            orb_layer = Image.new("RGBA", (VIDEO_WIDTH, VIDEO_HEIGHT), (0, 0, 0, 0))
            odraw = ImageDraw.Draw(orb_layer)
            odraw.ellipse([120 + orb_drift, 90, 340 + orb_drift, 310], fill=(*card_accent, 34))
            odraw.ellipse([VIDEO_WIDTH - 360 - orb_drift, VIDEO_HEIGHT - 320, VIDEO_WIDTH - 120 - orb_drift, VIDEO_HEIGHT - 80], fill=(*card_accent, 36))
            orb_layer = orb_layer.filter(ImageFilter.GaussianBlur(radius=22))
            frame = Image.alpha_composite(frame, orb_layer)
            orb_layer.close()

            pip_im = pip_frames[f_i % len(pip_frames)] if pip_frames else None
            y_off = int((1.0 - e_panel) * 76)

            if layout_mode == 0:
                fx0, fy0, fx1, fy1 = 96, 170 + y_off, 736, VIDEO_HEIGHT - 170 + y_off
                cx0, cy0, cx1, cy1 = 768, 170 + y_off, VIDEO_WIDTH - 96, VIDEO_HEIGHT - 170 + y_off

                frame = _draw_soft_drop_shadow(frame, fx0, fy0, fx1, fy1, radius=28, offset_y=12, shadow_alpha=46)
                frame = _draw_soft_drop_shadow(frame, cx0, cy0, cx1, cy1, radius=28, offset_y=12, shadow_alpha=46)
                draw = ImageDraw.Draw(frame)

                fw, fh = fx1 - fx0, fy1 - fy0
                draw.rounded_rectangle([fx0, fy0, fx1, fy1], radius=28, fill=(15, 23, 42, 255), outline=(255, 255, 255, 220), width=3)
                if pip_im is not None:
                    resized_pip = pip_im.resize((fw - 16, fh - 16), Image.Resampling.LANCZOS)
                    mask = Image.new("L", (fw - 16, fh - 16), 0)
                    mdraw = ImageDraw.Draw(mask)
                    mdraw.rounded_rectangle([0, 0, fw - 17, fh - 17], radius=22, fill=255)
                    frame.paste(resized_pip, (fx0 + 8, fy0 + 8), mask)
                    resized_pip.close()
                    mask.close()
                    draw = ImageDraw.Draw(frame)

                bar_w = int((fw - 56) * prog)
                draw.rounded_rectangle([fx0 + 28, fy1 - 30, fx1 - 28, fy1 - 20], radius=5, fill=(255, 255, 255, 80))
                if bar_w > 6:
                    draw.rounded_rectangle([fx0 + 28, fy1 - 30, fx0 + 28 + bar_w, fy1 - 20], radius=5, fill=(74, 222, 128, 245))

                draw.rounded_rectangle([cx0, cy0, cx1, cy1], radius=28, fill=(255, 255, 255, 250), outline=(203, 213, 225, 255), width=2)
                draw.rounded_rectangle([cx0 + 24, cy0 + 26, cx1 - 24, cy0 + 34], radius=4, fill=(226, 232, 240, 255))
                draw.rounded_rectangle([cx0 + 24, cy0 + 26, cx0 + 24 + int((cx1 - cx0 - 48) * max(0.15, prog)), cy0 + 34], radius=4, fill=(22, 163, 74, 255))

                cur_y = cy0 + 56 + int((1.0 - e_head) * 12)
                for hl in h_lines:
                    render_two_tone_text_line(draw, cx0 + 42, cur_y, hl, bn_h, en_h, base_fill=(15, 23, 42, 255))
                    cur_y += 58

                draw.line([(cx0 + 42, cur_y + 12), (cx1 - 42, cur_y + 12)], fill=(226, 232, 240, 255), width=2)
                cur_y += 34

                for idx_p, pt in enumerate(valid_pts):
                    ep = pt_eases[idx_p % len(pt_eases)]
                    slide_x = int((1.0 - ep) * 64)
                    plines = wrap_text_by_pixel(draw, pt, bn_pt, en_pt, (cx1 - cx0) - 135)[:2]
                    _draw_green_checkmark(draw, cx0 + 58 + slide_x, cur_y + 22, size=18)
                    for pl in plines:
                        render_two_tone_text_line(draw, cx0 + 92 + slide_x, cur_y, pl, bn_pt, en_pt, base_fill=(30, 41, 59, 255))
                        cur_y += 46
                    cur_y += 18

            elif layout_mode == 1:
                cx0, cy0, cx1, cy1 = 110, 155 + y_off, VIDEO_WIDTH - 110, VIDEO_HEIGHT - 155 + y_off
                frame = _draw_soft_drop_shadow(frame, cx0, cy0, cx1, cy1, radius=32, offset_y=14, shadow_alpha=60)
                draw = ImageDraw.Draw(frame)
                draw.rounded_rectangle([cx0, cy0, cx1, cy1], radius=32, fill=(15, 23, 42, 246), outline=(*card_accent, 200), width=2)
                draw.rounded_rectangle([cx0 + 20, cy0 + 28, cx0 + 32, cy1 - 28], radius=6, fill=(*card_accent, 255))

                text_col_max_w = (cx1 - cx0) - 620
                cur_y = cy0 + 52 + int((1.0 - e_head) * 12)
                for hl in wrap_text_by_pixel(draw, clean_head, bn_h, en_h, text_col_max_w)[:2]:
                    render_two_tone_text_line(draw, cx0 + 64, cur_y, hl, bn_h, en_h, base_fill=(255, 255, 255, 255))
                    cur_y += 58

                cur_y += 22
                for idx_p, pt in enumerate(valid_pts):
                    ep = pt_eases[idx_p % len(pt_eases)]
                    slide_x = int((1.0 - ep) * 58)
                    plines = wrap_text_by_pixel(draw, pt, bn_pt, en_pt, text_col_max_w - 60)[:2]
                    _draw_green_checkmark(draw, cx0 + 78 + slide_x, cur_y + 22, size=18)
                    for pl in plines:
                        render_two_tone_text_line(draw, cx0 + 112 + slide_x, cur_y, pl, bn_pt, en_pt, base_fill=(241, 245, 249, 255))
                        cur_y += 46
                    cur_y += 18

                px0, py0, px1, py1 = cx1 - 510, cy0 + 76, cx1 - 44, cy1 - 76
                pw, ph = px1 - px0, py1 - py0
                draw.rounded_rectangle([px0 - 3, py0 - 3, px1 + 3, py1 + 3], radius=24, outline=(74, 222, 128, 220), width=3)
                if pip_im is not None:
                    rpip = pip_im.resize((pw, ph), Image.Resampling.LANCZOS)
                    pmask = Image.new("L", (pw, ph), 0)
                    pdraw = ImageDraw.Draw(pmask)
                    pdraw.rounded_rectangle([0, 0, pw - 1, ph - 1], radius=22, fill=255)
                    frame.paste(rpip, (px0, py0), pmask)
                    rpip.close()
                    pmask.close()

            elif layout_mode == 2:
                bx0, by0, bx1, by1 = 120, 110 + y_off, VIDEO_WIDTH - 120, 350 + y_off
                cx0, cy0, cx1, cy1 = 120, 375 + y_off, VIDEO_WIDTH - 120, VIDEO_HEIGHT - 120 + y_off
                frame = _draw_soft_drop_shadow(frame, bx0, by0, bx1, by1, radius=24, offset_y=10, shadow_alpha=40)
                frame = _draw_soft_drop_shadow(frame, cx0, cy0, cx1, cy1, radius=28, offset_y=12, shadow_alpha=44)
                draw = ImageDraw.Draw(frame)

                bw, bh = bx1 - bx0, by1 - by0
                draw.rounded_rectangle([bx0, by0, bx1, by1], radius=24, fill=(15, 23, 42, 255))
                if pip_im is not None:
                    rpip = pip_im.resize((bw - 12, bh - 12), Image.Resampling.LANCZOS)
                    pmask = Image.new("L", (bw - 12, bh - 12), 0)
                    pdraw = ImageDraw.Draw(pmask)
                    pdraw.rounded_rectangle([0, 0, bw - 13, bh - 13], radius=20, fill=255)
                    frame.paste(rpip, (bx0 + 6, by0 + 6), pmask)
                    rpip.close()
                    pmask.close()
                    draw = ImageDraw.Draw(frame)

                draw.rounded_rectangle([cx0, cy0, cx1, cy1], radius=28, fill=(255, 255, 255, 252), outline=(203, 213, 225, 255), width=2)
                cur_y = cy0 + 36 + int((1.0 - e_head) * 10)
                for hl in wrap_text_by_pixel(draw, clean_head, bn_h, en_h, (cx1 - cx0) - 120)[:1]:
                    hw = measure_mixed_text_width(draw, hl, bn_h, en_h)
                    render_two_tone_text_line(draw, (VIDEO_WIDTH - hw) // 2, cur_y, hl, bn_h, en_h, base_fill=(15, 23, 42, 255))
                    cur_y += 58

                cur_y += 14
                for idx_p, pt in enumerate(valid_pts):
                    ep = pt_eases[idx_p % len(pt_eases)]
                    slide_x = int((1.0 - ep) * 58)
                    plines = wrap_text_by_pixel(draw, pt, bn_pt, en_pt, (cx1 - cx0) - 180)[:2]
                    _draw_green_checkmark(draw, cx0 + 76 + slide_x, cur_y + 22, size=18)
                    for pl in plines:
                        render_two_tone_text_line(draw, cx0 + 110 + slide_x, cur_y, pl, bn_pt, en_pt, base_fill=(30, 41, 59, 255))
                        cur_y += 46
                    cur_y += 14

            else:
                cx0, cy0, cx1, cy1 = 105, 165 + y_off, VIDEO_WIDTH - 105, VIDEO_HEIGHT - 165 + y_off
                frame = _draw_soft_drop_shadow(frame, cx0, cy0, cx1, cy1, radius=30, offset_y=12, shadow_alpha=46)
                draw = ImageDraw.Draw(frame)
                draw.rounded_rectangle([cx0, cy0, cx1, cy1], radius=30, fill=(255, 255, 255, 250), outline=(*card_accent, 210), width=2)

                left_w = (cx1 - cx0) - 590
                cur_y = cy0 + 46 + int((1.0 - e_head) * 10)
                for hl in wrap_text_by_pixel(draw, clean_head, bn_h, en_h, left_w)[:2]:
                    render_two_tone_text_line(draw, cx0 + 48, cur_y, hl, bn_h, en_h, base_fill=(15, 23, 42, 255))
                    cur_y += 56

                cur_y += 18
                for idx_p, pt in enumerate(valid_pts):
                    ep = pt_eases[idx_p % len(pt_eases)]
                    slide_x = int((1.0 - ep) * 58)
                    plines = wrap_text_by_pixel(draw, pt, bn_pt, en_pt, left_w - 50)[:2]
                    _draw_green_checkmark(draw, cx0 + 62 + slide_x, cur_y + 22, size=18)
                    for pl in plines:
                        render_two_tone_text_line(draw, cx0 + 96 + slide_x, cur_y, pl, bn_pt, en_pt, base_fill=(30, 41, 59, 255))
                        cur_y += 46
                    cur_y += 16

                px0, py0, px1, py1 = cx1 - 505, cy0 + 68, cx1 - 42, cy1 - 68
                pw, ph = px1 - px0, py1 - py0
                draw.rounded_rectangle([px0 - 3, py0 - 3, px1 + 3, py1 + 3], radius=24, outline=(22, 163, 74, 210), width=3)
                if pip_im is not None:
                    rpip = pip_im.resize((pw, ph), Image.Resampling.LANCZOS)
                    pmask = Image.new("L", (pw, ph), 0)
                    pdraw = ImageDraw.Draw(pmask)
                    pdraw.rounded_rectangle([0, 0, pw - 1, ph - 1], radius=22, fill=255)
                    frame.paste(rpip, (px0, py0), pmask)
                    rpip.close()
                    pmask.close()

            fp = os.path.join(card_frames_dir, f"cframe_{f_i:04d}.png")
            frame.convert("RGB").save(fp, "PNG")
            del frame, draw

        for pf in pip_frames:
            pf.close()
        backdrop.close()

        subprocess.run(
            [
                "ffmpeg", "-y", "-threads", "2",
                "-framerate", str(anim_fps),
                "-i", os.path.join(card_frames_dir, "cframe_%04d.png"),
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                "-pix_fmt", "yuv420p", "-r", str(FPS), "-t", f"{safe_dur:.2f}", clip_mp4,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        for fn in os.listdir(card_frames_dir):
            fp = os.path.join(card_frames_dir, fn)
            if os.path.exists(fp):
                os.remove(fp)
        if os.path.exists(card_frames_dir):
            os.rmdir(card_frames_dir)
        gc.collect()

        return clip_mp4 if (os.path.exists(clip_mp4) and os.path.getsize(clip_mp4) > 1024) else None
    except Exception as exc:
        print(f"Warning: dynamic topic graphic clip error: {exc}")
        return None


def create_cinematic_scene_clip(
    title: str,
    focus_text: str,
    work_dir: str,
    scene_idx: int,
    duration: int = 7,
    bg_footage_clip: Optional[str] = None,
) -> Optional[str]:
    """Render a moving cinematic scene with a readable animated information card.

    When relevant stock footage is available it remains moving behind the card;
    otherwise a topic-coloured motion background is used. Existing call signature
    is intentionally preserved for compatibility with the production pipeline.
    """
    try:
        overlay_png = os.path.join(work_dir, f"cinematic_scene_overlay_{scene_idx}.png")
        scene_mp4 = os.path.join(work_dir, f"cinematic_scene_{scene_idx}.mp4")
        safe_dur = max(0.75, float(duration))

        domain = _detect_topic_domain(title, focus_text, "")
        if domain == "land_law":
            palettes = [((15, 23, 42), (20, 83, 45), (34, 197, 94)), ((30, 41, 59), (120, 53, 15), (245, 158, 11))]
        elif domain == "health_family":
            palettes = [((15, 23, 42), (13, 148, 136), (45, 212, 191)), ((30, 41, 59), (157, 23, 77), (244, 114, 182))]
        elif domain == "finance_govt":
            palettes = [((15, 23, 42), (30, 58, 138), (96, 165, 250)), ((17, 24, 39), (20, 83, 45), (74, 222, 128))]
        else:
            palettes = [((15, 23, 42), (30, 58, 138), (59, 130, 246)), ((17, 24, 39), (20, 83, 45), (34, 197, 94)), ((24, 24, 27), (120, 53, 15), (245, 158, 11))]
        c_top, c_bot, c_acc = palettes[scene_idx % len(palettes)]

        # Transparent overlay: cinematic glass panel, topic label, narration card.
        card = Image.new("RGBA", (VIDEO_WIDTH, VIDEO_HEIGHT), (0, 0, 0, 0))
        draw = ImageDraw.Draw(card)
        draw.rounded_rectangle([118, 118, VIDEO_WIDTH - 118, VIDEO_HEIGHT - 118], radius=38,
                               outline=(255, 255, 255, 52), width=3)
        draw.rounded_rectangle([145, 292, VIDEO_WIDTH - 145, 846], radius=38,
                               fill=(5, 12, 27, 202), outline=(255, 255, 255, 70), width=2)
        draw.rounded_rectangle([145, 292, 164, 846], radius=8, fill=(*c_acc, 255))

        scene_tag = _shorten_card_point(title, max_words=9) or BRAND_NAME
        bn_tag = find_font(BENGALI_FONT_PATHS, 27)
        en_tag = find_font(LATIN_FONT_PATHS, 25)
        tag_w = measure_mixed_text_width(draw, scene_tag, bn_tag, en_tag)
        pill_w = min(VIDEO_WIDTH - 320, max(390, tag_w + 74))
        pill_x = (VIDEO_WIDTH - pill_w) // 2
        draw.rounded_rectangle([pill_x, 190, pill_x + pill_w, 250], radius=28,
                               fill=(*c_acc, 238), outline=(255, 255, 255, 95), width=2)
        render_mixed_text_line(draw, (VIDEO_WIDTH - tag_w) // 2, 204, scene_tag,
                               bn_tag, en_tag, fill=(255, 255, 255, 255))

        # Generic section kicker removed; lead with the actual topic text.
        bn_f = find_font(BENGALI_FONT_PATHS, 49)
        en_f = find_font(LATIN_FONT_PATHS, 44)
        clean_focus = re.sub(r"\\s+", " ", str(focus_text or title)).strip()
        if len(clean_focus) > 330:
            clean_focus = clean_focus[:327].rsplit(" ", 1)[0] + "…"
        lines = wrap_text_by_pixel(draw, clean_focus, bn_f, en_f, VIDEO_WIDTH - 500)[:5]
        text_block_h = len(lines) * 72
        cur_y = max(350, 569 - text_block_h // 2)
        for line in lines:
            render_two_tone_text_line(draw, 220, cur_y, line, bn_f, en_f,
                                      base_fill=(255, 255, 255, 255),
                                      stroke_width=1, stroke_fill=(0, 0, 0, 120))
            cur_y += 72

        footer_font = find_font(BENGALI_FONT_PATHS, 22)
        draw.text((VIDEO_WIDTH - 500, 884), BRAND_NAME,
                  font=footer_font, fill=(235, 245, 255, 220))
        card.save(overlay_png, "PNG")
        card.close()

        if bg_footage_clip and os.path.isfile(bg_footage_clip) and os.path.getsize(bg_footage_clip) > 1024:
            # Keep the stock footage moving. The card fades in over the scene.
            vf = (
                f"[0:v]scale={VIDEO_WIDTH}:{VIDEO_HEIGHT}:force_original_aspect_ratio=increase,"
                f"crop={VIDEO_WIDTH}:{VIDEO_HEIGHT},fps={FPS},"
                f"eq=brightness=-0.10:contrast=1.10:saturation=1.08,"
                f"drawbox=x=0:y=0:w=iw:h=ih:color=#07111F@0.28:t=fill[bg];"
                f"[1:v]format=rgba,fade=t=in:st=0:d=0.55:alpha=1[card];"
                f"[bg][card]overlay=x='-90*(1-min(t/0.55,1))':y=0:eval=frame:format=auto,"
                f"drawbox=x=0:y=ih-8:w='iw*(t/{safe_dur:.3f})':h=8:color=#22C55E@0.95:t=fill,"
                f"format=yuv420p[v]"
            )
            subprocess.run([
                "ffmpeg", "-y", "-threads", "2", "-stream_loop", "-1", "-i", bg_footage_clip,
                "-loop", "1", "-i", overlay_png, "-filter_complex", vf,
                "-map", "[v]", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
                "-pix_fmt", "yuv420p", "-r", str(FPS), "-t", f"{safe_dur:.3f}", scene_mp4,
            ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            # Graphic-only fallback still has an animated camera move and card fade.
            bg = Image.new("RGBA", (VIDEO_WIDTH, VIDEO_HEIGHT), (*c_top, 255))
            bgd = ImageDraw.Draw(bg)
            for y in range(0, VIDEO_HEIGHT, 4):
                t = y / float(VIDEO_HEIGHT)
                col = tuple(int(c_top[i] + (c_bot[i] - c_top[i]) * t) for i in range(3)) + (255,)
                bgd.rectangle([0, y, VIDEO_WIDTH, y + 4], fill=col)
            glow = Image.new("RGBA", (VIDEO_WIDTH, VIDEO_HEIGHT), (0, 0, 0, 0))
            gd = ImageDraw.Draw(glow)
            ox = 360 if scene_idx % 2 == 0 else VIDEO_WIDTH - 360
            gd.ellipse([ox - 500, 80, ox + 500, 1080], fill=(*c_acc, 70))
            glow = glow.filter(ImageFilter.GaussianBlur(radius=55))
            bg = Image.alpha_composite(bg, glow)
            overlay = Image.open(overlay_png).convert("RGBA")
            bg = Image.alpha_composite(bg, overlay)
            bg_path = os.path.join(work_dir, f"cinematic_scene_bg_{scene_idx}.png")
            bg.convert("RGB").save(bg_path, "PNG")
            bg.close(); glow.close(); overlay.close()
            _encode_lightweight_motion_clip_16x9(bg_path, scene_mp4, duration=safe_dur)
            try:
                os.remove(bg_path)
            except Exception:
                pass

        try:
            os.remove(overlay_png)
        except Exception:
            pass
        return scene_mp4 if (os.path.isfile(scene_mp4) and os.path.getsize(scene_mp4) > 1024) else None
    except Exception as exc:
        print(f"Warning: cinematic card scene {scene_idx} failed: {exc}")
        return None


def _build_fallback_infographic_clips(
    title: str,
    script: str,
    work_dir: str,
    seed_clip: Optional[str],
    min_count: int = 3,
) -> List[str]:
    substantive_pts = _extract_substantive_points(script, max_points=15)
    if not substantive_pts:
        substantive_pts = [
            f"{title} সম্পর্কিত মূল নির্দেশনা ও নিয়মাবলি",
            "প্রয়োজনীয় কাগজপত্র, তথ্য ও যোগ্যতা যাচাই করুন",
            "নির্ধারিত ধাপ ও সময়সীমা অনুযায়ী আবেদন সম্পন্ন করুন",
        ]

    clips: List[str] = []
    total_groups = max(min_count, math.ceil(len(substantive_pts) / 2))
    total_groups = min(total_groups, 6)

    for g_idx in range(total_groups):
        start_i = (g_idx * 2) % len(substantive_pts)
        group_pts = substantive_pts[start_i : start_i + 2]
        if len(group_pts) < 2 and len(substantive_pts) >= 2:
            extra = [x for x in substantive_pts if x not in group_pts]
            group_pts.extend(extra[: 2 - len(group_pts)])
        card_clip = create_dynamic_topic_graphic_clip(
            headline=title,
            bullet_points=group_pts,
            work_dir=work_dir,
            clip_idx=100 + g_idx,
            duration=8,
            bg_footage_clip=seed_clip,
        )
        if card_clip:
            clips.append(card_clip)
    return clips


def _derive_search_keywords(keywords: str, title: str, script: str) -> List[str]:
    """Return topic-specific stock-footage searches; avoid generic unrelated filler."""
    domain = _detect_topic_domain(title, script, keywords)
    curated = {
        "land_law": [
            "Bangladesh land surveyor measuring plot boundary with survey equipment",
            "Bangladesh mouza cadastral land map close up on table",
            "Bangladesh land deed registration papers official document close up",
            "Bangladesh land office citizen service counter paperwork",
            "lawyer and client reviewing property ownership documents office",
            "judge courtroom legal hearing gavel law books",
            "rural land boundary fence field Bangladesh aerial view",
            "person checking land record map and documents at desk",
            "court building exterior Bangladesh justice",
        ],
        "government_services": [
            "Bangladesh government citizen service center people receiving service",
            "Bangladesh official application form filling at service desk",
            "Bangladesh national identity card document verification close up",
            "Bangladesh birth registration certificate official paperwork",
            "Bangladesh government office computer operator helping citizen",
            "person submitting online government application on laptop",
            "Bangladesh passport office queue service counter",
            "official document stamp signature verification close up",
        ],
        "travel_passport": [
            "Bangladesh airport international departure terminal travelers luggage",
            "passport visa immigration document inspection close up",
            "airplane takeoff runway golden hour cinematic",
            "Bangladesh scenic tourism river hills beach aerial travel",
            "traveler checking in at airport counter passport",
            "train journey Bangladesh countryside window view",
            "hotel reception traveler check in suitcase",
            "family tourists exploring destination travel footage",
        ],
        "health_family": [
            "doctor explaining medical report to patient clinic consultation",
            "Bangladesh family healthcare doctor consultation clinic",
            "healthy meal preparation fresh vegetables home kitchen",
            "parent caring for child at home natural lifestyle",
            "pharmacist explaining medicine at pharmacy counter",
            "medical professional checking patient blood pressure",
        ],
        "agriculture": [
            "Bangladesh farmer working green paddy field cinematic",
            "close up rice crop golden paddy field Bangladesh",
            "agricultural officer inspecting crops with farmer",
            "Bangladesh vegetable farming irrigation rural field",
            "dairy farmer feeding cattle clean farm",
            "farmer examining crop leaves in field close up",
            "rural Bangladesh agricultural harvest workers",
        ],
        "business": [
            "Bangladesh small business owner serving customer retail shop",
            "Bangladesh ecommerce seller packing online orders",
            "small business owner checking digital payment smartphone",
            "trade license business registration paperwork desk",
            "entrepreneur discussing business plan with colleague",
            "local shop owner managing inventory and sales",
        ],
        "finance_govt": [
            "Bangladesh bank customer service counter transaction",
            "person preparing income tax return documents calculator",
            "accountant reviewing financial statements calculator desk",
            "mobile banking transaction smartphone close up",
            "bank officer explaining account documents to customer",
            "person signing financial paperwork at office",
        ],
        "technology": [
            "person using smartphone digital app close up",
            "software developer working on computer multiple screens",
            "Bangladesh mobile phone user digital service",
            "computer network data center server room",
            "person setting up smartphone security settings",
            "digital payment contactless phone transaction",
        ],
        "lifestyle": [
            "Bangladeshi home cooking fresh meal kitchen cinematic",
            "family preparing traditional food at home",
            "home organization cleaning daily routine",
            "fresh seasonal fruits vegetables market close up",
            "person gardening plants balcony home lifestyle",
            "family spending relaxed time at home",
        ],
        "education_career": [
            "Bangladesh student preparing for examination at desk",
            "teacher explaining lesson in classroom Bangladesh",
            "graduate attending job interview office",
            "student using computer for online admission application",
            "career counseling student professional discussion",
        ],
        "islam": [
            "mosque architecture peaceful morning Bangladesh",
            "person reading Quran on wooden rehal respectful setting",
            "Islamic geometric architecture detail mosque interior",
            "family preparing iftar table Ramadan Bangladesh",
            "prayer hall mosque wide peaceful shot",
        ],
        "general_info": [
            "Bangladesh citizen using public information service office",
            "person researching official information on laptop desk",
            "Bangladesh city daily life street documentary",
            "close up hands reviewing important paperwork",
            "professional explaining information to customer office",
        ],
    }
    # Keep the strongest domain-specific searches first. Only add a few explicit,
    # meaningful phrases from the supplied scene plan; never add generic filler.
    queries = list(curated.get(domain, curated["general_info"]))
    extras = []
    for raw in re.split(r"[\n,;|]+", str(keywords or "")):
        item = re.sub(r"\s+", " ", raw).strip(" -•#")
        if 8 <= len(item) <= 72 and re.search(r"[\u0980-\u09FF]", item):
            # Bengali phrases are not reliable stock-search queries; retain only
            # short named subjects after translating via the curated domain list.
            continue
        if 8 <= len(item) <= 72 and re.search(r"[A-Za-z]", item):
            low = item.lower()
            if not any(x in low for x in ("http", "#", "scene", "voiceover", "hook")):
                extras.append(item)
    for item in extras[:2]:
        if item not in queries:
            queries.append(item)
    return queries[:9]

def _is_greenscreen_or_irrelevant_clip(clip_path: str, work_dir: str) -> bool:
    if not clip_path or not os.path.exists(clip_path):
        return True
    try:
        for t_off in (0.4, 1.5, 3.0):
            im = _extract_clip_frame(clip_path, work_dir, offset_sec=t_off)
            if im is None:
                continue
            rgb = im.convert("RGB")
            w, h = rgb.size
            px = rgb.load()
            green_pixels = 0
            sampled = 0
            for y in range(0, h, 16):
                for x in range(0, w, 16):
                    r, g, b = px[x, y]
                    sampled += 1
                    if g > 145 and (g - r) > 55 and (g - b) > 45:
                        green_pixels += 1
            im.close()
            if sampled > 0 and (green_pixels / sampled) > 0.28:
                return True
    except Exception:
        pass
    return False


def _expand_diverse_stock_queries(keywords: str, title: str, script: str) -> List[str]:
    domain = _detect_topic_domain(title, script, keywords)
    base_list = _derive_search_keywords(keywords, title, script)
    domain_extras = {
        "land_law": ["law office desk", "property deed contract", "government office documents", "lawyer consultation"],
        "health_family": ["doctor patient care", "parenting child home", "warm blanket indoor", "healthy meal table"],
        "travel_passport": ["travel planning desk", "boarding pass airport", "journey road view"],
        "finance_govt": ["accounting ledger desk", "office paperwork review", "calculator budget notes"],
        "education_career": ["library books study", "writing exam notes", "teacher student desk"],
        "general_info": ["reading notes desk", "calm office workspace", "everyday life home"],
    }
    for ex in domain_extras.get(domain, []):
        if ex not in base_list:
            base_list.append(ex)
    return base_list[:9]


def _create_animated_motion_graphic_footage_fallback(
    title: str,
    script: str,
    work_dir: str,
    count: int = 4,
) -> List[str]:
    out_clips: List[str] = []
    pts = _extract_substantive_points(script, max_points=max(4, count * 2))
    if not pts:
        pts = [f"{title} — সঠিক নিয়ম ও বাস্তব নির্দেশনা"]

    for idx in range(count):
        focus = pts[idx % len(pts)]
        c_clip = create_cinematic_scene_clip(
            title=title,
            focus_text=focus,
            work_dir=work_dir,
            scene_idx=20 + idx,
            duration=6,
            bg_footage_clip=None,
        )
        if c_clip and os.path.exists(c_clip):
            out_clips.append(c_clip)
    return out_clips


def download_relevant_stock_clips(keywords: str, work_dir: str, max_clips: int = 6, title: str = "", script: str = "") -> List[str]:
    if max_clips <= 0:
        return []

    prioritized_clips: List[str] = []
    live_shot_clip = capture_homebdinfo_adfree_screenshot_clip(
        title=title, keywords=keywords, script=script, work_dir=work_dir, duration=9
    )
    if live_shot_clip:
        anim_live = create_motion_footage_clip(live_shot_clip, work_dir, clip_idx=90, duration=8)
        prioritized_clips.append(anim_live or live_shot_clip)

    remaining_slots = max(0, max_clips - len(prioritized_clips))
    pixabay_key = os.environ.get("PIXABAY_API_KEY", "").strip()
    pexels_key = os.environ.get("PEXELS_API_KEY", "").strip()

    kw_list = _expand_diverse_stock_queries(keywords, title, script)
    banned_tags = {
        "animal", "monkey", "baboon", "ape", "fire", "flame", "wildfire",
        "dog", "cat", "bird", "insect", "spider", "snake", "skull", "blood",
        "teddy", "bear", "toy", "plush", "doll", "music", "musical", "note", "notes",
        "snow", "winter storm", "blizzard", "frost", "ice", "mug", "pour", "pouring", "water",
        "green screen", "greenscreen", "chroma", "chromakey", "cartoon", "animation",
        "skeleton", "x-ray", "xray", "mri", "ct scan", "heart", "ecg", "ekg", "cardiogram", "pulse", "monitor", "hospital bed",
        "bitcoin", "crypto", "cryptocurrency", "blockchain", "hacker", "cyber", "matrix", "chess", "checkmate",
        "casino", "poker", "lottery", "neon", "abstract", "3d render", "futuristic", "sci-fi", "space", "galaxy", "drone", "concert", "party"
    }

    downloaded: List[str] = []
    seen_ids = set()

    if pixabay_key and remaining_slots > 0:
        for kw in kw_list:
            if len(downloaded) >= remaining_slots:
                break
            try:
                url = (
                    f"https://pixabay.com/api/videos/?key={pixabay_key}"
                    f"&q={requests.utils.quote(kw)}&order=popular&per_page=6&page={random.randint(1, 5)}&safesearch=true"
                )
                resp = requests.get(url, timeout=20).json()
                hits = resp.get("hits", [])
                for hit in hits:
                    if len(downloaded) >= remaining_slots:
                        break
                    vid_id = f"pb_{hit.get('id')}"
                    if vid_id in seen_ids:
                        continue
                    tags_str = str(hit.get("tags", "")).lower()
                    if any(b in tags_str for b in banned_tags):
                        continue
                    videos = hit.get("videos", {})
                    vid_info = videos.get("large") or videos.get("medium") or videos.get("small")
                    if vid_info and vid_info.get("url"):
                        raw_p = os.path.join(work_dir, f"raw_stock_16x9_{len(downloaded)}.mp4")
                        norm_p = os.path.join(work_dir, f"norm_stock_16x9_{len(downloaded)}.mp4")
                        v_data = requests.get(vid_info["url"], timeout=45).content
                        with open(raw_p, "wb") as f:
                            f.write(v_data)
                        del v_data

                        subprocess.run(
                            [
                                "ffmpeg", "-y", "-threads", "2", "-i", raw_p,
                                "-vf", (
                                    f"scale={VIDEO_WIDTH}:{VIDEO_HEIGHT}:force_original_aspect_ratio=increase,"
                                    f"crop={VIDEO_WIDTH}:{VIDEO_HEIGHT},"
                                    f"eq=brightness=0.02:contrast=1.06:saturation=1.05,format=yuv420p"
                                ),
                                "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-r", str(FPS),
                                "-t", "6", norm_p,
                            ],
                            check=True,
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                        )
                        if os.path.exists(raw_p):
                            os.remove(raw_p)
                        if os.path.exists(norm_p) and os.path.getsize(norm_p) > 1024:
                            if _is_greenscreen_or_irrelevant_clip(norm_p, work_dir):
                                try:
                                    os.remove(norm_p)
                                except Exception:
                                    pass
                            else:
                                motion_norm = create_motion_footage_clip(norm_p, work_dir, clip_idx=len(downloaded), duration=6)
                                downloaded.append(motion_norm or norm_p)
                                seen_ids.add(vid_id)
                        gc.collect()
            except Exception as exc:
                print(f"Warning: Pixabay fetch for '{kw}' skipped: {exc}")
                continue

    if pexels_key and len(downloaded) < remaining_slots:
        for kw in kw_list:
            if len(downloaded) >= remaining_slots:
                break
            try:
                url = f"https://api.pexels.com/videos/search?query={requests.utils.quote(kw)}&per_page=5&page={random.randint(1, 8)}&orientation=landscape"
                resp = requests.get(url, headers={"Authorization": pexels_key}, timeout=20).json()
                for vitem in resp.get("videos", []) or []:
                    if len(downloaded) >= remaining_slots:
                        break
                    vid_id = f"px_{vitem.get('id')}"
                    if vid_id in seen_ids:
                        continue
                    vfiles = vitem.get("video_files", []) or []
                    chosen_file = None
                    for vf in vfiles:
                        if (vf.get("width") or 0) >= 1280 and vf.get("link"):
                            chosen_file = vf
                            break
                    if not chosen_file and vfiles:
                        chosen_file = vfiles[0]
                    if chosen_file and chosen_file.get("link"):
                        raw_p = os.path.join(work_dir, f"raw_px_16x9_{len(downloaded)}.mp4")
                        norm_p = os.path.join(work_dir, f"norm_stock_16x9_{len(downloaded)}.mp4")
                        v_data = requests.get(chosen_file["link"], timeout=45).content
                        with open(raw_p, "wb") as f:
                            f.write(v_data)
                        del v_data
                        subprocess.run(
                            [
                                "ffmpeg", "-y", "-threads", "2", "-i", raw_p,
                                "-vf", (
                                    f"scale={VIDEO_WIDTH}:{VIDEO_HEIGHT}:force_original_aspect_ratio=increase,"
                                    f"crop={VIDEO_WIDTH}:{VIDEO_HEIGHT},"
                                    f"eq=brightness=0.02:contrast=1.06:saturation=1.05,format=yuv420p"
                                ),
                                "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-r", str(FPS),
                                "-t", "6", norm_p,
                            ],
                            check=True,
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                        )
                        if os.path.exists(raw_p):
                            os.remove(raw_p)
                        if os.path.exists(norm_p) and os.path.getsize(norm_p) > 1024:
                            motion_norm = create_motion_footage_clip(norm_p, work_dir, clip_idx=20 + len(downloaded), duration=6)
                            downloaded.append(motion_norm or norm_p)
                            seen_ids.add(vid_id)
                        gc.collect()
            except Exception as exc:
                print(f"Warning: Pexels fetch for '{kw}' skipped: {exc}")
                continue

    if not downloaded:
        if not pixabay_key and not pexels_key:
            print("⚠️ PIXABAY_API_KEY / PEXELS_API_KEY সেট নেই; বাস্তব স্টক ফুটেজ পাওয়া যাবে না। API key যোগ করলে বিষয়ভিত্তিক ভিডিও ফুটেজ ব্যবহার হবে।")
        extra_motion = _create_animated_motion_graphic_footage_fallback(
            title=title, script=script, work_dir=work_dir, count=max(5, min(7, remaining_slots or 6))
        )
        downloaded.extend(extra_motion)

    final_clips = prioritized_clips + downloaded
    print(f"🎞️ Loaded {len(final_clips)} visual & motion-footage clips.")
    return final_clips


# ---------------------------------------------------------
# 7. SUBTITLE OVERLAY & FINAL 16:9 LONG VIDEO ASSEMBLY (ZERO BLACK SCREEN)
# ---------------------------------------------------------
def _escape_concat_path(path_str: str) -> str:
    abs_p = os.path.abspath(path_str).replace(chr(92), "/")
    return abs_p.replace("'", "'" + chr(92) + "''")


def _create_blank_subtitle_mov(out_mov: str, duration: float):
    safe_dur = max(0.5, float(duration))
    subprocess.run(
        [
            "ffmpeg", "-y", "-threads", "2",
            "-f", "lavfi",
            "-i", f"color=c=black@0.0:s=1760x176:r=15:d={safe_dur:.3f}",
            "-c:v", "png", "-pix_fmt", "rgba", out_mov,
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def build_subtitle_overlay_track(kinetic_segments: List[Dict], voice_dur: float, work_dir: str) -> str:
    sub_dir = os.path.join(work_dir, "sub_frames_16x9")
    os.makedirs(sub_dir, exist_ok=True)
    safe_voice_dur = max(0.5, float(voice_dur))

    blank_png = os.path.join(sub_dir, "blank.png")
    Image.new("RGBA", (1760, 176), (0, 0, 0, 0)).save(blank_png, "PNG")

    raw_items = []
    for idx, seg in enumerate(kinetic_segments):
        st = max(0.0, float(seg.get("start", 0.0)))
        en = min(safe_voice_dur, float(seg.get("end", st)))
        if st >= safe_voice_dur or en <= st + 0.05:
            continue
        txt = strip_visual_stage_directions(str(seg.get("text", "")))
        if not txt:
            continue
        kp = os.path.join(sub_dir, f"sub_{idx}.png")
        try:
            create_clean_subtitle_png(txt, bool(seg.get("is_hook", False)), kp)
            if os.path.exists(kp) and os.path.getsize(kp) > 0:
                raw_items.append((st, en, kp))
        except Exception as exc:
            print(f"Warning: subtitle frame {idx} skipped: {exc}")

    raw_items.sort(key=lambda x: x[0])

    timeline_slots = []
    cursor = 0.0
    for st, en, kp in raw_items:
        actual_start = max(cursor, st)
        actual_end = max(actual_start + 0.30, en)
        if actual_start >= safe_voice_dur:
            break
        actual_end = min(safe_voice_dur, actual_end)
        if actual_start - cursor >= 0.04:
            timeline_slots.append((blank_png, round(actual_start - cursor, 3)))
        if actual_end - actual_start >= 0.04:
            timeline_slots.append((kp, round(actual_end - actual_start, 3)))
            cursor = actual_end

    if safe_voice_dur - cursor >= 0.04:
        timeline_slots.append((blank_png, round(safe_voice_dur - cursor, 3)))

    if not timeline_slots:
        timeline_slots = [(blank_png, round(safe_voice_dur, 3))]

    seq_dir = os.path.join(sub_dir, "seq")
    os.makedirs(seq_dir, exist_ok=True)
    sub_fps = 10
    total_seq_frames = max(1, int(math.ceil(safe_voice_dur * sub_fps)))

    slot_intervals = []
    t_acc = 0.0
    for img_p, d_s in timeline_slots:
        slot_intervals.append((t_acc, t_acc + d_s, img_p))
        t_acc += d_s

    last_img_p = None
    last_rgba = None
    for f_i in range(total_seq_frames):
        t_mid = (f_i + 0.5) / sub_fps
        chosen = blank_png
        for s0, s1, ip in slot_intervals:
            if s0 <= t_mid <= s1:
                chosen = ip
                break
        if chosen != last_img_p:
            if last_rgba is not None:
                last_rgba.close()
            last_rgba = Image.open(chosen).convert("RGBA").resize((1760, 176), Image.Resampling.LANCZOS)
            last_img_p = chosen
        out_f = os.path.join(seq_dir, f"sub_{f_i:05d}.png")
        last_rgba.save(out_f, "PNG")

    if last_rgba is not None:
        last_rgba.close()

    sub_track_mov = os.path.join(work_dir, "kinetic_track_16x9.mov")
    subprocess.run(
        [
            "ffmpeg", "-y", "-threads", "2",
            "-framerate", str(sub_fps),
            "-i", os.path.join(seq_dir, "sub_%05d.png"),
            "-c:v", "png", "-pix_fmt", "rgba",
            "-t", f"{safe_voice_dur:.3f}", sub_track_mov,
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    if not os.path.exists(sub_track_mov) or os.path.getsize(sub_track_mov) < 256:
        _create_blank_subtitle_mov(sub_track_mov, safe_voice_dur)

    gc.collect()
    return sub_track_mov


def _build_base_visual_layer(
    voice_dur: float,
    seed_clip: Optional[str],
    hook_mp4: str,
    visual_clips: List[str],
    base_mp4: str,
    work_dir: str,
    fallback_title: str = BRAND_NAME_EN,
    fallback_script: str = "",
):
    """Assemble the narration-ordered visual sequence once, without unrelated cycling."""
    safe_dur = max(1.0, float(voice_dur))
    base_bg_png = os.path.join(work_dir, "base_backdrop_16x9.png")
    bg = _build_cinematic_backdrop_16x9(seed_clip, work_dir)
    bg.convert("RGB").save(base_bg_png, "PNG")
    bg.close()

    valid_clips = [
        cp for cp in (visual_clips or [])
        if cp and os.path.isfile(cp) and os.path.getsize(cp) > 1024
    ]
    if not valid_clips:
        valid_clips = _build_fallback_infographic_clips(
            title=fallback_title,
            script=fallback_script,
            work_dir=work_dir,
            seed_clip=seed_clip,
            min_count=4,
        )

    # Keep narration-synchronized visuals at t=0; overlay the hook only during
    # the opening seconds so later information cards do not drift.
    timeline_clips = list(valid_clips)
    if not timeline_clips:
        backdrop_motion_mp4 = os.path.join(work_dir, "base_backdrop_motion_16x9.mp4")
        _encode_lightweight_motion_clip_16x9(base_bg_png, backdrop_motion_mp4, duration=safe_dur)
        timeline_clips = [backdrop_motion_mp4]

    concat_list_path = os.path.join(work_dir, "visual_timeline_concat.txt")
    timeline_mp4 = os.path.join(work_dir, "visual_timeline_without_hook.mp4")
    with open(concat_list_path, "w", encoding="utf-8") as cf:
        for cpath in timeline_clips:
            cf.write(f"file '{_escape_concat_path(cpath)}'\n")

    # Trim excess visual duration or hold the final frame for any tiny timing gap.
    subprocess.run(
        [
            "ffmpeg", "-y", "-threads", "2",
            "-f", "concat", "-safe", "0", "-i", concat_list_path,
            "-vf", (
                f"scale={VIDEO_WIDTH}:{VIDEO_HEIGHT}:force_original_aspect_ratio=increase,"
                f"crop={VIDEO_WIDTH}:{VIDEO_HEIGHT},fps={FPS},format=yuv420p,"
                f"tpad=stop_mode=clone:stop_duration={safe_dur:.3f}"
            ),
            "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-pix_fmt", "yuv420p", "-t", f"{safe_dur:.3f}", timeline_mp4,
        ],
        check=True,
    )

    if hook_mp4 and os.path.isfile(hook_mp4) and os.path.getsize(hook_mp4) > 1024:
        hook_overlay_dur = min(HOOK_DURATION, safe_dur)
        subprocess.run(
            [
                "ffmpeg", "-y", "-threads", "2",
                "-i", timeline_mp4, "-i", hook_mp4,
                "-filter_complex",
                f"[0:v][1:v]overlay=0:0:enable='between(t,0,{hook_overlay_dur:.3f})':eof_action=pass,"
                f"format=yuv420p[v]",
                "-map", "[v]", "-an", "-c:v", "libx264", "-preset", "veryfast",
                "-crf", "20", "-pix_fmt", "yuv420p", "-t", f"{safe_dur:.3f}", base_mp4,
            ],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    else:
        os.replace(timeline_mp4, base_mp4)


def _select_bgm_track(title: str, script_text: str, work_dir: str) -> str:
    """Select a topic-specific, user-supplied music bed when available."""
    domain = _detect_topic_domain(title, script_text, "")
    candidates = [
        f"bgm_{domain}.mp3",
        f"bgm_{domain}.wav",
        BGM_FILE,
        "bgm.wav",
    ]
    search_dirs = [os.getcwd(), os.path.dirname(os.path.abspath(__file__))]
    for candidate in candidates:
        for base_dir in search_dirs:
            path = os.path.join(base_dir, candidate)
            if os.path.isfile(path) and os.path.getsize(path) > 1024:
                print(f"🎵 Selected background music: {os.path.basename(path)} ({domain})")
                return path
    return ""



def _generate_original_bgm_track(out_path: str, duration: float, domain: str) -> str:
    """Create an original, soft instrumental bed (pad, pluck, bass and light pulse).

    Uses only Python's standard library, so GitHub Actions needs no extra package.
    The result is deliberately instrumental and mixed quietly under Bengali speech.
    """
    import wave
    import struct
    import math as _math
    import random as _random

    sample_rate = 22050
    total_frames = max(sample_rate * 8, int(sample_rate * max(8.0, duration)))
    chord_sets = {
        "land_law": [(196.00, 246.94, 293.66), (174.61, 220.00, 261.63), (146.83, 185.00, 220.00), (164.81, 207.65, 246.94)],
        "government_services": [(220.00, 261.63, 329.63), (196.00, 246.94, 293.66), (174.61, 220.00, 261.63), (196.00, 246.94, 293.66)],
        "travel_passport": [(261.63, 329.63, 392.00), (220.00, 293.66, 349.23), (246.94, 329.63, 392.00), (196.00, 261.63, 329.63)],
        "lifestyle": [(261.63, 329.63, 392.00), (293.66, 349.23, 440.00), (220.00, 261.63, 349.23), (246.94, 329.63, 392.00)],
        "health_family": [(220.00, 261.63, 329.63), (196.00, 246.94, 293.66), (220.00, 261.63, 329.63), (174.61, 220.00, 293.66)],
        "agriculture": [(196.00, 246.94, 293.66), (220.00, 261.63, 329.63), (174.61, 220.00, 261.63), (196.00, 246.94, 293.66)],
    }
    chords = chord_sets.get(domain, chord_sets["government_services"])
    rng = _random.Random(80421)
    noise = [rng.uniform(-1.0, 1.0) for _ in range(sample_rate)]
    samples = bytearray()
    beat = 0.5  # gentle 120 BPM pulse
    arpeggio = (0, 1, 2, 1, 0, 2, 1, 2)
    fade_in = 4.0
    fade_out = min(5.0, max(2.0, duration * 0.08))
    for i in range(total_frames):
        t = i / sample_rate
        bar = int(t // 4.0)
        chord = chords[bar % len(chords)]
        phase = t % 4.0
        # Warm, soft sustained chord with gentle slow movement.
        pad = 0.0
        for j, freq in enumerate(chord):
            vibrato = 1.0 + 0.0015 * _math.sin(2.0 * _math.pi * (0.12 + j * 0.025) * t)
            pad += 0.050 * _math.sin(2.0 * _math.pi * freq * vibrato * t + j * 0.7)
            pad += 0.012 * _math.sin(2.0 * _math.pi * (freq * 2.0) * t + j * 0.4)
        # Short plucked notes create a recognizable melodic movement.
        step = int(t / beat)
        local = t - step * beat
        note_idx = arpeggio[step % len(arpeggio)]
        note = chord[note_idx] * (2.0 if step % 8 in (4, 5, 6, 7) else 1.0)
        env = _math.exp(-local * 7.0)
        pluck = 0.105 * env * (_math.sin(2.0 * _math.pi * note * local) + 0.22 * _math.sin(2.0 * _math.pi * note * 2.01 * local))
        # Soft low pulse on alternating beats; no aggressive drums.
        beat_phase = t % 1.0
        bass_env = _math.exp(-beat_phase * 8.0)
        bass = 0.075 * bass_env * _math.sin(2.0 * _math.pi * (chord[0] / 2.0) * beat_phase)
        kick_phase = t % 2.0
        kick_env = _math.exp(-kick_phase * 18.0)
        kick = 0.055 * kick_env * _math.sin(2.0 * _math.pi * (58.0 + 18.0 * _math.exp(-kick_phase * 30.0)) * kick_phase)
        # A very quiet high-frequency tick gives the bed a little motion.
        tick_phase = (t + 0.25) % 1.0
        tick_env = _math.exp(-tick_phase * 65.0)
        tick = 0.009 * tick_env * noise[int((t * sample_rate) % sample_rate)]
        value = pad + pluck + bass + kick + tick
        if t < fade_in:
            value *= t / fade_in
        remain = duration - t
        if remain < fade_out:
            value *= max(0.0, remain / fade_out)
        value = max(-0.42, min(0.42, value))
        # Small stereo offset on the pluck, keeping voice centered and clear.
        left = value
        right = pad + pluck * (0.92 if step % 2 else 1.08) + bass + kick + tick
        right = max(-0.42, min(0.42, right))
        samples.extend(struct.pack("<hh", int(left * 32767), int(right * 32767)))
    with wave.open(out_path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(samples)
    return out_path

def build_final_long_video(
    title: str,
    voice_wav: str,
    kinetic_segments: List[Dict],
    visual_clips: List[str],
    thumbnail_jpg: str,
    output_mp4: str,
    work_dir: str,
    script_text: str = "",
) -> float:
    probe = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", voice_wav,
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    voice_dur = max(2.0, float(probe.stdout.strip()))
    if thumbnail_jpg and not os.path.exists(thumbnail_jpg):
        create_thumbnail_jpg(title, visual_clips, thumbnail_jpg, work_dir)
    total_duration = voice_dur + OUTRO_DURATION

    seed_clip = visual_clips[0] if visual_clips else None
    hook_seed_clip = (
        HOOK_FOOTAGE_CLIP
        if HOOK_FOOTAGE_CLIP and os.path.isfile(HOOK_FOOTAGE_CLIP)
        and os.path.getsize(HOOK_FOOTAGE_CLIP) > 1024
        else seed_clip
    )
    substantive_pts = _extract_substantive_points(script_text, max_points=8)
    actionable_pts = [
        p for p in substantive_pts
        if not ("?" in p or "কী" in p or "কেন" in p or "কীভাবে" in p or len(p) > 85)
    ]
    if actionable_pts:
        hook_line = actionable_pts[0]
    elif substantive_pts:
        cand = substantive_pts[0]
        words = cand.split()
        hook_line = " ".join(words[:10]) + ("..." if len(words) > 10 else "")
    else:
        hook_line = "সঠিক নিয়ম ও ধাপ না জানলে বড় ঝুঁকি বা ক্ষতি হতে পারে"
    hook_mp4 = os.path.join(work_dir, "hook_banner_16x9.mp4")
    create_hook_banner_clip(title, hook_line, hook_seed_clip, hook_mp4, work_dir, duration=min(HOOK_DURATION, voice_dur))

    watermark_png = os.path.join(work_dir, "watermark_pill_16x9.png")
    outro_mp4 = os.path.join(work_dir, "outro_animated_16x9.mp4")
    create_minimal_watermark_png(watermark_png)
    build_animated_outro_clip(outro_mp4, work_dir, duration=OUTRO_DURATION)
    # Voiceover subtitles are intentionally disabled for a cleaner frame.
    # Informational cards and cinematic visuals remain generated upstream.

    base_mp4 = os.path.join(work_dir, "base_layer_16x9.mp4")
    _build_base_visual_layer(
        voice_dur=voice_dur,
        seed_clip=seed_clip,
        hook_mp4=hook_mp4,
        visual_clips=visual_clips,
        base_mp4=base_mp4,
        work_dir=work_dir,
        fallback_title=title,
        fallback_script=script_text,
    )
    gc.collect()

    thumb_motion_mp4 = os.path.join(work_dir, "thumbnail_motion_16x9.mp4")
    cover_dur = min(COVER_DURATION, total_duration)
    create_thumbnail_motion_clip(title, visual_clips, thumb_motion_mp4, work_dir, duration=cover_dur)

    final_inputs = [
        "-i", base_mp4,
        "-i", voice_wav,
        "-loop", "1", "-t", f"{total_duration:.2f}", "-i", watermark_png,
        "-i", outro_mp4,
        "-i", thumb_motion_mp4,
    ]
    effective_bgm_path = _select_bgm_track(title, script_text, work_dir)
    using_external_bgm = bool(effective_bgm_path)
    if not effective_bgm_path:
        synth_bgm = os.path.join(work_dir, "homebdinfo_original_instrumental.wav")
        try:
            music_domain = _detect_topic_domain(title, script_text, "")
            _generate_original_bgm_track(synth_bgm, total_duration, music_domain)
            if os.path.exists(synth_bgm) and os.path.getsize(synth_bgm) > 4096:
                effective_bgm_path = synth_bgm
                using_external_bgm = False
                print(f"🎵 Generated original instrumental background music ({music_domain}).")
            else:
                raise RuntimeError("Generated music file is missing or too small")
        except Exception as exc:
            effective_bgm_path = ""
            print(f"⚠️ Background music generation failed: {exc}")

    bgm_idx = None
    if effective_bgm_path:
        final_inputs.extend(["-stream_loop", "-1", "-i", effective_bgm_path])
        bgm_idx = 5

    f_parts = [
        f"[0:v]scale={VIDEO_WIDTH}:{VIDEO_HEIGHT},format=yuv420p,tpad=stop_mode=clone:stop_duration={OUTRO_DURATION:.2f}[v_base]",
        f"[v_base][2:v]overlay=W-w-36:32:enable='between(t,0,{voice_dur:.2f})'[v_wm]",
        f"[v_wm]drawbox=x=0:y=0:w='iw*(t/{total_duration:.2f})':h=7:color=#16A34A@0.90:t=fill[v_prog]",
        f"[v_prog][3:v]overlay=0:0:enable='between(t,{voice_dur:.2f},{total_duration:.2f})'[v_outro]",
        f"[4:v]scale={VIDEO_WIDTH}:{VIDEO_HEIGHT},format=yuv420p[thumb_cover]",
        f"[v_outro][thumb_cover]overlay=0:0:enable='between(t,0,{cover_dur:.2f})'[v_final]",
    ]

    if bgm_idx is not None:
        outro_fade_out_start = max(0.0, OUTRO_DURATION - 0.9)
        # Keep the music clearly below narration; sidechain compression ducks it further on speech.
        # Previous mix reduced music twice (low volume + 0.45 amix weight),
        # making it nearly inaudible. Keep a clear but speech-safe bed now.
        body_vol = min(0.40, max(0.34, BGM_VOICE_VOLUME * 0.95)) if using_external_bgm else 0.32
        outro_vol = min(0.54, max(0.46, BGM_OUTRO_VOLUME * 0.95)) if using_external_bgm else 0.44
        f_parts.extend([
            f"[{bgm_idx}:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,atrim=0:{voice_dur:.2f},asetpts=PTS-STARTPTS,highpass=f=110,lowpass=f=2800,volume={body_vol:.3f},afade=t=in:st=0:d=0.5[bgm_body]",
            f"[{bgm_idx}:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,atrim={voice_dur:.2f}:{total_duration:.2f},asetpts=PTS-STARTPTS,highpass=f=110,lowpass=f=3000,volume={outro_vol:.3f},afade=t=out:st={outro_fade_out_start:.2f}:d=0.9[bgm_outro]",
            f"[1:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,apad=pad_dur={OUTRO_DURATION:.2f},asplit=2[v_voice_mix][v_voice_sc]",
            f"[bgm_body][v_voice_sc]sidechaincompress=threshold=0.040:ratio=4:attack=18:release=420[bgm_body_ducked]",
            f"[bgm_body_ducked][bgm_outro]concat=n=2:v=0:a=1[bgm_clean]",
            f"[v_voice_mix][bgm_clean]amix=inputs=2:duration=first:weights='1.0 0.95':dropout_transition=0:normalize=0,alimiter=limit=0.95[a_final]",
        ])
    else:
        f_parts.append(f"[1:a]apad=pad_dur={OUTRO_DURATION:.2f}[a_final]")

    subprocess.run(
        [
            "ffmpeg", "-y", "-threads", "2", *final_inputs,
            "-filter_complex", ";".join(f_parts),
            "-map", "[v_final]", "-map", "[a_final]",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18",
            "-b:v", "5000k", "-maxrate", "6500k", "-bufsize", "10000k",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-r", str(FPS),
            "-t", f"{total_duration:.2f}", output_mp4,
        ],
        check=True,
    )
    gc.collect()
    return total_duration


# ---------------------------------------------------------
# 8. SHEET QUEUE & PUBLISHING ORCHESTRATOR
# ---------------------------------------------------------
def _parse_schedule_dt(raw_val: str):
    txt = str(raw_val or "").strip()
    if not txt:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(txt[:19], fmt)
        except ValueError:
            continue
    try:
        dt = datetime.fromisoformat(txt.replace("Z", "+00:00"))
        return dt.replace(tzinfo=None) if dt.tzinfo else dt
    except Exception:
        return None


def _upsert_publishing_row(
    ws,
    row_map: Dict[str, int],
    topic_id: str,
    title: str,
    status: str,
    video_url: str,
    sched_time: str,
    pub_time: str,
    note: str,
):
    tid_u = topic_id.strip().upper()
    row_values = [topic_id, title, status, video_url, sched_time, pub_time, "", note]
    if tid_u in row_map:
        r_num = row_map[tid_u]
        existing = ws.row_values(r_num)
        cur_status = str(existing[2] if len(existing) > 2 else "").strip().lower()
        if cur_status.startswith("published"):
            if video_url and (len(existing) <= 3 or not str(existing[3]).strip()):
                ws.update_cell(r_num, 4, video_url)
            return
        ws.update(f"A{r_num}:H{r_num}", [row_values])
    else:
        ws.append_row(row_values)
        row_map[tid_u] = len(ws.get_all_values())


def process_scheduled_publishes(spreadsheet, now_dt: datetime):
    for sheet_name, platform_label in [("YouTube Publishing", "YouTube"), ("Facebook Publishing", "Facebook")]:
        try:
            ws = spreadsheet.worksheet(sheet_name)
        except gspread.WorksheetNotFound:
            continue

        rows = ws.get_all_values()
        if len(rows) < 2:
            continue
        headers = rows[0]
        cmap = col_index_map(headers)
        status_idx = cmap.get("Status", 2)
        sched_idx = cmap.get("Scheduled Time", 4)
        pub_idx = cmap.get("Published Time", 5)
        notes_idx = cmap.get("Notes", len(headers) - 1)

        for r_i in range(1, len(rows)):
            row = rows[r_i]
            st = str(row[status_idx] if status_idx < len(row) else "").strip().lower()
            sched_str = str(row[sched_idx] if sched_idx < len(row) else "").strip()
            if "schedul" in st and sched_str:
                sched_dt = _parse_schedule_dt(sched_str)
                if not sched_dt:
                    continue
                if now_dt >= sched_dt:
                    ws.update_cell(r_i + 1, status_idx + 1, "Published (Scheduled Time Reached)")
                    if pub_idx < len(headers):
                        ws.update_cell(r_i + 1, pub_idx + 1, now_dt.strftime("%Y-%m-%d %H:%M:%S"))
                    if notes_idx < len(headers):
                        ws.update_cell(r_i + 1, notes_idx + 1, f"{platform_label} scheduled slot reached & marked published.")
                    send_telegram_message(
                        f"⏰ <b>{tg_escape(platform_label)} Scheduled Publish Triggered</b>\n"
                        f"• <b>Topic ID:</b> <code>{tg_escape(row[0])}</code>\n"
                        f"• <b>Title:</b> {tg_escape(row[1] if len(row) > 1 else '')}"
                    )


def sync_publish_queues_from_production(spreadsheet, now_dt: datetime):
    prod_ws = get_or_create_worksheet(
        spreadsheet,
        "Video Production",
        [
            "Topic ID", "Video Title", "Production Status", "Video Link",
            "Duration", "QC Status", "Approval Status", "Notes",
            "Updated Date", "Release ID", "Video URL", "Cleanup Status",
        ],
    )
    yt_ws = get_or_create_worksheet(
        spreadsheet,
        "YouTube Publishing",
        ["Topic ID", "Title", "Status", "YouTube URL", "Scheduled Time", "Published Time", "Views", "Notes"],
    )
    fb_ws = get_or_create_worksheet(
        spreadsheet,
        "Facebook Publishing",
        ["Topic ID", "Title", "Status", "Facebook URL", "Scheduled Time", "Published Time", "Reach", "Notes"],
    )

    prod_rows = prod_ws.get_all_values()
    if len(prod_rows) < 2:
        return
    p_headers = prod_rows[0]
    pmap = col_index_map(p_headers)

    yt_rows = yt_ws.get_all_values()
    fb_rows = fb_ws.get_all_values()
    yt_map = {str(r[0]).strip().upper(): idx + 2 for idx, r in enumerate(yt_rows[1:]) if r and str(r[0]).strip()}
    fb_map = {str(r[0]).strip().upper(): idx + 2 for idx, r in enumerate(fb_rows[1:]) if r and str(r[0]).strip()}

    for r_i in range(1, len(prod_rows)):
        row = prod_rows[r_i]
        tid = str(row[0] if len(row) > 0 else "").strip()
        if not tid:
            continue
        title = str(row[pmap.get("Video Title", 1)] if len(row) > 1 else "").strip()
        prod_st = str(row[pmap.get("Production Status", 2)] if len(row) > 2 else "").strip().upper()
        app_st = str(row[pmap.get("Approval Status", 6)] if len(row) > 6 else "").strip().upper()
        vid_url = str(row[pmap.get("Video URL", 10)] if len(row) > 10 else "").strip() or str(
            row[pmap.get("Video Link", 3)] if len(row) > 3 else ""
        ).strip()

        if prod_st == "REJECTED" or app_st == "REJECTED":
            continue

        if prod_st == "APPROVED" or app_st == "APPROVED":
            st_label = "Published Immediately"
            pub_time = now_dt.strftime("%Y-%m-%d %H:%M:%S")
            sched_time = ""
            note_txt = "Approved via Telegram; published immediately."
        elif prod_st == "SCHEDULED" or app_st == "SCHEDULED":
            st_label = "Scheduled"
            pub_time = ""
            sched_time = (now_dt + timedelta(hours=6)).strftime("%Y-%m-%d %H:%M:%S")
            note_txt = f"Scheduled for {sched_time} via Telegram."
        else:
            continue

        _upsert_publishing_row(yt_ws, yt_map, tid, title, st_label, vid_url, sched_time, pub_time, note_txt)
        _upsert_publishing_row(fb_ws, fb_map, tid, title, st_label, vid_url, sched_time, pub_time, note_txt)



def _build_script_synchronized_visual_sequence(
    title: str,
    kinetic_segments: List[Dict],
    stock_clips: List[str],
    work_dir: str,
    fallback_script: str = "",
    max_scene_seconds: float = 13.0,
) -> List[str]:
    """Create narration-ordered animated cards over distinct moving footage.

    Timestamps come from the existing TTS segmenter (estimated at phrase level),
    so this preserves its timing model without claiming word-level alignment.
    """
    usable_segments = []
    for seg in (kinetic_segments or []):
        txt = re.sub(r"\s+", " ", str(seg.get("text", ""))).strip()
        try:
            start = max(0.0, float(seg.get("start", 0.0)))
            end = max(start + 0.25, float(seg.get("end", start + 1.0)))
        except Exception:
            continue
        if txt:
            usable_segments.append({"text": txt, "start": start, "end": end})

    if not usable_segments:
        pts = _extract_substantive_points(fallback_script or title, max_points=8)
        usable_segments = [
            {"text": point, "start": i * 6.0, "end": (i + 1) * 6.0}
            for i, point in enumerate(pts or [title])
        ]

    groups = []
    current_texts = []
    group_start = None
    group_end = None
    for seg in usable_segments:
        if group_start is None:
            group_start = seg["start"]
        # Split at sentence boundaries when possible, while keeping a practical
        # maximum scene duration and avoiding tiny subtitle-fragment cards.
        elapsed = seg["end"] - group_start
        sentence_end = bool(re.search(r"[.!?।]$", seg["text"]))
        if current_texts and elapsed > max_scene_seconds and sentence_end:
            groups.append((group_start, group_end, current_texts))
            current_texts = []
            group_start = seg["start"]
        current_texts.append(seg["text"])
        group_end = seg["end"]
        if elapsed >= max_scene_seconds * 1.35:
            groups.append((group_start, group_end, current_texts))
            current_texts = []
            group_start = None
            group_end = None
    if current_texts:
        groups.append((group_start or 0.0, group_end or (group_start or 0.0) + 5.0, current_texts))

    # At most 40 visual changes for manageable render time. Merge adjacent
    # windows instead of dropping narration coverage.
    max_scene_count = 40
    if len(groups) > max_scene_count:
        stride = math.ceil(len(groups) / max_scene_count)
        groups = [
            (part[0][0], part[-1][1], [txt for _, _, texts in part for txt in texts])
            for i in range(0, len(groups), stride)
            for part in [groups[i:i + stride]]
        ]

    # The first downloaded clip is the HomeBDInfo site capture, not generic
    # narration footage. Exclude it from unrelated claims; use only stock clips.
    usable_stock = []
    seen_paths = set()
    for clip in stock_clips or []:
        if not clip or not os.path.isfile(clip) or os.path.getsize(clip) <= 1024:
            continue
        base = os.path.basename(clip).lower()
        if "_90" in base or "cinematic_scene" in base:
            continue
        if clip not in seen_paths:
            usable_stock.append(clip)
            seen_paths.add(clip)

    result = []
    for idx, (start, end, texts) in enumerate(groups):
        focus = re.sub(r"\s+", " ", " ".join(texts)).strip()
        if len(focus) > 330:
            focus = focus[:327].rsplit(" ", 1)[0] + "…"
        # Avoid the previous 2-second minimum, which accumulated drift for short
        # phrase groups. The source TTS timing itself remains phrase-estimated.
        duration = max(0.75, float(end) - float(start))
        bg = usable_stock[idx] if idx < len(usable_stock) else None
        scene = create_cinematic_scene_clip(
            title=title,
            focus_text=focus or title,
            work_dir=work_dir,
            scene_idx=120 + idx,
            duration=duration,
            bg_footage_clip=bg,
        )
        if not (scene and os.path.isfile(scene) and os.path.getsize(scene) > 1024):
            scene = create_cinematic_scene_clip(
                title=title,
                focus_text=focus or title,
                work_dir=work_dir,
                scene_idx=220 + idx,
                duration=duration,
                bg_footage_clip=None,
            )
        if scene and os.path.isfile(scene) and os.path.getsize(scene) > 1024:
            result.append(scene)
    return result


def main():
    print(f"Starting 16:9 {BRAND_NAME_EN} Long Video Production Pipeline...")
    try:
        spreadsheet = get_google_sheet()
        print(f"✅ Successfully connected to Google Sheet: {spreadsheet.title}")
    except Exception as exc:
        err_msg = f"❌ <b>Google Sheet Connection Error:</b> {tg_escape(str(exc))}"
        print(err_msg)
        send_telegram_message(err_msg)
        sys.exit(1)

    now_dt = datetime.now()
    process_scheduled_publishes(spreadsheet, now_dt)

    script_ws = get_or_create_worksheet(
        spreadsheet,
        "Video Script",
        [
            "Topic ID", "Video Title", "Hook", "Voiceover Script", "Scene Plan",
            "GitHub Pipeline Note", "YouTube Title", "YouTube Description",
            "Facebook Caption", "Hashtags", "CTA", "Word Count", "Status", "Created Date",
        ],
    )
    prod_ws = get_or_create_worksheet(
        spreadsheet,
        "Video Production",
        [
            "Topic ID", "Video Title", "Production Status", "Video Link",
            "Duration", "QC Status", "Approval Status", "Notes",
            "Updated Date", "Release ID", "Video URL", "Cleanup Status",
        ],
    )

    script_rows = script_ws.get_all_values()
    if len(script_rows) < 2:
        print("⚠️ Video Script sheet has no rows to process.")
        send_telegram_message("⚠️ <b>Video Generation Notice:</b> Video Script শিটে কোনো স্ক্রিপ্ট পাওয়া যায়নি।")
        return

    s_headers = script_rows[0]
    smap = col_index_map(s_headers)

    prod_rows = prod_ws.get_all_values()
    p_headers = prod_rows[0]
    pmap = col_index_map(p_headers)
    prod_lookup = {}
    for idx in range(1, len(prod_rows)):
        r = prod_rows[idx]
        if r and str(r[0]).strip():
            prod_lookup[str(r[0]).strip().upper()] = (idx + 2, r)

    candidates = []
    for idx in range(1, len(script_rows)):
        r = script_rows[idx]
        tid = str(r[0] if len(r) > 0 else "").strip()
        if not tid:
            continue

        if TOPIC_ID and tid.upper() != TOPIC_ID.upper():
            continue

        existing_prod = prod_lookup.get(tid.upper())
        if existing_prod:
            _, p_row = existing_prod
            p_status = str(p_row[pmap.get("Production Status", 2)] if len(p_row) > 2 else "").strip().upper()

            # A topic already generated is never picked again by the scheduled
            # workflow. Only an explicit Telegram regeneration request may
            # re-enter the production queue.
            if p_status == "REGENERATE_REQUESTED":
                candidates.append((idx + 2, r, True))
            else:
                print(f"⏭️ Skipping {tid}: existing Production Status is '{p_status or 'EMPTY'}'.")
        else:
            candidates.append((idx + 2, r, False))

    if not candidates:
        if TOPIC_ID:
            raise RuntimeError(
                f"Requested TOPIC_ID '{TOPIC_ID}' was not found as a new or explicitly regenerated row. "
                "Pending/approved/rejected topics are not regenerated automatically."
            )
        print("ℹ️ No new or explicitly requested regeneration topics are waiting. Nothing will be rebuilt.")
        sync_publish_queues_from_production(spreadsheet, datetime.now())
        return

    generated_count = 0
    for _, s_row, is_regen in candidates[:MAX_VIDEOS]:
        tid = str(s_row[0]).strip()
        title = str(s_row[smap.get("Video Title", 1)] if len(s_row) > 1 else tid).strip()
        hook_txt = str(s_row[smap.get("Hook", 2)] if len(s_row) > 2 else "").strip()
        voice_script = str(s_row[smap.get("Voiceover Script", 3)] if len(s_row) > 3 else "").strip()
        scene_plan = str(s_row[smap.get("Scene Plan", 4)] if len(s_row) > 4 else "").strip()
        hashtags = str(s_row[smap.get("Hashtags", 9)] if len(s_row) > 9 else "").strip()

        clean_title_for_vo = strip_visual_stage_directions(title) or title
        keywords = " ".join(part for part in [scene_plan, clean_title_for_vo, hashtags] if part)
        if not voice_script:
            voice_script = f"{clean_title_for_vo} বিষয়ে বিস্তারিত তথ্য ও ব্যবহারিক দিকনির্দেশনা নিচে উপস্থাপন করা হলো।"

        cleaned_vo_script = clean_voiceover_script(voice_script)

        with tempfile.TemporaryDirectory(dir=WORK_DIR_ROOT) as work_dir:
            thumb_jpg = os.path.join(work_dir, f"thumb_{tid}_16x9.jpg")
            out_mp4 = os.path.join(OUTPUT_DIR, f"{tid}_16x9.mp4")

            print(f"1. Generating natural voiceover & prosody for {tid}...")
            voice_wav, kinetic_segments = generate_natural_voiceover(cleaned_vo_script, work_dir)
            print("2. Building narration-led animated information cards with cinematic stock-footage scenes...")
            stock_clips = download_relevant_stock_clips(
                keywords, work_dir, max_clips=18, title=clean_title_for_vo, script=cleaned_vo_script
            )
            substantive_pts = _extract_substantive_points(cleaned_vo_script, max_points=24)

            # Visuals are synchronized to timed TTS segments. Each narration
            # window gets an informational scene card / cinematic treatment;
            # no voiceover subtitle strip is rendered over the finished video.
            print(f"   • Downloaded visual assets: {len(stock_clips)} (including any site capture/fallbacks)")
            print(f"   • Narration timing segments: {len(kinetic_segments)}")
            global HOOK_FOOTAGE_CLIP
            HOOK_FOOTAGE_CLIP = ""
            for raw_clip in (stock_clips or []):
                if not raw_clip or not os.path.isfile(raw_clip) or os.path.getsize(raw_clip) <= 1024:
                    continue
                raw_name = os.path.basename(raw_clip).lower()
                if "_90" in raw_name or "cinematic_scene" in raw_name:
                    continue
                HOOK_FOOTAGE_CLIP = raw_clip
                print(f"   • Cinematic opening footage selected: {raw_name}")
                break

            combined_clips = _build_script_synchronized_visual_sequence(
                title=clean_title_for_vo,
                kinetic_segments=kinetic_segments,
                stock_clips=stock_clips,
                work_dir=work_dir,
                fallback_script=cleaned_vo_script,
                max_scene_seconds=10.5,
            )

            if not combined_clips:
                combined_clips = _create_animated_motion_graphic_footage_fallback(
                    title=clean_title_for_vo, script=cleaned_vo_script, work_dir=work_dir, count=4
                )

            print("3. Generating 16:9 thumbnail...")
            create_thumbnail_jpg(title, combined_clips, thumb_jpg, work_dir)

            print("4. Rendering full 16:9 long video...")
            duration_sec = build_final_long_video(
                title=title,
                voice_wav=voice_wav,
                kinetic_segments=kinetic_segments,
                visual_clips=combined_clips,
                thumbnail_jpg=thumb_jpg,
                output_mp4=out_mp4,
                work_dir=work_dir,
                script_text=cleaned_vo_script,
            )

            print("5. Uploading release & sending Telegram streaming player + approval + Edit Script buttons...")
            release_info = upload_release_asset(out_mp4, thumb_jpg, tid)
            send_four_button_approval(tid, title, out_mp4, thumb_jpg, release_info, duration_sec, work_dir=work_dir)

        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        dur_str = f"{int(duration_sec // 60)}m {int(duration_sec % 60)}s"
        asset_url = release_info.get("asset_url", "")
        release_id = release_info.get("release_id", "")

        new_prod_row = [
            tid,
            title,
            "Pending Approval",
            asset_url or out_mp4,
            dur_str,
            "Passed",
            "Pending Approval",
            f"Regenerated 16:9 {BRAND_NAME_EN} long video." if is_regen else f"Generated 16:9 {BRAND_NAME_EN} long video; awaiting approval.",
            stamp,
            release_id,
            asset_url,
            "ACTIVE",
        ]

        if tid.upper() in prod_lookup:
            p_row_num, _ = prod_lookup[tid.upper()]
            prod_ws.update(f"A{p_row_num}:L{p_row_num}", [new_prod_row])
        else:
            prod_ws.append_row(new_prod_row)

        generated_count += 1

    sync_publish_queues_from_production(spreadsheet, datetime.now())
    print(f"🎉 Completed 16:9 long video run. Generated: {generated_count}")


if __name__ == "__main__":
    main()
