#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Оптимизация рендера: evolution_sim_fixed.html -> evolution_sim_optimized.html"""
import io

SRC = "/home/user/evolution_sim_fixed.html"
DST = "/home/user/evolution_sim_optimized.html"

s = io.open(SRC, encoding="utf-8").read()
applied = []


def sub(tag, old, new, count=1):
    global s
    n = s.count(old)
    if n != count:
        raise SystemExit(f"[{tag}] якорь найден {n} раз(а), ожидалось {count}:\n{old[:200]}")
    s = s.replace(old, new, count)
    applied.append(tag)


# --------------------------------------------------------------- 1. новые поля gfx
sub("gfx-fields",
"""        clouds: [], sprites: {}, sq: { b: 2, t: 1 }, sqTier: 0, settleKey: '', flash: 0""",
"""        clouds: [], sprites: {}, sq: { b: 2, t: 1 }, sqTier: 0, settleKey: '', flash: 0,
        // --- производительность рендера ---
        q: 3,                 // текущий уровень качества 0..3 (адаптивный)
        tuftCap: 1e9,         // сколько пучков травы рисовать
        workMs: 0, qTimer: 0, // время кадра и таймер гистерезиса
        texVer: 0, layerKey: '', terrainLayer: null,  // кэш базового слоя земли
        treeCache: new Map(), glowCache: {}""")

# --------------------------------------------------------------- 2. версия текстуры
sub("tex-version",
"""        paintTerrainTextures(seed);""",
"""        paintTerrainTextures(seed);
        gfx.texVer = (gfx.texVer || 0) + 1;      // текстура мира пересоздана — кэш слоя земли невалиден
        gfx.layerKey = '';""")

# --------------------------------------------------------------- 3. dpr по уровню качества
sub("resize-dpr",
"""        const dpr = Math.min(window.devicePixelRatio || 1, gfx.lowQ ? 1 : 2);""",
"""        // dpr зависит от уровня качества: 3 -> до 2, 2 -> 1.5, 1 и ниже -> 1
        const dprCap = gfx.q >= 3 ? 2 : gfx.q === 2 ? 1.5 : 1;
        const dpr = Math.min(window.devicePixelRatio || 1, dprCap);""")

# --------------------------------------------------------------- 4. адаптивное качество вместо разового флага
sub("quality-controller",
"""        // адаптивное качество: на слабых устройствах отключаем дорогие эффекты
        gfx.ema = gfx.ema ? gfx.ema * 0.95 + dt * 0.05 : dt;
        if (!gfx.lowQ && gfx.time > 4 && gfx.ema > 0.045) {
            gfx.lowQ = true; gfx.lowQTime = gfx.time; resizeCanvas();
        } else if (gfx.lowQ && gfx.time - gfx.lowQTime > 8 && gfx.ema < 0.032) {
            // раньше флаг ставился один раз и навсегда: после одного лага (или фоновой
            // вкладки) облака, блики и трава отключались до перезагрузки страницы
            gfx.lowQ = false; gfx.ema = 0.02; resizeCanvas();
        }""",
"""        // качество пересчитывается в mainLoop по реальному времени кадра (updateQuality)""")

sub("quality-func",
"""    function renderWorld() {""",
"""    // =========================================================================
    // Адаптивное качество: 3 — всё, 2 — без детализации земли, 1 — без травы/облаков/бликов,
    // 0 — минимум (dpr 1). Уровень меняется по фактическому времени кадра с гистерезисом,
    // поэтому лаг от фоновой вкладки или разовой просадки больше не «залипает» навсегда.
    // =========================================================================
    const QUALITY_LABEL = ['минимальное', 'низкое', 'среднее', 'высокое'];
    function setQuality(q, silent) {
        q = Math.max(0, Math.min(3, q | 0));
        if (q === gfx.q) return;
        const was = gfx.q;
        gfx.q = q;
        gfx.lowQ = q < 2;                       // старые проверки по всему коду продолжают работать
        gfx.tuftCap = q >= 3 ? 1e9 : q === 2 ? 1100 : 0;
        resizeCanvas();
        paintQualityBtn();
        if (!silent && Math.abs(q - was) >= 1) showToast(`⚙️ Качество графики: ${QUALITY_LABEL[q]}`);
    }
    function paintQualityBtn() {
        const b = document.getElementById('btnQuality');
        if (b) b.textContent = `\u2699\ufe0f Графика: ${QUALITY_LABEL[gfx.q]}`;
    }
    function updateQuality() {
        if (gfx.fixedQuality !== undefined) return;   // ручная фиксация уровня (отладка/тесты)
        if (document.hidden || gfx.time < 3) return;
        gfx.qTimer += 1;
        if (gfx.qTimer < 45) return;                  // ~0.75 с при 60 fps, ~3 с при 15 fps — успеваем отреагировать
        gfx.qTimer = 0;
        const ms = gfx.workMs;
        if (ms > 15 && gfx.q > 0) setQuality(gfx.q - 1);
        else if (ms < 7.5 && gfx.q < 3) setQuality(gfx.q + 1);
    }

    function renderWorld() {""")

