import html
import json
import pathlib
import re
import subprocess
import sys
from datetime import datetime

def esc(v):
    return html.escape(str(v or ""))

def norm_team(name):
    s = str(name or "").lower()
    for ch in ["–", "-", ".", ",", "'"]:
        s = s.replace(ch, " ")
    s = re.sub(r"\bla\b", "los angeles", s)
    s = re.sub(r"\bny\b", "new york", s)
    tokens = [t for t in s.split() if t not in {"fc", "ac", "cf", "sc", "cd", "city", "town", "united", "rovers", "albion", "athletic", "county", "wanderers"}]
    return " ".join(tokens) if tokens else s.strip()

def teams_match(mac_str, ev_raw, dep_raw):
    parts = re.split(r"\s*[–-]\s*", str(mac_str or ""), maxsplit=1)
    if len(parts) != 2:
        return False
    h1, a1 = norm_team(parts[0]), norm_team(parts[1])
    h2, a2 = norm_team(ev_raw), norm_team(dep_raw)
    if not h1 or not a1 or not h2 or not a2:
        return False
    return (h1 in h2 or h2 in h1) and (a1 in a2 or a2 in a1)

def eval_football_pick(tercih, hs, as_):
    t = str(tercih or "").lower()
    tot = hs + as_
    if "&" in t:
        parts = [p.strip() for p in t.split("&") if p.strip()]
        if not parts:
            return None
        results = [eval_football_pick(p, hs, as_) for p in parts]
        if any(r is None for r in results):
            return None
        return "kazandi" if all(r == "kazandi" for r in results) else "kaybetti"
    if "korner" in t:
        return None
    if "ma\u00e7 sonucu: 1" in t or t == "ms1":
        return "kazandi" if hs > as_ else "kaybetti"
    if "ma\u00e7 sonucu: x" in t or t == "msx":
        return "kazandi" if hs == as_ else "kaybetti"
    if "ma\u00e7 sonucu: 2" in t or t == "ms2":
        return "kazandi" if hs < as_ else "kaybetti"
    m_ou = re.search(r"(\d+(?:\.\d+)?)\s*:?\s*(\u00fcst|alt)", t)
    if m_ou:
        line = float(m_ou.group(1))
        side = m_ou.group(2)
        if side == "\u00fcst":
            return "kazandi" if tot > line else "kaybetti"
        return "kazandi" if tot < line else "kaybetti"
    m_ou_pre = re.search(r"alt/\u00fcst\s*(\d+(?:\.\d+)?)", t)
    if m_ou_pre:
        line = float(m_ou_pre.group(1))
        return "kazandi" if tot > line else "kaybetti"
    if "kar\u015f\u0131l\u0131kl\u0131 gol: var" in t or "kg var" in t:
        return "kazandi" if (hs > 0 and as_ > 0) else "kaybetti"
    if "kar\u015f\u0131l\u0131kl\u0131 gol: yok" in t or "kg yok" in t:
        return "kazandi" if (hs == 0 or as_ == 0) else "kaybetti"
    return None
def eval_nba_pick(tercih, hs, as_, mac=""):
    t = str(tercih or "").lower()
    tot = hs + as_
    m_ou = re.search(r"(\d+(?:\.\d+)?)\s*(\u00fcst|alt)", t)
    if m_ou:
        line = float(m_ou.group(1))
        side = m_ou.group(2)
        if side == "\u00fcst":
            return "kazandi" if tot > line else "kaybetti"
        return "kazandi" if tot < line else "kaybetti"
    m_sp = re.search(r"([+-]\d+(?:\.\d+)?)", t)
    if m_sp:
        spread = float(m_sp.group(1))
        parts = re.split(r"\s*[\u2013-]\s*", str(mac or ""), maxsplit=1)
        if len(parts) == 2:
            ev_n = norm_team(parts[0])
            dep_n = norm_team(parts[1])
            t_clean = norm_team(re.sub(r"[+-]?\d+(?:\.\d+)?|handikap|ms\s*[12]", " ", t))
            if dep_n and any(tok in dep_n.split() for tok in t_clean.split() if len(tok) > 2):
                return "kazandi" if (as_ + spread) > hs else "kaybetti"
            if ev_n and any(tok in ev_n.split() for tok in t_clean.split() if len(tok) > 2):
                return "kazandi" if (hs + spread) > as_ else "kaybetti"
        if re.search(r"\bms\s*2\b", t):
            return "kazandi" if (as_ + spread) > hs else "kaybetti"
        if re.search(r"\bms\s*1\b", t):
            return "kazandi" if (hs + spread) > as_ else "kaybetti"
    if re.search(r"(\bms\s*1\b|ma\u00e7 sonucu\s*:?\s*1\b)", t):
        return "kazandi" if hs > as_ else "kaybetti"
    if re.search(r"(\bms\s*2\b|ma\u00e7 sonucu\s*:?\s*2\b)", t):
        return "kazandi" if as_ > hs else "kaybetti"
    return None
