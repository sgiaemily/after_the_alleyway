import os
import json
import gspread
from oauth2client.service_account import ServiceAccountCredentials
from googleapiclient.discovery import build
from flask import Flask, request, jsonify

app = Flask(__name__)

# --- GOOGLE API SETUP ---
SCOPE = [
    "https://spreadsheets.google.com/feeds",
    "https://www.googleapis.com/auth/drive"
]

PARENT_FOLDER_ID = "1yQsxs6pSNacNNnSxE2hVJV_0G2e1DCq8"
SPREADSHEET_NAME = "After The Alley Database"

def get_creds():
    # Look for credentials stored in Render's environment variable
    creds_json = os.environ.get("GOOGLE_CREDENTIALS_JSON")
    
    if creds_json:
        creds_dict = json.loads(creds_json)
        return ServiceAccountCredentials.from_json_keyfile_dict(creds_dict, SCOPE)
    else:
        # Fallback to local file when running on your computer
        return ServiceAccountCredentials.from_json_keyfile_name('credentials.json', SCOPE)
    
def get_sheet_client():
    return gspread.authorize(get_creds())

def get_drive_service():
    return build('drive', 'v3', credentials=get_creds())

def get_or_create_horse_folder(horse_name, drive_service):
    """Checks if a folder exists for the horse; creates one if missing (NO SHEET = NO FOLDER)."""
    query = f"'{PARENT_FOLDER_ID}' in parents and name = '{horse_name}' and mimeType = 'application/vnd.google-apps.folder' and trashed = false"
    results = drive_service.files().list(q=query, fields="files(id, name)").execute()
    items = results.get('files', [])

    if items:
        print(f"📁 Drive folder already exists for {horse_name}: ID {items[0]['id']}")
        return items[0]['id']
    else:
        print(f"✨ Creating new Drive folder for {horse_name} inside parent folder...")
        file_metadata = {
            'name': horse_name,
            'mimeType': 'application/vnd.google-apps.folder',
            'parents': [PARENT_FOLDER_ID]
        }
        folder = drive_service.files().create(body=file_metadata, fields='id').execute()
        print(f"✅ Drive folder created for {horse_name}: ID {folder.get('id')}")
        return folder.get('id')

@app.route('/', methods=['GET'])
def health_check():
    return jsonify({"status": "online", "message": "After The Alley Backend Engine Active!"})

@app.route('/webhook', methods=['POST'])
def receive_run():
    try:
        data = request.json or {}
        print("\n🤠 [NEW RUN LOG RECEIVED!]")
        print(f"Data: {data}\n")

        # Extract payload fields with default fallbacks
        date_val     = data.get('date', '---')
        horse_raw    = data.get('horse', 'UNKNOWN').strip()
        winnings_val = data.get('winnings', '---')
        place_val    = data.get('place', '---')
        time_val     = data.get('time', '---')
        
        # Translate N/A round to clean dashes
        round_val    = data.get('round', '---')
        if round_val in ['N/A', '', None]:
            round_val = '---'

        event_val    = data.get('event', '---')
        location_val = data.get('location', '---')
        assoc_val    = data.get('association', '---')
        type_val     = data.get('type', '---')
        pen_val      = data.get('pen', '---')
        notes_val    = data.get('notes', '---')
        
        # Async placeholders for video & doc analysis
        analysis_val = data.get('analysis', '')
        video_val    = data.get('video', '')

        # Connect Services
        sheet_client = get_sheet_client()
        drive_service = get_drive_service()
        spreadsheet = sheet_client.open(SPREADSHEET_NAME)

        # 1. LOG TO MASTER RUN LOG
        master_sheet = spreadsheet.worksheet("MASTER RUN LOG")
        master_row = [
            date_val, horse_raw, winnings_val, place_val, time_val,
            round_val, event_val, location_val, assoc_val, type_val,
            pen_val, notes_val, analysis_val, video_val
        ]
        master_sheet.append_row(master_row)
        print("✅ Logged successfully to MASTER RUN LOG!")

        # 2. LOG TO INDIVIDUAL HORSE TAB (UPPERCASE MATCH)
        horse_tab_name = horse_raw.upper()
        existing_sheets = [ws.title.upper() for ws in spreadsheet.worksheets()]

        if horse_tab_name not in existing_sheets:
            print(f"✨ Tab '{horse_tab_name}' not found. Auto-duplicating _TEMPLATE...")
            template_sheet = spreadsheet.worksheet("_TEMPLATE")
            new_sheet = template_sheet.duplicate(new_sheet_name=horse_tab_name)
        else:
            matching_title = next(ws.title for ws in spreadsheet.worksheets() if ws.title.upper() == horse_tab_name)
            new_sheet = spreadsheet.worksheet(matching_title)

        # Ensure Drive Folder Exists (NO SHEET = NO FOLDER)
        horse_folder_id = get_or_create_horse_folder(horse_tab_name, drive_service)

        horse_row = [
            date_val, winnings_val, place_val, time_val,
            round_val, event_val, location_val, assoc_val, type_val,
            pen_val, notes_val, analysis_val, video_val
        ]
        new_sheet.append_row(horse_row)
        print(f"✅ Logged successfully to horse tab: {horse_tab_name}!")

        return jsonify({
            "status": "success",
            "message": f"Run logged to MASTER and {horse_tab_name} tab! Drive Folder ID: {horse_folder_id}"
        }), 200

    except Exception as e:
        print(f"❌ ERROR: {str(e)}")
        return jsonify({"status": "error", "message": str(e)}), 500

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)