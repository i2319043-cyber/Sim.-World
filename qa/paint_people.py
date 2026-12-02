#!/usr/bin/env python3
# Вырезание рисованных людей (текстурный магентовый фон) -> RGBA 160x160 + data-URI манифест
import io, json, base64, os
import numpy as np
from PIL import Image, ImageFilter

SRC = "/home/user/art_src/people"
DST = "/home/user/art_src/people_cut"
TYPES = ["man_front", "man_side", "man_back", "woman_front", "woman_side", "woman_back", "child_front", "child_side", "child_back",
         "man_walk_a", "man_walk_b", "man_walk_c", "woman_walk_a", "woman_walk_b", "child_walk_a", "child_walk_b",
         "man_front_a", "man_front_b", "man_back_a", "man_back_b",
         "woman_front_a", "woman_front_b", "woman_back_a", "woman_back_b",
         "child_front_a", "child_front_b", "child_back_a", "child_back_b"]
os.makedirs(DST, exist_ok=True)

def key_mag(im):
    a = np.asarray(im.convert("RGB")).astype(np.float32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    bg = (g < 118) & (b > 112) & (r > b * 0.78) & (r > g + 52)
    alpha = np.where(bg, 0.0, 255.0).astype(np.uint8)
    am = Image.fromarray(alpha, "L")
    am = am.filter(ImageFilter.MaxFilter(3))   # лёгкая эрозия объекта? MaxFilter расширяет непрозрачное — компенсируем краем
    am = am.filter(ImageFilter.GaussianBlur(1.4))
    alpha = np.asarray(am).astype(np.float32)
    # деспилл: на полупрозрачных краях давим розово-синий отблеск
    edge = alpha < 250.0
    a[..., 0] = np.where(edge, np.minimum(r, g + 26), r)
    a[..., 2] = np.where(edge, np.minimum(b, g + 34), b)
    out = np.dstack([a, alpha]).astype(np.uint8)
    return Image.fromarray(out, "RGBA")

manifest = {}
cell = 160
contact = Image.new("RGBA", (cell * len(TYPES), cell), (26, 30, 40, 255))
for i, t in enumerate(TYPES):
    src_path = f"{SRC}/{t}.png"
    if not os.path.exists(src_path) and os.path.exists(f"{DST}/{t}.png"):
        print(f"ВНИМАНИЕ: нет исходника {t}.png — переиспользована резка {DST}/{t}.png (160x160)")
        c = Image.open(f"{DST}/{t}.png").convert("RGBA")
        if c.size != (cell, cell):
            c = c.resize((cell, cell), Image.LANCZOS)
        contact.paste(c, (i * cell, 0), c)
        buf = io.BytesIO(); c.save(buf, "PNG", optimize=True)
        manifest[t] = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
        continue
    im = Image.open(src_path)
    cut = key_mag(im)
    bbox = cut.getbbox()
    cut = cut.crop(bbox)
    w, h = cut.size
    sc = min((cell - 6) / w, (cell - 3) / h)
    cut = cut.resize((max(1, int(w * sc)), max(1, int(h * sc))), Image.LANCZOS)
    c = Image.new("RGBA", (cell, cell), (0, 0, 0, 0))
    c.paste(cut, ((cell - cut.width) // 2, cell - cut.height - 1), cut)
    c.save(f"{DST}/{t}.png")
    contact.paste(c, (i * cell, 0), c)
    buf = io.BytesIO(); c.save(buf, "PNG", optimize=True)
    uri = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    manifest[t] = uri
    print(f"{t}: src {im.size[0]}x{im.size[1]} -> fit {cut.width}x{cut.height}, uri {len(uri)//1024} КБ")

contact.save("/home/user/qa/people_contact.png")
js = "// Рисованные жители (гуашь, сгенерированы, вырезаны из магентового фона). Сборка: python3 qa/paint_people.py\nwindow.__PAINTED_PEOPLE = " + json.dumps(manifest, ensure_ascii=False) + ";\n"
io.open("/home/user/v6build/people_manifest.js", "w", encoding="utf-8").write(js)
print("манифест: v6build/people_manifest.js | контактный лист: qa/people_contact.png")
