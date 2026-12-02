import asyncio
from playwright.async_api import async_playwright

SETUP = "() => { Start.cfg().seedText = '777'; Start.show('setup'); }"

JS = r"""
() => {
  const r = {};
  sim.camera.follow = null; sim.camera.zoom = 0.48; sim.camera.x = 1250; sim.camera.y = 1250;
  sim.paused = true; gfx.time = 0;
  gfx.treeBatch.builds = 0; gfx.treeBatch.draws = 0;
  for (let i = 0; i < 60; i++) { gfx.lastT = performance.now() - 16; renderWorld(); }
  r.frame60 = { tiles: gfx.treeBatch.tiles.size, builds: gfx.treeBatch.builds, drawsPerFrame: gfx.treeBatch.draws / 60 };
  // смена сезона -> должны перепечься видимые тайлы
  const si0 = sim.seasonIndex;
  gfx.treeBatch.builds = 0; runTicks(SEASON_TICKS); gfx.lastT = performance.now() - 16; renderWorld();
  r.seasonJump = { from: si0, to: sim.seasonIndex, builds: gfx.treeBatch.builds };
  r.seasonRebuild = gfx.treeBatch.builds;
  for (let i = 0; i < 20; i++) { gfx.lastT = performance.now() - 16; renderWorld(); }
  r.afterSeason = { tiles: gfx.treeBatch.tiles.size, builds: gfx.treeBatch.builds };
  // смена суток (день/ночь) не должна пересобирать тайлы
  gfx.treeBatch.builds = 0; gfx.time += 40; gfx.lastT = performance.now() - 16; renderWorld();
  r.timeShift = gfx.treeBatch.builds;
  // приближение -> попиксельный путь
  gfx.treeBatch.draws = 0; sim.camera.zoom = 1.6; gfx.lastT = performance.now() - 16; renderWorld();
  r.nearDraws = gfx.treeBatch.draws;
  sim.camera.zoom = 0.48; gfx.lastT = performance.now() - 16; renderWorld();
  r.backDraws = gfx.treeBatch.draws;
  // тайлы не растут бесконечно при панорамировании
  for (let k = 0; k < 40; k++) {
    sim.camera.x = 300 + (k * 137) % 1900; sim.camera.y = 300 + (k * 211) % 1900;
    for (let i = 0; i < 3; i++) { gfx.lastT = performance.now() - 16; renderWorld(); }
  }
  r.roam = { tiles: gfx.treeBatch.tiles.size, pxPerTile: treeTilePx(), approxMB: +(gfx.treeBatch.tiles.size * treeTilePx() * treeTilePx() * 4 / 1e6).toFixed(1) };
  return r;
}
"""

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await b.new_page(viewport={"width": 1440, "height": 900})
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
        await pg.goto("file:///home/user/evolution_sim_optimized.html#quality=2")
        await pg.wait_for_timeout(500)
        await pg.click("#ssBtnNew"); await pg.wait_for_timeout(600)
        await pg.evaluate(SETUP); await pg.wait_for_timeout(80)
        await pg.click("#ssBtnStart"); await pg.wait_for_timeout(1500)
        r = await pg.evaluate(JS)
        for k, v in r.items():
            print(f"{k:14} {v}")
        print("ошибки:", errs)
        await b.close()

asyncio.run(main())
