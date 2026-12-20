import json
import os
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone, timedelta
from pathlib import Path

FIXTURES_PATH = Path("lig_fiksturleri.json")
ARSIV_PATH = Path("sezon_oran_arsivi.json")
CACHE_PATH = Path("espn_taranan_ids.json")
SEZON_BASLANGIC = "2026-07-01"


def american_to_decimal(val):
    if val is None:
        return None
    s = str(val).strip().upper()
    if s in ("", "NONE", "NULL", "N/A"):
        return None
    if s in ("EVEN", "EV"):
        return 2.00
    try:
        num = float(s.replace("+", ""))
    except Exception:
        return None
    if num == 0:
        return None
    if num > 0:
        dec = 1.0 + (num / 100.0)
    else:
        dec = 1.0 + (100.0 / abs(num))
    return round(dec, 2) if dec > 1.01 else None


def valid_1x2(o1, ox, o2):
    if not (o1 and ox and o2):
        return False
    if not (1.01 < o1 <= 100.0 and 1.01 < ox <= 100.0 and 1.01 < o2 <= 100.0):
        return False
    overround = (1.0 / o1) + (1.0 / ox) + (1.0 / o2)
    return 0.96 <= overround <= 1.28


def valid_ou(ou_over, ou_under):
    if not (ou_over and ou_under):
        return False
    if not (1.01 < ou_over <= 50.0 and 1.01 < ou_under <= 50.0):
        return False
    overround = (1.0 / ou_over) + (1.0 / ou_under)
    return 0.96 <= overround <= 1.28


def _clean_team(name):
    s = (name or "").strip().lower()
    s = re.sub(r"\b(fc|cf|sc|ac|as|fk|sk|bk|afc|cfc|st\.?|saint)\b", " ", s)
    s = re.sub(r"[^a-z0-9çğıöşü]", "", s)
    return s



SLUG_MAP = {
    "soccer_turkey_super_league": ("Türkiye", "Süper Lig"),
    "soccer_turkey_1_lig": ("Türkiye", "1. Lig"),
    "soccer_epl": ("İngiltere", "Premier League"),
    "soccer_efl_champ": ("İngiltere", "Championship"),
    "soccer_england_league1": ("İngiltere", "League One"),
    "soccer_england_league2": ("İngiltere", "League Two"),
    "soccer_fa_cup": ("İngiltere", "FA Cup"),
    "soccer_efl_cup": ("İngiltere", "EFL Cup"),
    "soccer_spain_la_liga": ("İspanya", "La Liga"),
    "soccer_spain_segunda_division": ("İspanya", "La Liga 2"),
    "soccer_spain_copa_del_rey": ("İspanya", "Copa del Rey"),
    "soccer_italy_serie_a": ("İtalya", "Serie A"),
    "soccer_italy_serie_b": ("İtalya", "Serie B"),
    "soccer_italy_coppa_italia": ("İtalya", "Coppa Italia"),
    "soccer_germany_bundesliga": ("Almanya", "Bundesliga"),
    "soccer_germany_bundesliga2": ("Almanya", "2. Bundesliga"),
    "soccer_germany_dfb_pokal": ("Almanya", "DFB-Pokal"),
    "soccer_france_ligue_one": ("Fransa", "Ligue 1"),
    "soccer_france_ligue_two": ("Fransa", "Ligue 2"),
    "soccer_france_coupe_de_france": ("Fransa", "Coupe de France"),
    "soccer_netherlands_eredivisie": ("Hollanda", "Eredivisie"),
    "soccer_portugal_primeira_liga": ("Portekiz", "Primeira Liga"),
    "soccer_belgium_first_div": ("Belçika", "Pro League"),
    "soccer_spl": ("İskoçya", "Premiership"),
    "soccer_scotland_premiership": ("İskoçya", "Premiership"),
    "soccer_greece_super_league": ("Yunanistan", "Super League"),
    "soccer_austria_bundesliga": ("Avusturya", "Bundesliga"),
    "soccer_switzerland_superleague": ("İsviçre", "Super League"),
    "soccer_denmark_superliga": ("Danimarka", "Superliga"),
    "soccer_norway_eliteserien": ("Norveç", "Eliteserien"),
    "soccer_sweden_allsvenskan": ("İsveç", "Allsvenskan"),
    "soccer_poland_ekstraklasa": ("Polonya", "Ekstraklasa"),
    "soccer_brazil_campeonato": ("Brezilya", "Série A"),
    "soccer_argentina_primera_division": ("Arjantin", "Primera División"),
    "soccer_usa_mls": ("ABD", "MLS"),
    "soccer_mexico_ligamx": ("Meksika", "Liga MX"),
    "soccer_japan_j_league": ("Japonya", "J1 League"),
    "soccer_korea_kleague1": ("Güney Kore", "K League 1"),
    "soccer_australia_aleague": ("Avustralya", "A-League"),
    "soccer_saudi_pro_league": ("Suudi Arabistan", "Pro League"),
    "soccer_uefa_champs_league": ("Avrupa", "UEFA Şampiyonlar Ligi"),
    "soccer_uefa_europa_league": ("Avrupa", "UEFA Avrupa Ligi"),
    "soccer_uefa_europa_conference_league": ("Avrupa", "UEFA Konferans Ligi"),
}

