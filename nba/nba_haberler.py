import pathlib
import hashlib
import html
import json
import os
import re
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_FILE = os.path.join(SCRIPT_DIR, "nba_haberler.json")

# Once gorselli dogrudan kaynaklar, sonra diger Turk kaynaklari icin Google News TR
FEEDS = [
    {
        "name": "Eurohoops",
        "url": "https://www.eurohoops.net/tr/feed/",
        "is_google": False,
    },
    {
        "name": "Basketfaul",
        "url": "https://basketfaul.com.tr/feed/",
        "is_google": False,
    },
    {
        "name": "Google News TR",
        "url": "https://news.google.com/rss/search?q=NBA+when:7d&hl=tr&gl=TR&ceid=TR:tr",
        "is_google": True,
    },
]

ALLOWED_SOURCES = {
    "eurohoops", "basketfaul", "basket dergisi", "mackolik", "mackolik.com",
    "trtspor", "trt spor", "ntvspor", "ntv spor", "ntv", "a spor", "aspor",
    "fotospor", "fotomaç", "fotomac", "fanatik", "sporx", "habertürk", "haberturk",
    "sabah", "hürriyet", "hurriyet", "milliyet", "cumhuriyet", "sözcü", "sozcu",
    "birgün gazetesi", "birgun gazetesi", "t24", "cnn türk", "cnn turk",
    "anadolu ajansı", "anadolu ajansi", "haberci tv", "haberton", "canlı gaste",
    "gerçek izmir", "beinsports", "bein sports", "s sport", "ssport", "tivibu spor",
    "yeni şafak", "akşam", "takvim", "vatan", "star", "haber7", "mynet", "ensonhaber",
}

NBA_REQUIRED_KEYWORDS = [
    "nba", "lakers", "celtics", "warriors", "bucks", "nuggets", "suns",
    "knicks", "76ers", "sixers", "clippers", "mavericks", "thunder",
    "cavaliers", "timberwolves", "rockets", "grizzlies", "spurs", "bulls",
    "hawks", "pacers", "pelicans", "raptors", "pistons", "hornets",
    "wizards", "blazers", "kings", "utah jazz", "miami heat", "orlando magic",
    "brooklyn nets", "lebron", "stephen curry", "jokic", "jokiç", "doncic",
    "donçiç", "antetokounmpo", "tatum", "kevin durant", "alperen", "şengün",
    "sengun", "adem bona", "wembanyama", "anthony edwards", "shai", "embiid",
    "devin booker", "lillard", "kyrie irving", "ja morant", "draymond green",
]

EXCLUDE_KEYWORDS = [
    "euroleague", "eurocup", "kadınlar", "kadinlar", "kızılyıldız", "kizilyildiz",
    "fenerbahçe", "fenerbahce", "galatasaray", "beşiktaş", "besiktas",
    "anadolu efes", "türkiye sigorta", "basketbol süper ligi", "bsl",
    "tango bourges", "partizan", "olympiacos", "panathinaikos", "real madrid",
    "barcelona", "bcl", "fiba europe", "türkiye kupası", "bilyoner",
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36",
    "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8",
}

CONTENT_NS = "{http://purl.org/rss/1.0/modules/content/}"
MEDIA_NS = "{http://search.yahoo.com/mrss/}"


SPAM_AD_KEYWORDS = (
    "misli", "nesine", "bilyoner", "tuttur", "iddaa", "olaybet", "bets10", "mobilbahis",
    "g?n?n t?yolar?", "gunun tuyolari", "bahis keyfi", "banko kupon", "canl? bahis",
    "canli bahis", "canl? yay?n ile misli", "canl? sohbet ile misli",
    "deneme bonusu", "yat?r?m bonusu", "yatirim bonusu", "sponsorlu",
    "advertorial", "ilan i?erik", "ilan icerik"
)

def is_spam_or_ad(title="", summary="", url="", image=""):
    blob = f"{title} {summary} {url} {image}".lower()
    return any(k in blob for k in SPAM_AD_KEYWORDS)


