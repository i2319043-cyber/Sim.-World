#!/usr/bin/env python3
"""Плотность деревьев по высотным зонам (склоны) — замер до/после правки.

Зачем: в HANDOFF висит пункт «плотность леса на склонах». Решение должно
опираться на числа, а не на глаз: считаем, сколько деревьев на гектар
оказывается в каждой зоне высоты (h = heightAt), отдельно для склонов.

Запуск: python3 qa/tree_slopes.py [путь-к-сборке]
Печатает таблицу зон и суммарные числа; сохраняет qa/v6_tree_slopes.txt.
"""
import asyncio
import sys
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent.parent
HTML_PATH = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / 'evolution_sim_v6.html')
HTML = Path(HTML_PATH).resolve().as_uri()
OUT = ROOT / 'qa'

# Зоны по heightAt. Фактический рельеф (сид 777): море SEA=0.30, суша 0.30–0.80,
# квартили h: p25 0.27 / медиана 0.55 / p75 0.69. Деревья растут до h<=0.72,
# гребень 0.72–0.80 — только камни. Низина = заболоченный низ суши.
ZONES = [
    ('низина  0.30–0.45',   0.30, 0.45),
    ('склон   0.45–0.55',   0.45, 0.55),
    ('склон   0.55–0.62',   0.55, 0.62),
    ('склон   0.62–0.72',   0.62, 0.72),
    ('гребень 0.72–0.80',   0.72, 0.80),
    ('вода    <0.30',      -1.00, 0.30),
]

MEASURE = """(zones) => {
    // площадь зоны считаем по сетке 40 юнитов: так же, как игра ставит деревья
    const step = 40;
    const size = (typeof WORLD_SIZE !== 'undefined') ? WORLD_SIZE : 2500;
    const area = zones.map(() => 0);
    for (let y = 40; y < size - 40; y += step) {
        for (let x = 40; x < size - 40; x += step) {
            const h = heightAt(x, y);
            for (let i = 0; i < zones.length; i++) {
                if (h >= zones[i][0] && h < zones[i][1]) { area[i] += step * step; break; }
            }
        }
    }
    const trees = (gfx.trees || []).filter(t => !t.hide && t.type !== 'rock');
    const rocks = (gfx.trees || []).filter(t => !t.hide && t.type === 'rock');
    const cnt = zones.map(() => 0), byType = zones.map(() => ({}));
    for (const t of trees) {
        const h = heightAt(t.x, t.y);
        for (let i = 0; i < zones.length; i++) {
            if (h >= zones[i][0] && h < zones[i][1]) {
                cnt[i]++;
                byType[i][t.type] = (byType[i][t.type] || 0) + 1;
                break;
            }
        }
    }
    let rockOnSlope = 0;
    for (const r of rocks) {
        const h = heightAt(r.x, r.y);
        if (h >= 0.55 && h < 0.80) rockOnSlope++;
    }
    return {
        total: trees.length, rocks: rocks.length, rockOnSlope,
        area, cnt, byType,
        // плотность на 10 000 кв. единиц (≈ «на гектар» в масштабе игры)
        dens: cnt.map((c, i) => area[i] > 0 ? +(c / area[i] * 10000).toFixed(2) : 0),
    };
}"""


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=['--use-gl=angle', '--use-angle=swiftshader',
                  '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'],
        )
        page = await browser.new_page(viewport={'width': 1280, 'height': 800})
        errs = []
        page.on('pageerror', lambda e: errs.append(str(e)[:200]))
        await page.goto(HTML, wait_until='load')
        await page.wait_for_function('() => window.__V6 && window.__V6.ready', timeout=30000)

        # штатный путь: новый мир, сид 777, как в показе эпох
        await page.click('#ssBtnNew')
        await page.wait_for_timeout(300)
        await page.evaluate("() => { Start.cfg().seedText = '777'; Start.show('setup'); }")
        await page.wait_for_timeout(150)
        await page.click('#ssBtnStart')
        await page.wait_for_timeout(2500)

        zones = [[z[1], z[2]] for z in ZONES]
        m = await page.evaluate(MEASURE, zones)

        lines = ["зона высоты | площадь | деревьев | плотность/10 000 | типы"]
        for i, (name, _, _) in enumerate(ZONES):
            types = ', '.join(f"{k}:{v}" for k, v in sorted(m['byType'][i].items(), key=lambda kv: -kv[1]))
            lines.append(f"{name} | {int(m['area'][i]):>9} | {m['cnt'][i]:>4} | {m['dens'][i]:>7} | {types or '—'}")
        lines.append(f"\nвсего деревьев: {m['total']} | камней: {m['rocks']} (из них на склоне 0.55–0.80: {m['rockOnSlope']})")
        lines.append(f"деревьев на склонах 0.45–0.72: "
                     f"{m['cnt'][1] + m['cnt'][2] + m['cnt'][3]}")

        txt = "\n".join(lines)
        print(txt)
        print("\npageerror:", len(errs), errs[:3] if errs else "")
        (OUT / 'v6_tree_slopes.txt').write_text(txt + "\n", encoding='utf-8')
        await browser.close()


asyncio.run(main())
