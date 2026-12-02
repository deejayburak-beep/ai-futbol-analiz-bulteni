import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

OUT_FILE = Path("canli_veri.json")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/json,text/plain,*/*",
}

ESPN_LEAGUES = [
    ("tur.1", "T?rkiye"), ("tur.2", "T?rkiye"), ("tur.cup", "T?rkiye"),
    ("eng.1", "?ngiltere"), ("eng.2", "?ngiltere"), ("eng.3", "?ngiltere"),
    ("eng.4", "?ngiltere"), ("eng.fa", "?ngiltere"), ("eng.league_cup", "?ngiltere"),
    ("esp.1", "İspanya"), ("esp.2", "İspanya"), ("esp.copa_del_rey", "İspanya"),
    ("ger.1", "Almanya"), ("ger.2", "Almanya"), ("ger.dfb_pokal", "Almanya"),
    ("ita.1", "?talya"), ("ita.2", "?talya"), ("ita.coppa_italia", "?talya"),
    ("fra.1", "Fransa"), ("fra.2", "Fransa"), ("fra.coupe_de_france", "Fransa"),
    ("ned.1", "Hollanda"), ("por.1", "Portekiz"), ("bel.1", "Bel?ika"),
    ("sco.1", "?sko?ya"), ("sui.1", "?svi?re"), ("aut.1", "Avusturya"),
    ("gre.1", "Yunanistan"), ("den.1", "Danimarka"), ("nor.1", "Norve?"),
    ("swe.1", "?sve?"), ("pol.1", "Polonya"), ("rus.1", "Rusya"),
    ("ukr.1", "Ukrayna"), ("cro.1", "H?rvatistan"), ("cze.1", "?ekya"),
    ("rom.1", "Romanya"), ("hun.1", "Macaristan"), ("bra.1", "Brezilya"),
    ("arg.1", "Arjantin"), ("usa.1", "ABD"), ("mex.1", "Meksika"),
    ("uefa.champions", "Avrupa"), ("uefa.europa", "Avrupa"),
    ("uefa.europa.conf", "Avrupa"), ("fifa.world", "Uluslararası"),
]



def normalize_league_country(slug: str, country: str, league_name: str):
    s = (slug or "").strip().lower()
    l_raw = (league_name or "").strip()
    l = l_raw.lower()
    c_raw = (country or "").strip()
    c_low = c_raw.lower()

    country_map = {
        "spain": "İspanya", "esp": "İspanya", "ispanya": "İspanya", "İspanya": "İspanya",
        "germany": "Almanya", "ger": "Almanya", "almanya": "Almanya",
        "netherlands": "Hollanda", "ned": "Hollanda", "holland": "Hollanda", "hollanda": "Hollanda",
        "brazil": "Brezilya", "bra": "Brezilya", "brezilya": "Brezilya",
        "england": "İngiltere", "eng": "İngiltere", "ingiltere": "İngiltere", "İngiltere": "İngiltere",
        "italy": "İtalya", "ita": "İtalya", "italya": "İtalya", "İtalya": "İtalya",
        "france": "Fransa", "fra": "Fransa", "fransa": "Fransa",
        "turkey": "Türkiye", "tur": "Türkiye", "türkiye": "Türkiye", "turkiye": "Türkiye",
        "portugal": "Portekiz", "por": "Portekiz", "portekiz": "Portekiz",
        "belgium": "Belçika", "bel": "Belçika", "belçika": "Belçika",
        "scotland": "İskoçya", "sco": "İskoçya", "iskoçya": "İskoçya",
        "argentina": "Arjantin", "arg": "Arjantin", "arjantin": "Arjantin",
    }

    c_clean = country_map.get(c_low) or country_map.get(s.split(".")[0]) or (c_raw if c_raw and c_raw != "?" else "Uluslararası")

    if c_clean == "İngiltere" or s.startswith("eng."):
        for tok, label in [
            ("fa_cup", "FA Cup"), ("fa cup", "FA Cup"),
            ("carabao", "Carabao Cup"), ("efl_cup", "EFL Cup"), ("efl cup", "EFL Cup"),
            ("trophy", "FA Trophy"),
        ]:
            if tok in s or tok in l:
                return "İngiltere", label

    cup_countries = [
        ("Almanya", ("ger.dfb_pokal", "dfb", "pokal", "almanya kupas")),
        ("Hollanda", ("ned.knvb", "knvb", "beker", "hollanda kupas")),
        ("Brezilya", ("bra.copa", "copa do brasil", "brezilya kupas")),
        ("İspanya", ("esp.copa", "copa del rey", "ispanya kupas", "İspanya kupas", "kral kupas")),
        ("İtalya", ("ita.coppa", "coppa italia", "italya kupas", "İtalya kupas")),
        ("Fransa", ("fra.coupe", "coupe de france", "fransa kupas")),
        ("Türkiye", ("tur.kupas", "türkiye kupas", "ziraat")),
    ]
    for c_name, keys in cup_countries:
        if any(k in s or k in l for k in keys):
            return c_name, f"{c_name} Kupası"

    is_cup = any(k in s or k in l for k in ["cup", "kupa", "pokal", "beker", "copa", "coupe"])
    if is_cup and c_clean and c_clean != "Uluslararası":
        has_specific = bool(l_raw) and l_raw.lower() not in ("lig", "cup", "kupa", "canlı maç", "uluslararası maç") and any(w in l for w in ("cup", "kupası", "trophy"))
        return c_clean, (l_raw if has_specific else f"{c_clean} Kupası")

    return c_clean, (l_raw or "Lig")
def norm_team(name: str) -> str:
    s = (name or "").lower().strip()
    for a, b in [("ğ", "g"), ("ü", "u"), ("ş", "s"), ("ı", "i"), ("İ", "i"), ("ö", "o"), ("ç", "c")]:
        s = s.replace(a, b)
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    s = re.sub(r"\b(fc|sc|cf|ac|fk|sk|bk|nk|afc|united|city|spor|gencler|u19|u21|b|ii|women|w)\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def fetch_json(url: str, timeout: int = 7):
    req = Request(url, headers=HEADERS)
    with urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def parse_espn_live_event(ev: dict, fallback_country: str, fallback_slug: str):
    if not isinstance(ev, dict):
        return None
    ev_id = str(ev.get("id") or "").strip()
    if not ev_id:
        return None

    comps = ev.get("competitions") or []
    comp = comps[0] if comps else {}
    competitors = comp.get("competitors") or []
    if len(competitors) < 2:
        return None

    st_obj = comp.get("status") or ev.get("status") or {}
    st_type = st_obj.get("type") or {}
    state = str(st_type.get("state") or "").lower().strip()
    completed = bool(st_type.get("completed") or st_obj.get("completed"))

    # Yalnizca gercekten devam eden ESPN maclari (state == "in" ve completed == False)
    if state != "in" or completed:
        return None

    home_c = next((c for c in competitors if c.get("homeAway") == "home"), competitors[0])
    away_c = next((c for c in competitors if c.get("homeAway") == "away"), competitors[1])

    home_t = home_c.get("team") or {}
    away_t = away_c.get("team") or {}
    home_name = home_t.get("shortDisplayName") or home_t.get("displayName") or home_t.get("name") or ""
    away_name = away_t.get("shortDisplayName") or away_t.get("displayName") or away_t.get("name") or ""
    if not home_name or not away_name:
        return None

    clock = str(st_obj.get("displayClock") or "").strip()
    short_detail = str(st_type.get("shortDetail") or st_type.get("detail") or "").strip()
    name_code = str(st_type.get("name") or "").upper()

    if any(tok in (short_detail + " " + clock + " " + name_code).upper() for tok in ("FT", "FINAL", "FULL TIME", "AET", "PEN")):
        return None

    if "HALFTIME" in name_code or short_detail.upper() in ("HT", "HALF TIME"):
        dakika = "HT"
    elif clock:
        dakika = clock if clock.endswith("'") else f"{clock}'"
    else:
        dakika = short_detail or "Canlı"

    lg = comp.get("league") or ev.get("league") or {}
    slug = str(lg.get("slug") or fallback_slug or "all")

    return {
        "id": f"espn_{ev_id}",
        "espnEventId": ev_id,
        "leagueSlug": slug,
        "kaynak": "espn",
        "ulke": normalize_league_country(slug, fallback_country, lg.get("name") or lg.get("shortName") or "Lig")[0],
        "ulke_tr": normalize_league_country(slug, fallback_country, lg.get("name") or lg.get("shortName") or "Lig")[0],
        "lig": normalize_league_country(slug, fallback_country, lg.get("name") or lg.get("shortName") or "Lig")[1],
        "lig_logo": ((lg.get("logos") or [{}])[0]).get("href", ""),
        "ev_sahibi": home_name,
        "deplasman": away_name,
        "ev_logo": home_t.get("logo") or "",
        "dep_logo": away_t.get("logo") or "",
        "ev_skor": str(home_c.get("score") if home_c.get("score") is not None else "0"),
        "dep_skor": str(away_c.get("score") if away_c.get("score") is not None else "0"),
        "dakika": dakika,
        "durum": short_detail or "Canlı",
        "state": state,
        "completed": False,
    }


def fetch_espn_league_live(slug_country):
    slug, country = slug_country
    url = f"https://site.web.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard"
    try:
        data = fetch_json(url, timeout=6)
    except Exception:
        return []
    out = []
    for ev in (data.get("events") or []):
        m = parse_espn_live_event(ev, country, slug)
        if m:
            out.append(m)
    return out


def collect_espn_live_matches():
    merged = {}

    today_str = datetime.now().strftime("%Y%m%d")
    for url in (
        f"https://site.web.api.espn.com/apis/site/v2/sports/soccer/all/scoreboard?dates={today_str}&limit=300",
        "https://site.web.api.espn.com/apis/site/v2/sports/soccer/all/scoreboard?limit=300",
    ):
        try:
            data = fetch_json(url, timeout=7)
            for ev in (data.get("events") or []):
                m = parse_espn_live_event(ev, "D?nya", "all")
                if m:
                    merged[m["espnEventId"]] = m
        except Exception:
            pass

    with ThreadPoolExecutor(max_workers=12) as ex:
        futures = [ex.submit(fetch_espn_league_live, item) for item in ESPN_LEAGUES]
        for fut in as_completed(futures):
            try:
                for m in fut.result():
                    merged[m["espnEventId"]] = m
            except Exception:
                pass

    return list(merged.values())


def fetch_espn_summary_stats(event_id: str, slug: str = "all"):
    if not event_id:
        return None
    slugs = [slug, "all"] if slug and slug != "all" else ["all"]
    for s in slugs:
        url = f"https://site.web.api.espn.com/apis/site/v2/sports/soccer/{s}/summary?event={event_id}"
        try:
            data = fetch_json(url, timeout=6)
        except Exception:
            continue

        box = data.get("boxscore") or {}
        teams = box.get("teams") or []
        if len(teams) < 2:
            continue

        def to_map(tobj):
            mp = {}
            for st in (tobj.get("statistics") or []):
                k = str(st.get("name") or st.get("label") or "").lower().strip()
                if k:
                    mp[k] = str(st.get("displayValue") if st.get("displayValue") is not None else (st.get("value") or "0"))
            return mp

        h_map = to_map(teams[0])
        a_map = to_map(teams[1])

        def pick(mp, keys, default="0"):
            for k in keys:
                if k in mp and mp[k] != "":
                    return mp[k]
            return default

        return {
            "kaynak": "espn_summary",
            "possession_home": pick(h_map, ["possessionpct", "possession"]),
            "possession_away": pick(a_map, ["possessionpct", "possession"]),
            "shots_home": pick(h_map, ["totalshots", "shots"]),
            "shots_away": pick(a_map, ["totalshots", "shots"]),
            "shots_on_target_home": pick(h_map, ["shotsontarget", "sog"]),
            "shots_on_target_away": pick(a_map, ["shotsontarget", "sog"]),
            "corners_home": pick(h_map, ["woncorners", "corners"]),
            "corners_away": pick(a_map, ["woncorners", "corners"]),
            "fouls_home": pick(h_map, ["foulscommitted", "fouls"]),
            "fouls_away": pick(a_map, ["foulscommitted", "fouls"]),
            "yellow_cards_home": pick(h_map, ["yellowcards"]),
            "yellow_cards_away": pick(a_map, ["yellowcards"]),
            "red_cards_home": pick(h_map, ["redcards"]),
            "red_cards_away": pick(a_map, ["redcards"]),
        }
    return None


def run_once():
    matches = collect_espn_live_matches()
    stats_map = {}

    def enrich(m):
        st = fetch_espn_summary_stats(m.get("espnEventId", ""), m.get("leagueSlug", "all"))
        return m, st

    with ThreadPoolExecutor(max_workers=10) as ex:
        for m, st in ex.map(enrich, matches[:60]):
            if st:
                m["live_stats"] = st
                key = f"{norm_team(m.get('ev_sahibi', ''))}_{norm_team(m.get('deplasman', ''))}"
                stats_map[key] = {
                    "home": m.get("ev_sahibi"),
                    "away": m.get("deplasman"),
                    "dakika": m.get("dakika"),
                    "ev_skor": m.get("ev_skor"),
                    "dep_skor": m.get("dep_skor"),
                    "stats": st,
                    **st,
                }

    payload = {
        "source": "espn",
        "updated_at": datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M:%S"),
        "timestamp": int(time.time()),
        "count": len(matches),
        "stats_count": len(stats_map),
        "matches": matches,
        "stats_map": stats_map,
        "stats_by_match": stats_map,
    }
    OUT_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[ESPN] canli_veri.json -> {len(matches)} canli mac, {len(stats_map)} mac istatistik")


if __name__ == "__main__":
    run_once()