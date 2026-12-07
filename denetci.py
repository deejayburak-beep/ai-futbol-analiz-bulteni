import ast
import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", "mac-analiz-yedekler"}

findings = []


def add_finding(severity, category, file_rel, line_no, message):
    findings.append({
        "severity": severity,
        "category": category,
        "file": file_rel,
        "line": line_no,
        "message": message,
    })


def iter_project_files(exts):
    for r, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for fn in sorted(files):
            if os.path.splitext(fn)[1].lower() in exts:
                full = os.path.join(r, fn)
                yield full, os.path.relpath(full, ROOT)


# 1. Python dosyalarinda AST, tehlikeli cagrisi ve baglam kontrolu
for full, rel in iter_project_files({".py"}):
    if os.path.basename(full) == "denetci.py":
        continue
    try:
        src = open(full, "r", encoding="utf-8-sig").read()
        tree = ast.parse(src, filename=rel)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                name = ""
                if isinstance(node.func, ast.Name):
                    name = node.func.id
                elif isinstance(node.func, ast.Attribute):
                    name = node.func.attr
                if name in {"eval", "exec"}:
                    add_finding("KRITIK", "Guvenlik/Kod", rel, node.lineno, f"Dinamik '{name}(...)' cagrisi tespit edildi.")
                if name == "system" and isinstance(node.func, ast.Attribute) and getattr(node.func.value, "id", "") == "os":
                    add_finding("UYARI", "Guvenlik/Kod", rel, node.lineno, "os.system kullanimi yerine subprocess (shell=False) tercih edilmeli.")
    except SyntaxError as e:
        add_finding("KRITIK", "Kod Hatasi", rel, e.lineno or 0, f"Python sozdizimi hatasi: {e.msg}")

# 2. JSON dosyalarinda gecerlilik kontrolu
for full, rel in iter_project_files({".json"}):
    try:
        with open(full, "r", encoding="utf-8-sig") as f:
            json.load(f)
    except Exception as e:
        add_finding("KRITIK", "Veri/Baglam", rel, 0, f"Gecersiz JSON: {e}")

# 3. HTML dosyalarinda XSS, baglam, SEO ve yapisal kontrol
html_files = list(iter_project_files({".html"}))
for full, rel in html_files:
    lines = open(full, "r", encoding="utf-8-sig").read().splitlines()
    text = "\n".join(lines)

    for idx, line in enumerate(lines, 1):
        if "innerHTML" in line and "=" in line:
            rhs = line.split("=", 1)[1].strip()
            if rhs in {'""', "''", "``"} or "Tüm Ligler</option>" in rhs:
                continue
            exprs = re.findall(r"\$\{([^}]+)\}", rhs)
            unsafe_exprs = [
                ex.strip() for ex in exprs
                if not re.search(r"\b(esc|encodeURIComponent|Number|parseInt|parseFloat|String|Boolean|JSON\.stringify)\s*\(", ex)
                and not re.fullmatch(r"[0-9a-zA-Z_.+\-*/ ()?:]+", ex.strip())
            ]
            if unsafe_exprs:
                add_finding("UYARI", "XSS/Guvenlik", rel, idx, f"Kaçışsız dinamik ifade ({unsafe_exprs[0]}) innerHTML icinde.")

        if re.search(r"\b(eval|new Function)\b", line):
            add_finding("KRITIK", "XSS/Guvenlik", rel, idx, "Kod icinde eval veya new Function bulundu.")
        if 'target="_blank"' in line and "noopener" not in line:
            add_finding("UYARI", "Guvenlik", rel, idx, 'target="_blank" baglantida rel="noopener noreferrer" eksik.')
        if re.search(r"(AIza[0-9A-Za-z\-_]{35}|sk-[A-Za-z0-9]{20,})", line):
            add_finding("KRITIK", "Gizli Anahtar", rel, idx, "Kod icinde potansiyel API anahtari/token gorundu.")

    if "<noindex" in text.lower() or ('name="robots"' in text.lower() and "noindex" in text.lower()):
        add_finding("UYARI", "SEO/Baglam", rel, 0, "Sayfada noindex etiketi aktif gorunuyor.")
    if 'rel="canonical"' not in text.lower() and not os.path.basename(full).startswith("google"):
        add_finding("BILGI", "SEO/Baglam", rel, 0, "Canonical etiket tanimi bulunamadi.")

    if os.path.basename(full) == "asistan.html":
        if "getActiveBulletinItems" not in text:
            add_finding("KRITIK", "Baglam", rel, 0, "getActiveBulletinItems fonksiyonu eksik.")
        if "COUNTRY_POOL_RULES" not in text or "SPECIFIC_COMP_RULES" not in text:
            add_finding("UYARI", "Baglam", rel, 0, "Ulke/kupa dinamik filtre kurallari eksik.")

# 4. Canli site (www.futbolanalizai.com) HTTP ve guvenlik basligi kontrolu
live_url = "https://www.futbolanalizai.com/"
try:
    req = urllib.request.Request(live_url, headers={"User-Agent": "DenetciBot/1.0"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        hdrs = {k.lower(): v for k, v in resp.headers.items()}
        body = resp.read().decode("utf-8", errors="ignore")
        if resp.status != 200:
            add_finding("KRITIK", "Canli Site", live_url, 0, f"HTTP durum kodu {resp.status} dondu.")
        for h in ("content-security-policy", "x-frame-options", "x-content-type-options"):
            if h not in hdrs:
                add_finding("UYARI", "Guvenlik Basligi", live_url, 0, f"Eksik HTTP basligi: {h}")
        if "<title>" not in body.lower():
            add_finding("UYARI", "Canli Baglam", live_url, 0, "Canli yanitta <title> etiketi bulunamadi.")
except urllib.error.URLError as e:
    add_finding("BILGI", "Canli Site", live_url, 0, f"Canli siteye erisilemedi ({e.reason}) - cevrimdisi/ag kontrolu.")

ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
print("=" * 78)
print(f"BAGIMSIZ SITE, KOD VE BAGLAM DENETIM RAPORU | {ts}")
print("=" * 78)

kritik = [f for f in findings if f["severity"] == "KRITIK"]
uyari = [f for f in findings if f["severity"] == "UYARI"]
bilgi = [f for f in findings if f["severity"] == "BILGI"]

print(f"Ozet -> KRITIK: {len(kritik)} | UYARI: {len(uyari)} | BILGI: {len(bilgi)}")
print("-" * 78)

if not findings:
    print("Herhangi bir acik, kod hatasi veya baglam uyumsuzlugu bulunamadi.")
else:
    for f in kritik + uyari + bilgi:
        loc = f"{f['file']}:{f['line']}" if f["line"] else f["file"]
        print(f"[{f['severity']}] [{f['category']}] {loc} -> {f['message']}")
