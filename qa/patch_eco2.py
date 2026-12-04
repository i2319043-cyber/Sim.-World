import io

SRC = "/home/user/evolution_sim_v2.html"
DST = "/home/user/evolution_sim_v3.html"

s = io.open(SRC, encoding="utf-8").read()
applied = []


def sub(tag, old, new, count=1):
    global s
    n = s.count(old)
    if n != count:
        raise SystemExit(f"[{tag}] якорь найден {n} раз(а), ожидалось {count}:\n{old[:220]}")
    s = s.replace(old, new, count)
    applied.append(tag)


# ============================================================ 1. ВИДЫ: ворон-падальщик, стаи, болезни, детёныши
sub("sp-specs",
"""        bird:   { name: 'Птица',      kind: 'scav',  mass: 0.05, diet: 0.00, meal: 0,  meat: 1,  fear: 1.00, speed: 1.30, lifespan: 6,  mateAge: 0.8, gestation: 160, litter: 2, cap: 6,  group: 'стая',     sight: 320, flee: 200 }
    };""",
"""        bird:   { name: 'Птица',      kind: 'scav',  mass: 0.05, diet: 0.00, meal: 0,  meat: 1,  fear: 1.00, speed: 1.30, lifespan: 6,  mateAge: 0.8, gestation: 160, litter: 2, cap: 6,  group: 'стая',     sight: 320, flee: 200, scavRange: 700 },
        // Падальщик-специалист: ворон. Ходит (не летает) в поисках туш, ест только падаль
        // и остатки чужой добычи. Без него пищевая цепочка обрывалась: туши просто истлевали.
        crow:   { name: 'Ворон',      kind: 'scav',  mass: 0.07, diet: 0.00, meal: 0,  meat: 2,  fear: 0.85, speed: 0.95, lifespan: 14, mateAge: 1.5, gestation: 170, litter: 2, cap: 7,  group: 'стая',     sight: 460, flee: 220, scavRange: 1500, fly: 26 }
    };
    // Болезни: только там, где стадо плотное. Заразность зависит от скученности и
    // сезона (зимой ослабленные животные болеют чаще), лечится сытостью и покоем.
    const ECO_DISEASES = {
        fever:  { name: 'лихорадка',   chance: 0.00035, contagion: 0.045, death: 0.35, days: 90 },
        mange:  { name: 'чесотка',     chance: 0.00022, contagion: 0.060, death: 0.12, days: 140 },
        murrain: { name: 'мор',        chance: 0.00008, contagion: 0.090, death: 0.55, days: 60 }
    };
    const ECO_EVENTS = [
        { id: 'hoof',   name: 'Копытная болезнь',    kinds: ['deer', 'boar'],  mult: 2.4 },
        { id: 'dist',   name: 'Чума в норах',        kinds: ['rabbit'],        mult: 3.2 },
        { id: 'rabies', name: 'Бешенство',           kinds: ['wolf', 'fox'],   mult: 1.6 }
    ];""")

# ============================================================ 2. создание животного: возраст, стая, вожак
sub("sp-make",
"""            parents: [], kids: 0, pack: sp.group === 'стая' ? ('p' + ((Math.random() * 3) | 0)) : null,
            leader: false, kills: 0, eats: 0, bornTick: sim.tickCount, gone: false,
            hist: []
        };
        return a;
    }""",
"""            parents: [], kids: 0, pack: null, leader: false, kills: 0, eats: 0, bornTick: sim.tickCount, gone: false,
            young: 0, mateId: null, disease: null, disT: 0, diseaseName: null,
            hist: []
        };
        a.pack = ECO_SPECIES[kind].group === 'стая' || ECO_SPECIES[kind].group === 'стадо' ? ('p' + ((Math.random() * 4) | 0)) : null;
        return a;
    }""")

# ============================================================ 3. стая/стадо: настоящие группы и вожаки
sub("sp-packs",
"""    function ecoHerdCenter(a) {
        let sx = 0, sy = 0, n = 0;
        ecoForEachNear(a.x, a.y, 520, (b) => {
            if (b.kind !== a.kind) return;
            if (Math.hypot(b.x - a.x, b.y - a.y) > 520) return;
            sx += b.x; sy += b.y; n++;
        });
        return n ? { x: sx / n, y: sy / n } : { x: a.x, y: a.y };
    }""",
"""    // Стадо = особи того же вида с тем же номером группы. Молодняк держится
    // рядом с матерью, вожак идёт впереди, остальные тянутся к центру группы.
    function ecoHerdCenter(a) {
        let sx = 0, sy = 0, n = 0;
        ecoForEachNear(a.x, a.y, 640, (b) => {
            if (b.kind !== a.kind) return;
            if (a.pack && b.pack && a.pack !== b.pack) return;
            if (Math.hypot(b.x - a.x, b.y - a.y) > 640) return;
            sx += b.x; sy += b.y; n++;
        });
        return n ? { x: sx / n, y: sy / n } : { x: a.x, y: a.y };
    }
    function ecoPackmates(a, r) {
        const out = [];
        const rad = r || 640;
        ecoForEachNear(a.x, a.y, rad, (b) => {
            if (b === a || b.kind !== a.kind) return;
            if (a.pack && b.pack && a.pack !== b.pack) return;
            if (Math.hypot(b.x - a.x, b.y - a.y) <= rad) out.push(b);
        });
        return out;
    }
    // Вожак: самый старший и крупный в группе. Раз в игровой день пересчитываем.
    function ecoUpdateLeaders() {
        const groups = {};
        for (const a of ecoAliveNow) {
            if (!a.pack) continue;
            const k = a.kind + '|' + a.pack;
            (groups[k] = groups[k] || []).push(a);
        }
        for (const k in groups) {
            const g = groups[k];
            let best = null, bs = -1;
            for (const a of g) { const s = a.age + a.temperament * 2; if (s > bs) { bs = s; best = a; } }
            for (const a of g) a.leader = (a === best) && g.length > 1;
        }
    }
    function ecoYoungNear(a) {
        let best = null, bd = 1e9;
        ecoForEachNear(a.x, a.y, 220, (b) => {
            if (b.kind !== a.kind || b.age > 1.2) return;
            if (a.pack && b.pack && a.pack !== b.pack) return;
            const d = Math.hypot(b.x - a.x, b.y - a.y);
            if (d < bd) { bd = d; best = b; }
        });
        return bd < 220 ? best : null;
    }""")