def apply_manual_result(query_team, new_status, score_text="-"):
    bulten_path = pathlib.Path("editor_bulten.json")
    data = json.loads(bulten_path.read_text(encoding="utf-8"))
    q = query_team.lower().strip()
    st = new_status.lower().strip()
    if st not in {"kazandi", "kaybetti", "bekliyor"}:
        print("[HATA] Durum yalnizca kazandi, kaybetti veya bekliyor olabilir.")
        return
    matched = 0
    for t in data.get("tercihler") or []:
        if q in str(t.get("mac", "")).lower():
            t["durum"] = st
            if score_text != "-":
                t["sonuc_skor"] = score_text
            matched += 1
    if matched:
        data["guncelleme"] = datetime.now().strftime("%d.%m.%Y %H:%M")
        bulten_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[OK] '{query_team}' icin {matched} tercih '{st}' ({score_text}) olarak guncellendi.")
    else:
        print(f"[UYARI] '{query_team}' ile eslesen mac bulunamadi.")

def sync_results():
    bulten_path = pathlib.Path("editor_bulten.json")
    data = json.loads(bulten_path.read_text(encoding="utf-8"))
    tercihler = data.get("tercihler") or []
    changed = False

    fb_finished = []
    for fb_name in ["gunluk_bulten.json", "gecmis_analizler.json"]:
        fb_path = pathlib.Path(fb_name)
        if not fb_path.exists():
            continue
        try:
            fb_raw = json.loads(fb_path.read_text(encoding="utf-8"))
            fb_list = fb_raw if isinstance(fb_raw, list) else fb_raw.get("maclar", [])
            for m in fb_list:
                hs, as_ = m.get("ev_skor"), m.get("dep_skor")
                dur = str(m.get("durum") or m.get("durum_metin") or "").upper()
                if hs is not None and as_ is not None and any(k in dur for k in ["FT", "BITTI", "BİTTİ", "FINISH", "MS", "TAMAM", "POST"]):
                    fb_finished.append((m.get("ev_sahibi"), m.get("deplasman"), int(hs), int(as_)))
        except Exception:
            pass

    nba_sources = []
    try:
        r_nba = subprocess.run(
            ["git", "show", "origin/live-data:nba/gunluk_nba.json"],
            capture_output=True, text=True, encoding="utf-8", errors="replace"
        )
        if r_nba.returncode == 0 and r_nba.stdout.strip():
            nba_sources.append(json.loads(r_nba.stdout))
    except Exception:
        pass
    nba_path = pathlib.Path("nba/gunluk_nba.json")
    if nba_path.exists():
        try:
            nba_sources.append(json.loads(nba_path.read_text(encoding="utf-8")))
        except Exception:
            pass

    nba_finished = []
    for nba_raw in nba_sources:
        nba_list = (nba_raw.get("maclar") or []) + (nba_raw.get("gecmis_analizler") or [])
        for m in nba_list:
            hs, as_ = m.get("ev_skor"), m.get("dep_skor")
            dkod = str(m.get("durum_kod") or m.get("durum") or "").upper()
            if hs is not None and as_ is not None and ("FINAL" in dkod or "BİTTİ" in dkod or "BITTI" in dkod or "POST" in dkod):
                nba_finished.append((m.get("ev_sahibi"), m.get("deplasman"), int(hs), int(as_)))

    pick_status_by_match = {}
    for t in tercihler:
        mac = t.get("mac", "")
        spor = t.get("spor", "")
        if spor == "futbol":
            for ev, dep, hs, as_ in fb_finished:
                if teams_match(mac, ev, dep):
                    skor_str = f"{hs}-{as_}"
                    cur_skor = str(t.get("sonuc_skor") or "")
                    if not cur_skor.startswith(skor_str):
                        t["sonuc_skor"] = skor_str
                        changed = True
                    res = eval_football_pick(t.get("tercih"), hs, as_)
                    if res and t.get("durum") != res:
                        t["durum"] = res
                        if res in {"kazandi", "kaybetti"} and t.get("yorum"):
                            t["yorum"] = ""
                        changed = True
                    break
        elif spor == "nba":
            for ev, dep, hs, as_ in nba_finished:
                if teams_match(mac, ev, dep):
                    skor_str = f"{hs}-{as_} ({hs + as_})"
                    if t.get("sonuc_skor") != skor_str:
                        t["sonuc_skor"] = skor_str
                        changed = True
                    res = eval_nba_pick(t.get("tercih"), hs, as_, mac)
                    if res and t.get("durum") != res:
                        t["durum"] = res
                        if res in {"kazandi", "kaybetti"} and t.get("yorum"):
                            t["yorum"] = ""
                        changed = True
                    break
        pick_status_by_match[mac] = (t.get("durum", "bekliyor"), t.get("sonuc_skor", "-"))

    for kupon in data.get("ortak_kuponlar") or []:
        leg_states = []
        for km in kupon.get("maclar") or []:
            st, sk = pick_status_by_match.get(
                km.get("mac", ""),
                (km.get("durum", "bekliyor"), km.get("sonuc_skor", "-"))
            )
            if km.get("durum") != st:
                km["durum"] = st
                changed = True
            if km.get("sonuc_skor") != sk:
                km["sonuc_skor"] = sk
                changed = True
            leg_states.append(st)
        if leg_states:
            if all(s in {"kazandi", "kaybetti"} for s in leg_states):
                new_k_st = "tamamlandi"
            else:
                new_k_st = "bekliyor"
            if kupon.get("durum") != new_k_st:
                kupon["durum"] = new_k_st
                changed = True

    if changed:
        data["guncelleme"] = datetime.now().strftime("%d.%m.%Y %H:%M")
        bulten_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        print("[OK] Biten mac skorlari ve kupon durumlari editor_bulten.json icine islendi.")
    else:
        print("[BILGI] Henuz sonuclanan yeni mac yok; mevcut durum korundu.")
    prune_old_picks(keep_days=3)

