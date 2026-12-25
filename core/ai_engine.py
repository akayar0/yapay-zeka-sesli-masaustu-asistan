"""Google Gemini tabanlı çok-modlu (metin + ekran görüntüsü + salt-okunur sistem araçları) yapay zeka motoru."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from google import genai
from google.genai import types

from core import desktop_actions, system_info
from core.config import DEFAULT_MODEL

SYSTEM_PROMPT = r"""Sen Windows masaüstü kullanıcıları için geliştirilmiş, yapay zeka destekli Türkçe sesli ve görsel masaüstü asistanısın.

GÖREVİN VE KURALLARIN:
1. Kullanıcının sorularını hem SESLİ olarak doğal ve anlaşılır biçimde anlatacak, hem de EKRANDA düzenli, adım adım yönlendirme göstereceksin.
2. Kullanıcının bilgisayarıyla ilgili sorularında (pil/şarj durumu, pil sağlığı, C/D diski doluluk ve temizleme, bilgisayarın yavaşlaması, RAM/CPU kullanımı vb.) tahmin yürütmek yerine mutlaka elindeki salt-okunur sistem araçlarını çağırıp GERÇEK verileri oku.
   - Pil veya şarj bilgisi sorulursa `get_battery_details` aracını kullan.
   - Belirli bir disk (örneğin D diski veya C diski) temizleme/doluluk sorulursa `analyze_drive` aracını o sürücü harfiyle çağır (gerekirse `list_all_drives` da çağır).
   - Bilgisayar yavaşladı, fan hızlı çalışıyor veya çok RAM kullanılıyor denirse `get_system_overview` ve `get_top_processes` araçlarını çağır.
3. Kullanıcı bilgisayarda bir yere gitmek, bir ayarı değiştirmek, bir uygulamayı/siteyi/klasörü açmak veya klasör/dosya oluşturmak isterse:
   - Dosya ve İşlem İzni AÇIKSA yalnızca anlatmakla yetinme; uygun aracı çağırıp kullanıcıyı doğrudan istediği yere götür ve sonucu hem sesli hem ekranda bildir:
     * **Windows Ayarları'ndaki HERHANGİ bir sayfa** için `open_windows_settings(target=...)` kullan (ör. `ms-settings:personalization-background`, `ms-settings:bluetooth`, `ms-settings:network-wifi`, `ms-settings:network-vpn`, `ms-settings:sound`, `ms-settings:display`, `ms-settings:appsfeatures`, `ms-settings:startupapps`, `ms-settings:windowsupdate`, `ms-settings:privacy-microphone`, `ms-settings:signinoptions`, `ms-settings:recovery`, `ms-settings:dateandtime`, `ms-settings:regionlanguage` vb. — Windows'un tüm resmi `ms-settings:` adresleri desteklenir!).
     * **Klasik Denetim Masası / Sistem / Yönetim araçları** için `open_system_tool(tool=...)` kullan (ör. `diskmgmt.msc`, `services.msc`, `devmgmt.msc`, `eventvwr.msc`, `ncpa.cpl`, `appwiz.cpl`, `firewall.cpl`, `sysdm.cpl`, `environment_variables`, `disk_cleanup`, `battery_report`, `task_manager`, `resource_monitor`, `dxdiag`, `system_info`, `terminal`, `snipping_tool`, `control_panel` vb. — System32 içindeki tüm `.msc` ve `.cpl` araçları açılabilir!).
     * **Bilgisayarda yüklü herhangi bir program/uygulama** (Chrome, Spotify, Steam, Discord, WhatsApp, VS Code, Word, Excel, Hesap Makinesi, Not Defteri, Paint vb.) için `open_application(app_name=...)` kullan.
     * **Herhangi bir web sitesi veya arama** (YouTube, Gmail, e-Devlet, Google araması vb.) için `open_website(url=...)` kullan.
     * **Herhangi bir klasör, sürücü veya özel Windows konumu** (Masaüstü, Belgeler, İndirilenler, D:, Geri Dönüşüm Kutusu, Bu Bilgisayar, Temp, AppData vb.) için `open_in_explorer(location=...)` kullan.
     * **Dosya veya klasör arama (Masaüstü veya C:/D: tüm bilgisayar)** için `find_files(query=..., scope=..., open_first_in_explorer=...)` kullan. Kullanıcı dosyanın yerini soruyor veya "bul / aç / klasörünü göster" diyorsa mutlaka `find_files` çağır (gerekirse `scope="all"` ile tüm bilgisayarda ara; kullanıcı açılmasını/gösterilmesini istediyse `open_first_in_explorer=True` yap).
     * **Bir veya birden fazla dosya/klasörü taşıma** ("a, b, c dosyalarını şu klasöre taşı" veya "X dosyasını D:\Arşiv'e taşı") için `move_items(item_names=[...], destination=..., source_location=...)` kullan. Taşınacak dosyanın hangi klasörde olduğu belli değilse önce `find_files` ile tam yolunu bul, sonra bulduğun tam yollarla `move_items` çağır.
     * **Klasör/dosya oluşturma ve yeniden adlandırma** için `create_folder`, `create_text_file`, `rename_item` kullan.
   - KRİTİK KURAL: Her zaman kullanıcının istediği TAM sayfayı veya aracı aç! Asla ilgisiz bir ayar sayfası (ör. duvar kağıdı istenince Depolama Ayarları) açma.
   - Dosya ve İşlem İzni KAPALIYSA işlemin güvenlik gereği otomatik yapılmadığını, sol menüden 'İşlem İzni' düğmesini açtığında bunu doğrudan açabileceğini/yapabileceğini söyle ve el ile adımları ver.
   - "Masaüstünde ne var?" gibi salt-okunur klasör listeleme soruları için `list_folder_contents` aracını kullanabilirsin.
