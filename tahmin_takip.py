import argparse
import hashlib
import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
INPUT_FILES = ("gunluk_bulten.json", "gecmis_analizler.json")
ANALYZER_FILE = BASE_DIR / "analyzer.py"
RECORD_FILE = BASE_DIR / "tahmin_kaydi.json"
REPORT_FILE = BASE_DIR / "tahmin_raporu.json"
TR_TZ = timezone(timedelta(hours=3))
EPSILON = 1e-6
PROB_SUM_TOLERANCE = 0.5
PRODUCTION_HOOK_CONNECTED = True
MAX_FIXTURE_AGE_HOURS = 6.0


def utc_now():
    return datetime.now(timezone.utc)


def utc_now_iso(dt=None):
    return (dt or utc_now()).isoformat()


def get_model_version(analyzer_path=None):
    target = Path(analyzer_path) if analyzer_path is not None else ANALYZER_FILE
    if not target.exists():
        return "analyzer_unknown"
    digest = hashlib.sha256(target.read_bytes()).hexdigest()[:12]
    return f"analyzer_sha256_{digest}"


def build_prediction_id(match_id, model_version, timestamp_utc):
    return f"{match_id}|{model_version}|{timestamp_utc}"


def parse_utc_iso(value):
    if not value or not isinstance(value, str):
        return None
    raw = value.strip()
    if not raw:
        return None
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def is_fixture_source_fresh(fx_doc, espn_updated=True, max_age_hours=MAX_FIXTURE_AGE_HOURS, now_dt=None):
    if not espn_updated:
        return False, "ESPN guncellemesi basarisiz (returncode != 0)"
    if not isinstance(fx_doc, dict):
        return False, "Fikstur dokumani gecersiz"

    meta = fx_doc.get("meta")
    if not isinstance(meta, dict):
        return False, "Fikstur meta alani eksik"

    raw_ts = meta.get("updated_at") or meta.get("guncelleme_zamani")
    updated_dt = parse_utc_iso(raw_ts)
    if updated_dt is None:
        return False, "Fikstur meta zaman damgasi eksik veya gecersiz"

    run_dt = now_dt or utc_now()
    age = run_dt - updated_dt
    if age > timedelta(hours=max_age_hours):
        return False, f"Fikstur verisi bayat ({round(age.total_seconds() / 3600.0, 2)} saat)"

    return True, "OK"


def parse_kickoff_utc(value):
    if not value or not isinstance(value, str):
        return None
    raw = value.strip()[:16]
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M"):
        try:
            return datetime.strptime(raw, fmt).replace(tzinfo=TR_TZ).astimezone(timezone.utc)
        except ValueError:
            continue
    return None


def load_json_readonly(path, default):
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_json_atomic(path, data):
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    temp.replace(path)


def parse_score(value):
    if isinstance(value, bool):
        return None
    try:
        score = int(str(value).strip())
        return score if score >= 0 else None
    except (TypeError, ValueError):
        return None


def valid_probability(value):
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
        return number if math.isfinite(number) and 0.0 <= number <= 100.0 else None
    except (TypeError, ValueError):
        return None


def validate_probability_vector(clean_probs):
    issues = []
    triple = ("MS1", "MSX", "MS2")
    if not all(k in clean_probs for k in triple):
        issues.append("Eksik 1X2 olasiliklari")
        triple_sum, triple_valid = None, False
    else:
        triple_sum = round(sum(clean_probs[k] for k in triple), 4)
        triple_valid = abs(triple_sum - 100.0) <= PROB_SUM_TOLERANCE
        if not triple_valid:
            issues.append(f"1X2 toplami 100 degil ({triple_sum})")

    if "Over_2_5" in clean_probs and "Under_2_5" in clean_probs:
        ou_sum = round(clean_probs["Over_2_5"] + clean_probs["Under_2_5"], 4)
        if abs(ou_sum - 100.0) > PROB_SUM_TOLERANCE:
            issues.append(f"Over/Under 2.5 toplami 100 degil ({ou_sum})")

    return {
        "gecerli": len(issues) == 0,
        "uclu_1x2_gecerli": triple_valid,
        "uclu_1x2_toplam": triple_sum,
        "hatalar": issues,
    }