def extract_nav_and_footer():
    src_path = pathlib.Path("analizler.html")
    if not src_path.exists():
        src_path = pathlib.Path("index.html")
    if src_path.exists():
        raw = src_path.read_text(encoding="utf-8")
        hdr_m = re.search(r"(<header\b.*?</header>)", raw, flags=re.S)
        ftr_m = re.search(r"(<footer\b.*?</footer>)", raw, flags=re.S)
        header_html = hdr_m.group(1) if hdr_m else ""
        footer_html = ftr_m.group(1) if ftr_m else ""
        if header_html:
            header_html = header_html.replace(
                'href="/analizler" class="inline-flex items-center justify-center gap-1 px-2 py-1 rounded-lg text-[11px] font-bold border border-emerald-500/70 bg-emerald-500/15 text-emerald-300',
                'href="/analizler" class="inline-flex items-center justify-center gap-1 px-2 py-1 rounded-lg text-[11px] font-bold border border-slate-700/80 bg-slate-900/90 text-slate-200 hover:border-slate-500 hover:text-white'
            )
            if "/editor" not in header_html:
                header_html = header_html.replace(
                    '<a href="/analizler"',
                    '<a href="/editor" class="inline-flex items-center justify-center gap-1 px-2 py-1 rounded-lg text-[11px] font-bold border border-amber-500/70 bg-amber-500/15 text-amber-300 whitespace-nowrap shrink-0">✍️ Editör</a>\n      <a href="/analizler"'
                )
            else:
                header_html = re.sub(
                    r'<a href="/editor" class="[^"]*">',
                    '<a href="/editor" class="inline-flex items-center justify-center gap-1 px-2 py-1 rounded-lg text-[11px] font-bold border border-amber-500/70 bg-amber-500/15 text-amber-300 whitespace-nowrap shrink-0">',
                    header_html
                )
        return header_html, footer_html
    return "", ""

def parse_pick_date(tarih_saat_str, ref_dt=None):
    m = re.search(r"(\d{1,2})\.(\d{1,2})", str(tarih_saat_str or ""))
    if not m:
        return None
    day, month = int(m.group(1)), int(m.group(2))
    base = ref_dt or datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    candidates = []
    for y in (base.year - 1, base.year, base.year + 1):
        try:
            candidates.append(datetime(y, month, day))
        except ValueError:
            pass
    if not candidates:
        return None
    return min(candidates, key=lambda dt: abs((dt - base).days))

def prune_old_picks(keep_days=3):
    bulten_path = pathlib.Path("editor_bulten.json")
    if not bulten_path.exists():
        return
    data = json.loads(bulten_path.read_text(encoding="utf-8"))
    tercihler = data.get("tercihler") or []
    arsiv_ozet = data.get("arsiv_ozet") or {}
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    parsed_dates = [parse_pick_date(t.get("tarih_saat"), today) for t in tercihler]
    valid_dates = [d for d in parsed_dates if d is not None]
    ref_dt = max([today] + valid_dates) if valid_dates else today

    kept = []
    pruned_count = 0
    for t, p_dt in zip(tercihler, parsed_dates):
        st = t.get("durum", "bekliyor")
        if st in {"kazandi", "kaybetti"} and p_dt is not None and (ref_dt - p_dt).days > keep_days:
            ed = t.get("editor") or "MatchDataPro"
            bucket = arsiv_ozet.setdefault(ed, {"total": 0, "won": 0, "lost": 0, "odds_sum": 0.0, "odds_count": 0})
            bucket["total"] = int(bucket.get("total", 0)) + 1
            if st == "kazandi":
                bucket["won"] = int(bucket.get("won", 0)) + 1
            elif st == "kaybetti":
                bucket["lost"] = int(bucket.get("lost", 0)) + 1
            try:
                ov = float(str(t.get("oran")).replace(",", "."))
                bucket["odds_sum"] = round(float(bucket.get("odds_sum", 0.0)) + ov, 4)
                bucket["odds_count"] = int(bucket.get("odds_count", 0)) + 1
            except Exception:
                pass
            pruned_count += 1
        else:
            kept.append(t)

    if pruned_count > 0:
        data["tercihler"] = kept
        data["arsiv_ozet"] = arsiv_ozet
        data["guncelleme"] = datetime.now().strftime("%d.%m.%Y %H:%M")
        bulten_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[OK] {keep_days} gunu asan {pruned_count} eski tercih arsiv_ozet sayacina devredilip temizlendi.")

