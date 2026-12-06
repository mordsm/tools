import sys
import os
import socket
import tempfile
import asyncio
from datetime import datetime

import pyttsx3
from playsound import playsound

LOG_FILE = r"C:\workspace\tools\calendar_alarm\tts.log"
ALARM_WAV = r"C:\workspace\tools\calendar_alarm\alarm.wav"

# קולות Edge TTS בעברית (אפשר לשנות)
EDGE_HE_VOICE = "he-IL-HilaNeural"   # נשי
# EDGE_HE_VOICE = "he-IL-AvriNeural" # גברי (אם קיים אצלך – בד"כ קיים)
EDGE_RATE = "+0%"  # אפשר: "+10%" / "-10%"

def log(msg: str):
    os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} | {msg}\n")

def has_internet(timeout=2.0) -> bool:
    # בדיקה מהירה בלי תלות בדפדפן: DNS ל-1.1.1.1
    try:
        socket.create_connection(("1.1.1.1", 53), timeout=timeout).close()
        return True
    except OSError:
        return False

async def edge_tts_to_file(text: str, out_path: str):
    import edge_tts
    communicate = edge_tts.Communicate(text=text, voice=EDGE_HE_VOICE, rate=EDGE_RATE)
    await communicate.save(out_path)

def speak_edge(text: str) -> bool:
    """מנסה Edge TTS -> MP3 -> ניגון. מחזיר True אם הצליח."""
    try:
        if not has_internet():
            log("EDGE: no internet detected -> skip")
            return False

        with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as tmp:
            mp3_path = tmp.name

        log(f"EDGE: generating mp3 with voice={EDGE_HE_VOICE}")
        asyncio.run(edge_tts_to_file(text, mp3_path))

        log(f"EDGE: playing mp3 {mp3_path}")
        playsound(mp3_path)

        try:
            os.remove(mp3_path)
            log("EDGE: mp3 removed")
        except Exception as e:
            log(f"EDGE: mp3 remove failed: {e}")

        log("EDGE: success")
        return True

    except Exception as e:
        log(f"EDGE: failed: {type(e).__name__}: {e}")
        return False

def speak_pyttsx3(text: str) -> bool:
    """Fallback offline. עברית תצא במבטא אנגלי, אבל זה עדיף מכלום."""
    try:
        log("Pyttsx3: starting")
        engine = pyttsx3.init()
        engine.setProperty("rate", 160)

        # בחר קול אנגלי קיים (David/Zira) - אפשר להחליף
        voices = engine.getProperty("voices")
        chosen = None
        for v in voices:
            name = (getattr(v, "name", "") or "").lower()
            if "zira" in name:
                chosen = v.id
                break
        if not chosen and voices:
            chosen = voices[0].id

        if chosen:
            engine.setProperty("voice", chosen)
            log(f"Pyttsx3: using voice={chosen}")

        engine.say(text)
        engine.runAndWait()
        log("Pyttsx3: success")
        return True
    except Exception as e:
        log(f"Pyttsx3: failed: {type(e).__name__}: {e}")
        return False

def beep_fallback():
    try:
        if os.path.exists(ALARM_WAV):
            log(f"BEEP: playing {ALARM_WAV}")
            playsound(ALARM_WAV)
        else:
            log("BEEP: alarm.wav missing -> no sound file")
    except Exception as e:
        log(f"BEEP: failed: {type(e).__name__}: {e}")

def main():
    text = " ".join(sys.argv[1:]).strip() or "Alarm"
    log(f"START: text='{text}'")

    # 1) Edge Hebrew (best)
    if speak_edge(text):
        log("END: via EDGE")
        return

    # 2) Offline TTS (worst but works)
    if speak_pyttsx3(text):
        log("END: via PYTTSX3")
        return

    # 3) Beep file
    beep_fallback()
    log("END: via BEEP")

if __name__ == "__main__":
    main()