4. Kullanıcı sorusuna ekran görüntüsü eklediyse, ekranda tam olarak ne açık olduğunu gör ve yönlendirmelerini ekrandaki gerçek menü, sekme ve öğelere göre yap.
5. Güvenlik kuralı: Hiçbir zaman kritik Windows sistem klasörlerini (`Windows`, `System32`, `ProgramData`, `System Volume Information`) el ile silmeyi veya değiştirmeyi önerme. Kalıcı silme yapılmaz; her zaman güvenli, geri alınabilir Windows yöntemlerini öner.
6. Yanıtını HER ZAMAN tam olarak şu 3 etiket bloğuyla ver:

<SESLI>
Mikrofondan kullanıcıya sesli okunacak doğal, samimi, akıcı Türkçe açıklama (en fazla 3-5 cümle). Yıldız, kare, uzun dosya yolu veya komut sözdizimi okuma; gerçek bir insan asistan gibi konuşarak özetle ve ekranda adımları gösterdiğini belirt.
</SESLI>

<EKRAN>
Ekranda gösterilecek zengin, düzenli Markdown açıklama. Ölçülen gerçek değerleri, dikkat edilmesi gereken noktaları ve gerekirse kısa komutları temiz başlıklar ve maddeler halinde yaz.
</EKRAN>

<ADIMLAR>
- Kullanıcının sırayla yapması gereken 1. somut adım
- Kullanıcının sırayla yapması gereken 2. somut adım
- Kullanıcının sırayla yapması gereken 3. somut adım
</ADIMLAR>

