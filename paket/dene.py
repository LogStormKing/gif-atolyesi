"""Paketi kullanıcının gözünden dener: bilgisayarda Python ve ffmpeg yokmuş gibi açar, bir video verir, GIF alır.

python paket/dene.py "…/GIF Atolyesi.exe"            hazır klasörü dener, kişisel klasörlere dokunmaz
python paket/dene.py --kur GIF_Atolyesi_Kurulum.exe  kurar, dener, kaldırır (yalnız boş bilgisayarda: varsayılan klasörleri kullanır)
--once ESKI_Kurulum.exe                              önce eski sürümü kurar, yenisini üstüne kurup kayıtların durduğuna bakar
--goruntu dosya.png                                  pencere açıkken ekran görüntüsü alır
"""
import ctypes
import ctypes.wintypes as w
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

u32 = ctypes.windll.user32
SURUM = re.search(r'SURUM = "([\d.]+)"', (Path(__file__).parent.parent / "atolye/__init__.py").read_text(encoding="utf-8"))[1]


def ortam(veri=None):
    """Yalnız Windows'un kendi klasörleri görünür."""
    e = {k: v for k, v in os.environ.items() if not k.upper().startswith(("PYTHON", "ATOLYE", "VIRTUAL_ENV", "_PYI"))}
    e["PATH"] = os.pathsep.join(str(Path(os.environ["SystemRoot"]) / x) for x in ("System32", "", "System32/Wbem"))
    return {**e, "ATOLYE_VERI": str(veri)} if veri else e


def bekle(f, sn, ne):
    son = time.time() + sn
    while time.time() < son:
        if (r := f()):
            return r
        time.sleep(.3)
    raise SystemExit(f"BAŞARISIZ: {sn} saniyede olmadı: {ne}")


def sart(x, ne):
    if not x:
        raise SystemExit(f"BAŞARISIZ: {ne}")


def gunluk_temiz(veri):
    # "EP Error": ekran kartı olmayan bilgisayarda onnxruntime'ın işlemciye geçtiğini bildirmesi, hata değil
    g = "\n".join(x for x in (veri / "gunluk.txt").read_text(encoding="utf-8").splitlines() if "EP Error" not in x)
    sart(not any(x in g for x in ("Traceback", "açılamadı", "Error")), f"günlükte hata var:\n{g[-3000:]}")


def kur(yol):
    subprocess.run([str(yol), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], check=True, timeout=600)


def video(exe, yer):
    """İki sahneli, 7 saniyelik, sesi ortasında bozulan deneme videosu; paketin kendi ffmpeg'i yapar."""
    sahne = lambda zemin, kutu, sn: (f"color=c={zemin}:s=640x360:r=30:d={sn}[z{zemin}];color=c={kutu}:s=130x130:r=30:d={sn}[k{zemin}];"
                                    f"[z{zemin}][k{zemin}]overlay=x='255+60*sin(2*PI*t/0.8)':y='115+30*cos(2*PI*t/0.8)'[s{zemin}]")
    g, ara, ff = yer / "deneme.yarim", yer.parent / "ara.mp4", str(exe.parent / "_internal/araclar/ffmpeg.exe")
    subprocess.run([ff, "-v", "error", "-y", "-filter_complex",
                    f"{sahne('wheat', 'crimson', 3.6)};{sahne('navy', 'gold', 3.4)};[swheat][snavy]concat=n=2:v=1[v]", "-f", "lavfi", "-i", "sine=f=330:d=7",
                    "-map", "[v]", "-map", "0:a", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(ara)], env=ortam(), check=True)
    subprocess.run([ff, "-v", "error", "-y", "-i", str(ara), "-c", "copy", "-bsf:a", "noise=amount='if(gt(n,120),1,0)'", "-f", "mp4", str(g)], env=ortam(), check=True)
    g.replace(yer / "Deneme Çığ.mp4")