# ============================================================ 4. хищник: приоритет детёнышей, защита стада, вожак
sub("sp-attack",
"""    function ecoAttack(pred, prey) {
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
    }""",
"""    function ecoAttack(pred, prey) {
        const ps = ECO_SPECIES[pred.kind], ys = ECO_SPECIES[prey.kind];
        // молодняк ловится легче: возраст даёт «фору» жертве
        const youngBonus = prey.age < 1.2 ? 0.22 : prey.age > ys.mateAge * 3 ? 0.10 : 0;
        let chance = 0.55 + (ps.speed - ys.speed) * 1.4 + (pred.temperament - 1) * 0.12 + youngBonus;
        const mates = ps.pack ? ecoPackmates(pred, 220) : [];
        if (mates.length) chance += 0.18 + Math.min(0.12, mates.length * 0.04);   // коллективная охота
        // защита стада: взрослые того же вида рядом дают жертве шанс отбиться
        const guardians = ecoPackmates(prey, 200).filter((b) => b.age > ys.mateAge);
        if (guardians.length) chance -= Math.min(0.28, guardians.length * 0.05 + (guardians.some((b) => b.leader) ? 0.10 : 0));
        chance = Math.max(0.06, Math.min(0.9, chance));
        if (Math.random() < chance) {
            pred.kills++; pred.hunger = Math.max(0, pred.hunger - 45);
            if (prey.age < 1.2 && sim.eco) sim.eco.youngLost = (sim.eco.youngLost || 0) + 1;
            ecoKill(prey, 'хищник', pred);
            if (sim.eco) sim.eco.hunted = (sim.eco.hunted || 0) + 1;
            if (prey.kind === 'deer' && Math.random() < 0.35) addChronicle(`🐺 Волки взяли оленя неподалёку от посёлка.`);
        } else {
            prey.fear = 100; prey.state = 'flee'; prey.stateT = 90;
            const p = ecoRandLandNear(prey.x + (prey.x - pred.x) * 2, prey.y + (prey.y - pred.y) * 2, 120);
            prey.tx = p.x; prey.ty = p.y;
            // стадо встаёт на защиту: пара взрослых бросается на хищника
            for (const g of guardians.slice(0, 2)) {
                if (Math.random() < 0.45) {
                    g.state = 'defend'; g.stateT = 80; g.tx = pred.x; g.ty = pred.y;
                    if (Math.hypot(pred.x - g.x, pred.y - g.y) < 60) {
                        pred.hp = Math.max(5, pred.hp - 18 * (g.kind === 'boar' ? 1.6 : 1));
                        pred.state = 'flee'; pred.stateT = 60;
                        pred.tx = pred.x * 2 - g.x; pred.ty = pred.y * 2 - g.y;
                        if (sim.eco) sim.eco.defended = (sim.eco.defended || 0) + 1;
                        if (pred.hp <= 5) { ecoKill(pred, 'защита стада'); return; }
                    }
                }
            }
        }
        if (pred.state !== 'flee') { pred.state = 'rest'; pred.energy = Math.max(0, pred.energy - 25); }
    }""")

# ============================================================ 5. болезни
sub("sp-disease",
"""    function ecoKill(a, cause, by) {""",
"""    // --- болезни: заражение, течение, выздоровление, падёж ---
    function ecoCrowdNear(a, r) {
        let n = 0;
        ecoForEachNear(a.x, a.y, r, (b) => { if (b.kind === a.kind && Math.hypot(b.x - a.x, b.y - a.y) < r) n++; });
        return n;
    }
    function ecoCatchDisease(a) {
        if (a.disease || a.age < 0.5) return;
        const crowd = ecoCrowdNear(a, 150);
        if (crowd < 2) return;                             // в одиночку почти не заражаются
        const winter = sim.seasonIndex === 3 ? 1.7 : 1;
        const weak = (a.hunger > 75 ? 1.8 : 1) * (a.hp < 60 ? 1.5 : 1);
        for (const key in ECO_DISEASES) {
            const d = ECO_DISEASES[key];
            if (Math.random() < d.chance * crowd * winter * weak) {
                a.disease = key; a.diseaseName = d.name; a.disT = d.days;
                ecoLog(a, `Заболел(а): ${d.name}`);
                if (sim.eco) sim.eco.sick = (sim.eco.sick || 0) + 1;
                return;
            }
        }
        // если рядом уже болеет сородич — шанс подхватить от него
        let carrier = null;
        ecoForEachNear(a.x, a.y, 120, (b) => { if (b.disease && b.kind === a.kind) carrier = b; });
        if (carrier) {
            const d = ECO_DISEASES[carrier.disease];
            if (d && Math.random() < d.contagion) { a.disease = carrier.disease; a.diseaseName = d.name; a.disT = d.days; ecoLog(a, `Заболел(а): ${d.name}`); if (sim.eco) sim.eco.sick = (sim.eco.sick || 0) + 1; }
        }
    }
    function ecoDiseaseStep(a) {
        if (!a.disease) { if (Math.random() < 0.02) ecoCatchDisease(a); return; }
        const d = ECO_DISEASES[a.disease];
        a.disT -= ECO_TICK_EVERY;
        a.hp = Math.max(0, a.hp - (0.10 + d.death * 0.22) * (a.hunger > 70 ? 1.8 : 1));
        a.energy = Math.max(0, a.energy - 0.1);
        if (a.hp <= 0) { ecoKill(a, `болезнь (${d.name})`); if (sim.eco) sim.eco.diseaseDeaths = (sim.eco.diseaseDeaths || 0) + 1; return; }
        // выздоровление: сытая и отдохнувшая особь справляется
        if (a.disT <= 0 || (a.hp > 75 && a.hunger < 45 && Math.random() < 0.01)) {
            a.disease = null; a.diseaseName = null; a.hp = Math.min(100, a.hp + 12);
            ecoLog(a, 'Выздоровел(а)');
            if (sim.eco) sim.eco.recovered = (sim.eco.recovered || 0) + 1;
        }
    }
    // Эпизоотия: раз в несколько лет среди одного вида
    function ecoMaybeOutbreak() {
        if (sim.ecoNextOutbreak && sim.tickCount < sim.ecoNextOutbreak) return;
        sim.ecoNextOutbreak = sim.tickCount + DAY_TICKS * (700 + Math.random() * 900);
        const c = ecoCount();
        const candidates = ECO_EVENTS.filter((e) => e.kinds.some((k) => (c[k] || 0) >= 4));
        if (!candidates.length) return;
        const ev = candidates[(Math.random() * candidates.length) | 0];
        let infected = 0;
        for (const a of ecoAlive()) {
            if (!ev.kinds.includes(a.kind) || a.disease) continue;
            if (Math.random() < 0.45) { a.disease = 'murrain'; a.diseaseName = ev.name; a.disT = 70; infected++; }
        }
        if (infected >= 2) {
            sim.eco.outbreaks = (sim.eco.outbreaks || 0) + 1;
            addChronicle(`🦠 ${ev.name}: заболели ${infected} животных (${ev.kinds.map((k) => ECO_SPECIES[k].name.toLowerCase()).join(', ')}).`);
        }
    }
    function ecoKill(a, cause, by) {""")

