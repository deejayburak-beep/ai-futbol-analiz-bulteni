import base64
import html
import json
import os
import random
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime

try:
    from nacl import encoding, public
except ImportError:
    os.system(f"{sys.executable} -m pip install -q pynacl")
    from nacl import encoding, public

STATE_FILE = os.environ.get("X_BOT_STATE_FILE", "x_bot_state.json")
BASE_URL = "https://futbolanalizai.com"
TAGS = "#İddaa #Bahis #Canlıbahis #MatchDataPro"
MAX_WEIGHTED_CHARS = 274

# TSİ (UTC+3) aktif yayın penceresi (gece yarısı boşuna atmaz)
TSI_START_HOUR = 10
TSI_END_HOUR = 22
MIN_INTERVAL_MINUTES = 195

MOJIBAKE_RE = re.compile(r"(\ufffd|\u00c3[\x80-\xbf]|\u00c4[\x80-\xbf]|\u00c5[\x80-\xbf]|[A-Za-z\u00c7\u011e\u0130\u00d6\u015e\u00dc\u00e7\u011f\u0131\u00f6\u015f\u00fc]\?[A-Za-z\u00c7\u011e\u0130\u00d6\u015e\u00dc\u00e7\u011f\u0131\u00f6\u015f\u00fc])")
URL_RE = re.compile(r"https?://\S+")


def clean_text(text: str) -> str:
    if not text:
        return ""
    text = html.unescape(str(text))
    text = re.sub(r"\s+", " ", text).strip()
    return text


