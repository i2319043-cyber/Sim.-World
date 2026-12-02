#!/usr/bin/env python3
# Сборка заставочного ключ-арта: art_src/splash/splash_keyart.png -> v6build/splash_uri.txt (data-URI JPEG)
from PIL import Image
import base64, io, sys

SRC = "/home/user/art_src/splash/splash_keyart.png"
DST = "/home/user/v6build/splash_uri.txt"
W = 1664

im = Image.open(SRC).convert("RGB")
h = round(im.height * W / im.width)
im = im.resize((W, h), Image.LANCZOS)
buf = io.BytesIO()
im.save(buf, "JPEG", quality=80, optimize=True, progressive=True)
raw = buf.getvalue()
uri = "data:image/jpeg;base64," + base64.b64encode(raw).decode()
io.open(DST, "w", encoding="utf-8").write(uri)
print(f"заставка: {im.size[0]}x{im.size[1]}, JPEG {len(raw)//1024} КБ, data-URI {len(uri)//1024} КБ -> {DST}")