def actual_outcomes(home, away):
    total = home + away
    return {
        "MS1": int(home > away),
        "MSX": int(home == away),
        "MS2": int(home < away),
        "Over_1_5": int(total > 1),
        "Over_2_5": int(total > 2),
        "Under_2_5": int(total < 3),
        "KG_Var": int(home > 0 and away > 0),
    }


def freeze_prediction_payload(match):
    analysis = match.get("analiz") or {}
    raw_probs = analysis.get("probabilities") or {}
    clean_probs, invalid_raw = {}, {}

    for market, val in raw_probs.items():
        parsed = valid_probability(val)
        if parsed is not None:
            clean_probs[market] = parsed
        else:
            invalid_raw[market] = val

    validation = validate_probability_vector(clean_probs)
    if invalid_raw:
        validation["gecerli"] = False
        validation["hatalar"].append(f"Gecersiz olasilik degerleri: {list(invalid_raw.keys())}")

    return {
        "probabilities": clean_probs,
        "olasilik_dogrulama": validation,
        "odds": analysis.get("odds") or {},
        "system_pick": analysis.get("system_pick"),
        "value_picks": analysis.get("value_picks") or [],
        "beklentiler": {
            k: analysis.get(k)
            for k in ("home_xg", "away_xg", "ht_away_xg", "expected_corners", "expected_cards", "iy_expected_corners")
            if analysis.get(k) is not None
        },
        "girdi_ozeti": {
            "ev_form": match.get("ev_form"),
            "dep_form": match.get("dep_form"),
            "sport_key": match.get("sport_key"),
            "veri_kaynagi": analysis.get("veri_kaynagi") or "bilinmiyor",
        },
    }


