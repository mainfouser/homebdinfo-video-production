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
PIXABAY_API_KEY = os.environ.get("PIXABAY_API_KEY", "").strip()
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()

GITHUB_TOKEN = (os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or "").strip()
GITHUB_REPOSITORY = (os.environ.get("GITHUB_REPOSITORY") or os.environ.get("GH_REPO") or "").strip()
GITHUB_RUN_NUMBER = os.environ.get("GITHUB_RUN_NUMBER", "1").strip()

BRAND_NAME = "হোম বিডি ইনফো"
BRAND_NAME_EN = "HomeBDinfo"

BGM_FILE = "bgm.mp3"
LOGO_FILE = "logo.png"

BGM_VOICE_VOLUME = 0.12
BGM_OUTRO_VOLUME = 0.18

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
            data = res.json()
            msg_id = str((data.get("result") or {}).get("message_id", "") or "")
            return {"raw": data, "message_id": msg_id}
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
) -> str:
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return ""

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
                return str((res.json().get("result") or {}).get("message_id", "") or "")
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
                return str((res.json().get("result") or {}).get("message_id", "") or "")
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
                    return str((p_res.json().get("result") or {}).get("message_id", "") or "")
        except Exception as exc:
            print(f"Telegram sendPhoto fallback error: {exc}")

    msg_res = send_telegram_message(caption, reply_markup=markup, disable_preview=False)
    return str((msg_res or {}).get("message_id", "") or "")


# ---------------------------------------------------------
# 3. GOOGLE SHEETS HELPERS
# ---------------------------------------------------------
QUEUE_HEADERS = [
    "Topic ID", "Title", "Script", "Image URLs", "Status",
    "Video URL", "Release URL", "Telegram Msg ID", "Scheduled Time", "Updated At"
]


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


