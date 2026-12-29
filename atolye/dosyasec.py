"""Windows'un dosya seçme penceresi.

Pencere kitaplığınınki (.NET OpenFileDialog) burada hiç görünmeden takılıyordu, çağrı da sonsuza dek bekliyordu.
comdlg32 aynı pencereyi sorunsuz açıyor.
"""
import ctypes as c
import ctypes.wintypes as w
import threading
from pathlib import Path


class _Istek(c.Structure):
    _fields_ = [("boy", w.DWORD), ("sahip", w.HWND), ("ornek", w.HINSTANCE), ("suzgec", c.c_void_p), ("ozel", c.c_void_p),
                ("ozel_boy", w.DWORD), ("suzgec_no", w.DWORD), ("dosya", c.c_void_p), ("dosya_boy", w.DWORD), ("ad", c.c_void_p),
                ("ad_boy", w.DWORD), ("klasor", w.LPCWSTR), ("baslik", w.LPCWSTR), ("bayrak", w.DWORD), ("yer", w.WORD),
                ("uzanti_yeri", w.WORD), ("uzanti", w.LPCWSTR), ("veri", w.LPARAM), ("kanca", c.c_void_p), ("sablon", w.LPCWSTR),
                ("ayrilmis", c.c_void_p), ("ayrilmis2", w.DWORD), ("bayrak2", w.DWORD)]


# çoklu seçim | salt okunur kutusu yok | klasör değişmez | yol var olmalı | dosya var olmalı | yeni görünüm
BAYRAK = 0x200 | 0x4 | 0x8 | 0x800 | 0x1000 | 0x80000
AZ_YER = 0x3003                 # FNERR_BUFFERTOOSMALL
_acik = threading.Lock()


def coz(metin):
    """Tek dosyada tam yol, çokluda "klasör, ad, ad…" gelir; parçalar boş karakterle ayrılır."""
    P = metin.split("\0\0")[0].split("\0")
    return [P[0]] if len(P) == 1 and P[0] else [str(Path(P[0]) / x) for x in P[1:]]


def sec(ad, uzanti, sahip=None, baslik="Dosya seç"):
    """Seçilen dosyaların yolları; vazgeçilirse boş liste."""
    if not _acik.acquire(blocking=False):       # düğmeye iki kez basıldı: ikinci pencere açılmasın
        return []
    try:
        return _sec(ad, uzanti, sahip, baslik)
    finally:
        _acik.release()


def _sec(ad, uzanti, sahip, baslik):
    tur = ";".join("*" + u for u in sorted(uzanti))
    suz = c.create_unicode_buffer(f"{ad}\0{tur}\0Tüm dosyalar\0*.*\0")
    yer, R, H = c.create_unicode_buffer(1 << 18), [], []

    def ac():                   # pencere kendi iş parçacığında açılır, COM kipi başkasınınkine karışmaz
        try:
            c.windll.ole32.CoInitializeEx(None, 2)
            try:
                i = _Istek(boy=c.sizeof(_Istek), sahip=sahip, suzgec=c.addressof(suz), suzgec_no=1, dosya=c.addressof(yer),
                           dosya_boy=len(yer), baslik=baslik, bayrak=BAYRAK)
                if c.windll.comdlg32.GetOpenFileNameW(c.byref(i)):
                    R.extend(coz(yer[:]))
                elif (h := c.windll.comdlg32.CommDlgExtendedError()):
                    H.append("Çok fazla dosya seçildi, bölerek ekle." if h == AZ_YER else f"Dosya penceresi açılamadı ({h:#x}).")
            finally:
                c.windll.ole32.CoUninitialize()
        except Exception as e:
            H.append(f"Dosya penceresi açılamadı ({e}).")
    t = threading.Thread(target=ac, daemon=True)
    t.start()
    t.join()
    if H:
        raise ValueError(H[0])
    return R
