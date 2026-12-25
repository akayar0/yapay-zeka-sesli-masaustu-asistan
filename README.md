# 🎙 Yapay Zeka Destekli Masaüstü Sesli Asistan

[![Windows İndir (.exe)](https://img.shields.io/badge/Windows_İndir-SesliAIAsistan.exe-5C7DF0?style=for-the-badge&logo=windows11&logoColor=white)](https://github.com/akayar0/yapay-zeka-sesli-masaustu-asistan/releases/latest/download/SesliAIAsistan.exe)
[![GitHub Releases](https://img.shields.io/github/v/release/akayar0/yapay-zeka-sesli-masaustu-asistan?style=for-the-badge&label=Sürüm&color=4AB3A8)](https://github.com/akayar0/yapay-zeka-sesli-masaustu-asistan/releases/latest)

Windows masaüstü için **Python**, **PySide6**, **Google Gemini API (Function Calling)**, **ElevenLabs** ve **Microsoft Edge TTS** ile geliştirilmiş modern yapay zeka destekli sesli asistan.

Sorularınızı hem **sesli** hem **yazılı** alabilir; isteğe bağlı olarak **ekran görüntünüzü** analiz edebilir; bilgisayarınızın canlı sistem verilerini okuyabilir; tüm disklerinizde dosya arayıp taşıyabilir ve Windows ayarları/uygulamalarını tek komutla açarak **doğal Türkçe sesle** ve **ekranda adım adım rehberle** yanıt verir.

## ⬇️ Hızlı İndirme (Kurulumsuz — Terminal Gerektirmez)

Python veya herhangi bir kütüphane kurmadan doğrudan kullanmak için:

1. **[SesliAIAsistan.exe dosyasını buradan indirin](https://github.com/akayar0/yapay-zeka-sesli-masaustu-asistan/releases/latest/download/SesliAIAsistan.exe)** *(veya [tüm sürümler sayfasına gidin](https://github.com/akayar0/yapay-zeka-sesli-masaustu-asistan/releases/latest))*.
2. İndirdiğiniz **`SesliAIAsistan.exe`** dosyasına çift tıklayın *(ilk açılışta Windows SmartScreen uyarısı çıkarsa **Ek bilgi → Yine de çalıştır** seçin)*.
3. İlk açılışta açılan pencereden ücretsiz [Google AI Studio (Gemini)](https://aistudio.google.com/apikey) API anahtarınızı yapıştırıp hemen kullanmaya başlayın.

## 📸 Ekran Görüntüleri

| Koyu Tema (Soft Dark) | Aydınlık Tema (Soft Light) |
| :---: | :---: |
| <img width="1172" height="790" alt="Koyu Tema (Soft Dark)" src="https://github.com/user-attachments/assets/76ee6806-295d-4016-b88a-453dc942d51c" /> | <img width="1176" height="794" alt="Aydınlık Tema (Soft Light)" src="https://github.com/user-attachments/assets/35b506ee-402b-4f36-85b6-ef1a0a57cb7a" /> |

## ✨ Öne Çıkan Özellikler

- **Çift Giriş (Sesli & Yazılı)**:
  - **Konuş** butonu veya `Ctrl+M` kısayolu ile `sounddevice` tabanlı ortam gürültüsü kalibrasyonlu ses kaydı, canlı dalga göstergesi ve sessizlikte otomatik durma (VAD).
  - Google Speech-to-Text + Gemini çok modlu ses deşifresi yedeği.
  - Metin kutusunda `Enter` ile hızlı yazılı soru gönderimi.
- **Doğal Türkçe Sesli Çıkış + Zengin Ekran Rehberi**:
  - **ElevenLabs** (ultra doğal yapay zeka sesi, canlı ses listesi çekme ve `Voice ID` desteği), **Microsoft Edge TTS** (`Emel` / `Ahmet`) ve çevrimdışı **Windows SAPI** yedeği.
  - Ekranda Markdown açıklamalar, canlı tanı kartları ve **işaretlenebilir adım adım kontrol listesi**.
  - Her yanıtta **Tekrar Oku** / **Kopyala** ve üst çubukta konuşurken canlı ekolayzerli **Sustur** butonu.
- **Canlı Sistem Telemetrisi & Salt-Okunur Windows Analizi**:
  - Sol panelde tıklanabilir dairesel **Pil / CPU / RAM** göstergeleri ve animasyonlu **C:/D: disk çubukları**.
  - Detaylı pil sağlığı raporu (`WMI` + `powercfg` yedeği), disk kullanım analizi ve en çok bellek tüketen işlemler.
- **Tüm Disklerde Dosya Arama ve Toplu Taşıma**:
  - Masaüstü, Belgeler, İndirilenler veya tüm disklerde (`C:`, `D:` vb.) Türkçe karakter duyarlı hızlı dosya/klasör arama, sonuç kartından tek tıkla klasörde gösterme veya açma.
  - *"a, b, c dosyalarını şu klasöre taşı"* gibi toplu taşıma komutları (üzerine yazma ve sistem klasörü korumalı).
- **Evrensel Windows Kontrolü (İzin Korumalı)**:
  - Masaüstü ve kullanıcı klasörlerinde klasör/metin dosyası oluşturma ve yeniden adlandırma.
  - Windows Ayarları sayfaları (`ms-settings:*`), sistem yönetim araçları (Görev Yöneticisi, Disk Temizleme, Aygıt Yöneticisi vb.), kurulu uygulamalar ve web sitelerini açma.
  - Kalıcı dosya silme ve Windows sistem dizinlerine müdahale güvenlik katmanıyla engellenmiştir.
- **Modern Arayüz, Koyu/Aydınlık Tema & Sohbet Geçmişi**:
  - **Soft Dark** ve **Soft Light** temaları arasında sol üstteki vektör **Güneş/Ay** simgesiyle anlık geçiş (Windows 10/11 pencere başlık çubuğu da DWM ile temaya uyum sağlar).
  - Arama destekli kalıcı **Sohbet Geçmişi** (`chat_history.json`).
  - API anahtarları Ayarlar penceresinde gizlidir; eksik/hatalı anahtar algılandığında otomatik kurtarma penceresi açılır.

## 🗂 Proje Yapısı

```text
├── main.py                      # Uygulama giriş noktası
├── build_exe.py                 # Tek dosya Windows .exe derleyici (PyInstaller)
├── baslat.bat                   # Tek tıkla başlatma betiği
├── masaustune_kisayol_ekle.py   # Masaüstüne özel simgeli kısayol oluşturucu
├── requirements.txt             # Python bağımlılıkları
├── .env.example                 # Örnek API anahtarı şablonu
├── assets/                      # Özel uygulama simgesi (.png / .ico)
├── core/
│   ├── ai_engine.py             # Gemini API ve 16 araçlı Function Calling motoru
│   ├── audio_input.py           # Mikrofon kaydı, VAD ve ses -> metin (STT)
│   ├── chat_history.py          # Kalıcı sohbet geçmişi deposu
│   ├── config.py                # Ayarlar ve .env anahtar yönetimi
│   ├── desktop_actions.py       # Güvenli dosya arama/taşıma ve Windows araç başlatıcı
│   ├── screen_capture.py        # İzin korumalı ekran görüntüsü yakalama
│   ├── system_info.py           # Canlı pil, disk, CPU/RAM ve işlem analizi
│   └── tts_engine.py            # ElevenLabs, Edge TTS ve Windows SAPI motoru
├── ui/
│   ├── main_window.py           # Ana pencere ve sohbet/telemetri yönetimi
│   ├── permission_page.py       # Opsiyonel açılış izin ekranı
│   ├── settings_dialog.py       # Ayarlar ve API anahtarı kurtarma pencereleri
│   ├── styles.py                # Soft Dark / Soft Light QSS temaları ve Windows DWM desteği
│   └── widgets.py               # Animasyonlu orb, buton, telemetri ve sohbet bileşenleri
└── tests/
    └── test_app.py              # Çekirdek ve arayüz birim testleri
```

## 🛠 Geliştiriciler İçin Kurulum (Kaynak Koddan)

1. Depoyu klonlayın ve klasöre girin:

```powershell
git clone https://github.com/akayar0/yapay-zeka-sesli-masaustu-asistan.git
cd yapay-zeka-sesli-masaustu-asistan
```

2. Sanal ortam oluşturup bağımlılıkları yükleyin (**Python 3.12** önerilir):

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
```

3. `.env.example` dosyasını `.env` olarak kopyalayıp kendi [Google AI Studio (Gemini)](https://aistudio.google.com/apikey) ve isteğe bağlı [ElevenLabs](https://elevenlabs.io/app/settings/api-keys) API anahtarınızı girin *(veya doğrudan uygulamayı açtığınızda çıkan kurtarma penceresinden kaydedin)*:

```powershell
Copy-Item .env.example .env
```

4. Uygulamayı başlatın:

```powershell
.\.venv\Scripts\python main.py
```

İsteğe bağlı olarak masaüstüne özel simgeli kısayol eklemek için:

```powershell
.\.venv\Scripts\python masaustune_kisayol_ekle.py
```

Tek dosya Windows `.exe` derlemek için:

```powershell
.\.venv\Scripts\python -m pip install pyinstaller
.\.venv\Scripts\python build_exe.py
```

## 🧪 Testleri Çalıştırma

```powershell
.\.venv\Scripts\python -m unittest discover -s tests -v
```

## 💬 Örnek Kullanım Komutları

- *"Bilgisayarımda detaylı şarj ve pil bilgilerimi görmek istiyorum"*
- *"D diskimi temizlemek istiyorum, nasıl temizleyebilirim?"*
- *"Bilgisayarımın duvar kağıdını değiştirmek istiyorum, ayarları açar mısın?"*
- *"Masaüstünde ödevler adında yeni bir klasör oluştur"*
- *"Ödev raporu dosyam nerede, bulup klasörünü açar mısın?"*
- *"Masaüstündeki a, b ve c dosyalarını Yeni Çalışmalar klasörüne taşı"*
- *"Şu an ekranımda açık olan pencereye bakıp ne yapmam gerektiğini söyler misin?"*
