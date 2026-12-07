import os
import re
import json
import time
import requests
import gspread
from datetime import datetime, timezone
from google.oauth2.service_account import Credentials as ServiceCredentials
from google.oauth2.credentials import Credentials as UserCredentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

SPREADSHEET_ID = os.environ.get("SPREADSHEET_ID", "").strip()
GOOGLE_SERVICE_ACCOUNT_JSON = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
YOUTUBE_OAUTH_TOKEN = os.environ.get("YOUTUBE_OAUTH_TOKEN", "").strip()
FB_PAGE_ID = os.environ.get("FB_PAGE_ID", "").strip()
FB_PAGE_ACCESS_TOKEN = os.environ.get("FB_PAGE_ACCESS_TOKEN", "").strip()
FB_APP_ID = os.environ.get("FB_APP_ID", "").strip()
FB_APP_SECRET = os.environ.get("FB_APP_SECRET", "").strip()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
GITHUB_TOKEN = (os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or "").strip()
GITHUB_REPO = (os.environ.get("GITHUB_REPOSITORY") or os.environ.get("GH_REPO") or "").strip()
TARGET_TOPIC_ID = os.environ.get("TOPIC_ID", "").strip()

BRAND_NAME_EN = "HomeBDinfo"


def get_spreadsheet():
    if not GOOGLE_SERVICE_ACCOUNT_JSON or not SPREADSHEET_ID:
        raise ValueError("GOOGLE_SERVICE_ACCOUNT_JSON বা SPREADSHEET_ID পাওয়া যায়নি।")
    creds_dict = json.loads(GOOGLE_SERVICE_ACCOUNT_JSON)
    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive",
    ]
    creds = ServiceCredentials.from_service_account_info(creds_dict, scopes=scopes)
    client = gspread.authorize(creds)
    return client.open_by_key(SPREADSHEET_ID)


def get_header_map(ws):
    headers = ws.row_values(1)
    return {h.strip(): idx + 1 for idx, h in enumerate(headers)}


def get_col_val(row, hmap, col_name, default=""):
    idx = hmap.get(col_name, 0) - 1
    return str(row[idx]).strip() if 0 <= idx < len(row) else default


def update_cells(ws, row_num, hmap, updates):
    cells = []
    for col_name, val in updates.items():
        if col_name in hmap:
            cells.append(gspread.Cell(row=row_num, col=hmap[col_name], value=str(val)))
    if cells:
        ws.update_cells(cells)


def send_telegram_notice(text):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    for attempt in range(3):
        try:
            r = requests.post(
                url,
                data={"chat_id": TELEGRAM_CHAT_ID, "text": text[:3950], "parse_mode": "HTML"},
                timeout=25,
            )
            if r.status_code == 200:
                return
        except Exception as exc:
            print(f"Telegram notice সতর্কতা ({attempt + 1}/3): {exc}")
            time.sleep(2)


def check_fb_token_expiry():
    if not all([FB_PAGE_ACCESS_TOKEN, FB_APP_ID, FB_APP_SECRET]):
        return
    app_access_token = f"{FB_APP_ID}|{FB_APP_SECRET}"
    url = "https://graph.facebook.com/v21.0/debug_token"
    try:
        res = requests.get(
            url,
            params={
                "input_token": FB_PAGE_ACCESS_TOKEN,
                "access_token": app_access_token,
            },
            timeout=15,
        )
        if res.status_code == 200:
            data = res.json().get("data", {})
            data_expires_at = data.get("data_access_expires_at", 0)
            if data_expires_at > 0:
                days_left = (data_expires_at - int(time.time())) // 86400
                print(f"Facebook Data Access মেয়াদ বাকি আছে: {days_left} দিন")
                if days_left <= 7:
                    send_telegram_notice(
                        f"⚠️ <b>Facebook Token সতর্কতা ({BRAND_NAME_EN})!</b>\n\n"
                        f"Facebook Data Access-এর মেয়াদ আর মাত্র <b>{days_left} দিন</b> বাকি আছে।\n"
                        f"বট সচল রাখতে অ্যাক্সেস রিনিউ (Renew) করুন।",
                    )
    except Exception as exc:
        print(f"Facebook Token মেয়াদ চেক সতর্কতা: {exc}")


