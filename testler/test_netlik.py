"""Kalite artırma: boyut, renk, önbellek, piksel çizim ayrımı."""
import cv2
import numpy as np
import pytest
from atolye import netlik


def cizim(n=200):
    g = np.full((n, n, 3), (225, 215, 240), np.uint8)
    cv2.circle(g, (n // 2, n // 2), n // 3, (180, 200, 90), -1, cv2.LINE_AA)
    cv2.circle(g, (n // 2, n // 2), n // 3, (30, 20, 25), 3, cv2.LINE_AA)
    cv2.line(g, (10, 20), (n - 20, n - 35), (40, 30, 200), 2, cv2.LINE_AA)
    return g


@pytest.mark.parametrize("duzey", ["hizli", "guclu"])
def test_artirma_netler_rengi_korur(duzey):
    if not netlik.hazir(duzey):
        pytest.skip("model yok")
    tam = cizim(480)
    kucuk = cv2.resize(tam, (200, 200), interpolation=cv2.INTER_AREA)
    ok, j = cv2.imencode(".jpg", kucuk, [cv2.IMWRITE_JPEG_QUALITY, 55])
    x = cv2.imdecode(j, 1)
    a = netlik.Artirici(duzey)
    y = a(x, (480, 480))
    duz = cv2.resize(x, (480, 480), interpolation=cv2.INTER_CUBIC)
    assert y.shape == (480, 480, 3) and y.dtype == np.uint8
    hata = lambda f: np.abs(f.astype(int) - tam).mean()
    assert hata(y) < hata(duz)                                  # düz büyütmeden aslına daha yakın
    assert np.abs(y.mean((0, 1)) - x.mean((0, 1))).max() < 2    # renk kaymaz


def test_ayni_kare_bir_kez_hesaplanir_goz_kirpma_atlanmaz():
    if not netlik.hazir("hizli"):
        pytest.skip("model yok")
    a, x = netlik.Artirici("hizli"), cizim()
    r = np.random.default_rng(0)
    y = a(x, (300, 300))
    assert a(np.clip(x + r.integers(-1, 2, x.shape), 0, 255).astype(np.uint8), (300, 300)) is y
    z = x.copy()
    z[90:100, 90:112] = 20                                      # küçük ama gerçek değişim
    assert a(z, (300, 300)) is not y
    assert a(z, (240, 240)).shape == (240, 240, 3)


def test_piksel_cizim_ayrimi():
    r = np.random.default_rng(1)
    ince = cv2.GaussianBlur(r.integers(0, 255, (180, 320, 3), np.uint8), (0, 0), 3)
    ince = cv2.normalize(ince, None, 0, 255, cv2.NORM_MINMAX)
    piksel = cv2.resize((ince // 48 * 48), (1280, 720), interpolation=cv2.INTER_NEAREST)
    duz = cv2.resize(ince, (1280, 720), interpolation=cv2.INTER_CUBIC)
    cv2.circle(duz, (600, 300), 200, (20, 20, 30), 6, cv2.LINE_AA)
    assert netlik.piksel_tarzi([piksel] * 3) and not netlik.piksel_tarzi([duz] * 3) and not netlik.piksel_tarzi([])


def test_duzey_secimi():
    A = {"netlik": "hizli"}
    assert netlik.etkin({}, A) == "hizli"
    assert netlik.etkin({"piksel": True}, A) == "kapali"
    assert netlik.etkin({"piksel": True, "netlik": "guclu"}, A) == "guclu"
    assert netlik.etkin({"netlik": "bozuk"}, A) == "kapali"


def test_iki_model_ayni_anda_calisinca_cokmez():
    """DirectML'de koşut iki model süreci düşürüyordu; çökerse pytest'i de götürmesin diye ayrı süreçte."""
    import subprocess
    import sys
    from atolye.ayar import KOK
    if not netlik.hazir("hizli"):
        pytest.skip("model yok")
    kod = ("import numpy as np;from concurrent.futures import ThreadPoolExecutor as T;from atolye import netlik,yuz\n"
           "r=np.random.default_rng(0)\n"
           "def a(i):\n x=netlik.Artirici('hizli')\n for k in range(4): x(r.integers(0,255,(200+31*i,)*2+(3,),np.uint8),(480,480))\n"
           "def b(i):\n for k in range(12): yuz.kare_bul(r.integers(0,255,(360,480+32*i,3),np.uint8))\n"
           "with T(6) as e:\n L=[e.submit(f,i) for i in range(3) for f in (a,b)]\n for g in L: g.result()\n"
           "print('tamam')")
    c = subprocess.run([sys.executable, "-c", kod], cwd=KOK, capture_output=True, text=True, timeout=120)
    assert c.returncode == 0 and "tamam" in c.stdout, c.stderr[-500:]
