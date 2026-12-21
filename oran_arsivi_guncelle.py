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


def _norm_team_key(s):
    tr_map = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    t = str(s or "").translate(tr_map).lower()
    t = "".join(ch if ch.isalnum() else " " for ch in t)
    aliases = {
        "man": "manchester", "utd": "united", "st": "saint",
        "spurs": "tottenham", "wolves": "wolverhampton",
        "brighton": "brighton", "hove": "albion",
    }
    stop = {
        "fc", "cf", "sc", "afc", "fk", "sk", "ac", "as", "ss", "sv",
        "vfb", "tsv", "city", "town", "united", "albion", "hotspur",
        "rotterdam", "eindhoven", "alkmaar", "amsterdam", "1", "1846", "1899", "1904", "1909",
    }
    toks = [aliases.get(w, w) for w in t.split() if len(w) > 1]
    core = [w for w in toks if w not in stop]
    return " ".join(core if core else toks)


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

    tz_tr = timezone(timedelta(hours=3))
    now_tr_dt = datetime.now(tz_tr)

    def _parse_tr_kickoff(ts_raw):
        s = str(ts_raw or "").strip()
        if not s:
            return None
        for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M"):
            try:
                return datetime.strptime(s[:16] if fmt.endswith("%M") else s[:19], fmt).replace(tzinfo=tz_tr)
            except Exception:
                continue
        return None

    def _is_inplay_outlier(open_d, cur_d):
        if not (isinstance(open_d, dict) and isinstance(cur_d, dict)):
            return False
        for k in ("ms1", "msx", "ms2", "ust25", "alt25"):
            o_v = open_d.get(k)
            c_v = cur_d.get(k)
            if o_v and c_v and o_v > 1.05 and c_v > 1.01:
                if (abs(c_v - o_v) / o_v) * 100.0 >= 35.0:
                    return True
        return False

    acilis_izleme = {}
    pair_acilis = {}
    pair_kapanis = {}
    for mid, m in mevcut_map.items():
        m_date = str(m.get("tarih") or (m.get("tarih_saat") or "").split(" ")[0]).strip()
        pk = (m_date, _norm_team_key(m.get("ev")), _norm_team_key(m.get("dep")))
        ac = m.get("acilis")
        kp = m.get("kapanis")
        if ac and kp and _is_inplay_outlier(ac, kp):
            kp = ac
            m["kapanis"] = ac
        has_diff = bool(ac and kp and ac != kp)
        if ac:
            if mid not in acilis_izleme or has_diff:
                acilis_izleme[mid] = ac
            if pk[0] and pk[1] and pk[2] and (pk not in pair_acilis or has_diff):
                pair_acilis[pk] = ac
        if kp and pk[0] and pk[1] and pk[2] and (pk not in pair_kapanis or has_diff):
            pair_kapanis[pk] = kp

    market_meta = [
        ("ms1", "MS1", "MS1"),
        ("msx", "MSX", "MSX"),
        ("ms2", "MS2", "MS2"),
        ("ust25", "2.5 Üst", "Over_2_5"),
        ("alt25", "2.5 Alt", "Under_2_5"),
    ]

    gb_path = Path("gunluk_bulten.json")
    if gb_path.exists():
        try:
            gb_raw = json.loads(gb_path.read_text(encoding="utf-8"))
            gb_list = gb_raw if isinstance(gb_raw, list) else (gb_raw.get("maclar") if isinstance(gb_raw, dict) else [])
            gb_changed = False
            for m in (gb_list or []):
                if not isinstance(m, dict):
                    continue
                mid = m.get("id")
                an = m.get("analiz") if isinstance(m.get("analiz"), dict) else {}
                probs = an.get("probabilities") if isinstance(an.get("probabilities"), dict) else {}
                od = norm_odds(an.get("odds") or m.get("odds"))
                if not (mid and od):
                    continue

                ts_b = (m.get("tarih_saat") or "").strip()
                m_date = str(m.get("tarih") or (ts_b.split(" ")[0] if " " in ts_b else ts_b)).strip()
                ko_dt = _parse_tr_kickoff(ts_b)
                durum = str(m.get("durum") or "pre").lower().strip()
                started = (durum != "pre") or (ko_dt is not None and now_tr_dt >= ko_dt)
                in_closing_window = (not started) and (ko_dt is not None and 0 <= (ko_dt - now_tr_dt).total_seconds() <= 1800)

                pk = (m_date, _norm_team_key(m.get("ev_sahibi")), _norm_team_key(m.get("deplasman")))
                tk_item = tk_map.get(mid) or {}
                tk_od = norm_odds((tk_item.get("analiz") or {}).get("odds"))
                cand_id = acilis_izleme.get(mid)
                cand_pk = pair_acilis.get(pk)
                if cand_id and cand_id != od:
                    open_od = cand_id
                elif cand_pk and cand_pk != od:
                    open_od = cand_pk
                elif tk_od and tk_od != od:
                    open_od = tk_od
                else:
                    open_od = cand_id or cand_pk or tk_od or od
                if mid not in acilis_izleme:
                    acilis_izleme[mid] = open_od
                if pk[0] and pk[1] and pk[2] and pk not in pair_acilis:
                    pair_acilis[pk] = open_od

                prev_rec = mevcut_map.get(mid) or {}
                prev_kap = norm_odds(prev_rec.get("kapanis"))
                prev_locked = bool(prev_rec.get("kapanis_kilitli"))
                arch_kap = prev_kap or pair_kapanis.get(pk) or {}

                # Mac basladiysa canli oranla kapanisi ezme; son 30 dk icindeyse kapanisi kilitle
                if started:
                    if prev_kap and not _is_inplay_outlier(open_od, prev_kap):
                        close_od = prev_kap
                    elif not _is_inplay_outlier(open_od, od):
                        close_od = od
                    else:
                        close_od = open_od
                    is_locked = True
                elif prev_locked and prev_kap:
                    close_od = prev_kap
                    is_locked = True
                else:
                    close_od = od
                    is_locked = in_closing_window

                if mid in mevcut_map:
                    mevcut_map[mid]["acilis"] = open_od
                    mevcut_map[mid]["kapanis"] = close_od
                    if is_locked:
                        mevcut_map[mid]["kapanis_kilitli"] = True
                else:
                    mevcut_map[mid] = {
                        "id": mid,
                        "sezon": "2026-2027",
                        "lig": (m.get("lig") or "").strip(),
                        "ulke": ulke_bul(m.get("sport_key"), m.get("lig")),
                        "tarih": ts_b.split(" ")[0] if " " in ts_b else ts_b,
                        "saat": ts_b.split(" ")[1] if " " in ts_b else "",
                        "tarih_saat": ts_b,
                        "ev": (m.get("ev_sahibi") or "").strip(),
                        "dep": (m.get("deplasman") or "").strip(),
                        "acilis": open_od,
                        "kapanis": close_od,
                        "kapanis_kilitli": is_locked,
                    }

                drops = []
                for k_norm, label_tr, prob_key in market_meta:
                    o_val = open_od.get(k_norm)
                    c_val = close_od.get(k_norm)
                    if o_val and c_val and abs(o_val - c_val) < 0.001 and arch_kap.get(k_norm) and not _is_inplay_outlier(open_od, arch_kap):
                        c_val = arch_kap.get(k_norm)
                    if o_val and c_val and o_val > 1.05 and c_val > 1.01 and abs(c_val - o_val) >= 0.01:
                        chg_pct = (abs(c_val - o_val) / o_val) * 100.0
                        if chg_pct >= 6.5:
                            yon = "dusus" if c_val < o_val else "yukselis"
                            m_prob = round(float(probs.get(prob_key) or 0), 1)
                            drops.append({
                                "pazar": label_tr,
                                "yon": yon,
                                "acilis": round(o_val, 2),
                                "guncel": round(c_val, 2),
                                "dusus_yuzde": round(chg_pct, 1),
                                "degisim_yuzde": round(chg_pct, 1),
                                "model_olasilik": m_prob,
                                "model_uyumlu": bool(m_prob >= 45.0),
                            })
                drops.sort(key=lambda x: -x["dusus_yuzde"])
                if m.get("oran_baskisi") != drops:
                    m["oran_baskisi"] = drops
                    gb_changed = True
            if gb_changed:
                gb_path.write_text(json.dumps(gb_raw, ensure_ascii=False, indent=2), encoding="utf-8")
                print("[OK] gunluk_bulten.json: oran_baskisi verileri guncellendi", flush=True)
        except Exception as e:
            print(f"[UYARI] gunluk_bulten oran baskisi islenemedi: {e}", flush=True)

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




