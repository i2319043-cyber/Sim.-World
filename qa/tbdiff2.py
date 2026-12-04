import asyncio, re
from playwright.async_api import async_playwright

SRC = "/home/user/evolution_sim_optimized.html"
NB  = "/tmp/nobatch.html"

def make_nobatch():
    s = open(SRC, encoding="utf-8").read()
    old = "const treeBatchOn = z <= 0.95 && gfx.q >= 1;"
    assert s.count(old) == 1, s.count(old)
    s = s.replace(old, "const treeBatchOn = false;")
    open(NB, "w", encoding="utf-8").write(s)

async def shot(b, url, path, zoom):
    pg = await b.new_page(viewport={"width": 1100, "height": 700})
    await pg.goto(url); await pg.wait_for_timeout(500)
    await pg.click("#ssBtnNew"); await pg.wait_for_timeout(80)
    await pg.evaluate("() => { Start.cfg().seedText='777'; Start.show('setup'); }")
    await pg.click("#ssBtnStart")
    # сразу пауза -> состояние симуляции почти детерминировано
    await pg.evaluate("() => { sim.paused = true; }")
    await pg.evaluate(f"() => {{ sim.tickCount = Math.round(DAY_TICKS*0.18); sim.camera.x=1250; sim.camera.y=1250; sim.camera.zoom={zoom}; }}")
    await pg.wait_for_timeout(700)
    await pg.screenshot(path=path)
    await pg.close()

async def main():
    make_nobatch()
    async with async_playwright() as p:
        b = await p.chromium.launch()
        for tag, url in [("A", "file://" + SRC), ("A2", "file://" + SRC), ("B", "file://" + NB)]:
            await shot(b, url, f"/home/user/qa/d2_{tag}_far.png", 0.45)
            await shot(b, url, f"/home/user/qa/d2_{tag}_near.png", 1.5)
        await b.close()

asyncio.run(main())