def register_live_pre_match_prediction(
    match,
    source_file="gunluk_bulten.json",
    fixture_status=None,
    now_dt=None,
    model_version=None,
    database=None,
    newly_analyzed=True,
):
    if not newly_analyzed:
        return False, "Yeni analiz uretilmedi (onbellek kaydi)"

    run_dt = now_dt or utc_now()
    run_iso = utc_now_iso(run_dt)
    m_ver = model_version or get_model_version()
    db = database if database is not None else load_json_readonly(
        RECORD_FILE,
        {
            "meta": {
                "versiyon": "1.6",
                "uretim_kancasi_bagli": PRODUCTION_HOOK_CONNECTED,
                "saat_dilimi": "TR_TZ_UTC+3_to_UTC",
                "olasilik_olcegi": "0-100_kayit_0-1_hesap",
                "olusturma_zamani_utc": run_iso,
            },
            "kayitlar": {},
        },
    )

    match_id = str(match.get("id") or "").strip()
    if not match_id:
        return False, "Eksik mac_id"

    status = str(fixture_status or match.get("durum") or "").strip().lower()
    kickoff_tr = match.get("tarih_saat")
    kickoff_utc = parse_kickoff_utc(kickoff_tr)
    if status != "pre" or kickoff_utc is None or run_dt >= kickoff_utc:
        return False, "Mac oncesi zaman/durum kaniti saglanamadi"

    frozen = freeze_prediction_payload(match)
    if not frozen["probabilities"]:
        return False, "Gecerli olasilik yok"

    kickoff_utc_iso = kickoff_utc.isoformat()
    pred_id = build_prediction_id(match_id, m_ver, run_iso)
    snapshot = {
        "tahmin_kimligi": pred_id,
        "mac_id": match_id,
        "model_surumu": m_ver,
        "kayit_zamani_utc": run_iso,
        "mac_baslangic_tr": kickoff_tr,
        "mac_baslangic_utc": kickoff_utc_iso,
        "tahmin_zamani_dogrulandi": True,
        "performans_kapsami": "canli_dogrulanmis",
        "dondurulmus_tahmin": frozen,
    }

    records = db.setdefault("kayitlar", {})
    existing = records.get(match_id)

    if existing is not None:
        if existing.get("performans_kapsami") == "canli_dogrulanmis" and existing.get("tahmin_zamani_dogrulandi"):
            return False, "Ayni mac icin canli_dogrulanmis ilk tahmin zaten kilitli"
        existing_res = existing.get("sonuc") or {}
        if existing_res.get("tamamlandi") is True or str(existing_res.get("durum") or "").strip().lower() == "post":
            return False, "Tamamlanmis gecmis mac kaydi canli tahmine yukseltilemez"

    if existing is None:
        records[match_id] = {
            "mac_id": match_id,
            "kaynak_dosya": source_file,
            "performans_kapsami": "canli_dogrulanmis",
            "tahmin_zamani_dogrulandi": True,
            "aktif_tahmin_kimligi": pred_id,
            "model_surumu": m_ver,
            "mac_baslangic_tr": kickoff_tr,
            "mac_baslangic_utc": kickoff_utc_iso,
            "lig": match.get("lig"),
            "ev_sahibi": match.get("ev_sahibi"),
            "deplasman": match.get("deplasman"),
            "kayit_zamani_utc": run_iso,
            "dondurulmus_tahmin": frozen,
            "surum_gecmisi": {pred_id: snapshot},
            "sonuc": {"tamamlandi": False, "durum": None, "ev_skor": None, "dep_skor": None, "pazar_sonuclari": {}},
        }
        return True, "Ilk canli_dogrulanmis tahmin mac oncesinde kilitlendi"

    history = existing.setdefault("surum_gecmisi", {})
    if not history:
        old_pid = existing.get("aktif_tahmin_kimligi") or build_prediction_id(
            match_id, existing.get("model_surumu", "gecmis_arsiv"), existing.get("kayit_zamani_utc", "unknown")
        )
        history[old_pid] = {
            "tahmin_kimligi": old_pid,
            "mac_id": match_id,
            "model_surumu": existing.get("model_surumu", "gecmis_arsiv"),
            "kayit_zamani_utc": existing.get("kayit_zamani_utc"),
            "mac_baslangic_tr": existing.get("mac_baslangic_tr"),
            "mac_baslangic_utc": existing.get("mac_baslangic_utc"),
            "tahmin_zamani_dogrulandi": bool(existing.get("tahmin_zamani_dogrulandi", False)),
            "performans_kapsami": existing.get("performans_kapsami", "gecmis_dogrulanmamis"),
            "dondurulmus_tahmin": existing.get("dondurulmus_tahmin"),
        }

    history[pred_id] = snapshot
    existing["performans_kapsami"] = snapshot["performans_kapsami"]
    existing["tahmin_zamani_dogrulandi"] = snapshot["tahmin_zamani_dogrulandi"]
    existing["aktif_tahmin_kimligi"] = snapshot["tahmin_kimligi"]
    existing["model_surumu"] = snapshot["model_surumu"]
    existing["kayit_zamani_utc"] = snapshot["kayit_zamani_utc"]
    existing["mac_baslangic_tr"] = snapshot["mac_baslangic_tr"]
    existing["mac_baslangic_utc"] = snapshot["mac_baslangic_utc"]
    existing["dondurulmus_tahmin"] = snapshot["dondurulmus_tahmin"]
    if match.get("lig"):
        existing["lig"] = match.get("lig")
    if match.get("ev_sahibi"):
        existing["ev_sahibi"] = match.get("ev_sahibi")
    if match.get("deplasman"):
        existing["deplasman"] = match.get("deplasman")
    return True, "Gecmis snapshot korunarak ilk canli_dogrulanmis tahmin kilitlendi"


