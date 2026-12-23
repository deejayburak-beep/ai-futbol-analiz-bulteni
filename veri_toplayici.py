import json
import time
import difflib
import requests
from pathlib import Path
from datetime import datetime, timezone

SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})

# Katalogdaki sport_key -> ESPN lig kodu eşlemesi (API anahtarı gerektirmez)
ESPN_LEAGUE_MAP = {
    "soccer_turkey_super_league": "tur.1",
    "soccer_epl": "eng.1",
    "soccer_efl_champ": "eng.2",
    "soccer_england_league1": "eng.3",
    "soccer_england_league2": "eng.4",
    "soccer_fa_cup": "eng.fa",
    "soccer_england_efl_cup": "eng.league_cup",
    "soccer_england_efl_trophy": "eng.trophy",
    "soccer_spain_la_liga": "esp.1",
    "soccer_spain_segunda_division": "esp.2",
    "soccer_spain_copa_del_rey": "esp.copa_del_rey",
    "soccer_italy_serie_a": "ita.1",
    "soccer_italy_serie_b": "ita.2",
    "soccer_italy_coppa_italia": "ita.coppa_italia",
    "soccer_italy_super_cup": "ita.super_cup",
    "soccer_germany_bundesliga": "ger.1",
    "soccer_germany_bundesliga2": "ger.2",
    "soccer_germany_liga3": "ger.3",
    "soccer_germany_dfb_pokal": "ger.dfb_pokal",
        "soccer_england_wsl": "eng.w.1",
    "soccer_england_fa_cup_women": "eng.w.fa",
    "soccer_spain_liga_f": "esp.w.1",
    "soccer_france_premiere_ligue_women": "fra.w.1",
    "soccer_germany_bundesliga_women": "ger.w.1",
    "soccer_italy_serie_a_women": "ita.w.1",
    "soccer_netherlands_eredivisie_women": "ned.w.1",
    "soccer_usa_nwsl": "usa.nwsl",
    "soccer_mexico_ligamx_women": "mex.w.1",
    "soccer_france_ligue_one": "fra.1",
    "soccer_france_ligue_two": "fra.2",
    "soccer_france_coupe_de_france": "fra.coupe_de_france",
    "soccer_netherlands_eredivisie": "ned.1",
    "soccer_portugal_primeira_liga": "por.1",
    "soccer_belgium_first_div": "bel.1",
    "soccer_spl": "sco.1",
    "soccer_austria_bundesliga": "aut.1",
    "soccer_switzerland_superleague": "sui.1",
    "soccer_greece_super_league": "gre.1",
    "soccer_russia_premier_league": "rus.1",
    "soccer_denmark_superliga": "den.1",
    "soccer_norway_eliteserien": "nor.1",
    "soccer_sweden_allsvenskan": "swe.1",
    "soccer_sweden_superettan": "swe.2",
    "soccer_poland_ekstraklasa": "pol.1",
    "soccer_finland_veikkausliiga": "fin.1",
    "soccer_league_of_ireland": "irl.1",
    "soccer_brazil_campeonato": "bra.1",
    "soccer_brazil_serie_b": "bra.2",
    "soccer_argentina_primera_division": "arg.1",
    "soccer_chile_campeonato": "chi.1",
    "soccer_mexico_ligamx": "mex.1",
    "soccer_usa_mls": "usa.1",
    "soccer_saudi_arabia_pro_league": "ksa.1",
    "soccer_japan_j_league": "jpn.1",
    "soccer_korea_kleague1": "kor.1",
    "soccer_china_superleague": "chn.1",
    "soccer_australia_aleague": "aus.1",
    "soccer_uefa_champs_league": "uefa.champions",
    "soccer_uefa_champs_league_qualification": "uefa.champions_qual",
    "soccer_uefa_champs_league_women": "uefa.wchampions",
    "soccer_uefa_europa_league": "uefa.europa",
    "soccer_uefa_europa_conference_league": "uefa.europa.conf",
    "soccer_uefa_nations_league": "uefa.nations",
    "soccer_uefa_european_championship": "uefa.euro",
    "soccer_uefa_euro_qualification": "uefa.euroq",
    "soccer_africa_cup_of_nations": "caf.nations",
    "soccer_concacaf_gold_cup": "concacaf.gold",
    "soccer_concacaf_leagues_cup": "concacaf.leagues.cup",
    "soccer_conmebol_copa_america": "conmebol.america",
    "soccer_conmebol_copa_libertadores": "conmebol.libertadores",
    "soccer_conmebol_copa_sudamericana": "conmebol.sudamericana",
    "soccer_fifa_club_world_cup": "fifa.cwc",
    "soccer_fifa_world_cup": "fifa.world",
    "soccer_fifa_world_cup_qualifiers_europe": "fifa.worldq.uefa",
    "soccer_fifa_world_cup_qualifiers_south_america": "fifa.worldq.conmebol",
    "soccer_fifa_world_cup_womens": "fifa.wwc",
    "soccer_scottish_championship": "sco.2",
    "soccer_netherlands_eerste_divisie": "ned.2",
    "soccer_england_national_league": "eng.5",
    "soccer_netherlands_knvb_cup": "ned.cup",
    "soccer_portugal_taca_de_portugal": "por.taca.portugal",
    "soccer_saudi_kings_cup": "ksa.kings.cup",
    "soccer_brazil_copa_do_brasil": "bra.copa_do_brazil",
    "soccer_argentina_copa_argentina": "arg.copa",
    "soccer_colombia_copa_colombia": "col.copa",
    "soccer_chile_copa_chile": "chi.copa_chi",
    "soccer_usa_open_cup": "usa.open",
    "soccer_scotland_scottish_cup": "sco.tennents",
    "soccer_scotland_league_cup": "sco.cis",
    "soccer_scotland_challenge_cup": "sco.challenge",
    "soccer_spain_super_cup": "esp.super_cup",
    "soccer_germany_super_cup": "ger.super_cup",
    "soccer_france_super_cup": "fra.super_cup",
    "soccer_netherlands_super_cup": "ned.supercup",
    "soccer_england_community_shield": "eng.charity",
    "soccer_uefa_super_cup": "uefa.super_cup",
    "soccer_colombia_primera_a": "col.1",
    "soccer_uruguay_primera_division": "uru.1",
    "soccer_paraguay_primera_division": "par.1",
    "soccer_peru_liga_1": "per.1",
    "soccer_ecuador_ligapro": "ecu.1",
    "soccer_bolivia_division_profesional": "bol.1",
    "soccer_venezuela_primera_division": "ven.1",
    "soccer_argentina_primera_nacional": "arg.2",
    "soccer_uruguay_segunda_division": "uru.2",
    "soccer_mexico_liga_expansion": "mex.2",
    "soccer_usa_usl_championship": "usa.usl.1",
    "soccer_costa_rica_primera_division": "crc.1",
    "soccer_guatemala_liga_nacional": "gua.1",
    "soccer_honduras_liga_nacional": "hon.1",
    "soccer_el_salvador_primera_division": "slv.1",
    "soccer_india_super_league": "ind.1",
    "soccer_south_africa_premiership": "rsa.1",
    "soccer_afc_champions_league": "afc.champions",
    "soccer_afc_asian_cup": "afc.asian.cup",
    "soccer_caf_champions_league": "caf.champions",
    "soccer_concacaf_champions_cup": "concacaf.champions",
    "soccer_concacaf_nations_league": "concacaf.nations.league",
    "soccer_uefa_europa_league_qual": "uefa.europa_qual",
    "soccer_uefa_conf_league_qual": "uefa.europa.conf_qual",
    "soccer_fifa_wcq_afc": "fifa.worldq.afc",
    "soccer_fifa_wcq_caf": "fifa.worldq.caf",
    "soccer_fifa_wcq_concacaf": "fifa.worldq.concacaf",
}


