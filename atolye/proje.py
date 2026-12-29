"""Her video için bir proje: adaylar, düzenlemeler, çıktılar. Diske JSON olarak yazılır."""
import hashlib
import json
import shutil
import threading
import time
from pathlib import Path

from . import setler
from .ayar import atomik_yaz, oku

BOS = {"ad": "", "set": "video", "onek": "video", "durum": "yeni", "hata": "", "eklendi": 0.0, "bilgi": None, "serit": None,
       "sahneler": [], "adaylar": [], "ciktilar": [], "gizli": False, "temiz": False}


def kimlik(yol: Path) -> str:
    """İçeriğe bağlı kimlik: video taşınsa ya da adı değişse de projesi bulunur."""
    yol = Path(yol)
    n = yol.stat().st_size
    h = hashlib.sha1(str(n).encode())
    with open(yol, "rb") as f:
        h.update(f.read(1 << 20))
        if n > 1 << 21:
            f.seek(-(1 << 20), 2)
            h.update(f.read())
    return h.hexdigest()[:14]


class Depo:
    def __init__(self, veri: Path):
        self.kok = Path(veri) / "projeler"
        self.kok.mkdir(parents=True, exist_ok=True)
        self.kilit = threading.RLock()
        self.p = {}
        for d in self.kok.iterdir():
            self._yukle(d)

    def _yukle(self, d: Path):
        f = d / "proje.json"
        try:
            x = self._oku(json.loads(oku(f)), d.name)
            self.p[x["id"]] = x
        except OSError as e:
            if f.exists():
                print(f"Kayıt okunamadı ({d.name}):", repr(e))
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            print(f"Bozuk kayıt atlandı ({d.name}):", repr(e))
            try:                            # elle kurtarılabilsin diye silinmez; video yeniden çözümlenir
                f.replace(d / "proje.json.bozuk")
            except OSError:
                pass

    @staticmethod
    def _oku(x, ad):
        """Kaydı denetler; eksik alanları tamamlar, kurtarılamayacak kayıtta hata verir."""
        if x["id"] != ad or not isinstance(x["yol"], str):
            raise ValueError("kimlik ya da yol tutmuyor")
        x = {**json.loads(json.dumps(BOS)), **x}
        if any(type(x[k]) is not type(BOS[k]) for k in ("ad", "set", "onek", "sahneler", "adaylar", "ciktilar")):
            raise ValueError("alan türü yanlış")
        for a in x["adaylar"]:
            a["id"], a["tur"], a["ad"], a["mod"], a["bas"], a["son"], a["sinir"][1], a["iz"], a["puan"], a["secili"], a["yuz"]
            [a["kutu"][k] + 0 for k in "xywh"]
        for c in x["ciktilar"]:
            c["dosya"], c["tur"], c["imza"], c["gonderildi"]
            c.setdefault("id", c["aday"])
        if x["durum"] == "cozuluyor":
            x["durum"] = "cozuldu" if x["adaylar"] else "yeni"
        return x

    def klasor(self, pid) -> Path:
        return self.kok / pid

    def al(self, pid) -> dict:
        try:
            return self.p[pid]
        except KeyError:
            raise KeyError("Proje bulunamadı.") from None

    def kaydet(self, x):
        with self.kilit:
            if x["id"] in self.p:
                atomik_yaz(self.klasor(x["id"]) / "proje.json", json.dumps(x, ensure_ascii=False))

    def ekle(self, yol: Path) -> dict:
        yol = Path(yol).resolve()
        pid = kimlik(yol)
        with self.kilit:
            if pid not in self.p and (self.klasor(pid) / "proje.json").exists():
                self._yukle(self.klasor(pid))           # açılışta okunamamıştı; üstüne boş kayıt yazılmasın
            if pid in self.p:
                x = self.p[pid]
                if not Path(x["yol"]).exists():
                    x["yol"] = str(yol)
                x["gizli"] = False
            else:
                s = k = setler.slug(yol.name)
                alinan, i = {y["set"] for y in self.p.values() if not y["gizli"]}, 2
                while s in alinan:              # "şarkı (1)" ile "şarkı (2)" aynı klasöre düşmesin
                    s, i = f"{k}_{i}", i + 1
                x = {**json.loads(json.dumps(BOS)), "id": pid, "yol": str(yol), "ad": yol.stem, "set": s, "onek": setler.onek(s),
                     "eklendi": time.time()}
                self.p[pid] = x
            self.kaydet(x)
            return x

    def sil(self, pid):
        """Yalnız uygulamanın çalışma kaydını siler; videoya ve GIF'lere dokunmaz."""
        with self.kilit:
            self.al(pid)
            del self.p[pid]
        shutil.rmtree(self.klasor(pid), ignore_errors=True)

    def aday(self, pid, cid):
        for a in self.al(pid)["adaylar"]:
            if a["id"] == cid:
                return a
        raise KeyError("Aday bulunamadı.")
