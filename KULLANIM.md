# GIF Atölyesi — Kullanım

Videodan Discord pp ve banner GIF'i çıkarır. **GIF Atölyesi** kısayoluna çift tıkla.

## Hızlı yol
1. Videoyu pencereye sürükle ya da `Yapılacak` klasörüne at (`Videolar\GIF Atölyesi` içinde, sol alttaki **Yapılacak** düğmesi açar). Çözümleme kendiliğinden başlar (3 dakikalık video yaklaşık 1 dakika).
2. **Adaylar**'da beğendiklerine tıkla. Uygulamanın iyi bulduklarını işaretli gelir.
3. **GIF üret**'e bas. Dosyalar `Yapılacak/<set adı>/pp` ve `banner` içine yazılır.
4. **Üretilenler**'de bak, beğenmediğini sil (Geri Dönüşüm Kutusu'na gider).
5. **Setler'e gönder**. GIF'ler `Setler/<set adı>` altına taşınır, `OKU_BENI.md`'ye eklenir. Videonun ne olacağını o anda seçersin.

## Kalite artırma
GIF üretilirken her kare Real-ESRGAN ile netleştirilir: çizgiler keskinleşir, sıkıştırma lekeleri silinir. Seçimi **GIF üret** düğmesinin yanındadır.
- **Hızlı:** varsayılan. Çizimi bozmadan temizler.
- **Güçlü:** 5-7 kat yavaş. Bulanık videoda işe yarar, bazı çizimlerde çizgilere iz bırakabilir.
- **Kapalı:** özgün görüntü. Piksel tarzı videolarda kendiliğinden kapalı gelir, çünkü model o tarzı bozar.

Izgaradaki ve düzenleyicideki önizleme küçük ve ham görüntüdür. Artırılmış hâlini üretmeden görmek için **Önce/sonra**'ya bas, çizgiyi sürükle; iki kaliteyi de orada karşılaştırabilirsin.

Kaliteyi ya da klibi sonradan değiştirirsen **Üretilenler**'de eski kalan GIF'ler işaretlenir, **Değişenleri yeniden üret** hepsini tazeler.

## Öbür özellikler
- **pp montajı yap, Banner montajı yap:** Aynı türden en az iki klip seçince çıkar. Seçili pp'leri ya da banner'ları arka arkaya tek GIF'te birleştirir. Sırayı, sahne başına süreyi ve hızı montaj penceresinden değiştir.
- **GIF netleştir:** Elindeki GIF ya da resmi temizler, istersen pp, banner ya da iki kat boyutuna getirir. Kırpma yüze göre yapılır; **pp, yüze yakın** seçersen geniş bir resimden doğrudan yüz pp'si çıkar. Özgün dosya değişmez, sonuç `Yapılacak/netlestirilen` klasörüne yazılır.
- **Ritme oturt** (düzenleyicide): Döngü uzunluğunu müziğin vuruşuna denk getirir. Yalnız sesli ve ritmi belirgin videoda çıkar; videoyu sesli indir.
- **Geniş tut** (düzenleyicide): Kadrajı dışa doğru genişletir. Kafası daireye sığmayan yakın planlarda işe yarar. Videonun bittiği yerde kenar bulanık dolar. Uygulama gereken pp'lerin geniş eşini kendisi de önerir, adı `_genis` ile biter.
- **Setler** (sol altta): Bitmiş setlerini ve `pp`, `banner` alt klasörü olan öbür klasörlerini profilde gösterir. Her pp'nin yanına adı en çok benzeyen banner gelir, beğenmezsen başka banner'a tıkla. Buradan tek ikiliyi ya da setin bütün pp'lerini preset yapabilirsin. Setlere dokunulmaz.
- **Profilde gör → preset yap:** pp ve banner ikilisini Equicord preseti olarak `Profil_Presetleri` klasörüne yazar. Discord'da Ayarlar → Profile Sets → Import → **Merge**. Override seçme, eski presetlerini siler. İsim, renk ve dekorasyon en yeni presetinden kopyalanır.

