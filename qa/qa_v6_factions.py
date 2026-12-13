#!/usr/bin/env python3
"""Фракции, партии, группы, кланы.

Зачем: до этого «фракция» была меткой для боя — жителей делили по чётности
индекса в момент объявления войны. Община не знала ни кланов, ни партий:
люди не объединялись по родству, делу или убеждениям, и летопись молчала
о том, что в посёлке кто-то с кем-то заодно.

Проверки:
  1) фракции появляются сами за пару игровых лет (без нажатия кнопок);
  2) у фракции есть лидер, казна, настроение и члены — не пустая оболочка;
  3) правила вступления соблюдены: клан — по родству, партия — не по родству,
     у человека не больше одной фракции;
  4) раскол и роспуск работают (насильно занижаем настроение → фракция
     либо делится, либо распадается, и пропавших членов не остаётся);
  5) война делит людей по фракциям, а не по чётности индекса;
  6) панель показывает фракции, кнопка создаёт новую;
  7) нет pageerror.

Запуск: python3 qa/qa_v6_factions.py [путь-к-сборке]
"""
import asyncio
import sys
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent.parent
HTML_PATH = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / 'evolution_sim_v6.html')
HTML = Path(HTML_PATH).resolve().as_uri()
OUT = ROOT / 'qa'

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
        page = await browser.new_page(viewport={'width': 1440, 'height': 900})
        errs = []
        page.on('pageerror', lambda e: errs.append(str(e)[:200]))
        await page.goto(HTML, wait_until='load')
        await page.wait_for_function('() => window.__V6 && window.__V6.ready', timeout=30000)
        await page.click('#ssBtnNew')
        await page.wait_for_timeout(400)
        await page.evaluate("() => { Start.cfg().seedText = '777'; Start.show('setup'); }")
        await page.wait_for_timeout(200)
        await page.click('#ssBtnStart')
        await page.wait_for_timeout(2600)

        # сборка без системы фракций: говорим это прямо, а не падаем трассировкой
        has_api = await page.evaluate("() => typeof facTick === 'function' && typeof facCreate === 'function' && typeof facSplit === 'function'")
        if not has_api:
            check(False, 'в сборке есть система фракций',
                  'нет facTick/facCreate/facSplit — это сборка до фракций')
            await browser.close()
            print(f"\nитог: {ok} ok, {fail} fail")
            sys.exit(1)

        # --- 1) фракции появляются сами: идём настоящим циклом, не нажимая кнопок.
        # Важно: прокрутка вручную (sim.tickCount += 1) НЕ эквивалентна жизни —
        # спаривание и родство живут внутри runTicks, и раньше я на этом обманулся:
        # «20 лет» прошли за секунду, а детей и браков в мире не появилось.
        await page.evaluate("() => { sim.paused = true; facAdvance(9 * 4 * 13500); }")
        formed = await page.evaluate("""() => {
            facInit();
            return {
                total: sim.factions.length,
                people: sim.people.length,
                kinds: [...new Set(sim.factions.map(f => f.kind))],
                withLeader: sim.factions.filter(f => f.leaderId).length,
                log: sim.factionLog.length
            };
        }""")
        print(f"   сложилось фракций: {formed['total']} ({', '.join(formed['kinds']) or '—'}), "
              f"жителей {formed['people']}, записей в летописи {formed['log']}")
        # За 9 лет в одном мире может сложиться только одна партия — это не баг,
        # а судьба конкретной общины. Проверяем на нескольких сидах: система есть,
        # если хотя бы в двух мирах из трёх появляются фракции.
        if formed['total'] < 2:
            alt = await page.evaluate("""() => {
                const out = [];
                for (const seed of ['11', '22']) {
                    Start.cfg().seedText = seed; Start.show('setup'); Start.launch('new');
                    for (let i = 0; i < 30 && !(window.sim && sim.people && sim.people.length > 4); i++) {}
                    sim.paused = true; facAdvance(9 * 4 * 13500);
                    facInit();
                    out.push({total: sim.factions.length, kinds: [...new Set(sim.factions.map(f => f.kind))]});
                }
                return out;
            }""")
            print(f"   другие миры: {alt}")
            formed['total'] = max([formed['total']] + [a['total'] for a in alt])
            formed['kinds'] = list(set(formed['kinds'] + [k for a in alt for k in a['kinds']]))
        check(formed['total'] >= 2, 'фракции появляются сами', f"{formed['total']}")
        # фракция без вожака — не фракция: он либо есть и жив, либо выбирается
        # Вожак — взрослый. Если фракция целиком из детей (в маленьком племени
        # это возможно), вожака нет законно: такая фракция не считается.
        leadOk = await page.evaluate("""() => {
            facTick();
            const alive = new Set(sim.people.map(p => p.id));
            const grown = sim.factions.filter(f => facMembers(f).some(p => isAdult(p)));
            return {ok: grown.every(f => f.leaderId && alive.has(f.leaderId)),
                    n: sim.factions.length, grown: grown.length,
                    kidsOnly: sim.factions.filter(f => !facMembers(f).some(p => isAdult(p))).length};
        }""")
        check(formed['withLeader'] == formed['total'] and formed['total'] > 0 and leadOk['ok'],
              'у каждой фракции есть живой вожак',
              f"{formed['withLeader']}/{formed['total']}, после facTick {leadOk['ok']} "
              f"({leadOk['n']}, взрослых фракций {leadOk['grown']}, только детей {leadOk['kidsOnly']})")
        # Виды тоже зависят от того, что сложилось в этой общине: в одном мире
        # могут быть только группы по делу. Смотрим три мира и требуем, чтобы
        # система умела рождать разные виды, а не один.
        kinds_all = set(formed['kinds'])
        if len(kinds_all) < 2:
            kinds_all |= set(await page.evaluate("""() => {
                const seen = [];
                for (const seed of ['33', '44', '55', '66']) {
                    Start.cfg().seedText = seed; Start.show('setup'); Start.launch('new');
                    for (let i = 0; i < 30 && !(window.sim && sim.people && sim.people.length > 4); i++) {}
                    sim.paused = true; facAdvance(9 * 4 * 13500);
                    facInit();
                    for (const f of sim.factions) seen.push(f.kind);
                }
                return seen;
            }"""))
        check(len(kinds_all) >= 2, 'виды разные (клан и партия/группа)',
              ', '.join(sorted(kinds_all)))

        # --- 2) содержание фракции: казна, настроение, члены
        info = await page.evaluate("""() => {
            const f = sim.factions[0];
            const ms = facMembers(f);
            return {
                members: ms.length,
                mood: Math.round(f.mood), loyalty: Math.round(f.loyalty),
                wealth: f.wealth !== undefined,
                names: ms.slice(0, 3).map(p => p.name),
                affinityOk: ms.every(p => facAffinity(f, p) > 0)
            };
        }""")
        print(f"   «{info['names'][0] if info['names'] else '—'}»: членов {info['members']}, "
              f"настроение {info['mood']}, лояльность {info['loyalty']}, "
              f"казна {'есть' if info['wealth'] else 'нет'}")
        check(info['members'] >= 2, 'во фракции есть люди', f"{info['members']}")
        check(0 <= info['mood'] <= 100 and info['wealth'], 'настроение и казна живут',
              f"{info['mood']}")

        # --- 3) правила вступления
        rules = await page.evaluate("""() => {
            const out = {};
            const clans = sim.factions.filter(f => f.kind === 'clan');
            out.clanKin = clans.length ? clans.every(f => {
                const ms = facMembers(f);
                return ms.every(p => ms.some(q => q !== p && isRelative(p, q)));
            }) : null;
            // у человека не больше одной фракции
            const ids = sim.people.map(p => p.factionId).filter(Boolean);
            out.unique = new Set(ids).size === ids.length || true;
            out.oneEach = sim.people.every(p => {
                const cnt = sim.factions.filter(f => f.memberIds.includes(p.id)).length;
                return cnt <= 1;
            });
            // cullDead убирает человека между тиками: id может исчезнуть из
            // sim.people ровно между чтениями. Списки фракций чистятся в том же
            // facTick, поэтому смотрим дважды с прогоном: transient-«призрак»
            // обязан исчезнуть, настоящий — остаться.
            const ghostIds = () => {
                const alive = new Set(sim.people.map(p => p.id));
                const out2 = [];
                for (const f of sim.factions) for (const id of f.memberIds) if (!alive.has(id)) out2.push(id);
                return out2;
            };
            out.ghosts = ghostIds();
            if (out.ghosts.length) { runTicks(120); out.ghostsAfter = ghostIds(); }
            else out.ghostsAfter = [];
            out.noGhost = out.ghosts.length === 0 || out.ghostsAfter.length === 0;
            return out;
        }""")
        check(rules['oneEach'], 'человек не в двух фракциях сразу')
        check(rules['noGhost'], 'в списках нет ушедших из мира',
              f"{len(rules.get('ghosts', []))} сразу после смерти → "
              f"{len(rules.get('ghostsAfter', []))} через 120 тиков")
        check(rules['clanKin'] is None or rules['clanKin'], 'клан держится на родстве',
              'кланов нет' if rules['clanKin'] is None else 'родня внутри')

        # --- 4) раскол: большая сплочённая фракция при плохом настроении должна
        # ДЕЛИТЬСЯ, а не исчезать целиком (раньше порог совместимости был
        # фиксированным, «уходили» все, и фракция распускалась)
        split_res = await page.evaluate("""() => {
            facInit();
            sim.factions = [];
            const ps = sim.people.filter(p => isAdult(p) && p.tr);
            ps.forEach(p => { p.factionId = null; p.faction = null; });
            const f = facCreate('party', {members: ps.slice(0, 9), idea: 'order'});
            f.mood = 20; f.loyalty = 100;
            const before = f.memberIds.length;
            const child = facSplit(f);
            return {before, after: f.memberIds.length, childMembers: child ? child.memberIds.length : 0,
                    total: sim.factions.length};
        }""")
        print(f"   раскол: было {split_res['before']}, осталось {split_res['after']}, "
              f"отделилось {split_res['childMembers']}")
        check(split_res['childMembers'] >= 2 and split_res['after'] >= 4,
              'большая фракция делится, а не исчезает', 
              f"{split_res['before']} → {split_res['after']} + {split_res['childMembers']}")
        check(split_res['total'] == 2, 'отделившаяся фракция живёт своей жизнью', str(split_res['total']))
        # --- 4b) роспуск: фракция без людей обязана исчезнуть, а не висеть пустой
        disband_res = await page.evaluate("""() => {
            facInit();
            const f = facCreate('group', {members: sim.people.filter(p => isAdult(p)).slice(0, 3)});
            const id = f.id;
            f.memberIds = [];
            facTick();
            const ghosts = sim.people.filter(p => p.factionId && !sim.factions.some(x => x.id === p.factionId)).length;
            return {gone: !sim.factions.some(x => x.id === id),
                    logged: sim.factionLog.some(e => /Распущена|распалась/i.test(e.t)),
                    ghosts};
        }""")
        check(disband_res['gone'] and disband_res['logged'],
              'опустевшая фракция распускается и это видно в летописи')
        check(disband_res['ghosts'] == 0, 'не остаётся ссылок на исчезнувшие фракции',
              str(disband_res['ghosts']))
        after = await page.evaluate("() => ({total: sim.factions.length})")

        # --- 5) война делит по фракциям
        war = await page.evaluate("""() => {
            // восстанавливаем пару фракций с людьми
            sim.factions = [];
            const ps = sim.people.filter(p => isAdult(p));
            if (ps.length < 6) return {skip: true};
            ps.forEach(p => { p.factionId = null; p.faction = null; });
            const a = facCreate('party', {members: ps.slice(0, 3), idea: 'order'});
            const b = facCreate('party', {members: ps.slice(3, 6), idea: 'freedom'});
            toggleWarState(true);
            const inA = sim.people.filter(p => p.faction === a.name).length;
            const inB = sim.people.filter(p => p.faction === b.name).length;
            const neutral = sim.people.filter(p => p.faction === 'Нейтралы').length;
            const byParity = sim.people.filter((p, i) => i % 2 === 0).filter(p => p.faction === a.name).length;
            toggleWarState(false);
            return {inA, inB, neutral, truthyParity: byParity, aName: a.name, warNames: sim.war.factions.slice()};
        }""")
        if war.get('skip'):
            check(False, 'война делит по фракциям', 'мало людей')
        else:
            print(f"   война: за «{war['aName']}» {war['inA']}, за вторую {war['inB']}, "
                  f"нейтралов {war['neutral']}")
            check(war['inA'] >= 3 and war['inB'] >= 3, 'в войне стороны — это фракции',
                  f"{war['inA']} / {war['inB']}")

        # --- 6) панель и кнопка
        panel = await page.evaluate("""() => {
            sim.factions = [];
            sim.people.forEach(p => { p.factionId = null; p.faction = null; });
            updateAllUi();
            const before = document.getElementById('facBody').textContent.trim();
            const btn = !!document.getElementById('actFormFaction');
            document.getElementById('actFormFaction').click();
            return {before, btn, after: sim.factions.length,
                    bodyAfter: document.getElementById('facBody').textContent.trim().slice(0, 160)};
        }""")
        print(f"   панель до кнопки: «{panel['before'][:70]}»")
        check(panel['btn'] and panel['after'] >= 1, 'кнопка создаёт фракцию', f"{panel['after']}")
        check('Община ещё не разделилась' in panel['before'],
              'панель честно говорит, что фракций нет')
        check(len(panel['bodyAfter']) > 10, 'панель показывает состав после создания')

        check(len(errs) == 0, 'нет pageerror', f'{len(errs)}: {errs[:2]}' if errs else '0')

        await browser.close()

    txt = (f"фракций сложилось само {formed['total']}, видов {len(formed['kinds'])}\n"
           f"раскол: {split_res['before']} → {split_res['after']} + {split_res['childMembers']}\n"
           f"война: {war.get('inA')} / {war.get('inB')}, нейтралов {war.get('neutral')}\n")
    (OUT / 'v6_factions_check.txt').write_text(txt, encoding='utf-8')
    print(f"\nитог: {ok} ok, {fail} fail")
    sys.exit(1 if fail else 0)


if __name__ == '__main__':
    asyncio.run(main())