def fetch_standings_and_league_info(espn_code: str) -> dict | None:
    url = f"https://site.api.espn.com/apis/v2/sports/soccer/{espn_code}/standings"
    try:
        res = SESSION.get(url, timeout=12)
        if res.status_code != 200:
            return None
        data = res.json()
    except Exception:
        return None

    league_info = {
        "espn_code": espn_code,
        "name": data.get("name", ""),
        "short_name": data.get("shortName", ""),
        "season": data.get("season", {}).get("displayName", ""),
    }

    groups = []
    children = data.get("children", [])
    if not children and "standings" in data:
        children = [{"name": league_info["name"], "standings": data["standings"]}]

    for grp in children:
        entries = grp.get("standings", {}).get("entries", [])
        table = []
        for idx, ent in enumerate(entries, 1):
            team = ent.get("team", {})
            def _nval(v):
                if v is None or isinstance(v, bool):
                    return None
                if isinstance(v, (int, float)):
                    return int(v)
                st = str(v).strip()
                if not st or st in {"-", "—", "N/A", "na", "null", "None"}:
                    return None
                try:
                    return int(float(st))
                except ValueError:
                    return None

            stats_map = {
                s["name"]: (s.get("value") if s.get("value") is not None else s.get("displayValue"))
                for s in ent.get("stats", [])
                if s.get("name")
            }
            logos = team.get("logos", [])
            o_val = _nval(stats_map.get("gamesPlayed"))
            g_val = _nval(stats_map.get("wins"))
            b_val = _nval(stats_map.get("ties"))
            m_val = _nval(stats_map.get("losses"))
            ag_val = _nval(stats_map.get("pointsFor"))
            yg_val = _nval(stats_map.get("pointsAgainst"))
            av_raw = _nval(stats_map.get("pointDifferential"))
            p_raw = _nval(stats_map.get("points"))
            av_val = av_raw if av_raw is not None else ((ag_val - yg_val) if ag_val is not None and yg_val is not None else None)
            p_val = p_raw if p_raw is not None else ((g_val * 3 + (b_val or 0)) if g_val is not None else None)
            sira_raw = _nval(stats_map.get("rank"))
            table.append({
                "sira": sira_raw if sira_raw is not None else idx,
                "team_id": str(team.get("id", "")),
                "takim": team.get("displayName", ""),
                "kisa_ad": team.get("abbreviation", ""),
                "logo": logos[0]["href"] if logos else "",
                "O": o_val,
                "G": g_val,
                "B": b_val,
                "M": m_val,
                "AG": ag_val,
                "YG": yg_val,
                "AV": av_val,
                "P": p_val,
            })
        table.sort(key=lambda x: (x["sira"], -x["P"], -x["AV"]))
        if table:
            groups.append({
                "grup_adi": grp.get("name", "Genel"),
                "tablo": table,
            })

    if not groups:
        return None

    return {"lig_bilgisi": league_info, "gruplar": groups}


