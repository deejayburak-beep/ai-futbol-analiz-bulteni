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

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODELS = [
    "qwen/qwen3.8-27b",
]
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
    if any(kw in ev or kw in dep for kw in RUSSIAN_CLUB_KEYWORDS):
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
        rho_c = -0.11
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
        rho_c = -0.11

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
    smart_pick = sorted(balanced or valid_candidates, key=lambda x: x["prob"], reverse=True)[0]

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
        "sistem_tercihi": smart_pick,
    }


def fallback_commentary(match: dict, stats: dict) -> str:
    ev = match.get("ev_sahibi")
    dep = match.get("deplasman")
    h_xg = match["analiz"]["home_xg"]
    a_xg = match["analiz"]["away_xg"]
    ms, gol, kg, iy, kor, krt = (
        stats["ms"], stats["gol_alt_ust"], stats["kg"],
        stats["ilk_yari"], stats["korner"], stats["kart"]
    )

    if ms["ms1"] >= ms["ms2"] + 12:
        taraf_txt = f"{ev} ({h_xg} xG), % {ms['ms1']} galibiyet ve % {ms['cs10']} çifte şans olasılığıyla saha avantajını elinde tutuyor."
    elif ms["ms2"] >= ms["ms1"] + 12:
        taraf_txt = f"Deplasman ekibi {dep} ({a_xg} xG), % {ms['ms2']} galibiyet ve % {ms['cs02']} çifte şans ihtimaliyle öne çıkıyor."
    else:
        taraf_txt = f"{ev} ({h_xg} xG) ile {dep} ({a_xg} xG) arasında dengeli bir güç dağılımı (MS1 % {ms['ms1']}, MS0 % {ms['ms0']}, MS2 % {ms['ms2']}) dikkat çekiyor."

    gol_txt = (
        f"Toplam {stats['toplam_xg']} xG projeksiyonunda 0.5 Üst % {gol['o05']}, 1.5 Üst % {gol['o15']}, "
        f"2.5 Üst % {gol['o25']} ve 3.5 Üst % {gol['o35']} (6+ gol % {gol['o6plus']}) seviyesinde ölçülürken KG Var olasılığı % {kg['kg_var']}."
    )
    extra_parts = []
    if iy.get("iy05_ust") is not None:
        extra_parts.append(f"İlk yarıda gol ihtimali (İY 0.5 Üst) % {iy['iy05_ust']} düzeyinde")
    if kor.get("beklenen_ort") is not None:
        extra_parts.append(f"gerçek maç verilerine göre {kor['beklenen_ort']} korner (8.5 Üst % {kor['c85_ust']})")
    if krt.get("beklenen_ort") is not None:
        extra_parts.append(f"{krt['beklenen_ort']} kart (3.5 Üst % {krt['k35_ust']})")
    tempo_txt = ", ".join(extra_parts) + " öne çıkıyor."
    return f"{taraf_txt} {gol_txt} {tempo_txt}"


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
            band = "80-100 (Yuksek IY Temposu - erken gol ve acik oyun egilimi yuksek)"
        elif tempo_100 >= 60:
            band = "60-79 (Orta-Yuksek IY Temposu - dengeli hucum baskisi)"
        else:
            band = "60 Alti (Kontrollu/Dusuk IY Temposu - ilk yarida temkinli oyun riski)"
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


