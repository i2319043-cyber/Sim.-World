import asyncio
from playwright.async_api import async_playwright

JS = r"""
() => {
  const med = (a) => { a = a.slice().sort((x, y) => x - y); return +a[a.length >> 1].toFixed(2); };
  sim.paused = true; sim.camera.follow = null; sim.camera.zoom = 0.48; sim.camera.x = 1250; sim.camera.y = 1250; gfx.time = 0;
  const frame = () => { const t = performance.now(); gfx.lastT = t - 16; renderWorld(); ctx.getImageData(0, 0, 1, 1); return performance.now() - t; };
  const bench = (n = 14) => { for (let i = 0; i < 8; i++) frame(); const ms = []; for (let i = 0; i < n; i++) ms.push(frame()); return med(ms); };
  const orig = ctx.drawImage;
  const bank = (pred) => { ctx.drawImage = function (src) { if (pred(src)) return; return orig.apply(this, arguments); }; return bench(); };
  const res = { base: bench() };
  res['без слоя земли'] = bank(s => s === gfx.terrainLayer);
  res['без пены'] = bank(s => s === gfx.foam || s === gfx.foamH);
  res['без виньетки'] = bank(s => s === gfx.vig);
  res['без тайлов деревьев'] = bank(s => gfx.treeBatch.tiles && [...gfx.treeBatch.tiles.values()].includes(s));
  res['без крупных тайлов'] = bank(s => (s.width > 150 && s.width < 400));
  res['без спрайтов зданий'] = bank(s => s.width >= 100 && s.width <= 150);
  res['без мелких (<60)'] = bank(s => (s.width || 0) < 60);
  res['всё drawImage off'] = bank(() => true);
  res.after = bench();
  res.counts = { tiles: gfx.treeBatch.tiles.size, layer: gfx.terrainLayer && gfx.terrainLayer.width };
  return res;
}
"""

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await b.new_page(viewport={"width": 1440, "height": 900})
        await pg.goto("file:///home/user/evolution_sim_optimized.html#quality=3")
        await pg.wait_for_timeout(500)
        await pg.click("#ssBtnNew"); await pg.wait_for_timeout(600)
        await pg.evaluate("() => { Start.cfg().seedText='777'; Start.show('setup'); }")
        await pg.wait_for_timeout(80)
        await pg.click("#ssBtnStart"); await pg.wait_for_timeout(1500)
        r = await pg.evaluate(JS)
        base = r["base"]
        for k, v in r.items():
            if isinstance(v, dict): print(k, v); continue
            print(f"{k:24} {v:7.1f} мс  экономия {base - v:6.1f}")
        await b.close()

asyncio.run(main())