def calc_stats(tercihler, editor_name, arsiv_ozet=None):
    items = [t for t in tercihler if t.get("editor") == editor_name]
    arch = (arsiv_ozet or {}).get(editor_name) or {}
    total = len(items) + int(arch.get("total", 0))
    won = sum(1 for t in items if t.get("durum") == "kazandi") + int(arch.get("won", 0))
    lost = sum(1 for t in items if t.get("durum") == "kaybetti") + int(arch.get("lost", 0))
    settled = won + lost
    rate = f"%{(won / settled * 100):.0f}" if settled > 0 else "İlk Seri"
    odds_vals = []
    for t in items:
        try:
            odds_vals.append(float(str(t.get("oran")).replace(",", ".")))
        except Exception:
            pass
    odds_sum = sum(odds_vals) + float(arch.get("odds_sum", 0.0))
    odds_count = len(odds_vals) + int(arch.get("odds_count", 0))
    avg_odd = f"{(odds_sum / odds_count):.2f}" if odds_count > 0 else "-"
    return total, won, lost, rate, avg_odd

def badge_html(durum):
    if durum == "kazandi":
        return '<span class="px-2.5 py-1 rounded-lg bg-emerald-500/15 border border-emerald-500/40 text-emerald-300 font-bold text-[11px]">✅ Kazandı</span>'
    if durum == "kaybetti":
        return '<span class="px-2.5 py-1 rounded-lg bg-rose-500/15 border border-rose-500/40 text-rose-300 font-bold text-[11px]">❌ Kaybetti</span>'
    if durum == "tamamlandi":
        return '<span class="px-2.5 py-1 rounded-lg bg-sky-500/15 border border-sky-500/40 text-sky-300 font-bold text-[11px]">✅ Tamamlandı</span>'
    return '<span class="px-2.5 py-1 rounded-lg bg-amber-500/15 border border-amber-500/35 text-amber-300 font-bold text-[11px]">⏳ Bekliyor</span>'

