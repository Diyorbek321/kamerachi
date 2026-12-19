"""Boshqaruv paneli: brauzer orqali kamera, zona, o'qituvchi, jadval va sozlamalarni boshqarish."""

import os

# Yuklangan rasm "siqilgan bomba" bo'lmasin: 4 MB fayl 30000x30000 deb e'lon qilib GB'lab xotira olmasin.
# OpenCV bu qiymatni birinchi dekodlashda o'qiydi — panel import qilinganda o'rnatiladi.
os.environ.setdefault("OPENCV_IO_MAX_IMAGE_PIXELS", str(50_000_000))
