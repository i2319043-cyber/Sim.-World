#!/usr/bin/env python3
# QA: prefers-reduced-motion — заставка не должна анимироваться.
# Запуск: python3 qa/qa_reduced_motion.py  (playwright + chromium)
#
# Проверяем не «есть ли строчка в CSS», а фактическое поведение:
#   1) с эмуляцией reduce #splashArt не имеет анимации (animation-name: none);
#   2) трансформация заставки не меняется за 1.5 с;
#   3) без reduce анимация ssKen присутствует и трансформация меняется;
#   4) предпочтение считывается из matchMedia('(prefers-reduced-motion: reduce)').
import asyncio, sys
from pathlib import Path
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / 'evolution_sim_v6.html').resolve().as_uri()
ok = fail = 0

def check(cond, label, extra=""):
    global ok, fail
    if cond: ok += 1; print(f"  ✓ {label}")
    else: fail += 1; print(f"  ✗ {label} {extra}")

T = "() => { const e = document.getElementById('splashArt'); return e ? getComputedStyle(e).transform : null; }"
ANIM = "() => { const e = document.getElementById('splashArt'); if (!e) return null; const s = getComputedStyle(e); return s.animationName + ' / ' + s.animationDuration; }"

async def measure(pg, ms=1500, step=150):
    vals = []
    for _ in range(ms // step):
        vals.append(await pg.evaluate(T))
        await pg.wait_for_timeout(step)
    return vals

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])

        print("reduce (эмуляция):")
        ctx = await b.new_context(viewport={"width": 1280, "height": 800}, reduced_motion="reduce")
        pg = await ctx.new_page()
        errs = []; pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
        await pg.goto(HTML); await pg.wait_for_timeout(800)
        check(await pg.evaluate("() => matchMedia('(prefers-reduced-motion: reduce)').matches"), "matchMedia подтверждает reduce")
        check(await pg.evaluate("() => !!document.getElementById('splashArt')"), "#splashArt на месте (заставка)")
        anim = await pg.evaluate(ANIM)
        check(anim is not None and anim.split(' / ')[0] == 'none', "анимация заставки отключена", f"({anim})")
        vals = await measure(pg)
        check(len(set(vals)) == 1, "трансформация заставки не меняется за 1.5 с", f"({len(set(vals))} разных значений)")
        check(not errs, "нет pageerror", str(errs[:2]))
        await ctx.close()

        print("без reduce (обычный режим):")
        ctx2 = await b.new_context(viewport={"width": 1280, "height": 800}, reduced_motion="no-preference")
        pg2 = await ctx2.new_page()
        errs2 = []; pg2.on("pageerror", lambda e: errs2.append(str(e)[:200]))
        await pg2.goto(HTML); await pg2.wait_for_timeout(800)
        check(not await pg2.evaluate("() => matchMedia('(prefers-reduced-motion: reduce)').matches"), "matchMedia подтверждает no-preference")
        anim2 = await pg2.evaluate(ANIM)
        check(anim2 is not None and 'ssKen' in anim2, "Ken Burns включён по умолчанию", f"({anim2})")
        vals2 = await measure(pg2)
        check(len(set(vals2)) > 1, "трансформация заставки меняется (анимация идёт)", f"({len(set(vals2))} разных)")
        check(not errs2, "нет pageerror", str(errs2[:2]))
        await ctx2.close()
        await b.close()

    print(f"\nИТОГ: {ok} ок, {fail} провалено")
    sys.exit(1 if fail else 0)

asyncio.run(main())
