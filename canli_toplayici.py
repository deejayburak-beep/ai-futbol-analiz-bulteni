import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen

def __safe_espn_red_cards(sum_data, home_id="", away_id=""):
    hr, ar = 0, 0
    for ev in (sum_data.get("keyEvents") or []):
        txt = f"{(ev.get('type') or {}).get('text', '')} {ev.get('text', '')}".lower()
        if "red card" in txt or "second yellow" in txt:
            tid = str((ev.get("team") or {}).get("id") or "")
            if tid and tid == str(home_id):
                hr += 1
            elif tid and tid == str(away_id):
                ar += 1
    return hr, ar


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
    "sco.2": ("İskoçya", "Championship"),
    "ned.2": ("Hollanda", "Eerste Divisie"),
    "eng.5": ("İngiltere", "National League"),
    "ksa.kings.cup": ("Suudi Arabistan", "Kral Kupası"),
    "bra.copa_do_brazil": ("Brezilya", "Copa do Brasil"),
    "arg.copa": ("Arjantin", "Copa Argentina"),
    "col.copa": ("Kolombiya", "Copa Colombia"),
    "chi.copa_chi": ("Şili", "Copa Chile"),
    "usa.open": ("ABD", "US Open Cup"),
    "sco.tennents": ("İskoçya", "İskoçya Kupası"),
    "sco.cis": ("İskoçya", "İskoçya Lig Kupası"),
    "sco.challenge": ("İskoçya", "Challenge Cup"),
    "esp.super_cup": ("İspanya", "İspanya Süper Kupa"),
    "ger.super_cup": ("Almanya", "Almanya Süper Kupa"),
    "fra.super_cup": ("Fransa", "Fransa Süper Kupa"),
    "ned.supercup": ("Hollanda", "Hollanda Süper Kupa"),
    "eng.charity": ("İngiltere", "Community Shield"),
    "uefa.super_cup": ("Avrupa", "UEFA Süper Kupa"),
    "arg.2": ("Arjantin", "Primera Nacional"),
    "uru.2": ("Uruguay", "Segunda División"),
    "mex.2": ("Meksika", "Liga de Expansión"),
    "usa.usl.1": ("ABD", "USL Championship"),
    "slv.1": ("El Salvador", "Primera División"),
    "ind.1": ("Hindistan", "Super League"),
    "rsa.1": ("Güney Afrika", "Premiership"),
    "aus.1": ("Avustralya", "A-League"),
    "aus.w.1": ("Avustralya", "A-League (Kadınlar)"),
    "afc.champions": ("Asya", "AFC Şampiyonlar Ligi"),
    "afc.asian.cup": ("Asya", "Asya Kupası"),
    "caf.champions": ("Afrika", "CAF Şampiyonlar Ligi"),
    "concacaf.nations.league": ("Kuzey Amerika", "CONCACAF Uluslar Ligi"),
    "uefa.europa_qual": ("Avrupa", "Avrupa Ligi Elemeleri"),
    "uefa.europa.conf_qual": ("Avrupa", "Konferans Ligi Elemeleri"),
    "fifa.worldq.afc": ("Asya", "Dünya Kupası Elemeleri (Asya)"),
    "fifa.worldq.caf": ("Afrika", "Dünya Kupası Elemeleri (Afrika)"),
    "fifa.worldq.concacaf": ("Kuzey Amerika", "Dünya Kupası Elemeleri (CONCACAF)"),
}

ESPN_LEAGUES = [(slug, cat[0]) for slug, cat in SLUG_CAT_MAP.items()]


