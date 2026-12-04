#!/usr/bin/env python3
"""Показ пяти эпох (v6): один и тот же мир, пять стартовых эпох.

Запуск: python3 qa/epoch_shots.py   (playwright + chromium, SwiftShader)

Как сделано — БЕЗ подмены переменных вручную:
  Каждая эпоха запускается штатным пресетом стартового экрана
  («🏕️ Первые люди» … «⚡ Цифровая эра»), это ровно тот путь, которым идёт
  игра. seedText = 777 у всех пяти → генератор мира один и тот же, поэтому
  остров/река/лес совпадают, а различается только то, что задаёт эпоха:
  год (1/15/35/60/90), политика, экономика, партия, вооружение.

Снимаются два кадра на эпоху:
  <ep>_wide.png  — обзор мира с HUD (виден «Год N • Сезон • Эпоха»);
  <ep>_town.png  — наезд на посёлок (видно стадию/застройку).

Время суток — полдень (tick 810), чтобы кадры были сравнимы между собой.
"""
import asyncio
from pathlib import Path
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / 'evolution_sim_v6.html').resolve().as_uri()
OUT = ROOT / 'qa'
DAY_TICKS = 4500
NOON = 810                      # dayFrac 0.50 → sun +1.00

# пресеты стартового экрана по эпохам (порядок PRESETS в evolution_sim_v5.html)
EPOCHS = [
    (0, '0_камень',    '🏕️ Первые люди'),
    (1, '1_бронза',    '🌾 Земледельцы бронзы'),
    (2, '2_античность', '🏛️ Расцвет Античности'),
    (3, '3_индустрия', '⚙️ Индустриальный рывок'),
    (4, '4_цифра',     '⚡ Цифровая эра'),
]

# HUD оставляем: в кадре нужна строка эпохи. Прячем только правую панель
# и нижнюю плашку, чтобы не закрывать мир.
HIDE_PARTIAL = ['#rightDrawer', '#leftDrawer', '#miniWrap', '#toast', 'footer.hud-chrome']

INFO = """() => ({
    year: sim.year, epoch: getCurrentEpoch().name, tech: getCurrentEpoch().tech,
    politics: sim.politics, economy: sim.economy, party: sim.party,
    weapon: getCurrentWeaponSpec().tag + ' ур.' + getCurrentWeaponSpec().level,
    stage: getCurrentSettlementStage().name, stageLevel: sim.settlement.stageLevel,
    pop: sim.people.length, food: Math.round(sim.resources.food),
    goods: Math.round(sim.resources.goods), animals: (gfx.wild || []).filter(w => !w.gone).length,
    roads: (gfx.roads || []).length
})"""


async def settle(page):
    await page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']
        )
        page = await browser.new_page(viewport={'width': 1440, 'height': 900})
        errs = []
        page.on('pageerror', lambda e: errs.append(str(e)[:200]))
        await page.goto(HTML, wait_until='load')
        await page.wait_for_function('() => window.__V6 && window.__V6.ready', timeout=30000)

        rows = []
        for ep_idx, slug, preset_name in EPOCHS:
            # каждая эпоха — чистый старт страницы: иначе 3D-канва перехватывает клики
            await page.goto(HTML, wait_until='load')
            await page.wait_for_function('() => window.__V6 && window.__V6.ready', timeout=30000)
            await page.click('#ssBtnNew')
            await page.wait_for_timeout(400)
            # стартовый экран → пресет эпохи → сид 777 → старт
            clicked = await page.evaluate(f"""() => {{
                const btns = [...document.querySelectorAll('#ssBody [data-preset]')];
                const b = btns.find(x => x.textContent.includes({preset_name!r}));
                if (!b) return false;
                b.click(); return true;
            }}""")
            assert clicked, f'пресет «{preset_name}» не найден'
            await page.wait_for_timeout(200)
            await page.evaluate("() => { Start.cfg().seedText = '777'; Start.show('setup'); }")
            await page.wait_for_timeout(150)
            await page.click('#ssBtnStart')
            await page.wait_for_timeout(2400)

            # фиксируем полдень и ставим кадр
            await page.evaluate(f"""() => {{
                sim.paused = true;
                sim.tickCount = {NOON};
                for (const s of {HIDE_PARTIAL}) {{ const e = document.querySelector(s); if (e) e.style.display = 'none'; }}
            }}""")
            await settle(page)
            info = await page.evaluate(INFO)
            rows.append((slug, info))
            print(f"[{slug}] год {info['year']} · {info['epoch']} (tech {info['tech']}) · "
                  f"{info['politics']} / {info['economy']} · {info['stage']} · {info['pop']} жит. · "
                  f"{info['weapon']} · зверей {info['animals']}")

            # обзор: камера как в игре, но чуть шире
            await page.evaluate("""() => {
                sim.camera.x = 1250; sim.camera.y = 1245; sim.camera.zoom = 0.62;
                __V6.cam.pitch = 0.46; __V6.cam.az = 2.35;
            }""")
            await page.wait_for_timeout(700)
            await page.screenshot(path=str(OUT / f'v6_ep_{slug}_wide.png'))

            # наезд на посёлок (выше питч — иначе кадр заливает вода)
            await page.evaluate("""() => {
                sim.camera.x = 1240; sim.camera.y = 1270; sim.camera.zoom = 1.45;
                __V6.cam.pitch = 0.72; __V6.cam.az = 2.35;
            }""")
            await page.wait_for_timeout(700)
            await page.screenshot(path=str(OUT / f'v6_ep_{slug}_town.png'))

        print("\npageerror:", len(errs))
        for e in errs[:5]:
            print("   ERR:", e)

        # сводка в текст, чтобы числа попали в отчёт
        lines = ["эпоха | год | политика | экономика | вооружение | стадия | жителей | еда | товары | зверей | дорог"]
        for slug, i in rows:
            lines.append(f"{i['epoch']} | {i['year']} | {i['politics']} | {i['economy']} | {i['weapon']} | "
                         f"{i['stage']} | {i['pop']} | {i['food']} | {i['goods']} | {i['animals']} | {i['roads']}")
        txt = "\n".join(lines)
        (OUT / 'v6_epoch_summary.txt').write_text(txt, encoding='utf-8')
        print("\n" + txt)
        await browser.close()

asyncio.run(main())
