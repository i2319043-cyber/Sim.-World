#!/usr/bin/env python3
# Вырезание рисованных животных -> RGBA 128x80 + нормализация масштаба внутри пары кадров (a/b)
import io, json, base64, os
import numpy as np
from PIL import Image, ImageFilter

SRC = "/home/user/art_src/animals"
DST = "/home/user/art_src/animals_cut"
TYPES = ["deer_a", "deer_b", "boar_a", "boar_b", "rabbit_a", "rabbit_b", "wolf_a", "wolf_b", "fox_a", "fox_b"]
SPECIES = ["deer", "boar", "rabbit", "wolf", "fox"]
os.makedirs(DST, exist_ok=True)

def trim_to_magenta(im):
    # некоторые генерации отдаются с «бумажной» рамкой вокруг магентового поля — подрезаем до него
    a = np.asarray(im.convert("RGB")).astype(np.float32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    mag = (g < 118) & (b > 112) & (r > g + 52)
    rows = np.where(mag.mean(axis=1) > 0.45)[0]
    cols = np.where(mag.mean(axis=0) > 0.45)[0]
    if len(rows) and len(cols):
        im = im.crop((cols.min(), rows.min(), cols.max() + 1, rows.max() + 1))
    return im

def key_mag(im):
    im = trim_to_magenta(im)
    a = np.asarray(im.convert("RGB")).astype(np.float32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    bg = (g < 118) & (b > 112) & (r > b * 0.78) & (r > g + 52)
    alpha = np.where(bg, 0.0, 255.0).astype(np.uint8)
    am = Image.fromarray(alpha, "L").filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(1.3))
    alpha = np.asarray(am).astype(np.float32)
    edge = alpha < 250.0
    a[..., 0] = np.where(edge, np.minimum(r, g + 26), r)
    a[..., 2] = np.where(edge, np.minimum(b, g + 34), b)
    return Image.fromarray(np.dstack([a, alpha]).astype(np.uint8), "RGBA")

cell_w, cell_h = 128, 80
cuts = {}
for t in TYPES:
    cut = key_mag(Image.open(f"{SRC}/{t}.png"))
    cuts[t] = cut.crop(cut.getbbox())

manifest = {}
contact = Image.new("RGBA", (cell_w * len(TYPES), cell_h), (26, 30, 40, 255))
for si, sp in enumerate(SPECIES):
    a_, b_ = cuts[f"{sp}_a"], cuts[f"{sp}_b"]
    H_TARGET = {"deer": 74, "boar": 56, "rabbit": 42, "wolf": 52, "fox": 44}[sp]
    for frame, t in enumerate((f"{sp}_a", f"{sp}_b")):
        i = si * 2 + frame
        cut = cuts[t]
        sc = H_TARGET / cut.height
        size = (max(1, int(cut.width * sc)), max(1, int(cut.height * sc)))
        cut = cut.resize(size, Image.LANCZOS)
        if cut.width > cell_w - 2:  # страховка: вписать по ширине
            cut = cut.resize((cell_w - 2, max(1, int(cut.height * (cell_w - 2) / cut.width))), Image.LANCZOS)
        c = Image.new("RGBA", (cell_w, cell_h), (0, 0, 0, 0))
        c.paste(cut, ((cell_w - cut.width) // 2, cell_h - cut.height - 1), cut)
        c.save(f"{DST}/{t}.png")
        contact.paste(c, (i * cell_w, 0), c)
        buf = io.BytesIO(); c.save(buf, "PNG", optimize=True)
        uri = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
        manifest[t] = uri
        print(f"{t}: -> {cut.width}x{cut.height}, uri {len(uri)//1024} КБ")

contact.save("/home/user/qa/animals_contact.png")
js = "// Рисованные звери (гуашь, сгенерированы). Сборка: python3 qa/paint_animals.py\nwindow.__PAINTED_ANIMALS = " + json.dumps(manifest, ensure_ascii=False) + ";\n"
io.open("/home/user/v6build/animals_manifest.js", "w", encoding="utf-8").write(js)
print("готово: v6build/animals_manifest.js")
