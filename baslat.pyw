"""GIF Atölyesi giriş noktası. Çift tıkla açılır; --sunucu ile penceresiz çalışır."""
import ctypes
import ctypes.wintypes
import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

KOK = Path(__file__).resolve().parent
os.chdir(KOK)
sys.path.insert(0, str(KOK))
from atolye import ayar  # noqa: E402

VERI = Path(os.environ.get("ATOLYE_VERI") or ayar.VERI)
VERI.mkdir(parents=True, exist_ok=True)
OTURUM = VERI / "oturum.json"


def ileti(m):
    ctypes.windll.user32.MessageBoxW(None, m, "GIF Atölyesi", 0x10)


def acik_olani_goster():
    """Uygulama zaten açıksa onu öne getirir."""
    try:
        ctypes.windll.user32.AllowSetForegroundWindow(-1)       # öbür kopya penceresini öne alabilsin
        o = json.loads(OTURUM.read_text(encoding="utf-8"))
        r = urllib.request.Request(f"http://127.0.0.1:{int(o['port'])}/api/goster", b"{}",
                                   {"X-Atolye": o["anahtar"], "Content-Type": "application/json"})
        with urllib.request.urlopen(r, timeout=2) as y:
            return y.status == 200
    except (OSError, ValueError, KeyError, TypeError):
        return False


def tek_kopya(sure=25):
    """Aynı kayıt klasörünü iki kopya birden kullanmasın. Bu kopya açılacaksa True.

    Kısayola art arda basılınca ilk kopya henüz açılıyor olabilir; o zaman hazır olması beklenir.
    """
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.restype, k.CreateMutexW.argtypes = ctypes.c_void_p, (ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p)
    k.CloseHandle.argtypes = (ctypes.c_void_p,)
    ad = "GIFAtolyesi_" + hashlib.sha1(str(VERI.resolve()).lower().encode()).hexdigest()[:16]
    son = time.time() + sure
    while True:
        h = k.CreateMutexW(None, 0, ad)
        if h and ctypes.get_last_error() != 183:                # 183: zaten var
            return True                                         # tutamak süreç kapanana kadar açık kalır
        if h:
            k.CloseHandle(h)
        if acik_olani_goster():
            return False
        if time.time() > son:
            ileti("GIF Atölyesi zaten açık görünüyor ama yanıt vermiyor.\n\nBiraz bekleyip yeniden dene. Olmazsa bilgisayarı yeniden başlat.")
            return False
        time.sleep(.5)


soruluyor = []


def kapatilsin_mi():
    """İş sürerken kapatma sorusu. Soru açıkken yeniden X'e basılırsa ikincisi açılmaz, var olan öne gelir."""
    u32 = ctypes.windll.user32
    if soruluyor:
        u32.SetForegroundWindow(u32.FindWindowW("#32770", "GIF Atölyesi"))
        return False
    soruluyor.append(1)
    try:
        return u32.MessageBoxW(None, "Süren bir iş var. Kapatırsan yarıda kalır.\n\nKapatılsın mı?", "GIF Atölyesi", 0x4 | 0x30 | 0x40000) == 6
    finally:
        soruluyor.clear()


def ekrana_sigar(en, yuk):
    """Pencere görev çubuğunun dışındaki alana sığar mı? Ölçüler ekran ölçeklemesi (%125, %150) uygulanmadan öncekidir."""
    u32, r = ctypes.windll.user32, ctypes.wintypes.RECT()
    if not u32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0):
        return True
    k = u32.GetDpiForSystem() / 96
    return en * k <= r.right - r.left and yuk * k <= r.bottom - r.top


def tarayici(adres):
    """Pencere kitaplığı çalışmazsa Chrome/Edge uygulama penceresi, o da yoksa varsayılan tarayıcı."""
    for k in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        for e in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"):
            p = Path(os.environ.get(k, "")) / e
            if p.exists():
                return subprocess.Popen([str(p), f"--app={adres}", "--window-size=1360,880", f"--user-data-dir={VERI / 'tarayici'}",
                                         "--no-first-run"])
    webbrowser.open(adres)
    return None


def tarayicida_calis(u, adres):
    """Tarayıcı yedeği: sayfa kapanınca uygulama da kapanır, süren iş varsa önce o biter."""
    s, bas = tarayici(adres), time.time()
    u.goster = lambda: tarayici(adres)
    while True:
        time.sleep(1)
        # arka plandaki sekme dakikada bir yoklar; süre bu yüzden uzun
        sinir = 10 if s and s.poll() is not None else 180
        if time.time() - max(u.son_istek, bas) > sinir and not u.isci.acik():
            return


