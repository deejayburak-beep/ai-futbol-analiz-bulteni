import json
import re
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

OUT_FILE = Path("canli_veri.json")
WORKER_URL = "https://mac-analiz-live.burak-ozdemir.workers.dev"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*"
}

ESPN_LEAGUES = [
    ("all", "Uluslararası"),
    ("tur.1", "Türkiye"),
    ("tur.2", "Türkiye"),
    ("eng.1", "İngiltere"),
    ("eng.2", "İngiltere"),
    ("eng.3", "İngiltere"),
    ("esp.1", "İspanya"),
    ("esp.2", "İspanya"),
    ("ita.1", "İtalya"),
    ("ita.2", "İtalya"),
    ("ger.1", "Almanya"),
    ("ger.2", "Almanya"),
    ("fra.1", "Fransa"),
    ("fra.2", "Fransa"),
    ("ned.1", "Hollanda"),
    ("por.1", "Portekiz"),
    ("bel.1", "Belçika"),
    ("sco.1", "İskoçya"),
    ("gre.1", "Yunanistan"),
    ("rus.1", "Rusya"),
    ("sau.1", "Suudi Arabistan"),
    ("usa.1", "ABD"),
    ("bra.1", "Brezilya"),
    ("arg.1", "Arjantin"),
    ("uefa.champions", "Avrupa"),
    ("uefa.europa", "Avrupa"),
    ("uefa.europa.conf", "Avrupa"),
    ("afc.champions", "Asya"),
    ("afc.cup", "Asya"),
    ("fifa.friendly", "Uluslararası"),
    ("fifa.friendly.w", "Uluslararası"),
]


def norm_team(name: str) -> str:
    s = (name or "").lower()
    for a, b in [("ğ", "g"), ("ü", "u"), ("ş", "s"), ("ı", "i"), ("ö", "o"), ("ç", "c")]:
        s = s.replace(a, b)
    s = re.sub(r"\b(fc|cf|afc|sc|ac|as|fk|sk|bk|ik|if|cd|ud|rc|ca|club|de|la|el|the|1)\b", " ", s)
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def fetch_json(url: str, timeout: int = 8):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def collect_fotmob_live():
    today_str = datetime.now().strftime("%Y%m%d")
    url = f"https://www.fotmob.com/api/matches?date={today_str}"
    try:
        data = fetch_json(url, timeout=10)
    except Exception:
        return []

    out = []
    for lg in data.get("leagues", []):
        lg_name = lg.get("name") or "Lig"
        ccode = lg.get("ccode") or "Uluslararası"
        for m in lg.get("matches", []):
            st = m.get("status") or {}
            if not st.get("started") or st.get("finished") or st.get("cancelled"):
                continue
            home = m.get("home") or {}
            away = m.get("away") or {}
            live_time = st.get("liveTime") or {}
            short_min = str(live_time.get("short") or "").strip()
            is_ht = "HT" in short_min.upper() or st.get("reason", {}).get("short") == "HT"
            dakika = "HT" if is_ht else (short_min if short_min else "Canlı")

            out.append({
                "id": f"fotmob_{m.get('id')}",
                "fotmobId": str(m.get("id") or ""),
                "_source": "fotmob",
                "ulke": ccode,
                "lig": lg_name,
                "ev_sahibi": home.get("name") or home.get("longName") or "",
                "ev_logo": f"https://images.fotmob.com/image_resources/logo/teamlogo/{home.get('id')}_small.png" if home.get("id") else "",
                "deplasman": away.get("name") or away.get("longName") or "",
                "dep_logo": f"https://images.fotmob.com/image_resources/logo/teamlogo/{away.get('id')}_small.png" if away.get("id") else "",
                "ev_skor": str(home.get("score") if home.get("score") is not None else "0"),
                "dep_skor": str(away.get("score") if away.get("score") is not None else "0"),
                "dakika": dakika,
                "durum": "HT" if is_ht else "LIVE"
            })
    return out


