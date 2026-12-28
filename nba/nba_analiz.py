from concurrent.futures import ThreadPoolExecutor
import json
import math
import re
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

BASE_DIR = Path(__file__).resolve().parent
OUT_JSON = BASE_DIR / "gunluk_nba.json"

SCOREBOARD_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard"
STANDINGS_URL = "https://site.api.espn.com/apis/v2/sports/basketball/nba/standings"
LEADERS_URL = "https://site.api.espn.com/apis/site/v3/sports/basketball/nba/leaders"
BY_ATHLETE_URL = (
    "https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba/statistics/byathlete"
    "?region=us&lang=en&contentorigin=espn&isqualified=false&page=1&limit=500&sort=offensive.avgPoints:desc"
)
INJURIES_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries"
TEAM_STATS_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/{team_id}/statistics"

SIGMA_TOTAL = 14.2
SIGMA_SPREAD = 12.1
HOME_ADV = 2.4
IST_TZ = ZoneInfo("Europe/Istanbul")

AYLAR_TR = {
    1: "Oca", 2: "Şub", 3: "Mar", 4: "Nis", 5: "May", 6: "Haz",
    7: "Tem", 8: "Ağu", 9: "Eyl", 10: "Eki", 11: "Kas", 12: "Ara",
}


def fetch_json(url: str, timeout: int = 18, retries: int = 2) -> dict:
    last_err = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                    "Accept": "application/json",
                },
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8", errors="replace"))
        except Exception as exc:
            last_err = exc
            if attempt < retries:
                time.sleep(0.3 * (attempt + 1))
    raise last_err


def extract_athlete_id(ath: dict) -> str:
    if not isinstance(ath, dict):
        return ""
    if ath.get("id"):
        return str(ath["id"])
    for key in ("$ref", "href"):
        val = str(ath.get(key) or "")
        m = re.search(r"/athletes?/(\d+)", val) or re.search(r"/id/(\d+)", val)
        if m:
            return m.group(1)
    for lnk in ath.get("links") or []:
        href = str(lnk.get("href") or "")
        m = re.search(r"/id/(\d+)", href) or re.search(r"/athletes?/(\d+)", href)
        if m:
            return m.group(1)
    return ""


def format_tsi(iso_date: str | None, fallback: str = "") -> str:
    if not iso_date:
        return fallback
    try:
        dt_utc = datetime.fromisoformat(iso_date.replace("Z", "+00:00"))
        dt_ist = dt_utc.astimezone(IST_TZ)
        ay = AYLAR_TR.get(dt_ist.month, "")
        return f"{dt_ist.day:02d} {ay} • {dt_ist.strftime('%H:%M')} TSİ"
    except Exception:
        return fallback


def norm_cdf(x: float, mu: float, sigma: float) -> float:
    if sigma <= 0:
        return 0.5
    z = (x - mu) / (sigma * math.sqrt(2.0))
    return 0.5 * (1.0 + math.erf(z))


def load_standings_and_conferences() -> tuple[dict[str, dict], dict[str, list[dict]]]:
    raw = fetch_json(STANDINGS_URL, timeout=20, retries=2)
    team_map: dict[str, dict] = {}
    conferences: dict[str, list[dict]] = {"East": [], "West": []}

    for conf in raw.get("children", []):
        conf_abbr = conf.get("abbreviation") or conf.get("name") or ""
        conf_key = "East" if "East" in conf_abbr else ("West" if "West" in conf_abbr else conf_abbr)
        rows = []
        for entry in conf.get("standings", {}).get("entries", []):
            team = entry.get("team") or {}
            tid = str(team.get("id") or "")
            if not tid:
                continue
            smap = {}
            dmap = {}
            for st in entry.get("stats", []):
                name = st.get("name")
                if not name:
                    continue
                if isinstance(st.get("value"), (int, float)):
                    smap[name] = float(st["value"])
                if st.get("displayValue") is not None:
                    dmap[name] = str(st["displayValue"])

            record_str = dmap.get("overall", "")
            wins = int(smap.get("wins", 0))
            losses = int(smap.get("losses", 0))
            win_pct = round(smap.get("winPercent", 0.0) * 100.0, 1)
            gb = dmap.get("gamesBehind", "-")
            pts_for = smap.get("avgPointsFor")
            pts_against = smap.get("avgPointsAgainst")
            diff = round(smap.get("differential", 0.0), 1)
            streak = dmap.get("streak", "-")
            logos = team.get("logos") or []
            logo = logos[0].get("href", "") if logos else ""

            info = {
                "id": tid,
                "konferans": conf_key,
                "takim": team.get("displayName", ""),
                "kisaltma": team.get("abbreviation", ""),
                "logo": logo,
                "record": record_str,
                "wins": wins,
                "losses": losses,
                "win_pct": win_pct,
                "gb": gb,
                "pts_for": round(pts_for, 1) if pts_for is not None else None,
                "pts_against": round(pts_against, 1) if pts_against is not None else None,
                "diff": diff,
                "streak": streak,
            }
            team_map[tid] = info
            rows.append(info)

        rows.sort(key=lambda r: (-r["win_pct"], -r["diff"]))
        for idx, r in enumerate(rows, 1):
            r["sira"] = idx
        if conf_key in conferences:
            conferences[conf_key] = rows

    return team_map, conferences


