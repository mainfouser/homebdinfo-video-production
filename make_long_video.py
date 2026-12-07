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

PIXABAY_API_KEY = os.environ.get("PIXABAY_API_KEY", "").strip()
PEXELS_API_KEY = os.environ.get("PEXELS_API_KEY", "").strip()

GITHUB_TOKEN = (os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or "").strip()
GITHUB_REPOSITORY = (os.environ.get("GITHUB_REPOSITORY") or os.environ.get("GH_REPO") or "").strip()
GITHUB_RUN_NUMBER = os.environ.get("GITHUB_RUN_NUMBER", "1").strip()

BRAND_NAME = "হোম বিডি ইনফো"
BRAND_NAME_EN = "HomeBDinfo"

BGM_FILE = "bgm.mp3"
LOGO_FILE = "logo.png"

BGM_VOICE_VOLUME = 0.28
BGM_OUTRO_VOLUME = 0.38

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
    caption_lines.append("▶️ প্লেয়ারে প্লে করে দেখুন। প্রয়োজনে অনুমোদন বাটন ব্যবহার করুন:")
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
        except Exception as exc:
            print(f"Telegram sendVideo file upload error: {exc}")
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
    for pat, repl in SALAM_FIX_PATTERNS:
        joined = pat.sub(repl, joined)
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
    t = re.sub(r"```[\s\S]*?```", " ", t)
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
        sub_parts = [sp.strip() for sp in re.split(r"(?<=[,;:])\s+", sent) if sp.strip()] if len(sent) > 135 else [sent]

        merged = []
        for sp in sub_parts:
            if not merged:
                merged.append(sp)
            elif len(merged[-1]) + len(sp) + 1 <= 145:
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
    return chunks


