#!/usr/bin/env python3
import os
import re
import sys
import json
import time
import math
import random
import hashlib
import shutil
import tempfile
import subprocess
from pathlib import Path
from datetime import datetime, timezone, timedelta

import requests
import gspread
from google.oauth2.service_account import Credentials

# =========================================================
# HOMEBDINFO 16:9 LONG VIDEO ENGINE (make_long_video.py)
# - Brand: HomeBDinfo (HomeBDInfo.com)
# - Env Vars: SPREADSHEET_ID, GOOGLE_SERVICE_ACCOUNT_JSON, GITHUB_TOKEN, GITHUB_REPOSITORY, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
# - Zero-API-cost TTS (edge-tts) + FFmpeg 16:9 rendering + GitHub Release upload + Telegram 4-button review
# =========================================================

VERSION = "2.4.0"
BRAND_NAME = "HomeBDinfo"
DHAKA_TZ = timezone(timedelta(hours=6))

DEFAULT_VOICES = [
    "bn-BD-NabanitaNeural",
    "bn-BD-PradeepNeural",
]

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]


def log_msg(msg: str, level: str = "INFO") -> None:
    ts = datetime.now(DHAKA_TZ).strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] [{level}] {msg}", flush=True)


def get_env_any(*names: str, required: bool = False, default: str = "") -> str:
    for name in names:
        val = os.environ.get(name)
        if val is not None and str(val).strip():
            return str(val).strip()
    if required:
        raise RuntimeError(f"Missing required environment variable. Tried: {', '.join(names)}")
    return default


def get_gspread_client() -> gspread.Client:
    sa_raw = get_env_any("GOOGLE_SERVICE_ACCOUNT_JSON", "GOOGLE_CREDENTIALS", required=True)
    sa_path = Path(sa_raw)
    if sa_path.exists() and sa_path.is_file():
        creds = Credentials.from_service_account_file(str(sa_path), scopes=SCOPES)
    else:
        info = json.loads(sa_raw)
        creds = Credentials.from_service_account_info(info, scopes=SCOPES)
    return gspread.authorize(creds)


def open_spreadsheet(gc: gspread.Client) -> gspread.Spreadsheet:
    sheet_id = get_env_any("SPREADSHEET_ID", "SHEET_ID", "HBI_SPREADSHEET_ID", required=True)
    return gc.open_by_key(sheet_id)


def ensure_worksheet(sh: gspread.Spreadsheet, title: str, headers: list[str]) -> gspread.Worksheet:
    try:
        ws = sh.worksheet(title)
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet(title=title, rows=500, cols=max(len(headers), 12))
        ws.append_row(headers, value_input_option="USER_ENTERED")
        return ws

    existing_header = ws.row_values(1)
    if not existing_header:
        ws.update("A1", [headers], value_input_option="USER_ENTERED")
    elif len(existing_header) < len(headers):
        col_letter = gspread.utils.rowcol_to_a1(1, len(headers)).rstrip("1")
        ws.update(f"A1:{col_letter}1", [headers], value_input_option="USER_ENTERED")
    return ws


def now_dhaka_str() -> str:
    return datetime.now(DHAKA_TZ).strftime("%Y-%m-%d %H:%M:%S")


