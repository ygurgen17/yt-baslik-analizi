# YouTube başlık ve kapak analizi

Her gün `config.json` içindeki kategorilerin kanallarını tarar; kendi kanalının ortancasını en az 3'e katlayan videoların başlık ve kapaklarını normal videolarla kıyaslar.

## Kurulum
1. Settings → Secrets and variables → Actions: `YOUTUBE_API_KEY1` ve `GEMINI_API_KEY` ekle.
2. Settings → Pages → Source: **GitHub Actions** seç.
3. Actions → **Günlük analiz** → **Run workflow**.

Kategori, arama sözcüğü ve eşikler `config.json` içinde.

## Sınırlar
- Kategorinin tamamı değil, bulunan kanalların son videoları taranır.
- Tıklanma ve izlenme süresi oranları başka kanallar için alınamaz.
- Farklar ilişki gösterir, neden göstermez.
