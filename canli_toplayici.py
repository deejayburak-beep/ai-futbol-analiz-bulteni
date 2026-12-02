import base64
import json
import re
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

OUT_FILE = Path("canli_veri.json")
WORKER_URL = "https://mac-analiz-live.burak-ozdemir.workers.dev"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
    "Referer": "https://www.fotmob.com/",
    "Origin": "https://www.fotmob.com"
}

ESPN_LEAGUES = [
    ("all", "Uluslararası"),
    ("tur.1", "Türkiye"), ("tur.2", "Türkiye"), ("tur.cup", "Türkiye"),
    ("eng.1", "İngiltere"), ("eng.2", "İngiltere"), ("eng.3", "İngiltere"), ("eng.4", "İngiltere"), ("eng.fa", "İngiltere"), ("eng.league_cup", "İngiltere"),
    ("esp.1", "İspanya"), ("esp.2", "İspanya"), ("esp.copa_del_rey", "İspanya"),
    ("ita.1", "İtalya"), ("ita.2", "İtalya"), ("ita.coppa_italia", "İtalya"),
    ("ger.1", "Almanya"), ("ger.2", "Almanya"), ("ger.dfb_pokal", "Almanya"),
    ("fra.1", "Fransa"), ("fra.2", "Fransa"), ("fra.coupe_de_france", "Fransa"),
    ("ned.1", "Hollanda"), ("ned.2", "Hollanda"),
    ("por.1", "Portekiz"), ("bel.1", "Belçika"), ("sco.1", "İskoçya"),
    ("gre.1", "Yunanistan"), ("rus.1", "Rusya"), ("aut.1", "Avusturya"),
    ("sui.1", "İsviçre"), ("den.1", "Danimarka"), ("nor.1", "Norveç"),
    ("swe.1", "İsveç"), ("pol.1", "Polonya"), ("cze.1", "Çekya"),
    ("rou.1", "Romanya"), ("bul.1", "Bulgaristan"), ("cro.1", "Hırvatistan"),
    ("srb.1", "Sırbistan"), ("ukr.1", "Ukrayna"), ("hun.1", "Macaristan"),
    ("sau.1", "Suudi Arabistan"), ("uae.1", "BAE"), ("qat.1", "Katar"),
    ("jpn.1", "Japonya"), ("kor.1", "Güney Kore"), ("chn.1", "Çin"), ("aus.1", "Avustralya"),
    ("ind.1", "Hindistan"), ("tha.1", "Tayland"), ("idn.1", "Endonezya"),
    ("egy.1", "Mısır"), ("mar.1", "Fas"), ("rsa.1", "Güney Afrika"),
    ("usa.1", "ABD"), ("mex.1", "Meksika"), ("bra.1", "Brezilya"), ("bra.2", "Brezilya"),
    ("arg.1", "Arjantin"), ("col.1", "Kolombiya"), ("chi.1", "Şili"),
    ("uefa.champions", "Avrupa"), ("uefa.europa", "Avrupa"), ("uefa.europa.conf", "Avrupa"),
    ("afc.champions", "Asya"), ("afc.cup", "Asya"),
    ("conmebol.libertadores", "Güney Amerika"), ("conmebol.sudamericana", "Güney Amerika"),
    ("fifa.friendly", "Uluslararası"), ("fifa.friendly.w", "Uluslararası"),
]


def norm_team(name: str) -> str:
    s = (name or "").lower()
    for a, b in [("ğ", "g"), ("ü", "u"), ("ş", "s"), ("ı", "i"), ("ö", "o"), ("ç", "c")]:
        s = s.replace(a, b)
    s = re.sub(r"\b(fc|cf|afc|sc|ac|as|fk|sk|bk|ik|if|cd|ud|rc|ca|club|de|la|el|the|1)\b", " ", s)
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def fetch_json(url: str, timeout: int = 8, extra_headers=None):
    hdrs = dict(HEADERS)
    if extra_headers:
        hdrs.update(extra_headers)
    req = urllib.request.Request(url, headers=hdrs)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def collect_fotmob_live():
    today_str = datetime.now().strftime("%Y%m%d")
    url = f"https://www.fotmob.com/api/matches?date={today_str}&timezone=Europe%2FIstanbul&ccode3=TUR"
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
            is_ht = "HT" in short_min.upper() or (st.get("reason") or {}).get("short") == "HT"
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


