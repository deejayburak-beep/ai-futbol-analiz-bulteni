import os
import time
import json
import difflib
import requests
import numpy as np
from pathlib import Path
from datetime import datetime, timezone, timedelta
from scipy.stats import poisson

def __filter_real_history_records(records):
    if not isinstance(records, list):
        return records
    cleaned = []
    for r in records:
        if not isinstance(r, dict):
            continue
        if r.get("is_prediction") or r.get("kaynak") == "ai_tahmin":
            continue
        if "gercek_skor" in r and not r.get("gercek_skor"):
            continue
        cleaned.append(r)
    return cleaned



def load_env_file(env_path: str = ".env") -> None:
    p = Path(env_path)
    if not p.exists():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


load_env_file()

THE_ODDS_API_KEY = os.getenv("THE_ODDS_API_KEY", "")

def _get_odds_api_keys() -> list[str]:
    raw_multi = os.getenv("THE_ODDS_API_KEYS", "") or ""
    raw_single = os.getenv("THE_ODDS_API_KEY", "") or THE_ODDS_API_KEY or ""
    pool = []
    for part in (raw_multi + "," + raw_single).split(","):
        k = part.strip()
        if k and k not in pool:
            pool.append(k)
    return pool


META_FILE = "cache_meta.json"
TR_TZ = timezone(timedelta(hours=3))

OPENFOOTBALL_MAP = {
    "soccer_epl": "en.1.json",
    "soccer_efl_champ": "en.2.json",
    "soccer_spain_la_liga": "es.1.json",
    "soccer_spain_segunda_division": "es.2.json",
    "soccer_italy_serie_a": "it.1.json",
    "soccer_italy_serie_b": "it.2.json",
    "soccer_germany_bundesliga": "de.1.json",
    "soccer_germany_bundesliga2": "de.2.json",
    "soccer_france_ligue_one": "fr.1.json",
    "soccer_france_ligue_two": "fr.2.json",
    "soccer_netherlands_eredivisie": "nl.1.json",
    "soccer_portugal_primeira_liga": "pt.1.json",
    "soccer_turkey_super_league": "tr.1.json",
    "soccer_austria_bundesliga": "at.1.json",
    "soccer_belgium_first_div": "be.1.json",
    "soccer_switzerland_superleague": "ch.1.json",
    "soccer_greece_super_league": "gr.1.json",
    "soccer_spl": "sc.1.json",
    "soccer_brazil_campeonato": "br.1.json",
    "soccer_argentina_primera_division": "ar.1.json",
    "soccer_usa_mls": "us.1.json",
    "soccer_mexico_ligamx": "mx.1.json",
    "soccer_russia_premier_league": "ru.1.json",
    "soccer_denmark_superliga": "dk.1.json",
    "soccer_norway_eliteserien": "no.1.json",
    "soccer_sweden_allsvenskan": "se.1.json",
    "soccer_poland_ekstraklasa": "pl.1.json",
    "soccer_england_league1": "en.3.json",
    "soccer_england_league2": "en.4.json",
    "soccer_chile_campeonato": "cl.1.json",
}

TEAM_NAME_MAP = {
    "Istanbul Basaksehir": "Başakşehir",
    "Caykur Rizespor": "Rizespor",
    "Fatih Karagumruk": "Karagümrük",
    "Manchester United": "Manchester United FC",
    "Manchester City": "Manchester City FC",
    "Newcastle United": "Newcastle United FC",
    "Nottingham Forest": "Nottingham Forest FC",
    "Tottenham Hotspur": "Tottenham Hotspur FC",
    "West Ham United": "West Ham United FC",
    "Wolverhampton Wanderers": "Wolverhampton Wanderers FC",
    "Atletico Madrid": "Club Atlético de Madrid",
    "Athletic Bilbao": "Athletic Club",
    "Internazionale": "FC Internazionale Milano",
    "AC Milan": "AC Milan",
    "Bayern Munich": "FC Bayern München",
    "Bayer Leverkusen": "Bayer 04 Leverkusen",
    "Borussia Dortmund": "Borussia Dortmund",
    "Paris Saint Germain": "Paris Saint-Germain FC",
    "RB Salzburg": "FC Red Bull Salzburg",
    "Sturm Graz": "SK Sturm Graz",
}

LEAGUE_MATCHES_CACHE: dict[str, list] = {}
SESSION = requests.Session()


def get_all_active_soccer_leagues() -> list[dict]:
    if not THE_ODDS_API_KEY:
        print("HATA: THE_ODDS_API_KEY .env icinde bulunamadi.")
        return []
    url = "https://api.the-odds-api.com/v4/sports/"
    res = SESSION.get(url, params={"apiKey": THE_ODDS_API_KEY}, timeout=15)
    if res.status_code != 200:
        print("Aktif lig listesi alınamadı:", res.text)
        return []
    return [
        {"key": s["key"], "title": s["title"]}
        for s in res.json()
        if s.get("active") and s.get("group") == "Soccer" and not s.get("has_outrights")
    ]


