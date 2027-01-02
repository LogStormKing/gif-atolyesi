"""Son hata taramasında bulunanlar: her test, düzeltilmeden önce başarısız olan bir durumdur."""
import importlib.machinery
import importlib.util
import json
import subprocess
import sys
import threading
import time
import types
from pathlib import Path

import numpy as np
import pytest
from conftest import oku_sayac, sayac, video_yaz
from test_dosya import bekle
from test_saglamlik import projeli, uyg  # noqa: F401
from test_tarama import kilitle
from test_yenilik import iste

from atolye import aday, ayar as ayar_, isler, video, yuz


# --- özgün videodan doğru kare ------------------------------------------------------
@pytest.mark.parametrize("ad, ek", [
    ("ts", ["-g", "250"]), ("ts", ["-g", "30"]),                                                # atlayınca anahtar kareye denk gelmiyor
    ("mkv", ["-vf", "select='not(between(mod(n,40),10,34))'", "-fps_mode", "vfr"]),             # kareler 0,8 sn tutuluyor (ekran kaydı gibi)
    ("mp4", ["-vf", "select='lt(n,40)+gt(n,160)'", "-fps_mode", "vfr"]),                        # tek kare 4 sn duruyor
    ("mp4", ["-vf", "setpts=N/8/TB", "-r", "8"])])
def test_uretilen_kare_onizlemedekiyle_ayni(tmp_path, ad, ek):
    """Önizleme doğruydu ama GIF'in başına bozuk ya da sonraki sahneden kare giriyordu."""
    y = video_yaz(tmp_path / f"a.{ad}", sayac(250), "30", ek)
    b = video.bilgi(y)
    F = video.vekil_uret(y, b, tmp_path / "v.mp4")
    tam = [oku_sayac(f) for f in video.vekil_kareler(tmp_path / "v.mp4", 0, len(F), 320, 180)]
    for bas in range(0, min(240, len(tam)) - 6, 13):
        assert [oku_sayac(f) for f in video.kaynak_kareler(y, b, bas, 5, (0, 0, 320, 180))] == tam[bas:bas + 5], bas


