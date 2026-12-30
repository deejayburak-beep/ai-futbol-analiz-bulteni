from datetime import datetime, timedelta
import json
import math
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

INPUT_JSON = Path("gunluk_bulten.json")
OUTPUT_JSON = Path("gunluk_bulten.json")
TALIMAT_DOSYASI = Path("ai_talimat.txt")
ENV_DOSYASI = Path(".env")

BATCH_SIZE = 4

RUSSIAN_CLUB_KEYWORDS = (
    "moscow", "moskva", "orenburg", "gazovik", "rodina", "zenit", "spartak",
    "cska", "krasnodar", "lokomotiv", "rostov", "rubin", "kazan", "akhmat",
    "grozny", "fakel", "voronezh", "ural", "yekaterinburg", "baltika",
    "kaliningrad", "sochi", "khimki", "krylia", "samara", "pari nn",
    "nizhny novgorod", "dynamo makhachkala", "akron", "tolyatti", "torpedo",
    "arsenal tula", "alania", "vladikavkaz", "yenisey", "krasnoyarsk",
    "neftekhimik", "shinnik", "yaroslavl", "ska-khabarovsk", "khabarovsk",
    "kamaz", "tyumen", "chernomorets", "novorossiysk", "sokol", "saratov",
    "rotor", "volgograd", "ufa", "chayka",
)


def fix_league_name(match: dict) -> str:
    ev = str(match.get("ev_sahibi", "")).lower()
    dep = str(match.get("deplasman", "")).lower()
    current_lig = str(match.get("lig", "")).strip()
    non_russian = ("cska sofia", "cska 1948", "dynamo kyiv", "dynamo zagreb", "dynamo dresden", "dynamo bucharest", "spartak trnava", "spartak subotica", "lokomotiv plovdiv", "lokomotiv sofia", "lokomotiva")
    combined_teams = f"{ev} {dep}"
    if current_lig and current_lig not in ("Genel Lig", "Rusya Ligi", "Soccer", "Football"):
        return current_lig
    if not any(nr in combined_teams for nr in non_russian) and any(kw in ev or kw in dep for kw in RUSSIAN_CLUB_KEYWORDS):
        return "Rusya Ligi"
    return current_lig or "Genel Lig"


def load_env_file() -> None:
    if not ENV_DOSYASI.exists():
        return
    for line in ENV_DOSYASI.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def load_custom_instructions() -> str:
    if TALIMAT_DOSYASI.exists():
        return TALIMAT_DOSYASI.read_text(encoding="utf-8").strip()
    return (
        "Sen kıdemli bir futbol veri analisti ve istatistiksel maç modelleme uzmanısın. "
        "Kartta zaten görünen yüzdeleri tek tek sıralamak yerine, verileri sentezleyerek maçın oyun senaryosunu "
        "(tempolu/açık oyun, tek taraflı baskı veya kontrollü/sert mücadele) 3-4 cümlelik akıcı tek paragrafta yorumla."
    )

def poisson_pmf(k: int, lam: float) -> float:
    return (math.pow(lam, k) * math.exp(-lam)) / math.factorial(k)


def poisson_over(threshold: float, lam: float) -> float:
    max_k = math.floor(threshold)
    cum = sum(poisson_pmf(k, lam) for k in range(max_k + 1))
    prob = (1.0 - cum) * 100.0
    return round(min(max(prob, 1.0), 99.0), 1)


def clamp_pct(val: float) -> float:
    return round(min(max(val, 0.1), 99.9), 1)


def _normalize_triplet(p1: float, px: float, p2: float) -> tuple[float, float, float]:
    r1, rx, r2 = round(p1, 1), round(px, 1), round(p2, 1)
    diff = round(100.0 - (r1 + rx + r2), 1)
    if diff != 0.0:
        if r1 >= rx and r1 >= r2:
            r1 = round(r1 + diff, 1)
        elif r2 >= r1 and r2 >= rx:
            r2 = round(r2 + diff, 1)
        else:
            rx = round(rx + diff, 1)
    return r1, rx, r2



_TEAM_PROFILE_CACHE = None

def _norm_team_key(name: str) -> str:
    s = str(name or "").strip().lower()
    for a, b in [("ı", "i"), ("ğ", "g"), ("ü", "u"), ("ş", "s"), ("ö", "o"), ("ç", "c"), ("İ", "i")]:
        s = s.replace(a, b)
    return "".join(ch for ch in s if ch.isalnum())

def _load_team_rhythm_and_style() -> dict:
    global _TEAM_PROFILE_CACHE
    if _TEAM_PROFILE_CACHE is not None:
        return _TEAM_PROFILE_CACHE

    profiles = {}
    ts_p = Path("takim_istatistikleri.json")
    if ts_p.exists():
        try:
            raw = json.loads(ts_p.read_text(encoding="utf-8", errors="replace"))
            for t in (raw.get("takimlar") or []):
                k = _norm_team_key(t.get("takim") or t.get("kisa_ad"))
                if not k:
                    continue
                raw_poss = t.get("ort_topla_oynama")
                raw_shots = t.get("ort_sut")
                raw_cor_val = t.get("ort_korner")
                raw_card_val = t.get("ort_kart")
                raw_xg = t.get("ort_xg") if t.get("ort_xg") is not None else t.get("mac_basi_gol")
                raw_xga = t.get("ort_xga") if t.get("ort_xga") is not None else t.get("mac_basi_yenilen")

                poss = float(raw_poss) if isinstance(raw_poss, (int, float)) and not isinstance(raw_poss, bool) and raw_poss > 0 else None
                shots = float(raw_shots) if isinstance(raw_shots, (int, float)) and not isinstance(raw_shots, bool) and raw_shots >= 0 else None
                cor = float(raw_cor_val) if isinstance(raw_cor_val, (int, float)) and not isinstance(raw_cor_val, bool) and raw_cor_val >= 0 else None
                xg = float(raw_xg) if isinstance(raw_xg, (int, float)) and not isinstance(raw_xg, bool) and raw_xg >= 0 else None
                xga = float(raw_xga) if isinstance(raw_xga, (int, float)) and not isinstance(raw_xga, bool) and raw_xga >= 0 else None

                if poss is not None and shots is not None and poss >= 55.5 and shots >= 13.0:
                    style = "Baskılı & Topa Hakim"
                elif poss is not None and poss >= 54.0:
                    style = "Pas & Topa Hakim"
                elif (shots is not None and shots >= 12.5) or (xg is not None and xg >= 1.55):
                    style = "Hızlı & Direkt Hücum"
                elif xga is not None and shots is not None and xga <= 1.05 and shots <= 11.0:
                    style = "Kapalı & Kontrollü"
                else:
                    style = "Dengeli Oyun"

                real_cor = round(float(raw_cor_val), 2) if isinstance(raw_cor_val, (int, float)) and not isinstance(raw_cor_val, bool) and raw_cor_val > 0 else None
                real_card = round(float(raw_card_val), 2) if isinstance(raw_card_val, (int, float)) and not isinstance(raw_card_val, bool) and raw_card_val > 0 else None
                played_o = int(t.get("O") or 0)

                profiles[k] = {
                    "style": style,
                    "poss": round(poss, 1) if poss is not None else None,
                    "shots": round(shots, 1) if shots is not None else None,
                    "cor": round(cor, 1) if cor is not None else None,
                    "xg": round(xg, 2) if xg is not None else None,
                    "xga": round(xga, 2) if xga is not None else None,
                    "real_cor": real_cor,
                    "real_card": real_card,
                    "cs_pct": t.get("yuzde_gol_yememe") if played_o > 0 else None,
                    "fts_pct": t.get("yuzde_gol_atamama") if played_o > 0 else None,
                    "kg_25_pct": t.get("yuzde_kg_25_ust") if played_o > 0 else None,
                    "iy_gol_payi": t.get("iy_gol_payi") if played_o > 0 else None,
                    "ic_saha": t.get("ic_saha") if isinstance(t.get("ic_saha"), dict) else {},
                    "deplasman": t.get("deplasman") if isinstance(t.get("deplasman"), dict) else {},
                    "son5_ozet": t.get("son5_ozet") if isinstance(t.get("son5_ozet"), dict) else {},
                    "iy_goals": 0,
                    "ms_goals": 0,
                }
        except Exception:
            pass

    espn_p = Path("espn_gecmis_istatistikler.json")
    if espn_p.exists():
        try:
            raw_e = json.loads(espn_p.read_text(encoding="utf-8", errors="replace"))
            maclar = (raw_e.get("maclar") or {}).values() if isinstance(raw_e, dict) else []
            for m in maclar:
                iy_raw = str(m.get("iy_skor") or "").strip()
                if "-" not in iy_raw:
                    continue
                parts = iy_raw.split("-")
                try:
                    iy_h, iy_a = int(parts[0].strip()), int(parts[1].strip())
                    ms_h, ms_a = int(m.get("hg") or 0), int(m.get("ag") or 0)
                except Exception:
                    continue
                if ms_h < iy_h or ms_a < iy_a:
                    continue
                tot_iy = iy_h + iy_a
                tot_ms = ms_h + ms_a
                for side_name in (m.get("home"), m.get("away")):
                    k = _norm_team_key(side_name)
                    if not k:
                        continue
                    ent = profiles.setdefault(k, {"style": "Dengeli Oyun", "poss": None, "shots": None, "cor": None, "xg": None, "xga": None, "iy_goals": 0, "ms_goals": 0})
                    ent["iy_goals"] += tot_iy
                    ent["ms_goals"] += tot_ms
        except Exception:
            pass

    _TEAM_PROFILE_CACHE = profiles
    return profiles