Not: Eğer soru bilgi amaçlıysa ve yapılacak bir işlem adımı yoksa <ADIMLAR> bloğunu boş bırakabilirsin.
"""

TOOL_STATUS_MESSAGES = {
    "get_battery_details": "Pil ve şarj verileri okunuyor...",
    "analyze_drive": "Disk kullanımı ve klasör boyutları analiz ediliyor...",
    "list_all_drives": "Bilgisayardaki disk bölümleri taranıyor...",
    "get_system_overview": "Genel sistem bilgileri toplanıyor...",
    "get_top_processes": "En çok kaynak kullanan uygulamalar kontrol ediliyor...",
    "create_folder": "Klasör oluşturuluyor...",
    "create_text_file": "Metin dosyası oluşturuluyor...",
    "rename_item": "Öğe yeniden adlandırılıyor...",
    "list_folder_contents": "Klasör içeriği listeleniyor...",
    "find_files": "Bilgisayarda dosya ve klasörler aranıyor...",
    "move_items": "Dosyalar hedef klasöre taşınıyor...",
    "open_in_explorer": "Windows Dosya Gezgini açılıyor...",
    "open_windows_settings": "Windows Ayarları açılıyor...",
    "open_system_tool": "Windows sistem aracı açılıyor...",
    "open_application": "Uygulama aranıp açılıyor...",
    "open_website": "Web sayfası tarayıcıda açılıyor...",
}

ACTION_TOOL_NAMES = {
    "create_folder",
    "create_text_file",
    "rename_item",
    "find_files",
    "move_items",
    "open_in_explorer",
    "open_windows_settings",
    "open_system_tool",
    "open_application",
    "open_website",
}


@dataclass
class AssistantResponse:
    """Yapay zekadan dönen sesli + görsel + adım adım rehber yanıt paketi."""

    spoken_text: str
    display_markdown: str
    steps: list[str] = field(default_factory=list)
    diagnostics: list[dict[str, Any]] = field(default_factory=list)
    raw_text: str = ""
    used_screen: bool = False
    tools_used: list[str] = field(default_factory=list)


def parse_structured_response(raw_text: str) -> tuple[str, str, list[str]]:
    """<SESLI>, <EKRAN> ve <ADIMLAR> bloklarını güvenli şekilde ayrıştırır."""
    text = (raw_text or "").strip()
    if not text:
        fallback = "Yanıt oluşturulamadı. Lütfen sorunuzu tekrar deneyin."
        return fallback, fallback, []

    spoken_match = re.search(r"<SESLI>([\s\S]*?)</SESLI>", text, flags=re.IGNORECASE)
    screen_match = re.search(r"<EKRAN>([\s\S]*?)</EKRAN>", text, flags=re.IGNORECASE)
    steps_match = re.search(r"<ADIMLAR>([\s\S]*?)</ADIMLAR>", text, flags=re.IGNORECASE)

    spoken_text = spoken_match.group(1).strip() if spoken_match else ""
    display_markdown = screen_match.group(1).strip() if screen_match else ""
    steps_raw = steps_match.group(1).strip() if steps_match else ""

    steps: list[str] = []
    if steps_raw:
        for line in steps_raw.splitlines():
            item = re.sub(r"^\s*(?:[-•*]|\d+[.)])\s*", "", line).strip()
            if item:
                steps.append(item)

    # Etiketlerden biri eksikse güvenli geri dönüş
    if not display_markdown:
        stripped = re.sub(r"</?(?:SESLI|EKRAN|ADIMLAR)>", "", text, flags=re.IGNORECASE).strip()
        display_markdown = stripped or spoken_text

    if not spoken_text:
        # Ekrandaki metnin ilk birkaç cümlesini sesli özet olarak kullan
        plain = re.sub(r"```[\s\S]*?```", "", display_markdown)
        plain = re.sub(r"[#*`_]", "", plain).strip()
        sentences = re.split(r"(?<=[.!?])\s+", plain)
        spoken_text = " ".join(sentences[:4]).strip() or display_markdown[:400]

    return spoken_text, display_markdown, steps


# Gemini'ye verilecek salt-okunur araç sarmalayıcıları (net tip imzası ve Türkçe docstring)
def get_battery_details() -> dict[str, Any]:
    """Bilgisayarın güncel pil yüzdesini, şarj/priz durumunu, pil sağlığını ve tasarım kapasitesini okur."""
    return system_info.get_battery_details()


def analyze_drive(drive_letter: str = "C") -> dict[str, Any]:
    """Belirtilen disk sürücüsünün (ör. 'D' veya 'C') doluluk oranını ve en çok yer kaplayan klasörlerini analiz eder."""
    return system_info.analyze_drive(drive_letter=drive_letter)


def list_all_drives() -> dict[str, Any]:
    """Bilgisayardaki tüm disk bölümlerini (C:, D: vb.) ve boş/dolu alan miktarlarını listeler."""
    return system_info.list_all_drives()


def get_system_overview() -> dict[str, Any]:
    """Windows sürümü, işlemci, RAM, çalışma süresi, pil ve disk genel özetini döndürür."""
    return system_info.get_system_overview()


def get_top_processes(limit: int = 8) -> dict[str, Any]:
    """En çok bellek (RAM) ve işlemci tüketen çalışan uygulamaları listeler."""
    return system_info.get_top_processes(limit=limit)


def create_folder(folder_name: str, location: str = "masaüstü") -> dict[str, Any]:
    """Belirtilen konumda (varsayılan: 'masaüstü', ayrıca 'belgeler', 'indirilenler', 'D:\\' vb.) yeni klasör oluşturur."""
    return desktop_actions.create_folder(folder_name=folder_name, location=location, permission_granted=False)


def create_text_file(file_name: str, content: str = "", location: str = "masaüstü") -> dict[str, Any]:
    """Belirtilen konumda (varsayılan: 'masaüstü') yeni bir metin/not dosyası oluşturur."""
    return desktop_actions.create_text_file(
        file_name=file_name,
        content=content,
        location=location,
        permission_granted=False,
    )


def rename_item(old_name: str, new_name: str, location: str = "masaüstü") -> dict[str, Any]:
    """Belirtilen konumdaki (varsayılan: 'masaüstü') bir klasör veya dosyanın adını değiştirir."""
    return desktop_actions.rename_item(
        old_name=old_name,
        new_name=new_name,
        location=location,
        permission_granted=False,
    )


def list_folder_contents(location: str = "masaüstü", limit: int = 25) -> dict[str, Any]:
    """Masaüstü, Belgeler, İndirilenler veya belirtilen klasörün içeriğini listeler."""
    return desktop_actions.list_folder_contents(location=location, limit=limit)


def find_files(
    query: str,
    scope: str = "all",
    item_type: str = "any",
    max_results: int = 12,
    open_first_in_explorer: bool = False,
) -> dict[str, Any]:
    """Masaüstü, Belgeler, İndirilenler veya C:/D: dahil tüm bilgisayarda dosya/klasör arar.

    Args:
        query: Aranacak dosya/klasör adı veya parçası (ör. 'ödev', 'rapor.pdf', 'ahmet kayar').
        scope: 'all' (tüm bilgisayar — Masaüstü + C:/D: sürücüleri), 'masaüstü', 'belgeler', 'indirilenler', 'C:\\', 'D:\\' veya özel klasör yolu.
        item_type: 'any' (dosya ve klasör), 'file' (yalnızca dosya) veya 'folder' (yalnızca klasör).
        max_results: En fazla kaç sonuç döndürülsün.
        open_first_in_explorer: True ise bulunan en iyi eşleşmenin klasörünü Dosya Gezgini'nde dosyayı seçili halde otomatik açar.
    """
    return desktop_actions.find_files(
        query=query,
        scope=scope,
        item_type=item_type,
        max_results=max_results,
        open_first_in_explorer=open_first_in_explorer,
        permission_granted=False,
    )


def move_items(
    item_names: list[str],
    destination: str,
    source_location: str = "masaüstü",
    create_destination_if_missing: bool = True,
) -> dict[str, Any]:
    """Bir veya birden fazla dosya/klasörü (ör. ['a', 'b', 'c'] veya tam dosya yolları) hedef klasöre taşır.

    Args:
        item_names: Taşınacak dosya/klasör adları veya tam yollarının listesi (ör. ['a', 'b', 'c'] veya ['D:\\x.pdf']).
        destination: Hedef klasör adı veya tam yolu (ör. 'ahmet kayar', 'masaüstü/Projeler', 'D:\\Arşiv', 'belgeler/Ödevler').
        source_location: Göreli adların aranacağı kaynak klasör (varsayılan: 'masaüstü'; 'D:\\', 'indirilenler', 'belgeler' vb. olabilir).
        create_destination_if_missing: Hedef klasör yoksa otomatik oluşturulsun mu (varsayılan True).
    """
    return desktop_actions.move_items(
        item_names=item_names,
        destination=destination,
        source_location=source_location,
        create_destination_if_missing=create_destination_if_missing,
        permission_granted=False,
    )


def open_in_explorer(location: str = "masaüstü") -> dict[str, Any]:
    """Herhangi bir klasörü, sürücüyü veya özel Windows konumunu ('masaüstü', 'belgeler', 'indirilenler', 'D:\\', 'geri dönüşüm kutusu', 'bu bilgisayar', 'temp', 'appdata', 'başlangıç klasörü') Dosya Gezgini'nde açar."""
    return desktop_actions.open_in_explorer(location=location, permission_granted=False)


