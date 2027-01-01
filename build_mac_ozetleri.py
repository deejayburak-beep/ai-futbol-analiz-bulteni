import os
import re

def extract_league_logo(html_path: str, fallback_url: str, prefer_dark: bool = False) -> str:
    url = fallback_url
    if os.path.exists(html_path):
        with open(html_path, "r", encoding="utf-8", errors="ignore") as f:
            content = f.read()
        m = re.search(r'<img[^>]+src=["\']([^"\']*leaguelogos[^"\']+|[^"\']*uefa[^"\']+\.(?:png|svg|webp))["\']', content, re.I)
        if m:
            url = m.group(1)
    if prefer_dark and "/leaguelogos/soccer/500/" in url:
        url = url.replace("/leaguelogos/soccer/500/", "/leaguelogos/soccer/500-dark/")
    return url

def main():
    with open("index.html", "r", encoding="utf-8") as f:
        index_html = f.read()

    head_m = re.search(r"<head[^>]*>(.*?)</head>", index_html, re.S | re.I)
    header_m = re.search(r"(<header\b[^>]*>.*?</header>)", index_html, re.S | re.I)
    footer_m = re.search(r"(<footer\b[^>]*>.*?</footer>)", index_html, re.S | re.I)
    body_tag_m = re.search(r"(<body[^>]*>)", index_html, re.I)

    head_inner = head_m.group(1) if head_m else ""
    header_html = header_m.group(1) if header_m else ""
    footer_html = footer_m.group(1) if footer_m else ""
    body_tag = body_tag_m.group(1) if body_tag_m else "<body>"

    head_inner = re.sub(
        r"<title>.*?</title>",
        "<title>Maç Özetleri - Şampiyonlar Ligi, Avrupa Ligi ve Konferans Ligi | Futbol Analiz AI</title>",
        head_inner,
        count=1,
        flags=re.S | re.I,
    )
    head_inner = re.sub(
        r'(<link[^>]+rel=["\']canonical["\'][^>]+href=["\'])[^"\']+(["\'])',
        r"\g<1>https://futbolanalizai.com/mac-ozetleri\g<2>",
        head_inner,
        flags=re.I,
    )
    head_inner = re.sub(r'\s*<script[^>]*adsbygoogle\.js[^>]*></script>\s*', '\n', head_inner, flags=re.I)
    if re.search(r'<meta[^>]+name=["\']robots["\']', head_inner, re.I):
        head_inner = re.sub(r'<meta[^>]+name=["\']robots["\'][^>]*>', '<meta name="robots" content="noindex, follow" />', head_inner, count=1, flags=re.I)
    else:
        head_inner += '\n  <meta name="robots" content="noindex, follow" />' 

    ucl_logo = extract_league_logo("ligler/uefa-champs-league.html", "https://a.espncdn.com/i/leaguelogos/soccer/500-dark/2.png", prefer_dark=True)
    uel_logo = extract_league_logo("ligler/uefa-europa-league.html", "https://a.espncdn.com/i/leaguelogos/soccer/500/2310.png")
    uecl_logo = extract_league_logo("ligler/uefa-europa-conference-league.html", "https://a.espncdn.com/i/leaguelogos/soccer/500/20296.png")

    page_html = f"""<!DOCTYPE html>
<html lang="tr">
<head>{head_inner}</head>
{body_tag}
  <h1 class="sr-only">Maç Özetleri - Şampiyonlar Ligi, Avrupa Ligi ve Konferans Ligi</h1>
  {header_html}

  <main class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
    <div class="mb-6">
      <h2 class="text-2xl sm:text-3xl font-bold tracking-tight">Maç Özetleri</h2>
      <p class="text-sm opacity-75 mt-1">TRT SPOR resmi 2026-2027 sezonu geniş maç özetleri</p>
    </div>

    <!-- 3 Turnuva Butonu -->
    <div class="mb-6">
      <div class="grid grid-cols-1 sm:grid-cols-3 gap-4" role="tablist" aria-label="Turnuva Seçimi">
        <button type="button" data-cat="ucl" class="cat-btn flex items-center justify-center gap-3 px-5 py-4 rounded-xl border border-white/15 bg-white/5 hover:bg-white/10 transition font-semibold text-sm sm:text-base cursor-pointer">
          <img src="{ucl_logo}" alt="Şampiyonlar Ligi" class="w-7 h-7 object-contain" />
          <span>Şampiyonlar Ligi</span>
        </button>
        <button type="button" data-cat="uel" class="cat-btn flex items-center justify-center gap-3 px-5 py-4 rounded-xl border border-white/15 bg-white/5 hover:bg-white/10 transition font-semibold text-sm sm:text-base cursor-pointer">
          <img src="{uel_logo}" alt="Avrupa Ligi" class="w-7 h-7 object-contain" />
          <span>Avrupa Ligi</span>
        </button>
        <button type="button" data-cat="uecl" class="cat-btn flex items-center justify-center gap-3 px-5 py-4 rounded-xl border border-white/15 bg-white/5 hover:bg-white/10 transition font-semibold text-sm sm:text-base cursor-pointer">
          <img src="{uecl_logo}" alt="Konferans Ligi" class="w-7 h-7 object-contain" />
          <span>Konferans Ligi</span>
        </button>
      </div>
    </div>

    <!-- Video Grid Alani -->
    <div id="ozet-meta" class="text-xs opacity-70 mb-4"></div>
    <div id="ozet-grid" class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6"></div>

    <!-- Daha Fazla Yukle Butonu -->
    <div id="load-more-wrap" class="mt-8 text-center hidden">
      <button id="load-more-btn" type="button" class="px-6 py-3 rounded-xl border border-white/15 bg-white/10 hover:bg-white/15 transition font-semibold text-sm cursor-pointer">
        Daha Fazla Özet Göster
      </button>
    </div>
  </main>

  {footer_html}

  <script>
    let ozetData = null;
    let activeCat = "ucl";
    let visibleCount = 12;
    const PAGE_SIZE = 12;

    function formatDateTR(isoStr) {{
      if (!isoStr) return "";
      const d = new Date(isoStr);
      if (isNaN(d.getTime())) return "";
      return d.toLocaleDateString("tr-TR", {{ day: "2-digit", month: "long", year: "numeric" }});
    }}

    function playVideo(wrapper) {{
      const videoId = wrapper.dataset.id;
      const safeTitle = wrapper.dataset.title;
      wrapper.innerHTML = `
        <iframe
          class="w-full h-full"
          src="https://www.youtube-nocookie.com/embed/${{videoId}}?autoplay=1&rel=0"
          title="${{safeTitle}}"
          frameborder="0"
          allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
          referrerpolicy="strict-origin-when-cross-origin"
          allowfullscreen>
        </iframe>
      `;
    }}

    function createCardHTML(v) {{
      const dateText = formatDateTR(v.published);
      const safeTitle = v.title.replace(/"/g, "'");
      return `
        <article class="rounded-xl overflow-hidden border border-white/10 bg-white/5 flex flex-col">
          <div class="relative w-full aspect-video bg-black group cursor-pointer" data-id="${{v.video_id}}" data-title="${{safeTitle}}" onclick="playVideo(this)">
            <img
              src="https://i.ytimg.com/vi/${{v.video_id}}/hqdefault.jpg"
              alt="${{safeTitle}}"
              loading="lazy"
              class="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300"
            />
            <div class="absolute inset-0 bg-black/30 group-hover:bg-black/15 transition flex items-center justify-center">
              <div class="w-14 h-10 rounded-xl bg-red-600 group-hover:bg-red-500 transition flex items-center justify-center shadow-lg">
                <svg class="w-6 h-6 text-white ml-0.5" fill="currentColor" viewBox="0 0 24 24">
                  <path d="M8 5v14l11-7z"/>
                </svg>
              </div>
            </div>
          </div>
          <div class="p-4 flex-1 flex flex-col justify-between">
            <h3 class="font-semibold text-sm sm:text-base leading-snug line-clamp-2">${{v.title}}</h3>
            ${{dateText ? `<span class="text-xs opacity-60 mt-3 block">${{dateText}}</span>` : ""}}
          </div>
        </article>
      `;
    }}

    function renderCategory(catKey, resetCount = true) {{
      activeCat = catKey;
      if (resetCount) visibleCount = PAGE_SIZE;

      document.querySelectorAll(".cat-btn").forEach(btn => {{
        const isActive = btn.dataset.cat === catKey;
        btn.classList.toggle("ring-2", isActive);
        btn.classList.toggle("ring-emerald-400", isActive);
        btn.classList.toggle("bg-white/15", isActive);
      }});

      const grid = document.getElementById("ozet-grid");
      const meta = document.getElementById("ozet-meta");
      const loadWrap = document.getElementById("load-more-wrap");
      const loadBtn = document.getElementById("load-more-btn");

      if (!ozetData || !ozetData.categories || !ozetData.categories[catKey]) {{
        grid.innerHTML = '<div class="col-span-full text-center py-12 opacity-70">Henüz maç özeti bulunamadı.</div>';
        loadWrap.classList.add("hidden");
        return;
      }}

      const cat = ozetData.categories[catKey];
      const videos = cat.videos || [];
      const shown = videos.slice(0, visibleCount);
      meta.textContent = `${{cat.name}} • Gösterilen: ${{shown.length}} / Toplam ${{videos.length}} maç özeti`;

      if (!videos.length) {{
        grid.innerHTML = '<div class="col-span-full text-center py-12 opacity-70">Bu turnuva için henüz maç özeti eklenmemiş.</div>';
        loadWrap.classList.add("hidden");
        return;
      }}

      grid.innerHTML = shown.map(createCardHTML).join("");

      if (visibleCount < videos.length) {{
        const kalan = videos.length - visibleCount;
        loadBtn.textContent = `Daha Fazla Özet Göster (${{kalan}} özet daha)`;
        loadWrap.classList.remove("hidden");
      }} else {{
        loadWrap.classList.add("hidden");
      }}
    }}

    document.querySelectorAll(".cat-btn").forEach(btn => {{
      btn.addEventListener("click", () => renderCategory(btn.dataset.cat, true));
    }});

    document.getElementById("load-more-btn").addEventListener("click", () => {{
      visibleCount += PAGE_SIZE;
      renderCategory(activeCat, false);
    }});

    fetch("mac_ozetleri.json?v=" + Date.now())
      .then(r => r.json())
      .then(data => {{
        ozetData = data;
        renderCategory("ucl", true);
      }})
      .catch(() => {{
        document.getElementById("ozet-grid").innerHTML =
          '<div class="col-span-full text-center py-12 opacity-70">Özet verileri yüklenemedi.</div>';
      }});
  </script>
</body>
</html>
"""

    with open("mac-ozetleri.html", "w", encoding="utf-8") as f:
        f.write(page_html)
    print("GUNCELLENDI: mac-ozetleri.html")

if __name__ == "__main__":
    main()
