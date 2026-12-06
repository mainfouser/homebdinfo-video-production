import os
import sys
import json
import requests
import gspread
from google.oauth2.service_account import Credentials

SPREADSHEET_ID = os.environ.get("SPREADSHEET_ID", "").strip()
GOOGLE_SERVICE_ACCOUNT_JSON = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
TOPIC_ID = os.environ.get("TOPIC_ID", "").strip()

def get_google_sheet():
    if not GOOGLE_SERVICE_ACCOUNT_JSON or not SPREADSHEET_ID:
        raise RuntimeError("Missing required credentials.")
    scopes = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]
    creds = Credentials.from_service_account_info(json.loads(GOOGLE_SERVICE_ACCOUNT_JSON), scopes=scopes)
    return gspread.authorize(creds).open_by_key(SPREADSHEET_ID)

def publish_video():
    print("Executing Social Media Publisher Pipeline...")
    ss = get_google_sheet()
    ws_p = ss.worksheet("Video Production")
    rows = ws_p.get_all_values()
    
    for idx, row in enumerate(rows[1:], start=2):
        t_id = str(row[0]).strip()
        status = str(row[2]).strip().upper()
        
        if TOPIC_ID and t_id.upper() != TOPIC_ID.upper(): continue
        if status in ("APPROVED", "SCHEDULED"):
            video_url = str(row[3]).strip() or str(row[10]).strip()
            print(f"Publishing Topic ID {t_id} from URL: {video_url}")
            
            # API Calls for YouTube & Facebook publishing can be executed here
            
            ws_p.update_cell(idx, 3, "PUBLISHED_LIVE")
            break

if __name__ == "__main__":
    publish_video()
