"""Ayarlar, durum dosyaları ve HTTP oturumu."""
import json
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

KOK = Path(__file__).resolve().parent.parent
CONFIG = json.loads((KOK / "config.json").read_text(encoding="utf-8"))
AYAR = CONFIG["ayarlar"]


def oku(yol):
    dosya = KOK / yol
    return json.loads(dosya.read_text(encoding="utf-8")) if dosya.exists() else {}


def yaz(yol, veri, girinti=None):
    dosya = KOK / yol
    dosya.parent.mkdir(parents=True, exist_ok=True)
    dosya.write_text(json.dumps(veri, ensure_ascii=False, indent=girinti), encoding="utf-8")


def oturum(anahtar=None):
    """Anahtar adrese değil başlığa yazılır, böylece günlüklere sızmaz."""
    s = requests.Session()
    s.mount("https://", HTTPAdapter(max_retries=Retry(
        total=3, backoff_factor=2, status_forcelist=(500, 502, 503, 504),
        allowed_methods=None, raise_on_status=False)))
    if anahtar:
        s.headers["x-goog-api-key"] = anahtar
    return s