def generate_batch_groq(api_key: str, batch: list, custom_rules: str) -> dict:
    items = []
    for m in batch:
        analiz = m.get("analiz", {})
        s = m["tam_istatistikler"]
        item_payload = {
            "id": m["id"],
            "mac": f"{m.get('ev_sahibi')} - {m.get('deplasman')}",
            "xg": [analiz.get("home_xg"), analiz.get("away_xg"), s["toplam_xg"]],
            "ms": [s["ms"]["ms1"], s["ms"]["ms0"], s["ms"]["ms2"]],
            "gol_ust": {
                "0.5": s["gol_alt_ust"]["o05"],
                "1.5": s["gol_alt_ust"]["o15"],
                "2.5": s["gol_alt_ust"]["o25"],
                "3.5": s["gol_alt_ust"]["o35"],
                "6+": s["gol_alt_ust"]["o6plus"],
            },
            "kg": s["kg"]["kg_var"],
            "iy05": s["ilk_yari"]["iy05_ust"],
        }
        odds_clean = {k: v for k, v in (analiz.get("odds") or {}).items() if v is not None}
        if odds_clean:
            item_payload["buro_oranlari"] = odds_clean
        if analiz.get("value_picks"):
            item_payload["degerli_tercihler"] = analiz["value_picks"]
        item_payload["iy15"] = s["ilk_yari"]["iy15_ust"]
        item_payload["iy_kg"] = s["ilk_yari"]["iy_kg"]
        item_payload.update(compute_iy_tempo_and_corner(analiz, s))
        if analiz.get("iy_expected_corners") is not None:
            item_payload["iy_korner_beklentisi"] = analiz["iy_expected_corners"]
        if s["korner"].get("beklenen_ort") is not None:
            item_payload["korner"] = {
                "beklenti": s["korner"]["beklenen_ort"],
                "ust_8_5": s["korner"]["c85_ust"],
                "ust_9_5": s["korner"]["c95_ust"],
            }
        if s["kart"].get("beklenen_ort") is not None:
            item_payload["kart"] = {
                "beklenti": s["kart"]["beklenen_ort"],
                "ust_3_5": s["kart"]["k35_ust"],
                "ust_4_5": s["kart"]["k45_ust"],
            }
        items.append(item_payload)

    prompt = (
        f"{custom_rules}\n\n"
        "ANALİZ VE YAZIM KURALLARI:\n"
        "VERİ KAYNAĞINA SADAKAT KURALI:\n"
        "- Yalnızca gönderilen JSON verisindeki alanları, değerleri ve olasılıkları kullan; veride yer almayan sakatlık, kadro, form serisi, teknik direktör veya maç bilgilerini uydurma.\n"
        "- Eksik veya olmayan bir istatistik hakkında varsayım üretme; yalnızca mevcut verilerle analiz yap.\n\n"
        "ANALİZ DENGESİ VE İY VERİSİ KURALI:\n"
        "- Yorumun ana omurgası her zaman 90 dakikalık genel maç analizi olmalıdır: takım güçleri ve xG dengesi, maç sonu/gol olasılıkları, korner ve kart beklentileri, olası oyun akışı ile beraberlik veya kilitlenme riskleri merkeze alınmalıdır.\n"
        "- Beraberlik ve kilitlenme riski; iki takımın hücum üretimi, savunma direnci/zaafları ve oyun eşleşmesi birlikte okunarak değerlendirilmelidir.\n"
        "- Tek bir istatistik veya düşük olasılık değeri üzerinden maçın genel yönü belirlenmemelidir. Takım güçleri, xG, hücum üretimi, savunma zaafları ve oyun eşleşmesi birlikte değerlendirilerek veriler arasındaki çelişkiler çözümlenmelidir.\n"
        "- İlk yarı (İY) tempo puanı, tempo bandı ve İY korner olasılığı asıl uzmanlaşma alanı olan İY sekmesine ayrılmış bir katmandır; genel maç yorumunda bağımsız bir ana tema veya dominant eksen yapılmamalıdır.\n"
        "- İY verileri, yalnızca maçın başlangıç ritmine (erken baskı veya kontrollü açılış) dair kısa ve destekleyici bir vurgu olarak kullanılmalı; düşük İY temposu tek başına maçın genel potansiyelini düşük göstermemelidir.\n"
        "- Tüm verileri tek bir bütünsel sentez halinde, akıcı ve net 3-4 cümlede birleştir; alternatif senaryoyu yalnızca verilerde anlamlı bir karşı ihtimal veya çelişki varsa belirt.\n\n"
        "OLASILIK VE GÜVEN DENGESİ:\n"
        "- Tahminler yalnızca istatistiksel göstergelere göre değil, takımların oyun karakteri ve maç eşleşmesine göre ağırlıklandırılmalıdır.\n"
        "- Veriler güçlü, net ve birbirini destekliyorsa gereksiz belirsizlik uyarısı yapmadan net tahmin ve yorum üret; yalnızca veriler çelişkili veya zayıfsa temkinli yaklaş.\n"
        "- En olası senaryo ile en güvenilir bahis seçeneği birbirine karıştırılmamalıdır.\n\n"
        "VERİ KALİTESİ VE TAHMİNDE TEMKİN:\n"
        "- Eksik, tutarsız veya yetersiz veri bulunan alanlarda varsayım üretilmemeli; tahmin güveni buna göre düşürülmelidir.\n"
        "- İstatistiksel üstünlük, doğrudan bahis değeri anlamına gelmemelidir. Olasılık ile sunulan oran arasındaki ilişki de dikkate alınmalıdır.\n"
        "- Güçlü sinyal bulunmayan maçlarda zorla bahis önerisi üretilmemeli, uygun pazar bulunmadığı açıkça belirtilmelidir.\n"
        "TAHMİN KALİTESİ VE DOĞRULUK ÖNCELİĞİ:\n"
        "- Temel hedef daha fazla tahmin üretmek değil, yanlış tahminleri azaltmak ve güvenilir öngörü oranını yükseltmektir.\n"
        "- Her maçta mutlaka bir sonuç tahmini veya bahis tercihi üretmek zorunda değilsin. Yeterli ve tutarlı sinyal yoksa tahminden kaçın.\n"
        "- Tahmin öncesinde takım gücü, xG, gol olasılıkları ve oyun karakterinin birbirini destekleyip desteklemediğini değerlendir.\n"
        "- En yüksek olasılıklı seçenek otomatik olarak en güvenilir veya bahis açısından en değerli seçenek değildir.\n"
        "- Veriler güçlüyse net ol, zayıf veya çelişkiliyse temkinli kal; yapay bir kararsızlık üretme.\n"
        "- Düşük olasılıklı sürpriz senaryoları ana tahminin önüne geçirme; verilerle en fazla desteklenen gerçekçi senaryoya öncelik ver.\n"
        "- Güçlü sinyal bulunmayan pazarlarda zorla tercih üretme; uygun seçenek bulunmadığını açıkça belirt.\n"
        "- Analizleri gerçekleşen maç sonuçlarıyla karşılaştırılabilecek tutarlı ve sınanabilir öngörüler olarak oluştur.\n"
        "- Karar sırası: ANALİZ -> DOĞRULAMA -> ÖNGÖRÜ -> GÜVEN -> BAHİS.\n"
        "- Temel ilke: Tahmin üretmek zorunda değilsin. Doğru tahmin üretmek zorundasın.\n\n"
        "ÇIKTI FORMATI (ZORUNLU):\n"
        "- Sadece geçerli bir JSON nesnesi döndür; anahtarlar maçların 'id' değerleri, değerler ise her maç için Türkçe analiz metni olsun.\n"
        "- JSON dışında hiçbir açıklama, markdown bloğu veya ek metin yazma.\n\n"
        f"ANALİZ EDİLECEK MAÇ VERİLERİ:\n{json.dumps(items, ensure_ascii=False)}"
    )

    for attempt in range(3):
        for model_name in GROQ_MODELS:
            body = json.dumps({
                "model": model_name,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.35,
                "max_tokens": 4096,
            }).encode("utf-8")

            req = urllib.request.Request(
                GROQ_API_URL,
                data=body,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=60) as resp:
                    raw_body = resp.read().decode("utf-8", errors="ignore").strip()
                    if not raw_body:
                        print(f"[Uyarı] {model_name} boş yanıt döndürdü (deneme {attempt + 1}/3).")
                        time.sleep(4)
                        continue
                    data = json.loads(raw_body)
                    msg = ((data.get("choices") or [{}])[0].get("message") or {})
                    raw = msg.get("content") or ""
                    parsed = extract_json_object(raw)
                    if parsed:
                        return parsed
                    print(f"[Uyarı] {model_name} geçerli JSON yorum üretmedi (deneme {attempt + 1}/3).")
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    print(f"[Bekleme] {model_name} hız sınırı, 10 sn bekleniyor...")
                    time.sleep(18)
                else:
                    err_body = e.read().decode("utf-8", errors="ignore")
                    print(f"[Uyarı] {model_name} HTTP {e.code}: {err_body[:120]}")
            except Exception as e:
                print(f"[Uyarı] {model_name} hata: {e}")

    return {}



