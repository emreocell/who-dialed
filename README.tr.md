<p align="center">
  <a href="https://who-dialed.emreocel.com/"><img src="docs/images/banner.webp" alt="who-dialed. Sen başlattın. O kimi aradı?" width="100%"></a>
</p>

<p align="center">
  <a href="README.md">English</a> · <b>Türkçe</b>
</p>

<p align="center">
  <a href="https://github.com/emreocell/who-dialed/actions/workflows/test.yml"><img src="https://img.shields.io/github/actions/workflow/status/emreocell/who-dialed/test.yml?branch=main&label=tests&style=flat-square&labelColor=0b0e14&color=0b7a4e" alt="Testler"></a>
  <a href="https://who-dialed.emreocel.com/"><img src="https://img.shields.io/badge/website-open-0b7a4e?style=flat-square&labelColor=0b0e14" alt="Site"></a>
  <a href="https://who-dialed.emreocel.com/feed.xml"><img src="https://img.shields.io/badge/changes-Atom_feed-0b7a4e?style=flat-square&labelColor=0b0e14&logo=rss&logoColor=white" alt="Değişikliklerin Atom akışı"></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/python-3.11+,_no_dependencies-0b7a4e?style=flat-square&labelColor=0b0e14&logo=python&logoColor=white" alt="Python 3.11 ve üstü, bağımlılık yok"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-0b7a4e?style=flat-square&labelColor=0b0e14" alt="Lisans: MIT"></a>
</p>

<p align="center">
  <a href="https://who-dialed.emreocel.com/">Site</a> ·
  <a href="#hızlı-başlangıç">Hızlı başlangıç</a> ·
  <a href="#özellikler">Özellikler</a> ·
  <a href="#ne-bulduk">Ne bulduk</a> ·
  <a href="#yayımlamadan-önce-yakala">İmaj yayımlayanlar için</a> ·
  <a href="#nasıl-çalışıyor">Nasıl çalışıyor</a> ·
  <a href="#bilmen-gerekenler">Sınırlar</a>
</p>

Sunucunda bir konteyner başlattın. Henüz kimse açmadı. İlk 15 dakikada kime bağlanıyor?

**who-dialed**, kendi sunucunda çalıştırabileceğin popüler imajları tek tek başlatır ve kendiliğinden kurdukları her bağlantıyı kaydeder. Kime bağlandığını, neden bağlandığını ve hangi ayarın bunu durdurduğunu yazar. Yeni sürümler de kaydedilir, böylece bir bağlantının hangi sürümde başladığı görülür.

## Hızlı başlangıç

