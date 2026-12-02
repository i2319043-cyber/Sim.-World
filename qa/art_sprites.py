#!/usr/bin/env python3
"""Сборка игровых спрайтов зданий из листов, которые прислал пользователь.

Что делает:
 1) режет листы 5x3 (шаг строк 256, высота ячейки 200 — подписи снизу не попадают),
 2) матирует фон (GrabCut) — фон на листах разный, поэтому вычитание не работает,
 3) чистит кайму (цвет фона «подсасывается» в прозрачные пиксели, иначе по краю
    остаётся голубая/зелёная бахрома),
 4) масштабирует так, чтобы основание постройки было нужной ширины,
 5) ставит основание ровно в опорную точку (64,116) — ту же, что у процедурных спрайтов,
 6) квантует палитру и пишет PNG + json.
"""
import json, os, glob
import numpy as np, cv2
from PIL import Image

CELL_W, CELL_H = 281, 200          # ячейка: 281x256, но берём 200 px — подписи начинаются ниже
OUT = "art_src/sprites"
os.makedirs(OUT, exist_ok=True)

# имя -> (лист, строка, колонка, целевая ширина основания в пикселях канваса 160)
# Ширины подобраны под то, как игра рисует: дома ~74 px, постройки ~112 px (см. drawImage).
ART = {
    # --- жильё (k=2), по уровням ---
    "dwell_stone":   (0, 0, 0, 104),
    "house_timber":  (0, 0, 1, 108),
    "cottage_cozy":  (0, 0, 2, 108),
    "rowhouse":      (0, 0, 3, 112),
    "dormitory":     (0, 0, 4, 118),
    "masonry_hut":   (0, 1, 2, 100),
    "dugout_mound":  (1, 1, 1, 104),
    # --- постройки поселения (k=1) ---
    "forge":         (0, 1, 0, 118),
    "sawmill":       (0, 1, 1, 124),
    "textile":       (0, 1, 3, 116),
    "factory":       (0, 1, 4, 132),
    "canteen":       (0, 2, 0, 118),
    "warehouse":     (0, 2, 1, 132),
    "store":         (0, 2, 2, 118),
    "stall":         (0, 2, 3, 112),
    "barn":          (0, 2, 4, 122),
    "watertower":    (1, 0, 1, 100),
    "well":          (1, 0, 2, 88),
    "bathhouse":     (1, 0, 3, 128),
    "gatehouse":     (1, 0, 4, 132),
    "pumpstation":   (1, 0, 0, 122),
    "windmill":      (2, 0, 0, 136),
    "monastery":     (2, 0, 1, 132),
    "grove_well":    (2, 0, 2, 122),
    "smithy_old":    (2, 1, 1, 122),
    "tower_mage":    (2, 1, 2, 104),
    "shrine_time":   (2, 1, 4, 112),
    "lighthouse":    (3, 2, 1, 108),
    "temple_ruin":   (3, 2, 3, 128),
    "outpost":       (3, 0, 0, 112),
    "tradepost":     (3, 0, 3, 128),
    "highmonastery": (3, 0, 4, 136),
    # --- декоративные достопримечательности мира ---
    "land_stones":   (3, 1, 0, 126),
    "land_fossil":   (3, 1, 1, 126),
    "land_shroom":   (3, 1, 2, 126),
    "land_spring":   (3, 1, 3, 126),
    "land_cave":     (3, 1, 4, 126),
    "land_lotus":    (3, 2, 2, 122),
    "land_island":   (3, 2, 4, 118),
    "land_geyser":   (2, 2, 0, 122),
    "land_petrified":(2, 2, 3, 126),
    "land_pool":     (2, 2, 4, 126),
    "land_sky":      (2, 0, 3, 118),
}

files = sorted(glob.glob("uploads/*.jpg"))

def cell(sheet, r, c):
    a = np.asarray(Image.open(files[sheet]).convert("RGB"))
    H, W, _ = a.shape
    y = round(r * H / 3); x = round(c * W / 5)
    return a[y:y + CELL_H, x:x + CELL_W].copy()

def matte(img):
    h, w, _ = img.shape
    mask = np.zeros((h, w), np.uint8)
    bgd, fgd = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
    cv2.grabCut(img, mask, (int(w*0.10), int(h*0.08), int(w*0.82), int(w*0.82)), bgd, fgd, 6, cv2.GC_INIT_WITH_RECT)
    fg = np.where((mask == 2) | (mask == 0), 0, 1).astype(np.uint8)
    fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(fg, 8)
    if n > 1:
        fg = (lab == 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))).astype(np.uint8)
    # срезаем 1 px по краю: там всегда остаётся кайма фона
    fg_e = cv2.erode(fg, np.ones((3, 3), np.uint8), iterations=1)
    if fg_e.sum() > fg.sum() * 0.6:
        fg = fg_e
    return fg