def norm_sig_text(text: str) -> str:
    cleaned = clean_text(text).lower()
    cleaned = re.sub(r"[^\w\sçğıöşü]", "", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def is_corrupt(text: str) -> bool:
    return bool(MOJIBAKE_RE.search(text))


def x_weighted_len(text: str) -> int:
    urls = URL_RE.findall(text)
    rest = URL_RE.sub("", text)
    total = len(urls) * 23
    for ch in rest:
        total += 2 if ord(ch) > 0xFFFF else 1
    return total


def format_tweet(body: str, url: str) -> str:
    body = clean_text(body)
    footer = f"\n{url}\n{TAGS}"
    candidate = f"{body}{footer}"
    if x_weighted_len(candidate) <= MAX_WEIGHTED_CHARS:
        return candidate

    words = body.split(" ")
    while len(words) > 4:
        words.pop()
        trimmed = " ".join(words).rstrip(".,;:-") + "..."
        candidate = f"{trimmed}{footer}"
        if x_weighted_len(candidate) <= MAX_WEIGHTED_CHARS:
            return candidate
    return f"Analiz bülteni güncellendi.{footer}"


def load_json_safe(path: str, default):
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save_json_safe(path: str, data) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def in_tsi_window() -> bool:
    tsi_now = datetime.now(timezone.utc) + timedelta(hours=3)
    if tsi_now.hour < TSI_START_HOUR or tsi_now.hour > TSI_END_HOUR:
        return False
    if tsi_now.hour == TSI_END_HOUR and tsi_now.minute > 10:
        return False
    return True


def pick_unique_candidate(
    options: list[tuple[str, str, str]],
    recent_sigs: set[str],
    recent_texts: set[str],
) -> tuple[str, str, str] | None:
    random.shuffle(options)
    for sig, body, url in options:
        body_clean = clean_text(body)
        if not body_clean or is_corrupt(body_clean):
            continue
        if sig in recent_sigs:
            continue
        if norm_sig_text(body_clean) in recent_texts:
            continue
        tweet = format_tweet(body_clean, url)
        if not is_corrupt(tweet) and x_weighted_len(tweet) <= MAX_WEIGHTED_CHARS:
            return sig, body_clean, tweet
    return None


def build_category_tweet(cat: str, state: dict) -> tuple[str, str, str] | None:
    recent_sigs = set(state.get("recent_sigs", [])[-120:])
    recent_texts = {norm_sig_text(t) for t in state.get("recent_texts", [])[-80:] if t}

    bulten = load_json_safe("gunluk_bulten.json", [])
    nba_bulten = load_json_safe("nba/gunluk_nba.json", [])
    oran_arsiv = load_json_safe("sezon_oran_arsivi.json", {})
    tahmin_rapor = load_json_safe("tahmin_raporu.json", {})
    takim_ist = load_json_safe("takim_istatistikleri.json", {})
    canli = load_json_safe("canli_veri.json", {})

    aktif_bulten = [
        m for m in (bulten if isinstance(bulten, list) else [])
        if isinstance(m, dict) and str(m.get("durum") or "").lower() != "post"
    ]
    if not aktif_bulten and isinstance(bulten, list):
        aktif_bulten = [m for m in bulten if isinstance(m, dict)]

    sample_match = random.choice(aktif_bulten) if aktif_bulten else {}
    s_ev = clean_text(sample_match.get("ev_sahibi", ""))
    s_dep = clean_text(sample_match.get("deplasman", ""))
    s_lig = clean_text(sample_match.get("lig", ""))
    s_pair = f"{s_ev} - {s_dep}" if s_ev and s_dep else ""

    if cat == "futbol_bulteni" and aktif_bulten:
        count = len(aktif_bulten)
        ligler = sorted({clean_text(m.get("lig", "")) for m in aktif_bulten if m.get("lig")})
        lig_ozet = ", ".join(ligler[:3]) if ligler else "seçili ligler"
        vitrin = f" Öne çıkan: {s_pair}." if s_pair else ""
        openers = [
            ("fb_v1", f"📊 Günün futbol bülteni hazır: {count} maçta xG ve form analizi tamamlandı ({lig_ozet})."),
            ("fb_v2", f"⚽ {count} karşılaşmalık yapay zeka bülteni yayında!{vitrin} Gol beklentisi ve senaryolar:"),
            ("fb_v3", f"📋 Bugün {count} maç modelden geçti ({lig_ozet}). Detaylı xG karşılaştırmaları:"),
            ("fb_v4", f"🔎 Günün programında {count} maçın xG, KG ve 2.5 Üst olasılıkları güncellendi.{vitrin}"),
        ]
        options = [(f"{tag}:{count}:{s_pair}", text, f"{BASE_URL}/analizler") for tag, text in openers]
        return pick_unique_candidate(options, recent_sigs, recent_texts)

    if cat == "nba_bulteni" and isinstance(nba_bulten, list) and nba_bulten:
        valid_nba = [m for m in nba_bulten if isinstance(m, dict)]
        if valid_nba:
            count = len(valid_nba)
            options = []
            for mac in valid_nba[:6]:
                ev = clean_text(mac.get("ev_sahibi") or mac.get("ev") or "")
                dep = clean_text(mac.get("deplasman") or mac.get("dep") or "")
                eslesme = f" Öne çıkan: {ev} - {dep}." if ev and dep else ""
                templates = [
                    (f"nbab1:{count}:{ev}:{dep}", f"🏀 NBA bülteni yayında! Gecenin {count} maçı için tempo ve AI projeksiyonları hazır.{eslesme}"),
                    (f"nbab2:{count}:{ev}:{dep}", f"⛹️‍♂️ Parkede {count} NBA maçı analiz edildi.{eslesme} Sayı, form ve senaryo notları:"),
                    (f"nbab3:{count}:{ev}:{dep}", f"🔥 Gecenin NBA programında {count} karşılaşma modelden geçti.{eslesme} Takım verileri:"),
                ]
                for sig, body in templates:
                    options.append((sig, body, f"{BASE_URL}/nba/"))
            return pick_unique_candidate(options, recent_sigs, recent_texts)

    if cat == "nba_barem" and isinstance(nba_bulten, list) and nba_bulten:
        valid_nba = [m for m in nba_bulten if isinstance(m, dict)]
        options = []
        for mac in valid_nba[:6]:
            ev = clean_text(mac.get("ev_sahibi") or mac.get("ev") or "")
            dep = clean_text(mac.get("deplasman") or mac.get("dep") or "")
            eslesme = f"{ev} - {dep} öncesi " if ev and dep else ""
            templates = [
                (f"nbabarem1:{ev}:{dep}", f"📐 {eslesme}NBA Barem Asistanı ile sayı, ribaund ve asist çizgilerindeki sapmaları tara."),
                (f"nbabarem2:{ev}:{dep}", f"🎯 {eslesme}tempo ve maç içi ritme göre NBA barem projeksiyonlarını tek panelde incele:"),
            ]
            for sig, body in templates:
                options.append((sig, body, f"{BASE_URL}/nba/asistan"))
        return pick_unique_candidate(options, recent_sigs, recent_texts)

    if cat == "one_cikan_mac" and aktif_bulten:
        options = []
        for m in aktif_bulten[:25]:
            ev = clean_text(m.get("ev_sahibi", ""))
            dep = clean_text(m.get("deplasman", ""))
            lig = clean_text(m.get("lig", ""))
            if not (ev and dep):
                continue
            analiz = m.get("analiz") if isinstance(m.get("analiz"), dict) else {}
            h_xg = analiz.get("home_xg")
            a_xg = analiz.get("away_xg")
            xg_str = f" (xG {h_xg} - {a_xg})" if h_xg is not None and a_xg is not None else ""
            sig = f"match:{m.get('id', ev + dep)}"
            variants = [
                f"🔍 Günün radar maçı: {ev} - {dep}{xg_str} | {lig}. Model yorumu:",
                f"⚡ İstatistik merceği: {ev} - {dep}{xg_str} ({lig}). Form ve gol beklentisi analizi:",
                f"📌 {lig} vitrini: {ev} - {dep}{xg_str} karşılaşmasının yapay zeka senaryosu:",
            ]
            options.append((sig, random.choice(variants), f"{BASE_URL}/analizler"))
        return pick_unique_candidate(options, recent_sigs, recent_texts)

    if cat == "oran_analiz":
        toplam = oran_arsiv.get("toplam_mac") if isinstance(oran_arsiv, dict) else None
        detay = f" {toplam} maçlık arşivde" if toplam else " Sezon arşivinde"
        mac_ek = f" ({s_pair})" if s_pair else ""
        openers = [
            (f"oran1:{toplam}:{s_pair}", f"📈{detay} açılış-kapanış oran hareketlerini ve değer sapmalarını kontrol et{mac_ek}."),
            (f"oran2:{toplam}:{s_pair}", f"💹 Oran Analiz paneli güncel{mac_ek}: piyasa kırılımlarını ve istatistik farklarını gör."),
            (f"oran3:{toplam}:{s_pair}", f"🧮 Piyasa açılışından kapanışa oran değişimlerini{detay} tek ekranda karşılaştır."),
        ]
        options = [(sig, body, f"{BASE_URL}/oran-analiz") for sig, body in openers]
        return pick_unique_candidate(options, recent_sigs, recent_texts)

    if cat == "ai_asistan":
        deg = tahmin_rapor.get("degerlendirilen_mac_sayisi") if isinstance(tahmin_rapor, dict) else None
        ek = f" ({deg} maçlık veri)" if deg else ""
        mac_soru = f"{s_pair} maçı için " if s_pair else ""
        openers = [
            (f"ai1:{deg}:{s_pair}", f"🤖 {mac_soru}kararsız kaldığın eşleşmeyi AI Asistan'a sor{ek}; form ve xG özetini anında al."),
            (f"ai2:{deg}:{s_pair}", f"🧠 {mac_soru}maç öncesi hızlı kontrol: AI Asistan ile iki takımın güncel verilerini kıyasla."),
            (f"ai3:{deg}:{s_pair}", f"💬 {mac_soru}senaryo ve gol beklentisi sorgusunu AI Asistan üzerinde saniyeler içinde çalıştır{ek}:"),
        ]
        options = [(sig, body, f"{BASE_URL}/asistan") for sig, body in openers]
        return pick_unique_candidate(options, recent_sigs, recent_texts)

    if cat == "lig_takim_canli":
        options = []
        radar = canli.get("radar_sinyalleri") if isinstance(canli, dict) else None
        if isinstance(radar, list) and radar:
            for r in radar[:5]:
                if not isinstance(r, dict):
                    continue
                mac_adi = clean_text(r.get("mac") or r.get("match") or "")
                if mac_adi:
                    options.append((
                        f"canli:{mac_adi}",
                        f"📡 Canlı radar aktif: {mac_adi}. Anlık baskı endeksi ve canlı maç istatistikleri:",
                        f"{BASE_URL}/canli",
                    ))
        takimlar = takim_ist.get("takimlar") if isinstance(takim_ist, dict) else []
        t_sayi = len(takimlar) if isinstance(takimlar, list) else 462
        lig_ek = f" ({s_lig})" if s_lig else ""
        options.extend([
            (f"takim1:{t_sayi}:{s_lig}", f"🏟️ {t_sayi} takımın gol, form ve iç/dış saha istatistikleri tek merkezde{lig_ek}.", f"{BASE_URL}/takimlar"),
            (f"takim2:{t_sayi}:{s_lig}", f"📚 Lig ve takım veri tabanı güncel{lig_ek}: puan durumu ve saha metriklerini incele.", f"{BASE_URL}/takimlar"),
            (f"takim3:{t_sayi}:{s_pair}", f"📊 İç saha ve deplasman performans farklarını {t_sayi} takım sayfasında karşılaştır:", f"{BASE_URL}/takimlar"),
        ])
        return pick_unique_candidate(options, recent_sigs, recent_texts)

    if cat == "editor_masasi":
        editor_data = load_json_safe("editor_bulten.json", {})
        if isinstance(editor_data, dict):
            tarih = clean_text(str(editor_data.get("tarih") or editor_data.get("guncelleme") or ""))
            items = []
            for k in ("secimler", "tercihler", "maclar", "futbol", "nba", "kupon"):
                val = editor_data.get(k)
                if isinstance(val, list):
                    items.extend([x for x in val if isinstance(x, dict)])
            if not items:
                for val in editor_data.values():
                    if isinstance(val, list):
                        items.extend([x for x in val if isinstance(x, dict)])
            toplam = len(items)
            vitrin = ""
            if items:
                ilk = items[0]
                m_ad = clean_text(ilk.get("mac") or ilk.get("match") or "")
                if not m_ad:
                    ev = clean_text(ilk.get("ev_sahibi") or ilk.get("ev") or "")
                    dep = clean_text(ilk.get("deplasman") or ilk.get("dep") or "")
                    m_ad = f"{ev} - {dep}" if ev and dep else ""
                secim = clean_text(ilk.get("tercih") or ilk.get("secim") or ilk.get("tahmin") or "")
                if m_ad and secim:
                    vitrin = f" \u00d6ne \u00e7\u0131kan: {m_ad} ({secim})."
                elif m_ad:
                    vitrin = f" \u00d6ne \u00e7\u0131kan: {m_ad}."
            adet_str = f"{toplam} kar\u015f\u0131la\u015fmal\u0131k " if toplam else ""
            tarih_ek = f" ({tarih})" if tarih else ""
            openers = [
                (f"editor1:{tarih}:{toplam}", f"\u270d\ufe0f MatchDataPro & QuantCore ikili edit\u00f6r masas\u0131 yay\u0131nda{tarih_ek}! {adet_str}g\u00fcnl\u00fck tercihler:{vitrin}"),
                (f"editor2:{tarih}:{toplam}", f"\ud83d\udccb G\u00fcn\u00fcn ortak edit\u00f6r tercihleri haz\u0131r{tarih_ek}: saha analizi ve olas\u0131l\u0131k modelinin se\u00e7tikleri:{vitrin}"),
                (f"editor3:{tarih}:{toplam}", f"\u26a1 Edit\u00f6r Masas\u0131 g\u00fcncellendi{tarih_ek}: {adet_str}Futbol ve NBA tercihleri tek ekranda:"),
            ]
            options = [(sig, body, f"{BASE_URL}/editor") for sig, body in openers]
            return pick_unique_candidate(options, recent_sigs, recent_texts)

    return None


def update_github_secret(secret_name: str, secret_value: str) -> None:
    gh_pat = os.environ.get("GH_PAT", "").strip()
    repo = os.environ.get("GITHUB_REPOSITORY", "deejayburak-beep/ai-futbol-analiz-bulteni").strip()
    if not gh_pat or not secret_value:
        return
    headers = {
        "Authorization": f"Bearer {gh_pat}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "MatchDataPro-Bot",
    }
    pk_req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/actions/secrets/public-key",
        headers=headers,
    )
    with urllib.request.urlopen(pk_req, timeout=20) as resp:
        pk_data = json.loads(resp.read().decode("utf-8"))
    public_key = public.PublicKey(pk_data["key"].encode("utf-8"), encoding.Base64Encoder())
    encrypted = base64.b64encode(public.SealedBox(public_key).encrypt(secret_value.encode("utf-8"))).decode("utf-8")
    put_body = json.dumps({"encrypted_value": encrypted, "key_id": pk_data["key_id"]}).encode("utf-8")
    put_req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/actions/secrets/{secret_name}",
        data=put_body,
        headers={**headers, "Content-Type": "application/json"},
        method="PUT",
    )
    with urllib.request.urlopen(put_req, timeout=20) as resp:
        print(f"[OK] {secret_name} güncellendi (HTTP {resp.status}).")


