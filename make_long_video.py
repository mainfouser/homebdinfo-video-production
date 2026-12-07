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

BGM_VOICE_VOLUME = 0.22
BGM_OUTRO_VOLUME = 0.35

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
    caption_lines.append("▶️ প্লেয়ারে দেখার পর পছন্দ হলে নিচের বাটন দিয়ে অনুমোদন করুন:")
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
                return
        except Exception as exc:
            print(f"Telegram sendVideo error: {exc}")
        finally:
            for f_obj in files.values():
                try:
                    f_obj.close()
                except Exception:
                    pass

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
# 4. VOICEOVER, SCRIPT CLEANING & PROSODY ENGINE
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
        if stripped_prefix:
            cleaned_lines.append(stripped_prefix)

    joined = " ".join(cleaned_lines)
    return re.sub(r"\s+", " ", joined).strip()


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
    t = re.sub(r"https?://(?:www\.)?homebdinfo\.com\S*", BRAND_NAME, t, flags=re.IGNORECASE)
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
    for s_idx, sent in enumerate(raw_sentences):
        clauses.append({"text": sent, "sent_idx": s_idx, "total_sents": len(raw_sentences)})
    return clauses


async def _synthesize_phrase(text: str, out_path: str, rate: str, pitch: str, voice: str = VOICE_NAME):
    comm = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
    await comm.save(out_path)


