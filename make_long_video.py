import os
import re
import gc
import json
import math
import time
import asyncio
import random
import tempfile
import subprocess
from typing import List, Dict, Optional, Tuple

import requests
import gspread
from google.oauth2.service_account import Credentials
import edge_tts
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from playwright.sync_api import sync_playwright

# ==============================================================================
# BRAND & PIPELINE CONFIGURATION
# ==============================================================================
BRAND_NAME = "HomeBDinfo"

VOICE_NAME = os.environ.get("VOICE_NAME", "bn-BD-NabanitaNeural").strip() or "bn-BD-NabanitaNeural"
GITHUB_REPO = os.environ.get("GITHUB_REPOSITORY", "mainfouser/homebdinfo-long-video-pipeline").strip()
SHEET_NAME = os.environ.get("SHEET_NAME", "LongVideoQueue").strip() or "LongVideoQueue"

BGM_FILE = "bgm.mp3"
OUTRO_BGM_FILE = "outro_bgm.mp3"
LOGO_FILE = "logo.png"

# Exact requested audio mix levels
BGM_VOLUME = 0.17
OUTRO_VOLUME = 0.27

VIDEO_WIDTH = 1920
VIDEO_HEIGHT = 1080
FPS = 30
OUTRO_DURATION = 5.0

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
            if f.endswith((".ttf", ".otf")) and ("Noto" in f or "Sans" in f):
                try:
                    return ImageFont.truetype(os.path.join(root, f), size)
                except Exception:
                    pass
    return ImageFont.load_default()


# ==============================================================================
# BRAND LOGO GENERATOR (CLEAN, MODERN BADGE WHEN logo.png IS NOT IN ROOT)
# ==============================================================================
def ensure_brand_logo(logo_path: str = LOGO_FILE, size: int = 256) -> str:
    """Generates a polished circular/rounded brand emblem for HomeBDinfo if absent."""
    if os.path.exists(logo_path) and os.path.getsize(logo_path) > 0:
        return logo_path

    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Outer soft glow / ring
    pad = 12
    draw.ellipse([pad, pad, size - pad, size - pad], fill=(12, 74, 110, 255), outline=(56, 189, 248, 255), width=6)

    # Inner accent arc / badge
    inner_pad = 28
    draw.ellipse([inner_pad, inner_pad, size - inner_pad, size - inner_pad], fill=(15, 23, 42, 255))

    # Top accent bar (Bangladesh-inspired emerald & sky highlight)
    bar_w = int(size * 0.44)
    bar_h = 8
    bar_x = (size - bar_w) // 2
    bar_y = int(size * 0.28)
    draw.rounded_rectangle([bar_x, bar_y, bar_x + bar_w, bar_y + bar_h], radius=4, fill=(16, 185, 129, 255))

    # Monogram "HB"
    mono_font = find_font(LATIN_FONT_PATHS, int(size * 0.24))
    mono_text = "HB"
    bbox = draw.textbbox((0, 0), mono_text, font=mono_font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    tx = (size - tw) // 2
    ty = int(size * 0.34)
    draw.text((tx + 2, ty + 2), mono_text, font=mono_font, fill=(0, 0, 0, 160))
    draw.text((tx, ty), mono_text, font=mono_font, fill=(248, 250, 252, 255))

    # Brand label "HomeBDinfo"
    sub_font = find_font(LATIN_FONT_PATHS, max(14, int(size * 0.11)))
    sub_bbox = draw.textbbox((0, 0), BRAND_NAME, font=sub_font)
    stw, sth = sub_bbox[2] - sub_bbox[0], sub_bbox[3] - sub_bbox[1]
    stx = (size - stw) // 2
    sty = int(size * 0.64)
    draw.text((stx, sty), BRAND_NAME, font=sub_font, fill=(125, 211, 252, 255))

    img.save(logo_path, "PNG")
    return logo_path


# ==============================================================================
# GOOGLE SHEETS & VOICEOVER HELPERS
# ==============================================================================
def get_google_sheet():
    creds_json = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
    spreadsheet_id = os.environ.get("SPREADSHEET_ID", "").strip()
    if not creds_json or not spreadsheet_id:
        raise RuntimeError("GOOGLE_SERVICE_ACCOUNT_JSON বা SPREADSHEET_ID সেট করা নেই।")

    creds_dict = json.loads(creds_json)
    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive",
    ]
    creds = Credentials.from_service_account_info(creds_dict, scopes=scopes)
    client = gspread.authorize(creds)
    return client.open_by_key(spreadsheet_id).worksheet(SHEET_NAME)


