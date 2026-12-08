import os
import re
import io
import json
import math
import time
import shutil
import hashlib
import tempfile
import subprocess
from pathlib import Path
from typing import List, Dict, Tuple, Optional

import requests
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from google.oauth2 import service_account
from googleapiclient.discovery import build

# ==============================================================================
# CONFIGURATION & ENVIRONMENT
# ==============================================================================
SPREADSHEET_ID = os.getenv("SPREADSHEET_ID", "").strip()
GOOGLE_SERVICE_ACCOUNT_JSON = os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
SHEET_NAME = os.getenv("SHEET_NAME", "LongVideos").strip()

PEXELS_API_KEY = os.getenv("PEXELS_API_KEY", "").strip()
PIXABAY_API_KEY = os.getenv("PIXABAY_API_KEY", "").strip()

BRAND_NAME = "HomeBDinfo"
CHANNEL_TAGLINE = "Bangla Tech, Finance & Practical Guides"
VOICE_NAME = os.getenv("TTS_VOICE", "bn-BD-PradeepNeural").strip()
VOICE_RATE = os.getenv("TTS_RATE", "+4%").strip()
VOICE_PITCH = os.getenv("TTS_PITCH", "+0Hz").strip()

VIDEO_W = 1920
VIDEO_H = 1080
FPS = 30
TARGET_LUFS = "-14"

BASE_DIR = Path(__file__).resolve().parent
WORK_DIR = Path(os.getenv("WORK_DIR", BASE_DIR / "build_long_video"))
ASSETS_DIR = Path(os.getenv("ASSETS_DIR", BASE_DIR / "assets"))
FONTS_DIR = Path(os.getenv("FONTS_DIR", BASE_DIR / "fonts"))
OUTPUT_DIR = Path(os.getenv("OUTPUT_DIR", BASE_DIR / "output"))

for d in (WORK_DIR, ASSETS_DIR, FONTS_DIR, OUTPUT_DIR):
    d.mkdir(parents=True, exist_ok=True)

PALETTES = [
    {
        "bg_top": (10, 18, 34),
        "bg_bottom": (18, 36, 62),
        "accent": (56, 189, 248),
        "accent_2": (16, 185, 129),
        "card_bg": (22, 36, 58, 225),
        "text_main": (248, 250, 252),
        "text_sub": (186, 204, 228),
    },
    {
        "bg_top": (15, 23, 28),
        "bg_bottom": (20, 46, 44),
        "accent": (45, 212, 191),
        "accent_2": (251, 191, 36),
        "card_bg": (23, 42, 44, 225),
        "text_main": (248, 250, 252),
        "text_sub": (190, 216, 212),
    },
    {
        "bg_top": (24, 16, 42),
        "bg_bottom": (42, 24, 68),
        "accent": (168, 85, 247),
        "accent_2": (56, 189, 248),
        "card_bg": (38, 26, 60, 225),
        "text_main": (248, 250, 252),
        "text_sub": (212, 198, 235),
    },
]

BLOCKED_DOMAINS = {
    "facebook.com", "instagram.com", "tiktok.com", "pinterest.com",
    "linkedin.com", "x.com", "twitter.com", "reddit.com"
}