def fetch_fotmob_match_stats(match_id: str):
    if not match_id:
        return None
    url = f"https://www.fotmob.com/api/matchDetails?matchId={match_id}"
    try:
        data = fetch_json(url, timeout=8)
    except Exception:
        return None

    content = data.get("content") or {}
    stats_root = ((content.get("stats") or {}).get("Periods") or {}).get("All") or {}
    stat_groups = stats_root.get("stats") or []

    stat_map = {}
    for grp in stat_groups:
        for item in grp.get("stats", []):
            key = str(item.get("key") or item.get("title") or "").lower()
            vals = item.get("stats") or []
            if len(vals) >= 2:
                stat_map[key] = [str(vals[0]), str(vals[1])]

    if not stat_map:
        return None

    def pick(keys, default="0"):
        for k in keys:
            if k in stat_map:
                return stat_map[k]
        return [default, default]

    stats = {
        "possession": pick(["ballposs", "ball possession", "topa sahip olma"], "50"),
        "shots": pick(["total_shots", "total shots", "toplam şut"], "0"),
        "shotsOnTarget": pick(["shotsontarget", "shots on target", "isabetli şut"], "0"),
        "corners": pick(["corners", "korner"], "0"),
        "fouls": pick(["fouls", "faul"], "0"),
        "yellowCards": pick(["yellow_cards", "yellow cards", "sarı kart"], "0"),
        "redCards": pick(["red_cards", "red cards", "kırmızı kart"], "0"),
    }

    events = []
    ev_list = ((content.get("matchFacts") or {}).get("events") or {}).get("events") or []
    for ev in ev_list:
        etype = str(ev.get("type") or "").lower()
        if etype == "goal":
            icon = "⚽"
        elif etype == "card":
            card_t = str(ev.get("card") or "").lower()
            icon = "🟥" if "red" in card_t else "🟨"
        else:
            continue
        clock = f"{ev.get('timeStr') or ev.get('time') or ''}'"
        player = (ev.get("player") or {}).get("name") or ev.get("nameStr") or ""
        events.append({"icon": icon, "clock": clock, "team": "", "player": player})

    return {"stats": stats, "events": events}


def fetch_espn_match_stats(event_id: str, slug: str = "all"):
    if not event_id:
        return None
    for s in ([slug, "all"] if slug and slug != "all" else ["all"]):
        url = f"https://site.web.api.espn.com/apis/site/v2/sports/soccer/{s}/summary?event={event_id}"
        try:
            data = fetch_json(url, timeout=6)
        except Exception:
            continue
        box = data.get("boxscore") or {}
        teams = box.get("teams") or []
        if len(teams) < 2:
            continue
        header_comp = ((data.get("header") or {}).get("competitions") or [{}])[0]
        comps = header_comp.get("competitors") or []
        home_comp = next((c for c in comps if c.get("homeAway") == "home"), comps[0] if comps else {})
        home_id = str((home_comp.get("team") or {}).get("id") or "")

        t_home, t_away = teams[0], teams[1]
        if home_id and str((teams[1].get("team") or {}).get("id") or "") == home_id:
            t_home, t_away = teams[1], teams[0]

        def to_map(tobj):
            mp = {}
            for st in tobj.get("statistics") or []:
                k = str(st.get("name") or st.get("label") or "").lower()
                mp[k] = str(st.get("displayValue") if st.get("displayValue") is not None else st.get("value", "0"))
            return mp

        hm, am = to_map(t_home), to_map(t_away)
        def pick(mp, keys, default="0"):
            for k in keys:
                if k in mp and mp[k] != "":
                    return mp[k]
            return default

        stats = {
            "possession": [pick(hm, ["possessionpct", "possession"], "50"), pick(am, ["possessionpct", "possession"], "50")],
            "shots": [pick(hm, ["totalshots", "shots"], "0"), pick(am, ["totalshots", "shots"], "0")],
            "shotsOnTarget": [pick(hm, ["shotsontarget", "ontarget"], "0"), pick(am, ["shotsontarget", "ontarget"], "0")],
            "corners": [pick(hm, ["woncorners", "cornerkicks", "corners"], "0"), pick(am, ["woncorners", "cornerkicks", "corners"], "0")],
            "fouls": [pick(hm, ["foulscommitted", "fouls"], "0"), pick(am, ["foulscommitted", "fouls"], "0")],
            "yellowCards": [pick(hm, ["yellowcards"], "0"), pick(am, ["yellowcards"], "0")],
            "redCards": [pick(hm, ["redcards"], "0"), pick(am, ["redcards"], "0")],
        }
        events = []
        for ev in data.get("keyEvents") or []:
            tt = str((ev.get("type") or {}).get("text") or "").lower()
            if "goal" in tt:
                icon = "⚽"
            elif "yellow" in tt:
                icon = "🟨"
            elif "red" in tt:
                icon = "🟥"
            else:
                continue
            clk = (ev.get("clock") or {}).get("displayValue") or ""
            parts = ev.get("participants") or []
            plr = ((parts[0].get("athlete") or {}).get("displayName")) if parts else ""
            events.append({"icon": icon, "clock": clk, "team": (ev.get("team") or {}).get("displayName") or "", "player": plr})
        return {"stats": stats, "events": events}
    return None