def load_league_leaders() -> list[dict]:
    for url in (LEADERS_URL, "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/leaders"):
        try:
            raw = fetch_json(url, timeout=12, retries=1)
            block = raw.get("leaders") or {}
            cats = block.get("categories") or raw.get("categories") or []
            cats_out = []
            for cat in cats:
                cat_name = cat.get("displayName") or cat.get("name") or ""
                cat_abbr = cat.get("abbreviation") or ""
                leaders_list = []
                for item in (cat.get("leaders") or [])[:5]:
                    ath = item.get("athlete") or {}
                    tm = item.get("team") or {}
                    leaders_list.append({
                        "oyuncu": ath.get("displayName", ""),
                        "pozisyon": (ath.get("position") or {}).get("abbreviation", ""),
                        "foto": (ath.get("headshot") or {}).get("href", ""),
                        "takim": tm.get("abbreviation", ""),
                        "deger": item.get("displayValue", ""),
                    })
                if leaders_list:
                    cats_out.append({
                        "kategori": cat_name,
                        "kisaltma": cat_abbr,
                        "liderler": leaders_list,
                    })
            if cats_out:
                return cats_out
        except Exception:
            continue
    return []


def load_all_player_stats() -> tuple[list[dict], dict[str, tuple[float, int]], dict[str, tuple[float, int]]]:
    """Tum aktif NBA oyuncularinin istatistiklerini sayfali (page 1..10) ceker."""
    players_out = []
    info_by_id: dict[str, tuple[float, int]] = {}
    info_by_name: dict[str, tuple[float, int]] = {}
    seen_ids: set[str] = set()

    for page in range(1, 11):
        url = (
            "https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba/statistics/byathlete"
            f"?region=us&lang=en&contentorigin=espn&isqualified=false&page={page}&limit=50&sort=offensive.avgPoints:desc"
        )
        try:
            raw = fetch_json(url, timeout=18, retries=2)
        except Exception:
            break
        athletes = raw.get("athletes") or []
        if not athletes:
            break
        categories = raw.get("categories") or []
        cat_names_map: dict[str, list[str]] = {
            (c.get("name") or ""): (c.get("names") or []) for c in categories
        }
        for entry in athletes:
            ath = entry.get("athlete") or {}
            aid = extract_athlete_id(ath)
            dname = ath.get("displayName", "")
            if not dname or (aid and aid in seen_ids):
                continue
            if aid:
                seen_ids.add(aid)
            teams = ath.get("teams") or []
            tm = teams[0] if teams else (ath.get("team") or {})
            smap = {}
            for cat_block in entry.get("categories") or []:
                cname = cat_block.get("name") or ""
                names = cat_names_map.get(cname, [])
                vals = cat_block.get("values") or []
                for idx, st_name in enumerate(names):
                    if idx < len(vals) and isinstance(vals[idx], (int, float)):
                        smap[st_name] = float(vals[idx])

            ppg = round(smap.get("avgPoints", 0.0), 1)
            gp = int(smap.get("gamesPlayed", 0))
            if aid:
                info_by_id[aid] = (ppg, gp)
            info_by_name[dname.strip().lower()] = (ppg, gp)

            players_out.append({
                "id": aid,
                "oyuncu": dname,
                "pozisyon": (ath.get("position") or {}).get("abbreviation", ""),
                "foto": (ath.get("headshot") or {}).get("href", ""),
                "takim": tm.get("displayName", ""),
                "kisaltma": tm.get("abbreviation", ""),
                "gp": gp,
                "min": round(smap.get("avgMinutes", 0.0), 1),
                "ppg": ppg,
                "rpg": round(smap.get("avgRebounds", 0.0), 1),
                "apg": round(smap.get("avgAssists", 0.0), 1),
                "spg": round(smap.get("avgSteals", 0.0), 1),
                "bpg": round(smap.get("avgBlocks", 0.0), 1),
                "fg_pct": round(smap.get("fieldGoalPct", 0.0), 1),
                "tp_pct": round(smap.get("threePointFieldGoalPct", 0.0), 1),
                "ft_pct": round(smap.get("freeThrowPct", 0.0), 1),
            })

    players_out.sort(key=lambda p: -p["ppg"])
    return players_out, info_by_id, info_by_name