def sync_match_results(database, source_paths=None, run_dt=None):
    if not isinstance(database, dict):
        return 0
    records = database.get("kayitlar")
    if not isinstance(records, dict) or not records:
        return 0

    paths = tuple(Path(p) for p in source_paths) if source_paths is not None else tuple(BASE_DIR / fn for fn in INPUT_FILES)
    run_iso = utc_now_iso(run_dt)
    settled_count = 0

    for path in paths:
        data = load_json_readonly(path, [])
        if not isinstance(data, list):
            continue
        for match in data:
            if not isinstance(match, dict):
                continue
            match_id = str(match.get("id") or "").strip()
            if not match_id or match_id not in records:
                continue
            if str(match.get("durum") or "").strip().lower() != "post":
                continue

            home = parse_score(match.get("ev_skor"))
            away = parse_score(match.get("dep_skor"))
            if home is None or away is None:
                continue

            existing = records[match_id]
            result = existing.setdefault("sonuc", {})
            if result.get("tamamlandi"):
                continue

            outcomes = actual_outcomes(home, away)
            all_markets = set((existing.get("dondurulmus_tahmin") or {}).get("probabilities", {}).keys())
            for snap in (existing.get("surum_gecmisi") or {}).values():
                all_markets.update((snap.get("dondurulmus_tahmin") or {}).get("probabilities", {}).keys())

            result.update({
                "tamamlandi": True,
                "durum": "post",
                "ev_skor": home,
                "dep_skor": away,
                "toplam_gol": home + away,
                "pazar_sonuclari": {mkt: outcomes[mkt] for mkt in all_markets if mkt in outcomes},
                "eslesme_zamani_utc": run_iso,
            })
            settled_count += 1

    return settled_count


def inspect_and_sync_historical(dry_run=True):
    run_dt = utc_now()
    run_iso = utc_now_iso(run_dt)
    model_ver = get_model_version()
    database = load_json_readonly(
        RECORD_FILE,
        {
            "meta": {
                "versiyon": "1.6",
                "uretim_kancasi_bagli": PRODUCTION_HOOK_CONNECTED,
                "saat_dilimi": "TR_TZ_UTC+3_to_UTC",
                "olasilik_olcegi": "0-100_kayit_0-1_hesap",
                "olusturma_zamani_utc": run_iso,
            },
            "kayitlar": {},
        },
    )

    records = database.setdefault("kayitlar", {})
    counts_by_file = {}
    source_matches = []
    for filename in INPUT_FILES:
        data = load_json_readonly(BASE_DIR / filename, [])
        valid_rows = 0
        if isinstance(data, list):
            for m in data:
                if isinstance(m, dict) and m.get("id"):
                    row = dict(m)
                    row["_source_file"] = filename
                    source_matches.append(row)
                    valid_rows += 1
        counts_by_file[filename] = valid_rows

    imported_unverified, invalid_prob_records = 0, 0
    for match in source_matches:
        match_id = str(match["id"])
        if match_id not in records:
            kickoff_utc = parse_kickoff_utc(match.get("tarih_saat"))
            frozen = freeze_prediction_payload(match)
            if not frozen["olasilik_dogrulama"]["gecerli"]:
                invalid_prob_records += 1
            pred_id = build_prediction_id(match_id, "gecmis_arsiv", run_iso)
            snapshot = {
                "tahmin_kimligi": pred_id,
                "mac_id": match_id,
                "model_surumu": "gecmis_arsiv",
                "kayit_zamani_utc": run_iso,
                "mac_baslangic_tr": match.get("tarih_saat"),
                "mac_baslangic_utc": kickoff_utc.isoformat() if kickoff_utc else None,
                "tahmin_zamani_dogrulandi": False,
                "performans_kapsami": "gecmis_dogrulanmamis",
                "dondurulmus_tahmin": frozen,
            }
            records[match_id] = {
                "mac_id": match_id,
                "kaynak_dosya": match["_source_file"],
                "performans_kapsami": "gecmis_dogrulanmamis",
                "tahmin_zamani_dogrulandi": False,
                "aktif_tahmin_kimligi": pred_id,
                "model_surumu": "gecmis_arsiv",
                "mac_baslangic_tr": match.get("tarih_saat"),
                "mac_baslangic_utc": kickoff_utc.isoformat() if kickoff_utc else None,
                "lig": match.get("lig"),
                "ev_sahibi": match.get("ev_sahibi"),
                "deplasman": match.get("deplasman"),
                "kayit_zamani_utc": run_iso,
                "dondurulmus_tahmin": frozen,
                "surum_gecmisi": {pred_id: snapshot},
                "sonuc": {"tamamlandi": False, "durum": None, "ev_skor": None, "dep_skor": None, "pazar_sonuclari": {}},
            }
            imported_unverified += 1

    settled_count = sync_match_results(database, run_dt=run_dt)

    database["meta"]["uretim_kancasi_bagli"] = PRODUCTION_HOOK_CONNECTED
    database["meta"]["guncelleme_zamani_utc"] = run_iso
    database["meta"]["aktif_analyzer_surumu"] = model_ver
    if not dry_run:
        save_json_atomic(RECORD_FILE, database)

    return database, {
        "kaynak_dosya_sayimlari": counts_by_file,
        "toplam_incelenen_kayit": len(source_matches),
        "yeni_gecmis_dogrulanmamis": imported_unverified,
        "sonuclandirilan_mac": settled_count,
        "olasilik_uyarili_kayit": invalid_prob_records,
        "toplam_depo_kaydi": len(records),
    }