def normalize_ulke_lig(ulke, lig):
    u = (ulke or "").strip()
    l = (lig or "").strip()
    if l in SLUG_MAP:
        return SLUG_MAP[l]
    if l.startswith("soccer_"):
        parts = l.replace("soccer_", "").split("_")
        return (parts[0].capitalize(), " ".join(p.capitalize() for p in parts[1:]) or l)
    return (u or "Uluslararası", l)

def norm_key(tarih, ev, dep):
    return f"{tarih}|{_clean_team(ev)}|{_clean_team(dep)}"


def extract_strict_25_totals(pc_list, odds_list):
    ac_u25 = ac_a25 = kp_u25 = kp_a25 = None
    for item in (pc_list or []) + (odds_list or []):
        if not isinstance(item, dict):
            continue
        tot = item.get("total")
        if isinstance(tot, dict):
            ov = tot.get("over") or {}
            un = tot.get("under") or {}
            ov_line = str((ov.get("close") or {}).get("line") or (ov.get("open") or {}).get("line") or "").strip().lower()
            un_line = str((un.get("close") or {}).get("line") or (un.get("open") or {}).get("line") or "").strip().lower()
            if ov_line in ("o2.5", "2.5") and un_line in ("u2.5", "2.5"):
                c_ov = american_to_decimal((ov.get("close") or {}).get("odds"))
                c_un = american_to_decimal((un.get("close") or {}).get("odds"))
                o_ov = american_to_decimal((ov.get("open") or {}).get("odds")) or c_ov
                o_un = american_to_decimal((un.get("open") or {}).get("odds")) or c_un
                if valid_ou(c_ov, c_un) and valid_ou(o_ov, o_un):
                    kp_u25, kp_a25 = c_ov, c_un
                    ac_u25, ac_a25 = o_ov, o_un
                    return ac_u25, ac_a25, kp_u25, kp_a25

        ou_val = item.get("overUnder")
        try:
            if ou_val is not None and abs(float(ou_val) - 2.5) < 1e-6:
                c_ov = american_to_decimal(item.get("overOdds"))
                c_un = american_to_decimal(item.get("underOdds"))
                if valid_ou(c_ov, c_un):
                    return c_ov, c_un, c_ov, c_un
        except Exception:
            pass
    return None, None, None, None


