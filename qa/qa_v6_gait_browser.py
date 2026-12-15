#!/usr/bin/env python3
"""Exercise the real renderer after simultaneous reversals, including more than 3 actors."""
import asyncio, tempfile, os
from pathlib import Path
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent.parent
html = (ROOT / 'evolution_sim_v6.html').read_text(encoding='utf-8')
anchor = '        return {\n            init, frame, rebuild, setEnabled,'
assert html.count(anchor) == 1
html = html.replace(anchor, '''        window.__gaitQA = { V, personGait, animalGait, syncPeople, syncAnimals,
            personAppearanceKey, animalKey, personCellCache, animalCellCache };
''' + anchor)
fd, filename = tempfile.mkstemp(suffix='.html')
os.close(fd)
Path(filename).write_text(html, encoding='utf-8')

async def main():
    async with async_playwright() as pw:
        b = await pw.chromium.launch(args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
        pg = await b.new_page(viewport={'width': 1280, 'height': 800})
        errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        await pg.goto(Path(filename).as_uri()); await pg.wait_for_timeout(1000)
        await pg.click('#ssBtnNew'); await pg.wait_for_timeout(250)
        await pg.evaluate("() => { Start.cfg().seedText='777'; Start.show('setup'); }")
        await pg.click('#ssBtnStart'); await pg.wait_for_timeout(2000)
        print('load:', await pg.evaluate('() => ({p:__gaitQA.V.paintedPeopleLoading,a:__gaitQA.V.paintedAnimalsLoading,pc:Object.keys(__gaitQA.V.paintedPeople||{}).length,ac:Object.keys(__gaitQA.V.paintedAnimals||{}).length,errs:typeof __PAINTED_PEOPLE})'))
        await pg.wait_for_function('!__gaitQA.V.paintedPeopleLoading && !__gaitQA.V.paintedAnimalsLoading', timeout=45000, polling=500)
        result = await pg.evaluate('''() => {
            const q = __gaitQA, az = q.V.cam.az;
            const people = sim.people.slice(0, 16), animals = gfx.wild.filter(w => !w.gone && ['deer','boar','rabbit','wolf','fox'].includes(w.kind)).slice(0, 16);
            sim.paused = false;
            function move(sgn) {
                for (const o of [...people, ...animals]) { o.x += Math.cos(az)*sgn*3; o.y -= Math.sin(az)*sgn*3; }
                q.personGait(1); q.animalGait(1); q.syncPeople(performance.now()); q.syncAnimals(performance.now());
                return {
                    peopleFaces: people.filter(p => p._g.dir === 'side' && p._g.face === sgn).length,
                    animalFaces: animals.filter(w => w._g.dispFace === sgn).length,
                    peopleFresh: people.filter(p => q.V.people.get(p.id).key === q.personAppearanceKey(p,p._g,isAdult(p),!!sim.war?.active,sim.weaponTech?.level || 1)).length,
                    animalsFresh: animals.filter(w => q.V.animals.get(w.id).key === q.animalKey(w)).length
                };
            }
            const right = move(1), left = move(-1);
            function depth(sgn) {
                for (const w of animals) { w.x += Math.sin(az)*sgn*4; w.y += Math.cos(az)*sgn*4; }
                q.animalGait(1); q.syncAnimals(performance.now());
                const dir = sgn > 0 ? 'front' : 'back';
                return animals.filter(w => {
                    const rec = q.V.animals.get(w.id);
                    const pixels = rec.q.getImageData(0,0,128,80).data;
                    let opaque = false; for (let i=3;i<pixels.length;i+=4) if (pixels[i]>0) {opaque=true;break;}
                    return w._g.dir === dir && rec.key.includes('_' + dir + '_') && opaque;
                }).length;
            }
            const front = depth(1), back = depth(-1);
            return {people:people.length, animals:animals.length, right, left, front, back, pc:q.personCellCache.size, ac:q.animalCellCache.size};
        }''')
        print(result)
        assert result['people'] >= 10 and result['animals'] >= 4, 'not enough simultaneous actors'
        for turn in ('right', 'left'):
            r = result[turn]
            assert r['peopleFaces'] == result['people'] and r['peopleFresh'] == result['people'], turn + ' people stale/wrong'
            assert r['animalFaces'] == result['animals'] and r['animalsFresh'] == result['animals'], turn + ' animals stale/wrong'
        assert result['front'] == result['animals'] and result['back'] == result['animals'], 'depth views missing'
        assert result['pc'] > 0 and result['ac'] > 0, 'painted cells not cached'
        assert not errs, errs
        print('browser gait: passed')
        await b.close()

try:
    asyncio.run(main())
finally:
    os.unlink(filename)
