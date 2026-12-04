#!/usr/bin/env python3
# Вырезание рисованных спрайтов (магентовый фон) -> RGBA PNG + data-URI манифест для v6.
# Запуск: python3 qa/paint_sprites.py
import io, json, base64, os
import numpy as np
from PIL import Image

SRC = "/home/user/art_src/painted"
DST = "/home/user/art_src/painted_cut"
TYPES = ["oak", "pine", "birch", "willow", "reed", "bush", "rock"]
os.makedirs(DST, exist_ok=True)

def key_magenta(im):
    a = np.asarray(im.convert("RGB")).astype(np.float32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    # расстояние до магенты (255,0,255)
    dist = np.sqrt((r - 255) ** 2 + g ** 2 + (b - 255) ** 2)
    alpha = np.clip((dist - 60.0) / 90.0, 0.0, 1.0)   # <60 — фон, >150 — объект
    # деспилл: у краевых пикселей давим сине-красный отблеск
    ma = (r > g + 8) & (b > g + 8)
    a[..., 0] = np.where(ma, np.minimum(r, g + 18), r)
    a[..., 2] = np.where(ma, np.minimum(b, g + 24), b)
    a = np.dstack([a, alpha * 255.0]).astype(np.uint8)
    return Image.fromarray(a, "RGBA")

manifest = {}
cell_w, cell_h = 110, 140
contact = Image.new("RGBA", (cell_w * len(TYPES), cell_h), (30, 34, 44, 255))
for i, t in enumerate(TYPES):
    im = Image.open(f"{SRC}/{t}.png")
    cut = key_magenta(im)
    bbox = cut.getbbox()
    cut = cut.crop(bbox)
    # вписать в ячейку снизу по центру
    w, h = cut.size
    sc = min(cell_w / w, cell_h / h) * 0.96
    cut = cut.resize((max(1, int(w * sc)), max(1, int(h * sc))), Image.LANCZOS)
    cell = Image.new("RGBA", (cell_w, cell_h), (0, 0, 0, 0))
    cell.paste(cut, ((cell_w - cut.width) // 2, cell_h - cut.height - 2), cut)
    cell.save(f"{DST}/{t}.png")
    contact.paste(cell, (i * cell_w, 0), cell)
    buf = io.BytesIO(); cell.save(buf, "PNG", optimize=True)
    uri = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    manifest[t] = uri
    print(f"{t}: src {im.size[0]}x{im.size[1]} -> cell {cut.width}x{cut.height}, data-uri {len(uri)//1024} КБ")

contact.save("/home/user/qa/painted_contact.png")
js = "// Рисованные спрайты (гуашь, сгенерированы, вырезаны из магенты). Сборка: python3 qa/paint_sprites.py\nwindow.__PAINTED = " + json.dumps(manifest, ensure_ascii=False) + ";\n"
io.open("/home/user/v6build/painted_manifest.js", "w", encoding="utf-8").write(js)
print("манифест: v6build/painted_manifest.js | контактный лист: qa/painted_contact.png")
