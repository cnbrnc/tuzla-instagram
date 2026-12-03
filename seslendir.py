#!/usr/bin/env python3
"""Türkçe seslendirme (yapay ses) üretir: Piper sesleri.

  python3 seslendir.py <ses> "<metin>" <çıktı.wav> [--hiz 1.0]        ses: st0 … st9 (Supertonic) ya da fahrettin / fettah (Piper)

Sesler (ikisi de CC0 lisanslı veriyle eğitilmiş; ticari kullanım serbest): fahrettin, fettah.
"dfki" sesi KULLANILMAZ (CC BY-NC-SA: ticari kullanım yasak).
Modeller depoda durmaz; yoksa GitHub'dan indirilir (k2-fsa/sherpa-onnx, tts-models) ve work/tts/ altına açılır.
Kurulum: pip install --break-system-packages piper-tts
--hiz: 1.0 olağan; 1.1 daha hızlı, 0.9 daha yavaş konuşur.
Robot sesi dinleyemez: anlaşılırlığı dinle.py ile (yazıya döküp metinle karşılaştırarak) denetler; doğallığı kullanıcı dinleyip onaylar.
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
SESLER = ("fahrettin", "fettah")          # Piper (eski; kullanıcı çok yapay buldu, yayında kullanma)
# Supertonic 3 (1 Aralık 2026'dan beri asıl ses): 31 dil, Türkçe dahil; 10 ses, "st0" … "st9".
# Ölçülen ses perdeleri: st0–st4 kadın (169–252 Hz), st5 ince erkek (176 Hz), st6 98 Hz, st7 122 Hz, st8 125 Hz, st9 88 Hz (en kalın).
# Model: GitHub k2-fsa/sherpa-onnx tts-models (sherpa-onnx-supertonic-3-tts-int8-2026-05-11). Lisans: kod MIT, model OpenRAIL-M
# (ticari kullanım serbest; zararlı ve aldatıcı kullanım yasak). Kurulum: pip install --break-system-packages sherpa-onnx soundfile
ST_ADRES = "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/sherpa-onnx-supertonic-3-tts-int8-2026-05-11.tar.bz2"
ST_DIZIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "work", "tts", "supertonic", "sherpa-onnx-supertonic-3-tts-int8-2026-05-11")
_st = None


def supertonic():
    global _st
    if _st is None:
        import sherpa_onnx
        if not os.path.exists(os.path.join(ST_DIZIN, "tts.json")):
            kok = os.path.dirname(ST_DIZIN)
            os.makedirs(kok, exist_ok=True)
            arsiv = os.path.join(kok, "model.tar.bz2")
            subprocess.run(["curl", "-sL", "-m", "600", "-o", arsiv, ST_ADRES], check=True)
            subprocess.run(["tar", "xjf", arsiv, "-C", kok], check=True)
            os.remove(arsiv)
        d = ST_DIZIN
        cfg = sherpa_onnx.OfflineTtsConfig(model=sherpa_onnx.OfflineTtsModelConfig(
            supertonic=sherpa_onnx.OfflineTtsSupertonicModelConfig(
                duration_predictor=d + "/duration_predictor.int8.onnx", text_encoder=d + "/text_encoder.int8.onnx",
                vector_estimator=d + "/vector_estimator.int8.onnx", vocoder=d + "/vocoder.int8.onnx",
                tts_json=d + "/tts.json", unicode_indexer=d + "/unicode_indexer.bin", voice_style=d + "/voice.bin"),
            num_threads=2))
        _st = sherpa_onnx.OfflineTts(cfg)
    return _st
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
    if ses.startswith("st"):
        import sherpa_onnx
        import soundfile as sf
        g = sherpa_onnx.GenerationConfig()
        g.sid, g.speed, g.num_steps, g.extra = int(ses[2:]), hiz, 10, {"lang": "tr"}
        a = supertonic().generate(metin, g)
        sf.write(cikti, a.samples, a.sample_rate, subtype="PCM_16")
        return len(a.samples) / float(a.sample_rate)
    m = model(ses)
    subprocess.run(["piper", "-m", m, "-c", m + ".json", "--length-scale", "%.3f" % (1.0 / hiz), "-f", cikti],
                   input=metin.encode("utf-8"), check=True, capture_output=True)
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", cikti],
                       capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


def seslendir_denetimli(ses, metin, cikti, hiz=1.0, deneme=6, beklenen=None):
    """Yapay ses her üretimde biraz farklı okur. En çok 'deneme' kez üretir, her birini dinle.py ile yazıya döker,
    metne (ya da 'beklenen' yazıya; sayılar yazıya rakamla dökülür) en yakın olanı bırakır.
    Döndürür: (süre, duyulan yazı, birebir tuttu mu)."""
    import shutil
    import dinle

    def uzaklik(a, b):
        onceki = list(range(len(b) + 1))
        for i, x in enumerate(a, 1):
            simdi = [i]
            for j, y in enumerate(b, 1):
                simdi.append(min(onceki[j] + 1, simdi[j - 1] + 1, onceki[j - 1] + (x != y)))
            onceki = simdi
        return onceki[-1]

    hedef = dinle.sade(beklenen or metin)
    en_iyi = None
    gecici = cikti + ".deneme.wav"
    for _ in range(deneme):
        sure = seslendir(ses, metin, gecici, hiz)
        duyulan = dinle.dinle(gecici)
        u = uzaklik(dinle.sade(duyulan), hedef)
        if en_iyi is None or u < en_iyi[0]:
            en_iyi = (u, sure, duyulan)
            shutil.copy(gecici, cikti)
        if u == 0:
            break
    if os.path.exists(gecici):
        os.remove(gecici)
    return en_iyi[1], en_iyi[2], en_iyi[0] == 0


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) < 3:
        raise SystemExit(__doc__)
    hiz = float(a[a.index("--hiz") + 1]) if "--hiz" in a else 1.0
    print("%.2f sn" % seslendir(a[0], a[1], a[2], hiz))