def collect_sofascore_live():
    url = "https://api.sofascore.com/api/v1/sport/football/events/live"
    try:
        data = fetch_json(url, timeout=8)
    except Exception:
        return []

    out = []
    for ev in data.get("events", []):
        st = ev.get("status") or {}
        if st.get("type") != "inprogress":
            continue
        tourn = ev.get("tournament") or {}
        cat = tourn.get("category") or {}
        home = ev.get("homeTeam") or {}
        away = ev.get("awayTeam") or {}
        h_sc = (ev.get("homeScore") or {}).get("current", 0)
        a_sc = (ev.get("awayScore") or {}).get("current", 0)
        desc = str(st.get("description") or "").lower()
        is_ht = "halftime" in desc or "half" in desc
        t_start = ((ev.get("time") or {}).get("currentPeriodStartTimestamp")) or 0
        init_min = ((ev.get("time") or {}).get("initial")) or 0
        if is_ht:
            dakika = "HT"
        elif t_start:
            elapsed = max(1, int((time.time() - t_start) // 60) + (init_min // 60))
            dakika = f"{elapsed}'"
        else:
            dakika = "Canlı"

        out.append({
            "id": f"sofa_{ev.get('id')}",
            "sofascoreId": str(ev.get("id") or ""),
            "_source": "sofascore",
            "ulke": cat.get("name") or "Uluslararası",
            "lig": tourn.get("name") or "Lig",
            "ev_sahibi": home.get("name") or "",
            "ev_logo": f"https://api.sofascore.app/api/v1/team/{home.get('id')}/image" if home.get("id") else "",
            "deplasman": away.get("name") or "",
            "dep_logo": f"https://api.sofascore.app/api/v1/team/{away.get('id')}/image" if away.get("id") else "",
            "ev_skor": str(h_sc),
            "dep_skor": str(a_sc),
            "dakika": dakika,
            "durum": "HT" if is_ht else "LIVE"
        })
    return out


def fetch_single_espn_league(slug_country):
    slug, country = slug_country
    url = f"https://site.web.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard"
    try:
        data = fetch_json(url, timeout=6)
    except Exception:
        return []

    leagues_by_id = {l.get("id"): l for l in data.get("leagues", []) if l.get("id")}
    default_lg = (data.get("leagues") or [{}])[0]
    found = []

    for ev in data.get("events", []):
        ev_id = str(ev.get("id") or "")
        if not ev_id:
            continue
        comp = (ev.get("competitions") or [{}])[0]
        st = (comp.get("status") or {}).get("type") or {}
        if st.get("state") != "in":
            continue

        comps = comp.get("competitors") or []
        home = next((c for c in comps if c.get("homeAway") == "home"), comps[0] if comps else {})
        away = next((c for c in comps if c.get("homeAway") == "away"), comps[1] if len(comps) > 1 else {})
        lg = ev.get("league") or leagues_by_id.get(ev.get("leagueId")) or default_lg
        disp_clock = str((comp.get("status") or {}).get("displayClock") or "").strip()
        period = int((comp.get("status") or {}).get("period") or 1)
        is_ht = "HALFTIME" in str(st.get("name") or "").upper() or disp_clock == "HT"

        found.append({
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
    return found


def collect_espn_live():
    seen = set()
    out = []
    with ThreadPoolExecutor(max_workers=12) as ex:
        futures = [ex.submit(fetch_single_espn_league, item) for item in ESPN_LEAGUES]
        for fut in as_completed(futures):
            for m in fut.result():
                if m["id"] not in seen:
                    seen.add(m["id"])
                    out.append(m)
    return out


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
            "shotsOffTarget": [pick(hm, ["shotsofftarget", "offtarget"], "0"), pick(am, ["shotsofftarget", "offtarget"], "0")],
            "blockedShots": [pick(hm, ["blockedshots"], "0"), pick(am, ["blockedshots"], "0")],
            "corners": [pick(hm, ["woncorners", "cornerkicks", "corners"], "0"), pick(am, ["woncorners", "cornerkicks", "corners"], "0")],
            "offsides": [pick(hm, ["offsides"], "0"), pick(am, ["offsides"], "0")],
            "fouls": [pick(hm, ["foulscommitted", "fouls"], "0"), pick(am, ["foulscommitted", "fouls"], "0")],
            "yellowCards": [pick(hm, ["yellowcards"], "0"), pick(am, ["yellowcards"], "0")],
            "redCards": [pick(hm, ["redcards"], "0"), pick(am, ["redcards"], "0")],
            "saves": [pick(hm, ["saves"], "0"), pick(am, ["saves"], "0")],
            "passes": [pick(hm, ["totalpasses", "accuratepasses"], "0"), pick(am, ["totalpasses", "accuratepasses"], "0")],
            "passAccuracy": [pick(hm, ["passpct"], "0"), pick(am, ["passpct"], "0")],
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


def fetch_sofascore_match_stats(event_id: str):
    if not event_id:
        return None
    url = f"https://api.sofascore.com/api/v1/event/{event_id}/statistics"
    try:
        data = fetch_json(url, timeout=6)
    except Exception:
        return None

    all_period = next((p for p in data.get("statistics", []) if p.get("period") == "ALL"), None)
    if not all_period:
        return None

    mp = {}
    for grp in all_period.get("groups", []):
        for it in grp.get("statisticsItems", []):
            key = str(it.get("key") or it.get("name") or "").lower()
            mp[key] = [str(it.get("home", "0")), str(it.get("away", "0"))]

    def pick(keys, default="0"):
        for k in keys:
            if k in mp:
                return mp[k]
        return [default, default]

    stats = {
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
        "passAccuracy": pick(["accuratepasses", "accurate passes"], "0"),
    }
    return {"stats": stats, "events": []}


def collect_espn_global_today():
    today_str = datetime.now().strftime("%Y%m%d")
    urls = [
        f"https://site.web.api.espn.com/apis/site/v2/sports/soccer/all/scoreboard?dates={today_str}&limit=300",
        "https://site.web.api.espn.com/apis/site/v2/sports/soccer/all/scoreboard?limit=300"
    ]
    seen = set()
    out = []
    for url in urls:
        try:
            data = fetch_json(url, timeout=8)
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
                "leagueSlug": str(lg.get("slug") or "all"),
                "_source": "espn_global",
                "ulke": "Dünya",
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


def collect_bulten_started():
    b_file = Path("gunluk_bulten.json")
    if not b_file.exists():
        return []
    try:
        items = json.loads(b_file.read_text(encoding="utf-8"))
    except Exception:
        return []
    now = datetime.now()
    out = []
    for m in items if isinstance(items, list) else []:
        t_str = str(m.get("tarih") or "").strip()
        try:
            dt = datetime.strptime(t_str, "%Y-%m-%d %H:%M")
        except Exception:
            continue
        diff_min = int((now - dt).total_seconds() // 60)
        if 0 <= diff_min <= 115:
            if diff_min <= 45:
                dak = f"{max(1, diff_min)}'"
            elif diff_min <= 60:
                dak = "HT"
            else:
                dak = f"{min(90, diff_min - 15)}'"
            out.append({
                "id": f"bulten_{norm_team(m.get('ev_sahibi', ''))[:6]}_{norm_team(m.get('deplasman', ''))[:6]}",
                "_source": "bulten",
                "ulke": m.get("ulke") or "Lig",
                "lig": m.get("lig") or "Lig",
                "ev_sahibi": m.get("ev_sahibi") or "",
                "ev_logo": m.get("ev_logo") or "",
                "deplasman": m.get("deplasman") or "",
                "dep_logo": m.get("dep_logo") or "",
                "ev_skor": str(m.get("ev_skor") if m.get("ev_skor") is not None else "0"),
                "dep_skor": str(m.get("dep_skor") if m.get("dep_skor") is not None else "0"),
                "dakika": dak,
                "durum": "HT" if dak == "HT" else "LIVE"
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
    espn_global = collect_espn_global_today()
    sofa_list = collect_sofascore_live()
    fotmob_list = collect_fotmob_live()
    espn_list = collect_espn_live()
    worker_list = collect_worker_live()
    bulten_live = collect_bulten_started()

    merged = []
    index_by_sig = {}

    for src_list in (espn_global, sofa_list, fotmob_list, worker_list, espn_list, bulten_live):
        for m in src_list:
            sig = f"{norm_team(m.get('ev_sahibi', ''))[:6]}_{norm_team(m.get('deplasman', ''))[:6]}"
            if not sig or sig == "_":
                continue
            if sig in index_by_sig:
                idx = index_by_sig[sig]
                for id_key in ("espnEventId", "leagueSlug", "fotmobId", "sofascoreId"):
                    if m.get(id_key):
                        merged[idx][id_key] = m[id_key]
                if m.get("dakika") and m["dakika"] != "Canlı":
                    merged[idx]["dakika"] = m["dakika"]
                    merged[idx]["ev_skor"] = m.get("ev_skor", merged[idx]["ev_skor"])
                    merged[idx]["dep_skor"] = m.get("dep_skor", merged[idx]["dep_skor"])
            else:
                index_by_sig[sig] = len(merged)
                merged.append(dict(m))

    # Paralel olarak canli maclarin tum istatistiklerini cek
    stats_map = {}
    def enrich_stats(m):
        st = None
        if m.get("espnEventId"):
            st = fetch_espn_match_stats(m["espnEventId"], m.get("leagueSlug", "all"))
        if not st and m.get("sofascoreId"):
            st = fetch_sofascore_match_stats(m["sofascoreId"])
        return m, st

    with ThreadPoolExecutor(max_workers=10) as ex:
        for m, st in ex.map(enrich_stats, merged[:50]):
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

    # Yapiskan koruma: Eger yeni taramada sayi cok dustuyse onceki 30 dk icindeki maclari koru
    if OUT_FILE.exists():
        try:
            prev = json.loads(OUT_FILE.read_text(encoding="utf-8"))
            if (time.time() - prev.get("timestamp", 0)) < 1800 and len(prev.get("matches", [])) > len(merged):
                existing_sigs = {f"{norm_team(x.get('ev_sahibi', ''))[:6]}_{norm_team(x.get('deplasman', ''))[:6]}" for x in merged}
                for old_m in prev.get("matches", []):
                    osig = f"{norm_team(old_m.get('ev_sahibi', ''))[:6]}_{norm_team(old_m.get('deplasman', ''))[:6]}"
                    if osig not in existing_sigs:
                        merged.append(old_m)
                for k, v in (prev.get("stats_map") or {}).items():
                    if k not in stats_map:
                        stats_map[k] = v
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
    print(f"[OK] canli_veri.json -> {len(merged)} canli mac ({len(stats_map)} macin tam istatistigi alindi)")


if __name__ == "__main__":
    run_once()
