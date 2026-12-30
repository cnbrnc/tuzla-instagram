#!/usr/bin/env python3
"""Ses dosyasını yazıya döker (Whisper small, Türkçe). Robot sesi dinleyemez; üretilen seslendirmenin
ANLAŞILIR olup olmadığını böyle denetler (doğallığı ölçmez, onu kullanıcı dinler).

  python3 dinle.py <ses.wav> [...]

Model depoda durmaz: work/asr/sherpa-onnx-whisper-small (GitHub: k2-fsa/sherpa-onnx, asr-models).
"""
import os
import subprocess
import struct
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
_rec = None


def tanici():
    global _rec
    if _rec is None:
        import sherpa_onnx
        d = os.path.join(ROOT, "work", "asr", "sherpa-onnx-whisper-small")
        if not os.path.exists(os.path.join(d, "small-encoder.int8.onnx")):     # model depoda durmaz; ilk kullanımda iner
            kok = os.path.dirname(d)
            os.makedirs(kok, exist_ok=True)
            arsiv = os.path.join(kok, "model.tar.bz2")
            subprocess.run(["curl", "-sSL", "-m", "900", "-o", arsiv,
                            "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-whisper-small.tar.bz2"], check=True)
            subprocess.run(["tar", "xjf", arsiv, "-C", kok], check=True)
            os.remove(arsiv)
        _rec = sherpa_onnx.OfflineRecognizer.from_whisper(
            encoder=os.path.join(d, "small-encoder.int8.onnx"), decoder=os.path.join(d, "small-decoder.int8.onnx"),
            tokens=os.path.join(d, "small-tokens.txt"), language="tr", task="transcribe", num_threads=2)
    return _rec


def dinle(yol):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", yol, "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                       capture_output=True, check=True).stdout
    ornek = [x / 32768.0 for x in struct.unpack("<%dh" % (len(r) // 2), r)]
    ornek += [0.0] * (16000 * 3)          # sona sessizlik: kısa kayıtta yazıya dökme erken kesilmesin
    rec = tanici()
    s = rec.create_stream()
    s.accept_waveform(16000, ornek)
    rec.decode_stream(s)
    return s.result.text.strip()


def sade(metin):
    """Karşılaştırma için: Türkçe küçük harf, yalnız harf ve rakam."""
    return "".join(ch for ch in metin.replace("I", "ı").replace("İ", "i").lower() if ch.isalnum())


if __name__ == "__main__":
    for y in sys.argv[1:]:
        print(os.path.basename(y), "→", dinle(y))