def _accumulate_prediction(bucket, frozen, outcomes):
    validation = frozen.get("olasilik_dogrulama") or {}
    predictions = frozen.get("probabilities") or {}

    if validation.get("uclu_1x2_gecerli") and all(k in outcomes for k in ("MS1", "MSX", "MS2")):
        p_vec = [valid_probability(predictions[k]) / 100.0 for k in ("MS1", "MSX", "MS2")]
        y_vec = [outcomes[k] for k in ("MS1", "MSX", "MS2")]
        if sum(y_vec) == 1 and all(y in (0, 1) for y in y_vec):
            bucket["mc"].append({
                "brier": sum((p - y) ** 2 for p, y in zip(p_vec, y_vec)),
                "log_loss": -math.log(min(max(p_vec[y_vec.index(1)], EPSILON), 1.0 - EPSILON)),
                "rps": 0.5 * ((p_vec[0] - y_vec[0]) ** 2 + ((p_vec[0] + p_vec[1]) - (y_vec[0] + y_vec[1])) ** 2),
            })

    for market, prob in predictions.items():
        if market not in outcomes:
            continue
        p_raw = valid_probability(prob)
        y = outcomes[market]
        if p_raw is None or y not in (0, 1):
            continue
        p = p_raw / 100.0
        clipped = min(max(p, EPSILON), 1.0 - EPSILON)
        bucket["bin"].setdefault(market, []).append({
            "p": p,
            "y": y,
            "brier": (p - y) ** 2,
            "log_loss": -(y * math.log(clipped) + (1 - y) * math.log(1 - clipped)),
        })

    bucket["count"] += 1


def _aggregate_bucket(bucket, count_key="degerlendirilen_mac_sayisi"):
    mc_items = bucket["mc"]
    mc_out = None
    if mc_items:
        n_mc = len(mc_items)
        mc_out = {
            "N": n_mc,
            "brier_score_1x2": round(sum(x["brier"] for x in mc_items) / n_mc, 6),
            "log_loss_1x2": round(sum(x["log_loss"] for x in mc_items) / n_mc, 6),
            "rps_1x2": round(sum(x["rps"] for x in mc_items) / n_mc, 6),
        }
    bin_out = {}
    for mkt, vals in bucket["bin"].items():
        n = len(vals)
        bin_out[mkt] = {
            "N": n,
            "ortalama_tahmin_yuzde": round(sum(x["p"] for x in vals) / n * 100.0, 2),
            "gerceklesme_yuzde": round(sum(x["y"] for x in vals) / n * 100.0, 2),
            "brier_score": round(sum(x["brier"] for x in vals) / n, 6),
            "log_loss": round(sum(x["log_loss"] for x in vals) / n, 6),
        }
    return {count_key: bucket["count"], "cok_sinifli_1x2": mc_out, "ikili_pazarlar": bin_out}


