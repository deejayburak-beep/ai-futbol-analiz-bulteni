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

SLUG_CAT_MAP = {
    "tur.1": ("Türkiye", "Süper Lig"),
    "tur.2": ("Türkiye", "1. Lig"),
    "tur.cup": ("Türkiye", "Türkiye Kupası"),
    "eng.1": ("İngiltere", "Premier League"),
    "eng.2": ("İngiltere", "Championship"),
    "eng.3": ("İngiltere", "League One"),
    "eng.4": ("İngiltere", "League Two"),
    "eng.fa": ("İngiltere", "FA Cup"),
    "eng.league_cup": ("İngiltere", "EFL Cup"),
    "esp.1": ("İspanya", "LaLiga"),
    "esp.2": ("İspanya", "LaLiga 2"),
    "esp.copa_del_rey": ("İspanya", "Copa del Rey"),
    "ger.1": ("Almanya", "Bundesliga"),
    "ger.2": ("Almanya", "2. Bundesliga"),
    "ger.dfb_pokal": ("Almanya", "DFB-Pokal"),
    "ita.1": ("İtalya", "Serie A"),
    "ita.2": ("İtalya", "Serie B"),
    "ita.coppa_italia": ("İtalya", "Coppa Italia"),
    "fra.1": ("Fransa", "Ligue 1"),
    "fra.2": ("Fransa", "Ligue 2"),
    "fra.coupe_de_france": ("Fransa", "Coupe de France"),
    "ned.1": ("Hollanda", "Eredivisie"),
    "ned.cup": ("Hollanda", "KNVB Beker"),
    "por.1": ("Portekiz", "Primeira Liga"),
    "por.taca.portugal": ("Portekiz", "Taça de Portugal"),
    "bel.1": ("Belçika", "Pro League"),
    "sco.1": ("İskoçya", "Premiership"),
    "sui.1": ("İsviçre", "Super League"),
    "aut.1": ("Avusturya", "Bundesliga"),
    "gre.1": ("Yunanistan", "Super League"),
    "den.1": ("Danimarka", "Superliga"),
    "nor.1": ("Norveç", "Eliteserien"),
    "swe.1": ("İsveç", "Allsvenskan"),
    "swe.2": ("İsveç", "Superettan"),
    "pol.1": ("Polonya", "Ekstraklasa"),
    "rus.1": ("Rusya", "Premier Liga"),
    "ukr.1": ("Ukrayna", "Premier Liga"),
    "cro.1": ("Hırvatistan", "HNL"),
    "cze.1": ("Çekya", "First League"),
    "rom.1": ("Romanya", "Liga I"),
    "hun.1": ("Macaristan", "NB I"),
    "sau.1": ("Suudi Arabistan", "Pro League"),
    "bra.1": ("Brezilya", "Série A"),
    "bra.2": ("Brezilya", "Série B"),
    "arg.1": ("Arjantin", "Liga Profesional"),
    "uru.1": ("Uruguay", "Primera División"),
    "par.1": ("Paraguay", "Primera División"),
    "col.1": ("Kolombiya", "Primera A"),
    "chi.1": ("Şili", "Primera División"),
    "per.1": ("Peru", "Liga 1"),
    "ecu.1": ("Ekvador", "LigaPro"),
    "bol.1": ("Bolivya", "División Profesional"),
    "ven.1": ("Venezuela", "Primera División"),
    "gua.1": ("Guatemala", "Liga Nacional"),
    "crc.1": ("Kosta Rika", "Primera División"),
    "hon.1": ("Honduras", "Liga Nacional"),
    "usa.1": ("ABD", "MLS"),
    "mex.1": ("Meksika", "Liga MX"),
    "uefa.champions": ("Avrupa", "UEFA Şampiyonlar Ligi"),
    "uefa.europa": ("Avrupa", "UEFA Avrupa Ligi"),
    "uefa.europa.conf": ("Avrupa", "UEFA Konferans Ligi"),
    "uefa.nations": ("Avrupa", "UEFA Uluslar Ligi"),
    "conmebol.libertadores": ("Güney Amerika", "Copa Libertadores"),
    "conmebol.sudamericana": ("Güney Amerika", "Copa Sudamericana"),
    "concacaf.champions": ("Kuzey Amerika", "CONCACAF Champions Cup"),
    "fifa.world": ("Dünya", "FIFA Dünya Kupası"),
    "fifa.friendly": ("Dünya", "Uluslararası Hazırlık Maçı"),
}