def fetch_event_record(item):
    eid, lig_slug, lig_ad, ulke_ad, m = item
    tarih_saat = (m.get("tarih_saat") or "").strip()
    tarih_iso = tarih_saat.split(" ")[0] if tarih_saat else ""
    if not tarih_iso or tarih_iso < SEZON_BASLANGIC:
        return eid, False

    url = f"https://site.web.api.espn.com/apis/site/v2/sports/soccer/all/summary?event={eid}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=12) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return eid, None

    pc = data.get("pickcenter") or []
    odds_list = data.get("odds") or []
    if not pc and not odds_list:
        return eid, False

    ac_ms1 = ac_msx = ac_ms2 = kp_ms1 = kp_msx = kp_ms2 = None
    for src in pc + odds_list:
        if not isinstance(src, dict):
            continue
        ml = src.get("moneyline")
        if isinstance(ml, dict):
            h_obj = ml.get("home") or {}
            d_obj = ml.get("draw") or {}
            a_obj = ml.get("away") or {}
            c1 = american_to_decimal((h_obj.get("close") or {}).get("odds"))
            cx = american_to_decimal((d_obj.get("close") or {}).get("odds"))
            c2 = american_to_decimal((a_obj.get("close") or {}).get("odds"))
            o1 = american_to_decimal((h_obj.get("open") or {}).get("odds")) or c1
            ox = american_to_decimal((d_obj.get("open") or {}).get("odds")) or cx
            o2 = american_to_decimal((a_obj.get("open") or {}).get("odds")) or c2
            if valid_1x2(c1, cx, c2) and valid_1x2(o1, ox, o2):
                kp_ms1, kp_msx, kp_ms2 = c1, cx, c2
                ac_ms1, ac_msx, ac_ms2 = o1, ox, o2
                break

        hto = src.get("homeTeamOdds") or {}
        dto = src.get("drawOdds") or {}
        ato = src.get("awayTeamOdds") or {}
        c1 = american_to_decimal(hto.get("moneyLine"))
        cx = american_to_decimal(dto.get("moneyLine"))
        c2 = american_to_decimal(ato.get("moneyLine"))
        if valid_1x2(c1, cx, c2):
            kp_ms1, kp_msx, kp_ms2 = c1, cx, c2
            ac_ms1, ac_msx, ac_ms2 = c1, cx, c2
            break

    if not valid_1x2(kp_ms1, kp_msx, kp_ms2):
        return eid, False

    ac_u25, ac_a25, kp_u25, kp_a25 = extract_strict_25_totals(pc, odds_list)

    comp = (data.get("header") or {}).get("competitions", [{}])[0]
    competitors = comp.get("competitors") or []
    home_c = next((c for c in competitors if c.get("homeAway") == "home"), {})
    away_c = next((c for c in competitors if c.get("homeAway") == "away"), {})

    try:
        fthg = int(str(home_c.get("score") if home_c.get("score") is not None else m.get("ev_skor")).strip())
        ftag = int(str(away_c.get("score") if away_c.get("score") is not None else m.get("dep_skor")).strip())
    except Exception:
        return eid, False

    h_ls = home_c.get("linescores") or []
    a_ls = away_c.get("linescores") or []
    iy_skor = "-"
    ikinci_yari_skor = "-"
    iy_sonuc = "-"
    iy_05_ust = None
    if len(h_ls) >= 1 and len(a_ls) >= 1:
        try:
            hthg = int(float(str(h_ls[0].get("displayValue", h_ls[0].get("value"))).strip()))
            htag = int(float(str(a_ls[0].get("displayValue", a_ls[0].get("value"))).strip()))
            if 0 <= hthg <= fthg and 0 <= htag <= ftag:
                iy_skor = f"{hthg}:{htag}"
                ikinci_yari_skor = f"{fthg - hthg}:{ftag - htag}"
                iy_sonuc = "Ev" if hthg > htag else ("Deplasman" if htag > hthg else "Beraberlik")
                iy_05_ust = (hthg + htag) >= 1
        except Exception:
            pass

    saat = tarih_saat.split(" ")[1] if " " in tarih_saat else ""
    ev_ad = (m.get("ev_ad") or (home_c.get("team") or {}).get("displayName") or "").strip()
    dep_ad = (m.get("dep_ad") or (away_c.get("team") or {}).get("displayName") or "").strip()
    ms_sonuc = "Ev" if fthg > ftag else ("Deplasman" if ftag > fthg else "Beraberlik")

    rec = {
        "id": f"espn_{eid}",
        "sezon": "2026-2027",
        "lig": normalize_ulke_lig(ulke_ad, lig_ad)[1],
        "ulke": normalize_ulke_lig(ulke_ad, lig_ad)[0],
        "tarih": tarih_iso,
        "saat": saat,
        "tarih_saat": tarih_saat,
        "ev": ev_ad,
        "dep": dep_ad,
        "iy_skor": iy_skor,
        "ikinci_yari_skor": ikinci_yari_skor,
        "ms_skor": f"{fthg}:{ftag}",
        "iy_sonuc": iy_sonuc,
        "ms_sonuc": ms_sonuc,
        "iy_05_ust": iy_05_ust,
        "ms_25_ust": (fthg + ftag) >= 3,
        "kg_var": (fthg >= 1 and ftag >= 1),
        "acilis": {
            "ms1": ac_ms1,
            "msx": ac_msx,
            "ms2": ac_ms2,
            "ust25": ac_u25,
            "alt25": ac_a25,
        },
        "kapanis": {
            "ms1": kp_ms1,
            "msx": kp_msx,
            "ms2": kp_ms2,
            "ust25": kp_u25,
            "alt25": kp_a25,
        },
    }
    return eid, rec