def _compute_nba_verified_performance() -> dict:
    nba_p = BASE_DIR / "nba" / "gunluk_nba.json"
    if not nba_p.exists():
        return {"durum": "hesaplanmadi", "neden": "nba/gunluk_nba.json bulunamadi."}
    try:
        nd = json.loads(nba_p.read_text(encoding="utf-8"))
    except Exception:
        return {"durum": "hesaplanmadi", "neden": "nba/gunluk_nba.json okunamadi."}

    seen = set()
    tot_n = 0
    win_hits = 0
    ou_n = 0
    ou_hits = 0
    abs_err_sum = 0.0
    err_n = 0

    for item in (nd.get("gecmis_analizler") or []) + (nd.get("maclar") or []):
        if not isinstance(item, dict):
            continue
        mid = str(item.get("id") or "").strip()
        if not mid or mid in seen:
            continue
        if str(item.get("durum_kod") or "").lower() != "post":
            continue
        hs = item.get("ev_skor")
        as_ = item.get("dep_skor")
        if not isinstance(hs, (int, float)) or not isinstance(as_, (int, float)) or (hs == 0 and as_ == 0):
            continue
        proj = item.get("projeksiyon") if isinstance(item.get("projeksiyon"), dict) else {}
        win_p = proj.get("ev_galibiyet_olasilik")
        if not isinstance(win_p, (int, float)):
            continue
        seen.add(mid)
        tot_n += 1
        actual_home_win = 1 if hs > as_ else 0
        pred_home_win = 1 if float(win_p) >= 50.0 else 0
        if actual_home_win == pred_home_win:
            win_hits += 1

        exp_tot = proj.get("beklenen_toplam")
        if isinstance(exp_tot, (int, float)):
            abs_err_sum += abs(float(exp_tot) - float(hs + as_))
            err_n += 1

        barem = proj.get("total_barem")
        ust_p = proj.get("ust_olasilik")
        if isinstance(barem, (int, float)) and isinstance(ust_p, (int, float)) and float(hs + as_) != float(barem):
            ou_n += 1
            actual_over = 1 if float(hs + as_) > float(barem) else 0
            pred_over = 1 if float(ust_p) >= 50.0 else 0
            if actual_over == pred_over:
                ou_hits += 1

    if tot_n == 0:
        return {"durum": "hesaplanmadi", "neden": "Arsivde final skoru ve projeksiyonu olan bitmis NBA maci henuz yok."}

    return {
        "durum": "aktif",
        "degerlendirilen_mac_sayisi": tot_n,
        "taraf_isabet_yuzde": round(win_hits / tot_n * 100.0, 2),
        "barem_degerlendirilen_sayisi": ou_n,
        "barem_isabet_yuzde": round(ou_hits / ou_n * 100.0, 2) if ou_n > 0 else None,
        "ortalama_toplam_sayi_sapmasi": round(abs_err_sum / err_n, 2) if err_n > 0 else None,
    }


def calculate_metrics(database, dry_run=True):
    unique_match_bucket = {"count": 0, "mc": [], "bin": {}}
    league_buckets = {}
    excluded_unverified, excluded_invalid = 0, 0

    for record in database.get("kayitlar", {}).values():
        result = record.get("sonuc") or {}
        outcomes = result.get("pazar_sonuclari") or {}

        if record.get("performans_kapsami") != "canli_dogrulanmis" or not record.get("tahmin_zamani_dogrulandi"):
            excluded_unverified += 1
        elif result.get("tamamlandi"):
            primary_frozen = record.get("dondurulmus_tahmin") or {}
            primary_val = primary_frozen.get("olasilik_dogrulama") or {}
            if not primary_val.get("gecerli", False):
                excluded_invalid += 1
            else:
                _accumulate_prediction(unique_match_bucket, primary_frozen, outcomes)
                lig_ad = str(record.get("lig") or primary_frozen.get("lig") or "").strip()
                if lig_ad:
                    lb = league_buckets.setdefault(lig_ad, {"count": 0, "mc": [], "bin": {}})
                    _accumulate_prediction(lb, primary_frozen, outcomes)

    lig_performans = {}
    for lig_ad, lb in sorted(league_buckets.items(), key=lambda kv: (-kv[1]["count"], kv[0])):
        lig_performans[lig_ad] = _aggregate_bucket(lb, count_key="degerlendirilen_mac_sayisi")

    report = {
        "olusturma_zamani_utc": utc_now_iso(),
        "uretim_kancasi_bagli": PRODUCTION_HOOK_CONNECTED,
        "kapsam": "canli_dogrulanmis",
        "genel_olcum_yontemi": "tek_model_benzersiz_mac_ilk_kilitli_tahmin",
        "degerlendirilen_mac_sayisi": unique_match_bucket["count"],
        "dislanan_gecmis_dogrulanmamis_sayisi": excluded_unverified,
        "dislanan_gecersiz_olasilik_sayisi": excluded_invalid,
        "genel_performans": _aggregate_bucket(unique_match_bucket, count_key="degerlendirilen_mac_sayisi"),
        "lig_performans": lig_performans,
        "nba_performans": _compute_nba_verified_performance(),
        "sayisal_hatalar_mae_rmse": {
            "durum": "hesaplanmadi",
            "neden": "Kaynak semada gerceklesen korner, kart veya xG verisi bulunmuyor.",
        },
    }
    if not dry_run:
        save_json_atomic(REPORT_FILE, report)
    return report