ESPN_LEAGUES = [(slug, cat[0]) for slug, cat in SLUG_CAT_MAP.items()]


def normalize_league_country(slug: str, country: str, league_name: str):
    s = (slug or "").strip().lower()
    if s in SLUG_CAT_MAP:
        return SLUG_CAT_MAP[s]
    c = (country or "").strip()
    l = (league_name or "").strip()
    if c in ("Dünya", "D?nya", "Uluslararas?"):
        c = "Uluslararası"
    return (c or "Uluslararası"), (l or "Uluslararası Maç")


def norm_team(name: str) -> str:
    s = (name or "").lower().strip()
    for a, b in [("ğ", "g"), ("ü", "u"), ("ş", "s"), ("ı", "i"), ("İ", "i"), ("ö", "o"), ("ç", "c")]:
        s = s.replace(a, b)
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    s = re.sub(r"(fc|sc|cf|ac|fk|sk|bk|nk|afc|united|city|spor|gencler|u19|u21|b|ii|women|w)", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def fetch_json(url: str, timeout: int = 7):
    req = Request(url, headers=HEADERS)
    with urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def parse_espn_live_event(ev: dict, fallback_country: str, fallback_slug: str, leagues_by_id: dict = None):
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

    if state != "in" or completed:
        return None

    home_c = next((c for c in competitors if c.get("homeAway") == "home"), competitors[0])
    away_c = next((c for c in competitors if c.get("homeAway") == "away"), competitors[1])

    home_t = home_c.get("team") or {}
    away_t = away_c.get("team") or {}
    home_name = home_t.get("displayName") or home_t.get("shortDisplayName") or home_t.get("name") or ""
    away_name = away_t.get("displayName") or away_t.get("shortDisplayName") or away_t.get("name") or ""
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
    if not lg and leagues_by_id:
        lg_id = str(ev.get("leagueId") or comp.get("leagueId") or "")
        if not lg_id and ev.get("uid"):
            m_uid = re.search(r"~l:(\d+)", str(ev.get("uid")))
            if m_uid:
                lg_id = m_uid.group(1)
        lg = leagues_by_id.get(lg_id, {})

    season_slug = str((ev.get("season") or {}).get("slug") or "").strip().lower()
    slug = str(lg.get("slug") or season_slug or fallback_slug or "all").strip().lower()
    raw_lig_name = lg.get("name") or lg.get("shortName") or ""
    ulke_tr, lig_tr = normalize_league_country(slug, fallback_country, raw_lig_name)

    return {
        "id": f"espn_{ev_id}",
        "espnEventId": ev_id,
        "leagueSlug": slug,
        "kaynak": "espn",
        "ulke": ulke_tr,
        "ulke_tr": ulke_tr,
        "lig": lig_tr,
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
    leagues_by_id = {str(x.get("id")): x for x in (data.get("leagues") or []) if x.get("id")}
    out = []
    for ev in (data.get("events") or []):
        m = parse_espn_live_event(ev, country, slug, leagues_by_id)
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
            leagues_by_id = {str(x.get("id")): x for x in (data.get("leagues") or []) if x.get("id")}
            for ev in (data.get("events") or []):
                m = parse_espn_live_event(ev, "Uluslararası", "all", leagues_by_id)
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

        xg_h = pick(h_map, ["expectedgoals", "xg", "expected_goals"], default="")
        xg_a = pick(a_map, ["expectedgoals", "xg", "expected_goals"], default="")
        return {
            "kaynak": "espn_summary",
            "xg_home": xg_h if xg_h != "" else None,
            "xg_away": xg_a if xg_a != "" else None,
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