# --------------------------------------------------------------- 5. кэш базового слоя земли
sub("terrain-cache",
"""        g.drawImage(TX, 0, 0, WORLD_SIZE, WORLD_SIZE);
        // сезонный оттенок
        const tint = mixC(SEASON_TINT[si], SEASON_TINT[ni], bw);
        g.globalCompositeOperation = 'multiply'; g.fillStyle = rgbStr(tint); g.fillRect(-WORLD_SIZE * 8, -WORLD_SIZE * 8, WORLD_SIZE * 17, WORLD_SIZE * 17); g.globalCompositeOperation = 'source-over';
        if (snowAmt > 0.01) { g.globalAlpha = snowAmt * 0.92; g.drawImage(SN, 0, 0, WORLD_SIZE, WORLD_SIZE); g.globalAlpha = 1; }
        g.globalAlpha = (0.55 + 0.35 * Math.sin(T * 1.25)) * (1 - snowAmt * 0.4); g.drawImage(FM, 0, 0, WORLD_SIZE, WORLD_SIZE); g.globalAlpha = 1;""",
"""        // Базовый слой земли (текстура + сезонный оттенок + снег) собирается один раз
        // и переиспользуется: раньше каждый кадр шёл полноэкранный multiply-проход
        // в мировых координатах — самый дорогой вызов в renderWorld.
        // оттенок квантуем: иначе плавный переход сезона менял бы ключ кэша каждый кадр
        const bwq = Math.round(bw * 16) / 16;
        const tint = mixC(SEASON_TINT[si], SEASON_TINT[ni], bwq);
        const tintStr = rgbStr(tint);
        const snowQ = snowAmt > 0.01 ? Math.round(snowAmt * 24) / 24 * 0.92 : 0;
        const layerKey = (farMode ? 'h' : 'f') + gfx.texVer + '|' + tintStr + '|' + Math.round(snowQ * 24);
        if (gfx.layerKey !== layerKey || !gfx.terrainLayer) {
            if (!gfx.terrainLayer || gfx.terrainLayer.width !== TX.width) {
                gfx.terrainLayer = document.createElement('canvas');
                gfx.terrainLayer.width = TX.width; gfx.terrainLayer.height = TX.height;
            }
            const L = gfx.terrainLayer, q = L.getContext('2d');
            q.setTransform(1, 0, 0, 1, 0, 0); q.globalAlpha = 1; q.globalCompositeOperation = 'source-over';
            q.clearRect(0, 0, L.width, L.height);
            q.drawImage(TX, 0, 0, L.width, L.height);
            q.globalCompositeOperation = 'multiply'; q.fillStyle = tintStr; q.fillRect(0, 0, L.width, L.height);
            q.globalCompositeOperation = 'source-over';
            if (snowQ > 0.01 && SN) { q.globalAlpha = snowQ; q.drawImage(SN, 0, 0, L.width, L.height); q.globalAlpha = 1; }
            gfx.layerKey = layerKey;
            gfx.layerBuilds = (gfx.layerBuilds || 0) + 1;   // для тестов: сколько раз собран слой
        }
        // Рисуем только видимую часть слоя: масштабирование 2048 -> весь мир 2500 при
        // сглаживании medium стоит ~15 мс за полный кадр, а видимый кусок втрое меньше.
        {
            const hw = viewW / 2 / z + 8, hh = viewH / 2 / z + 8;
            const lx = Math.max(0, cam.x - hw), ly = Math.max(0, cam.y - hh);
            const lr = Math.min(WORLD_SIZE, cam.x + hw), lb = Math.min(WORLD_SIZE, cam.y + hh);
            if (lr > lx && lb > ly) {
                const k = gfx.terrainLayer.width / WORLD_SIZE;
                const sx = lx * k, sy = ly * k, sw = (lr - lx) * k, sh = (lb - ly) * k;
                // сглаживание на полноэкранном масштабировании стоит 10+ мс кадра,
                // поэтому включаем его по уровню качества: q3 — medium, q2 и ниже — low
                g.imageSmoothingQuality = farMode ? 'low' : (gfx.q >= 3 ? 'medium' : 'low');
                g.drawImage(gfx.terrainLayer, sx, sy, sw, sh, lx, ly, lr - lx, lb - ly);
                g.imageSmoothingQuality = 'medium';
                // за пределами мира — вода (рамка вокруг острова), её рисуем заливкой
            }
            if (lx > 0 || ly > 0 || lr < WORLD_SIZE || lb < WORLD_SIZE) {
                g.fillStyle = '#0c3468';
                if (lx > 0) g.fillRect(cam.x - hw, cam.y - hh, lx - (cam.x - hw), viewH / z + 16);
                if (lr < WORLD_SIZE) g.fillRect(lr, cam.y - hh, (cam.x + hw) - lr, viewH / z + 16);
                if (ly > 0) g.fillRect(lx, cam.y - hh, lr - lx, ly - (cam.y - hh));
                if (lb < WORLD_SIZE) g.fillRect(lx, lb, lr - lx, (cam.y + hh) - lb);
            }
        }
        // пена у берега анимируется отдельно — один проход по готовой текстуре
        const foamA = (0.55 + 0.35 * Math.sin(T * 1.25)) * (1 - snowAmt * 0.4);
        if (foamA > 0.02) {
            // Пена анимируется только по прозрачности — сам рисунок кэшировать незачем,
            // но рисовать весь мир 2048 -> 2500 px дорого: берём только видимый кусок,
            // иначе полноэкранный alpha-блит со сглаживанием съедает ~15 мс кадра.
            const hw = viewW / 2 / z + 8, hh = viewH / 2 / z + 8;
            const fx = Math.max(0, cam.x - hw), fy = Math.max(0, cam.y - hh);
            const fr = Math.min(WORLD_SIZE, cam.x + hw), fb = Math.min(WORLD_SIZE, cam.y + hh);
            if (fr > fx && fb > fy && FM) {
                const k = FM.width / WORLD_SIZE;
                g.globalAlpha = foamA;
                g.imageSmoothingQuality = farMode ? 'low' : (gfx.q >= 3 ? 'medium' : 'low');
                g.drawImage(FM, fx * k, fy * k, (fr - fx) * k, (fb - fy) * k, fx, fy, fr - fx, fb - fy);
                g.imageSmoothingQuality = 'medium';
                g.globalAlpha = 1;
            }
        }""")