def fetch_teams_and_rosters(espn_code: str, fetch_rosters: bool = True) -> dict:
    url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{espn_code}/teams"
    teams_out = {}
    try:
        res = SESSION.get(url, params={"limit": 100}, timeout=12)
        if res.status_code != 200:
            return teams_out
        sports = res.json().get("sports", [])
        leagues = sports[0].get("leagues", []) if sports else []
        raw_teams = leagues[0].get("teams", []) if leagues else []
    except Exception:
        return teams_out

    for item in raw_teams:
        t = item.get("team", {})
        tid = str(t.get("id", ""))
        if not tid:
            continue
        logos = t.get("logos", [])
        venue = t.get("venue", {})
        team_record = {
            "team_id": tid,
            "ad": t.get("displayName", ""),
            "kisa_ad": t.get("abbreviation", ""),
            "renk": t.get("color", ""),
            "logo": logos[0]["href"] if logos else "",
            "stadyum": venue.get("fullName", ""),
            "sehir": venue.get("address", {}).get("city", ""),
            "kadro": [],
        }

        if fetch_rosters:
            r_url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{espn_code}/teams/{tid}/roster"
            try:
                r_res = SESSION.get(r_url, timeout=10)
                if r_res.status_code == 200:
                    athletes = r_res.json().get("athletes", [])
                    for ath in athletes:
                        pos = ath.get("position", {})
                        team_record["kadro"].append({
                            "id": str(ath.get("id", "")),
                            "ad": ath.get("displayName", ""),
                            "forma_no": ath.get("jersey", "-"),
                            "mevki": pos.get("displayName", pos.get("abbreviation", "-")),
                            "mevki_kisa": pos.get("abbreviation", "-"),
                            "yas": ath.get("age", "-"),
                            "uyruk": ath.get("citizenship", "-"),
                            "durum": ath.get("status", {}).get("name", "Active"),
                        })
                time.sleep(0.08)
            except Exception:
                pass

        teams_out[tid] = team_record

    return teams_out


