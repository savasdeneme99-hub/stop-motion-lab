# Stop Motion Lab

[English](README.md) · [Üç örnek videoyu indir](https://github.com/savasdeneme99-hub/stop-motion-lab/releases/tag/v0.1.0)

![Küçük Tilki filminden bir kare](docs/fox.jpg)

Apple Silicon Mac için Türkçe stop motion paneli. Tek bir tariften sessiz klip veya senaryodan seslendirmeli video üretir. FFmpeg ile 1080p MP4 çıktısı verir.

## Kurulum

Homebrew, Git ve görsel üretebilen Codex CLI gerekir. Kendi ChatGPT hesabınla giriş yap. Görsel üretimi için hesabının erişimi, kullanım sınırları ve Codex sürümü önemlidir.

```bash
brew install python@3.13 ffmpeg
git clone https://github.com/savasdeneme99-hub/stop-motion-lab.git
cd stop-motion-lab
codex login
bash setup.sh
.venv/bin/python studio.py --open
```

Panel açılmazsa http://127.0.0.1:48762 adresine git. Sonraki açılışlarda Başlat.command dosyasını kullanabilirsin. Durdurmak için Terminal'de Ctrl+C tuşlarına bas.

**Sessiz deneme** için Prompt’tan klip sekmesine “Küçük tilki karda iki adım atar. Kamera sabit. Ağzı kapalı.” yaz. Tarzı tarifin içinde belirt. Kısa bir klip üret ve Projeler bölümünden kontrol et. Kareler arasında görünüm değişebilir.

**Sesli üretim** için paneli kapatıp `bash setup.sh --full` çalıştır ve yeniden aç. Bu işlem Hugging Face üzerinden Whisper ve SAM 2.1 indirir. Birkaç GB boş alan ayır. Senaryodan video sekmesinde metni yapıştır, ses kaynağını seç ve Sahne kartlarını çıkar düğmesine bas. Anlatım varsayılan olarak dış sestir. Diyalog varsa konuşan karakteri ilgili kartta belirt.

Mac sesi veya kendi ses dosyanı kullanabilirsin. Ücretli olabilen AI33 için sunucuyu başlatmadan önce kendi ortamında `AI33_API_KEY` tanımla. Anahtarını paylaşma. [Veri akışı ve güvenlik](SECURITY.md)

## Kullanım hakkı

[Özel lisans](LICENSE) ürettiğin videoları satmana, müşteriye teslim etmene ve YouTube geliri elde etmene izin verir. Yazılımı satmak, kiralamak veya ücretli panel ya da API olarak sunmak için önceden yazılı izin gerekir. Örnek videolar ve üçüncü taraf ses, model ve hizmetlerin hakları ayrıca değerlendirilir.