def run_self_tests():
    test_db = {"meta": {}, "kayitlar": {}}
    t_before = datetime(2026, 12, 8, 10, 0, tzinfo=timezone.utc)

    past_match = {
        "id": "espn_900001",
        "tarih_saat": "2026-12-01 20:00",
        "durum": "post",
        "ev_skor": 2,
        "dep_skor": 1,
        "analiz": {"probabilities": {"MS1": 60.0, "MSX": 25.0, "MS2": 15.0}},
    }
    assert register_live_pre_match_prediction(past_match, now_dt=t_before, database=test_db)[0] is False

    cached_match = {
        "id": "espn_900099",
        "tarih_saat": "2026-12-08 20:00",
        "durum": "pre",
        "analiz": {"probabilities": {"MS1": 60.0, "MSX": 25.0, "MS2": 15.0}},
    }
    assert register_live_pre_match_prediction(cached_match, now_dt=t_before, database=test_db, newly_analyzed=False)[0] is False

    # Tamamlanmis gecmis mac kaydi canli tahmine yukseltilmemeli
    completed_hist = {
        "tahmin_kimligi": "espn_900004|gecmis_arsiv|old",
        "mac_id": "espn_900004",
        "model_surumu": "gecmis_arsiv",
        "kayit_zamani_utc": "2026-12-01T00:00:00+00:00",
        "mac_baslangic_tr": "2026-12-08 20:00",
        "mac_baslangic_utc": "2026-12-08T17:00:00+00:00",
        "tahmin_zamani_dogrulandi": False,
        "performans_kapsami": "gecmis_dogrulanmamis",
        "dondurulmus_tahmin": freeze_prediction_payload({
            "analiz": {"probabilities": {"MS1": 40.0, "MSX": 30.0, "MS2": 30.0}}
        }),
        "surum_gecmisi": {},
        "sonuc": {"tamamlandi": True, "durum": "post", "ev_skor": 1, "dep_skor": 0, "pazar_sonuclari": actual_outcomes(1, 0)},
    }
    completed_hist["surum_gecmisi"][completed_hist["tahmin_kimligi"]] = json.loads(json.dumps(completed_hist))
    test_db["kayitlar"]["espn_900004"] = completed_hist

    live_upgrade_on_completed = {
        "id": "espn_900004",
        "tarih_saat": "2026-12-08 20:00",
        "durum": "pre",
        "analiz": {"probabilities": {"MS1": 70.0, "MSX": 20.0, "MS2": 10.0}},
    }
    ok_comp, _ = register_live_pre_match_prediction(live_upgrade_on_completed, now_dt=t_before, database=test_db)
    assert ok_comp is False
    assert test_db["kayitlar"]["espn_900004"]["performans_kapsami"] == "gecmis_dogrulanmamis"
    assert test_db["kayitlar"]["espn_900004"]["dondurulmus_tahmin"]["probabilities"]["MS1"] == 40.0

    # Gercek mac oncesi tek canli tahmin kaydi ve sonradan eslesen sonucun tek mac uzerinden Brier olcumu
    future_first = {
        "id": "espn_900002",
        "tarih_saat": "2026-12-08 20:00",
        "durum": "pre",
        "analiz": {"probabilities": {"MS1": 60.0, "MSX": 25.0, "MS2": 15.0, "KG_Var": 50.0}},
    }
    future_overwrite_attempt = {
        "id": "espn_900002",
        "tarih_saat": "2026-12-08 20:00",
        "durum": "pre",
        "analiz": {"probabilities": {"MS1": 85.0, "MSX": 10.0, "MS2": 5.0, "KG_Var": 75.0}},
    }
    assert register_live_pre_match_prediction(future_first, now_dt=t_before, database=test_db)[0] is True
    assert register_live_pre_match_prediction(future_overwrite_attempt, now_dt=t_before, database=test_db)[0] is False
    assert test_db["kayitlar"]["espn_900002"]["dondurulmus_tahmin"]["probabilities"]["MS1"] == 60.0
    assert len(test_db["kayitlar"]["espn_900002"]["surum_gecmisi"]) == 1

    test_db["kayitlar"]["espn_900002"]["sonuc"] = {
        "tamamlandi": True,
        "durum": "post",
        "ev_skor": 2,
        "dep_skor": 1,
        "pazar_sonuclari": actual_outcomes(2, 1),
    }
    rep = calculate_metrics(test_db, dry_run=True)
    assert rep["degerlendirilen_mac_sayisi"] == 1
    # Tek mac (MS1=%60, MSX=%25, MS2=%15; ev sahibi galibiyeti): (0.60-1)^2 + 0.25^2 + 0.15^2 = 0.245
    assert abs(rep["genel_performans"]["cok_sinifli_1x2"]["brier_score_1x2"] - 0.245) < 1e-6
    assert abs(rep["genel_performans"]["cok_sinifli_1x2"]["rps_1x2"] - 0.09125) < 1e-6

    assert is_fixture_source_fresh({"meta": {"updated_at": "2026-12-08T08:00:00+00:00"}}, True, 6.0, t_before)[0] is True
    assert is_fixture_source_fresh({"meta": {"updated_at": "2026-12-08T01:00:00+00:00"}}, True, 6.0, t_before)[0] is False
    assert is_fixture_source_fresh({"meta": {"updated_at": "2026-12-08T08:00:00+00:00"}}, False, 6.0, t_before)[0] is False

    print("[SELF-TEST] PASS - tahmin_takip.py birim testleri (tek mac Brier=0.245) basarili.")


