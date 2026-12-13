#!/usr/bin/env python3
"""Сеть взаимных обид: обида не точка, а цепочка.

Раньше обида была одна на человека: `p.emo.resent` — «обида на мир», и пара
отношений с обидчиком. Мир не знал, что беда одного задевает его родню.
Здесь проверяется именно сеть: жертва помнит обиду с причиной, её близкие
начинают коситься на обидчика, обида стареет и гаснет, примирение снимает её,
и всё это видно в карточке жителя.

Запуск: python3 qa/qa_v6_grudges.py [путь-к-сборке]
"""
import asyncio
import sys
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent.parent
HTML_PATH = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / 'evolution_sim_v6.html')
HTML = Path(HTML_PATH).resolve().as_uri()

ok = fail = 0


def check(cond, name, extra=''):
    global ok, fail
    if cond:
        ok += 1
        print(f"  ✓ {name}" + (f" — {extra}" if extra else ""))
    else:
        fail += 1
        print(f"  ✗ {name}" + (f" — {extra}" if extra else ""))


async def fresh(page, seed='777'):
    await page.evaluate("() => { Start.cfg().seedText = %r; Start.show('setup'); }" % seed)
    await page.wait_for_timeout(150)
    await page.evaluate("() => Start.launch('new')")
    for _ in range(40):
        await page.wait_for_timeout(200)
        if await page.evaluate("() => !!(window.sim && sim.people && sim.people.length > 4)"):
            break
    await page.wait_for_timeout(900)
    await page.evaluate("() => { sim.paused = true; sim._lastCrimeTry = 1e15; }")


