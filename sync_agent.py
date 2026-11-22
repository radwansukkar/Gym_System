"""sync_agent.py - بيشتغل على كمبيوتر الجيم جنب StarGym.exe

كل دقيقة (SYNC_INTERVAL_SECONDS):
  1) بياخد نسخة من gym.db بوضع القراءة فقط (ما بيعدّل شي ولا بيلمس برنامج الجيم)
  2) إذا تغيّرت: بيشفّرها وبيرفعها للسحابة
  3) بيرفع status.json (نبضة) عشان المالك يعرف إذا كمبيوتر الجيم شغال ووقت آخر مزامنة
لما الكمبيوتر بينطفي بالليل، آخر نسخة بتضل بالسحابة والمالك بيشوفها.
"""
import hashlib
import json
import logging
import os
import socket
import sqlite3
import tempfile
import threading
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path

import config
import db
import sync_common as sc

SINGLE_INSTANCE_PORT = 47654
log = logging.getLogger("sync")


def snapshot_bytes():
    """نسخة متناسقة من gym.db (حتى لو البرنامج بيكتب بنفس اللحظة)."""
    uri = Path(db.DB_PATH).resolve().as_uri() + "?mode=ro"
    fd, tmp = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    src = sqlite3.connect(uri, uri=True, timeout=10)
    dst = sqlite3.connect(tmp)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    try:
        with open(tmp, "rb") as f:
            return f.read()
    finally:
        os.remove(tmp)


def cycle(s, state):
    data = snapshot_bytes()
    sha = hashlib.sha256(data).hexdigest()
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if sha != state.get("sha"):
        sc.upload(s, sc.DB_OBJECT, sc.encrypt(data, s["SYNC_PASSPHRASE"]))
        state.update(sha=sha, changed=now)
        log.info("رفعت نسخة جديدة (%d بايت)", len(data))
    status = {"updated_utc": now, "db_changed_utc": state.get("changed", now), "db_sha": sha,
              "gym": config.GYM_NAME, "currency": config.CURRENCY, "interval": s["INTERVAL"]}
    sc.upload(s, sc.STATUS_OBJECT, json.dumps(status).encode("utf-8"), "application/json")


def main():
    handler = RotatingFileHandler(os.path.join(config.APP_DIR, "sync_agent.log"),
                                  maxBytes=300_000, backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s: %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)

    guard = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        guard.bind(("127.0.0.1", SINGLE_INSTANCE_PORT))
    except OSError:
        return                                    # شغال مسبقاً

    try:
        s = sc.settings()
    except sc.SyncError as e:
        log.error("%s", e)
        raise SystemExit(str(e))
    if not os.path.exists(db.DB_PATH):
        log.error("ما لقيت %s. حط SyncAgent جنب gym.db", db.DB_PATH)
        raise SystemExit("gym.db not found")

    log.info("بدأت المزامنة كل %s ثانية (القاعدة: %s)", s["INTERVAL"], db.DB_PATH)
    state, stop = {}, threading.Event()
    while not stop.is_set():
        try:
            cycle(s, state)
        except sc.SyncError as e:
            log.warning("فشلت المزامنة: %s", e)       # غالباً النت قطع، بنعيد بالدورة الجاية
        except Exception:  # noqa: BLE001
            log.exception("خطأ غير متوقع بالمزامنة")
        stop.wait(s["INTERVAL"])


if __name__ == "__main__":
    main()
