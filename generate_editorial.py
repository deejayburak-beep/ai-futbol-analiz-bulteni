#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json
import html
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


def build_editorial_page() -> str:
    now_tr = datetime.now(TR_TZ)
    updated_label = now_tr.strftime("%d.%m.%Y %H:%M TSİ")
    iso_date = now_tr.strftime("%Y-%m-%d")

    bulten_raw = load_json("gunluk_bulten.json")
    matches = bulten_raw if isinstance(bulten_raw, list) else (
        bulten_raw.get("maclar") or bulten_raw.get("matches") or []
    )

    nba_raw = load_json("nba/gunluk_nba.json")
    nba_list = []
    nba_team_stats = {}
    if isinstance(nba_raw, dict):
        nba_list = nba_raw.get("maclar") or nba_raw.get("gecmis_analizler") or []
        lig_ort_rtg = fnum(nba_raw.get("lig_ort_rtg"), 1, "112.2")
        for t_row in (nba_raw.get("takim_istatistik") or []):
            if isinstance(t_row, dict):
                t_name = str(t_row.get("takim") or t_row.get("name") or "").strip().lower()
                if t_name:
                    nba_team_stats[t_name] = t_row
    else:
        lig_ort_rtg = "112.2"

    xg_ranked = []
    sl_matches = []
    corner_ranked = []
    card_ranked = []
    divergence_ranked = []

    for m in matches:
        an = m.get("analiz") or {}
        h_xg = an.get("home_xg")
        a_xg = an.get("away_xg")
        if h_xg is not None and a_xg is not None:
            tot_xg = float(h_xg) + float(a_xg)
            xg_ranked.append((tot_xg, m))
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
    corner_ranked.sort(key=lambda x: x[0], reverse=True)
    card_ranked.sort(key=lambda x: x[0], reverse=True)
    divergence_ranked.sort(key=lambda x: x[0], reverse=True)

    # KPI Ozet Kartlari Verileri
    kpi_xg_match = f"{xg_ranked[0][1].get('ev_sahibi')} – {xg_ranked[0][1].get('deplasman')}" if xg_ranked else "Güncel Bülten"
    kpi_xg_val = f"{xg_ranked[0][0]:.2f} Toplam xG" if xg_ranked else "Poisson xG Aktif"

    if divergence_ranked:
        kpi_div_match = f"{divergence_ranked[0][1].get('ev_sahibi')} – {divergence_ranked[0][1].get('deplasman')}"
        kpi_div_val = f"+{fnum(divergence_ranked[0][2].get('sapma_puan'), 1)} Puan ({pretty_market(divergence_ranked[0][2].get('pazar'))})"
    else:
        kpi_div_match = "Piyasa Korelasyonu"
        kpi_div_val = "Dengeli Dağılım"

    if sl_matches:
        kpi_sl_match = f"{sl_matches[0].get('ev_sahibi')} – {sl_matches[0].get('deplasman')}"
        kpi_sl_val = f"2.5 Üst %{fnum((sl_matches[0].get('analiz') or {}).get('probabilities', {}).get('Over_2_5'), 1)}"
    else:
        kpi_sl_match = "Trendyol Süper Lig"
        kpi_sl_val = "İç Saha Verimlilik Analizi"

    kpi_nba_match = f"{len(nba_list)} NBA Karşılaşması" if nba_list else "NBA Veri Havuzu"
    kpi_nba_val = f"Lig Ort. {lig_ort_rtg} RTG"

    # Rapor 1: Haftanin xG Kartlari (2 sutunlu kompakt tasarim + gorsel xG oran cubugu)
    top_xg_cards = ""
    for tot_xg, m in xg_ranked[:4]:
        an = m.get("analiz") or {}
        probs = an.get("probabilities") or {}
        h_val = float(an.get("home_xg") or 0)
        a_val = float(an.get("away_xg") or 0)
        h_share = max(15, min(85, round((h_val / tot_xg) * 100))) if tot_xg > 0 else 50
        a_share = 100 - h_share
        o25 = fnum(probs.get("Over_2_5"), 1)
        kgv = fnum(probs.get("KG_Var"), 1)
        top_xg_cards += f"""
        <div class="p-4 rounded-xl bg-slate-950/80 border border-slate-800 hover:border-emerald-500/40 transition flex flex-col justify-between gap-3">
          <div>
            <div class="flex items-center justify-between gap-2 text-[11px] text-slate-400 mb-1">
              <span class="px-2 py-0.5 rounded-md bg-slate-900 border border-slate-800 text-slate-300 font-semibold">{esc(m.get('lig'))}</span>
              <span class="px-2 py-0.5 rounded-md bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 font-bold">Toplam {tot_xg:.2f} xG</span>
            </div>
            <div class="font-bold text-white text-sm md:text-base mt-1.5">{esc(m.get('ev_sahibi'))} <span class="text-slate-500 font-normal">vs</span> {esc(m.get('deplasman'))}</div>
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
              <span class="font-bold text-white">%{o25}</span>
            </div>
            <div class="flex items-center justify-between px-2.5 py-1.5 rounded-lg bg-slate-900/90">
              <span class="text-slate-400">KG Var</span>
              <span class="font-bold text-white">%{kgv}</span>
            </div>
          </div>
        </div>"""

    if not top_xg_cards:
        top_xg_cards = """<p class="text-sm text-slate-300 col-span-2">Güncel bültendeki lig karşılaşmaları için Poisson gol beklentisi ve iç/dış saha hücum katsayıları günlük olarak hesaplanmaktadır.</p>"""

    # Rapor 2: Super Lig Ozel Incelemesi + Mini Metrik Kutulari
    if sl_matches:
        sm = sl_matches[0]
        san = sm.get("analiz") or {}
        sprobs = san.get("probabilities") or {}
        ic_oz = san.get("ic_saha_ozet") or {}
        sl_block = f"""
        <div class="grid grid-cols-2 sm:grid-cols-4 gap-2.5 my-2">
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
        <p>Güncel bültenin öne çıkan Süper Lig randevusu <strong>{esc(sm.get('ev_sahibi'))} – {esc(sm.get('deplasman'))}</strong> eşleşmesinde ev sahibi ekip iç sahada oynadığı son {esc(ic_oz.get('mac_sayisi', '-'))} maçta ortalama <strong>{fnum(ic_oz.get('gol_atilan'))}</strong> gol üretirken kalesinde yalnızca <strong>{fnum(ic_oz.get('gol_yenilen'))}</strong> gol gördü. Model projeksiyonunda toplam 2.5 Üst olasılığı <strong>%{fnum(sprobs.get('Over_2_5'), 1)}</strong>, Karşılıklı Gol Var ihtimali ise <strong>%{fnum(sprobs.get('KG_Var'), 1)}</strong> seviyesinde öne çıkıyor.</p>"""
    else:
        sl_block = """<p>Trendyol Süper Lig karşılaşmalarında iç saha taraftar baskısı ve üçüncü bölge şut hacmi, deplasman takımlarına kıyasla ortalama %24 daha yüksek gol beklentisi (xG) yaratmaktadır. Özellikle ilk 45 dakikada kurulan ön alan baskısı korner ve kart ortalamalarını doğrudan yukarı çekmektedir.</p>"""

    # Rapor 3: Model ve Piyasa Sapmalari (Temiz pazar etiketleri + gorsel karsilastirma cubugu)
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
              <div class="font-bold text-white text-sm">{esc(m.get('ev_sahibi'))} vs {esc(m.get('deplasman'))}</div>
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
    if not div_items:
        div_items = """<div class="p-4 rounded-xl bg-slate-950/80 border border-slate-800 text-sm text-slate-300 col-span-2">Piyasa fiyatlamaları ile Poisson olasılık dağılımı arasındaki sapmalar, sakatlık ve kadro haberlerinin henüz tam fiyatlanmadığı karşılaşmalarda belirginleşir.</div>"""

    # Rapor 4: NBA Tempo & Periyot Verimlilik Kartlari (Her mac icin ozgun skor & tempo analizi)
    nba_cards = ""
    for g in nba_list[:3]:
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
            tempo_tag = "Yüksek Tempo (225+ Sayı)" if tot_pts >= 225 else ("Dengeli Tempo" if tot_pts >= 205 else "Sert Savunma Maçı")
            per_detail = ""
            if len(ev_p) >= 4 and len(dep_p) >= 4:
                h1_tot = sum(int(x) for x in ev_p[:2]) + sum(int(x) for x in dep_p[:2])
                h2_tot = sum(int(x) for x in ev_p[2:4]) + sum(int(x) for x in dep_p[2:4])
                per_detail = f" İlk yarıda toplam <strong>{h1_tot} sayı</strong>, ikinci yarıda <strong>{h2_tot} sayı</strong> üretilirken "
            else:
                per_detail = " Karşılaşma genelinde "
            insight_txt = (
                f"Mücadele <strong>{dep_s}–{ev_s}</strong> ({esc(durum_s)}) skoruyla toplam <strong>{tot_pts} sayı</strong> hacmine ulaştı. "
                f"{per_detail}<strong>{esc(winner_n)}</strong> {diff_pts} sayılık farkla verimlilik üstünlüğünü kurdu."
            )
        else:
            tempo_tag = f"Lig Ort. {lig_ort_rtg} RTG"
            insight_txt = f"İki takımın 48 dakikalık hücum temposu (PACE) ve savunma direnci <strong>{esc(lig_ort_rtg)} RTG</strong> lig referansına göre projekte edildi."

        nba_cards += f"""
        <div class="p-4 rounded-xl bg-slate-950/80 border border-orange-500/25 hover:border-orange-400/50 transition space-y-2">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div class="font-bold text-orange-300 text-sm">{esc(dep_n)} <span class="text-slate-500 font-normal">@</span> {esc(ev_n)}</div>
            <span class="px-2.5 py-0.5 rounded-full bg-orange-500/10 border border-orange-500/30 text-[11px] font-semibold text-orange-200">{esc(tempo_tag)}</span>
          </div>
          <p class="text-xs md:text-sm text-slate-300 leading-relaxed">{insight_txt}</p>
        </div>"""

    if not nba_cards:
        nba_cards = f"""<div class="p-4 rounded-xl bg-slate-950/80 border border-orange-500/25 text-sm text-slate-300">NBA normal sezonunda lig ortalama hücum verimliliği <strong>{esc(lig_ort_rtg)} RTG</strong> seviyesinde seyrederken, üst üste iki gece maç oynayan (Back-to-Back) deplasman ekiplerinin savunma verimliliğinde belirgin düşüş gözlemlenmektedir.</div>"""

    # Rapor 5: Korner ve Kart Liderleri
    corner_box = ""
    for c_val, cm in corner_ranked[:2]:
        an = cm.get("analiz") or {}
        corner_box += f"""
        <div class="flex items-center justify-between p-3 rounded-xl bg-slate-950/80 border border-slate-800 text-xs">
          <div>
            <div class="font-bold text-white">{esc(cm.get('ev_sahibi'))} – {esc(cm.get('deplasman'))}</div>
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
            <div class="font-bold text-white">{esc(km.get('ev_sahibi'))} – {esc(km.get('deplasman'))}</div>
            <div class="text-slate-400 mt-0.5">{esc(km.get('lig'))} • Ev {fnum(an.get('home_expected_cards'), 1)} / Dep {fnum(an.get('away_expected_cards'), 1)}</div>
          </div>
          <span class="px-2.5 py-1 rounded-lg bg-rose-500/15 border border-rose-500/30 text-rose-300 font-extrabold">{k_val:.1f} Kart</span>
        </div>"""

    return f"""<!DOCTYPE html>
<html lang="tr">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Haftalık Maç Analizleri, xG Raporları ve Veri İncelemeleri | Futbol Analiz AI</title>
  <meta name="description" content="Süper Lig, Premier League, Avrupa kupaları ve NBA karşılaşmaları için günlük beklenen gol (xG), Poisson olasılık dağılımı, korner-kart ve tempo analizleri." />
  <link rel="canonical" href="https://futbolanalizai.com/analizler" />
  <script src="https://cdn.tailwindcss.com"></script>
  <link rel="icon" type="image/png" href="/assets/match-data-badge.png" />
  <meta name="google-adsense-account" content="ca-pub-4757385801340260" />
  <script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-4757385801340260" crossorigin="anonymous"></script>
  <script type="application/ld+json">
  {{
    "@context": "https://schema.org",
    "@type": "CollectionPage",
    "name": "Haftalık Maç Analizleri, xG Raporları ve Veri İncelemeleri",
    "description": "Futbol ve NBA karşılaşmaları için veri bilimi temelli istatistiksel incelemeler ve haftalık bülten raporları.",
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
  <header class="border-b border-slate-800/80 bg-[#050b1a]/95 sticky top-0 z-40 backdrop-blur">
    <div class="max-w-6xl mx-auto px-4 py-3 flex flex-wrap items-center justify-between gap-3">
      <a href="/index.html" class="flex items-center gap-2.5">
        <img src="/assets/match-data-badge.png" alt="Futbol Analiz AI" class="w-9 h-9 rounded-full border border-emerald-500/40" />
        <div>
          <div class="text-sm font-extrabold tracking-tight text-white">AI Futbol & İstatistik Analiz Bülteni</div>
          <div class="text-[11px] text-slate-400">Poisson Gol Modeli • Beklenen Gol (xG) & İstatistiksel Olasılık Analizi</div>
        </div>
      </a>
      <nav class="flex flex-wrap items-center gap-1.5 text-xs font-bold">
        <a href="/index.html" class="px-2.5 py-1.5 rounded-xl border border-slate-700/80 bg-slate-900/90 text-slate-200 hover:border-slate-500">⚽ Maç Bülteni</a>
        <a href="/ligler.html" class="px-2.5 py-1.5 rounded-xl border border-slate-700/80 bg-slate-900/90 text-slate-200 hover:border-slate-500">🏆 Ligler</a>
        <a href="/canli.html" class="px-2.5 py-1.5 rounded-xl border border-slate-700/80 bg-slate-900/90 text-slate-200 hover:border-slate-500">🔴 Canlı</a>
        <a href="/analizler.html" class="px-2.5 py-1.5 rounded-xl border border-emerald-500/50 bg-emerald-500/15 text-emerald-300">📰 Analizler</a>
        <a href="/rehber.html" class="px-2.5 py-1.5 rounded-xl border border-slate-700/80 bg-slate-900/90 text-slate-200 hover:border-slate-500">📘 Rehber</a>
        <a href="/hakkimizda.html" class="px-2.5 py-1.5 rounded-xl border border-slate-700/80 bg-slate-900/90 text-slate-200 hover:border-slate-500">ℹ️ Hakkımızda</a>
      </nav>
    </div>
  </header>

  <main class="max-w-5xl mx-auto w-full px-4 py-7 flex-1 space-y-6">
    <!-- Hero + KPI Strip -->
    <section class="rounded-2xl border border-slate-800 bg-gradient-to-br from-slate-900/90 via-[#071126] to-slate-900/70 p-6 md:p-7 space-y-5">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <span class="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 text-xs font-semibold">Editoryal Veri Analizi & İstatistik Bülteni</span>
        <span class="text-xs text-slate-400">Son Senkronizasyon: <strong class="text-slate-200">{esc(updated_label)}</strong></span>
      </div>
      <div class="space-y-2">
        <h1 class="text-2xl md:text-3xl font-extrabold text-white tracking-tight">Haftalık Maç Analizleri, xG Raporları ve Veri İncelemeleri</h1>
        <p class="text-slate-300 text-sm leading-relaxed max-w-3xl">
          Güncel lig karşılaşmalarının beklenen gol (xG) üretim hacimleri, Poisson olasılık sapmaları, korner-kart disiplin verileri ve NBA tempo projeksiyonları tek merkezde özetlenmiştir.
        </p>
      </div>

      <!-- 4 Ozet KPI Karti -->
      <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 pt-1">
        <div class="p-3.5 rounded-xl bg-slate-950/80 border border-emerald-500/25">
          <div class="text-[11px] text-slate-400">En Yüksek Gol Beklentisi</div>
          <div class="text-sm font-extrabold text-emerald-300 mt-0.5">{esc(kpi_xg_val)}</div>
          <div class="text-xs text-slate-300 truncate mt-0.5">{esc(kpi_xg_match)}</div>
        </div>
        <div class="p-3.5 rounded-xl bg-slate-950/80 border border-amber-500/25">
          <div class="text-[11px] text-slate-400">En Belirgin Model Sapması</div>
          <div class="text-sm font-extrabold text-amber-300 mt-0.5">{esc(kpi_div_val)}</div>
          <div class="text-xs text-slate-300 truncate mt-0.5">{esc(kpi_div_match)}</div>
        </div>
        <div class="p-3.5 rounded-xl bg-slate-950/80 border border-sky-500/25">
          <div class="text-[11px] text-slate-400">Süper Lig Odak Maçı</div>
          <div class="text-sm font-extrabold text-sky-300 mt-0.5">{esc(kpi_sl_val)}</div>
          <div class="text-xs text-slate-300 truncate mt-0.5">{esc(kpi_sl_match)}</div>
        </div>
        <div class="p-3.5 rounded-xl bg-slate-950/80 border border-orange-500/25">
          <div class="text-[11px] text-slate-400">Basketbol & NBA Modülü</div>
          <div class="text-sm font-extrabold text-orange-300 mt-0.5">{esc(kpi_nba_val)}</div>
          <div class="text-xs text-slate-300 truncate mt-0.5">{esc(kpi_nba_match)}</div>
        </div>
      </div>
    </section>

    <!-- Kategori Filtre Sekmeleri -->
    <div class="flex flex-wrap items-center gap-2" id="report-tabs">
      <button type="button" data-cat="all" class="tab-btn px-3.5 py-2 rounded-xl text-xs font-bold border border-emerald-500/60 bg-emerald-500/15 text-emerald-300 transition">Tümü (5 Rapor)</button>
      <button type="button" data-cat="xg" class="tab-btn px-3.5 py-2 rounded-xl text-xs font-bold border border-slate-800 bg-slate-900/80 text-slate-300 hover:border-slate-600 transition">⚽ xG & Gol Beklentisi</button>
      <button type="button" data-cat="superlig" class="tab-btn px-3.5 py-2 rounded-xl text-xs font-bold border border-slate-800 bg-slate-900/80 text-slate-300 hover:border-slate-600 transition">🇹🇷 Süper Lig</button>
      <button type="button" data-cat="sapma" class="tab-btn px-3.5 py-2 rounded-xl text-xs font-bold border border-slate-800 bg-slate-900/80 text-slate-300 hover:border-slate-600 transition">📊 Olasılık Sapmaları</button>
      <button type="button" data-cat="nba" class="tab-btn px-3.5 py-2 rounded-xl text-xs font-bold border border-slate-800 bg-slate-900/80 text-slate-300 hover:border-slate-600 transition">🏀 NBA Tempo</button>
      <button type="button" data-cat="disiplin" class="tab-btn px-3.5 py-2 rounded-xl text-xs font-bold border border-slate-800 bg-slate-900/80 text-slate-300 hover:border-slate-600 transition">🚩 Korner & Kart</button>
    </div>

    <!-- Rapor 1: xG -->
    <article data-section="xg" class="report-card rounded-2xl border border-slate-800 bg-slate-900/45 p-5 md:p-7 space-y-4">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div>
          <div class="text-[11px] font-bold text-emerald-300 uppercase tracking-wider">Rapor 1 • Hücum Verimliliği & Gol Beklentisi</div>
          <h2 class="text-lg md:text-2xl font-bold text-white mt-0.5">Güncel Bültende En Yüksek Beklenen Gol (xG) Üreten Karşılaşmalar</h2>
        </div>
        <a href="/index.html" class="text-xs font-semibold text-emerald-300 hover:underline">Tüm Bülteni Aç →</a>
      </div>
      <p class="text-xs md:text-sm text-slate-300 leading-relaxed">
        Ceza sahası içi şut kalitesini ve pozisyon zenginliğini ölçen xG verileri, gelecek maçlardaki gol potansiyelini klasik skor ortalamalarına göre daha tutarlı yansıtır:
      </p>
      <div class="grid grid-cols-1 md:grid-cols-2 gap-3.5">
        {top_xg_cards}
      </div>
    </article>

    <!-- Rapor 2 & 3 Yan Yana veya Derli Toplu -->
    <article data-section="superlig" class="report-card rounded-2xl border border-slate-800 bg-slate-900/45 p-5 md:p-7 space-y-4 text-xs md:text-sm text-slate-300 leading-relaxed">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div>
          <div class="text-[11px] font-bold text-sky-300 uppercase tracking-wider">Rapor 2 • Türkiye Trendyol Süper Lig Merceği</div>
          <h2 class="text-lg md:text-2xl font-bold text-white mt-0.5">Süper Lig'de İç Saha Gol Ortalamaları ve Maç İçi Baskı Verileri</h2>
        </div>
        <a href="/ligler/turkey-super-league" class="text-xs font-semibold text-sky-300 hover:underline">Süper Lig Puan Durumu →</a>
      </div>
      {sl_block}
    </article>

    <article data-section="sapma" class="report-card rounded-2xl border border-slate-800 bg-slate-900/45 p-5 md:p-7 space-y-4">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div>
          <div class="text-[11px] font-bold text-amber-300 uppercase tracking-wider">Rapor 3 • Olasılık & Piyasa Korelasyonu</div>
          <h2 class="text-lg md:text-2xl font-bold text-white mt-0.5">Poisson Modeli ile Piyasa Beklentisi Arasındaki İstatistiksel Sapmalar</h2>
        </div>
        <a href="/oran-analiz.html" class="text-xs font-semibold text-amber-300 hover:underline">Oran Analiz Aracı →</a>
      </div>
      <p class="text-xs md:text-sm text-slate-300 leading-relaxed">
        Matematiksel gol dağılımı yüzdeleri ile piyasa fiyatlamaları arasındaki puan farkları, istatistiksel olarak öne çıkan karşılaşmaları işaret eder:
      </p>
      <div class="grid grid-cols-1 md:grid-cols-2 gap-3.5">
        {div_items}
      </div>
    </article>

    <article data-section="nba" class="report-card rounded-2xl border border-slate-800 bg-slate-900/45 p-5 md:p-7 space-y-4">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div>
          <div class="text-[11px] font-bold text-orange-300 uppercase tracking-wider">Rapor 4 • Basketbol & NBA Veri Bilimi</div>
          <h2 class="text-lg md:text-2xl font-bold text-white mt-0.5">NBA Tempo (PACE) ve Hücum/Savunma Verimliliği İncelemesi</h2>
        </div>
        <a href="/nba/" class="text-xs font-semibold text-orange-300 hover:underline">NBA Analiz Merkezi →</a>
      </div>
      <div class="grid grid-cols-1 md:grid-cols-3 gap-3.5">
        {nba_cards}
      </div>
    </article>

    <article data-section="disiplin" class="report-card rounded-2xl border border-slate-800 bg-slate-900/45 p-5 md:p-7 space-y-4">
      <div>
        <div class="text-[11px] font-bold text-purple-300 uppercase tracking-wider">Rapor 5 • Duran Top & Disiplin İstatistikleri</div>
        <h2 class="text-lg md:text-2xl font-bold text-white mt-0.5">Korner ve Kart Beklentilerinde Oyun Stili ve Hakem Etkisi</h2>
      </div>
      <p class="text-xs md:text-sm text-slate-300 leading-relaxed">
        Kanat organizasyonlarını yoğun kullanan ekipler 9.5 korner barajını düzenli aşarken, yüksek ikili mücadele frekansına sahip maçlarda kart ortalamaları belirgin biçimde yükselir:
      </p>
      <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div class="space-y-2">
          <div class="text-xs font-bold text-purple-300">🚩 En Yüksek Korner Beklentisi</div>
          {corner_box or '<div class="text-xs text-slate-400">Güncel korner projeksiyonları bültenle senkronize edilmektedir.</div>'}
        </div>
        <div class="space-y-2">
          <div class="text-xs font-bold text-rose-300">🟨 En Yüksek Kart Beklentisi</div>
          {card_box or '<div class="text-xs text-slate-400">Güncel kart projeksiyonları bültenle senkronize edilmektedir.</div>'}
        </div>
      </div>
    </article>
  </main>

  <footer class="border-t border-slate-800/80 bg-[#050b1a] py-6 px-4 text-xs text-slate-400">
    <div class="max-w-6xl mx-auto flex flex-col md:flex-row items-center justify-between gap-3">
      <div>© 2026 Futbol Analiz AI — Yalnızca istatistiksel bilgilendirme amaçlıdır, bahis hizmeti sunulmaz.</div>
      <nav class="flex flex-wrap items-center justify-center gap-2.5">
        <a href="/analizler.html" class="hover:text-emerald-300">Analizler</a><span>|</span>
        <a href="/hakkimizda.html" class="hover:text-emerald-300">Hakkımızda</a><span>|</span>
        <a href="/rehber.html" class="hover:text-emerald-300">Metodoloji & Rehber</a><span>|</span>
        <a href="/gizlilik-kvkk.html" class="hover:text-emerald-300">Gizlilik & KVKK</a><span>|</span>
        <a href="/cerez-politikasi.html" class="hover:text-emerald-300">Çerez Politikası</a><span>|</span>
        <a href="/kullanim-kosullari.html" class="hover:text-emerald-300">Kullanım Koşulları</a><span>|</span>
        <a href="/yasal-uyari.html" class="hover:text-emerald-300">Yasal Uyarı</a><span>|</span>
        <a href="/iletisim.html" class="hover:text-emerald-300">İletişim</a>
      </nav>
    </div>
  </footer>

""" + """
  <script>
    (function () {
      const buttons = document.querySelectorAll("#report-tabs .tab-btn");
      const cards = document.querySelectorAll(".report-card");
      buttons.forEach((btn) => {
        btn.addEventListener("click", () => {
          const cat = btn.getAttribute("data-cat");
          buttons.forEach((b) => {
            b.className = "tab-btn px-3.5 py-2 rounded-xl text-xs font-bold border border-slate-800 bg-slate-900/80 text-slate-300 hover:border-slate-600 transition";
          });
          btn.className = "tab-btn px-3.5 py-2 rounded-xl text-xs font-bold border border-emerald-500/60 bg-emerald-500/15 text-emerald-300 transition";
          cards.forEach((c) => {
            c.style.display = (cat === "all" || c.getAttribute("data-section") === cat) ? "" : "none";
          });
        });
      });
    })();
  </script>
</body>
</html>
"""


def main():
    html_out = build_editorial_page()
    pathlib.Path("analizler.html").write_bytes(html_out.encode("utf-8"))
    print("[OK] analizler.html modern ve derli toplu tasarimla guncellendi.")


if __name__ == "__main__":
    main()