# --------------------------------------------------------------- 6. детализация земли — только на высшем качестве
sub("detail-gate",
"""        if (z > 1.1 && !gfx.lowQ) {
            if (!gfx.detailPat) gfx.detailPat = makeDetailPattern(g);""",
"""        if (z > 1.1 && gfx.q >= 3) {
            if (!gfx.detailPat) gfx.detailPat = makeDetailPattern(g);""")

# --------------------------------------------------------------- 7. облака — только q>=2
sub("clouds-gate",
"""        if (sim.weather !== 'Шторм' && !gfx.lowQ) {
            if (!gfx.cloudSpr) {""",
"""        if (sim.weather !== 'Шторм' && gfx.q >= 2) {
            if (!gfx.cloudSpr) {""")

# --------------------------------------------------------------- 8. блики: отсечение + инлайн-математика + порог качества
sub("glints-hot",
"""        for (const gl of (gfx.lowQ ? [] : gfx.glints)) {
            if (gl.x < wx0 || gl.x > wx1 || gl.y < wy0 || gl.y > wy1) continue;
            const a = Math.sin(T * gl.sp + gl.ph);
            if (a < 0.55) continue;
            const s = worldToScreen(gl.x, gl.y);
            g.strokeStyle = `rgba(255,255,255,${(a - 0.5) * 0.9 * (1 - night * 0.6)})`; g.lineWidth = Math.max(1, 1.4 * z + 0.4);
            g.beginPath(); g.moveTo(s.x, s.y); g.lineTo(s.x + gl.l * z * 0.7, s.y + Math.sin(T + gl.ph) * 1.2); g.stroke();
        }""",
"""        if (gfx.q >= 2) {
            const kx = viewW * 0.5 - cam.x * z, ky = viewH * 0.5 - cam.y * z;   // без аллокаций на каждый блик
            let gcol = '';
            g.lineWidth = Math.max(1, 1.4 * z + 0.4);
            for (const gl of gfx.glints) {
                if (gl.x < wx0 || gl.x > wx1 || gl.y < wy0 || gl.y > wy1) continue;
                const a = Math.sin(T * gl.sp + gl.ph);
                if (a < 0.55) continue;
                const sx = gl.x * z + kx, sy = gl.y * z + ky;
                gcol = `rgba(255,255,255,${(a - 0.5) * 0.9 * (1 - night * 0.6)})`;
                if (gcol !== g.strokeStyle) g.strokeStyle = gcol;
                g.beginPath(); g.moveTo(sx, sy); g.lineTo(sx + gl.l * z * 0.7, sy + Math.sin(T + gl.ph) * 1.2); g.stroke();
            }
        }""")

# --------------------------------------------------------------- 9. трава: лимит по качеству + инлайн-математика
sub("tufts-hot",
"""        if (z > 0.6 && !gfx.lowQ) {
            for (const tf of gfx.tufts) {
                if (tf.x < wx0 || tf.x > wx1 || tf.y < wy0 || tf.y > wy1) continue;
                const s = worldToScreen(tf.x, tf.y), k = tf.s * z * 6;
                const sway = Math.sin(T * 1.8 + tf.ph) * k * 0.25;
                g.strokeStyle = snowAmt > 0.5 ? 'rgba(235,240,245,0.9)' : tf.k ? '#5a9a3a' : '#3f8a3a'; g.lineWidth = Math.max(1, k * 0.14);
                g.beginPath(); g.moveTo(s.x - k * 0.3, s.y); g.quadraticCurveTo(s.x - k * 0.3, s.y - k * 0.6, s.x - k * 0.55 + sway, s.y - k * 1.1);
                g.moveTo(s.x, s.y); g.quadraticCurveTo(s.x, s.y - k * 0.8, s.x + sway, s.y - k * 1.4);
                g.moveTo(s.x + k * 0.3, s.y); g.quadraticCurveTo(s.x + k * 0.3, s.y - k * 0.6, s.x + k * 0.55 + sway, s.y - k * 1.0); g.stroke();
                if (tf.k && snowAmt < 0.4 && si !== 2) { g.fillStyle = ['#fff3a8', '#ffc2dd', '#c7e6ff', '#ffffff', '#ffb36b', '#e1b8ff'][tf.c]; g.beginPath(); g.arc(s.x + sway, s.y - k * 1.5, Math.max(1.1, k * 0.2), 0, 6.3); g.fill(); }
            }
        }""",
"""        if (z > 0.6 && gfx.tuftCap > 0) {
            const kx = viewW * 0.5 - cam.x * z, ky = viewH * 0.5 - cam.y * z;
            const cap = Math.min(gfx.tufts.length, gfx.tuftCap);
            const strokeSnow = snowAmt > 0.5, tint = snowAmt > 0.5 ? 'rgba(235,240,245,0.9)' : '';
            for (let ti = 0; ti < cap; ti++) {
                const tf = gfx.tufts[ti];
                if (tf.x < wx0 || tf.x > wx1 || tf.y < wy0 || tf.y > wy1) continue;
                const sx = tf.x * z + kx, sy = tf.y * z + ky, k = tf.s * z * 6;
                const sway = Math.sin(T * 1.8 + tf.ph) * k * 0.25;
                g.strokeStyle = strokeSnow ? tint : tf.k ? '#5a9a3a' : '#3f8a3a'; g.lineWidth = Math.max(1, k * 0.14);
                g.beginPath(); g.moveTo(sx - k * 0.3, sy); g.quadraticCurveTo(sx - k * 0.3, sy - k * 0.6, sx - k * 0.55 + sway, sy - k * 1.1);
                g.moveTo(sx, sy); g.quadraticCurveTo(sx, sy - k * 0.8, sx + sway, sy - k * 1.4);
                g.moveTo(sx + k * 0.3, sy); g.quadraticCurveTo(sx + k * 0.3, sy - k * 0.6, sx + k * 0.55 + sway, sy - k * 1.0); g.stroke();
                if (tf.k && snowAmt < 0.4 && si !== 2) { g.fillStyle = ['#fff3a8', '#ffc2dd', '#c7e6ff', '#ffffff', '#ffb36b', '#e1b8ff'][tf.c]; g.beginPath(); g.arc(sx + sway, sy - k * 1.5, Math.max(1.1, k * 0.2), 0, 6.3); g.fill(); }
            }
        }""")

