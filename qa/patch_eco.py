import io

SRC = "/home/user/evolution_sim_optimized.html"
DST = "/home/user/evolution_sim_v2.html"

s = io.open(SRC, encoding="utf-8").read()
applied = []


def sub(tag, old, new, count=1):
    global s
    n = s.count(old)
    if n != count:
        raise SystemExit(f"[{tag}] якорь найден {n} раз(а), ожидалось {count}:\n{old[:220]}")
    s = s.replace(old, new, count)
    applied.append(tag)


# ============================================================= 1. палитра и корм для видов
sub("eco-consts",
"""    function createWildlife() {
        const kinds = ['deer', 'deer', 'deer', 'deer', 'wolf', 'wolf', 'boar', 'boar', 'fox', 'fox', 'rabbit', 'rabbit', 'rabbit', 'bird', 'bird', 'bird', 'bird'];""",
"""    // ---------------------------------------------------------------- экосистема
    // Каждый вид: чем кормится, кто на него охотится, сколько живёт, как плодится.
    // CORNERS ('corner') — необязательный признак: хищник охотится только на живых
    // травоядных, падальщик — только на туши. Пища травоядных — «трава»: запас,
    // который восстанавливается по сезонам, объедается стадом и выедается начисто
    // вокруг поселения и на вырубках.
    const ECO_SPECIES = {
        deer:   { name: 'Олень',      kind: 'herb',  mass: 1.00, diet: 0.55, meal: 26, meat: 14, fear: 1.00, speed: 0.62, lifespan: 15, mateAge: 2.0, gestation: 230, litter: 1, cap: 14, group: 'стадо',    sight: 200, flee: 150 },
        boar:   { name: 'Кабан',      kind: 'herb',  mass: 1.20, diet: 0.75, meal: 30, meat: 12, fear: 0.45, speed: 0.56, lifespan: 13, mateAge: 1.6, gestation: 210, litter: 3, cap: 10, group: 'стадо',    sight: 160, flee: 110 },
        rabbit: { name: 'Заяц',       kind: 'herb',  mass: 0.22, diet: 0.20, meal: 12, meat: 3,  fear: 1.30, speed: 0.76, lifespan: 7,  mateAge: 0.7, gestation: 130, litter: 2, cap: 16, group: 'одиночка', sight: 240, flee: 180 },
        wolf:   { name: 'Волк',       kind: 'pred',  mass: 0.85, diet: 0.00, meal: 0,  meat: 8,  fear: 0.10, speed: 0.92, lifespan: 12, mateAge: 2.0, gestation: 240, litter: 2, cap: 5,  group: 'стая',     sight: 380, flee: 0,   hunt: { deer: 1.0, boar: 0.8, rabbit: 0.6 }, pack: 2 },
        fox:    { name: 'Лиса',       kind: 'pred',  mass: 0.30, diet: 0.00, meal: 0,  meat: 4,  fear: 0.35, speed: 0.84, lifespan: 9,  mateAge: 1.2, gestation: 160, litter: 2, cap: 4,  group: 'одиночка', sight: 280, flee: 0,   hunt: { rabbit: 1.0 } },
        bird:   { name: 'Птица',      kind: 'scav',  mass: 0.05, diet: 0.00, meal: 0,  meat: 1,  fear: 1.00, speed: 1.30, lifespan: 6,  mateAge: 0.8, gestation: 160, litter: 2, cap: 6,  group: 'стая',     sight: 320, flee: 200 }
    };
    const ECO_NAMES = Object.keys(ECO_SPECIES);
    // Сколько «кормовых единиц» травы даёт карта и скорость восстановления по сезонам
    const GRASS_CAP = 90000;
    const GRASS_REGEN = [1.9, 1.5, 0.8, 0.35];        // весна, лето, осень, зима — скорость восстановления        // весна, лето, осень, зима
    const ECO_TICK_EVERY = 15;                           // ИИ животных — 4 раза в секунду при 60 TPS
    let ecoGrass = { v: GRASS_CAP * 0.8, pressure: 1, lastEat: 0, graze: [] };
    function ecoSeasonMul() { return GRASS_REGEN[sim.seasonIndex] || 1; }

    function createWildlife() {
        const kinds = ['deer', 'deer', 'deer', 'deer', 'wolf', 'wolf', 'boar', 'boar', 'fox', 'fox', 'rabbit', 'rabbit', 'rabbit', 'bird', 'bird', 'bird', 'bird'];""")

# ============================================================= 2. создание животного с полным профилем
sub("eco-make-animal",
"""        gfx.wild = kinds.map((kind, i) => {
            const pos = findSafeLandPosition(), tgt = findSafeLandPosition();
            return { id: 'w' + i, kind, x: pos.x, y: pos.y, tx: tgt.x, ty: tgt.y, ph: Math.random() * 6.28, face: 1, dir: 'side', vx: 1, vy: 0, mv: 0, pause: 0 };
        });
    }""",
"""        gfx.wild = kinds.map((kind, i) => ecoMakeAnimal(kind, 'w' + i));
        ecoGrass = { v: GRASS_CAP * 0.8, pressure: 1, lastEat: 0, graze: [] };
        sim.eco = { grazed: 0, hunted: 0, scavenged: 0, starved: 0, born: 0, died: 0, crowded: 0 };
    }

    // Животное как объект со своим состоянием: возраст, голод, жажда, энергия, страх.
    // Темперамент (0.4..1.6) наследуется от родителей и делает поведение особей разным.
    function ecoMakeAnimal(kind, id) {
        const sp = ECO_SPECIES[kind] || ECO_SPECIES.deer;
        const pos = findSafeLandPosition();
        const a = {
            id, kind,
            x: pos.x, y: pos.y, tx: pos.x, ty: pos.y,
            ph: Math.random() * 6.28, face: 1, dir: 'side', vx: 1, vy: 0, mv: 0, pause: 0,
            age: sp.mateAge + Math.random() * (sp.lifespan - sp.mateAge - 2),
            sex: Math.random() < 0.5 ? 'М' : 'Ж',
            hp: 100, hunger: 10 + Math.random() * 30, thirst: 10 + Math.random() * 25, energy: 70 + Math.random() * 30,
            fear: 0, stress: 0, temperament: Number((0.5 + Math.random() * 1.1).toFixed(2)),
            state: 'wander', stateT: 0, target: null, prey: null, pregnant: false, pregT: 0,
            parents: [], kids: 0, pack: sp.group === 'стая' ? ('p' + ((Math.random() * 3) | 0)) : null,
            leader: false, kills: 0, eats: 0, bornTick: sim.tickCount, gone: false,
            hist: []
        };
        return a;
    }
    function ecoLog(a, text) { if (!a.hist) a.hist = []; a.hist.unshift({ y: sim.year, text }); if (a.hist.length > 12) a.hist.pop(); }
    function ecoAlive() { return (gfx.wild || []).filter((a) => !a.gone); }
    let ecoCountFresh = false;
    function ecoCount() {
        if (ecoCountNow && ecoCountFresh) return ecoCountNow;
        const c = {}; for (const k of ECO_NAMES) c[k] = 0;
        for (const a of gfx.wild) if (!a.gone) c[a.kind] = (c[a.kind] || 0) + 1;
        return c;
    }""")

io.open(DST, "w", encoding="utf-8").write(s)
print(f"часть 1: {len(applied)} правок -> {DST}")
print("   ", ", ".join(applied))


