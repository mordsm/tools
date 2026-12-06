import subprocess
import json

def send_whatsapp_message(phone: str, message: str):
    cmd = [
        "node", "send.js",  # Your Baileys JS script
        phone, message
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    return json.loads(result.stdout)

# Usage
send_whatsapp_message("972544646526", "testing!")
