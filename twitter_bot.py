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
from datetime import datetime, timedelta, timezone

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

MOJIBAKE_RE = re.compile(r"(\ufffd|Ã[\x80-\xbf]|Ä[\x80-\xbf]|Å[\x80-\xbf]|[A-Za-zÇĞİÖŞÜçğıöşü]\?[A-Za-zÇĞİÖŞÜçğıöşü])")
URL_RE = re.compile(r"https?://\S+")


def clean_text(text: str) -> str:
    if not text:
        return ""
    text = html.unescape(str(text))
    text = re.sub(r"\s+", " ", text).strip()
    return text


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


def build_category_tweet(cat: str, state: dict) -> tuple[str, str] | None:
    recent_sigs = set(state.get("recent_sigs", [])[-40:])
    bulten = load_json_safe("gunluk_bulten.json", [])
    nba_bulten = load_json_safe("nba/gunluk_nba.json", [])
    oran_arsiv = load_json_safe("sezon_oran_arsivi.json", {})
    tahmin_rapor = load_json_safe("tahmin_raporu.json", {})
    takim_ist = load_json_safe("takim_istatistikleri.json", {})
    canli = load_json_safe("canli_veri.json", {})

    if cat == "futbol_bulteni" and isinstance(bulten, list) and bulten:
        aktif_bulten = [m for m in bulten if isinstance(m, dict) and str(m.get("durum") or "").lower() != "post"]
        if not aktif_bulten:
            aktif_bulten = bulten
        count = len(aktif_bulten)
        ligler = sorted({clean_text(m.get("lig", "")) for m in aktif_bulten if m.get("lig")})
        lig_ozet = ", ".join(ligler[:3]) if ligler else "seçili ligler"
        openers = [
            f"📊 Günün futbol bülteni hazır: {count} maçta xG ve form analizi tamamlandı ({lig_ozet}).",
            f"⚽ {count} karşılaşmalık yapay zeka bülteni yayında! Form, gol beklentisi ve senaryolar tek ekranda.",
            f"📋 Bugün {count} maç modelden geçti. Detaylı xG karşılaştırmaları ve bülten notları:",
        ]
        body = random.choice(openers)
        sig = f"fb:{count}:{lig_ozet}"
        return sig, format_tweet(body, f"{BASE_URL}/analizler.html")

    if cat == "nba_bulteni" and isinstance(nba_bulten, list) and nba_bulten:
        count = len(nba_bulten)
        mac = nba_bulten[0] if isinstance(nba_bulten[0], dict) else {}
        ev = clean_text(mac.get("ev_sahibi") or mac.get("ev") or "")
        dep = clean_text(mac.get("deplasman") or mac.get("dep") or "")
        eslesme = f" Öne çıkan: {ev} - {dep}." if ev and dep else ""
        openers = [
            f"🏀 NBA bülteni yayında! Gecenin {count} maçı için tempo ve AI projeksiyonları hazır.{eslesme}",
            f"⛹️‍♂️ Parkede {count} NBA maçı analiz edildi. Sayı, form ve senaryo notları:{eslesme}",
        ]
        body = random.choice(openers)
        sig = f"nbab:{count}:{ev}:{dep}"
        return sig, format_tweet(body, f"{BASE_URL}/nba/")

    if cat == "nba_barem" and isinstance(nba_bulten, list) and nba_bulten:
        openers = [
            "📐 NBA Barem Asistanı ile sayı, ribaund ve asist çizgilerindeki sapmaları tara.",
            "🎯 Tempo ve maç içi ritme göre NBA barem analizlerini tek panelde incele:",
        ]
        body = random.choice(openers)
        sig = f"nbabarem:{len(nba_bulten)}"
        return sig, format_tweet(body, f"{BASE_URL}/nba/asistan.html")

    if cat == "one_cikan_mac" and isinstance(bulten, list) and bulten:
        pool = [m for m in bulten if isinstance(m, dict) and m.get("ev_sahibi") and m.get("deplasman")]
        random.shuffle(pool)
        for m in pool[:10]:
            ev = clean_text(m.get("ev_sahibi", ""))
            dep = clean_text(m.get("deplasman", ""))
            lig = clean_text(m.get("lig", ""))
            analiz = m.get("analiz") if isinstance(m.get("analiz"), dict) else {}
            h_xg = analiz.get("home_xg")
            a_xg = analiz.get("away_xg")
            xg_str = f" (xG {h_xg} - {a_xg})" if h_xg is not None and a_xg is not None else ""
            sig = f"match:{m.get('id', ev + dep)}"
            if sig in recent_sigs:
                continue
            body = f"🔍 Günün radar maçı: {ev} - {dep}{xg_str} | {lig}. Model yorumu:"
            return sig, format_tweet(body, f"{BASE_URL}/analizler.html")

    if cat == "oran_analiz":
        toplam = oran_arsiv.get("toplam_mac") if isinstance(oran_arsiv, dict) else None
        detay = f" {toplam} maçlık arşivde" if toplam else " Sezon arşivinde"
        openers = [
            f"📈{detay} açılış-kapanış oran hareketlerini ve değer sapmalarını kontrol et.",
            f"💹 Oran Analiz paneli güncel: piyasa kırılımlarını ve istatistik farklarını gör.",
        ]
        body = random.choice(openers)
        sig = f"oran:{toplam}"
        return sig, format_tweet(body, f"{BASE_URL}/oran-analiz.html")

    if cat == "ai_asistan":
        deg = tahmin_rapor.get("degerlendirilen_mac_sayisi") if isinstance(tahmin_rapor, dict) else None
        ek = f" ({deg} maçlık kayıt)" if deg else ""
        openers = [
            f"🤖 Kararsız kaldığın maçı AI Asistan'a sor{ek}; form ve xG özetini anında al.",
            f"🧠 Maç öncesi hızlı kontrol: AI Asistan ile iki takımın verilerini kıyasla.",
        ]
        body = random.choice(openers)
        sig = f"ai:{deg}"
        return sig, format_tweet(body, f"{BASE_URL}/asistan.html")

    if cat == "lig_takim_canli":
        radar = canli.get("radar_sinyalleri") if isinstance(canli, dict) else None
        if isinstance(radar, list) and radar:
            r0 = radar[0] if isinstance(radar[0], dict) else {}
            mac_adi = clean_text(r0.get("mac") or r0.get("match") or "")
            sig = f"canli:{mac_adi}"
            body = f"📡 Canlı radar aktif{': ' + mac_adi if mac_adi else ''}. Anlık baskı ve istatistikler:"
            return sig, format_tweet(body, f"{BASE_URL}/canli.html")

        takimlar = takim_ist.get("takimlar") if isinstance(takim_ist, dict) else []
        t_sayi = len(takimlar) if isinstance(takimlar, list) else 462
        openers = [
            f"🏟️ {t_sayi} takımın gol, form ve iç/dış saha istatistikleri tek merkezde.",
            f"📚 Lig ve takım veri tabanı güncel: puan durumu ve saha metriklerini incele.",
        ]
        body = random.choice(openers)
        sig = f"takim:{t_sayi}"
        return sig, format_tweet(body, f"{BASE_URL}/takimlar.html")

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