# --------------------------------------------------------------- 10. кэш спрайтов деревьев
sub("tree-cache-fn",
"""    function renderWorld() {""",
"""    // Кэш деревьев: спрайт нужен раз в несколько кадров, а масштабируется каждый кадр.
    // Готовим его уменьшенную копию (с кроссфейдом сезона) и потом просто блитим.
    function treeCached(type, season, blendSeason, blendA, wd) {
        const wq = Math.max(8, Math.round(wd / 6) * 6);
        const aq = (blendSeason >= 0 && blendA > 0.06) ? Math.min(1, Math.round(blendA * 4) / 4) : 0;
        const key = type + '|' + season + '|' + (aq ? blendSeason + '@' + aq : '-') + '|' + wq;
        let cv = gfx.treeCache.get(key);
        if (cv) return cv;
        const hq = wq * 140 / 110;
        cv = document.createElement('canvas');
        cv.width = Math.ceil(wq); cv.height = Math.ceil(hq);
        const q = cv.getContext('2d');
        q.imageSmoothingQuality = 'low';
        q.drawImage(treeSprite(type, season), 0, 0, cv.width, cv.height);
        if (aq) { q.globalAlpha = aq; q.drawImage(treeSprite(type, blendSeason), 0, 0, cv.width, cv.height); q.globalAlpha = 1; }
        if (gfx.treeCache.size > 260) gfx.treeCache.clear();     // защита от разрастания при зуме
        gfx.treeCache.set(key, cv);
        return cv;
    }


    function renderWorld() {""")

sub("tree-cache-use",
"""                const sp0 = treeSprite(o.type, si);
                const tx = s.x - wd * 0.5, ty = s.y - ht * 126 / 140;
                g.drawImage(sp0, tx, ty, wd, ht);
                if (bwA && o.type !== 'rock') { g.globalAlpha = bwA; g.drawImage(treeSprite(o.type, ni), tx, ty, wd, ht); g.globalAlpha = 1; }""",
"""                const tx = s.x - wd * 0.5, ty = s.y - ht * 126 / 140;
                g.drawImage(treeCached(o.type, si, bwA && o.type !== 'rock' ? ni : -1, bwA, wd), tx, ty, wd, ht);""")

# --------------------------------------------------------------- 11. тени: пропускаем на низком качестве
sub("shadow-gate",
"""        const shAlpha = 0.26 * (1 - night * 0.7);
        g.fillStyle = `rgba(6,14,28,${shAlpha})`;
        g.beginPath();
        for (const it of items) {
            if (it.k !== 0) continue; const o = it.o; if (o.type === 'rock') continue;
            const s = worldToScreen(o.x, o.y), w = (o.type === 'bush' ? 22 : 30) * o.s * z;
            g.moveTo(s.x + w * 0.22 + w * 0.55, s.y + w * 0.04); g.ellipse(s.x + w * 0.22, s.y + w * 0.04, w * 0.55, w * 0.17, 0, 0, 6.3);
        }
        g.fill();
        for (const it of items) {""",
"""        const shAlpha = 0.26 * (1 - night * 0.7);
        if (gfx.q >= 2) {
            g.fillStyle = `rgba(6,14,28,${shAlpha})`;
            g.beginPath();
            for (const it of items) {
                if (it.k !== 0) continue; const o = it.o; if (o.type === 'rock') continue;
                const sx = o.x * z + viewW * 0.5 - cam.x * z, sy = o.y * z + viewH * 0.5 - cam.y * z, w = (o.type === 'bush' ? 22 : 30) * o.s * z;
                g.moveTo(sx + w * 0.22 + w * 0.55, sy + w * 0.04); g.ellipse(sx + w * 0.22, sy + w * 0.04, w * 0.55, w * 0.17, 0, 0, 6.3);
            }
            g.fill();
        }
        for (const it of items) {""")

