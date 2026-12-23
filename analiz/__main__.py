import os

from .gemini import Gemini
from .kapak import etiketle
from .ortak import oku, oturum, yaz
from .rapor import olustur
from .youtube import YouTube

KANALLAR, ETIKETLER = "veri/kanallar.json", "veri/etiketler.json"


def calistir(youtube_oturumu, gemini_oturumu, gorsel_oturumu):
    kanallar, etiketler = oku(KANALLAR), oku(ETIKETLER)
    youtube, gemini = YouTube(youtube_oturumu), Gemini(gemini_oturumu)
    youtube.kanal_kesfet(kanallar)
    videolar = youtube.videolar(kanallar)
    guncel = {v["id"] for v in videolar}
    etiketler = {k: e for k, e in etiketler.items() if k in guncel}
    etiketle(gemini, gorsel_oturumu, videolar, etiketler)
    yaz(KANALLAR, kanallar, 1)
    yaz(ETIKETLER, etiketler, 1)
    yaz("web/rapor.json", olustur(videolar, etiketler))
    print(f"{len(kanallar)} kanal, {len(videolar)} video, {len(etiketler)} etiketli kapak")


if __name__ == "__main__":
    calistir(oturum(os.environ["YOUTUBE_API_KEY"]), oturum(os.environ["GEMINI_API_KEY"]), oturum())