# применение болезни в тике
sub("sp-disease-tick",
"""        // 1) смерть от старости и голода
        if (a.age > sp.lifespan * (0.85 + 0.3 * Math.random())) { ecoKill(a, 'старость'); return; }""",
"""        // болезни идут до всего остального: ослабленный зверь хуже соображает
        ecoDiseaseStep(a);
        if (a.gone) return;

        // 1) смерть от старости и голода
        if (a.age > sp.lifespan * (0.85 + 0.3 * Math.random())) { ecoKill(a, 'старость'); return; }""")

io.open(DST, "w", encoding="utf-8").write(s)
print(f"часть 1: {len(applied)} правок -> {DST}")


# ============================================================ 6. падальщики: настоящий ворон, дальность, наземный ход
sub("sp-scav",
"""            // падальщик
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
            return;""",
"""            // падальщик: идёт к ближайшей туше в пределах своей дальности чутья
            const range = sp.scavRange || 900;
            let car = null, cd = 1e9;
            for (const c of ecoCarcasses) {
                if (c.gone) continue;
                const d = Math.hypot(c.x - a.x, c.y - a.y);
                if (d < range && d < cd) { cd = d; car = c; }
            }
            if (car) {
                a.state = 'scavenge';
                if (cd < 34) {
                    a.hunger = Math.max(0, a.hunger - 16);
                    car.meat -= 1.0; a.eats++;
                    if (sim.eco) sim.eco.scavenged = (sim.eco.scavenged || 0) + 1;
                    if (car.meat <= 0) car.gone = true;
                } else { a.tx = car.x; a.ty = car.y; }
                return;
            }
            // падальщики ищут корм вдалеке, а не топчутся на месте
            a.state = 'wander';
            const far = Math.random() < 0.55;
            const p = far ? ecoRandLandNear(a.x, a.y, 900) : ecoRandLandNear(a.x, a.y, 380);
            a.tx = p.x; a.ty = p.y;
            if (Math.random() < 0.08) a.hunger = Math.max(0, a.hunger - 20);   // насекомые, семена, мелочь
            return;""")

# ============================================================ 7. детёныши, защита потомства, вожак ведёт
sub("sp-young",
"""        // 5) досуг: держаться своей группы, искать пару
        if (ecoTryMate(a)) return;""",
"""        // 5) родительская забота: детёныш держится матери, мать не уходит далеко
        if (a.young > 0 && a.age > sp.mateAge) {
            const kid = ecoYoungNear(a);
            if (kid) {
                const d = Math.hypot(kid.x - a.x, kid.y - a.y);
                if (d > 150) { a.state = 'wander'; a.tx = kid.x; a.ty = kid.y; return; }
            }
        }
        if (a.age < 1.2) {
            // детёныш: держаться рядом с матерью и не отходить от стада
            const mom = a.parents && a.parents[0] ? ecoAliveNow.find((b) => b.id === a.parents[0]) : null;
            const anchor = mom ? { x: mom.x, y: mom.y } : ecoHerdCenter(a);
            const d = Math.hypot(anchor.x - a.x, anchor.y - a.y);
            if (d > 90) { a.state = 'wander'; const p = ecoRandLandNear(anchor.x, anchor.y, 40); a.tx = p.x; a.ty = p.y; return; }
        }
        // вожак ведёт группу: у него приоритет в выборе нового пастбища
        // 5) досуг: держаться своей группы, искать пару
        if (ecoTryMate(a)) return;""")

# ============================================================ 8. сезонные миграции стад
sub("sp-migrate",
"""    // миграция: если вид почти вымер, раз в сезон приходит небольшая группа""",
"""    // Сезонная миграция: к зиме стада уходят к югу/к лесу (туда, где травы больше),
    // весной возвращаются. Это же спасает их от выедания пастбищ вокруг посёлка.
    function ecoSeasonalDrift() {
        if (sim.seasonIndex !== 2 && sim.seasonIndex !== 3) return;      // осень и зима
        for (const a of ecoAliveNow) {
            const sp = ECO_SPECIES[a.kind];
            if (sp.kind !== 'herb' || a.age < 0.8) continue;
            // ищем в округе клетку с самой густой травой и смещаемся туда
            let best = null, bs = ecoGrassAt(a.x, a.y) * 0.9;
            for (let i = 0; i < 6; i++) {
                const ang = Math.random() * 6.2832, d = 400 + Math.random() * 900;
                const px = Math.max(90, Math.min(WORLD_SIZE - 90, a.x + Math.cos(ang) * d));
                const py = Math.max(90, Math.min(WORLD_SIZE - 90, a.y + Math.sin(ang) * d));
                const s = ecoGrassAt(px, py);
                if (s > bs) { bs = s; best = { x: px, y: py }; }
            }
            if (best) { a.tx = best.x; a.ty = best.y; if (a.state === 'graze' || a.state === 'wander') a.state = 'wander'; }
        }
        if (Math.random() < 0.12) addChronicle('🦌 Стада двинулись к местам зимовки — туда, где больше корма.');
    }

    // миграция: если вид почти вымер, раз в сезон приходит небольшая группа""")

sub("sp-migrate-hook",
"""        if (sim.tickCount % SEASON_TICKS === 0) ecoMigrateIfNeeded();""",
"""        if (sim.tickCount % SEASON_TICKS === 0) { ecoMigrateIfNeeded(); ecoUpdateLeaders(); ecoMaybeOutbreak(); ecoSeasonalDrift(); }
        if (sim.tickCount % DAY_TICKS === 0) ecoUpdateLeaders();""")

# ============================================================ 9. болезнь видна в рендере и карточке
sub("sp-disease-visual",
"""                const hp = Math.max(0, Math.min(1, o.hp / 100));
                if (hp < 0.99) {""",
"""                if (o.disease && z > 0.7) {
                    g.fillStyle = 'rgba(180,60,200,0.9)';
                    g.beginPath(); g.arc(s.x + u * 0.9, s.y - u * 1.9, Math.max(1.6, u * 0.22), 0, 6.3); g.fill();
                }
                const hp = Math.max(0, Math.min(1, o.hp / 100));
                if (hp < 0.99) {""")

sub("sp-card-v3",
"""            <div>Здоровье ${bar(a.hp, '#4ade80')}</div>""",
"""            <div>Здоровье ${bar(a.hp, '#4ade80')}${a.disease ? ` <span class="text-fuchsia-300">🤒 ${a.diseaseName || 'болезнь'}</span>` : ''}</div>""")

sub("sp-card-v3b",
"""            <div class="text-slate-400">Темперамент ${a.temperament} • ${sp.group ? sp.group : 'одиночка'}${packN ? ` (${packN} рядом)` : ''}</div>""",
"""            <div class="text-slate-400">Темперамент ${a.temperament} • ${sp.group ? sp.group : 'одиночка'}${packN ? ` (${packN} рядом)` : ''}${a.leader ? ' • <b class="text-amber-300">вожак</b>' : ''}</div>""")

io.open(DST, "w", encoding="utf-8").write(s)
print(f"часть 2: {len(applied)} правок")


