#!/usr/bin/env python3
# Финальные постановочные кадры этапа 30 (низинная поляна, seed 777)
import asyncio
from playwright.async_api import async_playwright

URL = "file:///home/user/evolution_sim_v6.html"
HIDE = """() => {
    for (const id of ['topHeader','leftDrawer','rightDrawer','mobileBar','miniWrap','toast','mode3dBar']) {
        const el = document.getElementById(id); if (el) el.style.display = 'none';
    }
    document.querySelectorAll('footer.hud-chrome').forEach(e => e.style.display = 'none');
}"""
FIND_SPOT = """() => {
    const az = -0.67, fwd = { x: Math.sin(az), y: Math.cos(az) };
    const blocked = (x, y, r) => (gfx.trees || []).some(t => Math.hypot(t.x - x, t.y - y) < r)
        || (gfx.houses || []).some(h => Math.hypot(h.x - x, h.y - y) < r);
    for (let rad = 250; rad < 1300; rad += 36) {
        for (let a = 0; a < 6.283; a += 0.22) {
            const x = WORLD_SIZE / 2 + Math.cos(a) * rad, y = WORLD_SIZE / 2 + Math.sin(a) * rad;
            if (!isLandAt(x, y)) continue;
            try { if (heightAt(x, y) > 0.60) continue; } catch (e) {}
            if (blocked(x, y, 48)) continue;
            if (blocked(x + fwd.x * 45, y + fwd.y * 45, 42)) continue;   // коридор взгляда тоже чист
            sim.camera.x = x; sim.camera.y = y;
            return { x, y };
        }
    }
    return null;
}"""

async def boot(pg):
    await pg.goto(URL); await pg.wait_for_timeout(900)
    await pg.click("#ssBtnNew"); await pg.wait_for_timeout(150)
    await pg.evaluate("() => { Start.cfg().seedText = '777'; Start.show('setup'); }")
    await pg.wait_for_timeout(80)
    await pg.click("#ssBtnStart"); await pg.wait_for_timeout(1700)
    await pg.evaluate(HIDE)