def sanitize_bangla_tts_text(raw_text: str) -> str:
    text = re.sub(r"```[\s\S]*?```", " ", str(raw_text or ""))
    cleaned_chars = []
    for ch in text:
        code = ord(ch)
        if (0x1F300 <= code <= 0x1FAFF) or (0x2600 <= code <= 0x27BF) or (0xFE00 <= code <= 0xFE0F) or code == 0x200D:
            cleaned_chars.append(" ")
        elif re.match(r"[A-Za-z0-9\s।,\.\-]", ch) or (0x0980 <= code <= 0x09FF):
            cleaned_chars.append(ch)
        else:
            cleaned_chars.append(" ")
    text = "".join(cleaned_chars)
    text = re.sub(r"[:;?!]+", "।", text)
    text = re.sub(r"।+", "।", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def split_script_into_chunks(script_text: str, max_chars: int = 420) -> list[str]:
    clean = sanitize_bangla_tts_text(script_text)
    if not clean:
        return []
    sentences = [s.strip() for s in re.split(r"(?<=।)", clean) if s.strip()]
    chunks: list[str] = []
    current = ""
    for sent in sentences:
        if len(sent) > max_chars:
            words = sent.split(" ")
            part = ""
            for w in words:
                if len(part) + len(w) + 1 <= max_chars:
                    part = f"{part} {w}".strip()
                else:
                    if part:
                        chunks.append(part)
                    part = w
            if part:
                sent = part
            else:
                continue

        if not current:
            current = sent
        elif len(current) + len(sent) + 1 <= max_chars:
            current = f"{current} {sent}"
        else:
            chunks.append(current)
            current = sent

    if current:
        chunks.append(current)
    return chunks


def run_cmd(cmd: list[str], cwd: Path | None = None) -> tuple[int, str, str]:
    proc = subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
    )
    return proc.returncode, proc.stdout, proc.stderr


def synthesize_voiceover_edge_tts(chunks: list[str], voice_name: str, work_dir: Path) -> Path:
    audio_dir = work_dir / "audio_chunks"
    audio_dir.mkdir(parents=True, exist_ok=True)
    voice = voice_name or DEFAULT_VOICES[0]
    segment_files: list[Path] = []

    for idx, chunk in enumerate(chunks):
        seg_path = audio_dir / f"seg_{idx:04d}.mp3"
        rc, out, err = run_cmd([
            sys.executable, "-m", "edge_tts",
            "--voice", voice,
            "--text", chunk,
            "--write-media", str(seg_path),
        ])
        if rc != 0 or not seg_path.exists() or seg_path.stat().st_size < 500:
            fallback_voice = DEFAULT_VOICES[1] if voice != DEFAULT_VOICES[1] else DEFAULT_VOICES[0]
            log_msg(f"edge-tts primary voice '{voice}' failed on chunk {idx}, trying '{fallback_voice}': {err}", "WARN")
            rc2, out2, err2 = run_cmd([
                sys.executable, "-m", "edge_tts",
                "--voice", fallback_voice,
                "--text", chunk,
                "--write-media", str(seg_path),
            ])
            if rc2 != 0 or not seg_path.exists() or seg_path.stat().st_size < 500:
                raise RuntimeError(f"edge-tts failed for chunk {idx}: {err2 or err}")
        segment_files.append(seg_path)

    list_file = work_dir / "concat_audio.txt"
    with list_file.open("w", encoding="utf-8") as f:
        for p in segment_files:
            f.write(f"file '{p.resolve().as_posix()}'\n")

    merged_wav = work_dir / "voiceover.wav"
    rc, out, err = run_cmd([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0",
        "-i", str(list_file),
        "-ar", "44100", "-ac", "2",
        str(merged_wav),
    ])
    if rc != 0 or not merged_wav.exists():
        raise RuntimeError(f"FFmpeg audio merge failed: {err}")
    return merged_wav


def get_media_duration_seconds(media_path: Path) -> float:
    rc, out, err = run_cmd([
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(media_path),
    ])
    if rc != 0:
        return 60.0
    try:
        val = float(out.strip())
        return max(val, 5.0)
    except ValueError:
        return 60.0


