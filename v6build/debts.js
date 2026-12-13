    // ---- Долги и кабала ---------------------------------------------------
    // Деньги в мире были, но не было долга: голодный не мог занять, богатый
    // не мог дать в рост, и человек, у которого всё плохо, не попадал в
    // зависимость. Преступность рождалась из нужды «сама по себе», без
    // истории о том, кому и чем он обязан.
    //
    // Здесь: заём под процент, срок возврата, отработка долга трудом,
    // переход в кабалу (долг отрабатывается на двор кредитора), прощение
    // долга роднёй и сходом. Долг — это отношение двух людей, а не число в банке.

    const DEBT_RATE = 0.12;          // процент за срок
    const DEBT_DAYS = 6;             // срок возврата
    const BOND_DAYS = 12;            // сколько длится кабала, если не расплатился

    function debtInit() {
        if (!Array.isArray(sim.debts)) sim.debts = [];
        if (!sim.debtStats) sim.debtStats = { given: 0, repaid: 0, defaulted: 0, bonds: 0, forgiven: 0 };
    }

    // Может ли человек дать в долг: не голоден сам, есть чем поделиться.
    function debtCanLend(p, amount) {
        return p && p.hp > 0 && (p.wealth || 0) - amount > 4 && (p.hunger || 0) < 80 &&
            p.legalStatus !== 'В тюрьме';
    }

    // Кто готов занять: без денег и без еды — нужда, а не каприз.
    function debtNeeds(p) {
        if (!p || p.hp <= 0 || !isAdult(p)) return 0;
        if (p.legalStatus === 'В тюрьме' || p.debt || p.bond) return 0;
        const poor = (p.wealth || 0) < 3;
        const hungry = (p.hunger || 0) > 62;
        if (!poor && !hungry) return 0;
        return (hungry ? 2 : 1) + (poor ? 1.5 : 0) + ((p.emo && p.emo.stress) || 0) / 160;
    }

    // Сделка: сумма, срок, процент. Заём не «бесплатный»: возвращать больше.
    function debtMake(borrower, lender, amount, why) {
        debtInit();
        amount = Math.max(2, Math.round(amount * 10) / 10);
        if (!borrower || !lender || borrower === lender) return null;
        if (!debtCanLend(lender, amount)) return null;
        if ((borrower.debt || borrower.bond)) return null;
        lender.wealth = Number(((lender.wealth || 0) - amount).toFixed(1));
        borrower.wealth = Number(((borrower.wealth || 0) + amount).toFixed(1));
        const d = {
            id: 'D' + (sim.debts.length + 1) + '-' + Math.floor(Math.random() * 900 + 100),
            borrowerId: borrower.id, borrowerName: borrower.name,
            lenderId: lender.id, lenderName: lender.name,
            amount, rate: DEBT_RATE, due: sim.tickCount + DAY_TICKS * DEBT_DAYS,
            started: sim.tickCount, why: why || 'нужда',
            paid: 0, tries: 0, stage: 'долг'
        };
        sim.debts.push(d);
        borrower.debt = d.id;
        sim.debtStats.given++;
        recordPersonCausalEvent(borrower, 15, `Занял(а) ${amount} у ${lender.name}`, lender.name, 7.8);
        recordPersonCausalEvent(lender, 15, `Дал(а) в долг ${borrower.name}`, borrower.name, 6.4);
        // заём сближает на время — кредитор надеется получить обратно
        const r1 = relGet(lender, borrower.id, true); r1.a = Math.min(100, r1.a + 6);
        addChronicle(`💰 ${borrower.name} занял(а) ${amount} у ${lender.name} — отдать до ${DEBT_DAYS} дн.`);
        return d;
    }

    // Расплата: по возможности целиком, иначе частями.
    function debtRepay(d, amount) {
        if (!d || d.stage !== 'долг') return 0;
        const borrower = sim.people.find((p) => p.id === d.borrowerId);
        const lender = sim.people.find((p) => p.id === d.lenderId);
        if (!borrower || borrower.hp <= 0) return 0;
        const owed = debtOwed(d);
        const pay = Math.min(amount, Math.max(0, borrower.wealth || 0), owed);
        if (pay <= 0) return 0;
        borrower.wealth = Number(((borrower.wealth || 0) - pay).toFixed(1));
        if (lender && lender.hp > 0) lender.wealth = Number(((lender.wealth || 0) + pay).toFixed(1));
        d.paid = Number((d.paid + pay).toFixed(1));
        if (d.paid >= owed - 0.05) {
            d.stage = 'возвращён';
            borrower.debt = null;
            sim.debtStats.repaid++;
            if (lender) { const r = relGet(lender, borrower.id, true); r.a = Math.min(100, r.a + 12); }
            const rb = relGet(borrower, d.lenderId, true); rb.a = Math.min(100, rb.a + 10);
            recordPersonCausalEvent(borrower, 15, `Вернул(а) долг ${d.lenderName}`, d.lenderName, 8.2);
            addChronicle(`✅ ${borrower.name} вернул(а) долг ${d.lenderName} — ${d.paid} монет.`);
        } else {
            addChronicle(`💵 ${borrower.name} отдал(а) часть долга ${d.lenderName}: ${d.paid}/${owed}.`);
        }
        return pay;
    }

    function debtOwed(d) {
        if (!d) return 0;
        return Number((d.amount * (1 + d.rate) - d.paid).toFixed(1));
    }

    // Кабала: не расплатился — идёшь отрабатывать на двор кредитора.
    // Это не рабство навсегда: отработал срок — свободен, долг закрыт.
    function debtBond(d) {
        const borrower = sim.people.find((p) => p.id === d.borrowerId);
        if (!borrower) return false;
        d.stage = 'кабала';
        d.bondUntil = sim.tickCount + DAY_TICKS * BOND_DAYS;
        borrower.bond = { debtId: d.id, lenderId: d.lenderId, lenderName: d.lenderName, until: d.bondUntil };
        borrower.debt = null;
        borrower.bonded = true;
        sim.debtStats.bonds++;
        sim.debtStats.defaulted++;
        // кабала бьёт по гордости и по доверию к миру
        psyImpulse(borrower, 'hope', -25); psyImpulse(borrower, 'resent', 30); psyImpulse(borrower, 'conf', -20);
        recordPersonCausalEvent(borrower, 15, `Пошёл(ла) в кабалу к ${d.lenderName}`, d.lenderName, 9.2);
        const r = relGet(borrower, d.lenderId, true); r.a = Math.max(-100, r.a - 25);
        addChronicle(`⛓️ ${borrower.name} не смог(ла) вернуть долг ${d.lenderName} и пошёл(шла) в кабалу на ${BOND_DAYS} дн.`);
        return true;
    }

    // Долг прощают: родня, если очень просят, и сход — за прежние заслуги.
    function debtForgive(d, by) {
        if (!d || (d.stage !== 'долг' && d.stage !== 'кабала')) return false;
        const borrower = sim.people.find((p) => p.id === d.borrowerId);
        if (!borrower) return false;
        d.stage = 'прощён';
        borrower.debt = null;
        borrower.bond = null;
        borrower.bonded = false;
        sim.debtStats.forgiven++;
        psyImpulse(borrower, 'hope', 22); psyImpulse(borrower, 'resent', -18);
        const r = relGet(borrower, d.lenderId, true); r.a = Math.min(100, r.a + 20);
        recordPersonCausalEvent(borrower, 15, `Долг прощён — ${by || d.lenderName}`, by || d.lenderName, 8.8);
        addChronicle(`🕊️ ${d.lenderName} простил(а) долг ${borrower.name}${by ? ` (просил(а) ${by})` : ''}.`);
        return true;
    }

    // Дневной шаг: нужда просит займа, кредитор соглашается, срок подходит.
    function debtDay() {
        debtInit();
        for (const d of sim.debts.slice()) {
            if (d.stage !== 'долг' && d.stage !== 'кабала') continue;
            const borrower = sim.people.find((p) => p.id === d.borrowerId);
            const lender = sim.people.find((p) => p.id === d.lenderId);
            if (!borrower || borrower.hp <= 0) { d.stage = 'закрыт'; continue; }

            // кабала: каждый день часть «уходит в счёт»; когда срок кончился — долг закрыт
            if (d.stage === 'кабала') {
                if (sim.tickCount >= (d.bondUntil || 0)) {
                    d.stage = 'отработан';
                    borrower.bond = null; borrower.bonded = false;
                    if (borrower.debt === d.id) borrower.debt = null;
                    psyImpulse(borrower, 'hope', 16);
                    recordPersonCausalEvent(borrower, 15, `Отработал(а) кабалу у ${d.lenderName}`, d.lenderName, 8.0);
                    addChronicle(`🔓 ${borrower.name} отработал(а) кабалу у ${d.lenderName} и снова свободен(на).`);
                }
                continue;
            }

            // кредитор умер — долг переходит к его родне или прощается
            if (!lender || lender.hp <= 0) {
                const heir = sim.people.find((p) => p !== borrower && p.hp > 0 && isRelative(p, lender || {}));
                if (heir) { d.lenderId = heir.id; d.lenderName = heir.name; addChronicle(`📜 Долг ${borrower.name} перешёл к ${heir.name} по наследству.`); }
                else debtForgive(d, 'смерть кредитора');
                continue;
            }

            // пытается отдать (без остатка на еду не отдаёт)
            const spare = (borrower.wealth || 0) - 2;
            if (spare > 0 && d.stage === 'долг') debtRepay(d, spare);
            if (d.stage !== 'долг') continue;

            // срок вышел — кабала, если есть куда идти; иначе ещё один срок с процентом
            if (sim.tickCount >= d.due) {
                d.tries++;
                if (d.tries >= 2) { debtBond(d); continue; }
                d.amount = Number((d.amount * 1.15).toFixed(1));
                d.due = sim.tickCount + DAY_TICKS * Math.max(3, DEBT_DAYS - d.tries * 2);
                addChronicle(`⏳ ${borrower.name} не вернул(а) долг в срок — ${d.lenderName} добавил(а) проценты.`);
                const r = relGet(lender, borrower.id, true); r.a = Math.max(-100, r.a - 14);
            }
        }
        // новые займы: кто в нужде, ищет, у кого есть
        const needy = sim.people.filter(debtNeeds).sort((a, b) => debtNeeds(b) - debtNeeds(a)).slice(0, 2);
        for (const b of needy) {
            if (b.debt || b.bond) continue;
            const lenders = sim.people.filter((p) => p !== b && p.hp > 0 && isAdult(p) &&
                p.legalStatus !== 'В тюрьме' && debtCanLend(p, 5) && (relGet(b, p.id, false) || { a: 0 }).a > -20);
            if (!lenders.length) continue;
            // скорее займёт у родни или у того, кому доверяет
            lenders.sort((x, y) => ((isRelative(b, y) ? 30 : 0) + (relGet(b, y.id, false) || { a: 0 }).a)
                - ((isRelative(b, x) ? 30 : 0) + (relGet(b, x.id, false) || { a: 0 }).a));
            const lender = lenders[0];
            const amount = Math.min(9, Math.max(3, Math.round((lender.wealth || 0) * 0.22)));
            debtMake(b, lender, amount, (b.hunger || 0) > 62 ? 'голод' : 'нужда');
        }
        // кабала не должна расти: если долгов слишком много, новых не даём
        sim.debts = sim.debts.filter((d) => !['отработан', 'закрыт'].includes(d.stage) ||
            sim.tickCount - (d.started || 0) < DAY_TICKS * 60);
        if (sim.debts.length > 60) sim.debts = sim.debts.filter((d) => d.stage === 'долг' || d.stage === 'кабала').slice(-60);
    }

    // Кабала видна в жизни: человек работает на двор кредитора, а не сам по себе.
    function debtBondTick(p) {
        if (!p || !p.bond) return false;
        const until = p.bond.until || 0;
        if (sim.tickCount >= until) {
            // за него закрыли долг или срок вышел — освобождается
            const d = sim.debts.find((x) => x.id === p.bond.debtId);
            if (d && d.stage === 'кабала') d.stage = 'отработан';
            p.bond = null; p.bonded = false;
            return false;
        }
        // кредитор мог умереть или уйти из мира: кабала держится на долге, а не на нём
        const lender = sim.people.find((q) => q.id === p.bond.lenderId && q.hp > 0) || null;
        if (!lender) {
            // хозяина нет — отработка теряет смысл, долг закрывается
            const d0 = (sim.debts || []).find((x) => x.id === p.bond.debtId);
            if (d0 && d0.stage === 'кабала') d0.stage = 'закрыт';
            p.bond = null; p.bonded = false;
            return false;
        }
        const L = p.life || lifeInit(p);
        // работа на двор кредитора: тяжёлый труд, но не «магия из таблицы»
        if (L.act === 'idle' || L.act === 'wander') {
            lifeGo(p, L, 'chop', { x: lender.x + 18, y: lender.y + 10 }, 500);
        }
        return true;
    }

    function debtCardHtml(p) {
        if (!p) return '';
        const rows = [];
        const d = (sim.debts || []).find((x) => x.id === p.debt);
        if (d && d.stage === 'долг') {
            const owed = debtOwed(d);
            const left = Math.max(0, Math.round((d.due - sim.tickCount) / DAY_TICKS));
            rows.push(`<div>Долг: <b class="text-amber-200">${owed}</b> у ${grEsc(d.lenderName)}`
                + ` · <span class="text-slate-400">${left} дн. до срока</span></div>`);
        }
        if (p.bond) {
            const left = Math.max(0, Math.round((p.bond.until - sim.tickCount) / DAY_TICKS));
            rows.push(`<div class="text-rose-200">⛓️ В кабале у ${grEsc(p.bond.lenderName)} — ещё ${left} дн.</div>`);
        }
        const lends = (sim.debts || []).filter((x) => x.lenderId === p.id && x.stage === 'долг');
        if (lends.length) {
            const total = lends.reduce((s, x) => s + debtOwed(x), 0);
            rows.push(`<div>Дал(а) в долг: <b class="text-emerald-200">${Math.round(total)}</b>`
                + ` · <span class="text-slate-400">${lends.length} чел.</span></div>`);
        }
        if (!rows.length) return '';
        return `<div class="rounded-lg bg-amber-900/20 border border-amber-400/20 p-1.5 text-[10px] space-y-0.5">
            <div class="font-semibold text-amber-300">💰 Долги</div>${rows.join('')}</div>`;
    }
