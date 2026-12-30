#!/usr/bin/env python3
"""Başlık yazı tipi (Barlow Condensed) kurulu değilse assets/fonts/ klasöründen kurar.

Yeni bir çalışma alanında bu yazı tipi olmayabilir; o zaman başlıklar sessizce geniş bir yedek yazı tipiyle çizilir
ve bütün tasarım bozulur (30 Aralık 2026'da yaşandı). reel.py ve render.py başlarken bunu çağırır.
"""
import glob
import os
import shutil
import subprocess

ROOT = os.path.dirname(os.path.abspath(__file__))


def kur():
    try:
        var = "Barlow Condensed" in subprocess.run(["fc-list"], capture_output=True, text=True).stdout
    except OSError:
        return
    if var:
        return
    hedef = os.path.expanduser("~/.fonts")
    os.makedirs(hedef, exist_ok=True)
    for f in glob.glob(os.path.join(ROOT, "assets", "fonts", "*.ttf")):
        shutil.copy2(f, hedef)
    subprocess.run(["fc-cache", "-f"], capture_output=True)
    print("yazı tipi kuruldu: Barlow Condensed")


if __name__ == "__main__":
    kur()
