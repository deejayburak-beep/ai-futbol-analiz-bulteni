import json
import re
from datetime import datetime, timezone
from pathlib import Path

SPORT_KEY_TR = {
    "soccer_turkey_super_league": ("Türkiye", "Süper Lig"),
    "soccer_turkey_1_lig": ("Türkiye", "1. Lig"),
    "soccer_epl": ("İngiltere", "Premier League"),
    "soccer_efl_champ": ("İngiltere", "Championship"),
    "soccer_england_league1": ("İngiltere", "League One"),
    "soccer_england_league2": ("İngiltere", "League Two"),
    "soccer_spain_la_liga": ("İspanya", "LaLiga"),
    "soccer_spain_segunda_division": ("İspanya", "LaLiga 2"),
    "soccer_italy_serie_a": ("İtalya", "Serie A"),
    "soccer_italy_serie_b": ("İtalya", "Serie B"),
    "soccer_germany_bundesliga": ("Almanya", "Bundesliga"),
    "soccer_germany_bundesliga2": ("Almanya", "2. Bundesliga"),
    "soccer_france_ligue_one": ("Fransa", "Ligue 1"),
    "soccer_france_ligue_two": ("Fransa", "Ligue 2"),
    "soccer_netherlands_eredivisie": ("Hollanda", "Eredivisie"),
    "soccer_portugal_primeira_liga": ("Portekiz", "Primeira Liga"),
    "soccer_belgium_first_div": ("Belçika", "Pro League"),
    "soccer_spl": ("İskoçya", "Premiership"),
    "soccer_scotland_premiership": ("İskoçya", "Premiership"),
    "soccer_brazil_campeonato": ("Brezilya", "Série A"),
    "soccer_argentina_primera_division": ("Arjantin", "Liga Profesional"),
    "soccer_usa_mls": ("ABD", "MLS"),
    "soccer_saudi_arabia_pro_league": ("Suudi Arabistan", "Pro League"),
    "soccer_greece_super_league": ("Yunanistan", "Super League"),
    "soccer_austria_bundesliga": ("Avusturya", "Bundesliga"),
    "soccer_switzerland_superleague": ("İsviçre", "Super League"),
    "soccer_denmark_superliga": ("Danimarka", "Superliga"),
    "soccer_sweden_allsvenskan": ("İsveç", "Allsvenskan"),
    "soccer_norway_eliteserien": ("Norveç", "Eliteserien"),
        "soccer_england_wsl": ("İngiltere", "WSL (Kadınlar Süper Ligi)"),
    "soccer_england_fa_cup_women": ("İngiltere", "Kadınlar FA Cup"),
    "soccer_spain_liga_f": ("İspanya", "Liga F (Kadınlar)"),
    "soccer_france_premiere_ligue_women": ("Fransa", "Première Ligue (Kadınlar)"),
    "soccer_germany_bundesliga_women": ("Almanya", "Frauen-Bundesliga (Kadınlar)"),
    "soccer_italy_serie_a_women": ("İtalya", "Serie A Femminile (Kadınlar)"),
    "soccer_netherlands_eredivisie_women": ("Hollanda", "Vrouwen Eredivisie (Kadınlar)"),
    "soccer_usa_nwsl": ("ABD", "NWSL (Kadınlar)"),
    "soccer_mexico_ligamx_women": ("Meksika", "Liga MX Femenil (Kadınlar)"),
    "soccer_uefa_champs_league_women": ("Avrupa", "UEFA Kadınlar Şampiyonlar Ligi"),
    "soccer_fifa_world_cup_womens": ("Dünya", "FIFA Kadınlar Dünya Kupası"),
    "soccer_poland_ekstraklasa": ("Polonya", "Ekstraklasa"),
}

LEAGUE_TITLE_TO_SK = {
    "super lig": ("Türkiye", "Süper Lig", "soccer_turkey_super_league"),
    "turkish super lig": ("Türkiye", "Süper Lig", "soccer_turkey_super_league"),
    "1. lig": ("Türkiye", "1. Lig", "soccer_turkey_1_lig"),
    "premier league": ("İngiltere", "Premier League", "soccer_epl"),
    "championship": ("İngiltere", "Championship", "soccer_efl_champ"),
    "laliga": ("İspanya", "LaLiga", "soccer_spain_la_liga"),
    "la liga": ("İspanya", "LaLiga", "soccer_spain_la_liga"),
    "serie a": ("İtalya", "Serie A", "soccer_italy_serie_a"),
    "bundesliga": ("Almanya", "Bundesliga", "soccer_germany_bundesliga"),
    "ligue 1": ("Fransa", "Ligue 1", "soccer_france_ligue_one"),
    "eredivisie": ("Hollanda", "Eredivisie", "soccer_netherlands_eredivisie"),
    "primeira liga": ("Portekiz", "Primeira Liga", "soccer_portugal_primeira_liga"),
    "pro league": ("Belçika", "Pro League", "soccer_belgium_first_div"),
    "premiership": ("İskoçya", "Premiership", "soccer_scotland_premiership"),
    "mls": ("ABD", "MLS", "soccer_usa_mls"),
    "major league soccer": ("ABD", "MLS", "soccer_usa_mls"),
}


