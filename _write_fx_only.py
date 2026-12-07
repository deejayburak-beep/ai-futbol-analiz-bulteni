import json
from pathlib import Path
import veri_toplayici as vt

st_path = Path("lig_puan_durumlari.json")
st_data = json.loads(st_path.read_text(encoding="utf-8-sig")) if st_path.exists() else {}
meta = st_data.get("meta") or {"source": "ESPN Free Public Endpoints (0 API Credits)"}
ligler = st_data.get("ligler") or {}

fixtures_db = {}
for sk in ligler.keys():
    code = vt.ESPN_LEAGUE_MAP.get(sk)
    if code:
        fx = vt.fetch_league_fixtures(code)
        if fx:
            fixtures_db[sk] = fx

Path("lig_fiksturleri.json").write_text(
    json.dumps({"meta": meta, "ligler": fixtures_db}, ensure_ascii=False, indent=2),
    encoding="utf-8"
)
print(f"Hazir: lig_fiksturleri.json -> {len(fixtures_db)} lig yazildi.")
