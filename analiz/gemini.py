"""Şemalı Gemini istekleri. Günlük sınır bütün işler için ortaktır."""
import json
import time

from .ortak import AYAR

ADRES = "https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent"


class Gemini:
    def __init__(self, oturum):
        self.oturum, self.kalan = oturum, AYAR["gemini_gunluk_istek"]

    def sor(self, parcalar, sema):
        """Yanıtı döndürür. Sınır dolduysa ya da yanıt okunamadıysa None döner."""
        if self.kalan <= 0:
            return None
        self.kalan -= 1
        yanit = self.oturum.post(ADRES.format(AYAR["gemini_model"]), timeout=300, json={
            "contents": [{"parts": parcalar}],
            "generationConfig": {"temperature": 0, "response_mime_type": "application/json", "response_schema": sema}})
        time.sleep(AYAR["gemini_bekleme_sn"])
        if not yanit.ok:
            print(f"Gemini {yanit.status_code}: {yanit.text[:300]}")
            if yanit.status_code == 429:
                self.kalan = 0
            return None
        try:
            return json.loads(yanit.json()["candidates"][0]["content"]["parts"][0]["text"])
        except (KeyError, IndexError, ValueError):
            print("Gemini yanıtı okunamadı")
            return None
