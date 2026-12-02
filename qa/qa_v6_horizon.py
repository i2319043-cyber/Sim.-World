#!/usr/bin/env python3
"""QA: горизонт и «плита» мира (v6).

Запуск: python3 qa/qa_v6_horizon.py [путь/к/сборке.html]
        (без аргумента — evolution_sim_v6.html из корня репозитория;
         аргумент нужен для отрицательного контроля на откаченной сборке)

Стережёт дефекты, найденные на этапе 32 и исправленные в движке:
  1) небесная сфера должна следовать за камерой и быть достаточно большой,
     иначе виден её купол и резкая граница (бледная «долина» в кадре);
  2) вода и морское дно должны уходить далеко за карту, иначе край плоскости
     попадает в кадр при широком зуме;
  3) рельеф у кромки карты должен уходить под воду, а не обрываться стеной
     («плита» с квадратной рамкой);
  4) туман должен подстраиваться под дистанцию камеры, иначе на минимальном
     зуме камера (~2900 от цели) оказывается за fog.far и остров исчезает.

Что именно меряется (см. §32 в REPORT_v6_3d.md):
  * ГЛАВНАЯ метрика — доля «почти белых» пикселей (luma > 228) в САМОЙ ВЕРХНЕЙ
    полосе кадра (верхние 20 %). Там может быть только небо и дальний туман;
    бледная «плита» = купол неба / внутренняя сторона сферы — это самый
    характерный и самый контрастный признак дефекта.
    Полдень фиксируется (sim.tickCount = 810 → dayFrac = 0.50), иначе кадр
    зависит от того, в какой момент стартовала симуляция (ночь = 0 % светлых).
  * Контрольный порог 0.15 (15 %) выбран по фактическим замерам:
    исправленная сборка — 1.4 % / 0.08 %, откаченная (сфера 3800 без follow,
    far 8000, вода 5200) — 53.2 % / 30.9 %. Разрыв в 20+ раз.

ВАЖНО про пороги: первый вариант теста использовал полосу 0–42 % и порог
`pale < 0.55`; откаченная сборка давала 37.8 % — то есть проходила проверку.
Тест не ловил регресс, пока не была сужена полоса и ужесточён порог.
Отрицательный контроль: `python3 qa/qa_v6_horizon.py /tmp/neg.html` обязан
давать провал хотя бы по одной проверке на минимальном зуме.
"""
import asyncio, sys
from io import BytesIO
from pathlib import Path
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent.parent
# Путь к сборке можно переопределить: так гоняется отрицательный контроль
# на откаченной сборке (python3 qa/qa_v6_horizon.py /tmp/neg.html).
TARGET = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else (ROOT / 'evolution_sim_v6.html').resolve()
HTML = TARGET.as_uri()
HIDE = ['#topHeader', '#leftDrawer', '#rightDrawer', '#mobileBar', '#miniWrap',
        '#toast', '#mode3dBar', 'footer.hud-chrome']

NOON_TICK = 810          # dayFrac = 0.32 + 810/4500 = 0.50 → sunNow() = 1, полдень
TOP_PALE_MAX = 0.15      # исправлено 1.4 % / 0.08 % · откачено 53.2 % / 30.9 %

ok = fail = 0
def check(cond, label, extra=""):
    global ok, fail
    if cond: ok += 1; print(f"  ✓ {label}")
    else: fail += 1; print(f"  ✗ {label} {extra}")


async def boot(pg):
    await pg.goto(HTML)
    await pg.wait_for_timeout(1200)
    await pg.click('#ssBtnNew'); await pg.wait_for_timeout(250)
    await pg.evaluate("() => { Start.cfg().seedText='777'; Start.show('setup'); }")
    await pg.wait_for_timeout(80)
    await pg.click('#ssBtnStart'); await pg.wait_for_timeout(1800)
    await pg.evaluate("""() => {
        for (const s of %s) { const e = document.querySelector(s); if (e) e.style.display = 'none'; }
        sim.paused = true;
    }""" % HIDE)


async def shot(pg, zoom, pitch, az, cx=2500, cy=2500):
    await pg.evaluate(f"""() => {{
        sim.tickCount = {NOON_TICK};        // фиксируем полдень: кадр не зависит от момента старта
        sim.camera.x = {cx}; sim.camera.y = {cy}; sim.camera.zoom = {zoom};
        __V6.cam.pitch = {pitch}; __V6.cam.az = {az};
    }}""")
    await pg.wait_for_timeout(650)
    return await pg.screenshot()