def normalize_league_country(slug: str, country: str, league_name: str):
    s = (slug or "").strip().lower()
    if s in SLUG_CAT_MAP:
        return SLUG_CAT_MAP[s]
    c = (country or "").strip()
    l = (league_name or "").strip()
    low_l = l.lower()
    if any(k in low_l for k in ("uefa", "champions league", "europa league", "conference league", "nations league", "şampiyonlar", "sampionlar", "avrupa ligi", "konferans", "uluslar ligi")):
        return "Avrupa", (l or "UEFA")
    if any(k in low_l for k in ("libertadores", "sudamericana", "conmebol")):
        return "Güney Amerika", (l or "CONMEBOL")
    if "concacaf" in low_l:
        return "Kuzey Amerika", (l or "CONCACAF")
    if any(k in low_l for k in ("fifa", "world cup", "dünya kupası")):
        return "Dünya", (l or "FIFA")
    if any(k in low_l for k in ("fa cup", "efl cup", "carabao", "league one", "league two", "championship", "premier league")):
        return "İngiltere", (l or "FA Cup")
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

    raw_lg_slug = str(lg.get("slug") or "").strip().lower()
    if raw_lg_slug in ("regular-season", "postseason", "preseason", "off-season"):
        raw_lg_slug = ""
    fb_slug = str(fallback_slug or "").strip().lower()
    if fb_slug in ("regular-season", "postseason", "preseason", "off-season"):
        fb_slug = ""
    slug = str(raw_lg_slug or fb_slug or "all").strip().lower()
    raw_lig_name = lg.get("name") or lg.get("shortName") or ""
    ulke_tr, lig_tr = normalize_league_country(slug, fallback_country, raw_lig_name)
    probe_women = f"{slug} {lig_tr} {raw_lig_name} {home_name} {away_name}".lower()
    is_women = bool(
        re.search(r"(?:^|\.)w(?:\.|$)|_women\b|wchampions|uwcl|nwsl|\bwsl\b|femenil|femminile|f[eé]minine|frauen|vrouwen|women'?s?\b|kad[iı]n|\(k\)", probe_women)
    )
    if is_women and "kadın" not in lig_tr.lower() and "kadin" not in lig_tr.lower():
        lig_tr = "Kadınlar Futbolu" if lig_tr in ("", "Uluslararası Maç") else f"{lig_tr} (Kadınlar)"

    return {
        "id": f"espn_{ev_id}",
        "espnEventId": ev_id,
        "leagueSlug": slug,
        "isWomen": is_women,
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
    tr_tz = timezone(timedelta(hours=3))
    now_tr = datetime.now(tr_tz)
    yesterday_str = (now_tr - timedelta(days=1)).strftime("%Y%m%d")
    today_str = now_tr.strftime("%Y%m%d")
    for url in (
        f"https://site.web.api.espn.com/apis/site/v2/sports/soccer/all/scoreboard?dates={yesterday_str}-{today_str}&limit=300",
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
        poss_h, poss_a = pick(h_map, ["possessionpct", "possession"]), pick(a_map, ["possessionpct", "possession"])
        sh_h, sh_a = pick(h_map, ["totalshots", "shots"]), pick(a_map, ["totalshots", "shots"])
        sot_h, sot_a = pick(h_map, ["shotsontarget", "sog"]), pick(a_map, ["shotsontarget", "sog"])
        off_h, off_a = pick(h_map, ["shotsofftarget", "offtarget"]), pick(a_map, ["shotsofftarget", "offtarget"])
        blk_h, blk_a = pick(h_map, ["blockedshots"]), pick(a_map, ["blockedshots"])
        cor_h, cor_a = pick(h_map, ["woncorners", "corners"]), pick(a_map, ["woncorners", "corners"])
        ofs_h, ofs_a = pick(h_map, ["offsides"]), pick(a_map, ["offsides"])
        fl_h, fl_a = pick(h_map, ["foulscommitted", "fouls"]), pick(a_map, ["foulscommitted", "fouls"])
        yc_h, yc_a = pick(h_map, ["yellowcards"]), pick(a_map, ["yellowcards"])
        rc_h, rc_a = pick(h_map, ["redcards"]), pick(a_map, ["redcards"])
        sv_h, sv_a = pick(h_map, ["saves"]), pick(a_map, ["saves"])
        ps_h, ps_a = pick(h_map, ["totalpasses", "accuratepasses", "passes"]), pick(a_map, ["totalpasses", "accuratepasses", "passes"])
        pp_h, pp_a = pick(h_map, ["passpct", "passaccuracy"]), pick(a_map, ["passpct", "passaccuracy"])
        tk_h, tk_a = pick(h_map, ["totaltackles", "effectivetackles", "tackles"]), pick(a_map, ["totaltackles", "effectivetackles", "tackles"])
        int_h, int_a = pick(h_map, ["interceptions"]), pick(a_map, ["interceptions"])
        clr_h, clr_a = pick(h_map, ["totalclearance", "clearances", "effectiveclearance"]), pick(a_map, ["totalclearance", "clearances", "effectiveclearance"])
        crs_h, crs_a = pick(h_map, ["accuratecrosses", "totalcrosses", "crosses"]), pick(a_map, ["accuratecrosses", "totalcrosses", "crosses"])

        lineups_data = {"home_formation": "", "away_formation": "", "home_xi": [], "away_xi": [], "home_players": [], "away_players": []}
        try:
            pos_rank = {"G": 1, "GK": 1, "D": 2, "DF": 2, "M": 3, "MF": 3, "F": 4, "FW": 4}
            for idx_r, r_obj in enumerate((data.get("rosters") or [])[:2]):
                side_k = "home" if (r_obj.get("homeAway") == "home" or (not r_obj.get("homeAway") and idx_r == 0)) else "away"
                lineups_data[f"{side_k}_formation"] = str(r_obj.get("formation") or "")
                xi, plist = [], []
                for p_ent in (r_obj.get("roster") or []):
                    if p_ent.get("starter"):
                        ath = p_ent.get("athlete") or {}
                        full_nm = ath.get("displayName") or ath.get("shortName") or ""
                        short_nm = ath.get("shortName") or (full_nm.split()[-1] if full_nm else "")
                        js = str(p_ent.get("jersey") or "")
                        pos_abbr = str(((p_ent.get("position") or {}).get("abbreviation")) or "").upper()
                        f_place = int(p_ent.get("formationPlace") or 0)
                        if full_nm:
                            xi.append(f"{js} {full_nm}".strip())
                            plist.append({
                                "num": js,
                                "name": short_nm,
                                "full": full_nm,
                                "pos": pos_abbr,
                                "place": f_place,
                                "rank": pos_rank.get(pos_abbr, 3)
                            })
                plist.sort(key=lambda x: (x["place"] if x["place"] > 0 else 99, x["rank"]))
                lineups_data[f"{side_k}_xi"] = xi[:11]
                lineups_data[f"{side_k}_players"] = plist[:11]
        except Exception:
            pass

        gi = data.get("gameInfo") or {}
        refs = [str(rf.get("displayName") or "") for rf in (gi.get("officials") or []) if rf.get("displayName")]
        venue_name = str(((gi.get("venue") or {}).get("fullName")) or "")

        team_colors = {"home": "", "away": ""}
        try:
            for idx_t, t_obj in enumerate(teams[:2]):
                side_t = "home" if (t_obj.get("homeAway") == "home" or (not t_obj.get("homeAway") and idx_t == 0)) else "away"
                clr = str(((t_obj.get("team") or {}).get("color")) or "").strip()
                if clr and not clr.startswith("#"):
                    clr = "#" + clr
                if clr:
                    team_colors[side_t] = clr
        except Exception:
            pass

        h2h_list = []
        try:
            for grp in (data.get("headToHeadGames") or []):
                for ev_g in (grp.get("events") or [])[:6]:
                    comp_g = (ev_g.get("competitions") or [{}])[0]
                    comps_g = comp_g.get("competitors") or []
                    if len(comps_g) >= 2:
                        c0, c1 = comps_g[0], comps_g[1]
                        h2h_list.append({
                            "date": str(ev_g.get("date") or "")[:10],
                            "home": str(((c0.get("team") or {}).get("shortDisplayName") or (c0.get("team") or {}).get("displayName") or "")),
                            "away": str(((c1.get("team") or {}).get("shortDisplayName") or (c1.get("team") or {}).get("displayName") or "")),
                            "h_score": str(c0.get("score") or "0"),
                            "a_score": str(c1.get("score") or "0")
                        })
        except Exception:
            pass

        standings_rows = []
        try:
            st_groups = data.get("standings") or []
            entries = []
            if isinstance(st_groups, list) and st_groups:
                g0 = st_groups[0]
                entries = (((g0.get("standings") or {}).get("entries")) or g0.get("entries") or [])
            for ent in entries[:12]:
                t_inf = ent.get("team") or {}
                s_map = {str(s.get("name") or s.get("abbreviation") or "").lower(): str(s.get("displayValue") or s.get("value") or "") for s in (ent.get("stats") or [])}
                standings_rows.append({
                    "rank": s_map.get("rank") or s_map.get("playoffseed") or "",
                    "team": str(t_inf.get("shortDisplayName") or t_inf.get("displayName") or ""),
                    "gp": s_map.get("gamesplayed") or s_map.get("gp") or "-",
                    "w": s_map.get("wins") or s_map.get("w") or "0",
                    "d": s_map.get("ties") or s_map.get("d") or "0",
                    "l": s_map.get("losses") or s_map.get("l") or "0",
                    "gd": s_map.get("pointdifferential") or s_map.get("gd") or "0",
                    "pts": s_map.get("points") or s_map.get("pts") or "0"
                })
        except Exception:
            pass

        iy_skor = ""
        try:
            h_comps = ((data.get("header") or {}).get("competitions") or [{}])[0].get("competitors") or []
            hc = next((c for c in h_comps if c.get("homeAway") == "home"), h_comps[0] if len(h_comps) >= 2 else {})
            ac = next((c for c in h_comps if c.get("homeAway") == "away"), h_comps[1] if len(h_comps) >= 2 else {})
            hls = hc.get("linescores") or []
            als = ac.get("linescores") or []
            if hls and als and "value" in hls[0] and "value" in als[0]:
                iy_skor = f"{int(float(hls[0]['value']))}-{int(float(als[0]['value']))}"
            else:
                h_id = str((hc.get("team") or {}).get("id") or "")
                a_id = str((ac.get("team") or {}).get("id") or "")
                hg_1, ag_1 = 0, 0
                found_goal = False
                for ev_g in (data.get("keyEvents") or []):
                    t_txt = str((ev_g.get("type") or {}).get("text") or "").lower()
                    if "goal" in t_txt and "disallowed" not in t_txt:
                        found_goal = True
                        per = int(((ev_g.get("period") or {}).get("number")) or 0)
                        clk = str((ev_g.get("clock") or {}).get("displayValue") or "")
                        m_min = re.match(r"(\d+)", clk)
                        minute = int(m_min.group(1)) if m_min else 99
                        if per == 1 or (per == 0 and minute <= 45):
                            tid = str((ev_g.get("team") or {}).get("id") or "")
                            if tid == h_id:
                                hg_1 += 1
                            elif tid == a_id:
                                ag_1 += 1
                if found_goal:
                    iy_skor = f"{hg_1}-{ag_1}"
        except Exception:
            iy_skor = ""

        xg_pair = [xg_h or "0.00", xg_a or "0.00"] if (xg_h != "" or xg_a != "") else None
        return {
            "kaynak": "espn_summary",
            "iy_skor": iy_skor,
            "xg_home": xg_h if xg_h != "" else None,
            "xg_away": xg_a if xg_a != "" else None,
            "possession_home": poss_h,
            "possession_away": poss_a,
            "shots_home": sh_h,
            "shots_away": sh_a,
            "shots_on_target_home": sot_h,
            "shots_on_target_away": sot_a,
            "corners_home": cor_h,
            "corners_away": cor_a,
            "fouls_home": fl_h,
            "fouls_away": fl_a,
            "yellow_cards_home": yc_h,
            "yellow_cards_away": yc_a,
            "red_cards_home": rc_h,
            "red_cards_away": rc_a,
            "stats": {
                "xg": xg_pair,
                "possession": [poss_h, poss_a],
                "shots": [sh_h, sh_a],
                "shotsOnTarget": [sot_h, sot_a],
                "shotsOffTarget": [off_h, off_a],
                "blockedShots": [blk_h, blk_a],
                "corners": [cor_h, cor_a],
                "offsides": [ofs_h, ofs_a],
                "fouls": [fl_h, fl_a],
                "yellowCards": [yc_h, yc_a],
                "redCards": [rc_h, rc_a],
                "saves": [sv_h, sv_a],
                "passes": [ps_h, ps_a],
                "passPct": [pp_h, pp_a],
                "tackles": [tk_h, tk_a],
                "interceptions": [int_h, int_a],
                "clearances": [clr_h, clr_a],
                "crosses": [crs_h, crs_a],
            },
            "lineups": lineups_data,
            "referee": refs[0] if refs else "",
            "venue": venue_name,
            "teamColors": team_colors,
            "h2h": h2h_list,
            "standings": standings_rows,
        }
    return None


def load_bulten_index():
    b_file = Path(__file__).resolve().parent / "gunluk_bulten.json"
    idx = {}
    if not b_file.exists():
        return idx
    try:
        rows = json.loads(b_file.read_text(encoding="utf-8", errors="ignore"))
        if isinstance(rows, list):
            for r in rows:
                k = f"{norm_team(r.get('ev_sahibi', ''))}_{norm_team(r.get('deplasman', ''))}"
                if k != "_":
                    idx[k] = r
    except Exception:
        pass
    return idx


def build_inplay_xg_signals(matches):
    signals = []
    for m in (matches or []):
        if not isinstance(m, dict):
            continue
        an_wrap = m.get("analyzed")
        if not isinstance(an_wrap, dict):
            continue
        an = an_wrap.get("analiz") if isinstance(an_wrap.get("analiz"), dict) else an_wrap
        probs = an.get("probabilities") if isinstance(an.get("probabilities"), dict) else {}

        dk_raw = str(m.get("dakika") or "").strip().upper()
        if dk_raw == "HT":
            minute = 45
        else:
            m_num = re.match(r"(\d+)", dk_raw)
            minute = int(m_num.group(1)) if m_num else 0
        if minute < 45 or minute > 85:
            continue

        try:
            ev_s = int(m.get("ev_skor") or 0)
            dep_s = int(m.get("dep_skor") or 0)
        except Exception:
            continue
        tot_g = ev_s + dep_s

        h_xg = float(an.get("home_xg") or 0)
        a_xg = float(an.get("away_xg") or 0)
        tot_xg = float(an.get("toplam_xg") or (h_xg + a_xg) or 0)
        ms1 = float(probs.get("MS1") or an.get("ms1_olasilik") or 0)
        ms2 = float(probs.get("MS2") or an.get("ms2_olasilik") or 0)
        o25 = float(probs.get("Over_2_5") or an.get("ust_25_olasilik") or 0)
        kg = float(probs.get("KG_Var") or an.get("kg_var_olasilik") or 0)

        tag = ""
        reason = ""
        if tot_xg >= 2.75 and o25 >= 62 and 45 <= minute <= 75 and tot_g <= 1:
            tag = "Geç Gol & Üst Baskısı"
            reason = f"Maç öncesi {tot_xg:.2f} xG (2.5 Üst %{o25:.0f}) beklentisine rağmen skor {ev_s}-{dep_s}"
        elif ((ms1 >= 65 and h_xg >= 1.80 and ev_s <= dep_s) or (ms2 >= 65 and a_xg >= 1.80 and dep_s <= ev_s)) and 50 <= minute <= 80:
            fav = m.get("ev_sahibi") if ms1 >= ms2 else m.get("deplasman")
            fav_p = max(ms1, ms2)
            tag = "Gerideki Güçlü Favori"
            reason = f"%{fav_p:.0f} kazanma olasılıklı {fav} {dk_raw} itibarıyla üstünlüğü alamadı ({ev_s}-{dep_s})"
        elif kg >= 65 and minute >= 55 and ((ev_s >= 1 and dep_s == 0) or (dep_s >= 1 and ev_s == 0)):
            tag = "Geciken KG Var Sinyali"
            reason = f"KG Var %{kg:.0f} beklentisi varken {dk_raw} skor {ev_s}-{dep_s}"

        if tag:
            signals.append({
                "ev_sahibi": m.get("ev_sahibi"),
                "deplasman": m.get("deplasman"),
                "lig": m.get("lig"),
                "dakika": m.get("dakika"),
                "skor": f"{ev_s}-{dep_s}",
                "toplam_xg": round(tot_xg, 2),
                "tag": tag,
                "reason": reason,
            })
    return signals


def run_once():
    matches = collect_espn_live_matches()
    bulten_idx = load_bulten_index()
    stats_map = {}

    def enrich(m):
        st = fetch_espn_summary_stats(m.get("espnEventId", ""), m.get("leagueSlug", "all"))
        return m, st

    with ThreadPoolExecutor(max_workers=10) as ex:
        for m, st in ex.map(enrich, matches[:60]):
            key = f"{norm_team(m.get('ev_sahibi', ''))}_{norm_team(m.get('deplasman', ''))}"
            if key in bulten_idx and not m.get("analyzed"):
                m["analyzed"] = bulten_idx[key]
            if st:
                m["live_stats"] = st
                stats_map[key] = {
                    "home": m.get("ev_sahibi"),
                    "away": m.get("deplasman"),
                    "dakika": m.get("dakika"),
                    "ev_skor": m.get("ev_skor"),
                    "dep_skor": m.get("dep_skor"),
                    **st,
                }

    payload = {
        "source": "espn",
        "updated_at": datetime.now(timezone(timedelta(hours=3))).strftime("%Y-%m-%d %H:%M:%S"),
        "timestamp": int(time.time()),
        "count": len(matches),
        "stats_count": len(stats_map),
        "radar_sinyalleri": build_inplay_xg_signals(matches),
        "matches": matches,
        "stats_map": stats_map,
        "stats_by_match": stats_map,
    }
    OUT_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        prune_expired_radar_articles(matches)
    except Exception:
        pass
    print(f"[ESPN] canli_veri.json -> {len(matches)} canli mac, {len(stats_map)} mac istatistik")


if __name__ == "__main__":
    run_once()


def prune_expired_radar_articles(live_matches=None):
    import json
    from pathlib import Path
    from datetime import datetime, timezone, timedelta
    hab_path = Path("haberler.json")
    if not hab_path.exists():
        return
    try:
        data = json.loads(hab_path.read_text(encoding="utf-8"))
    except Exception:
        return
    articles = data.get("articles") if isinstance(data, dict) else (data if isinstance(data, list) else None)
    if not isinstance(articles, list):
        return
    tr_tz = timezone(timedelta(hours=3))
    now_tr = datetime.now(tr_tz)
    played_pairs = set()
    for m in (live_matches or []):
        if not isinstance(m, dict):
            continue
        st = str(m.get("durum") or m.get("status") or "").lower()
        if st in ("in", "live", "post", "ft", "ms", "finished", "oynaniyor", "bitti"):
            ev_k = str(m.get("ev_ad") or m.get("home") or "").strip().lower()
            dep_k = str(m.get("dep_ad") or m.get("away") or "").strip().lower()
            if ev_k and dep_k:
                played_pairs.add((ev_k, dep_k))
    kept = []
    removed = 0
    for art in articles:
        if not isinstance(art, dict):
            kept.append(art)
            continue
        is_radar = bool(art.get("is_radar") or "Analiz Radarı" in str(art.get("source") or "") or "Analiz Radarı" in str(art.get("title") or ""))
        if not is_radar:
            kept.append(art)
            continue
        ma = art.get("match_analysis") or {}
        ev_k = str(ma.get("ev") or "").strip().lower()
        dep_k = str(ma.get("dep") or "").strip().lower()
        if (ev_k, dep_k) in played_pairs:
            removed += 1
            continue
        ts_raw = str(ma.get("tarih_saat") or "").strip()
        expired = False
        if ts_raw:
            try:
                clean = ts_raw.replace("T", " ").replace("Z", "+00:00")
                if "+" in clean[10:] or "-" in clean[10:]:
                    dt = datetime.fromisoformat(clean).astimezone(tr_tz)
                else:
                    dt = datetime.strptime(clean[:16], "%Y-%m-%d %H:%M").replace(tzinfo=tr_tz)
                if dt <= now_tr:
                    expired = True
            except Exception:
                pass
        if expired:
            removed += 1
        else:
            kept.append(art)
    if removed:
        if isinstance(data, dict):
            data["articles"] = kept
        else:
            data = kept
        hab_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[OK] haberler.json icinden {removed} adet oynanmis/saati gecmis radar karti silindi")

    try:
        prune_expired_radar_articles()
    except Exception as _e:
        print("[UYARI] radar temizlik hatasi:", _e)