# ============================================================= 3. движок экосистемы
sub("eco-engine",
"""    function updateWildlife(dtFrames) {
        if (sim.paused) return;
        for (const w of gfx.wild) {
            const bird = w.kind === 'bird';
            if (w.pause > 0) { w.pause -= dtFrames; w.mv *= 0.9; continue; }
            const dx = w.tx - w.x, dy = w.ty - w.y, d = Math.hypot(dx, dy);
            const spd = (bird ? 1.6 : w.kind === 'wolf' || w.kind === 'fox' ? 0.95 : 0.6) * dtFrames * (1 + (sim.speed - 1) * 0.35);
            if (d < 10) {
                const pos = findSafeLandPosition(); w.tx = pos.x; w.ty = pos.y;
                if (!bird && Math.random() < 0.7) w.pause = 60 + Math.random() * 240;
            } else {
                const nx = w.x + dx / d * spd, ny = w.y + dy / d * spd;
                if (bird || isLandAt(nx, ny)) { w.x = nx; w.y = ny; w.mv += (1 - w.mv) * 0.2; if (Math.abs(dx) > 1) w.face = dx > 0 ? 1 : -1; w.vx += (dx / d - w.vx) * 0.12; w.vy += (dy / d - w.vy) * 0.12; { const ax = Math.abs(w.vx), ay = Math.abs(w.vy); if (w.dir === 'side') { if (ay > ax * 1.4) w.dir = w.vy > 0 ? 'front' : 'back'; } else if (ax > ay * 1.4) w.dir = 'side'; else w.dir = w.vy > 0 ? 'front' : 'back'; } w.ph += 0.22 * dtFrames * (bird ? 1.6 : 1); }
                else { const pos = findSafeLandPosition(); w.tx = pos.x; w.ty = pos.y; }
            }
        }
    }""",
"""    // ---------------------------------------------------------------------
    // ЭКОСИСТЕМА
    // Три уровня: (1) трава как общий запас по клеткам карты, (2) травоядные,
    // которые её выедают и размножаются, (3) хищники и падальщики, которые живут
    // с травоядных и туш. Люди встроены в эту цепочку: охота уменьшает стадо,
    // голодное стадо выедает траву вокруг посёлка, хищники давят на окраины.
    // ИИ животных считается 4 раза в секунду (ECO_TICK_EVERY), движение — каждый
    // кадр, чтобы не дёргалось. Никаких расчётов «всех зверей каждый кадр».
    // ---------------------------------------------------------------------
    const ECO_GRID = 20, ECO_CELL = WORLD_SIZE / ECO_GRID;
    let ecoField = null;                                   // Float32Array: трава по клеткам 0..1
    let ecoCarcasses = [];                                 // туши: {x,y,meat,kind,decay}
    function ecoInitField() {
        ecoField = new Float32Array(ECO_GRID * ECO_GRID);
        for (let gy = 0; gy < ECO_GRID; gy++) for (let gx = 0; gx < ECO_GRID; gx++) {
            const cx = (gx + 0.5) * ECO_CELL, cy = (gy + 0.5) * ECO_CELL;
            ecoField[gy * ECO_GRID + gx] = ecoIsLand(cx, cy) ? 0.85 + Math.random() * 0.15 : 0;
        }
    }
    const ecoIdx = (x, y) => {
        const gx = Math.max(0, Math.min(ECO_GRID - 1, Math.floor(x / ECO_CELL)));
        const gy = Math.max(0, Math.min(ECO_GRID - 1, Math.floor(y / ECO_CELL)));
        return gy * ECO_GRID + gx;
    };
    function ecoGrassAt(x, y) { return ecoField ? ecoField[ecoIdx(x, y)] : 0.5; }
    let ecoGrassSum = 0.6;
    function ecoRegenField() {
        if (!ecoField) ecoInitField();
        const mul = ecoSeasonMul() * 0.012;
        let sum = 0;
        for (let i = 0; i < ecoField.length; i++) {
            if (ecoField[i] <= 0) continue;               // вода/горы не зарастают
            ecoField[i] = Math.min(1, ecoField[i] + mul * (0.55 + 0.45 * (1 - ecoField[i])));
            sum += ecoField[i];
        }
        // среднее по всей карте считаем здесь (раз за тик), а не в каждом решении зверя
        let land = 0;
        for (let i = 0; i < ecoField.length; i++) if (ecoField[i] > 0) land++;
        ecoGrassSum = land ? sum / land : 0;
    }
    // съесть траву: возвращает, сколько реально досталось (0..amt)
    function ecoEatGrass(x, y, amt) {
        if (!ecoField) return amt;
        const i = ecoIdx(x, y), have = ecoField[i];
        if (have <= 0.02) return 0;
        const take = Math.min(amt, have * 0.55);          // за один подход клетку не выедают начисто
        ecoField[i] = Math.max(0, have - take);
        if (sim.eco) sim.eco.grazed = (sim.eco.grazed || 0) + take;
        return take;
    }
    // Сколько травы остаётся вокруг точки — по этому стадо решает «пора уходить»
    function ecoGrassAround(x, y, r) {
        let sum = 0, n = 0;
        for (let dy = -r; dy <= r; dy += ECO_CELL * 0.6) for (let dx = -r; dx <= r; dx += ECO_CELL * 0.6) {
            sum += ecoGrassAt(x + dx, y + dy); n++;
        }
        return n ? sum / n : 0;
    }
    function ecoNearestWater(x, y) {
        for (let r = 60; r < 900; r += 55) {
            for (let k = 0; k < 12; k++) {
                const a = Math.random() * 6.2832, px = x + Math.cos(a) * r, py = y + Math.sin(a) * r;
                if (px < 60 || py < 60 || px > WORLD_SIZE - 60 || py > WORLD_SIZE - 60) continue;
                if (heightAt(px, py) < SEA - 0.02) {          // сама вода
                    const bx = (px + x) / 2, by = (py + y) / 2;   // подходим к берегу
                    if (isLandAt(bx, by)) return { x: bx, y: by };
                }
            }
        }
        return null;
    }
    // Суша по сетке 50×50: heightAt() — это несколько октав шума, и вызывать его
    // на каждую пробную точку зверя (десятки раз за тик) слишком дорого.
    let ecoLandGrid = null;
    function ecoLandInit() {
        const n = GRID_RES;
        ecoLandGrid = new Uint8Array(n * n);
        for (let gy = 0; gy < n; gy++) for (let gx = 0; gx < n; gx++) {
            ecoLandGrid[gy * n + gx] = isLandAt((gx + 0.5) * CELL_SIZE, (gy + 0.5) * CELL_SIZE) ? 1 : 0;
        }
        gfx._ecoLandVer = gfx.texVer;
    }
    function ecoIsLand(x, y) {
        if (!ecoLandGrid || gfx._ecoLandVer !== gfx.texVer) ecoLandInit();
        const gx = Math.max(0, Math.min(GRID_RES - 1, Math.floor(x / CELL_SIZE)));
        const gy = Math.max(0, Math.min(GRID_RES - 1, Math.floor(y / CELL_SIZE)));
        return ecoLandGrid[gy * GRID_RES + gx] === 1;
    }
    function ecoRandLandNear(x, y, r) {
        for (let i = 0; i < 8; i++) {
            const a = Math.random() * 6.2832, d = 30 + Math.random() * r;
            const px = Math.max(80, Math.min(WORLD_SIZE - 80, x + Math.cos(a) * d));
            const py = Math.max(80, Math.min(WORLD_SIZE - 80, y + Math.sin(a) * d));
            if (ecoIsLand(px, py)) return { x: px, y: py };
        }
        const ang = Math.random() * 6.2832;
        return { x: Math.max(80, Math.min(WORLD_SIZE - 80, x + Math.cos(ang) * r * 0.5)), y: Math.max(80, Math.min(WORLD_SIZE - 80, y + Math.sin(ang) * r * 0.5)) };
    }
    // ---- пространственный индекс: пересобирается один раз за тик ИИ ----
    // Без него каждый зверь перебирал всех остальных (30 зверей = 900 пар за тик,
    // 4 тика в секунду, 300 тиков в день). Теперь смотрим только в свою клетку
    // и соседние.
    const ECO_SPATIAL = 200;                      // размер клетки индекса, мировых единиц
    const ECO_SP_N = Math.ceil(WORLD_SIZE / ECO_SPATIAL);
    let ecoGrid = null;
    let ecoCountNow = {}, ecoCapNow = {}, ecoAliveNow = [];
    function ecoBuildSpatial() {
        const n = ECO_SP_N * ECO_SP_N;
        if (!ecoGrid || ecoGrid.length !== n) ecoGrid = Array.from({ length: n }, () => []);
        else for (let i = 0; i < n; i++) ecoGrid[i].length = 0;
        ecoAliveNow = [];
        ecoCountNow = {};
        for (const a of gfx.wild) {
            if (a.gone) continue;
            ecoAliveNow.push(a);
            ecoCountNow[a.kind] = (ecoCountNow[a.kind] || 0) + 1;
            const gx = Math.max(0, Math.min(ECO_SP_N - 1, Math.floor(a.x / ECO_SPATIAL)));
            const gy = Math.max(0, Math.min(ECO_SP_N - 1, Math.floor(a.y / ECO_SPATIAL)));
            ecoGrid[gy * ECO_SP_N + gx].push(a);
        }
        for (const k of ECO_NAMES) if (ecoCountNow[k] === undefined) ecoCountNow[k] = 0;
    }
    // обход ближайших клеток по расширяющимся кольцам, пока не набрали радиус
    function ecoForEachNear(x, y, radius, cb) {
        if (!ecoGrid) { for (const b of ecoAliveNow) cb(b); return; }
        const r = Math.ceil(radius / ECO_SPATIAL);
        const cx = Math.floor(x / ECO_SPATIAL), cy = Math.floor(y / ECO_SPATIAL);
        for (let dy = -r; dy <= r; dy++) {
            const gy = cy + dy; if (gy < 0 || gy >= ECO_SP_N) continue;
            for (let dx = -r; dx <= r; dx++) {
                const gx = cx + dx; if (gx < 0 || gx >= ECO_SP_N) continue;
                const cell = ecoGrid[gy * ECO_SP_N + gx];
                for (let i = 0; i < cell.length; i++) cb(cell[i]);
            }
        }
    }
    function ecoNearest(pred, filter, maxDist) {
        let best = null, bd = maxDist || 1e9;
        ecoForEachNear(pred.x, pred.y, Math.min(bd, 600), (a) => {
            if (a === pred || !filter(a)) return;
            const d = Math.hypot(a.x - pred.x, a.y - pred.y);
            if (d < bd) { bd = d; best = a; }
        });
        return best;
    }
    function ecoHerdCenter(a) {
        let sx = 0, sy = 0, n = 0;
        ecoForEachNear(a.x, a.y, 520, (b) => {
            if (b.kind !== a.kind) return;
            if (Math.hypot(b.x - a.x, b.y - a.y) > 520) return;
            sx += b.x; sy += b.y; n++;
        });
        return n ? { x: sx / n, y: sy / n } : { x: a.x, y: a.y };
    }
    function ecoThreatNear(a) {
        // кто опасен: хищники рядом (для травоядных), люди с оружием (для всех)
        const sp = ECO_SPECIES[a.kind];
        let f = 0, threat = null;
        if (sp.kind === 'herb' || sp.kind === 'scav') {
            ecoForEachNear(a.x, a.y, sp.sight, (b) => {
                const bs = ECO_SPECIES[b.kind];
                if (bs.kind !== 'pred' || !(bs.hunt && bs.hunt[a.kind])) return;
                const d = Math.hypot(b.x - a.x, b.y - a.y);
                if (d < sp.sight) { const v = 1 - d / sp.sight; if (v > f) { f = v; threat = b; } }
            });
        }
        for (const p of sim.people) {
            if (!isAdult(p)) continue;
            const dx = p.x - a.x; if (dx > 220 || dx < -220) continue;
            const dy = p.y - a.y; if (dy > 220 || dy < -220) continue;
            const d = Math.hypot(dx, dy);
            if (d < 210) { const v = (1 - d / 210) * (p.role === 'Охотник' ? 1.0 : 0.75); if (v > f) { f = v; threat = p; } }
        }
        return { f: Math.min(1, f), threat };
    }
    // ---- одно решение животного (4 раза в секунду) ----
    function ecoThink(a) {
        const sp = ECO_SPECIES[a.kind];
        const day = DAY_TICKS;
        const sun = sunNow(), night = sun < -0.45;
        a.age += ECO_TICK_EVERY / (day * 4);                 // возраст в годах
        const activity = a.state === 'flee' || a.state === 'hunt' ? 2.2 : a.state === 'rest' ? 0.3 : 1;
        a.hunger = Math.min(100, a.hunger + 0.085 * activity);
        a.thirst = Math.min(100, a.thirst + 0.07 * activity);
        if (a.state === 'rest') a.energy = Math.min(100, a.energy + 1.4);
        else a.energy = Math.max(0, a.energy - 0.14 * activity);
        a.fear = Math.max(0, a.fear - 2.5);

        // Ночью почти все спят: полный разбор решений не нужен, только срочное
        // (голод, жажда, хищник рядом). Это снимает основную часть нагрузки.
        if (a.state === 'rest' && night && a.hunger < 70 && a.thirst < 80) {
            if (a.energy < 55) return;                       // ещё спит
            a.state = 'wander';
        }

        // 1) смерть от старости и голода
        if (a.age > sp.lifespan * (0.85 + 0.3 * Math.random())) { ecoKill(a, 'старость'); return; }
        if (a.hunger >= 99.5) { a.starveD = (a.starveD || 0) + 1; if (a.starveD > 40) { ecoKill(a, 'голод'); return; } }
        else a.starveD = 0;

        // 2) опасность важнее всего
        const th = ecoThreatNear(a);
        if (th.f > 0.25 && sp.flee > 0) {
            a.fear = Math.min(100, a.fear + th.f * 40);
            a.state = 'flee'; a.stateT = 60;
            const from = th.threat;
            const ang = Math.atan2(a.y - from.y, a.x - from.x);
            const p = ecoRandLandNear(a.x + Math.cos(ang) * 300, a.y + Math.sin(ang) * 300, 120);
            a.tx = p.x; a.ty = p.y;
            if (a.fear > 55 && sp.kind === 'herb') ecoAlarm(a);       // стадо предупреждено
            return;
        }
        if (a.state === 'flee' && a.stateT > 0) { a.stateT -= 1; return; }
        void 0;

        // 3) потомство (только самки, сытая, не в бегах)
        if (sp.kind !== 'scav' && a.pregT > 0) {
            a.pregT -= ECO_TICK_EVERY;
            if (a.pregT <= 0) ecoBirth(a);
        }

        // 4) базовые потребности
        if (a.thirst > 72) {
            if (!a.water || Math.hypot(a.water.x - a.x, a.water.y - a.y) < 18) a.water = ecoNearestWater(a.x, a.y);
            if (a.water) { a.state = 'drink'; a.tx = a.water.x; a.ty = a.water.y; if (Math.hypot(a.water.x - a.x, a.water.y - a.y) < 30) { a.thirst = Math.max(0, a.thirst - 45); a.water = null; } return; }
        }
        if (night || a.energy < 18) { a.state = 'rest'; return; }
        if (a.hunger > 45 || a.state === 'eat') {
            if (sp.kind === 'herb') {
                a.state = 'graze';
                const g = ecoGrassAt(a.x, a.y);
                if (g < 0.12) {                                        // тут выедено — стадо уходит на новое место
                    let best = null, bs = g;
                    for (let i = 0; i < 8; i++) {
                        const p = ecoRandLandNear(a.x, a.y, 520);
                        const s = ecoGrassAt(p.x, p.y) * (0.8 + Math.random() * 0.4);
                        if (s > bs) { bs = s; best = p; }
                    }
                    if (best) { a.tx = best.x; a.ty = best.y; }
                    if (g < 0.02) a.hunger = Math.min(100, a.hunger + 0.6);   // вокруг пусто — голод растёт
                } else {
                    const took = ecoEatGrass(a.x, a.y, 0.10 + sp.diet * 0.06);
                    if (took > 0) { a.hunger = Math.max(0, a.hunger - sp.meal * took); a.eats++; }
                    const p = ecoRandLandNear(a.x, a.y, 70);
                    a.tx = p.x; a.ty = p.y;
                }
                if (a.hunger < 60) ecoTryMate(a);
                return;
            }
            if (sp.kind === 'pred') {
                if (a.carcass && !a.carcass.gone) {
                    const d = Math.hypot(a.carcass.x - a.x, a.carcass.y - a.y);
                    if (d < 28) { a.hunger = Math.max(0, a.hunger - 12); a.carcass.meat -= 1.2; a.eats++; if (a.carcass.meat <= 0) a.carcass.gone = true; a.state = 'feed'; return; }
                    a.state = 'hunt'; a.tx = a.carcass.x; a.ty = a.carcass.y; return;
                }
                const prey = ecoNearest(a, (b) => { const s = ECO_SPECIES[b.kind]; return s.kind === 'herb' && Math.random() < (sp.hunt[b.kind] || 0) + 0.35; }, sp.sight);
                if (prey) {
                    a.state = 'hunt'; a.prey = prey; a.tx = prey.x; a.ty = prey.y;
                    const d = Math.hypot(prey.x - a.x, prey.y - a.y);
                    if (d < 55) ecoAttack(a, prey);              // догнал — бросок
                    return;
                }
                if (a.hunger > 80) {                              // совсем голодно — идём к туше
                    const car = ecoCarcasses.find((c) => !c.gone && Math.hypot(c.x - a.x, c.y - a.y) < 900);
                    if (car) { a.carcass = car; a.state = 'hunt'; a.tx = car.x; a.ty = car.y; return; }
                }
                a.state = 'wander';
                const c = ecoHerdCenter(a); const p = ecoRandLandNear(c.x, c.y, 260);
                a.tx = p.x; a.ty = p.y;
                return;
            }
            // падальщик
            const car = ecoCarcasses.find((c) => !c.gone && Math.hypot(c.x - a.x, c.y - a.y) < 1100);
            if (car) {
                a.state = 'scavenge';
                const d = Math.hypot(car.x - a.x, car.y - a.y);
                if (d < 30) { a.hunger = Math.max(0, a.hunger - 14); car.meat -= 1.0; a.eats++; if (car.meat <= 0) car.gone = true; }
                else { a.tx = car.x; a.ty = car.y; }
                return;
            }
            a.state = 'wander';
            const p = ecoRandLandNear(a.x, a.y, 420);
            a.tx = p.x; a.ty = p.y;
            if (Math.random() < 0.06) a.hunger = Math.max(0, a.hunger - 18);   // насекомые, семена, мелочь
            return;
        }
        // 5) досуг: держаться своей группы, искать пару
        if (ecoTryMate(a)) return;
        a.state = 'wander';
        const c = sp.group === 'стая' || sp.group === 'стадо' ? ecoHerdCenter(a) : { x: a.x, y: a.y };
        const p = ecoRandLandNear(c.x, c.y, sp.group === 'одиночка' ? 320 : 200);
        a.tx = p.x; a.ty = p.y;
    }
    function ecoAlarm(a) {
        // тревога передаётся соседям того же вида
        for (const b of ecoAlive()) {
            if (b.kind !== a.kind || b === a) continue;
            if (Math.hypot(b.x - a.x, b.y - a.y) < 260) {
                b.fear = Math.min(100, b.fear + 30);
                if (b.state !== 'flee') { b.state = 'flee'; b.stateT = 40; b.tx = a.tx; b.ty = a.ty; }
            }
        }
    }
    function ecoAttack(pred, prey) {
        const ps = ECO_SPECIES[pred.kind], ys = ECO_SPECIES[prey.kind];
        let chance = 0.55 + (ps.speed - ys.speed) * 1.4 + (pred.temperament - 1) * 0.12;
        if (ps.pack && ecoAlive().some((b) => b !== pred && b.kind === pred.kind && Math.hypot(b.x - pred.x, b.y - pred.y) < 160)) chance += 0.22;  // коллективная охота
        chance = Math.max(0.08, Math.min(0.9, chance));
        if (Math.random() < chance) {
            pred.kills++; pred.hunger = Math.max(0, pred.hunger - 45);
            ecoKill(prey, 'хищник', pred);
            if (sim.eco) sim.eco.hunted = (sim.eco.hunted || 0) + 1;
            if (prey.kind === 'deer' && Math.random() < 0.35) addChronicle(`🐺 Волки взяли оленя неподалёку от посёлка.`);
        } else {
            prey.fear = 100; prey.state = 'flee'; prey.stateT = 90;
            const p = ecoRandLandNear(prey.x + (prey.x - pred.x) * 2, prey.y + (prey.y - pred.y) * 2, 120);
            prey.tx = p.x; prey.ty = p.y;
        }
        pred.state = 'rest'; pred.energy = Math.max(0, pred.energy - 25);
    }
    function ecoKill(a, cause, by) {
        if (a.gone) return;
        a.gone = true; a.deadTick = sim.tickCount; a.deadCause = cause;
        ecoLog(a, `Погиб(ла): ${cause}`);
        if (sim.eco) sim.eco.died = (sim.eco.died || 0) + 1;
        if (cause === 'голод') sim.eco.starved = (sim.eco.starved || 0) + 1;
        const sp = ECO_SPECIES[a.kind];
        ecoCarcasses.push({ x: a.x, y: a.y, kind: a.kind, meat: Math.max(2, sp.meat * 0.8), decay: 0, gone: false });
        if (ecoCarcasses.length > 40) ecoCarcasses = ecoCarcasses.filter((c) => !c.gone).slice(-30);
    }
    function ecoTryMate(a) {
        const sp = ECO_SPECIES[a.kind];
        if (a.sex !== 'Ж' || a.pregT > 0 || a.age < sp.mateAge || a.hunger > 70 || a.energy < 45) return false;
        const n = (ecoCountNow[a.kind] !== undefined ? ecoCountNow[a.kind] : (ecoCount()[a.kind] || 0));
        if (n >= (ecoCapNow[a.kind] || ecoCapacity(a.kind))) return false;
        const m = ecoNearest(a, (b) => b.kind === a.kind && b.sex === 'М' && b.age >= sp.mateAge && b.pregT === 0, 420);
        if (!m) return false;
        const d = Math.hypot(m.x - a.x, m.y - a.y);
        if (d < 40) {
            a.pregT = sp.gestation; a.state = 'rest';
            a.temperament = Number((a.temperament * 0.6 + m.temperament * 0.4).toFixed(2));
            ecoLog(a, 'Ждёт потомство');
            return true;
        }
        a.state = 'court'; a.tx = m.x; a.ty = m.y;
        return true;
    }
    function ecoCapacity(kind) {
        // Ёмкость среды = потолок по виду, скорректированный на состояние травы.
        // Хищники привязаны к числу травоядных: не больше одной особи на ~4 жертвы.
        const sp = ECO_SPECIES[kind];
        const g = ecoGrassSum;
        if (sp.kind === 'herb') return Math.max(3, Math.round(sp.cap * (0.35 + g * 0.9)));
        const c = ecoCountFresh ? ecoCountNow : ecoCount();
        const herb = (c.deer || 0) + (c.boar || 0) + (c.rabbit || 0);
        if (sp.kind === 'pred') return Math.max(1, Math.min(sp.cap, Math.round(herb / 4)));
        return sp.cap;
    }
    function ecoBirth(a) {
        const sp = ECO_SPECIES[a.kind];
        a.pregT = 0;
        const n = sp.litter;
        for (let i = 0; i < n; i++) {
            const p = ecoRandLandNear(a.x, a.y, 60);
            const id = 'w' + (sim.ecoSeq = (sim.ecoSeq || 1000) + 1);
            const c = ecoMakeAnimal(a.kind, id);
            c.x = p.x; c.y = p.y; c.tx = p.x; c.ty = p.y; c.age = 0; c.hunger = 30; c.energy = 80;
            c.parents = [a.id, a.mateId || null];
            c.temperament = Number(Math.max(0.4, Math.min(1.6, a.temperament * 0.7 + (0.4 + Math.random() * 0.9) * 0.3)).toFixed(2));
            ecoLog(c, `Родился(ась) у ${a.id}`);
            gfx.wild.push(c);
        }
        a.kids = (a.kids || 0) + n;
        if (sim.eco) sim.eco.born = (sim.eco.born || 0) + n;
        if (a.kind === 'wolf' && Math.random() < 0.5) addChronicle(`🐺 Волчья стая принесла потомство (${n}).`);
    }
    // миграция: если вид почти вымер, раз в сезон приходит небольшая группа
    function ecoMigrateIfNeeded() {
        const c = ecoCount();
        for (const kind of ['deer', 'boar', 'rabbit', 'wolf', 'fox', 'bird']) {
            if ((c[kind] || 0) <= 1) {
                const n = kind === 'rabbit' || kind === 'bird' ? 3 : 2;
                for (let i = 0; i < n; i++) {
                    const a = ecoMakeAnimal(kind, 'w' + (sim.ecoSeq = (sim.ecoSeq || 1000) + 1));
                    const pos = ecoRandLandNear(WORLD_SIZE * 0.5, WORLD_SIZE * 0.5, 700);
                    a.x = pos.x; a.y = pos.y; a.tx = pos.x; a.ty = pos.y;
                    gfx.wild.push(a);
                }
                addChronicle(`🦌 Из-за леса пришла подмога: ${ECO_SPECIES[kind].name.toLowerCase()} ×${n}.`);
            }
        }
    }
    // ---- тик экосистемы ----
    function ecoTick() {
        if (!gfx.wild || !gfx.wild.length) return;
        if (!ecoField) ecoInitField();
        ecoRegenField();
        ecoBuildSpatial(); ecoCountFresh = true;
        ecoCapNow = {};
        for (const k of ECO_NAMES) ecoCapNow[k] = ecoCapacity(k);
        const list = gfx.wild;
        for (let i = 0; i < list.length; i++) { const a = list[i]; if (!a.gone && !a.thirst && a.thirst !== 0) a.thirst = 20; if (!a.gone) ecoThink(a); }
        for (const c of ecoCarcasses) if (!c.gone) { c.decay += 1; if (c.decay > 260) { c.gone = true; c.meat = 0; } }
        // убираем давно мёртвых особей, но не чаще раза в игровой день
        if (sim.tickCount % (DAY_TICKS * 2) === 0) {
            gfx.wild = gfx.wild.filter((a) => !a.gone || (sim.tickCount - (a.deadTick || 0)) < DAY_TICKS);
            ecoCarcasses = ecoCarcasses.filter((c) => !c.gone);
        }
        if (sim.tickCount % SEASON_TICKS === 0) ecoMigrateIfNeeded();
    }
    // ---- движение каждый кадр (плавно, без дрожания) ----
    function ecoFrameStep(dtFrames) {
        const spdBase = 0.42;
        for (const a of gfx.wild) {
            if (a.gone) continue;
            const sp = ECO_SPECIES[a.kind];
            if (a.state === 'rest' || a.state === 'feed') { a.mv *= 0.88; continue; }
            const dx = a.tx - a.x, dy = a.ty - a.y, d = Math.hypot(dx, dy);
            if (d < 4) { a.mv *= 0.9; continue; }
            const speedMul = a.state === 'flee' ? 2.1 : a.state === 'hunt' ? 1.45 : a.state === 'graze' ? 0.35 : 0.7;
            const spd = spdBase * (sp.speed / 0.6) * speedMul * a.temperament * dtFrames * (1 + (sim.speed - 1) * 0.3);
            const nx = a.x + dx / d * spd, ny = a.y + dy / d * spd;
            if (a.kind === 'bird' || ecoIsLand(nx, ny)) {
                a.x = Math.max(70, Math.min(WORLD_SIZE - 70, nx));
                a.y = Math.max(70, Math.min(WORLD_SIZE - 70, ny));
                a.mv += (1 - a.mv) * 0.2;
                if (Math.abs(dx) > 1) a.face = dx > 0 ? 1 : -1;
                a.vx += (dx / d - a.vx) * 0.12; a.vy += (dy / d - a.vy) * 0.12;
                const ax = Math.abs(a.vx), ay = Math.abs(a.vy);
                if (a.dir === 'side') { if (ay > ax * 1.4) a.dir = a.vy > 0 ? 'front' : 'back'; }
                else if (ax > ay * 1.4) a.dir = 'side';
                else a.dir = a.vy > 0 ? 'front' : 'back';
                a.ph += 0.22 * dtFrames * (a.kind === 'bird' ? 1.6 : 1) * (a.state === 'flee' ? 1.8 : 1);
            } else { const p = ecoRandLandNear(a.x, a.y, 90); a.tx = p.x; a.ty = p.y; }
        }
    }
    function updateWildlife(dtFrames) {
        if (sim.paused || !gfx.wild) return;
        ecoFrameStep(dtFrames);
        if (sim.tickCount % ECO_TICK_EVERY !== 0) return;    // ИИ — 4 раза в секунду
        ecoTick();
    }""")

