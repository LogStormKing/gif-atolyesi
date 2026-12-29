import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from atolye import ayar as _ayar  # noqa: E402


def video_yaz(yol, kareler, fps="30", ek=()):
    n, h, w = kareler.shape[:3]
    subprocess.run([_ayar.arac("ffmpeg"), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", str(fps),
                    "-i", "-", "-c:v", "libx264", "-qp", "8", "-pix_fmt", "yuv420p", *ek, str(yol)], input=kareler.tobytes(), check=True)
    return yol


def sayac(n, w=320, h=180):
    """Her karesinde sıra numarası 8 bitlik siyah/beyaz kutularla yazılı video."""
    F = np.full((n, h, w, 3), 90, np.uint8)
    for i in range(n):
        for b in range(8):
            F[i, h // 4:h * 3 // 4, b * w // 8:(b + 1) * w // 8] = 235 if i >> b & 1 else 20
    return F


def oku_sayac(f):
    h, w = f.shape[:2]
    return sum(1 << b for b in range(8) if f[h // 2 - 4:h // 2 + 4, int((b + .5) * w / 8) - 3:int((b + .5) * w / 8) + 3].mean() > 128)


@pytest.fixture
def ayar(tmp_path):
    (tmp_path / "Yapılacak").mkdir()
    (tmp_path / "Setler").mkdir()
    a = _ayar.Ayar(tmp_path / "veri")
    a.guncelle({"sablon_klasoru": str(tmp_path)})
    return a
