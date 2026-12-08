import os
import time
import json
import difflib
import requests
import numpy as np
from pathlib import Path
from datetime import datetime, timezone, timedelta
from scipy.stats import poisson
from google import genai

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
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
ai_client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None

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
EXHAUSTED_MODELS: set[str] = set()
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
                if not sk:
                    continue
                by_league.setdefault(sk, []).append({
                    "home": rec.get("home", ""),
                    "away": rec.get("away", ""),
                    "hg": rec.get("hg") if rec.get("hg") is not None else 0,
                    "ag": rec.get("ag") if rec.get("ag") is not None else 0,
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
        for season in ["2026-27", "2025-26"]:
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


def _apply_dixon_coles(matrix: np.ndarray, home_xg: float, away_xg: float, rho: float = -0.11) -> np.ndarray:
    """Dusuk skorlu hucrelerdeki (0-0, 1-0, 0-1, 1-1) sistematik Poisson sapmasini duzeltir."""
    m = matrix.copy()
    if m.shape[0] >= 2 and m.shape[1] >= 2:
        rho_c = max(-0.18, min(0.05, rho))
        m[0, 0] *= max(0.05, 1.0 - (home_xg * away_xg * rho_c))
        m[1, 0] *= max(0.05, 1.0 + (away_xg * rho_c))
        m[0, 1] *= max(0.05, 1.0 + (home_xg * rho_c))
        m[1, 1] *= max(0.05, 1.0 - rho_c)
        total = float(np.sum(m))
        if total > 0:
            m /= total
    return m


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
        if isinstance(m.get("yellow_cards_home"), (int, float)) and isinstance(m.get("yellow_cards_away"), (int, float)):
            rh0 = float(m.get("red_cards_home") or 0)
            ra0 = float(m.get("red_cards_away") or 0)
            lg_kh_list.append(float(m["yellow_cards_home"]) + rh0)
            lg_ka_list.append(float(m["yellow_cards_away"]) + ra0)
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

    lg_home_avg = round(sum(lg_hg_list) / len(lg_hg_list), 3) if len(lg_hg_list) >= 8 else 1.48
    lg_away_avg = round(sum(lg_ag_list) / len(lg_ag_list), 3) if len(lg_ag_list) >= 8 else 1.18
    lg_ht_home_avg = round(sum(lg_ht_hg_list) / len(lg_ht_hg_list), 3) if len(lg_ht_hg_list) >= 8 else round(lg_home_avg * 0.44, 3)
    lg_ht_away_avg = round(sum(lg_ht_ag_list) / len(lg_ht_ag_list), 3) if len(lg_ht_ag_list) >= 8 else round(lg_away_avg * 0.44, 3)
    lg_ch_avg = round(sum(lg_ch_list) / len(lg_ch_list), 3) if len(lg_ch_list) >= 6 else 5.25
    lg_ca_avg = round(sum(lg_ca_list) / len(lg_ca_list), 3) if len(lg_ca_list) >= 6 else 4.35
    lg_kh_avg = round(sum(lg_kh_list) / len(lg_kh_list), 3) if len(lg_kh_list) >= 6 else 2.05
    lg_ka_avg = round(sum(lg_ka_list) / len(lg_ka_list), 3) if len(lg_ka_list) >= 6 else 2.25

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
        if isinstance(g.get("corners"), (int, float)):
            corners_list.append(float(g["corners"]))
        if isinstance(g.get("corners_home"), (int, float)) and isinstance(g.get("corners_away"), (int, float)):
            cf_v = float(g["corners_home"] if is_h else g["corners_away"])
            ca_v = float(g["corners_away"] if is_h else g["corners_home"])
            w_cf += cf_v * w
            w_ca += ca_v * w
            w_c_tot += w
            c_side_cnt += 1
        if isinstance(g.get("cards"), (int, float)):
            cards_list.append(float(g["cards"]))
        if isinstance(g.get("yellow_cards_home"), (int, float)) and isinstance(g.get("yellow_cards_away"), (int, float)):
            kh_full = float(g["yellow_cards_home"]) + float(g.get("red_cards_home") or 0)
            ka_full = float(g["yellow_cards_away"]) + float(g.get("red_cards_away") or 0)
            kf_v = kh_full if is_h else ka_full
            ka_v = ka_full if is_h else kh_full
            w_kf += kf_v * w
            w_ka += ka_v * w
            w_k_tot += w
            k_side_cnt += 1

    gf = w_gf_sum / w_tot if w_tot > 0 else 1.25
    ga = w_ga_sum / w_tot if w_tot > 0 else 1.25

    # takim_istatistikleri.json icinden xG, korner ve kart zenginlestirmesi
    st_rec = _get_team_stats_index().get(matched_norm) or _get_team_stats_index().get(target_norm) or {}
    ext_xg = st_rec.get("ort_xg")
    ext_xga = st_rec.get("ort_xga")
    if isinstance(ext_xg, (int, float)) and ext_xg > 0:
        gf = (0.65 * gf) + (0.35 * float(ext_xg))
    if isinstance(ext_xga, (int, float)) and ext_xga > 0:
        ga = (0.65 * ga) + (0.35 * float(ext_xga))

    corners_avg = round(sum(corners_list) / len(corners_list), 1) if corners_list else (
        round(float(st_rec["ort_korner"]), 1) if isinstance(st_rec.get("ort_korner"), (int, float)) else None
    )
    cards_avg = round(sum(cards_list) / len(cards_list), 1) if cards_list else (
        round(float(st_rec["ort_kart"]), 1) if isinstance(st_rec.get("ort_kart"), (int, float)) else None
    )

    return {
        "goals_for": round(gf, 3),
        "goals_against": round(ga, 3),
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


def get_upcoming_league_odds(sport_key: str, start_utc: datetime, end_utc: datetime) -> list:
    if not THE_ODDS_API_KEY:
        return []
    url = f"https://api.the-odds-api.com/v4/sports/{sport_key}/odds/"
    params = {
        "apiKey": THE_ODDS_API_KEY,
        "regions": "eu",
        "markets": "h2h,totals",
        "oddsFormat": "decimal",
        "commenceTimeFrom": start_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "commenceTimeTo": end_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    try:
        res = SESSION.get(url, params=params, timeout=15)
        if res.status_code != 200:
            return []
        kalan = res.headers.get("x-requests-remaining", "?")
        print(f"  [Oranlar Çekildi ({sport_key}) - Kalan Aylık Kredi: {kalan}]")
        return res.json()
    except Exception:
        return []


def calculate_analysis(home_metrics: dict | None, away_metrics: dict | None, odds: dict) -> dict | None:
    veri_kaynagi = None
    odds_h_xg, odds_a_xg = derive_xg_from_odds(odds or {})

    if home_metrics and away_metrics:
        lg_h = float(home_metrics.get("lg_home_avg") or 1.48)
        lg_a = float(away_metrics.get("lg_away_avg") or 1.18)

        # Carpimsal Hucum / Savunma Gucu Katsayisi (Maher / Dixon-Coles)
        h_att = max(0.35, min(2.60, float(home_metrics["goals_for"]) / max(lg_h, 0.6)))
        a_def = max(0.35, min(2.60, float(away_metrics["goals_against"]) / max(lg_h, 0.6)))
        stat_home_xg = h_att * a_def * lg_h

        a_att = max(0.35, min(2.60, float(away_metrics["goals_for"]) / max(lg_a, 0.5)))
        h_def = max(0.35, min(2.60, float(home_metrics["goals_against"]) / max(lg_a, 0.5)))
        stat_away_xg = a_att * h_def * lg_a

        # Piyasa orani mevcutsa %25 oraninda akilli capa (sakatlik/kadro bilgisini yansitir)
        if odds_h_xg is not None and odds_a_xg is not None:
            home_xg = round((0.75 * stat_home_xg) + (0.25 * odds_h_xg), 2)
            away_xg = round((0.75 * stat_away_xg) + (0.25 * odds_a_xg), 2)
            veri_kaynagi = "Hibrit Istatistik + Buro Capasi"
        else:
            home_xg = round(stat_home_xg, 2)
            away_xg = round(stat_away_xg, 2)
            veri_kaynagi = "Gercek Takim Istatistikleri"
    else:
        if odds_h_xg is None or odds_a_xg is None:
            return None
        home_xg, away_xg = odds_h_xg, odds_a_xg
        veri_kaynagi = "Gercek Buro Oranlari"

    home_xg = max(min(home_xg, 4.20), 0.25)
    away_xg = max(min(away_xg, 3.80), 0.20)

    home_probs = [poisson.pmf(i, home_xg) for i in range(9)]
    away_probs = [poisson.pmf(j, away_xg) for j in range(9)]
    score_matrix = _apply_dixon_coles(np.outer(home_probs, away_probs), home_xg, away_xg, rho=-0.11)

    if (
        home_metrics and away_metrics
        and home_metrics.get("ht_goals_for") is not None
        and away_metrics.get("ht_goals_against") is not None
        and away_metrics.get("ht_goals_for") is not None
        and home_metrics.get("ht_goals_against") is not None
    ):
        lg_ht_h = float(home_metrics.get("lg_ht_home_avg") or 0.65)
        lg_ht_a = float(away_metrics.get("lg_ht_away_avg") or 0.52)
        ht_h_att = max(0.30, min(2.60, float(home_metrics["ht_goals_for"]) / max(lg_ht_h, 0.30)))
        ht_a_def = max(0.30, min(2.60, float(away_metrics["ht_goals_against"]) / max(lg_ht_h, 0.30)))
        ht_a_att = max(0.30, min(2.60, float(away_metrics["ht_goals_for"]) / max(lg_ht_a, 0.25)))
        ht_h_def = max(0.30, min(2.60, float(home_metrics["ht_goals_against"]) / max(lg_ht_a, 0.25)))
        raw_ht_h = ht_h_att * ht_a_def * lg_ht_h
        raw_ht_a = ht_a_att * ht_h_def * lg_ht_a
        # %75 gercek IY istatistigi + %25 mac geneli oran capasi
        ht_home_xg = max(min(round((0.75 * raw_ht_h) + (0.25 * home_xg * 0.44), 2), 2.20), 0.10)
        ht_away_xg = max(min(round((0.75 * raw_ht_a) + (0.25 * away_xg * 0.44), 2), 2.00), 0.08)
    else:
        ht_home_xg = round(home_xg * 0.44, 2)
        ht_away_xg = round(away_xg * 0.44, 2)

    ht_matrix = _apply_dixon_coles(
        np.outer(
            [poisson.pmf(i, ht_home_xg) for i in range(6)],
            [poisson.pmf(j, ht_away_xg) for j in range(6)],
        ),
        ht_home_xg,
        ht_away_xg,
        rho=-0.11,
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

    iy_1 = float(np.sum(np.tril(ht_matrix, -1)) * 100)
    iy_x = float(np.sum(np.diag(ht_matrix)) * 100)
    iy_2 = float(np.sum(np.triu(ht_matrix, 1)) * 100)
    iy_0_5_ust = (1.0 - float(ht_matrix[0, 0])) * 100
    iy_1_5_ust = sum(
        float(ht_matrix[i, j]) * 100
        for i in range(6)
        for j in range(6)
        if i + j >= 2
    )
    iy_kg_var = sum(
        float(ht_matrix[i, j]) * 100
        for i in range(1, 6)
        for j in range(1, 6)
    )
    iy_0_5_ust_r = round(float(iy_0_5_ust), 1)
    iy_1_5_ust_r = round(float(iy_1_5_ust), 1)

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

    probs = {
        "MS1": _ms1_r,
        "MSX": _msx_r,
        "MS2": _ms2_r,
        "Over_1_5": round(float(over_1_5), 1),
        "Under_1_5": round(max(0.0, 100.0 - float(over_1_5)), 1),
        "Over_2_5": round(float(over_2_5), 1),
        "Under_2_5": round(max(0.0, 100.0 - float(over_2_5)), 1),
        "Over_3_5": round(float(over_3_5), 1),
        "Under_3_5": round(max(0.0, 100.0 - float(over_3_5)), 1),
        "KG_Var": round(float(kg_var), 1),
        "KG_Yok": round(max(0.0, 100.0 - float(kg_var)), 1),
        "IY_1": round(iy_1, 1),
        "IY_X": round(iy_x, 1),
        "IY_2": round(iy_2, 1),
        "IY_0_5_Ust": iy_0_5_ust_r,
        "IY_0_5_Alt": round(max(0.0, 100.0 - iy_0_5_ust_r), 1),
        "IY_1_5_Ust": iy_1_5_ust_r,
        "IY_1_5_Alt": round(max(0.0, 100.0 - iy_1_5_ust_r), 1),
        "IY_KG_Var": round(float(iy_kg_var), 1),
    }

    value_picks = []
    if veri_kaynagi is not None:
        for market in ["MS1", "MSX", "MS2", "Over_2_5"]:
            odd = (odds or {}).get(market)
            prob = probs.get(market, 0)
            if isinstance(odd, (int, float)) and not isinstance(odd, bool) and odd > 1.01 and prob > 0:
                edge = ((prob / 100) * odd) - 1
                if 0.05 <= edge <= 0.65:
                    value_picks.append({
                        "pazar": market,
                        "oran": odd,
                        "model_olasilik": prob,
                        "avantaj_yuzde": round(edge * 100, 1)
                    })

    expected_corners = None
    home_expected_corners = None
    away_expected_corners = None
    if home_metrics and away_metrics:
        if (
            home_metrics.get("corners_for") is not None and away_metrics.get("corners_against") is not None
            and away_metrics.get("corners_for") is not None and home_metrics.get("corners_against") is not None
        ):
            lg_ch = float(home_metrics.get("lg_ch_avg") or 5.25)
            lg_ca = float(away_metrics.get("lg_ca_avg") or 4.35)
            h_c_att = max(0.45, min(2.10, float(home_metrics["corners_for"]) / max(lg_ch, 2.5)))
            a_c_def = max(0.45, min(2.10, float(away_metrics["corners_against"]) / max(lg_ch, 2.5)))
            a_c_att = max(0.45, min(2.10, float(away_metrics["corners_for"]) / max(lg_ca, 2.0)))
            h_c_def = max(0.45, min(2.10, float(home_metrics["corners_against"]) / max(lg_ca, 2.0)))
            home_expected_corners = round(max(1.5, min(11.5, h_c_att * a_c_def * lg_ch)), 1)
            away_expected_corners = round(max(1.2, min(10.5, a_c_att * h_c_def * lg_ca)), 1)
            expected_corners = round(home_expected_corners + away_expected_corners, 1)
        elif home_metrics.get("corners_avg") is not None and away_metrics.get("corners_avg") is not None:
            expected_corners = round((home_metrics["corners_avg"] + away_metrics["corners_avg"]) / 2, 1)

    expected_cards = None
    home_expected_cards = None
    away_expected_cards = None
    if home_metrics and away_metrics:
        if (
            home_metrics.get("cards_for") is not None and away_metrics.get("cards_against") is not None
            and away_metrics.get("cards_for") is not None and home_metrics.get("cards_against") is not None
        ):
            lg_kh = float(home_metrics.get("lg_kh_avg") or 2.05)
            lg_ka = float(away_metrics.get("lg_ka_avg") or 2.25)
            h_k_att = max(0.40, min(2.30, float(home_metrics["cards_for"]) / max(lg_kh, 1.0)))
            a_k_def = max(0.40, min(2.30, float(away_metrics["cards_against"]) / max(lg_kh, 1.0)))
            a_k_att = max(0.40, min(2.30, float(away_metrics["cards_for"]) / max(lg_ka, 1.0)))
            h_k_def = max(0.40, min(2.30, float(home_metrics["cards_against"]) / max(lg_ka, 1.0)))
            home_expected_cards = round(max(0.5, min(5.5, h_k_att * a_k_def * lg_kh)), 1)
            away_expected_cards = round(max(0.5, min(6.0, a_k_att * h_k_def * lg_ka)), 1)
            expected_cards = round(home_expected_cards + away_expected_cards, 1)
        elif home_metrics.get("cards_avg") is not None and away_metrics.get("cards_avg") is not None:
            expected_cards = round((home_metrics["cards_avg"] + away_metrics["cards_avg"]) / 2, 1)

    # 870 Mac Walk-Forward Kalibre Tercih Motoru
    cal_candidates = []
    if probs["Over_1_5"] >= 74.0:
        cal_candidates.append({"market": "Over_1_5", "label": "1.5 Üst", "prob": probs["Over_1_5"], "score": probs["Over_1_5"] + 3.0})
    elif probs["Over_1_5"] >= 68.0:
        cal_candidates.append({"market": "Over_1_5", "label": "1.5 Üst", "prob": probs["Over_1_5"], "score": probs["Over_1_5"] + 1.0})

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
        system_pick = {"market": top_mkt, "label": cal_candidates[0]["label"], "prob": cal_candidates[0]["prob"], "odd": pick_odd}
        alt_pick = None
        for cand in cal_candidates[1:]:
            if cand["market"] != system_pick["market"]:
                alt_pick = {"market": cand["market"], "label": cand["label"], "prob": cand["prob"]}
                break

    return {
        "veri_kaynagi": veri_kaynagi,
        "home_xg": home_xg,
        "away_xg": away_xg,
        "ht_home_xg": round(ht_home_xg, 2),
        "ht_away_xg": round(ht_away_xg, 2),
        "expected_corners": expected_corners,
        "home_expected_corners": home_expected_corners,
        "away_expected_corners": away_expected_corners,
        "expected_cards": expected_cards,
        "home_expected_cards": home_expected_cards,
        "away_expected_cards": away_expected_cards,
        "iy_expected_corners": round(expected_corners * 0.46, 1) if expected_corners is not None else None,
        "probabilities": probs,
        "system_pick": system_pick,
        "alt_pick": alt_pick,
        "odds": odds or {"MS1": None, "MSX": None, "MS2": None, "Over_2_5": None},
        "value_picks": value_picks
    }


def build_dynamic_fallback_commentary(home: str, away: str, analysis: dict) -> str:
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
    if not ai_client:
        return build_dynamic_fallback_commentary(home, away, analysis)

    probs = analysis["probabilities"]
    match_title = f"{home} vs {away}"
    value_text = ", ".join(
        [f"{v['pazar']} (Oran: {v['oran']}, Avantaj: +%{v['avantaj_yuzde']})" for v in analysis["value_picks"]]
    ) or "Belirgin değer farkı yok"

    prompt = (
        f"Sen profesyonel bir futbol veri analistisin. {league_name} kapsamında oynanacak {match_title} maçı için "
        f"aşağıdaki istatistiklere dayanarak net, taktiksel ve gerekçeli bir Türkçe analiz yaz (maksimum 3-4 cümle).\n"
        f"- Ev Son 5 Maç Formu: {home_form} | Deplasman Son 5 Maç Formu: {away_form}\n"
        f"- Beklenen Gol (xG): Ev {analysis['home_xg']} - Dep {analysis['away_xg']} | Korner: ~{analysis['expected_corners']} | Kart: ~{analysis['expected_cards']}\n"
        f"- Olasılıklar: MS1 %{probs['MS1']} | X %{probs['MSX']} | MS2 %{probs['MS2']} | 2.5 Üst %{probs['Over_2_5']} | KG Var %{probs['KG_Var']} | İY 0.5 Üst %{probs['IY_0_5_Ust']}\n"
        f"- Oranlar: MS1: {analysis['odds']['MS1']} | X: {analysis['odds']['MSX']} | MS2: {analysis['odds']['MS2']} | 2.5 Üst: {analysis['odds']['Over_2_5']}\n"
        f"- Değerli Oranlar: {value_text}"
    )

    for model_name in ["gemini-2.5-flash", "gemini-2.5-flash-lite"]:
        if model_name in EXHAUSTED_MODELS:
            continue
        try:
            response = ai_client.models.generate_content(model=model_name, contents=prompt)
            if response and response.text:
                return response.text.strip()
        except Exception as e:
            if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e) or "404" in str(e):
                EXHAUSTED_MODELS.add(model_name)
            time.sleep(0.3)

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
    """gunluk_bulten.json icindeki baslamis maclarin biten skorlarini cekip gecmis_analizler.json arsivine ekler."""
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
            home_metrics = get_team_metrics(played_matches, home, is_home=True)
            away_metrics = get_team_metrics(played_matches, away, is_home=False)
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
