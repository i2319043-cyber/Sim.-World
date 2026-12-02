#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Общий QA-скрипт для «Эволюция Мира 5×5 км».
Запуск:
    python3 qa/qa_soak.py    <url>   # длинный прогон: годы, все кнопки, save/load
    python3 qa/qa_layout.py  <url>   # мобильный / планшет / офлайн
    python3 qa/qa_perf.py    <url>   # замер renderWorld
Нужно: pip install playwright && playwright install chromium
"""
import asyncio, sys, json
from playwright.async_api import async_playwright

DEFAULT = "file:///home/user/evolution_sim_fixed.html"

STATE = """(n) => { try { runTicks(n); } catch(e) { return {err:String(e && e.stack || e)}; }
  const ps = sim.people;
  return {y: sim.year, pop: ps.length, kids: ps.filter(p=>!isAdult(p)).length,
          food: Math.round(sim.resources.food), fund: Math.round(sim.fund||0),
          firms: (sim.firms||[]).filter(f=>!f.closed).length, idx:+(sim.mkt?.idx||0).toFixed(2),
          crisis: sim.mkt?.crisis||'', births: sim.stats.births, deaths: sim.stats.deaths,
          nan: ps.filter(p=>!isFinite(p.hp)||!isFinite(p.x)||!isFinite(p.hunger)).length,
          inWater: ps.filter(p=>!isLandAt(p.x,p.y)).length, stage: sim.settlement?.stageLevel}; }"""

EVENT_BUTTONS = ["actVolcano","actStorm","actFestival","actCrimeRaid","actCourtSession","actScienceBreak",
                 "actProtestShift","actDeclareWar","actUpgradeWeapon","actGrowSettlement","actSpawnPerson",
                 "btnNukeStrike","btnFormationCycle","btnFocusLeader","btnFocusSyndicate","btnCenterSelected",
                 "btnTriggerInstinctSurge","btnInjectCausalEvent"]


async def soak(url, preset=None, years=12, label=""):
    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await b.new_page(viewport={"width": 1440, "height": 900})
        errs = []
        pg.on("pageerror", lambda e: errs.append(("PAGEERROR", str(e)[:300])))
        pg.on("console", lambda m: errs.append(("console", m.text[:300])) if m.type == "error" else None)
        await pg.goto(url); await pg.wait_for_timeout(900)
        await pg.click("#ssBtnNew"); await pg.wait_for_timeout(200)
        if preset:
            await pg.click(f"[data-preset='{preset}']"); await pg.wait_for_timeout(200)
        await pg.click("#ssBtnStart"); await pg.wait_for_timeout(1400)
        print(f"=== {label or url} ===")
        for i in range(years):
            r = await pg.evaluate(STATE, 13500)
            if "err" in r:
                print("ERR", r["err"][:400]); break
            if i % 3 == 0:
                print(i, json.dumps(r, ensure_ascii=False))
        for bid in EVENT_BUTTONS:
            await pg.evaluate("(id)=>{const e=document.getElementById(id); if(e) e.click();}", bid)
            await pg.evaluate(STATE, 300)
        print("after events", json.dumps(await pg.evaluate(STATE, 2000), ensure_ascii=False))
        # save -> load
        await pg.click("#btnSaveWorld"); await pg.wait_for_timeout(300)
        before = await pg.evaluate("() => ({pop: sim.people.length, year: sim.year, tick: sim.tickCount})")
        await pg.click("#btnLoadWorld"); await pg.wait_for_timeout(700)
        after = await pg.evaluate("() => ({pop: sim.people.length, year: sim.year, tick: sim.tickCount})")
        print("save/load:", before, after)
        print("errors:", errs[:5] or "нет")
        await b.close()


async def layout(url):
    async with async_playwright() as p:
        b = await p.chromium.launch()
        # телефон
        ctx = await b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, device_scale_factor=2)
        pg = await ctx.new_page(); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
        await pg.goto(url); await pg.wait_for_timeout(1000)
        await pg.screenshot(path="qa/phone_start.png")
        await pg.click("#ssBtnNew"); await pg.wait_for_timeout(300)
        print("phone setup:", await pg.evaluate("""() => { const r=document.querySelector('.ss-card').getBoundingClientRect();
              return {card: [Math.round(r.x),Math.round(r.y),Math.round(r.width),Math.round(r.height)], vh: innerHeight, fits: r.bottom<=innerHeight+1}; }"""))
        await pg.click("#ssBtnStart"); await pg.wait_for_timeout(2200)
        print("phone hud:", await pg.evaluate("""() => { const r=document.getElementById('topHeader').getBoundingClientRect();
              return {hdr:[Math.round(r.x),Math.round(r.y),Math.round(r.height)], mobileBar:getComputedStyle(document.getElementById('mobileBar')).display}; }"""))
        await pg.evaluate("() => document.getElementById('btnOpenLeft').click()"); await pg.wait_for_timeout(500)
        await pg.screenshot(path="qa/phone_world.png")
        await ctx.close()
        # планшет
        ctx = await b.new_context(viewport={"width": 820, "height": 1180})
        pg = await ctx.new_page(); pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
        await pg.goto(url); await pg.wait_for_timeout(900)
        await pg.click("#ssBtnNew"); await pg.wait_for_timeout(300)
        await pg.click("#ssBtnStart"); await pg.wait_for_timeout(2000)
        await pg.screenshot(path="qa/tablet_world.png")
        # офлайн: блокируем все http-запросы (CDN Tailwind)
        ctx2 = await b.new_context(viewport={"width": 1440, "height": 900})
        await ctx2.route("**/*", lambda route: route.abort() if route.request.url.startswith("http") else route.continue_())
        pg2 = await ctx2.new_page(); pg2.on("pageerror", lambda e: errs.append("offline:"+str(e)[:200]))
        await pg2.goto(url); await pg2.wait_for_timeout(900)
        await pg2.click("#ssBtnNew"); await pg2.wait_for_timeout(300)
        await pg2.click("#ssBtnStart"); await pg2.wait_for_timeout(2000)
        print("offline drawer:", await pg2.evaluate("() => { const cs=getComputedStyle(document.getElementById('leftDrawer')); return [cs.display, cs.width, cs.backgroundColor]; }"))
        await pg2.screenshot(path="qa/offline_world.png")
        print("errors:", errs or "нет")
        await b.close()


async def perf(url):
    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await b.new_page(viewport={"width": 1440, "height": 900})
        await pg.goto(url); await pg.wait_for_timeout(900)
        await pg.click("#ssBtnNew"); await pg.wait_for_timeout(200)
        await pg.click("#ssBtnStart"); await pg.wait_for_timeout(2000)
        r = await pg.evaluate("""() => {
            sim.paused = true; sim.camera.x = 1250; sim.camera.y = 1250; sim.camera.zoom = 0.48; gfx.lowQ = false;
            gfx.lastT = performance.now()-16; renderWorld();
            const ms = [];
            for (let k = 0; k < 5; k++) { const t = performance.now(); for (let i = 0; i < 20; i++) { gfx.lastT = performance.now()-16; renderWorld(); } ms.push((performance.now()-t)/20); }
            ms.sort((a, b) => a - b);
            const t0 = performance.now(); runTicks(1000); const tickMs = performance.now()-t0;
            return {renderMedianMs: +ms[2].toFixed(1), renderMinMs: +ms[0].toFixed(1), ticksPer1000Ms: +tickMs.toFixed(0), pop: sim.people.length};
        }""")
        print(r)
        await b.close()


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "soak"
    url = sys.argv[2] if len(sys.argv) > 2 else DEFAULT
    if mode == "soak":
        asyncio.run(soak(url, label="обычный мир"))
    elif mode == "war":
        asyncio.run(soak(url, preset="5", label="пресет «Война за остров»"))
    elif mode == "layout":
        asyncio.run(layout(url))
    elif mode == "perf":
        asyncio.run(perf(url))