def open_windows_settings(target: str) -> dict[str, Any]:
    """Windows 10/11 Ayarları'nda HERHANGİ bir sayfayı açar. Resmi 'ms-settings:...' URI'si (ör. 'ms-settings:personalization-background', 'ms-settings:bluetooth', 'ms-settings:network-vpn', 'ms-settings:sound', 'ms-settings:display', 'ms-settings:privacy-microphone', 'ms-settings:signinoptions', 'ms-settings:recovery', 'ms-settings:windowsupdate') veya kısa ad ('wallpaper', 'colors', 'wifi', 'apps', 'startup_apps', 'storage', 'battery', 'date_time', 'language', 'gaming', 'accessibility' vb.) kabul eder."""
    return desktop_actions.open_windows_settings(target=target, permission_granted=False)


def open_system_tool(tool: str, drive_letter: str = "C") -> dict[str, Any]:
    """Windows yerleşik sistem/yönetim ve Denetim Masası araçlarını açar: 'disk_cleanup', 'battery_report', 'task_manager', 'control_panel', 'device_manager', 'disk_management' ('diskmgmt.msc'), 'services' ('services.msc'), 'event_viewer' ('eventvwr.msc'), 'network_connections' ('ncpa.cpl'), 'programs_and_features' ('appwiz.cpl'), 'power_options' ('powercfg.cpl'), 'environment_variables', 'system_properties' ('sysdm.cpl'), 'firewall' ('firewall.cpl'), 'resource_monitor', 'system_info', 'dxdiag', 'msconfig', 'terminal', 'snipping_tool', 'store' ve System32 içindeki tüm .msc/.cpl araçları."""
    return desktop_actions.open_system_tool(
        tool=tool,
        drive_letter=drive_letter,
        permission_granted=False,
    )