def build_match_rhythm_and_style(ev_name: str, dep_name: str) -> dict:
    profs = _load_team_rhythm_and_style()
    hp = profs.get(_norm_team_key(ev_name)) or {}
    ap = profs.get(_norm_team_key(dep_name)) or {}

    h_style = hp.get("style") or "Dengeli Oyun"
    a_style = ap.get("style") or "Dengeli Oyun"

    h_ms = int(hp.get("ms_goals") or 0)
    a_ms = int(ap.get("ms_goals") or 0)
    tot_ms = h_ms + a_ms
    if tot_ms >= 6:
        tot_iy = int(hp.get("iy_goals") or 0) + int(ap.get("iy_goals") or 0)
        iy_pct = round(max(15.0, min(80.0, (tot_iy / tot_ms) * 100.0)), 1)
        iy2_pct = round(100.0 - iy_pct, 1)
    else:
        iy_pct = None
        iy2_pct = None

    open_styles = {"Baskılı & Topa Hakim", "Hızlı & Direkt Hücum"}
    if h_style in open_styles and a_style in open_styles:
        clash_note = "İki takım da hücumu seviyor → Pozisyonu bol, tempolu maç"
    elif "Kapalı & Kontrollü" in (h_style, a_style) and not (h_style in open_styles or a_style in open_styles):
        clash_note = "İki takım da temkinli → Sabırlı ve kontrollü oyun"
    elif "Baskılı & Topa Hakim" in (h_style, a_style) and "Hızlı & Direkt Hücum" in (h_style, a_style):
        clash_note = "Topa hakimiyet vs Hızlı kontra → Karşılıklı fırsatlar"
    else:
        clash_note = "Dengeli oyun tarzları → Orta saha mücadelesi öne çıkıyor"

    h_ic = hp.get("ic_saha") or {}
    a_dep = ap.get("deplasman") or {}
    if hp.get("iy_gol_payi") is not None and ap.get("iy_gol_payi") is not None:
        iy_pct = round((float(hp["iy_gol_payi"]) + float(ap["iy_gol_payi"])) / 2.0, 1)
        iy2_pct = round(100.0 - iy_pct, 1)

    if iy2_pct is not None and iy2_pct >= 62.0:
        rhythm_note = "Gollerin çoğu 2. yarıda geliyor (Geç açılan maç)"
    elif iy_pct is not None and iy_pct >= 52.0:
        rhythm_note = "Maça hızlı başlayan takımlar (1. yarı hareketli)"
    elif iy_pct is not None:
        rhythm_note = "Goller iki yarıya dengeli dağılıyor"
    else:
        rhythm_note = "Yeterli ilk yarı gol verisi bulunmuyor"

    return {
        "ev_tarz": h_style,
        "dep_tarz": a_style,
        "iy_gol_yuzde": iy_pct,
        "iy2_gol_yuzde": iy2_pct,
        "ritim_ozet": rhythm_note,
        "tarz_uyum": clash_note,
        "ev_cs": hp.get("cs_pct"),
        "dep_cs": ap.get("cs_pct"),
        "ev_fts": hp.get("fts_pct"),
        "dep_fts": ap.get("fts_pct"),
        "ev_kg25": hp.get("kg_25_pct"),
        "dep_kg25": ap.get("kg_25_pct"),
        "ev_ic_gol": (
            f"{h_ic.get('ag_ort')}/{h_ic.get('yg_ort')}"
            if int(h_ic.get("O") or 0) > 0 and h_ic.get("ag_ort") is not None and h_ic.get("yg_ort") is not None
            else None
        ),
        "dep_dis_gol": (
            f"{a_dep.get('ag_ort')}/{a_dep.get('yg_ort')}"
            if int(a_dep.get("O") or 0) > 0 and a_dep.get("ag_ort") is not None and a_dep.get("yg_ort") is not None
            else None
        ),
        "sezon_korner": (
            round(hp["real_cor"] + ap["real_cor"], 1)
            if hp.get("real_cor") is not None and ap.get("real_cor") is not None
            else None
        ),
        "sezon_kart": (
            round(hp["real_card"] + ap["real_card"], 1)
            if hp.get("real_card") is not None and ap.get("real_card") is not None
            else None
        ),
        "ev_son5": (hp.get("son5_ozet") or {}).get("puan"),
        "dep_son5": (ap.get("son5_ozet") or {}).get("puan"),
    }

