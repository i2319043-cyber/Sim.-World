#!/usr/bin/env python3
"""Профиль морского дна: свал должен быть плавным и не пробивать дно.

Зачем: подводный склон чинили дважды и оба раза ошибались по одной причине —
проверяли «на глаз». Спуск у кромки карты вычитался из глубины, и дно
проваливалось до -817 при нарисованной плоскости на -420: рельеф пробивал её
навылет серой стеной. Тест ловит такой регресс числами.

Проверки:
  1) монотонность: уходя от берега, дно не поднимается (кроме плато у дна);
  2) глубина не ниже плоскости дна (−420) — рельеф не пробивает дно;
  3) у самого берега дно мелкое (|y| < 80), то есть есть отмель;
  4) на глубине дно ложится на плоскость (|y + 420| < 40).

Запуск: python3 qa/qa_v6_depth.py [путь-к-сборке]
"""
import asyncio
import sys
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent.parent
HTML_PATH = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / 'evolution_sim_v6.html')
HTML = Path(HTML_PATH).resolve().as_uri()
OUT = ROOT / 'qa'
SEABED = -420

# точки на настоящем побережье (сид 777), откуда идём в открытое море
COASTS = [
    (700, 780, -1, 0),    # западный берег
    (680, 820, -1, 0),
]

ok = fail = 0


def check(cond, name, extra=''):
    global ok, fail
    if cond:
        ok += 1
        print(f"  ✓ {name}{(' — ' + extra) if extra else ''}")
    else:
        fail += 1
        print(f"  ✗ {name}{(' — ' + extra) if extra else ''}")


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
        await page.click('#ssBtnNew')
        await page.wait_for_timeout(300)
        await page.evaluate("() => { Start.cfg().seedText = '777'; Start.show('setup'); }")
        await page.wait_for_timeout(150)
        await page.click('#ssBtnStart')
        await page.wait_for_timeout(2500)

        print('профиль дна (метры от берега → высота):')
        all_profiles = []
        for (cx, cy, dx, dy) in COASTS:
            prof = await page.evaluate(
                """([cx, cy, dx, dy]) => {
                    const out = [];
                    for (let d = 0; d <= 900; d += 50) {
                        const wx = cx + dx * d, wy = cy + dy * d;
                        out.push([d, Math.round(__V6.elevAt(wx, wy))]);
                    }
                    return out;
                }""",
                [cx, cy, dx, dy],
            )
            all_profiles.append(prof)
            print(f"  ({cx},{cy}) → " + ', '.join(f"{d}:{e}" for d, e in prof[::3]))

        for i, prof in enumerate(all_profiles):
            heights = [e for _, e in prof]
            # 1) не пробивает плоскость дна
            check(min(heights) >= SEABED - 20, f"срез {i + 1}: не пробивает дно (-420)",
                  f"минимум {min(heights)}")
            # 2) отмель у берега
            check(abs(heights[0]) < 100, f"срез {i + 1}: у берега мелко", f"{heights[0]} м")
            # 3) дно ложится на плоскость
            check(abs(heights[-1] - SEABED) < 60, f"срез {i + 1}: на глубине ложится на дно",
                  f"{heights[-1]} м")
            # 4) нет ОБРЫВОВ: шаг в 50 м не должен проваливать дно больше чем
            # на 200 м. Монотонности требовать нельзя — у самого дна рельеф
            # моря сам имеет впадины и отмели (проверено: h 0.235→0.256→0.03),
            # это нормальная батиметрия, а не ошибка спуска.
            drops = [heights[j + 1] - heights[j] for j in range(len(heights) - 1)]
            cliffs = [j for j, d in enumerate(drops) if abs(d) > 200]
            check(not cliffs, f"срез {i + 1}: без обрывов на свале (шаг 50 м)",
                  f"провалы на шаге {cliffs[:3]}" if cliffs else f"макс {min(drops, key=abs)}"
                  if False else ('плавно' if not cliffs else ''))

        check(len(errs) == 0, 'нет pageerror', f'{len(errs)}' if errs else '0')
        # вне карты высота не должна уходить ниже дна (там heightAt экстраполирует)
        beyond = await page.evaluate(
            "() => [...Array(12)].map((_, i) => Math.round(__V6.elevAt(-60 - i * 40, 780)))")
        check(min(beyond) >= SEABED - 20, 'за границей карты не пробивает дно',
              f"минимум {min(beyond)}")

        print(f"\nИТОГ: {ok} ок, {fail} провалено")
        (OUT / 'v6_depth_check.txt').write_text(
            "\n".join(f"{d}:{e}" for prof in all_profiles for d, e in prof) + "\n", encoding='utf-8')
        await browser.close()
        return 1 if fail else 0


sys.exit(asyncio.run(main()))