def motor(exe, veri, sablon):
    """Penceresiz: video klasöre atılır, kendiliğinden çözümlenir, netleştirilmiş pp ve banner üretilir."""
    oturum = veri / "oturum.json"
    s = subprocess.Popen([str(exe), "--sunucu"], env=ortam(veri))
    try:
        o = bekle(lambda: oturum.exists() and oturum.stat().st_size and json.loads(oturum.read_text(encoding="utf-8")), 90, "uygulamanın açılması")

        def iste(yol, govde=None, ham=False):
            r = urllib.request.Request(f"http://127.0.0.1:{o['port']}/{yol}", None if govde is None else json.dumps(govde).encode(), {"X-Atolye": o["anahtar"]})
            with urllib.request.urlopen(r, timeout=300) as y:
                b = y.read()
            return b if ham else json.loads(b)
        d = iste("api/durum")
        sart(d["surum"] == SURUM, f"sürüm {d['surum']}, beklenen {SURUM}")
        sart(Path(d["gelen"]) == sablon / "Yapılacak" and Path(d["gelen"]).is_dir(), f"Yapılacak klasörü {sablon} içinde açılmadı: {d['gelen']}")
        M = bekle(lambda: (m := iste("api/durum")["yuz_modeli"]) != "bekliyor" and [m], 60, "yüz modelinin yüklenmesi")[0]
        sart(M, "yüz modeli açılmadı")
        video(exe, sablon / "Yapılacak")

        def bitti():
            d = iste("api/durum")
            for i in d["isler"]:
                sart(i["durum"] != "hata", f"iş hatası: {i}")
            v = d["videolar"]
            return v and v[0]["durum"] == "cozuldu" and not any(i["durum"] in ("bekliyor", "calisiyor") for i in d["isler"]) and v[0]
        v = bekle(bitti, 180, "videonun çözümlenmesi")
        pid, A = v["id"], iste(f"api/proje/{v['id']}")["adaylar"]
        ids = []
        for t in ("pp", "banner"):
            a = next((a for a in A if a["tur"] == t), None) or iste(f"api/aday-yeni/{pid}", {"tur": t, "kare": 20})
            ids.append(iste(f"api/aday/{pid}/{a['id']}", {"bas": a["bas"], "son": a["bas"] + 24, "mod": "duz"})["id"])     # işlemcide de kısa sürsün
        sart(iste(f"karsilastir/{pid}/{ids[0]}/guclu", ham=True)[:4] == b"\x89PNG", "güçlü kalite modeli çalışmadı")
        iste(f"api/uret/{pid}", {"ids": ids})
        bekle(bitti, 300, "GIF üretimi")
        boylar = set()
        for f in (Path(c["dosya"]) for c in iste(f"api/proje/{pid}")["ciktilar"]):
            b = f.read_bytes()
            sart(b[:6] == b"GIF89a" and len(b) < 10e6, f"bozuk GIF: {f}")
            boylar.add((int.from_bytes(b[6:8], "little"), int.from_bytes(b[8:10], "little")))
        sart(boylar == {(480, 480), (1020, 360)}, f"beklenmeyen boylar: {boylar}")
        gunluk_temiz(veri)
        return f"motor tamam: {len(A)} aday, 2 GIF, model {M}"
    finally:
        s.kill()
        s.wait()
        oturum.unlink(missing_ok=True)