def compute_all_statistics(match: dict) -> dict:
    analiz = match.get("analiz") or {}
    raw_h_xg = analiz.get("home_xg")
    raw_a_xg = analiz.get("away_xg")
    raw_corners = analiz.get("expected_corners")
    raw_cards = analiz.get("expected_cards")

    has_xg = isinstance(raw_h_xg, (int, float)) and not isinstance(raw_h_xg, bool) and isinstance(raw_a_xg, (int, float)) and not isinstance(raw_a_xg, bool) and raw_h_xg > 0 and raw_a_xg > 0
    if has_xg:
        h_xg = float(raw_h_xg)
        a_xg = float(raw_a_xg)
        ms1 = ms0 = ms2 = 0.0
        o05 = o15 = o25 = o35 = o45 = o55 = kg_var = 0.0

        mat = [[poisson_pmf(h, h_xg) * poisson_pmf(aw, a_xg) for aw in range(9)] for h in range(9)]
        rho_c = 0.0
        mat[0][0] *= max(0.05, 1.0 - (h_xg * a_xg * rho_c))
        mat[1][0] *= max(0.05, 1.0 + (a_xg * rho_c))
        mat[0][1] *= max(0.05, 1.0 + (h_xg * rho_c))
        mat[1][1] *= max(0.05, 1.0 - rho_c)
        mat_sum = sum(sum(row) for row in mat) or 1.0

        for h in range(9):
            for aw in range(9):
                prob = (mat[h][aw] / mat_sum) * 100.0
                total_goals = h + aw
                if h > aw:
                    ms1 += prob
                elif h == aw:
                    ms0 += prob
                else:
                    ms2 += prob
                if total_goals >= 1:
                    o05 += prob
                if total_goals >= 2:
                    o15 += prob
                if total_goals >= 3:
                    o25 += prob
                if total_goals >= 4:
                    o35 += prob
                if total_goals >= 5:
                    o45 += prob
                if total_goals >= 6:
                    o55 += prob
                if h > 0 and aw > 0:
                    kg_var += prob

        ms1_p, ms0_p, ms2_p = _normalize_triplet(ms1, ms0, ms2)
        cs10_p = round(ms1_p + ms0_p, 1)
        cs12_p = round(ms1_p + ms2_p, 1)
        cs02_p = round(ms0_p + ms2_p, 1)

        o05_p = clamp_pct(o05)
        u05_p = round(100.0 - o05_p, 1)
        o15_p = clamp_pct(o15)
        u15_p = round(100.0 - o15_p, 1)
        o25_p = clamp_pct(o25)
        u25_p = round(100.0 - o25_p, 1)
        o35_p = clamp_pct(o35)
        u35_p = round(100.0 - o35_p, 1)
        o45_p = clamp_pct(o45)
        u45_p = round(100.0 - o45_p, 1)
        o55_p = clamp_pct(o55)
        u55_p = round(100.0 - o55_p, 1)

        kg_var_p = clamp_pct(kg_var)
        kg_yok_p = round(100.0 - kg_var_p, 1)
        toplam_xg_val = round(h_xg + a_xg, 2)
    else:
        ms1_p = ms0_p = ms2_p = cs10_p = cs12_p = cs02_p = None
        o05_p = u05_p = o15_p = u15_p = o25_p = u25_p = o35_p = u35_p = o45_p = u45_p = o55_p = u55_p = None
        kg_var_p = kg_yok_p = None
        toplam_xg_val = None

    raw_ht_h = analiz.get("ht_home_xg")
    raw_ht_a = analiz.get("ht_away_xg")
    if isinstance(raw_ht_h, (int, float)) and not isinstance(raw_ht_h, bool) and isinstance(raw_ht_a, (int, float)) and not isinstance(raw_ht_a, bool) and raw_ht_h > 0 and raw_ht_a > 0:
        ht_h = float(raw_ht_h)
        ht_a = float(raw_ht_a)
        iy1 = iy0 = iy2 = iy05_ust = iy15_ust = iy_kg = 0.0
        rho_c = 0.0

        ht_mat = [[poisson_pmf(h, ht_h) * poisson_pmf(aw, ht_a) for aw in range(6)] for h in range(6)]
        ht_mat[0][0] *= max(0.05, 1.0 - (ht_h * ht_a * rho_c))
        ht_mat[1][0] *= max(0.05, 1.0 + (ht_a * rho_c))
        ht_mat[0][1] *= max(0.05, 1.0 + (ht_h * rho_c))
        ht_mat[1][1] *= max(0.05, 1.0 - rho_c)
        ht_sum = sum(sum(r) for r in ht_mat) or 1.0

        for h in range(6):
            for aw in range(6):
                prob = (ht_mat[h][aw] / ht_sum) * 100.0
                if h > aw:
                    iy1 += prob
                elif h == aw:
                    iy0 += prob
                else:
                    iy2 += prob
                if h + aw >= 1:
                    iy05_ust += prob
                if h + aw >= 2:
                    iy15_ust += prob
                if h > 0 and aw > 0:
                    iy_kg += prob

        iy1_p, iy0_p, iy2_p = _normalize_triplet(iy1, iy0, iy2)
        iy05_ust_p = clamp_pct(iy05_ust)
        iy05_alt_p = round(100.0 - iy05_ust_p, 1)
        iy15_ust_p = clamp_pct(iy15_ust)
        iy_kg_p = clamp_pct(iy_kg)
    else:
        iy1_p = iy0_p = iy2_p = None
        iy05_ust_p = iy05_alt_p = iy15_ust_p = iy_kg_p = None

    if raw_corners is not None:
        exp_corners = float(raw_corners)
        c85_ust = poisson_over(8.5, exp_corners)
        c95_ust = poisson_over(9.5, exp_corners)
        c105_ust = poisson_over(10.5, exp_corners)
    else:
        exp_corners = None
        c85_ust = c95_ust = c105_ust = None

    if raw_cards is not None:
        exp_cards = float(raw_cards)
        k35_ust = poisson_over(3.5, exp_cards)
        k45_ust = poisson_over(4.5, exp_cards)
    else:
        exp_cards = None
        k35_ust = k45_ust = None

    ev = match.get("ev_sahibi", "Ev Sahibi")
    dep = match.get("deplasman", "Deplasman")
    candidates = [
        {"label": f"MS 1 ({ev})", "prob": ms1_p},
        {"label": f"MS 2 ({dep})", "prob": ms2_p},
        {"label": "Çifte Şans 1-0", "prob": cs10_p},
        {"label": "Çifte Şans 0-2", "prob": cs02_p},
        {"label": "1.5 Gol Üst", "prob": o15_p},
        {"label": "2.5 Gol Üst", "prob": o25_p},
        {"label": "2.5 Gol Alt", "prob": u25_p},
        {"label": "KG Var", "prob": kg_var_p},
        {"label": "İY 0.5 Gol Üst", "prob": iy05_ust_p},
    ]
    if c85_ust is not None:
        candidates.append({"label": "8.5 Korner Üst", "prob": c85_ust})

    valid_candidates = [c for c in candidates if isinstance(c.get("prob"), (int, float))]
    balanced = [c for c in valid_candidates if 56.0 <= c["prob"] <= 84.0]
    pick_pool = balanced or valid_candidates
    smart_pick = sorted(pick_pool, key=lambda x: x["prob"], reverse=True)[0] if pick_pool else {"label": "Veri Yetersiz", "prob": None}

    return {
        "toplam_xg": toplam_xg_val,
        "ms": {
            "ms1": ms1_p, "ms0": ms0_p, "ms2": ms2_p,
            "cs10": cs10_p, "cs12": cs12_p, "cs02": cs02_p,
        },
        "gol_alt_ust": {
            "o05": o05_p, "u05": u05_p,
            "o15": o15_p, "u15": u15_p,
            "o25": o25_p, "u25": u25_p,
            "o35": o35_p, "u35": u35_p,
            "o45": o45_p, "u45": u45_p,
            "o55": o55_p, "u55": u55_p,
            "o6plus": o55_p,
        },
        "kg": {"kg_var": kg_var_p, "kg_yok": kg_yok_p},
        "ilk_yari": {
            "iy1": iy1_p, "iy0": iy0_p, "iy2": iy2_p,
            "iy05_ust": iy05_ust_p, "iy05_alt": iy05_alt_p,
            "iy15_ust": iy15_ust_p, "iy_kg": iy_kg_p,
        },
        "korner": {"beklenen_ort": exp_corners, "c85_ust": c85_ust, "c95_ust": c95_ust, "c105_ust": c105_ust},
        "kart": {"beklenen_ort": exp_cards, "k35_ust": k35_ust, "k45_ust": k45_ust},
        "gol_ritmi_ve_tarz": build_match_rhythm_and_style(ev, dep),
        "sistem_tercihi": smart_pick,
    }