def main():
    if not FIXTURES_PATH.exists():
        print("[UYARI] lig_fiksturleri.json bulunamadi.")
        return

    fx = json.loads(FIXTURES_PATH.read_text(encoding="utf-8"))
    lig_meta = {}
    for item in (fx.get("ligler") or []):
        if isinstance(item, dict):
            slug = item.get("slug") or item.get("kod") or item.get("id")
            if slug:
                lig_meta[slug] = (
                    item.get("ad") or item.get("name") or slug,
                    item.get("ulke") or item.get("country") or "Uluslararası",
                )

    mevcut_map = {}
    dedup_index = set()
    if ARSIV_PATH.exists():
        try:
            old = json.loads(ARSIV_PATH.read_text(encoding="utf-8"))
            for m in (old.get("maclar") or []):
                mid = m.get("id")
                if mid:
                    mevcut_map[mid] = m
                dedup_index.add(norm_key(m.get("tarih", ""), m.get("ev", ""), m.get("dep", "")))
        except Exception:
            pass

    taranan = set()
    if CACHE_PATH.exists():
        try:
            taranan = set(json.loads(CACHE_PATH.read_text(encoding="utf-8")))
        except Exception:
            pass

    adaylar = []
    for lig_slug, maclar in (fx.get("fiksturler") or {}).items():
        if not isinstance(maclar, list):
            continue
        lig_ad, ulke_ad = lig_meta.get(lig_slug, (lig_slug, "Uluslararası"))
        for m in maclar:
            if not isinstance(m, dict) or m.get("durum") != "post":
                continue
            eid = str(m.get("event_id") or "").strip()
            tarih_iso = (m.get("tarih_saat") or "").split(" ")[0]
            if not eid or tarih_iso < SEZON_BASLANGIC:
                continue
            if eid in taranan or f"espn_{eid}" in mevcut_map:
                continue
            if norm_key(tarih_iso, m.get("ev_ad", ""), m.get("dep_ad", "")) in dedup_index:
                taranan.add(eid)
                continue
            adaylar.append((eid, lig_slug, lig_ad, ulke_ad, m))

    baslangic_sayisi = len(mevcut_map)
    if not adaylar:
        print(f"[BILGI] 2026-2027 sezonunda taranacak yeni bitmis mac yok. Toplam havuz: {baslangic_sayisi} mac.")
        return

    print(f"[BILGI] 2026-2027 sezonundan {len(adaylar)} yeni bitmis mac sıkı oran dogrulamasiyla taraniyor...")
    eklenen = 0
    tamamlanan = 0

    with ThreadPoolExecutor(max_workers=12) as pool:
        futures = [pool.submit(fetch_event_record, item) for item in adaylar]
        for fut in as_completed(futures):
            tamamlanan += 1
            eid, res = fut.result()
            if res is not None:
                taranan.add(eid)
            if isinstance(res, dict):
                dkey = norm_key(res["tarih"], res["ev"], res["dep"])
                if dkey not in dedup_index:
                    if not res.get("ms_skor") or ":" not in str(res.get("ms_skor")):
                        continue
                    mevcut_map[res["id"]] = res
                    dedup_index.add(dkey)
                continue
            eklenen += 1
            if tamamlanan % 500 == 0 or tamamlanan == len(adaylar):
                print(f"  Ilerleme: {tamamlanan}/{len(adaylar)} | Dogrulanmis yeni oranli mac: +{eklenen}")

    CACHE_PATH.write_text(json.dumps(sorted(taranan), ensure_ascii=False), encoding="utf-8")

    if eklenen > 0:
        tum_maclar = sorted(mevcut_map.values(), key=lambda x: x.get("tarih_saat") or "", reverse=True)
        now_tr = datetime.now(timezone(timedelta(hours=3))).strftime("%Y-%m-%d %H:%M")
        payload = {
            "guncelleme": now_tr,
            "sezon": "2026-2027",
            "toplam_mac": len(tum_maclar),
            "maclar": tum_maclar,
        }
        tmp_path = ARSIV_PATH.with_suffix(".json.tmp")
        tmp_path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        os.replace(tmp_path, ARSIV_PATH)

    print(f"[TAMAMLANDI] Onceki: {baslangic_sayisi} | Eklenen 2026-2027 mac: +{eklenen} | Toplam havuz: {len(mevcut_map)} mac.")


if __name__ == "__main__":
    main()
