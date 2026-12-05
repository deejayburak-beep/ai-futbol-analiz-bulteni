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
                    "corners": rec.get("corners"),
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
                        if score and len(score) == 2:
                            h_name, a_name = m["team1"], m["team2"]
                            em = espn_pair_map.get((_norm_name(h_name), _norm_name(a_name)))
                            rec = {
                                "home": h_name,
                                "away": a_name,
                                "hg": int(score[0]),
                                "ag": int(score[1]),
                            }
                            if em:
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


def get_team_metrics(played_matches: list, team_name: str, is_home: bool) -> dict | None:
    if not played_matches:
        return None

    norm_map = {}
    for m in played_matches:
        for raw_t in (m.get("home", ""), m.get("away", "")):
            nt = _norm_name(raw_t)
            if nt:
                norm_map[nt] = raw_t

    all_norm = list(norm_map.keys())
    mapped = TEAM_NAME_MAP.get(team_name, team_name)
    target_norm = _norm_name(mapped)

    matched_norm = target_norm if target_norm in norm_map else None
    if not matched_norm:
        close = difflib.get_close_matches(target_norm, all_norm, n=1, cutoff=0.62)
        if close:
            matched_norm = close[0]
    if not matched_norm:
        tokens = [t for t in target_norm.split() if len(t) > 3]
        for cand in all_norm:
            if any(tok in cand.split() for tok in tokens):
                matched_norm = cand
                break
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
    if len(side_games) < 2:
        side_games = team_games

    ht_gf_list, ht_ga_list = [], []
    corners_list, cards_list = [], []

    for g in side_games:
        is_h = _norm_name(g.get("home", "")) == matched_norm
        iy = str(g.get("iy_skor") or "")
        if "-" in iy:
            try:
                ih, ia = [int(x.strip()) for x in iy.split("-", 1)]
                ht_gf_list.append(ih if is_h else ia)
                ht_ga_list.append(ia if is_h else ih)
            except Exception:
                pass
        if isinstance(g.get("corners"), (int, float)):
            corners_list.append(float(g["corners"]))
        if isinstance(g.get("cards"), (int, float)):
            cards_list.append(float(g["cards"]))

    if is_home:
        gf = sum(g["hg"] for g in side_games) / len(side_games)
        ga = sum(g["ag"] for g in side_games) / len(side_games)
    else:
        gf = sum(g["ag"] for g in side_games) / len(side_games)
        ga = sum(g["hg"] for g in side_games) / len(side_games)

    return {
        "goals_for": round(gf, 2),
        "goals_against": round(ga, 2),
        "ht_goals_for": round(sum(ht_gf_list) / len(ht_gf_list), 2) if ht_gf_list else None,
        "ht_goals_against": round(sum(ht_ga_list) / len(ht_ga_list), 2) if ht_ga_list else None,
        "corners_avg": round(sum(corners_list) / len(corners_list), 1) if corners_list else None,
        "cards_avg": round(sum(cards_list) / len(cards_list), 1) if cards_list else None,
        "sample_size": len(side_games),
        "form": "-".join(form_list),
        "has_real_data": True
    }


