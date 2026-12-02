import json
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

OUT_FILE = Path("canli_veri.json")

# Onceki calisan yedekten ESPN_LEAGUES listesini al, yoksa genis varsayilan kullan
ESPN_LEAGUES = [
    ("tur.1", "Türkiye"), ("tur.2", "Türkiye"), ("tur.cup", "Türkiye"),
    ("eng.1", "İngiltere"), ("eng.2", "İngiltere"), ("eng.fa", "İngiltere"), ("eng.league_cup", "İngiltere"),
    ("esp.1", "İspanya"), ("esp.2", "İspanya"), ("esp.copa_del_rey", "İspanya"),
    ("ita.1", "İtalya"), ("ita.2", "İtalya"), ("ita.coppa_italia", "İtalya"),
    ("ger.1", "Almanya"), ("ger.2", "Almanya"), ("ger.dfb_pokal", "Almanya"),
    ("fra.1", "Fransa"), ("fra.2", "Fransa"), ("fra.coupe_de_france", "Fransa"),
    ("ned.1", "Hollanda"), ("por.1", "Portekiz"), ("bel.1", "Belçika"),
    ("sco.1", "İskoçya"), ("sui.1", "İsviçre"), ("aut.1", "Avusturya"),
    ("gre.1", "Yunanistan"), ("rus.1", "Rusya"), ("den.1", "Danimarka"),
    ("swe.1", "İsveç"), ("nor.1", "Norveç"), ("pol.1", "Polonya"),
    ("cze.1", "Çekya"), ("hun.1", "Macaristan"), ("rou.1", "Romanya"),
    ("hrv.1", "Hırvatistan"), ("srb.1", "Sırbistan"), ("ukr.1", "Ukrayna"),
    ("uefa.champions", "Avrupa"), ("uefa.europa", "Avrupa"), ("uefa.europa.conf", "Avrupa"),
    ("usa.1", "ABD"), ("mex.1", "Meksika"), ("bra.1", "Brezilya"), ("arg.1", "Arjantin"),
    ("sau.1", "Suudi Arabistan"), ("jpn.1", "Japonya"), ("kor.1", "Güney Kore"), ("aus.1", "Avustralya"),
    ("all", "Dünya")
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
}

def norm_team(s: str) -> str:
    s = str(s or "").lower()
    for a, b in [("ğ", "g"), ("ü", "u"), ("ş", "s"), ("ı", "i"), ("ö", "o"), ("ç", "c")]:
        s = s.replace(a, b)
    s = re.sub(r"\b(fc|cf|afc|sc|ac|as|fk|sk|bk|ik|if|cd|ud|rc|ca|club|de|la|el|the|utd|united|city)\b", " ", s)
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()

def fetch_json(url: str, timeout=8):
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                return None
            return json.loads(resp.read().decode("utf-8", errors="ignore"))
    except Exception:
        return None

def fetch_espn_scoreboard(slug_country):
    slug, country = slug_country
    ymd = datetime.now().strftime("%Y%m%d")
    limit = "&limit=300" if slug == "all" else ""
    url = f"https://site.web.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard?dates={ymd}{limit}"
    data = fetch_json(url, timeout=8)
    if not data or not isinstance(data.get("events"), list):
        return []

    league_name = ((data.get("leagues") or [{}])[0]).get("name") or slug
    out = []
    for ev in data["events"]:
        comp = (ev.get("competitions") or [{}])[0]
        st_type = ((comp.get("status") or {}).get("type") or {})
        state = str(st_type.get("state") or "").lower()
        if state != "in":
            continue
        comps = comp.get("competitors") or []
        home_c = next((c for c in comps if c.get("homeAway") == "home"), comps[0] if comps else {})
        away_c = next((c for c in comps if c.get("homeAway") == "away"), comps[1] if len(comps) > 1 else {})
        h_team = home_c.get("team") or {}
        a_team = away_c.get("team") or {}
        h_name = h_team.get("displayName") or h_team.get("name") or ""
        a_name = a_team.get("displayName") or a_team.get("name") or ""
        if not h_name or not a_name:
            continue

        ev_id = str(ev.get("id") or "")
        ev_league = ((ev.get("league") or {}).get("name")) or league_name
        clock_disp = ((comp.get("status") or {}).get("displayClock")) or st_type.get("shortDetail") or "Canlı"
        is_ht = "ht" in str(st_type.get("shortDetail") or "").lower() or "halftime" in str(st_type.get("description") or "").lower()

        out.append({
            "id": f"espn_{ev_id}",
            "espnEventId": ev_id,
            "leagueSlug": slug,
            "_source": "espn",
            "ulke": country,
            "lig": ev_league,
            "ev_sahibi": h_name,
            "ev_logo": h_team.get("logo") or "",
            "deplasman": a_name,
            "dep_logo": a_team.get("logo") or "",
            "ev_skor": str(home_c.get("score") or "0"),
            "dep_skor": str(away_c.get("score") or "0"),
            "dakika": "HT" if is_ht else clock_disp,
            "durum": "HT" if is_ht else "LIVE",
        })
    return out

