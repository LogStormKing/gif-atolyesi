# GIF Atölyesi — Plan

Videodan Discord pp ve banner GIF'i çıkaran, bilgisayarda çalışan yarı otomatik uygulama.
Uygulama adayları bulup hazırlar; hangisinin güzel olduğuna kullanıcı karar verir.

## 1. Kurallar (önceki işlerde öğrenilenler)

| # | Kural | Uygulamadaki karşılığı |
|---|---|---|
| K1 | Klip tek sahnede kalmalı, tek kare bile sızmamalı | Zıplamaya dayanıklı sahne ayırma + kenar kırpma + çıktı denetimi |
| K2 | Son, başa sert atlamamalı | Döngü arama; yoksa yumuşak geçiş ya da ileri-geri |
| K3 | Çok kısa olmasın, 2,5–6 sn iyi; kısa ama kusursuz döngü olur | Puanlamada uzunluk; kısa kusurluya ceza |
| K4 | Yüz kareye ortalı, daireden taşmasın | Yüz + kafa modeli, Discord daire önizlemesi, ortalama denetimi |
| K5 | Karakter hareket ederse kırpma izlesin | Yumuşatılmış takip yolu (zıplamayı yok etmez) |
| K6 | Kamera uzaklaşan kısmı alma | Yüz boyu küçülen bölüm kesilir / puanı düşer |
| K7 | Kamera hareketinde ileri-geri kötü | Sürüklenme ölçülür, o zaman yumuşak geçiş seçilir |
| K8 | Siyah şeritli pp olmaz | Şerit algılama, kırpma alanı şeridin içinde |
| K9 | Seçimi geniş tut, beğenilmeyeni kullanıcı siler | Bütün adaylar gösterilir, iyiler işaretli gelir |
| K10 | pp 480×480, banner 1020×360, 10 MB altı | Ayarlanabilir, boyut merdiveniyle garanti |
| K11 | `Yapılacak` hiç silinmez | Yalnızca uygulamanın kendi set alt klasörü kaldırılır, o da boşsa |
| K12 | Onaylananlar `Setler/<ad>/{pp,banner,kaynak}` altına | "Setler'e gönder", rehbere satır ekler |
| K13 | Silinen şey geri alınabilsin | Her silme Geri Dönüşüm Kutusu'na |

## 2. Yapı

- **Motor:** Python (kendi `.venv` ortamı), ffmpeg, OpenCV, numpy, ONNX (ekran kartı varsa DirectML).
- **Pencere:** pywebview (WebView2). Açılmazsa Chrome/Edge uygulama penceresi, o da yoksa varsayılan tarayıcı.
- **Arayüz ↔ motor:** yalnızca 127.0.0.1, rastgele oturum anahtarı. Hiçbir video dışarı gitmez.

```
GIF_Atolyesi/
  GIF Atölyesi.lnk     çift tıkla aç
  baslat.pyw           giriş noktası
  kur.bat              ortamı ve modelleri yeniden kurar
  atolye/
    ayar.py            ayarlar, yollar
    video.py           ffprobe, vekil video, kare okuma
    sahne.py           sahne ayırma, siyah şerit
    yuz.py             yüz/kafa bulma, izleme
    dongu.py           döngü arama, bitiş türü seçimi, vuruşa oturtma
    ritim.py           müziğin vuruşunu bulma
    aday.py            kadraj, puan, aday üretimi, montaj
    uret.py            önizleme ve tam kalite GIF
    netlik.py          kalite artırma (Real-ESRGAN), piksel çizim ayrımı
    gorsel.py          hazır GIF/resim netleştirme
    preset.py          Equicord ProfileSets dosyası yazma
    hazir.py           bitmiş setleri bulma, pp ile banner'ı adından eşleştirme (yalnız okur)
    ekrankarti.py      ONNX modellerinin tek sıradan geçtiği kapı (koşut DirectML çöküyor), hata olursa işlemciye geçiş
    dosyasec.py        Windows dosya seçme penceresi (kitaplığınki takılıyor)
    denetim.py         çıktı denetimi
    setler.py          Setler'e taşıma, rehber, çöp kutusu
    proje.py           kayıt/yükleme
    isler.py           iş kuyruğu, iptal
    sunucu.py          yerel HTTP
  web/                 arayüz
  modeller/            yuz, kafa (deepghs, MIT); netlik_hizli, netlik_guclu (Real-ESRGAN, BSD-3)
  veri/                proje kayıtları, vekil videolar, önizlemeler, günlük (kurulu sürümde %LOCALAPPDATA%\GIF Atolyesi)
  paket/               kurulum exe'si: atolye.spec (PyInstaller), kurulum.iss (Inno Setup), derle.py, dene.py
  testler/
```

