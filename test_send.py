import json
import os
import urllib.error
import urllib.request

# Never write keys in this file. The repository is public.
token = (os.environ.get("TELEGRAM_TOKEN") or input("Paste bot token, then press Enter: ")).strip()
chat_id = (os.environ.get("TELEGRAM_CHAT_ID") or input("Paste chat ID, then press Enter: ")).strip()

message = (
    "MCL News Filter: test OK.\n"
    "Alerts are information, not a reason to take a trade. Max 2 trades."
)

url = f"https://api.telegram.org/bot{token}/sendMessage"
data = json.dumps({"chat_id": chat_id, "text": message}).encode("utf-8")
request = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})

try:
    with urllib.request.urlopen(request, timeout=20) as response:
        json.load(response)
    print("SUCCESS: check Telegram on your phone.")
except urllib.error.HTTPError as error:
    raise SystemExit(f"Telegram refused: {error.code} {error.read().decode('utf-8', 'replace')}")
except urllib.error.URLError as error:
    raise SystemExit(f"Could not connect: {error.reason}")