**Kendi kurulumuna bak.** `docker-compose.yml` dosyanı [bu sayfaya](https://who-dialed.emreocel.com/stack.html) yapıştır. İmajlarının kime bağlandığını ve bunu kapatan satırları gösterir. Dosya tarayıcından çıkmaz.

**Ya da bir imajı kendin kaydet.** Docker ve Python 3.11 ya da üstü yeter:

```sh
uvx --from git+https://github.com/emreocell/who-dialed who-dialed record redis:8
```

<details>
<summary><b>İki sürümü karşılaştır</b></summary>
<br>

```console
$ who-dialed compare \
    ghcr.io/immich-app/immich-machine-learning:v3.2.4 \
    ghcr.io/immich-app/immich-machine-learning:v3.3.0 --minutes 3
new   0:13  mobile.events.data.microsoft.com tcp/443    answered
New (1)
  microsoft.com  mobile.events.data.microsoft.com
Gone (0)
Unchanged (0)
```

</details>

<details>
<summary><b>Bütün komutlar</b></summary>
<br>

| | |
| --- | --- |
| `who-dialed record IMAGE` | Bir imajı kaydeder, her adresi ilk bağlandığı anda yazar. |
| `who-dialed compare OLD NEW` | İki sürümü yan yana kaydeder. Yeni sürüm yeni bir siteye bağlanıyorsa çıkış kodu 3 olur. |
| `who-dialed update` | `images.toml` içindeki imajlara bakar, kaydı olmayan her sürümü kaydeder. |

İmajın ihtiyaç duyduğu ayarları `-e AD=değer` ve `--volume /yol` ile ver. Bir kapatma ayarını denemek için bir kez onsuz, bir kez onunla kaydet. Depoyu klonladıysan `python -m who_dialed` aynı işi hiçbir şey kurmadan yapar.

</details>

## Özellikler

<table>
  <tr>
    <td width="50%"><img src="docs/images/bill.webp" alt="LocalAI'ın ilk 15 dakikası, basılmış telefon faturası olarak: üç saniye sonra github.com, on iki saniye sonra huggingface.co"><br><b>Faturayı oku.</b> Her ilk bağlantı, saati, nedeni ve nasıl kapatılacağıyla.</td>
    <td width="50%"><img src="docs/images/board.webp" alt="On iki imajın github.com'a takılı olduğu bir telefon santrali"><br><b>Aynı hattı kim kullanıyor?</b> Bir site seç, ona bağlanan imajlar yansın.</td>
  </tr>
  <tr>
    <td><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/stack-dark.webp"><img src="docs/images/stack-light.webp" alt="Üç servisli bir compose dosyasıyla Check my stack sayfası. İkisi birilerine bağlanıyor, biri kimseye bağlanmamış."></picture><br><b>Kurulumunu kontrol et.</b> Compose dosyanı yapıştır, eklenecek satırları al.</td>
    <td><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/directory-dark.webp"><img src="docs/images/directory-light.webp" alt="Telefon rehberi gibi dizilmiş bütün imajlar ve her birinin kaç adrese bağlandığı"></picture><br><b>Bir imaj ara.</b> Ya da bir adres ara, ona bağlanan herkesi gör.</td>
  </tr>
</table>

| | |
| --- | --- |
| **Sürüm sürüm** | Değişiklik iki kayıttan hesaplanır, elle yazılmaz. |
| **Açıklamalı** | Bir adrese neden bağlanıldığı ve belgelerle kaynak kodun söylediği kadarıyla ne gönderildiği, ikisine de bağlantıyla. |
| **Denenmiş ayarlar** | Mümkün olan yerde imajı o ayarla yeniden başlattık ve bağlantının kesilip kesilmediğini yazdık. |
| **Akış** | Başlayan ve biten her bağlantı, [Atom akışı](https://who-dialed.emreocel.com/feed.xml) olarak. |
| **Kütüphaneye göre** | Birden çok imajın içinde bağlantı kuran [kütüphaneler](https://who-dialed.emreocel.com/libraries.html) ve her imajın ayarı. |
| **Açık veri** | [`data/`](data) içinde her sürüm için bir JSON dosyası, hepsi bir arada [tek dosyada](https://who-dialed.emreocel.com/api/index.json). |

## Ne bulduk

| | |
| --- | --- |
| Kaydedilen imaj, 222 sürümle | 149 |
| Daha kimse açmadan birilerine bağlanan | 57 |
| Kimseye bağlanmayan | 92 |
| Hiç belge bulamadığımız bağlantı | 87 bağlantıda 9 |
| Kapatma ayarıyla yeniden başlatılan ve bağlantısı kesilen imaj | 40 imajda 34 |

<sub>26 Aralık 2026 itibarıyla. Liste kimin arandığını söyler, aramanın yanlış olduğunu söylemez.</sub>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/timeline-dark.webp">
  <img src="docs/images/timeline-light.webp" alt="Bağlantı ne zaman başladı? ONNX Runtime microsoft.com'a bağlanıyor: Immich makine öğrenmesi 3.3.0'dan beri, 3.3.6'da bitti, LibreTranslate 1.10.0'dan beri. Liquibase liquibase.com'a bağlanıyor: Keycloak 26.4.0'dan beri, Metabase 0.55.10'dan beri, 0.63.1.3'te bitti, Traccar 6.9.0'dan beri, 6.10.0'da bitti." width="100%">
</picture>

**Beş imajda bağlantı bir kütüphaneyle geldi.** Kütüphane kullanım bildirimini varsayılan olarak açmıştı, imaj güncellemeyi aldı ve imajın sürüm notlarında bundan söz edilmedi. Keycloak'ta bir başkası bizden birkaç gün önce [aynısını ölçtü](https://github.com/keycloak/keycloak/issues/56089#issuecomment-7968786238).

<details>
<summary><b>Beşi tablo olarak</b></summary>
<br>

| İmaj | İçindeki kütüphane | Bağlandığı yer | Hangi sürümden beri | Ne zamana kadar |
|---|---|---|---|---|
| Immich makine öğrenmesi | ONNX Runtime | Microsoft | 3.3.0, Ekim 2026 | 3.3.6 |
| LibreTranslate | ONNX Runtime | Microsoft | 1.10.0, Kasım 2026 | 22 Aralık 2026 tarihli `latest` imajında sürüyor |
| Keycloak | Liquibase | liquibase.com | 26.4.0, Eylül 2025 | 26.8.4 sürümünde sürüyor |
| Metabase | Liquibase | liquibase.com | 0.55.10, Temmuz 2025 | 0.61.9, 0.62.5.2, 0.63.1.3 |
| Traccar | Liquibase | liquibase.com | 6.9.0, Ağustos 2025 | 6.10.0 |

Her değişikliğin iki yanından sürüm kaydettik: biri bu şirkete bağlanıyor, diğeri bağlanmıyor. Her imajın ayarı [kütüphane listesinde](https://who-dialed.emreocel.com/libraries.html).

</details>

**Güncellemeler bunu iki yönde de değiştiriyor.** Bir yıl içinde 5 imaj daha yeni bir siteye bağlanmaya başladı, örneğin 2.41.0 ile Portainer ve 2026.11.0 ile Home Assistant. Tautulli ters yöne gitti: 2.18.0'dan beri kurulum bitmeden Google Analytics'e bağlanmıyor.

**Bir ayar her zaman adının söylediğini yapmıyor.** 40 imajı, bağlantıyı durduracak gibi görünen bir ayarla yeniden başlattık. 34 imajda bağlantı kesildi. Radarr, Sonarr ve Prowlarr'da analitik kapatılınca bağlantı sürüyor. Lisanssız Directus `TELEMETRY=false` ayarını yok sayıyor, bunu belgesi de söylüyor.

**Bu iş kolay da olabiliyor.** Pocket ID kendiliğinden bağlandığı her yeri, durduran ayarıyla birlikte [tek sayfada](https://pocket-id.org/docs/advanced/hardening) yazıyor. İlk açılışta bunların ikisine bağlandı, iki ayarla birlikte hiçbirine.

**Çoğu sıradan şeyler.** Bağlantıların yaklaşık üçte biri güncelleme kontrolü, yaklaşık altıda biri kullanım istatistiği. Kalanı model, simge, eklenti listesi ya da fiyat gibi şeyler indiriyor. 87 bağlantının 28 tanesi yalnızca kısmen belgelenmiş.

## Yayımlamadan önce yakala

Eylül 2026'da Immich'in makine öğrenmesi imajı, içindeki ONNX Runtime kütüphanesini güncelledi. Kütüphane telemetriyi varsayılan olarak açmıştı. 3.3.0 sürümünden itibaren imaj açıldıktan saniyeler sonra Microsoft'a bağlandı. Geliştiriciler bunu [3.3.6](https://github.com/immich-app/immich/releases/tag/v3.3.6) sürümünde kapattı ve gözden kaçırdıklarını sürüm notunda yazdı.

İmaj yayımlıyorsan iş akışın yeni derlemeyi yayımdaki sürümle karşılaştırabilir:

```yaml
- uses: emreocell/who-dialed@v1
  with:
    old: ghcr.io/me/app:latest
    new: app:${{ github.sha }}      # bu makinede az önce derlenen imaj
    options: -e MODE=demo           # imajın açılması için gereken ayarlar
    allow: example.org              # bilerek eklediğin siteler
```

Yeni derleme, yayımdaki sürümün bağlanmadığı bir siteye bağlanırsa adım başarısız olur ve listeyi iş özetine yazar. Immich'te bunu görmek 13 saniye sürerdi.

## Nasıl çalışıyor

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/flow-dark.webp">
  <img src="docs/images/flow-light.webp" alt="Yeni sürüm ve ondan önceki sürüm 15'er dakika kaydedilir: tek başına, varsayılan ayarlarla, yerel ağlar engelli, kullanıcısız. Karşılaştırma imajın kime, neden bağlandığını ve nasıl kapatılacağını söyler, başlayan ve biten bağlantıların akışını besler ve kullanıcılar fark etmeden önce başarısız olan bir kontrol sağlar." width="100%">
</picture>

1. Küçük bir yardımcı konteyner kendine ait bir ağ açar. Yerel adresleri, posta ve dosya paylaşımını engeller, dışarı giden paketleri kaydeder.
2. İmaj bu ağa katılır ve varsayılan ayarlarıyla başlar. Hiçbir port açılmaz, bilgisayarından hiçbir şey bağlanmaz.
3. Kimse kullanmaz. 15 dakika sonra iki konteyner de silinir. Hiç port açmayan bir sürüm kaydedilmez, çünkü düzgün açılmamış olabilir.
4. Adresin adı bağlantının kendi TLS selamlamasından ya da HTTP isteğinden gelir, bunlar yoksa ondan önceki DNS cevabından. Adresler [Public Suffix List](https://publicsuffix.org/) ile alan adına göre toplanır.

Açıklamaların taslağı yapay zekâ modelleriyle, belgelerden ve kaynak koddan yazıldı. Her biri kaynağına bağlantı verir, yani kontrol edebilirsin. Yanlış olanı [düzeltebilirsin](CONTRIBUTING.md).

Zamanlanmış bir iş akışı altı saatte bir yeni sürümleri arar. Kendinden önceki sürümün bağlandığı yerlere bağlanan bir sürüm siteye kendiliğinden girer. Yeni ya da kaybolan bir bağlantı, bir insan bakana kadar pull request'te bekler. Başkalarının imajlarını çalıştıran işin hiçbir gizli anahtarı yoktur ve bu depoya yazamaz.

## Bilmen gerekenler

- Bir kayıt tek sürümün, tek açılışın ve 15 dakikanın kanıtıdır. Kullanıcı, tamamlanmış kurulum ya da daha uzun süre isteyen bağlantılar görülmez.
- Daha uzun süre pek bir şey değiştirmedi: 52 imaj daha uzun da çalıştı, 1 ile 14 saat arasında, 19 tanesi en az 6 saat. İlk 15 dakikadan sonra yeni bir siteye bağlanan bir tane çıktı: Sonarr, üç saat sonra thexem.info.
- Kayıtların 256 tanesini birkaç saat arayla iki kez aldık. 255 tanesi iki seferde de aynı sitelere bağlandı. Kalan biri sınırı gösteriyor: Metabase güncellemeyi günde iki kez, rastgele bir saatte kontrol ediyor ve iki kaydından yalnızca biri buna denk geldi.
- Şifreli bağlantıların içeriği bilinmez. Ne gönderildiği belgelerden ve kaynak koddan yazılır.
- Birden çok ad aynı IP adresini paylaşabilir. Kendi adını taşımayan bağlantıya, o adres için en son sorulan ad yazılır. Hiç sorgu görülmediyse yalnızca IP adresi gösterilir.
- İmajlar amd64 üzerinde ve tek bir ağdan çalışır. Bir servis başka yerde farklı cevap verebilir.
- "Ayar bulamadık" sözü, belirtilen tarihte aradık ve bulamadık demektir. Öyle bir ayar yoktur demek değildir.

## Belgeler

[Tasarım ve yöntem](DESIGN.md) · [Kayıtlar](data) · [Açıklamalar](reasons) · [İmaj listesi](images.toml) · [Katkı](CONTRIBUTING.md) (İngilizce)

İlgili çalışmalar: [phonehome](https://github.com/12burb/phonehome) binlerce uygulamanın telemetri ve güncelleme çağrılarını kaynak kodundan listeler. [DockerGym](https://www.securitee.org/files/dockergym_raid2025.pdf) makalesi çok sayıda Docker Hub imajının trafiğini bir kez kaydetti. Bu proje küçük bir ölçümü her sürüm için tekrarlar.

## Katkı

İmaj ekle, bir açıklamayı düzelt ya da bir kapatma ayarını dene. Nasıl yapılacağı [CONTRIBUTING.md](CONTRIBUTING.md) içinde, çoğu bir metin dosyasına tek kayıt eklemek kadar.

## Lisans

Kod, kayıtlar ve açıklamalar [MIT](LICENSE) lisansı altındadır. [Public Suffix List](https://publicsuffix.org/) kendi lisansını (MPL-2.0) korur. Yazı tipleri Manrope ve Geist Mono, [Open Font License](site/assets/OFL.txt) altındadır. Telefon görselleri bir görüntü modeliyle yapıldı.

İmaj adları ve markalar sahiplerine aittir. Bu projenin onlarla bir bağı yoktur.

<p align="center">
  <br>
  <sub>Yapan: <a href="https://github.com/emreocell">Emre Öcel</a> · <a href="https://emreocel.com">emreocel.com</a></sub>
</p>