WOMEN_RE = re.compile(r"\b(women|women's|womens|wsl|femin|kadin|kadın|bayan)\b", re.I)

def is_women_text(*parts) -> bool:
    blob = " ".join(str(x or "") for x in parts)
    return bool(WOMEN_RE.search(blob))


def norm_key(name: str) -> str:
    s = str(name or "").lower().strip()
    s = (s.replace("ı", "i").replace("ğ", "g").replace("ü", "u")
          .replace("ş", "s").replace("ö", "o").replace("ç", "c"))
    s = re.sub(r"\([^)]*\)", " ", s)
    for tok in [" fc", " cf", " afc", " sc", " sk", " fk", " jk", " ac", " as", " sv", " vfb", " vfl", " rb ", "1. "]:
        s = s.replace(tok, " ")
    return re.sub(r"[^a-z0-9]", "", s)


def load_json(path: str, default):
    p = Path(path)
    if not p.exists():
        return default
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def parse_score_int(val):
    if val is None:
        return None
    s = str(val).strip()
    if s in ("", "-", "—", "null", "None"):
        return None
    try:
        return int(float(s))
    except Exception:
        return None


def main():
    pd_data = load_json("lig_puan_durumlari.json", {})
    fx_data = load_json("lig_fiksturleri.json", {})
    kat_data = load_json("api_futbol_katalogu.json", [])
    bulten = load_json("gunluk_bulten.json", [])
    gecmis = load_json("gecmis_analizler.json", [])
    canli = load_json("canli_veri.json", {})
    espn_hist = load_json("espn_gecmis_istatistikler.json", {})

    kat_by_key = {}
    if isinstance(kat_data, list):
        for item in kat_data:
            if isinstance(item, dict) and item.get("key"):
                kat_by_key[str(item["key"]).strip()] = item

    def infer_league_meta(sk_hint: str, lig_hint: str):
        sk = str(sk_hint or "").strip()
        if sk in SPORT_KEY_TR:
            u, l = SPORT_KEY_TR[sk]
            return sk, u, l
        if sk in kat_by_key:
            ki = kat_by_key[sk]
            u = ki.get("country") or "Uluslararası"
            l = ki.get("display_name") or ki.get("title") or lig_hint or sk
            return sk, u, l
        lh_low = norm_key(lig_hint)
        for k_norm, (u, l, mapped_sk) in LEAGUE_TITLE_TO_SK.items():
            if norm_key(k_norm) == lh_low or (len(lh_low) >= 4 and norm_key(k_norm) in lh_low):
                return sk or mapped_sk, u, l
        return sk or "other", "Uluslararası", str(lig_hint or "Genel").strip()

    teams = {}
    alias_to_id = {}
    sk_alias_to_id = {}
    standings_has_data = set()

    def make_team_rec(tid: str, sk: str, ulke: str, lig_ad: str, t_name: str, tid_raw="", kisa="", logo="", sira=0):
        return {
            "id": tid,
            "team_id": str(tid_raw or ""),
            "sport_key": sk,
            "ulke": ulke,
            "lig": lig_ad,
            "sira": int(sira) if sira is not None and not isinstance(sira, bool) else None,
            "takim": t_name,
            "kisa_ad": kisa or "",
            "logo": logo or "",
            "O": 0, "G": 0, "B": 0, "M": 0,
            "AG": 0, "YG": 0, "AV": 0, "P": 0,
            "mac_basi_gol": 0.0,
            "mac_basi_yenilen": 0.0,
            "puan_ort": 0.0,
            "galibiyet_yuzde": 0.0,
            "form": "",
            "xg_list": [], "xga_list": [],
            "korner_list": [], "kart_list": [],
            "o15_list": [], "o25_list": [], "u25_list": [], "o35_list": [],
            "kg_list": [], "kg25_list": [], "cs_list": [], "fts_list": [],
            "iy05_list": [], "iy15_list": [], "iy_ag_list": [], "iy_yg_list": [],
            "iy_tot_ag": 0, "iy_tracked_ag": 0, "iy_tot_yg": 0, "iy_tracked_yg": 0,
            "poss_list": [], "shots_list": [], "sot_list": [],
            "fouls_list": [], "offsides_list": [], "saves_list": [], "red_list": [], "passes_list": [], "blocked_list": [],
            "son_maclar": [],
            "_form_events": [],
            "_home_events": [],
            "_away_events": [],
            "_seen_result_keys": set()
        }

    ligler = pd_data.get("ligler") if isinstance(pd_data, dict) else {}
    if isinstance(ligler, dict):
        for sk, lobj in ligler.items():
            if not isinstance(lobj, dict):
                continue
            linfo = lobj.get("lig_bilgisi") or {}
            _, ulke, lig_ad = infer_league_meta(sk, linfo.get("name") or linfo.get("season") or sk)
            for grp in (lobj.get("gruplar") or []):
                for row in (grp.get("tablo") or []):
                    t_name = str(row.get("takim") or "").strip()
                    if not t_name:
                        continue
                    raw_tid = str(row.get("team_id") or "")
                    tid = f"{sk}_{raw_tid or norm_key(t_name)}"
                    def _ti_int(v):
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

                    o = _ti_int(row.get("O"))
                    g = _ti_int(row.get("G"))
                    b = _ti_int(row.get("B"))
                    m = _ti_int(row.get("M"))
                    ag = _ti_int(row.get("AG"))
                    yg = _ti_int(row.get("YG"))
                    av_raw = _ti_int(row.get("AV"))
                    av = av_raw if av_raw is not None else ((ag - yg) if ag is not None and yg is not None else None)
                    p = _ti_int(row.get("P"))
                    sira_row = _ti_int(row.get("sira"))

                    rec = make_team_rec(
                        tid, sk, ulke, lig_ad, t_name,
                        tid_raw=raw_tid,
                        kisa=str(row.get("kisa_ad") or ""),
                        logo=str(row.get("logo") or ""),
                        sira=sira_row
                    )
                    rec.update({"O": o, "G": g, "B": b, "M": m, "AG": ag, "YG": yg, "AV": av, "P": p})
                    if any(v is not None and v > 0 for v in (o, p, ag, yg)):
                        standings_has_data.add(tid)
                    teams[tid] = rec
                    nk = norm_key(t_name)
                    if nk:
                        w_row = is_women_text(t_name, lig_ad, sk, ulke)
                        alias_k_row = f"{nk}__w" if w_row else f"{nk}__m"
                        alias_to_id.setdefault(alias_k_row, tid)
                        sk_alias_to_id.setdefault((sk, nk, w_row), tid)

    def resolve_team(name: str, lig_hint: str = "", sk_hint: str = "", logo_hint: str = "", raw_id_hint: str = ""):
        t_name = str(name or "").strip()
        nk = norm_key(t_name)
        if not nk:
            return None
        sk, ulke, lig_ad = infer_league_meta(sk_hint, lig_hint)
        w_flag = is_women_text(t_name, lig_hint, sk_hint, sk, lig_ad)
        alias_k = f"{nk}__w" if w_flag else f"{nk}__m"

        def _rec_is_w(rec):
            return is_women_text(rec.get("takim"), rec.get("lig"), rec.get("sport_key"), rec.get("ulke"))

        matched_tid = sk_alias_to_id.get((sk, nk, w_flag)) or alias_to_id.get(alias_k)
        if matched_tid and matched_tid in teams:
            t_existing = teams[matched_tid]
            if logo_hint and not t_existing.get("logo"):
                t_existing["logo"] = logo_hint
            if raw_id_hint and not t_existing.get("team_id"):
                t_existing["team_id"] = str(raw_id_hint)
            return t_existing

        for k, tid in alias_to_id.items():
            if not k.endswith("__w" if w_flag else "__m"):
                continue
            base_k = k[:-3]
            if len(nk) >= 5 and (nk in base_k or base_k in nk):
                t_existing = teams[tid]
                if _rec_is_w(t_existing) == w_flag:
                    if logo_hint and not t_existing.get("logo"):
                        t_existing["logo"] = logo_hint
                    return t_existing

        tid_base = f"{sk}_{raw_id_hint or nk}"
        tid = f"{tid_base}_w" if (w_flag and not tid_base.endswith(("_w", "_women"))) else tid_base
        if tid not in teams:
            teams[tid] = make_team_rec(
                tid, sk, ulke, lig_ad, t_name,
                tid_raw=raw_id_hint,
                logo=logo_hint
            )
            alias_to_id[alias_k] = tid
        return teams[tid]

    def _push_goal_markets(tobj, hg: int, ag: int):
        tot = hg + ag
        tobj["o15_list"].append(100.0 if tot >= 2 else 0.0)
        tobj["o25_list"].append(100.0 if tot >= 3 else 0.0)
        tobj["u25_list"].append(100.0 if tot <= 2 else 0.0)
        tobj["o35_list"].append(100.0 if tot >= 4 else 0.0)
        tobj["kg_list"].append(100.0 if (hg > 0 and ag > 0) else 0.0)

    def record_completed_match(t_home, t_away, h_goals: int, a_goals: int, tarih_str: str, ev_ad: str, dep_ad: str, match_sk: str = ""): 
        rkey = f"{tarih_str}|{norm_key(ev_ad)}|{norm_key(dep_ad)}|{h_goals}-{a_goals}"
        if t_home and rkey not in t_home["_seen_result_keys"]:
            t_home["_seen_result_keys"].add(rkey)
            _push_goal_markets(t_home, h_goals, a_goals)
            t_home["cs_list"].append(100.0 if a_goals == 0 else 0.0)
            t_home["fts_list"].append(100.0 if h_goals == 0 else 0.0)
            t_home["kg25_list"].append(100.0 if (h_goals > 0 and a_goals > 0 and (h_goals + a_goals) >= 3) else 0.0)
            res_h = "G" if h_goals > a_goals else ("B" if h_goals == a_goals else "M")
            if not match_sk or t_home.get("sport_key") == match_sk:
                t_home["_home_events"].append((tarih_str, h_goals, a_goals, res_h))
                t_home["_form_events"].append((tarih_str, res_h))
            if t_home["id"] not in standings_has_data:
                t_home["O"] += 1
                t_home["AG"] += h_goals
                t_home["YG"] += a_goals
                t_home["AV"] = t_home["AG"] - t_home["YG"]
                if res_h == "G":
                    t_home["G"] += 1
                    t_home["P"] += 3
                elif res_h == "B":
                    t_home["B"] += 1
                    t_home["P"] += 1
                else:
                    t_home["M"] += 1

        if t_away and rkey not in t_away["_seen_result_keys"]:
            t_away["_seen_result_keys"].add(rkey)
            _push_goal_markets(t_away, h_goals, a_goals)
            t_away["cs_list"].append(100.0 if h_goals == 0 else 0.0)
            t_away["fts_list"].append(100.0 if a_goals == 0 else 0.0)
            t_away["kg25_list"].append(100.0 if (h_goals > 0 and a_goals > 0 and (h_goals + a_goals) >= 3) else 0.0)
            res_a = "G" if a_goals > h_goals else ("B" if a_goals == h_goals else "M")
            if not match_sk or t_away.get("sport_key") == match_sk:
                t_away["_away_events"].append((tarih_str, a_goals, h_goals, res_a))
                t_away["_form_events"].append((tarih_str, res_a))
            if t_away["id"] not in standings_has_data:
                t_away["O"] += 1
                t_away["AG"] += a_goals
                t_away["YG"] += h_goals
                t_away["AV"] = t_away["AG"] - t_away["YG"]
                if res_a == "G":
                    t_away["G"] += 1
                    t_away["P"] += 3
                elif res_a == "B":
                    t_away["B"] += 1
                    t_away["P"] += 1
                else:
                    t_away["M"] += 1

    # 1. lig_fiksturleri.json içindeki tüm takımları ve biten ('post') maç sonuçlarını işle
    fiksturler = fx_data.get("fiksturler") if isinstance(fx_data, dict) else {}
    if isinstance(fiksturler, dict):
        for sk, rows in fiksturler.items():
            if not isinstance(rows, list):
                continue
            for m in rows:
                if not isinstance(m, dict):
                    continue
                ev_ad = str(m.get("ev_ad") or "").strip()
                dep_ad = str(m.get("dep_ad") or "").strip()
                if not ev_ad or not dep_ad:
                    continue
                t_home = resolve_team(ev_ad, "", sk, str(m.get("ev_logo") or ""), str(m.get("ev_id") or ""))
                t_away = resolve_team(dep_ad, "", sk, str(m.get("dep_logo") or ""), str(m.get("dep_id") or ""))
                tarih_str = str(m.get("tarih_saat") or "")
                durum = str(m.get("durum") or "").lower()
                hs = parse_score_int(m.get("ev_skor"))
                as_ = parse_score_int(m.get("dep_skor"))
                is_f_done = (durum in ("post", "ms", "finished", "ft")) and hs is not None and as_ is not None
                if is_f_done:
                    record_completed_match(t_home, t_away, hs, as_, tarih_str, ev_ad, dep_ad, sk)
                f_skor = f"{hs}-{as_}" if is_f_done else "Yakla\u015fan"
                if t_home and dep_ad:
                    t_home["son_maclar"].append({
                        "tarih": tarih_str,
                        "rakip": dep_ad,
                        "yer": "E",
                        "skor": f_skor,
                        "xg": None
                    })
                if t_away and ev_ad:
                    t_away["son_maclar"].append({
                        "tarih": tarih_str,
                        "rakip": ev_ad,
                        "yer": "D",
                        "skor": f_skor,
                        "xg": None
                    })

    # 2. gecmis_analizler.json ve gunluk_bulten.json verilerini işle
    all_matches = []
    if isinstance(gecmis, list):
        all_matches.extend([(m, True) for m in gecmis])
    if isinstance(bulten, list):
        all_matches.extend([(m, False) for m in bulten])

    seen_match_ids = set()
    for m, is_past in all_matches:
        if not isinstance(m, dict):
            continue
        mid = str(m.get("id") or f"{m.get('ev_sahibi')}_{m.get('deplasman')}_{m.get('tarih_saat')}")
        if mid in seen_match_ids:
            continue
        seen_match_ids.add(mid)

        ev = str(m.get("ev_sahibi") or "").strip()
        dep = str(m.get("deplasman") or "").strip()
        lig_h = str(m.get("lig") or "").strip()
        sk_h = str(m.get("sport_key") or "").strip()
        an = m.get("analiz") or {}
        ts = m.get("tam_istatistikler") or {}
        tarih_str = str(m.get("tarih_saat") or "")

        t_home = resolve_team(ev, lig_h, sk_h)
        t_away = resolve_team(dep, lig_h, sk_h)

        hs = parse_score_int(m.get("ev_skor"))
        as_ = parse_score_int(m.get("dep_skor"))
        durum_m = str(m.get("durum") or "").lower()
        is_done = bool(is_past or durum_m in ("post", "ms", "finished", "ft"))
        if is_done and hs is not None and as_ is not None:
            record_completed_match(t_home, t_away, hs, as_, tarih_str, ev, dep, str(m.get('sport_key') or ''))

        # Oynanmamis maclarda 0-0 yerine Yaklasan goster
        skor_lbl = f"{hs}-{as_}" if (is_done and hs is not None and as_ is not None) else "Yaklaşan"

        if t_home:
            if m.get("ev_form") and not t_home["form"]:
                t_home["form"] = str(m.get("ev_form"))
            t_home["son_maclar"].append({
                "tarih": tarih_str,
                "rakip": dep,
                "yer": "E",
                "skor": skor_lbl,
                "xg": None
            })

        if t_away:
            if m.get("dep_form") and not t_away["form"]:
                t_away["form"] = str(m.get("dep_form"))
            t_away["son_maclar"].append({
                "tarih": tarih_str,
                "rakip": ev,
                "yer": "D",
                "skor": skor_lbl,
                "xg": None
            })

    # 3. canli_veri.json şut / isabet / topa sahip olma verileri
    # 2b. espn_gecmis_istatistikler.json (gercek korner, sari kart ve ilk yari skor verileri)
    espn_raw = espn_hist.get("maclar") if isinstance(espn_hist, dict) else []
    espn_maclar = list(espn_raw.values()) if isinstance(espn_raw, dict) else (espn_raw if isinstance(espn_raw, list) else [])
    if espn_maclar:
        for em in espn_maclar:
            if not isinstance(em, dict):
                continue
            sk_e = str(em.get("sport_key") or "").strip()
            ev_e = str(em.get("home") or "").strip()
            dep_e = str(em.get("away") or "").strip()
            if not ev_e or not dep_e:
                continue
            th = resolve_team(ev_e, sk_hint=sk_e) or resolve_team(ev_e)
            ta = resolve_team(dep_e, sk_hint=sk_e) or resolve_team(dep_e)
            tarih_e = str(em.get("tarih_saat") or "")[:16]

            hg_e = parse_score_int(em.get("hg"))
            ag_e = parse_score_int(em.get("ag"))
            if hg_e is not None and ag_e is not None:
                record_completed_match(th, ta, hg_e, ag_e, tarih_e, ev_e, dep_e, sk_e)
                if th:
                    th["son_maclar"].append({
                        "tarih": tarih_e,
                        "rakip": dep_e,
                        "yer": "E",
                        "skor": f"{hg_e}-{ag_e}",
                        "xg": None
                    })
                if ta:
                    ta["son_maclar"].append({
                        "tarih": tarih_e,
                        "rakip": ev_e,
                        "yer": "D",
                        "skor": f"{hg_e}-{ag_e}",
                        "xg": None
                    })

            iy_raw = str(em.get("iy_skor") or "").strip()
            if "-" in iy_raw:
                parts = iy_raw.split("-", 1)
                iy_h = parse_score_int(parts[0])
                iy_a = parse_score_int(parts[1])
                if iy_h is not None and iy_a is not None:
                    iy_tot = iy_h + iy_a
                    for tobj in (th, ta):
                        if tobj:
                            tobj["iy05_list"].append(100.0 if iy_tot >= 1 else 0.0)
                            tobj["iy15_list"].append(100.0 if iy_tot >= 2 else 0.0)
                    if th:
                        th["iy_ag_list"].append(float(iy_h))
                        th["iy_yg_list"].append(float(iy_a))
                        if hg_e is not None and hg_e >= iy_h:
                            th["iy_tot_ag"] += iy_h
                            th["iy_tracked_ag"] += hg_e
                        if ag_e is not None and ag_e >= iy_a:
                            th["iy_tot_yg"] += iy_a
                            th["iy_tracked_yg"] += ag_e
                    if ta:
                        ta["iy_ag_list"].append(float(iy_a))
                        ta["iy_yg_list"].append(float(iy_h))
                        if ag_e is not None and ag_e >= iy_a:
                            ta["iy_tot_ag"] += iy_a
                            ta["iy_tracked_ag"] += ag_e
                        if hg_e is not None and hg_e >= iy_h:
                            ta["iy_tot_yg"] += iy_h
                            ta["iy_tracked_yg"] += hg_e

            c_h = parse_score_int(em.get("corners_home"))
            c_a = parse_score_int(em.get("corners_away"))
            if th and c_h is not None and c_h >= 0:
                th["korner_list"].append(float(c_h))
            if ta and c_a is not None and c_a >= 0:
                ta["korner_list"].append(float(c_a))

            yc_h = parse_score_int(em.get("yellow_cards_home"))
            yc_a = parse_score_int(em.get("yellow_cards_away"))
            if th and yc_h is not None and yc_h >= 0:
                th["kart_list"].append(float(yc_h))
            if ta and yc_a is not None and yc_a >= 0:
                ta["kart_list"].append(float(yc_a))

            sh_h = parse_score_int(em.get("shots_home"))
            sh_a = parse_score_int(em.get("shots_away"))
            sot_h = parse_score_int(em.get("shots_on_target_home"))
            sot_a = parse_score_int(em.get("shots_on_target_away"))
            if th and sh_h is not None and sh_h >= 0:
                est_xg_h = round((sot_h * 0.31 + max(0, sh_h - sot_h) * 0.045) if (sot_h is not None and sot_h >= 0) else (sh_h * 0.105), 2)
                th["xg_list"].append(est_xg_h)
                if ta:
                    ta["xga_list"].append(est_xg_h)
            if ta and sh_a is not None and sh_a >= 0:
                est_xg_a = round((sot_a * 0.31 + max(0, sh_a - sot_a) * 0.045) if (sot_a is not None and sot_a >= 0) else (sh_a * 0.105), 2)
                ta["xg_list"].append(est_xg_a)
                if th:
                    th["xga_list"].append(est_xg_a)

            for raw_k, lst_k in [
                ("possession", "poss_list"),
                ("shots", "shots_list"),
                ("shots_on_target", "sot_list"),
                ("fouls", "fouls_list"),
                ("offsides", "offsides_list"),
                ("saves", "saves_list"),
                ("red_cards", "red_list"),
                ("passes", "passes_list"),
                ("blocked_shots", "blocked_list"),
            ]:
                vh = parse_score_int(em.get(f"{raw_k}_home"))
                va = parse_score_int(em.get(f"{raw_k}_away"))
                if th and vh is not None and (vh > 0 if raw_k == "possession" else vh >= 0):
                    th[lst_k].append(float(vh))
                if ta and va is not None and (va > 0 if raw_k == "possession" else va >= 0):
                    ta[lst_k].append(float(va))

    if isinstance(canli, dict):
        for cm in (canli.get("matches") or []):
            ls = cm.get("live_stats") or {}
            if not ls:
                continue
            th = resolve_team(cm.get("ev_sahibi") or "")
            ta = resolve_team(cm.get("deplasman") or "")
            opp_map = {"home": "away", "away": "home"}
            for side, tobj in [("home", th), ("away", ta)]:
                if not tobj:
                    continue
                try:
                    xg_raw = ls.get(f"xg_{side}")
                    if xg_raw is not None and str(xg_raw).strip() != "":
                        xg_v = float(xg_raw)
                        if xg_v >= 0:
                            tobj["xg_list"].append(xg_v)
                    xga_raw = ls.get(f"xg_{opp_map[side]}")
                    if xga_raw is not None and str(xga_raw).strip() != "":
                        xga_v = float(xga_raw)
                        if xga_v >= 0:
                            tobj["xga_list"].append(xga_v)
                except Exception:
                    pass
                try:
                    p_val = float(ls.get(f"possession_{side}"))
                    if p_val > 0: tobj["poss_list"].append(p_val)
                except Exception:
                    pass
                try:
                    s_val = float(ls.get(f"shots_{side}"))
                    if s_val > 0: tobj["shots_list"].append(s_val)
                except Exception:
                    pass
                try:
                    sot_val = float(ls.get(f"shots_on_target_{side}"))
                    if sot_val >= 0 and float(ls.get(f"shots_{side}") or 0) > 0:
                        tobj["sot_list"].append(sot_val)
                except Exception:
                    pass

    def avg(lst, digits=2):
        return round(sum(lst) / len(lst), digits) if lst else None

    out_list = []
    for rec in teams.values():
        o = rec.get("O") if isinstance(rec.get("O"), (int, float)) and not isinstance(rec.get("O"), bool) else None
        g = rec.get("G") if isinstance(rec.get("G"), (int, float)) and not isinstance(rec.get("G"), bool) else None
        ag = rec.get("AG") if isinstance(rec.get("AG"), (int, float)) and not isinstance(rec.get("AG"), bool) else None
        yg = rec.get("YG") if isinstance(rec.get("YG"), (int, float)) and not isinstance(rec.get("YG"), bool) else None
        p = rec.get("P") if isinstance(rec.get("P"), (int, float)) and not isinstance(rec.get("P"), bool) else None
        rec["AV"] = (int(ag) - int(yg)) if ag is not None and yg is not None else None
        rec["mac_basi_gol"] = round(float(ag) / float(o), 2) if ag is not None and o is not None and o > 0 else None
        rec["mac_basi_yenilen"] = round(float(yg) / float(o), 2) if yg is not None and o is not None and o > 0 else None
        rec["puan_ort"] = round(float(p) / float(o), 2) if p is not None and o is not None and o > 0 else None
        rec["galibiyet_yuzde"] = round((g / o) * 100, 1) if o > 0 else 0.0

        if rec.get("_form_events"):
            fe = sorted(rec["_form_events"], key=lambda x: x[0])[-5:]
            rec["form"] = "-".join(x[1] for x in fe)

        rec["ort_xg"] = avg(rec.pop("xg_list"), 2)
        rec["ort_xga"] = avg(rec.pop("xga_list"), 2)
        if rec["ort_xg"] is None and rec["mac_basi_gol"] is not None:
            rec["ort_xg"] = round(rec["mac_basi_gol"] * 0.96, 2)
        if rec["ort_xga"] is None and rec["mac_basi_yenilen"] is not None:
            rec["ort_xga"] = round(rec["mac_basi_yenilen"] * 0.96, 2)
        rec["ort_korner"] = avg(rec.pop("korner_list"), 1)
        rec["ort_kart"] = avg(rec.pop("kart_list"), 1)
        rec["yuzde_15_ust"] = avg(rec.pop("o15_list"), 1)
        rec["yuzde_25_ust"] = avg(rec.pop("o25_list"), 1)
        rec["yuzde_25_alt"] = avg(rec.pop("u25_list"), 1)
        rec["yuzde_35_ust"] = avg(rec.pop("o35_list"), 1)
        rec["yuzde_kg_var"] = avg(rec.pop("kg_list"), 1)
        rec["yuzde_kg_25_ust"] = avg(rec.pop("kg25_list"), 1)
        rec["yuzde_gol_yememe"] = avg(rec.pop("cs_list"), 1)
        rec["yuzde_gol_atamama"] = avg(rec.pop("fts_list"), 1)
        rec["yuzde_iy05_ust"] = avg(rec.pop("iy05_list"), 1)
        rec["yuzde_iy15_ust"] = avg(rec.pop("iy15_list"), 1)
        rec["iy_mac_basi_gol"] = avg(rec.pop("iy_ag_list"), 2)
        rec["iy_mac_basi_yenilen"] = avg(rec.pop("iy_yg_list"), 2)
        _iy_tag = rec.pop("iy_tot_ag", 0)
        _iy_trag = rec.pop("iy_tracked_ag", 0)
        _iy_tyg = rec.pop("iy_tot_yg", 0)
        _iy_tryg = rec.pop("iy_tracked_yg", 0)
        rec["iy_gol_payi"] = round((_iy_tag / _iy_trag) * 100, 1) if _iy_trag > 0 else None
        rec["iy_yenilen_payi"] = round((_iy_tyg / _iy_tryg) * 100, 1) if _iy_tryg > 0 else None
        rec["ort_topla_oynama"] = avg(rec.pop("poss_list"), 1)
        rec["ort_sut"] = avg(rec.pop("shots_list"), 1)
        rec["ort_isabetli_sut"] = avg(rec.pop("sot_list"), 1)
        rec["ort_faul"] = avg(rec.pop("fouls_list"), 1)
        rec["ort_ofsayt"] = avg(rec.pop("offsides_list"), 1)
        rec["ort_kurtaris"] = avg(rec.pop("saves_list"), 1)
        rec["ort_kirmizi_kart"] = avg(rec.pop("red_list"), 2)
        rec["ort_pas"] = avg(rec.pop("passes_list"), 0)
        rec["ort_engellenen_sut"] = avg(rec.pop("blocked_list"), 1)

        # Tekrarlanan, tarihsiz veya tarihi gecmis 'Yaklasan' maclari temizleyip en guncel 6 kaydi tut
        from datetime import datetime as _dt, timedelta as _td, timezone as _tz
        _now_tr = _dt.now(_tz(_td(hours=3)))
        seen_sm = set()
        clean_sm = []
        sorted_sm = sorted(
            rec.get("son_maclar") or [],
            key=lambda x: (x.get("tarih") or "", 1 if x.get("skor") != "Yaklaşan" else 0),
            reverse=True
        )
        for sm in sorted_sm:
            raw_t = (sm.get("tarih") or "").strip()
            tarih_prefix = raw_t[:16]
            tarih_gun = raw_t[:10]
            if sm.get("skor") == "Yaklaşan" and len(tarih_gun) == 10:
                try:
                    fmt = "%Y-%m-%d %H:%M" if len(tarih_prefix) == 16 else "%Y-%m-%d"
                    dt_m = _dt.strptime(tarih_prefix if len(tarih_prefix) == 16 else tarih_gun, fmt).replace(tzinfo=_tz(_td(hours=3)))
                    if dt_m < (_now_tr - _td(hours=5)):
                        continue
                except Exception:
                    pass
            sm_key = tarih_gun if len(tarih_gun) == 10 else f"{tarih_prefix}|{(sm.get('rakip') or '').strip().lower()}"
            if sm_key not in seen_sm:
                seen_sm.add(sm_key)
                clean_sm.append(sm)
            if len(clean_sm) >= 6:
                break
        rec["son_maclar"] = clean_sm

        def _build_split(ev_list):
            if not ev_list:
                return None
            ev_sorted = sorted(ev_list, key=lambda x: x[0])
            so = len(ev_sorted)
            sg = sum(1 for x in ev_sorted if x[3] == "G")
            sb = sum(1 for x in ev_sorted if x[3] == "B")
            sm = sum(1 for x in ev_sorted if x[3] == "M")
            sag = sum(x[1] for x in ev_sorted)
            syg = sum(x[2] for x in ev_sorted)
            sp = sg * 3 + sb
            su25 = sum(1 for x in ev_sorted if (x[1] + x[2]) >= 3)
            skg = sum(1 for x in ev_sorted if x[1] > 0 and x[2] > 0)
            scs = sum(1 for x in ev_sorted if x[2] == 0)
            return {
                "O": so, "G": sg, "B": sb, "M": sm,
                "AG": sag, "YG": syg, "AV": sag - syg, "P": sp,
                "mbp": round(sp / so, 2),
                "ag_ort": round(sag / so, 2),
                "yg_ort": round(syg / so, 2),
                "u25_yuzde": round((su25 / so) * 100, 1),
                "kg_yuzde": round((skg / so) * 100, 1),
                "cs_yuzde": round((scs / so) * 100, 1),
                "form": "-".join(x[3] for x in ev_sorted[-5:])
            }

        _h_evs = rec.pop("_home_events", [])
        _a_evs = rec.pop("_away_events", [])
        rec["ic_saha"] = _build_split(_h_evs)
        rec["deplasman"] = _build_split(_a_evs)
        _all_evs = sorted(_h_evs + _a_evs, key=lambda x: x[0])[-5:]
        rec["son5_ozet"] = _build_split(_all_evs)
        rec.pop("_form_events", None)
        rec.pop("_seen_result_keys", None)
        out_list.append(rec)

    # Kadin/erkek kategori etiketi ve ayni takim+lig cift kayitlarini tekillestirme
    dedup_map = {}
    for rec in out_list:
        w_rec = is_women_text(rec.get("takim"), rec.get("lig"), rec.get("sport_key"), rec.get("ulke"))
        rec["kategori"] = "Kadınlar" if w_rec else "Erkekler"
        if w_rec and "kadın" not in str(rec.get("lig") or "").lower():
            rec["lig"] = f"{rec.get('lig') or 'Kadınlar Ligi'} (Kadınlar)"
        dkey = (rec.get("sport_key"), norm_key(rec.get("takim")), rec["kategori"])
        prev = dedup_map.get(dkey)
        if prev is None or (rec.get("O") or 0) > (prev.get("O") or 0) or (len(rec.get("id", "")) < len(prev.get("id", "")) and (rec.get("O") or 0) == (prev.get("O") or 0)):
            dedup_map[dkey] = rec
    out_list = list(dedup_map.values())
    out_list.sort(key=lambda x: (x["ulke"], x["lig"], (x["sira"] if (x.get("sira") or 0) > 0 else 999), -(x.get("P") or 0)))

    payload = {
        "meta": {
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "total_teams": len(out_list),
            "source": "Otomatik Takım İstatistik Derleyicisi"
        },
        "takimlar": out_list
    }
    Path("takim_istatistikleri.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"takim_istatistikleri.json temiz UTF-8 olarak uretildi: {len(out_list)} takim.")


if __name__ == "__main__":
    main()
