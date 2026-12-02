import asyncio
from playwright.async_api import async_playwright
URL = "file:///home/user/evolution_sim_optimized.html#quality=3"
EXP = """() => {
  const g = ctx, dpr = gfx.dpr, z = 0.48;
  sim.paused = true;
  // берём настоящие деревья из сцены
  const trees = gfx.trees.slice(0, 544).map((t,i) => ({x: (i*67)%1300+60, y: (i*97)%760+40, type: t.type, s: t.s}));
  // A) как сейчас: по одному спрайту на дерево, с масштабированием
  g.setTransform(dpr,0,0,dpr,0,0);
  const A = [];
  for (let k=0;k<5;k++){ const t0=performance.now();
    for (const o of trees){ const wd=(o.type==='rock'?40:o.type==='bush'?38:56)*o.s*z, ht=wd*140/110;
      g.drawImage(treeSprite(o.type,0), o.x-wd/2, o.y-ht*126/140, wd, ht); }
    ctx.getImageData(0,0,1,1); A.push(performance.now()-t0); }
  // B) батчинг: 8 тайлов 400x300 (экранных px), деревья нарисованы заранее
  const tiles = [];
  const TW = 400, TH = 300, COLS = 4, ROWS = 2;
  const t0 = performance.now();
  for (let ty=0; ty<ROWS; ty++) for (let tx=0; tx<COLS; tx++) {
    const cv = document.createElement('canvas'); cv.width = Math.ceil(TW*dpr); cv.height = Math.ceil(TH*dpr);
    const q = cv.getContext('2d'); q.setTransform(dpr,0,0,dpr,0,0);
    for (const o of trees) { if (o.x < tx*TW || o.x >= (tx+1)*TW || o.y < ty*TH || o.y >= (ty+1)*TH) continue;
      const wd=(o.type==='rock'?40:o.type==='bush'?38:56)*o.s*z, ht=wd*140/110;
      q.drawImage(treeSprite(o.type,0), o.x-tx*TW-wd/2, o.y-ty*TH-ht*126/140, wd, ht); }
    tiles.push([cv, tx*TW, ty*TH]);
  }
  const buildMs = performance.now()-t0;
  const B = [];
  for (let k=0;k<5;k++){ const t1=performance.now();
    for (const [cv,x,y] of tiles) g.drawImage(cv, x, y, TW, TH);
    ctx.getImageData(0,0,1,1); B.push(performance.now()-t1); }
  const med = a => a.sort((p,q)=>p-q)[Math.floor(a.length/2)];
  return {drawOneByOne: +med(A).toFixed(2), batchedTiles: +med(B).toFixed(2), tileBuildMs: +buildMs.toFixed(1), n: trees.length, tiles: tiles.length};
}"""
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); pg = await b.new_page(viewport={"width":1440,"height":900})
        await pg.goto(URL); await pg.wait_for_timeout(600)
        await pg.click("#ssBtnNew"); await pg.wait_for_timeout(120)
        await pg.click("#ssBtnStart"); await pg.wait_for_timeout(1600)
        print(await pg.evaluate(EXP))
        await pg.close(); await b.close()
asyncio.run(main())