def fallback_commentary(match: dict, stats: dict | None = None) -> str | None:
    """Bahis onerisiz, beklenti dilli, korner/kart uyumlu ve 2 cumlelik standart yedek yorum uretir."""
    import re

    m = match if isinstance(match, dict) else {}
    st = stats if isinstance(stats, dict) else {}
    ev = str(m.get("ev_sahibi") or "Ev Sahibi").strip()
    dep = str(m.get("deplasman") or "Deplasman").strip()
    analiz = m.get("analiz") if isinstance(m.get("analiz"), dict) else {}
    probs = analiz.get("probabilities") if isinstance(analiz.get("probabilities"), dict) else {}

    def _is_num(val):
        return isinstance(val, (int, float)) and not isinstance(val, bool)

    def _to_pct(val):
        if not _is_num(val):
            return None
        fv = float(val)
        return round(fv * 100.0, 1) if 0.0 <= fv <= 1.0 else round(fv, 1)

    h_xg = analiz.get("home_xg") if _is_num(analiz.get("home_xg")) else (st.get("home_xg") if _is_num(st.get("home_xg")) else None)
    a_xg = analiz.get("away_xg") if _is_num(analiz.get("away_xg")) else (st.get("away_xg") if _is_num(st.get("away_xg")) else None)
    tot_xg = analiz.get("total_xg") if _is_num(analiz.get("total_xg")) else (
        round(float(h_xg) + float(a_xg), 2) if (_is_num(h_xg) and _is_num(a_xg)) else None
    )

    ms1 = _to_pct(probs.get("MS1") if probs.get("MS1") is not None else (probs.get("ms1") if probs.get("ms1") is not None else analiz.get("ms1_prob")))
    msx = _to_pct(probs.get("MSX") if probs.get("MSX") is not None else (probs.get("msx") if probs.get("msx") is not None else analiz.get("msx_prob")))
    ms2 = _to_pct(probs.get("MS2") if probs.get("MS2") is not None else (probs.get("ms2") if probs.get("ms2") is not None else analiz.get("ms2_prob")))

    o25 = _to_pct(probs.get("Over_2_5") if probs.get("Over_2_5") is not None else (probs.get("over_2_5") if probs.get("over_2_5") is not None else analiz.get("over_2_5_prob")))
    btts = _to_pct(probs.get("KG_Var") if probs.get("KG_Var") is not None else (probs.get("btts_yes") if probs.get("btts_yes") is not None else analiz.get("btts_prob")))

    corners = analiz.get("expected_corners") if _is_num(analiz.get("expected_corners")) else None
    cards = analiz.get("expected_cards") if _is_num(analiz.get("expected_cards")) else None
    iy_corners = analiz.get("iy_expected_corners") if _is_num(analiz.get("iy_expected_corners")) else None

    s1_bits = []
    if _is_num(h_xg) and _is_num(a_xg):
        s1_bits.append(f"{ev} icin {float(h_xg):.2f} ve {dep} icin {float(a_xg):.2f} xG beklentisi bulunuyor")
    elif _is_num(h_xg):
        s1_bits.append(f"{ev} icin {float(h_xg):.2f} xG beklentisi bulunuyor")
    elif _is_num(a_xg):
        s1_bits.append(f"{dep} icin {float(a_xg):.2f} xG beklentisi bulunuyor")

    if ms1 is not None and msx is not None and ms2 is not None:
        s1_bits.append(f"MS1 %{ms1}, MSX %{msx} ve MS2 %{ms2} olasiligi one cikiyor")
    else:
        s1_bits.append("mac sonucu olasilik verisi bulunmuyor")

    s1 = ", ".join(s1_bits)
    s1 = (s1[0].upper() + s1[1:] if s1 else "") + "."

    s2_bits = []
    if _is_num(tot_xg):
        s2_bits.append(f"toplam {float(tot_xg):.2f} xG beklentisi")
    if o25 is not None:
        s2_bits.append(f"2.5 Ust %{o25} olasiligi")
    if btts is not None:
        s2_bits.append(f"KG Var %{btts} olasiligi")
    if corners is not None:
        s2_bits.append(f"{float(corners):.1f} korner beklentisi")
    if cards is not None:
        s2_bits.append(f"{float(cards):.1f} kart beklentisi")
    if iy_corners is not None:
        s2_bits.append(f"IY {float(iy_corners):.1f} korner beklentisi")

    if s2_bits:
        if len(s2_bits) == 1:
            joined = s2_bits[0]
        else:
            joined = ", ".join(s2_bits[:-1]) + " ve " + s2_bits[-1]
        if not joined.lower().startswith("toplam"):
            joined = "toplam gol bareminde " + joined
        s2 = joined[0].upper() + joined[1:] + "."
    else:
        s2 = "Gol baremi, korner ve kart verileri bulunmuyor."

    text = re.sub(r"\s+", " ", f"{s1} {s2}").strip()
    if hasattr(globals(), "_validate_commentary_guardrail"):
        ok, _ = globals()["_validate_commentary_guardrail"](text)
        if not ok:
            return f"{ev} ve {dep} karsilasmasi icin xG ve olasilik beklentileri sunuluyor. Korner ve kart beklentileri mevcut veriye gore aktariliyor."
    return text


def extract_json_object(raw_text: str) -> dict:
    cleaned = (raw_text or "").strip()
    if not cleaned:
        return {}
    if "</think>" in cleaned:
        cleaned = cleaned.split("</think>")[-1].strip()
    elif cleaned.startswith("<think>"):
        return {}
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.startswith("json"):
            cleaned = cleaned[4:].strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return {}
    cleaned = cleaned[start : end + 1]
    try:
        parsed = json.loads(cleaned)
    except Exception:
        return {}
    return parsed if isinstance(parsed, dict) else {}



def _pick_num(*vals):
    for v in vals:
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return float(v)
    return None