def pencere(exe, veri, goruntu):
    """Olağan açılış: pencere gelmeli, sayfa yüklenmeli (yüklenmezse 30. saniyede yedeğe geçip günlüğe yazar), X ile kapanmalı."""
    s = subprocess.Popen([str(exe)], env=ortam(veri))

    def bul():
        R = []

        @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
        def bak(h, _):
            p, b = w.DWORD(), ctypes.create_unicode_buffer(64)
            u32.GetWindowThreadProcessId(w.HWND(h), ctypes.byref(p))
            u32.GetWindowTextW(w.HWND(h), b, 64)
            if p.value == s.pid and b.value == "GIF Atölyesi" and u32.IsWindowVisible(w.HWND(h)):
                R.append(h)
            return True
        u32.EnumWindows(bak, 0)
        return R
    try:
        t = time.time()
        h = bekle(bul, 90, "pencerenin açılması")[0]
        ac = time.time() - t
        time.sleep(33)
        sart(s.poll() is None and bul(), "pencere kendiliğinden kapandı")
        if goruntu:
            k = ("Add-Type -A System.Windows.Forms,System.Drawing;$b=[Windows.Forms.Screen]::PrimaryScreen.Bounds;$r=New-Object Drawing.Bitmap $b.Width,$b.Height;"
                 "[Drawing.Graphics]::FromImage($r).CopyFromScreen(0,0,0,0,$r.Size);$r.Save($env:HEDEF)")
            subprocess.run(["powershell", "-NoProfile", "-Command", k], env={**os.environ, "HEDEF": str(Path(goruntu).resolve())}, check=True)
        gunluk_temiz(veri)
        u32.PostMessageW(w.HWND(h), 0x10, 0, 0)
        bekle(lambda: s.poll() is not None, 20, "pencere kapatılınca sürecin bitmesi")
        return f"pencere tamam: {ac:.1f} saniyede açıldı"
    finally:
        if s.poll() is None:
            s.kill()


def main():
    A = sys.argv[1:]
    goruntu = A.pop(A.index("--goruntu") + 1) if "--goruntu" in A else None
    once = A.pop(A.index("--once") + 1) if "--once" in A else None
    yol = Path(A[-1]).resolve()
    veri, yapilacak = Path(os.environ["LOCALAPPDATA"]) / "GIF Atolyesi", Path.home() / "Videos/GIF Atölyesi/Yapılacak"
    if once:
        kur(Path(once).resolve())
        veri.mkdir(exist_ok=True), yapilacak.mkdir(parents=True, exist_ok=True)
        (veri / "ayarlar.json").write_text('{"pp_boy": 360}', encoding="utf-8"), (yapilacak / "benim.txt").write_text("dur")
    if "--kur" in A:
        t = time.time()
        kur(yol)
        exe = Path(os.environ["LOCALAPPDATA"]) / "Programs/GIF Atolyesi/GIF Atolyesi.exe"
        sart(exe.is_file(), "kurulumdan sonra uygulama yerinde yok")
        kisa = [Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/GIF Atölyesi.lnk", Path.home() / "Desktop/GIF Atölyesi.lnk"]
        sart(all(k.exists() for k in kisa), f"kısayol eksik: {kisa}")
        print(f"kurulum tamam: {time.time() - t:.0f} saniye", flush=True)
        ilk = subprocess.Popen([str(exe), "--sunucu"], env=ortam())         # ATOLYE_VERI yok: gerçek ilk açılış
        bekle(lambda: (veri / "oturum.json").exists(), 90, "varsayılan klasörle açılış")
        bekle(yapilacak.is_dir, 10, "Videolar içinde Yapılacak klasörü")
        ilk.kill()
        ilk.wait()
        if once:
            sart('"pp_boy": 360' in (veri / "ayarlar.json").read_text(encoding="utf-8") and (yapilacak / "benim.txt").exists(), "güncelleme kayıtları sildi")
            print("üstüne kurma tamam, kayıtlar duruyor", flush=True)
    else:
        exe = yol
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as g, ThreadPoolExecutor() as h:
        L = []
        for ad in ("motor", "pencere"):
            sablon, kayit = Path(g) / ad / "DC şablonlar ğİı", Path(g) / ad / "kayıt"
            sablon.mkdir(parents=True), kayit.mkdir()
            (kayit / "ayarlar.json").write_text(json.dumps({"sablon_klasoru": str(sablon)}), encoding="utf-8")
            L.append(h.submit(motor, exe, kayit, sablon) if ad == "motor" else h.submit(pencere, exe, kayit, goruntu))
        for x in L:
            print(x.result(), flush=True)
    if "--kur" in A:
        subprocess.run([str(exe.parent / "unins000.exe"), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], check=True, timeout=300)
        bekle(lambda: not exe.exists() and not any(k.exists() for k in kisa), 60, "kaldırma")
        sart(yapilacak.is_dir(), "kaldırma kullanıcının klasörünü sildi")
        print("kaldırma tamam", flush=True)
    print("HEPSİ TAMAM")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    main()
