import asyncio
from playwright.async_api import async_playwright
async def shot(b, url, path, zoom):
    pg = await b.new_page(viewport={"width":1100,"height":700})
    await pg.goto(url); await pg.wait_for_timeout(600)
    await pg.click("#ssBtnNew"); await pg.wait_for_timeout(120)
    await pg.evaluate("() => { Start.cfg().seedText='777'; Start.show('setup'); }")
    await pg.click("#ssBtnStart"); await pg.wait_for_timeout(1800)
    await pg.evaluate(f"() => {{ sim.tickCount = Math.round(DAY_TICKS*0.18); sim.camera.x=1250; sim.camera.y=1250; sim.camera.zoom={zoom}; sim.paused=true; }}")
    await pg.wait_for_timeout(900)
    await pg.screenshot(path=path)
    await pg.close()
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        for tag, url in [("old","file:///home/user/evolution_sim_fixed.html"), ("new","file:///home/user/evolution_sim_optimized.html#quality=3")]:
            await shot(b, url, f"/home/user/qa/tb_{tag}_far.png", 0.45)
            await shot(b, url, f"/home/user/qa/tb_{tag}_near.png", 1.5)
        await b.close()
asyncio.run(main())
