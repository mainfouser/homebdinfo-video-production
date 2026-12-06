import os
import re
import gc
import sys
import json
import time
import asyncio
import subprocess
from datetime import datetime
from typing import List, Dict, Tuple

import requests
import gspread
from google.oauth2.service_account import Credentials
import edge_tts
from PIL import Image, ImageDraw, ImageFont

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

VIDEO_WIDTH = 1920
VIDEO_HEIGHT = 1080
FPS = 30
HOOK_DURATION = 5.0
OUTRO_DURATION = 5.0

OUTPUT_DIR = "output"
WORK_DIR_ROOT = "work_long_video"
os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(WORK_DIR_ROOT, exist_ok=True)

BENGALI_FONT_PATHS = [
    "/usr/share/fonts/truetype/noto/NotoSansBengali-Bold.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansBengali-Bold.ttf",
]

def find_font(paths: List[str], size: int) -> ImageFont.FreeTypeFont:
    for p in paths:
        if os.path.exists(p):
            try: return ImageFont.truetype(p, size)
            except Exception: pass
    return ImageFont.load_default()

def get_google_sheet():
    if not GOOGLE_SERVICE_ACCOUNT_JSON or not SPREADSHEET_ID:
        raise RuntimeError("GOOGLE_SERVICE_ACCOUNT_JSON or SPREADSHEET_ID missing.")
    scopes = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]
    creds = Credentials.from_service_account_info(json.loads(GOOGLE_SERVICE_ACCOUNT_JSON), scopes=scopes)
    return gspread.authorize(creds).open_by_key(SPREADSHEET_ID)

