import base64
import json
import os
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

SITE_CANDIDATES = [
    "https://futbolanalizai.com/",
    "sc-domain:futbolanalizai.com",
]
SITEMAP_URL = "https://futbolanalizai.com/sitemap.xml"


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def get_access_token(sa_info: dict) -> str:
    now = int(time.time())
    header = _b64url(json.dumps({"alg": "RS256", "typ": "JWT"}).encode("utf-8"))
    payload = _b64url(
        json.dumps(
            {
                "iss": sa_info["client_email"],
                "scope": "https://www.googleapis.com/auth/webmasters",
                "aud": "https://oauth2.googleapis.com/token",
                "iat": now,
                "exp": now + 3600,
            }
        ).encode("utf-8")
    )
    signing_input = f"{header}.{payload}".encode("ascii")

    with tempfile.NamedTemporaryFile("w", suffix=".pem", delete=False, encoding="utf-8") as kf:
        kf.write(sa_info["private_key"])
        key_path = kf.name

    try:
        sig = subprocess.check_output(
            ["openssl", "dgst", "-sha256", "-sign", key_path],
            input=signing_input,
        )
    finally:
        try:
            os.remove(key_path)
        except OSError:
            pass

    jwt_token = f"{header}.{payload}.{_b64url(sig)}"
    body = urllib.parse.urlencode(
        {
            "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
            "assertion": jwt_token,
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        "https://oauth2.googleapis.com/token",
        data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        token_data = json.loads(resp.read().decode("utf-8"))
    return token_data["access_token"]


def main() -> None:
    raw_sa = (os.environ.get("GSC_SERVICE_ACCOUNT_JSON") or "").strip()
    if not raw_sa:
        print("[Sitemap Bildirim] GSC_SERVICE_ACCOUNT_JSON tanimli degil; sitemap.xml dosyasi guncellendi, API bildirimi atlandi.")
        return

    try:
        sa_info = json.loads(raw_sa)
        token = get_access_token(sa_info)
    except Exception as exc:
        print(f"[Sitemap Bildirim] Token alinamadi: {exc}")
        return

    encoded_feed = urllib.parse.quote(SITEMAP_URL, safe="")
    for site_prop in SITE_CANDIDATES:
        encoded_site = urllib.parse.quote(site_prop, safe="")
        endpoint = f"https://www.googleapis.com/webmasters/v3/sites/{encoded_site}/sitemaps/{encoded_feed}"
        req = urllib.request.Request(
            endpoint,
            data=b"",
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Length": "0",
            },
            method="PUT",
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                print(f"[Sitemap Bildirim] Basarili ({site_prop}) -> HTTP {resp.status}")
                return
        except urllib.error.HTTPError as err:
            print(f"[Sitemap Bildirim] {site_prop} denemesi HTTP {err.code}")
        except Exception as exc:
            print(f"[Sitemap Bildirim] {site_prop} hatasi: {exc}")


if __name__ == "__main__":
    main()
