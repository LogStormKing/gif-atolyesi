"""ffmpeg ile video okuma. Bütün kareler 30 fps'lik sabit ızgaraya oturtulur."""
import json
import os
import subprocess
import threading
from bisect import bisect_right
from pathlib import Path

import numpy as np

from .ayar import KARE_HIZI, arac, yerine_koy

GIZLI = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_acik = set()
_anahtar = {}                     # {(yol, boyut, tarih): anahtar karelerin anları}
_kilit = threading.Lock()


class Iptal(Exception):
    """Kullanıcı işi durdurdu."""


class VideoHatasi(Exception):
    """Kullanıcıya gösterilecek video sorunu."""


def surec(komut, **kw):
    p = subprocess.Popen(komut, creationflags=GIZLI, **kw)
    with _kilit:
        _acik.add(p)
    return p


def birak(p):
    if p.poll() is None:
        p.kill()
    p.wait()
    for b in (p.stdin, p.stdout, p.stderr):
        try:
            if b:
                b.close()
        except OSError:
            pass
    with _kilit:
        _acik.discard(p)


def hepsini_kapat():
    with _kilit:
        l = list(_acik)
    for p in l:
        try:
            p.kill()
        except OSError:
            pass


def calistir(komut, girdi=None):
    p = surec(komut, stdin=subprocess.PIPE if girdi is not None else subprocess.DEVNULL,
              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        o, e = p.communicate(girdi)
        return p.returncode, o, e.decode("utf-8", "replace")
    finally:
        birak(p)


def bilgi(yol) -> dict:
    """Boyut (dönme ve piksel oranı uygulanmış), süre, kaynak fps."""
    yol = Path(yol)
    if not yol.is_file():
        raise VideoHatasi("Video dosyası bulunamadı.")
    kod, o, e = calistir([arac("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height,sample_aspect_ratio,avg_frame_rate,duration,codec_name:stream_side_data=rotation:"
                          "stream_disposition=attached_pic:format=duration", "-of", "json", str(yol)])
    try:
        d = json.loads(o or b"{}")
        s = d["streams"][0]
        w, h = int(s["width"]), int(s["height"])
    except (KeyError, IndexError, ValueError):
        raise VideoHatasi("Bu dosya video olarak okunamadı. Bozuk ya da yarım inmiş olabilir.")
    if s.get("disposition", {}).get("attached_pic"):
        raise VideoHatasi("Dosyada görüntü yok, yalnızca ses ve kapak resmi var.")
    try:
        a, b = (int(x) for x in s.get("sample_aspect_ratio", "1:1").split(":"))
        if a > 0 and b > 0 and a != b:
            w = round(w * a / b)
    except ValueError:
        pass
    donme = 0
    for x in s.get("side_data_list", []):
        donme = int(float(x.get("rotation", 0) or 0))
    if abs(donme) % 180 == 90:
        w, h = h, w
    w, h = w - w % 2, h - h % 2
    sure = 0.0
    for x in (s.get("duration"), d.get("format", {}).get("duration")):
        try:
            sure = float(x)
            break
        except (TypeError, ValueError):
            pass
    try:
        a, b = s["avg_frame_rate"].split("/")
        fps = float(a) / float(b)
    except (KeyError, ValueError, ZeroDivisionError):
        fps = 0.0
    if w < 64 or h < 64:
        raise VideoHatasi("Video çok küçük.")
    return {"en": w, "boy": h, "sure": sure, "fps": round(fps, 3), "kodek": s.get("codec_name", "")}


def izgara(b, atla=0):
    """Kareyi kare-piksele çevirip 30 fps ızgarasına oturtan ortak süzgeç. atla: baştan atılacak kare sayısı.

    2 ms kayma, tam iki kare ortasına düşen kareleri (12, 20, 60 fps) her okumada aynı yöne yuvarlatır.
    """
    at = f"trim=start_frame={atla}," if atla else ""
    return f"setpts=PTS+0.002/TB,fps={KARE_HIZI}:start_time=0,{at}scale={b['en']}:{b['boy']}:flags=bicubic,setsar=1"


def _oku(akis, n):
    """Borudan tam n bayt; akış biterse None."""
    par = bytearray(n)
    g, i = memoryview(par), 0
    while i < n:
        k = akis.readinto(g[i:])
        if not k:
            return None
        i += k
    return par


def kareler(komut, en, boy, iptal=None):
    """Ham bgr24 üreten ffmpeg komutunun karelerini sırayla verir."""
    p = surec(komut, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=1 << 20)
    try:
        while True:
            if iptal and iptal.is_set():
                raise Iptal()
            b = _oku(p.stdout, en * boy * 3)
            if b is None:
                return
            yield np.frombuffer(b, np.uint8).reshape(boy, en, 3)
    finally:
        birak(p)


def vekil_boyut(b, uzun=854):
    o = min(1.0, uzun / max(b["en"], b["boy"]))
    return max(2, round(b["en"] * o / 2) * 2), max(2, round(b["boy"] * o / 2) * 2)


def vekil_uret(yol, b, hedef: Path, ilerleme=None, iptal=None, ses=True):
    """Tek geçişte hem vekil mp4'ü yazar hem küçük kareleri döndürür.

    Vekil ve küçük kareler aynı 30 fps ızgarasındadır: vekilin n. karesi = dizinin n. karesi.
    """
    ve, vb = vekil_boyut(b)
    tahmini = max(1, int(b["sure"] * KARE_HIZI))
    # uzun videoda belleği sınırla: toplam ~700 MB
    kisa_en = 160 if tahmini < 16000 else 96 if tahmini < 45000 else 64
    o = kisa_en / max(b["en"], b["boy"])
    ke, kb = max(2, round(b["en"] * o / 2) * 2), max(2, round(b["boy"] * o / 2) * 2)
    gecici = hedef.with_suffix(".yarim.mp4")
    komut = [arac("ffmpeg"), "-v", "error", "-nostdin", "-y", "-i", str(yol), "-filter_complex",
             f"[0:v:0]{izgara(b)},scale={ve}:{vb}:flags=area,format=yuv420p,split[a][c];[c]scale={ke}:{kb}:flags=area[k]",
             "-map", "[k]", "-f", "rawvideo", "-pix_fmt", "bgr24", "-",
             "-map", "[a]", *(["-map", "0:a:0?"] if ses else []), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-g", "15", "-bf", "0",
             "-c:a", "aac", "-b:a", "96k", "-ac", "2", "-movflags", "+faststart", str(gecici)]
    p = surec(komut, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=1 << 20)
    hata = []
    t = threading.Thread(target=lambda: hata.append(p.stderr.read()), daemon=True)
    t.start()
    L = []
    try:
        while True:
            if iptal and iptal.is_set():
                raise Iptal()
            f = _oku(p.stdout, ke * kb * 3)
            if f is None:
                break
            L.append(np.frombuffer(f, np.uint8).reshape(kb, ke, 3))
            if ilerleme and len(L) % 60 == 0:
                ilerleme(min(1.0, len(L) / tahmini))
        kod = p.wait()
        t.join(5)
    except BaseException:
        birak(p)
        gecici.unlink(missing_ok=True)
        raise
    birak(p)
    if kod or len(L) < 10:
        gecici.unlink(missing_ok=True)
        if ses and kod:         # ses baştan ya da yolda çözülemiyor olabilir; o yalnız ritim için gerekli, görüntü sağlamsa iş sürsün
            return vekil_uret(yol, b, hedef, ilerleme, iptal, False)
        son = (hata[0].decode("utf-8", "replace").strip().splitlines() if hata else []) or [""]
        raise VideoHatasi("Video çözülemedi. " + (son[-1][:200] if kod else "Çok kısa ya da boş."))
    yerine_koy(gecici, hedef)
    return np.array(L)


def vekil_kareler(vekil, bas=0, son=None, en=None, boy=None, adim=1, iptal=None):
    """Vekilden [bas, son) aralığını okur."""
    en, boy = en - en % 2, boy - boy % 2
    s = [f"select='not(mod(n\\,{adim}))'"] if adim > 1 else []
    s.append(f"scale={en}:{boy}:flags=area")
    komut = [arac("ffmpeg"), "-v", "error", "-nostdin"]
    atla = 0
    if bas > 0:
        # yarım kare geriden başla: yuvarlama hedef kareyi atlatmasın
        komut += ["-ss", f"{(bas - 0.5) / KARE_HIZI:.5f}"]
    komut += ["-i", str(vekil), "-map", "0:v:0", "-vf", ",".join(s), "-fps_mode", "passthrough"]
    if son is not None:
        komut += ["-frames:v", str(max(1, -(-(son - bas) // adim)))]
    komut += ["-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
    yield from kareler(komut, en, boy, iptal)


def anahtarlar(yol):
    """Videonun kendi başına çözülebilen karelerinin anları (sn), sıralı. Okunamazsa boş liste."""
    st = os.stat(yol)
    k = str(yol), st.st_size, st.st_mtime_ns
    if k not in _anahtar:
        _, o, _ = calistir([arac("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time,flags:format=start_time",
                            "-of", "json", str(yol)])
        try:
            d = json.loads(o or b"{}")
            sifir = float(d.get("format", {}).get("start_time", 0))
            T = sorted(float(p["pts_time"]) - sifir for p in d.get("packets", []) if "K" in p.get("flags", "") and "pts_time" in p)
        except ValueError:
            T = []
        with _kilit:
            while len(_anahtar) > 20:
                _anahtar.pop(next(iter(_anahtar)))
            _anahtar[k] = T
    return _anahtar[k]


def kaynak_kareler(yol, b, bas, adet, kirp, iptal=None):
    """Özgün videodan ızgaradaki [bas, bas+adet) karelerini, (x, y, w, h) kırpılmış olarak okur.

    Çözmeye önceki anahtar kareden başlanır: ffmpeg atladığı yerden önce başlayan kareyi atıyor, kare uzun tutulmuşsa boşluğu
    sonraki sahnenin karesiyle dolduruyordu; .ts dosyasında da anahtar kareye kadar bozuk görüntü veriyordu.
    """
    x, y, w, h = kirp
    T = anahtarlar(yol)
    i = bisect_right(T, bas / KARE_HIZI - .05) - 1
    ilk = max(0, int(T[i] * KARE_HIZI)) if i >= 0 else 0
    komut = [arac("ffmpeg"), "-v", "error", "-nostdin"]
    if ilk:
        komut += ["-ss", f"{ilk / KARE_HIZI:.6f}"]
    komut += ["-i", str(yol), "-map", "0:v:0", "-vf", f"{izgara(b, bas - ilk)},crop={w}:{h}:{x}:{y}:exact=1",
              "-fps_mode", "passthrough", "-frames:v", str(adet), "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
    yield from kareler(komut, w, h, iptal)
