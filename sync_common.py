"""sync_common.py - أدوات مشتركة بين SyncAgent (كمبيوتر الجيم) و OwnerViewer (كمبيوتر المالك)

الفكرة: كمبيوتر الجيم بيرفع نسخة مشفّرة من gym.db لمخزن سحابي خاص (Supabase Storage)،
وكمبيوتر المالك بينزّلها ويعرضها. فالبيانات بتضل موجودة حتى لو كمبيوتر الجيم مطفي.

الإعدادات (config.json جنب البرنامج، على الجهازين بنفس القيم):
    {
      "SYNC_URL": "https://xxxxxxxx.supabase.co",
      "SYNC_KEY": "مفتاح service_role من Supabase",
      "SYNC_BUCKET": "gym-sync",
      "SYNC_PASSPHRASE": "جملة سر طويلة للتشفير (لازم تكون نفسها بالجهازين)"
    }
البيانات بتتشفّر قبل ما تطلع من كمبيوتر الجيم، فحتى Supabase ما بتقدر تقرأها.
"""
import base64
import hashlib
import urllib.error
import urllib.parse
import urllib.request

import config

DB_OBJECT = "gym.db.enc"
STATUS_OBJECT = "status.json"


class SyncError(Exception):
    """خطأ مزامنة (رسالته جاهزة للعرض)."""


def settings():
    s = {k: config._overrides.get(k) for k in ("SYNC_URL", "SYNC_KEY", "SYNC_PASSPHRASE")}
    s["SYNC_BUCKET"] = config._overrides.get("SYNC_BUCKET", "gym-sync")
    s["INTERVAL"] = int(config._overrides.get("SYNC_INTERVAL_SECONDS", 60))
    missing = [k for k in ("SYNC_URL", "SYNC_KEY", "SYNC_PASSPHRASE") if not s[k]]
    if missing:
        raise SyncError("ناقص بملف config.json: " + ", ".join(missing))
    s["SYNC_URL"] = str(s["SYNC_URL"]).rstrip("/")
    return s


# ---------------------------------------------------------------- تشفير
def _fernet(passphrase):
    from cryptography.fernet import Fernet
    key = hashlib.pbkdf2_hmac("sha256", passphrase.encode("utf-8"), b"stargym-sync-v1", 200_000, 32)
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt(data, passphrase):
    return _fernet(passphrase).encrypt(data)


def decrypt(token, passphrase):
    from cryptography.fernet import InvalidToken
    try:
        return _fernet(passphrase).decrypt(token)
    except InvalidToken:
        raise SyncError("جملة التشفير SYNC_PASSPHRASE غلط (لازم تتطابق مع كمبيوتر الجيم) أو الملف تالف") from None


# ---------------------------------------------------------------- Supabase Storage
def _request(method, s, name, data=None, content_type="application/octet-stream", timeout=60):
    url = f"{s['SYNC_URL']}/storage/v1/object/{s['SYNC_BUCKET']}/{urllib.parse.quote(name)}"
    headers = {"apikey": s["SYNC_KEY"]}
    if not str(s["SYNC_KEY"]).startswith("sb_"):          # المفاتيح القديمة (JWT) بتنرسل كمان كـ Bearer
        headers["Authorization"] = f"Bearer {s['SYNC_KEY']}"
    if method == "POST":
        headers.update({"x-upsert": "true", "Content-Type": content_type})
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()
    except urllib.error.HTTPError as e:
        body = e.read()[:300].decode("utf-8", "replace")
        if method == "GET" and (e.code == 404 or "not found" in body.lower()):
            return None                                   # الملف مش موجود بعد
        raise SyncError(f"السيرفر رد {e.code}: {body}") from e
    except (urllib.error.URLError, OSError) as e:
        raise SyncError(f"ما في اتصال بالإنترنت أو بالسيرفر: {e}") from e


def upload(s, name, data, content_type="application/octet-stream"):
    _request("POST", s, name, data, content_type)


def download(s, name):
    """بيرجع bytes أو None إذا الملف مش موجود."""
    return _request("GET", s, name)