def _luma_grid(png, from_frac, to_frac):
    from PIL import Image
    im = Image.open(BytesIO(png)).convert('RGB')
    w, h = im.size
    crop = im.crop((0, int(h * from_frac), w, int(h * to_frac)))
    px = list(crop.get_flattened_data() if hasattr(crop, 'get_flattened_data') else crop.getdata())
    luma = [0.2126 * r + 0.7152 * g + 0.0722 * b for r, g, b in px]
    return luma, crop.size


def top_pale(png):
    """доля почти белых пикселей в самой верхней полосе (там только небо)."""
    luma, _ = _luma_grid(png, 0.0, 0.20)
    return sum(1 for v in luma if v > 228) / len(luma)


def analyse(png, from_frac=0.00, to_frac=0.42):
    """верхняя полоса кадра: только небо и дальняя вода.
    Возвращает (доля очень светлых пикселей, максимальная резкость границы по x)."""
    luma, (cw, ch) = _luma_grid(png, from_frac, to_frac)
    pale = sum(1 for v in luma if v > 228) / len(luma)          # почти белые «плиты»
    # резкость: средний модуль разницы между соседями по строке
    edges = 0.0
    for y in range(0, ch, 4):
        row = luma[y * cw:(y + 1) * cw]
        edges += sum(abs(row[x + 1] - row[x]) for x in range(0, cw - 1, 2)) / (cw // 2)
    edges /= max(1, len(range(0, ch, 4)))
    return pale, edges


async def main():
    print(f"сборка: {TARGET}")
    async with async_playwright() as p:
        b = await p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        pg = await b.new_page(viewport={"width": 1280, "height": 720})
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
        await boot(pg)

        print("кадр на минимальном зуме (0.22 — камера ~2900 от цели):")
        png = await shot(pg, 0.22, 0.30, 0.67)
        pale, edges = analyse(png)
        tp = top_pale(png)
        print(f"     верхняя полоса 0–20 %: светлых {tp*100:.1f}%  (порог {TOP_PALE_MAX*100:.0f}%)")
        print(f"     полоса 0–42 %: светлых {pale*100:.1f}%, резкость границ {edges:.2f}")
        check(tp < TOP_PALE_MAX, f"нет бледной «плиты» в верхней полосе ({tp*100:.1f}% светлых)", "")
        check(edges < 6.0, f"нет резкой границы/купола в небе (резкость {edges:.2f})", "")
        # остров должен быть виден: ищем зелёные пиксели
        from PIL import Image
        im = Image.open(BytesIO(png)).convert('RGB')
        w, h = im.size
        mid = im.crop((0, int(h * 0.25), w, int(h * 0.55)))
        px = list(mid.get_flattened_data() if hasattr(mid, 'get_flattened_data') else mid.getdata())
        green = sum(1 for r, g, bl in px if g > r + 10 and g > bl + 10) / len(px)
        check(green > 0.02, f"остров виден в тумане на минимальном зуме (зелени {green*100:.1f}%)", "")

        print("кадры на игровых ракурсах:")
        for name, zoom, pitch in (("средний", 0.45, 0.30), ("обычный", 0.85, 0.55), ("низкий", 0.55, 0.22)):
            png = await shot(pg, zoom, pitch, 2.35)
            pale, edges = analyse(png)
            tp = top_pale(png)
            check(tp < TOP_PALE_MAX and edges < 6.0,
                  f"{name} зум {zoom}: небо чистое (верх {tp*100:.1f}% светлых, резкость {edges:.2f})")

        print("вода уходит за карту:")
        # на широком зуме не должно быть видно край плоскости воды (резкая линия)
        png = await shot(pg, 0.22, 0.16, 1.57)   # почти горизонтальный взгляд
        pale, edges = analyse(png, 0.30, 0.60)
        check(edges < 8.0, f"нет края плоскости воды (резкость горизонта {edges:.2f})")

        print(f"страничные ошибки: {len(errs)}")
        check(not errs, "нет pageerror", str(errs[:2]))
        await b.close()

    print(f"\nИТОГ: {ok} ок, {fail} провалено")
    sys.exit(1 if fail else 0)

asyncio.run(main())