def main():
    if not tek_kopya():
        return
    if ayar.PAKET:      # kurulum programı, uygulama açıkken dosyaların üstüne yazmasın diye buna bakar; kapanana kadar açık kalır
        ctypes.windll.kernel32.CreateMutexW(None, 0, "GIFAtolyesi_acik")
    if sys.stdout is None or "--sunucu" not in sys.argv:    # pythonw'de çıktı yok: günlüğe yaz
        g = VERI / "gunluk.txt"
        if g.exists() and g.stat().st_size > 2_000_000:
            g.replace(VERI / "gunluk_eski.txt")
        sys.stdout = sys.stderr = open(g, "a", encoding="utf-8", buffering=1)
    else:
        sys.stdout.reconfigure(errors="backslashreplace")
        sys.stderr.reconfigure(errors="backslashreplace")
    print(time.strftime("\n--- %Y-%m-%d %H:%M:%S açıldı"))
    from atolye import sunucu, yuz
    ayar.arac("ffmpeg"), ayar.arac("ffprobe")
    u = sunucu.Uygulama(VERI)
    try:
        u.ayar.gelen.mkdir(parents=True, exist_ok=True)     # ilk açılışta "Yapılacak" düğmesi boşa düşmesin
    except OSError as e:
        print("Yapılacak klasörü açılamadı:", e)
    s, adres = sunucu.baslat(u, int(os.environ.get("ATOLYE_PORT") or 0))
    OTURUM.write_text(json.dumps({"port": s.server_port, "anahtar": u.anahtar}), encoding="utf-8")
    import threading
    threading.Thread(target=yuz.durum, daemon=True).start()     # modeli önceden ısıt
    try:
        if "--sunucu" in sys.argv:
            print(adres, flush=True)
            while True:
                time.sleep(3600)
        try:
            if os.environ.get("ATOLYE_TARAYICI"):
                raise RuntimeError("tarayıcı istendi")
            import webview
            from webview.platforms import winforms
            if winforms.renderer != "edgechromium":     # yoksa Internet Explorer motoruna düşer, arayüz onda çalışmaz
                raise RuntimeError("WebView2 yok")
            boy, acilmadi = VERI / "pencere.json", []
            try:
                en, yuk, buyuk = json.loads(boy.read_text(encoding="utf-8"))
                en, yuk, buyuk = min(max(int(en), 900), 3840), min(max(int(yuk), 600), 2160), bool(buyuk)
            except (OSError, ValueError, TypeError):
                en, yuk, buyuk = 1360, 880, False
            buyuk = buyuk or not ekrana_sigar(en, yuk)          # küçük ekranda alttaki düğmeler dışarıda kalmasın
            p = webview.create_window("GIF Atölyesi", adres, width=en, height=yuk, maximized=buyuk, min_size=(900, 600),
                                      background_color="#17141c", text_select=False)
            u.pencere = p
            durumu = lambda: int(p.native.WindowState)          # 0 olağan, 1 simge, 2 büyük

            def goster():
                if durumu() == 1:                               # büyütülmüş pencereyi küçültmesin
                    p.restore()
                p.show()
            u.goster = goster

            def bekci():
                if not u.kapandi.wait(30) and not u.son_istek:  # pencere açıldı ama sayfa hiç gelmedi
                    acilmadi.append(1)
                    p.destroy()
            threading.Thread(target=bekci, daemon=True).start()

            def boyut_yaz():
                try:
                    if durumu() == 2:
                        boy.write_text(json.dumps([en, yuk, True]), encoding="utf-8")
                    elif durumu() == 0:
                        boy.write_text(json.dumps([p.width, p.height, False]), encoding="utf-8")
                except Exception:
                    pass                                        # yalnız kolaylık, kapanmayı engellemesin

            def kapaniyor():
                boyut_yaz()
                if (u.isci.acik() or soruluyor) and not acilmadi:
                    return kapatilsin_mi()      # pencere iş parçacığı burada bekler; kendi iletisini açmak kilitlenirdi
                return True
            p.events.closing += kapaniyor

            def birak(e):       # sürüklenen dosyaların gerçek yolu yalnız buradan alınır
                Y = [f.get("pywebviewFullPath") for f in e.get("dataTransfer", {}).get("files", [])]
                if Y and all(Y) and p.evaluate_js(f"!!(window.birakilan && birakilan({json.dumps(Y)}))"):
                    return                              # GIF ve resimler netleştirme penceresine gitti
                H = [] if any(Y) else ["Dosyanın yeri okunamadı. Video ekle düğmesini kullan."]
                for y in filter(None, Y):
                    try:
                        u.ekle(y)
                    except (ValueError, OSError) as h:
                        H.append(f"{Path(y).name}: {ayar.hata_metni(h)}")
                if H:
                    p.evaluate_js(f"window.bildir && bildir({json.dumps('; '.join(H))}, 'hata')")

            bagli = []

            def yuklendi():
                from webview.dom import DOMEventHandler
                if not bagli:
                    bagli.append(1)
                    p.dom.document.events.drop += DOMEventHandler(birak, prevent_default=True)
            p.events.loaded += yuklendi
            webview.start(private_mode=False, storage_path=str(VERI / "pencere"), icon=str(KOK / "web" / "simge.ico"))
            if acilmadi:
                raise RuntimeError("Pencere sayfayı açamadı")
        except Exception:
            import traceback
            traceback.print_exc()
            u.pencere = None
            tarayicida_calis(u, adres)
    except KeyboardInterrupt:
        pass
    finally:
        OTURUM.unlink(missing_ok=True)
        u.kapat()
        s.shutdown()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        import traceback
        traceback.print_exc()
        ileti(f"Uygulama açılamadı.\n\n{e}\n\n{ayar.ONAR} Ayrıntı: {VERI / 'gunluk.txt'}")
    # takılı kalan bir iş parçacığı süreci görünmeden yaşatırsa uygulama bir daha açılmazdı
    if sys.stdout:
        sys.stdout.flush()
    os._exit(0)