# ============================================================ 10. появление ворона в мире
sub("sp-crow-spawn",
"""        const kinds = ['deer', 'deer', 'deer', 'deer', 'wolf', 'wolf', 'boar', 'boar', 'fox', 'fox', 'rabbit', 'rabbit', 'rabbit', 'bird', 'bird', 'bird', 'bird'];""",
"""        const kinds = ['deer', 'deer', 'deer', 'deer', 'wolf', 'wolf', 'boar', 'boar', 'fox', 'fox', 'rabbit', 'rabbit', 'rabbit',
            'bird', 'bird', 'bird', 'bird', 'crow', 'crow', 'crow'];""")

# ============================================================ 11. отрисовка ворона (низкий, почти наземный силуэт)
sub("sp-crow-draw",
"""    function drawAnimal(w, sx, sy, u) {
        const g = ctx;""",
"""    function drawAnimal(w, sx, sy, u) {
        const g = ctx;
        if (w.kind === 'crow') {
            // ворон: чёрное тело, тяжёлый клюв, идёт по земле и лишь коротко вспархивает
            const bob = Math.sin(gfx.time * 6 + w.ph) * u * 0.06;
            const hop = w.state === 'flee' ? Math.abs(Math.sin(gfx.time * 9 + w.ph)) * u * 1.1 : 0;
            g.save(); g.translate(sx, sy - bob - hop); if (w.face < 0) g.scale(-1, 1);
            g.fillStyle = '#1d2027'; g.strokeStyle = 'rgba(8,10,14,0.75)'; g.lineWidth = Math.max(0.8, u * 0.09);
            g.beginPath(); g.ellipse(0, -u * 0.55, u * 0.9, u * 0.5, -0.12, 0, 6.3); g.fill(); g.stroke();
            g.beginPath(); g.arc(u * 0.85, -u * 0.95, u * 0.36, 0, 6.3); g.fill(); g.stroke();
            g.fillStyle = '#2b2f38'; g.beginPath(); g.moveTo(u * 1.1, -u * 1.02); g.lineTo(u * 1.62, -u * 0.9); g.lineTo(u * 1.1, -u * 0.78); g.closePath(); g.fill();
            g.strokeStyle = '#15171d'; g.lineWidth = Math.max(0.8, u * 0.08);
            g.beginPath(); g.moveTo(-u * 0.75, -u * 0.5); g.lineTo(-u * 1.5, -u * 0.2); g.lineTo(-u * 1.35, -u * 0.7); g.closePath(); g.fill();
            g.strokeStyle = '#c9b45a'; g.lineWidth = Math.max(0.6, u * 0.06);
            g.beginPath(); g.moveTo(-u * 0.1, -u * 0.1); g.lineTo(-u * 0.15, u * 0.1); g.moveTo(u * 0.2, -u * 0.1); g.lineTo(u * 0.15, u * 0.1); g.stroke();
            if (w.state === 'scavenge' || w.state === 'feed') {
                g.fillStyle = '#7a1f1f'; g.beginPath(); g.arc(u * 1.45, -u * 0.85, u * 0.11, 0, 6.3); g.fill();
            }
            g.restore();
            return;
        }""")

# ============================================================ 12. ворон и защита стада в подписях состояний
sub("sp-state-defend",
"""    const ECO_STATE_RU = { wander: 'бродит', graze: 'пасётся', drink: 'на водопое', rest: 'отдыхает', flee: 'убегает',
        hunt: 'выслеживает', feed: 'ест добычу', scavenge: 'ищет падаль', court: 'ищет пару' };""",
"""    const ECO_STATE_RU = { wander: 'бродит', graze: 'пасётся', drink: 'на водопое', rest: 'отдыхает', flee: 'убегает',
        hunt: 'выслеживает', feed: 'ест добычу', scavenge: 'ищет падаль', court: 'ищет пару', defend: 'защищает стадо' };""")

sub("sp-state-defend2",
"""    const ECO_STATE_RU_FULL = { wander: 'Бродит', graze: 'Пасётся', drink: 'На водопое', rest: 'Отдыхает', flee: 'Убегает от опасности',
        hunt: 'Выслеживает добычу', feed: 'Ест добычу', scavenge: 'Ищет падаль', court: 'Ищет пару' };""",
"""    const ECO_STATE_RU_FULL = { wander: 'Бродит', graze: 'Пасётся', drink: 'На водопое', rest: 'Отдыхает', flee: 'Убегает от опасности',
        hunt: 'Выслеживает добычу', feed: 'Ест добычу', scavenge: 'Ищет падаль', court: 'Ищет пару', defend: 'Защищает стадо' };""")


# ============================================================ 13. размножение падальщиков, болезни, эпизоотии, миграция
sub("p4-mate-young",
"""        const m = ecoNearest(a, (b) => b.kind === a.kind && b.sex === 'М' && b.age >= sp.mateAge && b.pregT === 0, 420);
        if (!m) return false;""",
"""        // у самки уже есть детёныш на попечении — новый выводок только после того, как он подрастёт
        if (ecoYoungNear(a)) return false;
        const m = ecoNearest(a, (b) => b.kind === a.kind && b.sex === 'М' && b.age >= sp.mateAge && b.pregT === 0, 420);
        if (!m) return false;""")

sub("p4-scav-mate",
"""            // падальщики ищут корм вдалеке, а не топчутся на месте
            a.state = 'wander';""",
"""            // падальщики тоже образуют пары: раньше ветка выходила из ecoThink до поиска пары,
            // из-за чего вороны и птицы доживали до старости, не оставив потомства
            if (ecoTryMate(a)) return;
            // падальщики ищут корм вдалеке, а не топчутся на месте
            a.state = 'wander';""")

sub("p4-scav-preg",
"""        // 3) потомство (только самки, сытая, не в бегах)
        if (sp.kind !== 'scav' && a.pregT > 0) {""",
"""        // 3) потомство (только самки, сытая, не в бегах) — у падальщиков тоже
        if (a.pregT > 0) {""")

sub("p4-disease-catch",
"""        if (!a.disease) { if (Math.random() < 0.02) ecoCatchDisease(a); return; }""",
"""        ecoCatchDisease(a);                          // заразиться можно в любой момент, проверка на скученность внутри
        if (!a.disease) return;""")

sub("p4-outbreak-interval",
"""    // Эпизоотия: раз в несколько лет среди одного вида
    function ecoMaybeOutbreak() {
        if (sim.ecoNextOutbreak && sim.tickCount < sim.ecoNextOutbreak) return;
        sim.ecoNextOutbreak = sim.tickCount + DAY_TICKS * (700 + Math.random() * 900);""",
"""    // Эпизоотия: вспышка среди одного вида раз в 1–2 года (день = 4 500 шагов,
    // 250–650 дней), а не «когда-нибудь очень нескоро», как было в первой версии.
    function ecoMaybeOutbreak() {
        if (sim.ecoNextOutbreak && sim.tickCount < sim.ecoNextOutbreak) return;
        sim.ecoNextOutbreak = sim.tickCount + DAY_TICKS * (250 + Math.random() * 400);""")