## 3. Akış

1. **Ekle:** `Yapılacak`'a atılan video kendiliğinden görünür; sürükle-bırak ya da "Video seç" de olur.
2. **Çözümle**
   1. ffprobe: boyut, dönme, piksel oranı, süre.
   2. Tek geçişte 30 fps'e sabitlenmiş vekil video (854 px) + küçük kareler. Piksel tarzı çizim mi diye bakılır.
   3. Sahne ayırma: yeni kare, önceki 1,6 sn'deki **hiçbir** kareye benzemiyorsa kesimdir. Böylece ritimle zıplayan çizim sahte kesim üretmez.
   4. Geçiş/sızıntı kareleri kenardan kırpılır. Sahne çıkmayan boşluklarda karakter yerinde dururken arkası hızla değişiyorsa (yüz aynı yerde, aynı çizim) o bölüm tek klip sayılır.
   5. Saniyede 5 karede yüz ve kafa bulunur, sahne içinde kişilere ayrılır.
   6. Her sahnede pp ve banner kadrajı ayrı ayrı döngü aranır.
   7. Video sesliyse vuruş bulunur; eşit değerdeki döngülerden vuruşa denk geleni seçilir.
   8. Puanlanır, iyi olanlar işaretlenir (birbirinin aynısı olanlardan yalnız biri), önizlemeler üretilir.
3. **Seç:** hareketli ızgara, daire maskesi, sıralama/filtre.
4. **İnce ayar:** kadraj sürükleme, başlangıç/bitiş, bitiş türü, hız, ayna, takip, ad.
5. **Üret:** `Yapılacak/<set>/{pp,banner}` içine tam kalite GIF. Kareler kesildikten sonra Real-ESRGAN ile netleştirilir (kapalı / hızlı / güçlü; piksel çizimde kendiliğinden kapalı). Ardından otomatik denetim.
6. **Gönder:** `Setler/<set>`'e taşı, videoyu `kaynak/`'a koy (ya da bırak / çöpe at), rehbere ekle.

## 4. Yapılacaklar

### Motor
- [x] Ayar dosyası, bozuksa varsayılana dönme
- [x] ffprobe okuma: dönme, SAR, süre, bozuk dosya hatası
- [x] Vekil + küçük kare tek geçişte, ilerleme yüzdesi, iptal
- [x] Uzun videoda bellek sınırı
- [x] Zıplamaya dayanıklı sahne ayırma
- [x] Kenar/sızıntı kırpma
- [x] Siyah şerit algılama
- [x] ONNX yüz + kafa, model yoksa hareket/renk tabanlı yedek
- [x] Kişi izleme, takip yolu
- [x] Döngü arama (dikişte hız sürekliliğiyle)
- [x] Bitiş türü: kusursuz / yumuşak geçiş / ileri-geri / düz
- [x] pp ve banner kadrajı, puan, öneri işareti
- [x] Önizleme (küçük animasyonlu WebP)
- [x] Kare kesinliğinde tam kalite üretim
- [x] 10 MB merdiveni
- [x] Kesimden sonra kalite artırma
- [x] Parlamayla bölünen çekimi birleşik aday olarak sunma
- [x] Çıktı denetimi: boyut, sızıntı, dikiş, yüz ortalama

### Dosya işleri
- [x] `Yapılacak` izleme (kopyalanması bitmemiş dosyayı bekle)
- [x] Setler'e taşıma: var olanın üstüne yazmama, sayıyı doğrulama
- [x] Kaynak video seçenekleri
- [x] Rehbere satır ekleme/güncelleme, önce yedek
- [x] Geri Dönüşüm Kutusu

### Sunucu
- [x] İş kuyruğu, ilerleme, iptal, hata iletisi
- [x] Oturum anahtarı, Host denetimi, yol dışına çıkma engeli
- [x] Video için aralıklı (Range) okuma
- [x] Tek kopya çalışma

