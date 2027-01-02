"""İkinci hata taramasında bulunanlar: her test, düzeltilmeden önce başarısız olan bir durumdur."""
import ctypes
import json
import os
import threading
import time
from pathlib import Path

import cv2
import numpy as np
import pytest
from conftest import sayac, video_yaz
from test_dosya import bekle
from test_saglamlik import projeli, uret_bekle, uyg  # noqa: F401
from test_yenilik import iste

from atolye import ayar as ayar_, dosyasec, ekrankarti, gorsel, isler, netlik, preset, proje, ritim, setler, sunucu, uret, video, yuz

TABLO = "# Baş\n\n## Videodan kesilen setler\naçıklama\n\n| Set | pp | banner |\n|---|---|---|\n| beta | 2 | 1 |\n"


def kilitle(yol, paylas):
    """Dosyayı başka bir program gibi açık tutar; bırakan işlevi döner. paylas 0: okunamaz, 1: yalnız okunur."""
    k = ctypes.WinDLL("kernel32")
    k.CreateFileW.restype = ctypes.c_void_p
    h = k.CreateFileW(str(yol), 0x80000000, paylas, None, 3, 0x80, None)
    return lambda: k.CloseHandle(ctypes.c_void_p(h))


# --- ekran kartı sırası -----------------------------------------------------------
def test_model_acilirken_gelen_acele_is_kilitlemez(monkeypatch):
    """Uygulama açılır açılmaz 'Elle pp'ye basınca yüz arama ve üretim sonsuza dek duruyordu."""
    if not yuz.durum():
        pytest.skip("yüz modeli yok")
    asil = ekrankarti.Model._ac
    monkeypatch.setattr(ekrankarti.Model, "_ac", lambda self, *a: time.sleep(.4) or asil(self, *a))
    monkeypatch.setattr(ekrankarti, "KILIT", ekrankarti.Sira())
    monkeypatch.setattr(yuz, "_oturum", None)
    monkeypatch.setattr(yuz, "_kilit", threading.Lock())
    a = threading.Thread(target=yuz.durum, daemon=True)
    a.start()
    time.sleep(.15)

    def acele():
        with ekrankarti.KILIT.acele():
            yuz.kare_bul(np.zeros((180, 320, 3), np.uint8))
    b = threading.Thread(target=acele, daemon=True)
    b.start()
    a.join(15), b.join(5)
    assert not a.is_alive() and not b.is_alive()


def test_yuz_modeli_her_kare_boyunda_hizlidir():
    """Dikey bir videodan sonra yatay video 10 kat yavaş taranıyordu."""
    if yuz.durum() != "Dml":
        pytest.skip("ekran kartı yok")
    r, S = np.random.default_rng(1), {}
    for tur in range(3):
        for b in ((640, 360), (360, 640), (320, 320)):
            f = r.integers(0, 255, (*b, 3), np.uint8)
            for _ in range(6):
                t = time.time()
                yuz.kare_bul(f)
                if tur:
                    S.setdefault(b, []).append(time.time() - t)
    S = {b: float(np.median(v)) for b, v in S.items()}
    assert max(S.values()) < 4 * min(S.values()), S
    assert len(yuz._oturum["yuz"].boylar) <= ekrankarti.AZAMI_BOY


# --- büyük resim ------------------------------------------------------------------
class Sahte:
    """Modelin yerine: 4 kat büyütür, gördüğü en büyük kareyi saklar."""
    def __init__(self):
        self.enb = 0

    def __call__(self, x):
        self.enb = max(self.enb, x.shape[2] * x.shape[3])
        return cv2.resize(x[0].transpose(1, 2, 0), None, fx=4, fy=4, interpolation=cv2.INTER_NEAREST).transpose(2, 0, 1)