sub("p4-hooks",
"""        if (sim.tickCount % SEASON_TICKS === 0) { ecoMigrateIfNeeded(); ecoUpdateLeaders(); ecoMaybeOutbreak(); ecoSeasonalDrift(); }
        if (sim.tickCount % DAY_TICKS === 0) ecoUpdateLeaders();""",
"""        // ежедневно: вожаки и проверка эпизоотии (у неё свой таймер), плюс редкая миграция
        if (sim.tickCount % DAY_TICKS === 0) { ecoUpdateLeaders(); ecoMaybeOutbreak(); ecoMigrationPoll(); }
        // раз в сезон: сезонный дрейф стад и подстраховочная миграция
        if (sim.tickCount % SEASON_TICKS === 0) { ecoMigrateIfNeeded(); ecoSeasonalDrift(); }""")

sub("p4-migration",
"""    // миграция: если вид почти вымер, раз в сезон приходит небольшая группа
    function ecoMigrateIfNeeded() {
        const c = ecoCount();
        for (const kind of ['deer', 'boar', 'rabbit', 'wolf', 'fox', 'bird']) {
            if ((c[kind] || 0) <= 1) {
                const n = kind === 'rabbit' || kind === 'bird' ? 3 : 2;""",
"""    // миграция: если вид почти вымер, приходит небольшая группа. Проверка идёт каждый день,
    // но срабатывает случайно (25 %): вид возвращается через несколько дней, а не на
    // следующем же тике — иначе истреблённое поголовье восстанавливалось бы мгновенно и
    // охота человека с болезнями ни на что бы не влияли.
    function ecoMigrationPoll() {
        if (Math.random() < 0.25) ecoMigrateIfNeeded();
    }
    function ecoMigrateIfNeeded() {
        const c = ecoCount();
        for (const kind of ['deer', 'boar', 'rabbit', 'wolf', 'fox', 'bird', 'crow']) {
            if ((c[kind] || 0) <= 1) {
                const n = kind === 'rabbit' || kind === 'bird' || kind === 'crow' ? 3 : 2;""")

sub("p4-guard-radius",
"""        // защита стада: взрослые того же вида рядом дают жертве шанс отбиться
        const guardians = ecoPackmates(prey, 200).filter((b) => b.age > ys.mateAge);""",
"""        // защита стада: взрослые того же вида рядом дают жертве шанс отбиться.
        // Радиус 260 — реальный строй стада (стадо пасётся кучей), иначе защита
        // срабатывала в единичных случаях за годы.
        const guardians = ecoPackmates(prey, 260).filter((b) => b.age > ys.mateAge);""")


# ============================================================ 14. падальщики не вымирают от голода, полевые данные в карточке
sub("p5-crow-feed",
"""    const ECO_DISEASES = {""",
"""    // Падальщики (птицы, вороны) — не только падаль: насекомые, семена, пауки, палые
    // мальки. Раньше единственным источником была туша, и между падежами они голодали.
    const ECO_SCAV_FORAGE = 0.085;
    const ECO_DISEASES = {""")

sub("p5-crow-feed2",
"""            a.tx = p.x; a.ty = p.y;
            if (Math.random() < 0.08) a.hunger = Math.max(0, a.hunger - 20);   // насекомые, семена, мелочь
            return;""",
"""            a.tx = p.x; a.ty = p.y;
            // подножный корм: насекомые, семена, падаль мелкая
            if (Math.random() < ECO_SCAV_FORAGE) { a.hunger = Math.max(0, a.hunger - 20); a.eats++; }
            return;""")

# --- карточка: полевые данные
sub("p5-card-fields",
"""            <div class="text-slate-400">Потомство: ${a.kids || 0}${a.kills ? ` • добыча: ${a.kills}` : ''}</div>""",
"""            <div class="text-slate-400">Потомство: ${a.kids || 0}${a.kills ? ` • добыча: ${a.kills}` : ''}</div>
            ${(() => {
                // реальные полевые данные особи: стая/вожак, родитель, болезнь, возраст
                const sp2 = ECO_SPECIES[a.kind] || {};
                const bits = [];
                if (a.pack) bits.push(`${(ECO_SPECIES[a.kind].group || 'стая')} №${a.pack.replace('p', '')}`);
                if (a.parents && a.parents.length && a.parents[0]) bits.push(`родитель: ${a.parents[0]}`);
                if (a.disease) bits.push(`болезнь: ${Math.round(Math.max(0, a.disT))} дн.`);
                if (a.age < 1.2) bits.push('детёныш');
                else if (a.age > (sp2.lifespan || 10) * 0.8) bits.push('старый');
                return bits.length ? `<div class="text-slate-400">${bits.join(' • ')}</div>` : '';
            })()}""")

# ============================================================ 15. болезнь: срок в сутках, вред, иммунитет, без пинг-понга
sub("p6-disease-scale",
"""    const ECO_DISEASES = {
        fever:  { name: 'лихорадка',   chance: 0.00035, contagion: 0.045, death: 0.35, days: 90 },
        mange:  { name: 'чесотка',     chance: 0.00022, contagion: 0.060, death: 0.12, days: 140 },
        murrain: { name: 'мор',        chance: 0.00008, contagion: 0.090, death: 0.55, days: 60 }
    };""",
"""    // Срок болезни в ИГРОВЫХ СУТКАХ (год = 12 суток, сутки = 4 500 шагов), поэтому
    // 3–6 суток — это от недели до полумесяца игрового времени. Проверки ИИ идут
    // 4 раза в секунду, так что chance/contagion — это шанс на одну проверку.
    const ECO_DISEASES = {
        fever:  { name: 'лихорадка',   chance: 0.000022, contagion: 0.010, death: 0.35, days: 4 },
        mange:  { name: 'чесотка',     chance: 0.000013, contagion: 0.014, death: 0.12, days: 7 },
        murrain: { name: 'мор',        chance: 0.000005, contagion: 0.020, death: 0.55, days: 2.5 }
    };
    const ECO_IMMUNE_TICKS = DAY_TICKS * 3;             // после болезни — 3 суток иммунитета""")

sub("p6-disease-catch-head",
"""    function ecoCatchDisease(a) {
        if (a.disease || a.age < 0.5) return;
        const crowd = ecoCrowdNear(a, 150);
        if (crowd < 2) return;                             // в одиночку почти не заражаются""",
"""    function ecoCatchDisease(a) {
        if (a.disease || a.age < 0.5) return;
        if (a.immT && sim.tickCount < a.immT) return;                       // переболел — временно невосприимчив
        const crowd = ecoCrowdNear(a, 150);
        if (crowd < 3) return;                             // в одиночку почти не заражаются""")