def clean_voiceover_script(text: str) -> str:
    text = str(text or "").strip()
    text = re.sub(r"https?://(?:www\.)?homebdinfo\.com\S*", BRAND_NAME, text, flags=re.IGNORECASE)
    text = re.sub(r"(?:www\.)?homebdinfo\.com", BRAND_NAME, text, flags=re.IGNORECASE)
    text = re.sub(r"\s*[—–-]\s*", ", ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


async def _synthesize_tts(text: str, out_path: str, voice_name: str = VOICE_NAME, rate: str = "+2%", pitch: str = "+0Hz"):
    comm = edge_tts.Communicate(text=text, voice=voice_name, rate=rate, pitch=pitch)
    await comm.save(out_path)


def generate_voiceover(script: str, out_mp3: str, voice_name: str = VOICE_NAME) -> str:
    cleaned = clean_voiceover_script(script)
    asyncio.run(_synthesize_tts(cleaned, out_mp3, voice_name=voice_name))
    return out_mp3


def get_media_duration(path: str) -> float:
    cmd = [
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", path
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return max(0.5, float(res.stdout.strip()))


# ==============================================================================
# SCENE-ADAPTIVE BACKGROUND & OUTRO MUSIC SYNTHESIS (NO ROOT FILE REQUIRED)
# ==============================================================================
SCENE_MOODS = {
    "intro": {"base_freq": 130.81, "fifth_freq": 196.00, "pad_freq": 261.63, "lfo": 0.14},      # C3 / G3 / C4 warm welcoming
    "explainer": {"base_freq": 146.83, "fifth_freq": 220.00, "pad_freq": 293.66, "lfo": 0.18},  # D3 / A3 / D4 clear informative
    "alert": {"base_freq": 110.00, "fifth_freq": 164.81, "pad_freq": 220.00, "lfo": 0.24},      # A2 / E3 / A3 focused serious
    "steps": {"base_freq": 164.81, "fifth_freq": 246.94, "pad_freq": 329.63, "lfo": 0.20},      # E3 / B3 / E4 forward momentum
    "outro": {"base_freq": 130.81, "fifth_freq": 196.00, "pad_freq": 329.63, "lfo": 0.12},      # C3 / G3 / E4 uplifting resolution
}


def detect_scene_mood(scene_text: str, idx: int, total: int) -> str:
    if idx == 0:
        return "intro"
    if idx == total - 1:
        return "outro"
    txt = (scene_text or "").lower()
    if any(k in txt for k in ["সতর্ক", "ঝুঁকি", "জরিমানা", "ভুল", "নিষিদ্ধ", "আইন", "alert", "warning"]):
        return "alert"
    if any(k in txt for k in ["ধাপ", "নিয়ম", "নিয়ম", "আবেদন", "কীভাবে", "কিভাবে", "step", "guide"]):
        return "steps"
    return "explainer"


def _render_mood_segment_wav(mood_key: str, duration: float, out_wav: str):
    mood = SCENE_MOODS.get(mood_key, SCENE_MOODS["explainer"])
    dur = max(1.0, float(duration))
    f1 = mood["base_freq"]
    f2 = mood["fifth_freq"]
    f3 = mood["pad_freq"]
    lfo_rate = mood["lfo"]

    # Rich layered ambient synth via FFmpeg (no external audio file required)
    expr = (
        f"0.38*sin(2*PI*{f1}*t)*(0.75+0.25*sin(2*PI*{lfo_rate}*t))+"
        f"0.24*sin(2*PI*{f2}*t+0.6)*(0.7+0.3*sin(2*PI*{lfo_rate*0.8}*t))+"
        f"0.16*triangle(2*PI*{f3}*t+1.2)*exp(-0.04*mod(t,4))"
    )
    fade_out_start = max(0.0, dur - 0.6)
    cmd = [
        "ffmpeg", "-y",
        "-f", "lavfi", "-t", f"{dur:.3f}",
        "-i", f"aevalsrc='{expr}':s=44100:c=stereo",
        "-af", f"lowpass=f=1400,afade=t=in:st=0:d=0.4,afade=t=out:st={fade_out_start:.3f}:d=0.6",
        "-c:a", "pcm_s16le", out_wav
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def build_scene_adaptive_bgm(
    scenes: List[Dict],
    total_duration: float,
    out_bgm_path: str,
    work_dir: str,
    root_bgm_file: str = BGM_FILE,
) -> str:
    """
    Uses root BGM_FILE if present; otherwise generates a seamless scene-matched
    background music track across the entire video duration.
    """
    if os.path.exists(root_bgm_file) and os.path.getsize(root_bgm_file) > 0:
        cmd = [
            "ffmpeg", "-y",
            "-stream_loop", "-1", "-i", root_bgm_file,
            "-t", f"{max(1.0, total_duration):.3f}",
            "-af", "aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo",
            "-c:a", "pcm_s16le", out_bgm_path
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return out_bgm_path

    segments = []
    if scenes:
        total_s = len(scenes)
        for idx, sc in enumerate(scenes):
            seg_dur = max(1.0, float(sc.get("duration", total_duration / total_s)))
            mood = detect_scene_mood(sc.get("narration", "") + " " + sc.get("title", ""), idx, total_s)
            seg_wav = os.path.join(work_dir, f"bgm_scene_{idx:03d}_{mood}.wav")
            _render_mood_segment_wav(mood, seg_dur, seg_wav)
            segments.append(seg_wav)
    else:
        seg_wav = os.path.join(work_dir, "bgm_scene_000_explainer.wav")
        _render_mood_segment_wav("explainer", total_duration, seg_wav)
        segments.append(seg_wav)

    list_txt = os.path.join(work_dir, "bgm_concat.txt")
    with open(list_txt, "w", encoding="utf-8") as f:
        for s in segments:
            f.write(f"file '{s}'\n")

    cmd = [
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0", "-i", list_txt,
        "-t", f"{max(1.0, total_duration):.3f}",
        "-af", "aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo",
        "-c:a", "pcm_s16le", out_bgm_path
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return out_bgm_path


def build_outro_music(duration: float, out_path: str, work_dir: str, root_bgm_file: str = BGM_FILE) -> str:
    """Builds outro music track (uses OUTRO_BGM_FILE or BGM_FILE if present, else generates outro chord)."""
    if os.path.exists(OUTRO_BGM_FILE) and os.path.getsize(OUTRO_BGM_FILE) > 0:
        src = OUTRO_BGM_FILE
    elif os.path.exists(root_bgm_file) and os.path.getsize(root_bgm_file) > 0:
        src = root_bgm_file
    else:
        src = os.path.join(work_dir, "outro_synth_src.wav")
        _render_mood_segment_wav("outro", duration, src)

    fade_out_start = max(0.0, duration - 1.2)
    cmd = [
        "ffmpeg", "-y",
        "-stream_loop", "-1", "-i", src,
        "-t", f"{max(1.0, duration):.3f}",
        "-af", f"aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,afade=t=in:st=0:d=0.4,afade=t=out:st={fade_out_start:.3f}:d=1.2",
        "-c:a", "pcm_s16le", out_path
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return out_path


def mix_final_audio(
    voice_path: str,
    main_duration: float,
    outro_duration: float,
    scenes: List[Dict],
    out_audio_path: str,
    work_dir: str,
) -> str:
    """
    Mixes voiceover + full-length scene-adaptive BGM at BGM_VOLUME (0.17)
    and outro music at OUTRO_VOLUME (0.27).
    """
    total_duration = main_duration + outro_duration
    bgm_full_wav = os.path.join(work_dir, "bgm_full.wav")
    outro_wav = os.path.join(work_dir, "outro_music.wav")

    build_scene_adaptive_bgm(scenes, total_duration, bgm_full_wav, work_dir)
    build_outro_music(outro_duration, outro_wav, work_dir)

    # Delay outro track to start right at main_duration
    outro_delay_ms = int(round(main_duration * 1000))

    filter_complex = (
        f"[0:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo[voice];"
        f"[1:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,volume={BGM_VOLUME}[bgm];"
        f"[2:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,volume={OUTRO_VOLUME},adelay={outro_delay_ms}|{outro_delay_ms}[outro];"
        f"[voice][bgm][outro]amix=inputs=3:duration=longest:weights=1.0 1.0 1.0:normalize=0,alimiter=limit=0.95[mixout]"
    )

    cmd = [
        "ffmpeg", "-y",
        "-i", voice_path,
        "-i", bgm_full_wav,
        "-i", outro_wav,
        "-filter_complex", filter_complex,
        "-map", "[mixout]",
        "-t", f"{total_duration:.3f}",
        "-c:a", "aac", "-b:a", "192k", out_audio_path
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return out_audio_path


# ==============================================================================
# SCENE FRAME & OUTRO RENDERING WITH BRAND LOGO
# ==============================================================================
def render_scene_image(
    title: str,
    caption: str,
    scene_index: int,
    total_scenes: int,
    out_path: str,
    logo_path: str,
):
    img = Image.new("RGB", (VIDEO_WIDTH, VIDEO_HEIGHT), (15, 23, 42))
    draw = ImageDraw.Draw(img)

    # Subtle vertical gradient
    for y in range(VIDEO_HEIGHT):
        ratio = y / VIDEO_HEIGHT
        r = int(15 + ratio * 12)
        g = int(23 + ratio * 30)
        b = int(42 + ratio * 50)
        draw.line([(0, y), (VIDEO_WIDTH, y)], fill=(r, g, b))

    # Top brand header pill + logo
    if os.path.exists(logo_path):
        logo = Image.open(logo_path).convert("RGBA").resize((76, 76), Image.Resampling.LANCZOS)
        img.paste(logo, (64, 48), logo)

    brand_font = find_font(LATIN_FONT_PATHS, 34)
    draw.text((156, 66), BRAND_NAME, font=brand_font, fill=(125, 211, 252))

    # Scene progress indicator
    prog_text = f"Scene {scene_index + 1}/{total_scenes}"
    prog_font = find_font(LATIN_FONT_PATHS, 26)
    pbbox = draw.textbbox((0, 0), prog_text, font=prog_font)
    draw.text((VIDEO_WIDTH - 64 - (pbbox[2] - pbbox[0]), 72), prog_text, font=prog_font, fill=(148, 163, 184))

    # Title & caption
    title_font = find_font(BENGALI_FONT_PATHS, 62)
    cap_font = find_font(BENGALI_FONT_PATHS, 42)

    draw.text((80, 240), str(title)[:90], font=title_font, fill=(248, 250, 252))
    draw.rounded_rectangle([80, 340, VIDEO_WIDTH - 80, 860], radius=24, fill=(30, 41, 59), outline=(56, 189, 248), width=2)
    draw.text((120, 390), str(caption)[:320], font=cap_font, fill=(226, 232, 240))

    img.save(out_path, "PNG")


def render_outro_image(out_path: str, logo_path: str):
    img = Image.new("RGB", (VIDEO_WIDTH, VIDEO_HEIGHT), (12, 74, 110))
    draw = ImageDraw.Draw(img)

    if os.path.exists(logo_path):
        logo = Image.open(logo_path).convert("RGBA").resize((180, 180), Image.Resampling.LANCZOS)
        img.paste(logo, ((VIDEO_WIDTH - 180) // 2, 240), logo)

    title_font = find_font(LATIN_FONT_PATHS, 68)
    bbox = draw.textbbox((0, 0), BRAND_NAME, font=title_font)
    tw = bbox[2] - bbox[0]
    draw.text(((VIDEO_WIDTH - tw) // 2, 460), BRAND_NAME, font=title_font, fill=(255, 255, 255))

    sub_font = find_font(BENGALI_FONT_PATHS, 44)
    sub = "আরও দরকারি তথ্য ও গাইড পেতে যুক্ত থাকুন"
    sbbox = draw.textbbox((0, 0), sub, font=sub_font)
    stw = sbbox[2] - sbbox[0]
    draw.text(((VIDEO_WIDTH - stw) // 2, 565), sub, font=sub_font, fill=(186, 230, 253))

    img.save(out_path, "PNG")


def assemble_video(
    scenes: List[Dict],
    voice_path: str,
    out_video_path: str,
    work_dir: str,
) -> str:
    logo_path = ensure_brand_logo(LOGO_FILE)
    voice_dur = get_media_duration(voice_path)
    total_s = max(1, len(scenes))
    per_scene = voice_dur / total_s

    concat_list = os.path.join(work_dir, "video_concat.txt")
    with open(concat_list, "w", encoding="utf-8") as f:
        for idx, sc in enumerate(scenes):
            sc_dur = float(sc.get("duration") or per_scene)
            sc["duration"] = sc_dur
            img_p = os.path.join(work_dir, f"scene_{idx:03d}.png")
            seg_mp4 = os.path.join(work_dir, f"scene_{idx:03d}.mp4")
            render_scene_image(
                title=sc.get("title", BRAND_NAME),
                caption=sc.get("narration", ""),
                scene_index=idx,
                total_scenes=total_s,
                out_path=img_p,
                logo_path=logo_path,
            )
            subprocess.run([
                "ffmpeg", "-y", "-loop", "1", "-i", img_p,
                "-t", f"{sc_dur:.3f}", "-r", str(FPS),
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast",
                seg_mp4
            ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            f.write(f"file '{seg_mp4}'\n")

        outro_img = os.path.join(work_dir, "outro.png")
        outro_mp4 = os.path.join(work_dir, "outro.mp4")
        render_outro_image(outro_img, logo_path)
        subprocess.run([
            "ffmpeg", "-y", "-loop", "1", "-i", outro_img,
            "-t", f"{OUTRO_DURATION:.3f}", "-r", str(FPS),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast",
            outro_mp4
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        f.write(f"file '{outro_mp4}'\n")

    raw_video = os.path.join(work_dir, "video_silent.mp4")
    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_list,
        "-c:v", "copy", raw_video
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    mixed_audio = os.path.join(work_dir, "final_audio.m4a")
    mix_final_audio(
        voice_path=voice_path,
        main_duration=voice_dur,
        outro_duration=OUTRO_DURATION,
        scenes=scenes,
        out_audio_path=mixed_audio,
        work_dir=work_dir,
    )

    subprocess.run([
        "ffmpeg", "-y", "-i", raw_video, "-i", mixed_audio,
        "-c:v", "copy", "-c:a", "aac", "-shortest", out_video_path
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    return out_video_path


def run_pipeline():
    ensure_brand_logo(LOGO_FILE)
    sample_scenes = [
        {"title": "সূচনা ও মূল তথ্য", "narration": "আজকের ভিডিওতে আমরা গুরুত্বপূর্ণ নিয়ম ও করণীয় সম্পর্কে বিস্তারিত জানব।"},
        {"title": "ধাপে ধাপে করণীয়", "narration": "সঠিক নিয়ম মেনে আবেদন ও যাচাই সম্পন্ন করলে কাজ সহজ ও নির্ভুল হয়।"},
        {"title": "সতর্কতা ও পরামর্শ", "narration": "ভুয়া মাধ্যম এড়িয়ে অফিসিয়াল তথ্য যাচাই করে সিদ্ধান্ত নেওয়া সবচেয়ে নিরাপদ।"},
    ]
    full_script = " ".join(s["narration"] for s in sample_scenes)

    with tempfile.TemporaryDirectory() as tmpdir:
        voice_mp3 = os.path.join(tmpdir, "voice.mp3")
        generate_voiceover(full_script, voice_mp3, voice_name=VOICE_NAME)
        out_mp4 = os.path.join(tmpdir, "homebdinfo_long_video.mp4")
        assemble_video(sample_scenes, voice_mp3, out_mp4, tmpdir)
        print(f"Generated successfully with {BRAND_NAME}: {out_mp4}")


if __name__ == "__main__":
    run_pipeline()