def find_bangla_font() -> str | None:
    candidates = [
        "/usr/share/fonts/truetype/noto/NotoSansBengali-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansBengali-Bold.ttf",
        "/usr/share/fonts/truetype/lohit-bengali/Lohit-Bengali.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansBengali-Regular.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return None


def generate_branded_slide_image(out_path: Path, topic_id: str, title: str, scene_idx: int, total_scenes: int) -> None:
    palettes = [
        ("#0f172a", "#1e3a8a", "#38bdf8"),
        ("#111827", "#065f46", "#34d399"),
        ("#1e1b4b", "#4338ca", "#a5b4fc"),
        ("#18181b", "#92400e", "#fbbf24"),
    ]
    bg_dark, accent_box, highlight = palettes[scene_idx % len(palettes)]

    try:
        from PIL import Image, ImageDraw, ImageFont

        w, h = 1280, 720
        img = Image.new("RGB", (w, h), bg_dark)
        draw = ImageDraw.Draw(img)

        draw.rectangle([0, 0, w, 72], fill=accent_box)
        draw.rectangle([0, h - 64, w, h], fill="#090d16")
        draw.rounded_rectangle([70, 130, w - 70, h - 130], radius=24, fill="#111c33", outline=highlight, width=3)

        font_path = find_bangla_font()
        if font_path:
            brand_font = ImageFont.truetype(font_path, 30)
            title_font = ImageFont.truetype(font_path, 46)
            meta_font = ImageFont.truetype(font_path, 26)
        else:
            brand_font = ImageFont.load_default()
            title_font = ImageFont.load_default()
            meta_font = ImageFont.load_default()

        draw.text((36, 18), f"{BRAND_NAME}  |  {topic_id}", fill="#ffffff", font=brand_font)
        draw.text((w - 260, 20), f"Scene {scene_idx + 1}/{total_scenes}", fill=highlight, font=meta_font)

        words = title.split()
        lines: list[str] = []
        line = ""
        for word in words:
            test_line = f"{line} {word}".strip()
            bbox = draw.textbbox((0, 0), test_line, font=title_font)
            if (bbox[2] - bbox[0]) <= (w - 220):
                line = test_line
            else:
                if line:
                    lines.append(line)
                line = word
        if line:
            lines.append(line)

        y_cursor = 220
        for ln in lines[:4]:
            bbox = draw.textbbox((0, 0), ln, font=title_font)
            text_w = bbox[2] - bbox[0]
            draw.text(((w - text_w) // 2, y_cursor), ln, fill="#f8fafc", font=title_font)
            y_cursor += 68

        draw.text((90, h - 48), f"{BRAND_NAME}.com  •  বাংলাদেশের নির্ভরযোগ্য তথ্য ও গাইড", fill="#cbd5e1", font=meta_font)
        img.save(str(out_path), "PNG")
        return
    except Exception as e:
        log_msg(f"PIL slide generation fallback to FFmpeg solid color: {e}", "WARN")

    rc, _, err = run_cmd([
        "ffmpeg", "-y", "-f", "lavfi",
        "-i", f"color=c={bg_dark.lstrip('#')}:s=1280x720:d=1",
        str(out_path),
    ])
    if rc != 0:
        raise RuntimeError(f"Failed to create fallback slide image: {err}")


def render_16_9_video(topic_id: str, title: str, scene_plan_text: str, audio_wav: Path, work_dir: Path) -> Path:
    duration = get_media_duration_seconds(audio_wav)
    scene_lines = [ln.strip() for ln in str(scene_plan_text or "").splitlines() if ln.strip()]
    num_scenes = max(min(len(scene_lines) if scene_lines else 6, 12), 4)
    sec_per_scene = max(duration / num_scenes, 4.0)

    slides_dir = work_dir / "slides"
    slides_dir.mkdir(parents=True, exist_ok=True)
    concat_txt = work_dir / "slides_concat.txt"

    with concat_txt.open("w", encoding="utf-8") as f:
        for idx in range(num_scenes):
            slide_img = slides_dir / f"slide_{idx:03d}.png"
            scene_label = scene_lines[idx] if idx < len(scene_lines) else title
            generate_branded_slide_image(slide_img, topic_id, f"{title} — {scene_label[:90]}", idx, num_scenes)
            f.write(f"file '{slide_img.resolve().as_posix()}'\n")
            f.write(f"duration {sec_per_scene:.2f}\n")
        last_slide = slides_dir / f"slide_{num_scenes - 1:03d}.png"
        f.write(f"file '{last_slide.resolve().as_posix()}'\n")

    out_mp4 = work_dir / f"{BRAND_NAME}_{topic_id}_16x9.mp4"
    rc, out, err = run_cmd([
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0", "-i", str(concat_txt),
        "-i", str(audio_wav),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-pix_fmt", "yuv420p", "-r", "24",
        "-c:a", "aac", "-b:a", "128k",
        "-shortest",
        str(out_mp4),
    ])
    if rc != 0 or not out_mp4.exists():
        raise RuntimeError(f"FFmpeg 16:9 video render failed: {err}")
    return out_mp4


def upload_video_to_github_release(video_path: Path, topic_id: str, title: str) -> dict:
    token = get_env_any("GITHUB_TOKEN", "GH_TOKEN", required=True)
    repo = get_env_any("GITHUB_REPOSITORY", "GH_REPO", required=True)
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    stamp = datetime.now(DHAKA_TZ).strftime("%Y%m%d-%H%M%S")
    tag_name = f"long-{topic_id}-{stamp}".lower()
    release_payload = {
        "tag_name": tag_name,
        "name": f"{BRAND_NAME} 16:9 Long Video — {topic_id} ({title[:80]})",
        "body": f"Automated 16:9 long video for Topic ID: {topic_id}\nBrand: {BRAND_NAME}",
        "draft": False,
        "prerelease": False,
    }

    r_create = requests.post(
        f"https://api.github.com/repos/{repo}/releases",
        headers=headers,
        json=release_payload,
        timeout=60,
    )
    if r_create.status_code not in (200, 201):
        raise RuntimeError(f"GitHub Release creation failed ({r_create.status_code}): {r_create.text[:500]}")

    rel_data = r_create.json()
    release_id = str(rel_data.get("id", ""))
    upload_url_tpl = str(rel_data.get("upload_url", "")).split("{")[0]
    if not upload_url_tpl:
        raise RuntimeError("Missing upload_url from GitHub Release response")

    asset_name = f"{BRAND_NAME}_{topic_id}_{stamp}.mp4"
    upload_headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "video/mp4",
    }
    with video_path.open("rb") as fp:
        r_upload = requests.post(
            f"{upload_url_tpl}?name={asset_name}",
            headers=upload_headers,
            data=fp,
            timeout=300,
        )
    if r_upload.status_code not in (200, 201):
        raise RuntimeError(f"GitHub Release asset upload failed ({r_upload.status_code}): {r_upload.text[:500]}")

    asset_data = r_upload.json()
    download_url = str(asset_data.get("browser_download_url") or rel_data.get("html_url") or "")
    html_url = str(rel_data.get("html_url") or download_url)

    return {
        "release_id": release_id,
        "tag_name": tag_name,
        "video_url": download_url,
        "release_url": html_url,
    }


def send_telegram_4_button_review(
    topic_id: str,
    title: str,
    word_count: int,
    duration_sec: float,
    video_url: str,
    release_url: str,
    video_path: Path | None = None,
) -> str:
    bot_token = get_env_any("TELEGRAM_BOT_TOKEN", required=False)
    chat_id = get_env_any("TELEGRAM_CHAT_ID", required=False)
    if not bot_token or not chat_id:
        log_msg("Telegram credentials not configured; skipping 4-button review message.", "WARN")
        return ""

    mins = int(duration_sec // 60)
    secs = int(duration_sec % 60)
    caption = (
        f"🎬 <b>{BRAND_NAME} 16:9 Long Video Ready</b>\n\n"
        f"• <b>Topic ID:</b> <code>{topic_id}</code>\n"
        f"• <b>Title:</b> {title}\n"
        f"• <b>Words:</b> {word_count} | <b>Duration:</b> {mins}m {secs}s\n"
        f"• <b>Video URL:</b> {video_url}\n"
        f"• <b>Release:</b> {release_url}"
    )

    reply_markup = {
        "inline_keyboard": [
            [
                {"text": "✅ এখনই পাবলিশ", "callback_data": f"LONG_APPROVE_{topic_id}"},
                {"text": "⏰ সিডিউল পাবলিশ", "callback_data": f"LONG_SCHEDULE_{topic_id}"},
            ],
            [
                {"text": "🔄 রিজেনারেট", "callback_data": f"LONG_REGEN_{topic_id}"},
                {"text": "❌ বাতিল", "callback_data": f"LONG_REJECT_{topic_id}"},
            ],
            [
                {"text": "✏️ Edit Script", "callback_data": f"LONG_EDIT_{topic_id}"},
            ],
        ]
    }

    # Telegram Bot API sendVideo supports up to 50 MB direct upload with built-in inline video player;
    # if larger than 49.5 MB, compress automatically so it stays playable inside Telegram player
    if video_path and video_path.exists() and video_path.is_file():
        file_size_mb = video_path.stat().st_size / (1024 * 1024)
        upload_candidate = video_path
        compressed_path: Path | None = None

        if file_size_mb > 49.5:
            log_msg(f"Video size is {file_size_mb:.2f} MB (> 49.5 MB). Compressing for inline Telegram player...", "WARN")
            target_duration = max(float(duration_sec or 60.0), 10.0)
            # Reserve audio ~64 kbps and aim for ~44 MB total size
            target_total_bitrate_kbps = max(int((44.0 * 8 * 1024) / target_duration), 180)
            audio_bitrate_kbps = 64
            video_bitrate_kbps = max(target_total_bitrate_kbps - audio_bitrate_kbps, 120)
            compressed_path = video_path.parent / f"tg_preview_{video_path.name}"
            rc, _, err = run_cmd([
                "ffmpeg", "-y",
                "-i", str(video_path),
                "-vf", "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2",
                "-c:v", "libx264", "-preset", "fast",
                "-b:v", f"{video_bitrate_kbps}k",
                "-maxrate", f"{int(video_bitrate_kbps * 1.2)}k",
                "-bufsize", f"{int(video_bitrate_kbps * 2)}k",
                "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", f"{audio_bitrate_kbps}k",
                "-movflags", "+faststart",
                str(compressed_path),
            ])
            if rc == 0 and compressed_path.exists():
                comp_mb = compressed_path.stat().st_size / (1024 * 1024)
                log_msg(f"Compressed Telegram preview size: {comp_mb:.2f} MB")
                if comp_mb <= 49.5:
                    upload_candidate = compressed_path
                else:
                    log_msg(f"Compressed preview still {comp_mb:.2f} MB (> 49.5 MB); trying sendVideo anyway.", "WARN")
                    upload_candidate = compressed_path
            else:
                log_msg(f"Compression failed ({err[:200]}). Trying direct sendVideo.", "WARN")

        if upload_candidate.exists():
            log_msg(f"Sending playable video ({file_size_mb:.2f} MB) via Telegram sendVideo...")
            with upload_candidate.open("rb") as vf:
                v_resp = requests.post(
                    f"https://api.telegram.org/bot{bot_token}/sendVideo",
                    data={
                        "chat_id": chat_id,
                        "caption": caption[:1024],
                        "parse_mode": "HTML",
                        "width": "1280",
                        "height": "720",
                        "duration": str(int(duration_sec)),
                        "supports_streaming": "true",
                        "reply_markup": json.dumps(reply_markup),
                    },
                    files={"video": (upload_candidate.name, vf, "video/mp4")},
                    timeout=300,
                )
            if v_resp.status_code == 200:
                v_data = v_resp.json()
                if v_data.get("ok") and v_data.get("result"):
                    msg_id = str(v_data["result"].get("message_id", ""))
                    # If caption was truncated over 1024 chars, send full details in a clean follow-up reply
                    if len(caption) > 1024:
                        requests.post(
                            f"https://api.telegram.org/bot{bot_token}/sendMessage",
                            json={
                                "chat_id": chat_id,
                                "text": caption[:4000],
                                "parse_mode": "HTML",
                                "disable_web_page_preview": True,
                                "reply_to_message_id": int(msg_id) if msg_id.isdigit() else None,
                            },
                            timeout=30,
                        )
                    return msg_id
            log_msg(f"Telegram sendVideo returned {v_resp.status_code}: {v_resp.text[:300]}; falling back to sendMessage.", "WARN")
        else:
            log_msg(f"Video file missing for {topic_id}; sending link message.", "WARN")

    # Fallback: send detailed message with link preview enabled so Telegram shows playable preview when supported
    resp = requests.post(
        f"https://api.telegram.org/bot{bot_token}/sendMessage",
        json={
            "chat_id": chat_id,
            "text": caption[:4000],
            "parse_mode": "HTML",
            "disable_web_page_preview": False,
            "reply_markup": reply_markup,
        },
        timeout=30,
    )
    if resp.status_code == 200:
        data = resp.json()
        if data.get("ok") and data.get("result"):
            return str(data["result"].get("message_id", ""))
    log_msg(f"Telegram sendMessage returned {resp.status_code}: {resp.text[:300]}", "WARN")
    return ""


def upsert_row_by_topic_id(ws: gspread.Worksheet, topic_id: str, row_values: list) -> None:
    col_a = ws.col_values(1)
    target_upper = topic_id.strip().upper()
    for idx in range(1, len(col_a)):
        if str(col_a[idx] or "").strip().upper() == target_upper:
            row_num = idx + 1
            end_col = gspread.utils.rowcol_to_a1(row_num, len(row_values))
            ws.update(f"A{row_num}:{end_col}", [row_values], value_input_option="USER_ENTERED")
            return
    ws.append_row(row_values, value_input_option="USER_ENTERED")


def process_single_job(
    sh: gspread.Spreadsheet,
    topic_id: str,
    title: str,
    script_text: str,
    scene_plan_text: str,
    voice_name: str,
) -> None:
    log_msg(f"Starting 16:9 pipeline for {topic_id} — {title} (Brand: {BRAND_NAME})")

    prod_headers = [
        "Topic ID", "Video Title", "Production Status", "Video Link", "Duration",
        "QC Status", "Approval Status", "Notes", "Updated Date", "Release ID",
        "Video URL", "Cleanup Status"
    ]
    queue_headers = [
        "Topic ID", "Title", "Script", "Image URLs", "Status",
        "Video URL", "Release URL", "Telegram Msg ID", "Scheduled Time", "Updated At"
    ]

    ws_prod = ensure_worksheet(sh, "Video Production", prod_headers)
    ws_queue = ensure_worksheet(sh, "LongVideoQueue", queue_headers)

    upsert_row_by_topic_id(ws_prod, topic_id, [
        topic_id, title, "RENDERING_16_9", "", "",
        "Rendering", "Pending", f"{BRAND_NAME} pipeline rendering in progress",
        now_dhaka_str(), "", "", "PENDING"
    ])
    upsert_row_by_topic_id(ws_queue, topic_id, [
        topic_id, title, script_text, "", "RENDERING",
        "", "", "", "", now_dhaka_str()
    ])

    chunks = split_script_into_chunks(script_text)
    if not chunks:
        raise RuntimeError(f"Empty voiceover script for Topic ID: {topic_id}")

    work_dir = Path(tempfile.mkdtemp(prefix=f"hbi_long_{topic_id}_"))
    try:
        audio_wav = synthesize_voiceover_edge_tts(chunks, voice_name, work_dir)
        duration_sec = get_media_duration_seconds(audio_wav)
        mp4_path = render_16_9_video(topic_id, title, scene_plan_text, audio_wav, work_dir)
        gh_res = upload_video_to_github_release(mp4_path, topic_id, title)

        mins = int(duration_sec // 60)
        secs = int(duration_sec % 60)
        dur_str = f"{mins}m {secs}s"
        word_count = len(sanitize_bangla_tts_text(script_text).split())

        tg_msg_id = send_telegram_4_button_review(
            topic_id=topic_id,
            title=title,
            word_count=word_count,
            duration_sec=duration_sec,
            video_url=gh_res["video_url"],
            release_url=gh_res["release_url"],
            video_path=mp4_path,
        )

        upsert_row_by_topic_id(ws_prod, topic_id, [
            topic_id,
            title,
            "READY_FOR_REVIEW",
            gh_res["video_url"],
            dur_str,
            "PASSED",
            "Pending Telegram Review",
            f"Uploaded to GitHub Release ({gh_res['tag_name']}); {BRAND_NAME} 16:9 pipeline",
            now_dhaka_str(),
            gh_res["release_id"],
            gh_res["video_url"],
            "ACTIVE",
        ])

        upsert_row_by_topic_id(ws_queue, topic_id, [
            topic_id,
            title,
            script_text,
            "",
            "READY_FOR_REVIEW",
            gh_res["video_url"],
            gh_res["release_url"],
            tg_msg_id,
            "",
            now_dhaka_str(),
        ])

        log_msg(f"Completed 16:9 pipeline for {topic_id}: {gh_res['video_url']}")
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


def main() -> int:
    topic_filter = get_env_any("TOPIC_ID", required=False).upper()
    voice_name = get_env_any("VOICE_NAME", required=False) or DEFAULT_VOICES[0]
    max_videos = max(int(get_env_any("MAX_VIDEOS", required=False) or "1"), 1)

    gc = get_gspread_client()
    sh = open_spreadsheet(gc)

    ws_scripts = sh.worksheet("Video Script")
    script_records = ws_scripts.get_all_records()

    ws_prod = ensure_worksheet(sh, "Video Production", [
        "Topic ID", "Video Title", "Production Status", "Video Link", "Duration",
        "QC Status", "Approval Status", "Notes", "Updated Date", "Release ID",
        "Video URL", "Cleanup Status"
    ])
    prod_records = ws_prod.get_all_records()
    prod_by_tid = {str(r.get("Topic ID", "")).strip().upper(): r for r in prod_records if r.get("Topic ID")}

    candidates = []
    for rec in script_records:
        tid = str(rec.get("Topic ID", "")).strip()
        if not tid:
            continue
        tid_upper = tid.upper()
        if topic_filter and tid_upper != topic_filter:
            continue

        existing_prod = prod_by_tid.get(tid_upper, {})
        prod_status = str(existing_prod.get("Production Status", "")).strip().upper()
        approval_status = str(existing_prod.get("Approval Status", "")).strip().upper()

        if approval_status == "REJECTED" or prod_status == "REJECTED":
            continue

        if topic_filter:
            candidates.append(rec)
            break

        if prod_status in ("", "QUEUED FOR GITHUB ACTIONS", "REGENERATE_REQUESTED"):
            candidates.append(rec)
            if len(candidates) >= max_videos:
                break

    if not candidates:
        log_msg("No pending Video Script rows found to render.")
        return 0

    for rec in candidates:
        tid = str(rec.get("Topic ID", "")).strip()
        title = str(rec.get("Video Title", tid)).strip() or tid
        script_text = str(rec.get("Voiceover Script", "")).strip()
        scene_plan_text = str(rec.get("Scene Plan", "")).strip()

        try:
            process_single_job(sh, tid, title, script_text, scene_plan_text, voice_name)
        except Exception as exc:
            log_msg(f"Error processing {tid}: {exc}", "ERROR")
            upsert_row_by_topic_id(ws_prod, tid, [
                tid, title, "FAILED", "", "",
                "FAILED", "Error", str(exc)[:500],
                now_dhaka_str(), "", "", "PENDING_CLEANUP"
            ])
            raise

    return 0


if __name__ == "__main__":
    sys.exit(main())
