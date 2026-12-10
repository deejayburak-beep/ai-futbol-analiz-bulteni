import ast
import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from canli_toplayici import fetch_espn_summary_stats

CACHE_PATH = Path("espn_gecmis_istatistikler.json")
FIKSTUR_PATH = Path("lig_fiksturleri.json")
BULTEN_PATH = Path("gunluk_bulten.json")


def _load_league_map() -> dict:
    vt_txt = Path("veri_toplayici.py").read_text(encoding="utf-8", errors="ignore")
    m_map = re.search(r"(?:ESPN_)?LEAGUE_MAP\s*=\s*(\{.*?\})", vt_txt, flags=re.S)
    return ast.literal_eval(m_map.group(1)) if m_map else {}


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def _to_int(val):
    try:
        return int(float(val))
    except (TypeError, ValueError):
        return None


def main(max_per_team: int = 8):
    league_map = _load_league_map()
    fik = json.loads(FIKSTUR_PATH.read_text(encoding="utf-8")).get("fiksturler", {})

    cache = {}
    if CACHE_PATH.exists():
        try:
            cache = json.loads(CACHE_PATH.read_text(encoding="utf-8")).get("maclar", {})
        except Exception:
            cache = {}

    aktif_takimlar = set()
    aktif_ligler = set()
    if BULTEN_PATH.exists():
        bulten = json.loads(BULTEN_PATH.read_text(encoding="utf-8"))
        mac_listesi = bulten if isinstance(bulten, list) else bulten.get("maclar", [])
        for m in mac_listesi:
            if m.get("sport_key"):
                aktif_ligler.add(m["sport_key"])
            if m.get("ev_sahibi"):
                aktif_takimlar.add(_norm(m["ev_sahibi"]))
            if m.get("deplasman"):
                aktif_takimlar.add(_norm(m["deplasman"]))

    hedefler = {}
    for sk, maclar in fik.items():
        if aktif_ligler and sk not in aktif_ligler:
            continue
        slug = league_map.get(sk, "all")
        bitmis = [
            m for m in maclar
            if m.get("durum") == "post" and str(m.get("event_id", "")).isdigit()
        ]
        bitmis.sort(key=lambda x: x.get("ts", 0), reverse=True)

        takim_sayac = {}
        for m in bitmis:
            ev_n = _norm(m.get("ev_ad", ""))
            dep_n = _norm(m.get("dep_ad", ""))
            if aktif_takimlar and not (
                any(t in ev_n or ev_n in t for t in aktif_takimlar if t)
                or any(t in dep_n or dep_n in t for t in aktif_takimlar if t)
            ):
                continue
            if takim_sayac.get(ev_n, 0) >= max_per_team and takim_sayac.get(dep_n, 0) >= max_per_team:
                continue
            takim_sayac[ev_n] = takim_sayac.get(ev_n, 0) + 1
            takim_sayac[dep_n] = takim_sayac.get(dep_n, 0) + 1

            eid = str(m["event_id"])
            needs_raw = eid in cache and (not cache[eid].get("iy_skor") or "blocked_shots_home" not in cache[eid])
            if (eid not in cache or needs_raw) and eid not in hedefler:
                hedefler[eid] = (sk, slug, m)

    print(f"Onbellekte kayitli mac: {len(cache)} | Yeni cekilecek mac: {len(hedefler)}")

    def cek(item):
        eid, (sk, slug, m) = item
        st = fetch_espn_summary_stats(eid, slug)
        if not st:
            return eid, None
        stats_box = st.get("stats") or {}
        def _pair(key, idx):
            arr = stats_box.get(key)
            return _to_int(arr[idx]) if isinstance(arr, list) and len(arr) > idx else None

        ch = _to_int(st.get("corners_home"))
        ca = _to_int(st.get("corners_away"))
        yh = _to_int(st.get("yellow_cards_home"))
        ya = _to_int(st.get("yellow_cards_away"))
        rh = _to_int(st.get("red_cards_home"))
        ra = _to_int(st.get("red_cards_away"))
        ph = _to_int(st.get("possession_home"))
        pa = _to_int(st.get("possession_away"))
        sh = _to_int(st.get("shots_home"))
        sa = _to_int(st.get("shots_away"))
        soth = _to_int(st.get("shots_on_target_home"))
        sota = _to_int(st.get("shots_on_target_away"))
        fh = _to_int(st.get("fouls_home"))
        fa = _to_int(st.get("fouls_away"))
        ofsh = _pair("offsides", 0)
        ofsa = _pair("offsides", 1)
        svh = _pair("saves", 0)
        sva = _pair("saves", 1)
        psh = _pair("passes", 0)
        psa = _pair("passes", 1)
        blkh = _pair("blockedShots", 0)
        blka = _pair("blockedShots", 1)

        if all(v is None for v in (ch, ca, yh, ya, rh, ra, sh, sa, ph, pa)):
            return eid, None
        return eid, {
            "event_id": eid,
            "sport_key": sk,
            "tarih_saat": m.get("tarih_saat", ""),
            "home": m.get("ev_ad", ""),
            "away": m.get("dep_ad", ""),
            "hg": _to_int(m.get("ev_skor")),
            "ag": _to_int(m.get("dep_skor")),
            "iy_skor": st.get("iy_skor") or m.get("iy_skor") or "",
            "corners_home": ch,
            "corners_away": ca,
            "corners": (ch + ca) if (ch is not None and ca is not None) else None,
            "yellow_cards_home": yh,
            "yellow_cards_away": ya,
            "red_cards_home": rh,
            "red_cards_away": ra,
            "cards": (yh + ya) if (yh is not None and ya is not None) else None,
            "possession_home": ph,
            "possession_away": pa,
            "shots_home": sh,
            "shots_away": sa,
            "shots_on_target_home": soth,
            "shots_on_target_away": sota,
            "fouls_home": fh,
            "fouls_away": fa,
            "offsides_home": ofsh,
            "offsides_away": ofsa,
            "saves_home": svh,
            "saves_away": sva,
            "passes_home": psh,
            "passes_away": psa,
            "blocked_shots_home": blkh,
            "blocked_shots_away": blka,
        }

    eklenen = 0
    if hedefler:
        with ThreadPoolExecutor(max_workers=10) as ex:
            futures = [ex.submit(cek, item) for item in hedefler.items()]
            for fut in as_completed(futures):
                eid, rec = fut.result()
                if rec:
                    cache[eid] = rec
                    eklenen += 1

    out = {
        "meta": {
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "total_matches": len(cache),
            "source": "ESPN Match Summary (Corners & Cards)",
        },
        "maclar": cache,
    }
    CACHE_PATH.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Tamamlandi -> Yeni eklenen: {eklenen} | Toplam kayitli mac: {len(cache)}")


if __name__ == "__main__":
    main()


