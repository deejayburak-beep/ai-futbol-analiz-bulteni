import time
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import urlopen, Request

BASE_DIR = Path(__file__).resolve().parent
FX_PATH = BASE_DIR / "lig_fiksturleri.json"
ST_PATH = BASE_DIR / "lig_puan_durumlari.json"
KAT_PATH = BASE_DIR / "api_futbol_katalogu.json"
TK_PATH = BASE_DIR / "takim_kadrolari.json"


def get_json(url: str, timeout: int = 8):
    req = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urlopen(req, timeout=timeout) as resp:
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
    meta_map = {}
    if isinstance(puanlar, dict):
        for k, v in puanlar.items():
            if isinstance(v, dict):
                lb = v.get("lig_bilgisi") or {}
                c = lb.get("espn_code") or v.get("espn_code") or ""
                if c:
                    code_map[k] = str(c).strip()
                meta_map[k] = dict(lb)

    kat_items = kat_doc if isinstance(kat_doc, list) else (kat_doc.get("ligler") if isinstance(kat_doc, dict) and isinstance(kat_doc.get("ligler"), list) else [])
    for item in kat_items:
        if not isinstance(item, dict):
            continue
        k = str(item.get("key") or item.get("lig_key") or item.get("id") or "").strip()
        c = str(item.get("espn_code") or (item.get("lig_bilgisi") or {}).get("espn_code") or "").strip()
        if k and c:
            code_map[k] = c
            meta_map.setdefault(k, {})
            meta_map[k].setdefault("espn_code", c)
            if item.get("title"):
                meta_map[k].setdefault("name", item["title"])
            if item.get("display_name"):
                meta_map[k].setdefault("short_name", item["display_name"])
    return code_map, meta_map


def merge_past_results_into_fixtures(fiksturler, tr_tz):
    espn_hist_path = BASE_DIR / "espn_gecmis_istatistikler.json"
    if not espn_hist_path.exists():
        return 0
    try:
        raw_h = json.loads(espn_hist_path.read_text(encoding="utf-8")).get("maclar", {})
        espn_maclar = list(raw_h.values()) if isinstance(raw_h, dict) else (raw_h if isinstance(raw_h, list) else [])
    except Exception:
        return 0

    added_total = 0
    for em in espn_maclar:
        if not isinstance(em, dict):
            continue
        lig_key = str(em.get("sport_key") or "").strip()
        if not lig_key:
            continue
        try:
            hg = int(float(str(em.get("hg"))))
            ag = int(float(str(em.get("ag"))))
        except Exception:
            continue
        if hg < 0 or ag < 0:
            continue

        ev_id = str(em.get("event_id") or "").strip()
        h_name = str(em.get("home") or em.get("ev_ad") or "").strip()
        a_name = str(em.get("away") or em.get("dep_ad") or "").strip()
        if not h_name or not a_name:
            continue

        h_id = str(em.get("home_id") or em.get("ev_id") or "").strip()
        a_id = str(em.get("away_id") or em.get("dep_id") or "").strip()
        dt_raw = str(em.get("tarih_saat") or em.get("date") or "").strip()
        ts_val = int(em.get("ts") or 0)
        tr_str = dt_raw
        if "T" in dt_raw:
            try:
                dt = datetime.fromisoformat(dt_raw.replace("Z", "+00:00"))
                if not ts_val:
                    ts_val = int(dt.timestamp())
                tr_str = dt.astimezone(tr_tz).strftime("%Y-%m-%d %H:%M")
            except Exception:
                pass
        elif len(dt_raw) >= 16 and not ts_val:
            try:
                dt = datetime.strptime(dt_raw[:16], "%Y-%m-%d %H:%M").replace(tzinfo=tr_tz)
                ts_val = int(dt.timestamp())
            except Exception:
                pass

        rows = fiksturler.setdefault(lig_key, [])
        by_id = {str(m.get("event_id")): m for m in rows if m.get("event_id")}
        by_sig = {f"{str(m.get('tarih_saat') or '')[:10]}|{str(m.get('ev_ad') or '').lower()}|{str(m.get('dep_ad') or '').lower()}": m for m in rows}
        sig = f"{tr_str[:10]}|{h_name.lower()}|{a_name.lower()}"

        existing = by_id.get(ev_id) if ev_id else None
        if existing is None:
            existing = by_sig.get(sig)

        iy_s = str(em.get("iy_skor") or "").strip()
        if existing is not None:
            existing["durum"] = "post"
            existing["durum_metin"] = ""
            existing["ev_skor"] = str(hg)
            existing["dep_skor"] = str(ag)
            if iy_s and not existing.get("iy_skor"):
                existing["iy_skor"] = iy_s
            if ts_val and not existing.get("ts"):
                existing["ts"] = ts_val
            if tr_str and not existing.get("tarih_saat"):
                existing["tarih_saat"] = tr_str
        else:
            rows.append({
                "event_id": ev_id or f"hist_{lig_key}_{ts_val}_{h_name[:6]}_{a_name[:6]}",
                "ts": ts_val,
                "tarih_saat": tr_str,
                "durum": "post",
                "durum_metin": "",
                "ev_id": h_id,
                "ev_ad": h_name,
                "ev_logo": em.get("home_logo") or (f"https://a.espncdn.com/i/teamlogos/soccer/500/{h_id}.png" if h_id else ""),
                "ev_skor": str(hg),
                "dep_id": a_id,
                "dep_ad": a_name,
                "dep_logo": em.get("away_logo") or (f"https://a.espncdn.com/i/teamlogos/soccer/500/{a_id}.png" if a_id else ""),
                "dep_skor": str(ag),
                "iy_skor": iy_s,
            })
            added_total += 1

    for lk, rows in fiksturler.items():
        if isinstance(rows, list):
            rows.sort(key=lambda x: (int(x.get("ts") or 0), str(x.get("tarih_saat") or "")))
    return added_total