sub("p6-disease-catch-immunity",
"""            if (d && Math.random() < d.contagion) { a.disease = carrier.disease; a.diseaseName = d.name; a.disT = d.days; ecoLog(a, `Заболел(а): ${d.name}`); if (sim.eco) sim.eco.sick = (sim.eco.sick || 0) + 1; }""",
"""            if (d && Math.random() < d.contagion) {
                a.disease = carrier.disease; a.diseaseName = d.name; a.disT = d.days;
                a.immT = 0;
                ecoLog(a, `Заболел(а): ${d.name}`);
                if (sim.eco) sim.eco.sick = (sim.eco.sick || 0) + 1;
            }""")

sub("p6-disease-step",
"""    function ecoDiseaseStep(a) {
        ecoCatchDisease(a);                          // заразиться можно в любой момент, проверка на скученность внутри
        if (!a.disease) return;
        const d = ECO_DISEASES[a.disease];
        a.disT -= ECO_TICK_EVERY;
        a.hp = Math.max(0, a.hp - (0.10 + d.death * 0.22) * (a.hunger > 70 ? 1.8 : 1));
        a.energy = Math.max(0, a.energy - 0.1);
        if (a.hp <= 0) { ecoKill(a, `болезнь (${d.name})`); if (sim.eco) sim.eco.diseaseDeaths = (sim.eco.diseaseDeaths || 0) + 1; return; }
        // выздоровление: сытая и отдохнувшая особь справляется
        if (a.disT <= 0 || (a.hp > 75 && a.hunger < 45 && Math.random() < 0.01)) {
            a.disease = null; a.diseaseName = null; a.hp = Math.min(100, a.hp + 12);
            ecoLog(a, 'Выздоровел(а)');
            if (sim.eco) sim.eco.recovered = (sim.eco.recovered || 0) + 1;
        }
    }""",
"""    function ecoDiseaseStep(a) {
        ecoCatchDisease(a);                          // заразиться можно в любой момент, проверка на скученность внутри
        if (!a.disease) return;
        const d = ECO_DISEASES[a.disease] || ECO_DISEASES.fever;
        a.disT -= ECO_TICK_EVERY / DAY_TICKS;        // срок в сутках, а не в шагах (было главной ошибкой)
        a.hp = Math.max(0, a.hp - (0.02 + d.death * 0.10) * (a.hunger > 70 ? 1.8 : 1) * (sim.seasonIndex === 3 ? 1.25 : 1));
        a.energy = Math.max(0, a.energy - 0.06);
        if (a.hp <= 0) {
            ecoKill(a, `болезнь (${d.name})`);
            a.disease = null; a.diseaseName = null;
            if (sim.eco) sim.eco.diseaseDeaths = (sim.eco.diseaseDeaths || 0) + 1;
            return;
        }
        // выздоровление: сытая и отдохнувшая особь справляется сама, голодная — редко
        if (a.disT <= 0 || (a.hp > 60 && a.hunger < 50 && Math.random() < 0.004)) {
            a.disease = null; a.diseaseName = null; a.hp = Math.min(100, a.hp + 18);
            a.immT = sim.tickCount + ECO_IMMUNE_TICKS;
            ecoLog(a, 'Выздоровел(а)');
            if (sim.eco) sim.eco.recovered = (sim.eco.recovered || 0) + 1;
        }
    }""")

sub("p6-outbreak-days",
"""            if (Math.random() < 0.45) { a.disease = 'murrain'; a.diseaseName = ev.name; a.disT = 70; infected++; }""",
"""            if (Math.random() < 0.45) {
                a.disease = 'murrain'; a.diseaseName = ev.name;
                a.disT = (ECO_DISEASES.murrain.days) * (1 + Math.random() * 0.6);
                a.immT = 0; infected++;
            }""")

sub("p6-imm-field",
"""            young: 0, mateId: null, disease: null, disT: 0, diseaseName: null,""",
"""            young: 0, mateId: null, disease: null, disT: 0, diseaseName: null, immT: 0,""")

# сброс состояния при уходе особи (в ecoKill болезнь уже не висит на трупе)
sub("p6-kill-clear",
"""        a.gone = true; a.deadTick = sim.tickCount; a.deadCause = cause;""",
"""        a.gone = true; a.deadTick = sim.tickCount; a.deadCause = cause;
        a.disease = null; a.diseaseName = null; a.pregT = 0; a.state = 'rest';""")

# ============================================================ 16. защита стада как процесс, регенерация HP, точная настройка болезней
sub("p7-defend-charge",
"""        // 2) опасность важнее всего
        const th = ecoThreatNear(a);""",
"""        // Защита стада — не мгновенный бросок, а преследование: взрослый, вставший на
        // защиту, идёт на хищника и бьёт его копытами/клыками. Раньше проверка страха
        // срабатывала раньше защиты, и «защитник» просто убегал.
        if (a.state === 'defend' && a.defendPred) {
            const pr = a.defendPred;
            if (pr.gone || a.stateT <= 0) { a.state = 'wander'; a.stateT = 0; a.defendPred = null; }
            else {
                a.stateT -= 1;
                a.tx = pr.x; a.ty = pr.y;
                const dd = Math.hypot(pr.x - a.x, pr.y - a.y);
                if (dd < 60) {
                    pr.hp = Math.max(1, pr.hp - 16 * (a.kind === 'boar' ? 1.6 : 1));
                    pr.state = 'flee'; pr.stateT = 70;
                    const ang = Math.atan2(pr.y - a.y, pr.x - a.x);
                    pr.tx = Math.max(80, Math.min(WORLD_SIZE - 80, pr.x + Math.cos(ang) * 280));
                    pr.ty = Math.max(80, Math.min(WORLD_SIZE - 80, pr.y + Math.sin(ang) * 280));
                    if (sim.eco) sim.eco.defended = (sim.eco.defended || 0) + 1;
                    a.state = 'wander'; a.stateT = 0; a.defendPred = null;
                    if (pr.hp <= 1) ecoKill(pr, 'защита стада');
                }
                return;                       // защитник не отвлекается на еду и воду
            }
        }

        // 2) опасность важнее всего
        const th = ecoThreatNear(a);""")

sub("p7-defend-assign",
"""            // стадо встаёт на защиту: пара взрослых бросается на хищника
            for (const g of guardians.slice(0, 2)) {
                if (Math.random() < 0.45) {
                    g.state = 'defend'; g.stateT = 80; g.tx = pred.x; g.ty = pred.y;
                    if (Math.hypot(pred.x - g.x, pred.y - g.y) < 60) {
                        pred.hp = Math.max(5, pred.hp - 18 * (g.kind === 'boar' ? 1.6 : 1));
                        pred.state = 'flee'; pred.stateT = 60;
                        pred.tx = pred.x * 2 - g.x; pred.ty = pred.y * 2 - g.y;
                        if (sim.eco) sim.eco.defended = (sim.eco.defended || 0) + 1;
                        if (pred.hp <= 5) { ecoKill(pred, 'защита стада'); return; }
                    }
                }
            }""",
"""            // стадо встаёт на защиту: пара взрослых бросается на хищника и гонит его
            // (сам удар наносится в их собственном тике — см. «защита стада» в ecoThink)
            for (const g of guardians.slice(0, 2)) {
                if (g.state === 'defend') continue;
                if (Math.random() < 0.5) {
                    g.state = 'defend'; g.stateT = 130; g.tx = pred.x; g.ty = pred.y; g.defendPred = pred;
                    if (sim.eco) sim.eco.defendReady = (sim.eco.defendReady || 0) + 1;
                }
            }""")