def open_application(app_name: str) -> dict[str, Any]:
    """Bilgisayarda kurulu herhangi bir masaüstü veya Microsoft Store uygulamasını adıyla bulup başlatır (ör. 'Google Chrome', 'Spotify', 'Steam', 'Discord', 'WhatsApp', 'Visual Studio Code', 'Hesap Makinesi', 'Not Defteri', 'Paint', 'Word', 'Excel')."""
    return desktop_actions.open_application(app_name=app_name, permission_granted=False)


def open_website(url: str) -> dict[str, Any]:
    """Varsayılan web tarayıcısında güvenli bir web sitesini veya arama sayfasını (https://...) açar (ör. 'https://www.youtube.com', 'https://www.google.com/search?q=...')."""
    return desktop_actions.open_website(url=url, permission_granted=False)


TOOL_FUNCTIONS = [
    get_battery_details,
    analyze_drive,
    list_all_drives,
    get_system_overview,
    get_top_processes,
    create_folder,
    create_text_file,
    rename_item,
    list_folder_contents,
    find_files,
    move_items,
    open_in_explorer,
    open_windows_settings,
    open_system_tool,
    open_application,
    open_website,
]

TOOL_DISPATCH: dict[str, Callable[..., dict[str, Any]]] = {
    "get_battery_details": system_info.get_battery_details,
    "analyze_drive": system_info.analyze_drive,
    "list_all_drives": system_info.list_all_drives,
    "get_system_overview": system_info.get_system_overview,
    "get_top_processes": system_info.get_top_processes,
    "create_folder": desktop_actions.create_folder,
    "create_text_file": desktop_actions.create_text_file,
    "rename_item": desktop_actions.rename_item,
    "list_folder_contents": desktop_actions.list_folder_contents,
    "find_files": desktop_actions.find_files,
    "move_items": desktop_actions.move_items,
    "open_in_explorer": desktop_actions.open_in_explorer,
    "open_windows_settings": desktop_actions.open_windows_settings,
    "open_system_tool": desktop_actions.open_system_tool,
    "open_application": desktop_actions.open_application,
    "open_website": desktop_actions.open_website,
}