def _unused_anchor():
    for entry in []:
        ath = entry.get("athlete") or {}
        aid = extract_athlete_id(ath)
        dname = ath.get("displayName", "")
        if not dname:
            continue
        teams = ath.get("teams") or []
        tm = teams[0] if teams else (ath.get("team") or {})
        smap = {}
        for cat_block in entry.get("categories") or []:
            cname = cat_block.get("name") or ""
            names = cat_names_map.get(cname, [])
            vals = cat_block.get("values") or []
            for idx, st_name in enumerate(names):
                if idx < len(vals) and isinstance(vals[idx], (int, float)):
                    smap[st_name] = float(vals[idx])

        ppg = round(smap.get("avgPoints", 0.0), 1)
        gp = int(smap.get("gamesPlayed", 0))
        if aid:
            info_by_id[aid] = (ppg, gp)
        info_by_name[dname.strip().lower()] = (ppg, gp)

        players_out.append({
            "id": aid,
            "oyuncu": dname,
            "pozisyon": (ath.get("position") or {}).get("abbreviation", ""),
            "foto": (ath.get("headshot") or {}).get("href", ""),
            "takim": tm.get("displayName", ""),
            "kisaltma": tm.get("abbreviation", ""),
            "gp": gp,
            "min": round(smap.get("avgMinutes", 0.0), 1),
            "ppg": ppg,
            "rpg": round(smap.get("avgRebounds", 0.0), 1),
            "apg": round(smap.get("avgAssists", 0.0), 1),
            "spg": round(smap.get("avgSteals", 0.0), 1),
            "bpg": round(smap.get("avgBlocks", 0.0), 1),
            "fg_pct": round(smap.get("fieldGoalPct", 0.0), 1),
            "tp_pct": round(smap.get("threePointFieldGoalPct", 0.0), 1),
            "ft_pct": round(smap.get("freeThrowPct", 0.0), 1),
        })

    players_out.sort(key=lambda p: -p["ppg"])
    return players_out, info_by_id, info_by_name


def load_injuries_map() -> dict[str, list[dict]]:
    try:
        raw = fetch_json(INJURIES_URL, timeout=18, retries=2)
    except Exception:
        return {}

    out: dict[str, list[dict]] = {}
    for team_block in raw.get("injuries", []):
        tid = str(team_block.get("id") or "")
        if not tid:
            continue
        plist = []
        for item in team_block.get("injuries", []):
            ath = item.get("athlete") or {}
            ath_id = extract_athlete_id(ath)
            name = ath.get("displayName") or ath.get("shortName")
            status = item.get("status") or ""
            details = item.get("details") or {}
            inj_type = details.get("type") or details.get("detail") or ""
            if name:
                plist.append({
                    "id": ath_id,
                    "oyuncu": name,
                    "durum": status,
                    "detay": inj_type,
                    "ppg": 0.0,
                })
        out[tid] = plist[:8]
    return out


def compute_team_injury_penalty(
    inj_list: list[dict],
    info_by_id: dict[str, tuple[float, int]],
    info_by_name: dict[str, tuple[float, int]],
) -> float:
    """En az 5 maca cikmis (gp >= 5) aktif rotasyon oyuncularinin Out/Doubtful cezasini hesaplar."""
    raw_penalty = 0.0
    for item in inj_list:
        st_low = (item.get("durum") or "").strip().lower()
        weight = 1.0 if st_low == "out" else (0.75 if st_low == "doubtful" else 0.0)
        aid = item.get("id") or ""
        nkey = (item.get("oyuncu") or "").strip().lower()
        ppg, gp = info_by_id.get(aid) if aid in info_by_id else info_by_name.get(nkey, (0.0, 0))
        item["ppg"] = round(ppg, 1)
        if weight > 0 and ppg > 0 and gp >= 5:
            raw_penalty += ppg * 0.22 * weight
    return round(raw_penalty, 1)