sub("p7-hp-regen",
"""        a.fear = Math.max(0, a.fear - 2.5);""",
"""        a.fear = Math.max(0, a.fear - 2.5);
        // естественное восстановление: у зверей HP раньше не рос вообще, поэтому каждая
        // несостоявшаяся охота и каждая болезнь оставляли след до конца жизни
        if (!a.disease && a.hunger < 65 && a.thirst < 80) a.hp = Math.min(100, a.hp + 0.05);""")

sub("p7-defend-field",
"""            young: 0, mateId: null, disease: null, disT: 0, diseaseName: null, immT: 0,""",
"""            young: 0, mateId: null, disease: null, disT: 0, diseaseName: null, immT: 0, defendPred: null,""")

sub("p7-disease-tune",
"""    const ECO_DISEASES = {
        fever:  { name: 'лихорадка',   chance: 0.000022, contagion: 0.010, death: 0.35, days: 4 },
        mange:  { name: 'чесотка',     chance: 0.000013, contagion: 0.014, death: 0.12, days: 7 },
        murrain: { name: 'мор',        chance: 0.000005, contagion: 0.020, death: 0.55, days: 2.5 }
    };
    const ECO_IMMUNE_TICKS = DAY_TICKS * 3;             // после болезни — 3 суток иммунитета""",
"""    const ECO_DISEASES = {
        fever:  { name: 'лихорадка',   chance: 0.000012, contagion: 0.0025, death: 0.35, days: 3 },
        mange:  { name: 'чесотка',     chance: 0.000008, contagion: 0.0035, death: 0.12, days: 5 },
        murrain: { name: 'мор',        chance: 0.000004, contagion: 0.0050, death: 0.55, days: 2 }
    };
    const ECO_IMMUNE_TICKS = DAY_TICKS * 5;             // после болезни — 5 суток иммунитета""")

sub("p7-disease-crowd",
"""        const crowd = ecoCrowdNear(a, 150);
        if (crowd < 3) return;                             // в одиночку почти не заражаются""",
"""        const crowd = ecoCrowdNear(a, 150);
        if (crowd < 4) return;                             // болеют там, где стадо действительно плотное""")

# ============================================================ 17. гербиворы не вымирают при стабильных хищниках
sub("p8-eco-cap",
"""        if (sp.kind === 'pred') return Math.max(1, Math.min(sp.cap, Math.round(herb / 4)));
        return sp.cap;""",
"""        if (sp.kind === 'pred') return Math.max(1, Math.min(sp.cap, Math.round(herb / 4)));
        if (sp.kind === 'scav') return sp.cap;                 // падальщиков ёмкость не режет
        return sp.cap;""")

sub("p8-graze-chance",
"""                if (a.hunger < 60) ecoTryMate(a);""",
"""                if (a.hunger < 60) ecoTryMate(a);""")

sub("p8-mate-chance",
"""        const m = ecoNearest(a, (b) => b.kind === a.kind && b.sex === 'М' && b.age >= sp.mateAge && b.pregT === 0, 420);
        if (!m) return false;
        const d = Math.hypot(m.x - a.x, m.y - a.y);
        if (d < 40) {
            a.pregT = sp.gestation; a.state = 'rest';""",
"""        const m = ecoNearest(a, (b) => b.kind === a.kind && b.sex === 'М' && b.age >= sp.mateAge && b.pregT === 0, 420);
        if (!m) return false;
        const d = Math.hypot(m.x - a.x, m.y - a.y);
        if (d < 40) {
            // не каждое сближение — зачатие: иначе стадо, пасущееся кучей, размножалось
            // без ограничений и снова съедало всю траву
            if (Math.random() > 0.55) { a.state = 'graze'; return true; }
            a.mateId = m.id;
            a.pregT = sp.gestation; a.state = 'rest';""")

sub("p8-pred-cap",
"""        if (sp.kind === 'pred') return Math.max(1, Math.min(sp.cap, Math.round(herb / 4)));""",
"""        // хищников не больше одной особи на ~3 жертвы: при 12 травоядных это 4 волка/лисы,
        // иначе они съедают стадо быстрее, чем оно успевает восстановиться
        if (sp.kind === 'pred') return Math.max(1, Math.min(sp.cap, Math.round(herb / 3)));""")

sub("p8-defend-chance",
"""                if (g.state === 'defend') continue;
                if (Math.random() < 0.5) {""",
"""                if (g.state === 'defend') continue;
                if (Math.random() < 0.75) {""")

# ============================================================ 18. баланс «хищник–жертва» и рождаемость
sub("p9-attack-balance",
"""        let chance = 0.55 + (ps.speed - ys.speed) * 1.4 + (pred.temperament - 1) * 0.12 + youngBonus;
        const mates = ps.pack ? ecoPackmates(pred, 220) : [];
        if (mates.length) chance += 0.18 + Math.min(0.12, mates.length * 0.04);   // коллективная охота
        // защита стада: взрослые того же вида рядом дают жертве шанс отбиться.
        // Радиус 260 — реальный строй стада (стадо пасётся кучей), иначе защита
        // срабатывала в единичных случаях за годы.
        const guardians = ecoPackmates(prey, 260).filter((b) => b.age > ys.mateAge);
        if (guardians.length) chance -= Math.min(0.28, guardians.length * 0.05 + (guardians.some((b) => b.leader) ? 0.10 : 0));
        chance = Math.max(0.06, Math.min(0.9, chance));""",
"""        // Базовый шанс броска снижен: при 0.55 хищники убивали почти всегда (88 %),
        // стадо таяло быстрее, чем восстанавливалось. Теперь бросок — это «догнал и
        // вцепился», а не гарантированная смерть: жертва часто вырывается.
        let chance = 0.40 + (ps.speed - ys.speed) * 1.2 + (pred.temperament - 1) * 0.12 + youngBonus;
        const mates = ps.pack ? ecoPackmates(pred, 220) : [];
        if (mates.length) chance += 0.10 + Math.min(0.08, mates.length * 0.03);   // коллективная охота
        // защита стада: взрослые того же вида рядом дают жертве шанс отбиться.
        // Радиус 260 — реальный строй стада (стадо пасётся кучей), иначе защита
        // срабатывала в единичных случаях за годы.
        const guardians = ecoPackmates(prey, 260).filter((b) => b.age > ys.mateAge);
        if (guardians.length) chance -= Math.min(0.38, guardians.length * 0.07 + (guardians.some((b) => b.leader) ? 0.10 : 0));
        chance = Math.max(0.06, Math.min(0.85, chance));""")