def extract_best_odds(bookmakers: list, home: str, away: str) -> dict:
    odds = {"MS1": None, "MSX": None, "MS2": None, "Over_2_5": None}
    nh, na = _norm_name(home), _norm_name(away)
    for bm in bookmakers or []:
        for market in bm.get("markets", []):
            if market["key"] == "h2h" and (odds["MS1"] is None or odds["MSX"] is None or odds["MS2"] is None):
                for o in market.get("outcomes", []):
                    oname = _norm_name(o.get("name", ""))
                    if (o["name"] == home or oname == nh) and odds["MS1"] is None:
                        odds["MS1"] = o["price"]
                    elif (o["name"] == away or oname == na) and odds["MS2"] is None:
                        odds["MS2"] = o["price"]
                    elif o["name"] == "Draw" and odds["MSX"] is None:
                        odds["MSX"] = o["price"]
            elif market["key"] == "totals" and odds["Over_2_5"] is None:
                for o in market.get("outcomes", []):
                    if o["name"] == "Over" and float(o.get("point", 0)) == 2.5:
                        odds["Over_2_5"] = o["price"]
        if all(v is not None for v in odds.values()):
            break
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
    if home_metrics and away_metrics:
        home_xg = round((home_metrics["goals_for"] + away_metrics["goals_against"]) / 2, 2)
        away_xg = round((away_metrics["goals_for"] + home_metrics["goals_against"]) / 2, 2)
        veri_kaynagi = "Gercek Takim Istatistikleri"
    else:
        home_xg, away_xg = derive_xg_from_odds(odds or {})
        if home_xg is None or away_xg is None:
            return None
        veri_kaynagi = "Gercek Buro Oranlari"

    home_xg = max(home_xg, 0.25)
    away_xg = max(away_xg, 0.20)

    home_probs = [poisson.pmf(i, home_xg) for i in range(7)]
    away_probs = [poisson.pmf(j, away_xg) for j in range(7)]
    score_matrix = np.outer(home_probs, away_probs)

    if (
        home_metrics and away_metrics
        and home_metrics.get("ht_goals_for") is not None
        and away_metrics.get("ht_goals_against") is not None
        and away_metrics.get("ht_goals_for") is not None
        and home_metrics.get("ht_goals_against") is not None
    ):
        ht_home_xg = max(round((home_metrics["ht_goals_for"] + away_metrics["ht_goals_against"]) / 2, 2), 0.10)
        ht_away_xg = max(round((away_metrics["ht_goals_for"] + home_metrics["ht_goals_against"]) / 2, 2), 0.10)
    else:
        ht_home_xg = home_xg * 0.43
        ht_away_xg = away_xg * 0.43

    ht_matrix = np.outer(
        [poisson.pmf(i, ht_home_xg) for i in range(5)],
        [poisson.pmf(j, ht_away_xg) for j in range(5)],
    )

    over_1_5 = 0.0
    over_2_5 = 0.0
    kg_var = 0.0
    for i in range(7):
        for j in range(7):
            if i + j > 1.5:
                over_1_5 += score_matrix[i, j] * 100
            if i + j > 2.5:
                over_2_5 += score_matrix[i, j] * 100
            if i > 0 and j > 0:
                kg_var += score_matrix[i, j] * 100

    iy_1 = float(np.sum(np.tril(ht_matrix, -1)) * 100)
    iy_x = float(np.sum(np.diag(ht_matrix)) * 100)
    iy_2 = float(np.sum(np.triu(ht_matrix, 1)) * 100)
    iy_0_5_ust = (1.0 - float(ht_matrix[0, 0])) * 100
    iy_1_5_ust = sum(
        float(ht_matrix[i, j]) * 100
        for i in range(5)
        for j in range(5)
        if i + j >= 2
    )
    iy_kg_var = sum(
        float(ht_matrix[i, j]) * 100
        for i in range(1, 5)
        for j in range(1, 5)
    )
    iy_0_5_ust_r = round(float(iy_0_5_ust), 1)
    iy_1_5_ust_r = round(float(iy_1_5_ust), 1)

    probs = {
        "MS1": round(float(np.sum(np.tril(score_matrix, -1)) * 100), 1),
        "MSX": round(float(np.sum(np.diag(score_matrix)) * 100), 1),
        "MS2": round(float(np.sum(np.triu(score_matrix, 1)) * 100), 1),
        "Over_1_5": round(float(over_1_5), 1),
        "Over_2_5": round(float(over_2_5), 1),
        "Under_2_5": round(max(0.0, 100.0 - float(over_2_5)), 1),
        "KG_Var": round(float(kg_var), 1),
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
    for market in ["MS1", "MSX", "MS2", "Over_2_5"]:
        odd = (odds or {}).get(market)
        prob = probs.get(market, 0)
        if odd and prob > 0:
            edge = ((prob / 100) * odd) - 1
            if 0.05 <= edge <= 0.65:
                value_picks.append({
                    "pazar": market,
                    "oran": odd,
                    "model_olasilik": prob,
                    "avantaj_yuzde": round(edge * 100, 1)
                })

    expected_corners = None
    if home_metrics and away_metrics and home_metrics.get("corners_avg") is not None and away_metrics.get("corners_avg") is not None:
        expected_corners = round((home_metrics["corners_avg"] + away_metrics["corners_avg"]) / 2, 1)

    expected_cards = None
    if home_metrics and away_metrics and home_metrics.get("cards_avg") is not None and away_metrics.get("cards_avg") is not None:
        expected_cards = round((home_metrics["cards_avg"] + away_metrics["cards_avg"]) / 2, 1)

    return {
        "veri_kaynagi": veri_kaynagi,
        "home_xg": home_xg,
        "away_xg": away_xg,
        "ht_home_xg": round(ht_home_xg, 2),
        "ht_away_xg": round(ht_away_xg, 2),
        "expected_corners": expected_corners,
        "expected_cards": expected_cards,
        "iy_expected_corners": round(expected_corners * 0.46, 1) if expected_corners is not None else None,
        "probabilities": probs,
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


def run_rolling_pipeline(total_hours: int = 72):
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