def fetch_single_team_stats(team_id: str, st_info: dict) -> dict | None:
    stats_map = {}
    try:
        raw_st = fetch_json(TEAM_STATS_URL.format(team_id=team_id), timeout=15, retries=2)
        for cat in raw_st.get("results", {}).get("stats", {}).get("categories", []):
            for st in cat.get("stats", []):
                name = st.get("name")
                val = st.get("value")
                if name and isinstance(val, (int, float)):
                    stats_map[name] = float(val)
    except Exception:
        pass

    pts = stats_map.get("avgPoints") or st_info.get("pts_for")
    opp_pts = st_info.get("pts_against") or stats_map.get("avgOpponentPoints")
    fga = stats_map.get("avgFieldGoalsAttempted")
    fta = stats_map.get("avgFreeThrowsAttempted")
    oreb = stats_map.get("avgOffensiveRebounds")
    tov = stats_map.get("avgTurnovers")

    if None in (pts, opp_pts, fga, fta, oreb, tov):
        return None

    pace = round(fga + 0.44 * fta - oreb + tov, 1)
    if pace <= 60:
        return None

    ortg = round((pts / pace) * 100.0, 1)
    drtg = round((opp_pts / pace) * 100.0, 1)

    fgm = stats_map.get("avgFieldGoalsMade", 0.0)
    tpm = stats_map.get("avgThreePointFieldGoalsMade", 0.0)
    tpa = stats_map.get("avgThreePointFieldGoalsAttempted", 0.0)
    dreb = stats_map.get("avgDefensiveRebounds", 0.0)
    pf = stats_map.get("avgFouls", 0.0)
    ast = stats_map.get("avgAssists", 0.0)
    efg_pct = round(((fgm + 0.5 * tpm) / fga) * 100.0, 1) if fga > 0 else 0.0
    ts_denom = 2.0 * (fga + 0.44 * fta)
    ts_pct = round((pts / ts_denom) * 100.0, 1) if ts_denom > 0 else 0.0
    tp_rate = round((tpa / fga) * 100.0, 1) if fga > 0 else 0.0
    ft_rate = round((fta / fga) * 100.0, 1) if fga > 0 else 0.0
    ast_tov = round(ast / tov, 2) if tov > 0 else 0.0
    tov_pct = round((tov / pace) * 100.0, 1)

    return {
        "id": team_id,
        "sira": st_info.get("sira"),
        "takim": st_info.get("takim", ""),
        "kisaltma": st_info.get("kisaltma", ""),
        "konferans": st_info.get("konferans", ""),
        "logo": st_info.get("logo", ""),
        "record": st_info.get("record", ""),
        "win_pct": st_info.get("win_pct", 0.0),
        "streak": st_info.get("streak", "-"),
        "pts": round(pts, 1),
        "opp_pts": round(opp_pts, 1),
        "pace": pace,
        "ortg": ortg,
        "drtg": drtg,
        "net_rtg": round(ortg - drtg, 1),
        "fg_pct": round(stats_map.get("fieldGoalPct", 0.0), 1),
        "tp_pct": round(stats_map.get("threePointFieldGoalPct", 0.0), 1),
        "ft_pct": round(stats_map.get("freeThrowPct", 0.0), 1),
        "efg_pct": efg_pct,
        "ts_pct": ts_pct,
        "tp_rate": tp_rate,
        "ft_rate": ft_rate,
        "tpa": round(tpa, 1),
        "tpm": round(tpm, 1),
        "reb": round(stats_map.get("avgRebounds", 0.0), 1),
        "oreb": round(oreb, 1),
        "dreb": round(dreb, 1),
        "ast": round(ast, 1),
        "ast_tov": ast_tov,
        "tov_pct": tov_pct,
        "stl": round(stats_map.get("avgSteals", 0.0), 1),
        "blk": round(stats_map.get("avgBlocks", 0.0), 1),
        "tov": round(tov, 1),
        "pf": round(pf, 1),
    }


def project_matchup(
    home_m: dict | None,
    away_m: dict | None,
    total_line: float | None,
    spread_line: float | None,
    league_avg_rtg: float,
    home_inj_pen: float = 0.0,
    away_inj_pen: float = 0.0,
) -> dict:
    if not home_m or not away_m:
        return {
            "beklenen_ev": None,
            "beklenen_dep": None,
            "beklenen_toplam": None,
            "beklenen_fark": None,
            "total_barem": total_line,
            "ust_olasilik": None,
            "alt_olasilik": None,
            "spread_barem": spread_line,
            "ev_handikap_olasilik": None,
            "ev_galibiyet_olasilik": None,
            "lig_ort_rtg": league_avg_rtg,
            "ev_sakatlik_ceza": home_inj_pen,
            "dep_sakatlik_ceza": away_inj_pen,
        }

    exp_pace = (home_m["pace"] + away_m["pace"]) / 2.0
    home_eff = home_m["ortg"] + away_m["drtg"] - league_avg_rtg
    away_eff = away_m["ortg"] + home_m["drtg"] - league_avg_rtg

    mu_h = round(max(82.0, exp_pace * (home_eff / 100.0) + HOME_ADV / 2.0 - home_inj_pen), 1)
    mu_a = round(max(82.0, exp_pace * (away_eff / 100.0) - HOME_ADV / 2.0 - away_inj_pen), 1)
    mu_tot = round(mu_h + mu_a, 1)
    mu_diff = round(mu_h - mu_a, 1)

    t_line = total_line
    s_line = spread_line

    p_over = round((1.0 - norm_cdf(t_line, mu_tot, SIGMA_TOTAL)) * 100.0, 1) if t_line is not None else None
    p_under = round(100.0 - p_over, 1) if p_over is not None else None
    p_home_win = round((1.0 - norm_cdf(0.0, mu_diff, SIGMA_SPREAD)) * 100.0, 1)
    p_home_cover = round((1.0 - norm_cdf(-s_line, mu_diff, SIGMA_SPREAD)) * 100.0, 1) if s_line is not None else None

    return {
        "beklenen_ev": mu_h,
        "beklenen_dep": mu_a,
        "beklenen_toplam": mu_tot,
        "beklenen_fark": mu_diff,
        "total_barem": t_line,
        "ust_olasilik": p_over,
        "alt_olasilik": p_under,
        "spread_barem": s_line,
        "ev_handikap_olasilik": p_home_cover,
        "ev_galibiyet_olasilik": p_home_win,
        "lig_ort_rtg": league_avg_rtg,
        "ev_sakatlik_ceza": home_inj_pen,
        "dep_sakatlik_ceza": away_inj_pen,
    }


