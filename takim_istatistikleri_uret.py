import json
import re
from datetime import datetime, timezone
from pathlib import Path

SPORT_KEY_TR = {
    "soccer_turkey_super_league": ("T\u00fcrkiye", "S\u00fcper Lig"),
    "soccer_turkey_1_lig": ("T\u00fcrkiye", "1. Lig"),
    "soccer_epl": ("\u0130ngiltere", "Premier League"),
    "soccer_efl_champ": ("\u0130ngiltere", "Championship"),
    "soccer_england_league1": ("\u0130ngiltere", "League One"),
    "soccer_england_league2": ("\u0130ngiltere", "League Two"),
    "soccer_spain_la_liga": ("\u0130spanya", "LaLiga"),
    "soccer_spain_segunda_division": ("\u0130spanya", "LaLiga 2"),
    "soccer_italy_serie_a": ("\u0130talya", "Serie A"),
    "soccer_italy_serie_b": ("\u0130talya", "Serie B"),
    "soccer_germany_bundesliga": ("Almanya", "Bundesliga"),
    "soccer_germany_bundesliga2": ("Almanya", "2. Bundesliga"),
    "soccer_france_ligue_one": ("Fransa", "Ligue 1"),
    "soccer_france_ligue_two": ("Fransa", "Ligue 2"),
    "soccer_netherlands_eredivisie": ("Hollanda", "Eredivisie"),
    "soccer_portugal_primeira_liga": ("Portekiz", "Primeira Liga"),
    "soccer_belgium_first_div": ("Bel\u00e7ika", "Pro League"),
    "soccer_spl": ("\u0130sko\u00e7ya", "Premiership"),
    "soccer_scotland_premiership": ("\u0130sko\u00e7ya", "Premiership"),
    "soccer_brazil_campeonato": ("Brezilya", "S\u00e9rie A"),
    "soccer_argentina_primera_division": ("Arjantin", "Liga Profesional"),
    "soccer_usa_mls": ("ABD", "MLS"),
    "soccer_saudi_arabia_pro_league": ("Suudi Arabistan", "Pro League"),
    "soccer_greece_super_league": ("Yunanistan", "Super League"),
    "soccer_austria_bundesliga": ("Avusturya", "Bundesliga"),
    "soccer_switzerland_superleague": ("\u0130svi\u00e7re", "Super League"),
    "soccer_denmark_superliga": ("Danimarka", "Superliga"),
    "soccer_sweden_allsvenskan": ("\u0130sve\u00e7", "Allsvenskan"),
    "soccer_norway_eliteserien": ("Norve\u00e7", "Eliteserien"),
    "soccer_poland_ekstraklasa": ("Polonya", "Ekstraklasa"),
}

def norm_key(name: str) -> str:
    s = str(name or "").lower().strip()
    s = (s.replace("\u0131", "i").replace("\u011f", "g").replace("\u00fc", "u")
          .replace("\u015f", "s").replace("\u00f6", "o").replace("\u00e7", "c"))
    s = re.sub(r"\([^)]*\)", " ", s)
    for tok in [" fc", " cf", " afc", " sc", " sk", " fk", " jk", " ac", " as", " sv", " vfb", " vfl", " rb ", "1. "]:
        s = s.replace(tok, " ")
    return re.sub(r"[^a-z0-9]", "", s)

def load_json(path: str, default):
    p = Path(path)
    if not p.exists():
        return default
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default

