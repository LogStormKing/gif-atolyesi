"""Eksik modelleri indirir (özeti doğrulayarak) ve masaüstü/klasör kısayolunu oluşturur."""
import hashlib
import subprocess
import sys
import urllib.request
from pathlib import Path

KOK = Path(__file__).resolve().parent
HF = "https://huggingface.co/deepghs"
SF = "https://huggingface.co/skillsafe-ai"
MODEL = {
    "yuz.onnx": (f"{HF}/anime_face_detection/resolve/784dc4c0bb692351ddcdbe6131a050b17d3025d5/face_detect_v1.4_s/model.onnx", "403b5bc93b6ff789b7d183418df4a1364049bac00c24acd927604a7ff6891483"),
    "kafa.onnx": (f"{HF}/anime_head_detection/resolve/06604feee81983792a57c21081e539c0ae229833/head_detect_v2.0_s/model.onnx", "6679f9b71192298bbf174d82e9e5581c3237b0c3dc67deace7cdbf686b070a00"),
}


# çıktıları resmî Real-ESRGAN ağırlıklarıyla (xinntao, BSD-3) karşılaştırıldı, birebir aynı
MODEL["netlik_hizli.onnx"] = (f"{SF}/realesr-animevideov3/resolve/185e9142d439d17e3fb99395600fb7d08af09de5/model.onnx",
                              "78baa685a1a92cac6e14ab2af2a8ad0ef56fa48629563b1414e3a7acc54d86e2")
MODEL["netlik_guclu.onnx"] = (f"{SF}/realesrgan-x4plus-anime-6b/resolve/c001be50fae1c7a2bae8b2b4dec5e6fcbdbcca96/model.onnx",
                              "9a029dae374b2cd4c3eb2dbbed857e22e6d785687c767aa12828e7356b9fb378")


def ozet(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def modeller():
    (KOK / "modeller").mkdir(exist_ok=True)
    for ad, (adres, bek) in MODEL.items():
        y = KOK / "modeller" / ad
        if y.exists() and ozet(y) == bek:
            continue
        print(f"{ad} indiriliyor...", flush=True)
        g = y.with_suffix(".yarim")
        with urllib.request.urlopen(adres, timeout=60) as r, open(g, "wb") as f:
            while b := r.read(1 << 20):
                f.write(b)
        if ozet(g) != bek:
            g.unlink()
            sys.exit(f"{ad} doğrulanamadı, silindi. Yeniden dene.")
        g.replace(y)


def kisayol():
    import os
    b = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:LNK);$s.TargetPath=$env:HEDEF;$s.Arguments='\"'+$env:BETIK+'\"';"
         "$s.WorkingDirectory=$env:KOK;$s.IconLocation=$env:SIMGE;$s.Description='Videodan Discord pp ve banner GIF';$s.Save()")
    e = {**os.environ, "LNK": str(KOK / "GIF Atölyesi.lnk"), "HEDEF": str(KOK / ".venv/Scripts/pythonw.exe"), "BETIK": str(KOK / "baslat.pyw"),
         "KOK": str(KOK), "SIMGE": str(KOK / "web/simge.ico")}
    subprocess.run(["powershell", "-NoProfile", "-Command", b], env=e, check=True)


if __name__ == "__main__":
    modeller()
    kisayol()
