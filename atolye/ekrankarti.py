"""ONNX modellerinin ortak kapısı.

DirectML'de iki model aynı anda çalışırsa süreç çökebiliyor; açma ve çalıştırma hep tek sıradan geçer.
Ekran kartı yoksa ya da çalışırken hata verirse (sürücü sıfırlandı, belleği yetmedi) işlemciyle sürer.
"""
import os
import threading
from collections import OrderedDict, deque
from contextlib import contextmanager

import numpy as np


class Sira:
    """Gelen sırayla tek tek geçiş. Kullanıcının başında beklediği kısa iş (acele) sürerken uzun işler durup bekler."""

    def __init__(self):
        self.c, self.ben = threading.Condition(), threading.local()
        self.dolu, self.aceleler, self.on, self.arka = False, 0, deque(), deque()

    def __enter__(self):
        ben, acele = object(), getattr(self.ben, "acele", False)
        L = self.on if acele else self.arka
        with self.c:
            L.append(ben)
            try:
                self.c.wait_for(lambda: not self.dolu and L[0] is ben and (acele or not self.aceleler))
                self.dolu = True
            finally:
                L.remove(ben)
        return self

    def __exit__(self, *_):
        with self.c:
            self.dolu = False
            self.c.notify_all()

    @contextmanager
    def acele(self):
        onceki, self.ben.acele = getattr(self.ben, "acele", False), True
        with self.c:
            self.aceleler += 1
        try:
            yield
        finally:
            self.ben.acele = onceki
            with self.c:
                self.aceleler -= 1
                self.c.notify_all()


KILIT = Sira()
EKRAN = ("DmlExecutionProvider", "CUDAExecutionProvider")
AZAMI_BOY = 4                     # aynı anda açık tutulan kare boyu sayısı


def _metin(e):
    """Windows hata metnini Türkçe kod sayfasıyla verir; kitaplık onu UTF-8 sanıp ikinci bir hata çıkarır."""
    return e.object.decode("cp1254", "replace") if isinstance(e, UnicodeDecodeError) else str(e)


class Model:
    """boy: (yükseklik, genişlik) verilirse her kare boyuna ayrı oturum açılır.

    DirectML ilk gördüğü kare boyuna göre hazırlanıyor; aynı oturuma başka boy gelince yüz modeli 10 kat yavaşlıyordu.
    """

    def __init__(self, yol, boy=None):
        if not yol.exists():
            raise FileNotFoundError(f"{yol.name} yok")
        self.yol, self.boylu, self.boylar = yol, boy is not None, OrderedDict()
        self.islemci = bool(os.environ.get("ATOLYE_ISLEMCI"))
        # yükleyen iş çağıranın kilidini tutar; acele bir iş o kilidi beklerken arka sırada kalırsa ikisi de takılır
        with KILIT.acele(), KILIT:
            self._hazirla(boy)

    def _hazirla(self, boy):
        """Bu kare boyunun oturumunu self.o yapar, yoksa açar."""
        boy = tuple(boy) if self.boylu and not self.islemci else None
        if boy not in self.boylar:
            self.boylar[boy] = self._ac(self.islemci, *([boy] if boy else []))
            if len(self.boylar) > AZAMI_BOY:
                self.boylar.popitem(last=False)
        self.boylar.move_to_end(boy)
        self.o = self.boylar[boy]

    def _ac(self, islemci, boy=None):
        import onnxruntime as ort
        ort.set_default_logger_severity(3)
        var = [p for p in EKRAN if p in ort.get_available_providers()]
        if var and not islemci:
            a = ort.SessionOptions()
            a.enable_mem_pattern = False
            a.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
            for ad, n in zip(("batch", "height", "width"), (1, *boy) if boy else ()):
                a.add_free_dimension_override_by_name(ad, n)
            try:
                return ort.InferenceSession(str(self.yol), a, providers=[*var, "CPUExecutionProvider"])
            except Exception as e:
                print(f"{self.yol.name} ekran kartında açılamadı, işlemciye geçildi:", _metin(e)[-300:])
                self.islemci = True
        return ort.InferenceSession(str(self.yol), ort.SessionOptions(), providers=["CPUExecutionProvider"])

    @property
    def saglayici(self):
        """'Dml', 'CUDA' ya da 'CPU'."""
        return self.o.get_providers()[0].replace("ExecutionProvider", "")

    def __call__(self, x):
        x = np.ascontiguousarray(x)
        with KILIT:
            for deneme in range(3):
                self._hazirla(x.shape[2:])
                try:
                    return self.o.run(None, {self.o.get_inputs()[0].name: x})[0][0]
                except Exception as e:
                    if self.saglayici == "CPU":
                        raise RuntimeError("Model çalıştırılamadı: " + _metin(e)[-200:]) from None
                    # sürücü sıfırlandıysa yeni oturum yeter; yine olmazsa işlemci
                    print("Ekran kartı hatası:", _metin(e)[-300:])
                    self.islemci = deneme > 0
                    self.boylar.clear()
