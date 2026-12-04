import asyncio
from playwright.async_api import async_playwright

JS = r"""
() => {
  const med = (a) => { a = a.slice().sort((x, y) => x - y); return +a[a.length >> 1].toFixed(2); };
  sim.paused = true; sim.camera.follow = null; sim.camera.zoom = 0.48; gfx.time = 0;
  sim.camera.x = 1250; sim.camera.y = 1250;
  for (let i = 0; i < 4; i++) { gfx.lastT = performance.now() - 16; renderWorld(); }
  const z = 0.48, dpr = gfx.dpr;
  const setup = () => { ctx.setTransform(dpr * z, 0, 0, dpr * z, dpr * (viewW / 2 - 1250 * z), dpr * (viewH / 2 - 1250 * z));
                        ctx.imageSmoothingEnabled = true; ctx.imageSmoothingQuality = 'medium'; };
  const timeIt = (fn, n = 16) => { const ms = []; for (let i = 0; i < n; i++) { setup(); const t = performance.now(); fn(); ctx.getImageData(0, 0, 1, 1); ms.push(performance.now() - t); } return med(ms); };
  const res = {};
  res.sizes = { tex: gfx.tex.width, texH: gfx.texH && gfx.texH.width, foam: gfx.foam.width, foamH: gfx.foamH && gfx.foamH.width,
                snow: gfx.snow && gfx.snow.width, layer: gfx.terrainLayer.width, canvas: [canvas.width, canvas.height] };
  res['слой medium'] = timeIt(() => ctx.drawImage(gfx.terrainLayer, 0, 0, WORLD_SIZE, WORLD_SIZE));
  res['слой low'] = timeIt(() => { ctx.imageSmoothingQuality = 'low'; ctx.drawImage(gfx.terrainLayer, 0, 0, WORLD_SIZE, WORLD_SIZE); });
  res['текстура 1024 medium'] = timeIt(() => ctx.drawImage(gfx.texH, 0, 0, WORLD_SIZE, WORLD_SIZE));
  res['пена full'] = timeIt(() => { ctx.globalAlpha = 0.6; ctx.drawImage(gfx.foam, 0, 0, WORLD_SIZE, WORLD_SIZE); ctx.globalAlpha = 1; });
  res['пена 512(low)'] = timeIt(() => { ctx.imageSmoothingQuality = 'low'; ctx.globalAlpha = 0.6; ctx.drawImage(gfx.foamH, 0, 0, WORLD_SIZE, WORLD_SIZE); ctx.globalAlpha = 1; });
  res['пена только видимая часть'] = timeIt(() => { ctx.globalAlpha = 0.6; ctx.drawImage(gfx.foam, 615, 615, 1270, 1270, 615, 615, 1270, 1270); ctx.globalAlpha = 1; });
  // экранные проходы
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  res['пустой кадр (clear)'] = timeIt(() => ctx.clearRect(0, 0, viewW, viewH));
  res['заливка экрана'] = timeIt(() => { ctx.fillStyle = 'rgba(6,14,28,0.3)'; ctx.fillRect(0, 0, viewW, viewH); });
  res['lighter 50 кругов'] = timeIt(() => { ctx.globalCompositeOperation = 'lighter'; for (let i = 0; i < 50; i++) { ctx.drawImage(glowTex('fire'), 20 * i, 30, 60, 60); } ctx.globalCompositeOperation = 'source-over'; });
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
        print(r.pop('sizes'))
        for k, v in r.items(): print(f"{k:30} {v}")
        await b.close()

asyncio.run(main())
