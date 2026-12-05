import asyncio
import gc
import math
import os
import random
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

import gspread
import requests
from google.oauth2.service_account import Credentials
from PIL import Image, ImageDraw, ImageFilter, ImageFont

try:
    import edge_tts

    EDGE_TTS_AVAILABLE = True
except Exception:
    EDGE_TTS_AVAILABLE = False

try:
    from playwright.sync_api import sync_playwright

    PLAYWRIGHT_AVAILABLE = True
except Exception:
    PLAYWRIGHT_AVAILABLE = False


# ---------------------------------------------------------
# 1. CONFIGURATION & ENVIRONMENT
# ---------------------------------------------------------
def _parse_int_env(name: str, default: int, min_val: Optional[int] = None, max_val: Optional[int] = None) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        val = default
    else:
        try:
            val = int(float(raw))
        except Exception:
            val = default
    if min_val is not None and val < min_val:
        val = min_val
    if max_val is not None and val > max_val:
        val = max_val
    return val


def _parse_float_env(name: str, default: float, min_val: Optional[float] = None, max_val: Optional[float] = None) -> float:
    raw = os.environ.get(name, "").strip()
    if not raw:
        val = default
    else:
        try:
            val = float(raw)
        except Exception:
            val = default
    if min_val is not None and val < min_val:
        val = min_val
    if max_val is not None and val > max_val:
        val = max_val
    return val


BRAND_NAME = "HomeBDinfo"
BRAND_NAME_EN = "HomeBDinfo"
SPREADSHEET_ID = os.environ.get("SPREADSHEET_ID", "").strip()
GOOGLE_SERVICE_ACCOUNT_JSON = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
TOPIC_ID = os.environ.get("TOPIC_ID", "").strip()
MAX_VIDEOS = _parse_int_env("MAX_VIDEOS", 1, min_val=1, max_val=20)
VOICE_NAME = os.environ.get("VOICE_NAME", "bn-BD-NabanitaNeural").strip() or "bn-BD-NabanitaNeural"
VOICE_RATE = os.environ.get("VOICE_RATE", "-8%").strip() or "-8%"
VOICE_PITCH = os.environ.get("VOICE_PITCH", "-2Hz").strip() or "-2Hz"

TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
GITHUB_REPOSITORY = os.environ.get("GITHUB_REPOSITORY", "").strip()
RELEASE_TAG = os.environ.get("RELEASE_TAG", "long-videos-v1").strip() or "long-videos-v1"

VIDEO_WIDTH = 1920
VIDEO_HEIGHT = 1080
FPS = 30
HOOK_DURATION = _parse_float_env("HOOK_DURATION", 4.5, min_val=2.0, max_val=8.0)
COVER_DURATION = _parse_float_env("COVER_DURATION", 4.0, min_val=1.5, max_val=8.0)
OUTRO_DURATION = _parse_float_env("OUTRO_DURATION", 6.0, min_val=3.0, max_val=12.0)

OUTPUT_DIR = "output_long_videos"
WORK_DIR_ROOT = "work_long_tmp"
ASSETS_DIR = "assets"
LOGO_FILE = os.path.join(ASSETS_DIR, "logo.png")
BGM_FILE = os.path.join(ASSETS_DIR, "bgm_long.mp3")
if not os.path.exists(BGM_FILE):
    for alt_bgm in (
        os.path.join(ASSETS_DIR, "bgm.mp3"),
        os.path.join(ASSETS_DIR, "bgm_short.mp3"),
        "bgm_long.mp3",
        "bgm.mp3",
    ):
        if os.path.exists(alt_bgm):
            BGM_FILE = alt_bgm
            break

BGM_VOICE_VOLUME = _parse_float_env("BGM_VOICE_VOLUME", 0.14, min_val=0.0, max_val=0.60)
BGM_OUTRO_VOLUME = _parse_float_env("BGM_OUTRO_VOLUME", 0.24, min_val=0.0, max_val=0.80)

os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(WORK_DIR_ROOT, exist_ok=True)

BENGALI_FONT_PATHS = [
    "/usr/share/fonts/truetype/noto/NotoSansBengali-Bold.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansBengali-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSerifBengali-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansBengali-Regular.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]

LATIN_FONT_PATHS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansBengali-Bold.ttf",
]


def find_font(candidates: List[str], size: int) -> ImageFont.FreeTypeFont:
    for p in candidates:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


# ---------------------------------------------------------
# 2. GOOGLE SHEETS & TELEGRAM HELPERS
# ---------------------------------------------------------
def get_google_sheet() -> gspread.Spreadsheet:
    if not SPREADSHEET_ID:
        raise RuntimeError("SPREADSHEET_ID environment variable is missing or empty.")
    if not GOOGLE_SERVICE_ACCOUNT_JSON:
        raise RuntimeError("GOOGLE_SERVICE_ACCOUNT_JSON environment variable is missing or empty.")

    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive",
    ]

    raw_json = GOOGLE_SERVICE_ACCOUNT_JSON.strip()
    if os.path.exists(raw_json):
        creds = Credentials.from_service_account_file(raw_json, scopes=scopes)
    else:
        import json

        try:
            info = json.loads(raw_json)
        except json.JSONDecodeError:
            import base64

            decoded = base64.b64decode(raw_json).decode("utf-8")
            info = json.loads(decoded)
        creds = Credentials.from_service_account_info(info, scopes=scopes)

    client = gspread.authorize(creds)
    return client.open_by_key(SPREADSHEET_ID)


def get_or_create_worksheet(spreadsheet: gspread.Spreadsheet, title: str, headers: List[str]):
    try:
        ws = spreadsheet.worksheet(title)
    except gspread.WorksheetNotFound:
        ws = spreadsheet.add_worksheet(title=title, rows=200, cols=max(16, len(headers) + 2))
        ws.append_row(headers)
        return ws

    existing = ws.get_all_values()
    if not existing:
        ws.append_row(headers)
    elif existing[0] != headers:
        merged = list(existing[0])
        for h in headers:
            if h not in merged:
                merged.append(h)
        if merged != existing[0]:
            end_col = gspread.utils.rowcol_to_a1(1, len(merged)).rstrip("1")
            ws.update(f"A1:{end_col}1", [merged])
    return ws


def col_index_map(headers: List[str]) -> Dict[str, int]:
    return {str(h).strip(): idx for idx, h in enumerate(headers)}


def tg_escape(text: str) -> str:
    s = str(text or "")
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def send_telegram_message(text: str, reply_markup: Optional[Dict] = None) -> bool:
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return False
    try:
        payload = {
            "chat_id": TELEGRAM_CHAT_ID,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": False,
        }
        if reply_markup:
            import json

            payload["reply_markup"] = json.dumps(reply_markup)
        resp = requests.post(
            f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
            data=payload,
            timeout=20,
        )
        return resp.ok
    except Exception as exc:
        print(f"Warning: Telegram sendMessage failed: {exc}")
        return False


def upload_release_asset(mp4_path: str, thumb_path: str, topic_id: str) -> Dict[str, str]:
    info = {"release_id": "", "asset_url": "", "thumb_url": ""}
    if not GITHUB_TOKEN or not GITHUB_REPOSITORY:
        return info

    headers = {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Accept": "application/vnd.github+json",
    }
    base_api = f"https://api.github.com/repos/{GITHUB_REPOSITORY}"

    try:
        rel_resp = requests.get(f"{base_api}/releases/tags/{RELEASE_TAG}", headers=headers, timeout=20)
        if rel_resp.status_code == 404:
            rel_resp = requests.post(
                f"{base_api}/releases",
                headers=headers,
                json={
                    "tag_name": RELEASE_TAG,
                    "name": f"{BRAND_NAME_EN} Long Videos ({RELEASE_TAG})",
                    "body": f"Automated 16:9 long-form video releases for {BRAND_NAME_EN}.",
                    "draft": False,
                    "prerelease": False,
                },
                timeout=20,
            )
        rel_resp.raise_for_status()
        rel_data = rel_resp.json()
        release_id = str(rel_data.get("id", ""))
        upload_url_tpl = str(rel_data.get("upload_url", "")).split("{")[0]
        info["release_id"] = release_id

        existing_assets = rel_data.get("assets", []) or []

        def _upload_one(file_path: str, asset_name: str, mime_type: str) -> str:
            if not os.path.exists(file_path) or not upload_url_tpl:
                return ""
            for ea in existing_assets:
                if ea.get("name") == asset_name and ea.get("id"):
                    try:
                        requests.delete(f"{base_api}/releases/assets/{ea['id']}", headers=headers, timeout=20)
                    except Exception:
                        pass
            up_headers = {
                "Authorization": f"Bearer {GITHUB_TOKEN}",
                "Content-Type": mime_type,
            }
            with open(file_path, "rb") as fh:
                u_resp = requests.post(
                    f"{upload_url_tpl}?name={requests.utils.quote(asset_name)}",
                    headers=up_headers,
                    data=fh,
                    timeout=180,
                )
            if u_resp.ok:
                return str(u_resp.json().get("browser_download_url", ""))
            return ""

        mp4_name = f"{topic_id}_16x9.mp4"
        jpg_name = f"{topic_id}_16x9.jpg"
        info["asset_url"] = _upload_one(mp4_path, mp4_name, "video/mp4")
        info["thumb_url"] = _upload_one(thumb_path, jpg_name, "image/jpeg")
    except Exception as exc:
        print(f"Warning: GitHub release upload skipped: {exc}")

    return info