def fetch_espn_boxscore(match_item):
    ev_id = match_item.get("espnEventId")
    slug = match_item.get("leagueSlug") or "all"
    if not ev_id:
        return None
    for s in ([slug, "all"] if slug != "all" else ["all"]):
        data = fetch_json(f"https://site.web.api.espn.com/apis/site/v2/sports/soccer/{s}/summary?event={ev_id}", timeout=7)
        box = (data or {}).get("boxscore") or {}
        teams = box.get("teams") or []
        if len(teams) < 2:
            continue

        header_comp = (((data.get("header") or {}).get("competitions") or [{}])[0])
        comps = header_comp.get("competitors") or []
        home_comp = next((c for c in comps if c.get("homeAway") == "home"), comps[0] if comps else {})
        home_tid = str((home_comp.get("team") or {}).get("id") or "")

        t_home, t_away = teams[0], teams[1]
        if home_tid and str((teams[1].get("team") or {}).get("id") or "") == home_tid:
            t_home, t_away = teams[1], teams[0]

        def to_map(tobj):
            mp = {}
            for st in tobj.get("statistics") or []:
                k = str(st.get("name") or st.get("label") or "").lower()
                mp[k] = str(st.get("displayValue") or st.get("value") or "0")
            return mp

        hm, am = to_map(t_home), to_map(t_away)
        def pick(mp, keys, default="0"):
            for k in keys:
                if k in mp and mp[k] != "":
                    return mp[k]
            return default

        events = []
        for kev in (data.get("keyEvents") or []):
            tt = str(((kev.get("type") or {}).get("text")) or "").lower()
            clk = ((kev.get("clock") or {}).get("displayValue")) or ""
            tname = ((kev.get("team") or {}).get("displayName")) or ""
            parts = kev.get("participants") or []
            plr = ((parts[0].get("athlete") or {}).get("displayName")) if parts else ""
            if "goal" in tt:
                icon = "⚽"
            elif "yellow" in tt:
                icon = "🟨"
            elif "red" in tt:
                icon = "🟥"
            else:
                continue
            events.append({"icon": icon, "clock": clk, "team": tname, "player": plr})

        return {
            "source": "espn",
            "home": match_item["ev_sahibi"],
            "away": match_item["deplasman"],
            "stats": {
                "possession": [pick(hm, ["possessionpct", "possession"], "50"), pick(am, ["possessionpct", "possession"], "50")],
                "shots": [pick(hm, ["totalshots", "shots"], "0"), pick(am, ["totalshots", "shots"], "0")],
                "shotsOnTarget": [pick(hm, ["shotsontarget", "ontarget"], "0"), pick(am, ["shotsontarget", "ontarget"], "0")],
                "shotsOffTarget": [pick(hm, ["shotsofftarget", "offtarget"], "0"), pick(am, ["shotsofftarget", "offtarget"], "0")],
                "blockedShots": [pick(hm, ["blockedshots"], "0"), pick(am, ["blockedshots"], "0")],
                "corners": [pick(hm, ["woncorners", "cornerkicks", "corners"], "0"), pick(am, ["woncorners", "cornerkicks", "corners"], "0")],
                "offsides": [pick(hm, ["offsides"], "0"), pick(am, ["offsides"], "0")],
                "fouls": [pick(hm, ["foulscommitted", "fouls"], "0"), pick(am, ["foulscommitted", "fouls"], "0")],
                "yellowCards": [pick(hm, ["yellowcards"], "0"), pick(am, ["yellowcards"], "0")],
                "redCards": [pick(hm, ["redcards"], "0"), pick(am, ["redcards"], "0")],
                "saves": [pick(hm, ["saves"], "0"), pick(am, ["saves"], "0")],
                "passes": [pick(hm, ["totalpasses", "accuratepasses"], "0"), pick(am, ["totalpasses", "accuratepasses"], "0")],
            },
            "events": events,
        }
    return None

def main():
    seen = {}
    with ThreadPoolExecutor(max_workers=12) as ex:
        futs = [ex.submit(fetch_espn_scoreboard, item) for item in ESPN_LEAGUES]
        for f in as_completed(futs):
            for m in f.result() or []:
                sig = f"{norm_team(m['ev_sahibi'])}_{norm_team(m['deplasman'])}"
                if sig not in seen or (seen[sig]["leagueSlug"] == "all" and m["leagueSlug"] != "all"):
                    seen[sig] = m

    matches = list(seen.values())
    print(f"[ESPN] {len(matches)} canli mac bulundu. Detayli istatistikler cekiliyor...")

    stats_by_match = {}
    with ThreadPoolExecutor(max_workers=12) as ex:
        fut_map = {ex.submit(fetch_espn_boxscore, m): m for m in matches}
        for f in as_completed(fut_map):
            m = fut_map[f]
            box = f.result()
            if box:
                sig = f"{norm_team(m['ev_sahibi'])}_{norm_team(m['deplasman'])}"
                stats_by_match[sig] = box
                m["live_stats"] = box

    payload = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "count": len(matches),
        "stats_count": len(stats_by_match),
        "matches": matches,
        "stats_by_match": stats_by_match,
    }
    OUT_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] {len(matches)} canli mac ve {len(stats_by_match)} detayli boxscore '{OUT_FILE}' dosyasina yazildi.")

if __name__ == "__main__":
    main()