async def main():
    async with async_playwright() as pw:
        b = await pw.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        pg = await b.new_page(viewport={"width": 1100, "height": 700})
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        await boot(pg)

        # --- 1) поляна: рисованные звери в ряд (faза a/b) + люди анфас/спиной ---
        for mode in ["a", "b"]:
            spot = await pg.evaluate("""(mode) => {
                sim.paused = true;
                const spot = (""" + FIND_SPOT + """)();
                const az = -0.67;
                { const azc = -0.67, fx = Math.sin(azc), fy = Math.cos(azc);
                  for (const t of gfx.trees || []) {
                      for (let k = 0; k <= 260; k += 26) {
                          const px = sim.camera.x + fx * k, py = sim.camera.y + fy * k;
                          if (Math.hypot(t.x - px, t.y - py) < 34) { t.hide = true; break; }
                      }
                  } }
                window.__V6.rebuild();
                window.__V6.cam.az = az; window.__V6.cam.pitch = 0.46;
                sim.camera.zoom = 3.15;
                const cx = sim.camera.x, cy = sim.camera.y;
                const fwd = { x: Math.sin(az), y: Math.cos(az) };
                const side = { x: Math.cos(az), y: -Math.sin(az) };
                const R = 17;
                const want = ['deer', 'boar', 'wolf', 'fox', 'rabbit'];
                const picked = [];
                for (const k of want) { const w = (gfx.wild || []).find(q => q.kind === k && !q.gone); if (w) picked.push(w); }
                picked.forEach((w, i) => {
                    const off = (i - (picked.length - 1) / 2) * 17;
                    w.x = cx + fwd.x * R + side.x * off;
                    w.y = cy + fwd.y * R + side.y * off;
                    const S = w._g;
                    if (S) {
                        S.rx = w.x; S.ry = w.y; S.vx = 1; S.vy = 0; S.mv = 1;
                        S.turnT = 1; S.tgtDir = S.dispDir = S.dir = 'side';
                        S.tgtFace = S.dispFace = S.face = 1;
                        S.phase = mode === 'b' ? Math.PI : 0.12;
                    }
                });
                const folks = sim.people.slice(0, 2);
                folks.forEach((p, i) => {
                    const S = p._g; if (!S) return;
                    const off = (i === 0 ? -48 : 48);
                    p.x = cx + fwd.x * (R + 4) + side.x * off;
                    p.y = cy + fwd.y * (R + 4) + side.y * off;
                    S.rx = p.x; S.ry = p.y; S.mv = 1; S.turnT = 1;
                    const dir = i === 0 ? 'front' : 'back';
                    S.tgtDir = S.dispDir = S.dir = dir; S.tgtFace = S.dispFace = S.face = 1;
                    S.phase = i === 0 ? 0.12 : Math.PI;
                });
                return spot;
            }""", mode)
            print("spot:", spot)
            await pg.wait_for_timeout(1100)
            await pg.screenshot(path=f"/home/user/qa/v6_s30_row_{mode}.png")

        # --- 2) круглый доворот mid-turn крупным планом ---
        spot2 = await pg.evaluate("""() => {
            sim.paused = true;
            const spot = (""" + FIND_SPOT + """)();
            const p = sim.people[0];
            p.x = sim.camera.x + Math.sin(-0.67) * 9; p.y = sim.camera.y + Math.cos(-0.67) * 9;
            const S = p._g;
            S.rx = p.x; S.ry = p.y; S.mv = 0.6;
            S.tgtDir = 'front'; S.tgtFace = 1;
            S.fromDir = 'side'; S.fromFace = -1;
            S.turnT = 0.72; S.turnLean = 1;
            S.dispDir = 'front'; S.dispFace = 1; S.dir = 'front'; S.face = 1;
            S.phase = 0.35;
            for (const t of gfx.trees || []) if (Math.hypot(t.x - sim.camera.x, t.y - sim.camera.y) < 26) t.hide = true;
            window.__V6.rebuild();
            window.__V6.cam.az = -0.67; window.__V6.cam.pitch = 0.52; sim.camera.zoom = 5.2;
            return spot;
        }""")
        print("spot2:", spot2)
        await pg.wait_for_timeout(900)
        await pg.screenshot(path="/home/user/qa/v6_s30_turn.png")

        # --- 3) рисованные куст+скала крупным планом на поляне ---
        await pg.evaluate("""() => {
            sim.paused = true;
            const trees = gfx.trees || [];
            const rock = trees.find(t => t.type === 'rock');
            const bushes = trees.filter(t => t.type === 'bush').slice(0, 2);
            const keep = [rock, ...bushes].filter(Boolean);
            for (const t of trees) t.hide = !keep.includes(t);
            const cx = sim.camera.x, cy = sim.camera.y;
            const az = -0.67, fwd = { x: Math.sin(az), y: Math.cos(az) }, side = { x: Math.cos(az), y: -Math.sin(az) };
            if (keep[0]) { keep[0].x = cx - 7; keep[0].y = cy - fwd.y * 5; keep[0].s = 1.5; }
            if (keep[1]) { keep[1].x = cx + side.x * 13 - fwd.x * 2; keep[1].y = cy + side.y * 13 - fwd.y * 2; keep[1].s = 1.6; }
            if (keep[2]) { keep[2].x = cx - side.x * 14 + fwd.x * 2; keep[2].y = cy - side.y * 14 + fwd.y * 2; keep[2].s = 1.35; }
            window.__V6.rebuild();
            window.__V6.cam.az = az; window.__V6.cam.pitch = 0.50; sim.camera.zoom = 4.2;
        }""")
        await pg.wait_for_timeout(900)
        await pg.screenshot(path="/home/user/qa/v6_s30_plants.png")

        print("pageerrors:", errors)
        await b.close()

asyncio.run(main())
