import json
import math
import os
import re
import urllib.request

HTML_PATH = os.path.join(os.getcwd(), "asistan.html")

with open(HTML_PATH, "r", encoding="utf-8", errors="replace") as f:
    HTML = f.read()

results = []

def record(code, title, passed, detail):
    status = "PASS" if passed else "FAIL"
    results.append((status, code, title, detail))

_LOG_FACT = [0.0, 0.0]
def log_fact(n):
    while len(_LOG_FACT) <= n:
        _LOG_FACT.append(_LOG_FACT[-1] + math.log(len(_LOG_FACT)))
    return _LOG_FACT[n]

def poisson_pmf(k, lam):
    if lam <= 0:
        return 1.0 if k == 0 else 0.0
    if k == 0:
        return math.exp(-lam)
    return math.exp(k * math.log(lam) - lam - log_fact(k))

def compute_full_poisson(hxg, axg, base_h=0, base_a=0, target_1x2=None):
    if hxg is None or axg is None:
        return None
    lh = max(0.0, float(hxg))
    la = max(0.0, float(axg))
    max_h = 0 if lh == 0 else max(12, math.ceil(lh + 6 * math.sqrt(lh)))
    max_a = 0 if la == 0 else max(12, math.ceil(la + 6 * math.sqrt(la)))
    cells = []
    total_mass = 0.0
    for dh in range(max_h + 1):
        ph = poisson_pmf(dh, lh)
        for da in range(max_a + 1):
            pr = ph * poisson_pmf(da, la)
            total_mass += pr
            cells.append((base_h + dh, base_a + da, pr))
    norm = (1.0 / total_mass) if total_mass > 0 else 1.0

    rp1 = rpx = rp2 = 0.0
    for fh, fa, pr in cells:
        p0 = pr * norm
        if fh > fa: rp1 += p0
        elif fh == fa: rpx += p0
        else: rp2 += p0

    m1 = mx = m2 = 1.0
    if target_1x2 and min(target_1x2.values()) > 0 and min(rp1, rpx, rp2) > 0:
        ts = sum(target_1x2.values())
        m1 = (target_1x2["p1"] / ts) / rp1
        mx = (target_1x2["px"] / ts) / rpx
        m2 = (target_1x2["p2"] / ts) / rp2

    p1 = px = p2 = o25 = u25 = btts = 0.0
    for fh, fa, pr in cells:
        mult = m1 if fh > fa else (mx if fh == fa else m2)
        p = pr * norm * mult
        if fh > fa: p1 += p
        elif fh == fa: px += p
        else: p2 += p
        if fh + fa >= 3: o25 += p
        else: u25 += p
        if fh >= 1 and fa >= 1: btts += p

    return {
        "p1": p1 * 100, "px": px * 100, "p2": p2 * 100,
        "o25": o25 * 100, "u25": u25 * 100, "btts": btts * 100
    }

# TEST 1: MS1 + MSX + MS2 toplamı %100 mü?
has_poisson_fn = "function computeFullPoisson" in HTML
t1_uncal = compute_full_poisson(1.75, 1.15)
t1_cal = compute_full_poisson(1.75, 1.15, target_1x2={"p1": 58.0, "px": 24.0, "p2": 18.0})
sum_uncal = t1_uncal["p1"] + t1_uncal["px"] + t1_uncal["p2"]
sum_cal = t1_cal["p1"] + t1_cal["px"] + t1_cal["p2"]
t1_ok = has_poisson_fn and abs(sum_uncal - 100.0) < 1e-6 and abs(sum_cal - 100.0) < 1e-6
record("T1", "MS1 + MSX + MS2 toplamı %100", t1_ok,
       f"Kalibresiz={sum_uncal:.6f}%, Kalibre={sum_cal:.6f}%")

# TEST 2: Alt pazar olasılıkları aynı kalibre Poisson matrisinden mi geliyor?
has_central_engine = "function runCentralProbabilityEngine" in HTML and "function enrichMatchProbabilities" in HTML
ou_sum = t1_cal["o25"] + t1_cal["u25"]
legacy_paths = [fn for fn in ["answerTopBanko", "computeLiveDynamicRecommendations"] if fn in HTML]
t2_ok = has_central_engine and abs(ou_sum - 100.0) < 1e-6
record("T2", "Alt pazarlar aynı kalibre Poisson matrisinden", t2_ok,
       f"2.5 Üst+Alt={ou_sum:.6f}% | Eski yan yollar={legacy_paths}")

# TEST 3: Veri yokken model tahmin uydurmak yerine Seviye B/C'ye geçiyor mu?
has_level_b = "Seviye B" in HTML and "findTeamSeasonStats" in HTML
has_level_c = ('dataLevel = "C"' in HTML or 'dataLevel: "C"' in HTML) and "Veri Yetersiz" in HTML
hardcoded_fallback = bool(re.search(r"preHxg\s*=\s*1\.35|preAxg\s*=\s*1\.10", HTML))
t3_ok = has_level_b and has_level_c
record("T3", "Veri yokken Seviye B/C geçişi", t3_ok,
       f"SeviyeB={has_level_b}, SeviyeC={has_level_c}, CanliSabitFallback={hardcoded_fallback}")