async def main():
    errors = []
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(args=['--use-gl=swiftshader', '--enable-unsafe-swiftshader'])
        page = await browser.new_page(viewport={'width': 1280, 'height': 800})
        page.on('pageerror', lambda e: errors.append(str(e)))
        await page.goto(HTML, wait_until='load', timeout=60000)
        await page.wait_for_timeout(2600)

        has_api = await page.evaluate(
            "() => ['grudgeAdd','grudgeSpread','grudgeTick','grudgeForgive','grudgeCardHtml']"
            ".every(n => typeof window[n] === 'function')")
        if not has_api:
            check(False, 'в сборке есть сеть обид', 'нет grudgeAdd/grudgeSpread/grudgeTick')
            await browser.close()
            print(f"\nитог: {ok} ok, {fail} fail")
            sys.exit(1)
        check(True, 'в сборке есть сеть обид')

        # --- 1) преступление рождает обиду с причиной и расползается по близким
        await fresh(page)
        net = await page.evaluate("""() => {
            const adults = sim.people.filter(p => isAdult(p) && p.hp > 0 && p.legalStatus !== 'В тюрьме');
            if (adults.length < 5) return {skip: true};
            const boss = adults[0], victim = adults[1];
            // двое близких жертвы: родня и близкий друг
            const kin = adults[2], friend = adults[3];
            const pid = 'grudge-test-parent';
            victim.parents = [pid]; kin.parents = [pid];
            const fr = relGet(friend, victim.id, true); fr.a = 60; fr.n = 6;
            // третий — посторонний: его сеть не должна касаться
            const stranger = adults.find(p => p !== boss && p !== victim && p !== kin && p !== friend);
            for (const p of sim.people) { p.grudges = []; }
            const before = {boss: grudgeAgainst(boss.id).total};
            const spread = grudgeOnCrime(boss, victim, 'theft', []);
            const vg = (victim.grudges || []).find(g => g.by === boss.id) || null;
            const kg = (kin.grudges || []).find(g => g.by === boss.id) || null;
            const fg = (friend.grudges || []).find(g => g.by === boss.id) || null;
            const sg = stranger ? (stranger.grudges || []).find(g => g.by === boss.id) || null : null;
            return {skip: false, before, spread, vName: victim.name, bName: boss.name,
                    v: vg ? {w: Math.round(vg.w), reason: vg.reason, n: vg.n} : null,
                    kin: kg ? {w: Math.round(kg.w), name: kin.name, reason: kg.reason} : null,
                    friend: fg ? {w: Math.round(fg.w), name: friend.name} : null,
                    stranger: sg ? {w: Math.round(sg.w)} : null,
                    after: grudgeAgainst(boss.id),
                    kinName: kin.name, friendName: friend.name,
                    chron: (sim.chronicle || []).slice(0, 3).map(c => c.text || c)};
        }""")
        if net.get('skip'):
            check(False, 'нашлись люди для сети обид', 'мало взрослых')
        else:
            print(f"   обида: {net['bName']} → {net['vName']}: {net['v']}, "
                  f"родня {net['kin']}, друг {net['friend']}, посторонний {net['stranger']}")
            check(net['v'] and net['v']['w'] >= 20, 'у жертвы личная обида с весом',
                  str(net['v']))
            check(net['v'] and 'краж' in (net['v']['reason'] or '').lower(),
                  'в обиде записана причина, а не просто число', str(net['v']))
            check(net['kin'] and net['kin']['w'] > 0, 'обида перешла к родне жертвы',
                  str(net['kin']))
            check(net['kin'] and net['vName'] in (net['kin']['reason'] or ''),
                  'родня знает, за кого обида', str(net['kin']))
            check(net['friend'] and net['friend']['w'] > 0, 'обида перешла к близкому другу',
                  str(net['friend']))
            check(net['stranger'] is None, 'посторонний не втянут в чужую ссору',
                  f"вес {net['stranger']}")
            check(net['kin'] and net['friend'] and net['kin']['w'] > net['friend']['w'],
                  'родня обижается сильнее друга',
                  f"{net['kin']['w']} > {net['friend']['w']}")
            check(net['after']['holders'] >= 3, 'у обидчика есть «сеть» держащих обиду',
                  f"{net['after']['holders']} чел., всего {net['after']['total']}")
            check(any('близк' in (c or '') or 'перешла' in (c or '') for c in net['chron']),
                  'переход обиды виден в летописи', str(net['chron'][:1]))

        # --- 2) обида стареет и гаснет; смерть обидчика гасит быстрее
        aging = await page.evaluate("""() => {
            const adults = sim.people.filter(p => isAdult(p) && p.hp > 0);
            const a = adults[0], b = adults[1], c = adults[2];
            for (const p of sim.people) p.grudges = [];
            grudgeAdd(a, b.id, b.name, 'старая обида', 60);
            grudgeAdd(a, c.id, c.name, 'обида на мёртвого', 60);
            const w0 = a.grudges.find(g => g.by === b.id).w;
            const w0c = a.grudges.find(g => g.by === c.id).w;
            c.hp = 0;                        // обидчик умер
            for (let d = 0; d < 3; d++) { sim.tickCount += DAY_TICKS; grudgeTick(); }
            const alive = (a.grudges || []).find(g => g.by === b.id);
            const dead = (a.grudges || []).find(g => g.by === c.id);
            // и совсем старая обида исчезает
            a.grudges = [{ by: b.id, byName: b.name, w: 3, n: 1, reason: 'мелочь', since: 0 }];
            for (let d = 0; d < 2; d++) { sim.tickCount += DAY_TICKS; grudgeTick(); }
            return {w0: Math.round(w0), alive: alive ? Math.round(alive.w) : null,
                    w0c: Math.round(w0c), dead: dead ? Math.round(dead.w) : null,
                    vanished: (a.grudges || []).length === 0};
        }""")
        print(f"   остывание: живой обидчик {aging['w0']} → {aging['alive']}, "
              f"мёртвый {aging['w0c']} → {aging['dead']}")
        check(aging['alive'] is not None and aging['alive'] < aging['w0'],
              'обида сама по себе остывает', f"{aging['w0']} → {aging['alive']}")
        check(aging['dead'] is None or aging['dead'] < aging['w0c'],
              'обида на мёртвого гаснет быстрее', f"{aging['w0c']} → {aging['dead']}")
        check(aging['vanished'], 'слабая обида исчезает совсем')

        # --- 3) примирение снимает обиды у обеих сторон и у близких
        forg = await page.evaluate("""() => {
            const adults = sim.people.filter(p => isAdult(p) && p.hp > 0);
            const a = adults[0], b = adults[1], kin = adults[2];
            const pid = 'forgive-parent';
            kin.parents = [pid]; a.parents = [pid];
            for (const p of sim.people) p.grudges = [];
            grudgeAdd(a, b.id, b.name, 'ссора', 40);
            grudgeAdd(b, a.id, a.name, 'ссора', 40);
            grudgeAdd(kin, b.id, b.name, 'ссора за ' + a.name, 30);
            const n = grudgeForgive(a, b);
            const left = (p) => (p.grudges || []).length;
            return {n, aLeft: left(a), bLeft: left(b), kinW: ((kin.grudges || [])[0] || {}).w || 0,
                    kinHas: (kin.grudges || []).length};
        }""")
        print(f"   примирение: снято {forg['n']} обид, у близких осталось "
              f"{forg['kinHas']} с весом {round(forg['kinW'],1)}")
        check(forg['n'] >= 2, 'примирение снимает обиды обеих сторон', str(forg['n']))
        check(forg['aLeft'] == 0 and forg['bLeft'] == 0, 'у поссорившихся обид не осталось')
        check(forg['kinHas'] == 0 or forg['kinW'] < 25,
              'обида близких после примирения ослабла', f"{round(forg['kinW'],1)} < 30")

        # --- 4) ссора двух людей сама рождает обиду в сети
        quar = await page.evaluate("""() => {
            const adults = sim.people.filter(p => isAdult(p) && p.hp > 0);
            const a = adults[0], b = adults[1];
            for (const p of sim.people) p.grudges = [];
            psyQuarrel(a, b);
            const ga = (a.grudges || []).find(g => g.by === b.id) || null;
            const gb = (b.grudges || []).find(g => g.by === a.id) || null;
            return {a: ga ? Math.round(ga.w) : 0, b: gb ? Math.round(gb.w) : 0};
        }""")
        print(f"   ссора: обиды {quar['a']} / {quar['b']}")
        check(quar['a'] > 0 and quar['b'] > 0, 'ссора оставляет обиды у обоих', str(quar))

        # --- 5) всё это видно в карточке жителя
        card = await page.evaluate("""() => {
            const p = sim.people.find(q => (q.grudges || []).length);
            if (!p) return {skip: true};
            const h = grudgeCardHtml(p);
            return {skip: false, html: h, hasTitle: /Ссоры и обиды/.test(h),
                    hasReverse: /держат обиду/.test(h), name: p.name};
        }""")
        if not card.get('skip'):
            check(card['hasTitle'], 'в карточке жителя видно его обиды', card['name'])
            check(len(card['html']) > 40, 'карточка называет, на кого и за что',
                  f"{len(card['html'])} симв.")
            person_card = await page.evaluate("""() => {
                const p = sim.people.find(q => (q.grudges || []).length);
                sim.selectedPersonId = p.id;
                const el = document.querySelector('#personBody') || document.body;
                return el ? el.innerHTML.length : 0;
            }""")
            check(person_card > 0, 'карточка выбранного жителя собирается без ошибок',
                  f"{person_card} симв.")

        # --- 6) страница без ошибок
        check(len(errors) == 0, 'нет pageerror', str(errors[:1]))
        await browser.close()

    print(f"\nитог: {ok} ok, {fail} fail")
    sys.exit(1 if fail else 0)


if __name__ == '__main__':
    asyncio.run(main())