### Arayüz
- [x] Video listesi, durum, ilerleme
- [x] Aday ızgarası, daire önizleme, süzgeç, sıralama, toplu seçim
- [x] Düzenleyici: kadraj, zaman çubuğu, ilk/son kare karşılaştırma, en iyi döngüyü bul
- [x] Elle yeni pp/banner ekleme, kopyalama, silme, bütün video şeridinden sahne değiştirme
- [x] Üretilenler sekmesi, denetim uyarıları
- [x] Discord profil önizlemesi
- [x] Ayarlar, klavye kısayolları, boş/hata durumları

### Teslim
- [x] Kısayol + simge, kur.bat, KULLANIM.md
- [x] Birim testleri + uçtan uca test
- [x] Gerçek videolarla arayüzden deneme
- [x] Hata kontrolü ve özellikler (1.1.0, aşağıda)
- [x] İkinci hata taraması ve yeni özellikler (1.2.0, aşağıda)
- [x] Son hata taraması (1.2.1, yalnız hata, aşağıda)

### 1.1.0
Düzeltilenler:
- [x] Uygulama penceresinde **Video ekle** hiçbir şey açmıyordu (kitaplığın dosya penceresi takılıyordu), üstelik takılan çağrı uygulamanın bir daha açılmasını engelliyordu
- [x] Önizlemeler ilk kareden sonra kareli görünüyor, son kare düşüyordu (kalite ayarı kodlayıcıya hiç ulaşmıyordu)
- [x] Yarım yazılan, bozuk ya da kilitli kayıt dosyası; dolu disk; iş ortasında kapanma; aynı adlı setler
- [x] Setler'e gönderilmiş GIF'in yeniden üretimde üstüne yazılması ya da silinmesi
- [x] Yeniden çözümlemede `_2` ekleri; elle yapılan değişikliklerin kaybolması
- [x] Ekran kartı hatasında bütün işlerin düşmesi; iki kopyanın aynı anda açılması
- [x] Birbirinin aynısı adayların hepsinin işaretli gelmesi; yüzsüz ya da çoğu boş klipten pp önerilmesi; pp'de yüzün ortadan kayması
- [x] Kayan arka planda gereksiz bölme (r906, 131,8-134 sn), kısa ve yakınlaşan çekimin atlanması (r906, 66 sn), arkası hızla değişen dansların hiç bulunmaması (chopil, nomad)

Eklenenler:
- [x] Önce/sonra karşılaştırması
- [x] Hazır GIF ve resim netleştirme
- [x] Montaj pp
- [x] Equicord preset dışa aktarma
- [x] Ritme oturan döngü
- [x] Silmede ve düzenlemede geri al, değişen GIF'leri topluca yeniden üretme

### 1.2.0
Düzeltilenler:
- [x] Model yüklenirken **Elle pp**'ye basınca uygulama kalıcı olarak takılıyordu
- [x] Yüz arama, ilk videodan farklı boyutlu videoda 10 kat yavaştı (dikey videodan sonra yatay gibi)
- [x] Büyük resim netleştirme ayrıntı siliyordu; artık karo karo işleniyor ve arada durdurulabiliyor
- [x] Kilitli `proje.json` boş kayıtla eziliyordu; rehberin satır sonları karışıksa set eklenmiyordu; reddedilen ayarın yarısı uygulanıyordu
- [x] Şablon klasörü değişince bekleyen GIF'ler gönderilemiyordu; sesi bozuk video hiç açılmıyordu; durdurulan yeniden çözümleme "gönderildi" bilgisini siliyordu
- [x] Aynı yerde duran farklı karakterler tek klibe karışıyordu (chopil, 162. sn)
- [x] Banttan büyük yüzde banner gözleri kesiyordu
- [x] Arayüz: montajda sıra değişince yanlış küçük resim, önce/sonra'da eski kare, bütün adaylar silinince üretilenlere ulaşılamaması, hızlı seçimlerin karışması
- [x] Döngü arama 2-3 kat hızlandı, sonuçları birebir aynı

