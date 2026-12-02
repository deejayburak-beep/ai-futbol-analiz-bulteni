import json
import re
import time
import urllib.request
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

OUT_FILE = Path("canli_veri.json")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
}

def norm_team(s: str) -> str:
    s = str(s or "").lower()
    for a, b in [("ğ", "g"), ("ü", "u"), ("ş", "s"), ("ı", "i"), ("ö", "o"), ("ç", "c")]:
        s = s.replace(a, b)
    s = re.sub(r"\b(fc|cf|afc|sc|ac|as|fk|sk|bk|ik|if|cd|ud|rc|ca|club|de|la|el|the|utd|united|city)\b", " ", s)
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()

def same_match(h1: str, a1: str, h2: str, a2: str) -> bool:
    nh1, na1 = norm_team(h1), norm_team(a1)
    nh2, na2 = norm_team(h2), norm_team(a2)
    if not nh1 or not na1 or not nh2 or not na2:
        return False
    h_ok = nh1 == nh2 or nh1 in nh2 or nh2 in nh1 or nh1[:5] == nh2[:5]
    a_ok = na1 == na2 or na1 in na2 or na2 in na1 or na1[:5] == na2[:5]
    return h_ok and a_ok

def fetch_json(url: str, extra_headers=None, timeout=8):
    hdrs = dict(HEADERS)
    if extra_headers:
        hdrs.update(extra_headers)
    req = urllib.request.Request(url, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                return None
            return json.loads(resp.read().decode("utf-8", errors="ignore"))
    except Exception:
        return None

def collect_sofascore():
    data = fetch_json(
        "https://api.sofascore.com/api/v1/sport/football/events/live",
        {"Origin": "https://www.sofascore.com", "Referer": "https://www.sofascore.com/"},
    )
    events = (data or {}).get("events") or []
    print(f"[Sofascore] {len(events)} canli mac bulundu.")
    results = {}

    for ev in events:
        eid = ev.get("id")
        home = (ev.get("homeTeam") or {}).get("name", "")
        away = (ev.get("awayTeam") or {}).get("name", "")
        if not eid or not home or not away:
            continue

        st_data = fetch_json(
            f"https://api.sofascore.com/api/v1/event/{eid}/statistics",
            {"Referer": "https://www.sofascore.com/"},
            timeout=5,
        )
        if not st_data or not isinstance(st_data.get("statistics"), list):
            continue

        all_p = next((p for p in st_data["statistics"] if p.get("period") == "ALL"), None)
        if not all_p and st_data["statistics"]:
            all_p = st_data["statistics"][0]
        if not all_p:
            continue

        mp = {}
        for grp in all_p.get("groups") or []:
            for it in grp.get("statisticsItems") or []:
                k = str(it.get("key") or it.get("name") or "").lower()
                mp[k] = [str(it.get("home", "0")), str(it.get("away", "0"))]

        def pick(keys, default="0"):
            for k in keys:
                if k in mp:
                    return mp[k]
            return [default, default]

        sig = f"{norm_team(home)}_{norm_team(away)}"
        results[sig] = {
            "source": "sofascore",
            "home": home,
            "away": away,
            "stats": {
                "possession": pick(["ballpossession", "ball possession"], "50"),
                "shots": pick(["totalshotson_goal", "totalshots", "total shots"], "0"),
                "shotsOnTarget": pick(["shotsongoal", "shots on target"], "0"),
                "shotsOffTarget": pick(["shotsoffgoal", "shots off target"], "0"),
                "blockedShots": pick(["blockedscoringattempt", "blocked shots"], "0"),
                "corners": pick(["cornerkicks", "corner kicks"], "0"),
                "offsides": pick(["offsides"], "0"),
                "fouls": pick(["fouls"], "0"),
                "yellowCards": pick(["yellowcards", "yellow cards"], "0"),
                "redCards": pick(["redcards", "red cards"], "0"),
                "saves": pick(["goalkeepersaves", "goalkeeper saves"], "0"),
                "passes": pick(["passes"], "0"),
            },
            "events": [],
        }
    return results

def collect_fotmob(existing_map):
    ymd = datetime.now().strftime("%Y%m%d")
    data = fetch_json(
        f"https://www.fotmob.com/api/matches?date={ymd}",
        {"Origin": "https://www.fotmob.com", "Referer": "https://www.fotmob.com/"},
    )
    leagues = (data or {}).get("leagues") or []
    live_targets = []
    for lg in leagues:
        for m in lg.get("matches") or []:
            st = m.get("status") or {}
            if st.get("started") and not st.get("finished") and not st.get("cancelled"):
                home = (m.get("home") or {}).get("name", "")
                away = (m.get("away") or {}).get("name", "")
                sig = f"{norm_team(home)}_{norm_team(away)}"
                if sig not in existing_map:
                    live_targets.append((m.get("id"), home, away, sig))

    print(f"[FotMob] Ek {len(live_targets)} canli mac taraniyor...")
    for mid, home, away, sig in live_targets[:45]:
        det = fetch_json(
            f"https://www.fotmob.com/api/matchDetails?matchId={mid}",
            {"Referer": "https://www.fotmob.com/"},
            timeout=5,
        )
        periods = (((det or {}).get("content") or {}).get("stats") or {}).get("Periods") or {}
        all_blk = periods.get("All") or periods.get("FirstHalf")
        if not all_blk or not isinstance(all_blk.get("stats"), list):
            continue

        mp = {}
        for grp in all_blk["stats"]:
            for it in grp.get("stats") or []:
                k = str(it.get("key") or it.get("title") or "").lower()
                vals = it.get("stats")
                if isinstance(vals, list) and len(vals) >= 2:
                    mp[k] = [str(vals[0] if vals[0] is not None else "0"), str(vals[1] if vals[1] is not None else "0")]

        def pick(keys, default="0"):
            for k in keys:
                if k in mp:
                    return mp[k]
            return [default, default]

        existing_map[sig] = {
            "source": "fotmob",
            "home": home,
            "away": away,
            "stats": {
                "possession": pick(["ballposs", "ball possession"], "50"),
                "shots": pick(["total_shots", "total shots"], "0"),
                "shotsOnTarget": pick(["shotsontarget", "shots on target"], "0"),
                "shotsOffTarget": pick(["shotsofftarget", "shots off target"], "0"),
                "blockedShots": pick(["blocked_shots", "blocked shots"], "0"),
                "corners": pick(["corners"], "0"),
                "offsides": pick(["offsides"], "0"),
                "fouls": pick(["fouls"], "0"),
                "yellowCards": pick(["yellow_cards", "yellow cards"], "0"),
                "redCards": pick(["red_cards", "red cards"], "0"),
                "saves": pick(["keeper_saves", "goalkeeper saves"], "0"),
                "passes": pick(["passes"], "0"),
            },
            "events": [],
        }
    return existing_map

def run_once():
    stats_map = collect_sofascore()
    stats_map = collect_fotmob(stats_map)
    payload = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "stats_count": len(stats_map),
        "stats_by_match": stats_map,
    }
    OUT_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] {len(stats_map)} canli macin detayli istatistigi '{OUT_FILE}' dosyasina kaydedildi.")

if __name__ == "__main__":
    run_once()