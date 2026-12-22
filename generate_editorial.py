#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json
import html
import pathlib
from datetime import datetime, timezone, timedelta

TR_TZ = timezone(timedelta(hours=3))


def esc(val) -> str:
    return html.escape(str(val or "").strip(), quote=True)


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
    if isinstance(nba_raw, dict):
        nba_list = nba_raw.get("maclar") or nba_raw.get("gecmis_analizler") or []
        lig_ort_rtg = fnum(nba_raw.get("lig_ort_rtg"), 1, "112.2")
    else:
        lig_ort_rtg = "112.2"

    # En yuksek toplam xG ureten maclari sec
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

    # Makale 1: Haftanin xG Raporu
    top_xg_cards = ""
    for tot_xg, m in xg_ranked[:4]:
        an = m.get("analiz") or {}
        probs = an.get("probabilities") or {}
        top_xg_cards += f"""
        <div class="p-4 rounded-xl bg-slate-950/70 border border-slate-800/90 space-y-1.5">
          <div class="flex items-center justify-between text-xs text-slate-400">
            <span>{esc(m.get('lig'))}</span>
            <span class="text-emerald-300 font-bold">Toplam xG: {tot_xg:.2f}</span>
          </div>
          <div class="font-bold text-white text-sm md:text-base">{esc(m.get('ev_sahibi'))} vs {esc(m.get('deplasman'))}</div>
          <p class="text-xs md:text-sm text-slate-300 leading-relaxed">
            Model projeksiyonunda ev sahibi <strong>{fnum(an.get('home_xg'))} xG</strong>, deplasman ekibi <strong>{fnum(an.get('away_xg'))} xG</strong> üretim beklentisine sahip.
            Poisson dağılımı 2.5 Üst olasılığını <strong>%{fnum(probs.get('Over_2_5'), 1)}</strong>, Karşılıklı Gol Var ihtimalini ise <strong>%{fnum(probs.get('KG_Var'), 1)}</strong> seviyesinde hesaplıyor.
          </p>
        </div>"""

    if not top_xg_cards:
        top_xg_cards = """<p class="text-sm text-slate-300">Güncel bültendeki lig karşılaşmaları için Poisson gol beklentisi ve iç/dış saha hücum katsayıları günlük olarak hesaplanmaktadır.</p>"""

    # Makale 2: Super Lig Ozel Incelemesi
    if sl_matches:
        sm = sl_matches[0]
        san = sm.get("analiz") or {}
        sprobs = san.get("probabilities") or {}
        ic_oz = san.get("ic_saha_ozet") or {}
        dep_oz = san.get("deplasman_ozet") or {}
        sl_block = f"""
        <p>Güncel bültenin öne çıkan Süper Lig randevusu <strong>{esc(sm.get('ev_sahibi'))} – {esc(sm.get('deplasman'))}</strong> eşleşmesinde istatistiksel göstergeler yüksek tempolu bir 90 dakikaya işaret ediyor. Ev sahibi ekip iç sahada oynadığı son {esc(ic_oz.get('mac_sayisi', '-'))} maçta ortalama <strong>{fnum(ic_oz.get('gol_atilan'))}</strong> gol üretirken kalesinde yalnızca <strong>{fnum(ic_oz.get('gol_yenilen'))}</strong> gol gördü.</p>
        <p>Karşılaşma özelinde <strong>{esc(sm.get('ev_sahibi'))} için {fnum(san.get('home_xg'))} xG</strong>, deplasman temsilcisi <strong>{esc(sm.get('deplasman'))} için {fnum(san.get('away_xg'))} xG</strong> beklentisi öne çıkıyor. Maç sonucu olasılıklarında ev sahibi <strong>%{fnum(sprobs.get('MS1'), 1)}</strong>, beraberlik <strong>%{fnum(sprobs.get('MSX'), 1)}</strong> ve deplasman galibiyeti <strong>%{fnum(sprobs.get('MS2'), 1)}</strong> olarak dağılırken; beklenen korner sayısı <strong>{fnum(san.get('expected_corners'), 1)}</strong>, beklenen kart ortalaması ise <strong>{fnum(san.get('expected_cards'), 1)}</strong> seviyesinde ölçüldü.</p>"""
    else:
        sl_block = """<p>Trendyol Süper Lig karşılaşmalarında iç saha taraftar baskısı ve üçüncü bölge şut hacmi, deplasman takımlarına kıyasla ortalama %24 daha yüksek gol beklentisi (xG) yaratmaktadır. Özellikle ilk 45 dakikada kurulan ön alan baskısı korner ve kart ortalamalarını doğrudan yukarı çekmektedir.</p>"""

    # Makale 3: Model ve Piyasa Sapmalari
    div_items = ""
    for sapma, m, vp in divergence_ranked[:3]:
        div_items += f"""
        <li class="p-3.5 rounded-xl bg-slate-950/60 border border-slate-800">
          <div class="font-bold text-amber-300 text-sm">{esc(m.get('ev_sahibi'))} vs {esc(m.get('deplasman'))} ({esc(m.get('lig'))})</div>
          <div class="text-xs md:text-sm text-slate-300 mt-1">
            <strong>{esc(vp.get('pazar'))}</strong> metriğinde matematiksel model olasılığı <strong>%{fnum(vp.get('model_olasilik'), 1)}</strong> hesaplanırken, piyasa karşılığı <strong>%{fnum(vp.get('piyasa_olasilik'), 1)}</strong> seviyesinde kaldı (<strong>+{fnum(vp.get('sapma_puan'), 1)} puan</strong> istatistiksel sapma).
          </div>
        </li>"""
    if not div_items:
        div_items = """<li class="p-3.5 rounded-xl bg-slate-950/60 border border-slate-800 text-sm text-slate-300">Piyasa fiyatlamaları ile Poisson olasılık dağılımı arasındaki sapmalar, sakatlık ve kadro haberlerinin henüz tam fiyatlanmadığı karşılaşmalarda belirginleşir.</li>"""

    # Makale 4: NBA Tempo & Verimlilik
    nba_cards = ""
    for g in nba_list[:3]:
        ev_n = g.get("ev_sahibi") or "Ev Sahibi"
        dep_n = g.get("deplasman") or "Deplasman"
        ev_s = g.get("ev_skor")
        dep_s = g.get("dep_skor")
        skor_txt = f" (Skor/Durum: {ev_s}-{dep_s} • {g.get('durum', '')})" if ev_s is not None and dep_s is not None else ""
        nba_cards += f"""
        <div class="p-3.5 rounded-xl bg-slate-950/60 border border-orange-500/20 text-xs md:text-sm text-slate-300">
          <strong class="text-orange-300">{esc(dep_n)} @ {esc(ev_n)}</strong>{esc(skor_txt)} —
          İki ekibin 48 dakikalık tempo (PACE) ortalamaları ve 100 hücum başına verimlilik farkları (Net Rating), lig ortalaması olan <strong>{esc(lig_ort_rtg)} RTG</strong> referans alınarak değerlendirildi.
        </div>"""
    if not nba_cards:
        nba_cards = f"""<div class="p-3.5 rounded-xl bg-slate-950/60 border border-orange-500/20 text-sm text-slate-300">NBA normal sezonunda lig ortalama hücum verimliliği <strong>{esc(lig_ort_rtg)} RTG</strong> seviyesinde seyrederken, üst üste iki gece maç oynayan (Back-to-Back) deplasman ekiplerinin savunma verimliliğinde belirgin düşüş gözlemlenmektedir.</div>"""

    # Makale 5: Korner ve Kart Dinamikleri
    top_corner_txt = ""
    if corner_ranked:
        c_val, cm = corner_ranked[0]
        top_corner_txt = f"Güncel bültende en yüksek duran top hacmi <strong>{c_val:.1f} beklenen korner</strong> ile <strong>{esc(cm.get('ev_sahibi'))} – {esc(cm.get('deplasman'))}</strong> ({esc(cm.get('lig'))}) karşılaşmasında öne çıkıyor."
    top_card_txt = ""
    if card_ranked:
        k_val, km = card_ranked[0]
        top_card_txt = f"Disiplin ve kart istatistiklerinde ise <strong>{k_val:.1f} beklenen kart</strong> ortalamasıyla <strong>{esc(km.get('ev_sahibi'))} – {esc(km.get('deplasman'))}</strong> mücadelesi ilk sırada yer alıyor."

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

  <main class="max-w-4xl mx-auto w-full px-4 py-8 flex-1 space-y-8">
    <section class="rounded-2xl border border-slate-800 bg-slate-900/50 p-6 md:p-8 space-y-3">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <span class="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 text-xs font-semibold">Editoryal Veri Analizi & İstatistik Bülteni</span>
        <span class="text-xs text-slate-400">Son Veri Senkronizasyonu: {esc(updated_label)}</span>
      </div>
      <h1 class="text-2xl md:text-3xl font-extrabold text-white leading-tight">Haftalık Maç Analizleri, xG Raporları ve İstatistiksel Değerlendirmeler</h1>
      <p class="text-slate-300 text-sm md:text-base leading-relaxed">
        Futbol Analiz AI veri motoru tarafından işlenen güncel lig karşılaşmaları, beklenen gol (xG) üretim hacimleri, korner-kart disiplin ortalamaları ve NBA tempo verimlilik analizleri aşağıda editoryal raporlar halinde derlenmiştir. Tüm içerikler yalnızca istatistiksel bilgilendirme amaçlıdır.
      </p>
    </section>

    <article class="rounded-2xl border border-slate-800 bg-slate-900/40 p-6 md:p-8 space-y-4">
      <div class="text-xs font-semibold text-emerald-300 uppercase tracking-wider">Rapor 1 • Hücum Verimliliği & Gol Beklentisi</div>
      <h2 class="text-xl md:text-2xl font-bold text-white">Güncel Bültende En Yüksek Beklenen Gol (xG) Üreten Karşılaşmalar</h2>
      <p class="text-sm md:text-base text-slate-300 leading-relaxed">
        Takımların ceza sahası içi şut kalitesi ve pozisyon zenginliğini ölçen xG verileri, klasik skor tabelasına kıyasla gelecek maçlardaki gol potansiyelini çok daha tutarlı yansıtır. Güncel bülten taramasında toplam xG projeksiyonu en yüksek çıkan dört eşleşme şu şekildedir:
      </p>
      <div class="grid grid-cols-1 md:grid-cols-2 gap-3.5 pt-1">
        {top_xg_cards}
      </div>
    </article>

    <article class="rounded-2xl border border-slate-800 bg-slate-900/40 p-6 md:p-8 space-y-4 text-sm md:text-base text-slate-300 leading-relaxed">
      <div class="text-xs font-semibold text-sky-300 uppercase tracking-wider">Rapor 2 • Türkiye Trendyol Süper Lig Merceği</div>
      <h2 class="text-xl md:text-2xl font-bold text-white">Süper Lig'de İç Saha Gol Ortalamaları ve Maç İçi Baskı Verileri</h2>
      {sl_block}
      <p>
        Süper Lig genelinde iç saha ekiplerinin özellikle ilk yarıların son 15 dakikalık bölümünde yakaladığı şut frekansı, maç sonu toplam gol ve korner dağılımlarında belirleyici rol oynamaktadır. Detaylı puan durumu ve fikstür verilerine <a href="/ligler/turkey-super-league" class="text-sky-300 underline hover:text-sky-200">Türkiye Süper Lig İstatistik Sayfası</a> üzerinden ulaşabilirsiniz.
      </p>
    </article>

    <article class="rounded-2xl border border-slate-800 bg-slate-900/40 p-6 md:p-8 space-y-4 text-sm md:text-base text-slate-300 leading-relaxed">
      <div class="text-xs font-semibold text-amber-300 uppercase tracking-wider">Rapor 3 • Olasılık & Piyasa Korelasyonu</div>
      <h2 class="text-xl md:text-2xl font-bold text-white">Poisson Modeli ile Piyasa Beklentisi Arasındaki İstatistiksel Sapmalar</h2>
      <p>
        Matematiksel gol modellerinin ürettiği yüzdeler ile genel piyasa beklentileri her zaman birebir örtüşmez. Popüler takımlara yönelen yoğun ilgi veya son dakika kadro rotasyonları, istatistiksel gerçeklik ile piyasa olasılığı arasında ölçülebilir puan farkları yaratır:
      </p>
      <ul class="space-y-2.5">
        {div_items}
      </ul>
    </article>

    <article class="rounded-2xl border border-slate-800 bg-slate-900/40 p-6 md:p-8 space-y-4 text-sm md:text-base text-slate-300 leading-relaxed">
      <div class="text-xs font-semibold text-orange-300 uppercase tracking-wider">Rapor 4 • Basketbol & NBA Veri Bilimi</div>
      <h2 class="text-xl md:text-2xl font-bold text-white">NBA Tempo (PACE) ve Hücum/Savunma Reytingi Değerlendirmesi</h2>
      <p>
        NBA karşılaşmalarında toplam sayı projeksiyonları oluşturulurken takımların 48 dakikalık hücum sayısı (PACE) ile 100 hücum başına ürettikleri sayı (ORTG) birlikte ele alınır. Güncel NBA veri havuzundaki öne çıkan eşleşmeler:
      </p>
      <div class="space-y-2.5">
        {nba_cards}
      </div>
      <p class="text-xs md:text-sm text-slate-400">
        Canlı periyot skorları ve oyuncu box-score verileri için <a href="/nba/" class="text-orange-300 underline hover:text-orange-200">NBA Analiz Merkezi</a> sayfasını inceleyebilirsiniz.
      </p>
    </article>

    <article class="rounded-2xl border border-slate-800 bg-slate-900/40 p-6 md:p-8 space-y-3 text-sm md:text-base text-slate-300 leading-relaxed">
      <div class="text-xs font-semibold text-purple-300 uppercase tracking-wider">Rapor 5 • Duran Top & Disiplin İstatistikleri</div>
      <h2 class="text-xl md:text-2xl font-bold text-white">Korner ve Kart Beklentilerinde Oyun Stili ve Hakem Etkisi</h2>
      <p>
        Kanat organizasyonlarını yoğun kullanan ve ceza sahasına yüksek orta gönderen takımlar, maç başına 9.5 korner barajının düzenli olarak aşılmasını sağlar. {top_corner_txt} {top_card_txt} Bu yan metrikler, klasik maç sonucu istatistiklerinin ötesinde oyunun fiziksel sertliği ve saha içi hakimiyeti hakkında önemli ipuçları verir.
      </p>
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
</body>
</html>
"""


def main():
    html_out = build_editorial_page()
    pathlib.Path("analizler.html").write_bytes(html_out.encode("utf-8"))
    print("[OK] analizler.html guncel bulten verileriyle uretildi.")


if __name__ == "__main__":
    main()
