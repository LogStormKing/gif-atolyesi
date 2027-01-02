# PyInstaller tarifi. Elle çalıştırma: python paket/derle.py
import re
from pathlib import Path

from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct,
                                                 VSVersionInfo)

KOK = Path(SPECPATH).parent
SURUM = re.search(r'SURUM = "([\d.]+)"', (KOK / "atolye/__init__.py").read_text(encoding="utf-8"))[1]
dort = tuple((list(map(int, SURUM.split("."))) + [0] * 4)[:4])

a = Analysis(
    [str(KOK / "baslat.pyw")],
    pathex=[str(KOK)],
    datas=[(str(KOK / "web"), "web"), (str(KOK / "modeller" / "*.onnx"), "modeller")],
    # onnxruntime bunları yalnız model dönüştürürken ister, pencere kitaplığı da yalnız başka sistemlerde
    excludes=["sympy", "mpmath", "pytest", "_pytest", "pygments", "tkinter", "PyQt5", "PyQt6", "PySide2", "PySide6", "gi", "IPython", "matplotlib"],
)
# videoyu ffmpeg.exe okuyor, OpenCV'nin kendi video kitaplığı kullanılmıyor
a.binaries = [b for b in a.binaries if "opencv_videoio_ffmpeg" not in b[0]]

bilgi = VSVersionInfo(
    ffi=FixedFileInfo(filevers=dort, prodvers=dort),
    kids=[StringFileInfo([StringTable("041f04b0", [
        StringStruct("CompanyName", "LogStormKing"), StringStruct("FileDescription", "GIF Atölyesi"), StringStruct("FileVersion", SURUM),
        StringStruct("ProductName", "GIF Atölyesi"), StringStruct("ProductVersion", SURUM), StringStruct("LegalCopyright", "MIT"),
        StringStruct("OriginalFilename", "GIF Atolyesi.exe")])]),
        VarFileInfo([VarStruct("Translation", [0x041f, 1200])])])

exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name="GIF Atolyesi", console=False, upx=False,     # upx virüs uyarısını artırır
          icon=str(KOK / "web" / "simge.ico"), version=bilgi)
COLLECT(exe, a.binaries, a.datas, upx=False, name="GIF Atolyesi")