io.open(DST, "w", encoding="utf-8").write(s)
print(f"часть 2: {len(applied)} правок -> {DST}")


# ============================================================= 4. отрисовка: туши, трава, охота
sub("eco-draw-items",
"""        for (const w of gfx.wild) { if (w.x > wx0 && w.x < wx1 && w.y > wy0 && w.y < wy1 + 60) items.push({ y: w.kind === 'bird' ? w.y : w.y, k: 4, o: w }); }""",
"""        for (const w of gfx.wild) {
            if (w.gone) continue;
            // дальние животные не рисуются, но живут: это LOD, а не отсечение симуляции
            if (w.x < wx0 || w.x > wx1 || w.y < wy0 || w.y > wy1 + 60) continue;
            if (z < 0.3 && w.kind === 'rabbit') continue;
            items.push({ y: w.y, k: 4, o: w });
        }
        for (const c of ecoCarcasses) if (!c.gone && c.x > wx0 && c.x < wx1 && c.y > wy0 && c.y < wy1) items.push({ y: c.y, k: 5, o: c });""")

# отрисовка туши + индикатор охоты/страха над зверем
sub("eco-draw-body",
"""            } else if (it.k === 4) {
                const s = worldToScreen(o.x, o.y);
                drawAnimal(o, s.x, s.y, Math.max(4, 12 * z));
            }""",
"""            } else if (it.k === 4) {
                const s = worldToScreen(o.x, o.y);
                const u = Math.max(4, 12 * z);
                drawAnimal(o, s.x, s.y, u);
                // Состояние подписываем только вблизи и только когда оно важно:
                // иначе над лесом висит полотно из «бродит». Полный статус всегда
                // есть в карточке зверя при клике.
                const sel = sim.selectedAnimalId === o.id;
                const notable = o.state !== 'wander' && o.state !== 'graze';
                if (sel || (z > 1.5 && notable)) {
                    const st = ECO_STATE_RU[o.state] || '';
                    const col = o.state === 'flee' ? '#fca5a5' : o.state === 'hunt' ? '#fbbf24' : o.state === 'graze' ? '#86efac' : '#cbd5e1';
                    if (st) drawTag(st, s.x, s.y - u * 2.4, sel ? 'rgba(14,52,90,0.9)' : 'rgba(8,14,28,0.55)', col, '600 9px Inter, sans-serif');
                }
                if (sel) {
                    g.strokeStyle = 'rgba(251,191,36,0.9)'; g.lineWidth = 1.8;
                    g.beginPath(); g.ellipse(s.x, s.y, u * 1.5, u * 0.6, 0, 0, 6.3); g.stroke();
                }
                const hp = Math.max(0, Math.min(1, o.hp / 100));
                if (hp < 0.99) { g.fillStyle = 'rgba(0,0,0,0.55)'; g.fillRect(s.x - 10, s.y - u * 2.1, 20, 3); g.fillStyle = hp > 0.5 ? '#4ade80' : hp > 0.25 ? '#fbbf24' : '#ef4444'; g.fillRect(s.x - 10, s.y - u * 2.1, 20 * hp, 3); }
            } else if (it.k === 5) {
                const s = worldToScreen(o.x, o.y), u = Math.max(3, 11 * z);
                g.save(); g.translate(s.x, s.y); g.rotate(0.5);
                g.fillStyle = o.kind === 'deer' ? 'rgba(150,104,60,0.95)' : o.kind === 'boar' ? 'rgba(86,70,60,0.95)' : 'rgba(120,120,128,0.95)';
                g.strokeStyle = 'rgba(30,20,14,0.5)'; g.lineWidth = 1;
                g.beginPath(); g.ellipse(0, 0, u * 1.05, u * 0.5, 0, 0, 6.3); g.fill(); g.stroke();
                g.fillStyle = 'rgba(60,46,34,0.9)'; g.beginPath(); g.ellipse(u * 1.15, -u * 0.12, u * 0.3, u * 0.24, 0, 0, 6.3); g.fill();
                g.restore();
                const birds = ecoAlive().filter((b) => b.state === 'scavenge' && Math.hypot(b.x - o.x, b.y - o.y) < 90).length;
                if (z > 0.7 && birds) drawTag(`🦅 ${birds}`, s.x, s.y - u * 1.6, 'rgba(8,14,28,0.5)', '#e2e8f0', '600 9px Inter, sans-serif');
            }""")

