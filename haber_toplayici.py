import json
import re
import html
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

RSS_SOURCES = [
    {"name": "Anadolu Ajansı Spor", "url": "https://www.aa.com.tr/tr/rss/default?cat=spor"},
    {"name": "Sabah Spor", "url": "https://www.sabah.com.tr/rss/spor.xml"},
    {"name": "Fotomaç", "url": "https://www.fotomac.com.tr/rss/son24saat.xml"},
    {"name": "Haber7 Spor", "url": "https://sondakika.haber7.com/spor.rss"},
    {"name": "Sporx", "url": "https://www.sporx.com/rss/futbol.xml"},
]

FALLBACK_IMAGES = {
    "superlig": [
        "https://images.unsplash.com/photo-1574629810360-7efbbe195018?auto=format&fit=crop&w=800&q=80",
        "https://images.unsplash.com/photo-1508098682722-e99c43a406b2?auto=format&fit=crop&w=800&q=80"
    ],
    "kadro": [
        "https://images.unsplash.com/photo-1518604666860-9ed391f76460?auto=format&fit=crop&w=800&q=80",
        "https://images.unsplash.com/photo-1522778119026-d647f0596c20?auto=format&fit=crop&w=800&q=80"
    ],
    "avrupa": [
        "https://images.unsplash.com/photo-1522778526097-ce0a22ceb253?auto=format&fit=crop&w=800&q=80",
        "https://images.unsplash.com/photo-1431324155629-1a6deb1dec8d?auto=format&fit=crop&w=800&q=80"
    ],
    "transfer": [
        "https://images.unsplash.com/photo-1579952363873-27f3bade9f55?auto=format&fit=crop&w=800&q=80",
        "https://images.unsplash.com/photo-1560272564-c83b66b1ad12?auto=format&fit=crop&w=800&q=80"
    ],
    "diger": [
        "https://images.unsplash.com/photo-1546519638-68e109498ffc?auto=format&fit=crop&w=800&q=80",
        "https://images.unsplash.com/photo-1612872087720-bb876e2e67d1?auto=format&fit=crop&w=800&q=80"
    ]
}

TEAM_TAGS = [
    ("Galatasaray", ["galatasaray"]),
    ("Fenerbahçe", ["fenerbahce", "fenerbahçe"]),
    ("Beşiktaş", ["besiktas", "beşiktaş"]),
    ("Trabzonspor", ["trabzonspor"]),
    ("Başakşehir", ["basaksehir", "başakşehir"]),
    ("Samsunspor", ["samsunspor"]),
    ("Göztepe", ["goztepe", "göztepe"]),
    ("A Milli Takım", ["milli takim", "milli takım", "montella", "ay-yıldız"]),
    ("Real Madrid", ["real madrid"]),
    ("Barcelona", ["barcelona"]),
    ("Manchester City", ["manchester city"]),
    ("Liverpool", ["liverpool"]),
    ("Arsenal", ["arsenal"]),
    ("Bayern Münih", ["bayern"]),
]

def clean_html(raw_text):
    if not raw_text:
        return ""
    text = html.unescape(str(raw_text))
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text

def extract_image(item):
    enc = item.find("enclosure")
    if enc is not None and enc.attrib.get("url"):
        u = enc.attrib["url"].strip()
        if u.startswith("http"):
            return u
    for elem in item.iter():
        tag = elem.tag.lower()
        if tag.endswith("content") or tag.endswith("thumbnail"):
            u = elem.attrib.get("url", "").strip()
            if u.startswith("http") and any(ext in u.lower() for ext in [".jpg", ".jpeg", ".png", ".webp", "image", "img", "haber"]):
                return u
    full_xml_text = ET.tostring(item, encoding="unicode")
    m = re.search(r'<img[^>]+src=["\'](https?://[^"\']+)["\']', html.unescape(full_xml_text), re.I)
    if m:
        return m.group(1).strip()
    return ""