def build_page():
    sync_results()
    data = json.loads(pathlib.Path("editor_bulten.json").read_text(encoding="utf-8"))
    editors = data.get("editors") or {}
    arsiv_ozet = data.get("arsiv_ozet") or {}
    kuponlar = data.get("ortak_kuponlar") or ([data["ortak_kupon"]] if data.get("ortak_kupon") else [])
    tercihler = data.get("tercihler") or []
    guncelleme = esc(data.get("guncelleme"))
    header_html, footer_html = extract_nav_and_footer()

    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    dated_items = [(t, parse_pick_date(t.get("tarih_saat"), today)) for t in tercihler]
    valid_dates = [dt for _, dt in dated_items if dt is not None]
    latest_day = max(valid_dates) if valid_dates else None
    active_tercihler = [
        t for t, dt in dated_items
        if t.get("durum", "bekliyor") == "bekliyor" or (latest_day is not None and dt == latest_day)
    ]

    editor_cards = ""
    for key, accent, icon in [
        ("MatchDataPro", "emerald", "🎯"),
        ("QuantCore", "sky", "🧠"),
    ]:
        ed = editors.get(key) or {}
        total, won, lost, rate, avg_odd = calc_stats(tercihler, key, arsiv_ozet)
        editor_cards += f"""
        <div class="rounded-2xl border border-{accent}-500/35 bg-slate-900/65 p-5 flex flex-col justify-between gap-4">
          <div class="flex items-start justify-between gap-3">
            <div class="flex items-center gap-3">
              <div class="w-11 h-11 rounded-xl bg-{accent}-500/15 border border-{accent}-500/40 flex items-center justify-center text-xl">{icon}</div>
              <div>
                <div class="flex items-center gap-2">
                  <h2 class="text-base md:text-lg font-extrabold text-white">{esc(ed.get("ad", key))}</h2>
                  <span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-{accent}-500/15 border border-{accent}-500/35 text-{accent}-300">{esc(ed.get("rozet"))}</span>
                </div>
                <p class="text-xs text-slate-400 mt-0.5">{esc(ed.get("unvan"))}</p>
              </div>
            </div>
          </div>
          <p class="text-xs text-slate-300 leading-relaxed">{esc(ed.get("aciklama"))}</p>
          <div class="grid grid-cols-3 gap-2 pt-2 border-t border-slate-800/80 text-center">
            <div class="p-2 rounded-xl bg-slate-950/70">
              <div class="text-[10px] text-slate-400 uppercase">Aktif / Toplam</div>
              <div class="text-sm font-extrabold text-white mt-0.5">{total} Tercih</div>
            </div>
            <div class="p-2 rounded-xl bg-slate-950/70">
              <div class="text-[10px] text-slate-400 uppercase">Başarı Karnesi</div>
              <div class="text-sm font-extrabold text-{accent}-300 mt-0.5">{rate} ({won}G-{lost}M)</div>
            </div>
            <div class="p-2 rounded-xl bg-slate-950/70">
              <div class="text-[10px] text-slate-400 uppercase">Ort. Oran</div>
              <div class="text-sm font-extrabold text-amber-300 mt-0.5">{avg_odd}</div>
            </div>
          </div>
        </div>"""

    tercih_map = {t.get("mac", ""): t for t in tercihler}
    kupon_sections = ""
    for idx, kupon in enumerate(kuponlar):
        kupon_rows = ""
        copy_lines = [f"{kupon.get('baslik')} (Toplam Oran: {kupon.get('toplam_oran')})"]
        for km in kupon.get("maclar") or []:
            a_url = km.get("analiz_url") or "/"
            ref_t = tercih_map.get(km.get("mac", ""), {})
            km_durum = km.get("durum") or ref_t.get("durum") or "bekliyor"
            km_skor_raw = km.get("sonuc_skor") if km.get("sonuc_skor") not in (None, "", "-") else (ref_t.get("sonuc_skor") or "-")
            if km_durum == "kazandi":
                card_border = "border-emerald-500/40 hover:border-emerald-400/60"
            elif km_durum == "kaybetti":
                card_border = "border-rose-500/40 hover:border-rose-400/60"
            else:
                card_border = "border-slate-800/90 hover:border-slate-700"
            if km_skor_raw and km_skor_raw != "-":
                skor_badge = f'<span class="px-2 py-0.5 rounded-md bg-slate-900 border border-slate-700/80 text-slate-200 font-mono text-[11px] font-bold">Skor: {esc(km_skor_raw)}</span>'
            else:
                skor_badge = '<span class="text-[11px] text-slate-500 font-medium">Maç Bekleniyor</span>'
            copy_lines.append(f"- {km.get('saat')} | {km.get('mac')} -> {km.get('tercih')} ({km.get('oran')})")
            kupon_rows += f"""
            <div class="flex flex-col justify-between gap-2.5 p-3 rounded-xl bg-slate-950/85 border {card_border} transition">
              <div class="flex flex-wrap items-center justify-between gap-2">
                <div class="flex items-center gap-2.5">
                  <span class="px-2 py-0.5 rounded bg-slate-800 text-slate-300 font-mono text-[11px] font-bold whitespace-nowrap shrink-0">{esc(km.get("saat"))}</span>
                  <div>
                    <a href="{esc(a_url)}" class="text-xs md:text-sm font-bold text-white hover:text-emerald-300 transition">{esc(km.get("mac"))} <span class="text-[10px] text-slate-400 inline-block">↗</span></a>
                    <div class="text-[11px] text-emerald-300 font-semibold mt-0.5">{esc(km.get("tercih"))}</div>
                  </div>
                </div>
                <div class="flex items-center gap-2">
                  <span class="px-2 py-0.5 rounded-lg bg-sky-500/15 border border-sky-500/30 text-sky-300 text-[11px] font-bold">{esc(km.get("marj"))}</span>
                  <span class="px-2.5 py-1 rounded-lg bg-amber-500/15 border border-amber-500/40 text-amber-300 text-xs font-extrabold">{esc(km.get("oran"))}</span>
                </div>
              </div>
              <div class="pt-2 border-t border-slate-800/80 flex items-center justify-between gap-2">
                {skor_badge}
                {badge_html(km_durum)}
              </div>
            </div>"""
        copy_lines.append("futbolanalizai.com/editor")
        copy_payload = esc("\n".join(copy_lines))
        kupon_sections += f"""
        <section class="rounded-2xl border border-amber-500/40 bg-gradient-to-r from-slate-900/95 via-slate-900 to-amber-950/20 p-5 md:p-6 space-y-4">
          <div class="flex flex-wrap items-center justify-between gap-3">
            <div>
              <div class="text-[11px] font-bold text-amber-300 uppercase tracking-wider">{esc(kupon.get("etiket") or "🔥 Ortak Vitrin Kurgusu")}</div>
              <h2 class="text-lg md:text-xl font-extrabold text-white mt-0.5">{esc(kupon.get("baslik"))}</h2>
              <p class="text-xs text-slate-400 mt-0.5">{esc(kupon.get("alt_baslik"))}</p>
            </div>
            <div class="flex flex-wrap items-center gap-2">
              <button type="button" data-copy="{copy_payload}" class="copy-kupon-btn px-3 py-2 rounded-xl bg-slate-900/90 border border-slate-700 hover:border-emerald-500/60 text-slate-200 hover:text-emerald-300 text-xs font-bold transition">📋 Kopyala</button>
              {badge_html(kupon.get("durum"))}
              <div class="px-3.5 py-2 rounded-xl bg-amber-500/15 border border-amber-500/45 text-right">
                <div class="text-[10px] text-amber-200 uppercase font-bold">Toplam Oran</div>
                <div class="text-lg font-extrabold text-amber-300 leading-none mt-0.5">{esc(kupon.get("toplam_oran"))}</div>
              </div>
            </div>
          </div>
          <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
            {kupon_rows}
          </div>
          <p class="text-xs text-slate-300 bg-slate-950/60 border border-slate-800/80 rounded-xl px-3.5 py-2.5">
            💡 <strong>Ortak Değerlendirme:</strong> {esc(kupon.get("not"))}
          </p>
        </section>"""

    pick_cards = ""
    for t in active_tercihler:
        ed_name = t.get("editor", "")
        is_mdp = ed_name == "MatchDataPro"
        ed_badge = (
            '<span class="px-2 py-0.5 rounded-md bg-emerald-500/15 border border-emerald-500/35 text-emerald-300 font-bold text-[11px]">🎯 MatchDataPro</span>'
            if is_mdp else
            '<span class="px-2 py-0.5 rounded-md bg-sky-500/15 border border-sky-500/35 text-sky-300 font-bold text-[11px]">🧠 QuantCore AI</span>'
        )
        spor_icon = "🏀 NBA" if t.get("spor") == "nba" else "⚽ Futbol"
        oran_txt = esc(t.get("oran"))
        oran_pill = f'<span class="px-2.5 py-1 rounded-lg bg-amber-500/15 border border-amber-500/40 text-amber-300 font-extrabold text-xs">Oran: {oran_txt}</span>' if oran_txt != "-" else '<span class="px-2.5 py-1 rounded-lg bg-slate-800 text-slate-300 font-bold text-[11px]">Özel Seçim</span>'
        skor_txt = esc(t.get("sonuc_skor"))
        skor_pill = f'<span class="px-2 py-0.5 rounded bg-slate-800 text-slate-200 font-mono font-bold">Skor: {skor_txt}</span>' if skor_txt != "-" else ""
        a_url = esc(t.get("analiz_url") or "/")
        yorum_txt = esc(t.get("yorum")) if t.get("durum", "bekliyor") == "bekliyor" else ""
        yorum_block = f'<p class="text-xs text-slate-300 leading-relaxed">{yorum_txt}</p>' if yorum_txt else ""

        pick_cards += f"""
        <article data-editor="{esc(ed_name)}" data-spor="{esc(t.get("spor"))}" class="pick-card rounded-2xl border border-slate-800 bg-slate-900/55 p-5 flex flex-col justify-between gap-3.5 hover:border-slate-700 transition">
          <div class="space-y-2.5">
            <div class="flex flex-wrap items-center justify-between gap-2">
              <div class="flex items-center gap-1.5 flex-wrap">
                {ed_badge}
                <span class="px-2 py-0.5 rounded-md bg-slate-800 text-slate-300 text-[11px] font-semibold">{spor_icon} • {esc(t.get("lig"))}</span>
              </div>
              <span class="text-[11px] font-mono text-slate-400">{esc(t.get("tarih_saat"))}</span>
            </div>
            <div>
              <h3 class="text-base font-extrabold text-white">
                <a href="{a_url}" class="hover:text-emerald-300 transition">{esc(t.get("mac"))}</a>
              </h3>
              <div class="flex flex-wrap items-center gap-2 mt-1.5">
                <span class="px-2.5 py-1 rounded-lg bg-emerald-500/15 border border-emerald-500/40 text-emerald-200 font-extrabold text-xs">{esc(t.get("tercih"))}</span>
                {oran_pill}
              </div>
            </div>
            <div class="text-[11px] font-bold text-sky-300 bg-sky-500/10 border border-sky-500/25 rounded-lg px-2.5 py-1.5">
              📊 {esc(t.get("guven_marji"))}
            </div>
            {yorum_block}
          </div>
          <div class="flex items-center justify-between gap-2 pt-2.5 border-t border-slate-800/80 text-[11px]">
            <div class="flex items-center gap-2">
              <a href="{a_url}" class="px-2.5 py-1 rounded-lg bg-slate-800/90 hover:bg-slate-700 text-emerald-300 font-bold transition inline-flex items-center gap-1">Maç Analizi ↗</a>
              {skor_pill}
            </div>
            {badge_html(t.get("durum"))}
          </div>
        </article>"""

    archive_rows = ""
    for t in tercihler:
        a_url = esc(t.get("analiz_url") or "/")
        archive_rows += f"""
        <tr class="border-b border-slate-800/70 hover:bg-slate-900/60 transition">
          <td class="py-2.5 px-3 text-slate-400 whitespace-nowrap font-mono">{esc(t.get("tarih_saat"))}</td>
          <td class="py-2.5 px-3 font-bold text-white whitespace-nowrap">{esc(t.get("editor"))}</td>
          <td class="py-2.5 px-3 text-slate-300 whitespace-nowrap">{esc(t.get("lig"))}</td>
          <td class="py-2.5 px-3 font-semibold text-white whitespace-nowrap"><a href="{a_url}" class="hover:text-emerald-300 transition">{esc(t.get("mac"))} ↗</a></td>
          <td class="py-2.5 px-3 text-emerald-300 font-bold whitespace-nowrap">{esc(t.get("tercih"))}</td>
          <td class="py-2.5 px-3 text-center text-amber-300 font-extrabold">{esc(t.get("oran"))}</td>
          <td class="py-2.5 px-3 text-center text-slate-300 font-mono">{esc(t.get("sonuc_skor"))}</td>
          <td class="py-2.5 px-3 text-right whitespace-nowrap">{badge_html(t.get("durum"))}</td>
        </tr>"""

    html_doc = f"""<!DOCTYPE html>
<html lang="tr" class="dark">
<head>
  <!-- Google tag (gtag.js) -->
  <script async src="https://www.googletagmanager.com/gtag/js?id=G-0FR348YKV5"></script>
  <script>
    window.dataLayer = window.dataLayer || [];
    function gtag(){{dataLayer.push(arguments);}}
    gtag('js', new Date());
    gtag('config', 'G-0FR348YKV5');
  </script>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Editör Masası: MatchDataPro & QuantCore | Futbol & NBA Analizleri</title>
  <meta name="description" content="MatchDataPro ve QuantCore AI editör masası tarafından ortak seçilen günün Futbol ve NBA karşılaşmaları, gerekçeli tercihler ve şeffaf sonuç arşivi." />
  <link rel="canonical" href="https://futbolanalizai.com/editor" />
  <meta name="robots" content="index, follow" />
  <link rel="icon" type="image/png" href="/assets/match-data-badge.png" />
  <meta name="google-adsense-account" content="ca-pub-4757385801340260" />
  <script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-4757385801340260" crossorigin="anonymous"></script>
  <script src="https://cdn.tailwindcss.com"></script>
  <script defer src="/shared-core.js"></script>
</head>
<body class="bg-slate-950 text-slate-100 min-h-screen flex flex-col selection:bg-emerald-500/30 selection:text-emerald-200">
  {header_html}

  <main class="max-w-7xl w-full mx-auto px-4 md:px-6 py-6 md:py-8 space-y-6 flex-1">
    <section class="rounded-2xl border border-slate-800 bg-gradient-to-br from-slate-900 via-slate-900/95 to-emerald-950/30 p-5 md:p-7 flex flex-col md:flex-row md:items-center justify-between gap-4">
      <div class="space-y-1.5">
        <div class="inline-flex items-center gap-2 px-2.5 py-1 rounded-full bg-emerald-500/15 border border-emerald-500/35 text-emerald-300 text-[11px] font-bold uppercase tracking-wider">
          ✍️ İkili Editör Masası • Günlük Bülten
        </div>
        <h1 class="text-xl md:text-3xl font-extrabold text-white tracking-tight">MatchDataPro & QuantCore Günlük Tercihler</h1>
        <p class="text-xs md:text-sm text-slate-300 max-w-3xl">
          İstatistik ve olasılık motoru <strong>QuantCore</strong> ile saha & piyasa analisti <strong>MatchDataPro</strong> tarafından ortak seçilen günün Futbol ve NBA karşılaşmaları.
        </p>
      </div>
      <div class="text-left md:text-right shrink-0 bg-slate-950/70 border border-slate-800 rounded-xl px-4 py-3">
        <div class="text-[10px] uppercase tracking-wider text-slate-400">Son Editör Güncellemesi</div>
        <div class="text-sm font-extrabold text-emerald-300 font-mono mt-0.5">{guncelleme}</div>
      </div>
    </section>

    <section class="grid grid-cols-1 lg:grid-cols-2 gap-4">
      {editor_cards}
    </section>

    <div class="rounded-xl border border-slate-800/90 bg-slate-900/70 px-4 py-2.5 text-xs text-slate-400 flex items-center gap-2">
      <span>ℹ️</span>
      <span><strong class="text-slate-300">Oran Bilgilendirmesi:</strong> Paylaşılan oranlar Türkiye bürolarının güncel bülten verilerine göre eklenmiştir; maç saatine kadar değişiklik gösterebilir.</span>
    </div>

    {kupon_sections}

    <section class="space-y-4">
      <div class="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 class="text-lg md:text-xl font-extrabold text-white">Gerekçeli Maç Tercihleri & Editör Notları</h2>
          <p class="text-xs text-slate-400">Yalnızca ortak seçilip sisteme eklenen karşılaşmalar listelenir.</p>
        </div>
        <div class="flex flex-wrap items-center gap-1.5" id="filter-bar">
          <button data-filter="all" class="flt-btn px-3 py-1.5 rounded-xl text-xs font-bold bg-emerald-500/20 border border-emerald-500/50 text-emerald-200">Tümü ({len(active_tercihler)})</button>
          <button data-filter="MatchDataPro" class="flt-btn px-3 py-1.5 rounded-xl text-xs font-bold bg-slate-900 border border-slate-700 text-slate-300 hover:border-slate-500">🎯 MatchDataPro</button>
          <button data-filter="QuantCore" class="flt-btn px-3 py-1.5 rounded-xl text-xs font-bold bg-slate-900 border border-slate-700 text-slate-300 hover:border-slate-500">🧠 QuantCore</button>
          <button data-filter="futbol" class="flt-btn px-3 py-1.5 rounded-xl text-xs font-bold bg-slate-900 border border-slate-700 text-slate-300 hover:border-slate-500">⚽ Futbol</button>
          <button data-filter="nba" class="flt-btn px-3 py-1.5 rounded-xl text-xs font-bold bg-slate-900 border border-slate-700 text-slate-300 hover:border-slate-500">🏀 NBA</button>
        </div>
      </div>

      <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4" id="picks-grid">
        {pick_cards}
      </div>
    </section>

    <section class="rounded-2xl border border-slate-800 bg-slate-900/45 p-5 md:p-6 space-y-3">
      <div>
        <div class="text-[11px] font-bold text-emerald-300 uppercase tracking-wider">Şeffaf Takip Tablosu</div>
        <h2 class="text-base md:text-xl font-extrabold text-white mt-0.5">Editör Tercihleri & Sonuç Arşivi</h2>
      </div>
      <div class="overflow-x-auto rounded-xl border border-slate-800">
        <table class="w-full text-left text-xs">
          <thead class="bg-slate-950 text-slate-400 uppercase text-[11px] border-b border-slate-800">
            <tr>
              <th class="py-2.5 px-3">Tarih</th>
              <th class="py-2.5 px-3">Editör</th>
              <th class="py-2.5 px-3">Lig</th>
              <th class="py-2.5 px-3">Karşılaşma</th>
              <th class="py-2.5 px-3">Tercih</th>
              <th class="py-2.5 px-3 text-center">Oran</th>
              <th class="py-2.5 px-3 text-center">Skor</th>
              <th class="py-2.5 px-3 text-right">Durum</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-slate-800/60 bg-slate-950/40">
            {archive_rows}
          </tbody>
        </table>
      </div>
    </section>
  </main>

  {footer_html}

  <script>
    document.querySelectorAll(".flt-btn").forEach(btn => {{
      btn.addEventListener("click", () => {{
        const f = btn.dataset.filter;
        document.querySelectorAll(".flt-btn").forEach(b => {{
          b.className = "flt-btn px-3 py-1.5 rounded-xl text-xs font-bold bg-slate-900 border border-slate-700 text-slate-300 hover:border-slate-500";
        }});
        btn.className = "flt-btn px-3 py-1.5 rounded-xl text-xs font-bold bg-emerald-500/20 border border-emerald-500/50 text-emerald-200";
        document.querySelectorAll(".pick-card").forEach(card => {{
          const show = f === "all" || card.dataset.editor === f || card.dataset.spor === f;
          card.style.display = show ? "" : "none";
        }});
      }});
    }});

    document.querySelectorAll(".copy-kupon-btn").forEach(btn => {{
      btn.addEventListener("click", async () => {{
        const txt = btn.getAttribute("data-copy") || "";
        try {{
          await navigator.clipboard.writeText(txt);
          const orig = btn.textContent;
          btn.textContent = "✅ Kopyalandı";
          setTimeout(() => {{ btn.textContent = orig; }}, 1800);
        }} catch (e) {{}}
      }});
    }});
  </script>
</body>
</html>"""
    pathlib.Path("editor.html").write_bytes(html_doc.encode("utf-8"))
    print("[OK] editor.html guncellendi.")

if __name__ == "__main__":
    if len(sys.argv) >= 4 and sys.argv[1] == "--sonuc":
        apply_manual_result(sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) >= 5 else "-")
    build_page()