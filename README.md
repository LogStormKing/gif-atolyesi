# GIF Atölyesi

Videodan Discord profil resmi (pp) ve banner GIF'i çıkaran Windows uygulaması. Çizgi film ve anime tarzı videolar için yapıldı. İyi anları kendisi bulur, sen beğendiklerini seçersin.

## Ne yapar
- Videoyu sahnelere ayırır, karakterin yüzünü bulur ve kadrajı ona göre ayarlar.
- Başa dönüşü belli olmayan döngüler arar.
- Kesilen kareleri Real-ESRGAN ile netleştirir.
- 480×480 pp ve 1020×360 banner üretir, boyutu 10 MB'ın altında tutar.
- Sonucu Discord profilinde önizler, istersen Equicord ProfileSets preset'i olarak kaydeder.

Her şey bilgisayarında çalışır, videolar dışarı gönderilmez. Kurulduktan sonra internet gerekmez.

## Kurulum
Windows 10 ya da 11 (64 bit) ve yaklaşık 1 GB boş yer gerekir. Ekran kartı işi hızlandırır ama şart değildir.

1. **[GIF_Atolyesi_Kurulum.exe'yi indir](https://github.com/LogStormKing/gif-atolyesi/releases/latest/download/GIF_Atolyesi_Kurulum.exe)**
2. Çift tıkla. "Windows kişisel bilgisayarınızı korudu" yazarsa **Ek bilgi**'ye, sonra **Yine de çalıştır**'a bas.
3. Kurulum bitince uygulama açılır. Sonra masaüstündeki ya da Başlat menüsündeki **GIF Atölyesi** ile aç.

Python, ffmpeg ve modeller dosyanın içindedir, başka bir şey kurman gerekmez. Yönetici izni istemez. Uyarı, dosya ücretli bir sertifikayla imzalanmadığı için çıkar; dosyayı [GitHub bu depodaki koddan derler](https://github.com/LogStormKing/gif-atolyesi/actions/workflows/kurulum.yml).

Videolar ve GIF'ler `Videolar\GIF Atölyesi` klasöründe durur. Uygulamayı kaldırmak onları silmez.

## Belgeler
- [KULLANIM.md](KULLANIM.md): nasıl kullanılır, kısayollar, sorun giderme
- [PLAN.md](PLAN.md): yapı, kurallar, sürüm notları, bilinen eksikler

## Kaynaktan çalıştırma (geliştiriciler için)
Depoyu indir, `kur.bat`'ı çalıştır. Python ya da ffmpeg yoksa winget ile yükler, modelleri indirir, klasöre kısayol koyar. Bu sürüm `Yapılacak` ve `Setler` klasörlerini kendi klasörünün yanında kullanır.

Testler: `.venv\Scripts\python -m pytest -q testler`. Kurulum dosyasını derleme: [paket/derle.py](paket/derle.py).

## Kullanılan modeller
Kurulum dosyasının içinde gelir, depoda yoktur.
- Yüz ve kafa bulma: [deepghs](https://huggingface.co/deepghs) (MIT)
- Netleştirme: [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) (BSD-3-Clause)

## Lisans
[MIT](LICENSE). Kurulumla gelen ffmpeg (GPL v3), modeller ve kitaplıklar kendi lisanslarıyla dağıtılır: [paket/LISANSLAR.txt](paket/LISANSLAR.txt).