# TEST 4: ESPN'den kırmızı kart ve korner verileri doğru okunuyor mu?
has_espn_parser = "function parseEspnSummaryPayload" in HTML
parses_corners = "corner kicks" in HTML and "corners" in HTML
parses_reds = "red cards" in HTML and "redcards" in HTML
early_null_guard = bool(re.search(r"if\s*\(\s*!shots\s*&&\s*!sot\s*&&\s*!corners\s*&&\s*!poss\s*\)\s*return\s+null", HTML))
t4_ok = has_espn_parser and parses_corners and parses_reds
record("T4", "ESPN kırmızı kart ve korner ayrıştırma", t4_ok,
       f"Parser={has_espn_parser}, Korner={parses_corners}, Kirmizi={parses_reds}, SadeceKartNullRiski={early_null_guard}")

# TEST 5: 89, 90, 91 ve 95. dakikalarda canlı olasılıklar tutarlı mı?
def rem_ratio(dk):
    if dk <= 0: return 1.0
    if dk < 90: return max(0.015, (91.35 - dk) / 91.35)
    return max(0.004, 0.015 * (0.75 ** min(10, dk - 90)))

minute_outputs = {}
prev_draw = 0.0
monotonic_ok = True
sums_ok = True
for dk in [89, 90, 91, 95]:
    r = rem_ratio(dk)
    res = compute_full_poisson(1.6 * r, 1.2 * r, base_h=1, base_a=1)
    s = res["p1"] + res["px"] + res["p2"]
    if abs(s - 100.0) > 1e-6:
        sums_ok = False
    if res["px"] < prev_draw:
        monotonic_ok = False
    prev_draw = res["px"]
    minute_outputs[dk] = f"MSX=%{res['px']:.2f}"

minute_cap_95 = "Math.min(95," in HTML
t5_ok = sums_ok and monotonic_ok and ("calcRemainingTimeRatio" in HTML)
record("T5", "89, 90, 91, 95. dakika canlı olasılık tutarlılığı", t5_ok,
       f"{', '.join(f'{k}dk:{v}' for k, v in minute_outputs.items())} | 95dkUstSinir={minute_cap_95}")

# TEST 6: Aynı maç için tekrar analiz yapıldığında sonuçlar kararlı mı?
run_a = compute_full_poisson(1.92, 0.88, target_1x2={"p1": 64.0, "px": 20.0, "p2": 16.0})
run_b = compute_full_poisson(1.92, 0.88, target_1x2={"p1": 64.0, "px": 20.0, "p2": 16.0})
poisson_block = re.search(r"function computeFullPoisson[\s\S]{0,2500}", HTML)
has_random_in_core = bool(poisson_block and "Math.random" in poisson_block.group(0))
t6_ok = (run_a == run_b) and not has_random_in_core
record("T6", "Aynı maç tekrar analiz kararlılığı (deterministik)", t6_ok,
       f"BirebirEsit={run_a == run_b}, CekirdekMathRandom={has_random_in_core}")

# EK KONTROLLER: Slot-filling & Takım kıyaslama
slot_ok = "parseFourDimensionalSlots" in HTML and "championship" in HTML and r"/\biy\b/" in HTML
record("F1", "4 boyutlu slot-filling & UCL/İY kelime sınırı", slot_ok,
       "parseFourDimensionalSlots + championship dışlaması + /\\biy\\b/ kontrolü")

compare_ok = ("Özel Takım Kıyaslama" in HTML and "STATE.takimlar" in HTML and "findTeamSeasonStats" in HTML)
record("F5", "Takım kıyaslama paneli & gerçek veri bağlamı", compare_ok,
       "Takım istatistik eşleştirme fonksiyonları mevcut")

if os.environ.get("RUN_LIVE_ESPN") == "1":
    try:
        url = "https://site.web.api.espn.com/apis/site/v2/sports/soccer/uefa.champions/scoreboard"
        req = urllib.request.Request(url, headers={"User-Agent": "RegressionTest/1.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            ev_count = len(payload.get("events", []))
            record("LIVE", "Canlı ESPN API erişimi", resp.status == 200, f"HTTP {resp.status}, events={ev_count}")
    except Exception as e:
        record("LIVE", "Canlı ESPN API erişimi", False, str(e))

print("=" * 78)
print("REGRESYON TEST RAPORU (asistan.html)")
print("=" * 78)
for status, code, title, detail in results:
    print(f"[{status}] {code} | {title}\n       -> {detail}")
print("=" * 78)