def build_expectation_commentary(home_name: str, away_name: str, home_m: dict | None, away_m: dict | None, proj: dict) -> str:
    if not home_m or not away_m or proj["beklenen_toplam"] is None:
        return (
            f"{home_name} ve {away_name} kar\u015f\u0131la\u015fmas\u0131 i\u00e7in g\u00fcncel tempo ve savunma verimlili\u011fi verileri hen\u00fcz tamamlanmad\u0131\u011f\u0131ndan say\u0131 baremi olas\u0131l\u0131\u011f\u0131 hesaplanmad\u0131. "
            f"Sezon ve kadro istatistikleri g?ncellendi?inde beklenti projeksiyonu otomatik olarak yenilenecektir."
        )
    inj_note = ""
    if (proj.get("ev_sakatlik_ceza") or 0) > 0 or (proj.get("dep_sakatlik_ceza") or 0) > 0:
        inj_note = f" (kadro eksikleri i?in -{proj['ev_sakatlik_ceza']:.1f} / -{proj['dep_sakatlik_ceza']:.1f} say? d?zeltmesi uyguland?)"

    h_saha = home_m.get("saha_ozet") or {}
    a_saha = away_m.get("saha_ozet") or {}
    h_ev = h_saha.get("ev") or {}
    a_dep = a_saha.get("dep") or {}
    h_tr = h_saha.get("trendler") or {}
    a_tr = a_saha.get("trendler") or {}

    eff_parts = []
    if home_m.get("efg_pct") and away_m.get("efg_pct"):
        eff_parts.append(f"\u015eut verimlili\u011fi %{home_m['efg_pct']:.1f} vs %{away_m['efg_pct']:.1f} eFG")
    if h_ev.get("over225_pct") is not None and a_dep.get("over225_pct") is not None:
        eff_parts.append(f"225.5 ?st saha e?ilimi ev %{h_ev['over225_pct']:.0f} / dep %{a_dep['over225_pct']:.0f}")
    if h_tr.get("b2b_o") and a_tr.get("b2b_o"):
        eff_parts.append(f"B2B karnesi {h_tr.get('b2b_g', 0)}G-{h_tr.get('b2b_m', 0)}M vs {a_tr.get('b2b_g', 0)}G-{a_tr.get('b2b_m', 0)}M")
    extra_nba = f" ({'; '.join(eff_parts)})." if eff_parts else "."

    return (
        f"{home_name} ({home_m['pace']:.1f} tempo, {home_m['ortg']:.1f} ORTG / {home_m['drtg']:.1f} DRTG) ile "
        f"{away_name} ({away_m['pace']:.1f} tempo, {away_m['ortg']:.1f} ORTG / {away_m['drtg']:.1f} DRTG) e\u015fle\u015fmesinde model beklentisi "
        f"{proj['beklenen_ev']:.1f} - {proj['beklenen_dep']:.1f} band\u0131nda olu\u015fuyor{inj_note}. "
        + (
            f"Toplam {proj['beklenen_toplam']:.1f} say\u0131 projeksiyonu alt\u0131nda {proj['total_barem']:.1f} baremi i\u00e7in \u00fcst olas\u0131l\u0131\u011f\u0131 %{proj['ust_olasilik']:.1f}, "
            f"ev sahibi galibiyet olas\u0131l\u0131\u011f\u0131 ise %{proj['ev_galibiyet_olasilik']:.1f} seviyesinde g\u00f6r\u00fcn\u00fcyor{extra_nba}"
            if proj.get("total_barem") is not None and proj.get("ust_olasilik") is not None
            else f"Toplam {proj['beklenen_toplam']:.1f} say\u0131 projeksiyonu hesapland\u0131; g\u00fcncel piyasa baremi hen\u00fcz a\u00e7\u0131klanmad\u0131\u011f\u0131ndan alt/\u00fcst olas\u0131l\u0131\u011f\u0131 \u00fcretilmedi. Ev sahibi galibiyet olas\u0131l\u0131\u011f\u0131 %{proj['ev_galibiyet_olasilik']:.1f} seviyesinde g\u00f6r\u00fcn\u00fcyor{extra_nba}"
        )
    )