Başka bir programdayken uzun iş biterse görev çubuğundaki simge yanıp söner.

## Renkli noktalar
| Renk | Anlamı | Dosya adı |
|---|---|---|
| Yeşil | Kusursuz döngü, başa dönüş görünmez | `_loop` |
| Sarı | Son kareler ilk karelere yumuşakça erir | `_loopsuz` |
| Mavi | İleri-geri oynar | `_loopsuz` |
| Gri | Düz tekrar, başa dönüş görünebilir | `_loopsuz` |

Adı `_tam` ile bitenler sahnenin tamamıdır. `_birlesik` ile bitenler, araya giren parlama ya da yazı yüzünden bölünmüş bir çekimi tek klipte toplar; içinde başka görüntü olabileceği için işaretsiz gelir. `_genis` ile bitenler aynı klibin daha geniş kadrajlı eşidir. `montaj` ile başlayanlar birleştirilmiş pp'lerdir. Aynı sahnenin pp ve banner'ı aynı adı taşır, takım olarak kullanılabilir.

## Düzenleyici
Bir klibe çift tıkla ya da **Düzenle**'ye bas. Değişiklikler kendiliğinden kaydedilir; **Geri al** açtığın ana döndürür.
- Pembe kutuyu sürükle, köşesinden boyutlandır. pp'de kesik çizgi Discord dairesidir.
- Alttaki şeritte kırmızı tutamaklar başlangıç ve bitiştir. Sarı kesik çizgi sahne sınırıdır, geçmemeye çalış.
- En alttaki ince şerit bütün videodur. Tıklayınca klip o sahneye taşınır ve oradaki yüze göre kadrajlanır.
- **Önce/sonra** durduğun karenin netleştirilmiş hâlini gösterir.
- **En iyi döngüyü bul** seçtiğin yerin yakınında öneri verir.
- **Kadraj karakteri izlesin** hareket eden karakteri ortada tutar.

| Tuş | İş |
|---|---|
| Boşluk | Oynat / durdur |
| Sol, sağ ok | Bir kare (Shift ile 10 kare) |
| I, O | Buradan başlat, burada bitir |
| Esc | Kapat |

Izgarada: oklarla gez, Enter ya da E ile düzenle, Boşluk ile seç, Delete ile adayı sil. Yanlış sildiysen çıkan iletideki **Geri al**'a bas.

## Sorun olursa
- Açılmıyorsa [kurulum dosyasını](https://github.com/LogStormKing/gif-atolyesi/releases/latest) indirip yeniden kur; videoların, GIF'lerin ve kayıtların silinmez. Uygulama penceresi açılamazsa Chrome ya da Edge penceresinde kendiliğinden açılır.
- Ekran kartı kullanılamazsa iş işlemciyle sürer, yalnız yavaşlar. Hangisinin çalıştığı Ayarlar'da yazar.
- Disk dolar ya da uygulama iş ortasında kapanırsa yarım GIF bırakılmaz; videoyu açıp yeniden **GIF üret**'e bas.
- Ayrıntılı günlük: `%LOCALAPPDATA%\GIF Atolyesi\gunluk.txt`.
- Aynı klasör uygulamanın çalışma kaydıdır (kaynaktan çalıştırınca `veri` klasörü); Ayarlar'dan biten projelerin geçici dosyalarını silebilirsin.
- Hiçbir şey internete gönderilmez.

## Geliştirme
Testler: `.venv\Scripts\python -m pytest -q testler`. Penceresiz çalıştırma: `.venv\Scripts\python baslat.pyw --sunucu`.
Deneme yaparken `ATOLYE_VERI` ortam değişkenini başka klasöre ver ki gerçek kayıtlar karışmasın.
`ATOLYE_ISLEMCI=1` ekran kartını, `ATOLYE_TARAYICI=1` uygulama penceresini devre dışı bırakır (yedek yolları denemek için).
Yapı ve kurallar `PLAN.md` içinde.
