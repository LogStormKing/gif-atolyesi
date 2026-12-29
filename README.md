# GIF Atölyesi

Videodan Discord profil resmi (pp) ve banner GIF'i çıkaran Windows uygulaması. Çizgi film ve anime tarzı videolar için yapıldı. İyi anları kendisi bulur, sen beğendiklerini seçersin.

## Ne yapar
- Videoyu sahnelere ayırır, karakterin yüzünü bulur ve kadrajı ona göre ayarlar.
- Başa dönüşü belli olmayan döngüler arar.
- Kesilen kareleri Real-ESRGAN ile netleştirir.
- 480×480 pp ve 1020×360 banner üretir, boyutu 10 MB'ın altında tutar.
- Sonucu Discord profilinde önizler, istersen Equicord ProfileSets preset'i olarak kaydeder.

Her şey bilgisayarında çalışır, videolar dışarı gönderilmez. İnternet yalnız kurulumda gerekir.

## Kurulum
Windows 10 ya da 11 ve yaklaşık 1 GB boş yer gerekir. Ekran kartı işi hızlandırır ama şart değildir.

1. [Son sürümü indir](https://github.com/LogStormKing/gif-atolyesi/releases/latest) (`GIF_Atolyesi_v….zip`). Zip'e sağ tıklayıp **Tümünü ayıkla** de ve boş bir klasöre çıkar. Uygulama `Yapılacak` ve `Setler` klasörlerini kendi klasörünün yanında kullanır.
2. `kur.bat`'a çift tıkla, "Hazır" yazana kadar bekle. Python ya da ffmpeg yoksa winget ile yükler, modelleri indirip doğrular. Windows uyarı gösterirse **Ek bilgi**, sonra **Yine de çalıştır** de.
3. Oluşan **GIF Atölyesi** kısayoluna çift tıkla.

İlk seferde "Kurulum tamamlanamadı" derse `kur.bat`'ı bir kez daha çalıştır. Klasörün yerini değiştirirsen `.venv` klasörünü silip yeniden kur.

## Belgeler
- [KULLANIM.md](KULLANIM.md): nasıl kullanılır, kısayollar, sorun giderme
- [PLAN.md](PLAN.md): yapı, kurallar, sürüm notları, bilinen eksikler

## Testler
```
.venv\Scripts\python -m pytest -q testler
```

## Kullanılan modeller
Modeller depoda yoktur, `kur.bat` indirir.
- Yüz ve kafa bulma: [deepghs](https://huggingface.co/deepghs) (MIT)
- Netleştirme: [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) (BSD-3-Clause)

## Lisans
[MIT](LICENSE). İndirilen modeller kendi lisanslarıyla gelir.
