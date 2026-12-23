"""Sistemi sahte YouTube ve Gemini yanıtlarıyla uçtan uca dener."""
import json
import random
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from analiz import ortak
from analiz.__main__ import calistir
from analiz.kapak import SECENEKLER
from analiz.rapor import baslik_ozellikleri
from analiz.youtube import YouTube, konuya_uyar, puanla, sure_sn


class Yanit:
    def __init__(self, veri=None, kod=200):
        self.veri, self.status_code, self.ok = veri, kod, kod < 400
        self.content, self.text = b"jpg", json.dumps(veri)

    def json(self):
        return self.veri


class SahteYouTube:
    """Kanal kimliği: K<n>-<sorgu>. Her kanalda 20 video, ikisi patlamış. n=0 konu dışı."""
    def get(self, adres, params, timeout):
        kaynak = adres.rsplit("/", 1)[1]
        kimlikler = params.get("id", "").split(",")
        return Yanit({"items": {
            "search": lambda: [{"snippet": {"channelId": f"K{n}-{params['q']}"}} for n in range(6)],
            "channels": lambda: [{"id": k, "snippet": {"title": k}, "statistics": {"hiddenSubscriberCount": k[1] == "1",
                                  "subscriberCount": str(10 ** (2 + int(k[1])))},
                                  "contentDetails": {"relatedPlaylists": {"uploads": k}}} for k in kimlikler],
            "playlistItems": lambda: [{"contentDetails": {"videoId": f"{params['playlistId']}_{i}"}} for i in range(20)],
            "videos": lambda: [self.video(k) for k in kimlikler]}[kaynak]()})

    @staticmethod
    def video(kimlik):
        kanal, i = kimlik.rsplit("_", 1)
        i, r = int(i), random.Random(kimlik)
        sorgu = "alakasız" if kanal.startswith("K0") else kanal.split("-", 1)[1]
        tarih = datetime.now(timezone.utc) - timedelta(days=10 + i)
        return {"id": kimlik, "player": {"embedWidth": "405" if i % 2 else "1280", "embedHeight": "720"},
                "snippet": {"title": f"{sorgu} {'NEDEN böyle?' if i < 2 else 'bölüm'} {i}", "liveBroadcastContent": "none",
                            "publishedAt": tarih.strftime("%Y-%m-%dT%H:%M:%SZ")},
                "statistics": {"viewCount": str(r.randint(900, 1100) * (20 if i < 2 else 1)), "likeCount": "50"},
                "contentDetails": {"duration": "PT45S" if i % 2 else "PT12M3S"}}


class SahteGemini:
    def __init__(self, sinir=10 ** 6):
        self.sinir, self.istek = sinir, 0

    def post(self, adres, json, timeout):
        self.istek += 1
        if self.istek > self.sinir:
            return Yanit({"error": "kota"}, 429)
        adet = sum("inline_data" in p for p in json["contents"][0]["parts"])
        r = random.Random(self.istek)
        return self.yanit([{"sira": i, "Vurgu": ["ok"], "soru": "Neden?",
                                          **{a: r.choice(d) for a, d in SECENEKLER.items()}} for i in range(adet)])

    @staticmethod
    def yanit(veri):
        return Yanit({"candidates": [{"content": {"parts": [{"text": json.dumps(veri)}]}}]})


class SahteGorsel:
    def get(self, adres, timeout):
        return Yanit()


class Test(unittest.TestCase):
    def calistir(self, gemini):
        calistir(SahteYouTube(), gemini, SahteGorsel())
        return ortak.oku("web/rapor.json"), ortak.oku("veri/etiketler.json"), ortak.oku("veri/kanallar.json")

    def test_uctan_uca(self):
        with tempfile.TemporaryDirectory() as d, patch.object(ortak, "KOK", Path(d)), patch("time.sleep"):
            rapor, etiketler, kanallar = self.calistir(SahteGemini(sinir=3))
            self.assertEqual(len(etiketler), 18)
            self.assertTrue(all(b.get("elendi") for k, b in kanallar.items() if k.startswith("K0")))
            self.assertEqual(len(rapor["gruplar"]), 112)
            grup = rapor["gruplar"]["Tarih|Türkiye|Uzun|Tümü"]
            self.assertEqual((grup["kanal"], grup["video"], grup["tutan"]), (15, 150, 15))
            soru = next(x for x in grup["baslik"]["Başlık öğesi"] if x["deger"] == "soru işareti")
            self.assertEqual((soru["tutan"], soru["normal"]), (100, 0))
            self.assertEqual(len(self.calistir(SahteGemini())[1]), 18 + 240)

    def test_elenen_kanal_yer_kaplamaz(self):
        grup = {"kategori": "Tarih", "bolge": "Türkiye"}
        kanallar = {f"X{i}": {**grup, "elendi": True} for i in range(ortak.AYAR["grup_kanal_siniri"])}
        YouTube(SahteYouTube()).kanal_kesfet(kanallar)
        self.assertIn("K1-tarih", kanallar)

    def test_arama_kotasi_dolunca_devam_eder(self):
        class Dolu:
            def get(self, *a, **k):
                return Yanit({"error": "quotaExceeded"}, 403)
        kanallar = {}
        YouTube(Dolu()).kanal_kesfet(kanallar)
        self.assertEqual(kanallar, {})

    def test_sure(self):
        self.assertEqual([sure_sn(s) for s in ("PT45S", "PT1H2M", "P1DT1S", "P0D")], [45, 3720, 86401, 0])

    def test_konu(self):
        self.assertTrue(konuya_uyar({"title": "TARİHİN SIRLARI"}, ["tarih"], "Türkiye"))
        self.assertFalse(konuya_uyar({"title": "Education tips"}, ["cat"], "Dünya"))
        self.assertFalse(konuya_uyar({"title": "Ancient history", "defaultAudioLanguage": "hi"}, ["ancient"], "Dünya"))
        self.assertFalse(konuya_uyar({"title": "Air travel"}, ["ai\\b"], "Dünya"))

    def test_az_videolu_kanal_puanlanmaz(self):
        self.assertEqual(puanla([{"tur": "Uzun", "izlenme": 10}] * 3), [])

    def test_baslik(self):
        self.assertEqual(baslik_ozellikleri("SAKIN yapma! 😱 #shorts")["Başlık öğesi"],
                         ["ünlem", "BÜYÜK harfli kelime", "emoji", "etiket (#)"])


if __name__ == "__main__":
    unittest.main()