def _get_media_duration(media_path: str, default_dur: float = 0.50) -> float:
    try:
        probe = subprocess.run(
            [
                "ffprobe", "-v", "error", "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1", media_path,
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        return max(0.10, float(probe.stdout.strip()))
    except Exception:
        return default_dur


def _concat_wav_files_via_list(wav_files: List[str], out_wav: str, work_dir: str):
    valid_files = [wf for wf in wav_files if wf and os.path.exists(wf) and os.path.getsize(wf) > 44]
    if not valid_files:
        return

    list_txt = os.path.join(work_dir, f"concat_list_{int(time.time()*1000)%100000}.txt")
    with open(list_txt, "w", encoding="utf-8") as lf:
        for vf in valid_files:
            abs_vf = os.path.abspath(vf).replace(chr(92), "/")
            lf.write(f"file '{abs_vf}'\n")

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
    if os.path.exists(list_txt):
        try:
            os.remove(list_txt)
        except Exception:
            pass


def generate_natural_voiceover(script: str, work_dir: str) -> str:
    cleaned = clean_voiceover_script(script)
    clauses = split_clauses_for_tts(cleaned)

    segment_files = []
    for idx, c_info in enumerate(clauses):
        clause_text = c_info["text"]
        raw_mp3 = os.path.join(work_dir, f"tts_{idx}.mp3")
        wav_seg = os.path.join(work_dir, f"tts_{idx}.wav")
        try:
            asyncio.run(_synthesize_phrase(clause_text, raw_mp3, "+0%", "+0Hz", voice=VOICE_NAME))
            if os.path.exists(raw_mp3) and os.path.getsize(raw_mp3) > 100:
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-threads", "2", "-i", raw_mp3,
                        "-acodec", "pcm_s16le", "-ar", "44100", "-ac", "2", wav_seg,
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                segment_files.append(wav_seg)
        except Exception as exc:
            print(f"TTS Error: {exc}")
        finally:
            if os.path.exists(raw_mp3):
                os.remove(raw_mp3)

    raw_concat_wav = os.path.join(work_dir, "voiceover_raw.wav")
    final_voice_wav = os.path.join(work_dir, "voiceover_full.wav")

    _concat_wav_files_via_list(segment_files, raw_concat_wav, work_dir)

    # ইকুয়ালাইজার ও স্পষ্ট সাউন্ড তৈরির ফিল্টার
    subprocess.run(
        [
            "ffmpeg", "-y", "-threads", "2", "-i", raw_concat_wav,
            "-af", (
                "highpass=f=80,"
                "equalizer=f=180:t=q:w=1.2:g=1.5,"
                "equalizer=f=3200:t=q:w=1.5:g=1.2,"
                "acompressor=threshold=-18dB:ratio=2.2:attack=10:release=140,"
                "loudnorm=I=-14:TP=-1.0:LRA=11"
            ),
            "-acodec", "pcm_s16le", "-ar", "44100", "-ac", "2", final_voice_wav,
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    for sf in segment_files + [raw_concat_wav]:
        if os.path.exists(sf):
            os.remove(sf)

    return final_voice_wav


# ---------------------------------------------------------
# 5. TYPOGRAPHY & VISUAL DESIGN ENGINE
# ---------------------------------------------------------
MIXED_TOKEN_PATTERN = re.compile(r"[A-Za-z0-9]+(?:[-–—./:][A-Za-z0-9]+)*|[@|•]+|[^A-Za-z0-9@|•]+")
LATIN_TOKEN_PATTERN = re.compile(r"^[A-Za-z0-9]+(?:[-–—./:][A-Za-z0-9]+)*$")


def render_two_tone_text_line(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    text: str,
    bn_font: ImageFont.FreeTypeFont,
    en_font: ImageFont.FreeTypeFont,
    base_fill=(15, 23, 42, 255),
):
    tokens = MIXED_TOKEN_PATTERN.findall(text)
    cursor_x = x
    for tok in tokens:
        is_latin = bool(LATIN_TOKEN_PATTERN.match(tok))
        fnt = en_font if is_latin else bn_font
        draw.text((cursor_x, y), tok, font=fnt, fill=base_fill)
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
    return bg


def _build_cinematic_backdrop_16x9(seed_clip: Optional[str], work_dir: str) -> Image.Image:
    return _build_pastel_gradient_bokeh_base()


# ---------------------------------------------------------
# 6. CLOUDFLARE-SAFE SCREENSHOT & DYNAMIC CARDS ENGINE
# ---------------------------------------------------------
def create_thumbnail_jpg(title: str, out_jpg: str):
    canvas = _build_pastel_gradient_bokeh_base()
    draw = ImageDraw.Draw(canvas)
    bn_t = find_font(BENGALI_FONT_PATHS, 64)
    en_t = find_font(LATIN_FONT_PATHS, 58)
    lines = wrap_text_by_pixel(draw, title, bn_t, en_t, VIDEO_WIDTH - 260)[:3]

    line_h = 90
    box_h = len(lines) * line_h + 88
    box_y0 = max(240, (VIDEO_HEIGHT - box_h) // 2)
    box_y1 = box_y0 + box_h

    draw.rounded_rectangle([76, box_y0, VIDEO_WIDTH - 76, box_y1], radius=34, fill=(255, 255, 255, 248), outline=(226, 232, 240, 255), width=2)
    for idx, ln in enumerate(lines):
        lw = measure_mixed_text_width(draw, ln, bn_t, en_t)
        lx = (VIDEO_WIDTH - lw) // 2
        ly = box_y0 + 44 + idx * line_h
        render_two_tone_text_line(draw, lx, ly, ln, bn_t, en_t, base_fill=(15, 23, 42, 255))

    canvas.convert("RGB").save(out_jpg, "JPEG", quality=94)


def build_animated_outro_clip(out_mp4: str, work_dir: str, duration: float = OUTRO_DURATION):
    frames_dir = os.path.join(work_dir, "outro_frames")
    os.makedirs(frames_dir, exist_ok=True)
    n_frames = max(1, int(round(duration * FPS)))
    backdrop_base = _build_pastel_gradient_bokeh_base()

    bn_h1 = find_font(BENGALI_FONT_PATHS, 48)
    en_h1 = find_font(LATIN_FONT_PATHS, 44)

    for f_idx in range(n_frames):
        img = backdrop_base.copy()
        draw = ImageDraw.Draw(img)
        draw.rounded_rectangle([180, 165, VIDEO_WIDTH - 180, VIDEO_HEIGHT - 155], radius=36, fill=(255, 255, 255, 248), outline=(226, 232, 240, 255), width=2)

        h1 = "নিয়মিত সঠিক তথ্য পেতে সাবস্ক্রাইব করে সাথেই থাকুন"
        w1 = measure_mixed_text_width(draw, h1, bn_h1, en_h1)
        render_two_tone_text_line(draw, (VIDEO_WIDTH - w1) // 2, 480, h1, bn_h1, en_h1, base_fill=(15, 23, 42, 255))

        fp = os.path.join(frames_dir, f"outro_{f_idx:04d}.png")
        img.convert("RGB").save(fp, "PNG")

    subprocess.run(
        [
            "ffmpeg", "-y", "-threads", "2", "-framerate", str(FPS),
            "-i", os.path.join(frames_dir, "outro_%04d.png"),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-pix_fmt", "yuv420p", "-t", f"{duration:.2f}", out_mp4,
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def create_dynamic_topic_graphic_clip(
    headline: str,
    bullet_points: List[str],
    work_dir: str,
    clip_idx: int,
    duration: int = 7,
) -> Optional[str]:
    """ভিডিওর গুরুত্বপূর্ণ তথ্যভিত্তিক ডায়নামিক পয়েন্ট কার্ড তৈরি করে"""
    try:
        card_frames_dir = os.path.join(work_dir, f"tv_card_frames_{clip_idx}")
        os.makedirs(card_frames_dir, exist_ok=True)
        clip_mp4 = os.path.join(work_dir, f"motion_card_16x9_{clip_idx}.mp4")

        anim_fps = 12
        n_frames = max(1, duration * anim_fps)

        backdrop = _build_pastel_gradient_bokeh_base()
        bn_h = find_font(BENGALI_FONT_PATHS, 46)
        en_h = find_font(LATIN_FONT_PATHS, 42)
        bn_pt = find_font(BENGALI_FONT_PATHS, 34)
        en_pt = find_font(LATIN_FONT_PATHS, 32)

        for f_i in range(n_frames):
            frame = backdrop.copy()
            draw = ImageDraw.Draw(frame)

            cx0, cy0, cx1, cy1 = 150, 150, VIDEO_WIDTH - 150, VIDEO_HEIGHT - 150
            draw.rounded_rectangle([cx0, cy0, cx1, cy1], radius=28, fill=(255, 255, 255, 250), outline=(22, 163, 74, 190), width=3)

            cur_y = cy0 + 60
            render_two_tone_text_line(draw, cx0 + 60, cur_y, headline[:45], bn_h, en_h, base_fill=(15, 23, 42, 255))
            cur_y += 75
            draw.line([(cx0 + 60, cur_y), (cx1 - 60, cur_y)], fill=(226, 232, 240, 255), width=2)
            cur_y += 40

            for pt in bullet_points[:3]:
                plines = wrap_text_by_pixel(draw, pt, bn_pt, en_pt, (cx1 - cx0) - 160)[:2]
                for pl in plines:
                    render_two_tone_text_line(draw, cx0 + 80, cur_y, f"• {pl}", bn_pt, en_pt, base_fill=(30, 41, 59, 255))
                    cur_y += 50
                cur_y += 15

            fp = os.path.join(card_frames_dir, f"cframe_{f_i:04d}.png")
            frame.convert("RGB").save(fp, "PNG")

        subprocess.run(
            [
                "ffmpeg", "-y", "-threads", "2", "-framerate", str(anim_fps),
                "-i", os.path.join(card_frames_dir, "cframe_%04d.png"),
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                "-pix_fmt", "yuv420p", "-r", str(FPS), "-t", f"{duration:.2f}", clip_mp4,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return clip_mp4
    except Exception:
        return None


# ---------------------------------------------------------
# 7. FINAL VIDEO ASSEMBLY WITH ZERO SUBTITLES & CLEAN BGM
# ---------------------------------------------------------
def build_final_long_video(
    title: str,
    voice_wav: str,
    visual_clips: List[str],
    thumbnail_jpg: str,
    output_mp4: str,
    work_dir: str,
    script_text: str = "",
) -> float:
    voice_dur = _get_media_duration(voice_wav, default_dur=2.0)
    total_duration = voice_dur + OUTRO_DURATION

    outro_mp4 = os.path.join(work_dir, "outro_animated_16x9.mp4")
    build_animated_outro_clip(outro_mp4, work_dir, duration=OUTRO_DURATION)

    # সিনের টাইমলাইন তৈরি
    base_mp4 = os.path.join(work_dir, "base_layer_16x9.mp4")
    concat_list_path = os.path.join(work_dir, "visual_timeline_concat.txt")

    valid_clips = [cp for cp in visual_clips if cp and os.path.exists(cp)]
    if not valid_clips:
        # ফলব্যাক কার্ড জেনারেটর
        card1 = create_dynamic_topic_graphic_clip(title, [script_text[:60]], work_dir, 1, 8)
        valid_clips = [card1] if card1 else []

    timeline_clips = []
    elapsed = 0.0
    idx = 0
    while elapsed < voice_dur + 2.0 and valid_clips:
        clip = valid_clips[idx % len(valid_clips)]
        timeline_clips.append(clip)
        elapsed += _get_media_duration(clip, default_dur=6.0)
        idx += 1

    with open(concat_list_path, "w", encoding="utf-8") as cf:
        for cpath in timeline_clips:
            abs_p = os.path.abspath(cpath).replace(chr(92), "/")
            cf.write(f"file '{abs_p}'\n")

    subprocess.run(
        [
            "ffmpeg", "-y", "-threads", "2",
            "-f", "concat", "-safe", "0", "-i", concat_list_path,
            "-vf", f"scale={VIDEO_WIDTH}:{VIDEO_HEIGHT}:force_original_aspect_ratio=increase,crop={VIDEO_WIDTH}:{VIDEO_HEIGHT},fps={FPS},format=yuv420p",
            "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-pix_fmt", "yuv420p", "-t", f"{voice_dur:.2f}", base_mp4,
        ],
        check=True,
    )

    # ব্যাকগ্রাউন্ড মিউজিক হ্যান্ডলিং (BGM ফাইল না থাকলে সফট সিন্থ তৈরি হবে)
    effective_bgm_path = BGM_FILE if os.path.exists(BGM_FILE) else ""
    if not effective_bgm_path:
        synth_bgm = os.path.join(work_dir, "soft_ambient_bgm.wav")
        try:
            bar_dur = 4.0
            total_bars = max(2, int(math.ceil((total_duration + 1.5) / bar_dur)))
            bar_wavs = []
            for b_i in range(total_bars):
                bw = os.path.join(work_dir, f"bgm_bar_{b_i:03d}.wav")
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-threads", "2",
                        "-f", "lavfi", "-i", f"sine=frequency=220:sample_rate=44100:duration={bar_dur:.2f}",
                        "-filter_complex", "[0:a]volume=0.015,lowpass=f=600[aout]",
                        "-map", "[aout]", "-t", f"{bar_dur:.2f}", bw,
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                if os.path.exists(bw):
                    bar_wavs.append(bw)
            if bar_wavs:
                _concat_wav_files_via_list(bar_wavs, synth_bgm, work_dir)
                effective_bgm_path = synth_bgm
        except Exception:
            effective_bgm_path = ""

    final_inputs = [
        "-i", base_mp4,
        "-i", voice_wav,
        "-i", outro_mp4,
    ]

    bgm_idx = None
    if effective_bgm_path:
        final_inputs.extend(["-stream_loop", "-1", "-t", f"{total_duration:.2f}", "-i", effective_bgm_path])
        bgm_idx = 3

    # ফিল্টার ফিলিপিন্স (সাবটাইটেল ছাড়া শুধুমাত্র ব্যাকগ্রাউন্ড, ভয়েস ও BGM)
    f_parts = [
        f"[0:v]scale={VIDEO_WIDTH}:{VIDEO_HEIGHT},format=yuv420p,tpad=stop_mode=clone:stop_duration={OUTRO_DURATION:.2f}[v_base]",
        f"[v_base][2:v]overlay=0:0:enable='between(t,{voice_dur:.2f},{total_duration:.2f})'[v_final]",
    ]

    if bgm_idx is not None:
        f_parts.extend([
            f"[{bgm_idx}:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,volume={BGM_VOICE_VOLUME:.2f}[bgm_clean]",
            f"[1:a]apad=pad_dur={OUTRO_DURATION:.2f}[v_pad]",
            f"[v_pad][bgm_clean]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,volume=1.05[a_final]",
        ])
    else:
        f_parts.append(f"[1:a]apad=pad_dur={OUTRO_DURATION:.2f}[a_final]")

    subprocess.run(
        [
            "ffmpeg", "-y", "-threads", "2", *final_inputs,
            "-filter_complex", ";".join(f_parts),
            "-map", "[v_final]", "-map", "[a_final]",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            "-c:a", "aac", "-b:a", "128k", "-r", str(FPS),
            "-t", f"{total_duration:.2f}", output_mp4,
        ],
        check=True,
    )
    return total_duration


# ---------------------------------------------------------
# 8. MAIN EXECUTION PIPELINE
# ---------------------------------------------------------
def main():
    print(f"Starting Clean 16:9 {BRAND_NAME_EN} Long Video Pipeline...")
    spreadsheet = get_google_sheet()
    script_ws = get_or_create_worksheet(spreadsheet, "Video Script", ["Topic ID", "Video Title", "Hook", "Voiceover Script"])

    script_rows = script_ws.get_all_values()
    if len(script_rows) < 2:
        return

    s_headers = script_rows[0]
    smap = col_index_map(s_headers)

    for r in script_rows[1:2]:
        tid = str(r[0]).strip()
        title = str(r[smap.get("Video Title", 1)]).strip()
        voice_script = str(r[smap.get("Voiceover Script", 3)] if len(r) > 3 else "").strip()

        with tempfile.TemporaryDirectory(dir=WORK_DIR_ROOT) as work_dir:
            thumb_jpg = os.path.join(work_dir, f"thumb_{tid}_16x9.jpg")
            out_mp4 = os.path.join(OUTPUT_DIR, f"{tid}_16x9.mp4")

            voice_wav = generate_natural_voiceover(voice_script, work_dir)

            # প্রয়োজনীয় ডায়নামিক সিন ট্রানজিশন তৈরি
            clip1 = create_dynamic_topic_graphic_clip(title, [voice_script[:70]], work_dir, 1, 8)
            clip2 = create_dynamic_topic_graphic_clip(title, [voice_script[70:140]], work_dir, 2, 8)
            combined_clips = [c for c in [clip1, clip2] if c]

            create_thumbnail_jpg(title, thumb_jpg)

            duration_sec = build_final_long_video(
                title=title,
                voice_wav=voice_wav,
                visual_clips=combined_clips,
                thumbnail_jpg=thumb_jpg,
                output_mp4=out_mp4,
                work_dir=work_dir,
                script_text=voice_script,
            )

            release_info = upload_release_asset(out_mp4, thumb_jpg, tid)
            send_four_button_approval(tid, title, out_mp4, thumb_jpg, release_info, duration_sec, work_dir=work_dir)


if __name__ == "__main__":
    main()
