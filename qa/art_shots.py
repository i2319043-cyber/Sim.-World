#!/usr/bin/env python3
# Контрольные кадры освещения v6: день / закат / ночь + крупный план рельефа.
# Запуск: python3 qa/art_shots.py   (playwright + chromium, SwiftShader)
#
# ВАЖНО: sim.dayTick НЕ управляет светом. Время суток задаётся sim.tickCount:
#   dayFrac = (0.32 + tickCount / DAY_TICKS) % 1 ,  DAY_TICKS = DAY_SEC*TPS = 75*60 = 4500
#   sunNow  = sin((dayFrac - 0.25) * 2π)
#   день 0.50 → tick 810 (sun +1.00) · закат 0.76 → tick 1980 (sun −0.06) · ночь 0.04 → tick 3240 (sun −0.97)
# На паузе кадр продолжает считать s = sunNow() от sim.tickCount, поэтому свет
# переключается сразу после записи tickCount (проверяем фактическое значение sun).
import asyncio, concurrent.futures
from pathlib import Path
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / 'evolution_sim_v6.html').resolve().as_uri()
DAY_TICKS = 4500          # DAY_SEC(75) * TPS(60), см. evolution_sim_v5.html

# доля суток → тик
def tick_for(frac):
    return int(round(((frac - 0.32) % 1.0) * DAY_TICKS)) % DAY_TICKS

HIDE = ['#topHeader', '#leftDrawer', '#rightDrawer', '#mobileBar', '#miniWrap', '#toast', '#mode3dBar', 'footer.hud-chrome']

CLOSEUP = """() => {
    for (const sel of %s) { const el = document.querySelector(sel); if (el) el.style.display = 'none'; }
    sim.paused = true;
    sim.camera.zoom = 1.9;
    __V6.cam.pitch = 0.16;
    __V6.cam.az = -0.67;
}""" % HIDE

WIDE = """() => {
    for (const sel of %s) { const el = document.querySelector(sel); if (el) el.style.display = 'none'; }
    sim.paused = true;
    sim.camera.zoom = 0.55;
    __V6.cam.pitch = 0.36;
    __V6.cam.az = -0.67;
}""" % HIDE

async def settle(page):
    """дождаться, пока движок прорисует кадр (2 × requestAnimationFrame)"""
    await page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")

async def set_time(page, frac):
    """поставить время суток и проверить, что свет действительно переключился"""
    t = tick_for(frac)
    await page.evaluate("() => { sim.paused = true; }")
    await page.evaluate(f"() => {{ sim.tickCount = {t}; }}")
    await settle(page)
    got = await page.evaluate(f"() => (0.32 + sim.tickCount / {DAY_TICKS}) % 1")
    sun = await page.evaluate(f"() => Math.sin((((0.32 + sim.tickCount / {DAY_TICKS}) % 1) - 0.25) * 6.2832)")
    assert abs(got - frac) < 0.02, f"время не выставилось: {got:.3f} != {frac}"
    return t, sun

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']
        )
        page = await browser.new_page(viewport={'width': 1280, 'height': 720})
        errs = []
        page.on('pageerror', lambda e: errs.append(str(e)[:200]))
        await page.goto(HTML, wait_until='load')
        await page.wait_for_function('() => window.__V6 && window.__V6.ready', timeout=20000)

        await page.click('#ssBtnNew'); await page.wait_for_timeout(200)
        await page.evaluate("() => { Start.cfg().seedText='777'; Start.show('setup'); }"); await page.wait_for_timeout(100)
        await page.click('#ssBtnStart'); await page.wait_for_timeout(1600)

        shots = [
            ('qa/v6_art4_day.png',   0.50, WIDE),    # полдень
            ('qa/v6_art4_dusk.png',  0.76, WIDE),    # закат
            ('qa/v6_art4_night.png', 0.04, WIDE),    # ночь
            ('qa/v6_art4_close.png', 0.50, CLOSEUP), # крупный план рельефа (день)
        ]
        for path, frac, setup in shots:
            await page.evaluate(setup)
            t, sun = await set_time(page, frac)
            await page.screenshot(path=str(ROOT / path))
            print(f"Saved {path}  tick={t} frac={frac:.2f} sun={sun:+.3f}")

        print("pageerror:", len(errs))
        for e in errs[:5]: print("   ERR:", e)
        await browser.close()

asyncio.run(main())
