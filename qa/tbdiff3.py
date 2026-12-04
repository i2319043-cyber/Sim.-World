import asyncio, base64
from playwright.async_api import async_playwright

SRC = "/home/user/evolution_sim_optimized.html"
NB  = "/tmp/nobatch.html"

def make_nobatch():
    s = open(SRC, encoding="utf-8").read()
    old = "const treeBatchOn = z <= 0.95 && gfx.q >= 1;"
    assert s.count(old) == 1
    open(NB, "w", encoding="utf-8").write(s.replace(old, "const treeBatchOn = false;"))

SEED = """(() => { let a = 123456789 >>> 0;
  Math.random = function () { a = (a + 0x6D2B79F5) >>> 0; let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
})()"""

SETUP = """() => {
  const c = Start.cfg(); c.seedText = '777';
  Start.show('setup');
}"""

JS = r"""
(zoom) => {
  sim.paused = true;
  sim.tickCount = Math.round(DAY_TICKS * 0.18);
  sim.camera.follow = null; sim.camera.x = 1250; sim.camera.y = 1250; sim.camera.zoom = zoom;
  gfx.time = 0; gfx.day = 0.42;
  for (let i = 0; i < 3; i++) { gfx.lastT = performance.now() - 16; renderWorld(); }
  ctx.getImageData(0, 0, 1, 1);
  const st = { tick: sim.tickCount, day: +gfx.day.toFixed(4), pause: sim.paused,
    b: (sim.buildings || []).length, p: sim.people.length, w: gfx.wild.length, tr: gfx.trees.length,
    hid: gfx.trees.filter(t => t.hide).length, settle: gfx.settleKey, si: gfx.sqTier, q: gfx.q };
  return { img: document.getElementById('worldCanvas').toDataURL('image/png'), st };
}
"""

async def shot(b, url, zoom):
    pg = await b.new_page(viewport={"width": 1100, "height": 700})
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)[:120]))
    await pg.add_init_script(SEED)
    await pg.goto(url); await pg.wait_for_timeout(400)
    await pg.click("#ssBtnNew"); await pg.wait_for_timeout(600)
    await pg.evaluate(SETUP); await pg.wait_for_timeout(120)
    await pg.click("#ssBtnStart"); await pg.wait_for_timeout(1500)
    r = await pg.evaluate(JS, zoom)
    await pg.close()
    return r, errs

async def main():
    make_nobatch()
    async with async_playwright() as p:
        b = await p.chromium.launch()
        for tag, url, z in [("A", "file://" + SRC, 0.45), ("A2", "file://" + SRC, 0.45), ("B", "file://" + NB, 0.45),
                            ("N_A", "file://" + SRC, 1.5), ("N_B", "file://" + NB, 1.5)]:
            r, errs = await shot(b, url, z)
            open(f"/home/user/qa/c3_{tag}.png", "wb").write(base64.b64decode(r["img"].split(",", 1)[1]))
            print(tag, r["st"], "errs:", errs)
        await b.close()

asyncio.run(main())