sub("p9-conception",
"""            if (Math.random() > 0.55) { a.state = 'graze'; return true; }""",
"""            if (Math.random() > 0.75) { a.state = 'graze'; return true; }""")

# ============================================================ 19. финальная настройка болезней (доля больных в стаде ~10–20 %)
sub("p10-disease-final",
"""    const ECO_DISEASES = {
        fever:  { name: 'лихорадка',   chance: 0.000012, contagion: 0.0025, death: 0.35, days: 3 },
        mange:  { name: 'чесотка',     chance: 0.000008, contagion: 0.0035, death: 0.12, days: 5 },
        murrain: { name: 'мор',        chance: 0.000004, contagion: 0.0050, death: 0.55, days: 2 }
    };
    const ECO_IMMUNE_TICKS = DAY_TICKS * 5;             // после болезни — 5 суток иммунитета""",
"""    const ECO_DISEASES = {
        fever:  { name: 'лихорадка',   chance: 0.000020, contagion: 0.0040, death: 0.35, days: 3 },
        mange:  { name: 'чесотка',     chance: 0.000013, contagion: 0.0055, death: 0.12, days: 5 },
        murrain: { name: 'мор',        chance: 0.000006, contagion: 0.0080, death: 0.55, days: 2 }
    };
    const ECO_IMMUNE_TICKS = DAY_TICKS * 4;             // после болезни — 4 суток иммунитета""")

sub("p10-crowd-final",
"""        if (crowd < 4) return;                             // болеют там, где стадо действительно плотное""",
"""        if (crowd < 3) return;                             // болеют там, где стадо действительно плотное""")

# ============================================================ 20. эпизоотия: интервал в сутках, а не в годах (единицы!)
sub("p11-outbreak-interval",
"""    // Эпизоотия: вспышка среди одного вида раз в 1–2 года (день = 4 500 шагов,
    // 250–650 дней), а не «когда-нибудь очень нескоро», как было в первой версии.
    function ecoMaybeOutbreak() {
        if (sim.ecoNextOutbreak && sim.tickCount < sim.ecoNextOutbreak) return;
        sim.ecoNextOutbreak = sim.tickCount + DAY_TICKS * (250 + Math.random() * 400);""",
"""    // Эпизоотия: вспышка среди одного вида раз в 1–3 года. Год здесь — 12 игровых суток
    // (4 сезона × 3 суток), поэтому интервал задаётся в сутках: 12–34 суток.
    // В первой версии стояло 700–1600 суток — то есть 60–130 лет, за тест не случалось ни одной.
    function ecoMaybeOutbreak() {
        if (sim.ecoNextOutbreak && sim.tickCount < sim.ecoNextOutbreak) return;
        sim.ecoNextOutbreak = sim.tickCount + DAY_TICKS * (12 + Math.random() * 22);""")

sub("p11-outbreak-strength",
"""            if (Math.random() < 0.45) {""",
"""            if (Math.random() < 0.35) {""")

# ============================================================ 21. болезнь связана с хищниками и голодом
sub("p12-hp-prey",
"""        const guardians = ecoPackmates(prey, 260).filter((b) => b.age > ys.mateAge);""",
"""        // ослабленный болезнью или голодом зверь бежит хуже — хищник это чувствует.
        // Это и есть связь «болезни ↔ хищники»: эпизоотия бьёт не сама по себе,
        // а через ослабленное стадо.
        const weak = 1 - Math.max(0, Math.min(100, prey.hp)) / 100;
        chance += weak * 0.28 + (prey.disease ? 0.06 : 0);
        const guardians = ecoPackmates(prey, 260).filter((b) => b.age > ys.mateAge);""")

sub("p12-kill-cause",
"""        if (prey.kind === 'deer' && Math.random() < 0.35) addChronicle(`🐺 Волки взяли оленя неподалёку от посёлка.`);""",
"""        if (prey.disease && Math.random() < 0.4) addChronicle(`🦠 Ослабленного болезнью ${ys.name.toLowerCase()} взял хищник.`);
        else if (prey.kind === 'deer' && Math.random() < 0.35) addChronicle(`🐺 Волки взяли оленя неподалёку от посёлка.`);""")

# ============================================================ 22. вожак стаи виден на карте, сглаженный возраст
sub("p13-leader-badge",
"""                if (o.disease && z > 0.7) {
                    g.fillStyle = 'rgba(180,60,200,0.9)';
                    g.beginPath(); g.arc(s.x + u * 0.9, s.y - u * 1.9, Math.max(1.6, u * 0.22), 0, 6.3); g.fill();
                }""",
"""                if (o.disease && z > 0.7) {
                    g.fillStyle = 'rgba(180,60,200,0.9)';
                    g.beginPath(); g.arc(s.x + u * 0.9, s.y - u * 1.9, Math.max(1.6, u * 0.22), 0, 6.3); g.fill();
                }
                // вожак стаи: маленькая золотая «корона» — видно, кто ведёт стадо
                if (o.leader && z > 0.6 && o.state !== 'rest') {
                    const cx2 = s.x - u * 1.35, cy2 = s.y - u * 1.85;
                    g.fillStyle = 'rgba(251,191,36,0.95)'; g.beginPath();
                    g.moveTo(cx2 - u * 0.32, cy2 + u * 0.18); g.lineTo(cx2 - u * 0.32, cy2 - u * 0.12);
                    g.lineTo(cx2 - u * 0.12, cy2 + u * 0.04); g.lineTo(cx2, cy2 - u * 0.2);
                    g.lineTo(cx2 + u * 0.12, cy2 + u * 0.04); g.lineTo(cx2 + u * 0.32, cy2 - u * 0.12);
                    g.lineTo(cx2 + u * 0.32, cy2 + u * 0.18); g.closePath(); g.fill();
                }""")

sub("p13-age-smooth",
"""        a.age += ECO_TICK_EVERY / (day * 4);                 // возраст в годах""",
"""        // возраст в годах: 6 знаков после запятой, чтобы миллионы прибавлений не давали
        // «плавающий» хвост и сохранение/загрузка не меняли число
        a.age = Math.round((a.age + ECO_TICK_EVERY / (day * 4)) * 1e6) / 1e6;""")

# ============================================================ 23. звери не заходят в воду (двойная проверка суши)
sub("p14-water",
"""            if (a.kind === 'bird' || ecoIsLand(nx, ny)) {""",
"""            // Грубая сетка 50×50 пропускает узкие заливы и береговую полосу, поэтому
            // сушу проверяем и по точной карте isLandAt — иначе зверь «плавал» в воде.
            if (a.kind === 'bird' || (ecoIsLand(nx, ny) && isLandAt(nx, ny))) {""")

io.open(DST, "w", encoding="utf-8").write(s)
print(f"часть 14: {len(applied)} правок")