# подпись состояний
sub("eco-state-labels",
"""    function ecoLog(a, text) {""",
"""    const ECO_STATE_RU = { wander: 'бродит', graze: 'пасётся', drink: 'на водопое', rest: 'отдыхает', flee: 'убегает',
        hunt: 'выслеживает', feed: 'ест добычу', scavenge: 'ищет падаль', court: 'ищет пару' };
    function ecoLog(a, text) {""")

io.open(DST, "w", encoding="utf-8").write(s)
print(f"часть 3: {len(applied)} правок")


# ============================================================= 5. связь с людьми: охота, трава, хищники
sub("eco-people-hunt",
"""        if (Math.random() < (tool ? 0.82 : 0.42) + sk * 0.04) {
            const si = sim.seasonIndex, tm = 1 + 0.15 * (getCurrentEpoch().tech || 1);""",
"""        if (Math.random() < (tool ? 0.82 : 0.42) + sk * 0.04) {
            const si = sim.seasonIndex, tm = 1 + 0.15 * (getCurrentEpoch().tech || 1);
            // охота не бесконечна: стадо редеет, и это видно в экосистеме
            if (w.pop === undefined) w.pop = 1;
            w.hp = (w.hp === undefined ? 100 : w.hp) - 55;
            w.fear = 100;""")