def strip_html(text: str) -> str:
    if not text:
        return ""
    cleaned = re.sub(r"<[^>]+>", " ", text)
    cleaned = html.unescape(cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def is_turkish_allowed_source(source: str) -> bool:
    if not source:
        return False
    if re.search(r"[\u4e00-\u9fff\u3040-\u30ff\u0400-\u04ff\u0600-\u06ff]", source):
        return False
    s = source.strip().lower()
    return any(allowed in s for allowed in ALLOWED_SOURCES)


def is_strict_nba(title: str, summary: str, categories: list) -> bool:
    cat_blob = " ".join(categories).lower()
    blob = f"{title} {summary} {cat_blob}".lower()
    if any(bad in blob for bad in EXCLUDE_KEYWORDS):
        return False
    if "nba" in cat_blob:
        return True
    return any(k in blob for k in NBA_REQUIRED_KEYWORDS)


def extract_image_from_item(item: ET.Element, raw_desc: str, raw_content: str) -> str:
    for tag in ("enclosure", f"{MEDIA_NS}content", f"{MEDIA_NS}thumbnail"):
        el = item.find(tag)
        if el is not None:
            url = (el.attrib.get("url") or "").strip()
            if url.startswith("http"):
                return url
    for html_chunk in (raw_content, raw_desc):
        if not html_chunk:
            continue
        m = re.search(r'<img[^>]+(?:data-src|src)=["\']([^"\']+)["\']', html_chunk, re.IGNORECASE)
        if m:
            img = html.unescape(m.group(1).strip())
            if img.startswith("http") and "pixel" not in img.lower():
                return img
    return ""


def fetch_og_image(url: str) -> str:
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=5) as resp:
            chunk = resp.read(150000).decode("utf-8", errors="ignore")
        m = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']', chunk, re.IGNORECASE)
        if not m:
            m = re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']', chunk, re.IGNORECASE)
        if m:
            img = html.unescape(m.group(1).strip())
            if img.startswith("http") and "googleusercontent.com" not in img and "news.google.com" not in img:
                return img
    except Exception:
        pass
    return ""