# --------------------------------------------------------------- 12. дым: только q>=2
sub("smoke-gate",
"""                if (z > 0.28) smokeQueue.push([meta, ox, oy, px, (o.x * 7 + o.y * 3) % 10]);""",
"""                if (z > 0.28 && gfx.q >= 2) smokeQueue.push([meta, ox, oy, px, (o.x * 7 + o.y * 3) % 10]);""")

# --------------------------------------------------------------- 13. ночная подсветка: спрайт вместо градиента на каждый кадр
sub("glow-cache",
"""    function renderWorld() {""",
"""    // Готовый спрайт свечения (вместо createRadialGradient+arc на каждый источник каждый кадр)
    function glowTex(kind) {
        let cv = gfx.glowCache[kind];
        if (cv) return cv;
        const N = 64;
        cv = document.createElement('canvas'); cv.width = cv.height = N;
        const q = cv.getContext('2d');
        const gr = q.createRadialGradient(N / 2, N / 2, 0, N / 2, N / 2, N / 2);
        if (kind === 'fire') { gr.addColorStop(0, 'rgba(255,150,60,0.80)'); gr.addColorStop(1, 'rgba(255,160,60,0)'); }
        else if (kind === 'person') { gr.addColorStop(0, 'rgba(255,210,140,0.22)'); gr.addColorStop(1, 'rgba(255,200,120,0)'); }
        else { gr.addColorStop(0, 'rgba(255,214,130,0.55)'); gr.addColorStop(1, 'rgba(255,160,60,0)'); }
        q.fillStyle = gr; q.fillRect(0, 0, N, N);
        gfx.glowCache[kind] = cv;
        return cv;
    }

    function renderWorld() {""")

sub("glow-use",
"""            g.globalCompositeOperation = 'lighter';
            for (const [meta, ox, oy, px] of glowQueue) {
                for (const gl of meta.glow) {
                    const gx = ox + gl[0] / 128 * px, gy = oy + gl[1] / 128 * px, gr0 = Math.max(4, gl[2] / 128 * px * 1.9);
                    const fire = gl[3] === 'fire', flick = fire ? 0.8 + 0.2 * Math.sin(T * 12 + gx) : 1;
                    const rg = g.createRadialGradient(gx, gy, 0, gx, gy, gr0);
                    rg.addColorStop(0, fire ? `rgba(255,150,60,${0.8 * lightA * flick})` : `rgba(255,214,130,${0.55 * lightA})`); rg.addColorStop(1, 'rgba(255,160,60,0)');
                    g.fillStyle = rg; g.beginPath(); g.arc(gx, gy, gr0, 0, 6.3); g.fill();
                }
            }""",
"""            g.globalCompositeOperation = 'lighter';
            const winTex = glowTex('win'), fireTex = glowTex('fire');
            for (const [meta, ox, oy, px] of glowQueue) {
                for (const gl of meta.glow) {
                    const gx = ox + gl[0] / 128 * px, gy = oy + gl[1] / 128 * px, gr0 = Math.max(4, gl[2] / 128 * px * 1.9);
                    const fire = gl[3] === 'fire';
                    g.globalAlpha = lightA * (fire ? 0.8 + 0.2 * Math.sin(T * 12 + gx) : 1);
                    g.drawImage(fire ? fireTex : winTex, gx - gr0, gy - gr0, gr0 * 2, gr0 * 2);
                }
            }
            g.globalAlpha = 1;""")

sub("glow-person",
"""            for (const it of items) {
                if (it.k !== 3) continue; const p = it.o; if (z < 0.5) continue;
                const s = worldToScreen(p.x, p.y);
                const rg = g.createRadialGradient(s.x, s.y - 10, 0, s.x, s.y - 10, 26 * z + 6); rg.addColorStop(0, `rgba(255,210,140,${0.22 * lightA})`); rg.addColorStop(1, 'rgba(255,200,120,0)');
                g.fillStyle = rg; g.beginPath(); g.arc(s.x, s.y - 10, 26 * z + 6, 0, 6.3); g.fill();
            }""",
"""            if (z >= 0.5) {
                const pTex = glowTex('person'), pr = 26 * z + 6;
                g.globalAlpha = lightA;
                for (const it of items) {
                    if (it.k !== 3) continue; const p = it.o;
                    const sx = p.x * z + viewW * 0.5 - cam.x * z, sy = p.y * z + viewH * 0.5 - cam.y * z;
                    g.drawImage(pTex, sx - pr, sy - 10 - pr, pr * 2, pr * 2);
                }
                g.globalAlpha = 1;
            }""")