def bleed(img, fg):
    """Заливает прозрачную часть цветами ближайших пикселей объекта — убирает бахрому."""
    rgb = img.astype(np.float32)
    known = fg.astype(bool)
    out = rgb.copy()
    for _ in range(14):
        blur_c = cv2.blur(out, (5, 5))
        blur_a = cv2.blur(known.astype(np.float32), (5, 5))[..., None]
        pour = blur_a > 0.02
        add = (~known) & pour[..., 0]
        out[add] = (blur_c / np.maximum(blur_a, 1e-4))[add]
        known = known | add
        if known.all():
            break
    return out

def build(name, sheet, r, c, target_w, size=160):
    img = cell(sheet, r, c)
    fg = matte(img)
    rgb = bleed(img, fg)
    ys, xs = np.nonzero(fg)
    y0, y1, x0, x1 = ys.min(), ys.max(), xs.min(), xs.max()
    # основание: нижние 12% силуэта
    band = max(3, int((y1 - y0) * 0.12))
    by = slice(y1 - band, y1 + 1)
    sub = fg[by, :]
    bx = np.nonzero(sub)[1]
    base_cx = (bx.min() + bx.max()) / 2.0
    base_w = max(8, bx.max() - bx.min())
    ax, ay = 0.5 * size, 116 / 128.0 * size
    # масштаб: по основанию, но весь силуэт обязан влезть в канвас (иначе обрезка)
    k = target_w / base_w
    k = min(k, (size - 6) / (x1 - x0 + 1))                    # ширина целиком
    k = min(k, (ay - 4) / (y1 - y0 + 1))                      # высота над основанием
    if base_cx > x0: k = min(k, ax / (base_cx - x0))          # левая часть от центра основания
    if base_cx < x1: k = min(k, (size - ax) / (x1 - base_cx))  # правая часть
    new_w = int(round((x1 - x0 + 1) * k)); new_h = int(round((y1 - y0 + 1) * k))
    crop_rgb = rgb[y0:y1 + 1, x0:x1 + 1]
    crop_a = (fg[y0:y1 + 1, x0:x1 + 1] * 255).astype(np.uint8)
    # предумножение перед уменьшением — иначе по краю тёмная кайма
    a3 = (crop_a.astype(np.float32) / 255.0)[..., None]
    pre = np.dstack([crop_rgb * a3, crop_a.astype(np.float32)])
    pre = cv2.resize(pre, (new_w, new_h), interpolation=cv2.INTER_AREA)
    aa = pre[..., 3:4] / 255.0
    col = np.where(aa > 0.002, pre[..., :3] / np.maximum(aa, 1e-3), 0)
    canvas = np.zeros((size, size, 4), np.float32)
    # опорная точка основания -> (64,116) при size=128, масштабируем при другом размере
    dx = int(round(ax - (base_cx - x0) * k))
    dy = int(round(ay - (y1 - y0 + 1) * k))
    x_lo, y_lo = max(0, dx), max(0, dy)
    x_hi, y_hi = min(size, dx + new_w), min(size, dy + new_h)
    canvas[y_lo:y_hi, x_lo:x_hi, :3] = col[(y_lo - dy):(y_hi - dy), (x_lo - dx):(x_hi - dx)]
    canvas[y_lo:y_hi, x_lo:x_hi, 3] = pre[(y_lo - dy):(y_hi - dy), (x_lo - dx):(x_hi - dx), 3]
    out = Image.fromarray(np.clip(canvas, 0, 255).astype(np.uint8), "RGBA")
    q = out.quantize(colors=128, method=Image.FASTOCTREE)
    path = f"{OUT}/{name}.png"
    q.save(path, optimize=True)
    # диагностика: касается ли силуэт краёв канваса (обрезка)
    a = np.asarray(out)[..., 3] > 20
    clip = []
    if a[0].any(): clip.append("верх")
    if a[-1].any(): clip.append("низ")
    if a[:, 0].any(): clip.append("лево")
    if a[:, -1].any(): clip.append("право")
    return path, os.path.getsize(path), clip

total = 0
meta = {}
for name, (sheet, r, c, tw) in ART.items():
    path, size_b, clip = build(name, sheet, r, c, tw)
    total += size_b
    meta[name] = os.path.basename(path)
    print(f"{name:15s} {size_b/1024:6.1f} КБ" + (f"  ОБРЕЗКА: {clip}" if clip else ""))
print(f"\nвсего {len(ART)} спрайтов, {total/1024:.0f} КБ; в base64 будет ~{total*1.37/1024:.0f} КБ")
json.dump(meta, open(f"{OUT}/meta.json", "w"), ensure_ascii=False, indent=1)
