import asyncio, statistics
from playwright.async_api import async_playwright

SRC = "/home/user/evolution_sim_optimized.html"
NB  = "/tmp/nobatch.html"

def make_nobatch():
    s = open(SRC, encoding="utf-8").read()
    old = "const treeBatchOn = z <= 0.95 && gfx.q >= 1;"
    assert s.count(old) == 1
    open(NB, "w", encoding="utf-8").write(s.replace(old, "const treeBatchOn = false;"))

JS = r"""
(z) => {
  const med = (a) => { a = a.slice().sort((x, y) => x - y); return +a[a.length >> 1].toFixed(2); };
  const frame = () => { const t = performance.now(); gfx.lastT = t - 16; renderWorld(); ctx.getImageData(0, 0, 1, 1); return performance.now() - t; };
  sim.paused = true; sim.camera.follow = null;
  sim.camera.zoom = z; sim.camera.x = 1250; sim.camera.y = 1250; gfx.time = 0;
  for (let i = 0; i < 8; i++) frame();
  const ms = []; for (let i = 0; i < 30; i++) ms.push(frame());
  return { z, median: med(ms), min: +Math.min(...ms).toFixed(1), draws: gfx.treeBatch.draws, tiles: gfx.treeBatch.tiles.size, builds: gfx.treeBatch.builds };
}
"""

async def run(b, url, zooms):
    pg = await b.new_page(viewport={"width": 1440, "height": 900})
    await pg.goto(url); await pg.wait_for_timeout(500)
    await pg.click("#ssBtnNew"); await pg.wait_for_timeout(600)
    await pg.evaluate("() => { Start.cfg().seedText='777'; Start.show('setup'); }")
    await pg.wait_for_timeout(100)
    await pg.click("#ssBtnStart"); await pg.wait_for_timeout(1500)
    out = {}
    for z in zooms:
        out[z] = await pg.evaluate(JS, z)
    await pg.close()
    return out

async def main():
    make_nobatch()
    zooms = [0.3, 0.48, 0.7, 0.9, 1.2]
    async with async_playwright() as p:
        b = await p.chromium.launch()
        a = await run(b, "file://" + SRC, zooms)
        n = await run(b, "file://" + NB, zooms)
        await b.close()
    print(f"{'z':>5} {'с батчем':>10} {'без батча':>10} {'выигрыш':>8}  тайлов/вызовов")
    for z in zooms:
        print(f"{z:>5} {a[z]['median']:>10} {n[z]['median']:>10} {n[z]['median']/a[z]['median']:>7.2f}x  {a[z]['tiles']}/{a[z]['draws']}")

asyncio.run(main())