# --------------------------------------------------------------- 14. снег одним путём
sub("snow-batch",
"""            g.fillStyle = 'rgba(255,255,255,0.85)';
            for (let i = 0; i < 90; i++) {
                const sx = ((i * 173 + Math.sin(T * 1.2 + i) * 26 + T * 18) % (viewW + 40) + viewW + 40) % (viewW + 40) - 20;
                const sy = ((i * 109 + T * (40 + (i % 5) * 12)) % (viewH + 30)) - 10;
                g.beginPath(); g.arc(sx, sy, 1.2 + (i % 4) * 0.55, 0, 6.3); g.fill();
            }""",
"""            g.fillStyle = 'rgba(255,255,255,0.85)';
            g.beginPath();                                  // один путь вместо 90 отдельных заливок
            for (let i = 0; i < 90; i++) {
                const sx = ((i * 173 + Math.sin(T * 1.2 + i) * 26 + T * 18) % (viewW + 40) + viewW + 40) % (viewW + 40) - 20;
                const sy = ((i * 109 + T * (40 + (i % 5) * 12)) % (viewH + 30)) - 10;
                g.moveTo(sx + 1.2 + (i % 4) * 0.55, sy); g.arc(sx, sy, 1.2 + (i % 4) * 0.55, 0, 6.3);
            }
            g.fill();""")

# --------------------------------------------------------------- 15. ограничение FPS и замер времени кадра
sub("mainloop-fps",
"""    function mainLoop(now) {
        if (!gameStarted) { requestAnimationFrame(mainLoop); return; }
        try {
            stepSimulation();
            renderWorld();
            Mini.update(now);
            if (now - lastUiUpdate > 250) {
                lastUiUpdate = now;
                updateAllUi();
                syncHeaderHeight();
            }
        } catch (err) {
            console.error('Ошибка в цикле симуляции:', err);
        }
        requestAnimationFrame(mainLoop);
    }""",
"""    let lastRenderT = 0;
    function mainLoop(now) {
        if (!gameStarted) { requestAnimationFrame(mainLoop); return; }
        // Не рисуем чаще, чем нужно: на 120–144 Гц экранах это вдвое-втрое меньше
        // работы без видимой разницы (симуляция от этого не зависит).
        const minGap = sim.paused ? 1000 / 30 : 1000 / 62;
        const drawNow = now - lastRenderT >= minGap - 1.5;
        try {
            const t0 = performance.now();
            stepSimulation();
            if (drawNow) {
                lastRenderT = now;
                renderWorld();
                gfx.workMs = gfx.workMs ? gfx.workMs * 0.875 + (performance.now() - t0) * 0.125 : (performance.now() - t0);
                updateQuality();
            }
            Mini.update(now);
            if (now - lastUiUpdate > 250) {
                lastUiUpdate = now;
                updateAllUi();
                syncHeaderHeight();
            }
        } catch (err) {
            console.error('Ошибка в цикле симуляции:', err);
        }
        requestAnimationFrame(mainLoop);
    }""")

# --------------------------------------------------------------- 16. отладочный API
sub("debug-api",
"""    if (location.hash === '#quick') { Start.launch('new', {}); } else { Start.open(); }""",
"""    // Отладка/тесты: evolution_sim_perf.html#quality=1 — зафиксировать уровень качества
    {
        const m = /quality=(\\d)/.exec(location.hash || '');
        if (m) { gfx.fixedQuality = Number(m[1]); setQuality(Number(m[1]), true); paintQualityBtn(); }
        window.setQuality = setQuality;
        window.getQuality = () => ({ q: gfx.q, dpr: gfx.dpr, workMs: +gfx.workMs.toFixed(1), tuftCap: gfx.tuftCap });
    }
    if (location.hash === '#quick') { Start.launch('new', {}); } else { Start.open(); }""")


# --------------------------------------------------------------- 17. кнопка качества в HUD
sub("quality-button",
"""            <button id="btnGlassStyle" type="button" class="glass-btn px-2.5 py-1 text-xs" title="Стиль стекла">💎 Стекло: Матовое</button>""",
"""            <button id="btnGlassStyle" type="button" class="glass-btn px-2.5 py-1 text-xs" title="Стиль стекла">💎 Стекло: Матовое</button>
            <button id="btnQuality" type="button" class="glass-btn px-2.5 py-1 text-xs" title="Качество графики: высокое / среднее / низкое / минимальное">⚙️ Графика: Высокое</button>""")

sub("quality-button-hook",
"""        document.getElementById('btnDistrictOverlay')?.addEventListener('click', (e) => {""",
"""        const qBtn = document.getElementById('btnQuality');
        qBtn?.addEventListener('click', () => {
            gfx.fixedQuality = gfx.q > 0 ? gfx.q - 1 : 3;   // ручной выбор: цикл вниз, затем снова на максимум
            setQuality(gfx.fixedQuality, true);
            paintQualityBtn();
            try { localStorage.setItem('evoSim5x5_quality', String(gfx.fixedQuality)); } catch (_) {}
            showToast(`⚙️ Качество графики: ${QUALITY_LABEL[gfx.q]}`);
        });
        paintQualityBtn();

        document.getElementById('btnDistrictOverlay')?.addEventListener('click', (e) => {""")

sub("quality-restore",
"""    {
        const m = /quality=(\\d)/.exec(location.hash || '');""",
"""    // сохранённый вручную уровень качества
    try {
        const savedQ = localStorage.getItem('evoSim5x5_quality');
        if (savedQ !== null && savedQ !== undefined && savedQ !== '') { gfx.fixedQuality = Math.max(0, Math.min(3, Number(savedQ) | 0)); setQuality(gfx.fixedQuality, true); paintQualityBtn(); }
    } catch (_) {}
    {
        const m = /quality=(\\d)/.exec(location.hash || '');""")


