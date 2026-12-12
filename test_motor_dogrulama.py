import json
import subprocess
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import analyzer
import tam_otomatik_bulten as tob
import tahmin_takip as tt


def test_madde_3_extract_best_odds():
    bookmakers = [
        {
            "key": "bookie_low",
            "markets": [
                {
                    "key": "h2h",
                    "outcomes": [
                        {"name": "Galatasaray", "price": 1.85},
                        {"name": "Draw", "price": 3.40},
                        {"name": "Fenerbahce", "price": 3.90},
                    ],
                },
                {
                    "key": "totals",
                    "outcomes": [
                        {"name": "Over", "point": 2.5, "price": 1.72},
                    ],
                },
            ],
        },
        {
            "key": "bookie_high",
            "markets": [
                {
                    "key": "h2h",
                    "outcomes": [
                        {"name": "Galatasaray", "price": 2.05},
                        {"name": "Draw", "price": 3.65},
                        {"name": "Fenerbahce", "price": 4.30},
                    ],
                },
                {
                    "key": "totals",
                    "outcomes": [
                        {"name": "Over", "point": 2.5, "price": 1.91},
                    ],
                },
            ],
        },
        {
            "key": "bookie_invalid",
            "markets": [
                {
                    "key": "h2h",
                    "outcomes": [
                        {"name": "Galatasaray", "price": 1.00},
                        {"name": "Draw", "price": -5.0},
                        {"name": "Fenerbahce", "price": None},
                    ],
                }
            ],
        },
    ]
    best = analyzer.extract_best_odds(bookmakers, "Galatasaray", "Fenerbahce")
    assert best["MS1"] == 2.05
    assert best["MSX"] == 3.65
    assert best["MS2"] == 4.30
    assert best["Over_2_5"] == 1.91


def test_madde_4_and_5_tercih_yok_and_prob_sum():
    no_xg_home = {"goals_for": 1.15, "goals_against": 1.15, "lg_home_avg": 1.35, "lg_away_avg": 1.25}
    no_xg_away = {"goals_for": 1.10, "goals_against": 1.15, "lg_home_avg": 1.35, "lg_away_avg": 1.25}
    res_stats = analyzer.calculate_analysis(no_xg_home, no_xg_away, {"MS1": 2.65, "MSX": 3.05, "MS2": 2.75, "Over_2_5": 2.25})
    assert res_stats is not None
    assert res_stats["veri_kaynagi"] == "Gercek Takim Istatistikleri"
    assert analyzer.calculate_analysis({"goals_for": 1.15, "goals_against": 1.15}, {"goals_for": 1.10, "goals_against": 1.15}, {"MS1": 2.65, "MSX": 3.05, "MS2": 2.75, "Over_2_5": 2.25}) is None

    balanced_home = {"api_xg": 1.15, "goals_for": 1.15, "goals_against": 1.15, "lg_home_avg": 1.35, "lg_away_avg": 1.25}
    balanced_away = {"api_xg": 1.10, "goals_for": 1.10, "goals_against": 1.15, "lg_home_avg": 1.35, "lg_away_avg": 1.25}
    res = analyzer.calculate_analysis(balanced_home, balanced_away, {"MS1": 2.65, "MSX": 3.05, "MS2": 2.75, "Over_2_5": 2.25})
    assert res is not None
    assert res["veri_kaynagi"] == "Gercek API xG"
    probs = res["probabilities"]
    assert round(probs["MS1"] + probs["MSX"] + probs["MS2"], 4) == 100.0
    assert res["system_pick"]["market"] == "NONE"
    assert res["system_pick"]["label"] == "TERCİH YOK"
    assert res["system_pick"]["prob"] is None
    assert res["system_pick"]["odd"] is None
    assert analyzer.calculate_analysis(None, None, {}) is None