def sync_from_production_sheets(spreadsheet, ws_queue):
    """
    Syncs queued/regenerated rows from Video Production + Video Script into LongVideoQueue
    when LongVideoQueue lacks them or Video Production requests regeneration.
    """
    try:
        ws_prod = spreadsheet.worksheet("Video Production")
        ws_script = spreadsheet.worksheet("Video Script")
    except gspread.WorksheetNotFound:
        return

    prod_rows = ws_prod.get_all_values()
    script_rows = ws_script.get_all_values()
    if not prod_rows or len(prod_rows) < 2:
        return

    pmap = col_index_map(prod_rows[0])
    smap = col_index_map(script_rows[0]) if script_rows else {}

    script_by_tid = {}
    for sr in script_rows[1:]:
        if sr and str(sr[0] or "").strip():
            script_by_tid[str(sr[0]).strip().upper()] = sr

    q_rows = ws_queue.get_all_values()
    q_headers = q_rows[0] if q_rows else QUEUE_HEADERS
    qmap = col_index_map(q_headers)

    q_row_by_tid = {}
    for idx, qr in enumerate(q_rows[1:], start=2):
        if qr and str(qr[0] or "").strip():
            q_row_by_tid[str(qr[0]).strip().upper()] = (idx, qr)

    def _pget(r, name, default=""):
        i = pmap.get(name)
        return str(r[i] or "").strip() if i is not None and i < len(r) else default

    def _sget(r, name, default=""):
        i = smap.get(name)
        return str(r[i] or "").strip() if i is not None and i < len(r) else default

    for pr in prod_rows[1:]:
        tid = _pget(pr, "Topic ID")
        if not tid:
            continue
        p_status = _pget(pr, "Production Status").upper()
        title = _pget(pr, "Video Title") or tid
        s_row = script_by_tid.get(tid.upper(), [])
        script_txt = _sget(s_row, "Voiceover Script") if s_row else ""
        if not script_txt:
            continue

        existing = q_row_by_tid.get(tid.upper())
        if p_status == "REGENERATE_REQUESTED":
            if existing:
                q_rnum, qr = existing
                q_status = str(qr[qmap.get("Status", 4)] or "").strip().upper() if qmap.get("Status", 4) < len(qr) else ""
                if q_status not in ("PENDING", "QUEUED", "REGEN", "REGENERATE", "PROCESSING"):
                    updates = [
                        (qmap.get("Title", 1) + 1, title),
                        (qmap.get("Script", 2) + 1, script_txt),
                        (qmap.get("Status", 4) + 1, "REGEN"),
                        (qmap.get("Updated At", 9) + 1, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
                    ]
                    for col_1b, val in updates:
                        ws_queue.update_cell(q_rnum, col_1b, val)
            else:
                new_q = [""] * len(q_headers)
                for col_name, val in [
                    ("Topic ID", tid),
                    ("Title", title),
                    ("Script", script_txt),
                    ("Image URLs", ""),
                    ("Status", "REGEN"),
                    ("Updated At", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
                ]:
                    if col_name in qmap:
                        new_q[qmap[col_name]] = val
                ws_queue.append_row(new_q)
        elif p_status in ("QUEUED FOR GITHUB ACTIONS", "QUEUED", "PENDING") and not existing:
            new_q = [""] * len(q_headers)
            for col_name, val in [
                ("Topic ID", tid),
                ("Title", title),
                ("Script", script_txt),
                ("Image URLs", ""),
                ("Status", "PENDING"),
                ("Updated At", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
            ]:
                if col_name in qmap:
                    new_q[qmap[col_name]] = val
            ws_queue.append_row(new_q)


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
    t = re.sub(r"\[[^\]]*\]|\([^\)]*\)|\{[^\}]*\}", " ", t)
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
    t = re.sub(r"[🌀-🫿☀-➿︀-️‍*_~`#|\^=+<>/]", " ", t)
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
        if len(sent) > 135:
            sub_parts = [sp.strip() for sp in re.split(r"(?<=[,;:])\s+", sent) if sp.strip()]
        else:
            sub_parts = [sent]

        if not sub_parts:
            sub_parts = [sent]

        merged = []
        for sp in sub_parts:
            if not merged:
                merged.append(sp)
            elif len(merged[-1]) + len(sp) + 1 <= 145 and (len(sp) < 36 or len(merged[-1]) < 36):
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
    comm = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
    await comm.save(out_path)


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
            abs_nf = os.path.abspath(nf).replace("\\", "/")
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
            print(f"Warning: TTS segment {idx} fallback to silence: {exc}")

        for tmp_f in (raw_mp3, raw_wav):
            if os.path.exists(tmp_f):
                try:
                    os.remove(tmp_f)
                except Exception:
                    pass

        if not tts_ok:
            _ensure_valid_pcm_wav("", wav_seg, min_dur=0.80)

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
                "highpass=f=80,"
                "equalizer=f=180:t=q:w=1.2:g=1.4,"
                "equalizer=f=3200:t=q:w=1.5:g=1.1,"
                "acompressor=threshold=-18dB:ratio=2.0:attack=10:release=140,"
                "loudnorm=I=-15.5:TP=-1.5:LRA=11"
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
# 5. HIGH-RES 16:9 ASSET & THUMBNAIL ENGINE
# ---------------------------------------------------------
def _fit_cover_16_9(img: Image.Image) -> Image.Image:
    target_ratio = VIDEO_WIDTH / VIDEO_HEIGHT
    w, h = img.size
    if w <= 0 or h <= 0:
        return Image.new("RGB", (VIDEO_WIDTH, VIDEO_HEIGHT), (15, 23, 42))
    src_ratio = w / h
    if src_ratio > target_ratio:
        new_w = int(round(h * target_ratio))
        left = max(0, (w - new_w) // 2)
        img = img.crop((left, 0, left + new_w, h))
    elif src_ratio < target_ratio:
        new_h = int(round(w / target_ratio))
        top = max(0, (h - new_h) // 2)
        img = img.crop((0, top, w, top + new_h))
    return img.resize((VIDEO_WIDTH, VIDEO_HEIGHT), Image.Resampling.LANCZOS)


def _create_themed_16_9_canvas(topic_text: str, seed_offset: int = 0) -> Image.Image:
    palettes = [
        ((15, 23, 42), (30, 58, 138), (56, 189, 248)),
        ((20, 30, 48), (19, 78, 74), (45, 212, 191)),
        ((28, 25, 23), (120, 53, 15), (251, 191, 36)),
        ((24, 24, 48), (76, 29, 149), (167, 139, 250)),
    ]
    idx = (sum(ord(ch) for ch in str(topic_text or "")) + seed_offset) % len(palettes)
    c1, c2, accent = palettes[idx]

    canvas = Image.new("RGB", (VIDEO_WIDTH, VIDEO_HEIGHT), c1)
    draw = ImageDraw.Draw(canvas, "RGBA")

    for y in range(VIDEO_HEIGHT):
        t = y / max(1, VIDEO_HEIGHT - 1)
        r = int(c1[0] * (1 - t) + c2[0] * t)
        g = int(c1[1] * (1 - t) + c2[1] * t)
        b = int(c1[2] * (1 - t) + c2[2] * t)
        draw.line([(0, y), (VIDEO_WIDTH, y)], fill=(r, g, b, 255))

    draw.ellipse(
        [VIDEO_WIDTH - 520, -180, VIDEO_WIDTH + 180, 520],
        fill=(accent[0], accent[1], accent[2], 36),
    )
    draw.ellipse(
        [-220, VIDEO_HEIGHT - 460, 440, VIDEO_HEIGHT + 200],
        fill=(accent[0], accent[1], accent[2], 28),
    )

    grid_step = 96
    for gx in range(grid_step, VIDEO_WIDTH, grid_step):
        draw.line([(gx, 0), (gx, VIDEO_HEIGHT)], fill=(255, 255, 255, 10), width=1)
    for gy in range(grid_step, VIDEO_HEIGHT, grid_step):
        draw.line([(0, gy), (VIDEO_WIDTH, gy)], fill=(255, 255, 255, 10), width=1)

    draw.rounded_rectangle(
        [110, 120, VIDEO_WIDTH - 110, VIDEO_HEIGHT - 120],
        radius=36,
        fill=(10, 15, 29, 135),
        outline=(accent[0], accent[1], accent[2], 120),
        width=3,
    )

    f_brand = find_font(BENGALI_FONT_PATHS, 38)
    f_title = find_font(BENGALI_FONT_PATHS, 68)
    f_sub = find_font(BENGALI_FONT_PATHS, 34)

    draw.text((160, 165), f"{BRAND_NAME_EN} • {BRAND_NAME}", font=f_brand, fill=(accent[0], accent[1], accent[2], 255))

    clean_t = str(topic_text or BRAND_NAME).strip()
    words = clean_t.split()
    lines, cur = [], ""
    for w in words:
        test = f"{cur} {w}".strip()
        bbox = draw.textbbox((0, 0), test, font=f_title)
        if (bbox[2] - bbox[0]) <= (VIDEO_WIDTH - 340):
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    lines = lines[:3]

    y_cursor = 275
    for ln in lines:
        draw.text((162, y_cursor + 3), ln, font=f_title, fill=(0, 0, 0, 180))
        draw.text((160, y_cursor), ln, font=f_title, fill=(255, 255, 255, 255))
        y_cursor += 96

    draw.text(
        (160, VIDEO_HEIGHT - 205),
        "সহজ ও নির্ভুল তথ্যভিত্তিক আলোচনা",
        font=f_sub,
        fill=(226, 232, 240, 230),
    )
    return canvas


def _download_image_url(url: str, out_path: str) -> bool:
    if not url or not str(url).strip().startswith(("http://", "https://")):
        return False
    try:
        r = requests.get(
            str(url).strip(),
            timeout=25,
            headers={"User-Agent": f"{BRAND_NAME_EN}Bot/15.6 (+https://homebdinfo.com)"},
        )
        if not r.ok or not r.content:
            return False
        tmp_raw = out_path + ".raw"
        with open(tmp_raw, "wb") as f:
            f.write(r.content)
        with Image.open(tmp_raw) as im:
            rgb = im.convert("RGB")
            fitted = _fit_cover_16_9(rgb)
            fitted.save(out_path, "JPEG", quality=92)
        try:
            os.remove(tmp_raw)
        except Exception:
            pass
        return os.path.exists(out_path) and os.path.getsize(out_path) > 1000
    except Exception as exc:
        print(f"Image URL download warning ({url[:80]}): {exc}")
        return False


def _fetch_pixabay_images(query: str, count: int = 4) -> List[str]:
    if not PIXABAY_API_KEY or not query:
        return []
    try:
        resp = requests.get(
            "https://pixabay.com/api/",
            params={
                "key": PIXABAY_API_KEY,
                "q": query[:80],
                "image_type": "photo",
                "orientation": "horizontal",
                "min_width": 1280,
                "safesearch": "true",
                "per_page": max(3, min(10, count * 2)),
            },
            timeout=20,
        )
        if not resp.ok:
            return []
        hits = resp.json().get("hits") or []
        urls = []
        for h in hits:
            u = str(h.get("largeImageURL") or h.get("webformatURL") or "").strip()
            if u.startswith(("http://", "https://")):
                urls.append(u)
            if len(urls) >= count:
                break
        return urls
    except Exception as exc:
        print(f"Pixabay search warning: {exc}")
        return []


def _render_html_slide_16_9(html_content: str, out_path: str) -> bool:
    if not PLAYWRIGHT_AVAILABLE:
        return False
    html_file = out_path + ".html"
    try:
        with open(html_file, "w", encoding="utf-8") as f:
            f.write(html_content)
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
            page = browser.new_page(viewport={"width": VIDEO_WIDTH, "height": VIDEO_HEIGHT})
            page.goto("file://" + os.path.abspath(html_file), wait_until="networkidle", timeout=20000)
            page.wait_for_timeout(300)
            raw_png = out_path + ".png"
            page.screenshot(path=raw_png, full_page=False)
            browser.close()
        with Image.open(raw_png) as im:
            _fit_cover_16_9(im.convert("RGB")).save(out_path, "JPEG", quality=92)
        for tmp_f in (html_file, raw_png):
            if os.path.exists(tmp_f):
                try:
                    os.remove(tmp_f)
                except Exception:
                    pass
        return os.path.exists(out_path) and os.path.getsize(out_path) > 1000
    except Exception as exc:
        print(f"Playwright slide render warning: {exc}")
        for tmp_f in (html_file, out_path + ".png"):
            if os.path.exists(tmp_f):
                try:
                    os.remove(tmp_f)
                except Exception:
                    pass
        return False


def prepare_16_9_visual_clips(
    title: str,
    script: str,
    image_urls: List[str],
    work_dir: str,
    total_duration: float,
) -> List[Dict]:
    clips_dir = os.path.join(work_dir, "visual_16_9")
    os.makedirs(clips_dir, exist_ok=True)

    visual_assets = []
    valid_urls = [u.strip() for u in (image_urls or []) if str(u).strip().startswith(("http://", "https://"))]
    if not valid_urls and PIXABAY_API_KEY:
        english_words = " ".join(re.findall(r"[A-Za-z]{3,}", title or "")) or "bangladesh document office guide"
        valid_urls = _fetch_pixabay_images(english_words, count=4)

    for idx, u in enumerate(valid_urls[:8]):
        img_path = os.path.join(clips_dir, f"src_url_{idx}.jpg")
        if _download_image_url(u, img_path):
            visual_assets.append(img_path)

    sentences = [s.strip() for s in re.split(r"(?<=[।!?\.])\s+", clean_voiceover_script(script)) if len(s.strip()) > 10]
    if not sentences:
        sentences = [title or BRAND_NAME]

    desired_cards = max(4, min(8, len(visual_assets) + 3))
    card_idx = 0
    while len(visual_assets) < desired_cards and card_idx < len(sentences):
        s_txt = sentences[(card_idx * 2) % len(sentences)]
        card_path = os.path.join(clips_dir, f"card_16_9_{card_idx}.jpg")
        html_slide = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
  body {{
    margin: 0;
    width: {VIDEO_WIDTH}px;
    height: {VIDEO_HEIGHT}px;
    background: linear-gradient(135deg, #0f172a 0%, #1e3a8a 55%, #0f766e 100%);
    font-family: "Noto Sans Bengali", "DejaVu Sans", sans-serif;
    color: #ffffff;
    display: flex;
    align-items: center;
    justify-content: center;
    overflow: hidden;
  }}
  .box {{
    width: 1580px;
    padding: 72px 84px;
    border-radius: 36px;
    background: rgba(15, 23, 42, 0.72);
    border: 2px solid rgba(125, 211, 252, 0.35);
    box-shadow: 0 25px 60px rgba(0, 0, 0, 0.45);
  }}
  .badge {{
    display: inline-block;
    font-size: 28px;
    font-weight: 700;
    color: #38bdf8;
    letter-spacing: 0.5px;
    margin-bottom: 24px;
  }}
  .heading {{
    font-size: 56px;
    font-weight: 700;
    line-height: 1.35;
    color: #f8fafc;
  }}
  .sub {{
    margin-top: 28px;
    font-size: 30px;
    color: #cbd5e1;
  }}
</style>
</head>
<body>
  <div class="box">
    <div class="badge">{tg_escape(BRAND_NAME_EN)} • {tg_escape(BRAND_NAME)}</div>
    <div class="heading">{tg_escape(s_txt[:165])}</div>
    <div class="sub">{tg_escape(title[:110])}</div>
  </div>
</body>
</html>"""
        rendered = _render_html_slide_16_9(html_slide, card_path)
        if not rendered:
            themed = _create_themed_16_9_canvas(s_txt[:120], seed_offset=card_idx * 17)
            themed.save(card_path, "JPEG", quality=92)
        if os.path.exists(card_path):
            visual_assets.append(card_path)
        card_idx += 1

    while len(visual_assets) < 3:
        fallback_p = os.path.join(clips_dir, f"fallback_16_9_{len(visual_assets)}.jpg")
        _create_themed_16_9_canvas(title or BRAND_NAME, seed_offset=len(visual_assets) * 31).save(fallback_p, "JPEG", quality=92)
        visual_assets.append(fallback_p)

    num_clips = max(len(visual_assets), min(12, max(4, int(total_duration // 9.5))))
    clip_dur = max(4.5, total_duration / num_clips)

    motion_styles = [
        "zoom_in_center",
        "pan_left_to_right",
        "zoom_out_center",
        "pan_right_to_left",
        "drift_top_left",
        "drift_bottom_right",
    ]

    asset_sequence = []
    pool = list(visual_assets)
    random.shuffle(pool)
    last_asset = None
    for i in range(num_clips):
        if i % len(pool) == 0 and i > 0:
            random.shuffle(pool)
        candidate = pool[i % len(pool)]
        if candidate == last_asset and len(pool) > 1:
            for alt in pool:
                if alt != last_asset:
                    candidate = alt
                    break
        asset_sequence.append(candidate)
        last_asset = candidate

    clip_entries = []
    t_cur = 0.0
    for i in range(num_clips):
        dur = clip_dur if i < num_clips - 1 else max(3.0, total_duration - t_cur)
        motion = motion_styles[i % len(motion_styles)]
        if i > 0 and motion == clip_entries[-1]["motion"]:
            motion = motion_styles[(i + 1) % len(motion_styles)]
        clip_entries.append(
            {
                "image": asset_sequence[i],
                "start": t_cur,
                "end": t_cur + dur,
                "duration": dur,
                "motion": motion,
            }
        )
        t_cur += dur

    return clip_entries


# ---------------------------------------------------------
# 6. HOOK, COVER & OUTRO OVERLAY RENDERERS (16:9)
# ---------------------------------------------------------
def create_hook_overlay_16_9(title: str, out_png: str) -> str:
    img = Image.new("RGBA", (VIDEO_WIDTH, VIDEO_HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img, "RGBA")

    draw.rectangle([0, 0, VIDEO_WIDTH, VIDEO_HEIGHT], fill=(7, 12, 24, 155))
    draw.rounded_rectangle(
        [180, 210, VIDEO_WIDTH - 180, VIDEO_HEIGHT - 210],
        radius=34,
        fill=(15, 23, 42, 225),
        outline=(56, 189, 248, 220),
        width=4,
    )

    f_badge = find_font(BENGALI_FONT_PATHS, 34)
    f_hook = find_font(BENGALI_FONT_PATHS, 64)
    f_sub = find_font(BENGALI_FONT_PATHS, 32)

    draw.text((240, 255), f"⚡ বিশেষ তথ্য • {BRAND_NAME}", font=f_badge, fill=(56, 189, 248, 255))

    clean_t = str(title or BRAND_NAME).strip()
    words = clean_t.split()
    lines, cur = [], ""
    for w in words:
        test = f"{cur} {w}".strip()
        bbox = draw.textbbox((0, 0), test, font=f_hook)
        if (bbox[2] - bbox[0]) <= (VIDEO_WIDTH - 480):
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    lines = lines[:3]

    y_pos = 350
    for ln in lines:
        draw.text((242, y_pos + 3), ln, font=f_hook, fill=(0, 0, 0, 200))
        draw.text((240, y_pos), ln, font=f_hook, fill=(255, 255, 255, 255))
        y_pos += 92

    draw.text(
        (240, VIDEO_HEIGHT - 295),
        "সম্পূর্ণ বিস্তারিত জানতে ভিডিওটি শেষ পর্যন্ত দেখুন",
        font=f_sub,
        fill=(226, 232, 240, 240),
    )
    img.save(out_png, "PNG")
    return out_png


def create_cover_frame_16_9(title: str, base_image_path: str, out_jpg: str) -> str:
    if base_image_path and os.path.exists(base_image_path):
        with Image.open(base_image_path) as im:
            base = _fit_cover_16_9(im.convert("RGB")).convert("RGBA")
    else:
        base = _create_themed_16_9_canvas(title or BRAND_NAME, seed_offset=5).convert("RGBA")

    draw = ImageDraw.Draw(base, "RGBA")
    draw.rectangle([0, 0, VIDEO_WIDTH, VIDEO_HEIGHT], fill=(8, 15, 30, 120))
    draw.rounded_rectangle(
        [130, 150, VIDEO_WIDTH - 130, VIDEO_HEIGHT - 150],
        radius=32,
        fill=(15, 23, 42, 210),
        outline=(250, 204, 21, 210),
        width=4,
    )

    f_top = find_font(BENGALI_FONT_PATHS, 34)
    f_title = find_font(BENGALI_FONT_PATHS, 66)
    f_foot = find_font(BENGALI_FONT_PATHS, 34)

    draw.text((190, 195), f"{BRAND_NAME_EN} • {BRAND_NAME}", font=f_top, fill=(250, 204, 21, 255))

    words = str(title or BRAND_NAME).strip().split()
    lines, cur = [], ""
    for w in words:
        test = f"{cur} {w}".strip()
        bbox = draw.textbbox((0, 0), test, font=f_title)
        if (bbox[2] - bbox[0]) <= (VIDEO_WIDTH - 380):
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    lines = lines[:3]

    y_pos = 295
    for ln in lines:
        draw.text((192, y_pos + 3), ln, font=f_title, fill=(0, 0, 0, 210))
        draw.text((190, y_pos), ln, font=f_title, fill=(255, 255, 255, 255))
        y_pos += 94

    draw.text(
        (190, VIDEO_HEIGHT - 245),
        "নির্ভরযোগ্য গাইড ও প্রয়োজনীয় তথ্য",
        font=f_foot,
        fill=(226, 232, 240, 240),
    )

    base.convert("RGB").save(out_jpg, "JPEG", quality=93)
    return out_jpg


def create_outro_overlay_16_9(out_png: str) -> str:
    img = Image.new("RGBA", (VIDEO_WIDTH, VIDEO_HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img, "RGBA")

    draw.rectangle([0, 0, VIDEO_WIDTH, VIDEO_HEIGHT], fill=(9, 13, 24, 215))
    draw.rounded_rectangle(
        [240, 240, VIDEO_WIDTH - 240, VIDEO_HEIGHT - 240],
        radius=36,
        fill=(15, 23, 42, 235),
        outline=(56, 189, 248, 220),
        width=4,
    )

    f_big = find_font(BENGALI_FONT_PATHS, 62)
    f_mid = find_font(BENGALI_FONT_PATHS, 38)
    f_sub = find_font(BENGALI_FONT_PATHS, 32)

    draw.text((310, 315), "ধন্যবাদ ভিডিওটি দেখার জন্য!", font=f_big, fill=(255, 255, 255, 255))
    draw.text((310, 420), f"আরও দরকারি আপডেট পেতে যুক্ত থাকুন {BRAND_NAME} এর সাথে", font=f_mid, fill=(56, 189, 248, 255))
    draw.text((310, 505), "লাইক, কমেন্ট ও শেয়ার করে পাশে থাকুন", font=f_sub, fill=(226, 232, 240, 235))

    img.save(out_png, "PNG")
    return out_png


# ---------------------------------------------------------
# 7. SUBTITLE & BRANDING OVERLAY ENGINE (16:9)
# ---------------------------------------------------------
def create_subtitle_overlay_16_9(text: str, out_png: str, is_hook: bool = False) -> str:
    img = Image.new("RGBA", (VIDEO_WIDTH, VIDEO_HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img, "RGBA")

    f_sub = find_font(BENGALI_FONT_PATHS, 42 if not is_hook else 46)
    clean_txt = str(text or "").strip()
    if not clean_txt:
        img.save(out_png, "PNG")
        return out_png

    words = clean_txt.split()
    lines, cur = [], ""
    max_w = VIDEO_WIDTH - 360
    for w in words:
        test = f"{cur} {w}".strip()
        bbox = draw.textbbox((0, 0), test, font=f_sub)
        if (bbox[2] - bbox[0]) <= max_w:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    lines = lines[:2]

    line_h = 56
    box_h = len(lines) * line_h + 28
    box_y1 = VIDEO_HEIGHT - 165 - box_h
    box_y2 = VIDEO_HEIGHT - 165

    max_line_w = 0
    for ln in lines:
        bb = draw.textbbox((0, 0), ln, font=f_sub)
        max_line_w = max(max_line_w, bb[2] - bb[0])

    box_x1 = max(120, (VIDEO_WIDTH - max_line_w) // 2 - 36)
    box_x2 = min(VIDEO_WIDTH - 120, (VIDEO_WIDTH + max_line_w) // 2 + 36)

    draw.rounded_rectangle(
        [box_x1, box_y1, box_x2, box_y2],
        radius=20,
        fill=(10, 15, 29, 210),
        outline=(56, 189, 248, 150),
        width=2,
    )

    ty = box_y1 + 14
    for ln in lines:
        bb = draw.textbbox((0, 0), ln, font=f_sub)
        lw = bb[2] - bb[0]
        tx = (VIDEO_WIDTH - lw) // 2
        draw.text((tx + 2, ty + 2), ln, font=f_sub, fill=(0, 0, 0, 220))
        draw.text((tx, ty), ln, font=f_sub, fill=(255, 255, 255, 255))
        ty += line_h

    img.save(out_png, "PNG")
    return out_png


def create_brand_watermark_16_9(out_png: str) -> str:
    img = Image.new("RGBA", (VIDEO_WIDTH, VIDEO_HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img, "RGBA")

    label_txt = BRAND_NAME_EN

    if LOGO_FILE and os.path.exists(LOGO_FILE):
        try:
            with Image.open(LOGO_FILE) as lg:
                lg_rgba = lg.convert("RGBA").resize((46, 46), Image.Resampling.LANCZOS)
                draw.rounded_rectangle([36, 32, 275, 88], radius=16, fill=(10, 15, 29, 170))
                img.alpha_composite(lg_rgba, (44, 37))
                f_wm = find_font(LATIN_FONT_PATHS, 28)
                draw.text((100, 44), label_txt, font=f_wm, fill=(255, 255, 255, 235))
                img.save(out_png, "PNG")
                return out_png
        except Exception:
            pass

    f_wm = find_font(LATIN_FONT_PATHS, 28)
    bb = draw.textbbox((0, 0), label_txt, font=f_wm)
    tw = bb[2] - bb[0]
    draw.rounded_rectangle([36, 34, 68 + tw, 84], radius=16, fill=(10, 15, 29, 170))
    draw.text((52, 46), label_txt, font=f_wm, fill=(255, 255, 255, 235))
    img.save(out_png, "PNG")
    return out_png


# ---------------------------------------------------------
# 8. 16:9 VIDEO RENDERER & AUDIO MIXER
# ---------------------------------------------------------
def _ensure_rgb_jpeg_ready(src_img: str, dst_jpg: str) -> str:
    try:
        with Image.open(src_img) as im:
            rgb = im.convert("RGB")
            fitted = _fit_cover_16_9(rgb)
            fitted.save(dst_jpg, "JPEG", quality=92)
        if os.path.exists(dst_jpg) and os.path.getsize(dst_jpg) > 500:
            return dst_jpg
    except Exception as exc:
        print(f"Image normalize warning ({src_img}): {exc}")
    fallback = _create_themed_16_9_canvas(BRAND_NAME, seed_offset=7)
    fallback.save(dst_jpg, "JPEG", quality=92)
    return dst_jpg


def render_motion_clip_16_9(clip_entry: Dict, out_mp4: str):
    raw_img = clip_entry["image"]
    safe_dir = os.path.dirname(out_mp4) or "."
    img_path = _ensure_rgb_jpeg_ready(raw_img, os.path.join(safe_dir, f"safe_{os.path.basename(raw_img)}"))
    dur = max(2.0, float(clip_entry["duration"]))
    motion = clip_entry.get("motion", "zoom_in_center")
    p = f"min(1\,t/{dur:.3f})"

    w_scale = int(VIDEO_WIDTH * 1.18)
    h_scale = int(VIDEO_HEIGHT * 1.18)
    if w_scale % 2 != 0:
        w_scale += 1
    if h_scale % 2 != 0:
        h_scale += 1

    dx_max = max(2, w_scale - VIDEO_WIDTH)
    dy_max = max(2, h_scale - VIDEO_HEIGHT)

    if motion == "zoom_in_center":
        crop_expr = (
            f"w='{VIDEO_WIDTH}+({w_scale}-{VIDEO_WIDTH})*(1-{p})':"
            f"h='{VIDEO_HEIGHT}+({h_scale}-{VIDEO_HEIGHT})*(1-{p})':"
            f"x='(iw-w)/2':y='(ih-h)/2'"
        )
    elif motion == "zoom_out_center":
        crop_expr = (
            f"w='{VIDEO_WIDTH}+({w_scale}-{VIDEO_WIDTH})*{p}':"
            f"h='{VIDEO_HEIGHT}+({h_scale}-{VIDEO_HEIGHT})*{p}':"
            f"x='(iw-w)/2':y='(ih-h)/2'"
        )
    elif motion == "pan_left_to_right":
        crop_expr = (
            f"w='{VIDEO_WIDTH}':h='{VIDEO_HEIGHT}':"
            f"x='{dx_max}*{p}':y='({h_scale}-{VIDEO_HEIGHT})/2'"
        )
    elif motion == "pan_right_to_left":
        crop_expr = (
            f"w='{VIDEO_WIDTH}':h='{VIDEO_HEIGHT}':"
            f"x='{dx_max}*(1-{p})':y='({h_scale}-{VIDEO_HEIGHT})/2'"
        )
    elif motion == "drift_top_left":
        crop_expr = (
            f"w='{VIDEO_WIDTH}':h='{VIDEO_HEIGHT}':"
            f"x='{int(dx_max*0.65)}*(1-{p})':y='{int(dy_max*0.65)}*(1-{p})'"
        )
    else:
        crop_expr = (
            f"w='{VIDEO_WIDTH}':h='{VIDEO_HEIGHT}':"
            f"x='{int(dx_max*0.65)}*{p}':y='{int(dy_max*0.65)}*{p}'"
        )

    vf = (
        f"scale={w_scale}:{h_scale}:flags=lanczos,"
        f"crop={crop_expr},"
        f"scale={VIDEO_WIDTH}:{VIDEO_HEIGHT}:flags=lanczos,fps={FPS},setsar=1"
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-threads", "2",
            "-loop", "1", "-framerate", str(FPS), "-i", img_path,
            "-t", f"{dur:.3f}",
            "-vf", vf,
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
            "-pix_fmt", "yuv420p", "-an",
            out_mp4,
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def mix_voice_and_bgm(voice_wav: str, total_duration: float, out_aac: str, work_dir: str):
    if BGM_FILE and os.path.exists(BGM_FILE) and os.path.getsize(BGM_FILE) > 1000:
        outro_start = max(0.0, total_duration - OUTRO_DURATION)
        bgm_vol_expr = (
            f"volume='if(gte(t,{outro_start:.2f}),{BGM_OUTRO_VOLUME},{BGM_VOICE_VOLUME})':eval=frame"
        )
        subprocess.run(
            [
                "ffmpeg", "-y", "-threads", "2",
                "-i", voice_wav,
                "-stream_loop", "-1", "-i", BGM_FILE,
                "-filter_complex",
                (
                    f"[0:a]apad=whole_dur={total_duration:.3f}[v];"
                    f"[1:a]aloop=loop=-1:size=2e+09,atrim=duration={total_duration:.3f},{bgm_vol_expr}[b];"
                    f"[v][b]amix=inputs=2:duration=first:dropout_transition=2,loudnorm=I=-16:TP=-1.5:LRA=11[aout]"
                ),
                "-map", "[aout]",
                "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
                out_aac,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    else:
        subprocess.run(
            [
                "ffmpeg", "-y", "-threads", "2",
                "-i", voice_wav,
                "-af", f"apad=whole_dur={total_duration:.3f},loudnorm=I=-16:TP=-1.5:LRA=11",
                "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
                out_aac,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )


def assemble_final_16_9_video(
    topic_id: str,
    title: str,
    script: str,
    image_urls: List[str],
    work_dir: str,
) -> Tuple[str, str, float]:
    os.makedirs(work_dir, exist_ok=True)
    voice_wav, kinetic_segments = generate_natural_voiceover(script, work_dir)

    probe = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", voice_wav,
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    try:
        voice_dur = max(4.0, float(probe.stdout.strip()))
    except Exception:
        voice_dur = 10.0

    total_duration = voice_dur + OUTRO_DURATION
    audio_aac = os.path.join(work_dir, "final_audio.aac")
    mix_voice_and_bgm(voice_wav, total_duration, audio_aac, work_dir)

    clip_entries = prepare_16_9_visual_clips(title, script, image_urls, work_dir, total_duration)
    rendered_clips = []
    for idx, c_entry in enumerate(clip_entries):
        c_mp4 = os.path.join(work_dir, f"clip_{idx:02d}.mp4")
        render_motion_clip_16_9(c_entry, c_mp4)
        if os.path.exists(c_mp4):
            rendered_clips.append(c_mp4)

    base_video_mp4 = os.path.join(work_dir, "base_visual_16_9.mp4")
    if len(rendered_clips) == 1:
        subprocess.run(
            ["ffmpeg", "-y", "-i", rendered_clips[0], "-c", "copy", base_video_mp4],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    elif len(rendered_clips) > 1:
        list_txt = os.path.join(work_dir, "clips_concat.txt")
        with open(list_txt, "w", encoding="utf-8") as f:
            for rc in rendered_clips:
                f.write(f"file '{os.path.abspath(rc).replace(chr(92), '/')}'\n")
        subprocess.run(
            [
                "ffmpeg", "-y", "-threads", "2",
                "-f", "concat", "-safe", "0", "-i", list_txt,
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
                "-pix_fmt", "yuv420p", "-an",
                base_video_mp4,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    else:
        fallback_img = os.path.join(work_dir, "fallback_bg.jpg")
        _create_themed_16_9_canvas(title or BRAND_NAME, 1).save(fallback_img, "JPEG")
        subprocess.run(
            [
                "ffmpeg", "-y", "-loop", "1", "-i", fallback_img,
                "-t", f"{total_duration:.3f}",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
                "-pix_fmt", "yuv420p", "-an",
                base_video_mp4,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    hook_png = create_hook_overlay_16_9(title, os.path.join(work_dir, "hook_overlay.png"))
    outro_png = create_outro_overlay_16_9(os.path.join(work_dir, "outro_overlay.png"))
    wm_png = create_brand_watermark_16_9(os.path.join(work_dir, "wm_overlay.png"))

    thumb_path = os.path.join(OUTPUT_DIR, f"long_thumb_{topic_id}.jpg")
    first_img = clip_entries[0]["image"] if clip_entries else ""
    create_cover_frame_16_9(title, first_img, thumb_path)

    sub_overlay_items = []
    for s_idx, seg in enumerate(kinetic_segments):
        st = max(0.0, float(seg["start"]))
        en = min(voice_dur, float(seg["end"]))
        if en - st < 0.15:
            continue
        spng = os.path.join(work_dir, f"sub_{s_idx:03d}.png")
        create_subtitle_overlay_16_9(seg["text"], spng, is_hook=bool(seg.get("is_hook")))
        sub_overlay_items.append((spng, st, en))

    inputs = ["-i", base_video_mp4, "-i", audio_aac, "-i", hook_png, "-i", outro_png, "-i", wm_png]
    for spng, _, _ in sub_overlay_items:
        inputs.extend(["-i", spng])

    filter_parts = ["[0:v]setpts=PTS-STARTPTS[v0]"]
    cur_label = "v0"

    nxt = "v_wm"
    filter_parts.append(f"[{cur_label}][4:v]overlay=0:0:shortest=1[{nxt}]")
    cur_label = nxt

    nxt = "v_hk"
    filter_parts.append(
        f"[{cur_label}][2:v]overlay=0:0:enable='between(t,0,{HOOK_DURATION:.2f})':shortest=1[{nxt}]"
    )
    cur_label = nxt

    for idx_s, (_, st, en) in enumerate(sub_overlay_items):
        in_idx = 5 + idx_s
        nxt = f"v_s{idx_s}"
        filter_parts.append(
            f"[{cur_label}][{in_idx}:v]overlay=0:0:enable='between(t,{st:.3f},{en:.3f})':shortest=1[{nxt}]"
        )
        cur_label = nxt

    outro_start = max(0.0, total_duration - OUTRO_DURATION)
    nxt = "v_out"
    filter_parts.append(
        f"[{cur_label}][3:v]overlay=0:0:enable='gte(t,{outro_start:.3f})':shortest=1[{nxt}]"
    )
    cur_label = nxt

    filter_complex = ";".join(filter_parts)
    final_mp4 = os.path.join(OUTPUT_DIR, f"long_video_{topic_id}.mp4")

    cmd = ["ffmpeg", "-y", "-threads", "2"] + inputs + [
        "-filter_complex", filter_complex,
        "-map", f"[{cur_label}]", "-map", "1:a",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
        final_mp4,
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    gc.collect()
    return final_mp4, thumb_path, total_duration


# ---------------------------------------------------------
# 9. MAIN WORKFLOW EXECUTION (QUEUE & TOPIC DISCOVERY)
# ---------------------------------------------------------
def _parse_image_urls(raw_val) -> List[str]:
    if not raw_val:
        return []
    if isinstance(raw_val, list):
        return [str(x).strip() for x in raw_val if str(x).strip().startswith(("http://", "https://"))]
    s = str(raw_val).strip()
    if s.startswith("["):
        try:
            arr = json.loads(s)
            if isinstance(arr, list):
                return [str(x).strip() for x in arr if str(x).strip().startswith(("http://", "https://"))]
        except Exception:
            pass
    parts = re.split(r"[\s,|;]+", s)
    return [p.strip() for p in parts if p.strip().startswith(("http://", "https://"))]


def process_pending_long_videos():
    print(f"Starting 16:9 {BRAND_NAME_EN} Long Video Production Pipeline v15.6...")
    spreadsheet = get_google_sheet()

    ws_queue = get_or_create_worksheet(spreadsheet, "LongVideoQueue", QUEUE_HEADERS)
    sync_from_production_sheets(spreadsheet, ws_queue)

    rows = ws_queue.get_all_values()
    if not rows or len(rows) < 2:
        print("LongVideoQueue has no data rows.")
        return

    headers = rows[0]
    cmap = col_index_map(headers)

    def get_col(row: list, name: str, default: str = "") -> str:
        idx = cmap.get(name)
        if idx is not None and idx < len(row):
            return str(row[idx] or "").strip()
        return default

    def set_col(row_num_1based: int, name: str, value: str):
        idx = cmap.get(name)
        if idx is not None:
            ws_queue.update_cell(row_num_1based, idx + 1, value)

    generated_count = 0
    for r_idx in range(1, len(rows)):
        if generated_count >= MAX_VIDEOS:
            break

        row = rows[r_idx]
        row_num = r_idx + 1
        t_id = get_col(row, "Topic ID") or f"T{row_num:03d}"
        status = get_col(row, "Status").upper()

        if TOPIC_ID and str(t_id).strip() != str(TOPIC_ID).strip():
            continue

        if not TOPIC_ID and status not in ("", "PENDING", "QUEUED", "NEW", "REGEN", "REGENERATE"):
            continue

        title = get_col(row, "Title") or f"{BRAND_NAME} বিশেষ প্রতিবেদন"
        script = get_col(row, "Script")
        if not script:
            print(f"Skipping Topic {t_id}: empty Script.")
            continue

        img_urls = _parse_image_urls(get_col(row, "Image URLs"))
        work_dir = os.path.join(WORK_DIR_ROOT, f"topic_{t_id}_{int(time.time())}")

        print(f"Rendering 16:9 long video for Topic ID={t_id} | Title={title}")
        set_col(row_num, "Status", "PROCESSING")
        set_col(row_num, "Updated At", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

        try:
            mp4_path, thumb_path, dur_sec = assemble_final_16_9_video(
                topic_id=t_id,
                title=title,
                script=script,
                image_urls=img_urls,
                work_dir=work_dir,
            )
            rel_info = upload_release_asset(mp4_path, thumb_path, t_id)
            tg_msg_id = send_four_button_approval(
                topic_id=t_id,
                title=title,
                mp4_path=mp4_path,
                thumb_path=thumb_path,
                release_info=rel_info,
                duration_sec=dur_sec,
                work_dir=work_dir,
            )

            set_col(row_num, "Status", "PENDING_APPROVAL")
            set_col(row_num, "Video URL", rel_info.get("asset_url", ""))
            set_col(row_num, "Release URL", rel_info.get("release_url", ""))
            if tg_msg_id:
                set_col(row_num, "Telegram Msg ID", tg_msg_id)
            set_col(row_num, "Updated At", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
            generated_count += 1
        except Exception as exc:
            print(f"Error processing Topic {t_id}: {exc}")
            set_col(row_num, "Status", "ERROR")
            set_col(row_num, "Updated At", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

    print(f"Completed 16:9 long video run (v15.6). Generated: {generated_count}")


if __name__ == "__main__":
    process_pending_long_videos()
