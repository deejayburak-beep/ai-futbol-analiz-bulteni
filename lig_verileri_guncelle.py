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


if __name__ == "__main__":
    main()