def generate_long_video_seo(title, voiceover_text, yt_desc_sheet, fb_cap_sheet, hashtags_sheet):
    default_meta = {
        "yt_title": re.sub(r"[<>]", "", title).strip()[:98] or f"{BRAND_NAME_EN} Bangla Guide",
        "yt_description": (
            f"{yt_desc_sheet}\n\n" if yt_desc_sheet else f"{title}\n\n"
        ) + (f"{hashtags_sheet}" if hashtags_sheet else f"#{BRAND_NAME_EN} #BanglaGuide #Bangladesh"),
        "yt_tags": [BRAND_NAME_EN, "Bangla Guide", "Bangladesh", "Tutorial", "Information"],
        "fb_caption": fb_cap_sheet or f"{title}\n\nবিস্তারিত তথ্য ও গাইড দেখুন। {hashtags_sheet or f'#{BRAND_NAME_EN} #Bangladesh'}",
    }
    if not GEMINI_API_KEY:
        return default_meta

    prompt = (
        f"তুমি {BRAND_NAME_EN} চ্যানেলের একজন দক্ষ YouTube ও Facebook লং ভিডিও SEO বিশেষজ্ঞ।\n"
        f"ভিডিওর শিরোনাম: {title}\n"
        f"স্ক্রিপ্ট অংশ: {voiceover_text[:2500]}\n"
        "শুধুমাত্র Valid JSON রিটার্ন করো:\n"
        '{"yt_title":"...","yt_description":"...","yt_tags":["..."],"fb_caption":"..."}'
    )
    models = ["gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-3.5-flash-lite", "gemini-3.8-flash"]
    for m_name in models:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{m_name}:generateContent?key={GEMINI_API_KEY}"
            res = requests.post(
                url,
                json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0.3}},
                timeout=30,
            )
            res.raise_for_status()
            raw = res.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
            raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.I).strip()
            data = json.loads(raw)
            return {
                "yt_title": re.sub(r"[<>]", "", str(data.get("yt_title") or default_meta["yt_title"])).strip()[:98],
                "yt_description": re.sub(r"[<>]", "", str(data.get("yt_description") or default_meta["yt_description"])).strip()[:4900],
                "yt_tags": [re.sub(r'[<>"\']', "", str(t)).strip() for t in (data.get("yt_tags") or default_meta["yt_tags"]) if str(t).strip()][:15],
                "fb_caption": str(data.get("fb_caption") or default_meta["fb_caption"]).strip()[:2000],
            }
        except Exception as exc:
            print(f"SEO model {m_name} fallback warning: {exc}")
            continue
    return default_meta


def download_file(url, out_path):
    print(f"Downloading video from: {url}")
    with requests.get(url, stream=True, timeout=180) as r:
        r.raise_for_status()
        with open(out_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=16384):
                if chunk:
                    f.write(chunk)
    return out_path