def main():
    parser = argparse.ArgumentParser(description="Bagimsiz Tahmin Takip Modulu")
    parser.add_argument("--write", action="store_true", help="tahmin_kaydi.json ve tahmin_raporu.json dosyalarini yaz")
    parser.add_argument("--self-test", action="store_true", help="Sentetik birim testlerini calistir")
    args = parser.parse_args()

    if args.self_test:
        run_self_tests()
        return

    dry_run = not args.write
    database, summary = inspect_and_sync_historical(dry_run=dry_run)
    report = calculate_metrics(database, dry_run=dry_run)

    print(f"Mod: {'DRY-RUN (dosya yazilmadi)' if dry_run else 'WRITE'}")
    print("Uretim Akisi Baglantisi (PRODUCTION_HOOK_CONNECTED):", PRODUCTION_HOOK_CONNECTED)
    print("Kaynak Dosya Sayimlari:", summary["kaynak_dosya_sayimlari"])
    print("Toplam Incelenen Gecmis Kayit:", summary["toplam_incelenen_kayit"])
    print("gecmis_dogrulanmamis Siniflandirilan:", summary["yeni_gecmis_dogrulanmamis"])
    print("Performans Hesabina Alinan Dogrulanmis Mac:", report["degerlendirilen_mac_sayisi"])
    print("Performans Hesabindan Dislanan Gecmis Kayit:", report["dislanan_gecmis_dogrulanmamis_sayisi"])


if __name__ == "__main__":
    main()