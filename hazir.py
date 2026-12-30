#!/usr/bin/env python3
"""Hazır (tek parça) seslendirme kaydını adımlara böler: sessizlikleri bulur, beklenen cümlelere oturtur, yazıya döker.

  python3 hazir.py <kayıt.mp3> "<1. adımın metni>" "<2. adımın metni>" ...

Çıktı: kaydın tam dökümü ve "bolumler": [[t0, t1], ...] (senaryodaki "hazir_ses" alanına yazılır).
Sınırlar, cümle uzunluklarına göre beklenen yere en yakın ve en uzun sessizliklerden seçilir; her bölümün dökümünü oku, kayma varsa elle düzelt.
"""
import json
import os
import re
import subprocess
import sys

import dinle


def sessizlikler(wav, esik="-38dB", en_az=0.12):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", wav, "-af", "silencedetect=noise=%s:d=%s" % (esik, en_az), "-f", "null", "-"],
                       capture_output=True, text=True).stderr
    bas = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", r)]
    son = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", r)]
    return list(zip(bas, son))


def bol(mp3, metinler):
    wav = mp3.rsplit(".", 1)[0] + ".wav"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", mp3, "-ac", "1", "-ar", "44100", wav], check=True)
    sure = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", wav], capture_output=True, text=True).stdout)
    ss = sessizlikler(wav)
    bas = ss[0][1] if ss and ss[0][0] < 0.05 else 0.0
    bit = ss[-1][0] if ss and ss[-1][1] > sure - 0.05 else sure
    ic = [s for s in ss if s[0] > bas + 0.05 and s[1] < bit - 0.05]
    n = len(metinler)
    harf = [len(re.sub(r"\[[^\]]*\]", "", m)) + 6 for m in metinler]
    top, kum, beklenen = float(sum(harf)), 0.0, []
    for h in harf[:-1]:
        kum += h
        beklenen.append(bas + (bit - bas) * kum / top)
    # dinamik programlama: n-1 sınırı sırayla sessizliklere ata; beklenen yere yakınlık ve sessizliğin uzunluğu ödüllendirilir
    INF = 1e9
    m = len(ic)
    if m < n - 1:
        raise SystemExit("HATA: %d sınır gerek, %d sessizlik bulundu; eşiği değiştir ya da metni böl" % (n - 1, m))
    d = [[INF] * (m + 1) for _ in range(n)]
    iz = [[-1] * (m + 1) for _ in range(n)]
    d[0][0] = 0.0
    for k in range(1, n):
        en, enj = INF, -1
        for j in range(1, m + 1):
            if d[k - 1][j - 1] < en:
                en, enj = d[k - 1][j - 1], j - 1
            if en < INF:
                a, b = ic[j - 1]
                bedel = abs((a + b) / 2 - beklenen[k - 1]) - 2.5 * (b - a)
                if en + bedel < d[k][j]:
                    d[k][j], iz[k][j] = en + bedel, enj
    j = min(range(n - 1, m + 1), key=lambda x: d[n - 1][x])
    sec = []
    for k in range(n - 1, 0, -1):
        sec.append(ic[j - 1])
        j = iz[k][j]
    sec.reverse()
    bolumler, t = [], bas
    for a, b in sec:
        bolumler.append([round(t, 2), round(a, 2)])
        t = b
    bolumler.append([round(t, 2), round(bit, 2)])
    return wav, sure, bolumler, ss


if __name__ == "__main__":
    mp3, metinler = sys.argv[1], sys.argv[2:]
    wav, sure, bolumler, ss = bol(mp3, metinler)
    print("süre %.2f | tam döküm: %s" % (sure, dinle.dinle(wav)))
    for (a, b), mt in zip(bolumler, metinler):
        parca = wav[:-4] + ".parca.wav"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(max(0, a - 0.05)), "-t", str(b - a + 0.1), "-i", wav, parca], check=True)
        print("  %5.2f-%5.2f | %s  →  %s" % (a, b, mt, dinle.dinle(parca)))
    print(json.dumps(bolumler))


def parcala(mp3, metinler, klasor, on_ek):
    """Kaydı adımlara böler ve her adımı ayrı wav olarak yazar (sahne.py'de replik "dosya" alanı için).
    Döndürür: [(wav yolu, yazıya dökümü), ...]"""
    wav, sure, bolumler, ss = bol(mp3, metinler)
    os.makedirs(klasor, exist_ok=True)
    sonuc = []
    for i, (a, b) in enumerate(bolumler, 1):
        yol = os.path.join(klasor, "%s%d.wav" % (on_ek, i))
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(max(0, a - 0.04)), "-t", str(b - a + 0.14), "-i", wav,
                        "-af", "afade=t=in:d=0.02,areverse,afade=t=in:d=0.05,areverse", yol], check=True)
        sonuc.append((yol, dinle.dinle(yol)))
    return sonuc