def upload_to_youtube_long(video_path, seo_meta):
    if not YOUTUBE_OAUTH_TOKEN:
        raise ValueError("YOUTUBE_OAUTH_TOKEN পাওয়া যায়নি।")
    creds = UserCredentials.from_authorized_user_info(json.loads(YOUTUBE_OAUTH_TOKEN))
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
    yt = build("youtube", "v3", credentials=creds)
    body = {
        "snippet": {
            "title": seo_meta["yt_title"],
            "description": seo_meta["yt_description"],
            "tags": seo_meta["yt_tags"],
            "categoryId": "27",
        },
        "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False},
    }
    media = MediaFileUpload(video_path, mimetype="video/mp4", resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    vid_id = resp["id"]
    return vid_id, f"https://www.youtube.com/watch?v={vid_id}"


def upload_to_facebook_video(video_path, title, description):
    if not FB_PAGE_ID or not FB_PAGE_ACCESS_TOKEN:
        raise ValueError("FB_PAGE_ID বা FB_PAGE_ACCESS_TOKEN পাওয়া যায়নি।")
    url = f"https://graph-video.facebook.com/v21.0/{FB_PAGE_ID}/videos"
    with open(video_path, "rb") as vf:
        res = requests.post(
            url,
            data={
                "access_token": FB_PAGE_ACCESS_TOKEN,
                "title": title[:250],
                "description": description[:2000],
            },
            files={"source": (os.path.basename(video_path), vf, "video/mp4")},
            timeout=300,
        )
    res.raise_for_status()
    vid_id = str(res.json().get("id", ""))
    return vid_id, f"https://www.facebook.com/{FB_PAGE_ID}/videos/{vid_id}" if vid_id else ""


def delete_github_release(release_id):
    if not GITHUB_TOKEN or not GITHUB_REPO or not re.match(r"^\d+$", str(release_id or "").strip()):
        return False
    url = f"https://api.github.com/repos/{GITHUB_REPO}/releases/{str(release_id).strip()}"
    r = requests.delete(
        url,
        headers={
            "Authorization": f"Bearer {GITHUB_TOKEN}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
        timeout=30,
    )
    return r.status_code in (200, 204)


def is_due(sched_str):
    txt = str(sched_str or "").strip()
    if not txt:
        return False
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S"):
        try:
            dt = datetime.strptime(txt[:19], fmt).replace(tzinfo=timezone.utc)
            return datetime.now(timezone.utc) >= dt
        except ValueError:
            continue
    return False


def main():
    print(f"Starting publish_long_video.py | TARGET_TOPIC_ID='{TARGET_TOPIC_ID or 'ALL'}'")
    check_fb_token_expiry()

    ss = get_spreadsheet()
    prod_ws = ss.worksheet("Video Production")
    script_ws = ss.worksheet("Video Script")
    yt_ws = ss.worksheet("YouTube Publishing")
    fb_ws = ss.worksheet("Facebook Publishing")

    pmap = get_header_map(prod_ws)
    smap = get_header_map(script_ws)
    yt_map = get_header_map(yt_ws)
    fb_map = get_header_map(fb_ws)

    prod_rows = prod_ws.get_all_values()
    script_rows = script_ws.get_all_values()
    yt_rows = yt_ws.get_all_values()
    fb_rows = fb_ws.get_all_values()

    script_by_tid = {str(r[0]).strip().upper(): r for r in script_rows[1:] if r and str(r[0]).strip()}
    yt_row_by_tid = {str(r[0]).strip().upper(): idx + 2 for idx, r in enumerate(yt_rows[1:]) if r and str(r[0]).strip()}
    fb_row_by_tid = {str(r[0]).strip().upper(): idx + 2 for idx, r in enumerate(fb_rows[1:]) if r and str(r[0]).strip()}

    matched_any = False
    for idx in range(1, len(prod_rows)):
        row = prod_rows[idx]
        tid = get_col_val(row, pmap, "Topic ID")
        if not tid:
            continue
        if TARGET_TOPIC_ID and tid.upper() != TARGET_TOPIC_ID.upper():
            continue

        p_status = get_col_val(row, pmap, "Production Status").upper()
        a_status = get_col_val(row, pmap, "Approval Status").upper()
        sched_time = get_col_val(row, pmap, "Updated Date")
        video_url = get_col_val(row, pmap, "Video URL") or get_col_val(row, pmap, "Video Link")
        release_id = get_col_val(row, pmap, "Release ID")
        title = get_col_val(row, pmap, "Video Title", tid)

        should_run = (p_status == "APPROVED" or a_status == "APPROVED") or (
            (p_status == "SCHEDULED" or a_status == "SCHEDULED") and is_due(sched_time)
        )
        if not should_run or not video_url.startswith("http"):
            print(
                f"Skip Topic ID={tid}: should_run={should_run} "
                f"(Production Status='{p_status}', Approval Status='{a_status}', Updated Date='{sched_time}'), "
                f"valid_video_url={bool(video_url and video_url.startswith('http'))} ('{video_url}')"
            )
            continue

        matched_any = True
        print(f"Processing Topic ID={tid} | Title='{title}'")

        s_row = script_by_tid.get(tid.upper(), [])
        vo_text = get_col_val(s_row, smap, "Voiceover Script") if s_row else ""
        yt_desc_s = get_col_val(s_row, smap, "YouTube Description") if s_row else ""
        fb_cap_s = get_col_val(s_row, smap, "Facebook Caption") if s_row else ""
        tags_s = get_col_val(s_row, smap, "Hashtags") if s_row else ""

        existing_yt_status = ""
        existing_yt_url = ""
        if tid.upper() in yt_row_by_tid and yt_row_by_tid[tid.upper()] - 1 < len(yt_rows):
            yr = yt_rows[yt_row_by_tid[tid.upper()] - 1]
            existing_yt_status = get_col_val(yr, yt_map, "Status").upper()
            existing_yt_url = get_col_val(yr, yt_map, "YouTube URL")

        existing_fb_status = ""
        existing_fb_url = ""
        if tid.upper() in fb_row_by_tid and fb_row_by_tid[tid.upper()] - 1 < len(fb_rows):
            fr = fb_rows[fb_row_by_tid[tid.upper()] - 1]
            existing_fb_status = get_col_val(fr, fb_map, "Status").upper()
            existing_fb_url = get_col_val(fr, fb_map, "Facebook URL")

        tmp_mp4 = "temp_long_publish.mp4"
        try:
            download_file(video_url, tmp_mp4)
            seo_meta = generate_long_video_seo(title, vo_text, yt_desc_s, fb_cap_s, tags_s)
            now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

            if existing_yt_status == "PUBLISHED" and existing_yt_url:
                yt_url = existing_yt_url
                print(f"YouTube already published for {tid}: {yt_url}")
            else:
                print(f"Uploading to YouTube for {tid}...")
                _, yt_url = upload_to_youtube_long(tmp_mp4, seo_meta)
                if tid.upper() in yt_row_by_tid:
                    update_cells(yt_ws, yt_row_by_tid[tid.upper()], yt_map, {
                        "Status": "PUBLISHED",
                        "YouTube URL": yt_url,
                        "Published Time": now_str,
                    })

            if existing_fb_status == "PUBLISHED" and existing_fb_url:
                fb_url = existing_fb_url
                print(f"Facebook already published for {tid}: {fb_url}")
            else:
                print(f"Uploading to Facebook for {tid}...")
                _, fb_url = upload_to_facebook_video(tmp_mp4, seo_meta["yt_title"], seo_meta["fb_caption"])
                if tid.upper() in fb_row_by_tid:
                    update_cells(fb_ws, fb_row_by_tid[tid.upper()], fb_map, {
                        "Status": "PUBLISHED",
                        "Facebook URL": fb_url,
                        "Published Time": now_str,
                    })

            deleted = delete_github_release(release_id)

            update_cells(prod_ws, idx + 1, pmap, {
                "Production Status": "PUBLISHED",
                "Approval Status": "Published",
                "Cleanup Status": "DELETED" if deleted else "PENDING",
                "Updated Date": now_str,
            })

            send_telegram_notice(
                f"✅ <b>16:9 Long Video Published ({BRAND_NAME_EN})!</b>\n"
                f"• <b>Topic ID:</b> <code>{tid}</code>\n"
                f"• <b>YouTube:</b> {yt_url}\n"
                f"• <b>Facebook:</b> {fb_url}",
            )
            print(f"Successfully published Topic ID={tid}")
            return
        finally:
            if os.path.exists(tmp_mp4):
                os.remove(tmp_mp4)

    if not matched_any:
        print(
            f"কোনো পাবলিশযোগ্য ভিডিও পাওয়া যায়নি (TARGET_TOPIC_ID='{TARGET_TOPIC_ID or 'ALL'}')। "
            f"Video Production শিটে স্ট্যাটাস APPROVED/SCHEDULED এবং Video URL ঠিক আছে কি না যাচাই করুন।"
        )


if __name__ == "__main__":
    main()
