from concurrent.futures import ThreadPoolExecutor
import json
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE_DIR = Path(".")
BACKUP_DIR = BASE_DIR / "yedekler"
BULTEN_PATH = BASE_DIR / "gunluk_bulten.json"
FX_PATH = BASE_DIR / "lig_fiksturleri.json"
ST_PATH = BASE_DIR / "lig_puan_durumlari.json"
KATALOG_PATH = BASE_DIR / "api_futbol_katalogu.json"
TR_TZ = timezone(timedelta(hours=3))


def take_backup() -> None:
    BACKUP_DIR.mkdir(exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    if BULTEN_PATH.exists():
        shutil.copy2(BULTEN_PATH, BACKUP_DIR / f"gunluk_bulten_{ts}.json")


def parse_tr_dt(raw: str) -> datetime | None:
    s = str(raw or "").strip()[:16]
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M"):
        try:
            return datetime.strptime(s, fmt).replace(tzinfo=TR_TZ)
        except ValueError:
            continue
    return None


def build_league_titles() -> dict[str, str]:
    titles = {}
    if KATALOG_PATH.exists():
        try:
            kat = json.loads(KATALOG_PATH.read_text(encoding="utf-8"))
            if isinstance(kat, list):
                for item in kat:
                    k = item.get("key")
                    if k:
                        titles[k] = item.get("display_name") or item.get("title") or k
        except Exception:
            pass
    return titles


def _safe_int_score(v):
    if isinstance(v, str) and v.strip().startswith("{") and ("displayValue" in v or "value" in v):
        try:
            import ast
            v = ast.literal_eval(v.strip())
        except Exception:
            import re
            m = re.search(r"'displayValue'\s*:\s*'([^']+)'", v)
            if m:
                v = m.group(1)
    if isinstance(v, dict):
        v = v.get("displayValue") if v.get("displayValue") not in (None, "") else v.get("value")
    return int(float(str(v).strip()))


def build_team_stats_from_standings() -> dict[str, dict]:
    stats = {}
    if not ST_PATH.exists():
        return stats
    try:
        st_doc = json.loads(ST_PATH.read_text(encoding="utf-8"))
        for sk, st_obj in (st_doc.get("ligler") or {}).items():
            for grp in st_obj.get("gruplar") or []:
                for row in grp.get("tablo") or []:
                    tid = str(row.get("team_id") or "")
                    played = int(row.get("O") or 0)
                    if tid and played > 0:
                        stats[f"{sk}:{tid}"] = {
                            "gf": round(int(row.get("AG") or 0) / played, 2),
                            "ga": round(int(row.get("YG") or 0) / played, 2),
                        }
    except Exception:
        pass
    return stats



def norm_team_form(played_history: list, team_name: str) -> str:
    import difflib, re, unicodedata
    def _n(s: str) -> str:
        s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode("ascii").lower()
        s = re.sub(r"\b\d+\b", " ", s)
        for w in ("fc", "cf", "afc", "sc", "ac", "as", "fk", "sk", "bk", "ik", "if", "cd", "ud", "rc", "rcd", "ca", "sv", "vfl", "vfb", "tsv", "spvgg", "bsc", "ksv", "sg", "fsv", "tsg", "rb", "club", "clube", "de", "la", "el", "the"):
            s = re.sub(rf"\b{w}\b", " ", s)
        return re.sub(r"[^a-z0-9]+", " ", s).strip()
    target = _n(team_name)
    if not target or not played_history:
        return ""
    ordered = sorted(played_history, key=lambda x: int(x.get("ts") or 0))
    by_team = {}
    seen_match = set()
    for g in ordered:
        nh, na = _n(g.get("home", "")), _n(g.get("away", ""))
        ts_val = int(g.get("ts") or 0)
        sig = f"{nh}_{na}_{ts_val // 86400}" if ts_val else f"{nh}_{na}_{g.get('hg')}_{g.get('ag')}"
        if sig in seen_match:
            continue
        seen_match.add(sig)
        raw_hg, raw_ag = g.get("hg"), g.get("ag")
        hg = int(raw_hg) if isinstance(raw_hg, (int, float)) and not isinstance(raw_hg, bool) else None
        ag = int(raw_ag) if isinstance(raw_ag, (int, float)) and not isinstance(raw_ag, bool) else None
        if nh and hg is not None and ag is not None:
            by_team.setdefault(nh, []).append("G" if hg > ag else ("B" if hg == ag else "M"))
        if na:
            by_team.setdefault(na, []).append("G" if ag > hg else ("B" if ag == hg else "M"))
    seq = by_team.get(target)
    if not seq:
        t_head = target.split()[0] if target else ""
        candidates = [
            k for k in by_team.keys()
            if len(k) >= 4 and (not t_head or len(t_head) < 4 or (k.split()[0] == t_head))
        ]
        close = difflib.get_close_matches(target, candidates or list(by_team.keys()), n=1, cutoff=0.78)
        if close:
            seq = by_team[close[0]]
    return "-".join(seq[-5:]) if seq else ""

ARCHIVE_PATH = BASE_DIR / "gecmis_analizler.json"

def save_to_archive(items: list) -> None:
    if not items:
        return
    existing = []
    if ARCHIVE_PATH.exists():
        try:
            existing = json.loads(ARCHIVE_PATH.read_text(encoding="utf-8")) or []
        except Exception:
            existing = []
    merged = {}
    for row in existing + items:
        key = str(row.get("id") or f"{row.get('ev_sahibi','')}_{row.get('deplasman','')}_{row.get('tarih_saat','')}")
        merged[key] = row
    out = sorted(merged.values(), key=lambda x: str(x.get("tarih_saat", "")), reverse=True)
    ARCHIVE_PATH.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")


def enrich_archive_scores(fiksturler: dict) -> int:
    if not ARCHIVE_PATH.exists():
        return 0
    try:
        arch = json.loads(ARCHIVE_PATH.read_text(encoding="utf-8")) or []
    except Exception:
        return 0

    by_eid = {}
    by_sig = {}
    for sk, matches in (fiksturler or {}).items():
        if not isinstance(matches, list):
            continue
        for m in matches:
            if m.get("durum") != "post":
                continue
            eid = str(m.get("event_id") or "").strip()
            if eid:
                by_eid[f"espn_{eid}"] = m
            sig = (
                str(m.get("ev_ad", "")).strip().lower(),
                str(m.get("dep_ad", "")).strip().lower(),
                str(m.get("tarih_saat", ""))[:10],
            )
            by_sig[sig] = m

    updated = 0
    for row in arch:
        mid = str(row.get("id") or "")
        sig = (
            str(row.get("ev_sahibi", "")).strip().lower(),
            str(row.get("deplasman", "")).strip().lower(),
            str(row.get("tarih_saat", ""))[:10],
        )
        fx_m = by_eid.get(mid) or by_sig.get(sig)
        if not fx_m:
            continue
        changed = False
        if fx_m.get("ev_skor") not in (None, "", "-") and row.get("ev_skor") != fx_m.get("ev_skor"):
            row["ev_skor"] = fx_m.get("ev_skor")
            changed = True
        if fx_m.get("dep_skor") not in (None, "", "-") and row.get("dep_skor") != fx_m.get("dep_skor"):
            row["dep_skor"] = fx_m.get("dep_skor")
            changed = True
        if fx_m.get("iy_skor") not in (None, "", "-") and row.get("iy_skor") != fx_m.get("iy_skor"):
            row["iy_skor"] = fx_m.get("iy_skor")
            changed = True
        if row.get("durum") != "post":
            row["durum"] = "post"
            changed = True
        if changed:
            updated += 1

    if updated:
        ARCHIVE_PATH.write_text(json.dumps(arch, ensure_ascii=False, indent=2), encoding="utf-8")
    return updated

def sync_72h_matches(espn_updated: bool = True) -> None:
    import analyzer
    import bulten_olustur

    now_tr = datetime.now(TR_TZ)
    # Baslama saatinden itibaren 24 saat sistemde kalsin, 24 saat sonra otomatik silinsin
    cutoff_24h = now_tr - timedelta(hours=24)
    horizon_72h = now_tr + timedelta(hours=72)

    existing_by_id = {}
    existing_by_sig = {}
    purged_items = []
    purged_count = 0

    if BULTEN_PATH.exists():
        try:
            old_list = json.loads(BULTEN_PATH.read_text(encoding="utf-8"))
            for item in old_list or []:
                mid = str(item.get("id") or "")
                dt_obj = parse_tr_dt(item.get("tarih_saat"))
                if dt_obj is not None and dt_obj < cutoff_24h:
                    purged_count += 1
                    purged_items.append(item)
                    continue
                if mid:
                    existing_by_id[mid] = item
                sig = (
                    str(item.get("ev_sahibi", "")).strip().lower(),
                    str(item.get("deplasman", "")).strip().lower(),
                    str(item.get("tarih_saat", ""))[:13],
                )
                existing_by_sig[sig] = item
        except Exception:
            pass
    save_to_archive(purged_items)

    if not FX_PATH.exists():
        print("Hata: lig_fiksturleri.json bulunamadi.")
        return

    fx_doc = json.loads(FX_PATH.read_text(encoding="utf-8"))
    fiksturler = fx_doc.get("fiksturler") or {}
    tracking_mod = None
    tracking_db = None
    tracking_fresh = False
    live_recorded = 0
    tracking_errors = []
    freshly_analyzed_ids = set()
    try:
        import tahmin_takip as tracking_mod
        tracking_fresh, _fresh_reason = tracking_mod.is_fixture_source_fresh(
            fx_doc, espn_updated=espn_updated, max_age_hours=6.0
        )
        if tracking_fresh or tracking_mod.RECORD_FILE.exists():
            tracking_db = tracking_mod.load_json_readonly(
                tracking_mod.RECORD_FILE,
                {
                    "meta": {
                        "versiyon": "1.6",
                        "uretim_kancasi_bagli": tracking_mod.PRODUCTION_HOOK_CONNECTED,
                        "saat_dilimi": "TR_TZ_UTC+3_to_UTC",
                        "olasilik_olcegi": "0-100_kayit_0-1_hesap",
                        "olusturma_zamani_utc": tracking_mod.utc_now_iso(),
                    },
                    "kayitlar": {},
                },
            )
        if not tracking_fresh:
            print(f"[Takip Bilgi] Canli yeni kayit atlandi: {_fresh_reason}")
    except Exception as _track_init_err:
        _err_msg = f"Tahmin takip modulu baslatilamadi: {_track_init_err}"
        tracking_errors.append(_err_msg)
        print(f"[Takip Hata] {_err_msg}")
    league_titles = build_league_titles()
    team_stats = build_team_stats_from_standings()

    def _safe_ts(m_obj):
        v = m_obj.get("ts")
        if isinstance(v, (int, float)) and v > 0:
            return int(v)
        ds = str(m_obj.get("tarih_saat") or "").strip()
        if ds:
            dt = parse_tr_dt(ds)
            if dt:
                return int(dt.timestamp())
        return 0

    all_played_history = []
    for _sk, _matches in fiksturler.items():
        if not isinstance(_matches, list):
            continue
        for _m in _matches:
            if _m.get("durum") == "post":
                try:
                    all_played_history.append({
                        "home": _m.get("ev_ad", ""),
                        "away": _m.get("dep_ad", ""),
                        "hg": _safe_int_score(_m.get("ev_skor")),
                        "ag": _safe_int_score(_m.get("dep_skor")),
                        "iy_skor": _m.get("iy_skor", ""),
                        "ts": _safe_ts(_m),
                    })
                except Exception:
                    continue
    if ARCHIVE_PATH.exists():
        try:
            _arch_rows = json.loads(ARCHIVE_PATH.read_text(encoding="utf-8")) or []
            for _r in _arch_rows:
                try:
                    _hs = int(_r.get("ev_skor"))
                    _as = int(_r.get("dep_skor"))
                    all_played_history.append({
                        "home": _r.get("ev_sahibi", ""),
                        "away": _r.get("deplasman", ""),
                        "hg": _hs,
                        "ag": _as,
                        "iy_skor": _r.get("iy_skor", ""),
                    })
                except Exception:
                    continue
        except Exception:
            pass

    merged = {k: v for k, v in existing_by_id.items() if _has_match_analysis_data(v)}
    existing_by_sig = {k: v for k, v in existing_by_sig.items() if _has_match_analysis_data(v)}
    for _mid, _item in merged.items():
        _h = str(_item.get("ev_sahibi") or "").strip()
        _a = str(_item.get("deplasman") or "").strip()
        _ef = str(_item.get("ev_form") or "").strip()
        _df = str(_item.get("dep_form") or "").strip()
        _ef_len = len([x for x in _ef.split("-") if x in ("G", "B", "M")])
        _df_len = len([x for x in _df.split("-") if x in ("G", "B", "M")])
        if _ef_len == 0:
            _item["ev_form"] = ""
        if _df_len == 0:
            _item["dep_form"] = ""
        if _h and _ef_len < 5:
            _nf = norm_team_form(all_played_history, _h)
            if _nf and len(_nf.split("-")) >= _ef_len:
                _item["ev_form"] = _nf
        if _a and _df_len < 5:
            _nf = norm_team_form(all_played_history, _a)
            if _nf and len(_nf.split("-")) >= _df_len:
                _item["dep_form"] = _nf
    added = 0
    skipped_no_data = 0
    odds_cache = {}

    for sk, matches in fiksturler.items():
        if not isinstance(matches, list):
            continue

        played_history = []
        for m in matches:
            if m.get("durum") == "post":
                try:
                    played_history.append({
                        "home": m.get("ev_ad", ""),
                        "away": m.get("dep_ad", ""),
                        "hg": _safe_int_score(m.get("ev_skor")),
                        "ag": _safe_int_score(m.get("dep_skor")),
                        "iy_skor": m.get("iy_skor", ""),
                    })
                except Exception:
                    continue

        lig_title = league_titles.get(sk, sk)

        for m in matches:
            dt_obj = parse_tr_dt(m.get("tarih_saat"))
            if not dt_obj or not (cutoff_24h <= dt_obj <= horizon_72h):
                continue

            eid = str(m.get("event_id") or "")
            mid = f"espn_{eid}" if eid else f"{sk}_{m.get('ev_ad')}_{m.get('dep_ad')}_{m.get('tarih_saat')}"
            home = m.get("ev_ad", "")
            away = m.get("dep_ad", "")
            kickoff_str = dt_obj.strftime("%Y-%m-%d %H:%M")
            sig = (home.strip().lower(), away.strip().lower(), kickoff_str[:13])

            if mid in merged or sig in existing_by_sig:
                rec = merged.get(mid) or existing_by_sig[sig]
                rec["tarih_saat"] = kickoff_str
                rec["lig"] = lig_title
                rec["sport_key"] = sk
                if m.get("durum"):
                    rec["durum"] = m.get("durum")
                if m.get("durum_metin") is not None:
                    rec["durum_metin"] = m.get("durum_metin")
                if m.get("ev_skor") not in (None, "", "-"):
                    rec["ev_skor"] = m.get("ev_skor")
                if m.get("dep_skor") not in (None, "", "-"):
                    rec["dep_skor"] = m.get("dep_skor")
                if m.get("iy_skor") not in (None, "", "-"):
                    rec["iy_skor"] = m.get("iy_skor")
                ex_analiz = rec.get("analiz") if isinstance(rec.get("analiz"), dict) else {}
                has_valid_xg = isinstance(ex_analiz.get("home_xg"), (int, float)) and isinstance(ex_analiz.get("away_xg"), (int, float))
                has_complete_sub = (
                    ex_analiz.get("ht_home_xg") is not None
                    and ex_analiz.get("expected_corners") is not None
                    and ex_analiz.get("iy_expected_corners") is not None
                )
                ex_odds = ex_analiz.get("odds") if isinstance(ex_analiz.get("odds"), dict) else {}
                has_valid_odds = all(isinstance(ex_odds.get(k), (int, float)) for k in ("MS1", "MSX", "MS2", "Over_2_5"))
                if (has_valid_xg and has_complete_sub and has_valid_odds) or m.get("durum") != "pre":
                    merged[rec["id"]] = rec
                    continue
                if has_valid_xg and has_complete_sub and not has_valid_odds and m.get("durum") == "pre":
                    merged_odds = dict(ex_odds)
                    for ok, ov in (m.get("odds") or {}).items():
                        if merged_odds.get(ok) is None and isinstance(ov, (int, float)):
                            merged_odds[ok] = ov
                    if not all(isinstance(merged_odds.get(k), (int, float)) for k in ("MS1", "MSX", "MS2", "Over_2_5")):
                        if sk not in odds_cache:
                            from datetime import timezone
                            odds_cache[sk] = analyzer.get_upcoming_league_odds(
                                sk,
                                datetime.now(timezone.utc) - timedelta(hours=2),
                                datetime.now(timezone.utc) + timedelta(hours=48),
                            )
                        for ev_od in odds_cache.get(sk) or []:
                            eh, ea = ev_od.get("home_team", ""), ev_od.get("away_team", "")
                            if analyzer._norm_name(eh) == analyzer._norm_name(home) or analyzer._norm_name(ea) == analyzer._norm_name(away):
                                api_odds = analyzer.extract_best_odds(ev_od.get("bookmakers") or [], eh, ea)
                                for ok, ov in api_odds.items():
                                    if ov is not None:
                                        merged_odds[ok] = ov
                                break
                    ex_analiz["odds"] = merged_odds
                    rec["analiz"] = ex_analiz
                    merged[rec["id"]] = rec
                    continue

            # Yeni mac yalnizca henuz baslamamissa (pre) eklenir
            if m.get("durum") != "pre":
                continue

            g_h = analyzer.get_team_global_metrics(home, True, sk) if hasattr(analyzer, "get_team_global_metrics") else None
            g_a = analyzer.get_team_global_metrics(away, False, sk) if hasattr(analyzer, "get_team_global_metrics") else None
            h_metrics = g_h or analyzer.get_team_metrics(played_history, home, is_home=True)
            a_metrics = g_a or analyzer.get_team_metrics(played_history, away, is_home=False)

            if not h_metrics:
                st_h = team_stats.get(f"{sk}:{m.get('ev_id')}")
                if st_h:
                    h_metrics = {"team": home, "goals_for": st_h["gf"], "goals_against": st_h["ga"], "form": "Lig Ortalamasi"}
            if not a_metrics:
                st_a = team_stats.get(f"{sk}:{m.get('dep_id')}")
                if st_a:
                    a_metrics = {"team": away, "goals_for": st_a["gf"], "goals_against": st_a["ga"], "form": "Lig Ortalamasi"}

            # 1. Mevcut veya ESPN mac onu oranlarini al (dolu olan oran ezilmez)
            odds = dict(m.get("odds") or {"MS1": None, "MSX": None, "MS2": None, "Over_2_5": None})
            _prev_rec = existing_by_id.get(mid)
            if isinstance(_prev_rec, dict) and isinstance(_prev_rec.get("analiz"), dict):
                for _ok, _ov in (_prev_rec["analiz"].get("odds") or {}).items():
                    if isinstance(_ov, (int, float)) and not isinstance(odds.get(_ok), (int, float)):
                        odds[_ok] = _ov
            # 2. The Odds API'den lig bazli gercek Avrupa buro oranlarini eslestir
            if not all(odds.get(k) for k in ("MS1", "MSX", "MS2", "Over_2_5")):
                if sk not in odds_cache:
                    from datetime import timezone
                    odds_cache[sk] = analyzer.get_upcoming_league_odds(
                        sk,
                        datetime.now(timezone.utc) - timedelta(hours=2),
                        datetime.now(timezone.utc) + timedelta(hours=48),
                    )
                for ev_od in odds_cache.get(sk) or []:
                    eh, ea = ev_od.get("home_team", ""), ev_od.get("away_team", "")
                    if analyzer._norm_name(eh) == analyzer._norm_name(home) or analyzer._norm_name(ea) == analyzer._norm_name(away):
                        api_odds = analyzer.extract_best_odds(ev_od.get("bookmakers") or [], eh, ea)
                        for ok, ov in api_odds.items():
                            if ov is not None:
                                odds[ok] = ov
                        break

            analiz = analyzer.calculate_analysis(h_metrics, a_metrics, odds)
            if analiz is None:
                print(f"[VERISIZ_ELENDI] id={mid} | {kickoff_str} | {lig_title} | {home} - {away}")
                merged.pop(mid, None)
                skipped_no_data += 1
                continue

            prev_rec = merged.get(mid) or existing_by_sig.get(sig) or {}
            prev_yorum = str(prev_rec.get("ai_yorum") or "").strip()
            rec = {
                "id": mid,
                "sport_key": sk,
                "tarih_saat": kickoff_str,
                "lig": lig_title,
                "ev_sahibi": home,
                "deplasman": away,
                "ev_form": norm_team_form(all_played_history, home) or norm_team_form(played_history, home) or ((h_metrics or {}).get("form") if "-" in str((h_metrics or {}).get("form", "")) else ""),
                "dep_form": norm_team_form(all_played_history, away) or norm_team_form(played_history, away) or ((a_metrics or {}).get("form") if "-" in str((a_metrics or {}).get("form", "")) else ""),
                "analiz": analiz,
                "ai_yorum": prev_yorum,
                "ai_durum": prev_rec.get("ai_durum") or ("tamamlandi" if prev_yorum else "bekliyor"),
            }
            rec["tam_istatistikler"] = bulten_olustur.compute_all_statistics(rec)
            merged[mid] = rec
            added += 1
            freshly_analyzed_ids.add(mid)
            if (
                tracking_fresh
                and tracking_db is not None
                and tracking_mod is not None
                and mid in freshly_analyzed_ids
                and rec.get("tarih_saat") == kickoff_str
                and rec.get("analiz") is analiz
                and bool((analiz or {}).get("probabilities"))
                and str(m.get("durum") or "").strip().lower() == "pre"
                and dt_obj > now_tr
            ):
                try:
                    ok_rec, _rec_reason = tracking_mod.register_live_pre_match_prediction(
                        rec,
                        source_file="gunluk_bulten.json",
                        fixture_status=m.get("durum"),
                        database=tracking_db,
                        newly_analyzed=True,
                    )
                    if ok_rec:
                        live_recorded += 1
                except Exception as _track_err:
                    _err_msg = f"{mid} canli tahmin kaydi basarisiz: {_track_err}"
                    tracking_errors.append(_err_msg)
                    print(f"[Takip Hata] {_err_msg}")

    arch_updated = enrich_archive_scores(fiksturler)
    if arch_updated:
        print(f"[Arsiv] {arch_updated} gecmis macin MS/IY skoru tamamlandi.")
    final_list = sorted([x for x in merged.values() if _has_match_analysis_data(x)], key=lambda x: x.get("tarih_saat", ""))
    bulten_olustur.save_bulletin_atomic(BULTEN_PATH, final_list)
    if tracking_db is not None and tracking_mod is not None:
        try:
            settled_live = tracking_mod.sync_match_results(
                tracking_db, source_paths=(BULTEN_PATH, ARCHIVE_PATH)
            )
            if live_recorded > 0 or settled_live > 0:
                tracking_db.setdefault("meta", {})["guncelleme_zamani_utc"] = tracking_mod.utc_now_iso()
                tracking_db["meta"]["uretim_kancasi_bagli"] = tracking_mod.PRODUCTION_HOOK_CONNECTED
                tracking_mod.save_json_atomic(tracking_mod.RECORD_FILE, tracking_db)
                print(f"[Takip] Kaydedilen canli tahmin: {live_recorded} | Sonucu islenen mac: {settled_live}")
            else:
                print(f"[Takip] Kaydedilen canli tahmin: 0 | Sonucu islenen mac: 0")
        except Exception as _track_save_err:
            _err_msg = f"tahmin_kaydi.json yazilamadi: {_track_save_err}"
            tracking_errors.append(_err_msg)
            print(f"[Takip Hata] {_err_msg}")
    if tracking_errors:
        print(f"[Takip Hata Ozeti] {len(tracking_errors)} tahmin kayit hatasi olustu (bulten korundu, kaydedilmeyen tahmin basarili sayilmadi): {tracking_errors}")
    print(f"[Bulten] Toplam: {len(final_list)} | Yeni eklenen: {added} | Verisiz elenen: {skipped_no_data} | 24s dolup silinen: {purged_count}")



def _has_match_analysis_data(item: dict) -> bool:
    if not isinstance(item, dict):
        return False
    analiz = item.get("analiz") if isinstance(item.get("analiz"), dict) else {}
    if str(analiz.get("data_status") or "").strip().lower() == "limited_history":
        return False
    tam = item.get("tam_istatistikler") if isinstance(item.get("tam_istatistikler"), dict) else {}
    tercih = tam.get("sistem_tercihi") if isinstance(tam.get("sistem_tercihi"), dict) else {}
    if str(tercih.get("label") or "").strip().lower() == "veri yetersiz":
        return False
    has_xg = isinstance(analiz.get("home_xg"), (int, float)) and not isinstance(analiz.get("home_xg"), bool) and isinstance(analiz.get("away_xg"), (int, float)) and not isinstance(analiz.get("away_xg"), bool)
    probs = analiz.get("probabilities") if isinstance(analiz.get("probabilities"), dict) else {}
    has_ms = any(isinstance(probs.get(k), (int, float)) and not isinstance(probs.get(k), bool) and probs.get(k) > 0 for k in ("MS1", "MSX", "MS2", "ms1", "msx", "ms2"))
    return has_xg or has_ms


def sanitize_all_fixtures() -> None:
    if not FX_PATH.exists():
        return
    try:
        fx_doc = json.loads(FX_PATH.read_text(encoding="utf-8"))
    except Exception:
        return
    fiksturler = fx_doc.get("fiksturler") or {}
    now_tr = datetime.now(TR_TZ)
    removed_shifted = 0
    removed_dups = 0
    fixed_future = 0

    for sk, matches in list(fiksturler.items()):
        if not isinstance(matches, list):
            continue
        has_modern = any(str(m.get("event_id", "")).isdigit() and len(str(m.get("event_id", ""))) >= 8 for m in matches)
        step1 = []
        for m in matches:
            eid = str(m.get("event_id") or "").strip()
            if eid.isdigit() and len(eid) <= 7 and has_modern:
                removed_shifted += 1
                continue
            step1.append(m)

        espn_date_teams = set()
        for m in step1:
            eid = str(m.get("event_id") or "")
            if eid.isdigit() and len(eid) >= 8:
                d_str = str(m.get("tarih_saat", ""))[:10]
                espn_date_teams.add((d_str, str(m.get("ev_ad", ""))[:5].lower()))
                espn_date_teams.add((d_str, str(m.get("dep_ad", ""))[:5].lower()))

        step2 = []
        seen_eids = set()
        for m in step1:
            eid = str(m.get("event_id") or "")
            if eid in seen_eids:
                removed_dups += 1
                continue
            if eid.startswith(("of2627_", "fd2627_")):
                d_str = str(m.get("tarih_saat", ""))[:10]
                h5 = str(m.get("ev_ad", ""))[:5].lower()
                a5 = str(m.get("dep_ad", ""))[:5].lower()
                if (d_str, h5) in espn_date_teams or (d_str, a5) in espn_date_teams:
                    removed_dups += 1
                    continue
            seen_eids.add(eid)

            dt_obj = parse_tr_dt(m.get("tarih_saat"))
            if dt_obj and dt_obj > now_tr and m.get("durum") != "pre":
                m["durum"] = "pre"
                m["durum_metin"] = "Scheduled"
                m["ev_skor"] = "-"
                m["dep_skor"] = "-"
                if "iy_skor" in m:
                    m["iy_skor"] = ""
                fixed_future += 1

            step2.append(m)

        fiksturler[sk] = sorted(step2, key=lambda x: int(x.get("ts") or 0))

    if removed_shifted or removed_dups or fixed_future:
        fx_doc.setdefault("meta", {})["guncelleme_zamani"] = datetime.now(timezone.utc).isoformat()
        FX_PATH.write_text(json.dumps(fx_doc, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[Sanitasyon] Eski sezon: -{removed_shifted} | Tekrar: -{removed_dups} | Gelecek skor duzeltme: {fixed_future}")


def update_sitemap_xml() -> None:
    today = datetime.now(TR_TZ).strftime("%Y-%m-%d")
    urls = [
        ("https://futbolanalizai.com/", today, "hourly", "1.0"),
        ("https://futbolanalizai.com/canli", today, "always", "0.9"),
        ("https://futbolanalizai.com/ligler", today, "daily", "0.8"),
        ("https://futbolanalizai.com/takimlar", today, "daily", "0.8"),
        ("https://futbolanalizai.com/haberler", today, "hourly", "0.8"),
        ("https://futbolanalizai.com/oran-analiz", today, "daily", "0.8"),
        ("https://futbolanalizai.com/asistan", today, "daily", "0.7"),
        ("https://futbolanalizai.com/analizler", today, "daily", "0.85"),
        ("https://futbolanalizai.com/editor", today, "daily", "0.85"),
        ("https://futbolanalizai.com/rehber", today, "weekly", "0.8"),
        ("https://futbolanalizai.com/hakkimizda", today, "monthly", "0.6"),
    ]
    allowed_league_stems = {
        "turkey-super-league",
        "epl",
        "spain-la-liga",
        "italy-serie-a",
        "germany-bundesliga",
        "france-ligue-one",
        "netherlands-eredivisie",
        "portugal-primeira-liga",
        "uefa-champs-league",
        "uefa-europa-league",
        "uefa-europa-conference-league",
    }
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for loc, mod, freq, prio in urls:
        lines.extend([
            "  <url>",
            f"    <loc>{loc}</loc>",
            f"    <lastmod>{mod}</lastmod>",
            f"    <changefreq>{freq}</changefreq>",
            f"    <priority>{prio}</priority>",
            "  </url>",
        ])
    d_path = BASE_DIR / "ligler"
    if d_path.exists():
        for html_f in sorted(d_path.glob("*.html")):
            if html_f.stem in allowed_league_stems:
                lines.extend([
                    "  <url>",
                    f"    <loc>https://futbolanalizai.com/ligler/{html_f.stem}</loc>",
                    f"    <lastmod>{today}</lastmod>",
                    "    <changefreq>daily</changefreq>",
                    "    <priority>0.8</priority>",
                    "  </url>",
                ])
    major_team_stems = set()
    st_file = BASE_DIR / "takim_istatistikleri.json"
    if st_file.exists():
        try:
            from generate_static_pages import league_slug, slugify_tr
            st_raw = json.loads(st_file.read_text(encoding="utf-8"))
            for r in (st_raw.get("takimlar") if isinstance(st_raw, dict) else st_raw) or []:
                if not isinstance(r, dict):
                    continue
                if league_slug(str(r.get("lig") or "")) in allowed_league_stems and int(r.get("oynanan") or 0) >= 5:
                    tslug = slugify_tr(str(r.get("takim") or ""))
                    if tslug:
                        major_team_stems.add(tslug)
        except Exception:
            pass
    t_path = BASE_DIR / "takimlar"
    if t_path.exists():
        for html_f in sorted(t_path.glob("*.html")):
            if major_team_stems and html_f.stem not in major_team_stems:
                continue
            lines.extend([
                "  <url>",
                f"    <loc>https://futbolanalizai.com/takimlar/{html_f.stem}</loc>",
                f"    <lastmod>{today}</lastmod>",
                "    <changefreq>daily</changefreq>",
                "    <priority>0.7</priority>",
                "  </url>",
            ])
    lines.append("</urlset>")
    (BASE_DIR / "sitemap.xml").write_text(chr(10).join(lines) + chr(10), encoding="utf-8")


def main() -> None:
    take_backup()
    now_tr = datetime.now(TR_TZ)
    espn_cmd = [sys.executable, "espn_otomatik_guncelle.py"]
    if "--full-season" in sys.argv or now_tr.hour == 4:
        espn_cmd.append("--full-season")
        print("[1/4] ESPN TAM SEZON (45 lig/kupa) fikstur ve puan durumlari yenileniyor (0 kredi)...")
    else:
        print("[1/4] ESPN gunluk fikstur, canli skor ve puan durumlari guncelleniyor (0 kredi)...")
    espn_res = subprocess.run(espn_cmd, check=False)
    if espn_res.returncode != 0:
        msg = f"[KRITIK HATA] ESPN veri guncellemesi basarisiz (returncode={espn_res.returncode}). Otomatik bulten eski veriyle devam etmiyor."
        print(msg)
        raise SystemExit(1)

    try:
        import tahmin_takip as _tt_check
        _fx_check = json.loads(FX_PATH.read_text(encoding="utf-8")) if FX_PATH.exists() else {}
        _fresh_ok, _fresh_msg = _tt_check.is_fixture_source_fresh(_fx_check, espn_updated=True, max_age_hours=6.0)
        if not _fresh_ok:
            msg = f"[KRITIK HATA] Fikstur verisi guncel degil ({_fresh_msg}). Otomatik bulten durduruldu."
            print(msg)
            raise SystemExit(1)
    except SystemExit:
        raise
    except Exception as _fx_err:
        msg = f"[KRITIK HATA] Fikstur guncelligi dogrulanamadi ({_fx_err}). Otomatik bulten durduruldu."
        print(msg)
        raise SystemExit(1)

    print("[2/4] Tum liglerde takvim/skor sanitasyonu uygulanıyor...")
    sanitize_all_fixtures()

    print("[3/4] Son 24s + Onunuzdeki 72s mac penceresi ve arsiv hazirlaniyor...")
    sync_72h_matches(espn_updated=True)

    try:
        _b_oran_adet = populate_bulten_espn_odds(BULTEN_PATH)
        print(f"[ORAN] ESPN bulten oranlari guncellendi: {_b_oran_adet} mac")
    except Exception as _b_oran_err:
        print(f"[UYARI] ESPN bulten oran adimi atlandi: {_b_oran_err}")
    print("[4/4] Yeni maclar icin MatchDataProAI yorumlari uretiliyor...")
    import bulten_olustur
    bulten_olustur.main()
    import oran_arsivi_guncelle
    oran_arsivi_guncelle.main()
    try:
        import espn_oran_arsivle
        espn_oran_arsivle.main()
    except Exception as _espn_arsiv_err:
        print(f"[UYARI] ESPN fikstur oran arsivleme adimi atlandi: {_espn_arsiv_err}")
    try:
        import generate_editorial; generate_editorial.main()
    except Exception as _ed_err:
        print(f'[UYARI] Editorial guncelleme atlandi: {_ed_err}')
    update_sitemap_xml()
    print("[TAMAMLANDI] Sistem ve sitemap.xml guncellendi.")




def populate_bulten_espn_odds(bulten_path: Path = BULTEN_PATH) -> int:
    if not bulten_path.exists():
        return 0
    try:
        raw_gb = json.loads(bulten_path.read_text(encoding="utf-8"))
    except Exception:
        return 0
    is_list = isinstance(raw_gb, list)
    maclar = raw_gb if is_list else (raw_gb.get("maclar") or [])
    if not maclar:
        return 0

    try:
        import espn_oran_arsivle as eo
    except Exception:
        return 0

    eids = []
    for m in maclar:
        mid = str(m.get("id") or "")
        if mid.startswith("espn_"):
            eid = mid.replace("espn_", "", 1).strip()
            if eid.isdigit():
                eids.append(eid)
    eids = sorted(set(eids))
    if not eids:
        return 0

    def _cek(eid_val: str):
        url = f"https://site.web.api.espn.com/apis/site/v2/sports/soccer/all/summary?event={eid_val}"
        data = None
        for _attempt in range(2):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=8) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                break
            except Exception:
                continue
        if not isinstance(data, dict):
            return eid_val, None
        pc = data.get("pickcenter") or []
        odds_list = data.get("odds") or []
        if not pc and not odds_list:
            return eid_val, None

        ms1 = msx = ms2 = None
        for src in pc + odds_list:
            if not isinstance(src, dict):
                continue
            ml = src.get("moneyline")
            if isinstance(ml, dict):
                h_obj = ml.get("home") or {}
                d_obj = ml.get("draw") or {}
                a_obj = ml.get("away") or {}
                c1 = eo.american_to_decimal((h_obj.get("close") or {}).get("odds"))
                cx = eo.american_to_decimal((d_obj.get("close") or {}).get("odds"))
                c2 = eo.american_to_decimal((a_obj.get("close") or {}).get("odds"))
                o1 = eo.american_to_decimal((h_obj.get("open") or {}).get("odds")) or c1
                ox = eo.american_to_decimal((d_obj.get("open") or {}).get("odds")) or cx
                o2 = eo.american_to_decimal((a_obj.get("open") or {}).get("odds")) or c2
                if eo.valid_1x2(c1, cx, c2):
                    ms1, msx, ms2 = c1, cx, c2
                    break
                if eo.valid_1x2(o1, ox, o2):
                    ms1, msx, ms2 = o1, ox, o2
                    break
            hto = src.get("homeTeamOdds") or {}
            dto = src.get("drawOdds") or {}
            ato = src.get("awayTeamOdds") or {}
            c1 = eo.american_to_decimal(hto.get("moneyLine"))
            cx = eo.american_to_decimal(dto.get("moneyLine"))
            c2 = eo.american_to_decimal(ato.get("moneyLine"))
            if eo.valid_1x2(c1, cx, c2):
                ms1, msx, ms2 = c1, cx, c2
                break

        ac_u25, ac_a25, kp_u25, kp_a25 = eo.extract_strict_25_totals(pc, odds_list)
        over25 = kp_u25 if kp_u25 is not None else ac_u25
        under25 = kp_a25 if kp_a25 is not None else ac_a25

        if all(v is None for v in (ms1, msx, ms2, over25, under25)):
            return eid_val, None
        return eid_val, {
            "MS1": ms1,
            "MSX": msx,
            "MS2": ms2,
            "Over_2_5": over25,
            "Under_2_5": under25,
        }

    sonuclar = {}
    with ThreadPoolExecutor(max_workers=8) as ex:
        for eid_val, od in ex.map(_cek, eids):
            if od:
                sonuclar[eid_val] = od

    guncellenen = 0
    for m in maclar:
        mid = str(m.get("id") or "")
        eid = mid.replace("espn_", "", 1).strip() if mid.startswith("espn_") else ""
        od = sonuclar.get(eid)
        if not od:
            continue
        analiz = m.setdefault("analiz", {})
        mevcut_odds = dict(analiz.get("odds") or {})
        degisti = False
        for k in ("MS1", "MSX", "MS2", "Over_2_5", "Under_2_5"):
            yeni_val = od.get(k)
            if yeni_val is not None and mevcut_odds.get(k) != yeni_val:
                mevcut_odds[k] = yeni_val
                degisti = True
        if degisti:
            analiz["odds"] = mevcut_odds
            guncellenen += 1

    if guncellenen:
        if is_list:
            bulten_path.write_text(json.dumps(maclar, ensure_ascii=False, indent=2), encoding="utf-8")
        else:
            raw_gb["maclar"] = maclar
            bulten_path.write_text(json.dumps(raw_gb, ensure_ascii=False, indent=2), encoding="utf-8")
    return guncellenen


if __name__ == "__main__":
    main()


def _apply_real_odds_reconciliation(matches: list) -> list:
    try:
        from bulten_olustur import reconcile_match_with_real_odds
        return [reconcile_match_with_real_odds(m)[0] for m in (matches or [])]
    except Exception:
        return matches