def test_madde_1_and_2_hook_completed_guard_and_espn_failure():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_p = Path(tmp)
        rec_f = tmp_p / "tahmin_kaydi.json"
        rep_f = tmp_p / "tahmin_raporu.json"
        bulten_f = tmp_p / "gunluk_bulten.json"
        arch_f = tmp_p / "gecmis_analizler.json"
        fx_f = tmp_p / "lig_fiksturleri.json"
        st_f = tmp_p / "lig_puan_durumlari.json"
        kat_f = tmp_p / "api_futbol_katalogu.json"
        bak_d = tmp_p / "yedekler"

        now_utc = datetime.now(timezone.utc)
        now_tr = datetime.now(tob.TR_TZ)
        fut_str = (now_tr + timedelta(hours=8)).strftime("%Y-%m-%d %H:%M")

        # Tamamlanmis gecmis mac kaydi: canli tahmine yukseltilmemeli
        completed_snap = {
            "tahmin_kimligi": "espn_777099|gecmis_arsiv|old",
            "mac_id": "espn_777099",
            "model_surumu": "gecmis_arsiv",
            "kayit_zamani_utc": "2026-12-01T00:00:00+00:00",
            "mac_baslangic_tr": fut_str,
            "mac_baslangic_utc": tt.parse_kickoff_utc(fut_str).isoformat(),
            "tahmin_zamani_dogrulandi": False,
            "performans_kapsami": "gecmis_dogrulanmamis",
            "dondurulmus_tahmin": tt.freeze_prediction_payload({
                "analiz": {"probabilities": {"MS1": 30.0, "MSX": 40.0, "MS2": 30.0}}
            }),
        }
        tt.save_json_atomic(rec_f, {
            "meta": {"versiyon": "1.6"},
            "kayitlar": {
                "espn_777099": {
                    "mac_id": "espn_777099",
                    "performans_kapsami": "gecmis_dogrulanmamis",
                    "tahmin_zamani_dogrulandi": False,
                    "aktif_tahmin_kimligi": completed_snap["tahmin_kimligi"],
                    "model_surumu": "gecmis_arsiv",
                    "dondurulmus_tahmin": completed_snap["dondurulmus_tahmin"],
                    "surum_gecmisi": {completed_snap["tahmin_kimligi"]: json.loads(json.dumps(completed_snap))},
                    "sonuc": {"tamamlandi": True, "durum": "post", "ev_skor": 1, "dep_skor": 0, "pazar_sonuclari": tt.actual_outcomes(1, 0)},
                }
            },
        })

        fx_payload = {
            "meta": {"updated_at": (now_utc - timedelta(minutes=10)).isoformat()},
            "fiksturler": {
                "soccer_test": [
                    {
                        "event_id": "777099",
                        "ev_ad": "Old Done Home",
                        "dep_ad": "Old Done Away",
                        "tarih_saat": fut_str,
                        "durum": "pre",
                        "odds": {"MS1": 1.80, "MSX": 3.50, "MS2": 4.20, "Over_2_5": 1.90},
                    },
                    {
                        "event_id": "777001",
                        "ev_ad": "Alpha FC",
                        "dep_ad": "Beta FC",
                        "tarih_saat": fut_str,
                        "durum": "pre",
                        "odds": {"MS1": 1.95, "MSX": 3.40, "MS2": 3.80, "Over_2_5": 1.85},
                    },
                ]
            },
        }
        fx_f.write_text(json.dumps(fx_payload), encoding="utf-8")
        st_f.write_text("{}", encoding="utf-8")
        kat_f.write_text("[]", encoding="utf-8")
        arch_f.write_text("[]", encoding="utf-8")
        bulten_f.write_text("[]", encoding="utf-8")

        an_first = {
            "veri_kaynagi": "Gercek Buro Oranlari",
            "home_xg": 1.65,
            "away_xg": 1.05,
            "ht_away_xg": 0.45,
            "expected_corners": 9.0,
            "expected_cards": 4.0,
            "probabilities": {"MS1": 60.0, "MSX": 25.0, "MS2": 15.0, "Over_2_5": 52.0, "Under_2_5": 48.0, "KG_Var": 50.0},
            "system_pick": {"market": "NONE", "label": "TERCİH YOK", "prob": None, "odd": None},
            "odds": {"MS1": 1.95, "MSX": 3.40, "MS2": 3.80, "Over_2_5": 1.85},
            "value_picks": [],
        }
        an_second = dict(an_first, probabilities={"MS1": 85.0, "MSX": 10.0, "MS2": 5.0, "Over_2_5": 60.0, "Under_2_5": 40.0, "KG_Var": 55.0})

        with patch.object(tt, "BASE_DIR", tmp_p), \
             patch.object(tt, "RECORD_FILE", rec_f), \
             patch.object(tt, "REPORT_FILE", rep_f), \
             patch.object(tob, "BASE_DIR", tmp_p), \
             patch.object(tob, "BACKUP_DIR", bak_d), \
             patch.object(tob, "BULTEN_PATH", bulten_f), \
             patch.object(tob, "ARCHIVE_PATH", arch_f), \
             patch.object(tob, "FX_PATH", fx_f), \
             patch.object(tob, "ST_PATH", st_f), \
             patch.object(tob, "KATALOG_PATH", kat_f), \
             patch("analyzer.calculate_analysis", return_value=an_first):

            tob.sync_72h_matches(espn_updated=True)
            db1 = tt.load_json_readonly(rec_f, {})

            # Tamamlanmis gecmis mac canli tahmine yukseltilmemeli
            r_old = db1["kayitlar"]["espn_777099"]
            assert r_old["performans_kapsami"] == "gecmis_dogrulanmamis"
            assert r_old["tahmin_zamani_dogrulandi"] is False
            assert r_old["dondurulmus_tahmin"]["probabilities"]["MS1"] == 30.0

            # Canli mac oncesi tahmin kilitlenir ve tekrar analizde uzerine yazilmaz
            assert db1["kayitlar"]["espn_777001"]["dondurulmus_tahmin"]["probabilities"]["MS1"] == 60.0
            with patch("analyzer.calculate_analysis", return_value=an_second):
                bulten_f.write_text("[]", encoding="utf-8")
                tob.sync_72h_matches(espn_updated=True)
            db2 = tt.load_json_readonly(rec_f, {})
            assert db2["kayitlar"]["espn_777001"]["dondurulmus_tahmin"]["probabilities"]["MS1"] == 60.0

            # Yalnizca tek canli tahmin (MS1 %60, MSX %25, MS2 %15; ev sahibi galibiyeti) degerlendirilir -> Brier = 0.245
            fx_done = {
                "meta": {"updated_at": datetime.now(timezone.utc).isoformat()},
                "fiksturler": {
                    "soccer_test": [
                        {
                            "event_id": "777001",
                            "ev_ad": "Alpha FC",
                            "dep_ad": "Beta FC",
                            "tarih_saat": (now_tr - timedelta(hours=2)).strftime("%Y-%m-%d %H:%M"),
                            "durum": "post",
                            "ev_skor": "2",
                            "dep_skor": "1",
                        }
                    ]
                },
            }
            fx_f.write_text(json.dumps(fx_done), encoding="utf-8")
            tob.sync_72h_matches(espn_updated=True)
            db3 = tt.load_json_readonly(rec_f, {})
            assert db3["kayitlar"]["espn_777001"]["sonuc"]["tamamlandi"] is True
            rep = tt.calculate_metrics(db3, dry_run=True)
            assert rep["degerlendirilen_mac_sayisi"] == 1
            # Tek mac (MS1=%60, MSX=%25, MS2=%15; ev sahibi galibiyeti): (0.60-1)^2 + 0.25^2 + 0.15^2 = 0.245
            assert abs(rep["genel_performans"]["cok_sinifli_1x2"]["brier_score_1x2"] - 0.245) < 1e-6

            failed_proc = subprocess.CompletedProcess(args=["python"], returncode=2)
            with patch("subprocess.run", return_value=failed_proc):
                try:
                    tob.main()
                    raise AssertionError("ESPN hatasinda tam_otomatik_bulten.main() durmadi!")
                except SystemExit as exc:
                    assert exc.code == 1


if __name__ == "__main__":
    test_madde_3_extract_best_odds()
    test_madde_4_and_5_tercih_yok_and_prob_sum()
    test_madde_1_and_2_hook_completed_guard_and_espn_failure()
    print("[ALL MOTOR TESTS PASS - SINGLE MATCH BRIER=0.245]")