def generate_natural_voiceover(script: str, work_dir: str) -> Tuple[str, List[Dict]]:
    cleaned = clean_voiceover_script(script)
    clauses = split_clauses_for_tts(cleaned)

    segment_files = []
    kinetic_segments = []
    current_time = 0.0

    for idx, c_info in enumerate(clauses):
        clause_text = c_info["text"]
        rate, pitch = "+0%", "+0Hz"
        end_pause = 0.32 if c_info["is_sentence_end"] else 0.12

        raw_mp3 = os.path.join(work_dir, f"tts_{idx}.mp3")
        raw_wav = os.path.join(work_dir, f"tts_raw_{idx}.wav")
        wav_seg = os.path.join(work_dir, f"tts_{idx}.wav")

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
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-threads", "2", "-i", raw_wav,
                        "-af", "apad=pad_dur=0.20",
                        "-acodec", "pcm_s16le", "-ar", "44100", "-ac", "2", wav_seg,
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
        except Exception as exc:
            print(f"Warning: TTS segment {idx} error: {exc}")

        for tmp_f in (raw_mp3, raw_wav):
            if os.path.exists(tmp_f):
                try:
                    os.remove(tmp_f)
                except Exception:
                    pass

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

    raw_concat_wav = os.path.join(work_dir, "voiceover_raw.wav")
    final_voice_wav = os.path.join(work_dir, "voiceover_full.wav")

    list_txt = os.path.join(work_dir, "concat_tts.txt")
    with open(list_txt, "w", encoding="utf-8") as lf:
        for sf in segment_files:
            lf.write(f"file '{os.path.abspath(sf)}'\n")

    subprocess.run(
        [
            "ffmpeg", "-y", "-threads", "2",
            "-f", "concat", "-safe", "0", "-i", list_txt,
            "-acodec", "pcm_s16le", "-ar", "44100", "-ac", "2", raw_concat_wav,
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    subprocess.run(
        [
            "ffmpeg", "-y", "-threads", "2", "-i", raw_concat_wav,
            "-af", "highpass=f=80,equalizer=f=180:t=q:w=1.2:g=1.4,loudnorm=I=-15.5:TP=-1.5:LRA=11",
            "-acodec", "pcm_s16le", "-ar", "44100", "-ac", "2", final_voice_wav,
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    return final_voice_wav, kinetic_segments


# ---------------------------------------------------------
# 5. DYNAMIC COLOR DOMAIN THEMES & TYPOGRAPHY
# ---------------------------------------------------------
MIXED_TOKEN_PATTERN = re.compile(
    r"[A-Za-z0-9]+(?:[-–—./:][A-Za-z0-9]+)*|[@|•]+|[^A-Za-z0-9@|•]+"
)
LATIN_TOKEN_PATTERN = re.compile(r"^[A-Za-z0-9]+(?:[-–—./:][A-Za-z0-9]+)*$")


def _detect_topic_domain(title: str, script: str, keywords: str) -> str:
    txt = f"{title} {script[:1200]} {keywords}".lower()
    if any(k in txt for k in ["জমি", "দখল", "খতিয়ান", "নামজারি", "পর্চা", "দলিল", "ভূমি", "মামলা", "আইন", "ধারা"]):
        return "land_law"
    if any(k in txt for k in ["শিশু", "বাচ্চা", "শীত", "সর্দি", "কাশি", "নিউমোনিয়া", "স্বাস্থ্য", "চিকিৎসা", "ওষুধ"]):
        return "health_family"
    if any(k in txt for k in ["পাসপোর্ট", "ভিসা", "বিমানবন্দর", "ভ্রমণ", "প্রবাসী"]):
        return "travel_passport"
    if any(k in txt for k in ["ট্যাক্স", "ভ্যাট", "কাস্টমস", "ব্যাংক", "ঋণ", "টাকা", "আয়"]):
        return "finance_govt"
    if any(k in txt for k in ["শিক্ষা", "পরীক্ষা", "ভর্তি", "স্কুল", "কলেজ", "চাকরি"]):
        return "education_career"
    return "general_info"


def _get_domain_theme_colors(domain: str) -> Dict[str, Tuple[int, int, int, int]]:
    if domain == "land_law":
        return {
            "bg_gradient_top": (15, 23, 42, 255),
            "bg_gradient_bot": (20, 83, 45, 255),
            "accent": (34, 197, 94, 255),
            "card_bg": (255, 255, 255, 250),
            "card_border": (34, 197, 94, 220),
            "text_dark": (15, 23, 42, 255),
        }
    elif domain == "health_family":
        return {
            "bg_gradient_top": (15, 23, 42, 255),
            "bg_gradient_bot": (13, 148, 136, 255),
            "accent": (45, 212, 191, 255),
            "card_bg": (255, 255, 255, 250),
            "card_border": (13, 148, 136, 220),
            "text_dark": (15, 23, 42, 255),
        }
    elif domain == "finance_govt":
        return {
            "bg_gradient_top": (15, 23, 42, 255),
            "bg_gradient_bot": (30, 58, 138, 255),
            "accent": (59, 130, 246, 255),
            "card_bg": (255, 255, 255, 250),
            "card_border": (59, 130, 246, 220),
            "text_dark": (15, 23, 42, 255),
        }
    else:
        return {
            "bg_gradient_top": (15, 23, 42, 255),
            "bg_gradient_bot": (88, 28, 135, 255),
            "accent": (168, 85, 247, 255),
            "card_bg": (255, 255, 255, 250),
            "card_border": (168, 85, 247, 220),
            "text_dark": (15, 23, 42, 255),
        }


def render_mixed_text_line(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    text: str,
    bn_font: ImageFont.FreeTypeFont,
    en_font: ImageFont.FreeTypeFont,
    fill=(15, 23, 42, 255),
):
    tokens = MIXED_TOKEN_PATTERN.findall(text)
    cursor_x = x
    for tok in tokens:
        is_latin = bool(LATIN_TOKEN_PATTERN.match(tok))
        fnt = en_font if is_latin else bn_font
        draw.text((cursor_x, y), tok, font=fnt, fill=fill)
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


def _extract_substantive_points(script: str, max_points: int = 18) -> List[str]:
    cleaned = clean_voiceover_script(script)
    clauses = [c["text"].strip() for c in split_clauses_for_tts(cleaned) if c.get("text", "").strip()]

    points: List[str] = []
    seen_norm = set()

    for cl in clauses:
        s = strip_visual_stage_directions(cl).strip()
        if not s or len(s) < 15 or len(s.split()) <= 2:
            continue
        norm_key = re.sub(r"[^\w\u0980-\u09FF]+", "", s.lower())
        if not norm_key or norm_key in seen_norm:
            continue
        seen_norm.add(norm_key)
        points.append(s)
        if len(points) >= max_points:
            break

    return points


# ---------------------------------------------------------
# 6. STOCK FOOTAGE DOWNLOADER WITH RELAXED TAG FILTERS
# ---------------------------------------------------------
def download_relevant_stock_clips(keywords: str, work_dir: str, max_clips: int = 6, title: str = "", script: str = "") -> List[str]:
    downloaded: List[str] = []
    seen_ids = set()

    # Optimized search query
    query = f"{title} {keywords}".lower()
    search_term = "nature landscape background"
    if "জমি" in query or "ভূমি" in query or "land" in query:
        search_term = "green land field survey"
    elif "স্বাস্থ্য" in query or "health" in query:
        search_term = "family doctor care"
    elif "ব্যাংক" in query or "টাকা" in query or "finance" in query:
        search_term = "office document reading"

    # Relaxed banned tags list (No false positives on normal video tags)
    banned_tags = {"greenscreen", "chromakey", "cartoon", "skull", "skeleton"}

    if PIXABAY_API_KEY and len(downloaded) < max_clips:
        try:
            url = f"https://pixabay.com/api/videos/?key={PIXABAY_API_KEY}&q={requests.utils.quote(search_term)}&per_page=10&safesearch=true"
            resp = requests.get(url, timeout=20).json()
            hits = resp.get("hits", [])
            for hit in hits:
                if len(downloaded) >= max_clips:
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
                    raw_p = os.path.join(work_dir, f"raw_stock_{len(downloaded)}.mp4")
                    norm_p = os.path.join(work_dir, f"norm_stock_{len(downloaded)}.mp4")
                    v_data = requests.get(vid_info["url"], timeout=45).content
                    with open(raw_p, "wb") as f:
                        f.write(v_data)

                    subprocess.run(
                        [
                            "ffmpeg", "-y", "-threads", "2", "-i", raw_p,
                            "-vf", f"scale={VIDEO_WIDTH}:{VIDEO_HEIGHT}:force_original_aspect_ratio=increase,crop={VIDEO_WIDTH}:{VIDEO_HEIGHT},format=yuv420p",
                            "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-r", str(FPS), "-t", "6", norm_p,
                        ],
                        check=True,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    if os.path.exists(raw_p):
                        os.remove(raw_p)
                    if os.path.exists(norm_p) and os.path.getsize(norm_p) > 1024:
                        downloaded.append(norm_p)
                        seen_ids.add(vid_id)
        except Exception as exc:
            print(f"Warning: Pixabay fetch error: {exc}")

    print(f"🎞️ Downloaded/Prepared {len(downloaded)} stock visual clips.")
    return downloaded


# ---------------------------------------------------------
# 7. CARDS & VISUAL GRAPHICS GENERATION
# ---------------------------------------------------------
def create_dynamic_topic_graphic_clip(
    headline: str,
    bullet_points: List[str],
    work_dir: str,
    clip_idx: int,
    duration: int = 7,
    bg_footage_clip: Optional[str] = None,
) -> Optional[str]:
    try:
        clip_mp4 = os.path.join(work_dir, f"motion_card_16x9_{clip_idx}.mp4")
        domain = _detect_topic_domain(headline, " ".join(bullet_points), "")
        theme = _get_domain_theme_colors(domain)

        bn_h = find_font(BENGALI_FONT_PATHS, 46)
        en_h = find_font(LATIN_FONT_PATHS, 42)
        bn_pt = find_font(BENGALI_FONT_PATHS, 34)
        en_pt = find_font(LATIN_FONT_PATHS, 32)

        card_png = os.path.join(work_dir, f"card_frame_{clip_idx}.png")
        img = Image.new("RGBA", (VIDEO_WIDTH, VIDEO_HEIGHT), theme["bg_gradient_top"])
        draw = ImageDraw.Draw(img)

        # Gradient backdrop
        for y in range(0, VIDEO_HEIGHT, 4):
            t = y / float(VIDEO_HEIGHT)
            r = int(theme["bg_gradient_top"][0] + (theme["bg_gradient_bot"][0] - theme["bg_gradient_top"][0]) * t)
            g = int(theme["bg_gradient_top"][1] + (theme["bg_gradient_bot"][1] - theme["bg_gradient_top"][1]) * t)
            b = int(theme["bg_gradient_top"][2] + (theme["bg_gradient_bot"][2] - theme["bg_gradient_top"][2]) * t)
            draw.rectangle([0, y, VIDEO_WIDTH, y + 4], fill=(r, g, b, 255))

        # Main Graphic Card Box
        cx0, cy0, cx1, cy1 = 160, 160, VIDEO_WIDTH - 160, VIDEO_HEIGHT - 160
        draw.rounded_rectangle([cx0, cy0, cx1, cy1], radius=30, fill=theme["card_bg"], outline=theme["card_border"], width=3)

        # Headline
        cur_y = cy0 + 50
        for hl in wrap_text_by_pixel(draw, headline, bn_h, en_h, (cx1 - cx0) - 100)[:1]:
            render_mixed_text_line(draw, cx0 + 50, cur_y, hl, bn_h, en_h, fill=theme["text_dark"])
            cur_y += 65

        draw.line([(cx0 + 50, cur_y + 10), (cx1 - 50, cur_y + 10)], fill=theme["card_border"], width=2)
        cur_y += 40

        # Bullet Points from Script
        for pt in bullet_points[:3]:
            for pl in wrap_text_by_pixel(draw, f"• {pt}", bn_pt, en_pt, (cx1 - cx0) - 120)[:2]:
                render_mixed_text_line(draw, cx0 + 60, cur_y, pl, bn_pt, en_pt, fill=(30, 41, 59, 255))
                cur_y += 50
            cur_y += 15

        img.convert("RGB").save(card_png, "PNG")

        # Encode to MP4 Motion Clip
        subprocess.run(
            [
                "ffmpeg", "-y", "-threads", "2", "-loop", "1", "-i", card_png,
                "-vf", f"scale={VIDEO_WIDTH}:{VIDEO_HEIGHT},format=yuv420p",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-r", str(FPS), "-t", f"{duration:.2f}", clip_mp4,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if os.path.exists(card_png):
            os.remove(card_png)

        return clip_mp4
    except Exception as exc:
        print(f"Warning: Card generation failed: {exc}")
        return None


# ---------------------------------------------------------
# 8. MASTER PIPELINE ORCHESTRATOR
# ---------------------------------------------------------
def main():
    print(f"Starting 16:9 {BRAND_NAME_EN} Long Video Production Pipeline...")
    try:
        spreadsheet = get_google_sheet()
        print(f"✅ Successfully connected to Google Sheet: {spreadsheet.title}")
    except Exception as exc:
        print(f"❌ Google Sheet Connection Error: {exc}")
        sys.exit(1)

    script_ws = spreadsheet.worksheet("Video Script")
    prod_ws = spreadsheet.worksheet("Video Production")

    script_rows = script_ws.get_all_values()
    if len(script_rows) < 2:
        print("⚠️ Video Script sheet has no rows to process.")
        return

    smap = col_index_map(script_rows[0])
    prod_rows = prod_ws.get_all_values()
    pmap = col_index_map(prod_rows[0])

    target_row = None
    for idx in range(1, len(script_rows)):
        r = script_rows[idx]
        tid = str(r[0] if len(r) > 0 else "").strip()
        if TOPIC_ID and tid.upper() == TOPIC_ID.upper():
            target_row = (idx + 1, r)
            break

    if not target_row and len(script_rows) > 1:
        target_row = (len(script_rows), script_rows[-1])

    if not target_row:
        print("❌ No valid script row found.")
        return

    row_idx, s_row = target_row
    tid = str(s_row[0]).strip()
    title = str(s_row[smap.get("Video Title", 1)] if len(s_row) > 1 else tid).strip()
    voice_script = str(s_row[smap.get("Voiceover Script", 3)] if len(s_row) > 3 else "").strip()

    cleaned_vo_script = clean_voiceover_script(voice_script)

    with tempfile.TemporaryDirectory(dir=WORK_DIR_ROOT) as work_dir:
        out_mp4 = os.path.join(OUTPUT_DIR, f"{tid}_16x9.mp4")

        print("1. Generating natural voiceover...")
        voice_wav, kinetic_segments = generate_natural_voiceover(cleaned_vo_script, work_dir)

        print("2. Fetching stock clips and building unique script cards...")
        stock_clips = download_relevant_stock_clips(title, work_dir, max_clips=4, title=title, script=cleaned_vo_script)
        unique_pts = _extract_substantive_points(cleaned_vo_script, max_points=12)

        card_clips = []
        for c_i in range(0, len(unique_pts), 3):
            pts_group = unique_pts[c_i : c_i + 3]
            c_clip = create_dynamic_topic_graphic_clip(title, pts_group, work_dir, clip_idx=c_i // 3, duration=6)
            if c_clip:
                card_clips.append(c_clip)

        visual_timeline = stock_clips + card_clips
        if not visual_timeline:
            fallback_card = create_dynamic_topic_graphic_clip(title, [title], work_dir, clip_idx=99, duration=10)
            if fallback_card:
                visual_timeline.append(fallback_card)

        # Build Concat visual track
        concat_list = os.path.join(work_dir, "visual_concat.txt")
        with open(concat_list, "w", encoding="utf-8") as cf:
            for v_path in visual_timeline:
                cf.write(f"file '{os.path.abspath(v_path)}'\n")

        visual_track_mp4 = os.path.join(work_dir, "visual_track.mp4")
        subprocess.run(
            [
                "ffmpeg", "-y", "-threads", "2",
                "-f", "concat", "-safe", "0", "-i", concat_list,
                "-vf", f"scale={VIDEO_WIDTH}:{VIDEO_HEIGHT},fps={FPS},format=yuv420p",
                "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", visual_track_mp4,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        # Merge Audio & Video
        print("3. Merging Audio and Video to final output MP4...")
        subprocess.run(
            [
                "ffmpeg", "-y", "-threads", "2",
                "-i", visual_track_mp4, "-i", voice_wav,
                "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
                "-shortest", out_mp4,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        duration_sec = 60.0
        release_info = upload_release_asset(out_mp4, "", tid)
        send_four_button_approval(tid, title, out_mp4, "", release_info, duration_sec, work_dir=work_dir)

        print(f"🎉 Completed 16:9 Long Video output: {out_mp4}")


if __name__ == "__main__":
    main()