def main():
    pd_data = load_json("lig_puan_durumlari.json", {})
    bulten = load_json("gunluk_bulten.json", [])
    gecmis = load_json("gecmis_analizler.json", [])
    canli = load_json("canli_veri.json", {})

    teams = {}
    alias_to_id = {}

    ligler = pd_data.get("ligler") if isinstance(pd_data, dict) else {}
    if isinstance(ligler, dict):
        for sk, lobj in ligler.items():
            linfo = lobj.get("lig_bilgisi") or {}
            ulke, lig_ad = SPORT_KEY_TR.get(sk, ("Di\u011fer", linfo.get("name") or sk))
            for grp in (lobj.get("gruplar") or []):
                for row in (grp.get("tablo") or []):
                    t_name = str(row.get("takim") or "").strip()
                    if not t_name:
                        continue
                    tid = f"{sk}_{row.get('team_id') or norm_key(t_name)}"
                    o = int(row.get("O") or 0)
                    g = int(row.get("G") or 0)
                    b = int(row.get("B") or 0)
                    m = int(row.get("M") or 0)
                    ag = int(row.get("AG") or 0)
                    yg = int(row.get("YG") or 0)
                    av = int(row.get("AV") or (ag - yg))
                    p = int(row.get("P") or 0)

                    rec = {
                        "id": tid,
                        "sport_key": sk,
                        "ulke": ulke,
                        "lig": lig_ad,
                        "sira": int(row.get("sira") or 0),
                        "takim": t_name,
                        "kisa_ad": row.get("kisa_ad") or "",
                        "logo": row.get("logo") or "",
                        "O": o, "G": g, "B": b, "M": m,
                        "AG": ag, "YG": yg, "AV": av, "P": p,
                        "mac_basi_gol": round(ag / o, 2) if o > 0 else 0.0,
                        "mac_basi_yenilen": round(yg / o, 2) if o > 0 else 0.0,
                        "puan_ort": round(p / o, 2) if o > 0 else 0.0,
                        "galibiyet_yuzde": round((g / o) * 100, 1) if o > 0 else 0.0,
                        "form": "",
                        "xg_list": [], "xga_list": [],
                        "korner_list": [], "kart_list": [],
                        "o15_list": [], "o25_list": [], "u25_list": [], "o35_list": [], "kg_list": [], "iy05_list": [], "iy15_list": [],
                        "poss_list": [], "shots_list": [], "sot_list": [],
                        "son_maclar": []
                    }
                    teams[tid] = rec
                    nk = norm_key(t_name)
                    if nk:
                        alias_to_id.setdefault(nk, tid)

    def resolve_team(name: str, lig_hint: str = "", sk_hint: str = ""):
        nk = norm_key(name)
        if not nk:
            return None
        if nk in alias_to_id:
            return teams[alias_to_id[nk]]
        for k, tid in alias_to_id.items():
            if len(nk) >= 5 and (nk in k or k in nk):
                return teams[tid]
        tid = f"extra_{nk}"
        if tid not in teams:
            ulke, lig_ad = SPORT_KEY_TR.get(sk_hint, ("Uluslararas\u0131", lig_hint or "Genel"))
            teams[tid] = {
                "id": tid, "sport_key": sk_hint or "other", "ulke": ulke, "lig": lig_ad,
                "sira": 0, "takim": str(name).strip(), "kisa_ad": "", "logo": "",
                "O": 0, "G": 0, "B": 0, "M": 0, "AG": 0, "YG": 0, "AV": 0, "P": 0,
                "mac_basi_gol": 0.0, "mac_basi_yenilen": 0.0, "puan_ort": 0.0, "galibiyet_yuzde": 0.0,
                "form": "",
                "xg_list": [], "xga_list": [], "korner_list": [], "kart_list": [],
                "o15_list": [], "o25_list": [], "u25_list": [], "o35_list": [], "kg_list": [], "iy05_list": [], "iy15_list": [],
                "poss_list": [], "shots_list": [], "sot_list": [],
                "son_maclar": []
            }
            alias_to_id[nk] = tid
        return teams[tid]

    all_matches = []
    if isinstance(gecmis, list):
        all_matches.extend([(m, True) for m in gecmis])
    if isinstance(bulten, list):
        all_matches.extend([(m, False) for m in bulten])

    seen_match_ids = set()
    for m, is_past in all_matches:
        if not isinstance(m, dict):
            continue
        mid = str(m.get("id") or f"{m.get('ev_sahibi')}_{m.get('deplasman')}_{m.get('tarih_saat')}")
        if mid in seen_match_ids:
            continue
        seen_match_ids.add(mid)

        ev = m.get("ev_sahibi") or ""
        dep = m.get("deplasman") or ""
        lig_h = m.get("lig") or ""
        sk_h = m.get("sport_key") or ""
        an = m.get("analiz") or {}
        ts = m.get("tam_istatistikler") or {}

        t_home = resolve_team(ev, lig_h, sk_h)
        t_away = resolve_team(dep, lig_h, sk_h)

        h_xg = an.get("home_xg")
        a_xg = an.get("away_xg")
        exp_c = an.get("expected_corners")
        exp_k = an.get("expected_cards")
        gau = ts.get("gol_alt_ust") or {}
        iy_d = ts.get("ilk_yari") or {}
        o15 = gau.get("o15")
        o25 = gau.get("o25")
        u25 = gau.get("u25")
        o35 = gau.get("o35")
        kgv = (ts.get("kg") or {}).get("kg_var")
        iy05 = iy_d.get("iy05_ust")
        iy15 = iy_d.get("iy15_ust")

        if t_home:
            if m.get("ev_form") and not t_home["form"]:
                t_home["form"] = str(m.get("ev_form"))
            if isinstance(h_xg, (int, float)): t_home["xg_list"].append(float(h_xg))
            if isinstance(a_xg, (int, float)): t_home["xga_list"].append(float(a_xg))
            if isinstance(exp_c, (int, float)): t_home["korner_list"].append(float(exp_c))
            if isinstance(exp_k, (int, float)): t_home["kart_list"].append(float(exp_k))
            if isinstance(o15, (int, float)): t_home["o15_list"].append(float(o15))
            if isinstance(o25, (int, float)): t_home["o25_list"].append(float(o25))
            if isinstance(u25, (int, float)): t_home["u25_list"].append(float(u25))
            if isinstance(o35, (int, float)): t_home["o35_list"].append(float(o35))
            if isinstance(kgv, (int, float)): t_home["kg_list"].append(float(kgv))
            if isinstance(iy05, (int, float)): t_home["iy05_list"].append(float(iy05))
            if isinstance(iy15, (int, float)): t_home["iy15_list"].append(float(iy15))
            t_home["son_maclar"].append({
                "tarih": m.get("tarih_saat") or "",
                "rakip": dep,
                "yer": "E",
                "skor": f"{m.get('ev_skor')}-{m.get('dep_skor')}" if m.get("ev_skor") is not None else "Yakla\u015fan",
                "xg": h_xg
            })

        if t_away:
            if m.get("dep_form") and not t_away["form"]:
                t_away["form"] = str(m.get("dep_form"))
            if isinstance(a_xg, (int, float)): t_away["xg_list"].append(float(a_xg))
            if isinstance(h_xg, (int, float)): t_away["xga_list"].append(float(h_xg))
            if isinstance(exp_c, (int, float)): t_away["korner_list"].append(float(exp_c))
            if isinstance(exp_k, (int, float)): t_away["kart_list"].append(float(exp_k))
            if isinstance(o15, (int, float)): t_away["o15_list"].append(float(o15))
            if isinstance(o25, (int, float)): t_away["o25_list"].append(float(o25))
            if isinstance(u25, (int, float)): t_away["u25_list"].append(float(u25))
            if isinstance(o35, (int, float)): t_away["o35_list"].append(float(o35))
            if isinstance(kgv, (int, float)): t_away["kg_list"].append(float(kgv))
            if isinstance(iy05, (int, float)): t_away["iy05_list"].append(float(iy05))
            if isinstance(iy15, (int, float)): t_away["iy15_list"].append(float(iy15))
            t_away["son_maclar"].append({
                "tarih": m.get("tarih_saat") or "",
                "rakip": ev,
                "yer": "D",
                "skor": f"{m.get('ev_skor')}-{m.get('dep_skor')}" if m.get("ev_skor") is not None else "Yakla\u015fan",
                "xg": a_xg
            })

    if isinstance(canli, dict):
        for cm in (canli.get("matches") or []):
            ls = cm.get("live_stats") or {}
            if not ls:
                continue
            th = resolve_team(cm.get("ev_sahibi") or "")
            ta = resolve_team(cm.get("deplasman") or "")
            for side, tobj in [("home", th), ("away", ta)]:
                if not tobj:
                    continue
                try:
                    p_val = float(ls.get(f"possession_{side}"))
                    if p_val > 0: tobj["poss_list"].append(p_val)
                except Exception:
                    pass
                try:
                    s_val = float(ls.get(f"shots_{side}"))
                    if s_val > 0: tobj["shots_list"].append(s_val)
                except Exception:
                    pass
                try:
                    sot_val = float(ls.get(f"shots_on_target_{side}"))
                    if sot_val >= 0 and float(ls.get(f"shots_{side}") or 0) > 0:
                        tobj["sot_list"].append(sot_val)
                except Exception:
                    pass

    def avg(lst, digits=2):
        return round(sum(lst) / len(lst), digits) if lst else None

    out_list = []
    for rec in teams.values():
        rec["ort_xg"] = avg(rec.pop("xg_list"), 2)
        rec["ort_xga"] = avg(rec.pop("xga_list"), 2)
        rec["ort_korner"] = avg(rec.pop("korner_list"), 1)
        rec["ort_kart"] = avg(rec.pop("kart_list"), 1)
        rec["yuzde_15_ust"] = avg(rec.pop("o15_list"), 1)
        rec["yuzde_25_ust"] = avg(rec.pop("o25_list"), 1)
        rec["yuzde_25_alt"] = avg(rec.pop("u25_list"), 1)
        rec["yuzde_35_ust"] = avg(rec.pop("o35_list"), 1)
        rec["yuzde_kg_var"] = avg(rec.pop("kg_list"), 1)
        rec["yuzde_iy05_ust"] = avg(rec.pop("iy05_list"), 1)
        rec["yuzde_iy15_ust"] = avg(rec.pop("iy15_list"), 1)
        rec["ort_topla_oynama"] = avg(rec.pop("poss_list"), 1)
        rec["ort_sut"] = avg(rec.pop("shots_list"), 1)
        rec["ort_isabetli_sut"] = avg(rec.pop("sot_list"), 1)
        rec["son_maclar"] = sorted(rec["son_maclar"], key=lambda x: x.get("tarih") or "", reverse=True)[:6]
        out_list.append(rec)

    out_list.sort(key=lambda x: (x["ulke"], x["lig"], x["sira"] if x["sira"] > 0 else 999, -x["P"]))

    payload = {
        "meta": {
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "total_teams": len(out_list),
            "source": "Otomatik Tak\u0131m \u0130statistik Derleyicisi"
        },
        "takimlar": out_list
    }
    Path("takim_istatistikleri.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"takim_istatistikleri.json temiz UTF-8 olarak uretildi: {len(out_list)} takim.")

if __name__ == "__main__":
    main()
