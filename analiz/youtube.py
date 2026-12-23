"""Kanalları bulur, videolarını çeker ve kanal ortancasına göre puanlar."""
import re
from datetime import datetime, timedelta, timezone
from itertools import product
from statistics import median

from .ortak import AYAR, CONFIG

API = "https://www.googleapis.com/youtube/v3/"
SHORTS_SN = 180


class KotaDoldu(RuntimeError):
    """Günlük API sınırı bitti."""


def parcala(liste, boy=50):
    return [liste[i:i + boy] for i in range(0, len(liste), boy)]


def sure_sn(iso):
    g, s, d, sn = (int(x or 0) for x in re.fullmatch(
        r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", iso).groups())
    return ((g * 24 + s) * 60 + d) * 60 + sn


def konuya_uyar(snippet, anahtarlar, bolge):
    dil = CONFIG["bolgeler"][bolge]["relevanceLanguage"]
    if not snippet.get("defaultAudioLanguage", dil).startswith(dil):
        return False
    metin = " ".join([snippet["title"], *snippet.get("tags", [])])
    if bolge == "Türkiye":
        metin = metin.replace("I", "ı").replace("İ", "i")
    return bool(re.search(r"\b(?:%s)" % "|".join(anahtarlar), metin.lower()))


class YouTube:
    def __init__(self, oturum):
        self.oturum = oturum

    def liste(self, kaynak, **param):
        yanit = self.oturum.get(API + kaynak, params={"maxResults": 50, **param}, timeout=30)
        if yanit.status_code == 404:
            return []
        if yanit.status_code == 429 or (yanit.status_code == 403 and "quota" in yanit.text.lower()):
            raise KotaDoldu(f"YouTube {kaynak} günlük sınırı doldu")
        if not yanit.ok:
            raise RuntimeError(f"YouTube {kaynak} {yanit.status_code}: {yanit.text[:300]}")
        return yanit.json().get("items", [])

    def kanal_kesfet(self, kanallar):
        """Her kategori ve bölgede çok izlenen videolardan yeni kanallar ekler, en eksik gruptan başlar."""
        def etkin(grup):
            return sum(grup.items() <= k.items() and not k.get("elendi") for k in kanallar.values())

        baslangic = (datetime.now(timezone.utc) - timedelta(days=AYAR["arama_gun"])).strftime("%Y-%m-%dT%H:%M:%SZ")
        gruplar = [{"kategori": k, "bolge": b} for k, bolgeler in CONFIG["kategoriler"].items() for b in bolgeler]
        for grup in sorted(gruplar, key=etkin):
            for sorgu, sure in product(CONFIG["kategoriler"][grup["kategori"]][grup["bolge"]]["sorgular"],
                                       ("short", "medium")):
                bos = AYAR["grup_kanal_siniri"] - etkin(grup)
                if bos <= 0:
                    break
                try:
                    bulunan = self.liste("search", part="snippet", type="video", order="viewCount", q=sorgu,
                                         videoDuration=sure, publishedAfter=baslangic, **CONFIG["bolgeler"][grup["bolge"]])
                except KotaDoldu as hata:
                    print(f"{hata}, yeni kanal araması yarına kaldı")
                    return
                yeni = dict.fromkeys(v["snippet"]["channelId"] for v in bulunan)
                kanallar.update({k: dict(grup) for k in [k for k in yeni if k not in kanallar][:bos]})

    def kanal_bilgisi(self, **secim):
        """Ad, abone ve yükleme listesi. Kapanan kanallar sonuçta yer almaz."""
        bulunan = {}
        for k in self.liste("channels", part="snippet,statistics,contentDetails", **secim):
            abone = k["statistics"].get("subscriberCount")
            bulunan[k["id"]] = {
                "ad": k["snippet"]["title"],
                "abone": int(abone) if abone and not k["statistics"].get("hiddenSubscriberCount") else None,
                "liste": k["contentDetails"]["relatedPlaylists"]["uploads"]}
        return bulunan

    def yuklemeler(self, liste):
        """Kanalın son 50 videosu, ham haliyle."""
        idler = [o["contentDetails"]["videoId"] for o in
                 self.liste("playlistItems", part="contentDetails", playlistId=liste)]
        return self.liste("videos", part="snippet,statistics,contentDetails,player", maxHeight=720,
                          id=",".join(idler)) if idler else []

    def videolar(self, kanallar):
        """Konuya uyan kanalların puanlanmış videolarını döndürür."""
        sonuc = []
        bilgiler = {}
        for parca in parcala([k for k, b in kanallar.items() if not b.get("elendi")]):
            bilgiler |= self.kanal_bilgisi(id=",".join(parca))
        for kimlik, bilgi in bilgiler.items():
            grup, ham = kanallar[kimlik], self.yuklemeler(bilgi["liste"])
            anahtarlar = CONFIG["kategoriler"][grup["kategori"]][grup["bolge"]]["anahtarlar"]
            uyan = sum(konuya_uyar(v["snippet"], anahtarlar, grup["bolge"]) for v in ham)
            if not ham or uyan / len(ham) < AYAR["kanal_konu_orani"]:
                grup["elendi"] = True
                continue
            sonuc += puanla([dict(cozumle(v), **{k: grup[k] for k in ("kategori", "bolge")},
                                  kanal=bilgi["ad"], kanal_id=kimlik, abone=bilgi["abone"])
                             for v in ham if gecerli(v)])
        return sonuc


def yas_gun(v):
    tarih = datetime.fromisoformat(v["snippet"]["publishedAt"].replace("Z", "+00:00"))
    return (datetime.now(timezone.utc) - tarih).days


def gecerli(v):
    enaz, encok = AYAR["video_yas_gun"]
    return (v["snippet"].get("liveBroadcastContent") == "none" and "viewCount" in v["statistics"]
            and sure_sn(v["contentDetails"].get("duration", "P0D")) > 0 and enaz <= yas_gun(v) <= encok)


def cozumle(v):
    ist, oynatici = v["statistics"], v.get("player", {})
    dikey = int(oynatici.get("embedWidth", 1)) <= int(oynatici.get("embedHeight", 0))
    kisa = sure_sn(v["contentDetails"]["duration"]) <= SHORTS_SN
    return {"id": v["id"], "baslik": v["snippet"]["title"], "tur": "Shorts" if dikey and kisa else "Uzun",
            "izlenme": int(ist["viewCount"]),
            **{ad: int(ist[alan]) if alan in ist else None
               for ad, alan in (("begeni", "likeCount"), ("yorum", "commentCount"))}}


def puanla(videolar):
    """kat = izlenme / kanalın aynı türdeki diğer videolarının ortancası."""
    sonuc = []
    for tur in ("Shorts", "Uzun"):
        ayni = [v for v in videolar if v["tur"] == tur]
        if len(ayni) < AYAR["min_kanal_videosu"]:
            continue
        for v in ayni:
            ortanca = median(d["izlenme"] for d in ayni if d is not v)
            v["kat"] = round(v["izlenme"] / max(ortanca, 1), 1)
            v["durum"] = ("tutan" if v["kat"] >= AYAR["tutan_kat"] and v["izlenme"] >= AYAR["min_izlenme"]
                          else "normal" if v["kat"] < AYAR["normal_kat"] else "ara")
        sonuc += ayni
    return sonuc
