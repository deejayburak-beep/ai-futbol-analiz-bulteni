import json
from datetime import datetime, timezone, timedelta
from pathlib import Path

SPORT_TO_COUNTRY = {
    "turkey": "Türkiye",
    "england": "İngiltere",
    "spain": "İspanya",
    "germany": "Almanya",
    "italy": "İtalya",
    "france": "Fransa",
    "netherlands": "Hollanda",
    "portugal": "Portekiz",
    "belgium": "Belçika",
    "greece": "Yunanistan",
    "scotland": "İskoçya",
    "uefa": "Avrupa",
}

def ulke_bul(sport_key, lig):
    sk = (sport_key or "").lower()
    for k, v in SPORT_TO_COUNTRY.items():
        if k in sk:
            return v
    if "Süper Lig" in (lig or ""):
        return "Türkiye"
    return "Uluslararası"

def parse_skor_pair(s):
    if not s or not isinstance(s, str):
        return None, None
    sep = ":" if ":" in s else ("-" if "-" in s else None)
    if not sep:
        return None, None
    parts = s.strip().split(sep)
    if len(parts) != 2:
        return None, None
    try:
        return int(parts[0].strip()), int(parts[1].strip())
    except Exception:
        return None, None

def norm_odds(od):
    if not isinstance(od, dict):
        return None
    def f(k):
        v = od.get(k)
        try:
            fv = float(v)
            return round(fv, 2) if fv > 1.0 else None
        except Exception:
            return None
    ms1 = f("MS1") or f("ms1")
    msx = f("MSX") or f("msx")
    ms2 = f("MS2") or f("ms2")
    ust25 = f("Over_2_5") or f("ust25")
    alt25 = f("Under_2_5") or f("alt25")
    if not (ms1 and msx and ms2):
        return None
    return {"ms1": ms1, "msx": msx, "ms2": ms2, "ust25": ust25, "alt25": alt25}

def main():
    arsiv_path = Path("sezon_oran_arsivi.json")
    mevcut_map = {}
    if arsiv_path.exists():
        try:
            old = json.loads(arsiv_path.read_text(encoding="utf-8"))
            for m in (old.get("maclar") or []):
                if m.get("id"):
                    mevcut_map[m["id"]] = m
        except Exception:
            pass

    # Tahmin kaydindan varsa ilk/son oranlari topla
    tk_map = {}
    tk_path = Path("tahmin_kaydi.json")
    if tk_path.exists():
        try:
            tk = json.loads(tk_path.read_text(encoding="utf-8"))
            items = tk.values() if isinstance(tk, dict) else (tk if isinstance(tk, list) else [])
            for item in items:
                if isinstance(item, dict) and item.get("id"):
                    tk_map[item["id"]] = item
        except Exception:
            pass

    # Gunluk bultendeki henuz baslamamis maclarin acilis/kapanis oranlarini izle
    acilis_izleme = {}
    for mid, m in mevcut_map.items():
        if m.get("acilis"):
            acilis_izleme[mid] = m["acilis"]

    gb_path = Path("gunluk_bulten.json")
    if gb_path.exists():
        try:
            gb = json.loads(gb_path.read_text(encoding="utf-8"))
            for m in (gb if isinstance(gb, list) else []):
                mid = m.get("id")
                od = norm_odds((m.get("analiz") or {}).get("odds"))
                if mid and od:
                    if mid not in acilis_izleme:
                        acilis_izleme[mid] = od
                    # Gecici izleme kaydini sakla
                    if mid in mevcut_map:
                        mevcut_map[mid]["kapanis"] = od
        except Exception:
            pass

    # Gecmis analizlerdeki bitmis maclari isle
    ga_path = Path("gecmis_analizler.json")
    if ga_path.exists():
        ga = json.loads(ga_path.read_text(encoding="utf-8"))
        for m in ga:
            mid = m.get("id")
            ev = (m.get("ev_sahibi") or "").strip()
            dep = (m.get("deplasman") or "").strip()
            if not (mid and ev and dep):
                continue

            try:
                fthg = int(str(m.get("ev_skor")).strip())
                ftag = int(str(m.get("dep_skor")).strip())
            except Exception:
                continue

            onceki = mevcut_map.get(mid) or {}
            onceki_acilis = norm_odds(onceki.get("acilis"))
            onceki_kapanis = norm_odds(onceki.get("kapanis"))
            od_son = norm_odds((m.get("analiz") or {}).get("odds")) or onceki_kapanis
            tk_item = tk_map.get(mid) or {}
            od_ilk = (
                onceki_acilis
                or norm_odds((tk_item.get("analiz") or {}).get("odds"))
                or norm_odds(acilis_izleme.get(mid))
                or od_son
            )
            if not od_son and not od_ilk:
                continue

            acilis_od = od_ilk or od_son
            kapanis_od = od_son or acilis_od

            hthg, htag = parse_skor_pair(m.get("iy_skor"))
            shhg = (fthg - hthg) if hthg is not None else None
            shtg = (ftag - htag) if htag is not None else None

            iy_sonuc = ("Ev" if hthg > htag else ("Deplasman" if htag > hthg else "Beraberlik")) if (hthg is not None and htag is not None) else "-"
            ms_sonuc = "Ev" if fthg > ftag else ("Deplasman" if ftag > fthg else "Beraberlik")
            ts = (m.get("tarih_saat") or "").strip()
            tarih_str = ts.split(" ")[0] if " " in ts else ts
            saat_str = ts.split(" ")[1] if " " in ts else ""

            mevcut_map[mid] = {
                "id": mid,
                "sezon": "2026-2027",
                "lig": (m.get("lig") or "").strip(),
                "ulke": ulke_bul(m.get("sport_key"), m.get("lig")),
                "tarih": tarih_str,
                "saat": saat_str,
                "tarih_saat": ts,
                "ev": ev,
                "dep": dep,
                "iy_skor": f"{hthg}:{htag}" if hthg is not None else "-",
                "ikinci_yari_skor": f"{shhg}:{shtg}" if shhg is not None else "-",
                "ms_skor": f"{fthg}:{ftag}",
                "iy_sonuc": iy_sonuc,
                "ms_sonuc": ms_sonuc,
                "iy_05_ust": (hthg + htag >= 1) if (hthg is not None and htag is not None) else None,
                "ms_25_ust": (fthg + ftag >= 3),
                "kg_var": (fthg >= 1 and ftag >= 1),
                "acilis": acilis_od,
                "kapanis": kapanis_od,
            }

    tum_maclar = sorted(mevcut_map.values(), key=lambda x: x.get("tarih_saat") or "", reverse=True)
    now_tr = datetime.now(timezone(timedelta(hours=3))).strftime("%Y-%m-%d %H:%M")
    payload = {
        "guncelleme": now_tr,
        "sezon": "2026-2027",
        "toplam_mac": len(tum_maclar),
        "maclar": tum_maclar,
    }
    arsiv_path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"[OK] sezon_oran_arsivi.json olusturuldu -> Toplam {len(tum_maclar)} oranli mac.", flush=True)

if __name__ == "__main__":
    main()