# --------------------------------------------------------------- 18. батчинг деревьев
sub("treebatch-fields",
"""        treeCache: new Map(), glowCache: {}""",
"""        treeCache: new Map(), glowCache: {},
        treeBatch: { key: '', tiles: new Map(), builds: 0, draws: 0, bytes: 0 }""")

sub("treebatch-funcs",
"""    function renderWorld() {""",
"""    // =========================================================================
    // Батчинг деревьев. Лес из ~600 деревьев раньше рисовался по одному спрайту на
    // кадр (6.6 мс). Теперь он заранее «запекается» в тайлы 500×500 мировых единиц
    // и на кадр приходится 4–9 drawImage (0.4 мс). Тайлы пересобираются только при
    // смене сезона/зума/качества/поселения, а не каждый кадр.
    // Батчинг включается при отдалении (z <= 1.0): там деревья мелкие, и то, что они
    // рисуются под жителями, незаметно. Вблизи работает прежний попиксельный порядок
    // с правильной глубиной (человек может пройти за деревом).
    // =========================================================================
    const TREE_TILE = 500;                      // мировой размер тайла
    const TREE_ZREF = 0.7;                      // эталонный зум запекания (батчинг работает при z <= 0.95)
    const TREE_TILE_PX_BUDGET = 6e6;            // ~24 МБ на кэш тайлов
    function treeTileDpr() { return Math.min(gfx.dpr, 1.25); }
    function treeTilePx() { return Math.max(16, Math.ceil(TREE_TILE * TREE_ZREF * treeTileDpr())); }
    function treeTile(idx, si, ni, bwA, shQ, cols) {
        const tb = gfx.treeBatch;
        const key = tb.key + '|' + idx;
        let cv = tb.tiles.get(key);
        if (cv) { tb.tiles.delete(key); tb.tiles.set(key, cv); return cv; }
        const tx = (idx % cols) * TREE_TILE, ty = ((idx / cols) | 0) * TREE_TILE;
        const td = treeTileDpr(), px = treeTilePx(), zr = TREE_ZREF;
        cv = document.createElement('canvas'); cv.width = px; cv.height = px;
        const q = cv.getContext('2d');
        q.setTransform(td * zr, 0, 0, td * zr, 0, 0);
        q.translate(-tx, -ty);
        const inside = [];
        for (const o of gfx.trees) {
            if (o.hide) continue;
            // с запасом по краям: спрайт выше точки привязки, плюс соседние тайлы не нужны
            if (o.x < tx - 70 || o.x > tx + TREE_TILE + 70 || o.y < ty - 90 || o.y > ty + TREE_TILE + 70) continue;
            inside.push(o);
        }
        // Порядок отрисовки — как в основном проходе (сортировка по y), иначе в частом
        // лесу верхушки перекрывают друг друга иначе, чем при поштучной отрисовке.
        inside.sort((a, b) => a.y - b.y);
        if (shQ > 0.02) {                       // тени — одной пачкой, как в основном проходе
            q.fillStyle = `rgba(6,14,28,${shQ})`; q.beginPath();
            for (const o of inside) {
                if (o.type === 'rock') continue;
                const w = (o.type === 'bush' ? 22 : 30) * o.s * zr;
                q.moveTo(o.x + w * 0.77, o.y + w * 0.04); q.ellipse(o.x + w * 0.22, o.y + w * 0.04, w * 0.55, w * 0.17, 0, 0, 6.3);
            }
            q.fill();
        }
        for (const o of inside) {
            const wd = (o.type === 'rock' ? 40 : o.type === 'bush' ? 38 : 56) * o.s * zr, ht = wd * 140 / 110;
            q.drawImage(treeCached(o.type, si, bwA > 0 && o.type !== 'rock' ? ni : -1, bwA, wd), o.x - wd * 0.5, o.y - ht * 126 / 140, wd, ht);
        }
        tb.tiles.set(key, cv);
        tb.builds++;
        // вытесняем самые старые тайлы, пока не влезли в бюджет памяти
        let over = tb.tiles.size * px * px - TREE_TILE_PX_BUDGET;
        while (tb.tiles.size > 4 && over > 0) {
            tb.tiles.delete(tb.tiles.keys().next().value);
            over -= px * px;
        }
        return cv;
    }
    function drawTreeBatch(z, si, ni, bwA, cam, shQ) {
        const tb = gfx.treeBatch;
        const cols = Math.ceil(WORLD_SIZE / TREE_TILE);
        // ключ не содержит зума: тайлы запекаются один раз при эталонном зуме и масштабируются
        const key = `${gfx.texVer}|${gfx.sqTier}|${gfx.settleKey}|${si}|${ni}|${Math.round(bwA * 4)}|${Math.round(shQ * 4)}`;
        if (tb.key !== key) { tb.key = key; tb.tiles.clear(); }
        const sx0 = cam.x - viewW / 2 / z - 80, sx1 = cam.x + viewW / 2 / z + 80;
        const sy0 = cam.y - viewH / 2 / z - 110, sy1 = cam.y + viewH / 2 / z + 90;
        const c0 = Math.max(0, Math.floor(sx0 / TREE_TILE)), c1 = Math.min(cols - 1, Math.floor(sx1 / TREE_TILE));
        const r0 = Math.max(0, Math.floor(sy0 / TREE_TILE)), r1 = Math.min(cols - 1, Math.floor(sy1 / TREE_TILE));
        const kx = viewW * 0.5 - cam.x * z, ky = viewH * 0.5 - cam.y * z;
        const side = TREE_TILE * z;
        const qPrev = ctx.imageSmoothingQuality;
        ctx.imageSmoothingQuality = gfx.q >= 3 ? 'medium' : 'low';   // тайлы — самый дорогой блит, medium вдвое медленнее
        for (let ry = r0; ry <= r1; ry++) {
            for (let cx = c0; cx <= c1; cx++) {
                const cv = treeTile(ry * cols + cx, si, ni, bwA, shQ, cols);
                ctx.drawImage(cv, cx * side + kx, ry * side + ky, side + 0.6, side + 0.6);
                tb.draws++;
            }
        }
        ctx.imageSmoothingQuality = qPrev;
    }

    function renderWorld() {""")