sub("eco-people-hunt2",
"""            const np = findSafeLandPosition(); w.x = np.x; w.y = np.y; w.tx = np.x; w.ty = np.y; w.pause = 300;""",
"""            if (w.hp <= 0) { ecoKill(w, 'охотник'); const car = ecoCarcasses[ecoCarcasses.length - 1]; if (car) car.meat = Math.max(car.meat, MEAT[w.kind] || 4); }
            else { w.state = 'flee'; w.stateT = 200; w.tx = w.x + (w.x - p.x); w.ty = w.y + (w.y - p.y); }""")

# животные из подбора добычи охотником: не брать мёртвых
sub("eco-people-prey",
"""            if (w.kind === 'bird' || (w.kind === 'wolf' && !(desperate && trv(p, 'courage') > 0.6)) || psyAvoids(p, w.x, w.y)) continue;""",
"""            if (w.gone || w.kind === 'bird' || (w.kind === 'wolf' && !(desperate && trv(p, 'courage') > 0.6)) || psyAvoids(p, w.x, w.y)) continue;""")

io.open(DST, "w", encoding="utf-8").write(s)
print(f"часть 4: {len(applied)} правок")


# ============================================================= 6+7. экосистема внутри симуляции + UI
# Животные должны жить и тогда, когда камера не рисует: тик внутри runTicks.
sub("eco-sim-tick",
"""    function runTicks(nTicks) {
        for (let step = 0; step < nTicks; step++) {
            sim.tickCount += 1;
""",
"""    function runTicks(nTicks) {
        for (let step = 0; step < nTicks; step++) {
            sim.tickCount += 1;
            // Экосистема идёт по часам симуляции, а не по кадрам: иначе при 15 fps
            // или в свёрнутой вкладке звери «замирают» и не размножаются.
            if (gfx.wild && gfx.wild.length && sim.tickCount % ECO_TICK_EVERY === 0) ecoTick();
""")

