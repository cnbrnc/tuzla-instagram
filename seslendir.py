#!/usr/bin/env python3
"""Türkçe seslendirme (yapay ses) üretir: Piper sesleri.

  python3 seslendir.py <ses> "<metin>" <çıktı.wav> [--hiz 1.0]

Sesler (ikisi de CC0 lisanslı veriyle eğitilmiş; ticari kullanım serbest): fahrettin, fettah.
"dfki" sesi KULLANILMAZ (CC BY-NC-SA: ticari kullanım yasak).
Modeller depoda durmaz; yoksa GitHub'dan indirilir (k2-fsa/sherpa-onnx, tts-models) ve work/tts/ altına açılır.
Kurulum: pip install --break-system-packages piper-tts
--hiz: 1.0 olağan; 1.1 daha hızlı, 0.9 daha yavaş konuşur.
Robot sesi dinleyemez: telaffuzu kullanıcı dinleyip onaylar.
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
SESLER = ("fahrettin", "fettah")
ADRES = "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/vits-piper-tr_TR-%s-medium.tar.bz2"


def model(ses):
    if ses not in SESLER:
        raise SystemExit("HATA: ses %s olmalı" % " ya da ".join(SESLER))
    kok = os.path.join(ROOT, "work", "tts", ses)
    m = os.path.join(kok, "vits-piper-tr_TR-%s-medium" % ses, "tr_TR-%s-medium.onnx" % ses)
    if not os.path.exists(m):
        os.makedirs(kok, exist_ok=True)
        arsiv = os.path.join(kok, "model.tar.bz2")
        subprocess.run(["curl", "-sL", "-m", "300", "-o", arsiv, ADRES % ses], check=True)
        subprocess.run(["tar", "xjf", arsiv, "-C", kok], check=True)
        os.remove(arsiv)
    return m


def seslendir(ses, metin, cikti, hiz=1.0):
    """Metni seslendirir, wav yazar, süreyi (sn) döndürür."""
    m = model(ses)
    subprocess.run(["piper", "-m", m, "-c", m + ".json", "--length-scale", "%.3f" % (1.0 / hiz), "-f", cikti],
                   input=metin.encode("utf-8"), check=True, capture_output=True)
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", cikti],
                       capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) < 3:
        raise SystemExit(__doc__)
    hiz = float(a[a.index("--hiz") + 1]) if "--hiz" in a else 1.0
    print("%.2f sn" % seslendir(a[0], a[1], a[2], hiz))