def compute_iy_tempo_and_corner(analiz: dict, s: dict) -> dict:
    iy = s.get("ilk_yari") or {}
    probs = analiz.get("probabilities") or {}
    iy05 = _pick_num(iy.get("iy05_ust"), probs.get("IY_0_5_Ust"))
    iy15 = _pick_num(iy.get("iy15_ust"), probs.get("IY_1_5_Ust"))
    iy_kg = _pick_num(iy.get("iy_kg"), probs.get("IY_KG_Var"))
    p_iy1 = _pick_num(iy.get("iy1"), probs.get("IY_1"))
    p_iy0 = _pick_num(iy.get("iy0"), probs.get("IY_X"))
    p_iy2 = _pick_num(iy.get("iy2"), probs.get("IY_2"))

    raw_h_ht = analiz.get("ht_home_xg")
    raw_a_ht = analiz.get("ht_away_xg")
    h_ht_xg = round(float(raw_h_ht), 2) if isinstance(raw_h_ht, (int, float)) and not isinstance(raw_h_ht, bool) else None
    a_ht_xg = round(float(raw_a_ht), 2) if isinstance(raw_a_ht, (int, float)) and not isinstance(raw_a_ht, bool) else None
    calc_ht_xg = round(h_ht_xg + a_ht_xg, 2) if (h_ht_xg is not None and a_ht_xg is not None) else None

    iy_cr_raw = analiz.get("iy_expected_corners")
    if isinstance(iy_cr_raw, (int, float)) and not isinstance(iy_cr_raw, bool) and iy_cr_raw > 0:
        eff_iy_cr = float(iy_cr_raw)
    else:
        eff_iy_cr = None

    if eff_iy_cr is not None:
        lam = eff_iy_cr
        p0123 = math.exp(-lam) * (1.0 + lam + (lam ** 2) / 2.0 + (lam ** 3) / 6.0)
        iy_cor35_prob = round((1.0 - p0123) * 100.0, 1)
    else:
        iy_cor35_prob = None

    if iy05 is not None and iy15 is not None and iy_kg is not None and p_iy1 is not None and p_iy2 is not None:
        iy_side_max = max(p_iy1, p_iy2)
        base_score = iy05 + (iy15 * 0.85) + (iy_kg * 0.75) + (iy_side_max * 0.35)
        if calc_ht_xg is not None:
            base_score += calc_ht_xg * 14.0
        if eff_iy_cr is not None:
            base_score += eff_iy_cr * 6.5
        tempo_100 = int(min(100, max(0, round(((base_score - 105.0) / 120.0) * 80.0 + 18.0))))
        if tempo_100 >= 80:
            band = "80-100 (Yuksek IY Temposu - IY 0.5U %79.7, Ort. 1.48 gol)"
        elif tempo_100 >= 60:
            band = "60-79 (Orta-Yuksek IY Temposu - IY 0.5U %76.8, Ort. 1.35 gol)"
        else:
            band = "60 Alti (Dengeli/Dusuk IY Temposu - IY 0.5U %72.9, Ort. 1.17 gol)"
    else:
        tempo_100 = None
        band = None

    out = {
        "iy_tempo_puani": tempo_100,
        "iy_tempo_sinifi": band,
        "iy_xg_ev_dep": [h_ht_xg, a_ht_xg, calc_ht_xg],
        "iy_taraf_yuzde": {
            "iy1": round(p_iy1, 1) if p_iy1 is not None else None,
            "iy0": round(p_iy0, 1) if p_iy0 is not None else None,
            "iy2": round(p_iy2, 1) if p_iy2 is not None else None,
        },
        "iy_korner_35_ust_yuzde": iy_cor35_prob,
    }
    if analiz.get("home_iy"):
        out["ev_takim_iy_gecmisi"] = analiz["home_iy"]
    if analiz.get("away_iy"):
        out["dep_takim_iy_gecmisi"] = analiz["away_iy"]
    return out


def _strip_none_recursive(obj):
    if isinstance(obj, dict):
        return {k: v for k, v in ((k, _strip_none_recursive(v)) for k, v in obj.items()) if v is not None and v != [] and v != {}}
    if isinstance(obj, list):
        return [_strip_none_recursive(x) for x in obj if x is not None]
    return obj



def save_bulletin_atomic(path: Path, data: list) -> None:
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    with tmp_path.open("w", encoding="utf-8") as f:
        # [PERMANENT_FALLBACK_GUARD]
        _items = data if isinstance(data, list) else (data.get('maclar') or data.get('matches') or [] if isinstance(data, dict) else [])
        for _m in _items:
            if isinstance(_m, dict):
                _ok, _ = _validate_commentary_guardrail(_m.get('ai_yorum') or '')
                if not _ok:
                    _m['ai_yorum'] = fallback_commentary(_m, _m.get('analiz') if isinstance(_m.get('analiz'), dict) else {})
                    _m['ai_durum'] = 'fallback'
                _m.pop('yorum', None)
        json.dump(data, f, ensure_ascii=False, indent=2)
    tmp_path.replace(path)


def has_live_ai(m: dict) -> bool:
    return m.get("ai_durum") == "tamamlandi" and bool((m.get("ai_yorum") or "").strip())



def _archive_expired_matches(expired: list) -> None:
    if not expired:
        return
    arch_p = Path("gecmis_analizler.json")
    existing = []
    if arch_p.exists():
        try:
            existing = json.loads(arch_p.read_text(encoding="utf-8")) or []
        except Exception:
            existing = []
    merged = {}
    for row in existing + expired:
        key = str(row.get("id") or f"{row.get('ev_sahibi','')}_{row.get('deplasman','')}_{row.get('tarih_saat','')}")
        merged[key] = row
    ordered = sorted(merged.values(), key=lambda x: str(x.get("tarih_saat", "")), reverse=True)

def _filter_24h_matches(items: list) -> list:
    cutoff = datetime.now() - timedelta(hours=24)
    out = []
    expired = []
    for row in items or []:
        raw_dt = str(row.get("tarih_saat", "")).strip()
        dt_obj = None
        for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S"):
            try:
                dt_obj = datetime.strptime(raw_dt[:16], fmt[:len(raw_dt[:16]) + (3 if "%S" in fmt else 0)])
                break
            except ValueError:
                continue
        if dt_obj is None or dt_obj > cutoff:
            out.append(row)
        else:
            expired.append(row)
    _archive_expired_matches(expired)
    return out

def _fmt_or_missing(val, suffix: str = "") -> str:
    if val is None:
        return "Veri Yok"
    text = str(val).strip()
    if not text or text.lower() in {"none", "null", "yok", "-"}:
        return "Veri Yok"
    return f"{text}{suffix}"


_CONSISTENCY_STATS_CACHE = None


def _load_consistency_stats_map() -> dict:
    global _CONSISTENCY_STATS_CACHE
    if _CONSISTENCY_STATS_CACHE is not None:
        return _CONSISTENCY_STATS_CACHE
    st_map = {}
    p = Path("takim_istatistikleri.json")
    if p.exists():
        try:
            raw = json.loads(p.read_text(encoding="utf-8", errors="replace"))
            for r in (raw.get("takimlar") or []):
                k = _norm_team_key(r.get("takim") or r.get("kisa_ad"))
                if k and k not in st_map:
                    st_map[k] = r
        except Exception:
            pass
    _CONSISTENCY_STATS_CACHE = st_map
    return st_map

def _calc_form_points(form_val) -> int | None:
    if not form_val:
        return None
    toks = [t.strip().upper() for t in str(form_val).replace(",", "-").split("-") if t.strip()]
    if not toks:
        return None
    pts = {"G": 3, "W": 3, "B": 1, "D": 1, "M": 0, "L": 0}
    return sum(pts.get(ch, 0) for ch in toks[-5:])

def detect_match_consistency_flags(match: dict, stats_index: dict | None = None) -> list[str]:
    flags = []
    analiz = match.get("analiz") or {}
    hxg = analiz.get("home_xg")
    axg = analiz.get("away_xg")
    if not (isinstance(hxg, (int, float)) and isinstance(axg, (int, float))):
        return flags
    if isinstance(hxg, bool) or isinstance(axg, bool) or hxg == axg:
        return flags

    st_map = stats_index if isinstance(stats_index, dict) else _load_consistency_stats_map()
    h_row = st_map.get(_norm_team_key(match.get("ev_sahibi"))) or {}
    a_row = st_map.get(_norm_team_key(match.get("deplasman"))) or {}

    odds = analiz.get("odds") or {}
    o1, o2 = odds.get("MS1"), odds.get("MS2")
    if all(isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 for v in (o1, o2)) and o1 != o2:
        if (o1 < o2 and hxg < axg) or (o2 < o1 and axg < hxg):
            flags.append(f"xg_vs_odds(xg={hxg}-{axg}, odds={o1}/{o2})")

    hf = _calc_form_points(match.get("ev_form") or h_row.get("form"))
    af = _calc_form_points(match.get("dep_form") or a_row.get("form"))
    if hf is not None and af is not None and hf != af:
        if (hxg - axg) * (hf - af) < 0:
            flags.append(f"xg_vs_form(xg={hxg}-{axg}, form_pts={hf}/{af})")

    hs, as_ = h_row.get("sira"), a_row.get("sira")
    if all(isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 for v in (hs, as_)) and hs != as_:
        if (hs < as_ and hxg < axg) or (as_ < hs and axg < hxg):
            flags.append(f"xg_vs_rank(xg={hxg}-{axg}, sira=#{hs}/#{as_})")

    return flags