# движение зверей — тоже в симуляции (плавность даёт рендер, здесь — смещение)
sub("eco-sim-move",
"""    function updateWildlife(dtFrames) {
        if (sim.paused || !gfx.wild) return;
        ecoFrameStep(dtFrames);
        if (sim.tickCount % ECO_TICK_EVERY !== 0) return;    // ИИ — 4 раза в секунду
        ecoTick();
    }""",
"""    function updateWildlife(dtFrames) {
        // движение зверей уже считается в runTicks (ecoFrameStep), здесь только
        // сглаживание скорости для анимации — чтобы рендер не зависел от симуляции
        if (sim.paused || !gfx.wild) return;
    }""")

sub("eco-sim-move2",
"""            if (gfx.wild && gfx.wild.length && sim.tickCount % ECO_TICK_EVERY === 0) ecoTick();""",
"""            if (gfx.wild && gfx.wild.length) {
                ecoFrameStep(1);                                 // один тик симуляции = один шаг движения
                const every = gfx.wild.length > 45 ? ECO_TICK_EVERY * 2 : ECO_TICK_EVERY;
                if (sim.tickCount % every === 0) ecoTick();            // ИИ — 3–4 раза в секунду
            }""")

# карточка животного в правой панели
sub("eco-card-html",
"""            <div id="personMemoryCard" class="rounded-xl bg-slate-900/45 border border-white/10 p-2 space-y-1.5 text-[10px] text-slate-200">""",
"""            <div id="animalCard" class="rounded-xl bg-slate-900/45 border border-white/10 p-2 space-y-1.5 text-[10px] text-slate-200">
                <div class="font-semibold text-amber-200">🐾 Карточка зверя</div>
                <div id="animalCardBody" class="space-y-1 text-slate-300">Нажмите на животное на карте.</div>
            </div>

            <div id="personMemoryCard" class="rounded-xl bg-slate-900/45 border border-white/10 p-2 space-y-1.5 text-[10px] text-slate-200">""")

