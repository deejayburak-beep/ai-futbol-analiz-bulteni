import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import urlopen, Request

BASE_DIR = Path(__file__).resolve().parent
FX_PATH = BASE_DIR / "lig_fiksturleri.json"
ST_PATH = BASE_DIR / "lig_puan_durumlari.json"
KAT_PATH = BASE_DIR / "api_futbol_katalogu.json"


def get_json(url: str):
    req = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def to_int(val, default=0):
    if val is None or val == "":
        return default
    try:
        return int(round(float(str(val).replace("+", "").strip())))
    except Exception:
        return default


def extract_code_map(puanlar, kat_doc):
    code_map = {}
    if isinstance(puanlar, dict):
        for k, v in puanlar.items():
            if isinstance(v, dict):
                c = (v.get("lig_bilgisi") or {}).get("espn_code") or v.get("espn_code") or ""
                if c:
                    code_map[k] = str(c).strip()

    kat_items = []
    if isinstance(kat_doc, list):
        kat_items = kat_doc
    elif isinstance(kat_doc, dict):
        raw_l = kat_doc.get("ligler")
        if isinstance(raw_l, list):
            kat_items = raw_l
        elif isinstance(raw_l, dict):
            for k, v in raw_l.items():
                if isinstance(v, dict):
                    kat_items.append({"key": k, **v})
        else:
            for k, v in kat_doc.items():
                if isinstance(v, dict):
                    kat_items.append({"key": k, **v})

    for item in kat_items:
        if not isinstance(item, dict):
            continue
        k = item.get("key") or item.get("lig_key") or item.get("id") or item.get("slug") or ""
        c = item.get("espn_code") or (item.get("lig_bilgisi") or {}).get("espn_code") or ""
        if k and c and k not in code_map:
            code_map[str(k).strip()] = str(c).strip()
    return code_map