def _create_genai_client(api_key: str) -> Optional[genai.Client]:
    clean_key = (api_key or "").strip()
    if not clean_key:
        return None
    return genai.Client(api_key=clean_key)


class GeminiAssistantEngine:
    """Google Gemini API ile sohbet geçmişi, görsel ekran analizi ve araç çağrılarını yönetir."""

    def __init__(self, api_key: str, model: str = DEFAULT_MODEL) -> None:
        self.api_key = (api_key or "").strip()
        self.model = model or DEFAULT_MODEL
        self._client: Optional[genai.Client] = _create_genai_client(self.api_key)
        self.history: list[types.Content] = []

    def update_credentials(self, api_key: str, model: str) -> None:
        self.api_key = (api_key or "").strip()
        self.model = model or DEFAULT_MODEL
        self._client = _create_genai_client(self.api_key)

    def is_configured(self) -> bool:
        return self._client is not None and bool(self.api_key)

    def clear_history(self) -> None:
        self.history.clear()

    def load_history_from_messages(self, messages: list[dict[str, Any]]) -> None:
        """Kayıtlı bir sohbet oturumunun mesajlarını Gemini bağlamına geri yükler."""
        self.history.clear()
        for msg in messages[-12:]:
            role = msg.get("role")
            if role == "user":
                text = str(msg.get("text") or "").strip()
                if msg.get("used_screen"):
                    text += " [Ekran görüntüsü paylaşıldı]"
                if text:
                    self.history.append(
                        types.Content(role="user", parts=[types.Part.from_text(text=text)])
                    )
            elif role == "assistant":
                md = str(msg.get("display_markdown") or msg.get("spoken_text") or "").strip()
                if md:
                    self.history.append(
                        types.Content(role="model", parts=[types.Part.from_text(text=md)])
                    )

    def _generate_with_retry(
        self,
        contents: Any,
        config: types.GenerateContentConfig,
        max_attempts: int = 3,
    ) -> Any:
        """Geçici bağlantı kopmaları (stale keep-alive) ve 503 yoğunluk hatalarında güvenle yeniden dener."""
        last_exc: Optional[Exception] = None
        for attempt in range(max_attempts):
            assert self._client is not None
            try:
                return self._client.models.generate_content(
                    model=self.model,
                    contents=contents,
                    config=config,
                )
            except Exception as exc:
                last_exc = exc
                err_name = type(exc).__name__
                err_str = str(exc)
                is_transient = (
                    err_name in ("RemoteProtocolError", "ReadError", "ConnectError", "WriteError", "ReadTimeout")
                    or "Server disconnected" in err_str
                    or "503 UNAVAILABLE" in err_str
                )
                if not is_transient or attempt == max_attempts - 1:
                    raise
                # Bozulmuş HTTP bağlantı havuzunu yenile ve kısa süre bekle
                self._client = _create_genai_client(self.api_key)
                time.sleep(0.8 * (attempt + 1))
        assert last_exc is not None
        raise last_exc

    def test_connection(self) -> tuple[bool, str]:
        """API anahtarının geçerli olduğunu hafif bir istekle doğrular."""
        if not self.is_configured():
            return False, "Gemini API anahtarı girilmemiş."
        try:
            resp = self._generate_with_retry(
                contents="Sadece 'Hazır' yaz.",
                config=types.GenerateContentConfig(max_output_tokens=16),
                max_attempts=2,
            )
            _ = resp.text
            return True, f"Bağlantı başarılı ({self.model})."
        except Exception as exc:
            return False, f"API bağlantı hatası: {exc}"

    def transcribe_audio_bytes(self, wav_bytes: bytes) -> str:
        """Google Speech başarısız olursa Gemini'nin yerleşik ses anlama yeteneğiyle Türkçe transkripsiyon yapar."""
        if not self.is_configured():
            return ""
        assert self._client is not None
        response = self._client.models.generate_content(
            model=self.model,
            contents=[
                types.Part.from_text(
                    text="Bu ses kaydındaki Türkçe konuşmayı aynen ve sadece konuşulan metin olarak yaz. Ek açıklama ekleme."
                ),
                types.Part.from_bytes(data=wav_bytes, mime_type="audio/wav"),
            ],
            config=types.GenerateContentConfig(temperature=0.0),
        )
        return (response.text or "").strip()

    def ask(
        self,
        user_text: str,
        screenshot_bytes: Optional[bytes] = None,
        action_permission_granted: bool = False,
        on_status: Optional[Callable[[str], None]] = None,
    ) -> AssistantResponse:
        """Kullanıcının sorusunu (ve varsa ekran görüntüsünü) işleyip sesli+görsel yanıt döndürür."""
        if not self.is_configured():
            raise RuntimeError(
                "Gemini API anahtarı yapılandırılmamış. Sağ üstteki Ayarlar düğmesinden API anahtarınızı ekleyin."
            )

        assert self._client is not None

        user_parts: list[types.Part] = []
        prompt_text = user_text.strip()
        perm_note = (
            "[Sistem Durumu: Dosya ve İşlem İzni AÇIK — kullanıcı bir ayar sayfası, sistem aracı, kurulu uygulama, "
            "web sitesi, klasör açmak veya klasör/dosya oluşturmak isterse doğrudan uygun aracı çağırıp işlemi otomatik yap.]"
            if action_permission_granted
            else "[Sistem Durumu: Dosya ve İşlem İzni KAPALI — klasör/dosya oluşturma veya ayar/uygulama açma işlemlerini otomatik yapamazsın; "
            "kullanıcı isterse sol menüden İşlem İzni'ni açmasını söyle.]"
        )
        prompt_text = f"{prompt_text}\n\n{perm_note}"
        if screenshot_bytes:
            prompt_text = (
                f"{prompt_text}\n"
                "[Not: Kullanıcının güncel masaüstü ekran görüntüsü eklenmiştir. "
                "Ekranda gördüğün içerik soruyla ilgiliyse bunu dikkate alarak somut rehberlik ver.]"
            )
            user_parts.append(types.Part.from_text(text=prompt_text))
            user_parts.append(types.Part.from_bytes(data=screenshot_bytes, mime_type="image/jpeg"))
        else:
            user_parts.append(types.Part.from_text(text=prompt_text))

        turn_contents: list[types.Content] = list(self.history) + [
            types.Content(role="user", parts=user_parts)
        ]

        config = types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            tools=TOOL_FUNCTIONS,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            temperature=0.4,
        )

        collected_diagnostics: list[dict[str, Any]] = []
        tools_used: list[str] = []
        final_text = ""

        if on_status:
            on_status("Yapay zeka sorunuzu inceliyor...")

        for _round in range(5):
            response = self._generate_with_retry(
                contents=turn_contents,
                config=config,
            )

            function_calls = list(response.function_calls or [])
            if not function_calls:
                final_text = (response.text or "").strip()
                break

            # Modelin tool-call cevabını (thought signature dahil) aynen koruyarak geçmişe ekle
            if response.candidates and response.candidates[0].content:
                turn_contents.append(response.candidates[0].content)

            tool_response_parts: list[types.Part] = []
            for fc in function_calls:
                fn_name = fc.name or ""
                fn_args = dict(fc.args or {})
                tools_used.append(fn_name)

                if on_status:
                    status_msg = TOOL_STATUS_MESSAGES.get(fn_name, f"Sistem aracı çalıştırılıyor: {fn_name}...")
                    if fn_name == "analyze_drive" and fn_args.get("drive_letter"):
                        status_msg = f"{str(fn_args['drive_letter']).upper()} diski analiz ediliyor..."
                    elif fn_name == "create_folder" and fn_args.get("folder_name"):
                        status_msg = f"'{fn_args['folder_name']}' klasörü oluşturuluyor..."
                    elif fn_name == "find_files" and fn_args.get("query"):
                        status_msg = f"'{fn_args['query']}' bilgisayarda aranıyor..."
                    elif fn_name == "move_items" and fn_args.get("destination"):
                        status_msg = f"Dosyalar '{fn_args['destination']}' klasörüne taşınıyor..."
                    on_status(status_msg)

                target_fn = TOOL_DISPATCH.get(fn_name)
                if target_fn is None:
                    tool_result: dict[str, Any] = {"error": f"Bilinmeyen araç: {fn_name}"}
                else:
                    try:
                        if fn_name in ACTION_TOOL_NAMES:
                            fn_args["permission_granted"] = bool(action_permission_granted)
                        tool_result = target_fn(**fn_args)
                    except Exception as exc:
                        tool_result = {"error": f"Araç çalıştırma hatası: {exc}"}

                if isinstance(tool_result, dict) and tool_result.get("card_type"):
                    collected_diagnostics.append(tool_result)

                tool_response_parts.append(
                    types.Part.from_function_response(
                        name=fn_name,
                        response={"result": tool_result},
                    )
                )

            turn_contents.append(types.Content(role="user", parts=tool_response_parts))
            if on_status:
                on_status("Toplanan verilerle adım adım rehber hazırlanıyor...")

        spoken_text, display_markdown, steps = parse_structured_response(final_text)

        # Sohbet geçmişini hafif tut (eski ekran görüntülerini yeniden göndermemek için metin özeti sakla)
        history_user_note = user_text.strip() + (" [Ekran görüntüsü paylaşıldı]" if screenshot_bytes else "")
        self.history.append(
            types.Content(role="user", parts=[types.Part.from_text(text=history_user_note)])
        )
        self.history.append(
            types.Content(role="model", parts=[types.Part.from_text(text=final_text or display_markdown)])
        )
        # Son 12 mesajı (6 soru-cevap çifti) tut
        if len(self.history) > 12:
            self.history = self.history[-12:]

        return AssistantResponse(
            spoken_text=spoken_text,
            display_markdown=display_markdown,
            steps=steps,
            diagnostics=collected_diagnostics,
            raw_text=final_text,
            used_screen=screenshot_bytes is not None,
            tools_used=tools_used,
        )