def main() -> None:
    t0 = time.time()
    standings_map, conferences = load_standings_and_conferences()
    league_leaders = load_league_leaders()
    tum_oyuncular, info_by_id, info_by_name = load_all_player_stats()
    injuries_map = load_injuries_map()
    sb = fetch_json(SCOREBOARD_URL, timeout=20, retries=2)
    events = sb.get("events", [])

    def _event_state(ev):
        return ((((ev.get("status") or {}).get("type")) or {}).get("state") or "").lower()

    if not events or all(_event_state(ev) == "post" for ev in events):
        from datetime import timedelta
        now_ist = datetime.now(IST_TZ)
        for day_offset in range(0, 4):
            date_str = (now_ist + timedelta(days=day_offset)).strftime("%Y%m%d")
            next_sb = fetch_json(f"{SCOREBOARD_URL}?dates={date_str}", timeout=20, retries=2)
            next_events = next_sb.get("events", [])
            if next_events and any(_event_state(ev) != "post" for ev in next_events):
                print(f"[OTOMATIK GECIS] Varsayilan liste tamamlanmis; {date_str} fiksturu secildi ({len(next_events)} mac).")
                events = next_events
                break

    team_cache: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=10) as ex:
        futures = {
            ex.submit(fetch_single_team_stats, tid, st_info): tid
            for tid, st_info in standings_map.items()
        }
        for fut, tid in futures.items():
            res = fut.result()
            if res:
                team_cache[tid] = res

    valid_teams = list(team_cache.values())
    league_avg_rtg = round(sum(m["ortg"] for m in valid_teams) / len(valid_teams), 2) if valid_teams else 112.0
    tum_takimlar = sorted(valid_teams, key=lambda t: -t["net_rtg"])

    games = []
    for ev in events:
        comp = (ev.get("competitions") or [{}])[0]
        competitors = comp.get("competitors") or []
        home_c = next((c for c in competitors if c.get("homeAway") == "home"), None)
        away_c = next((c for c in competitors if c.get("homeAway") == "away"), None)
        if not home_c or not away_c:
            continue

        h_team = home_c.get("team", {})
        a_team = away_c.get("team", {})
        h_id = str(h_team.get("id") or "")
        a_id = str(a_team.get("id") or "")

        home_m = team_cache.get(h_id)
        away_m = team_cache.get(a_id)

        odds = (comp.get("odds") or [{}])[0]
        total_line = odds.get("overUnder")
        spread_line = odds.get("spread")
        try:
            total_line = float(total_line) if total_line is not None else None
        except (TypeError, ValueError):
            total_line = None
        try:
            spread_line = float(spread_line) if spread_line is not None else None
        except (TypeError, ValueError):
            spread_line = None

        h_inj = injuries_map.get(h_id, [])
        a_inj = injuries_map.get(a_id, [])
        h_pen = compute_team_injury_penalty(h_inj, info_by_id, info_by_name)
        a_pen = compute_team_injury_penalty(a_inj, info_by_id, info_by_name)

        proj = project_matchup(home_m, away_m, total_line, spread_line, league_avg_rtg, h_pen, a_pen)
        yorum = build_expectation_commentary(
            h_team.get("displayName", "Ev Sahibi"),
            a_team.get("displayName", "Deplasman"),
            home_m,
            away_m,
            proj,
        )

        st_obj = ev.get("status", {})
        st_type = st_obj.get("type", {})
        state = st_type.get("state", "pre")
        raw_detail = st_type.get("shortDetail", "")
        durum_tsi = format_tsi(ev.get("date"), raw_detail) if state == "pre" else raw_detail

        games.append({
            "id": ev.get("id"),
            "tarih": ev.get("date"),
            "durum_kod": state,
            "durum": durum_tsi,
            "periyot": st_obj.get("period", 0),
            "saat": st_obj.get("displayClock", ""),
            "ev_sahibi": h_team.get("displayName"),
            "ev_kisaltma": h_team.get("abbreviation"),
            "ev_logo": h_team.get("logo"),
            "ev_skor": int(home_c.get("score") or 0),
            "ev_periyotlar": [int(x.get("value") or 0) for x in (home_c.get("linescores") or [])],
            "deplasman": a_team.get("displayName"),
            "dep_kisaltma": a_team.get("abbreviation"),
            "dep_logo": a_team.get("logo"),
            "dep_skor": int(away_c.get("score") or 0),
            "dep_periyotlar": [int(x.get("value") or 0) for x in (away_c.get("linescores") or [])],
            "ev_metrik": home_m,
            "dep_metrik": away_m,
            "ev_sakatlik": h_inj,
            "dep_sakatlik": a_inj,
            "projeksiyon": proj,
            "ai_yorum": yorum,
        })

    from datetime import timezone, timedelta

    now_utc = datetime.now(timezone.utc)
    cutoff_72h = now_utc - timedelta(hours=72)
    active_ids = {str(g.get("id")) for g in games if g.get("id") is not None}

    def _parse_iso_utc(val):
        if not val:
            return None
        try:
            s = str(val).strip()
            if s.endswith("Z"):
                s = s[:-1] + "+00:00"
            dt = datetime.fromisoformat(s)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        except Exception:
            return None

    archive_map = {}
    if OUT_JSON.exists():
        try:
            prev = json.loads(OUT_JSON.read_text(encoding="utf-8"))
            for item in (prev.get("gecmis_analizler") or []) + (prev.get("maclar") or []):
                gid = item.get("id")
                if gid is not None:
                    archive_map[str(gid)] = item
        except Exception:
            pass

    for g in games:
        gid = g.get("id")
        if gid is not None:
            archive_map[str(gid)] = g

    gecmis_analizler = []
    for gid, item in archive_map.items():
        dt = _parse_iso_utc(item.get("tarih"))
        if dt is None or dt < cutoff_72h:
            continue
        if dt <= now_utc or gid not in active_ids or item.get("durum_kod") in ("in", "post"):
            gecmis_analizler.append(item)

    gecmis_analizler.sort(key=lambda x: str(x.get("tarih") or ""), reverse=True)

    now_tsi = datetime.now(IST_TZ).strftime("%d.%m.%Y %H:%M TSİ")
    payload = {
        "guncelleme": now_tsi,
        "lig_ort_rtg": league_avg_rtg,
        "mac_sayisi": len(games),
        "maclar": games,
        "gecmis_analizler": gecmis_analizler,
        "lig_istatistik": {
            "konferanslar": conferences,
            "liderler": league_leaders,
        },
        "takim_istatistik": tum_takimlar,
        "oyuncu_istatistik": tum_oyuncular,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    elapsed = round(time.time() - t0, 1)
    print(f"Tamamlandi ({elapsed}s): {len(games)} mac | {len(tum_takimlar)} takim | {len(tum_oyuncular)} oyuncu | Lig Ort RTG: {league_avg_rtg}")


def _fetch_day_games(date_str: str) -> list:
    from datetime import timezone
    url = f"{SCOREBOARD_URL}?dates={date_str}"
    try:
        data = fetch_json(url, timeout=15, retries=2)
    except Exception:
        return []
    games = []
    for ev in data.get("events", []):
        comp = (ev.get("competitions") or [{}])[0]
        comps = comp.get("competitors") or []
        home = next((c for c in comps if c.get("homeAway") == "home"), {})
        away = next((c for c in comps if c.get("homeAway") == "away"), {})
        st_type = ((ev.get("status") or {}).get("type") or {})
        state = st_type.get("state") or ""  # pre, in, post
        ev_date = ev.get("date") or ""
        saat_tsi = ""
        tarih_tsi = date_str
        try:
            dt_utc = datetime.fromisoformat(ev_date.replace("Z", "+00:00"))
            dt_tsi = dt_utc.astimezone(ZoneInfo("Europe/Istanbul"))
            tarih_tsi = dt_tsi.strftime("%d.%m.%Y")
            saat_tsi = dt_tsi.strftime("%H:%M")
        except Exception:
            pass
        h_team = home.get("team") or {}
        a_team = away.get("team") or {}
        games.append({
            "id": ev.get("id", ""),
            "tarih": tarih_tsi,
            "saat": saat_tsi,
            "tarih_iso": date_str,
            "durum": state,
            "durum_detay": st_type.get("shortDetail") or st_type.get("description") or "",
            "ev": h_team.get("displayName") or "",
            "ev_kisa": h_team.get("abbreviation") or "",
            "ev_logo": h_team.get("logo") or "",
            "ev_skor": home.get("score") if state in ("in", "post") else None,
            "dep": a_team.get("displayName") or "",
            "dep_kisa": a_team.get("abbreviation") or "",
            "dep_logo": a_team.get("logo") or "",
            "dep_skor": away.get("score") if state in ("in", "post") else None,
        })
    return games



def _fetch_team_splits(team_id: str) -> dict:
    url = f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/{team_id}/schedule"
    try:
        data = fetch_json(url, timeout=15, retries=2)
    except Exception:
        return {}
    events = data.get("events") or []
    ev_games, dep_games, all_games = [], [], []
    tid = str(team_id)

    for ev in events:
        comps = ev.get("competitions") or []
        if not comps:
            continue
        comp = comps[0]
        state = ((((comp.get("status") or {}).get("type")) or {}).get("state") or "").lower()
        if state != "post":
            continue
        competitors = comp.get("competitors") or []
        me = next((c for c in competitors if str((c.get("team") or {}).get("id") or "") == tid), None)
        opp = next((c for c in competitors if str((c.get("team") or {}).get("id") or "") != tid), None)
        if not me or not opp:
            continue
        def _score(c):
            sc = c.get("score")
            if isinstance(sc, dict):
                return int(round(float(sc.get("value") or 0)))
            try:
                return int(round(float(sc or 0)))
            except Exception:
                return 0
        my_pts, opp_pts = _score(me), _score(opp)
        if my_pts == 0 and opp_pts == 0:
            continue
        won = bool(me.get("winner")) if me.get("winner") is not None else (my_pts > opp_pts)
        is_home = (me.get("homeAway") or "").lower() == "home"
        rec = (ev.get("date") or "", my_pts, opp_pts, "G" if won else "M")
        all_games.append(rec)
        (ev_games if is_home else dep_games).append(rec)

    def _agg(rows):
        rows_sorted = sorted(rows, key=lambda x: x[0])
        o = len(rows_sorted)
        g = sum(1 for r in rows_sorted if r[3] == "G")
        m = o - g
        a = sum(r[1] for r in rows_sorted)
        y = sum(r[2] for r in rows_sorted)
        o220 = sum(1 for r in rows_sorted if (r[1] + r[2]) > 220.5)
        o225 = sum(1 for r in rows_sorted if (r[1] + r[2]) > 225.5)
        o230 = sum(1 for r in rows_sorted if (r[1] + r[2]) > 230.5)
        return {
            "o": o,
            "g": g,
            "m": m,
            "a": a,
            "y": y,
            "av": a - y,
            "ppg": round(a / o, 1) if o else 0.0,
            "opp_ppg": round(y / o, 1) if o else 0.0,
            "tot_avg": round((a + y) / o, 1) if o else 0.0,
            "over220_pct": round((o220 / o) * 100, 1) if o else 0.0,
            "over225_pct": round((o225 / o) * 100, 1) if o else 0.0,
            "over230_pct": round((o230 / o) * 100, 1) if o else 0.0,
            "oran": round((g / o) * 100, 1) if o else 0.0,
            "son5": [r[3] for r in rows_sorted[-5:]],
        }

    all_sorted = sorted(all_games, key=lambda x: x[0])
    s5 = all_sorted[-5:]
    s10 = all_sorted[-10:]
    clutch = [r for r in all_sorted if abs(r[1] - r[2]) <= 5]
    blowout_w = sum(1 for r in all_sorted if (r[1] - r[2]) >= 10)
    blowout_l = sum(1 for r in all_sorted if (r[2] - r[1]) >= 10)

    b2b_rows = []
    prev_dt = None
    for r in all_sorted:
        try:
            cur_dt = datetime.fromisoformat(r[0].replace("Z", "+00:00")).date()
            if prev_dt and (cur_dt - prev_dt).days == 1:
                b2b_rows.append(r)
            prev_dt = cur_dt
        except Exception:
            prev_dt = None

    trendler = {
        "son5_ppg": round(sum(r[1] for r in s5) / len(s5), 1) if s5 else 0.0,
        "son5_opp_ppg": round(sum(r[2] for r in s5) / len(s5), 1) if s5 else 0.0,
        "son5_fark": round(sum(r[1] - r[2] for r in s5) / len(s5), 1) if s5 else 0.0,
        "son10_g": sum(1 for r in s10 if r[3] == "G"),
        "son10_m": sum(1 for r in s10 if r[3] == "M"),
        "son10_ppg": round(sum(r[1] for r in s10) / len(s10), 1) if s10 else 0.0,
        "yakin_g": sum(1 for r in clutch if r[3] == "G"),
        "yakin_m": sum(1 for r in clutch if r[3] == "M"),
        "fark10_g": blowout_w,
        "fark10_m": blowout_l,
        "b2b_o": len(b2b_rows),
        "b2b_g": sum(1 for r in b2b_rows if r[3] == "G"),
        "b2b_m": sum(1 for r in b2b_rows if r[3] == "M"),
        "b2b_ppg": round(sum(r[1] for r in b2b_rows) / len(b2b_rows), 1) if b2b_rows else 0.0,
    }

    return {"ev": _agg(ev_games), "dep": _agg(dep_games), "toplam": _agg(all_games), "trendler": trendler}


def append_past_and_upcoming_to_json(out_json_path: Path):
    from datetime import timedelta
    if not out_json_path.exists():
        return
    with out_json_path.open("r", encoding="utf-8") as f:
        payload = json.load(f)

    now_tsi = datetime.now(ZoneInfo("Europe/Istanbul"))
    past_dates = [(now_tsi - timedelta(days=i)).strftime("%Y%m%d") for i in range(0, 8)]
    future_dates = [(now_tsi + timedelta(days=i)).strftime("%Y%m%d") for i in range(0, 8)]

    gecmis = []
    gelecek = []

    with ThreadPoolExecutor(max_workers=6) as ex:
        past_results = list(ex.map(_fetch_day_games, past_dates))
        future_results = list(ex.map(_fetch_day_games, future_dates))

    for day_list in past_results:
        for g in day_list:
            if g["durum"] == "post":
                gecmis.append(g)

    for day_list in future_results:
        for g in day_list:
            if g["durum"] in ("pre", "in"):
                gelecek.append(g)

    gecmis.sort(key=lambda x: (x["tarih_iso"], x["saat"]), reverse=True)
    gelecek.sort(key=lambda x: (x["tarih_iso"], x["saat"]))

    payload["gecmis_maclar"] = gecmis
    payload["gelecek_fikstur"] = gelecek

    # Bitmis mac skorlarini gecmis_analizler listesine de yansit
    post_by_id = {str(g.get("id")): g for g in gecmis if g.get("id") is not None}
    for ga in payload.get("gecmis_analizler") or []:
        gid = str(ga.get("id") or "")
        src = post_by_id.get(gid)
        if not src:
            continue
        if ga.get("durum_kod") != "post" or ga.get("ev_skor") is None or ga.get("dep_skor") is None:
            ga["durum_kod"] = "post"
            ga["durum"] = "Final"
            ga["saat"] = ""
            if src.get("ev_skor") is not None:
                ga["ev_skor"] = src["ev_skor"]
            if src.get("dep_skor") is not None:
                ga["dep_skor"] = src["dep_skor"]

    teams = payload.get("takim_istatistik") or []
    team_ids = [str(t.get("id") or "") for t in teams if t.get("id")]
    if team_ids:
        with ThreadPoolExecutor(max_workers=6) as ex:
            split_results = list(ex.map(_fetch_team_splits, team_ids))
        split_map = dict(zip(team_ids, split_results))
        for t in teams:
            sp = split_map.get(str(t.get("id") or ""))
            if sp:
                t["saha_ozet"] = sp

    with out_json_path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print(f"[EK] {len(gecmis)} gecmis mac, {len(gelecek)} gelecek fikstur maci eklendi -> {out_json_path.name}")

if __name__ == "__main__":
    main()
    append_past_and_upcoming_to_json(Path(__file__).resolve().parent / "gunluk_nba.json")