def classify_news(title, summary):
    blob = f"{title} {summary}".lower()
    if any(k in blob for k in ["euroleague", "basketbol", "nba", "anadolu efes", "fenerbahçe beko", "beşiktaş fuzul", "voleybol", "sultanlar ligi", "efeler ligi", "tenis", "formula 1", "f1", "olimpiyat", "güreş", "boks", "atletizm"]):
        return "diger", "Basketbol & Diğer Sporlar"
    if any(k in blob for k in ["sakat", "ameliyat", "kadro dışı", "cezalı", "sarı kart", "kırmızı kart", "mr çekildi", "tedavi", "eksik"]):
        return "kadro", "Sakatlık, Ceza & Kadro"
    if any(k in blob for k in ["transfer", "bonservis", "sözleşme", "imza", "kiralık", "teknik direktör", "istifa", "görevden", "teklif"]):
        return "transfer", "Transfer & Teknik Direktör"
    if any(k in blob for k in ["şampiyonlar ligi", "avrupa ligi", "konferans ligi", "premier lig", "laliga", "serie a", "bundesliga", "real madrid", "barcelona", "liverpool", "arsenal", "bayern"]):
        return "avrupa", "Avrupa & Dünya Futbolu"
    return "superlig", "Süper Lig & Milli Takım"

def detect_teams(title, summary, cat_key):
    if cat_key == "diger":
        return []
    blob = f"{title} {summary}".lower()
    found = []
    for label, keys in TEAM_TAGS:
        if any(k in blob for k in keys):
            found.append(label)
    return found[:3]

def parse_pub_date(date_str):
    if not date_str:
        return datetime.now(timezone.utc)
    try:
        dt = parsedate_to_datetime(date_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return datetime.now(timezone.utc)

def fetch_feed(src):
    items = []
    req = urllib.request.Request(
        src["url"],
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) FutbolAnalizAI/1.0"}
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            xml_bytes = resp.read()
        root = ET.fromstring(xml_bytes)
        for idx, item in enumerate(root.findall(".//item")[:30]):
            title = clean_html(item.findtext("title"))
            link = clean_html(item.findtext("link"))
            desc = clean_html(item.findtext("description"))
            pub_raw = clean_html(item.findtext("pubDate"))
            if not title or len(title) < 12:
                continue
            if len(desc) > 200:
                desc = desc[:197].rsplit(" ", 1)[0] + "..."
            cat_key, cat_label = classify_news(title, desc)
            img_url = extract_image(item)
            if not img_url:
                pool = FALLBACK_IMAGES.get(cat_key, FALLBACK_IMAGES["superlig"])
                img_url = pool[idx % len(pool)]
            teams = detect_teams(title, desc, cat_key)
            dt = parse_pub_date(pub_raw)
            items.append({
                "id": abs(hash(title)) % 10**10,
                "title": title,
                "summary": desc or "Karşılaşma öncesi kadro durumu, istatistiksel yansımalar ve güncel spor gelişmeleri.",
                "category": cat_key,
                "category_label": cat_label,
                "image": img_url,
                "teams": teams,
                "source": src["name"],
                "url": link,
                "published_at": dt.isoformat(),
                "timestamp": int(dt.timestamp())
            })
    except Exception as e:
        print(f"[UYARI] {src['name']} okunamadi: {e}")
    return items

def main():
    all_news = []
    seen_titles = set()
    for src in RSS_SOURCES:
        fetched = fetch_feed(src)
        print(f"[OK] {src['name']}: {len(fetched)} spor haberi alindi")
        for n in fetched:
            norm_t = re.sub(r"\W+", "", n["title"].lower())[:45]
            if norm_t in seen_titles:
                continue
            seen_titles.add(norm_t)
            all_news.append(n)

    all_news.sort(key=lambda x: x["timestamp"], reverse=True)
    payload = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "total": len(all_news),
        "articles": all_news[:45]
    }
    with open("haberler.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print(f"\nToplam {len(payload['articles'])} spor haberi gorselleriyle kaydedildi.")

if __name__ == "__main__":
    main()