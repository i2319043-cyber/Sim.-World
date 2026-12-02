import asyncio
from playwright.async_api import async_playwright
URL = "file:///home/user/evolution_sim_optimized.html"
STATE = """(n) => { try { runTicks(n); } catch(e) { return {err:String(e && e.stack || e)}; }
  const ps = sim.people;
  return {y: sim.year, pop: ps.length, kids: ps.filter(p=>!isAdult(p)).length, food: Math.round(sim.resources.food),
          fund: Math.round(sim.fund||0), firms:(sim.firms||[]).filter(f=>!f.closed).length, idx:+(sim.mkt?.idx||0).toFixed(2),
          births: sim.stats.births, deaths: sim.stats.deaths,
          nan: ps.filter(p=>!isFinite(p.hp)||!isFinite(p.x)).length, inWater: ps.filter(p=>!isLandAt(p.x,p.y)).length,
          q: (window.getQuality?getQuality().q:null), workMs: (window.getQuality?getQuality().workMs:null)}; }"""
EVENTS = ["actVolcano","actStorm","actFestival","actCrimeRaid","actCourtSession","actScienceBreak","actProtestShift",
          "actDeclareWar","actUpgradeWeapon","actGrowSettlement","actSpawnPerson","btnNukeStrike","btnFormationCycle",
          "btnFocusLeader","btnFocusSyndicate","btnCenterSelected","btnTriggerInstinctSurge","btnInjectCausalEvent",
          "btnQuality","btnGlassStyle","btnDistrictOverlay","btnSoundToggle","btnCinemaMode","cinemaRestoreBtn","btnMenu"]
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        errs=[]
        # 1) длинный прогон на авто-качестве
        pg = await b.new_page(viewport={"width":1440,"height":900})
        pg.on("pageerror", lambda e: errs.append(("PAGEERROR",str(e)[:200])))
        pg.on("console", lambda m: errs.append(("console",m.text[:200])) if m.type=="error" else None)
        await pg.goto(URL); await pg.wait_for_timeout(700)
        await pg.click("#ssBtnNew"); await pg.wait_for_timeout(150)
        await pg.click("#ssBtnStart"); await pg.wait_for_timeout(2000)
        for i in range(10):
            r = await pg.evaluate(STATE, 13500)
            if "err" in r: print("ОШИБКА", r["err"][:300]); break
            if i%3==0: print(i, r)
        for bid in EVENTS:
            await pg.evaluate("(id)=>{const e=document.getElementById(id); if(e) e.click();}", bid)
            await pg.evaluate(STATE, 250)
        print("после событий:", await pg.evaluate(STATE, 1500))
        # save/load
        await pg.click("#btnSaveWorld"); await pg.wait_for_timeout(300)
        before = await pg.evaluate("() => ({pop:sim.people.length, y:sim.year, q:getQuality().q})")
        await pg.click("#btnLoadWorld"); await pg.wait_for_timeout(700)
        print("save/load:", before, await pg.evaluate("() => ({pop:sim.people.length, y:sim.year, q:getQuality().q, night: gfx.layerKey.length>0})"))
        # смена качества вручную
        for _ in range(4):
            await pg.evaluate("() => document.getElementById('btnQuality').click()"); await pg.wait_for_timeout(250)
            print("  качество:", await pg.evaluate("() => ({q:gfx.q, dpr:gfx.dpr, btn:document.getElementById('btnQuality').textContent, tufts:gfx.tuftCap})"))
        await pg.screenshot(path="/home/user/qa/perf_final.png")
        await pg.close()
        # 2) мобильный + офлайн
        ctx = await b.new_context(viewport={"width":390,"height":844}, is_mobile=True, has_touch=True, device_scale_factor=2)
        mp = await ctx.new_page(); mp.on("pageerror", lambda e: errs.append(("mobile",str(e)[:200])))
        await mp.goto(URL); await mp.wait_for_timeout(700)
        await mp.click("#ssBtnNew"); await mp.wait_for_timeout(200)
        await mp.click("#ssBtnStart"); await mp.wait_for_timeout(2200)
        await mp.evaluate("() => runTicks(13500)")
        await mp.wait_for_timeout(600)
        await mp.screenshot(path="/home/user/qa/perf_mobile.png")
        print("mobile:", await mp.evaluate("() => ({q:getQuality().q, dpr:gfx.dpr, workMs:getQuality().workMs, pop:sim.people.length})"))
        await ctx.close()
        ctx2 = await b.new_context(viewport={"width":1280,"height":800})
        await ctx2.route("**/*", lambda route: route.abort() if route.request.url.startswith("http") else route.continue_())
        op = await ctx2.new_page(); op.on("pageerror", lambda e: errs.append(("offline",str(e)[:200])))
        await op.goto(URL); await op.wait_for_timeout(700)
        await op.click("#ssBtnNew"); await op.wait_for_timeout(200)
        await op.click("#ssBtnStart"); await op.wait_for_timeout(2000)
        print("offline:", await op.evaluate("() => [getComputedStyle(document.getElementById('leftDrawer')).display, getQuality().q]"))
        await ctx2.close()
        print("ОШИБКИ:", errs[:6] or "нет")
        await b.close()
asyncio.run(main())