def sync_finished_scores_from_bulten():
    import json
    from pathlib import Path
    arsiv_path = Path("sezon_oran_arsivi.json")
    bulten_path = Path("gunluk_bulten.json")
    if not arsiv_path.exists() or not bulten_path.exists():
        return
    arsiv_obj = json.loads(arsiv_path.read_text(encoding="utf-8"))
    maclar = arsiv_obj.get("maclar") if isinstance(arsiv_obj, dict) else None
    if not isinstance(maclar, list):
        return
    gb_raw = json.loads(bulten_path.read_text(encoding="utf-8"))
    gb_list = gb_raw if isinstance(gb_raw, list) else (gb_raw.get("maclar") or [])

    post_by_id = {}
    post_by_key = {}
    for bm in gb_list:
        if str(bm.get("durum") or "").lower() != "post":
            continue
        ev_s, dep_s = bm.get("ev_skor"), bm.get("dep_skor")
        if ev_s is None or dep_s is None:
            continue
        try:
            h, a = int(ev_s), int(dep_s)
        except Exception:
            continue
        mid = str(bm.get("id") or "").strip()
        if mid:
            post_by_id[mid] = (h, a, bm)
        t_str = str(bm.get("tarih") or str(bm.get("tarih_saat") or "")[:10]).strip()
        k_tuple = (t_str, (bm.get("ev_sahibi") or "").strip().lower(), (bm.get("deplasman") or "").strip().lower())
        if all(k_tuple):
            post_by_key[k_tuple] = (h, a, bm)

    updated = 0
    for am in maclar:
        if am.get("ms_skor"):
            continue
        hit = post_by_id.get(str(am.get("id") or "").strip())
        if not hit:
            k_tuple = (str(am.get("tarih") or "").strip(), (am.get("ev") or "").strip().lower(), (am.get("dep") or "").strip().lower())
            hit = post_by_key.get(k_tuple)
        if not hit:
            continue
        h, a, bm = hit
        am["ms_skor"] = f"{h}:{a}"
        am["ms_sonuc"] = "Ev" if h > a else ("Deplasman" if a > h else "Beraberlik")
        am["ms_25_ust"] = bool((h + a) > 2.5)
        am["kg_var"] = bool(h > 0 and a > 0)

        iy_raw = str(bm.get("iy_skor") or "").strip()
        if iy_raw and (":" in iy_raw or "-" in iy_raw):
            sp = iy_raw.split(":") if ":" in iy_raw else iy_raw.split("-")
            if len(sp) == 2 and sp[0].strip().isdigit() and sp[1].strip().isdigit():
                ih, ia = int(sp[0].strip()), int(sp[1].strip())
                am["iy_skor"] = f"{ih}:{ia}"
                am["ikinci_yari_skor"] = f"{max(0, h - ih)}:{max(0, a - ia)}"
                am["iy_sonuc"] = "Ev" if ih > ia else ("Deplasman" if ia > ih else "Beraberlik")
                am["iy_05_ust"] = bool((ih + ia) > 0.5)
        updated += 1

    if updated > 0:
        arsiv_path.write_text(json.dumps(arsiv_obj, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[OK] sezon_oran_arsivi.json: {updated} arsiv macinin final skoru gunluk_bulten.json uzerinden islendi", flush=True)


if __name__ == "__main__":
    main()
    sync_finished_scores_from_bulten()
