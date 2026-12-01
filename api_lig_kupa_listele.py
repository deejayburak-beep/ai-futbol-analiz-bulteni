import json
import re
from pathlib import Path
import requests

# analyzer.py icindeki THE_ODDS_API_KEY degerini alir
api_key = ""
analyzer_path = Path("analyzer.py")
if analyzer_path.exists():
    m = re.search(r'THE_ODDS_API_KEY\s*=\s*["\']([^"\']+)["\']', analyzer_path.read_text(encoding="utf-8"))
    if m:
        api_key = m.group(1).strip()

if not api_key:
    raise RuntimeError("THE_ODDS_API_KEY bulunamadi.")

url = "https://api.the-odds-api.com/v4/sports/"
resp = requests.get(url, params={"apiKey": api_key}, timeout=20)
resp.raise_for_status()
sports = resp.json()

soccer_items = []
for s in sports:
    group = str(s.get("group", "")).strip()
    key = str(s.get("key", "")).strip()
    title = str(s.get("title", "")).strip()
    description = str(s.get("description", "")).strip()
    active = bool(s.get("active", True))
    if active and ("soccer" in group.lower() or "soccer" in key.lower()):
        soccer_items.append({
            "key": key,
            "group": group,
            "title": title,
            "description": description
        })

soccer_items.sort(key=lambda x: x["title"].lower())

print(f"API'den gelen aktif futbol lig/kupa sayisi: {len(soccer_items)}\n")
for idx, item in enumerate(soccer_items, 1):
    print(f"{idx:02d}. {item['title']}  |  key: {item['key']}  |  group: {item['group']}")

Path("api_futbol_katalogu.json").write_text(
    json.dumps(soccer_items, ensure_ascii=False, indent=2),
    encoding="utf-8"
)
print("\nKaydedildi: api_futbol_katalogu.json")