def send_four_button_approval(
    topic_id: str,
    title: str,
    mp4_path: str,
    thumb_path: str,
    release_info: Dict[str, str],
    duration_sec: float,
    work_dir: Optional[str] = None,
):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return

    dur_label = f"{int(duration_sec // 60)}m {int(duration_sec % 60)}s"
    asset_url = release_info.get("asset_url", "")
    stream_line = (
        f"🎬 <b>Stream / Download:</b> <a href='{tg_escape(asset_url)}'>Watch 16:9 MP4</a>\n"
        if asset_url
        else ""
    )
    caption = (
        f"🎥 <b>{tg_escape(BRAND_NAME_EN)} 16:9 Long Video Ready</b>\n"
        f"• <b>Topic ID:</b> <code>{tg_escape(topic_id)}</code>\n"
        f"• <b>Title:</b> {tg_escape(title)}\n"
        f"• <b>Duration:</b> {tg_escape(dur_label)}\n"
        f"{stream_line}"
        f"Choose an action below:"
    )

    reply_markup = {
        "inline_keyboard": [
            [
                {"text": "✅ Approve & Publish", "callback_data": f"approve|{topic_id}"},
                {"text": "🕒 Schedule", "callback_data": f"schedule|{topic_id}"},
            ],
            [
                {"text": "🔄 Regenerate", "callback_data": f"regen|{topic_id}"},
                {"text": "❌ Reject", "callback_data": f"reject|{topic_id}"},
            ],
        ]
    }

    sent_video = False
    tg_preview_mp4 = mp4_path
    try:
        file_mb = os.path.getsize(mp4_path) / (1024 * 1024) if os.path.exists(mp4_path) else 999.0
        if file_mb > 46.0 and work_dir:
            comp_mp4 = os.path.join(work_dir, f"tg_preview_{topic_id}.mp4")
            subprocess.run(
                [
                    "ffmpeg", "-y", "-threads", "2", "-i", mp4_path,
                    "-vf", "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,format=yuv420p",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "26",
                    "-b:v", "1400k", "-maxrate", "1700k", "-bufsize", "2800k",
                    "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart",
                    comp_mp4,
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            if os.path.exists(comp_mp4) and (os.path.getsize(comp_mp4) / (1024 * 1024)) <= 48.0:
                tg_preview_mp4 = comp_mp4
                file_mb = os.path.getsize(tg_preview_mp4) / (1024 * 1024)

        if os.path.exists(tg_preview_mp4) and file_mb <= 48.0:
            import json

            with open(tg_preview_mp4, "rb") as vfh:
                files_dict = {"video": (f"{topic_id}_16x9.mp4", vfh, "video/mp4")}
                if os.path.exists(thumb_path):
                    tfh = open(thumb_path, "rb")
                    files_dict["thumbnail"] = (f"{topic_id}_16x9.jpg", tfh, "image/jpeg")
                else:
                    tfh = None
                try:
                    resp = requests.post(
                        f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendVideo",
                        data={
                            "chat_id": TELEGRAM_CHAT_ID,
                            "caption": caption,
                            "parse_mode": "HTML",
                            "supports_streaming": "true",
                            "width": str(VIDEO_WIDTH),
                            "height": str(VIDEO_HEIGHT),
                            "reply_markup": json.dumps(reply_markup),
                        },
                        files=files_dict,
                        timeout=240,
                    )
                    sent_video = resp.ok
                finally:
                    if tfh is not None:
                        tfh.close()
    except Exception as exc:
        print(f"Warning: Telegram sendVideo skipped: {exc}")

    if not sent_video:
        if os.path.exists(thumb_path):
            try:
                import json

                with open(thumb_path, "rb") as ifh:
                    p_resp = requests.post(
                        f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendPhoto",
                        data={
                            "chat_id": TELEGRAM_CHAT_ID,
                            "caption": caption,
                            "parse_mode": "HTML",
                            "reply_markup": json.dumps(reply_markup),
                        },
                        files={"photo": (f"{topic_id}_16x9.jpg", ifh, "image/jpeg")},
                        timeout=60,
                    )
                    if p_resp.ok:
                        return
            except Exception:
                pass
        send_telegram_message(caption, reply_markup=reply_markup)


# ---------------------------------------------------------
# 3. SCRIPT CLEANING, PROSODY & VOICEOVER ENGINE
# ---------------------------------------------------------
def strip_visual_stage_directions(text: str) -> str:
    s = str(text or "")
    s = re.sub(r"\[[^\]]*\]|\([^)]*\)|\{[^}]*\}", " ", s)
    s = re.sub(
        r"(?:^|[\s।,;:—–\-])(?:scene|shot|cut to|b-roll|visual|screen|overlay|camera|zoom|pan|transition|sfx|bgm|music|voiceover|vo|narrator|intro|outro|hook|cta)\s*[:\-]\s*[^।\n.!?;]*",
        " ",
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(r"[*`~_]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def clean_voiceover_script(script: str) -> str:
    s = strip_visual_stage_directions(script)
    s = re.sub(r"https?://\S+|www\.\S+", " ", s)
    s = re.sub(r"#\w+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def split_clauses_for_tts(text: str) -> List[Dict]:
    s = re.sub(r"\s+", " ", str(text or "")).strip()
    if not s:
        return []

    raw_parts = re.split(r"(?<=[।.!?؟])\s+|(?<=[,;:—–])\s+", s)
    clauses: List[Dict] = []
    for idx, part in enumerate(raw_parts):
        p = part.strip()
        if not p:
            continue
        if len(p) > 155:
            sub_words = p.split()
            buf = []
            for w in sub_words:
                test = " ".join(buf + [w])
                if buf and len(test) > 140:
                    clauses.append({"text": " ".join(buf), "is_hook": (idx == 0 and len(clauses) == 0)})
                    buf = [w]
                else:
                    buf.append(w)
            if buf:
                clauses.append({"text": " ".join(buf), "is_hook": (idx == 0 and len(clauses) == 0)})
        else:
            clauses.append({"text": p, "is_hook": (idx == 0 and len(clauses) == 0)})

    merged: List[Dict] = []
    for cl in clauses:
        if merged and len(cl["text"]) <= 10 and len(merged[-1]["text"]) < 110:
            merged[-1]["text"] = f"{merged[-1]['text']} {cl['text']}".strip()
        else:
            merged.append(cl)
    return merged


def _parse_offset_pct(raw_val: str, default_val: int) -> int:
    m = re.search(r"([+-]?\d+)\s*%", str(raw_val or ""))
    if m:
        try:
            return int(m.group(1))
        except Exception:
            pass
    return default_val


def _parse_offset_hz(raw_val: str, default_val: int) -> int:
    m = re.search(r"([+-]?\d+)\s*hz", str(raw_val or ""), flags=re.IGNORECASE)
    if m:
        try:
            return int(m.group(1))
        except Exception:
            pass
    return default_val


def get_natural_human_prosody(clause_info: Dict) -> Tuple[str, str, float]:
    txt = str(clause_info.get("text", "")).strip()
    is_hook = bool(clause_info.get("is_hook", False))

    base_rate = _parse_offset_pct(VOICE_RATE, -8)
    base_pitch = _parse_offset_hz(VOICE_PITCH, -2)

    rate_delta = 0
    pitch_delta = 0
    pause_sec = 0.24

    if is_hook:
        rate_delta += 2
        pitch_delta += 2
        pause_sec = 0.34
    elif txt.endswith("?") or txt.endswith("؟"):
        rate_delta -= 2
        pitch_delta += 3
        pause_sec = 0.32
    elif txt.endswith("!"):
        rate_delta += 2
        pitch_delta += 2
        pause_sec = 0.30
    elif txt.endswith(("।", ".")):
        rate_delta -= 2
        pitch_delta -= 1
        pause_sec = 0.30
    elif txt.endswith((",", "،", ";", ":", "—", "–", "-")):
        rate_delta -= 1
        pitch_delta += 0
        pause_sec = 0.16

    if len(txt) > 105:
        rate_delta -= 2

    final_rate = max(-35, min(25, base_rate + rate_delta))
    final_pitch = max(-25, min(25, base_pitch + pitch_delta))

    rate_str = f"{final_rate:+d}%"
    pitch_str = f"{final_pitch:+d}Hz"
    return rate_str, pitch_str, pause_sec


async def _synthesize_phrase(text: str, out_mp3: str, rate: str, pitch: str, voice: str = VOICE_NAME):
    if not EDGE_TTS_AVAILABLE:
        raise RuntimeError("edge_tts is not available")
    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
    await communicate.save(out_mp3)


def split_kinetic_chunks(text: str, max_chars: int = 54) -> List[str]:
    words = str(text or "").split()
    if not words:
        return []
    chunks = []
    cur = []
    cur_len = 0
    for w in words:
        add_len = len(w) + (1 if cur else 0)
        if cur and (cur_len + add_len > max_chars or len(cur) >= 7):
            chunks.append(" ".join(cur))
            cur = [w]
            cur_len = len(w)
        else:
            cur.append(w)
            cur_len += add_len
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
            abs_nf = os.path.abspath(nf).replace("\\", "/").replace("'", "'\\''")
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
# 4. TYPOGRAPHY, WATERMARK, HOOK, THUMBNAIL & OUTRO (1920x1080)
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
    bn_font = find_font(BENGALI_FONT_PATHS, 24)
    en_font = find_font(LATIN_FONT_PATHS, 24)
    probe_img = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
    pdraw = ImageDraw.Draw(probe_img)
    txt_w = measure_mixed_text_width(pdraw, BRAND_NAME_EN, bn_font, en_font)

    has_logo = os.path.exists(LOGO_FILE)
    logo_space = 52 if has_logo else 0
    w = max(230, logo_space + txt_w + 38)
    h = 56

    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle(
        [2, 2, w - 2, h - 2],
        radius=26,
        fill=(255, 255, 255, 165),
        outline=(15, 23, 42, 55),
        width=1,
    )
    text_x = 18
    if has_logo:
        try:
            logo = Image.open(LOGO_FILE).convert("RGBA")
            lw = 34
            lh = int(logo.height * (lw / logo.width))
            logo = logo.resize((lw, lh), Image.Resampling.LANCZOS)
            logo.putalpha(190)
            img.paste(logo, (10, (h - lh) // 2), logo)
            text_x = 52
        except Exception:
            pass
    render_mixed_text_line(draw, text_x, 14, BRAND_NAME_EN, bn_font, en_font, fill=(15, 23, 42, 185))
    img.save(out_path, "PNG")


def create_clean_subtitle_png(text: str, is_hook: bool, out_path: str):
    canvas_w = 1760
    canvas_h = 176
    img = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    clean_sub = strip_visual_stage_directions(text)
    if not clean_sub:
        img.save(out_path, "PNG")
        return

    font_size = 40 if is_hook else 37
    if len(clean_sub) > 54:
        font_size = 33

    bn_font = find_font(BENGALI_FONT_PATHS, font_size)
    en_font = find_font(LATIN_FONT_PATHS, font_size - 1)
    lines = wrap_text_by_pixel(draw, clean_sub, bn_font, en_font, 1580)[:2]

    line_h = font_size + 14
    total_h = len(lines) * line_h
    start_y = (canvas_h - total_h) // 2
    max_line_w = max((measure_mixed_text_width(draw, ln, bn_font, en_font) for ln in lines), default=480)
    pad_x, pad_y = 42, 14

    box_x0 = max(24, (canvas_w - max_line_w) // 2 - pad_x)
    box_x1 = min(canvas_w - 24, (canvas_w + max_line_w) // 2 + pad_x)
    box_y0 = max(6, start_y - pad_y)
    box_y1 = min(canvas_h - 6, start_y + total_h + pad_y - 2)

    border_col = (74, 222, 128, 220) if is_hook else (255, 255, 255, 70)
    draw.rounded_rectangle(
        [box_x0, box_y0, box_x1, box_y1],
        radius=24,
        fill=(15, 23, 42, 228),
        outline=border_col,
        width=2,
    )

    for i, ln in enumerate(lines):
        lw = measure_mixed_text_width(draw, ln, bn_font, en_font)
        lx = (canvas_w - lw) // 2
        ly = start_y + i * line_h
        render_two_tone_text_line(
            draw, lx, ly, ln, bn_font, en_font,
            base_fill=(255, 255, 255, 255),
            stroke_width=1,
            stroke_fill=(15, 23, 42, 220),
        )

    img.save(out_path, "PNG")


def _smooth_ease_out(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1.0 - ((1.0 - x) ** 3)


def create_hook_banner_clip(
    title: str,
    hook_line: str,
    seed_clip: Optional[str],
    out_mp4: str,
    work_dir: str,
    duration: float = HOOK_DURATION,
):
    safe_dur = max(1.5, float(duration))
    n_frames = max(1, int(round(safe_dur * FPS)))
    hook_frames_dir = os.path.join(work_dir, "hook_anim_frames")
    os.makedirs(hook_frames_dir, exist_ok=True)

    bg = _build_cinematic_backdrop_16x9(seed_clip, work_dir)
    scrim = Image.new("RGBA", (VIDEO_WIDTH, VIDEO_HEIGHT), (255, 255, 255, 82))
    backdrop = Image.alpha_composite(bg, scrim)
    bg.close()
    scrim.close()

    clean_title = re.sub(r"#\w+|https?://\S+", "", strip_visual_stage_directions(title)).strip()
    bn_t = find_font(BENGALI_FONT_PATHS, 56)
    en_t = find_font(LATIN_FONT_PATHS, 52)

    clean_hook = re.sub(r"[•✔*#]+|https?://\S+", "", strip_visual_stage_directions(hook_line)).strip()
    bn_h = find_font(BENGALI_FONT_PATHS, 38)
    en_h = find_font(LATIN_FONT_PATHS, 36)

    bn_badge = find_font(BENGALI_FONT_PATHS, 24)
    en_badge = find_font(LATIN_FONT_PATHS, 24)
    bn_tag = find_font(BENGALI_FONT_PATHS, 26)
    en_tag = find_font(LATIN_FONT_PATHS, 26)

    probe_draw = ImageDraw.Draw(backdrop)
    t_lines = wrap_text_by_pixel(probe_draw, clean_title, bn_t, en_t, VIDEO_WIDTH - 420)[:2]
    h_lines = wrap_text_by_pixel(probe_draw, clean_hook, bn_h, en_h, VIDEO_WIDTH - 440)[:2]

    card_w = 1540
    card_h = 92 + len(t_lines) * 76 + 34 + len(h_lines) * 54 + 54
    card_x0 = (VIDEO_WIDTH - card_w) // 2
    card_y0 = max(135, (VIDEO_HEIGHT - card_h) // 2 - 20)
    card_x1 = card_x0 + card_w
    card_y1 = card_y0 + card_h

    for f_idx in range(n_frames):
        t_sec = f_idx / FPS
        e_card = _smooth_ease_out(min(1.0, t_sec / 0.35))
        e_title = _smooth_ease_out(max(0.0, min(1.0, (t_sec - 0.15) / 0.40)))
        e_hook = _smooth_ease_out(max(0.0, min(1.0, (t_sec - 0.35) / 0.45)))

        frame = backdrop.copy()
        y_shift = int((1.0 - e_card) * 26)
        frame = _draw_soft_drop_shadow(frame, card_x0, card_y0 + y_shift, card_x1, card_y1 + y_shift, radius=34, offset_y=14, shadow_alpha=46)
        draw = ImageDraw.Draw(frame)

        draw.rounded_rectangle(
            [card_x0, card_y0 + y_shift, card_x1, card_y1 + y_shift],
            radius=34,
            fill=(255, 255, 255, 250),
            outline=(203, 213, 225, 255),
            width=2,
        )
        draw.rounded_rectangle(
            [card_x0 + 18, card_y0 + y_shift + 24, card_x0 + 30, card_y1 + y_shift - 24],
            radius=6,
            fill=(220, 38, 38, 255),
        )

        badge_txt = f"হুক • কেন এখনই জানা জরুরি — {BRAND_NAME_EN}"
        bw_txt = measure_mixed_text_width(draw, badge_txt, bn_badge, en_badge)
        badge_w = max(380, bw_txt + 64)
        badge_h = 46
        bx0 = (VIDEO_WIDTH - badge_w) // 2
        by0 = card_y0 + y_shift - (badge_h // 2)
        draw.rounded_rectangle([bx0, by0, bx0 + badge_w, by0 + badge_h], radius=23, fill=(220, 38, 38, 255))
        render_mixed_text_line(draw, bx0 + (badge_w - bw_txt) // 2, by0 + 8, badge_txt, bn_badge, en_badge, fill=(255, 255, 255, 255))

        cur_y = card_y0 + y_shift + 52 + int((1.0 - e_title) * 14)
        for ln in t_lines:
            lw = measure_mixed_text_width(draw, ln, bn_t, en_t)
            render_two_tone_text_line(draw, (VIDEO_WIDTH - lw) // 2, cur_y, ln, bn_t, en_t, base_fill=(15, 23, 42, 255))
            cur_y += 76

        bar_full_w = card_x1 - card_x0 - 220
        bar_active_w = max(40, int(bar_full_w * min(1.0, (t_sec / max(0.5, safe_dur)) * 1.35)))
        bar_x0 = (VIDEO_WIDTH - bar_full_w) // 2
        bar_y = cur_y + 4
        draw.rounded_rectangle([bar_x0, bar_y, bar_x0 + bar_full_w, bar_y + 6], radius=3, fill=(226, 232, 240, 255))
        draw.rounded_rectangle([bar_x0, bar_y, bar_x0 + bar_active_w, bar_y + 6], radius=3, fill=(22, 163, 74, 255))
        cur_y += 30 + int((1.0 - e_hook) * 14)

        for hl in h_lines:
            hw = measure_mixed_text_width(draw, hl, bn_h, en_h)
            hook_row_x = (VIDEO_WIDTH - hw) // 2
            _draw_green_checkmark(draw, hook_row_x - 32, cur_y + 23, size=19)
            render_two_tone_text_line(draw, hook_row_x + 4, cur_y, hl, bn_h, en_h, base_fill=(30, 41, 59, 255))
            cur_y += 54

        slogan_txt = "সঠিক তথ্য, সহজ জীবন"
        sw_txt = measure_mixed_text_width(draw, slogan_txt, bn_tag, en_tag)
        draw.rounded_rectangle(
            [(VIDEO_WIDTH - sw_txt) // 2 - 22, card_y1 + y_shift + 14, (VIDEO_WIDTH + sw_txt) // 2 + 22, card_y1 + y_shift + 54],
            radius=18,
            fill=(255, 255, 255, 215),
        )
        render_mixed_text_line(draw, (VIDEO_WIDTH - sw_txt) // 2, card_y1 + y_shift + 18, slogan_txt, bn_tag, en_tag, fill=(22, 163, 74, 255))

        fp = os.path.join(hook_frames_dir, f"hook_{f_idx:04d}.png")
        frame.convert("RGB").save(fp, "PNG")
        del frame, draw

    backdrop.close()
    subprocess.run(
        [
            "ffmpeg", "-y", "-threads", "2",
            "-framerate", str(FPS),
            "-i", os.path.join(hook_frames_dir, "hook_%04d.png"),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-pix_fmt", "yuv420p", "-t", f"{safe_dur:.2f}", out_mp4,
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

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
    bn_p = find_font(BENGALI_FONT_PATHS, 25)
    en_p = find_font(LATIN_FONT_PATHS, 25)
    bn_sub = find_font(BENGALI_FONT_PATHS, 30)
    en_sub = find_font(LATIN_FONT_PATHS, 28)

    probe_draw = ImageDraw.Draw(backdrop)
    lines = wrap_text_by_pixel(probe_draw, clean_title, bn_t, en_t, VIDEO_WIDTH - 280)[:3]
    sub_line = f"{BRAND_NAME} • ব্যবহারিক গাইড ও করণীয়"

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

        pw_txt = measure_mixed_text_width(draw, BRAND_NAME_EN, bn_p, en_p)
        pill_w, pill_h = max(310, pw_txt + 60), 50
        px0 = VIDEO_WIDTH - pill_w - 72
        py0 = 84
        draw.rounded_rectangle([px0, py0, px0 + pill_w, py0 + pill_h], radius=25, fill=(15, 23, 42, 255))
        render_mixed_text_line(draw, px0 + (pill_w - pw_txt) // 2, py0 + 10, BRAND_NAME_EN, bn_p, en_p, fill=(255, 255, 255, 255))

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

    bn_p = find_font(BENGALI_FONT_PATHS, 25)
    en_p = find_font(LATIN_FONT_PATHS, 25)
    pw_txt = measure_mixed_text_width(draw, BRAND_NAME_EN, bn_p, en_p)
    pill_w, pill_h = max(310, pw_txt + 60), 50
    px0 = VIDEO_WIDTH - pill_w - 72
    py0 = 86
    draw.rounded_rectangle([px0, py0, px0 + pill_w, py0 + pill_h], radius=25, fill=(15, 23, 42, 255))
    render_mixed_text_line(draw, px0 + (pill_w - pw_txt) // 2, py0 + 10, BRAND_NAME_EN, bn_p, en_p, fill=(255, 255, 255, 255))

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
# 5. MULTI-TOPIC / MULTI-DOMAIN COVERAGE, SCREENSHOT & CARDS
# ---------------------------------------------------------
def _encode_lightweight_motion_clip_16x9(image_path: str, out_mp4: str, duration: int = 9):
    safe_dur = max(1, int(duration))
    total_frames = max(1, safe_dur * FPS)
    zoom_expr = f"min(1.09\\,1.0+0.09*(on/{max(1, total_frames - 1)}))"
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
            _, ih = im.size
        if ih <= VIDEO_HEIGHT + 20:
            _encode_lightweight_motion_clip_16x9(tall_framed_png, out_mp4, duration=safe_dur)
            return

        max_scroll_y = max(0, ih - VIDEO_HEIGHT)
        scroll_expr = f"min({max_scroll_y}\\,{max_scroll_y}*(on/{max(1, total_frames - 1)}))"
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


def _find_matching_homebdinfo_articles(title: str, keywords: str = "", script: str = "", max_articles: int = 2) -> List[Dict]:
    feed_url = "https://www.homebdinfo.com/feeds/posts/default?alt=json&max-results=50"
    try:
        resp = requests.get(feed_url, timeout=20)
        resp.raise_for_status()
        data = resp.json()
        entries = data.get("feed", {}).get("entry", []) or []
        if not entries:
            return []

        query_terms = set()
        for src in (title, keywords, script[:800]):
            for tok in re.findall(r"[\u0980-\u09ff]{2,}|[A-Za-z0-9]{3,}", str(src or "").lower()):
                if tok not in {"homebdinfo", "www", "com", "https", "http", "ভিডিও", "গাইড", "নিয়ম"}:
                    query_terms.add(tok)

        scored_entries: List[Dict] = []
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

            if score > 0:
                scored_entries.append({"title": e_title, "url": e_url, "score": score})

        scored_entries.sort(key=lambda x: x["score"], reverse=True)
        return scored_entries[:max_articles]
    except Exception as exc:
        print(f"Warning: HomeBDinfo feed lookup error: {exc}")
    return []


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


def capture_homebdinfo_adfree_screenshot_clips(
    title: str,
    keywords: str,
    script: str,
    work_dir: str,
    duration: int = 8,
    max_clips: int = 2,
) -> List[str]:
    if not PLAYWRIGHT_AVAILABLE:
        print("ℹ️ Playwright not installed; skipping live HomeBDinfo screenshot.")
        return []

    articles = _find_matching_homebdinfo_articles(
        title=title, keywords=keywords, script=script, max_articles=max_clips
    )
    if not articles:
        print("ℹ️ No matching HomeBDinfo article found in feed.")
        return []

    cleanup_js = """() => {
        const selectors = [
            "ins.adsbygoogle",
            ".adsbygoogle",
            "iframe[id^='google_ads']",
            "iframe[src*='googlesyndication']",
            "iframe[src*='doubleclick']",
            "iframe[src*='adservice']",
            ".widget.HTML",
            ".HTML .widget-content",
            "aside",
            ".sidebar",
            "#sidebar",
            ".sidebar-wrapper",
            "footer",
            "#footer",
            ".footer",
            ".footer-wrapper",
            ".cookie-consent",
            ".popup",
            ".modal",
            "[class*='popup']",
            "[class*='modal']",
            "[id*='popup']",
            "[id*='ad-']",
            "[class*='ad-banner']",
            "[class*='adsense']"
        ];
        selectors.forEach(sel => {
            document.querySelectorAll(sel).forEach(el => {
                try { el.remove(); } catch (e) {}
            });
        });
        const style = document.createElement("style");
        style.innerHTML = `
            ins.adsbygoogle, iframe[id^='google_ads'], .widget.HTML, aside, .sidebar, footer, #footer, .popup, .modal {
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
    }"""

    produced_clips: List[str] = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
            context = browser.new_context(viewport={"width": 1440, "height": 960}, ignore_https_errors=True)
            for idx_art, article in enumerate(articles):
                target_url = article["url"]
                article_title = article.get("title", BRAND_NAME_EN)
                print(f"🌐 Capturing ad-free HomeBDinfo article ({idx_art + 1}): {target_url}")

                raw_png = os.path.join(work_dir, f"homebdinfo_raw_{idx_art}.png")
                framed_png = os.path.join(work_dir, f"homebdinfo_frame_{idx_art}.png")
                out_clip = os.path.join(work_dir, f"homebdinfo_live_{idx_art}_16x9.mp4")

                try:
                    page = context.new_page()
                    page.set_default_timeout(25000)
                    page.goto(target_url, wait_until="domcontentloaded")
                    page.wait_for_timeout(1500)
                    page.evaluate(cleanup_js)
                    page.wait_for_timeout(500)
                    page.screenshot(path=raw_png, full_page=True)
                    page.close()

                    if os.path.exists(raw_png) and os.path.getsize(raw_png) >= 1024:
                        _wrap_page_in_modern_browser_frame(raw_png, target_url, article_title, framed_png)
                        if os.path.exists(raw_png):
                            os.remove(raw_png)

                        if os.path.exists(framed_png) and os.path.getsize(framed_png) >= 1024:
                            _encode_smooth_scroll_browser_clip(framed_png, out_clip, duration=duration)
                            if os.path.exists(framed_png):
                                os.remove(framed_png)

                            if os.path.exists(out_clip) and os.path.getsize(out_clip) > 1024:
                                produced_clips.append(out_clip)
                except Exception as art_exc:
                    print(f"Warning: screenshot error for {target_url}: {art_exc}")
                    for tmp_p in (raw_png, framed_png):
                        if os.path.exists(tmp_p):
                            try:
                                os.remove(tmp_p)
                            except Exception:
                                pass
            browser.close()
    except Exception as exc:
        print(f"Warning: HomeBDinfo live screenshot failed: {exc}")

    return produced_clips


def _is_intro_or_salam_only(text: str) -> bool:
    s = strip_visual_stage_directions(text).strip()
    if not s:
        return True
    intro_patterns = [
        r"^(?:আসসালামু\s*আলাইকুম|সালাম|স্বাগতম|নমস্কার|আজকের\s*ভিডিওতে|আজকে\s*আমরা|ভিডিওটি\s*শুরু\s*করছি|আশা\s*করি\s*ভালো\s*আছেন)",
    ]
    if any(re.match(p, s, flags=re.IGNORECASE) for p in intro_patterns) and len(s.split()) <= 16:
        return True
    if len(s) < 16 or len(s.split()) <= 2:
        return True
    return False


def _extract_substantive_points(script: str, max_points: int = 36) -> List[str]:
    cleaned = clean_voiceover_script(script)
    clauses = [c["text"].strip() for c in split_clauses_for_tts(cleaned) if c.get("text", "").strip()]

    points: List[str] = []
    seen_norm = set()

    for cl in clauses:
        if _is_intro_or_salam_only(cl):
            continue
        norm_key = re.sub(r"[^\w\u0980-\u09ff]+", "", cl.lower())
        if not norm_key or norm_key in seen_norm:
            continue
        seen_norm.add(norm_key)
        points.append(cl)
        if len(points) >= max_points:
            break

    return points


def _build_card_subheadline(main_headline: str, points: List[str], clip_idx: int, used_subheads: Optional[set] = None) -> str:
    """Multi-topic unique subheadline generator across points and main headline segments."""
    if used_subheads is None:
        used_subheads = set()

    for idx_p, pt in enumerate(points):
        rot_pt = points[(idx_p + clip_idx) % len(points)]
        cleaned_pt = strip_visual_stage_directions(rot_pt)
        if len(cleaned_pt) >= 12 and not _is_intro_or_salam_only(cleaned_pt):
            words = cleaned_pt.split()
            cand = " ".join(words[:7]).rstrip("।,;:—–-") if len(words) > 7 else cleaned_pt.rstrip("।,;:—–-")
            if len(words) > 7:
                cand = f"{cand}..."
            norm_c = re.sub(r"[^\w\u0980-\u09ff]+", "", cand.lower())
            if norm_c and norm_c not in used_subheads:
                used_subheads.add(norm_c)
                return cand

    clean_main = re.sub(r"#\w+|https?://\S+", "", strip_visual_stage_directions(main_headline)).strip()
    words = clean_main.split()
    if len(words) >= 4:
        half = len(words) // 2
        part = " ".join(words[half:] if clip_idx % 2 == 1 else words[:half]).strip()
        if len(part) >= 8:
            cand = f"গুরুত্বপূর্ণ বিষয়: {part} (পর্ব {clip_idx + 1})"
            norm_c = re.sub(r"[^\w\u0980-\u09ff]+", "", cand.lower())
            if norm_c and norm_c not in used_subheads:
                used_subheads.add(norm_c)
                return cand

    fallback_cand = f"জরুরি ও গুরুত্বপূর্ণ নির্দেশিকা — পর্ব {clip_idx + 1}"
    used_subheads.add(re.sub(r"[^\w\u0980-\u09ff]+", "", fallback_cand.lower()))
    return fallback_cand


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
    used_subheads: Optional[set] = None,
    used_bullet_keys: Optional[set] = None,
) -> Optional[str]:
    try:
        card_png = os.path.join(work_dir, f"motion_card_16x9_{clip_idx}.png")
        clip_mp4 = os.path.join(work_dir, f"motion_card_16x9_{clip_idx}.mp4")

        img = _build_cinematic_backdrop_16x9(bg_footage_clip, work_dir)
        scrim = Image.new("RGBA", (VIDEO_WIDTH, VIDEO_HEIGHT), (255, 255, 255, 70))
        img = Image.alpha_composite(img, scrim)

        card_x0, card_y0 = 150, 180
        card_x1, card_y1 = VIDEO_WIDTH - 150, VIDEO_HEIGHT - 175

        img = _draw_soft_drop_shadow(img, card_x0, card_y0, card_x1, card_y1, radius=34, offset_y=14, shadow_alpha=42)
        draw = ImageDraw.Draw(img)

        draw.rounded_rectangle(
            [card_x0, card_y0, card_x1, card_y1],
            radius=34,
            fill=(255, 255, 255, 248),
            outline=(226, 232, 240, 255),
            width=2,
        )

        clean_head = _build_card_subheadline(headline, bullet_points, clip_idx, used_subheads=used_subheads)
        bn_h = find_font(BENGALI_FONT_PATHS, 50)
        en_h = find_font(LATIN_FONT_PATHS, 46)
        h_lines = wrap_text_by_pixel(draw, clean_head, bn_h, en_h, card_x1 - card_x0 - 140)[:1]

        cur_y = card_y0 + 52
        for hl in h_lines:
            hw = measure_mixed_text_width(draw, hl, bn_h, en_h)
            render_two_tone_text_line(draw, (VIDEO_WIDTH - hw) // 2, cur_y, hl, bn_h, en_h, base_fill=(15, 23, 42, 255))
            cur_y += 62

        draw.line([(card_x0 + 90, cur_y + 10), (card_x1 - 90, cur_y + 10)], fill=(226, 232, 240, 255), width=2)
        cur_y += 36

        bn_pt = find_font(BENGALI_FONT_PATHS, 36)
        en_pt = find_font(LATIN_FONT_PATHS, 34)
        valid_pts = []
        seen_local = set()
        for p in bullet_points:
            sp = _shorten_card_point(p, max_words=11)
            if _is_intro_or_salam_only(sp):
                continue
            pkey = re.sub(r"[^\w\u0980-\u09ff]+", "", sp.lower())
            if not pkey or pkey in seen_local:
                continue
            if used_bullet_keys is not None and pkey in used_bullet_keys and len(valid_pts) < 1:
                continue
            seen_local.add(pkey)
            if used_bullet_keys is not None:
                used_bullet_keys.add(pkey)
            valid_pts.append(sp)
            if len(valid_pts) >= 2:
                break

        if not valid_pts:
            valid_pts = [f"{_shorten_card_point(headline, max_words=8)} — মূল পয়েন্ট #{clip_idx + 1}"]

        for pt in valid_pts:
            if cur_y > card_y1 - 80:
                break
            pt_lines = wrap_text_by_pixel(draw, pt, bn_pt, en_pt, card_x1 - card_x0 - 190)[:2]
            _draw_green_checkmark(draw, card_x0 + 86, cur_y + 24, size=19)
            for pl in pt_lines:
                render_two_tone_text_line(draw, card_x0 + 122, cur_y, pl, bn_pt, en_pt, base_fill=(30, 41, 59, 255))
                cur_y += 48
            cur_y += 18

        img.convert("RGB").save(card_png, "PNG")
        del img, scrim, draw
        gc.collect()

        _encode_lightweight_motion_clip_16x9(card_png, clip_mp4, duration=duration)
        if os.path.exists(card_png):
            os.remove(card_png)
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
) -> Optional[str]:
    try:
        scene_png = os.path.join(work_dir, f"cinematic_scene_{scene_idx}.png")
        scene_mp4 = os.path.join(work_dir, f"cinematic_scene_{scene_idx}.mp4")

        palettes = [
            ((15, 23, 42), (20, 83, 45), (22, 163, 74)),
            ((17, 24, 39), (30, 58, 138), (59, 130, 246)),
            ((24, 24, 27), (120, 53, 15), (245, 158, 11)),
            ((15, 23, 42), (88, 28, 135), (168, 85, 247)),
            ((15, 23, 42), (19, 78, 74), (20, 184, 166)),
            ((24, 24, 27), (136, 19, 55), (244, 63, 94)),
        ]
        c_top, c_bot, c_acc = palettes[scene_idx % len(palettes)]

        img = Image.new("RGBA", (VIDEO_WIDTH, VIDEO_HEIGHT), (*c_top, 255))
        draw = ImageDraw.Draw(img)
        for y in range(0, VIDEO_HEIGHT, 4):
            t = y / float(VIDEO_HEIGHT)
            r = int(c_top[0] + (c_bot[0] - c_top[0]) * t)
            g = int(c_top[1] + (c_bot[1] - c_top[1]) * t)
            b = int(c_top[2] + (c_bot[2] - c_top[2]) * t)
            draw.rectangle([0, y, VIDEO_WIDTH, y + 4], fill=(r, g, b, 255))

        glow = Image.new("RGBA", (VIDEO_WIDTH, VIDEO_HEIGHT), (0, 0, 0, 0))
        gdraw = ImageDraw.Draw(glow)
        ox = 350 if scene_idx % 2 == 0 else VIDEO_WIDTH - 350
        oy = 260 if (scene_idx // 2) % 2 == 0 else VIDEO_HEIGHT - 260
        gdraw.ellipse([ox - 460, oy - 460, ox + 460, oy + 460], fill=(*c_acc, 75))
        gdraw.rectangle([140, 220, VIDEO_WIDTH - 140, VIDEO_HEIGHT - 260], outline=(255, 255, 255, 35), width=2)
        glow = glow.filter(ImageFilter.GaussianBlur(radius=38))
        img = Image.alpha_composite(img, glow)
        draw = ImageDraw.Draw(img)

        bn_k = find_font(BENGALI_FONT_PATHS, 24)
        en_k = find_font(LATIN_FONT_PATHS, 24)
        k_label = f"{BRAND_NAME_EN}  •  দৃশ্য {scene_idx + 1} — বিশ্লেষণ ও করণীয়"
        kw_w = measure_mixed_text_width(draw, k_label, bn_k, en_k)
        draw.rounded_rectangle([(VIDEO_WIDTH - kw_w) // 2 - 28, 175, (VIDEO_WIDTH + kw_w) // 2 + 28, 221], radius=22, fill=(*c_acc, 230))
        render_mixed_text_line(draw, (VIDEO_WIDTH - kw_w) // 2, 182, k_label, bn_k, en_k, fill=(255, 255, 255, 255))

        bn_f = find_font(BENGALI_FONT_PATHS, 52)
        en_f = find_font(LATIN_FONT_PATHS, 48)
        f_lines = wrap_text_by_pixel(draw, _shorten_card_point(focus_text, max_words=16), bn_f, en_f, VIDEO_WIDTH - 340)[:3]
        cur_y = 310
        for fl in f_lines:
            fw = measure_mixed_text_width(draw, fl, bn_f, en_f)
            render_mixed_text_line(draw, (VIDEO_WIDTH - fw) // 2, cur_y, fl, bn_f, en_f, fill=(255, 255, 255, 255), stroke_width=2, stroke_fill=(15, 23, 42, 180))
            cur_y += 74

        img.convert("RGB").save(scene_png, "PNG")
        del img, glow, draw
        gc.collect()

        _encode_lightweight_motion_clip_16x9(scene_png, scene_mp4, duration=duration)
        if os.path.exists(scene_png):
            os.remove(scene_png)
        return scene_mp4 if (os.path.exists(scene_mp4) and os.path.getsize(scene_mp4) > 1024) else None
    except Exception:
        return None


def _build_fallback_infographic_clips(
    title: str,
    script: str,
    work_dir: str,
    seed_clip: Optional[str],
    min_count: int = 4,
) -> List[str]:
    substantive_pts = _extract_substantive_points(script, max_points=30)
    if not substantive_pts:
        substantive_pts = [
            f"{title} সম্পর্কিত মূল নির্দেশনা ও নিয়মাবলি",
            "প্রয়োজনীয় কাগজপত্র, তথ্য ও যোগ্যতা যাচাই করুন",
            "নির্ধারিত ধাপ ও সময়সীমা অনুযায়ী আবেদন সম্পন্ন করুন",
            "ভবিষ্যৎ প্রয়োজনে রসিদ বা প্রমাণপত্র সংরক্ষণ করুন",
        ]

    clips: List[str] = []
    total_groups = max(min_count, math.ceil(len(substantive_pts) / 2))
    total_groups = min(total_groups, 10)
    used_subheads: set = set()
    used_bullets: set = set()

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
            used_subheads=used_subheads,
            used_bullet_keys=used_bullets,
        )
        if card_clip:
            clips.append(card_clip)
    return clips


def _detect_topic_domains(title: str, script: str, keywords: str) -> List[str]:
    """Detects all matching topic domains so multi-topic scripts get diverse visuals."""
    txt = f"{title} {script[:2400]} {keywords}".lower()
    matched: List[str] = []

    domain_triggers = [
        ("land_law", ["জমি", "দখল", "খতিয়ান", "নামজারি", "পর্চা", "দলিল", "ভূমি", "মামলা", "আদালত", "দেওয়ানি", "ফৌজদারি", "আইন", "ধারা", "সার্ভে", "মাপ"]),
        ("health_family", ["শিশু", "বাচ্চা", "শীত", "সর্দি", "কাশি", "নিউমোনিয়া", "স্বাস্থ্য", "হাসপাতাল", "চিকিৎসা", "ওষুধ"]),
        ("travel_passport", ["পাসপোর্ট", "ভিসা", "বিমানবন্দর", "ভ্রমণ", "প্রবাসী"]),
        ("finance_govt", ["ট্যাক্স", "ভ্যাট", "কাস্টমস", "বন্দর", "ব্যাংক", "ঋণ", "টাকা", "কার্ড", "আয়"]),
        ("education_career", ["শিক্ষা", "পরীক্ষা", "ভর্তি", "স্কুল", "কলেজ", "বিশ্ববিদ্যালয়", "চাকরি"]),
    ]

    for dom_name, keys in domain_triggers:
        if any(k in txt for k in keys):
            matched.append(dom_name)

    if not matched:
        matched.append("general_info")
    return matched


def _derive_search_keywords(keywords: str, title: str, script: str) -> List[str]:
    kw_list = [k.strip() for k in str(keywords or "").split(",") if k.strip() and re.search(r"[A-Za-z]", k)]
    domains = _detect_topic_domains(title, script, keywords)

    domain_queries = {
        "land_law": [
            "legal document signing desk",
            "reading contract papers office",
            "land map survey measurement",
            "courthouse law books library",
        ],
        "health_family": [
            "mother child care",
            "warm winter clothing",
            "family wellness care",
            "healthy nutrition",
        ],
        "travel_passport": [
            "airport terminal",
            "travel passport",
            "airplane flight",
            "luggage travel suitcase",
        ],
        "finance_govt": [
            "digital banking laptop",
            "financial chart",
            "office finance",
            "calculator budget notes",
        ],
        "education_career": [
            "students studying library",
            "classroom learning",
            "notebook desk",
            "writing exam notes",
        ],
        "general_info": [
            "reading notes desk",
            "calm office workspace",
            "everyday life home",
            "business consultation discussion",
        ],
    }

    ordered: List[str] = []
    for dom in domains:
        for dq in domain_queries.get(dom, domain_queries["general_info"]):
            if dq not in ordered:
                ordered.append(dq)

    for k in kw_list:
        if k not in ordered:
            ordered.append(k)

    return ordered[:12]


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
    domains = _detect_topic_domains(title, script, keywords)
    base_list = _derive_search_keywords(keywords, title, script)
    domain_extras = {
        "land_law": ["law office desk", "property deed contract", "government office documents", "lawyer consultation"],
        "health_family": ["doctor patient care", "parenting child home", "warm blanket indoor", "healthy meal table"],
        "travel_passport": ["travel planning desk", "boarding pass airport", "journey road view"],
        "finance_govt": ["accounting ledger desk", "office paperwork review", "business strategy"],
        "education_career": ["library books study", "teacher student desk", "handwriting notes notebook"],
        "general_info": ["modern office meeting", "family wellness care", "digital banking laptop"],
    }
    for dom in domains:
        for ex in domain_extras.get(dom, []):
            if ex not in base_list:
                base_list.append(ex)
    return base_list[:14]


def download_relevant_stock_clips(keywords: str, work_dir: str, max_clips: int = 8, title: str = "", script: str = "") -> List[str]:
    if max_clips <= 0:
        return []

    prioritized_clips = capture_homebdinfo_adfree_screenshot_clips(
        title=title, keywords=keywords, script=script, work_dir=work_dir, duration=8, max_clips=3
    )

    remaining_slots = max(0, max_clips - len(prioritized_clips))
    if remaining_slots <= 0:
        return prioritized_clips

    api_key = os.environ.get("PIXABAY_API_KEY", "").strip()
    if not api_key:
        print("ℹ️ PIXABAY_API_KEY set নেই; প্যাস্টেল ব্যাকগ্রাউন্ড, ব্রাউজার স্ক্রিনশট ও ইউনিক ইনফোগ্রাফিক কার্ড লুপ হবে।")
        return prioritized_clips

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
    domain_allowed_hints = {
        "land_law": ["document", "paper", "book", "law", "court", "office", "desk", "write", "writing", "pen", "sign", "contract", "land", "house", "building", "meeting", "talk", "discussion", "read", "reading", "table", "suit", "lawyer", "judge"],
        "health_family": ["family", "child", "baby", "mother", "parent", "home", "care", "health", "winter", "warm", "cloth", "food", "eat", "sleep", "doctor", "smile", "indoor"],
        "travel_passport": ["airport", "passport", "plane", "flight", "travel", "bag", "luggage", "ticket", "terminal", "journey", "street", "city"],
        "finance_govt": ["money", "bank", "office", "calculator", "paper", "document", "chart", "business", "computer", "laptop", "desk", "meeting"],
        "education_career": ["book", "study", "student", "school", "university", "write", "writing", "notebook", "desk", "read", "reading", "class", "pen"],
        "general_info": ["office", "desk", "paper", "book", "write", "home", "family", "city", "street", "meeting", "work", "talk"],
    }
    matched_domains = _detect_topic_domains(title, script, keywords)
    allowed_hints: List[str] = []
    for dom in matched_domains:
        for h_item in domain_allowed_hints.get(dom, []):
            if h_item not in allowed_hints:
                allowed_hints.append(h_item)
    if not allowed_hints:
        allowed_hints = domain_allowed_hints["general_info"]

    downloaded = []
    seen_ids = set()

    for kw in kw_list:
        if len(downloaded) >= remaining_slots:
            break
        try:
            url = (
                f"https://pixabay.com/api/videos/?key={api_key}"
                f"&q={requests.utils.quote(kw)}&order=relevant&per_page=6&safesearch=true"
            )
            resp = requests.get(url, timeout=20).json()
            hits = resp.get("hits", [])
            for hit in hits:
                if len(downloaded) >= remaining_slots:
                    break
                vid_id = hit.get("id")
                if vid_id in seen_ids:
                    continue
                tags_str = str(hit.get("tags", "")).lower()
                if any(b in tags_str for b in banned_tags):
                    continue
                if tags_str and not any(ah in tags_str for ah in allowed_hints):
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
                            print(f"Skipping green-screen/chroma stock clip for '{kw}'")
                            try:
                                os.remove(norm_p)
                            except Exception:
                                pass
                        else:
                            downloaded.append(norm_p)
                            seen_ids.add(vid_id)
                    gc.collect()
        except Exception as exc:
            print(f"Warning: stock fetch for '{kw}' skipped: {exc}")
            continue

    final_clips = prioritized_clips + downloaded
    print(f"🎞️ Loaded {len(final_clips)} visual clips across domains {matched_domains}.")
    return final_clips


# ---------------------------------------------------------
# 6. NON-REPEATING SEQUENCE & FINAL 16:9 LONG VIDEO ASSEMBLY
# ---------------------------------------------------------
def _escape_concat_path(path_str: str) -> str:
    abs_p = os.path.abspath(path_str).replace("\\", "/")
    return abs_p.replace("'", "'\\''")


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


def _probe_clip_duration(clip_path: str, default_dur: float = 7.0) -> float:
    try:
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", clip_path],
            capture_output=True,
            text=True,
        )
        return max(1.5, float(probe.stdout.strip()))
    except Exception:
        return default_dur


def _build_non_repeating_visual_sequence(
    valid_clips: List[str],
    target_duration: float,
    work_dir: str,
    fallback_title: str,
    fallback_script: str,
    seed_clip: Optional[str],
) -> List[str]:
    """Builds a smooth visual sequence avoiding back-to-back or premature card/scene repeats."""
    pool = [cp for cp in valid_clips if cp and os.path.exists(cp) and os.path.getsize(cp) > 1024]
    if not pool:
        pool = _build_fallback_infographic_clips(
            title=fallback_title,
            script=fallback_script,
            work_dir=work_dir,
            seed_clip=seed_clip,
            min_count=6,
        )

    substantive_pts = _extract_substantive_points(fallback_script, max_points=36) or [fallback_title]
    extra_idx = 0
    estimated_total = 0.0
    for c in pool:
        estimated_total += _probe_clip_duration(c, 7.0)

    while estimated_total < target_duration + 6.0 and len(pool) < 16:
        focus = substantive_pts[extra_idx % len(substantive_pts)]
        sc_clip = create_cinematic_scene_clip(
            fallback_title,
            f"{focus} — বিস্তারিত বিশ্লেষণ (ধাপ {extra_idx + 1})",
            work_dir,
            scene_idx=200 + extra_idx,
            duration=7,
        )
        extra_idx += 1
        if sc_clip and sc_clip not in pool:
            pool.append(sc_clip)
            estimated_total += _probe_clip_duration(sc_clip, 7.0)
        else:
            break

    sequence: List[str] = []
    elapsed = 0.0
    recent_history: List[str] = []
    max_recent_window = max(2, len(pool) - 1)
    step = 0

    while elapsed < target_duration + 2.0:
        # Prefer clips not shown in the recent window to prevent repetition
        candidates = [c for c in pool if c not in recent_history]
        if not candidates:
            candidates = [c for c in pool if c != (recent_history[-1] if recent_history else "")] or pool

        chosen = candidates[step % len(candidates)]
        sequence.append(chosen)
        elapsed += _probe_clip_duration(chosen, 7.0)
        recent_history.append(chosen)
        if len(recent_history) > max_recent_window:
            recent_history.pop(0)
        step += 1

    return sequence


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
    safe_dur = max(1.0, float(voice_dur))
    base_bg_png = os.path.join(work_dir, "base_backdrop_16x9.png")
    _build_cinematic_backdrop_16x9(seed_clip, work_dir).convert("RGB").save(base_bg_png, "PNG")

    backdrop_motion_mp4 = os.path.join(work_dir, "base_backdrop_motion_16x9.mp4")
    _encode_lightweight_motion_clip_16x9(base_bg_png, backdrop_motion_mp4, duration=8)

    valid_clips = [cp for cp in visual_clips if cp and os.path.exists(cp) and os.path.getsize(cp) > 1024]
    if not valid_clips:
        valid_clips = _build_fallback_infographic_clips(
            title=fallback_title,
            script=fallback_script,
            work_dir=work_dir,
            seed_clip=seed_clip,
            min_count=6,
        )
    if not valid_clips and os.path.exists(backdrop_motion_mp4):
        valid_clips = [backdrop_motion_mp4]

    timeline_clips: List[str] = []
    elapsed = 0.0

    if os.path.exists(hook_mp4) and os.path.getsize(hook_mp4) > 1024:
        timeline_clips.append(hook_mp4)
        elapsed += min(HOOK_DURATION, safe_dur)

    remaining_dur = max(1.0, (safe_dur + 2.0) - elapsed)
    non_repeating_body = _build_non_repeating_visual_sequence(
        valid_clips=valid_clips,
        target_duration=remaining_dur,
        work_dir=work_dir,
        fallback_title=fallback_title,
        fallback_script=fallback_script,
        seed_clip=seed_clip,
    )
    timeline_clips.extend(non_repeating_body)

    concat_list_path = os.path.join(work_dir, "visual_timeline_concat.txt")
    with open(concat_list_path, "w", encoding="utf-8") as cf:
        for cpath in timeline_clips:
            cf.write(f"file '{_escape_concat_path(cpath)}'\n")

    subprocess.run(
        [
            "ffmpeg", "-y", "-threads", "2",
            "-f", "concat", "-safe", "0", "-i", concat_list_path,
            "-vf", f"scale={VIDEO_WIDTH}:{VIDEO_HEIGHT}:force_original_aspect_ratio=increase,crop={VIDEO_WIDTH}:{VIDEO_HEIGHT},fps={FPS},format=yuv420p",
            "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-pix_fmt", "yuv420p", "-t", f"{safe_dur:.2f}", base_mp4,
        ],
        check=True,
    )


def build_final_long_video(
    title: str,
    voice_wav: str,
    kinetic_segments: List[Dict],
    visual_clips: List[str],
    thumbnail_jpg: str,
    output_mp4: str,
    work_dir: str,
    script_text: str = "",
    hook_text_override: str = "",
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
    total_duration = voice_dur + OUTRO_DURATION

    seed_clip = visual_clips[0] if visual_clips else None

    clean_hook_override = strip_visual_stage_directions(hook_text_override)
    if clean_hook_override and len(clean_hook_override) >= 10:
        hook_line = clean_hook_override
    else:
        substantive_pts = _extract_substantive_points(script_text, max_points=12)
        if substantive_pts:
            cand = substantive_pts[0]
            words = cand.split()
            hook_line = " ".join(words[:12]) + ("..." if len(words) > 12 else "")
        else:
            hook_line = f"{strip_visual_stage_directions(title)} — গুরুত্বপূর্ণ তথ্য ও নির্দেশিকা"

    hook_mp4 = os.path.join(work_dir, "hook_banner_16x9.mp4")
    create_hook_banner_clip(title, hook_line, seed_clip, hook_mp4, work_dir, duration=min(HOOK_DURATION, voice_dur))

    watermark_png = os.path.join(work_dir, "watermark_pill_16x9.png")
    outro_mp4 = os.path.join(work_dir, "outro_animated_16x9.mp4")
    create_minimal_watermark_png(watermark_png)
    build_animated_outro_clip(outro_mp4, work_dir, duration=OUTRO_DURATION)
    sub_mov = build_subtitle_overlay_track(kinetic_segments, voice_dur, work_dir)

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
        "-i", sub_mov,
        "-i", outro_mp4,
        "-i", thumb_motion_mp4,
    ]
    effective_bgm_path = BGM_FILE if os.path.exists(BGM_FILE) else ""
    if not effective_bgm_path:
        synth_bgm = os.path.join(work_dir, "soft_ambient_bgm.wav")
        try:
            chord_notes = [
                (261.63, 329.63, 392.00),
                (220.00, 261.63, 329.63),
                (174.61, 220.00, 261.63),
                (196.00, 246.94, 293.66),
            ]
            bar_dur = 4.0
            total_bars = max(2, int(math.ceil((total_duration + 1.5) / bar_dur)))
            bar_wavs = []
            for b_i in range(total_bars):
                n1, n2, n3 = chord_notes[b_i % len(chord_notes)]
                shift = 1.0 + (0.015 * ((b_i // 4) % 3))
                f1, f2, f3 = n1 * shift, n2 * shift, n3 * shift
                bw = os.path.join(work_dir, f"bgm_bar_{b_i:03d}.wav")
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-threads", "2",
                        "-f", "lavfi", "-i", f"sine=frequency={f1:.2f}:sample_rate=44100:duration={bar_dur:.2f}",
                        "-f", "lavfi", "-i", f"sine=frequency={f2:.2f}:sample_rate=44100:duration={bar_dur:.2f}",
                        "-f", "lavfi", "-i", f"sine=frequency={f3:.2f}:sample_rate=44100:duration={bar_dur:.2f}",
                        "-filter_complex",
                        f"[0:a]volume=0.032,lowpass=f=750,afade=t=in:st=0:d=0.8,afade=t=out:st={bar_dur-0.9:.2f}:d=0.9[v1];"
                        f"[1:a]volume=0.022,lowpass=f=900,afade=t=in:st=0.2:d=0.9,afade=t=out:st={bar_dur-0.9:.2f}:d=0.9[v2];"
                        f"[2:a]volume=0.016,lowpass=f=1100,afade=t=in:st=0.4:d=1.0,afade=t=out:st={bar_dur-0.9:.2f}:d=0.9[v3];"
                        "[v1][v2][v3]amix=inputs=3:duration=shortest,aformat=sample_fmts=fltp:channel_layouts=stereo",
                        "-t", f"{bar_dur:.2f}", bw,
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                if os.path.exists(bw) and os.path.getsize(bw) > 44:
                    bar_wavs.append(bw)

            if bar_wavs:
                _concat_wav_files_via_list(bar_wavs, synth_bgm, work_dir)
                for bw in bar_wavs:
                    if os.path.exists(bw):
                        try:
                            os.remove(bw)
                        except Exception:
                            pass
                if os.path.exists(synth_bgm) and os.path.getsize(synth_bgm) > 1024:
                    effective_bgm_path = synth_bgm
        except Exception:
            effective_bgm_path = ""

    bgm_idx = None
    if effective_bgm_path:
        final_inputs.extend(["-stream_loop", "-1", "-t", f"{total_duration:.2f}", "-i", effective_bgm_path])
        bgm_idx = 6

    f_parts = [
        f"[0:v]scale={VIDEO_WIDTH}:{VIDEO_HEIGHT},format=yuv420p,tpad=stop_mode=clone:stop_duration={OUTRO_DURATION:.2f}[v_base]",
        f"[v_base][2:v]overlay=W-w-36:32:enable='between(t,0,{voice_dur:.2f})'[v_wm]",
        f"[3:v]scale=1760:176,format=rgba[sub_rgba]",
        f"[v_wm][sub_rgba]overlay=(W-w)/2:828:enable='between(t,0,{voice_dur:.2f})'[v_sub]",
        f"[v_sub]drawbox=x=0:y=0:w='iw*(t/{total_duration:.2f})':h=7:color=#16A34A@0.90:t=fill[v_prog]",
        f"[v_prog][4:v]overlay=0:0:enable='between(t,{voice_dur:.2f},{total_duration:.2f})'[v_outro]",
        f"[5:v]scale={VIDEO_WIDTH}:{VIDEO_HEIGHT},format=yuv420p[thumb_cover]",
        f"[v_outro][thumb_cover]overlay=0:0:enable='between(t,0,{cover_dur:.2f})'[v_final]",
    ]

    if bgm_idx is not None:
        outro_fade_out_start = max(0.0, OUTRO_DURATION - 0.9)
        body_vol = max(0.45, BGM_VOICE_VOLUME * 3.8) if effective_bgm_path == BGM_FILE else 6.5
        outro_vol = max(0.65, BGM_OUTRO_VOLUME * 3.8) if effective_bgm_path == BGM_FILE else 8.5
        f_parts.extend([
            f"[{bgm_idx}:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,atrim=0:{voice_dur:.2f},asetpts=PTS-STARTPTS,highpass=f=110,lowpass=f=2800,volume={body_vol:.3f},afade=t=in:st=0:d=0.5[bgm_body]",
            f"[{bgm_idx}:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,atrim={voice_dur:.2f}:{total_duration:.2f},asetpts=PTS-STARTPTS,highpass=f=110,lowpass=f=3000,volume={outro_vol:.3f},afade=t=out:st={outro_fade_out_start:.2f}:d=0.9[bgm_outro]",
            f"[bgm_body][bgm_outro]concat=n=2:v=0:a=1[bgm_clean]",
            f"[1:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,apad=pad_dur={OUTRO_DURATION:.2f}[v_pad]",
            f"[v_pad][bgm_clean]amix=inputs=2:duration=first:weights='1.0 1.0':dropout_transition=0:normalize=0,volume=1.05[a_final]",
        ])
    else:
        f_parts.append(f"[1:a]apad=pad_dur={OUTRO_DURATION:.2f}[a_final]")

    subprocess.run(
        [
            "ffmpeg", "-y", "-threads", "2", *final_inputs,
            "-filter_complex", ";".join(f_parts),
            "-map", "[v_final]", "-map", "[a_final]",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
            "-b:v", "3800k", "-maxrate", "4500k", "-bufsize", "7600k",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            "-c:a", "aac", "-b:a", "128k", "-r", str(FPS),
            "-t", f"{total_duration:.2f}", output_mp4,
        ],
        check=True,
    )
    gc.collect()
    return total_duration


# ---------------------------------------------------------
# 7. SHEET QUEUE & PUBLISHING ORCHESTRATOR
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


def main():
    print(f"Starting 16:9 {BRAND_NAME_EN} Long Video Production Pipeline v14.5...")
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
            if p_status == "REGENERATE_REQUESTED":
                candidates.append((idx + 2, r, True))
            elif p_status in ("APPROVED", "SCHEDULED", "REJECTED", "PENDING APPROVAL"):
                continue
            else:
                candidates.append((idx + 2, r, False))
        else:
            candidates.append((idx + 2, r, False))

    if not candidates:
        if TOPIC_ID:
            raise RuntimeError(
                f"Requested TOPIC_ID '{TOPIC_ID}' was not found as an eligible row in Video Script. "
                "No fallback topic was selected; verify the exact Topic ID and Production Status."
            )
        print("ℹ️ No unprocessed or regenerate-requested rows found in sheet.")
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

            print("2. Building non-repeating multi-topic 16:9 footage, HomeBDinfo live screenshots & unique key-point cards...")
            stock_clips = download_relevant_stock_clips(
                keywords, work_dir, max_clips=18, title=clean_title_for_vo, script=cleaned_vo_script
            )
            substantive_pts = _extract_substantive_points(cleaned_vo_script, max_points=36)

            if not stock_clips:
                scene_sources = substantive_pts if substantive_pts else [clean_title_for_vo]
                for sc_i in range(min(8, len(scene_sources))):
                    sc_clip = create_cinematic_scene_clip(
                        clean_title_for_vo, scene_sources[sc_i], work_dir, sc_i, duration=7
                    )
                    if sc_clip:
                        stock_clips.append(sc_clip)

            card_count = max(3, min(8, math.ceil(max(1, len(substantive_pts)) / 2)))
            card_clips = []
            used_subheads: set = set()
            used_bullet_keys: set = set()

            for c_idx in range(card_count):
                pts = substantive_pts[c_idx * 2 : c_idx * 2 + 2]
                if not pts:
                    pts = substantive_pts[:2] if substantive_pts else [clean_title_for_vo]
                bg_seed = stock_clips[c_idx % len(stock_clips)] if stock_clips else None
                m_clip = create_dynamic_topic_graphic_clip(
                    clean_title_for_vo,
                    pts,
                    work_dir,
                    c_idx,
                    duration=7,
                    bg_footage_clip=bg_seed,
                    used_subheads=used_subheads,
                    used_bullet_keys=used_bullet_keys,
                )
                if m_clip:
                    card_clips.append(m_clip)

            combined_clips = []
            s_i, c_i = 0, 0
            while s_i < len(stock_clips) or c_i < len(card_clips):
                if s_i < len(stock_clips):
                    combined_clips.append(stock_clips[s_i])
                    s_i += 1
                if c_i < len(card_clips):
                    combined_clips.append(card_clips[c_i])
                    c_i += 1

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
                hook_text_override=hook_txt,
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