from email.utils import format_datetime
import xml.etree.ElementTree as ET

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

    state = load_json_safe(STATE_FILE, {"recent_cats": [], "recent_sigs": []})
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
    ]
    # Son 5 kategoriden farklı olanları öncele
    candidates = [c for c in categories if c not in recent_cats[-5:]] or categories
    random.shuffle(candidates)

    chosen = None
    for cat in candidates:
        built = build_category_tweet(cat, state)
        if built:
            sig, tweet_text = built
            if not is_corrupt(tweet_text) and x_weighted_len(tweet_text) <= MAX_WEIGHTED_CHARS:
                chosen = (cat, sig, tweet_text)
                break

    if not chosen:
        print("[ATLANDI] Temiz ve uygun tweet üretilemedi.")
        return

    cat, sig, tweet_text = chosen
    print(f"Kategori: {cat} | Ağırlık: {x_weighted_len(tweet_text)}/280\n{tweet_text}\n")

    if dry_run:
        print("[DRY-RUN] X'e gonderilmedi.")
        return

    if "--rss" in sys.argv:
        update_rss_feed(RSS_FILE, tweet_text, sig, cat)
        recent_cats.append(cat)
        recent_sigs = state.get("recent_sigs", [])
        recent_sigs.append(sig)
        save_json_safe(STATE_FILE, {
            "recent_cats": recent_cats[-30:],
            "recent_sigs": recent_sigs[-100:],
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
        recent_cats.append(cat)
        recent_sigs = state.get("recent_sigs", [])
        recent_sigs.append(sig)
        save_json_safe(STATE_FILE, {
            "recent_cats": recent_cats[-30:],
            "recent_sigs": recent_sigs[-100:],
            "last_tweet_utc": datetime.now(timezone.utc).isoformat(),
        })
    except urllib.error.HTTPError as e:
        print(f"[HATA] X API HTTP {e.code}: {e.read().decode('utf-8', errors='replace')}")
        sys.exit(1)


if __name__ == "__main__":
    main()