def build_league_statistics(code_map, fiksturler, now_utc):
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

    prev_stats_ligler = {}
    prev_stats_path = BASE_DIR / "lig_istatistikleri.json"
    if prev_stats_path.exists():
        try:
            prev_stats_ligler = json.loads(prev_stats_path.read_text(encoding="utf-8")).get("ligler", {}) or {}
        except Exception:
            prev_stats_ligler = {}

    def _fetch_espn_leaders(item_pair):
        l_key, e_code = item_pair
        gk, ak = [], []
        url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{e_code}/statistics"
        for attempt in range(2):
            try:
                st_api = get_json(url, timeout=12)
                for block in (st_api.get("stats") or st_api.get("leaders") or []):
                    bname = str(block.get("name") or "").lower()
                    if "goal" in bname and not gk:
                        gk = _parse_leaders(block, 12)
                    elif "assist" in bname and not ak:
                        ak = _parse_leaders(block, 12)
                if gk or ak:
                    break
            except Exception:
                if attempt == 0:
                    time.sleep(0.6)
        return l_key, gk, ak

    leaders_map = {}
    with ThreadPoolExecutor(max_workers=5) as pool:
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
        prev_entry = prev_stats_ligler.get(lig_key) or {}
        if not gol_kralligi and prev_entry.get("gol_kralligi"):
            gol_kralligi = prev_entry["gol_kralligi"]
        if not asist_kralligi and prev_entry.get("asist_kralligi"):
            asist_kralligi = prev_entry["asist_kralligi"]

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