def check_league_has_upcoming_events(sport_key: str, start_utc: datetime, end_utc: datetime) -> bool:
    if sport_key in UNSUPPORTED_ODDS_SPORTS:
        return False
    url = f"https://api.the-odds-api.com/v4/sports/{sport_key}/events"
    params = {
        "apiKey": THE_ODDS_API_KEY,
        "commenceTimeFrom": start_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "commenceTimeTo": end_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    try:
        res = SESSION.get(url, params=params, timeout=10)
        if res.status_code == 200:
            return len(res.json()) > 0
    except Exception:
        pass
    return False


_ESPN_STATS_CACHE = None

ACTIVE_SEASON_START = "2026-07-01"
_EXCLUDED_COMP_TOKENS = ("friendly", "friendlies", "hazirlik", "club_friend", "test_match", "exhibition")

def _is_active_official_record(rec: dict, sport_key: str = "") -> bool:
    sk = str(sport_key or rec.get("sport_key") or "").lower()
    if any(tok in sk for tok in _EXCLUDED_COMP_TOKENS):
        return False
    dt = str(rec.get("tarih_saat") or rec.get("date") or "").strip()[:10]
    if dt and dt < ACTIVE_SEASON_START:
        return False
    return True

def _get_espn_history_by_league() -> dict:
    global _ESPN_STATS_CACHE
    if _ESPN_STATS_CACHE is not None:
        return _ESPN_STATS_CACHE
    by_league = {}
    p = Path("espn_gecmis_istatistikler.json")
    if p.exists():
        try:
            raw = json.loads(p.read_text(encoding="utf-8")).get("maclar", {})
            items = sorted(raw.values(), key=lambda x: x.get("tarih_saat", ""))
            for rec in items:
                sk = rec.get("sport_key")
                if not sk or not _is_active_official_record(rec, sk):
                    continue
                by_league.setdefault(sk, []).append({
                    "home": rec.get("home", ""),
                    "away": rec.get("away", ""),
                    "hg": rec.get("hg") if rec.get("hg") is not None else None,
                    "ag": rec.get("ag") if rec.get("ag") is not None else None,
                    "iy_skor": rec.get("iy_skor", ""),
                    "corners": rec.get("corners"),
                    "corners_home": rec.get("corners_home"),
                    "corners_away": rec.get("corners_away"),
                    "cards": rec.get("cards"),
                    "yellow_cards_home": rec.get("yellow_cards_home"),
                    "yellow_cards_away": rec.get("yellow_cards_away"),
                    "red_cards_home": rec.get("red_cards_home"),
                    "red_cards_away": rec.get("red_cards_away"),
                    "cards": rec.get("cards"),
                })
        except Exception:
            pass
    _ESPN_STATS_CACHE = by_league
    return by_league


def load_league_history(sport_key: str) -> list:
    if sport_key in LEAGUE_MATCHES_CACHE:
        return LEAGUE_MATCHES_CACHE[sport_key]

    espn_matches = _get_espn_history_by_league().get(sport_key, [])
    espn_pair_map = {}
    for em in espn_matches:
        k = (_norm_name(em["home"]), _norm_name(em["away"]))
        espn_pair_map[k] = em

    filename = OPENFOOTBALL_MAP.get(sport_key)
    played = []
    if filename:
        for season in ["2026-27"]:
            url = f"https://raw.githubusercontent.com/openfootball/football.json/master/{season}/{filename}"
            try:
                res = SESSION.get(url, timeout=12)
                if res.status_code == 200:
                    data = res.json()
                    temp = []
                    for m in data.get("matches", []):
                        score = m.get("score", {}).get("ft")
                        ht_score = m.get("score", {}).get("ht")
                        if score and len(score) == 2:
                            h_name, a_name = m["team1"], m["team2"]
                            em = espn_pair_map.get((_norm_name(h_name), _norm_name(a_name)))
                            iy_val = f"{int(ht_score[0])}-{int(ht_score[1])}" if (ht_score and len(ht_score) == 2) else ""
                            rec = {
                                "home": h_name,
                                "away": a_name,
                                "hg": int(score[0]),
                                "ag": int(score[1]),
                                "iy_skor": iy_val,
                            }
                            if em:
                                if not rec["iy_skor"] and em.get("iy_skor"):
                                    rec["iy_skor"] = em["iy_skor"]
                                if em.get("corners") is not None:
                                    rec["corners"] = em["corners"]
                                if em.get("cards") is not None:
                                    rec["cards"] = em["cards"]
                                for _k in (
                                    "corners_home",
                                    "corners_away",
                                    "yellow_cards_home",
                                    "yellow_cards_away",
                                    "red_cards_home",
                                    "red_cards_away",
                                ):
                                    if em.get(_k) is not None:
                                        rec[_k] = em[_k]
                            temp.append(rec)
                    if len(temp) >= 10:
                        print(f"  [Sezon Verisi Y?klendi: {season}/{filename} -> {len(temp)} ma?]")
                        played = temp
                        break
            except Exception:
                continue

    existing_pairs = {(_norm_name(x["home"]), _norm_name(x["away"])) for x in played}
    for em in espn_matches:
        pair = (_norm_name(em["home"]), _norm_name(em["away"]))
        if pair not in existing_pairs:
            played.append(dict(em))

    LEAGUE_MATCHES_CACHE[sport_key] = played
    return played



def _norm_name(s: str) -> str:
    import unicodedata, re as _re
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode("ascii").lower()
    for w in ("fc", "cf", "afc", "sc", "ac", "as", "fk", "sk", "bk", "ik", "if", "cd", "ud", "rc", "rcd", "ca", "club", "clube", "de", "la", "el", "the"):
        s = _re.sub(rf"{w}", " ", s)
    return _re.sub(r"[^a-z0-9]+", " ", s).strip()


_TEAM_STATS_CACHE = None

def _get_team_stats_index() -> dict:
    global _TEAM_STATS_CACHE
    if _TEAM_STATS_CACHE is not None:
        return _TEAM_STATS_CACHE
    idx = {}
    p = Path("takim_istatistikleri.json")
    if p.exists():
        try:
            raw = json.loads(p.read_text(encoding="utf-8")).get("takimlar", {})
            items = raw.values() if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
            for rec in items:
                if not isinstance(rec, dict):
                    continue
                nk = _norm_name(rec.get("takim", ""))
                if nk:
                    idx[nk] = rec
        except Exception:
            pass
    _TEAM_STATS_CACHE = idx
    return idx


def _apply_venue_real_xg(rec: dict, is_home: bool):
    ext_xg = rec.get("ort_xg")
    ext_xga = rec.get("ort_xga")
    gf_tot = rec.get("mac_basi_gol")
    ga_tot = rec.get("mac_basi_yenilen")
    side = rec.get("ic_saha" if is_home else "deplasman")
    has_side = (
        isinstance(side, dict)
        and isinstance(side.get("O"), (int, float)) and not isinstance(side.get("O"), bool) and side.get("O") >= 3
        and isinstance(side.get("ag_ort"), (int, float)) and not isinstance(side.get("ag_ort"), bool) and side.get("ag_ort") > 0
        and isinstance(side.get("yg_ort"), (int, float)) and not isinstance(side.get("yg_ort"), bool) and side.get("yg_ort") > 0
    )
    if (
        has_side
        and isinstance(ext_xg, (int, float)) and not isinstance(ext_xg, bool) and ext_xg > 0
        and isinstance(gf_tot, (int, float)) and not isinstance(gf_tot, bool) and gf_tot > 0
    ):
        ext_xg = float(ext_xg) * (float(side["ag_ort"]) / float(gf_tot))
    if (
        has_side
        and isinstance(ext_xga, (int, float)) and not isinstance(ext_xga, bool) and ext_xga > 0
        and isinstance(ga_tot, (int, float)) and not isinstance(ga_tot, bool) and ga_tot > 0
    ):
        ext_xga = float(ext_xga) * (float(side["yg_ort"]) / float(ga_tot))
    gf_out = float(side["ag_ort"]) if has_side else gf_tot
    ga_out = float(side["yg_ort"]) if has_side else ga_tot
    return ext_xg, ext_xga, gf_out, ga_out

def _apply_dixon_coles(matrix: np.ndarray, home_xg: float, away_xg: float, rho: float = 0.0) -> np.ndarray:
    """Dusuk skorlu hucrelerdeki (0-0, 1-0, 0-1, 1-1) sistematik Poisson sapmasini duzeltir."""
    m = matrix.copy()
    if m.shape[0] >= 2 and m.shape[1] >= 2:
        rho_c = max(-0.15, min(0.05, rho))
        c_00 = min(1.15, max(0.05, 1.0 - (home_xg * away_xg * rho_c * 0.65)))
        c_10 = max(0.05, 1.0 + (away_xg * rho_c * 0.75))
        c_01 = max(0.05, 1.0 + (home_xg * rho_c * 0.75))
        c_11 = max(0.05, 1.0 - (rho_c * 0.75))
        m[0, 0] *= c_00
        m[1, 0] *= c_10
        m[0, 1] *= c_01
        m[1, 1] *= c_11
        total = float(np.sum(m))
        if total > 0:
            m /= total
    return m



# === TAKIM KIMLIGINE GORE GENEL KARAKTERISTIK HAVUZU ===
_GLOBAL_TEAM_POOL_CACHE = None

def _match_dedup_key(rec: dict) -> tuple:
    eid = str(rec.get("event_id") or "").strip()
    if eid:
        return ("eid", eid)
    dt = str(rec.get("tarih_saat") or rec.get("date") or "")[:10]
    h = _norm_name(rec.get("home") or rec.get("ev_ad") or "")
    a = _norm_name(rec.get("away") or rec.get("dep_ad") or "")
    hg = rec.get("hg")
    ag = rec.get("ag")
    return ("game", dt, h, a, hg, ag)

def build_team_global_pool(extra_matches: list | None = None) -> dict:
    """Tum dogrulanmis organizasyonlardaki maclari cift kayit uretmeden takim kimliginde toplar."""
    global _GLOBAL_TEAM_POOL_CACHE
    if _GLOBAL_TEAM_POOL_CACHE is not None and not extra_matches:
        return _GLOBAL_TEAM_POOL_CACHE

    by_league = _get_espn_history_by_league()
    seen_keys = set()
    all_records = []

    for sk, mlist in (by_league or {}).items():
        if not isinstance(mlist, list):
            continue
        for m in mlist:
            if not isinstance(m, dict) or not _is_active_official_record(m, sk):
                continue
            item = dict(m)
            item.setdefault("sport_key", sk)
            dk = _match_dedup_key(item)
            if dk in seen_keys:
                continue
            seen_keys.add(dk)
            all_records.append(item)

    for m in (extra_matches or []):
        if isinstance(m, dict) and _is_active_official_record(m):
            dk = _match_dedup_key(m)
            if dk not in seen_keys:
                seen_keys.add(dk)
                all_records.append(dict(m))

    pool = {}
    for rec in all_records:
        for raw_t in (rec.get("home", ""), rec.get("away", "")):
            nt = _norm_name(TEAM_NAME_MAP.get(raw_t, raw_t))
            if not nt:
                continue
            bucket = pool.setdefault(nt, {"matches": [], "by_org": {}})
            bucket["matches"].append(rec)
            org = str(rec.get("sport_key") or "unknown")
            bucket["by_org"].setdefault(org, []).append(rec)

    if not extra_matches:
        _GLOBAL_TEAM_POOL_CACHE = pool
    return pool

def get_team_global_metrics(team_name: str, is_home: bool, target_sport_key: str = "") -> dict | None:
    """Aktif sezondaki (lig + Avrupa kupalari + ulke kupasi) maclari organizasyon bazinda dengeler."""
    pool = build_team_global_pool()
    mapped = TEAM_NAME_MAP.get(team_name, team_name)
    target_norm = _norm_name(mapped)
    if not target_norm:
        return None
    bucket = pool.get(target_norm)
    if not bucket:
        import difflib
        cands = difflib.get_close_matches(target_norm, list(pool.keys()), n=1, cutoff=0.72)
        if cands:
            bucket = pool.get(cands[0])
    if not bucket or not bucket.get("matches"):
        stats_idx = _get_team_stats_index()
        rec = stats_idx.get(target_norm)
        if not rec:
            for k, v in stats_idx.items():
                if not isinstance(v, dict):
                    continue
                if target_sport_key and v.get("sport_key") == target_sport_key:
                    if target_norm == k or (len(target_norm) >= 5 and (target_norm in k or k in target_norm)):
                        rec = v
                        break
        if not isinstance(rec, dict):
            return None

        rec_sk = str(rec.get("sport_key") or "")
        if target_sport_key and rec_sk and rec_sk != target_sport_key:
            if _norm_name(rec.get("takim", "")) != target_norm:
                return None

        ext_xg, ext_xga, gf_val, ga_val = _apply_venue_real_xg(rec, is_home)
        has_xg = (
            isinstance(ext_xg, (int, float)) and not isinstance(ext_xg, bool) and float(ext_xg) > 0
            and isinstance(ext_xga, (int, float)) and not isinstance(ext_xga, bool) and float(ext_xga) > 0
        )
        has_goals = (
            isinstance(gf_val, (int, float)) and not isinstance(gf_val, bool) and float(gf_val) > 0
            and isinstance(ga_val, (int, float)) and not isinstance(ga_val, bool) and float(ga_val) > 0
        )
        if not (has_xg or has_goals):
            return None

        played_cnt = rec.get("O")
        sample_n = int(played_cnt) if isinstance(played_cnt, (int, float)) and not isinstance(played_cnt, bool) and played_cnt > 0 else 4
        lg_h_val = 1.45
        lg_a_val = 1.20
        if target_sport_key:
            espn_org = _get_espn_history_by_league().get(target_sport_key, [])
            hg_vals = [float(x["hg"]) for x in espn_org if isinstance(x.get("hg"), (int, float))]
            ag_vals = [float(x["ag"]) for x in espn_org if isinstance(x.get("ag"), (int, float))]
            if hg_vals and ag_vals:
                lg_h_val = round(sum(hg_vals) / len(hg_vals), 3)
                lg_a_val = round(sum(ag_vals) / len(ag_vals), 3)

        return {
            "team": rec.get("takim") or team_name,
            "venue_side": "home" if is_home else "away",
            "goals_for": round(float(gf_val), 3) if has_goals else None,
            "goals_against": round(float(ga_val), 3) if has_goals else None,
            "api_xg": round(float(ext_xg), 3) if has_xg else None,
            "api_xga": round(float(ext_xga), 3) if has_xg else None,
            "lg_home_avg": lg_h_val,
            "lg_away_avg": lg_a_val,
            "sample_size": sample_n,
            "global_sample_size": sample_n,
            "form": str(rec.get("form") or ""),
            "has_real_data": True,
        }

    all_m = get_team_metrics(bucket["matches"], team_name, is_home)
    if not all_m:
        return None

    # Hedef organizasyon (lig) maclari varsa oncelikli kullan, azsa aktif sezon coklu kulvarla harmanla
    org_matches = bucket.get("by_org", {}).get(target_sport_key, []) if target_sport_key else []
    if len(org_matches) >= 3:
        org_m = get_team_metrics(org_matches, team_name, is_home)
        if org_m:
            w_org = min(0.85, len(org_matches) / (len(org_matches) + 3.0))
            for k in ("goals_for", "goals_against", "ht_goals_for", "ht_goals_against", "corners_for", "corners_against", "corners_avg", "cards_for", "cards_against", "cards_avg"):
                if isinstance(org_m.get(k), (int, float)) and isinstance(all_m.get(k), (int, float)):
                    all_m[k] = round(w_org * float(org_m[k]) + (1.0 - w_org) * float(all_m[k]), 3)
            if org_m.get("form"):
                all_m["form"] = org_m["form"]
            all_m["sample_size"] = len(org_matches)

    # Lig taban ortalamalarini (MS gol, IY gol, korner, kart) kendi organizasyonundan (sport_key) al
    if target_sport_key:
        espn_org = _get_espn_history_by_league().get(target_sport_key, [])
        if len(espn_org) >= 8:
            hg_vals = [float(x["hg"]) for x in espn_org if isinstance(x.get("hg"), (int, float))]
            ag_vals = [float(x["ag"]) for x in espn_org if isinstance(x.get("ag"), (int, float))]
            if hg_vals and ag_vals:
                all_m["lg_home_avg"] = round(sum(hg_vals) / len(hg_vals), 3)
                all_m["lg_away_avg"] = round(sum(ag_vals) / len(ag_vals), 3)

            ht_h_vals, ht_a_vals = [], []
            ch_vals, ca_vals = [], []
            kh_vals, ka_vals = [], []
            for x in espn_org:
                iy_s = str(x.get("iy_skor") or "")
                if "-" in iy_s:
                    try:
                        ih0, ia0 = [int(p.strip()) for p in iy_s.split("-", 1)]
                        ht_h_vals.append(float(ih0))
                        ht_a_vals.append(float(ia0))
                    except Exception:
                        pass
                if isinstance(x.get("corners_home"), (int, float)) and isinstance(x.get("corners_away"), (int, float)):
                    ch_vals.append(float(x["corners_home"]))
                    ca_vals.append(float(x["corners_away"]))
                if (
                    isinstance(x.get("yellow_cards_home"), (int, float)) and not isinstance(x.get("yellow_cards_home"), bool)
                    and isinstance(x.get("yellow_cards_away"), (int, float)) and not isinstance(x.get("yellow_cards_away"), bool)
                    and isinstance(x.get("red_cards_home"), (int, float)) and not isinstance(x.get("red_cards_home"), bool)
                    and isinstance(x.get("red_cards_away"), (int, float)) and not isinstance(x.get("red_cards_away"), bool)
                ):
                    kh_vals.append(float(x["yellow_cards_home"]) + float(x["red_cards_home"]))
                    ka_vals.append(float(x["yellow_cards_away"]) + float(x["red_cards_away"]))

            if len(ht_h_vals) >= 6:
                all_m["lg_ht_home_avg"] = round(sum(ht_h_vals) / len(ht_h_vals), 3)
                all_m["lg_ht_away_avg"] = round(sum(ht_a_vals) / len(ht_a_vals), 3)
            if len(ch_vals) >= 6:
                all_m["lg_ch_avg"] = round(sum(ch_vals) / len(ch_vals), 3)
                all_m["lg_ca_avg"] = round(sum(ca_vals) / len(ca_vals), 3)
            if len(kh_vals) >= 6:
                all_m["lg_kh_avg"] = round(sum(kh_vals) / len(kh_vals), 3)
                all_m["lg_ka_avg"] = round(sum(ka_vals) / len(ka_vals), 3)

    org_counts = {org: len(lst) for org, lst in bucket.get("by_org", {}).items()}
    all_m["global_sample_size"] = len(bucket["matches"])
    all_m["organizations"] = org_counts
    all_m["organization_count"] = len(org_counts)
    return all_m

def get_team_metrics(played_matches: list, team_name: str, is_home: bool) -> dict | None:
    if not played_matches:
        return None

    norm_map = {}
    lg_hg_list, lg_ag_list = [], []
    lg_ht_hg_list, lg_ht_ag_list = [], []
    lg_ch_list, lg_ca_list = [], []
    lg_kh_list, lg_ka_list = [], []
    for m in played_matches:
        if isinstance(m.get("hg"), (int, float)) and isinstance(m.get("ag"), (int, float)):
            lg_hg_list.append(float(m["hg"]))
            lg_ag_list.append(float(m["ag"]))
        if isinstance(m.get("corners_home"), (int, float)) and isinstance(m.get("corners_away"), (int, float)):
            lg_ch_list.append(float(m["corners_home"]))
            lg_ca_list.append(float(m["corners_away"]))
        if (
            isinstance(m.get("yellow_cards_home"), (int, float)) and not isinstance(m.get("yellow_cards_home"), bool)
            and isinstance(m.get("yellow_cards_away"), (int, float)) and not isinstance(m.get("yellow_cards_away"), bool)
            and isinstance(m.get("red_cards_home"), (int, float)) and not isinstance(m.get("red_cards_home"), bool)
            and isinstance(m.get("red_cards_away"), (int, float)) and not isinstance(m.get("red_cards_away"), bool)
        ):
            lg_kh_list.append(float(m["yellow_cards_home"]) + float(m["red_cards_home"]))
            lg_ka_list.append(float(m["yellow_cards_away"]) + float(m["red_cards_away"]))
        iy_raw = str(m.get("iy_skor") or "")
        if "-" in iy_raw:
            try:
                ih0, ia0 = [int(x.strip()) for x in iy_raw.split("-", 1)]
                lg_ht_hg_list.append(float(ih0))
                lg_ht_ag_list.append(float(ia0))
            except Exception:
                pass
        for raw_t in (m.get("home", ""), m.get("away", "")):
            nt = _norm_name(raw_t)
            if nt:
                norm_map[nt] = raw_t

    lg_home_avg = round(sum(lg_hg_list) / len(lg_hg_list), 3) if lg_hg_list else None
    lg_away_avg = round(sum(lg_ag_list) / len(lg_ag_list), 3) if lg_ag_list else None
    lg_ht_home_avg = round(sum(lg_ht_hg_list) / len(lg_ht_hg_list), 3) if lg_ht_hg_list else None
    lg_ht_away_avg = round(sum(lg_ht_ag_list) / len(lg_ht_ag_list), 3) if lg_ht_ag_list else None
    lg_ch_avg = round(sum(lg_ch_list) / len(lg_ch_list), 3) if lg_ch_list else None
    lg_ca_avg = round(sum(lg_ca_list) / len(lg_ca_list), 3) if lg_ca_list else None
    lg_kh_avg = round(sum(lg_kh_list) / len(lg_kh_list), 3) if lg_kh_list else None
    lg_ka_avg = round(sum(lg_ka_list) / len(lg_ka_list), 3) if lg_ka_list else None

    all_norm = list(norm_map.keys())
    mapped = TEAM_NAME_MAP.get(team_name, team_name)
    target_norm = _norm_name(mapped)

    matched_norm = target_norm if target_norm in norm_map else None
    if not matched_norm:
        close = difflib.get_close_matches(target_norm, all_norm, n=1, cutoff=0.62)
        if close:
            matched_norm = close[0]
    if not matched_norm:
        stop_toks = {"united", "city", "real", "sporting", "athletic", "atletico", "inter", "dynamo", "olympique"}
        tokens = {t for t in target_norm.split() if len(t) > 3 and t not in stop_toks}
        best_cand, best_score = None, 0.0
        for cand in all_norm:
            c_toks = set(cand.split())
            overlap = len(tokens & c_toks)
            if overlap > 0:
                score = overlap / max(len(tokens | c_toks), 1)
                if score > best_score:
                    best_score = score
                    best_cand = cand
        if best_cand and best_score >= 0.34:
            matched_norm = best_cand
    if not matched_norm:
        return None

    team_games = [
        m for m in played_matches
        if _norm_name(m.get("home", "")) == matched_norm or _norm_name(m.get("away", "")) == matched_norm
    ]
    if not team_games:
        return None

    form_list = []
    for g in team_games[-5:]:
        if _norm_name(g.get("home", "")) == matched_norm:
            form_list.append("G" if g["hg"] > g["ag"] else ("B" if g["hg"] == g["ag"] else "M"))
        else:
            form_list.append("G" if g["ag"] > g["hg"] else ("B" if g["ag"] == g["hg"] else "M"))

    side_games = [
        g for g in team_games
        if (_norm_name(g.get("home", "")) == matched_norm if is_home else _norm_name(g.get("away", "")) == matched_norm)
    ]
    use_games = side_games[-12:] if len(side_games) >= 3 else team_games[-14:]

    w_ht_gf, w_ht_ga, w_ht_tot, ht_count = 0.0, 0.0, 0.0, 0
    corners_list, cards_list = [], []
    w_cf, w_ca, w_c_tot, c_side_cnt = 0.0, 0.0, 0.0, 0
    w_kf, w_ka, w_k_tot, k_side_cnt = 0.0, 0.0, 0.0, 0
    w_gf_sum, w_ga_sum, w_tot = 0.0, 0.0, 0.0
    n_games = len(use_games)

    for idx, g in enumerate(use_games):
        # Son oynanan maclara ustel zaman agirligi (decay=0.92)
        age = (n_games - 1) - idx
        w = 0.92 ** age
        is_h = _norm_name(g.get("home", "")) == matched_norm
        gf_val = float(g["hg"] if is_h else g["ag"])
        ga_val = float(g["ag"] if is_h else g["hg"])
        w_gf_sum += gf_val * w
        w_ga_sum += ga_val * w
        w_tot += w

        iy = str(g.get("iy_skor") or "")
        if "-" in iy:
            try:
                ih, ia = [int(x.strip()) for x in iy.split("-", 1)]
                w_ht_gf += float(ih if is_h else ia) * w
                w_ht_ga += float(ia if is_h else ih) * w
                w_ht_tot += w
                ht_count += 1
            except Exception:
                pass
        _same_side = (
            (is_home and _norm_name(g.get("home", "")) == matched_norm)
            or ((not is_home) and _norm_name(g.get("away", "")) == matched_norm)
            or len(side_games) == 0
        )
        if _same_side and isinstance(g.get("corners"), (int, float)):
            corners_list.append(float(g["corners"]))
        if _same_side and isinstance(g.get("corners_home"), (int, float)) and isinstance(g.get("corners_away"), (int, float)):
            cf_v = float(g["corners_home"] if is_h else g["corners_away"])
            ca_v = float(g["corners_away"] if is_h else g["corners_home"])
            w_cf += cf_v * w
            w_ca += ca_v * w
            w_c_tot += w
            c_side_cnt += 1
        if _same_side and isinstance(g.get("cards"), (int, float)):
            cards_list.append(float(g["cards"]))
        if (
            _same_side
            and isinstance(g.get("yellow_cards_home"), (int, float)) and not isinstance(g.get("yellow_cards_home"), bool)
            and isinstance(g.get("yellow_cards_away"), (int, float)) and not isinstance(g.get("yellow_cards_away"), bool)
            and isinstance(g.get("red_cards_home"), (int, float)) and not isinstance(g.get("red_cards_home"), bool)
            and isinstance(g.get("red_cards_away"), (int, float)) and not isinstance(g.get("red_cards_away"), bool)
        ):
            kh_full = float(g["yellow_cards_home"]) + float(g["red_cards_home"])
            ka_full = float(g["yellow_cards_away"]) + float(g["red_cards_away"])
            kf_v = kh_full if is_h else ka_full
            ka_v = ka_full if is_h else kh_full
            w_kf += kf_v * w
            w_ka += ka_v * w
            w_k_tot += w
            k_side_cnt += 1

    gf = (w_gf_sum / w_tot) if w_tot > 0 else None
    ga = (w_ga_sum / w_tot) if w_tot > 0 else None

    # API'den gelen gercek xG verisi varsa degistirilmeden dogrudan tasinir
    st_rec = _get_team_stats_index().get(matched_norm) or _get_team_stats_index().get(target_norm) or {}
    ext_xg, ext_xga, _, _ = _apply_venue_real_xg(st_rec, is_home)
    api_xg = round(float(ext_xg), 3) if isinstance(ext_xg, (int, float)) and not isinstance(ext_xg, bool) and ext_xg > 0 else None
    api_xga = round(float(ext_xga), 3) if isinstance(ext_xga, (int, float)) and not isinstance(ext_xga, bool) and ext_xga > 0 else None

    corners_avg = round(sum(corners_list) / len(corners_list), 1) if corners_list else (
        round(float(st_rec["ort_korner"]), 1) if isinstance(st_rec.get("ort_korner"), (int, float)) else None
    )
    cards_avg = round(sum(cards_list) / len(cards_list), 1) if cards_list else (
        round(float(st_rec["ort_kart"]), 1) if isinstance(st_rec.get("ort_kart"), (int, float)) else None
    )

    return {
        "team": team_name,
        "venue_side": "home" if is_home else "away",
        "goals_for": round(gf, 3) if gf is not None else None,
        "goals_against": round(ga, 3) if ga is not None else None,
        "api_xg": api_xg,
        "api_xga": api_xga,
        "lg_home_avg": lg_home_avg,
        "lg_away_avg": lg_away_avg,
        "lg_ht_home_avg": lg_ht_home_avg,
        "lg_ht_away_avg": lg_ht_away_avg,
        "ht_goals_for": round(w_ht_gf / w_ht_tot, 3) if ht_count >= 2 and w_ht_tot > 0 else None,
        "ht_goals_against": round(w_ht_ga / w_ht_tot, 3) if ht_count >= 2 and w_ht_tot > 0 else None,
        "ht_sample_size": ht_count,
        "corners_avg": corners_avg,
        "corners_for": round(w_cf / w_c_tot, 2) if c_side_cnt >= 2 and w_c_tot > 0 else None,
        "corners_against": round(w_ca / w_c_tot, 2) if c_side_cnt >= 2 and w_c_tot > 0 else None,
        "lg_ch_avg": lg_ch_avg,
        "lg_ca_avg": lg_ca_avg,
        "cards_avg": cards_avg,
        "cards_for": round(w_kf / w_k_tot, 2) if k_side_cnt >= 2 and w_k_tot > 0 else None,
        "cards_against": round(w_ka / w_k_tot, 2) if k_side_cnt >= 2 and w_k_tot > 0 else None,
        "lg_kh_avg": lg_kh_avg,
        "lg_ka_avg": lg_ka_avg,
        "api_sample_size": int(st_rec["O"]) if isinstance(st_rec.get("O"), (int, float)) and not isinstance(st_rec.get("O"), bool) and st_rec.get("O") > 0 else len(use_games),
        "sample_size": len(use_games),
        "form": "-".join(form_list),
        "has_real_data": True
    }


def extract_best_odds(bookmakers: list, home: str, away: str) -> dict:
    odds = {"MS1": None, "MSX": None, "MS2": None, "Over_2_5": None}
    if not isinstance(bookmakers, list):
        return odds

    def _valid_odd(val):
        if isinstance(val, bool) or val is None:
            return None
        try:
            num = float(val)
            return round(num, 4) if (num > 1.01 and num < 1000.0) else None
        except (TypeError, ValueError):
            return None

    def _keep_max(key, candidate):
        v = _valid_odd(candidate)
        if v is None:
            return
        cur = odds.get(key)
        if cur is None or v > cur:
            odds[key] = v

    h_norm = _norm_name(home)
    a_norm = _norm_name(away)

    for bm in bookmakers:
        if not isinstance(bm, dict):
            continue
        for mkt in (bm.get("markets") or []):
            if not isinstance(mkt, dict):
                continue
            mkey = str(mkt.get("key") or "").strip().lower()
            outcomes = mkt.get("outcomes") or []
            if mkey == "h2h":
                for oc in outcomes:
                    if not isinstance(oc, dict):
                        continue
                    oname = str(oc.get("name") or "").strip()
                    onorm = _norm_name(oname)
                    price = oc.get("price")
                    if onorm == "draw" or onorm == "beraberlik" or oname.upper() == "X":
                        _keep_max("MSX", price)
                    elif onorm == h_norm or (h_norm and (h_norm in onorm or onorm in h_norm)):
                        _keep_max("MS1", price)
                    elif onorm == a_norm or (a_norm and (a_norm in onorm or onorm in a_norm)):
                        _keep_max("MS2", price)
            elif mkey == "totals":
                for oc in outcomes:
                    if not isinstance(oc, dict):
                        continue
                    try:
                        point = float(oc.get("point"))
                    except (TypeError, ValueError):
                        continue
                    if abs(point - 2.5) > 1e-6:
                        continue
                    oname = str(oc.get("name") or "").strip().lower()
                    price = oc.get("price")
                    if oname in ("over", "ust", "üst"):
                        _keep_max("Over_2_5", price)
                    elif oname in ("under", "alt"):
                        _keep_max("Under_2_5", price)

    return odds


def derive_xg_from_odds(odds: dict) -> tuple[float | None, float | None]:
    o1, ox, o2 = odds.get("MS1"), odds.get("MSX"), odds.get("MS2")
    o_over = odds.get("Over_2_5")

    if not (o1 and ox and o2 and o_over and o_over > 1.05):
        return None, None

    imp_over = min(max(1.0 / o_over, 0.25), 0.82)
    total_xg = round(1.55 + (imp_over * 2.15), 2)

    inv_sum = (1 / o1) + (1 / ox) + (1 / o2)
    p1 = (1 / o1) / inv_sum
    p2 = (1 / o2) / inv_sum
    share_home = min(max((p1 + 0.15) / (p1 + p2 + 0.30), 0.25), 0.78)

    return round(total_xg * share_home, 2), round(total_xg * (1 - share_home), 2)


UNSUPPORTED_ODDS_SPORTS = {
    "soccer_england_wsl",
    "soccer_france_premiere_ligue_women",
    "soccer_netherlands_eredivisie_women",
    "soccer_mexico_ligamx_women",
}

_ODDS_CACHE_FILE = Path("odds_api_cache.json")

def _load_odds_disk_cache() -> dict:
    if not _ODDS_CACHE_FILE.exists():
        return {}
    try:
        raw = json.loads(_ODDS_CACHE_FILE.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except Exception:
        return {}

def _save_odds_disk_cache(cache_obj: dict) -> None:
    try:
        _ODDS_CACHE_FILE.write_text(json.dumps(cache_obj, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass

def get_upcoming_league_odds(sport_key: str, start_utc: datetime, end_utc: datetime) -> list:
    if sport_key in UNSUPPORTED_ODDS_SPORTS:
        return []
    keys = _get_odds_api_keys()
    if not keys:
        print(f"  [ODDS_HATA ({sport_key})] THE_ODDS_API_KEY bos!")
        return []

    now_ts = datetime.now(timezone.utc).timestamp()
    disk_cache = _load_odds_disk_cache()
    entry = disk_cache.get(sport_key)
    if isinstance(entry, dict) and "ts" in entry and "data" in entry:
        cached_data = entry.get("data") or []
        ttl_sec = 21600 if len(cached_data) > 0 else 43200  # Dolu lig 6 saat, bos lig 12 saat onbellek
        if (now_ts - float(entry.get("ts", 0))) < ttl_sec:
            return cached_data

    url = f"https://api.the-odds-api.com/v4/sports/{sport_key}/odds/"
    for idx, api_key in enumerate(keys):
        params = {
            "apiKey": api_key,
            "regions": "eu",
            "markets": "h2h,totals",
            "oddsFormat": "decimal",
            "commenceTimeFrom": start_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "commenceTimeTo": end_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        try:
            res = SESSION.get(url, params=params, timeout=15)
            if res.status_code == 401 and idx + 1 < len(keys):
                print(f"  [ODDS_ROTASYON ({sport_key})] Anahtar #{idx+1} kotasi doldu, siradaki anahtara geciliyor...")
                continue
            if res.status_code != 200:
                print(f"  [ODDS_HATA ({sport_key})] HTTP {res.status_code}: {res.text[:200]}")
                return (entry.get("data") or []) if isinstance(entry, dict) else []
            raw_data = res.json()
            now_check_utc = datetime.now(timezone.utc)
            data = []
            for _ev in (raw_data if isinstance(raw_data, list) else []):
                _ct_str = str(_ev.get("commence_time") or "").strip()
                if _ct_str:
                    try:
                        _ct_dt = datetime.fromisoformat(_ct_str.replace("Z", "+00:00"))
                        if _ct_dt <= now_check_utc:
                            continue  # Mac basladi; canli (in-play) oran kesinlikle alinmaz
                    except Exception:
                        pass
                data.append(_ev)
            kalan = res.headers.get("x-requests-remaining", "?")
            print(f"  [Oranlar Çekildi ({sport_key}) - Mac Oncesi: {len(data)}/{len(raw_data) if isinstance(raw_data, list) else 0} - Kalan Kredi: {kalan}]")
            disk_cache[sport_key] = {"ts": now_ts, "data": data}
            _save_odds_disk_cache(disk_cache)
            return data
        except Exception as e:
            print(f"  [ODDS_HATA ({sport_key})] Exception: {e}")
            return (entry.get("data") or []) if isinstance(entry, dict) else []
    return []


def calculate_analysis(home_metrics: dict | None, away_metrics: dict | None, odds: dict) -> dict | None:
    if not (home_metrics and away_metrics):
        return None

    veri_kaynagi = None
    home_xg: float | None = None
    away_xg: float | None = None

    h_api_xg = home_metrics.get("api_xg")
    a_api_xg = away_metrics.get("api_xg")
    h_api_xga = home_metrics.get("api_xga")
    a_api_xga = away_metrics.get("api_xga")
    lg_h_raw = home_metrics.get("lg_home_avg")
    lg_a_raw = away_metrics.get("lg_away_avg")
    lg_h = float(lg_h_raw) if isinstance(lg_h_raw, (int, float)) and not isinstance(lg_h_raw, bool) and lg_h_raw > 0 else 1.45
    lg_a = float(lg_a_raw) if isinstance(lg_a_raw, (int, float)) and not isinstance(lg_a_raw, bool) and lg_a_raw > 0 else 1.20

    has_sample = (
        home_metrics.get("sample_size") is not None
        or home_metrics.get("global_sample_size") is not None
        or away_metrics.get("sample_size") is not None
        or away_metrics.get("global_sample_size") is not None
    )
    n_h = float(home_metrics.get("sample_size") or home_metrics.get("global_sample_size") or 1)
    n_a = float(away_metrics.get("sample_size") or away_metrics.get("global_sample_size") or 1)
    k_shrink = 0.0

    if (
        isinstance(h_api_xg, (int, float)) and not isinstance(h_api_xg, bool) and h_api_xg > 0
        and isinstance(a_api_xg, (int, float)) and not isinstance(a_api_xg, bool) and a_api_xg > 0
    ):
        h_xg_base = float(h_api_xg)
        a_xg_base = float(a_api_xg)
        if (
            isinstance(h_api_xga, (int, float)) and not isinstance(h_api_xga, bool) and h_api_xga > 0
            and isinstance(a_api_xga, (int, float)) and not isinstance(a_api_xga, bool) and a_api_xga > 0
        ):
            home_xg = round(min(3.50, max(0.20, (h_xg_base + float(a_api_xga)) / 2.0)), 2)
            away_xg = round(min(3.50, max(0.20, (a_xg_base + float(h_api_xga)) / 2.0)), 2)
        else:
            home_xg = round(min(3.50, max(0.20, h_xg_base)), 2)
            away_xg = round(min(3.50, max(0.20, a_xg_base)), 2)
        veri_kaynagi = "Gercek API xG"
    elif (
        home_metrics.get("goals_for") is not None
        and home_metrics.get("goals_against") is not None
        and away_metrics.get("goals_for") is not None
        and away_metrics.get("goals_against") is not None
    ):
        if isinstance(lg_h_raw, (int, float)) and lg_h_raw > 0 and isinstance(lg_a_raw, (int, float)) and lg_a_raw > 0:
            h_gf_adj = float(home_metrics["goals_for"])
            h_ga_adj = float(home_metrics["goals_against"])
            a_gf_adj = float(away_metrics["goals_for"])
            a_ga_adj = float(away_metrics["goals_against"])

            h_att = h_gf_adj / lg_h
            a_def = a_ga_adj / lg_a
            home_xg = round(min(3.25, max(0.20, h_att * a_def * lg_h)), 2)

            a_att = a_gf_adj / lg_a
            h_def = h_ga_adj / lg_h
            away_xg = round(min(3.25, max(0.20, a_att * h_def * lg_a)), 2)
            if home_xg <= 0 or away_xg <= 0:
                return None
            veri_kaynagi = "Gercek Takim Istatistikleri"
        else:
            return None
    else:
        return None

    home_probs = [poisson.pmf(i, home_xg) for i in range(9)]
    away_probs = [poisson.pmf(j, away_xg) for j in range(9)]
    score_matrix = _apply_dixon_coles(np.outer(home_probs, away_probs), home_xg, away_xg, rho=0.0)

    ht_home_xg: float | None = None
    ht_away_xg: float | None = None
    iy_1 = iy_x = iy_2 = iy_0_5_ust_r = iy_1_5_ust_r = iy_kg_var_r = None
    if (
        home_metrics.get("ht_goals_for") is not None
        and away_metrics.get("ht_goals_against") is not None
        and away_metrics.get("ht_goals_for") is not None
        and home_metrics.get("ht_goals_against") is not None
        and isinstance(home_metrics.get("lg_ht_home_avg"), (int, float))
        and float(home_metrics["lg_ht_home_avg"]) > 0
        and isinstance(away_metrics.get("lg_ht_away_avg"), (int, float))
        and float(away_metrics["lg_ht_away_avg"]) > 0
    ):
        lg_ht_h = float(home_metrics["lg_ht_home_avg"])
        lg_ht_a = float(away_metrics["lg_ht_away_avg"])
        n_ht_h = float(home_metrics.get("ht_sample_size") or 3)
        n_ht_a = float(away_metrics.get("ht_sample_size") or 3)
        k_ht = 5.0

        ht_h_gf = (n_ht_h * float(home_metrics["ht_goals_for"]) + k_ht * lg_ht_h) / (n_ht_h + k_ht)
        ht_h_ga = (n_ht_h * float(home_metrics["ht_goals_against"]) + k_ht * lg_ht_a) / (n_ht_h + k_ht)
        ht_a_gf = (n_ht_a * float(away_metrics["ht_goals_for"]) + k_ht * lg_ht_a) / (n_ht_a + k_ht)
        ht_a_ga = (n_ht_a * float(away_metrics["ht_goals_against"]) + k_ht * lg_ht_h) / (n_ht_a + k_ht)

        ht_h_att = ht_h_gf / lg_ht_h
        ht_a_def = ht_a_ga / lg_ht_h
        ht_a_att = ht_a_gf / lg_ht_a
        ht_h_def = ht_h_ga / lg_ht_a
        ht_home_xg = round(min(home_xg * 0.72, max(0.12, ht_h_att * ht_a_def * lg_ht_h)), 2)
        ht_away_xg = round(min(away_xg * 0.72, max(0.12, ht_a_att * ht_h_def * lg_ht_a)), 2)

        ht_matrix = _apply_dixon_coles(
            np.outer(
                [poisson.pmf(i, ht_home_xg) for i in range(6)],
                [poisson.pmf(j, ht_away_xg) for j in range(6)],
            ),
            ht_home_xg,
            ht_away_xg,
            rho=0.0,
        )
        iy_1 = round(float(np.sum(np.tril(ht_matrix, -1)) * 100), 1)
        iy_x = round(float(np.sum(np.diag(ht_matrix)) * 100), 1)
        iy_2 = round(float(np.sum(np.triu(ht_matrix, 1)) * 100), 1)
        _iy_diff = round(100.0 - (iy_1 + iy_x + iy_2), 1)
        if _iy_diff != 0.0:
            if iy_x >= iy_1 and iy_x >= iy_2:
                iy_x = round(iy_x + _iy_diff, 1)
            elif iy_1 >= iy_x and iy_1 >= iy_2:
                iy_1 = round(iy_1 + _iy_diff, 1)
            else:
                iy_2 = round(iy_2 + _iy_diff, 1)
        iy_0_5_ust_r = round((1.0 - float(ht_matrix[0, 0])) * 100, 1)
        iy_1_5_ust_r = round(
            sum(float(ht_matrix[i, j]) * 100 for i in range(6) for j in range(6) if i + j >= 2),
            1,
        )
        iy_kg_var_r = round(
            sum(float(ht_matrix[i, j]) * 100 for i in range(1, 6) for j in range(1, 6)),
            1,
        )

    over_1_5 = 0.0
    over_2_5 = 0.0
    over_3_5 = 0.0
    kg_var = 0.0
    for i in range(9):
        for j in range(9):
            if i + j > 1.5:
                over_1_5 += score_matrix[i, j] * 100
            if i + j > 2.5:
                over_2_5 += score_matrix[i, j] * 100
            if i + j > 3.5:
                over_3_5 += score_matrix[i, j] * 100
            if i > 0 and j > 0:
                kg_var += score_matrix[i, j] * 100

    _ms1_r = round(float(np.sum(np.tril(score_matrix, -1)) * 100), 1)
    _msx_r = round(float(np.sum(np.diag(score_matrix)) * 100), 1)
    _ms2_r = round(float(np.sum(np.triu(score_matrix, 1)) * 100), 1)
    _1x2_diff = round(100.0 - (_ms1_r + _msx_r + _ms2_r), 1)
    if _1x2_diff != 0.0:
        if _ms1_r >= _msx_r and _ms1_r >= _ms2_r:
            _ms1_r = round(_ms1_r + _1x2_diff, 1)
        elif _ms2_r >= _ms1_r and _ms2_r >= _msx_r:
            _ms2_r = round(_ms2_r + _1x2_diff, 1)
        else:
            _msx_r = round(_msx_r + _1x2_diff, 1)

    _over_0_5_r = round((1.0 - float(score_matrix[0, 0])) * 100.0, 1)
    _under_0_5_r = round(max(0.0, 100.0 - _over_0_5_r), 1)

    probs = {
        "MS1": _ms1_r,
        "MSX": _msx_r,
        "MS2": _ms2_r,
        "Over_0_5": _over_0_5_r,
        "Under_0_5": _under_0_5_r,
        "Over_1_5": round(float(over_1_5), 1),
        "Under_1_5": round(max(0.0, 100.0 - float(over_1_5)), 1),
        "Over_2_5": round(float(over_2_5), 1),
        "Under_2_5": round(max(0.0, 100.0 - float(over_2_5)), 1),
        "Over_3_5": round(float(over_3_5), 1),
        "Under_3_5": round(max(0.0, 100.0 - float(over_3_5)), 1),
        "KG_Var": round(float(kg_var), 1),
        "KG_Yok": round(max(0.0, 100.0 - float(kg_var)), 1),
        "IY_1": iy_1,
        "IY_X": iy_x,
        "IY_2": iy_2,
        "IY_0_5_Ust": iy_0_5_ust_r,
        "IY_0_5_Alt": round(max(0.0, 100.0 - iy_0_5_ust_r), 1) if iy_0_5_ust_r is not None else None,
        "IY_1_5_Ust": iy_1_5_ust_r,
        "IY_1_5_Alt": round(max(0.0, 100.0 - iy_1_5_ust_r), 1) if iy_1_5_ust_r is not None else None,
        "IY_KG_Var": iy_kg_var_r,
    }

    value_picks = []
    if veri_kaynagi is not None:
        for market in ["MS1", "MSX", "MS2", "Over_2_5"]:
            odd = (odds or {}).get(market)
            prob = probs.get(market)
            if isinstance(odd, (int, float)) and not isinstance(odd, bool) and odd > 1.01 and isinstance(prob, (int, float)) and prob > 0:
                edge = ((prob / 100) * odd) - 1
                if 0.05 <= edge <= 0.65:
                    implied_prob = round(100.0 / float(odd), 1)
                    sapma_puan = round(float(prob) - implied_prob, 1)
                    value_picks.append({
                        "pazar": market,
                        "oran": odd,
                        "model_olasilik": prob,
                        "piyasa_olasilik": implied_prob,
                        "sapma_puan": sapma_puan,
                        "avantaj_yuzde": round(edge * 100, 1)
                    })

    def _pos_num(v):
        return isinstance(v, (int, float)) and not isinstance(v, bool) and float(v) > 0

    def _pos_num(v):
        return isinstance(v, (int, float)) and not isinstance(v, bool) and float(v) > 0

    _hr = _get_team_stats_index().get(_norm_name(home_metrics.get("team") or "")) or {}
    _ar = _get_team_stats_index().get(_norm_name(away_metrics.get("team") or "")) or {}

    expected_corners = None
    home_expected_corners = None
    away_expected_corners = None

    if (
        _pos_num(home_metrics.get("corners_for"))
        and _pos_num(away_metrics.get("corners_against"))
        and _pos_num(home_metrics.get("lg_ch_avg"))
    ):
        lg_ch = float(home_metrics["lg_ch_avg"])
        n_c_h = float(home_metrics.get("sample_size") or home_metrics.get("global_sample_size") or 4)
        k_c = 5.0
        h_cf_adj = (n_c_h * float(home_metrics["corners_for"]) + k_c * lg_ch) / (n_c_h + k_c)
        a_ca_adj = (n_c_h * float(away_metrics["corners_against"]) + k_c * lg_ch) / (n_c_h + k_c)
        home_expected_corners = round(max(0.0, (h_cf_adj / lg_ch) * (a_ca_adj / lg_ch) * lg_ch), 1)
    elif _pos_num(_hr.get("ort_korner")):
        home_expected_corners = round(float(_hr["ort_korner"]), 1)

    if (
        _pos_num(away_metrics.get("corners_for"))
        and _pos_num(home_metrics.get("corners_against"))
        and _pos_num(away_metrics.get("lg_ca_avg"))
    ):
        lg_ca = float(away_metrics["lg_ca_avg"])
        n_c_a = float(away_metrics.get("sample_size") or away_metrics.get("global_sample_size") or 4)
        k_c = 5.0
        a_cf_adj = (n_c_a * float(away_metrics["corners_for"]) + k_c * lg_ca) / (n_c_a + k_c)
        h_ca_adj = (n_c_a * float(home_metrics["corners_against"]) + k_c * lg_ca) / (n_c_a + k_c)
        away_expected_corners = round(max(0.0, (a_cf_adj / lg_ca) * (h_ca_adj / lg_ca) * lg_ca), 1)
    elif _pos_num(_ar.get("ort_korner")):
        away_expected_corners = round(float(_ar["ort_korner"]), 1)

    if home_expected_corners is not None and away_expected_corners is not None:
        expected_corners = round(home_expected_corners + away_expected_corners, 1)

    expected_cards = None
    home_expected_cards = None
    away_expected_cards = None

    if (
        _pos_num(home_metrics.get("cards_for"))
        and _pos_num(away_metrics.get("cards_against"))
        and _pos_num(home_metrics.get("lg_kh_avg"))
    ):
        lg_kh = float(home_metrics["lg_kh_avg"])
        n_k_h = float(home_metrics.get("sample_size") or home_metrics.get("global_sample_size") or 4)
        k_k = 5.0
        h_kf_adj = (n_k_h * float(home_metrics["cards_for"]) + k_k * lg_kh) / (n_k_h + k_k)
        a_ka_adj = (n_k_h * float(away_metrics["cards_against"]) + k_k * lg_kh) / (n_k_h + k_k)
        home_expected_cards = round(max(0.0, (h_kf_adj / lg_kh) * (a_ka_adj / lg_kh) * lg_kh), 1)
    elif _pos_num(_hr.get("ort_kart")):
        home_expected_cards = round(float(_hr["ort_kart"]), 1)

    if (
        _pos_num(away_metrics.get("cards_for"))
        and _pos_num(home_metrics.get("cards_against"))
        and _pos_num(away_metrics.get("lg_ka_avg"))
    ):
        lg_ka = float(away_metrics["lg_ka_avg"])
        n_k_a = float(away_metrics.get("sample_size") or away_metrics.get("global_sample_size") or 4)
        k_k = 5.0
        a_kf_adj = (n_k_a * float(away_metrics["cards_for"]) + k_k * lg_ka) / (n_k_a + k_k)
        h_ka_adj = (n_k_a * float(home_metrics["cards_against"]) + k_k * lg_ka) / (n_k_a + k_k)
        away_expected_cards = round(max(0.0, (a_kf_adj / lg_ka) * (h_ka_adj / lg_ka) * lg_ka), 1)
    elif _pos_num(_ar.get("ort_kart")):
        away_expected_cards = round(float(_ar["ort_kart"]), 1)

    if home_expected_cards is not None and away_expected_cards is not None:
        expected_cards = round(home_expected_cards + away_expected_cards, 1)

    cal_candidates = []
    if probs["Over_1_5"] >= 76.0:
        cal_candidates.append({"market": "Over_1_5", "label": "1.5 Üst", "prob": probs["Over_1_5"], "score": probs["Over_1_5"] + 3.0})
    elif probs["Over_1_5"] >= 72.5:
        cal_candidates.append({"market": "Over_1_5", "label": "1.5 Üst", "prob": probs["Over_1_5"], "score": probs["Over_1_5"] + 1.0})

    if probs["IY_0_5_Ust"] is not None:
        if probs["IY_0_5_Ust"] >= 75.0:
            cal_candidates.append({"market": "IY_0_5_Ust", "label": "İY 0.5 Üst", "prob": probs["IY_0_5_Ust"], "score": probs["IY_0_5_Ust"] + 2.5})
        elif probs["IY_0_5_Ust"] >= 70.0:
            cal_candidates.append({"market": "IY_0_5_Ust", "label": "İY 0.5 Üst", "prob": probs["IY_0_5_Ust"], "score": probs["IY_0_5_Ust"] + 0.5})

    dc_1x = round(probs["MS1"] + probs["MSX"], 1)
    dc_x2 = round(probs["MS2"] + probs["MSX"], 1)
    if dc_1x >= 80.0 and probs["MS1"] < 62.0:
        cal_candidates.append({"market": "DC_1X", "label": "1X Çifte Şans", "prob": dc_1x, "score": dc_1x - 4.0})
    if dc_x2 >= 83.0 and probs["MS2"] < 66.0:
        cal_candidates.append({"market": "DC_X2", "label": "X2 Çifte Şans", "prob": dc_x2, "score": dc_x2 - 4.0})

    if probs["MS1"] >= 62.0:
        cal_candidates.append({"market": "MS1", "label": "MS1", "prob": probs["MS1"], "score": probs["MS1"] + 6.0})
    if probs["MS2"] >= 66.0:
        cal_candidates.append({"market": "MS2", "label": "MS2", "prob": probs["MS2"], "score": probs["MS2"] + 6.0})

    if probs["Over_2_5"] >= 60.0:
        cal_candidates.append({"market": "Over_2_5", "label": "2.5 Üst", "prob": probs["Over_2_5"], "score": probs["Over_2_5"] + 4.0})
    if probs["KG_Var"] >= 60.0:
        cal_candidates.append({"market": "KG_Var", "label": "KG Var", "prob": probs["KG_Var"], "score": probs["KG_Var"] + 2.0})

    if not cal_candidates:
        system_pick = {"market": "NONE", "label": "TERCİH YOK", "prob": None, "odd": None}
        alt_pick = None
    else:
        cal_candidates.sort(key=lambda x: x["score"], reverse=True)
        top_mkt = cal_candidates[0]["market"]
        pick_odd = (odds or {}).get(top_mkt)
        system_pick = {"market": top_mkt, "label": cal_candidates[0]["label"], "prob": apply_soft_cap_pct(cal_candidates[0]["prob"]), "odd": pick_odd}
        alt_pick = None
        for cand in cal_candidates[1:]:
            if cand["market"] != system_pick["market"]:
                alt_pick = {"market": cand["market"], "label": cand["label"], "prob": apply_soft_cap_pct(cand["prob"])}
                break

    return {
        "veri_kaynagi": veri_kaynagi,
        "home_xg": home_xg,
        "away_xg": away_xg,
        "ht_home_xg": ht_home_xg,
        "ht_away_xg": ht_away_xg,
        "expected_corners": expected_corners,
        "home_expected_corners": home_expected_corners,
        "away_expected_corners": away_expected_corners,
        "ic_saha_ozet": {
            "mac_sayisi": home_metrics.get("side_sample_size") or home_metrics.get("sample_size"),
            "gol_atilan": home_metrics.get("goals_for"),
            "gol_yenilen": home_metrics.get("goals_against"),
            "iy_gol_atilan": home_metrics.get("ht_goals_for"),
            "iy_gol_yenilen": home_metrics.get("ht_goals_against"),
            "korner_atilan": home_metrics.get("corners_for"),
            "korner_yenilen": home_metrics.get("corners_against"),
            "kart_atilan": home_metrics.get("cards_for"),
            "kart_yenilen": home_metrics.get("cards_against"),
        },
        "deplasman_ozet": {
            "mac_sayisi": away_metrics.get("side_sample_size") or away_metrics.get("sample_size"),
            "gol_atilan": away_metrics.get("goals_for"),
            "gol_yenilen": away_metrics.get("goals_against"),
            "iy_gol_atilan": away_metrics.get("ht_goals_for"),
            "iy_gol_yenilen": away_metrics.get("ht_goals_against"),
            "korner_atilan": away_metrics.get("corners_for"),
            "korner_yenilen": away_metrics.get("corners_against"),
            "kart_atilan": away_metrics.get("cards_for"),
            "kart_yenilen": away_metrics.get("cards_against"),
        },
        "expected_cards": expected_cards,
        "home_expected_cards": home_expected_cards,
        "away_expected_cards": away_expected_cards,
        "iy_expected_corners": round(expected_corners * 0.45, 1) if expected_corners is not None else None,
        "probabilities": probs,
        "system_pick": system_pick,
        "alt_pick": alt_pick,
        "odds": odds or {"MS1": None, "MSX": None, "MS2": None, "Over_2_5": None},
        "value_picks": value_picks
    }


def build_dynamic_fallback_commentary(home: str, away: str, analysis: dict) -> str:
    if not analysis or not analysis.get("probabilities") or analysis.get("home_xg") is None or analysis.get("away_xg") is None:
        return f"{home} - {away} karşılaşması için yeterli geçmiş istatistik verisi bulunmadığından olasılık ve xG projeksiyonu üretilmedi."
    probs = analysis["probabilities"]
    h_xg, a_xg = analysis["home_xg"], analysis["away_xg"]
    total_xg = round(h_xg + a_xg, 2)

    if probs["MS1"] > probs["MS2"] + 12:
        side_note = f"{home} iç saha beklentisinde ({h_xg} xG) rakibine kıyasla daha baskın görünüyor (MS1 %{probs['MS1']})."
    elif probs["MS2"] > probs["MS1"] + 12:
        side_note = f"Deplasman ekibi {away} ({a_xg} xG) hücum verimliliğiyle maçın favorisi konumunda (MS2 %{probs['MS2']})."
    else:
        side_note = f"{home} ({h_xg} xG) ve {away} ({a_xg} xG) arasında dengeli bir güç dağılımı ve orta saha mücadelesi bekleniyor."

    tempo_note = (
        f"Toplam {total_xg} beklenen gol projeksiyonu karşılaşmayı 2.5 Üst (%{probs['Over_2_5']}) ve KG Var (%{probs['KG_Var']}) senaryolarına yaklaştırıyor."
        if total_xg >= 2.65
        else f"Toplam {total_xg} xG beklentisi daha kontrollü bir tempoya işaret ederken KG Var olasılığı %{probs['KG_Var']} seviyesinde."
    )

    value_note = ""
    if analysis["value_picks"]:
        best = max(analysis["value_picks"], key=lambda x: x["avantaj_yuzde"])
        value_note = f" Piyasa oranlarına kıyasla {best['pazar']} ({best['oran']}) seçeneğinde +%{best['avantaj_yuzde']} matematiksel değer avantajı öne çıkıyor."

    return f"{side_note} {tempo_note}{value_note}"


def generate_ai_commentary(league_name: str, home: str, away: str, home_form: str, away_form: str, analysis: dict) -> str:
    if not analysis or not analysis.get("probabilities"):
        return f"{home} - {away} karşılaşması için mevcut istatistik ve önbellek verileri işlendi."
    return build_dynamic_fallback_commentary(home, away, analysis)
def load_existing_cache() -> tuple[dict, datetime | None]:
    """Henüz başlamamış maçları TR saat dilimiyle doğru okuyup son taranan UTC sınırını döndürür."""
    cache = {}
    max_kickoff_utc = None

    if os.path.exists("gunluk_bulten.json"):
        try:
            with open("gunluk_bulten.json", "r", encoding="utf-8") as f:
                items = json.load(f)
            now_utc = datetime.now(timezone.utc)
            for item in items:
                kickoff_tr = datetime.strptime(item["tarih_saat"], "%Y-%m-%d %H:%M").replace(tzinfo=TR_TZ)
                kickoff_utc = kickoff_tr.astimezone(timezone.utc)
                is_valid = not (item["analiz"]["home_xg"] == 1.35 and item["analiz"]["away_xg"] == 1.1)
                if kickoff_utc > now_utc and is_valid:
                    cache[item["id"]] = item
                    if max_kickoff_utc is None or kickoff_utc > max_kickoff_utc:
                        max_kickoff_utc = kickoff_utc
        except Exception:
            pass

    if os.path.exists(META_FILE):
        try:
            with open(META_FILE, "r", encoding="utf-8") as f:
                meta = json.load(f)
            saved_until = datetime.fromisoformat(meta["covered_until_utc"])
            if saved_until.tzinfo is None:
                saved_until = saved_until.replace(tzinfo=timezone.utc)
            if max_kickoff_utc is None or saved_until > max_kickoff_utc:
                max_kickoff_utc = saved_until
        except Exception:
            pass

    return cache, max_kickoff_utc


def save_bulletin(matches_list: list, covered_until_utc: datetime | None = None):
    matches_list.sort(key=lambda x: x["tarih_saat"])
    with open("gunluk_bulten.json", "w", encoding="utf-8") as f:
        json.dump(matches_list, f, ensure_ascii=False, indent=2)
    if covered_until_utc:
        with open(META_FILE, "w", encoding="utf-8") as f:
            json.dump({"covered_until_utc": covered_until_utc.isoformat()}, f)




def archive_finished_matches() -> int:
    """Skorlar ESPN uzerinden 0 krediyle alindigi icin The Odds API /scores/ kredi tuketimi devre disi."""
    return 0
    if not THE_ODDS_API_KEY or not os.path.exists("gunluk_bulten.json"):
        return 0
    try:
        bulten = json.loads(Path("gunluk_bulten.json").read_text(encoding="utf-8"))
    except Exception:
        return 0

    now_utc = datetime.now(timezone.utc)
    past_by_league: dict[str, list[dict]] = {}
    for item in bulten:
        try:
            ko_utc = datetime.strptime(item["tarih_saat"], "%Y-%m-%d %H:%M").replace(tzinfo=TR_TZ).astimezone(timezone.utc)
            if ko_utc + timedelta(hours=2) <= now_utc and item.get("sport_key"):
                past_by_league.setdefault(item["sport_key"], []).append(item)
        except Exception:
            continue

    if not past_by_league:
        return 0

    arsiv_path = Path("gecmis_analizler.json")
    arsiv = []
    if arsiv_path.exists():
        try:
            raw_a = json.loads(arsiv_path.read_text(encoding="utf-8"))
            arsiv = raw_a if isinstance(raw_a, list) else (raw_a.get("maclar") or [])
        except Exception:
            arsiv = []

    existing_ids = {str(x.get("id")) for x in arsiv if x.get("id")}
    added = 0

    for sk, items in past_by_league.items():
        url = f"https://api.the-odds-api.com/v4/sports/{sk}/scores/"
        try:
            res = SESSION.get(url, params={"apiKey": THE_ODDS_API_KEY, "daysFrom": 3}, timeout=12)
            if res.status_code != 200:
                continue
            scores_map = {str(s["id"]): s for s in res.json() if s.get("completed") and s.get("scores")}
            for item in items:
                mid = str(item.get("id") or "")
                if not mid or mid in existing_ids or mid not in scores_map:
                    continue
                sc_list = scores_map[mid]["scores"]
                h_sc = next((s["score"] for s in sc_list if s["name"] == item["ev_sahibi"]), None)
                a_sc = next((s["score"] for s in sc_list if s["name"] == item["deplasman"]), None)
                if h_sc is not None and a_sc is not None and str(h_sc).isdigit() and str(a_sc).isdigit():
                    rec = dict(item)
                    rec["gercek_skor"] = f"{int(h_sc)}-{int(a_sc)}"
                    rec["ev_skor"] = int(h_sc)
                    rec["dep_skor"] = int(a_sc)
                    arsiv.append(rec)
                    existing_ids.add(mid)
                    added += 1
        except Exception:
            continue

    if added > 0:
        arsiv.sort(key=lambda x: x.get("tarih_saat", ""), reverse=True)
        arsiv_path.write_text(json.dumps(arsiv, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[Arsiv Guncellendi] {added} bitmis mac gecmis_analizler.json dosyasina eklendi.")
    return added


def run_rolling_pipeline(total_hours: int = 72):
    archive_finished_matches()
    now_utc = datetime.now(timezone.utc)
    start_utc = now_utc + timedelta(minutes=10)
    target_end_utc = now_utc + timedelta(hours=total_hours)

    existing_cache, covered_until_utc = load_existing_cache()
    tum_maclar_dict = dict(existing_cache)

    save_bulletin(list(tum_maclar_dict.values()))
    print(f"Önbellekten korunan mevcut gelecek maç sayısı: {len(tum_maclar_dict)}")

    if covered_until_utc and covered_until_utc > start_utc:
        fetch_from_utc = covered_until_utc - timedelta(minutes=15)
    else:
        fetch_from_utc = start_utc

    if fetch_from_utc >= target_end_utc - timedelta(minutes=30):
        print("Önümüzdeki 72 saatin tamamı zaten güncel önbellekte mevcut. Hiç kredi harcanmadı!")
        return

    missing_hours = round((target_end_utc - fetch_from_utc).total_seconds() / 3600, 1)
    from_tr = fetch_from_utc.astimezone(TR_TZ).strftime("%Y-%m-%d %H:%M")
    to_tr = target_end_utc.astimezone(TR_TZ).strftime("%Y-%m-%d %H:%M")
    print(f"Yalnızca eksik olan {missing_hours} saatlik yeni dilim taranacak: [{from_tr} -> {to_tr}]")

    leagues = get_all_active_soccer_leagues()
    if not leagues:
        return

    active_leagues = []
    print("\nAktif ligler yalnızca eksik dilim için ücretsiz (/events - 0 kredi) kontrol ediliyor...")
    for lg in leagues:
        if check_league_has_upcoming_events(lg["key"], fetch_from_utc, target_end_utc):
            active_leagues.append(lg)

    skipped = len(leagues) - len(active_leagues)
    print(f"Bu yeni dilimde maçı olan lig sayısı: {len(active_leagues)} ({skipped} lig için 0 kredi harcandı!)")

    latest_processed_utc = covered_until_utc
    for lg in active_leagues:
        sport_key = lg["key"]
        league_title = lg["title"]
        print(f"\n>>> Yeni Dilim İşleniyor: {league_title}")

        matches = get_upcoming_league_odds(sport_key, fetch_from_utc, target_end_utc)
        if not matches:
            continue

        played_matches = load_league_history(sport_key)

        for m in matches:
            kickoff_dt = datetime.fromisoformat(m["commence_time"].replace("Z", "+00:00"))
            if kickoff_dt < start_utc:
                continue

            if latest_processed_utc is None or kickoff_dt > latest_processed_utc:
                latest_processed_utc = kickoff_dt

            match_id = m["id"]
            home = m["home_team"]
            away = m["away_team"]
            kickoff_tr = kickoff_dt.astimezone(TR_TZ).strftime("%Y-%m-%d %H:%M")
            match_title = f"{home} vs {away}"

            odds = extract_best_odds(m.get("bookmakers", []), home, away)
            build_team_global_pool(played_matches)
            home_metrics = get_team_global_metrics(home, is_home=True, target_sport_key=sport_key)
            away_metrics = get_team_global_metrics(away, is_home=False, target_sport_key=sport_key)
            home_form = home_metrics["form"] if home_metrics else "Piyasa Modeli"
            away_form = away_metrics["form"] if away_metrics else "Piyasa Modeli"
            analysis = calculate_analysis(home_metrics, away_metrics, odds)

            if match_id in tum_maclar_dict:
                tum_maclar_dict[match_id]["analiz"] = analysis
                save_bulletin(list(tum_maclar_dict.values()), covered_until_utc=latest_processed_utc)
                continue

            print(f"  Yeni Maç Eklendi: {match_title} ({kickoff_tr})...")
            ai_yorum = generate_ai_commentary(league_title, home, away, home_form, away_form, analysis)

            tum_maclar_dict[match_id] = {
                "id": match_id,
                "sport_key": sport_key,
                "tarih_saat": kickoff_tr,
                "lig": league_title,
                "ev_sahibi": home,
                "deplasman": away,
                "ev_form": home_form,
                "dep_form": away_form,
                "analiz": analysis,
                "ai_yorum": ai_yorum
            }
            save_bulletin(list(tum_maclar_dict.values()), covered_until_utc=latest_processed_utc)
            time.sleep(0.25)

    save_bulletin(list(tum_maclar_dict.values()), covered_until_utc=target_end_utc)
    print(f"\nTAMAMLANDI! Toplam {len(tum_maclar_dict)} maç (72 saatlik dilim) bültende hazır.")


if __name__ == "__main__":
    run_rolling_pipeline(total_hours=72)
def apply_soft_cap_pct(prob_pct: float, threshold: float = 85.0, slope: float = 0.35, cap: float = 88.0) -> float:
    val = float(prob_pct)
    if val <= threshold:
        return round(val, 2)
    capped = min(cap, threshold + (val - threshold) * slope)
    return round(capped, 2)