def _pick_first_present(d: dict, keys: tuple[str, ...]) -> str:
    if not isinstance(d, dict):
        return "Veri Yok"
    for k in keys:
        if k in d and d.get(k) is not None and str(d.get(k)).strip() != "":
            return _fmt_or_missing(d.get(k))
    return "Veri Yok"


def _pick_first_present(d: dict, keys: tuple[str, ...]) -> str:
    if not isinstance(d, dict):
        return "Veri Yok"
    for k in keys:
        if k in d and d.get(k) is not None and str(d.get(k)).strip() != "":
            return _fmt_or_missing(d.get(k))
    return "Veri Yok"


def _pick_first_present(d: dict, keys: tuple[str, ...]) -> str:
    if not isinstance(d, dict):
        return "Veri Yok"
    for k in keys:
        if k in d and d.get(k) is not None and str(d.get(k)).strip() != "":
            return _fmt_or_missing(d.get(k))
    return "Veri Yok"


def _pick_first_present(d: dict, keys: tuple[str, ...]) -> str:
    if not isinstance(d, dict):
        return "Veri Yok"
    for k in keys:
        if k in d and d.get(k) is not None and str(d.get(k)).strip() != "":
            return _fmt_or_missing(d.get(k))
    return "Veri Yok"


def _to_float_or_none(val):
    if val is None or isinstance(val, bool):
        return None
    try:
        s = str(val).replace("%", "").replace(",", ".").strip()
        if not s or s.lower() in {"veri yok", "none", "null", "nan"}:
            return None
        return float(s)
    except Exception:
        return None


def _pick_first_present(d: dict, keys: tuple[str, ...]) -> str:
    if not isinstance(d, dict):
        return "Veri Yok"
    for k in keys:
        if k in d and d.get(k) is not None and str(d.get(k)).strip() != "":
            return _fmt_or_missing(d.get(k))
    return "Veri Yok"


def _to_float_or_none(val):
    if val is None or isinstance(val, bool):
        return None
    try:
        s = str(val).replace("%", "").replace(",", ".").strip()
        if not s or s.lower() in {"veri yok", "none", "null", "nan"}:
            return None
        return float(s)
    except Exception:
        return None


def build_groq_match_prompt(match: dict, stats: dict) -> str:
    ev = _fmt_or_missing(match.get("ev_sahibi"))
    dep = _fmt_or_missing(match.get("deplasman"))

    analiz = match.get("analiz") if isinstance(match.get("analiz"), dict) else {}
    odds = analiz.get("odds") if isinstance(analiz.get("odds"), dict) else {}
    probs = analiz.get("probabilities") if isinstance(analiz.get("probabilities"), dict) else {}
    ic_saha = analiz.get("ic_saha_ozet") if isinstance(analiz.get("ic_saha_ozet"), dict) else {}
    dep_ozet = analiz.get("deplasman_ozet") if isinstance(analiz.get("deplasman_ozet"), dict) else {}

    stats_dict = stats if isinstance(stats, dict) else {}
    ms = stats_dict.get("ms") if isinstance(stats_dict.get("ms"), dict) else {}
    gol = stats_dict.get("gol_alt_ust") if isinstance(stats_dict.get("gol_alt_ust"), dict) else {}
    kg = stats_dict.get("kg") if isinstance(stats_dict.get("kg"), dict) else {}
    iy = stats_dict.get("ilk_yari") if isinstance(stats_dict.get("ilk_yari"), dict) else (
        analiz.get("ilk_yari") if isinstance(analiz.get("ilk_yari"), dict) else {}
    )
    flags = detect_match_consistency_flags(match)

    h_xg_raw = _pick_first_present(analiz, ("home_xg", "ev_xg"))
    a_xg_raw = _pick_first_present(analiz, ("away_xg", "dep_xg"))

    tot_xg_raw = _pick_first_present(stats_dict, ("toplam_xg",))
    if tot_xg_raw == "Veri Yok":
        tot_xg_raw = _pick_first_present(analiz, ("toplam_xg", "expected_goals"))
    if tot_xg_raw == "Veri Yok":
        hf = _to_float_or_none(analiz.get("home_xg"))
        af = _to_float_or_none(analiz.get("away_xg"))
        if hf is not None and af is not None:
            tot_xg_raw = f"{hf + af:.2f}"

    ms1 = _pick_first_present(probs, ("MS1", "ms1"))
    if ms1 == "Veri Yok":
        ms1 = _pick_first_present(ms, ("ms1", "MS1"))

    msx = _pick_first_present(probs, ("MSX", "ms0", "msx"))
    if msx == "Veri Yok":
        msx = _pick_first_present(ms, ("ms0", "msx", "MSX"))

    ms2 = _pick_first_present(probs, ("MS2", "ms2"))
    if ms2 == "Veri Yok":
        ms2 = _pick_first_present(ms, ("ms2", "MS2"))

    o25 = _pick_first_present(probs, ("Over_2_5", "o25", "over_25"))
    if o25 == "Veri Yok":
        o25 = _pick_first_present(gol, ("o25", "Over_2_5"))

    kg_var = _pick_first_present(probs, ("KG_Var", "kg_var", "btts_yes"))
    if kg_var == "Veri Yok":
        kg_var = _pick_first_present(kg, ("kg_var", "KG_Var"))

    korner = _pick_first_present(
        analiz, ("expected_corners", "korner_beklentisi", "korner", "corners_expected", "toplam_korner")
    )
    if korner == "Veri Yok":
        korner = _pick_first_present(match, ("expected_corners", "korner_beklentisi", "korner", "toplam_korner"))

    kart = _pick_first_present(
        analiz, ("expected_cards", "kart_beklentisi", "kart", "cards_expected", "toplam_kart")
    )
    if kart == "Veri Yok":
        kart = _pick_first_present(match, ("expected_cards", "kart_beklentisi", "kart", "toplam_kart"))

    iy_korner = _pick_first_present(
        analiz, ("iy_expected_corners", "iy_korner_beklentisi", "iy_korner", "ht_corners")
    )
    if iy_korner == "Veri Yok":
        iy_korner = _pick_first_present(iy, ("iy_expected_corners", "iy_korner_beklentisi", "iy_korner", "korner"))

    iy_05_ust = _pick_first_present(
        probs, ("IY_0_5_Ust", "iy_05_ust", "iy05_ust", "ht_over_05")
    )
    if iy_05_ust == "Veri Yok":
        iy_05_ust = _pick_first_present(analiz, ("iy_05_ust", "iy05_ust", "ht_over_05"))
    if iy_05_ust == "Veri Yok":
        iy_05_ust = _pick_first_present(iy, ("iy_05_ust", "iy05_ust", "o05", "over_05"))

    iy_15_ust = _pick_first_present(
        probs, ("IY_1_5_Ust", "iy_15_ust", "iy15_ust", "ht_over_15")
    )
    if iy_15_ust == "Veri Yok":
        iy_15_ust = _pick_first_present(analiz, ("iy_15_ust", "iy15_ust", "ht_over_15"))
    if iy_15_ust == "Veri Yok":
        iy_15_ust = _pick_first_present(iy, ("iy_15_ust", "iy15_ust", "o15", "over_15"))

    iy_kg = _pick_first_present(
        probs, ("IY_KG_Var", "iy_kg_var", "ht_btts", "iy_kg")
    )
    if iy_kg == "Veri Yok":
        iy_kg = _pick_first_present(analiz, ("iy_kg_var", "ht_btts", "iy_kg"))
    if iy_kg == "Veri Yok":
        iy_kg = _pick_first_present(iy, ("iy_kg_var", "kg_var", "btts"))

    h_iy_g = _to_float_or_none(ic_saha.get("iy_gol_atilan"))
    a_iy_g = _to_float_or_none(dep_ozet.get("iy_gol_atilan"))
    if h_iy_g is not None or a_iy_g is not None:
        iy_gol_ozet = f"Ev_IY_Gol={h_iy_g if h_iy_g is not None else 'Veri Yok'}, Dep_IY_Gol={a_iy_g if a_iy_g is not None else 'Veri Yok'}"
    else:
        iy_gol_ozet = _pick_first_present(analiz, ("iy_gol_orani", "ilk_yari_gol_orani"))

    odds_str = (
        f"MS1={_fmt_or_missing(odds.get('MS1'))}, MSX={_fmt_or_missing(odds.get('MSX'))}, "
        f"MS2={_fmt_or_missing(odds.get('MS2'))}, O2.5={_fmt_or_missing(odds.get('Over_2_5'))}"
    )
    flag_str = ", ".join(str(f) for f in flags) if flags else "Yok"

    rhythm = build_match_rhythm_and_style(ev, dep)
    if korner == "Veri Yok" and rhythm.get("sezon_korner") is not None:
        korner = f"{rhythm['sezon_korner']} (Sezon Ort)"
    if kart == "Veri Yok" and rhythm.get("sezon_kart") is not None:
        kart = f"{rhythm['sezon_kart']} (Sezon Ort)"

    sezon_profil_str = (
        f"CS(Gol Yememe)=Ev %{rhythm.get('ev_cs') if rhythm.get('ev_cs') is not None else 'Veri Yok'} / "
        f"Dep %{rhythm.get('dep_cs') if rhythm.get('dep_cs') is not None else 'Veri Yok'}, "
        f"FTS(Gol Atamama)=Ev %{rhythm.get('ev_fts') if rhythm.get('ev_fts') is not None else 'Veri Yok'} / "
        f"Dep %{rhythm.get('dep_fts') if rhythm.get('dep_fts') is not None else 'Veri Yok'}, "
        f"KG+2.5U=Ev %{rhythm.get('ev_kg25') if rhythm.get('ev_kg25') is not None else 'Veri Yok'} / "
        f"Dep %{rhythm.get('dep_kg25') if rhythm.get('dep_kg25') is not None else 'Veri Yok'}, "
        f"Devre Gol Payi=IY %{rhythm.get('iy_gol_yuzde')} / 2Y %{rhythm.get('iy2_gol_yuzde')}, "
        f"Ev Ic Saha Gol={rhythm.get('ev_ic_gol') or 'Veri Yok'}, Dep Dis Saha Gol={rhythm.get('dep_dis_gol') or 'Veri Yok'}"
    )

    return (
        f"Mac: {ev} (Ev) vs {dep} (Dep)\n"
        f"xG: {ev} home_xg={h_xg_raw}, {dep} away_xg={a_xg_raw}, toplam_xg={tot_xg_raw} "
        f"(Kaynak: {_fmt_or_missing(analiz.get('veri_kaynagi'))})\n"
        f"Olasilik: MS1=%{ms1}, MSX=%{msx}, MS2=%{ms2}, 2.5 Ust=%{o25}, KG Var=%{kg_var}\n"
        f"Ek Istatistik: Korner={korner}, Kart={kart}, IY Korner={iy_korner}, "
        f"IY 0.5+={iy_05_ust}, IY 1.5+={iy_15_ust}, IY KG={iy_kg}, {iy_gol_ozet}\n"
        f"Sezon Profili: {sezon_profil_str}\n"
        f"Oran: {odds_str} | Celiski: {flag_str}\n"
        "Gorev: Bahis onerisi veya yonlendirme yapmadan, yalnizca verilen sayilarla tam 2 kisa, net ve dolgusuz cumle yaz. "
        "Sayilari kesin gerceklesmis gibi degil 'beklentisi', 'olasiligi' veya 'egilimi' diliyle aktar. Form dizisi yazma. "
        "1. cumle: Ev/deplasman xG beklentileri, MS olasiliklari ve varsa celiskiyi (ev/deplasman rollerini karistirmadan) kisa yaz. "
        "2. cumle: toplam_xg beklentisi, 2.5 Ust ve KG Var olasiliklari ile dolu olan korner, kart, devre gol payi, CS/FTS veya ilk yari beklentilerini kisa yaz. "
        "'sirasiyla', 'seklindedir', 'raporlanmistir', 'olarak kayitli', 'tahmin' veya 'varsayim' kullanma; 'Veri Yok' alanlari tek seferde kisaca gec."
    )