Eklenenler:
- [x] Geniş kadraj: videonun yetmediği yer bulanık dolar, gereken pp'lere kendiliğinden önerilir
- [x] Hazır setleri profilde görme, tek tıkla bütün setten preset
- [x] Hazır resimde yüze göre kırpma, yüze yakın pp
- [x] İş bitince görev çubuğunda haber

### 1.2.1
Yalnız düzeltme:
- [x] Üretilen GIF önizlemeden farklı olabiliyordu: `.ts` videoda bozuk gri kareler, kare hızı değişken videoda (ekran kaydı gibi) klibin başında sonraki sahneden kare, 8 fps ve altında bir kare kayma
- [x] Arkası hızla değişen dans klibine önceki çekimden tek kare giriyordu (chopil, 162,6. sn)
- [x] Uzun ve kesintisiz dikey videoda bellek 7,9 GB'a çıkıyordu, şimdi 4,4 GB
- [x] Açılışta ayar dosyası kilitliyse ayarlar sıfırlanıyordu; takılı olmayan diskteki şablon klasörü unutuluyordu
- [x] Arayüz: **Sil**'e çift tıklayınca ve Delete tuşu basılı kalınca birden çok klip siliniyordu; art arda iki kadraj sürüklemesinin ikincisi kayboluyordu; silinenler geri alınınca sıra bozuluyordu; değişiklik geri alınınca eski önizleme görünebiliyordu
- [x] İş sürerken X'e her basışta yeni bir kapatma sorusu açılıyordu; iş başlarken liste okunursa seyrek olarak hata çıkıyordu
- [x] Tarayıcıda açıkken: düzenleyici açıkken video bırakmak düzenlemeyi yanlış videoya yazıyordu; aynı videoyu yeniden bırakmak `Yapılacak` içinde ikinci kopya bırakıyordu

### 1.3.0
- [x] Tek dosyalık kurulum: Python, ffmpeg ve modeller içinde, yönetici izni istemez
- [x] Kurulu sürümde kullanıcının dosyaları `Videolar\GIF Atölyesi`'nde, kayıtlar `%LOCALAPPDATA%\GIF Atolyesi`'nde; güncelleme ve kaldırma onlara dokunmaz
- [x] Küçük ya da ölçeklemesi yüksek ekranda pencere taşıyor, alttaki düğmeler görünmüyordu; artık büyütülmüş açılır

### 1.3.1
- [x] Sesi ortasında bozulan video (TikTok'tan indirilenler gibi) "Video çözülemedi" diye reddediliyordu; artık sessiz işleniyor

Yeni sürüm çıkarma: `atolye/__init__.py`'de `SURUM`'u artır, `paket/SURUM_NOTU.md`'yi yaz, `v<sürüm>` etiketini gönder. GitHub derler ve temiz Windows'ta kurup dener. Geçerse dosyayı indirip sürümü aç:
```
gh run download -n kurulum
gh release create v1.3.1 GIF_Atolyesi_Kurulum.exe --verify-tag --title "GIF Atölyesi v1.3.1" --notes-file paket/SURUM_NOTU.md
```
Önce denemek için `deneme/…` adlı dala gönder.

## 5. Bilinen eksikler
Onaylı setlerle karşılaştırma (`testler/onayli_kiyas.py`, Setler'e yalnız okuma) 103 GIF'i videolarda buluyor: 84'ü işaretli, 18'i işaretsiz aday olarak geliyor, 1'i hiç gelmiyor.

| Set | İşaretli | İşaretsiz | Yok |
|---|---|---|---|
| nomad_worker | 39 | 2 | 0 |
| chopil_lucky_bon_bon_miku | 17 | 1 | 0 |
| humans_are_cats_tianyi | 10 | 4 | 0 |
| r906_wonder_miku | 3 | 7 | 1 |
| dont_let_me_down_gumi | 7 | 0 | 0 |
| deco27_gesture_miku | 7 | 0 | 0 |
| wimpy_fall | 1 | 4 | 0 |

- r906, 2,4. sn: karakter başını sürekli çevirdiği için bölüm sahne sayılmıyor.
- Güçlü kalite ekran kartında bile GIF başına yarım dakikayı bulabiliyor.

## 6. Sonraki özellik adayları
Kurulum dosyasını imzalama, WebP/AVIF çıktı, montajda ritme göre kesme.