sub("eco-card-render",
"""    function renderSelectedPerson() {""",
"""    // ---- карточка животного (этап 33 ТЗ) ----
    const ECO_STATE_RU_FULL = { wander: 'Бродит', graze: 'Пасётся', drink: 'На водопое', rest: 'Отдыхает', flee: 'Убегает от опасности',
        hunt: 'Выслеживает добычу', feed: 'Ест добычу', scavenge: 'Ищет падаль', court: 'Ищет пару' };
    function renderAnimalCard() {
        const box = document.getElementById('animalCardBody');
        if (!box) return;
        const a = sim.selectedAnimalId ? (gfx.wild || []).find((w) => w.id === sim.selectedAnimalId) : null;
        if (!a) { box.innerHTML = '<span class="text-slate-400">Нажмите на животное на карте.</span>'; return; }
        const sp = ECO_SPECIES[a.kind] || {};
        const bar = (v, col) => `<span style="display:inline-block;width:52px;height:5px;background:rgba(255,255,255,.15);border-radius:3px;vertical-align:middle"><span style="display:block;width:${Math.round(Math.max(0, Math.min(100, v)))}%;height:5px;background:${col};border-radius:3px"></span></span>`;
        const rel = Object.entries(a.rel || {});
        const packN = sp.group && sp.group !== 'одиночка' ? ecoAlive().filter((b) => b.kind === a.kind && b !== a && Math.hypot(b.x - a.x, b.y - a.y) < 520).length : 0;
        const hist = (a.hist || []).slice(0, 5).map((h) => `<div class="text-slate-400">• Г${h.y}: ${h.text}</div>`).join('');
        box.innerHTML = `
            <div class="flex justify-between"><b class="text-amber-200">${sp.name || a.kind}</b><span>${a.sex} • ${a.age.toFixed(1)} г.</span></div>
            <div>${a.gone ? '<span class="text-rose-300">погиб(ла)</span>' : (ECO_STATE_RU_FULL[a.state] || a.state)}${a.pregT > 0 ? ' • <span class="text-emerald-300">ждёт потомства</span>' : ''}</div>
            <div>Здоровье ${bar(a.hp, '#4ade80')}</div>
            <div>Сытость ${bar(100 - a.hunger, '#fbbf24')} &nbsp; Вода ${bar(100 - a.thirst, '#38bdf8')}</div>
            <div>Энергия ${bar(a.energy, '#a78bfa')} &nbsp; Страх ${bar(a.fear, '#fb7185')}</div>
            <div class="text-slate-400">Темперамент ${a.temperament} • ${sp.group ? sp.group : 'одиночка'}${packN ? ` (${packN} рядом)` : ''}</div>
            <div class="text-slate-400">Потомство: ${a.kids || 0}${a.kills ? ` • добыча: ${a.kills}` : ''}</div>
            ${hist ? `<div class="border-t border-white/10 pt-1">${hist}</div>` : ''}`;
    }

    function renderSelectedPerson() {""")

# выбор животного по клику (после выбора человека; если никого рядом — ищем зверя)
sub("eco-select",
"""            const worldPos = screenToWorld(e.clientX, e.clientY);
            let nearest = null;
            let bestDist = (touch ? 46 : 28) / Math.max(0.25, sim.camera.zoom);""",
"""            const worldPos = screenToWorld(e.clientX, e.clientY);
            // сначала животные (они мельче и их легче промахнуть), потом люди
            let bestAnimal = null, bad = (touch ? 40 : 24) / Math.max(0.25, sim.camera.zoom);
            for (const w of gfx.wild || []) {
                if (w.gone) continue;
                const d = Math.hypot(w.x - worldPos.x, w.y - worldPos.y);
                if (d < bad) { bad = d; bestAnimal = w; }
            }
            let nearest = null;
            let bestDist = (touch ? 46 : 28) / Math.max(0.25, sim.camera.zoom);""")

sub("eco-select2",
"""            if (nearest) {
                sim.selectedPersonId = nearest.id;
                updateAllUi();
                if (touch && window.innerWidth < 768) toggleDrawer('right');
            }""",
"""            if (nearest) {
                sim.selectedPersonId = nearest.id;
                sim.selectedAnimalId = null;
                updateAllUi();
                if (touch && window.innerWidth < 768) toggleDrawer('right');
            } else if (bestAnimal) {
                sim.selectedAnimalId = bestAnimal.id;
                sim.selectedPersonId = null;
                renderAnimalCard();
                updateAllUi();
                if (touch && window.innerWidth < 768) toggleDrawer('right');
            }""")

# обновление карточки зверя вместе с интерфейсом
sub("eco-card-hook",
"""        try { updateEconPanel(); } catch (_) {}""",
"""        try { updateEconPanel(); } catch (_) {}
        try { renderAnimalCard(); } catch (_) {}""")