def collect_espn_live():
    seen = set()
    out = []
    for slug, country in ESPN_LEAGUES:
        url = f"https://site.web.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard"
        try:
            data = fetch_json(url, timeout=6)
        except Exception:
            continue
        leagues_by_id = {l.get("id"): l for l in data.get("leagues", []) if l.get("id")}
        default_lg = (data.get("leagues") or [{}])[0]

        for ev in data.get("events", []):
            ev_id = str(ev.get("id") or "")
            if not ev_id or ev_id in seen:
                continue
            comp = (ev.get("competitions") or [{}])[0]
            st = (comp.get("status") or {}).get("type") or {}
            if st.get("state") != "in":
                continue

            seen.add(ev_id)
            comps = comp.get("competitors") or []
            home = next((c for c in comps if c.get("homeAway") == "home"), comps[0] if comps else {})
            away = next((c for c in comps if c.get("homeAway") == "away"), comps[1] if len(comps) > 1 else {})
            lg = ev.get("league") or leagues_by_id.get(ev.get("leagueId")) or default_lg
            disp_clock = str((comp.get("status") or {}).get("displayClock") or "").strip()
            period = int((comp.get("status") or {}).get("period") or 1)
            is_ht = "HALFTIME" in str(st.get("name") or "").upper() or disp_clock == "HT"

            out.append({
                "id": f"espn_{ev_id}",
                "espnEventId": ev_id,
                "leagueSlug": str(lg.get("slug") or slug),
                "_source": "espn",
                "ulke": country,
                "lig": lg.get("name") or lg.get("shortName") or "Lig",
                "lig_logo": ((lg.get("logos") or [{}])[0]).get("href", ""),
                "ev_sahibi": (home.get("team") or {}).get("displayName") or "",
                "ev_logo": (home.get("team") or {}).get("logo") or "",
                "deplasman": (away.get("team") or {}).get("displayName") or "",
                "dep_logo": (away.get("team") or {}).get("logo") or "",
                "ev_skor": str(home.get("score") if home.get("score") is not None else "0"),
                "dep_skor": str(away.get("score") if away.get("score") is not None else "0"),
                "dakika": "HT" if is_ht else (disp_clock or "Canlı"),
                "durum": "HT" if is_ht else ("2H" if period == 2 else "1H")
            })
    return out


def collect_worker_live():
    try:
        data = fetch_json(f"{WORKER_URL}?t={int(time.time())}", timeout=6)
        matches = data.get("matches") if isinstance(data, dict) else []
        if isinstance(matches, list):
            return [{**m, "_source": "worker"} for m in matches]
    except Exception:
        pass
    return []


def run_once():
    fotmob_list = collect_fotmob_live()
    espn_list = collect_espn_live()
    worker_list = collect_worker_live()

    merged = []
    index_by_sig = {}

    for src_list in (fotmob_list, worker_list, espn_list):
        for m in src_list:
            sig = f"{norm_team(m.get('ev_sahibi', ''))[:6]}_{norm_team(m.get('deplasman', ''))[:6]}"
            if not sig or sig == "_":
                continue
            if sig in index_by_sig:
                idx = index_by_sig[sig]
                if m.get("espnEventId"):
                    merged[idx]["espnEventId"] = m["espnEventId"]
                    merged[idx]["leagueSlug"] = m.get("leagueSlug", "all")
                if m.get("fotmobId"):
                    merged[idx]["fotmobId"] = m["fotmobId"]
                if m.get("dakika") and m["dakika"] != "Canlı":
                    merged[idx]["dakika"] = m["dakika"]
                    merged[idx]["ev_skor"] = m.get("ev_skor", merged[idx]["ev_skor"])
                    merged[idx]["dep_skor"] = m.get("dep_skor", merged[idx]["dep_skor"])
            else:
                index_by_sig[sig] = len(merged)
                merged.append(dict(m))

    # Tum canli maclar icin ESPN summary ve FotMob uzerinden mac ici istatistikleri cek
    stats_map = {}
    for m in merged[:45]:
        st = None
        if m.get("espnEventId"):
            st = fetch_espn_match_stats(m["espnEventId"], m.get("leagueSlug", "all"))
        if not st and m.get("fotmobId"):
            st = fetch_fotmob_match_stats(m["fotmobId"])
        if st:
            if st:
                m["live_stats"] = st
                key = f"{norm_team(m.get('ev_sahibi', ''))}_{norm_team(m.get('deplasman', ''))}"
                stats_map[key] = {
                    "home": m.get("ev_sahibi"),
                    "away": m.get("deplasman"),
                    "dakika": m.get("dakika"),
                    "ev_skor": m.get("ev_skor"),
                    "dep_skor": m.get("dep_skor"),
                    **st
                }

    # Eger tum kaynaklar anlik bos donduyse onceki canli_veri.json'u 30 dk koru
    if not merged and OUT_FILE.exists():
        try:
            prev = json.loads(OUT_FILE.read_text(encoding="utf-8"))
            if (time.time() - prev.get("timestamp", 0)) < 1800 and prev.get("matches"):
                merged = prev["matches"]
                stats_map = prev.get("stats_map", {})
        except Exception:
            pass

    payload = {
        "updated_at": datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M:%S"),
        "timestamp": int(time.time()),
        "count": len(merged),
        "matches": merged,
        "stats_map": stats_map
    }
    OUT_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] canli_veri.json guncellendi -> {len(merged)} canli mac ({len(stats_map)} istatistikli)")


if __name__ == "__main__":
    run_once()