def save_bulletin_atomic(path: Path, data: list) -> None:
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    with tmp_path.open("w", encoding="utf-8") as f:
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
    arch_p.write_text(json.dumps(ordered, ensure_ascii=False, indent=2), encoding="utf-8")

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

def main():
    load_env_file()
    if not INPUT_JSON.exists():
        print(f"Hata: {INPUT_JSON} bulunamadı!")
        return

    with INPUT_JSON.open("r", encoding="utf-8") as f:
        matches = json.load(f)

    custom_rules = load_custom_instructions()
    groq_key = os.getenv("GROQ_API_KEY")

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
        if not (m.get("ai_yorum") or "").strip():
            m["ai_yorum"] = fallback_commentary(m, m["tam_istatistikler"])
        m.setdefault("ai_durum", "bekliyor")

    save_bulletin_atomic(OUTPUT_JSON, matches)

    if groq_key:
        total_batches = math.ceil(len(matches) / BATCH_SIZE)
        pending_total = sum(1 for m in matches if not has_live_ai(m))
        print(f"Groq AI Modu Aktif ({GROQ_MODELS[0]}): {len(matches)} maç ({pending_total} analiz bekliyor), {total_batches} pakette işlenecek.")
        for b_idx in range(total_batches):
            batch = matches[b_idx * BATCH_SIZE : (b_idx + 1) * BATCH_SIZE]
            pending_batch = [m for m in batch if not has_live_ai(m)]
            if not pending_batch:
                print(f"Paket [{b_idx + 1}/{total_batches}] zaten tamamlanmış (atlandı).")
                continue
            ai_map = generate_batch_groq(groq_key, pending_batch, custom_rules)
            live_count = 0
            for m in pending_batch:
                txt = ai_map.get(m["id"])
                if isinstance(txt, str) and txt.strip():
                    m["ai_yorum"] = txt.strip()
                    m["ai_durum"] = "tamamlandi"
                    live_count += 1
                else:
                    m["ai_yorum"] = fallback_commentary(m, m["tam_istatistikler"])
                    m["ai_durum"] = "bekliyor"
            save_bulletin_atomic(OUTPUT_JSON, matches)
            print(f"Paket [{b_idx + 1}/{total_batches}] kaydedildi ({live_count}/{len(pending_batch)} canlı AI yorumu).")
            time.sleep(3.0)
    else:
        save_bulletin_atomic(OUTPUT_JSON, matches)

    print(f"Tamamlandı! Tüm analizler '{OUTPUT_JSON}' dosyasına kaydedildi.")


if __name__ == "__main__":
    main()
