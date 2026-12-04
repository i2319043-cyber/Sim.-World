import asyncio, base64
from playwright.async_api import async_playwright

SEED = """(() => { let a = 123456789 >>> 0;
  Math.random = function () { a = (a + 0x6D2B79F5) >>> 0; let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
})()"""

JS = r"""
([z, cx, cy]) => {
  sim.paused = true;
  sim.tickCount = Math.round(DAY_TICKS * 0.18);
  sim.camera.follow = null; sim.camera.x = cx; sim.camera.y = cy; sim.camera.zoom = z;
  gfx.time = 0; gfx.day = 0.42;
  for (let i = 0; i < 3; i++) { gfx.lastT = performance.now() - 16; renderWorld(); }
  ctx.getImageData(0, 0, 1, 1);
  return document.getElementById('worldCanvas').toDataURL('image/png');
}
"""

URLS = {"fixed": "file:///home/user/evolution_sim_fixed.html",
        "opt":   "file:///home/user/evolution_sim_optimized.html#quality=3",
        "q2":    "file:///home/user/evolution_sim_optimized.html#quality=2"}
CASES = [(0.3, 1250, 1250), (0.48, 1250, 1250), (0.75, 1250, 1250), (1.5, 1250, 1250),
         (0.48, 120, 120), (0.48, 2300, 2300), (0.48, 1250, 2400)]

async def shot(b, url, args):
    pg = await b.new_page(viewport={"width": 1100, "height": 700})
    await pg.add_init_script(SEED)
    await pg.goto(url); await pg.wait_for_timeout(400)
    await pg.click("#ssBtnNew"); await pg.wait_for_timeout(600)
    await pg.evaluate("() => { Start.cfg().seedText='777'; Start.show('setup'); }")
    await pg.wait_for_timeout(80)
    await pg.click("#ssBtnStart"); await pg.wait_for_timeout(1500)
    img = await pg.evaluate(JS, args)
    await pg.close()
    return base64.b64decode(img.split(",", 1)[1])

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        for i, c in enumerate(CASES):
            for name, url in URLS.items():
                data = await shot(b, url, list(c))
                open(f"/home/user/qa/v_{name}_{i}.png", "wb").write(data)
            print("снято:", c)
        await b.close()

asyncio.run(main())