# вставка вызова батча + пропуск деревьев в сортировке
sub("treebatch-hook",
"""        // ---- сбор объектов для сортировки по глубине ----
        const items = [];
        for (const t of gfx.trees) {
            if (t.hide || t.x < wx0 || t.x > wx1 || t.y < wy0 || t.y > wy1) continue;
            if ((t.type === 'bush' || t.type === 'rock') && z < 0.5) continue;
            items.push({ y: t.y, k: 0, o: t });
        }""",
"""        // ---- лес: батчинг тайлами при отдалении, поштучно вблизи ----
        // Батчинг включается только на упрощённой графике (2 и 1): там важен каждый кадр.
        // На «Графика 3» лес рисуется поштучно — картинка остаётся один в один как раньше
        // (тайлы запекаются при эталонном зуме и при отдалении чуть смягчают кроны).
        const treeBatchOn = z <= 0.95 && gfx.q >= 1 && gfx.q <= 2;
        const items = [];
        if (treeBatchOn) {
            drawTreeBatch(z, si, ni, bw > 0.04 ? bw : 0, cam, 0.26 * (1 - night * 0.7));   // bwA объявляется ниже
        } else {
            for (const t of gfx.trees) {
                if (t.hide || t.x < wx0 || t.x > wx1 || t.y < wy0 || t.y > wy1) continue;
                if ((t.type === 'bush' || t.type === 'rock') && z < 0.5) continue;
                items.push({ y: t.y, k: 0, o: t });
            }
        }""")

sub("treebatch-debug",
"""        window.getQuality = () => ({ q: gfx.q, dpr: gfx.dpr, workMs: +gfx.workMs.toFixed(1), tuftCap: gfx.tuftCap });""",
"""        window.getQuality = () => ({ q: gfx.q, dpr: gfx.dpr, workMs: +gfx.workMs.toFixed(1), tuftCap: gfx.tuftCap });
        window.getTreeBatch = () => ({ tiles: gfx.treeBatch.tiles.size, builds: gfx.treeBatch.builds, draws: gfx.treeBatch.draws, key: gfx.treeBatch.key });""")

# --------------------------------------------------------------- 28. виньетка 1:1 без сглаживания
sub("vignette-fast",
"""        if (!gfx.vig || gfx.vigW !== viewW || gfx.vigH !== viewH) {
            const vc = document.createElement('canvas'); vc.width = Math.ceil(viewW / 2); vc.height = Math.ceil(viewH / 2);
            const q = vc.getContext('2d'), w2 = vc.width, h2 = vc.height;
            const vg = q.createRadialGradient(w2 / 2, h2 / 2, Math.min(w2, h2) * 0.45, w2 / 2, h2 / 2, Math.max(w2, h2) * 0.78);
            vg.addColorStop(0, 'rgba(0,0,0,0)'); vg.addColorStop(1, 'rgba(0,6,16,0.42)');
            q.fillStyle = vg; q.fillRect(0, 0, w2, h2); gfx.vig = vc; gfx.vigW = viewW; gfx.vigH = viewH;
        }
        g.drawImage(gfx.vig, 0, 0, viewW, viewH);""",
"""        // виньетка: полноэкранный блит с масштабированием и сглаживанием стоил 5-10 мс
        // (gradient считается один раз, дальше просто копия экранного размера 1:1)
        if (!gfx.vig || gfx.vigW !== viewW || gfx.vigH !== viewH) {
            const vc = document.createElement('canvas'); vc.width = Math.ceil(viewW); vc.height = Math.ceil(viewH);
            const q = vc.getContext('2d'), w2 = vc.width, h2 = vc.height;
            const vg = q.createRadialGradient(w2 / 2, h2 / 2, Math.min(w2, h2) * 0.45, w2 / 2, h2 / 2, Math.max(w2, h2) * 0.78);
            vg.addColorStop(0, 'rgba(0,0,0,0)'); vg.addColorStop(1, 'rgba(0,6,16,0.42)');
            q.fillStyle = vg; q.fillRect(0, 0, w2, h2); gfx.vig = vc; gfx.vigW = viewW; gfx.vigH = viewH;
        }
        { const sq = g.imageSmoothingEnabled; g.imageSmoothingEnabled = false;
          g.drawImage(gfx.vig, 0, 0); g.imageSmoothingEnabled = sq; }""")

io.open(DST, "w", encoding="utf-8").write(s)
print(f"OK: {len(applied)} правок -> {DST}")
print("   ", ", ".join(applied))
print("размер:", len(io.open(SRC, encoding='utf-8').read()), "->", len(s))