GROQ_FALLBACK_MODELS = (
    "qwen/qwen3.8-27b",
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
    "allam-2-7b",
)

_NON_CHAT_MODEL_TAGS = ("guard", "safeguard", "orpheus", "whisper")


def _validate_commentary_guardrail(text: str) -> tuple[bool, str]:
    import re

    cleaned = " ".join((text or "").strip().split())
    if not cleaned or len(cleaned) < 25:
        return False, "too_short"
    if not re.search(r"[.!?][')\]]?$", cleaned):
        return False, "truncated_sentence"
    if cleaned.count("(") != cleaned.count(")"):
        return False, "unbalanced_parens"
    lowered = cleaned.lower()
    forbidden = (
        r"\b88[.,]0\b",
        r"%\s*88",
        r"kesinlikle",
        r"garanti\b",
        r"kesin kazan",
        r"softcap",
        r"bahis",
        r"kupon",
        r"oynanabilir",
        r"tercih edilebilir",
        r"deger bahis",
        r"herhangi bir tahmin",
        r"varsay[ıi]m",
        r"de[ğg]erlendirme yap[ıi]lm[ıi][şs]t[ıi]r",
        r"maci analiz ediyorum",
        r"verilerim kaynaklarindan",
    )
    for pat in forbidden:
        if re.search(pat, lowered):
            return False, f"forbidden:{pat}"
    return True, "ok"


def _validate_commentary_guardrail(text: str) -> tuple[bool, str]:
    import re

    cleaned = " ".join((text or "").strip().split())
    if not cleaned or len(cleaned) < 25:
        return False, "too_short"
    if not re.search(r"[.!?][')\]]?$", cleaned):
        return False, "truncated_sentence"
    if cleaned.count("(") != cleaned.count(")"):
        return False, "unbalanced_parens"
    lowered = cleaned.lower()
    forbidden = (
        r"\b88[.,]0\b",
        r"%\s*88",
        r"kesinlikle",
        r"garanti\b",
        r"kesin kazan",
        r"softcap",
        r"bahis",
        r"kupon",
        r"oynanabilir",
        r"tercih edilebilir",
        r"deger bahis",
        r"herhangi bir tahmin",
        r"varsay[ıi]m",
        r"de[ğg]erlendirme yap[ıi]lm[ıi][şs]t[ıi]r",
        r"s[ıi]ras[ıi]yla",
        r"[şs]eklindedir",
        r"raporlanm[ıi][şs]t[ıi]r",
        r"maci analiz ediyorum",
        r"verilerim kaynaklarindan",
    )
    for pat in forbidden:
        if re.search(pat, lowered):
            return False, f"forbidden:{pat}"
    return True, "ok"


