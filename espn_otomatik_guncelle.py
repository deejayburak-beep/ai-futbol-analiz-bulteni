import json
import re
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

def __safe_espn_red_cards(sum_data, home_id="", away_id=""):
    hr, ar = 0, 0
    for ev in (sum_data.get("keyEvents") or []):
        txt = f"{(ev.get('type') or {}).get('text', '')} {ev.get('text', '')}".lower()
        if "red card" in txt or "second yellow" in txt:
            tid = str((ev.get("team") or {}).get("id") or "")
            if tid and tid == str(home_id):
                hr += 1
            elif tid and tid == str(away_id):
                ar += 1
    return hr, ar


BASE_DIR = Path(".")
FX_PATH = BASE_DIR / "lig_fiksturleri.json"
ST_PATH = BASE_DIR / "lig_puan_durumlari.json"
TR_TZ = timezone(timedelta(hours=3))


TR_LEAGUE_FULL_NAMES = {
    "soccer_turkey_super_league": "Türkiye Süper Lig",
    "soccer_turkey_1_lig": "Türkiye 1. Lig",
    "soccer_england_premier_league": "İngiltere Premier League",
    "soccer_england_championship": "İngiltere Championship",
    "soccer_spain_la_liga": "İspanya La Liga",
    "soccer_spain_segunda_division": "İspanya La Liga 2",
    "soccer_france_ligue_one": "Fransa Ligue 1",
    "soccer_france_ligue_two": "Fransa Ligue 2",
    "soccer_germany_bundesliga": "Almanya Bundesliga",
    "soccer_germany_bundesliga2": "Almanya 2. Bundesliga",
    "soccer_italy_serie_a": "İtalya Serie A",
    "soccer_italy_serie_b": "İtalya Serie B",
    "soccer_netherlands_eredivisie": "Hollanda Eredivisie",
    "soccer_portugal_primeira_liga": "Portekiz Primeira Liga",
    "soccer_belgium_first_div": "Belçika Pro League",
    "soccer_austria_bundesliga": "Avusturya Bundesliga",
    "soccer_switzerland_superleague": "İsviçre Super League",
    "soccer_greece_super_league": "Yunanistan Super League",
    "soccer_poland_ekstraklasa": "Polonya Ekstraklasa",
    "soccer_denmark_superliga": "Danimarka Superliga",
    "soccer_norway_eliteserien": "Norveç Eliteserien",
    "soccer_sweden_allsvenskan": "İsveç Allsvenskan",
    "soccer_sweden_superettan": "İsveç Superettan",
    "soccer_uefa_champs_league": "UEFA Şampiyonlar Ligi",
    "soccer_uefa_europa_league": "UEFA Avrupa Ligi",
    "soccer_uefa_europa_conference_league": "UEFA Konferans Ligi"
}


def normalize_tr_group_name(lig_key: str, raw_name: str) -> str:
    clean = re.sub(r"\s+", " ", str(raw_name or "")).strip()
    m_pair = re.search(r"(20\d{2})\s*[-/]\s*(?:20)?(\d{2})", clean)
    m_single = re.search(r"\b(20\d{2})\b", clean)
    if m_pair:
        season = f"{m_pair.group(1)}-{m_pair.group(2)}"
    elif lig_key in {"soccer_norway_eliteserien", "soccer_sweden_allsvenskan", "soccer_sweden_superettan"}:
        season = m_single.group(1) if m_single else "2026"
    else:
        season = "2026-27"
    base_tr = TR_LEAGUE_FULL_NAMES.get(lig_key, "")
    if not base_tr:
        return clean or "Puan Durumu"
    low = clean.lower()
    m_grp = re.search(r"\bgroup\s+([a-z0-9]+)\b", low)
    if m_grp:
        return f"{season} {base_tr} • Grup {m_grp.group(1).upper()}"
    if "league phase" in low:
        return f"{season} {base_tr} • Lig Aşaması"
    return f"{season} {base_tr}"