def refresh_access_token() -> str:
    client_id = os.environ.get("X_CLIENT_ID", "").strip()
    client_secret = os.environ.get("X_CLIENT_SECRET", "").strip()
    refresh_token = os.environ.get("X_REFRESH_TOKEN", "").strip()
    if not (client_id and client_secret and refresh_token):
        raise RuntimeError("X OAuth 2.0 secret'ları eksik.")
    data = urllib.parse.urlencode({
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
        "client_id": client_id,
    }).encode("utf-8")
    basic = base64.b64encode(f"{client_id}:{client_secret}".encode("utf-8")).decode("utf-8")
    req = urllib.request.Request(
        "https://api.x.com/2/oauth2/token",
        data=data,
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "Authorization": f"Basic {basic}",
            "User-Agent": "MatchDataPro-Bot",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        tokens = json.loads(resp.read().decode("utf-8"))
    new_refresh = tokens.get("refresh_token")
    if new_refresh and new_refresh != refresh_token:
        update_github_secret("X_REFRESH_TOKEN", new_refresh)
    access_token = tokens.get("access_token", "")
    if not access_token:
        raise RuntimeError("access_token alınamadı.")
    return access_token


def post_tweet(access_token: str, text: str) -> dict:
    payload = json.dumps({"text": text}, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        "https://api.x.com/2/tweets",
        data=payload,
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": "MatchDataPro-Bot",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        return json.loads(resp.read().decode("utf-8"))


RSS_FILE = os.environ.get("X_BOT_RSS_FILE", "feed.xml")
MAX_RSS_ITEMS = 25


def update_rss_feed(rss_path: str, tweet_text: str, sig: str, cat: str) -> None:
    now_utc = datetime.now(timezone.utc)
    pub_date = format_datetime(now_utc)
    url_match = URL_RE.search(tweet_text)
    item_link = url_match.group(0) if url_match else BASE_URL
    guid_val = f"matchdatapro-{sig}-{now_utc.strftime('%Y%m%d%H%M')}"

    existing_items: list[dict] = []
    if os.path.exists(rss_path):
        try:
            tree = ET.parse(rss_path)
            for it in tree.findall("./channel/item"):
                existing_items.append({
                    "title": (it.findtext("title") or "").strip(),
                    "link": (it.findtext("link") or item_link).strip(),
                    "description": (it.findtext("description") or "").strip(),
                    "pubDate": (it.findtext("pubDate") or pub_date).strip(),
                    "guid": (it.findtext("guid") or "").strip(),
                    "category": (it.findtext("category") or "Analiz").strip(),
                })
        except Exception:
            existing_items = []

    new_item = {
        "title": tweet_text,
        "link": item_link,
        "description": tweet_text,
        "pubDate": pub_date,
        "guid": guid_val,
        "category": cat,
    }
    items = [new_item] + [x for x in existing_items if x.get("guid") != guid_val]
    items = items[:MAX_RSS_ITEMS]

    rss_el = ET.Element("rss", version="2.0")
    ch = ET.SubElement(rss_el, "channel")
    ET.SubElement(ch, "title").text = "MatchDataPro - AI Futbol & NBA Analiz Akisi"
    ET.SubElement(ch, "link").text = BASE_URL
    ET.SubElement(ch, "description").text = "Gunluk xG, oran analizi, NBA projeksiyonlari ve canli futbol bulteni."
    ET.SubElement(ch, "language").text = "tr"
    ET.SubElement(ch, "lastBuildDate").text = pub_date

    for it in items:
        item_el = ET.SubElement(ch, "item")
        ET.SubElement(item_el, "title").text = it["title"]
        ET.SubElement(item_el, "link").text = it["link"]
        ET.SubElement(item_el, "description").text = it["description"]
        ET.SubElement(item_el, "pubDate").text = it["pubDate"]
        guid_el = ET.SubElement(item_el, "guid", isPermaLink="false")
        guid_el.text = it["guid"]
        ET.SubElement(item_el, "category").text = it["category"]

    ET.indent(rss_el, space="  ")
    xml_bytes = ET.tostring(rss_el, encoding="utf-8", xml_declaration=True)
    with open(rss_path, "wb") as f:
        f.write(xml_bytes + b"\n")


def main() -> None:
    force = "--force" in sys.argv
    dry_run = "--dry-run" in sys.argv

    if not force and not dry_run and not in_tsi_window():
        print("[ATLANDI] TSİ yayın penceresi dışında (10:00-22:10).")
        return

    state = load_json_safe(STATE_FILE, {"recent_cats": [], "recent_sigs": [], "recent_texts": []})
    last_utc_str = state.get("last_tweet_utc")
    if not force and not dry_run and last_utc_str:
        try:
            last_dt = datetime.fromisoformat(last_utc_str)
            if last_dt.tzinfo is None:
                last_dt = last_dt.replace(tzinfo=timezone.utc)
            elapsed_min = (datetime.now(timezone.utc) - last_dt).total_seconds() / 60.0
            if elapsed_min < MIN_INTERVAL_MINUTES:
                print(f"[ATLANDI] Bekleme suresi dolmadi ({int(elapsed_min)}/{MIN_INTERVAL_MINUTES} dk).")
                return
        except Exception:
            pass
    recent_cats = list(state.get("recent_cats", []))

    categories = [
        "futbol_bulteni",
        "nba_bulteni",
        "nba_barem",
        "one_cikan_mac",
        "oran_analiz",
        "ai_asistan",
        "lig_takim_canli",
        "editor_masasi",
    ]
    primary = [c for c in categories if c not in recent_cats[-5:]]
    fallback = [c for c in categories if c not in primary]
    random.shuffle(primary)
    random.shuffle(fallback)
    ordered_candidates = primary + fallback

    chosen = None
    for cat in ordered_candidates:
        built = build_category_tweet(cat, state)
        if built:
            sig, body_clean, tweet_text = built
            chosen = (cat, sig, body_clean, tweet_text)
            break

    if not chosen:
        print("[ATLANDI] Tekrarsız ve uygun tweet üretilemedi.")
        return

    cat, sig, body_clean, tweet_text = chosen
    print(f"Kategori: {cat} | Ağırlık: {x_weighted_len(tweet_text)}/280\n{tweet_text}\n")

    if dry_run:
        print("[DRY-RUN] X'e gonderilmedi.")
        return

    recent_cats.append(cat)
    recent_sigs = list(state.get("recent_sigs", []))
    recent_sigs.append(sig)
    recent_texts = list(state.get("recent_texts", []))
    recent_texts.append(body_clean)

    if "--rss" in sys.argv:
        update_rss_feed(RSS_FILE, tweet_text, sig, cat)
        save_json_safe(STATE_FILE, {
            "recent_cats": recent_cats[-30:],
            "recent_sigs": recent_sigs[-120:],
            "recent_texts": recent_texts[-80:],
            "last_tweet_utc": datetime.now(timezone.utc).isoformat(),
            "mode": "rss",
        })
        print(f"[OK] RSS akisi guncellendi ({RSS_FILE}).")
        return

    try:
        token = refresh_access_token()
        res = post_tweet(token, tweet_text)
        tid = res.get("data", {}).get("id", "bilinmiyor")
        print(f"[OK] Tweet gönderildi. ID: {tid}")
        save_json_safe(STATE_FILE, {
            "recent_cats": recent_cats[-30:],
            "recent_sigs": recent_sigs[-120:],
            "recent_texts": recent_texts[-80:],
            "last_tweet_utc": datetime.now(timezone.utc).isoformat(),
        })
    except urllib.error.HTTPError as e:
        print(f"[HATA] X API HTTP {e.code}: {e.read().decode('utf-8', errors='replace')}")
        sys.exit(1)


if __name__ == "__main__":
    main()