def _validate_commentary_guardrail(text: str) -> tuple[bool, str]:
    import re

    cleaned = " ".join((text or "").strip().split())
    if not cleaned or len(cleaned) < 25:
        return False, "too_short"
    if not re.search(r"[.!?][')\]]?$", cleaned):
        return False, "truncated_sentence"
    if cleaned.count("(") != cleaned.count(")"):
        return False, "unbalanced_parens"
    lowered = cleaned.lower()
    forbidden = (
        r"\b88[.,]0\b",
        r"%\s*88",
        r"kesinlikle",
        r"garanti\b",
        r"kesin kazan",
        r"softcap",
        r"bahis",
        r"kupon",
        r"oynanabilir",
        r"tercih edilebilir",
        r"deger bahis",
        r"herhangi bir tahmin",
        r"varsay[ıi]m",
        r"de[ğg]erlendirme yap[ıi]lm[ıi][şs]t[ıi]r",
        r"s[ıi]ras[ıi]yla",
        r"[şs]eklindedir",
        r"raporlanm[ıi][şs]t[ıi]r",
        r"olarak kay[ıi]tl[ıi]",
        r"maci analiz ediyorum",
        r"verilerim kaynaklarindan",
    )
    for pat in forbidden:
        if re.search(pat, lowered):
            return False, f"forbidden:{pat}"
    return True, "ok"


def generate_groq_match_commentary(
    match: dict,
    stats: dict,
    models: tuple[str, ...] | list[str] | None = None,
    timeout: int = 25,
    max_tokens: int = 165,
) -> dict:
    """Kota dostu, bahis onerisiz, beklenti dilli ve 2 cumlelik yorum uretir."""
    import json
    import os
    import urllib.error
    import urllib.request

    load_env_file()
    prompt_text = build_groq_match_prompt(match, stats)
    api_key = (os.environ.get("GROQ_API_KEY") or "").strip()
    if not api_key:
        return {
            "status": "fallback_no_api_key",
            "model": None,
            "attempts": [],
            "commentary": fallback_commentary(match, stats),
        }

    chain = [
        m for m in (models or GROQ_FALLBACK_MODELS)
        if m and not any(tag in str(m).lower() for tag in _NON_CHAT_MODEL_TAGS)
    ] or list(GROQ_FALLBACK_MODELS)

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0",
    }
    system_msg = (
        "Sen nesnel bir futbol istatistik analistisin; bahis onerisi, tavsiye veya yonlendirme kesinlikle yapmazsin. "
        "Yalnizca verilen sayisal verileri 'beklentisi', 'olasiligi' veya 'egilimi' diliyle aktar; kesinlik veya dolgu ifade kullanma. "
        "Ev/deplasman rollerini karistirma ve celiski varsa kisa belirt. "
        "'sirasiyla', 'seklindedir', 'raporlanmistir', 'olarak kayitli', 'tahmin' veya 'varsayim' kullanma. "
        "Tam 2 kisa ve dogrudan cumlelik tek paragraf yaz: 1. cumle ev/deplasman xG beklentileri, MS olasiliklari ve celiski durumunu, "
        "2. cumle toplam_xg beklentisi, 2.5 Ust ve KG Var olasiliklari ile doluysa korner, kart veya ilk yari gol/IY 0.5+/IY KG beklentilerini ozetlesin."
    )

    attempts = []
    for mid in chain:
        payload = {
            "model": mid,
            "temperature": 0.15,
            "max_tokens": max_tokens,
            "messages": [
                {"role": "system", "content": system_msg},
                {"role": "user", "content": prompt_text},
            ],
        }
        req = urllib.request.Request(
            "https://api.groq.com/openai/v1/chat/completions",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = json.loads(resp.read().decode("utf-8", errors="replace"))
            msg = (((body.get("choices") or [{}])[0]).get("message") or {})
            content = " ".join(((msg.get("content") or "").strip()).split())
            ok, reason = _validate_commentary_guardrail(content)
            if ok:
                attempts.append({"model": mid, "status": "ok"})
                return {
                    "status": "ok",
                    "model": mid,
                    "attempts": attempts,
                    "commentary": content,
                }
            attempts.append({"model": mid, "status": f"guardrail_rejected:{reason}"})
        except urllib.error.HTTPError as e:
            err_txt = e.read().decode("utf-8", errors="replace")[:180]
            attempts.append({"model": mid, "status": f"http_{e.code}", "error": err_txt})
        except Exception as e:
            attempts.append({"model": mid, "status": "error", "error": str(e)[:180]})

    return {
        "status": "fallback_commentary",
        "model": None,
        "attempts": attempts,
        "commentary": fallback_commentary(match, stats),
    }





def main():
    load_env_file()
    if not INPUT_JSON.exists():
        print(f"Hata: {INPUT_JSON} bulunamadı!")
        return

    with INPUT_JSON.open("r", encoding="utf-8") as f:
        matches = json.load(f)

    custom_rules = load_custom_instructions()

    fixed_leagues = 0
    for m in matches:
        new_lig = fix_league_name(m)
        if new_lig != m.get("lig"):
            m["lig"] = new_lig
            fixed_leagues += 1
        m["tam_istatistikler"] = compute_all_statistics(m)

    if fixed_leagues:
        print(f"Bilgi: {fixed_leagues} maçın lig adı 'Rusya Ligi' olarak düzeltildi.")

    for m in matches:
        st = m["tam_istatistikler"]
        if not has_live_ai(m):
            groq_res = generate_groq_match_commentary(m, st)
            m["ai_yorum"] = groq_res.get("commentary") or fallback_commentary(m, st)
            if groq_res.get("status") == "ok":
                m["ai_durum"] = "tamamlandi"
                m["ai_model"] = groq_res.get("model")
            else:
                m.setdefault("ai_durum", "hazir")
    save_bulletin_atomic(OUTPUT_JSON, matches)

    print(f"Tamamlandı! Tüm analizler '{OUTPUT_JSON}' dosyasına kaydedildi.")


if __name__ == "__main__":
    main()










def reconcile_match_with_real_odds(match: dict) -> tuple[dict, list[str]]:
    """Yalnizca gercek piyasa oranlari varsa ve xg_vs_odds celiskisi varsa gercek oran xG'sine gecer."""
    m_copy = json.loads(json.dumps(match, ensure_ascii=False))
    flags = detect_match_consistency_flags(m_copy)
    analiz = m_copy.get("analiz") or {}
    odds = analiz.get("odds") or {}
    if any(f.startswith("xg_vs_odds") for f in flags):
        try:
            from analyzer import derive_xg_from_odds
            dh_xg, da_xg = derive_xg_from_odds(odds)
            if isinstance(dh_xg, (int, float)) and isinstance(da_xg, (int, float)) and dh_xg > 0 and da_xg > 0:
                analiz["home_xg"] = round(float(dh_xg), 2)
                analiz["away_xg"] = round(float(da_xg), 2)
                analiz["veri_kaynagi"] = "Oran Bazli Gercek xG (Celiski Duzeltme)"
                m_copy["analiz"] = analiz
                st = compute_all_statistics(m_copy)
                analiz["toplam_xg"] = st.get("toplam_xg")
                analiz["probabilities"] = {
                    "MS1": (st.get("ms") or {}).get("ms1"),
                    "MSX": (st.get("ms") or {}).get("ms0"),
                    "MS2": (st.get("ms") or {}).get("ms2"),
                    "Over_2_5": (st.get("gol_alt_ust") or {}).get("o25"),
                    "Under_2_5": (st.get("gol_alt_ust") or {}).get("u25"),
                    "KG_Var": (st.get("kg") or {}).get("kg_var"),
                    "KG_Yok": (st.get("kg") or {}).get("kg_yok"),
                }
                m_copy["analiz"] = analiz
        except Exception:
            pass
    return m_copy, flags











