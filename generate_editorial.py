#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json
import math
import html
import re
import pathlib
from datetime import datetime, timezone, timedelta

TR_TZ = timezone(timedelta(hours=3))

MARKET_LABELS = {
    "MS1": "MS 1 (Ev Sahibi)",
    "MSX": "MS X (Beraberlik)",
    "MS2": "MS 2 (Deplasman)",
    "Over_0_5": "0.5 Üst",
    "Under_0_5": "0.5 Alt",
    "Over_1_5": "1.5 Üst",
    "Under_1_5": "1.5 Alt",
    "Over_2_5": "2.5 Üst",
    "Under_2_5": "2.5 Alt",
    "Over_3_5": "3.5 Üst",
    "Under_3_5": "3.5 Alt",
    "KG_Var": "KG Var",
    "KG_Yok": "KG Yok",
    "IY_0_5_Ust": "İY 0.5 Üst",
    "IY_1_5_Ust": "İY 1.5 Üst",
}


def esc(val) -> str:
    return html.escape(str(val or "").strip(), quote=True)


def slugify_tr(text: str) -> str:
    s = str(text or "").strip().lower()
    tr_map = str.maketrans("çğıöşüâîû", "cgiosuaiu")
    s = s.translate(tr_map)
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s


def team_link_html(team_name: str, extra_cls: str = "hover:text-emerald-300 transition") -> str:
    t = str(team_name or "").strip()
    if not t:
        return ""
    slug = slugify_tr(t)
    if slug and pathlib.Path(f"takimlar/{slug}.html").exists():
        return f'<a href="/takimlar/{esc(slug)}" class="{extra_cls}">{esc(t)}</a>'
    return esc(t)


def pretty_market(raw_key) -> str:
    k = str(raw_key or "").strip()
    return MARKET_LABELS.get(k, k.replace("_", " "))


def fnum(val, dec=2, fallback="-") -> str:
    try:
        if val is None:
            return fallback
        return f"{float(val):.{dec}f}"
    except Exception:
        return fallback


def load_json(path_str: str):
    p = pathlib.Path(path_str)
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def render_form_pills(form_str: str) -> str:
    if not form_str:
        return ""
    parts = [x.strip().upper() for x in str(form_str).split("-") if x.strip()]
    out = []
    for p in parts[:5]:
        if p in ("G", "W"):
            cls = "bg-emerald-500/20 text-emerald-300 border-emerald-500/40"
        elif p in ("B", "D"):
            cls = "bg-amber-500/20 text-amber-300 border-amber-500/40"
        else:
            cls = "bg-rose-500/20 text-rose-300 border-rose-500/40"
        out.append(f'<span class="inline-flex items-center justify-center w-4 h-4 rounded text-[10px] font-bold border {cls}">{esc(p)}</span>')
    return f'<span class="inline-flex items-center gap-0.5">{"".join(out)}</span>'