def run_collector():
    bulten_p = Path("gunluk_bulten.json")
    active_keys = set()
    if bulten_p.exists():
        bulten = json.loads(bulten_p.read_text(encoding="utf-8"))
        active_keys = {m.get("sport_key") for m in bulten if m.get("sport_key") in ESPN_LEAGUE_MAP}

    # Aktif bultende maci olan ligler + Turkiye Super Lig + UEFA kupalari oncelikli cekilir
    priority_keys = active_keys | {
        "soccer_turkey_super_league", "soccer_italy_super_cup",
        "soccer_uefa_champs_league",
        "soccer_uefa_europa_league",
        "soccer_uefa_europa_conference_league",
    }

    standings_db = {}
    teams_db = {}

    print(f"0 Kredi ile {len(priority_keys)} aktif lig/kupa icin puan durumu, takim ve kadro verisi cekiliyor...\n")
    for sk in sorted(priority_keys):
        code = ESPN_LEAGUE_MAP.get(sk)
        if not code:
            continue
        st = fetch_standings_and_league_info(code)
        if st:
            standings_db[sk] = st
            team_cnt = sum(len(g["tablo"]) for g in st["gruplar"])
            print(f"[OK] Puan Durumu: {sk:38s} ({code}) -> {team_cnt} takim")
        else:
            print(f"[--] Puan Durumu Yok (Kupa/Eleme): {sk:25s} ({code})")

        t_map = fetch_teams_and_rosters(code, fetch_rosters=True)
        if t_map:
            teams_db[sk] = t_map
            player_cnt = sum(len(v["kadro"]) for v in t_map.values())
            print(f"     Takim & Kadro: {len(t_map)} takim, {player_cnt} oyuncu")

    meta_header = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "source": "ESPN Free Public Endpoints (0 API Credits)",
    }

    existing_st = {}
    if Path("lig_puan_durumlari.json").exists():
        try:
            existing_st = json.loads(Path("lig_puan_durumlari.json").read_text(encoding="utf-8")).get("ligler") or {}
        except Exception:
            existing_st = {}
    existing_st.update(standings_db)
    Path("lig_puan_durumlari.json").write_text(
        json.dumps({"meta": meta_header, "ligler": existing_st}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    existing_tm = {}
    if Path("takim_kadrolari.json").exists():
        try:
            existing_tm = json.loads(Path("takim_kadrolari.json").read_text(encoding="utf-8")).get("lig_takimlari") or {}
        except Exception:
            existing_tm = {}
    existing_tm.update(teams_db)
    Path("takim_kadrolari.json").write_text(
        json.dumps({"meta": meta_header, "lig_takimlari": existing_tm}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    fixtures_db = {}
    for sk, code in ESPN_LEAGUE_MAP.items():
        if sk in priority_keys:
            fx_list = fetch_league_fixtures(code)
            if fx_list:
                fixtures_db[sk] = fx_list

    existing_fx_doc = {}
    if Path("lig_fiksturleri.json").exists():
        try:
            existing_fx_doc = json.loads(Path("lig_fiksturleri.json").read_text(encoding="utf-8"))
        except Exception:
            existing_fx_doc = {}
    merged_fx = {}
    if isinstance(existing_fx_doc.get("fiksturler"), dict):
        merged_fx.update(existing_fx_doc["fiksturler"])
    if isinstance(existing_fx_doc.get("ligler"), dict):
        merged_fx.update(existing_fx_doc["ligler"])
    merged_fx.update(fixtures_db)
    Path("lig_fiksturleri.json").write_text(
        json.dumps({"meta": meta_header, "ligler": merged_fx, "fiksturler": merged_fx}, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )
    print(f"\nTAMAMLANDI: lig_puan_durumlari.json ({len(standings_db)} lig), takim_kadrolari.json ({len(teams_db)} lig) ve lig_fiksturleri.json ({len(fixtures_db)} lig) olusturuldu.")




def fetch_league_fixtures(espn_code: str) -> list:
    from datetime import timedelta
    TR_TZ = timezone(timedelta(hours=3))
    now_utc = datetime.now(timezone.utc)
    url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{espn_code}/scoreboard"

    # Oncelik: parametresiz guncel scoreboard + son 7 / gelecek 3 gun tekil tarihler (HTTP 400 uretmez)
    queries = [None] + [
        {"dates": (now_utc + timedelta(days=offset)).strftime("%Y%m%d")}
        for offset in range(-7, 4)
    ]

    by_event = {}
    for params in queries:
        try:
            res = SESSION.get(url, params=params, timeout=12)
            if res.status_code != 200:
                continue
            events = res.json().get("events", [])
        except Exception:
            continue

        for ev in events:
            comp = (ev.get("competitions") or [{}])[0]
            competitors = comp.get("competitors") or []
            if len(competitors) < 2:
                continue
            home_c = next((c for c in competitors if c.get("homeAway") == "home"), competitors[0])
            away_c = next((c for c in competitors if c.get("homeAway") == "away"), competitors[1])
            date_raw = ev.get("date", "")
            tarih_tr, ts_val = "", 0
            if date_raw:
                try:
                    dt_utc = datetime.fromisoformat(date_raw.replace("Z", "+00:00"))
                    ts_val = int(dt_utc.timestamp())
                    tarih_tr = dt_utc.astimezone(TR_TZ).strftime("%Y-%m-%d %H:%M")
                except Exception:
                    tarih_tr = date_raw[:16].replace("T", " ")

            status_obj = ev.get("status", {}).get("type", {})
            raw_state = str(status_obj.get("state", "pre")).lower()
            completed = bool(status_obj.get("completed"))
            state = "post" if (completed or raw_state == "post") else ("in" if raw_state == "in" else "pre")

            h_lines = home_c.get("linescores") or []
            a_lines = away_c.get("linescores") or []
            iy_skor = ""
            if state != "pre" and h_lines and a_lines and "value" in h_lines[0] and "value" in a_lines[0]:
                try:
                    iy_skor = f"{int(h_lines[0]['value'])}-{int(a_lines[0]['value'])}"
                except Exception:
                    iy_skor = ""

            home_team = home_c.get("team", {})
            away_team = away_c.get("team", {})
            h_logos = home_team.get("logos") or ([home_team["logo"]] if home_team.get("logo") else [])
            a_logos = away_team.get("logos") or ([away_team["logo"]] if away_team.get("logo") else [])

            ev_sc = "-"
            dep_sc = "-"
            if state != "pre":
                hs_raw = home_c.get("score")
                as_raw = away_c.get("score")
                if hs_raw is not None and str(hs_raw).strip() != "":
                    ev_sc = str(hs_raw).strip()
                if as_raw is not None and str(as_raw).strip() != "":
                    dep_sc = str(as_raw).strip()

            eid = str(ev.get("id", "")).strip()
            rec = {
                "event_id": eid,
                "ts": ts_val,
                "tarih_saat": tarih_tr,
                "durum": state,
                "durum_metin": "" if state == "post" else status_obj.get("shortDetail", ""),
                "ev_id": str(home_team.get("id", "")),
                "ev_ad": home_team.get("displayName", ""),
                "ev_logo": h_logos[0]["href"] if h_logos and isinstance(h_logos[0], dict) else (h_logos[0] if h_logos else ""),
                "ev_skor": ev_sc,
                "dep_id": str(away_team.get("id", "")),
                "dep_ad": away_team.get("displayName", ""),
                "dep_logo": a_logos[0]["href"] if a_logos and isinstance(a_logos[0], dict) else (a_logos[0] if a_logos else ""),
                "dep_skor": dep_sc,
                "iy_skor": iy_skor,
            }
            key = eid or f"{rec['ev_ad']}|{rec['dep_ad']}|{rec['tarih_saat'][:10]}"
            by_event[key] = rec

    out = list(by_event.values())
    out.sort(key=lambda x: x["ts"])
    return out


if __name__ == "__main__":
    run_collector()