def build_league_statistics(code_map, fiksturler, now_utc):
    from concurrent.futures import ThreadPoolExecutor, as_completed

    espn_hist_path = BASE_DIR / "espn_gecmis_istatistikler.json"
    espn_maclar = []
    if espn_hist_path.exists():
        try:
            raw_h = json.loads(espn_hist_path.read_text(encoding="utf-8")).get("maclar", {})
            espn_maclar = list(raw_h.values()) if isinstance(raw_h, dict) else (raw_h if isinstance(raw_h, list) else [])
        except Exception:
            espn_maclar = []

    hist_by_league = {}
    for em in espn_maclar:
        if isinstance(em, dict) and em.get("sport_key"):
            hist_by_league.setdefault(str(em["sport_key"]).strip(), []).append(em)

    def _int_or_none(v):
        if v is None or isinstance(v, bool):
            return None
        s = str(v).strip()
        if not s or s in {"-", "—", "N/A", "null", "None"}:
            return None
        try:
            return int(round(float(s)))
        except ValueError:
            return None

    def _parse_leaders(stat_obj, limit=12):
        out = []
        for idx, item in enumerate((stat_obj.get("leaders") or [])[:limit], 1):
            ath = item.get("athlete") or {}
            tm = item.get("team") or ath.get("team") or {}
            val_raw = item.get("value") if item.get("value") is not None else item.get("displayValue")
            try:
                val_num = int(val_raw) if float(val_raw).is_integer() else round(float(val_raw), 1)
            except Exception:
                val_num = item.get("displayValue") or 0
            logos = tm.get("logos") or []
            logo_url = tm.get("logo") or (logos[0].get("href") if logos and isinstance(logos[0], dict) else "")
            if not logo_url and tm.get("id"):
                logo_url = f"https://a.espncdn.com/i/teamlogos/soccer/500/{tm['id']}.png"
            out.append({
                "sira": idx,
                "oyuncu": ath.get("displayName") or ath.get("shortName") or ath.get("name") or "",
                "takim": tm.get("displayName") or tm.get("shortDisplayName") or tm.get("name") or "",
                "takim_logo": logo_url,
                "deger": val_num,
            })
        return out

    def _fetch_espn_leaders(item_pair):
        l_key, e_code = item_pair
        gk, ak = [], []
        try:
            req = Request(
                f"https://site.api.espn.com/apis/site/v2/sports/soccer/{e_code}/statistics",
                headers={"User-Agent": "Mozilla/5.0"}
            )
            with urlopen(req, timeout=5) as resp:
                st_api = json.loads(resp.read().decode("utf-8"))
            for block in (st_api.get("stats") or st_api.get("leaders") or []):
                bname = str(block.get("name") or "").lower()
                if "goal" in bname and not gk:
                    gk = _parse_leaders(block, 12)
                elif "assist" in bname and not ak:
                    ak = _parse_leaders(block, 12)
        except Exception:
            pass
        return l_key, gk, ak

    leaders_map = {}
    with ThreadPoolExecutor(max_workers=12) as pool:
        futs = [pool.submit(_fetch_espn_leaders, kv) for kv in code_map.items()]
        for fut in as_completed(futs):
            try:
                lk, gk, ak = fut.result()
                leaders_map[lk] = (gk, ak)
            except Exception:
                pass

    lig_stats = {}
    for lig_key, espn_code in code_map.items():
        gol_kralligi, asist_kralligi = leaders_map.get(lig_key, ([], []))

        dedup_matches = {}
        for em in hist_by_league.get(lig_key, []):
            hg = _int_or_none(em.get("hg"))
            ag = _int_or_none(em.get("ag"))
            if hg is None or ag is None or hg < 0 or ag < 0:
                continue
            eid = str(em.get("event_id") or "").strip()
            key = f"id:{eid}" if eid else f"m:{str(em.get('tarih_saat') or '')[:10]}|{str(em.get('home') or '').lower()}|{str(em.get('away') or '').lower()}"
            dedup_matches[key] = {
                "hg": hg,
                "ag": ag,
                "iy_skor": str(em.get("iy_skor") or "").strip(),
                "corners_h": _int_or_none(em.get("corners_home")),
                "corners_a": _int_or_none(em.get("corners_away")),
                "yc_h": _int_or_none(em.get("yellow_cards_home")),
                "yc_a": _int_or_none(em.get("yellow_cards_away")),
                "shots_h": _int_or_none(em.get("shots_home")),
                "shots_a": _int_or_none(em.get("shots_away")),
                "sot_h": _int_or_none(em.get("shots_on_target_home")),
                "sot_a": _int_or_none(em.get("shots_on_target_away")),
            }

        for fm in (fiksturler.get(lig_key) or []):
            if str(fm.get("durum") or "").lower() != "post":
                continue
            hg = _int_or_none(fm.get("ev_skor"))
            ag = _int_or_none(fm.get("dep_skor"))
            if hg is None or ag is None or hg < 0 or ag < 0:
                continue
            eid = str(fm.get("event_id") or "").strip()
            key = f"id:{eid}" if eid else f"m:{str(fm.get('tarih_saat') or '')[:10]}|{str(fm.get('ev_ad') or '').lower()}|{str(fm.get('dep_ad') or '').lower()}"
            if key not in dedup_matches:
                dedup_matches[key] = {"hg": hg, "ag": ag}

        mlist = list(dedup_matches.values())
        n = len(mlist)
        ozet = {"mac_sayisi": n}
        if n > 0:
            tot_goals = sum(m["hg"] + m["ag"] for m in mlist)
            ozet["toplam_gol"] = tot_goals
            ozet["mac_basi_gol"] = round(tot_goals / n, 2)
            ozet["ev_galibiyet_yuzde"] = round(sum(1 for m in mlist if m["hg"] > m["ag"]) * 100.0 / n, 1)
            ozet["beraberlik_yuzde"] = round(sum(1 for m in mlist if m["hg"] == m["ag"]) * 100.0 / n, 1)
            ozet["dep_galibiyet_yuzde"] = round(sum(1 for m in mlist if m["hg"] < m["ag"]) * 100.0 / n, 1)
            ozet["yuzde_15_ust"] = round(sum(1 for m in mlist if (m["hg"] + m["ag"]) >= 2) * 100.0 / n, 1)
            ozet["yuzde_25_ust"] = round(sum(1 for m in mlist if (m["hg"] + m["ag"]) >= 3) * 100.0 / n, 1)
            ozet["yuzde_35_ust"] = round(sum(1 for m in mlist if (m["hg"] + m["ag"]) >= 4) * 100.0 / n, 1)
            ozet["yuzde_kg_var"] = round(sum(1 for m in mlist if m["hg"] > 0 and m["ag"] > 0) * 100.0 / n, 1)

            iy_vals = []
            for m in mlist:
                iy_s = m.get("iy_skor") or ""
                if "-" in iy_s:
                    p1, p2 = iy_s.split("-", 1)
                    ih, ia = _int_or_none(p1), _int_or_none(p2)
                    if ih is not None and ia is not None and ih >= 0 and ia >= 0:
                        iy_vals.append(ih + ia)
            if iy_vals:
                ozet["iy_mac_sayisi"] = len(iy_vals)
                ozet["yuzde_iy05_ust"] = round(sum(1 for g in iy_vals if g >= 1) * 100.0 / len(iy_vals), 1)

            def _pair_avg(hk, ak, digits=1):
                vals = [m[hk] + m[ak] for m in mlist if m.get(hk) is not None and m.get(ak) is not None and m[hk] >= 0 and m[ak] >= 0]
                return (round(sum(vals) / len(vals), digits), len(vals)) if vals else (None, 0)

            ozet["ort_korner"], ozet["korner_mac_sayisi"] = _pair_avg("corners_h", "corners_a", 1)
            ozet["ort_kart"], ozet["kart_mac_sayisi"] = _pair_avg("yc_h", "yc_a", 1)
            ozet["ort_sut"], ozet["sut_mac_sayisi"] = _pair_avg("shots_h", "shots_a", 1)
            ozet["ort_isabetli_sut"], ozet["isabetli_sut_mac_sayisi"] = _pair_avg("sot_h", "sot_a", 1)

        lig_stats[lig_key] = {
            "espn_code": espn_code,
            "ozet": ozet,
            "gol_kralligi": gol_kralligi,
            "asist_kralligi": asist_kralligi,
        }

    out_doc = {
        "meta": {
            "updated_at": now_utc.isoformat(),
            "source": "ESPN Official /statistics & Verified Match Results",
            "league_count": len(lig_stats),
        },
        "ligler": lig_stats,
    }
    (BASE_DIR / "lig_istatistikleri.json").write_text(json.dumps(out_doc, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"3/3 OK: {len(lig_stats)} lig icin lig_istatistikleri.json olusturuldu.")


def main():
    if not FX_PATH.exists():
        print("lig_fiksturleri.json bulunamadi, atlandi.")
        return

    fx_doc = json.loads(FX_PATH.read_text(encoding="utf-8"))
    st_doc = json.loads(ST_PATH.read_text(encoding="utf-8")) if ST_PATH.exists() else {}
    kat_doc = json.loads(KAT_PATH.read_text(encoding="utf-8")) if KAT_PATH.exists() else []

    fiksturler = fx_doc.setdefault("fiksturler", {})
    puanlar = st_doc.get("puan_durumlari") if isinstance(st_doc.get("puan_durumlari"), dict) else st_doc.setdefault("ligler", {})

    code_map = extract_code_map(puanlar, kat_doc)
    now_utc = datetime.now(timezone.utc)
    d_start = (now_utc - timedelta(days=14)).strftime("%Y%m%d")
    d_end = (now_utc + timedelta(days=10)).strftime("%Y%m%d")
    tr_tz = timezone(timedelta(hours=3))

    fx_leagues, fx_matches, st_leagues = 0, 0, 0

    for lig_key, espn_code in code_map.items():
        rows = fiksturler.setdefault(lig_key, [])
        if not isinstance(rows, list):
            continue

        # 1. Fikstur & Biten Mac Sonuclari (varsayilan scoreboard + yakin tekil gunler)
        try:
            events_map = {}
            urls = [f"https://site.api.espn.com/apis/site/v2/sports/soccer/{espn_code}/scoreboard"]
            for delta in (-2, -1, 0, 1, 2):
                ds = (now_utc + timedelta(days=delta)).strftime("%Y%m%d")
                urls.append(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{espn_code}/scoreboard?dates={ds}")
            for u in urls:
                try:
                    sb_part = get_json(u)
                    for e in sb_part.get("events") or []:
                        eid = str(e.get("id") or "").strip()
                        if eid:
                            events_map[eid] = e
                except Exception:
                    pass
            by_id = {str(m.get("event_id")): m for m in rows if m.get("event_id")}
            changed = False
            for ev in events_map.values():
                ev_id = str(ev.get("id") or "").strip()
                comp = (ev.get("competitions") or [{}])[0]
                st_type = (comp.get("status") or {}).get("type") or {}
                state = str(st_type.get("state") or "").lower()
                completed = bool(st_type.get("completed"))
                durum = "post" if (completed or state == "post") else ("in" if state == "in" else "pre")
                detail = "" if durum == "post" else str(st_type.get("shortDetail") or st_type.get("detail") or "")
                comps = comp.get("competitors") or []
                home = next((c for c in comps if c.get("homeAway") == "home"), None)
                away = next((c for c in comps if c.get("homeAway") == "away"), None)
                if not home or not away:
                    continue
                h_team = home.get("team") or {}
                a_team = away.get("team") or {}
                h_id = str(h_team.get("id") or "")
                a_id = str(a_team.get("id") or "")
                h_sc = str(home.get("score") or "-")
                a_sc = str(away.get("score") or "-")
                iso = comp.get("date") or ev.get("date") or ""
                ts_val, tr_str = 0, ""
                if iso:
                    dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
                    ts_val = int(dt.timestamp())
                    tr_str = dt.astimezone(tr_tz).strftime("%Y-%m-%d %H:%M")

                if ev_id in by_id:
                    m = by_id[ev_id]
                    m["durum"] = durum
                    m["durum_metin"] = detail
                    if h_sc not in ("", "-"):
                        m["ev_skor"] = h_sc
                    if a_sc not in ("", "-"):
                        m["dep_skor"] = a_sc
                    if ts_val:
                        m["ts"] = ts_val
                        m["tarih_saat"] = tr_str
                    fx_matches += 1
                    changed = True
                elif ev_id:
                    rows.append({
                        "event_id": ev_id,
                        "ts": ts_val,
                        "tarih_saat": tr_str,
                        "durum": durum,
                        "durum_metin": detail,
                        "ev_id": h_id,
                        "ev_ad": h_team.get("displayName") or h_team.get("name") or "",
                        "ev_logo": h_team.get("logo") or (f"https://a.espncdn.com/i/teamlogos/soccer/500/{h_id}.png" if h_id else ""),
                        "ev_skor": h_sc,
                        "dep_id": a_id,
                        "dep_ad": a_team.get("displayName") or a_team.get("name") or "",
                        "dep_logo": a_team.get("logo") or (f"https://a.espncdn.com/i/teamlogos/soccer/500/{a_id}.png" if a_id else ""),
                        "dep_skor": a_sc
                    })
                    fx_matches += 1
                    changed = True

            # Saati 4+ saat gecmis ve skoru mevcut olan kalinti maclari da 'post' yap
            now_ts = int(now_utc.timestamp())
            for m in rows:
                m_ts = int(m.get("ts") or 0)
                hs = str(m.get("ev_skor") or "").strip()
                as_ = str(m.get("dep_skor") or "").strip()
                if m.get("durum") != "post" and hs not in ("", "-") and as_ not in ("", "-") and m_ts > 0 and (now_ts - m_ts) > 14400:
                    m["durum"] = "post"
                    m["durum_metin"] = ""
                    changed = True

            if changed:
                rows.sort(key=lambda x: (int(x.get("ts") or 0), str(x.get("tarih_saat") or "")))
                fx_leagues += 1
        except Exception:
            pass

        # 2. Puan Durumu Tablosu (float->int duzeltmeli)
        try:
            st_raw = get_json(f"https://site.api.espn.com/apis/v2/sports/soccer/{espn_code}/standings")
            children = st_raw.get("children") or ([st_raw] if st_raw.get("standings") else [])
            groups = []
            for ch in children:
                entries = (ch.get("standings") or {}).get("entries") or []
                t_rows = []
                for idx, ent in enumerate(entries):
                    tm = ent.get("team") or {}
                    s_map = {}
                    for s in ent.get("stats") or []:
                        nm = str(s.get("name") or "").lower()
                        ab = str(s.get("abbreviation") or "").lower()
                        tp = str(s.get("type") or "").lower()
                        val = s.get("value") if s.get("value") is not None else s.get("displayValue")
                        iv = to_int(val, None)
                        if iv is not None:
                            if nm: s_map[nm] = iv
                            if ab: s_map[ab] = iv
                            if tp: s_map[tp] = iv
                    def _lv_num(v):
                        if v is None or isinstance(v, bool):
                            return None
                        if isinstance(v, (int, float)):
                            return int(v)
                        st = str(v).strip()
                        if not st or st in {"-", "—", "N/A", "na", "null", "None"}:
                            return None
                        try:
                            return int(float(st))
                        except ValueError:
                            return None

                    played_lv = _lv_num(s_map.get("gamesplayed") if s_map.get("gamesplayed") is not None else s_map.get("gp"))
                    won = _lv_num(s_map.get("wins") if s_map.get("wins") is not None else s_map.get("w"))
                    drawn = _lv_num(
                        s_map.get("ties")
                        if s_map.get("ties") is not None
                        else (s_map.get("draws") if s_map.get("draws") is not None else s_map.get("d"))
                    )
                    lost = _lv_num(s_map.get("losses") if s_map.get("losses") is not None else s_map.get("l"))
                    gf = _lv_num(
                        s_map.get("pointsfor")
                        if s_map.get("pointsfor") is not None
                        else (s_map.get("gf") if s_map.get("gf") is not None else s_map.get("f"))
                    )
                    ga = _lv_num(
                        s_map.get("pointsagainst")
                        if s_map.get("pointsagainst") is not None
                        else (s_map.get("ga") if s_map.get("ga") is not None else s_map.get("a"))
                    )
                    gd_raw = _lv_num(s_map.get("pointdifferential") if s_map.get("pointdifferential") is not None else s_map.get("gd"))
                    pts_raw = _lv_num(s_map.get("points") if s_map.get("points") is not None else s_map.get("pts"))
                    gd_val = gd_raw if gd_raw is not None else ((gf - ga) if gf is not None and ga is not None else None)
                    pts_val = pts_raw if pts_raw is not None else ((won * 3 + (drawn or 0)) if won is not None else None)
                    t_rows.append({
                        "sira": idx + 1,
                        "team_id": str(tm.get("id") or ""),
                        "takim": tm.get("displayName") or tm.get("name") or "",
                        "kisa_ad": tm.get("abbreviation") or "",
                        "logo": ((tm.get("logos") or [{}])[0]).get("href", ""),
                        "O": played_lv,
                        "G": won,
                        "B": drawn,
                        "M": lost,
                        "AG": gf,
                        "YG": ga,
                        "AV": gd_val,
                        "P": pts_val,
                    })
                if t_rows:
                    t_rows.sort(key=lambda r: (-r["P"], -r["AV"], -r["AG"], r["sira"]))
                    for i, r in enumerate(t_rows, 1):
                        r["sira"] = i
                    groups.append({"grup_adi": ch.get("name") or "Puan Durumu", "tablo": t_rows})
            if groups and isinstance(puanlar, dict) and lig_key in puanlar and isinstance(puanlar[lig_key], dict):
                puanlar[lig_key]["gruplar"] = groups
                st_leagues += 1
        except Exception:
            pass

    fx_doc.setdefault("meta", {})["updated_at"] = now_utc.isoformat()
    st_doc.setdefault("meta", {})["updated_at"] = now_utc.isoformat()
    FX_PATH.write_text(json.dumps(fx_doc, ensure_ascii=False, indent=2), encoding="utf-8")
    ST_PATH.write_text(json.dumps(st_doc, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"2/2 OK: {fx_leagues} ligde {fx_matches} mac, {st_leagues} ligde puan durumu gercek degerlerle guncellendi.")
    build_league_statistics(code_map, fiksturler, now_utc)


if __name__ == "__main__":
    main()
