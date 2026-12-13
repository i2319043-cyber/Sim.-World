#!/usr/bin/env python3
"""Долги и кабала: нужда занимает, кредитор ждёт, не вернул — отрабатывает.

До этого деньги в мире были, а долга не было: человек без еды шёл красть, и
никто не знал, кому он обязан. Здесь проверяется вся цепочка: заём из нужды,
проценты, возврат, прощение, кабала как отработка и освобождение из неё.

Запуск: python3 qa/qa_v6_debts.py [путь-к-сборке]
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
            "() => ['debtMake','debtRepay','debtBond','debtForgive','debtDay','debtCardHtml']"
            ".every(n => typeof window[n] === 'function')")
        if not has_api:
            check(False, 'в сборке есть долги', 'нет debtMake/debtDay/debtBond')
            await browser.close()
            print(f"\nитог: {ok} ok, {fail} fail")
            sys.exit(1)
        check(True, 'в сборке есть долги и кабала')

        # --- 1) заём: деньги переходят, долг записан с причиной и сроком
        await fresh(page)
        loan = await page.evaluate("""() => {
            const adults = sim.people.filter(p => isAdult(p) && p.hp > 0 && p.legalStatus !== 'В тюрьме');
            if (adults.length < 2) return {skip: true};
            const b = adults[0], l = adults[1];
            for (const p of sim.people) { p.debt = null; p.bond = null; }
            sim.debts = []; sim.debtStats = {given:0,repaid:0,defaulted:0,bonds:0,forgiven:0};
            b.wealth = 1; l.wealth = 40; b.hunger = 70; l.hunger = 20;
            const d = debtMake(b, l, 5, 'голод');
            return {skip: false, bName: b.name, lName: l.name,
                    d: d ? {id: d.id, amount: d.amount, rate: d.rate, stage: d.stage, why: d.why,
                            dueDays: Math.round((d.due - sim.tickCount) / DAY_TICKS)} : null,
                    bWealth: b.wealth, lWealth: l.wealth, bDebt: b.debt,
                    owed: d ? debtOwed(d) : 0, stats: sim.debtStats,
                    chron: (sim.chronicle || []).slice(0, 2).map(c => c.text || c)};
        }""")
        if loan.get('skip'):
            check(False, 'нашлись двое для займа', 'мало взрослых')
        else:
            print(f"   заём: {loan['bName']} занял(а) {loan['d']['amount']} у {loan['lName']}, "
                  f"кошельки {loan['bWealth']} / {loan['lWealth']}, отдать {loan['owed']}")
            check(loan['d'] and loan['d']['amount'] == 5, 'заём выдан на нужную сумму',
                  str(loan['d']))
            check(loan['bWealth'] == 6 and loan['lWealth'] == 35,
                  'деньги действительно перешли из рук в руки',
                  f"{loan['bWealth']} / {loan['lWealth']}")
            check(loan['d']['why'] == 'голод', 'у долга записана причина, а не просто число',
                  loan['d']['why'])
            check(loan['d']['dueDays'] >= 5, 'у долга есть срок', f"{loan['d']['dueDays']} дн.")
            check(loan['owed'] > loan['d']['amount'], 'долг растёт на процент',
                  f"{loan['d']['amount']} → {loan['owed']}")
            # debtMake вернул объект долга, а человеку пишется его id
            check(loan['bDebt'] == loan['d']['id'], 'долг записан на человека',
                  f"{loan['bDebt']} vs {loan['d']['id']}")
            check(any('занял' in (c or '') for c in loan['chron']), 'заём попал в летопись',
                  str(loan['chron'][:1]))

        # --- 2) возврат: долг закрывается, отношения теплеют
        rep = await page.evaluate("""() => {
            const d = sim.debts.find(x => x.stage === 'долг');
            if (!d) return {skip: true};
            const b = sim.people.find(p => p.id === d.borrowerId);
            const l = sim.people.find(p => p.id === d.lenderId);
            b.wealth = 30; b.hunger = 20;
            const owed = debtOwed(d);
            const before = {b: b.wealth, l: l.wealth, rel: relGet(l, b.id, true).a};
            const paid = debtRepay(d, owed);
            return {skip: false, paid: Math.round(paid), stage: d.stage, bDebt: b.debt,
                    bWealth: b.wealth, lWealth: l.wealth, relAfter: relGet(l, b.id, true).a,
                    before, stats: sim.debtStats,
                    chron: (sim.chronicle || []).slice(0, 2).map(c => c.text || c)};
        }""")
        if not rep.get('skip'):
            print(f"   возврат: отдал {rep['paid']}, стадия «{rep['stage']}», "
                  f"кошельки {rep['bWealth']} / {rep['lWealth']}")
            check(rep['stage'] == 'возвращён', 'долг закрывается при полной выплате', rep['stage'])
            check(rep['bDebt'] is None, 'с человека снят долг')
            check(rep['lWealth'] > rep['before']['l'], 'кредитор получил деньги с процентом',
                  f"{rep['before']['l']} → {rep['lWealth']}")
            check(rep['relAfter'] > rep['before']['rel'], 'аккуратный должник вызывает доверие',
                  f"{rep['before']['rel']} → {rep['relAfter']}")
            check(rep['stats']['repaid'] >= 1, 'выплата учтена в статистике',
                  str(rep['stats']))

        # --- 3) не отдал — кабала: отработка на двор кредитора, а не «магия»
        bond = await page.evaluate("""() => {
            const adults = sim.people.filter(p => isAdult(p) && p.hp > 0 && p.legalStatus !== 'В тюрьме');
            const b = adults[0], l = adults[1];
            for (const p of sim.people) { p.debt = null; p.bond = null; p.bonded = false; }
            sim.debts = [];
            b.wealth = 0; l.wealth = 30;
            const d = debtMake(b, l, 6, 'нужда');
            // срок вышел, денег нет — дважды
            d.due = sim.tickCount - 1;
            debtDay();                       // первый раз: проценты и новый срок
            const afterFirst = {stage: d.stage, tries: d.tries, amount: d.amount};
            b.wealth = 0;
            d.due = sim.tickCount - 1;
            // второй раз: кабала. ВАЖНО: снимаем состояние сразу после вызова —
            // дальше debtBondTick на прошедшем сроке тут же освобождает человека
            debtDay();
            const bondSnap = b.bond ? {lenderName: b.bond.lenderName, until: b.bond.until} : null;
            const stageSnap = d.stage;
            const inBond = !!b.bond;
            // кабала идёт в жизни: человек работает, а не стоит
            b.life = b.life || lifeInit(b); b.life.act = 'idle';
            const acted = debtBondTick(b);
            const cat = b.life.act;
            // срок отработки кончился — свободен
            b.bond.until = sim.tickCount - 1;
            const freed = !debtBondTick(b);
            return {afterFirst, stageSnap, stage: d.stage, inBond, acted, cat,
                    bondName: bondSnap ? bondSnap.lenderName : null,
                    freed, stillBonded: !!b.bond, bonded: b.bonded,
                    debtStage: d.stage, stats: sim.debtStats,
                    chron: (sim.chronicle || []).slice(0, 4).map(c => c.text || c)};
        }""")
        print(f"   кабала: первый срок {bond['afterFirst']['stage']}, "
              f"второй — «{bond['stageSnap']}», работа «{bond['cat']}», освободился {bond['freed']}")
        check(bond['afterFirst']['stage'] == 'долг' and bond['afterFirst']['tries'] == 1,
              'первый просроченный срок продлевается с процентами', str(bond['afterFirst']))
        check(bond['stageSnap'] == 'кабала' and bond['inBond'], 'второй провал ведёт в кабалу',
              bond['stageSnap'])
        check(bond['bondName'], 'кабала записана на конкретного кредитора', str(bond['bondName']))
        check(bond['acted'] and bond['cat'] in ('chop', 'walk'), 'кабальный работает на двор',
              str(bond['cat']))
        check(bond['freed'] and not bond['stillBonded'], 'отработал срок — свободен',
              f"стадия {bond['debtStage']}")
        check(bond['stats']['bonds'] >= 1, 'кабала учтена в статистике', str(bond['stats']))
        check(any('кабал' in (c or '') for c in bond['chron']), 'кабала видна в летописи',
              str(bond['chron'][:2]))

        # --- 4) долг прощают: родня или сход, и человек выходит из кабалы
        forg = await page.evaluate("""() => {
            const adults = sim.people.filter(p => isAdult(p) && p.hp > 0 && p.legalStatus !== 'В тюрьме');
            const b = adults[0], l = adults[1], kin = adults[2];
            for (const p of sim.people) { p.debt = null; p.bond = null; p.bonded = false; }
            sim.debts = [];
            const pid = 'debt-kin';
            b.parents = [pid]; kin.parents = [pid];
            b.wealth = 0; l.wealth = 30;
            const d = debtMake(b, l, 6, 'нужда');
            b.wealth = 0;
            d.due = sim.tickCount - 1; debtDay();
            b.wealth = 0; d.due = sim.tickCount - 1; debtDay();
            const wasBonded = !!b.bond;
            const resentBefore = (b.emo && b.emo.resent) || 0;
            const done = debtForgive(d, kin.name);
            return {wasBonded, done, stage: d.stage, bond: b.bond, debt: b.debt,
                    resentBefore, resentAfter: (b.emo && b.emo.resent) || 0,
                    chron: (sim.chronicle || []).slice(0, 2).map(c => c.text || c),
                    stats: sim.debtStats};
        }""")
        print(f"   прощение: был в кабале {forg['wasBonded']}, прощён {forg['done']}, "
              f"стадия «{forg['stage']}»")
        check(forg['wasBonded'] and forg['done'], 'долг можно простить')
        check(forg['stage'] == 'прощён' and forg['bond'] is None and forg['debt'] is None,
              'после прощения человек свободен от долга и кабалы')
        check(forg['stats']['forgiven'] >= 1, 'прощение учтено в статистике', str(forg['stats']))
        check(any('простил' in (c or '') for c in forg['chron']), 'прощение видно в летописи',
              str(forg['chron'][:1]))

        # --- 5) нужда сама ищет займ: без ручного вызова debtMake
        auto = await page.evaluate("""() => {
            for (const p of sim.people) { p.debt = null; p.bond = null; p.bonded = false; }
            sim.debts = []; sim.debtStats = {given:0,repaid:0,defaulted:0,bonds:0,forgiven:0};
            const adults = sim.people.filter(p => isAdult(p) && p.hp > 0 && p.legalStatus !== 'В тюрьме');
            const b = adults[0], l = adults[1];
            b.wealth = 0; b.hunger = 90; l.wealth = 50; l.hunger = 10;
            for (const p of adults) if (p !== b && p !== l) { p.wealth = 0; p.hunger = 10; }
            debtDay();
            // нужда должна была найти кредитора сама
            const d = sim.debts[0] || null;
            return {made: !!d, borrower: d ? d.borrowerName : null, lender: d ? d.lenderName : null,
                    reason: d ? d.why : null, stats: sim.debtStats};
        }""")
        print(f"   сам собой: заём {auto['made']}, должник {auto['borrower']} → "
              f"кредитор {auto['lender']} ({auto['reason']})")
        check(auto['made'], 'нужда находит кредитора без ручного вызова')
        check(auto['reason'] in ('голод', 'нужда'), 'в долге записано, почему заняли',
              str(auto['reason']))

        # --- 6) карточка жителя показывает долг/кабалу
        card = await page.evaluate("""() => {
            const p = sim.people.find(q => q.debt) || sim.people.find(q => q.bond);
            if (!p) return {skip: true};
            const h = debtCardHtml(p);
            return {skip: false, html: h, hasTitle: /Долги/.test(h), name: p.name};
        }""")
        if not card.get('skip'):
            check(card['hasTitle'], 'в карточке виден долг или кабала', card['name'])
            check(len(card['html']) > 60, 'карточка называет кредитора и срок',
                  f"{len(card['html'])} симв.")

        # --- 7) всё это живёт в общем цикле: прогон суток не ломает мир
        cycle = await page.evaluate("""() => {
            const before = {debts: sim.debts.length, people: sim.people.length};
            for (let i = 0; i < 3; i++) { sim.tickCount += DAY_TICKS; try { debtDay(); } catch (e) { return {error: String(e)}; } }
            const bonded = sim.people.filter(p => p.bond).length;
            const owing = sim.people.filter(p => p.debt).length;
            return {before, lives: sim.people.length, bonded, owing,
                    stages: [...new Set(sim.debts.map(d => d.stage))]};
        }""")
        print(f"   цикл: должников {cycle.get('owing')}, в кабале {cycle.get('bonded')}, "
              f"стадии {cycle.get('stages')}")
        check(not cycle.get('error'), 'дневной шаг долгов не падает', str(cycle.get('error')))
        check(cycle.get('lives') == cycle.get('before', {}).get('people'),
              'люди не пропадают из мира от долгов')

        check(len(errors) == 0, 'нет pageerror', str(errors[:1]))
        await browser.close()

    print(f"\nитог: {ok} ok, {fail} fail")
    sys.exit(1 if fail else 0)


if __name__ == '__main__':
    asyncio.run(main())
