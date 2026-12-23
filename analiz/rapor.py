"""Tutan ve normal videoları kıyaslayıp sayfanın okuduğu raporu üretir."""
import re
from collections import Counter
from datetime import datetime, timezone
from itertools import product

from .kapak import SECENEKLER
from .ortak import AYAR, CONFIG

TUMU = "Tümü"
EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")
ORNEK_ALANLARI = ("id", "baslik", "kanal", "abone", "izlenme", "begeni", "yorum", "kat")
ORNEK, KANAL_BASI_ORNEK, MIN_TUTAN = 15, 2, 5


def baslik_ozellikleri(baslik):
    sade = re.sub(r"#\S+", "", baslik).strip()
    buyuk = [k for k in re.findall(r"[^\W\d_]{3,}", sade) if k.isupper()]
    uzunluk = next(ad for sinir, ad in ((30, "30 karaktere kadar"), (50, "31-50 karakter"), (70, "51-70 karakter"),
                                        (float("inf"), "70+ karakter")) if len(sade) <= sinir)
    return {"Başlık uzunluğu": [uzunluk], "Başlık öğesi": [ad for ad, var in (
        ("rakam", re.search(r"\d", sade)), ("soru işareti", "?" in sade), ("ünlem", "!" in sade),
        ("BÜYÜK harfli kelime", buyuk), ("emoji", EMOJI.search(sade)), ("üç nokta", re.search(r"\.\.\.|…", sade)),
        ("etiket (#)", sade != baslik.strip())) if var]}


def kapak_ozellikleri(etiket):
    return {**{ad: [etiket[ad]] for ad in SECENEKLER if ad in etiket}, "Vurgu": etiket.get("Vurgu", [])}


def kiyasla(videolar, ozellik):
    """Her değerin tutan ve normal videolardaki yüzdesi, farka göre sıralı."""
    sayac, toplam = {"tutan": Counter(), "normal": Counter()}, Counter(v["durum"] for v in videolar)
    if toplam["tutan"] < MIN_TUTAN or toplam["normal"] < MIN_TUTAN:
        return {}
    for v in videolar:
        if v["durum"] in sayac:
            sayac[v["durum"]].update((ad, d) for ad, degerler in ozellik(v).items() for d in set(degerler))
    sonuc = {}
    for ad, deger in sayac["tutan"] | sayac["normal"]:
        yuzde = {d: round(100 * sayac[d][ad, deger] / toplam[d]) for d in sayac}
        sonuc.setdefault(ad, []).append({"deger": deger, "adet": sayac["tutan"][ad, deger], **yuzde})
    return {ad: sorted(s, key=lambda x: x["normal"] - x["tutan"]) for ad, s in sorted(sonuc.items())}


def ornekler(videolar, etiketler):
    kanal, secilen = Counter(), []
    for v in sorted((v for v in videolar if v["durum"] == "tutan"), key=lambda v: -v["kat"]):
        kanal[v["kanal_id"]] += 1
        if kanal[v["kanal_id"]] <= KANAL_BASI_ORNEK:
            secilen.append({k: v[k] for k in ORNEK_ALANLARI} | {"etiket": etiketler.get(v["id"])})
    return secilen[:ORNEK]


def boyda(video, boy):
    if boy == TUMU:
        return True
    alt, ust = AYAR["kanal_boylari"][boy]
    return video["abone"] is not None and alt <= video["abone"] < (ust or float("inf"))


def olustur(videolar, etiketler):
    secim = {"kategori": list(CONFIG["kategoriler"]), "bolge": list(CONFIG["bolgeler"]), "tur": ["Uzun", "Shorts"],
             "boy": [TUMU, *AYAR["kanal_boylari"]]}
    gruplar = {}
    for kategori, bolge, tur, boy in product(*secim.values()):
        grup = [v for v in videolar if (v["kategori"], v["bolge"], v["tur"]) == (kategori, bolge, tur) and boyda(v, boy)]
        etiketli = [v for v in grup if v["id"] in etiketler]
        durum = Counter(v["durum"] for v in grup)
        gruplar["|".join((kategori, bolge, tur, boy))] = {
            "video": len(grup), "kanal": len({v["kanal_id"] for v in grup}), "tutan": durum["tutan"],
            "etiketli": len(etiketli),
            "baslik": kiyasla(grup, lambda v: baslik_ozellikleri(v["baslik"])),
            "kapak": kiyasla(etiketli, lambda v: kapak_ozellikleri(etiketler[v["id"]])),
            "ornekler": ornekler(grup, etiketler)}
    return {"tarih": datetime.now(timezone.utc).isoformat(timespec="minutes"), "tutan_kat": AYAR["tutan_kat"],
            "secim": secim, "gruplar": gruplar}