def build_future_ranges() -> list[str]:
    ranges = []
    cur = date(2026, 7, 1)
    end_limit = date(2027, 6, 30)
    while cur <= end_limit:
        nxt = min(cur + timedelta(days=14), end_limit)
        ranges.append(f"{cur.strftime('%Y%m%d')}-{nxt.strftime('%Y%m%d')}")
        cur = nxt + timedelta(days=1)
    return ranges


SEASON_RANGES = build_future_ranges()


def fetch_json(url: str):
    try:
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                "Accept": "application/json, text/plain, */*",
                "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
                "Referer": "https://www.espn.com/",
                "Origin": "https://www.espn.com",
            },
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as he:
        if he.code in (400, 404):
            raise
        res = subprocess.run(
            [
                "curl.exe", "-s", "-L", "--max-time", "20",
                "-H", "User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                "-H", "Accept: application/json, text/plain, */*",
                "-H", "Referer: https://www.espn.com/",
                url,
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if res.returncode == 0 and res.stdout.strip().startswith("{"):
            return json.loads(res.stdout)
        raise


def valid_score_val(v) -> str:
    if isinstance(v, str) and v.strip().startswith("{") and ("displayValue" in v or "value" in v):
        try:
            import ast
            v = ast.literal_eval(v.strip())
        except Exception:
            m = re.search(r"'displayValue'\s*:\s*'([^']+)'", v)
            if m:
                v = m.group(1)
    if isinstance(v, dict):
        v = v.get("displayValue") if v.get("displayValue") not in (None, "") else v.get("value")
    if v is None:
        return ""
    s = str(v).strip()
    if s in ("", "-", "?", "???", "None", "null"):
        return ""
    try:
        f = float(s)
        return str(int(f)) if f.is_integer() else s
    except Exception:
        return s


def _american_to_decimal(val) -> float | None:
    if val in (None, "", "OFF", "EVEN"):
        return 2.0 if val == "EVEN" else None
    try:
        num = float(str(val).replace("+", "").strip())
        if num == 0:
            return None
        if num > 0:
            return round(1.0 + (num / 100.0), 2)
        return round(1.0 + (100.0 / abs(num)), 2)
    except Exception:
        return None

def _extract_espn_odds(comp: dict) -> dict:
    out = {"MS1": None, "MSX": None, "MS2": None, "Over_2_5": None}
    for od in comp.get("odds") or []:
        ml = od.get("moneyline") or {}
        h_ml = ((ml.get("home") or {}).get("close") or (ml.get("home") or {}).get("open") or {}).get("odds")
        a_ml = ((ml.get("away") or {}).get("close") or (ml.get("away") or {}).get("open") or {}).get("odds")
        d_ml = ((ml.get("draw") or {}).get("close") or (ml.get("draw") or {}).get("open") or {}).get("odds")
        if d_ml is None:
            d_ml = (od.get("drawOdds") or {}).get("moneyLine")
        if out["MS1"] is None: out["MS1"] = _american_to_decimal(h_ml)
        if out["MS2"] is None: out["MS2"] = _american_to_decimal(a_ml)
        if out["MSX"] is None: out["MSX"] = _american_to_decimal(d_ml)

        tot = od.get("total") or {}
        ov = ((tot.get("over") or {}).get("close") or (tot.get("over") or {}).get("open") or {})
        line_str = str(ov.get("line") or od.get("overUnder") or "")
        if "2.5" in line_str and out["Over_2_5"] is None:
            out["Over_2_5"] = _american_to_decimal(ov.get("odds"))
        if all(v is not None for v in out.values()):
            break
    return out

def parse_espn_event(ev: dict) -> dict | None:
    ev_id = str(ev.get("id") or "").strip()
    comps = ev.get("competitions") or []
    comp = comps[0] if comps else {}
    status_type = ((comp.get("status") or ev.get("status") or {}).get("type") or {})
    state = str(status_type.get("state") or "").lower()
    completed = bool(status_type.get("completed"))

    if completed or state == "post":
        durum = "post"
    elif state == "in":
        durum = "in"
    else:
        durum = "pre"

    detail = str(status_type.get("shortDetail") or status_type.get("detail") or "")
    if durum == "post":
        detail = ""

    raw_date = str(comp.get("date") or ev.get("date") or "").strip()
    ts = 0
    tarih_saat = ""
    if raw_date:
        try:
            dt_utc = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
            ts = int(dt_utc.timestamp())
            tarih_saat = dt_utc.astimezone(TR_TZ).strftime("%Y-%m-%d %H:%M")
        except Exception:
            pass

    competitors = comp.get("competitors") or []
    home = next((c for c in competitors if c.get("homeAway") == "home"), None)
    away = next((c for c in competitors if c.get("homeAway") == "away"), None)
    if not home or not away:
        return None

    h_team = home.get("team") or {}
    a_team = away.get("team") or {}
    h_id = str(h_team.get("id") or "").strip()
    a_id = str(a_team.get("id") or "").strip()

    h_logo = h_team.get("logo") or (f"https://a.espncdn.com/i/teamlogos/soccer/500/{h_id}.png" if h_id else "")
    a_logo = a_team.get("logo") or (f"https://a.espncdn.com/i/teamlogos/soccer/500/{a_id}.png" if a_id else "")

    h_score = valid_score_val(home.get("score"))
    a_score = valid_score_val(away.get("score"))
    h_lines = home.get("linescores") or []
    a_lines = away.get("linescores") or []
    iy_skor = ""
    if durum != "pre" and h_lines and a_lines and "value" in h_lines[0] and "value" in a_lines[0]:
        try:
            iy_skor = f"{int(h_lines[0]['value'])}-{int(a_lines[0]['value'])}"
        except Exception:
            iy_skor = ""

    return {
        "event_id": ev_id,
        "ts": ts,
        "tarih_saat": tarih_saat,
        "durum": durum,
        "durum_metin": detail,
        "ev_id": h_id,
        "ev_ad": h_team.get("displayName") or h_team.get("name") or "",
        "ev_logo": h_logo,
        "ev_skor": h_score if h_score else "-",
        "dep_id": a_id,
        "dep_ad": a_team.get("displayName") or a_team.get("name") or "",
        "dep_logo": a_logo,
        "dep_skor": a_score if a_score else "-",
        "iy_skor": iy_skor,
        "odds": _extract_espn_odds(comp),
    }


def extract_espn_events(espn_code: str, full_season: bool = False) -> list[dict]:
    league_code = espn_code
    events_map = {}
    now_d = datetime.now(TR_TZ).date()
    urls = [f"https://site.web.api.espn.com/apis/site/v2/sports/soccer/{league_code}/scoreboard"]
    day_offsets = range(-14, 31) if full_season else range(-4, 31)
    for off in day_offsets:
        d_str = (now_d + timedelta(days=off)).strftime("%Y%m%d")
        urls.append(f"https://site.web.api.espn.com/apis/site/v2/sports/soccer/{league_code}/scoreboard?dates={d_str}")

    for url in urls:
        try:
            data = fetch_json(url)
            for ev in data.get("events") or []:
                parsed = parse_espn_event(ev)
                if not parsed:
                    continue
                if parsed.get("tarih_saat", "") < "2026-07-01":
                    continue
                events_map[parsed["event_id"]] = parsed
        except Exception:
            continue
    return list(events_map.values())

def extract_espn_standings(league_code: str):
    url = f"https://site.web.api.espn.com/apis/v2/sports/soccer/{league_code}/standings"
    try:
        data = fetch_json(url)
    except Exception:
        return None
    if not data:
        return None

    def stat_val(stats_list, names, default=0):
        for st in stats_list or []:
            nm = str(st.get("name") or "").lower()
            ab = str(st.get("abbreviation") or "").lower()
            if nm in names or ab in names:
                v = st.get("value")
                if v is None:
                    v = st.get("displayValue")
                try:
                    return int(float(str(v).replace("+", "")))
                except Exception:
                    return default
        return default

    groups_out = []
    children = data.get("children") or ([data] if data.get("standings") else [])
    for ch in children:
        g_name = ch.get("name") or "Puan Durumu"
        entries = ((ch.get("standings") or {}).get("entries")) or []
        rows = []
        for idx, ent in enumerate(entries, start=1):
            team = ent.get("team") or {}
            logos = team.get("logos") or []
            logo_url = logos[0].get("href") if logos else ""
            stats = ent.get("stats") or []

            played = stat_val(stats, {"gamesplayed", "gp", "p"}, 0)
            won = stat_val(stats, {"wins", "w", "g"}, 0)
            drawn = stat_val(stats, {"ties", "draws", "d", "b"}, 0)
            lost = stat_val(stats, {"losses", "l", "m"}, 0)
            gf = stat_val(stats, {"pointsfor", "gf", "f", "ag"}, 0)
            ga = stat_val(stats, {"pointsagainst", "ga", "a", "yg"}, 0)
            gd = stat_val(stats, {"pointdifferential", "gd", "av"}, gf - ga)
            pts = stat_val(stats, {"points", "pts", "p"}, won * 3 + drawn)
            rank = stat_val(stats, {"rank", "sira"}, idx)

            rows.append({
                "sira": rank,
                "team_id": str(team.get("id") or ""),
                "takim": team.get("displayName") or team.get("name") or "",
                "kisa_ad": team.get("abbreviation") or "",
                "logo": logo_url,
                "O": played,
                "G": won,
                "B": drawn,
                "M": lost,
                "AG": gf,
                "YG": ga,
                "AV": gd,
                "P": pts,
            })

        if rows:
            rows.sort(key=lambda r: (-r["P"], -r["AV"], -r["AG"], r["sira"]))
            for i, r in enumerate(rows, start=1):
                r["sira"] = i
            groups_out.append({"grup_adi": normalize_tr_group_name(league_code, g_name), "tablo": rows})

    return groups_out or None


def fetch_league_bundle(lig_key: str, espn_code: str, full_season: bool):
    events_map = {e["event_id"]: e for e in extract_espn_events(espn_code, full_season=full_season)}
    standings = extract_espn_standings(espn_code)
    if full_season and standings:
        team_ids = []
        for grp in standings:
            for row in grp.get("tablo") or []:
                tid = str(row.get("team_id") or "").strip()
                if tid and tid not in team_ids:
                    team_ids.append(tid)
        for tid in team_ids:
            try:
                s_url = f"https://site.web.api.espn.com/apis/site/v2/sports/soccer/{espn_code}/teams/{tid}/schedule"
                s_data = fetch_json(s_url)
                for ev in s_data.get("events") or []:
                    parsed = parse_espn_event(ev)
                    if not parsed or parsed.get("tarih_saat", "") < "2026-07-01":
                        continue
                    events_map[parsed["event_id"]] = parsed
            except Exception:
                continue
    return lig_key, list(events_map.values()), standings

def sync_once(force_full: bool = False):
    st_doc = json.loads(ST_PATH.read_text(encoding="utf-8"))
    fx_doc = json.loads(FX_PATH.read_text(encoding="utf-8"))

    ligler = st_doc.get("ligler") or {}
    fiksturler = fx_doc.setdefault("fiksturler", {})

    EXTRA_ESPN_CODES = {
        "soccer_france_coupe_de_france": "fra.coupe_de_france",
        "soccer_germany_dfb_pokal": "ger.dfb_pokal",
        "soccer_italy_coppa_italia": "ita.coppa_italia",
        "soccer_switzerland_superleague": "sui.1",
        "soccer_germany_liga3": "ger.3",
        "soccer_poland_ekstraklasa": "pol.1",
        "soccer_fa_cup": "eng.fa",
        "soccer_england_efl_cup": "eng.league_cup",
        "soccer_spain_copa_del_rey": "esp.copa_del_rey",
        "soccer_usa_mls": "usa.1",
        "soccer_saudi_arabia_pro_league": "sau.1",
        "soccer_japan_j_league": "jpn.1",
        "soccer_korea_kleague1": "kor.1",
        "soccer_australia_aleague": "aus.1",
        "soccer_uefa_nations_league": "uefa.nations",
    }

    code_map = {}
    for lig_key, st_obj in ligler.items():
        if isinstance(st_obj, dict):
            c = ((st_obj.get("lig_bilgisi") or {}).get("espn_code") or "").strip()
            if c:
                code_map[lig_key] = c
    for k, c in EXTRA_ESPN_CODES.items():
        if k not in code_map:
            code_map[k] = c

    tasks = []
    for lig_key, espn_code in code_map.items():
        existing_list = fiksturler.get(lig_key) or []
        has_future = any(isinstance(m, dict) and m.get("durum") == "pre" for m in existing_list)
        post_count = sum(1 for m in existing_list if isinstance(m, dict) and m.get("durum") == "post")
        need_full = ("--full" in sys.argv) or ("--full-season" in sys.argv) or force_full or (not has_future) or (post_count < 40)
        tasks.append((lig_key, espn_code, need_full))

    results = {}
    with ThreadPoolExecutor(max_workers=10) as pool:
        futs = [pool.submit(fetch_league_bundle, k, code, full) for k, code, full in tasks]
        for fut in as_completed(futs):
            try:
                k, evs, st_groups = fut.result()
                results[k] = (evs, st_groups)
            except Exception as e:
                print(f"[UYARI] {e}")

    updated_matches = 0
    added_matches = 0
    live_matches = 0
    future_total = 0
    updated_leagues = 0

    for lig_key, (season_events, new_groups) in results.items():
        st_obj = ligler.get(lig_key)
        matches = fiksturler.setdefault(lig_key, [])
        by_id = {}
        team_name_by_id = {}

        for m in matches:
            if not isinstance(m, dict):
                continue
            eid = str(m.get("event_id") or "").strip()
            if eid:
                by_id[eid] = m
            if m.get("ev_id") and m.get("ev_ad"):
                team_name_by_id[str(m["ev_id"])] = m["ev_ad"]
            if m.get("dep_id") and m.get("dep_ad"):
                team_name_by_id[str(m["dep_id"])] = m["dep_ad"]

        for rec in season_events:
            eid = rec["event_id"]
            if rec["ev_id"] in team_name_by_id:
                rec["ev_ad"] = team_name_by_id[rec["ev_id"]]
            if rec["dep_id"] in team_name_by_id:
                rec["dep_ad"] = team_name_by_id[rec["dep_id"]]

            existing = by_id.get(eid) if eid else None
            if not existing and rec.get("ev_id") and rec.get("dep_id"):
                for cand in matches:
                    if not isinstance(cand, dict):
                        continue
                    if str(cand.get("ev_id") or "") == rec["ev_id"] and str(cand.get("dep_id") or "") == rec["dep_id"]:
                        if abs(int(cand.get("ts") or 0) - int(rec.get("ts") or 0)) <= 4 * 86400:
                            existing = cand
                            if eid:
                                cand["event_id"] = eid
                                by_id[eid] = cand
                            break
            if existing:
                ex_h = valid_score_val(existing.get("ev_skor"))
                ex_a = valid_score_val(existing.get("dep_skor"))
                new_h = valid_score_val(rec.get("ev_skor")) or ex_h
                new_a = valid_score_val(rec.get("dep_skor")) or ex_a

                changed = False
                if rec["ts"] and existing.get("ts") != rec["ts"]:
                    existing["ts"] = rec["ts"]
                    changed = True
                if rec["tarih_saat"] and existing.get("tarih_saat") != rec["tarih_saat"]:
                    existing["tarih_saat"] = rec["tarih_saat"]
                    changed = True
                if new_h and str(existing.get("ev_skor") or "") != new_h:
                    existing["ev_skor"] = new_h
                    changed = True
                if new_a and str(existing.get("dep_skor") or "") != new_a:
                    existing["dep_skor"] = new_a
                    changed = True
                if rec.get("iy_skor") and existing.get("iy_skor") != rec["iy_skor"]:
                    existing["iy_skor"] = rec["iy_skor"]
                    changed = True
                if rec["durum"] and existing.get("durum") != rec["durum"]:
                    if not (existing.get("durum") == "post" and ex_h and ex_a and rec["durum"] == "pre"):
                        existing["durum"] = rec["durum"]
                        changed = True
                if existing.get("durum_metin") != rec["durum_metin"]:
                    existing["durum_metin"] = rec["durum_metin"]
                    changed = True

                if changed:
                    updated_matches += 1
            else:
                matches.append(rec)
                if eid:
                    by_id[eid] = rec
                added_matches += 1

        def _norm_tn(s: str) -> str:
            s = str(s or "").lower()
            for tok in ["afc", "fc", "cf", "sc", "ac", "as", "fk", "sk", "bc", "united", "utd", "city"]:
                s = s.replace(tok, " ")
            return "".join(ch for ch in s if ch.isalnum())

        now_ts = int(datetime.now(timezone.utc).timestamp())
        real_espn = [
            m for m in matches
            if isinstance(m, dict)
            and not str(m.get("event_id") or "").startswith(("fd2627_", "of2627_"))
            and (str(m.get("ev_id") or "") != "" or str(m.get("ev_logo") or "") != "")
        ]
        cleaned = []
        for m in matches:
            if not isinstance(m, dict):
                continue
            eid_str = str(m.get("event_id") or "")
            is_legacy = eid_str.startswith(("fd2627_", "of2627_")) or (not m.get("ev_id") and not m.get("ev_logo"))
            h_sc = valid_score_val(m.get("ev_skor"))
            a_sc = valid_score_val(m.get("dep_skor"))
            if is_legacy:
                # Tarihi gecmis ama skoru olmayan hayalet kaydi sil
                if int(m.get("ts") or 0) < now_ts - 7200 and not (h_sc and a_sc):
                    continue
                m_h, m_a = _norm_tn(m.get("ev_ad")), _norm_tn(m.get("dep_ad"))
                is_dup = any(
                    (
                        (str(r.get("ev_id") or "") != "" and str(r.get("ev_id") or "") == str(m.get("ev_id") or "")
                         and str(r.get("dep_id") or "") == str(m.get("dep_id") or ""))
                        or (_norm_tn(r.get("ev_ad"))[:6] == m_h[:6] and _norm_tn(r.get("dep_ad"))[:6] == m_a[:6] and m_h != "" and m_a != "")
                    )
                    and abs(int(r.get("ts") or 0) - int(m.get("ts") or 0)) <= 6 * 86400
                    for r in real_espn
                )
                if is_dup:
                    continue
            # Skoru olmayan mac asla post (tamamlanmis) isaretlenmesin
            if m.get("durum") == "post" and not (h_sc and a_sc):
                m["durum"] = "pre"
            cleaned.append(m)
        matches[:] = cleaned
        matches.sort(key=lambda x: (int(x.get("ts") or 0), str(x.get("tarih_saat") or "")))
        for m in matches:
            if m.get("durum") == "in":
                live_matches += 1
            elif m.get("durum") == "pre":
                future_total += 1

        if new_groups and isinstance(st_obj, dict):
            st_obj["gruplar"] = new_groups
            updated_leagues += 1

    now_iso = datetime.now(timezone.utc).isoformat()
    st_doc.setdefault("meta", {})["updated_at"] = now_iso
    fx_doc.setdefault("meta", {})["updated_at"] = now_iso

    ST_PATH.write_text(json.dumps(st_doc, ensure_ascii=False, indent=2), encoding="utf-8")
    FX_PATH.write_text(json.dumps(fx_doc, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"[TAMAM] {datetime.now().strftime('%H:%M:%S')} | "
        f"Eklenen: {added_matches} | Guncellenen: {updated_matches} | "
        f"Canli: {live_matches} | Toplam Gelecek Mac: {future_total} | Lig: {updated_leagues}"
    )
    for k in ["soccer_turkey_super_league", "soccer_epl", "soccer_spain_la_liga"]:
        items = fiksturler.get(k) or []
        pre = [m for m in items if m.get("durum") == "pre"]
        print(f"  -> {k}: toplam={len(items)}, gelecek(pre)={len(pre)}")


if __name__ == "__main__":
    if "--loop" in sys.argv:
        while True:
            sync_once(force_full=False)
            time.sleep(30)
    else:
        sync_once(force_full="--full" in sys.argv)