@pytest.mark.parametrize("en,yuk,boy", [(1500, 600, (1500, 600)), (1024, 1024, (2048, 2048)), (700, 900, (770, 990)), (2000, 640, (1020, 326)), (300, 200, (300, 200))])
def test_buyuk_resim_ayrintisini_kaybetmez(monkeypatch, en, yuk, boy):
    """Modele sığsın diye önce küçültülüyordu; 1024'lük resim netleşeceğine bulanıklaşıyordu."""
    s = Sahte()
    monkeypatch.setitem(netlik._oturum, "hizli", s)
    r = np.random.default_rng(1)
    g = cv2.resize(r.integers(0, 255, (yuk // 3, en // 3, 3), np.uint8), (en, yuk), interpolation=cv2.INTER_NEAREST)
    y = netlik.Artirici("hizli")(g, boy)
    kucuk = boy[0] < en
    bek = cv2.resize(g, boy, interpolation=cv2.INTER_AREA if kucuk else cv2.INTER_NEAREST if boy[0] % en == 0 else cv2.INTER_LINEAR)
    assert y.shape == (boy[1], boy[0], 3) and s.enb <= netlik.AZAMI_ALAN
    f = np.abs(y.astype(int) - bek)
    assert f.mean() < (18 if boy[0] % en and not kucuk else 6), f.mean()
    # karo sınırlarında iz kalmamalı: hiçbir satır ya da sütun öbürlerinden belirgin farklı değil
    for e in (1, 0):
        m = f.mean(2).mean(e)
        assert m.max() < 3 * m.mean() + 4


def test_karolu_ve_tek_parca_ayni_sonucu_verir(monkeypatch):
    if not netlik.hazir("hizli"):
        pytest.skip("model yok")
    r = np.random.default_rng(3)
    g = cv2.GaussianBlur(cv2.resize(r.integers(0, 255, (30, 45, 3), np.uint8), (660, 440), interpolation=cv2.INTER_CUBIC), (0, 0), 1)
    tek = netlik.Artirici("hizli")(g, (660, 440))
    monkeypatch.setattr(netlik, "AZAMI_ALAN", 1000)
    monkeypatch.setattr(netlik, "KARO", 256)
    karo = netlik.Artirici("hizli")(g, (660, 440))
    assert np.abs(tek.astype(int) - karo).max() <= 6


def test_bellege_sigmayacak_gif_bastan_reddedilir(tmp_path, ayar):
    F = [np.full((60, 60, 3), 20 * i, np.uint8) for i in range(12)]
    a = cv2.Animation()
    a.frames, a.durations = F, np.full(12, 50, np.int32)
    for uz in (".gif", ".webp", ".png"):
        b = cv2.imencodeanimation(uz, a)[1].tobytes()
        assert gorsel.kare_say(b) == (60, 60, 12), uz
    b = bytearray(cv2.imencodeanimation(".gif", a)[1].tobytes())
    b[6:10] = (16000).to_bytes(2, "little") * 2
    (tmp_path / "dev.gif").write_bytes(b)
    with pytest.raises(ValueError, match="büyük"):
        gorsel.oku(tmp_path / "dev.gif")
    for ham in (b"", b"GIF89a", b"RIFF1234WEBP", b"\x89PNG\r\n\x1a\n", b"abc"):
        gorsel.kare_say(ham)                    # bozuk başlık hata vermez, karar açan kitaplığa kalır


# --- rehber -----------------------------------------------------------------------
@pytest.mark.parametrize("metin", [TABLO, TABLO + "\nson\n", TABLO.replace("\n", "\r\n"), "# x\r\n" + TABLO + "\r\nson\r\n", TABLO.rstrip("\n"), TABLO.replace("\n", "\r\n").rstrip()])
def test_rehber_her_satir_sonuyla_guncellenir(tmp_path, metin):
    """Dosyada iki tür satır sonu varsa tablo bulunamıyor, set sessizce eklenmiyordu."""
    r = tmp_path / "OKU_BENI.md"
    r.write_bytes(metin.encode())
    for _ in range(2):                          # ikincisi satırı çoğaltmaz
        assert setler.rehber_guncelle(r, tmp_path / "y", "kedi", 1, 2, (480, 1020, 360), True)
    b = r.read_bytes().decode()
    kal = [x for x in b.split("\n") if "kedi" not in x]
    assert b.count("| kedi | 1 (480×480) | 2 (1020×360) |") == 1 and "| beta | 2 | 1 |" in b
    assert [x.rstrip("\r") for x in kal] == [x.rstrip("\r") for x in metin.split("\n")]
    i = next(i for i, x in enumerate(b.split("\n")) if "| Set |" in x)
    tur = b.split("\n")[i].endswith("\r")
    assert all(x.endswith("\r") == tur for x in b.split("\n")[i:i + 4 - (metin[-1] not in "\n")])


def test_rehber_kilitliyken_artik_birakmaz_acilinca_yazar(tmp_path):
    r = tmp_path / "OKU_BENI.md"
    r.write_bytes(TABLO.encode())
    birak = kilitle(r, 1)
    threading.Timer(.6, birak).start()
    assert setler.rehber_guncelle(r, tmp_path / "y", "kedi", 1, 2, (480, 1020, 360), True)
    assert "| kedi |" in r.read_text(encoding="utf-8") and [f.name for f in tmp_path.iterdir()] == ["OKU_BENI.md", "y"]


# --- kayıt ve ayar ----------------------------------------------------------------
def test_acilista_kilitli_kayit_kaybolmaz(uyg):
    """Virüs tarayıcısı kaydı o an okuyorsa proje boş sanılıyor, sonra üstüne yazılıyordu."""
    u, _ = uyg
    p = projeli(u)
    f = u.depo.klasor(p["id"]) / "proje.json"
    birak = kilitle(f, 0)
    threading.Timer(.7, birak).start()
    assert len(proje.Depo(u.ayar.veri).al(p["id"])["adaylar"]) == 2


def test_acilista_okunamayan_kaydin_ustune_yazilmaz(uyg, monkeypatch):
    u, _ = uyg
    p = projeli(u)
    monkeypatch.setattr(ayar_.time, "sleep", lambda s: None)
    birak = kilitle(u.depo.klasor(p["id"]) / "proje.json", 0)
    D = proje.Depo(u.ayar.veri)
    birak()
    assert not D.p and len(D.ekle(Path(p["yol"]))["adaylar"]) == 2


def test_reddedilen_ayar_oburlerini_de_degistirmez(ayar):
    with pytest.raises(ValueError):
        ayar.guncelle({"pp_boy": 256, "sablon_klasoru": "Z:/yok"})
    assert ayar["pp_boy"] == 480
    with pytest.raises(ValueError):                 # uygulama klasörüne göre çözülen kısa ad kabul edilmez
        ayar.guncelle({"sablon_klasoru": "web"})


def test_sablon_klasoru_degisince_bekleyen_gifler_gonderilebilir(uyg, tmp_path_factory):
    u, _ = uyg
    p = projeli(u)
    uret_bekle(u, p)
    eski, yeni = u.ayar.gelen, tmp_path_factory.mktemp("yeni")
    u.ayar.guncelle({"sablon_klasoru": str(yeni)})
    assert u.gonder(p["id"], "birak")["adet"] == {"pp": 1, "banner": 1}
    assert len(list((yeni / "Setler" / p["set"]).glob("*/*.gif"))) == 2 and all(c["gonderildi"] for c in p["ciktilar"])
    assert not (eski / p["set"]).exists() and eski.is_dir()


def test_durdurulan_cozumleme_eski_durumuna_doner(uyg):
    u, _ = uyg
    p = projeli(u)
    uret_bekle(u, p)
    u.gonder(p["id"], "birak")
    j = u.isci.ekle("cozumle", p["id"])
    u.isci.isler[j]["_iptal"].set()
    bekle(u)
    assert p["durum"] == "gonderildi"


# --- üretim -----------------------------------------------------------------------
def test_onek_kisalinca_da_dosya_yeniden_adlanir(uyg):
    u, _ = uyg
    p = projeli(u)
    for o in ("kedi_miyav", "kedi", "kedi"):
        u.ad_degistir(p["id"], {"onek": o})
        uret_bekle(u, p)
    assert sorted(f.name for f in (u.ayar.gelen / p["set"]).glob("*/*.gif")) == ["kedi_sahne01_pp_loop.gif", "kedi_sahne02_banner_loop.gif"]


def test_sesi_cozulemeyen_video_yine_islenir(tmp_path):
    y = video_yaz(tmp_path / "a.mp4", sayac(60))
    video.calistir([uret.arac("ffmpeg"), "-v", "error", "-y", "-i", str(y), "-f", "lavfi", "-i", "sine=d=2", "-c:v", "copy", "-c:a", "aac", "-shortest", str(tmp_path / "b.mkv")])
    b = (tmp_path / "b.mkv").read_bytes()
    assert b"A_AAC" in b
    (tmp_path / "c.mkv").write_bytes(b.replace(b"A_AAC", b"A_XYZ"))
    F = video.vekil_uret(tmp_path / "c.mkv", video.bilgi(tmp_path / "c.mkv"), tmp_path / "v.mp4")
    assert len(F) == 60 and ritim.bul(tmp_path / "v.mp4") is None


@pytest.mark.parametrize("bozuk", ["1", "if(gt(n,60),1,0)"])
def test_sesi_yolda_bozulan_video_yine_islenir(tmp_path, bozuk):
    """Görüntü kareleri gelmeye başladıktan sonra ses düşünce sağlam video da reddediliyordu (TikTok'tan indirilen video)."""
    y = video_yaz(tmp_path / "a.mp4", sayac(150))
    ff = [uret.arac("ffmpeg"), "-v", "error", "-y", "-i"]
    video.calistir([*ff, str(y), "-f", "lavfi", "-i", "sine=d=5", "-c:v", "copy", "-c:a", "aac", "-ac", "2", "-shortest", str(tmp_path / "b.mp4")])
    video.calistir([*ff, str(tmp_path / "b.mp4"), "-c", "copy", "-bsf:a", f"noise=amount='{bozuk}'", str(tmp_path / "c.mp4")])
    F = video.vekil_uret(tmp_path / "c.mp4", video.bilgi(tmp_path / "c.mp4"), tmp_path / "v.mp4")
    assert len(F) == 150 and (tmp_path / "v.mp4").stat().st_size and not list(tmp_path.glob("*.yarim*"))


def test_ritim_hatasi_cozumlemeyi_durdurmaz(uyg, monkeypatch):
    u, _ = uyg
    p = projeli(u)
    monkeypatch.setattr(isler.ritim, "bul", lambda y: 1 / 0)
    u.isci.ekle("cozumle", p["id"])
    bekle(u)
    assert u.isci.liste()[-1]["durum"] == "bitti" and p["ritim"] is None


# --- preset -----------------------------------------------------------------------
def test_preset_kisisel_alani_bos_olani_atlar(ayar):
    d = ayar.sablon / "Profil_Presetleri"
    d.mkdir()
    k = {"name": "a", "timestamp": 1, "avatarDataUrl": "data:,"}
    (d / "a.json").write_text(json.dumps([{**k, "bio": "selam"}]))
    (d / "b.json").write_text(json.dumps([k]))
    os.utime(d / "a.json", (1, 1))
    assert preset.sablon(ayar.sablon) == {"bio": "selam"}


def test_preset_bitmeden_dosya_gorunmez_ve_adlar_cakismaz(ayar, monkeypatch):
    monkeypatch.setattr(preset, "AZAMI", 3000)
    d = ayar.sablon / "Profil_Presetleri"
    d.mkdir()
    (d / "kedi.json").write_text("[]")
    g = ayar.sablon / "a.gif"
    g.write_bytes(b"GIF8" + bytes(1500))
    asil = preset.veri_url
    monkeypatch.setattr(preset, "veri_url", lambda y: [f for f in d.glob("*.json") if f.name != "kedi.json"] and pytest.fail("yarım dosya göründü") or asil(y))
    D, _ = preset.yaz(ayar.sablon, "kedi", [(f"K{i}", g, None) for i in range(3)])
    assert [f.name for f in D] == ["kedi_2.json", "kedi_3.json", "kedi_4.json"] and not list(d.glob("*.yarim"))
    assert [json.loads(f.read_bytes())[0]["name"] for f in D] == ["K0", "K1", "K2"] and (d / "kedi.json").read_text() == "[]"


# --- sunucu -----------------------------------------------------------------------
def test_dosya_penceresi_ikinci_kez_acilmaz(monkeypatch):
    dur, say = threading.Event(), []
    monkeypatch.setattr(dosyasec, "_sec", lambda *a: say.append(1) or dur.wait(5) and ["a.mp4"])
    R = []
    t = threading.Thread(target=lambda: R.append(dosyasec.sec("Videolar", {".mp4"})))
    t.start()
    time.sleep(.1)
    assert dosyasec.sec("Videolar", {".mp4"}) == []
    dur.set()
    t.join()
    assert R == [["a.mp4"]] and len(say) == 1


def test_yukleme_yarida_kesilince_baglanti_karismaz(uyg, monkeypatch):
    """Disk dolunca gövdenin kalanı bir sonraki istek sanılıyordu."""
    import http.client
    u, port = uyg
    asil = open

    class Dolu:
        def __init__(self, f): self.f = f
        def __enter__(self): return self
        def __exit__(self, *_): self.f.close()
        def write(self, b): raise OSError(28, "No space left on device")
    monkeypatch.setattr(sunucu, "open", lambda y, k="r", *a, **b: Dolu(asil(y, k)) if str(y).endswith(".yukleniyor") else asil(y, k, *a, **b), raising=False)
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    try:
        c.request("PUT", "/yukle?ad=a.mp4", b"x" * 3_000_000, {"X-Atolye": u.anahtar})
        r = c.getresponse()
        assert r.status == 400 and "Diskte" in json.loads(r.read())["hata"] and r.getheader("Connection") == "close"
    except ConnectionError:
        pass
    assert not list(u.ayar.gelen.iterdir()) and iste(port, "GET", "/api/durum", None, u.anahtar)[0] == 200


def test_ayni_yerde_ayni_kalipta_cizilmis_baska_karakter_akisi_boler():
    """chopil 162. sn: Miku, Ui ve Teto sırayla aynı yerde görünüyordu, üçü tek klip sayılıyordu."""
    desen = np.repeat(np.repeat(np.random.default_rng(1).integers(0, 2, (6, 6, 1)), 4, 0), 4, 1)

    def kafa(koyu, acik):
        r = np.where(desen, np.uint8(acik), np.uint8(koyu)).astype(np.uint8)
        return [{"yuz": [.4, .3, .6, .5], "kafa": [0, 0, 1, 1], "g": .9, "r": r}]
    miku, ui, teto = kafa((90, 90, 60), (235, 235, 215)), kafa((130, 50, 60), (245, 215, 225)), kafa((50, 50, 130), (225, 215, 245))
    parlama = kafa((200, 255, 190), (235, 255, 230))
    assert yuz.ayni_kafa(miku[0], miku[0]) and not yuz.ayni_kafa(miku[0], ui[0])
    S = [(0, 60), (150, 200)]
    B = {i: miku for i in range(60, 150, 6)}
    assert yuz.akislar(S, B, 200) == [(60, 145)]
    assert yuz.akislar(S, {**B, 72: ui, 78: teto}, 200) == [(84, 145)]
    assert yuz.akislar(S, {**B, 102: teto}, 200) == [(60, 97), (108, 145)]          # tek örnek bile olsa
    assert yuz.akislar(S, {**B, 102: parlama}, 200) == [(60, 145)]                 # renkli parlama bölmez
