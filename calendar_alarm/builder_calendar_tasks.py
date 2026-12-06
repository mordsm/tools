import os
import re
import pickle
import subprocess
from datetime import datetime, timedelta, timezone

from googleapiclient.discovery import build
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request

SCOPES = ["https://www.googleapis.com/auth/calendar.readonly"]

# אתה שולט בתגיות פה
ALARM_TAG = "[ALARM]"
TASK_PREFIX = "GCalAlarm_"

# כמה קדימה לבנות משימות בכל ריצה (24 שעות זה בד"כ מספיק)
HORIZON_HOURS = 36

# כמה זמן לפני האירוע להתריע (0 = בדיוק בזמן)
OFFSET_MINUTES = -5

# באיזה Calendar להשתמש
CALENDAR_ID = "primary"

def get_service(workdir: str):
    cred_path = os.path.join(workdir, "credentials.json")
    token_path = os.path.join(workdir, "token.pickle")

    if not os.path.exists(cred_path):
        raise FileNotFoundError(f"Missing credentials.json at: {cred_path}")

    creds = None
    if os.path.exists(token_path):
        with open(token_path, "rb") as f:
            creds = pickle.load(f)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(cred_path, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(token_path, "wb") as f:
            pickle.dump(creds, f)

    return build("calendar", "v3", credentials=creds)

def utc_z(dt: datetime) -> str:
    # Calendar API רוצה ISO עם Z
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

def sanitize_task_name(s: str) -> str:
    # schtasks לא אוהב תווים מסוימים
    s = re.sub(r"[^A-Za-z0-9_\-]", "_", s)
    return s[:200]

def schtasks_query(task_name: str) -> bool:
    # בודק אם משימה קיימת
    r = subprocess.run(
        ["schtasks", "/Query", "/TN", task_name],
        capture_output=True,
        text=True,
        shell=False
    )
    return r.returncode == 0

def schtasks_create_once(task_name: str, run_dt_local: datetime, python_exe: str, alarm_script: str, say_text: str):
    # /SC ONCE דורש תאריך ושעה בפורמט מקומי של Windows:
    # /ST HH:MM   /SD MM/DD/YYYY (ברוב מערכות EN)
    # כדי להימנע מתלות Locale, נשתמש ב-ISO דרך PowerShell? אפשר, אבל אני משאירה הכי פשוט.
    # אם אצלך Windows בעברית/תצוגת תאריך אחרת וזה נכשל, תגיד לי ואני אתן גרסת PowerShell חסינת-לוקאל.

    st = run_dt_local.strftime("%H:%M")
    sd = run_dt_local.strftime("%m/%d/%Y")

    # מריצים python עם הארגומנטים: alarm_tts.py "text..."
    # חייבים לשמור quoting נכון; schtasks מקבל מחרוזת אחת ל-/TR
    # נבנה פקודה אחת עם מרכאות מתאימות.
    tr = f"\"{python_exe}\" \"{alarm_script}\" \"{say_text}\" --voice he"


    cmd = [
        "schtasks",
        "/Create",
        "/F",
        "/TN", task_name,
        "/SC", "ONCE",
        "/ST", st,
        "/SD", sd,
        "/TR", tr,
        "/RL", "HIGHEST"
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, shell=False)
    if r.returncode != 0:
        raise RuntimeError(f"schtasks create failed: {r.stdout}\n{r.stderr}")

def main():
    workdir = os.path.dirname(os.path.abspath(__file__))
    service = get_service(workdir)
    import sys
    python_exe = sys.executable
    #python_exe = os.environ.get("PYTHON_EXE") or os.path.join(os.path.dirname(os.__file__), "python.exe")
    alarm_script = os.path.join(workdir, "alarm_tts.py")
    if not os.path.exists(alarm_script):
        raise FileNotFoundError(f"Missing alarm_tts.py at: {alarm_script}")

    now_utc = datetime.now(timezone.utc)
    horizon_utc = now_utc + timedelta(hours=HORIZON_HOURS)

    events = service.events().list(
        calendarId=CALENDAR_ID,
        timeMin=utc_z(now_utc),
        timeMax=utc_z(horizon_utc),
        singleEvents=True,
        orderBy="startTime",
        maxResults=2500
    ).execute().get("items", [])

    created = 0
    skipped = 0

    for e in events:
        title = (e.get("summary") or "").strip()
        if ALARM_TAG not in title:
            continue

        start = e.get("start", {})
        # תומך רק באירועים עם dateTime (לא all-day)
        if "dateTime" not in start:
            continue

        start_dt = datetime.fromisoformat(start["dateTime"].replace("Z", "+00:00"))
        fire_dt = start_dt + timedelta(minutes=OFFSET_MINUTES)

        # Convert to local time for schtasks scheduling
        fire_local = fire_dt.astimezone()  # local tz

        event_id = e.get("id", "noid")
        # שם משימה ייחודי: prefix + eventId + yyyymmddHHMM
        suffix = fire_local.strftime("%Y%m%d%H%M")
        task_name = sanitize_task_name(f"{TASK_PREFIX}{event_id}_{suffix}")

        if schtasks_query(task_name):
            skipped += 1
            continue

        clean_title = title.replace(ALARM_TAG, "").strip()
        minutes = abs(OFFSET_MINUTES)

        if clean_title:
            say = f"בעוד {minutes} דקות מתחיל {clean_title}"
        else:
            say = f"בעוד {minutes} דקות מתחיל אירוע"


        schtasks_create_once(
            task_name=task_name,
            run_dt_local=fire_local,
            python_exe=python_exe,
            alarm_script=alarm_script,
            say_text=say
        )
        created += 1

    print(f"Done. created={created}, skipped_existing={skipped}")

if __name__ == "__main__":
    main()