def test_akisin_ucuna_komsu_cekimden_kare_sizmaz():
    """Aynı karakter komşu çekimde de aynı yerde durunca klibin ilk karesi oradan geliyordu (chopil, 4878. kare)."""
    r = np.random.default_rng(3)
    kafa = lambda ton: np.clip(np.full((60, 60, 3), ton, np.int16) + r.integers(-8, 8, (60, 60, 3)), 0, 255).astype(np.uint8)

    def kare(i, baska, yazi=False):
        f = np.full((90, 160, 3), 20 if baska else 150 + 40 * (i // 3 % 2), np.uint8)       # arka plan akış boyunca değişiyor
        f[15:75, 50:110] = kafa(40 if baska or yazi else 200)
        return f
    F = [kare(i, i < 2 or i == 18 or i >= 33) for i in range(36)]           # 18: klibin içindeki parlama kesilmez
    y = {"yuz": [.38, .3, .62, .7], "kafa": [50 / 160, 15 / 90, 110 / 160, 75 / 90], "g": .9}
    bulgu = {i: [y] for i in range(600, 636, 6)}
    assert yuz.akis_kirp(600, 636, bulgu, F) == (602, 633)
    assert yuz.akis_kirp(600, 636, bulgu, F[:20]) == (600, 636)     # okunamayan kare varsa dokunulmaz
    G = [kare(i, False, yazi=i in (1, 34)) for i in range(36)]      # aynı çekim, başın önünden yazı geçiyor
    assert yuz.akis_kirp(600, 636, bulgu, G) == (600, 636)


# --- bellek ---------------------------------------------------------------------------
def test_uzun_tek_cekimde_bekleyen_kareler_sinirli(uyg, monkeypatch):
    """4 dakikalık dikey, kesmesiz videoda çözümleme 8 GB belleğe çıkıyordu."""
    u, _ = uyg
    monkeypatch.setattr(isler, "PARCA", 12)
    monkeypatch.setattr(isler, "AZAMI_BEKLEYEN", 3 * 12 * 180 * 320 * 3)        # 12 karelik üç parça
    p = projeli(u, n=240)
    acik, enb, kilit = [0], [0], threading.Lock()

    def agir(*a):
        with kilit:
            acik[0] += 1
            enb[0] = max(enb[0], acik[0])
        time.sleep(.05)
        with kilit:
            acik[0] -= 1
        return []
    monkeypatch.setattr(aday, "sahne_adaylari", agir)
    j = u.isci.isler[u.isci.ekle("cozumle", p["id"])]
    bekle(u)
    assert j["durum"] == "bitti", j["hata"]
    assert enb[0] == 3


# --- ayarlar --------------------------------------------------------------------------
def test_acilista_kilitli_ayar_dosyasi_kaybolmaz(ayar):
    """Dosya o an okunuyorsa ayarlar varsayılana dönüyor, ilk kaydetmede de eskiler siliniyordu."""
    ayar.guncelle({"pp_boy": 300})
    threading.Timer(.8, kilitle(ayar.dosya, 0)).start()
    a = ayar_.Ayar(ayar.veri)
    assert a["pp_boy"] == 300 and a["sablon_klasoru"] == ayar["sablon_klasoru"]


def test_takili_olmayan_diskteki_sablon_klasoru_unutulmaz(ayar, tmp_path):
    disk = tmp_path / "disk"
    disk.mkdir()
    ayar.guncelle({"sablon_klasoru": str(disk)})
    disk.rmdir()
    a = ayar_.Ayar(ayar.veri)
    assert a.sablon == ayar_.KOK.parent                         # o oturumda uygulamanın klasörü kullanılır
    a.guncelle({"pp_boy": 400})
    with pytest.raises(ValueError, match="Klasör bulunamadı"):
        a.guncelle({"sablon_klasoru": str(disk)})
    disk.mkdir()
    assert ayar_.Ayar(ayar.veri).sablon == disk


# --- önizleme -------------------------------------------------------------------------
def test_eski_adresle_istenen_onizleme_saklanmaz(uyg):
    """Tarayıcı yeni görüntüyü eski adresle bir yıl saklıyor, geri alınca yanlış önizleme görünüyordu."""
    u, port = uyg
    p = projeli(u)
    k = u.depo.klasor(p["id"])
    video.vekil_uret(p["yol"], p["bilgi"], k / "vekil.mp4")
    eski = isler.imza(p["adaylar"][0], u.ayar)
    al = lambda v: iste(port, "GET", f"/onizleme/{p['id']}/a0?v={v}", None, u.anahtar)[2].getheader("Cache-Control")
    assert "immutable" in al(eski)
    yeni = u.aday_guncelle(p["id"], "a0", {"ayna": True})["imza"]
    assert yeni != eski and al(eski) == "no-store" and "immutable" in al(yeni)


# --- silme ve iş listesi --------------------------------------------------------------
def test_birkac_silinen_geri_alininca_sira_bozulmaz(uyg):
    u, _ = uyg
    p = projeli(u)
    a = p["adaylar"][0]
    p["adaylar"] = [{**a, "id": f"x{i}", "ad": f"s{i}"} for i in range(6)]
    for i in (1, 2, 4, 3):
        u.aday_sil(p["id"], f"x{i}")
    for i in (1, 2, 4, 3):                                      # silindiği sırayla geri alınıyor
        u.aday_geri(p["id"], f"x{i}", {})
    assert [x["id"] for x in p["adaylar"]] == [f"x{i}" for i in range(6)]


def test_is_baslarken_liste_okunabilir(uyg, monkeypatch):
    """İş başlarken eklenen anahtar, o anda okunan listede "dictionary changed size" hatası veriyordu."""
    u, _ = uyg
    p = projeli(u)
    H, dur, hiz = [], threading.Event(), sys.getswitchinterval()

    def iptal(y):
        raise video.Iptal()

    def oku():
        while not dur.is_set():
            try:
                u.isci.liste()
            except RuntimeError as e:
                H.append(e)
    monkeypatch.setattr(isler.video, "bilgi", iptal)
    sys.setswitchinterval(1e-6)
    T = [threading.Thread(target=oku, daemon=True) for _ in range(4)]
    try:
        [t.start() for t in T]
        for _ in range(400):
            j = u.isci.isler[u.isci.ekle("cozumle", p["id"])]
            while j["durum"] in ("bekliyor", "calisiyor"):
                time.sleep(0)
    finally:
        dur.set()
        [t.join() for t in T]
        sys.setswitchinterval(hiz)
    assert not H


# --- tarayıcıdan ekleme -----------------------------------------------------------------
def test_ayni_video_yeniden_birakilinca_ikinci_kopya_kalmaz(uyg, tmp_path):
    """Listeden kaldırılıp yeniden bırakılan video Yapılacak'a "ad_2.mp4" diye bir kez daha yazılıyordu."""
    u, port = uyg
    y = video_yaz(tmp_path / "a.mp4", sayac(30), "30").read_bytes()
    ekle = lambda ad, b: json.loads(iste(port, "PUT", f"/yukle?ad={ad}", b, u.anahtar)[1])["ids"][0]
    videolar = lambda: sorted(f.name for f in u.ayar.gelen.glob("*.*"))
    pid = ekle("a.mp4", y)
    assert videolar() == ["a.mp4"]
    assert ekle("a.mp4", y) == ekle("baska ad.mp4", y) == pid and videolar() == ["a.mp4"]
    assert ekle("a.mp4", y + b"\0" * 9) != pid and videolar() == ["a.mp4", "a_2.mp4"]       # adı aynı, içeriği başka
    (u.ayar.gelen / "a.mp4").unlink()
    assert ekle("a.mp4", y) == pid and videolar() == ["a.mp4", "a_2.mp4"]                   # video yerinde yoksa yazılır


# --- kapatma ----------------------------------------------------------------------------
@pytest.fixture
def baslat(monkeypatch, tmp_path):
    monkeypatch.setenv("ATOLYE_VERI", str(tmp_path / "veri"))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    yukleyici = importlib.machinery.SourceFileLoader("baslat_deneme", str(ayar_.KOK / "baslat.pyw"))
    b = importlib.util.module_from_spec(importlib.util.spec_from_loader("baslat_deneme", yukleyici))
    yukleyici.exec_module(b)
    return b


@pytest.mark.parametrize("en, yuk, dpi, sigar", [(1920, 1032, 96, True), (1366, 728, 96, False), (1920, 1032, 120, False), (2560, 1392, 144, True)])
def test_kucuk_ekranda_pencere_tasmaz(baslat, monkeypatch, en, yuk, dpi, sigar):
    def alan(ne, _, r, __):
        r._obj.right, r._obj.bottom = en, yuk
        return 1
    monkeypatch.setattr(baslat.ctypes, "windll", types.SimpleNamespace(user32=types.SimpleNamespace(SystemParametersInfoW=alan, GetDpiForSystem=lambda: dpi)))
    assert baslat.ekrana_sigar(1360, 880) is sigar


def test_kapatma_sorusu_ust_uste_acilmaz(baslat, monkeypatch):
    """İş sürerken X'e her basışta yeni bir "Kapatılsın mı?" kutusu açılıyordu."""
    b = baslat
    soru, one, ic, yanit = [], [], [], [6]

    class Sahte:
        FindWindowW = staticmethod(lambda *a: 5)
        SetForegroundWindow = staticmethod(one.append)

        @staticmethod
        def MessageBoxW(*a):
            soru.append(a[1])
            ic.append(b.kapatilsin_mi() if len(soru) < 5 else None)     # kutu açıkken yeniden X
            return yanit[0]
    monkeypatch.setattr(b.ctypes, "windll", types.SimpleNamespace(user32=Sahte))
    assert b.kapatilsin_mi() is True and len(soru) == 1 and ic == [False] and one == [5]
    yanit[0] = 7
    assert b.kapatilsin_mi() is False and len(soru) == 2                # kapandıktan sonra yeniden sorulur