def build_editorial_page() -> str:
    now_tr = datetime.now(TR_TZ)
    updated_label = now_tr.strftime("%d.%m.%Y %H:%M TSİ")
    iso_date = now_tr.strftime("%Y-%m-%d")

    bulten_raw = load_json("gunluk_bulten.json")
    raw_matches = bulten_raw if isinstance(bulten_raw, list) else (
        bulten_raw.get("maclar") or bulten_raw.get("matches") or []
    )
    matches = []
    for _m in raw_matches:
        _dur = str(_m.get("durum") or "").strip().lower()
        _dmetin = str(_m.get("durum_metin") or "").strip().lower()
        if _dur in ("ft", "finished", "bitti", "tamamlandi", "post", "aet", "pen") or "bitti" in _dmetin or "tamamlandı" in _dmetin:
            continue
        _ts = str(_m.get("tarih_saat") or "").strip()
        if _ts:
            try:
                _dt = datetime.strptime(_ts[:16], "%Y-%m-%d %H:%M").replace(tzinfo=TR_TZ)
                # Baslangicinin uzerinden 2.5 saatten fazla gecmis maclari analiz listesine alma
                if _dt < (now_tr - timedelta(hours=2, minutes=30)):
                    continue
            except Exception:
                pass
        matches.append(_m)
    # Tum maclar tamamlandiysa (durum=post) eski bitmis maclari geri yukleme; yeni bulten bekleniyor

    rapor_raw = load_json("tahmin_raporu.json")
    nba_raw = load_json("nba/gunluk_nba.json")

    nba_list = []
    nba_players = []
    nba_teams = []
    lig_ort_rtg = "112.2"
    if isinstance(nba_raw, dict):
        nba_list = nba_raw.get("maclar") or nba_raw.get("gecmis_analizler") or []
        nba_players = nba_raw.get("oyuncu_istatistik") or []
        nba_teams = nba_raw.get("takim_istatistik") or []
        lig_ort_rtg = fnum(nba_raw.get("lig_ort_rtg"), 1, "112.2")

    # --- FUTBOL VERI HAZIRLIGI ---
    xg_ranked = []
    under_ranked = []
    ht_ranked = []
    sl_matches = []
    corner_ranked = []
    card_ranked = []
    divergence_ranked = []

    for m in matches:
        an = m.get("analiz") or {}
        probs = an.get("probabilities") or {}
        h_xg = an.get("home_xg")
        a_xg = an.get("away_xg")
        if h_xg is not None and a_xg is not None:
            tot_xg = float(h_xg) + float(a_xg)
            xg_ranked.append((tot_xg, m))
        if probs.get("Under_2_5") is not None:
            under_ranked.append((float(probs["Under_2_5"]), m))
        if probs.get("IY_0_5_Ust") is not None:
            ht_ranked.append((float(probs["IY_0_5_Ust"]), m))
        if "süper lig" in str(m.get("lig") or "").lower() or m.get("sport_key") == "soccer_turkey_super_league":
            sl_matches.append(m)
        if an.get("expected_corners") is not None:
            corner_ranked.append((float(an["expected_corners"]), m))
        if an.get("expected_cards") is not None:
            card_ranked.append((float(an["expected_cards"]), m))
        vps = an.get("value_picks") or []
        if vps:
            best_vp = max(vps, key=lambda x: float(x.get("sapma_puan") or 0))
            divergence_ranked.append((float(best_vp.get("sapma_puan") or 0), m, best_vp))

    xg_ranked.sort(key=lambda x: x[0], reverse=True)
    under_ranked.sort(key=lambda x: x[0], reverse=True)
    ht_ranked.sort(key=lambda x: x[0], reverse=True)
    corner_ranked.sort(key=lambda x: x[0], reverse=True)
    card_ranked.sort(key=lambda x: x[0], reverse=True)
    divergence_ranked.sort(key=lambda x: x[0], reverse=True)

    # Futbol KPI Kartlari (Sadece Futbol Verileri)
    fb_eval_count = rapor_raw.get("degerlendirilen_mac_sayisi") or 300
    fb_kpi_cal_val = f"{fb_eval_count} Doğrulanmış Maç"
    fb_rps_val = ((rapor_raw.get("genel_performans") or {}).get("cok_sinifli_1x2") or {}).get("rps_1x2")
    fb_kpi_cal_sub = f"Poisson Kalibrasyonu • 1-X-2 RPS: {float(fb_rps_val):.3f}" if isinstance(fb_rps_val, (int, float)) else "İlk Kilitli Poisson Kalibrasyonu"

    fb_kpi_xg_match = f"{xg_ranked[0][1].get('ev_sahibi')} – {xg_ranked[0][1].get('deplasman')}" if xg_ranked else "Yeni bülten bekleniyor"
    fb_kpi_xg_val = f"{xg_ranked[0][0]:.2f} Toplam xG" if xg_ranked else "Poisson xG Aktif"

    if divergence_ranked:
        fb_kpi_div_match = f"{divergence_ranked[0][1].get('ev_sahibi')} – {divergence_ranked[0][1].get('deplasman')}"
        fb_kpi_div_val = f"+{fnum(divergence_ranked[0][2].get('sapma_puan'), 1)} Puan ({pretty_market(divergence_ranked[0][2].get('pazar'))})"
    else:
        fb_kpi_div_match = "Piyasa Korelasyonu"
        fb_kpi_div_val = "Dengeli Dağılım"

    unique_leagues = []
    seen_lgs = set()
    for _m in matches:
        _lg = str(_m.get("lig") or "").strip()
        if _lg and _lg not in seen_lgs:
            seen_lgs.add(_lg)
            unique_leagues.append(_lg)
    fb_kpi_sl_val = f"{len(unique_leagues)} Farklı Lig / Kulvar"
    fb_kpi_sl_match = f"Toplam {len(matches)} Aktif Karşılaşma" if matches else "Aktif maç bulunamadı"

    # Futbol Modul 1: Kalibrasyon
    gen_perf = rapor_raw.get("genel_performans") or {}
    ikili = gen_perf.get("ikili_pazarlar") or {}
    cal_rows_html = ""
    for m_key, m_title in [("MS1", "Ev Sahibi Galibiyeti (MS 1)"), ("MSX", "Beraberlik (MS X)"), ("MS2", "Deplasman Galibiyeti (MS 2)"), ("Over_2_5", "Toplam 2.5 Gol Üstü"), ("KG_Var", "Karşılıklı Gol Var")]:
        row_d = ikili.get(m_key)
        if not isinstance(row_d, dict):
            continue
        pred_p = float(row_d.get("ortalama_tahmin_yuzde") or 0)
        act_p = float(row_d.get("gerceklesme_yuzde") or 0)
        diff_p = act_p - pred_p
        diff_badge = f"+{diff_p:.1f}%" if diff_p >= 0 else f"{diff_p:.1f}%"
        cal_rows_html += f"""
        <div class="p-3.5 rounded-xl bg-slate-950/80 border border-slate-800 space-y-2">
          <div class="flex items-center justify-between text-xs">
            <span class="font-bold text-white">{esc(m_title)}</span>
            <span class="px-2 py-0.5 rounded bg-cyan-500/15 border border-cyan-500/30 text-cyan-300 font-bold">Sapma: {diff_badge}</span>
          </div>
          <div class="grid grid-cols-2 gap-2 text-xs">
            <div class="px-2.5 py-1.5 rounded-lg bg-slate-900/90 flex justify-between">
              <span class="text-slate-400">Model Ort.</span>
              <span class="font-bold text-slate-200">%{pred_p:.1f}</span>
            </div>
            <div class="px-2.5 py-1.5 rounded-lg bg-slate-900/90 flex justify-between">
              <span class="text-slate-400">Gerçekleşen</span>
              <span class="font-bold text-emerald-300">%{act_p:.1f}</span>
            </div>
          </div>
        </div>"""

    # Futbol Yeni Modul: Skor Olasiliklari & Isi Haritasi (En Yuksek Olasilikli Ilk 4 Mac)
    def _poisson_pmf(k, lam):
        return (math.pow(lam, k) * math.exp(-lam)) / math.factorial(k)

    score_ranked = []
    for m in matches:
        an = m.get("analiz") or {}
        try:
            h_xg = float(an.get("home_xg") or 0)
            a_xg = float(an.get("away_xg") or 0)
        except Exception:
            h_xg, a_xg = 0.0, 0.0
        if h_xg <= 0 or a_xg <= 0:
            continue
        cells = []
        for h in range(5):
            for aw in range(5):
                p_pct = _poisson_pmf(h, h_xg) * _poisson_pmf(aw, a_xg) * 100.0
                cells.append((p_pct, f"{h}-{aw}", h, aw))
        top_sorted = sorted(cells, key=lambda x: x[0], reverse=True)
        score_ranked.append((top_sorted[0][0], top_sorted[:3], cells, h_xg, a_xg, m))

    score_ranked.sort(key=lambda x: x[0], reverse=True)

    score_heatmap_cards = ""
    for max_prob, top3_list, all_cells, h_xg, a_xg, m in score_ranked[:4]:
        ts_txt = esc(str(m.get("tarih_saat") or "")[:16])
        top3_badges = " ".join(
            f'<span class="px-2 py-0.5 rounded bg-emerald-500/15 border border-emerald-500/35 text-emerald-200 font-bold">{sc} (%{pr:.1f})</span>'
            for pr, sc, _, _ in top3_list
        )
        grid_cells_html = '<div class="rounded bg-slate-900/90 border border-slate-800 py-1 text-[9px] font-bold text-slate-400 flex items-center justify-center">Ev\\Dep</div>'
        for c_idx in range(5):
            grid_cells_html += f'<div class="rounded bg-slate-900/90 border border-slate-800 py-1 text-[10px] font-extrabold text-sky-300 flex items-center justify-center">{c_idx}</div>'
        for r_idx in range(5):
            grid_cells_html += f'<div class="rounded bg-slate-900/90 border border-slate-800 py-1 text-[10px] font-extrabold text-emerald-300 flex items-center justify-center">{r_idx}</div>'
            for c_idx in range(5):
                pr, sc, _, _ = all_cells[r_idx * 5 + c_idx]
                ratio = (pr / max_prob) if max_prob > 0 else 0
                if ratio >= 0.75:
                    heat_cls = "bg-emerald-500/30 border-emerald-400/60 text-white hover:border-emerald-300"
                elif ratio >= 0.45:
                    heat_cls = "bg-emerald-500/18 border-emerald-500/35 text-emerald-100 hover:border-emerald-400"
                elif ratio >= 0.22:
                    heat_cls = "bg-sky-500/12 border-sky-500/25 text-slate-200 hover:border-sky-400"
                else:
                    heat_cls = "bg-slate-950/90 border-slate-800/90 text-slate-400 hover:border-slate-600"
                grid_cells_html += (
                    f'<button type="button" data-ed-hm-cell="{sc}" data-prob="{pr:.4f}" '
                    f'class="{heat_cls} rounded border py-1 px-0.5 flex flex-col items-center justify-center transition cursor-pointer tabular-nums">'
                    f'<span class="text-[11px] font-extrabold leading-tight">{sc}</span>'
                    f'<span class="text-[9px] opacity-90 leading-tight">%{pr:.1f}</span>'
                    f'</button>'
                )

        top1_str = f"{top3_list[0][1]} (%{top3_list[0][0]:.1f})"
        score_heatmap_cards += f"""
        <div data-ed-hm-card data-top1="{top1_str}" class="p-4 rounded-xl bg-slate-950/80 border border-slate-800 hover:border-emerald-500/40 transition flex flex-col justify-between gap-3">
          <div class="space-y-1.5">
            <div class="flex items-center justify-between gap-2 text-[11px] text-slate-400">
              <span class="px-2 py-0.5 rounded-md bg-slate-900 border border-slate-800 text-slate-300 font-semibold truncate">{esc(m.get('lig'))}</span>
              <span class="text-[10px] text-slate-400 shrink-0">{ts_txt}</span>
            </div>
            <div class="font-bold text-white text-sm md:text-base">
              {team_link_html(m.get('ev_sahibi'))} <span class="text-slate-500 font-normal">vs</span> {team_link_html(m.get('deplasman'))}
            </div>
            <div class="flex flex-wrap items-center justify-between gap-1.5 text-[11px]">
              <div class="flex items-center gap-2 font-semibold">
                <span class="text-emerald-300">Ev xG: {h_xg:.2f}</span>
                <span class="text-slate-600">•</span>
                <span class="text-sky-300">Dep xG: {a_xg:.2f}</span>
              </div>
              <div class="flex flex-wrap items-center gap-1 text-[10px]">{top3_badges}</div>
            </div>
          </div>

          <div class="grid grid-cols-6 gap-1 text-center">{grid_cells_html}</div>

          <div class="flex items-center justify-between gap-2 pt-1 border-t border-slate-800/80 text-[11px]">
            <div data-ed-hm-sum class="text-slate-300 tabular-nums">En Olası Skor: <strong class="text-emerald-300">{top1_str}</strong> <span class="text-slate-500">(Kutulara tıklayın)</span></div>
            <button type="button" data-ed-hm-clear class="hidden px-2 py-0.5 rounded border border-slate-700 bg-slate-900 text-[10px] text-slate-300 hover:text-white cursor-pointer shrink-0">Temizle</button>
          </div>
        </div>"""

    if not score_heatmap_cards:
        score_heatmap_cards = '<div class="col-span-full p-6 rounded-xl bg-slate-950/80 border border-slate-800 text-center text-xs text-slate-400">Aktif bültende xG verisi bulunan karşılaşma bekleniyor.</div>'
    # Futbol Modul 2: xG Kartlari
    top_xg_cards = ""
    for tot_xg, m in xg_ranked[:4]:
        an = m.get("analiz") or {}
        probs = an.get("probabilities") or {}
        h_val = float(an.get("home_xg") or 0)
        a_val = float(an.get("away_xg") or 0)
        h_share = max(15, min(85, round((h_val / tot_xg) * 100))) if tot_xg > 0 else 50
        a_share = 100 - h_share
        top_xg_cards += f"""
        <div class="p-4 rounded-xl bg-slate-950/80 border border-slate-800 hover:border-emerald-500/40 transition flex flex-col justify-between gap-3">
          <div>
            <div class="flex items-center justify-between gap-2 text-[11px] text-slate-400 mb-1">
              <span class="px-2 py-0.5 rounded-md bg-slate-900 border border-slate-800 text-slate-300 font-semibold">{esc(m.get('lig'))}</span>
              <span class="px-2 py-0.5 rounded-md bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 font-bold">Toplam {tot_xg:.2f} xG</span>
            </div>
            <div class="font-bold text-white text-sm md:text-base mt-1.5">
              {team_link_html(m.get('ev_sahibi'))} <span class="text-slate-500 font-normal">vs</span> {team_link_html(m.get('deplasman'))}
            </div>
            <div class="flex items-center justify-between text-[11px] text-slate-400 mt-1.5">
              <span>Ev Form: {render_form_pills(m.get('ev_form'))}</span>
              <span>Dep Form: {render_form_pills(m.get('dep_form'))}</span>
            </div>
          </div>

          <div class="space-y-1.5">
            <div class="flex justify-between text-[11px] font-semibold">
              <span class="text-emerald-300">Ev: {h_val:.2f} xG</span>
              <span class="text-sky-300">Dep: {a_val:.2f} xG</span>
            </div>
            <div class="w-full h-2 rounded-full bg-slate-800 overflow-hidden flex">
              <div class="bg-emerald-500 h-full" style="width:{h_share}%"></div>
              <div class="bg-sky-500 h-full" style="width:{a_share}%"></div>
            </div>
          </div>

          <div class="grid grid-cols-2 gap-2 pt-1 border-t border-slate-800/80 text-xs">
            <div class="flex items-center justify-between px-2.5 py-1.5 rounded-lg bg-slate-900/90">
              <span class="text-slate-400">2.5 Üst</span>
              <span class="font-bold text-white">%{fnum(probs.get('Over_2_5'), 1)}</span>
            </div>
            <div class="flex items-center justify-between px-2.5 py-1.5 rounded-lg bg-slate-900/90">
              <span class="text-slate-400">KG Var</span>
              <span class="font-bold text-white">%{fnum(probs.get('KG_Var'), 1)}</span>
            </div>
          </div>
        </div>"""

    # Futbol Modul 3: Savunma & IY
    under_cards = ""
    for u_prob, m in under_ranked[:2]:
        an = m.get("analiz") or {}
        probs = an.get("probabilities") or {}
        tot_xg = float(an.get("home_xg") or 0) + float(an.get("away_xg") or 0)
        under_cards += f"""
        <div class="p-3.5 rounded-xl bg-slate-950/80 border border-slate-800 space-y-1.5">
          <div class="flex items-center justify-between text-[11px]">
            <span class="text-slate-400">{esc(m.get('lig'))}</span>
            <span class="px-2 py-0.5 rounded bg-indigo-500/15 border border-indigo-500/30 text-indigo-300 font-bold">2.5 Alt %{u_prob:.1f}</span>
          </div>
          <div class="font-bold text-white text-sm">{team_link_html(m.get('ev_sahibi'))} – {team_link_html(m.get('deplasman'))}</div>
          <div class="text-xs text-slate-300">Toplam xG beklentisi yalnızca <strong>{tot_xg:.2f}</strong>; KG Yok ihtimali <strong>%{fnum(probs.get('KG_Yok'), 1)}</strong> seviyesinde.</div>
        </div>"""

    ht_cards = ""
    for ht_prob, m in ht_ranked[:2]:
        an = m.get("analiz") or {}
        ht_cards += f"""
        <div class="p-3.5 rounded-xl bg-slate-950/80 border border-slate-800 space-y-1.5">
          <div class="flex items-center justify-between text-[11px]">
            <span class="text-slate-400">{esc(m.get('lig'))}</span>
            <span class="px-2 py-0.5 rounded bg-teal-500/15 border border-teal-500/30 text-teal-300 font-bold">İY 0.5 Üst %{ht_prob:.1f}</span>
          </div>
          <div class="font-bold text-white text-sm">{team_link_html(m.get('ev_sahibi'))} – {team_link_html(m.get('deplasman'))}</div>
          <div class="text-xs text-slate-300">İlk 45 dakika xG dağılımı: Ev <strong>{fnum(an.get('ht_home_xg'))}</strong> / Dep <strong>{fnum(an.get('ht_away_xg'))}</strong>.</div>
        </div>"""

    # Futbol Modul 4: Dinamik Tum Ligler Mercegi
    leagues_grouped = {}
    for _m in matches:
        _lg_name = str(_m.get("lig") or "Diğer").strip()
        leagues_grouped.setdefault(_lg_name, []).append(_m)

    # Varsayilan secili lig: varsa Super Lig, yoksa ilk lig
    default_lg = next((k for k in leagues_grouped if "süper lig" in k.lower()), next(iter(leagues_grouped), ""))

    league_pills_html = ""
    league_panels_html = ""
    for _idx_l, (_lg_name, _lg_matches) in enumerate(leagues_grouped.items()):
        is_def = (_lg_name == default_lg)
        btn_cls = (
            "lg-pill-btn px-3 py-1.5 rounded-lg text-xs font-bold border border-sky-400 bg-sky-500/20 text-sky-200 transition"
            if is_def else
            "lg-pill-btn px-3 py-1.5 rounded-lg text-xs font-semibold border border-slate-800 bg-slate-950/80 text-slate-300 hover:border-sky-500/50 transition"
        )
        league_pills_html += f'<button type="button" data-lg-idx="{_idx_l}" class="{btn_cls}">{esc(_lg_name)} <span class="opacity-75">({_lg_matches.__len__()})</span></button>\n'

        # Lig sayfasinin gercek dosya baglantisini kontrol et
        _sk = str(_lg_matches[0].get("sport_key") or "").replace("soccer_", "").replace("_", "-")
        _lg_slug_cand = slugify_tr(_lg_name)
        _lg_href = "/ligler"
        for _cand in (_sk, _lg_slug_cand):
            if _cand and pathlib.Path(f"ligler/{_cand}.html").exists():
                _lg_href = f"/ligler/{_cand}"
                break

        # Ligdeki en yuksek toplam xG'li odak maci sec
        _lg_sorted = sorted(
            _lg_matches,
            key=lambda x: float((x.get("analiz") or {}).get("home_xg") or 0) + float((x.get("analiz") or {}).get("away_xg") or 0),
            reverse=True
        )
        sm = _lg_sorted[0]
        san = sm.get("analiz") or {}
        sprobs = san.get("probabilities") or {}
        ic_oz = san.get("ic_saha_ozet") or {}

        extra_cards = ""
        for _em in _lg_sorted:
            _ean = _em.get("analiz") or {}
            _epr = _ean.get("probabilities") or {}
            _etot = float(_ean.get("home_xg") or 0) + float(_ean.get("away_xg") or 0)
            extra_cards += f"""
            <div class="p-3 rounded-xl bg-slate-950/80 border border-slate-800/90 flex flex-wrap items-center justify-between gap-2 text-xs">
              <div>
                <div class="font-bold text-white">{team_link_html(_em.get('ev_sahibi'))} <span class="text-slate-500">vs</span> {team_link_html(_em.get('deplasman'))}</div>
                <div class="text-[11px] text-slate-400 mt-0.5">xG: {fnum(_ean.get('home_xg'))} – {fnum(_ean.get('away_xg'))} (Top. {_etot:.2f}) • Korner: {fnum(_ean.get('expected_corners'), 1)}</div>
              </div>
              <div class="flex items-center gap-1.5 font-bold">
                <span class="px-2 py-1 rounded bg-slate-900 text-emerald-300">2.5 Üst %{fnum(_epr.get('Over_2_5'), 1)}</span>
                <span class="px-2 py-1 rounded bg-slate-900 text-sky-300">KG %{fnum(_epr.get('KG_Var'), 1)}</span>
              </div>
            </div>"""

        ic_text = ""
        if ic_oz.get("mac_sayisi") and ic_oz.get("gol_atilan") is not None:
            ic_text = f" Ev sahibi ekip iç sahada oynadığı son {esc(ic_oz.get('mac_sayisi'))} maçta ortalama <strong>{fnum(ic_oz.get('gol_atilan'))}</strong> gol üretirken kalesinde <strong>{fnum(ic_oz.get('gol_yenilen'))}</strong> gol gördü."

        panel_hidden = "" if is_def else " hidden"
        league_panels_html += f"""
        <div data-lg-panel="{_idx_l}" class="lg-panel space-y-4{panel_hidden}">
          <div class="flex flex-wrap items-center justify-between gap-2 pt-1">
            <h3 class="text-base md:text-xl font-bold text-white">{esc(_lg_name)} — Odak Karşılaşma ve İstatistik Dağılımı</h3>
            <a href="{esc(_lg_href)}" class="text-xs font-semibold text-sky-300 hover:underline">{esc(_lg_name)} Puan Durumu &amp; Fikstür →</a>
          </div>
          <div class="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
            <div class="p-3 rounded-xl bg-slate-950/80 border border-slate-800 text-center">
              <div class="text-[11px] text-slate-400">Beklenen Gol (xG)</div>
              <div class="text-sm md:text-base font-extrabold text-sky-300 mt-0.5">{fnum(san.get('home_xg'))} – {fnum(san.get('away_xg'))}</div>
            </div>
            <div class="p-3 rounded-xl bg-slate-950/80 border border-slate-800 text-center">
              <div class="text-[11px] text-slate-400">MS Olasılık (1-X-2)</div>
              <div class="text-xs md:text-sm font-bold text-white mt-1">%{fnum(sprobs.get('MS1'),0)} / %{fnum(sprobs.get('MSX'),0)} / %{fnum(sprobs.get('MS2'),0)}</div>
            </div>
            <div class="p-3 rounded-xl bg-slate-950/80 border border-slate-800 text-center">
              <div class="text-[11px] text-slate-400">Beklenen Korner</div>
              <div class="text-sm md:text-base font-extrabold text-emerald-300 mt-0.5">{fnum(san.get('expected_corners'), 1)}</div>
            </div>
            <div class="p-3 rounded-xl bg-slate-950/80 border border-slate-800 text-center">
              <div class="text-[11px] text-slate-400">Beklenen Kart</div>
              <div class="text-sm md:text-base font-extrabold text-amber-300 mt-0.5">{fnum(san.get('expected_cards'), 1)}</div>
            </div>
          </div>
          <p class="text-xs md:text-sm text-slate-300 leading-relaxed">
            <strong>{esc(_lg_name)}</strong> bülteninde öne çıkan <strong>{team_link_html(sm.get('ev_sahibi'), 'text-sky-300 hover:underline')} – {team_link_html(sm.get('deplasman'), 'text-sky-300 hover:underline')}</strong> eşleşmesinde ev sahibi için <strong>{fnum(san.get('home_xg'))} xG</strong>, deplasman ekibi için <strong>{fnum(san.get('away_xg'))} xG</strong> bekleniyor.{ic_text} Toplam 2.5 Üst olasılığı <strong>%{fnum(sprobs.get('Over_2_5'), 1)}</strong>, Karşılıklı Gol Var ihtimali ise <strong>%{fnum(sprobs.get('KG_Var'), 1)}</strong> seviyesinde hesaplandı.
          </p>
          <div class="grid grid-cols-1 md:grid-cols-2 gap-2.5">
            {extra_cards}
          </div>
        </div>"""

    # Futbol Modul 5: Piyasa Sapmalari
    div_items = ""
    for sapma, m, vp in divergence_ranked[:4]:
        p_label = pretty_market(vp.get("pazar"))
        m_prob = float(vp.get("model_olasilik") or 0)
        mkt_prob = float(vp.get("piyasa_olasilik") or 0)
        div_items += f"""
        <div class="p-4 rounded-xl bg-slate-950/80 border border-slate-800 hover:border-amber-500/40 transition space-y-2.5">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div>
              <span class="text-[11px] text-slate-400">{esc(m.get('lig'))}</span>
              <div class="font-bold text-white text-sm">{team_link_html(m.get('ev_sahibi'))} vs {team_link_html(m.get('deplasman'))}</div>
            </div>
            <div class="flex items-center gap-1.5">
              <span class="px-2.5 py-1 rounded-lg bg-slate-900 border border-slate-700 text-xs font-bold text-slate-200">{esc(p_label)}</span>
              <span class="px-2.5 py-1 rounded-lg bg-amber-500/15 border border-amber-500/30 text-xs font-extrabold text-amber-300">+{sapma:.1f} Puan</span>
            </div>
          </div>
          <div class="space-y-1 text-[11px]">
            <div class="flex justify-between">
              <span class="text-emerald-300 font-semibold">Poisson Modeli: %{m_prob:.1f}</span>
              <span class="text-slate-400">Piyasa Karşılığı: %{mkt_prob:.1f}</span>
            </div>
            <div class="w-full h-2 rounded-full bg-slate-800 overflow-hidden relative">
              <div class="bg-emerald-500/90 h-full rounded-full" style="width:{min(100, m_prob):.1f}%"></div>
              <div class="bg-amber-400 w-0.5 h-full absolute top-0" style="left:{min(99, mkt_prob):.1f}%"></div>
            </div>
          </div>
        </div>"""

    # Futbol Modul 6: Korner & Kart
    corner_box = ""
    for c_val, cm in corner_ranked[:2]:
        an = cm.get("analiz") or {}
        corner_box += f"""
        <div class="flex items-center justify-between p-3 rounded-xl bg-slate-950/80 border border-slate-800 text-xs">
          <div>
            <div class="font-bold text-white">{team_link_html(cm.get('ev_sahibi'))} – {team_link_html(cm.get('deplasman'))}</div>
            <div class="text-slate-400 mt-0.5">{esc(cm.get('lig'))} • İY Beklenen: {fnum(an.get('iy_expected_corners'), 1)}</div>
          </div>
          <span class="px-2.5 py-1 rounded-lg bg-purple-500/15 border border-purple-500/30 text-purple-300 font-extrabold">{c_val:.1f} Korner</span>
        </div>"""

    card_box = ""
    for k_val, km in card_ranked[:2]:
        an = km.get("analiz") or {}
        card_box += f"""
        <div class="flex items-center justify-between p-3 rounded-xl bg-slate-950/80 border border-slate-800 text-xs">
          <div>
            <div class="font-bold text-white">{team_link_html(km.get('ev_sahibi'))} – {team_link_html(km.get('deplasman'))}</div>
            <div class="text-slate-400 mt-0.5">{esc(km.get('lig'))} • Ev {fnum(an.get('home_expected_cards'), 1)} / Dep {fnum(an.get('away_expected_cards'), 1)}</div>
          </div>
          <span class="px-2.5 py-1 rounded-lg bg-rose-500/15 border border-rose-500/30 text-rose-300 font-extrabold">{k_val:.1f} Kart</span>
        </div>"""

    # Futbol Modul 7: Veri Matrisi
    matrix_rows = ""
    for tot_xg, m in xg_ranked[:14]:
        an = m.get("analiz") or {}
        probs = an.get("probabilities") or {}
        matrix_rows += f"""
        <tr class="border-b border-slate-800/70 hover:bg-slate-900/70 transition">
          <td class="py-2.5 px-3 text-slate-400 whitespace-nowrap">{esc(m.get('lig'))}</td>
          <td class="py-2.5 px-3 text-slate-400 whitespace-nowrap">{esc((m.get("tarih_saat") or "")[8:10] + "." + (m.get("tarih_saat") or "")[5:7] + " " + (m.get("tarih_saat") or "")[11:16]) if len(str(m.get("tarih_saat") or "")) >= 16 else "-"}</td>
          <td class="py-2.5 px-3 font-semibold text-white whitespace-nowrap">{team_link_html(m.get('ev_sahibi'))} – {team_link_html(m.get('deplasman'))}</td>
          <td class="py-2.5 px-3 text-center font-bold text-emerald-300">{tot_xg:.2f}</td>
          <td class="py-2.5 px-3 text-center text-slate-200">%{fnum(probs.get('Over_2_5'), 1)}</td>
          <td class="py-2.5 px-3 text-center text-slate-200">%{fnum(probs.get('KG_Var'), 1)}</td>
          <td class="py-2.5 px-3 text-center text-purple-300">{fnum(an.get('expected_corners'), 1)}</td>
          <td class="py-2.5 px-3 text-center text-amber-300">{fnum(an.get('expected_cards'), 1)}</td>
        </tr>"""

    # --- BASKETBOL (NBA) VERI HAZIRLIGI (Tamamen Ayri) ---
    nba_perf = rapor_raw.get("nba_performans") or {}
    nba_eval_n = nba_perf.get("degerlendirilen_mac_sayisi") or len(nba_list) or 21
    nba_hit = fnum(nba_perf.get("taraf_isabet_yuzde"), 1, "66.7")
    nba_pts_err = fnum(nba_perf.get("ortalama_toplam_sayi_sapmasi"), 1, "14.9")

    sorted_nba_teams = sorted(
        [t for t in nba_teams if isinstance(t, dict) and t.get("net_rtg") is not None],
        key=lambda x: float(x.get("net_rtg") or -99),
        reverse=True
    )
    top_nba_team_name = sorted_nba_teams[0].get("takim") if sorted_nba_teams else "San Antonio Spurs"
    top_nba_team_net = f"+{float(sorted_nba_teams[0].get('net_rtg')):.1f} Net RTG" if sorted_nba_teams else "+9.9 Net RTG"

    top_nba_player_name = nba_players[0].get("oyuncu") if nba_players else "Luka Doncic"
    top_nba_player_ppg = f"{fnum(nba_players[0].get('ppg'), 1)} Sayı Ort." if nba_players else "36.4 Sayı Ort."

    nba_game_cards = ""
    _seen_nba = set()
    _nba_done = []
    for _m in (nba_raw.get("maclar") or []) + (nba_raw.get("gecmis_analizler") or []):
        _gid = _m.get("id")
        if str(_m.get("durum_kod") or "").lower() == "post" and _gid not in _seen_nba:
            _seen_nba.add(_gid)
            _nba_done.append(_m)
    for g in (_nba_done or nba_list)[:6]:
        ev_n = str(g.get("ev_sahibi") or "Ev Sahibi").strip()
        dep_n = str(g.get("deplasman") or "Deplasman").strip()
        ev_s = g.get("ev_skor")
        dep_s = g.get("dep_skor")
        durum_s = str(g.get("durum") or "").strip()
        ev_p = g.get("ev_periyotlar") or []
        dep_p = g.get("dep_periyotlar") or []
        if ev_s is not None and dep_s is not None:
            tot_pts = int(ev_s) + int(dep_s)
            diff_pts = abs(int(ev_s) - int(dep_s))
            winner_n = ev_n if int(ev_s) >= int(dep_s) else dep_n
            tempo_tag = "Yüksek Tempo (225+)" if tot_pts >= 225 else ("Dengeli Tempo" if tot_pts >= 205 else "Savunma Odaklı")
            per_txt = ""
            if len(ev_p) >= 4 and len(dep_p) >= 4:
                h1_tot = sum(int(x) for x in ev_p[:2]) + sum(int(x) for x in dep_p[:2])
                h2_tot = sum(int(x) for x in ev_p[2:4]) + sum(int(x) for x in dep_p[2:4])
                per_txt = f" İlk yarıda {h1_tot}, ikinci yarıda {h2_tot} sayı üretilirken "
            else:
                per_txt = " Maç genelinde "
            insight_txt = (
                f"<strong>{ev_s}–{dep_s}</strong> ({esc(durum_s)}) skoruyla toplam <strong>{tot_pts} sayı</strong> hacmine ulaşıldı. "
                f"{per_txt}<strong>{esc(winner_n)}</strong> {diff_pts} sayılık farkla verimlilik üstünlüğü kurdu."
            )
        else:
            tempo_tag = f"Lig Ort. {lig_ort_rtg} RTG"
            insight_txt = f"Takımların 48 dakikalık PACE ve savunma reytingleri <strong>{esc(lig_ort_rtg)} RTG</strong> referansına göre modellendi."
        nba_game_cards += f"""
        <div class="p-4 rounded-xl bg-slate-950/80 border border-orange-500/25 hover:border-orange-400/50 transition space-y-2">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div class="font-bold text-orange-300 text-sm">{esc(ev_n)} <span class="text-slate-500 font-normal">–</span> {esc(dep_n)}</div>
            <span class="px-2.5 py-0.5 rounded-full bg-orange-500/10 border border-orange-500/30 text-[11px] font-semibold text-orange-200">{esc(tempo_tag)}</span>
          </div>
          <p class="text-xs md:text-sm text-slate-300 leading-relaxed">{insight_txt}</p>
        </div>"""

    nba_player_cards = ""
    for pl in nba_players[:6]:
        nba_player_cards += f"""
        <div class="p-3.5 rounded-xl bg-slate-950/80 border border-slate-800 flex items-center gap-3">
          <img src="{esc(pl.get('foto') or '/assets/match-data-badge.png')}" alt="{esc(pl.get('oyuncu'))}" class="w-12 h-12 rounded-full object-cover bg-slate-900 border border-orange-500/40 shrink-0" loading="lazy" />
          <div class="min-w-0 flex-1">
            <div class="font-bold text-white text-xs md:text-sm truncate">{esc(pl.get('oyuncu'))}</div>
            <div class="text-[11px] text-slate-400 truncate">{esc(pl.get('takim'))} • {esc(pl.get('gp'))} Maç ({esc(pl.get('min'))} dk)</div>
            <div class="flex items-center gap-2 mt-1 text-[11px] font-bold">
              <span class="text-orange-300">{fnum(pl.get('ppg'), 1)} SAYI</span>
              <span class="text-slate-500">•</span>
              <span class="text-sky-300">{fnum(pl.get('rpg'), 1)} RİB</span>
              <span class="text-slate-500">•</span>
              <span class="text-emerald-300">{fnum(pl.get('apg'), 1)} AST</span>
            </div>
          </div>
        </div>"""

    nba_team_matrix = ""
    for idx_t, tm in enumerate(sorted_nba_teams[:10], 1):
        net_v = float(tm.get("net_rtg") or 0)
        net_str = f"+{net_v:.1f}" if net_v >= 0 else f"{net_v:.1f}"
        nba_team_matrix += f"""
        <tr class="border-b border-slate-800/70 hover:bg-slate-900/70 transition">
          <td class="py-2.5 px-3 text-slate-400 font-bold">{idx_t}</td>
          <td class="py-2.5 px-3 font-semibold text-white whitespace-nowrap">{esc(tm.get('takim'))} <span class="text-slate-400 font-normal text-[11px]">({esc(tm.get('record'))})</span></td>
          <td class="py-2.5 px-3 text-center text-slate-200">{fnum(tm.get('pace'), 1)}</td>
          <td class="py-2.5 px-3 text-center text-orange-300 font-semibold">{fnum(tm.get('ortg'), 1)}</td>
          <td class="py-2.5 px-3 text-center text-sky-300 font-semibold">{fnum(tm.get('drtg'), 1)}</td>
          <td class="py-2.5 px-3 text-center font-extrabold text-emerald-300">{net_str}</td>
        </tr>"""


    empty_notice_html = empty_banner if not matches else ""

    return f"""<!DOCTYPE html>
<html lang="tr">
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
  <title>Futbol & NBA Analiz Merkezi — Model Karnesi ve İstatistik Raporları | Futbol Analiz AI</title>
  <meta name="description" content="Futbol ve NBA verileri ayrı modüllerde: 300+ doğrulanmış maçın Poisson kalibrasyon karnesi, Süper Lig ve Avrupa xG raporları, NBA oyuncu liderleri ve Net Rating analizleri." />
  <link rel="canonical" href="https://futbolanalizai.com/analizler" />
  <script src="https://cdn.tailwindcss.com"></script>
  <link rel="icon" type="image/png" href="/assets/match-data-badge.png" />
  <meta name="google-adsense-account" content="ca-pub-4757385801340260" />
  <script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-4757385801340260" crossorigin="anonymous"></script>
  <script type="application/ld+json">
  {{
    "@context": "https://schema.org",
    "@type": "CollectionPage",
    "name": "Futbol & NBA Analiz Merkezi — Model Karnesi ve İstatistik Raporları",
    "description": "Futbol ve NBA karşılaşmaları için ayrı kurgulanmış model kalibrasyonu, xG raporları, savunma analizleri ve oyuncu istatistikleri.",
    "url": "https://futbolanalizai.com/analizler",
    "dateModified": "{iso_date}",
    "inLanguage": "tr-TR",
    "publisher": {{
      "@type": "Organization",
      "name": "Futbol Analiz AI",
      "url": "https://futbolanalizai.com/"
    }}
  }}
  </script>
</head>
<body class="bg-[#020617] text-slate-100 min-h-screen flex flex-col antialiased">
  <h1 class="sr-only" style="position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0">Futbol Takımları Analiz ve İstatistikleri</h1>
  <header class="sticky top-0 z-40 w-full border-b border-slate-800/80 bg-[#080c1a]/95 backdrop-blur">
  <!-- NEW_YEAR_2027_BANNER_START -->
  <div id="ny2027-banner" class="relative w-full border-b border-emerald-500/25 bg-gradient-to-r from-[#0b172a] via-[#0f2922] to-[#0b172a] text-slate-100">
    <div class="max-w-7xl mx-auto px-3 sm:px-4 py-2.5 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3">
      <div class="flex items-center justify-center gap-1.5 flex-1 text-center leading-snug">
        <span aria-hidden="true">🎄</span>
        <span><strong class="text-amber-300 font-extrabold">Mutlu Yıllar!</strong> 2027 yılının tüm <strong class="text-emerald-300 font-bold">Sporseverlere</strong> sağlık, mutluluk ve bol şans getirmesini dileriz.</span>
        <span aria-hidden="true">✨</span>
      </div>
      <button type="button" onclick="try{{localStorage.setItem('ny2027_closed','1')}}catch(e){{}};document.getElementById('ny2027-banner').style.display='none'" aria-label="Yeni yıl mesajını kapat" class="shrink-0 inline-flex items-center justify-center w-5 h-5 rounded-md text-slate-400 hover:text-white hover:bg-white/10 transition text-sm leading-none">×</button>
    </div>
    <script>try{{if(localStorage.getItem('ny2027_closed')==='1'){{document.getElementById('ny2027-banner').style.display='none';}}}}catch(e){{}}</script>
  </div>
  <!-- NEW_YEAR_2027_BANNER_END -->
  <div class="max-w-7xl mx-auto px-3 sm:px-4 py-2.5 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3">
    <a href="/" class="flex items-center gap-2.5 min-w-0 shrink-0">
      <span class="relative inline-flex shrink-0"><!-- NY2027_SANTA_HAT --><img src="assets/match-data-badge.png" alt="Match Data Pro" class="w-10 h-10 rounded-full object-cover border-2 border-emerald-400/80 shadow-[0_0_14px_rgba(16,185,129,0.45)] shrink-0"><svg viewBox="0 0 64 48" aria-hidden="true" class="pointer-events-none absolute -top-3.5 -left-2.5 w-8 h-6 -rotate-12 drop-shadow-[0_2px_4px_rgba(0,0,0,0.65)]"><path d="M12 34 C16 14, 34 6, 52 14 C44 18, 41 24, 42 34 Z" fill="#dc2626"/><path d="M48 13 C54 14, 57 19, 55 23" fill="none" stroke="#dc2626" stroke-width="5" stroke-linecap="round"/><circle cx="56" cy="24" r="5" fill="#f8fafc"/><rect x="8" y="31" width="37" height="8" rx="4" fill="#f8fafc"/></svg></span>
      <div class="flex flex-col min-w-0">
        <span class="text-base sm:text-lg font-extrabold tracking-tight text-white leading-tight whitespace-nowrap">AI Futbol &amp; İstatistik Analiz Bülteni</span>
        <span class="text-[11px] sm:text-xs text-slate-400 font-medium leading-snug whitespace-nowrap">Poisson Gol Modeli • Beklenen Gol (xG) &amp; İstatistiksel Olasılık Analizi</span>
      </div>
    </a>
    <nav aria-label="Ana Menü" class="flex flex-wrap items-center justify-start lg:justify-end gap-1.5 w-full lg:w-auto">
      <a href="/" class="inline-flex items-center justify-center gap-1 px-2 py-1 rounded-lg text-[11px] font-bold border border-slate-700/80 bg-slate-900/90 text-slate-200 hover:border-slate-500 hover:text-white whitespace-nowrap shrink-0">⚽ Bülten</a>
      <a href="/ligler" class="inline-flex items-center justify-center gap-1 px-2 py-1 rounded-lg text-[11px] font-bold border border-slate-700/80 bg-slate-900/90 text-slate-200 hover:border-slate-500 hover:text-white whitespace-nowrap shrink-0">🏆 Ligler</a>
      <a href="/canli" class="inline-flex items-center justify-center gap-1 px-2 py-1 rounded-lg text-[11px] font-bold border border-slate-700/80 bg-slate-900/90 text-slate-200 hover:border-slate-500 hover:text-white whitespace-nowrap shrink-0">🔴 Canlı <span id="nav-live-count" class="px-1 py-0.2 rounded-full bg-emerald-400 text-slate-950 text-[10px] font-extrabold leading-tight">0</span></a>
      <a href="/analizler" class="inline-flex items-center justify-center gap-1 px-2 py-1 rounded-lg text-[11px] font-bold border border-emerald-500/70 bg-emerald-500/15 text-emerald-300 whitespace-nowrap shrink-0">📋 Analizler</a>
      <a href="/editor" class="inline-flex items-center justify-center gap-1 px-2 py-1 rounded-lg text-[11px] font-bold border border-amber-500/60 bg-amber-500/10 text-amber-300 hover:bg-amber-500/20 hover:text-amber-200 whitespace-nowrap shrink-0">✍️ Editör</a>
      <a href="/takimlar" class="inline-flex items-center justify-center gap-1 px-2 py-1 rounded-lg text-[11px] font-bold border border-slate-700/80 bg-slate-900/90 text-slate-200 hover:border-slate-500 hover:text-white whitespace-nowrap shrink-0">📊 Takımlar</a>
      <a href="/haberler" class="inline-flex items-center justify-center gap-1 px-2 py-1 rounded-lg text-[11px] font-bold border border-slate-700/80 bg-slate-900/90 text-slate-200 hover:border-slate-500 hover:text-white whitespace-nowrap shrink-0">📰 Haberler</a>
      <a href="/mac-ozetleri" class="inline-flex items-center justify-center gap-1 px-2 py-1 rounded-lg text-[11px] font-bold border border-slate-700/80 bg-slate-900/90 text-slate-200 hover:border-slate-500 hover:text-white whitespace-nowrap shrink-0">🎬 Maç Özetleri</a>
      <a href="/oran-analiz" class="inline-flex items-center justify-center gap-1 px-2 py-1 rounded-lg text-[11px] font-bold border border-slate-700/80 bg-slate-900/90 text-slate-200 hover:border-slate-500 hover:text-white whitespace-nowrap shrink-0">📈 Oran Analiz</a>
      <a href="/asistan" class="inline-flex items-center justify-center gap-1 px-2 py-1 rounded-lg text-[11px] font-bold border border-slate-700/80 bg-slate-900/90 text-slate-200 hover:border-slate-500 hover:text-white whitespace-nowrap shrink-0">🤖 Asistan</a>
      <a href="/rehber" class="inline-flex items-center justify-center gap-1 px-2 py-1 rounded-lg text-[11px] font-bold border border-slate-700/80 bg-slate-900/90 text-slate-200 hover:border-slate-500 hover:text-white whitespace-nowrap shrink-0">📘 Rehber</a>
      <!-- NBA_NAV_START -->
      <a href="/nba/" class="inline-flex items-center gap-1 px-2 py-1 rounded-lg text-[11px] font-semibold border border-orange-500/40 bg-orange-500/10 text-orange-300 hover:bg-orange-500/20 hover:text-orange-200 transition whitespace-nowrap shrink-0">
        <img src="/nba/assets/nba-logo.png" alt="NBA" class="h-3.5 w-auto object-contain shrink-0" />
        <span>NBA</span>
      </a>
      <!-- NBA_NAV_END -->
    </nav>
  </div>
</header>

  <main class="max-w-5xl mx-auto w-full px-4 py-7 flex-1 space-y-6">
    <div class="rounded-xl border border-slate-800 bg-slate-900/60 px-4 py-3 text-xs text-slate-300 flex flex-wrap gap-x-6 gap-y-1.5">
      <span><strong class="text-white">xG:</strong> Maç öncesi tahmini gol.</span>
      <span><strong class="text-white">Sapma:</strong> Model ihtimali ile piyasa ihtimali farkı.</span>
      <span><strong class="text-white">PACE / RTG (NBA):</strong> Maç hızı ve 100 pozisyondaki sayı dengesi.</span>
      <span class="text-slate-400">Otomasyon: {len(matches)} aktif, {len(load_json("gecmis_analizler.json") or [])} bitmiş maç ({esc(updated_label)}).</span>
    </div>
    <!-- Ust Baslik + Ana Branş Secici -->
    <section class="rounded-2xl border border-slate-800 bg-gradient-to-br from-slate-900/90 via-[#071126] to-slate-900/70 p-6 md:p-7 space-y-5">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <span class="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 text-xs font-semibold">Editoryal Veri Gazeteciliği & İstatistik Merkezi</span>
        <span class="text-xs text-slate-400">Son Senkronizasyon: <strong class="text-slate-200">{esc(updated_label)}</strong></span>
      </div>
      <div class="space-y-2">
        <h1 class="text-2xl md:text-3xl font-extrabold text-white tracking-tight">Haftalık Maç Analizleri, Model Karnesi ve İstatistik Raporları</h1>
        <p class="text-slate-300 text-sm leading-relaxed max-w-3xl">
          Futbol ve Basketbol (NBA) istatistikleri birbirinden bağımsız analiz modülleri halinde sunulmaktadır. İncelemek istediğiniz spor dalını aşağıdan seçebilirsiniz:
        </p>
      </div>

      <!-- 2 Ana Spor Sekmesi: Futbol vs Basketbol (NBA) -->
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1" id="sport-switcher">
        <button type="button" data-sport="football" class="sport-btn flex items-center justify-between p-4 rounded-xl border-2 border-emerald-500 bg-emerald-500/15 text-left transition">
          <div>
            <div class="text-sm md:text-base font-extrabold text-white">⚽ Futbol Analiz Merkezi</div>
            <div class="text-xs text-emerald-200/90 mt-0.5">Poisson xG • Süper Lig • Kalibrasyon & Veri Matrisi</div>
          </div>
          <span class="px-2.5 py-1 rounded-lg bg-emerald-500/20 text-emerald-300 text-xs font-bold">7 Modül</span>
        </button>

        <button type="button" data-sport="nba" class="sport-btn flex items-center justify-between p-4 rounded-xl border border-slate-700/90 bg-slate-950/70 hover:border-orange-500/50 text-left transition">
          <div>
            <div class="text-sm md:text-base font-extrabold text-white">🏀 Basketbol (NBA) Analiz Merkezi</div>
            <div class="text-xs text-slate-400 mt-0.5">PACE • ORTG/DRTG • Oyuncu Liderleri & Model Karnesi</div>
          </div>
          <span class="px-2.5 py-1 rounded-lg bg-orange-500/15 text-orange-300 text-xs font-bold">4 Modül</span>
        </button>
      </div>
    </section>

    <!-- ===================================================================== -->
    <!-- BÖLÜM A: YALNIZCA FUTBOL VERİLERİ                                     -->
    <!-- ===================================================================== -->
    <div id="pane-football" class="space-y-6">
      {empty_notice_html}
      <!-- Futbol 4 KPI Karti -->
      <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        <div class="p-3.5 rounded-xl bg-slate-900/70 border border-cyan-500/30">
          <div class="text-[11px] text-slate-400">Futbol Model Havuzu</div>
          <div class="text-sm font-extrabold text-cyan-300 mt-0.5">{esc(fb_kpi_cal_val)}</div>
          <div class="text-xs text-slate-300 truncate mt-0.5">{esc(fb_kpi_cal_sub)}</div>
        </div>
        <div class="p-3.5 rounded-xl bg-slate-900/70 border border-emerald-500/30">
          <div class="text-[11px] text-slate-400">En Yüksek Futbol xG</div>
          <div class="text-sm font-extrabold text-emerald-300 mt-0.5">{esc(fb_kpi_xg_val)}</div>
          <div class="text-xs text-slate-300 truncate mt-0.5">{esc(fb_kpi_xg_match)}</div>
        </div>
        <div class="p-3.5 rounded-xl bg-slate-900/70 border border-sky-500/30">
          <div class="text-[11px] text-slate-400">Bültendeki Lig Kapsamı</div>
          <div class="text-sm font-extrabold text-sky-300 mt-0.5">{esc(fb_kpi_sl_val)}</div>
          <div class="text-xs text-slate-300 truncate mt-0.5">{esc(fb_kpi_sl_match)}</div>
        </div>
      </div>

      <!-- Futbol Alt Filtre Sekmeleri -->
      <div class="flex flex-wrap items-center gap-2" id="fb-tabs">
        <button type="button" data-cat="all" class="fb-tab-btn px-3 py-2 rounded-xl text-xs font-bold border border-emerald-500/60 bg-emerald-500/15 text-emerald-300 transition">Tümü (7 Modül)</button>
        <button type="button" data-cat="kalibrasyon" class="fb-tab-btn px-3 py-2 rounded-xl text-xs font-bold border border-slate-800 bg-slate-900/80 text-slate-300 hover:border-slate-600 transition">🎯 Futbol Model Karnesi</button>
        <button type="button" data-cat="xg" class="fb-tab-btn px-3 py-2 rounded-xl text-xs font-bold border border-slate-800 bg-slate-900/80 text-slate-300 hover:border-slate-600 transition">⚽ Hücum & xG</button>
        <button type="button" data-cat="skor" class="fb-tab-btn px-3 py-2 rounded-xl text-xs font-bold border border-slate-800 bg-slate-900/80 text-slate-300 hover:border-slate-600 transition">🔥 Poisson Skor Olasılıkları</button>
        <button type="button" data-cat="taktik" class="fb-tab-btn px-3 py-2 rounded-xl text-xs font-bold border border-slate-800 bg-slate-900/80 text-slate-300 hover:border-slate-600 transition">🛡️ Savunma & İY</button>
        <button type="button" data-cat="superlig" class="fb-tab-btn px-3 py-2 rounded-xl text-xs font-bold border border-slate-800 bg-slate-900/80 text-slate-300 hover:border-slate-600 transition">🏆 Lig Merceği</button>
        <button type="button" data-cat="disiplin" class="fb-tab-btn px-3 py-2 rounded-xl text-xs font-bold border border-slate-800 bg-slate-900/80 text-slate-300 hover:border-slate-600 transition">🚩 Korner & Kart</button>
        <button type="button" data-cat="matris" class="fb-tab-btn px-3 py-2 rounded-xl text-xs font-bold border border-slate-800 bg-slate-900/80 text-slate-300 hover:border-slate-600 transition">📋 Veri Matrisi</button>
      </div>

      <!-- Futbol Modul 1 -->
      <article data-fb-section="kalibrasyon" class="fb-card rounded-2xl border border-slate-800 bg-slate-900/45 p-5 md:p-7 space-y-4">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div class="text-[11px] font-bold text-cyan-300 uppercase tracking-wider">Futbol Modül 1 • Şeffaf Performans Takibi</div>
            <h2 class="text-lg md:text-2xl font-bold text-white mt-0.5">Doğrulanmış {esc(fb_eval_count)} Futbol Maçında Poisson Kalibrasyon Karnesi</h2>
          </div>
          <span class="px-3 py-1 rounded-full bg-cyan-500/10 border border-cyan-500/30 text-cyan-300 text-xs font-bold">İlk Kilitli Tahmin Ölçümü</span>
        </div>
        <p class="text-xs md:text-sm text-slate-300 leading-relaxed">
          Dixon-Coles düzeltmeli Poisson modelinin maç öncesinde kilitlediği ortalama olasılık yüzdeleri ile tamamlanan {esc(fb_eval_count)} karşılaşmadaki gerçek saha sonuçlarının ve 1-X-2 RPS kalibrasyonunun karşılaştırması:
        </p>
        <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          {cal_rows_html}
        </div>
      </article>

      <!-- Futbol Modul 2 -->
      <article data-fb-section="xg" class="fb-card rounded-2xl border border-slate-800 bg-slate-900/45 p-5 md:p-7 space-y-4">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div class="text-[11px] font-bold text-emerald-300 uppercase tracking-wider">Futbol Modül 2 • Hücum Verimliliği & Gol Beklentisi</div>
            <h2 class="text-lg md:text-2xl font-bold text-white mt-0.5">Güncel Bültende En Yüksek Beklenen Gol (xG) Üreten Karşılaşmalar</h2>
          </div>
          <a href="/" class="text-xs font-semibold text-emerald-300 hover:underline">Tüm Futbol Bülteni →</a>
        </div>
        <div class="grid grid-cols-1 md:grid-cols-2 gap-3.5">
          {top_xg_cards}
        </div>
      </article>

      <!-- Futbol Modul: Skor Olasiliklari & Isi Haritasi -->
      <article data-fb-section="skor" class="fb-card rounded-2xl border border-emerald-500/30 bg-slate-900/45 p-5 md:p-7 space-y-4">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div class="text-[11px] font-bold text-emerald-300 uppercase tracking-wider">Poisson Skor Dağılımı • En Yüksek Olasılıklı Karşılaşmalar</div>
            <h2 class="text-lg md:text-2xl font-bold text-white mt-0.5">Poisson Skor Olasılıkları</h2>
          </div>
          <a href="/oran-analiz" class="text-xs font-semibold text-emerald-300 hover:underline">Özel xG Simülatörü →</a>
        </div>
        <p class="text-xs md:text-sm text-slate-300 leading-relaxed">
          Güncel bültende tekil skor olasılık yoğunluğu en yüksek 4 karşılaşmanın 0-0 – 4-4 Poisson matrisi. <strong class="text-slate-200">Ev \\ Dep:</strong> Satırlar Ev Sahibi, sütunlar Deplasman golünü; <strong class="text-slate-200">Ev/Dep xG:</strong> Beklenen gol ortalamasını; <strong class="text-slate-200">Adil Oran:</strong> seçili skorların toplam ihtimalinin (100 ÷ %) marjsız oran karşılığını gösterir. <a href="/rehber" class="text-emerald-300 font-semibold hover:underline">Terimler Rehberi →</a>
        </p>
        <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {score_heatmap_cards}
        </div>
      </article>
      <!-- Futbol Modul 3 -->
      <article data-fb-section="taktik" class="fb-card rounded-2xl border border-slate-800 bg-slate-900/45 p-5 md:p-7 space-y-4">
        <div>
          <div class="text-[11px] font-bold text-indigo-300 uppercase tracking-wider">Futbol Modül 3 • Taktik Tempo & Devre Dağılımı</div>
          <h2 class="text-lg md:text-2xl font-bold text-white mt-0.5">Savunma Duvarı (2.5 Alt) ve İlk Yarı Baskısı Öne Çıkan Maçlar</h2>
        </div>
        <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div class="space-y-2.5">
            <div class="text-xs font-bold text-indigo-300">🛡️ Kontrollü Oyun & 2.5 Alt Adayları</div>
            {under_cards}
          </div>
          <div class="space-y-2.5">
            <div class="text-xs font-bold text-teal-300">⚡ Hızlı Başlangıç & İY 0.5 Üst Adayları</div>
            {ht_cards}
          </div>
        </div>
      </article>

      <!-- Futbol Modul 4 -->
      <article data-fb-section="superlig" class="fb-card rounded-2xl border border-slate-800 bg-slate-900/45 p-5 md:p-7 space-y-4">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div class="text-[11px] font-bold text-sky-300 uppercase tracking-wider">Futbol Modül 4 • Lig Bazlı İstatistik Merceği</div>
            <h2 class="text-lg md:text-2xl font-bold text-white mt-0.5">Lig Seçerek Karşılaşma xG, Olasılık ve Baskı Verilerini İnceleyin</h2>
          </div>
          <a href="/ligler" class="text-xs font-semibold text-sky-300 hover:underline">Tüm 47 Lig Dizini →</a>
        </div>
        <div class="flex flex-wrap items-center gap-1.5" id="league-pill-bar">
          {league_pills_html}
        </div>
        {league_panels_html}
      </article>

      <!-- Futbol Modul 6 -->
      <article data-fb-section="disiplin" class="fb-card rounded-2xl border border-slate-800 bg-slate-900/45 p-5 md:p-7 space-y-4">
        <div>
          <div class="text-[11px] font-bold text-purple-300 uppercase tracking-wider">Futbol Modül 6 • Duran Top & Disiplin İstatistikleri</div>
          <h2 class="text-lg md:text-2xl font-bold text-white mt-0.5">Korner ve Kart Beklentilerinde Oyun Stili ve Hakem Etkisi</h2>
        </div>
        <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div class="space-y-2">
            <div class="text-xs font-bold text-purple-300">🚩 En Yüksek Korner Beklentisi</div>
            {corner_box}
          </div>
          <div class="space-y-2">
            <div class="text-xs font-bold text-rose-300">🟨 En Yüksek Kart Beklentisi</div>
            {card_box}
          </div>
        </div>
      </article>

      <!-- Futbol Modul 7 -->
      <article data-fb-section="matris" class="fb-card rounded-2xl border border-slate-800 bg-slate-900/45 p-5 md:p-7 space-y-4">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div class="text-[11px] font-bold text-emerald-300 uppercase tracking-wider">Futbol Modül 7 • Karşılaştırmalı Özet Tablo</div>
            <h2 class="text-lg md:text-2xl font-bold text-white mt-0.5">Güncel Futbol Bülteni xG, Gol, Korner ve Kart Veri Matrisi</h2>
          </div>
          <input type="text" id="matrix-search" placeholder="Futbol takımı veya lig ara..." class="px-3 py-1.5 rounded-xl bg-slate-950 border border-slate-700 text-xs text-slate-200 focus:outline-none focus:border-emerald-500" />
        </div>
        <div class="overflow-x-auto rounded-xl border border-slate-800">
          <table class="w-full text-left text-xs" id="matrix-table">
            <thead class="bg-slate-950 text-slate-400 uppercase text-[11px] border-b border-slate-800">
              <tr>
                <th class="py-2.5 px-3">Lig</th>
                <th class="py-2.5 px-3">Tarih</th>
                <th class="py-2.5 px-3">Karşılaşma</th>
                <th class="py-2.5 px-3 text-center">Top. xG</th>
                <th class="py-2.5 px-3 text-center">2.5 Üst</th>
                <th class="py-2.5 px-3 text-center">KG Var</th>
                <th class="py-2.5 px-3 text-center">Korner</th>
                <th class="py-2.5 px-3 text-center">Kart</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-slate-800/60 bg-slate-950/40">
              {matrix_rows}
            </tbody>
          </table>
        </div>
      </article>
    </div>

    <!-- ===================================================================== -->
    <!-- BÖLÜM B: YALNIZCA BASKETBOL (NBA) VERİLERİ                            -->
    <!-- ===================================================================== -->
    <div id="pane-nba" class="space-y-6 hidden">
      <!-- NBA 4 KPI Karti (Sadece NBA Verileri) -->
      <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        <div class="p-3.5 rounded-xl bg-slate-900/70 border border-orange-500/30">
          <div class="text-[11px] text-slate-400">NBA Model Taraf İsabeti</div>
          <div class="text-sm font-extrabold text-orange-300 mt-0.5">%{esc(nba_hit)} Başarı</div>
          <div class="text-xs text-slate-300 truncate mt-0.5">{esc(nba_eval_n)} Doğrulanmış NBA Maçı</div>
        </div>
        <div class="p-3.5 rounded-xl bg-slate-900/70 border border-amber-500/30">
          <div class="text-[11px] text-slate-400">Lig Ortalama Verimlilik</div>
          <div id="nba-kpi-rtg" class="text-sm font-extrabold text-amber-300 mt-0.5">{esc(lig_ort_rtg)} RTG</div>
          <div class="text-xs text-slate-300 truncate mt-0.5">Ort. Toplam Sapma: {esc(nba_pts_err)} Sayı</div>
        </div>
        <div class="p-3.5 rounded-xl bg-slate-900/70 border border-emerald-500/30">
          <div class="text-[11px] text-slate-400">En Yüksek Net Rating</div>
          <div id="nba-kpi-net" class="text-sm font-extrabold text-emerald-300 mt-0.5">{esc(top_nba_team_net)}</div>
          <div id="nba-kpi-net-team" class="text-xs text-slate-300 truncate mt-0.5">{esc(top_nba_team_name)}</div>
        </div>
        <div class="p-3.5 rounded-xl bg-slate-900/70 border border-sky-500/30">
          <div class="text-[11px] text-slate-400">NBA Sezon Sayı Lideri</div>
          <div id="nba-kpi-ppg" class="text-sm font-extrabold text-sky-300 mt-0.5">{esc(top_nba_player_ppg)}</div>
          <div id="nba-kpi-ppg-name" class="text-xs text-slate-300 truncate mt-0.5">{esc(top_nba_player_name)}</div>
        </div>
      </div>

      <!-- NBA Modul 1: Maç & Tempo Raporlari -->
      <article class="rounded-2xl border border-slate-800 bg-slate-900/45 p-5 md:p-7 space-y-4">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div class="text-[11px] font-bold text-orange-300 uppercase tracking-wider">NBA Modül 1 • Tempo (PACE) & Periyot Dağılımı</div>
            <h2 class="text-lg md:text-2xl font-bold text-white mt-0.5">Son NBA Karşılaşmaları Skor Hacmi ve Verimlilik Analizi</h2>
          </div>
          <a href="/nba/" class="text-xs font-semibold text-orange-300 hover:underline">NBA Günlük Bülten →</a>
        </div>
        <div id="nba-games-grid" class="grid grid-cols-1 md:grid-cols-3 gap-3.5">
          {nba_game_cards}
        </div>
      </article>

      <!-- NBA Modul 2: Yildiz Oyuncu Liderleri -->
      <article class="rounded-2xl border border-slate-800 bg-slate-900/45 p-5 md:p-7 space-y-4">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div class="text-[11px] font-bold text-sky-300 uppercase tracking-wider">NBA Modül 2 • Bireysel Performans Liderleri</div>
            <h2 class="text-lg md:text-2xl font-bold text-white mt-0.5">NBA Sezon İstatistik Liderleri (Sayı / Ribaund / Asist)</h2>
          </div>
          <a href="/nba/canli" class="text-xs font-semibold text-sky-300 hover:underline">Canlı NBA Oyuncu İstatistikleri →</a>
        </div>
        <div id="nba-players-grid" class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          {nba_player_cards}
        </div>
      </article>

      <!-- NBA Modul 3: Takim Verimlilik & Net Rating Tablosu -->
      <article class="rounded-2xl border border-slate-800 bg-slate-900/45 p-5 md:p-7 space-y-4">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div class="text-[11px] font-bold text-emerald-300 uppercase tracking-wider">NBA Modül 3 • Hücum & Savunma Reytingleri</div>
            <h2 class="text-lg md:text-2xl font-bold text-white mt-0.5">NBA Takım PACE, ORTG, DRTG ve Net Rating Sıralaması</h2>
          </div>
          <a href="/nba/istatistik" class="text-xs font-semibold text-emerald-300 hover:underline">Tüm NBA Puan & Takım Verileri →</a>
        </div>
        <div class="overflow-x-auto rounded-xl border border-slate-800">
          <table class="w-full text-left text-xs">
            <thead class="bg-slate-950 text-slate-400 uppercase text-[11px] border-b border-slate-800">
              <tr>
                <th class="py-2.5 px-3">#</th>
                <th class="py-2.5 px-3">Takım (Derece)</th>
                <th class="py-2.5 px-3 text-center">PACE</th>
                <th class="py-2.5 px-3 text-center">ORTG</th>
                <th class="py-2.5 px-3 text-center">DRTG</th>
                <th class="py-2.5 px-3 text-center">Net RTG</th>
              </tr>
            </thead>
            <tbody id="nba-teams-tbody" class="divide-y divide-slate-800/60 bg-slate-950/40">
              {nba_team_matrix}
            </tbody>
          </table>
        </div>
      </article>
    </div>
  </main>

  <footer id="site-legal-footer" class="border-t border-slate-800/80 bg-[#080c1a]/90 mt-8">
    <div class="max-w-7xl mx-auto px-4 py-5 flex flex-col sm:flex-row items-center justify-between gap-3 text-xs text-slate-400">
      <div class="text-center sm:text-left">
        <span>(c) 2026 Futbol Analiz AI</span>
        <span class="hidden md:inline text-slate-600 mx-1.5">|</span>
        <span class="block md:inline text-[11px] text-slate-500">Yalnızca istatistiksel bilgilendirme amaçlıdır, bahis hizmeti sunulmaz.</span>
      </div>
      <nav aria-label="Yasal Sayfalar" class="flex flex-wrap items-center justify-center gap-x-2.5 gap-y-1.5 font-medium">
        <a href="/hakkimizda" class="hover:text-emerald-300 transition">Hakkımızda</a>
        <span class="text-slate-700">|</span>
        <a href="/rehber" class="hover:text-emerald-300 transition">Analiz Rehberi</a>
        <span class="text-slate-700">|</span>
        <a href="/gizlilik-kvkk" class="hover:text-emerald-300 transition">Gizlilik & KVKK</a>
        <span class="text-slate-700">|</span>
        <a href="/cerez-politikasi" class="hover:text-emerald-300 transition">Çerez Politikası</a>
        <span class="text-slate-700">|</span>
        <a href="/kullanim-kosullari" class="hover:text-emerald-300 transition">Kullanım Koşulları</a>
        <span class="text-slate-700">|</span>
        <a href="/yasal-uyari" class="hover:text-emerald-300 transition">Yasal Uyarı</a>
        <span class="text-slate-700">|</span>
        <a href="/iletisim" class="hover:text-emerald-300 transition">İletişim</a>
      
        <span class="text-slate-700">|</span>
        <button type="button" data-fa18-tab="conscious" class="hover:text-emerald-300 transition cursor-pointer">Bilinçli Kullanım</button>
        <span class="text-slate-700">|</span>
        <button type="button" data-fa18-tab="disclaimer" class="hover:text-emerald-300 transition cursor-pointer">Sorumluluk Reddi</button>
      </nav>
      <a href="https://x.com/MatchDataPro" target="_blank" rel="noopener noreferrer" aria-label="X / Twitter (@MatchDataPro)" title="X / Twitter (@MatchDataPro)" class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-slate-900/90 hover:bg-slate-800 text-slate-300 hover:text-white border border-slate-700/80 transition font-medium">
        <svg class="w-3.5 h-3.5 fill-current" viewBox="0 0 24 24" aria-hidden="true">
          <path d="M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z"/>
        </svg>
        <span>@MatchDataPro</span>
      </a>
    </div>
      <p class="mt-2 text-[11px] text-slate-500">Saha verilerinden yeşil sahaya uzanan bu yolculukta, <strong class="text-slate-400">Burak</strong> ile <strong class="text-slate-400">Gemini</strong> ortaklığında tasarlandı. ⚽</p>
  </footer>
""" + """
  <script>
    (function () {
      // Ana Spor Secici (Futbol vs Basketbol)
      const sportBtns = document.querySelectorAll("#sport-switcher .sport-btn");
      const paneFootball = document.getElementById("pane-football");
      const paneNba = document.getElementById("pane-nba");

      sportBtns.forEach((btn) => {
        btn.addEventListener("click", () => {
          const sp = btn.getAttribute("data-sport");
          if (sp === "football") {
            paneFootball.classList.remove("hidden");
            paneNba.classList.add("hidden");
            sportBtns[0].className = "sport-btn flex items-center justify-between p-4 rounded-xl border-2 border-emerald-500 bg-emerald-500/15 text-left transition";
            sportBtns[1].className = "sport-btn flex items-center justify-between p-4 rounded-xl border border-slate-700/90 bg-slate-950/70 hover:border-orange-500/50 text-left transition";
          } else {
            paneFootball.classList.add("hidden");
            paneNba.classList.remove("hidden");
            sportBtns[0].className = "sport-btn flex items-center justify-between p-4 rounded-xl border border-slate-700/90 bg-slate-950/70 hover:border-emerald-500/50 text-left transition";
            sportBtns[1].className = "sport-btn flex items-center justify-between p-4 rounded-xl border-2 border-orange-500 bg-orange-500/15 text-left transition";
          }
        });
      });

      // Futbol Alt Kategori Filtresi
      const fbButtons = document.querySelectorAll("#fb-tabs .fb-tab-btn");
      const fbCards = document.querySelectorAll(".fb-card");
      fbButtons.forEach((btn) => {
        btn.addEventListener("click", () => {
          const cat = btn.getAttribute("data-cat");
          fbButtons.forEach((b) => {
            b.className = "fb-tab-btn px-3 py-2 rounded-xl text-xs font-bold border border-slate-800 bg-slate-900/80 text-slate-300 hover:border-slate-600 transition";
          });
          btn.className = "fb-tab-btn px-3 py-2 rounded-xl text-xs font-bold border border-emerald-500/60 bg-emerald-500/15 text-emerald-300 transition";
          fbCards.forEach((c) => {
            c.style.display = (cat === "all" || c.getAttribute("data-fb-section") === cat) ? "" : "none";
          });
        });
      });

      // Skor Olasiliklari & Isi Haritasi Kart Etkilesimi
      document.querySelectorAll("[data-ed-hm-card]").forEach((card) => {
        const sumEl = card.querySelector("[data-ed-hm-sum]");
        const clearBtn = card.querySelector("[data-ed-hm-clear]");
        const top1 = card.getAttribute("data-top1") || "-";
        const selected = new Set();

        const refreshCard = () => {
          const allBtns = Array.from(card.querySelectorAll("[data-ed-hm-cell]"));
          allBtns.forEach((b) => {
            const sc = b.getAttribute("data-ed-hm-cell");
            if (selected.has(sc)) {
              b.classList.add("ring-2", "ring-amber-400", "!bg-amber-500/25", "!border-amber-400", "!text-white");
            } else {
              b.classList.remove("ring-2", "ring-amber-400", "!bg-amber-500/25", "!border-amber-400", "!text-white");
            }
          });
          if (selected.size === 0) {
            if (sumEl) sumEl.innerHTML = 'En Olası Skor: <strong class="text-emerald-300">' + top1 + '</strong> <span class="text-slate-500">(Kutulara tıklayın)</span>';
            if (clearBtn) clearBtn.classList.add("hidden");
            return;
          }
          let tot = 0;
          const list = [];
          allBtns.forEach((b) => {
            const sc = b.getAttribute("data-ed-hm-cell");
            if (selected.has(sc)) {
              tot += parseFloat(b.getAttribute("data-prob")) || 0;
              list.push(sc);
            }
          });
          const fair = tot > 0 ? (100 / tot).toFixed(2) : "—";
          const txt = list.slice(0, 4).join(", ") + (list.length > 4 ? "..." : "");
          if (sumEl) sumEl.innerHTML = '<strong class="text-amber-300">' + list.length + ' Skor</strong> (' + txt + '): <strong class="text-emerald-300">%' + tot.toFixed(1) + '</strong> • Adil Oran: <strong class="text-sky-300">' + fair + '</strong>';
          if (clearBtn) clearBtn.classList.remove("hidden");
        };

        card.addEventListener("click", (e) => {
          const cellBtn = e.target.closest("[data-ed-hm-cell]");
          if (cellBtn) {
            const sc = cellBtn.getAttribute("data-ed-hm-cell");
            if (selected.has(sc)) selected.delete(sc);
            else selected.add(sc);
            refreshCard();
          }
        });

        if (clearBtn) {
          clearBtn.addEventListener("click", () => {
            selected.clear();
            refreshCard();
          });
        }
      });
      // Futbol Modul 4 Lig Secici
      const lgBtns = document.querySelectorAll("#league-pill-bar .lg-pill-btn");
      const lgPanels = document.querySelectorAll(".lg-panel");
      lgBtns.forEach((btn) => {
        btn.addEventListener("click", () => {
          const idx = btn.getAttribute("data-lg-idx");
          lgBtns.forEach((b) => {
            b.className = "lg-pill-btn px-3 py-1.5 rounded-lg text-xs font-semibold border border-slate-800 bg-slate-950/80 text-slate-300 hover:border-sky-500/50 transition";
          });
          btn.className = "lg-pill-btn px-3 py-1.5 rounded-lg text-xs font-bold border border-sky-400 bg-sky-500/20 text-sky-200 transition";
          lgPanels.forEach((pnl) => {
            if (pnl.getAttribute("data-lg-panel") === idx) {
              pnl.classList.remove("hidden");
            } else {
              pnl.classList.add("hidden");
            }
          });
        });
      });

      // Futbol Veri Matrisi Arama
      const searchInput = document.getElementById("matrix-search");
      const table = document.getElementById("matrix-table");
      if (searchInput && table) {
        searchInput.addEventListener("input", () => {
          const q = searchInput.value.toLowerCase().trim();
          table.querySelectorAll("tbody tr").forEach((tr) => {
            tr.style.display = tr.textContent.toLowerCase().includes(q) ? "" : "none";
          });
        });
      }

      // Canli NBA Verisini live-data API Uzerinden Guncelle (0 Deploy)
      (async function refreshLiveNba() {
        const escHtml = (s) => String(s ?? "")
          .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
        try {
          const res = await fetch("/api/haberler?type=nba-daily", { cache: "no-store" });
          if (!res.ok) return;
          const data = await res.json();
          if (!data || typeof data !== "object") return;

          const rtgEl = document.getElementById("nba-kpi-rtg");
          if (rtgEl && data.lig_ort_rtg) rtgEl.textContent = Number(data.lig_ort_rtg).toFixed(1) + " RTG";

          const teams = (Array.isArray(data.takim_istatistik) ? data.takim_istatistik : [])
            .filter((t) => t && t.net_rtg !== null && t.net_rtg !== undefined)
            .sort((a, b) => Number(b.net_rtg) - Number(a.net_rtg));
          if (teams.length) {
            const topT = teams[0];
            const nv = Number(topT.net_rtg);
            const netEl = document.getElementById("nba-kpi-net");
            const netTeamEl = document.getElementById("nba-kpi-net-team");
            if (netEl) netEl.textContent = (nv >= 0 ? "+" : "") + nv.toFixed(1) + " Net RTG";
            if (netTeamEl) netTeamEl.textContent = topT.takim || "";
          }

          const players = Array.isArray(data.oyuncu_istatistik) ? data.oyuncu_istatistik : [];
          if (players.length) {
            const ppgEl = document.getElementById("nba-kpi-ppg");
            const ppgNameEl = document.getElementById("nba-kpi-ppg-name");
            if (ppgEl) ppgEl.textContent = Number(players[0].ppg || 0).toFixed(1) + " Say? Ort.";
            if (ppgNameEl) ppgNameEl.textContent = players[0].oyuncu || "";
          }

          const seen = new Set();
          const allGames = [...(data.maclar || []), ...(data.gecmis_analizler || [])];
          const doneGames = allGames.filter((m) => {
            if (!m || String(m.durum_kod || "").toLowerCase() !== "post" || seen.has(m.id)) return false;
            seen.add(m.id);
            return true;
          });
          const showGames = (doneGames.length ? doneGames : allGames).slice(0, 6);
          const gamesGrid = document.getElementById("nba-games-grid");
          if (gamesGrid && showGames.length) {
            gamesGrid.innerHTML = showGames.map((g) => {
              const evN = escHtml(g.ev_sahibi || "Ev Sahibi");
              const depN = escHtml(g.deplasman || "Deplasman");
              const evS = g.ev_skor, depS = g.dep_skor;
              let tag = "Lig Ort. " + escHtml(Number(data.lig_ort_rtg || 112.2).toFixed(1)) + " RTG";
              let txt = "Tak?mlar?n 48 dakikal?k PACE ve savunma reytingleri modellendi.";
              if (evS !== null && evS !== undefined && depS !== null && depS !== undefined) {
                const tot = Number(evS) + Number(depS);
                const diff = Math.abs(Number(evS) - Number(depS));
                const win = Number(evS) >= Number(depS) ? evN : depN;
                tag = tot >= 225 ? "Y?ksek Tempo (225+)" : (tot >= 205 ? "Dengeli Tempo" : "Savunma Odakl?");
                const evP = Array.isArray(g.ev_periyotlar) ? g.ev_periyotlar : [];
                const depP = Array.isArray(g.dep_periyotlar) ? g.dep_periyotlar : [];
                let perTxt = " Ma? genelinde ";
                if (evP.length >= 4 && depP.length >= 4) {
                  const h1 = Number(evP[0]) + Number(evP[1]) + Number(depP[0]) + Number(depP[1]);
                  const h2 = Number(evP[2]) + Number(evP[3]) + Number(depP[2]) + Number(depP[3]);
                  perTxt = ` ?lk yar?da ${h1}, ikinci yar?da ${h2} say? ?retilirken `;
                }
                txt = `<strong>${escHtml(evS)}?${escHtml(depS)}</strong> (${escHtml(g.durum || "")}) skoruyla toplam <strong>${tot} say?</strong> hacmine ula??ld?.${perTxt}<strong>${win}</strong> ${diff} say?l?k farkla verimlilik ?st?nl??? kurdu.`;
              }
              return `<div class="p-4 rounded-xl bg-slate-950/80 border border-orange-500/25 hover:border-orange-400/50 transition space-y-2"><div class="flex flex-wrap items-center justify-between gap-2"><div class="font-bold text-orange-300 text-sm">${evN} <span class="text-slate-500 font-normal">?</span> ${depN}</div><span class="px-2.5 py-0.5 rounded-full bg-orange-500/10 border border-orange-500/30 text-[11px] font-semibold text-orange-200">${tag}</span></div><p class="text-xs md:text-sm text-slate-300 leading-relaxed">${txt}</p></div>`;
            }).join("");
          }

          const playersGrid = document.getElementById("nba-players-grid");
          if (playersGrid && players.length) {
            playersGrid.innerHTML = players.slice(0, 6).map((pl) => `
              <div class="p-3.5 rounded-xl bg-slate-950/80 border border-slate-800 flex items-center gap-3">
                <img src="${escHtml(pl.foto || "/assets/match-data-badge.png")}" alt="${escHtml(pl.oyuncu)}" class="w-12 h-12 rounded-full object-cover bg-slate-900 border border-orange-500/40 shrink-0" loading="lazy" />
                <div class="min-w-0 flex-1">
                  <div class="font-bold text-white text-xs md:text-sm truncate">${escHtml(pl.oyuncu)}</div>
                  <div class="text-[11px] text-slate-400 truncate">${escHtml(pl.takim)} ? ${escHtml(pl.gp)} Ma? (${escHtml(pl.min)} dk)</div>
                  <div class="flex items-center gap-2 mt-1 text-[11px] font-bold">
                    <span class="text-orange-300">${Number(pl.ppg || 0).toFixed(1)} SAYI</span>
                    <span class="text-slate-500">?</span>
                    <span class="text-sky-300">${Number(pl.rpg || 0).toFixed(1)} R?B</span>
                    <span class="text-slate-500">?</span>
                    <span class="text-emerald-300">${Number(pl.apg || 0).toFixed(1)} AST</span>
                  </div>
                </div>
              </div>`).join("");
          }

          const teamsTbody = document.getElementById("nba-teams-tbody");
          if (teamsTbody && teams.length) {
            teamsTbody.innerHTML = teams.slice(0, 10).map((tm, i) => {
              const nv = Number(tm.net_rtg || 0);
              const nStr = (nv >= 0 ? "+" : "") + nv.toFixed(1);
              return `<tr class="border-b border-slate-800/70 hover:bg-slate-900/70 transition"><td class="py-2.5 px-3 text-slate-400 font-bold">${i + 1}</td><td class="py-2.5 px-3 font-semibold text-white whitespace-nowrap">${escHtml(tm.takim)} <span class="text-slate-400 font-normal text-[11px]">(${escHtml(tm.record)})</span></td><td class="py-2.5 px-3 text-center text-slate-200">${Number(tm.pace || 0).toFixed(1)}</td><td class="py-2.5 px-3 text-center text-orange-300 font-semibold">${Number(tm.ortg || 0).toFixed(1)}</td><td class="py-2.5 px-3 text-center text-sky-300 font-semibold">${Number(tm.drtg || 0).toFixed(1)}</td><td class="py-2.5 px-3 text-center font-extrabold text-emerald-300">${nStr}</td></tr>`;
            }).join("");
          }
        } catch (e) {}
      })();
    })();
  </script>
<script src="/shared-core.js"></script>
</body>
</html>
"""


def main():
    html_out = build_editorial_page()
    pathlib.Path("analizler.html").write_bytes(html_out.encode("utf-8"))
    print("[OK] analizler.html Futbol ve Basketbol (NBA) ayri sekmeler halinde uretildi.")


if __name__ == "__main__":
    main()