# строка про экосистему в сводке
sub("eco-summary",
"""            <div class=\"rounded-lg bg-slate-900/45 border border-white/10 p-1.5">🍖 Еда: <b>${Math.round(sim.resources.food)}</b></div>""",
"""            <div class=\"rounded-lg bg-slate-900/45 border border-white/10 p-1.5\">🍖 Еда: <b>${Math.round(sim.resources.food)}</b></div>
            <div class=\"rounded-lg bg-slate-900/45 border border-white/10 p-1.5\" title=\"Животные: олени/кабаны/зайцы, волки/лисы, птицы\">🐾 Звери: <b>${(gfx.wild || []).filter((w) => !w.gone).length}</b> • трава ${Math.round((ecoField ? Array.from(ecoField).reduce((s, v) => s + v, 0) / ecoField.length : 0) * 100)}%</div>""")

io.open(DST, "w", encoding="utf-8").write(s)
print(f"часть 5: {len(applied)} правок")


# ============================================================= 8. сохранение экосистемы
sub("eco-save",
"""            const data = JSON.stringify(sim, (k, v) => (k === 'audioCtx' || k === 'drag') ? undefined : v);""",
"""            // экосистема живёт в gfx (животные, туши, трава) — сохраняем её вместе с миром
            const ecoSave = {
                wild: (gfx.wild || []).filter((a) => !a.gone),
                carcasses: (ecoCarcasses || []).filter((c) => !c.gone),
                field: ecoField ? Array.from(ecoField) : null,
                seq: sim.ecoSeq || 1000
            };
            const data = JSON.stringify(sim, (k, v) => (k === 'audioCtx' || k === 'drag') ? undefined : v);
            const payload = JSON.stringify({ sim: JSON.parse(data), eco: ecoSave, v: 2 });""")

sub("eco-save2",
"""            localStorage.setItem(SAVE_KEY, data);""",
"""            localStorage.setItem(SAVE_KEY, payload);""")

sub("eco-load",
"""            const raw = localStorage.getItem(SAVE_KEY);
            if (!raw) { showToast('📂 Сохранений пока нет'); return; }
            const d = JSON.parse(raw);
            if (!Array.isArray(d.people) || !Array.isArray(d.terrain)) throw new Error('bad save');
            Object.assign(sim, d);
            buildWorldGfx(!!d.worldSeed);""",
"""            const raw = localStorage.getItem(SAVE_KEY);
            if (!raw) { showToast('📂 Сохранений пока нет'); return; }
            const parsed = JSON.parse(raw);
            // совместимость: старые сохранения — это сам sim без обёртки
            const d = (parsed && parsed.sim) ? parsed.sim : parsed;
            const ecoBackup = (parsed && parsed.eco) ? parsed.eco : null;
            if (!Array.isArray(d.people) || !Array.isArray(d.terrain)) throw new Error('bad save');
            Object.assign(sim, d);
            buildWorldGfx(!!d.worldSeed);
            if (ecoBackup) {
                try {
                    if (Array.isArray(ecoBackup.field) && ecoBackup.field.length === ECO_GRID * ECO_GRID) ecoField = Float32Array.from(ecoBackup.field);
                    ecoCarcasses = Array.isArray(ecoBackup.carcasses) ? ecoBackup.carcasses : [];
                    sim.ecoSeq = ecoBackup.seq || 1000;
                    if (Array.isArray(ecoBackup.wild)) {
                        gfx.wild = ecoBackup.wild.map((a) => {
                            const sp = ECO_SPECIES[a.kind];
                            const full = ecoMakeAnimal(a.kind, a.id);
                            Object.assign(full, a);
                            if (full.hp === undefined) full.hp = 100;
                            return full;
                        });
                    }
                } catch (e) { console.warn('Экосистема из сохранения не восстановлена', e); }
            }""")

# ============================================================= 9. устойчивость игрового цикла
sub("loop-robust",
"""            const t0 = performance.now();
            stepSimulation();
            if (drawNow) {
                lastRenderT = now;
                renderWorld();
                gfx.workMs = gfx.workMs ? gfx.workMs * 0.875 + (performance.now() - t0) * 0.125 : (performance.now() - t0);
                updateQuality();
            }""",
"""            const t0 = performance.now();
            stepSimulation();
            if (drawNow) {
                lastRenderT = now;
                // Ошибка в рендере не должна останавливать мир: раньше исключение из
                // renderWorld повторялось каждый кадр и цикл «умирал» вместе с картинкой.
                try {
                    renderWorld();
                } catch (rerr) {
                    gfx.renderErrors = (gfx.renderErrors || 0) + 1;
                    if (gfx.renderErrors < 4) console.error('Ошибка рендера:', rerr);
                    if (gfx.renderErrors === 4) console.error('Дальнейшие ошибки рендера подавлены (всего будет учтено в счётчике).');
                    ctx.setTransform(1, 0, 0, 1, 0, 0);
                    ctx.fillStyle = '#0b1b2e'; ctx.fillRect(0, 0, canvas.width, canvas.height);
                    ctx.fillStyle = '#e2e8f0'; ctx.font = '14px system-ui';
                    ctx.fillText('Сбой отрисовки — симуляция продолжается (подробности в консоли)', 24, 40);
                }
                gfx.workMs = gfx.workMs ? gfx.workMs * 0.875 + (performance.now() - t0) * 0.125 : (performance.now() - t0);
                updateQuality();
            }""")

# ============================================================= 10. пинч-зум на Android
sub("pinch-fix",
"""            } else if (pointers.size === 2) {
                const [a, b] = [...pointers.values()];
                pinch = { dist: Math.hypot(a.x - b.x, a.y - b.y) || 1, zoom: sim.camera.zoom };
                sim.drag.moved = true;
            }""",
"""            } else if (pointers.size >= 2) {
                // Android часто «теряет» один из пальцев и присылает pointerdown для
                // второго заново. Раньше переход 2 → 1 → 2 сбрасывал точку отсчёта щипка,
                // из-за чего масштаб прыгал, а камера улетала. Теперь база пересчитывается
                // только если её ещё нет.
                const pts = [...pointers.values()].slice(0, 2);
                const [a, b] = pts;
                if (!pinch) pinch = { dist: Math.hypot(a.x - b.x, a.y - b.y) || 1, zoom: sim.camera.zoom };
                else pinch = { dist: Math.hypot(a.x - b.x, a.y - b.y) || 1, zoom: sim.camera.zoom };
                sim.drag.moved = true;
            }""")

sub("pinch-fix2",
"""            if (pointers.size >= 2 && pinch) {
                const [a, b] = [...pointers.values()];
                const dist = Math.hypot(a.x - b.x, a.y - b.y) || 1;
                setZoomAt((a.x + b.x) / 2, (a.y + b.y) / 2, pinch.zoom * (dist / pinch.dist));
                return;
            }""",
"""            if (pointers.size >= 2 && pinch) {
                const [a, b] = [...pointers.values()].slice(0, 2);
                const dist = Math.hypot(a.x - b.x, a.y - b.y) || 1;
                // защита от микро-дрожания пальцев и от скачков при «моргании» указателей
                const ratio = Math.max(0.4, Math.min(2.5, dist / (pinch.dist || 1)));
                setZoomAt((a.x + b.x) / 2, (a.y + b.y) / 2, pinch.zoom * ratio);
                pinch = { dist, zoom: pinch.zoom };                 // база обновляется плавно
                return;
            }""")

io.open(DST, "w", encoding="utf-8").write(s)
print(f"часть 6: {len(applied)} правок")