# ==============================================================================
# FONT & MEDIA HELPERS
# ==============================================================================
def find_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    candidates = []
    if bold:
        candidates += [
            FONTS_DIR / "NotoSansBengali-Bold.ttf",
            FONTS_DIR / "HindSiliguri-Bold.ttf",
            Path("/usr/share/fonts/truetype/noto/NotoSansBengali-Bold.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        ]
    candidates += [
        FONTS_DIR / "NotoSansBengali-Regular.ttf",
        FONTS_DIR / "HindSiliguri-Regular.ttf",
        FONTS_DIR / "SolaimanLipi.ttf",
        Path("/usr/share/fonts/truetype/noto/NotoSansBengali-Regular.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    ]
    for path in candidates:
        if path.exists():
            try:
                return ImageFont.truetype(str(path), size=size)
            except Exception:
                pass
    return ImageFont.load_default()


def run_cmd(cmd: List[str], desc: str = "") -> str:
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"Command failed ({desc}): {' '.join(cmd)}\nSTDERR:\n{proc.stderr}")
    return proc.stdout.strip()


def get_media_duration(media_path: Path) -> float:
    out = run_cmd([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(media_path)
    ], "ffprobe duration")
    return max(0.5, float(out))


# ==============================================================================
# GOOGLE SHEETS LOADER
# ==============================================================================
def load_credentials():
    if not GOOGLE_SERVICE_ACCOUNT_JSON:
        raise ValueError("Missing GOOGLE_SERVICE_ACCOUNT_JSON environment variable.")
    raw = GOOGLE_SERVICE_ACCOUNT_JSON.strip()
    if raw.startswith("{"):
        info = json.loads(raw)
    else:
        with open(raw, "r", encoding="utf-8") as f:
            info = json.load(f)
    return service_account.Credentials.from_service_account_info(
        info, scopes=["https://www.googleapis.com/auth/spreadsheets"]
    )


def fetch_next_video_job() -> Dict[str, str]:
    if os.getenv("LOCAL_SCRIPT_TEXT", "").strip():
        return {
            "row_index": "0",
            "title": os.getenv("LOCAL_VIDEO_TITLE", f"{BRAND_NAME} Special Guide").strip(),
            "script": os.getenv("LOCAL_SCRIPT_TEXT", "").strip(),
            "topic": os.getenv("LOCAL_VIDEO_TOPIC", "guide").strip(),
            "music_url": os.getenv("LOCAL_MUSIC_URL", "").strip(),
        }

    if not SPREADSHEET_ID:
        raise ValueError("Missing SPREADSHEET_ID environment variable.")

    creds = load_credentials()
    service = build("sheets", "v4", credentials=creds)
    sheet = service.spreadsheets()
    result = sheet.values().get(spreadsheetId=SPREADSHEET_ID, range=f"{SHEET_NAME}!A:Z").execute()
    rows = result.get("values", [])
    if not rows:
        raise RuntimeError(f"No rows found in sheet '{SHEET_NAME}'.")

    headers = [h.strip().lower() for h in rows[0]]
    col = {name: idx for idx, name in enumerate(headers)}

    for r_idx in range(1, len(rows)):
        row = rows[r_idx]
        status = row[col["status"]].strip().lower() if "status" in col and len(row) > col["status"] else "pending"
        if status in ("", "pending", "queued", "ready"):
            def get_val(key: str, default: str = "") -> str:
                if key in col and len(row) > col[key]:
                    return row[col[key]].strip()
                return default

            title = get_val("title") or get_val("hook") or f"{BRAND_NAME} Guide"
            script = get_val("script") or get_val("body") or get_val("content")
            if not script:
                continue
            return {
                "row_index": str(r_idx + 1),
                "title": title,
                "script": script,
                "topic": get_val("topic", "general"),
                "music_url": get_val("music_url", ""),
            }

    raise RuntimeError("No pending video job found in Google Sheet.")


def update_sheet_status(row_index: str, status: str, note: str = ""):
    if not row_index or row_index == "0" or not SPREADSHEET_ID:
        return
    try:
        creds = load_credentials()
        service = build("sheets", "v4", credentials=creds)
        sheet = service.spreadsheets()
        res = sheet.values().get(spreadsheetId=SPREADSHEET_ID, range=f"{SHEET_NAME}!1:1").execute()
        headers = [h.strip().lower() for h in res.get("values", [[]])[0]]
        if "status" in headers:
            col_letter = chr(ord("A") + headers.index("status"))
            sheet.values().update(
                spreadsheetId=SPREADSHEET_ID,
                range=f"{SHEET_NAME}!{col_letter}{row_index}",
                valueInputOption="USER_ENTERED",
                body={"values": [[status]]}
            ).execute()
        if note and "note" in headers:
            note_letter = chr(ord("A") + headers.index("note"))
            sheet.values().update(
                spreadsheetId=SPREADSHEET_ID,
                range=f"{SHEET_NAME}!{note_letter}{row_index}",
                valueInputOption="USER_ENTERED",
                body={"values": [[note[:250]]]}
            ).execute()
    except Exception as e:
        print(f"[WARN] Failed to update sheet status: {e}")


# ==============================================================================
# SCRIPT SEGMENTATION & TTS VOICEOVER
# ==============================================================================
def clean_spoken_text(text: str) -> str:
    text = re.sub(r"[#*_`~]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def split_script_into_scenes(script: str, max_scenes: int = 12) -> List[Dict[str, str]]:
    raw_blocks = [b.strip() for b in re.split(r"\n\s*\n+", script.strip()) if b.strip()]
    chunks: List[str] = []

    for block in raw_blocks:
        sentences = [s.strip() for s in re.split(r"(?<=[।.!?])\s+", block) if s.strip()]
        buf = ""
        for s in sentences:
            if len(buf) + len(s) <= 240:
                buf = f"{buf} {s}".strip()
            else:
                if buf:
                    chunks.append(buf)
                buf = s
        if buf:
            chunks.append(buf)

    if not chunks:
        chunks = [clean_spoken_text(script)]

    while len(chunks) > max_scenes:
        # Merge shortest adjacent pair
        min_idx = 0
        min_len = len(chunks[0]) + len(chunks[1])
        for i in range(len(chunks) - 1):
            pair_len = len(chunks[i]) + len(chunks[i + 1])
            if pair_len < min_len:
                min_len = pair_len
                min_idx = i
        chunks[min_idx] = f"{chunks[min_idx]} {chunks[min_idx + 1]}".strip()
        chunks.pop(min_idx + 1)

    scenes = []
    for idx, chunk in enumerate(chunks):
        words = [w for w in re.findall(r"[\w\u0980-\u09FF]+", chunk) if len(w) >= 2]
        headline = " ".join(words[:5]) if words else f"পয়েন্ট {idx + 1}"
        key_points = []
        parts = [p.strip() for p in re.split(r"[।,;\n]+", chunk) if len(p.strip()) > 3]
        for p in parts[:3]:
            key_points.append(p[:68])
        if not key_points:
            key_points.append(chunk[:68])

        scenes.append({
            "index": idx + 1,
            "spoken_text": clean_spoken_text(chunk),
            "headline": headline,
            "key_points": key_points,
            "search_query": " ".join(words[:4]) if words else "technology workspace modern",
        })
    return scenes


def synthesize_voice(text: str, out_mp3: Path):
    cmd = [
        "edge-tts",
        "--voice", VOICE_NAME,
        "--rate", VOICE_RATE,
        "--pitch", VOICE_PITCH,
        "--text", text,
        "--write-media", str(out_mp3),
    ]
    run_cmd(cmd, "edge-tts")
    if not out_mp3.exists() or out_mp3.stat().st_size < 500:
        raise RuntimeError(f"TTS failed to generate valid audio at {out_mp3}")


# ==============================================================================
# STOCK VISUALS & PRO INFOGRAPHIC SCENE RENDERER (NO SUBTITLES)
# ==============================================================================
def is_blocked_url(url: str) -> bool:
    low = url.lower()
    return any(dom in low for dom in BLOCKED_DOMAINS)


def fetch_stock_photo(query: str, dest_path: Path) -> Optional[Path]:
    cache_key = hashlib.md5(query.encode("utf-8")).hexdigest()[:12]
    cached = WORK_DIR / f"stock_{cache_key}.jpg"
    if cached.exists() and cached.stat().st_size > 2000:
        shutil.copy2(cached, dest_path)
        return dest_path

    # Try Pexels
    if PEXELS_API_KEY:
        try:
            r = requests.get(
                "https://api.pexels.com/v1/search",
                headers={"Authorization": PEXELS_API_KEY},
                params={"query": query, "per_page": 3, "orientation": "landscape"},
                timeout=12,
            )
            if r.status_code == 200:
                photos = r.json().get("photos", [])
                for ph in photos:
                    img_url = ph.get("src", {}).get("large2x") or ph.get("src", {}).get("large")
                    if img_url and not is_blocked_url(img_url):
                        img_data = requests.get(img_url, timeout=15)
                        if img_data.status_code == 200 and len(img_data.content) > 2000:
                            cached.write_bytes(img_data.content)
                            shutil.copy2(cached, dest_path)
                            return dest_path
        except Exception:
            pass

    # Try Pixabay
    if PIXABAY_API_KEY:
        try:
            r = requests.get(
                "https://pixabay.com/api/",
                params={"key": PIXABAY_API_KEY, "q": query, "image_type": "photo", "per_page": 3},
                timeout=12,
            )
            if r.status_code == 200:
                hits = r.json().get("hits", [])
                for h in hits:
                    img_url = h.get("largeImageURL") or h.get("webformatURL")
                    if img_url and not is_blocked_url(img_url):
                        img_data = requests.get(img_url, timeout=15)
                        if img_data.status_code == 200 and len(img_data.content) > 2000:
                            cached.write_bytes(img_data.content)
                            shutil.copy2(cached, dest_path)
                            return dest_path
        except Exception:
            pass

    return None


def wrap_lines(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_w: int) -> List[str]:
    words = text.split()
    if not words:
        return [text]
    lines = []
    cur = words[0]
    for w in words[1:]:
        test = f"{cur} {w}"
        bbox = draw.textbbox((0, 0), test, font=font)
        if (bbox[2] - bbox[0]) <= max_w:
            cur = test
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def draw_gradient_bg(img: Image.Image, top_rgb: Tuple[int, int, int], bot_rgb: Tuple[int, int, int]):
    w, h = img.size
    draw = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(1, h - 1)
        r = int(top_rgb[0] * (1 - t) + bot_rgb[0] * t)
        g = int(top_rgb[1] * (1 - t) + bot_rgb[1] * t)
        b = int(top_rgb[2] * (1 - t) + bot_rgb[2] * t)
        draw.line([(0, y), (w, y)], fill=(r, g, b))


def load_brand_logo(max_h: int = 56) -> Optional[Image.Image]:
    for name in ("logo.png", "brand_logo.png", "homebdinfo_logo.png"):
        p = ASSETS_DIR / name
        if p.exists():
            try:
                im = Image.open(p).convert("RGBA")
                ratio = max_h / max(1, im.height)
                return im.resize((max(1, int(im.width * ratio)), max_h), Image.Resampling.LANCZOS)
            except Exception:
                pass
    return None


def render_pro_scene_image(
    scene: Dict[str, str],
    video_title: str,
    total_scenes: int,
    stock_img_path: Optional[Path],
    out_png: Path,
):
    pal = PALETTES[(scene["index"] - 1) % len(PALETTES)]
    canvas = Image.new("RGBA", (VIDEO_W, VIDEO_H), (12, 18, 30, 255))
    draw_gradient_bg(canvas, pal["bg_top"], pal["bg_bottom"])

    # Optional stock photo panel on right side
    if stock_img_path and stock_img_path.exists():
        try:
            st = Image.open(stock_img_path).convert("RGBA")
            panel_w, panel_h = 680, 560
            st_ratio = max(panel_w / st.width, panel_h / st.height)
            st_resized = st.resize(
                (max(1, int(st.width * st_ratio)), max(1, int(st.height * st_ratio))),
                Image.Resampling.LANCZOS,
            )
            left = (st_resized.width - panel_w) // 2
            top = (st_resized.height - panel_h) // 2
            st_crop = st_resized.crop((left, top, left + panel_w, top + panel_h))

            mask = Image.new("L", (panel_w, panel_h), 0)
            ImageDraw.Draw(mask).rounded_rectangle((0, 0, panel_w, panel_h), radius=28, fill=255)

            panel_x = VIDEO_W - panel_w - 84
            panel_y = 220
            canvas.paste(st_crop, (panel_x, panel_y), mask)

            # Subtle border around photo
            border_layer = Image.new("RGBA", (VIDEO_W, VIDEO_H), (0, 0, 0, 0))
            ImageDraw.Draw(border_layer).rounded_rectangle(
                (panel_x, panel_y, panel_x + panel_w, panel_y + panel_h),
                radius=28,
                outline=(*pal["accent"], 180),
                width=3,
            )
            canvas = Image.alpha_composite(canvas, border_layer)
        except Exception:
            pass

    overlay = Image.new("RGBA", (VIDEO_W, VIDEO_H), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)

    # Top header bar
    odraw.rectangle((0, 0, VIDEO_W, 96), fill=(8, 13, 24, 220))
    odraw.line([(0, 96), (VIDEO_W, 96)], fill=(*pal["accent"], 150), width=2)

    logo = load_brand_logo(max_h=52)
    if logo:
        overlay.paste(logo, (48, 22), logo)
    else:
        f_brand = find_font(34, bold=True)
        odraw.text((48, 26), BRAND_NAME, font=f_brand, fill=pal["accent"])

    f_top_title = find_font(26, bold=False)
    top_title_short = video_title if len(video_title) <= 58 else video_title[:55] + "..."
    odraw.text((310, 33), top_title_short, font=f_top_title, fill=pal["text_sub"])

    # Chapter / section pill
    pill_text = f"PART {scene['index']} / {total_scenes}"
    f_pill = find_font(24, bold=True)
    odraw.rounded_rectangle((VIDEO_W - 230, 24, VIDEO_W - 48, 72), radius=24, fill=(*pal["accent"], 45), outline=pal["accent"], width=2)
    odraw.text((VIDEO_W - 204, 33), pill_text, font=f_pill, fill=pal["accent"])

    # Main content area (left side)
    content_max_w = 1040 if (stock_img_path and stock_img_path.exists()) else 1680
    x_left = 84
    y_cur = 150

    f_kicker = find_font(24, bold=True)
    odraw.text((x_left, y_cur), f"{BRAND_NAME.upper()}  •  KEY INSIGHT", font=f_kicker, fill=pal["accent_2"])
    y_cur += 44

    f_headline = find_font(62, bold=True)
    for line in wrap_lines(odraw, scene["headline"], f_headline, content_max_w)[:2]:
        odraw.text((x_left, y_cur), line, font=f_headline, fill=pal["text_main"])
        y_cur += 76

    y_cur += 18
    odraw.rounded_rectangle((x_left, y_cur, x_left + 160, y_cur + 6), radius=3, fill=pal["accent"])
    y_cur += 34

    # Key summary cards (clean visual bullets, not bottom subtitle bar)
    f_bullet = find_font(34, bold=False)
    for pt in scene["key_points"]:
        card_h = 82
        odraw.rounded_rectangle(
            (x_left, y_cur, x_left + content_max_w, y_cur + card_h),
            radius=18,
            fill=pal["card_bg"],
            outline=(*pal["accent"], 90),
            width=2,
        )
        odraw.ellipse((x_left + 22, y_cur + 29, x_left + 46, y_cur + 53), fill=pal["accent"])
        wrapped = wrap_lines(odraw, pt, f_bullet, content_max_w - 86)
        odraw.text((x_left + 64, y_cur + 18), wrapped[0], font=f_bullet, fill=pal["text_main"])
        y_cur += card_h + 18
        if y_cur > VIDEO_H - 150:
            break

    # Thin progress bar at very bottom edge
    prog = scene["index"] / max(1, total_scenes)
    odraw.rectangle((0, VIDEO_H - 8, VIDEO_W, VIDEO_H), fill=(255, 255, 255, 30))
    odraw.rectangle((0, VIDEO_H - 8, int(VIDEO_W * prog), VIDEO_H), fill=pal["accent"])

    final_img = Image.alpha_composite(canvas, overlay).convert("RGB")
    final_img.save(out_png, "PNG", optimize=True)


# ==============================================================================
# VIDEO & AUDIO ASSEMBLY (NO SUBTITLES)
# ==============================================================================
def build_scene_clip(img_png: Path, audio_mp3: Path, out_mp4: Path, zoom_in: bool = True):
    dur = get_media_duration(audio_mp3)
    total_frames = max(30, int(math.ceil(dur * FPS)) + 4)

    if zoom_in:
        zoom_expr = f"1.0+0.05*(on/{max(1, total_frames)})"
    else:
        zoom_expr = f"1.05-0.05*(on/{max(1, total_frames)})"

    vf = (
        f"scale=1920:1080,"
        f"zoompan=z='{zoom_expr}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={total_frames}:s=1920x1080:fps={FPS},"
        f"fade=t=in:st=0:d=0.35,fade=t=out:st={max(0.1, dur - 0.35):.2f}:d=0.35,format=yuv420p"
    )

    run_cmd([
        "ffmpeg", "-y",
        "-loop", "1", "-i", str(img_png),
        "-i", str(audio_mp3),
        "-vf", vf,
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-shortest",
        str(out_mp4),
    ], f"scene clip {img_png.name}")


def prepare_bg_music(music_url: str, duration_sec: float, out_wav: Path) -> Optional[Path]:
    local_candidates = [
        ASSETS_DIR / "bg_music.mp3",
        ASSETS_DIR / "background.mp3",
        ASSETS_DIR / "ambient.mp3",
    ]
    src_audio: Optional[Path] = None

    if music_url and not is_blocked_url(music_url):
        dl_path = WORK_DIR / "bg_music_downloaded.mp3"
        try:
            r = requests.get(music_url, timeout=20)
            if r.status_code == 200 and len(r.content) > 5000:
                dl_path.write_bytes(r.content)
                src_audio = dl_path
        except Exception:
            pass

    if not src_audio:
        for c in local_candidates:
            if c.exists():
                src_audio = c
                break

    if not src_audio:
        return None

    run_cmd([
        "ffmpeg", "-y",
        "-stream_loop", "-1", "-i", str(src_audio),
        "-t", f"{duration_sec + 1.0:.2f}",
        "-af", f"volume=0.10,afade=t=out:st={max(0.5, duration_sec - 1.5):.2f}:d=1.5",
        "-ar", "48000", "-ac", "2",
        str(out_wav),
    ], "background music loop")
    return out_wav


def concat_and_finalize(scene_clips: List[Path], music_url: str, final_mp4: Path):
    concat_list = WORK_DIR / "concat_list.txt"
    with open(concat_list, "w", encoding="utf-8") as f:
        for clip in scene_clips:
            f.write(f"file '{clip.as_posix()}'\n")

    merged_raw = WORK_DIR / "merged_raw.mp4"
    run_cmd([
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0", "-i", str(concat_list),
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        str(merged_raw),
    ], "concat scenes")

    total_dur = get_media_duration(merged_raw)
    bg_wav = prepare_bg_music(music_url, total_dur, WORK_DIR / "bg_loop.wav")

    if bg_wav and bg_wav.exists():
        run_cmd([
            "ffmpeg", "-y",
            "-i", str(merged_raw),
            "-i", str(bg_wav),
            "-filter_complex",
            f"[0:a]aresample=48000[a0];[1:a]aresample=48000[a1];[a0][a1]amix=inputs=2:duration=first:dropout_transition=2,loudnorm=I={TARGET_LUFS}:TP=-1.5:LRA=11[aout]",
            "-map", "0:v:0", "-map", "[aout]",
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart",
            str(final_mp4),
        ], "mix voice and music")
    else:
        run_cmd([
            "ffmpeg", "-y",
            "-i", str(merged_raw),
            "-af", f"loudnorm=I={TARGET_LUFS}:TP=-1.5:LRA=11",
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart",
            str(final_mp4),
        ], "normalize voice audio")


# ==============================================================================
# MAIN PIPELINE
# ==============================================================================
def main():
    job = fetch_next_video_job()
    title = job["title"]
    script = job["script"]
    row_index = job["row_index"]
    music_url = job["music_url"]

    print(f"[INFO] Starting video generation for: {title}")
    update_sheet_status(row_index, "processing", "Generating clean pro video without subtitles")

    scenes = split_script_into_scenes(script, max_scenes=12)
    print(f"[INFO] Split script into {len(scenes)} scenes.")

    scene_clips: List[Path] = []
    for idx, sc in enumerate(scenes):
        tts_mp3 = WORK_DIR / f"voice_{idx+1:02d}.mp3"
        stock_jpg = WORK_DIR / f"stock_{idx+1:02d}.jpg"
        scene_png = WORK_DIR / f"scene_{idx+1:02d}.png"
        scene_mp4 = WORK_DIR / f"scene_{idx+1:02d}.mp4"

        synthesize_voice(sc["spoken_text"], tts_mp3)
        stock_found = fetch_stock_photo(sc["search_query"], stock_jpg)
        render_pro_scene_image(
            scene=sc,
            video_title=title,
            total_scenes=len(scenes),
            stock_img_path=stock_found,
            out_png=scene_png,
        )
        build_scene_clip(scene_png, tts_mp3, scene_mp4, zoom_in=(idx % 2 == 0))
        scene_clips.append(scene_mp4)
        print(f"[INFO] Completed scene {idx+1}/{len(scenes)}")

    slug = re.sub(r"[^\w\u0980-\u09FF]+", "_", title).strip("_")[:50] or "homebdinfo_video"
    final_mp4 = OUTPUT_DIR / f"{slug}_1080p.mp4"
    concat_and_finalize(scene_clips, music_url, final_mp4)

    # Export manifest path for downstream uploaders
    manifest_path = OUTPUT_DIR / "latest_long_video.json"
    manifest_path.write_text(
        json.dumps({
            "brand": BRAND_NAME,
            "title": title,
            "video_path": str(final_mp4),
            "duration_sec": round(get_media_duration(final_mp4), 2),
            "subtitles_enabled": False,
        }, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    update_sheet_status(row_index, "done", f"Rendered: {final_mp4.name}")
    print(f"[SUCCESS] Final video ready: {final_mp4}")


if __name__ == "__main__":
    main()