def parse_date(pub_date_str: str):
    if not pub_date_str:
        now = datetime.now(timezone.utc)
        return now.isoformat(), int(now.timestamp())
    try:
        dt = parsedate_to_datetime(pub_date_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat(), int(dt.timestamp())
    except Exception:
        now = datetime.now(timezone.utc)
        return now.isoformat(), int(now.timestamp())


def fetch_feed(feed: dict) -> list:
    req = urllib.request.Request(feed["url"], headers=HEADERS)
    with urllib.request.urlopen(req, timeout=15) as resp:
        xml_bytes = resp.read()
    root = ET.fromstring(xml_bytes)
    items = root.findall(".//item")
    articles = []
    for item in items:
        raw_title = (item.findtext("title") or "").strip()
        raw_link = (item.findtext("link") or "").strip()
        raw_desc = (item.findtext("description") or "").strip()
        raw_content = (item.findtext(f"{CONTENT_NS}encoded") or "").strip()
        raw_pub = (item.findtext("pubDate") or "").strip()
        raw_source = (item.findtext("source") or "").strip()
        categories = [(c.text or "").strip() for c in item.findall("category") if c.text]

        if feed["is_google"]:
            source = raw_source or feed["name"]
            if not is_turkish_allowed_source(source):
                continue
        else:
            source = feed["name"]

        title = strip_html(raw_title)
        summary = strip_html(raw_desc)
        if not title or not raw_link:
            continue

        if feed["is_google"] and " - " in title and raw_source:
            suffix = f" - {raw_source}"
            if title.endswith(suffix):
                title = title[: -len(suffix)].strip()

        if not is_strict_nba(title, summary, categories):
            continue
        if is_spam_or_ad(title, summary, raw_link):
            continue

        norm_sum = re.sub(r"\W+", "", summary.lower())
        norm_tit = re.sub(r"\W+", "", title.lower())
        norm_src = re.sub(r"\W+", "", source.lower())
        if norm_sum == norm_tit or norm_sum == norm_src or norm_sum == norm_tit + norm_src:
            summary = ""
        elif summary.lower().startswith(title.lower()):
            summary = summary[len(title):].lstrip(" -–:|.")

        pub_iso, ts = parse_date(raw_pub)
        art_id = int(hashlib.md5(raw_link.encode("utf-8")).hexdigest()[:10], 16)
        img = "" if feed["is_google"] else extract_image_from_item(item, raw_desc, raw_content)

        articles.append({
            "id": art_id,
            "title": title,
            "summary": summary[:280],
            "category": "nba",
            "category_label": "NBA",
            "image": img,
            "source": source,
            "url": raw_link,
            "published_at": pub_iso,
            "timestamp": ts,
        })
    return articles



def build_nba_radar_articles(now_iso, now_ts):
    nba_json = pathlib.Path(__file__).resolve().parent / "gunluk_nba.json"
    if not nba_json.exists():
        return []
    try:
        data = json.loads(nba_json.read_text(encoding="utf-8"))
    except Exception:
        return []
    maclar = data.get("maclar") if isinstance(data, dict) else []
    if not isinstance(maclar, list):
        return []

    radar = []
    for idx, m in enumerate(maclar):
        if not isinstance(m, dict):
            continue
        ev = str(m.get("ev_sahibi") or "").strip()
        dep = str(m.get("deplasman") or "").strip()
        proj = m.get("projeksiyon") if isinstance(m.get("projeksiyon"), dict) else {}
        if not ev or not dep or not proj:
            continue
        tot = proj.get("beklenen_toplam")
        ust_p = proj.get("ust_olasilik")
        barem = proj.get("total_barem")
        win_p = proj.get("ev_galibiyet_olasilik")
        ev_m = m.get("ev_metrik") if isinstance(m.get("ev_metrik"), dict) else {}
        dep_m = m.get("dep_metrik") if isinstance(m.get("dep_metrik"), dict) else {}

        def fmt_inj(arr):
            if not isinstance(arr, list):
                return []
            out = []
            for x in arr[:6]:
                if not isinstance(x, dict):
                    continue
                nm = str(x.get("oyuncu") or "").strip()
                st = str(x.get("durum") or "").strip()
                ppg = x.get("ppg")
                if nm:
                    lbl = f"{nm} ({st}" + (f" • {ppg} PPG)" if ppg is not None else ")")
                    out.append(lbl)
            return out

        score = 0
        parts = []
        if isinstance(tot, (int, float)) and tot >= 234:
            score += 2
            parts.append(f"Beklenen toplam {float(tot):.1f} say\u0131")
        if isinstance(ust_p, (int, float)) and isinstance(barem, (int, float)) and ust_p >= 65:
            score += 2
            parts.append(f"{float(barem):.1f} barem \u00dcst olas\u0131l\u0131\u011f\u0131 %{float(ust_p):.1f}")
        if isinstance(win_p, (int, float)) and (win_p >= 72 or win_p <= 28):
            score += 1
            parts.append(f"Ev galibiyet olas\u0131l\u0131\u011f\u0131 %{float(win_p):.1f}")

        if score < 2 or not parts:
            continue

        ai_not = str(m.get("ai_yorum") or proj.get("yorum") or "").strip()
        radar.append((score, {
            "id": int(hashlib.md5(f"nba_radar_{m.get('id', idx)}".encode("utf-8")).hexdigest()[:10], 16),
            "title": f"NBA Analiz Radar\u0131: {ev} - {dep}",
            "summary": f"Do\u011frulanm\u0131\u015f model projeksiyonu: {', '.join(parts)}.",
            "category": "nba",
            "category_label": "NBA",
            "image": m.get("ev_logo") or "/nba/assets/nba-logo.png",
            "source": "NBA Model Radar\u0131",
            "url": "#nba-mac-analiz",
            "is_radar": True,
            "match_analysis": {
                "ev": ev,
                "dep": dep,
                "ev_logo": str(m.get("ev_logo") or ev_m.get("logo") or "").strip(),
                "dep_logo": str(m.get("dep_logo") or dep_m.get("logo") or "").strip(),
                "ev_kisaltma": str(m.get("ev_kisaltma") or ev_m.get("kisaltma") or "").strip(),
                "dep_kisaltma": str(m.get("dep_kisaltma") or dep_m.get("kisaltma") or "").strip(),
                "ev_record": str(ev_m.get("record") or "").strip(),
                "dep_record": str(dep_m.get("record") or "").strip(),
                "tarih_saat": str(m.get("durum") or m.get("tarih") or "").strip(),
                "ev_beklenen": proj.get("beklenen_ev") or proj.get("ev_beklenen_sayi"),
                "dep_beklenen": proj.get("beklenen_dep") or proj.get("dep_beklenen_sayi"),
                "beklenen_toplam": tot,
                "total_barem": barem,
                "ust_olasilik": ust_p,
                "alt_olasilik": proj.get("alt_olasilik"),
                "ev_galibiyet_olasilik": win_p,
                "dep_galibiyet_olasilik": proj.get("dep_galibiyet_olasilik") or (round(100.0 - float(win_p), 1) if isinstance(win_p, (int, float)) else None),
                "handikap": proj.get("handikap") or proj.get("spread"),
                "handikap_olasilik": proj.get("handikap_olasilik") or proj.get("spread_olasilik"),
                "ev_pace": ev_m.get("pace"),
                "dep_pace": dep_m.get("pace"),
                "ev_ortg": ev_m.get("ortg"),
                "dep_ortg": dep_m.get("ortg"),
                "ev_drtg": ev_m.get("drtg"),
                "dep_drtg": dep_m.get("drtg"),
                "ev_net_rtg": ev_m.get("net_rtg"),
                "dep_net_rtg": dep_m.get("net_rtg"),
                "ev_efg": ev_m.get("efg_pct"),
                "dep_efg": dep_m.get("efg_pct"),
                "ev_sakatlik": fmt_inj(m.get("ev_sakatlik")),
                "dep_sakatlik": fmt_inj(m.get("dep_sakatlik")),
                "sinyaller": parts,
                "ai_yorum": ai_not,
            },
            "published_at": now_iso,
            "timestamp": now_ts - idx,
        }))

    radar.sort(key=lambda x: (-x[0], x[1]["title"]))
    return [item for _, item in radar[:4]]

def main():
    all_articles = []
    seen_titles = {}
    seen_urls = set()

    for feed in FEEDS:
        try:
            fetched = fetch_feed(feed)
            print(f"[OK] {feed['name']}: {len(fetched)} NBA haberi alindi.")
            for a in fetched:
                norm_title = re.sub(r"\W+", "", a["title"].lower())[:60]
                if a["url"] in seen_urls:
                    continue
                if norm_title in seen_titles:
                    # Mevcut kayitta gorsel yoksa ama yenisinde varsa gorseli koru
                    existing = seen_titles[norm_title]
                    if not existing["image"] and a["image"]:
                        existing["image"] = a["image"]
                    continue
                seen_urls.add(a["url"])
                seen_titles[norm_title] = a
                all_articles.append(a)
        except Exception as exc:
            print(f"[HATA] {feed['name']}: {exc}")

    all_articles.sort(key=lambda x: x["timestamp"], reverse=True)
    all_articles = all_articles[:40]

    # Sadece gorseli eksik olan linkler icin paralel og:image dene
    missing_img = [a for a in all_articles if not a["image"]]
    if missing_img:
        with ThreadPoolExecutor(max_workers=8) as ex:
            future_map = {ex.submit(fetch_og_image, a["url"]): a for a in missing_img}
            for fut in as_completed(future_map):
                art = future_map[fut]
                img = fut.result()
                if img:
                    art["image"] = img

    img_ok = sum(1 for a in all_articles if a["image"])
    now_dt_nba = datetime.now(timezone.utc)
    nba_radar = build_nba_radar_articles(now_dt_nba.isoformat(), int(now_dt_nba.timestamp()))
    if nba_radar:
        all_articles = (nba_radar + all_articles)[:40]

    payload = {
        "updated_at": now_dt_nba.isoformat(),
        "total": len(all_articles),
        "articles": all_articles,
    }
    with open(OUT_FILE, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print(f"[TAMAM] {len(all_articles)} NBA haberi yazildi ({img_ok} gorselli) -> {OUT_FILE}")


if __name__ == "__main__":
    main()