def upload_release_asset(mp4_path: str, thumb_path: str, topic_id: str) -> dict:
    file_name = os.path.basename(mp4_path)
    tag_name = f"long-{topic_id}-r{GITHUB_RUN_NUMBER}-{int(time.time())}"
    if not GITHUB_TOKEN or not GITHUB_REPOSITORY:
        return {"tag": tag_name, "release_id": "", "release_url": "", "asset_url": ""}

    headers = {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    url = f"https://api.github.com/repos/{GITHUB_REPOSITORY}/releases"
    payload = {"tag_name": tag_name, "name": f"{BRAND_NAME_EN} Video: {topic_id}", "body": f"Topic ID {topic_id}"}
    
    try:
        r = requests.post(url, headers=headers, json=payload, timeout=30)
        if not r.ok: return {"tag": tag_name, "release_id": "", "release_url": "", "asset_url": ""}
        rel_data = r.json()
        release_id = str(rel_data.get("id", ""))
        release_url = str(rel_data.get("html_url", ""))
        upload_url = str(rel_data.get("upload_url", "")).split("{")[0]

        with open(mp4_path, "rb") as f:
            up_res = requests.post(
                f"{upload_url}?name={requests.utils.quote(file_name)}",
                headers={"Authorization": f"Bearer {GITHUB_TOKEN}", "Content-Type": "video/mp4"},
                data=f, timeout=300
            )
        asset_url = up_res.json().get("browser_download_url", "") if up_res.ok else ""
        return {"tag": tag_name, "release_id": release_id, "release_url": release_url, "asset_url": asset_url}
    except Exception as exc:
        print(f"GitHub Upload Exception: {exc}")
        return {"tag": tag_name, "release_id": "", "release_url": "", "asset_url": ""}

def sync_both_sheets(spreadsheet, topic_id: str, status: str, video_url: str, release_url: str, release_id: str, tg_msg_id: str = ""):
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    # 1. Update LongVideoQueue
    try:
        ws_q = spreadsheet.worksheet("LongVideoQueue")
        rows_q = ws_q.get_all_values()
        for idx, r in enumerate(rows_q[1:], start=2):
            if r and str(r[0]).strip().upper() == topic_id.upper():
                ws_q.update_cell(idx, 5, status)
                if video_url: ws_q.update_cell(idx, 6, video_url)
                if release_url: ws_q.update_cell(idx, 7, release_url)
                if tg_msg_id: ws_q.update_cell(idx, 8, tg_msg_id)
                ws_q.update_cell(idx, 10, now_str)
                break
    except Exception as e: print(f"Queue update error: {e}")

    # 2. Update Video Production
    try:
        ws_p = spreadsheet.worksheet("Video Production")
        rows_p = ws_p.get_all_values()
        for idx, r in enumerate(rows_p[1:], start=2):
            if r and str(r[0]).strip().upper() == topic_id.upper():
                ws_p.update_cell(idx, 3, status)
                if video_url: ws_p.update_cell(idx, 4, video_url)
                if release_id: ws_p.update_cell(idx, 10, release_id)
                if video_url: ws_p.update_cell(idx, 11, video_url)
                ws_p.update_cell(idx, 9, now_str)
                break
    except Exception as e: print(f"Production update error: {e}")

def generate_subtitles_ass(kinetic_segments: List[Dict], out_ass: str):
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Noto Sans Bengali,44,&H00FFFFFF,&H00000000,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,3,2,2,100,100,120,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    def format_time(s):
        hrs = int(s // 3600)
        mins = int((s % 3600) // 60)
        secs = int(s % 60)
        cs = int(round((s - int(s)) * 100))
        return f"{hrs:01d}:{mins:02d}:{secs:02d}.{cs:02d}"

    lines = []
    for seg in kinetic_segments:
        start_t = format_time(seg["start"])
        end_t = format_time(seg["end"])
        txt = seg["text"].replace("\n", " ")
        lines.append(f"Dialogue: 0,{start_t},{end_t},Default,,0,0,0,,{txt}")

    with open(out_ass, "w", encoding="utf-8") as f:
        f.write(header + "\n".join(lines))

async def _tts_communicate(text: str, out_wav: str):
    comm = edge_tts.Communicate(text=text, voice=VOICE_NAME)
    await comm.save(out_wav)

def render_long_video(topic_id: str, title: str, script: str, work_dir: str) -> Tuple[str, float]:
    audio_wav = os.path.join(work_dir, "voice.wav")
    asyncio.run(_tts_communicate(script, audio_wav))
    
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", audio_wav], capture_output=True, text=True, check=True)
    duration = float(probe.stdout.strip())
    
    # Kinetic segments simulation
    words = script.split()
    segments = []
    chunk_size = 6
    w_dur = duration / max(1, len(words))
    for i in range(0, len(words), chunk_size):
        chunk = " ".join(words[i:i+chunk_size])
        st = i * w_dur
        en = min(duration, (i + chunk_size) * w_dur)
        segments.append({"text": chunk, "start": st, "end": en})

    ass_path = os.path.join(work_dir, "subs.ass")
    generate_subtitles_ass(segments, ass_path)

    bg_img = os.path.join(work_dir, "bg.jpg")
    img = Image.new("RGB", (1920, 1080), (15, 23, 42))
    draw = ImageDraw.Draw(img)
    font = find_font(BENGALI_FONT_PATHS, 60)
    draw.text((100, 100), title, font=font, fill=(255, 255, 255))
    img.save(bg_img)

    out_mp4 = os.path.join(OUTPUT_DIR, f"long_video_{topic_id}.mp4")
    
    # Fast FFmpeg single pass with ASS subtitles
    cmd = [
        "ffmpeg", "-y", "-loop", "1", "-i", bg_img, "-i", audio_wav,
        "-t", str(duration),
        "-vf", f"ass={ass_path}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        out_mp4
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return out_mp4, duration

def process_queue():
    ss = get_google_sheet()
    ws_q = ss.worksheet("LongVideoQueue")
    rows = ws_q.get_all_values()
    if len(rows) < 2: return

    for idx, row in enumerate(rows[1:], start=2):
        t_id = str(row[0]).strip()
        status = str(row[4]).strip().upper()
        if status in ("PENDING", "REGEN", "QUEUED"):
            title = str(row[1]).strip()
            script = str(row[2]).strip()
            work_dir = os.path.join(WORK_DIR_ROOT, f"topic_{t_id}")
            os.makedirs(work_dir, exist_ok=True)
            
            sync_both_sheets(ss, t_id, "PROCESSING", "", "", "")
            mp4_path, dur = render_long_video(t_id, title, script, work_dir)
            rel_info = upload_release_asset(mp4_path, "", t_id)
            
            sync_both_sheets(ss, t_id, "PENDING_APPROVAL", rel_info.get("asset_url", ""), rel_info.get("release_url", ""), rel_info.get("release_id", ""))
            break

if __name__ == "__main__":
    process_queue()