def sync_missing_rosters(code_map, puanlar, fiksturler, now_utc):
    tk_doc = json.loads(TK_PATH.read_text(encoding="utf-8")) if TK_PATH.exists() else {"meta": {}, "lig_takimlari": {}}
    lig_takimlari = tk_doc.setdefault("lig_takimlari", {})

    missing_leagues = [lk for lk in code_map if not lig_takimlari.get(lk)]
    if not missing_leagues:
        return 0

    def _fetch_teams_for_league(lk):
        ec = code_map[lk]
        teams = {}
        try:
            td = get_json(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{ec}/teams?limit=100", timeout=6)
            for sp in td.get("sports") or []:
                for lg in sp.get("leagues") or []:
                    for tw in lg.get("teams") or []:
                        tm = tw.get("team") or {}
                        tid = str(tm.get("id") or "").strip()
                        if tid:
                            logos = tm.get("logos") or []
                            teams[tid] = {
                                "team_id": tid,
                                "ad": tm.get("displayName") or tm.get("name") or "",
                                "kisa_ad": tm.get("abbreviation") or "",
                                "renk": tm.get("color") or "",
                                "logo": (logos[0].get("href") if logos and isinstance(logos[0], dict) else f"https://a.espncdn.com/i/teamlogos/soccer/500/{tid}.png"),
                                "stadyum": ((tm.get("venue") or {}).get("fullName") or ""),
                                "sehir": (((tm.get("venue") or {}).get("address") or {}).get("city") or ""),
                                "kadro": [],
                            }
        except Exception:
            pass

        if not teams:
            for grp in ((puanlar.get(lk) or {}).get("gruplar") or []):
                for r in (grp.get("tablo") or []):
                    tid = str(r.get("team_id") or "").strip()
                    if tid:
                        teams[tid] = {
                            "team_id": tid,
                            "ad": r.get("takim") or "",
                            "kisa_ad": r.get("kisa_ad") or "",
                            "renk": "",
                            "logo": r.get("logo") or f"https://a.espncdn.com/i/teamlogos/soccer/500/{tid}.png",
                            "stadyum": "",
                            "sehir": "",
                            "kadro": [],
                        }
        if not teams:
            for m in (fiksturler.get(lk) or []):
                for side in ("ev", "dep"):
                    tid = str(m.get(f"{side}_id") or "").strip()
                    if tid and tid not in teams:
                        teams[tid] = {
                            "team_id": tid,
                            "ad": m.get(f"{side}_ad") or "",
                            "kisa_ad": "",
                            "renk": "",
                            "logo": m.get(f"{side}_logo") or f"https://a.espncdn.com/i/teamlogos/soccer/500/{tid}.png",
                            "stadyum": "",
                            "sehir": "",
                            "kadro": [],
                        }
        return lk, ec, teams

    roster_jobs = []
    with ThreadPoolExecutor(max_workers=12) as pool:
        for lk, ec, tmap in pool.map(_fetch_teams_for_league, missing_leagues):
            if tmap:
                lig_takimlari[lk] = tmap
                for tid in tmap:
                    roster_jobs.append((lk, ec, tid))

    def _fetch_single_roster(job):
        lk, ec, tid = job
        players = []
        try:
            rd = get_json(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{ec}/teams/{tid}/roster", timeout=6)
            for ath in (rd.get("athletes") or []):
                pos = ath.get("position") or {}
                cit = ath.get("citizenship") or ""
                players.append({
                    "id": str(ath.get("id") or ""),
                    "ad": ath.get("displayName") or ath.get("fullName") or "",
                    "forma_no": str(ath.get("jersey") or "-"),
                    "mevki": pos.get("name") or pos.get("displayName") or "Midfielder",
                    "mevki_kisa": pos.get("abbreviation") or "M",
                    "yas": ath.get("age") if ath.get("age") is not None else "-",
                    "uyruk": cit if isinstance(cit, str) and cit else "-",
                    "durum": ((ath.get("status") or {}).get("name") or "Active"),
                })
        except Exception:
            pass
        return lk, tid, players

    filled_rosters = 0
    if roster_jobs:
        with ThreadPoolExecutor(max_workers=16) as pool:
            for lk, tid, pls in pool.map(_fetch_single_roster, roster_jobs):
                if pls and lk in lig_takimlari and tid in lig_takimlari[lk]:
                    lig_takimlari[lk][tid]["kadro"] = pls
                    filled_rosters += 1

    tk_doc.setdefault("meta", {})["updated_at"] = now_utc.isoformat()
    TK_PATH.write_text(json.dumps(tk_doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Kadro senkronizasyonu: {len(missing_leagues)} eksik lig tarandi, {filled_rosters} takim kadrosu eklendi.")
    return filled_rosters



def enrich_fixture_logos(fiksturler, puanlar):
    tk_path = BASE_DIR / "takim_kadrolari.json"
    tk_map = {}
    if tk_path.exists():
        try:
            tk_map = json.loads(tk_path.read_text(encoding="utf-8")).get("lig_takimlari") or {}
        except Exception:
            tk_map = {}

    def _norm_t(s):
        s = (s or "").lower().strip()
        for a, b in [("ı","i"),("ğ","g"),("ü","u"),("ş","s"),("ö","o"),("ç","c"),("İ","i")]:
            s = s.replace(a, b)
        return "".join(ch for ch in s if ch.isalnum())

    global_logos = {}
    league_logos = {}

    for lk, entry in (puanlar or {}).items():
        lmap = league_logos.setdefault(lk, {})
        for grp in (entry.get("gruplar") or []):
            for r in (grp.get("tablo") or []):
                nm = _norm_t(r.get("takim"))
                tid = str(r.get("team_id") or "").strip()
                lg = str(r.get("logo") or "").strip() or (f"https://a.espncdn.com/i/teamlogos/soccer/500/{tid}.png" if tid else "")
                if nm and lg:
                    lmap[nm] = (tid, lg)
                    global_logos.setdefault(nm, (tid, lg))

    for lk, tdict in (tk_map or {}).items():
        if not isinstance(tdict, dict):
            continue
        lmap = league_logos.setdefault(lk, {})
        for tid_k, tobj in tdict.items():
            if not isinstance(tobj, dict):
                continue
            nm = _norm_t(tobj.get("ad"))
            tid = str(tobj.get("team_id") or tid_k or "").strip()
            lg = str(tobj.get("logo") or "").strip() or (f"https://a.espncdn.com/i/teamlogos/soccer/500/{tid}.png" if tid else "")
            if nm and lg:
                lmap.setdefault(nm, (tid, lg))
                global_logos.setdefault(nm, (tid, lg))

    for lk, rows in (fiksturler or {}).items():
        lmap = league_logos.setdefault(lk, {})
        for m in rows:
            for side in ("ev", "dep"):
                nm = _norm_t(m.get(f"{side}_ad"))
                tid = str(m.get(f"{side}_id") or "").strip()
                lg = str(m.get(f"{side}_logo") or "").strip()
                if nm and lg:
                    lmap.setdefault(nm, (tid, lg))
                    global_logos.setdefault(nm, (tid, lg))

    fixed = 0
    for lk, rows in (fiksturler or {}).items():
        lmap = league_logos.get(lk, {})
        for m in rows:
            for side in ("ev", "dep"):
                nm = _norm_t(m.get(f"{side}_ad"))
                tid = str(m.get(f"{side}_id") or "").strip()
                lg = str(m.get(f"{side}_logo") or "").strip()
                if not lg and tid:
                    m[f"{side}_logo"] = f"https://a.espncdn.com/i/teamlogos/soccer/500/{tid}.png"
                    fixed += 1
                elif not lg and nm:
                    hit = lmap.get(nm) or global_logos.get(nm)
                    if hit:
                        if hit[0] and not tid:
                            m[f"{side}_id"] = hit[0]
                        m[f"{side}_logo"] = hit[1]
                        fixed += 1
    return fixed


def main():
    if not FX_PATH.exists():
        print("lig_fiksturleri.json bulunamadi, atlandi.")
        return

    fx_doc = json.loads(FX_PATH.read_text(encoding="utf-8"))
    st_doc = json.loads(ST_PATH.read_text(encoding="utf-8")) if ST_PATH.exists() else {}
    kat_doc = json.loads(KAT_PATH.read_text(encoding="utf-8")) if KAT_PATH.exists() else []

    fiksturler = fx_doc.setdefault("fiksturler", {})
    puanlar = st_doc.get("puan_durumlari") if isinstance(st_doc.get("puan_durumlari"), dict) else st_doc.setdefault("ligler", {})

    code_map, meta_map = extract_code_map(puanlar, kat_doc)
    now_utc = datetime.now(timezone.utc)
    tr_tz = timezone(timedelta(hours=3))
    d_range = f"{(now_utc - timedelta(days=7)).strftime('%Y%m%d')}-{(now_utc + timedelta(days=14)).strftime('%Y%m%d')}"

    today_iso = now_utc.strftime("%Y-%m-%d")
    max_cal_iso = (now_utc + timedelta(days=21)).strftime("%Y-%m-%d")

    def _fetch_league_bundle(kv):
        lig_key, espn_code = kv
        events_map = {}
        cal_dates = []
        base_sb_url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{espn_code}/scoreboard"
        try:
            sb_main = get_json(base_sb_url, timeout=7)
            for e in sb_main.get("events") or []:
                eid = str(e.get("id") or "").strip()
                if eid:
                    events_map[eid] = e
            lgs = sb_main.get("leagues") or []
            if lgs and isinstance(lgs[0], dict):
                raw_cal = lgs[0].get("calendar") or []
                cal_dates = [
                    str(c)[:10].replace("-", "")
                    for c in raw_cal
                    if today_iso <= str(c)[:10] <= max_cal_iso
                ][:8]
        except Exception:
            pass

        extra_urls = [f"{base_sb_url}?dates={d_range}"]
        for cd in cal_dates:
            extra_urls.append(f"{base_sb_url}?dates={cd}")

        for u in extra_urls:
            try:
                sb_part = get_json(u, timeout=7)
                for e in sb_part.get("events") or []:
                    eid = str(e.get("id") or "").strip()
                    if eid:
                        events_map[eid] = e
            except Exception:
                pass

        st_raw = None
        try:
            st_raw = get_json(f"https://site.api.espn.com/apis/v2/sports/soccer/{espn_code}/standings", timeout=7)
        except Exception:
            pass
        return lig_key, espn_code, events_map, st_raw

    bundles = {}
    with ThreadPoolExecutor(max_workers=14) as pool:
        for res in pool.map(_fetch_league_bundle, code_map.items()):
            bundles[res[0]] = res

    fx_leagues, fx_matches, st_leagues = 0, 0, 0

    for lig_key, espn_code in code_map.items():
        _, _, events_map, st_raw = bundles.get(lig_key, (lig_key, espn_code, {}, None))
        rows = fiksturler.setdefault(lig_key, [])
        if not isinstance(rows, list):
            rows = []
            fiksturler[lig_key] = rows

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
            h_sc = "-" if durum == "pre" else str(home.get("score") or "-")
            a_sc = "-" if durum == "pre" else str(away.get("score") or "-")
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
                if durum == "pre":
                    m["ev_skor"] = "-"
                    m["dep_skor"] = "-"
                else:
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
                    "dep_skor": a_sc,
                })
                fx_matches += 1
                changed = True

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

        # Puan durumu (tum 67 lig icin eksiksiz olustur/guncelle)
        if isinstance(puanlar, dict):
            entry_obj = puanlar.setdefault(lig_key, {"lig_bilgisi": {}, "gruplar": []})
            lb = entry_obj.setdefault("lig_bilgisi", {})
            base_m = meta_map.get(lig_key) or {}
            lb["espn_code"] = espn_code
            if not lb.get("name"):
                lb["name"] = (st_raw or {}).get("name") or base_m.get("name") or lig_key
            if "short_name" not in lb:
                lb["short_name"] = (st_raw or {}).get("shortName") or base_m.get("short_name") or ""
            if (st_raw or {}).get("season", {}).get("displayName"):
                lb["season"] = st_raw["season"]["displayName"]
            elif not lb.get("season"):
                lb["season"] = lb["name"]

            if isinstance(st_raw, dict):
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

                        played_lv = s_map.get("gamesplayed") if s_map.get("gamesplayed") is not None else s_map.get("gp")
                        won = s_map.get("wins") if s_map.get("wins") is not None else s_map.get("w")
                        drawn = s_map.get("ties") if s_map.get("ties") is not None else (s_map.get("draws") if s_map.get("draws") is not None else s_map.get("d"))
                        lost = s_map.get("losses") if s_map.get("losses") is not None else s_map.get("l")
                        gf = s_map.get("pointsfor") if s_map.get("pointsfor") is not None else (s_map.get("gf") if s_map.get("gf") is not None else s_map.get("f"))
                        ga = s_map.get("pointsagainst") if s_map.get("pointsagainst") is not None else (s_map.get("ga") if s_map.get("ga") is not None else s_map.get("a"))
                        gd_raw = s_map.get("pointdifferential") if s_map.get("pointdifferential") is not None else s_map.get("gd")
                        pts_raw = s_map.get("points") if s_map.get("points") is not None else s_map.get("pts")
                        gd_val = gd_raw if gd_raw is not None else ((gf - ga) if gf is not None and ga is not None else 0)
                        pts_val = pts_raw if pts_raw is not None else ((won * 3 + (drawn or 0)) if won is not None else 0)
                        t_rows.append({
                            "sira": idx + 1,
                            "team_id": str(tm.get("id") or ""),
                            "takim": tm.get("displayName") or tm.get("name") or "",
                            "kisa_ad": tm.get("abbreviation") or "",
                            "logo": ((tm.get("logos") or [{}])[0]).get("href", ""),
                            "O": played_lv or 0,
                            "G": won or 0,
                            "B": drawn or 0,
                            "M": lost or 0,
                            "AG": gf or 0,
                            "YG": ga or 0,
                            "AV": gd_val,
                            "P": pts_val,
                        })
                    if t_rows:
                        t_rows.sort(key=lambda r: (-r["P"], -r["AV"], -r["AG"], r["sira"]))
                        for i, r in enumerate(t_rows, 1):
                            r["sira"] = i
                        groups.append({"grup_adi": ch.get("name") or "Puan Durumu", "tablo": t_rows})
                if groups:
                    entry_obj["gruplar"] = groups
                    st_leagues += 1

    merged_past = merge_past_results_into_fixtures(fiksturler, tr_tz)
    enriched_logos = enrich_fixture_logos(fiksturler, puanlar)
    print(f'Logo eslestirme: {enriched_logos} eksik takim logosu tamamlandi.')
    print(f"Gecmis mac senkronizasyonu: {merged_past} tamamlanmis mac eklendi.")

    fx_doc.setdefault("meta", {})["updated_at"] = now_utc.isoformat()
    st_doc.setdefault("meta", {})["updated_at"] = now_utc.isoformat()
    FX_PATH.write_text(json.dumps(fx_doc, ensure_ascii=False, indent=2), encoding="utf-8")
    ST_PATH.write_text(json.dumps(st_doc, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"2/2 OK: {fx_leagues} ligde {fx_matches} mac, {st_leagues} ligde puan durumu gercek degerlerle guncellendi.")

    sync_missing_rosters(code_map, puanlar, fiksturler, now_utc)
    build_league_statistics(code_map, fiksturler, now_utc)


if __name__ == "__main__":
    main()
