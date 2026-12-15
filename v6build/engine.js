    // =====================================================================
    // 3D-РЕНДЕР (v6): настоящий рельеф, вода, солнце и день/ночь + билборды.
    // Мир строится из тех же heightAt/watKind, что и 2D: река, озёра, пруды,
    // болото и море на месте, дома и люди — рисованные билборды под углом.
    // =====================================================================
    // prefers-reduced-motion: значки не пульсируют. Читаем один раз на старте.
    const V6_REDUCED = !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
    const V6 = (() => {
        const WORLD = WORLD_SIZE, SEA_LVL = SEA, ELEV = 340;
        // Спуск рельефа у кромки карты: последние EDGE_FADE метров уходят под воду на EDGE_DROP.
        const EDGE_FADE = 380, EDGE_DROP = 320;
        const clamp01 = (v) => v < 0 ? 0 : v > 1 ? 1 : v;
        const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
        const lerp = (a, b, t) => a + (b - a) * t;
        const mix3 = (a, b, t) => [lerp(a[0], b[0], t), lerp(a[1], b[1], t), lerp(a[2], b[2], t)];
        const hash2 = (x, y) => { let h = (x * 374761393 + y * 668265263) | 0; h = (h ^ (h >> 13)) * 1274126177; h = h ^ (h >> 16); return (h >>> 0) / 4294967295; };

        // Профиль морского дна. Суша: (h-SEA)/(1-SEA)*ELEV. Под водой линейный
        // масштаб 90 давал провал всего 54 м при дне, нарисованном на -420:
        // прибрежный рельеф висел в воде и читался как «затонувшие горы».
        // Теперь под водой рельеф уходит на такую же глубину, как плоскость дна
        // (SEABED_Y), поэтому видно настоящий спуск — свал, а не обрыв-обманку.
        const SEABED_Y = -420;
        const SHELF_K = 900;            // крутизна сваль­ного шельфа (м на 1 единицу h)
        const FLAT_DEPTH = 300;         // до этой глубины свал линейный
        const elevAt = (wx, wy) => {
            // За границей карты heightAt экстраполирует — и глубина уходила в
            // -530 глубже плоскости дна. Под водой держим высоту в пределах дна.
            const h = heightAt(clamp(wx, 0, WORLD), clamp(wy, 0, WORLD));
            let e;
            if (h > SEA_LVL) {
                e = (h - SEA_LVL) / (1 - SEA_LVL) * ELEV;
            } else {
                // Свал: линейный до FLAT_DEPTH, дальше плавно ложится на дно.
                // Без насыщения рельеф проваливался НИЖЕ плоскости дна, и у кромки
                // карты вырастала отвесная серая стена (её видно с берега).
                const lin = (SEA_LVL - h) * SHELF_K;
                e = lin <= FLAT_DEPTH
                    ? -lin
                    : -FLAT_DEPTH - (Math.abs(SEABED_Y) - FLAT_DEPTH) * Math.tanh((lin - FLAT_DEPTH) / 114);
            }
            // Кромка карты: за последние 120 м высота плавно уходит под воду.
            // Без этого рельеф и вода обрываются в поле вертикальной стеной
            // («плита» с квадратной рамкой, видна с любого ракурса).
            // У кромки карты суша уходит под воду, но ВЫЧИТАНИЕ спуска ломало
            // подводную часть: глубина проваливалась до -817 при плоскости дна
            // на -420, и рельеф пробивал дно навылет. Теперь у воды спуск
            // ограничивает высоту (min), а не вычитается из неё.
            const edge = Math.min(wx, wy, WORLD - wx, WORLD - wy);
            if (edge >= EDGE_FADE) return e;
            // clamp обязателен: за границей карты edge отрицателен, drop тоже,
            // и min(e, -drop) молча выбирал 'e' — дно уходило в -530.
            const drop = (1 - clamp(edge, 0, EDGE_FADE) / EDGE_FADE) * EDGE_DROP;
            return Math.min(e, -drop);
        };

        const V = {
            enabled: false, ready: false, failReason: '',
            renderer: null, scene: null, camera: null,
            cam: { az: 0.85, pitch: 1.00 },
            terrain: null, water: null, waterTex: null,
            sky: null, skyTex: null, skyBand: 99,
            sun: null, moon: null, glow: null, clouds: [], cloudTex: null,
            hemi: null, dir: null,
            treeMesh: null, treeAtlas: null, treeSeason: -1, treeCount: 0, stageLevel: -1,
            staticShadows: null,
            houses: [], buildings: [], people: new Map(), animals: new Map(), fires: [],
            badges: new Map(), badgeTex: null, badgeTexGen: -1,
            personCursor: 0, animalCursor: 0, lastT: 0, dprSet: 0,
            ring: null, line: null,
            root: null
        };

        // ---------- текстуры из канвасов ----------
        function canvasTex(cv, srgb = true) {
            const t = new THREE.CanvasTexture(cv);
            if (srgb) t.colorSpace = THREE.SRGBColorSpace;
            t.generateMipmaps = false; t.minFilter = THREE.LinearFilter; t.magFilter = THREE.LinearFilter;
            return t;
        }
        function radialTex(size, stops) {
            const c = document.createElement('canvas'); c.width = c.height = size;
            const q = c.getContext('2d');
            const gr = q.createRadialGradient(size/2, size/2, 1, size/2, size/2, size/2);
            for (const [o, col] of stops) gr.addColorStop(o, col);
            q.fillStyle = gr; q.fillRect(0, 0, size, size);
            return c;
        }
        function waveTex() {
            const c = document.createElement('canvas'); c.width = c.height = 256;
            const q = c.getContext('2d');
            q.fillStyle = '#3a759e'; q.fillRect(0, 0, 256, 256);
            for (let i = 0; i < 46; i++) {
                const y = (i * 37) % 256, amp = 4 + (i % 5) * 2;
                q.strokeStyle = `rgba(255,255,255,${0.05 + (i % 4) * 0.035})`;
                q.lineWidth = 2 + (i % 3);
                q.beginPath();
                for (let x = 0; x <= 256; x += 8) q.lineTo(x, y + Math.sin(x * 0.05 + i * 1.7) * amp);
                q.stroke();
            }
            for (let i = 0; i < 90; i++) { const x = (i * 173) % 256, y = (i * 271) % 256; q.fillStyle = 'rgba(255,255,255,0.28)'; q.fillRect(x, y, 2, 1); }
            return c;
        }
        function cloudTex() {
            const c = document.createElement('canvas'); c.width = 220; c.height = 120;
            const q = c.getContext('2d');
            const puff = (x, y, r, a) => {
                const gr = q.createRadialGradient(x, y, 1, x, y, r);
                gr.addColorStop(0, `rgba(255,255,255,${a})`); gr.addColorStop(0.7, `rgba(255,255,255,${a * 0.5})`); gr.addColorStop(1, 'rgba(255,255,255,0)');
                q.fillStyle = gr; q.beginPath(); q.arc(x, y, r, 0, 6.3); q.fill();
            };
            puff(60, 78, 44, .95); puff(108, 60, 52, .95); puff(160, 80, 42, .9); puff(112, 88, 70, .55); puff(34, 88, 30, .8); puff(190, 92, 28, .8);
            return c;
        }
        function flameTex() {
            const c = document.createElement('canvas'); c.width = c.height = 64;
            const q = c.getContext('2d');
            const lobe = (x, y, rx, ry, col) => { q.fillStyle = col; q.beginPath(); q.ellipse(x, y, rx, ry, 0, 0, 6.3); q.fill(); };
            lobe(32, 44, 15, 17, '#ff7a1a'); lobe(24, 46, 8, 10, '#ff7a1a'); lobe(41, 46, 8, 10, '#ff7a1a');
            lobe(32, 40, 11, 13, '#ffb13a'); lobe(32, 46, 7, 8, '#ffe98a'); lobe(28, 26, 4, 7, '#ff9a2a'); lobe(37, 22, 3.2, 6, '#ffb13a');
            return c;
        }

        // ---------- небо ----------
        function skyPalette(s) {
            const night = { top: [4, 10, 24], hor: [14, 30, 56] };
            const dusk  = { top: [56, 40, 94], hor: [255, 136, 68] };
            const day   = { top: [42, 106, 206], hor: [188, 222, 236] };
            let a, b, t;
            if (s >= 0.25) return { top: day.top, hor: day.hor };
            if (s >= -0.12) { a = dusk; b = day; t = (s + 0.12) / 0.37; return { top: mix3(a.top, b.top, t), hor: mix3(a.hor, b.hor, t) } }
            if (s >= -0.45) { a = night; b = dusk; t = (s + 0.45) / 0.33; return { top: mix3(a.top, b.top, t), hor: mix3(a.hor, b.hor, t) } }
            return { top: night.top, hor: night.hor };
        }
        function paintSky(s) {
            const band = Math.round(clamp((s + 1) / 2, 0, 1) * 16);
            if (band === V.skyBand) return;
            V.skyBand = band;
            const pal = skyPalette(s);
            const c = V.skyTex ? V.skyTex.image : document.createElement('canvas');
            c.width = 512; c.height = 256;
            const q = c.getContext('2d');
            const gr = q.createLinearGradient(0, 0, 0, 256);
            gr.addColorStop(0, `rgb(${pal.top[0]|0},${pal.top[1]|0},${pal.top[2]|0})`);
            gr.addColorStop(0.62, `rgb(${mix3(pal.top, pal.hor, 0.6).map((v) => v|0).join(',')})`);
            gr.addColorStop(0.82, `rgb(${pal.hor[0]|0},${pal.hor[1]|0},${pal.hor[2]|0})`);
            gr.addColorStop(1, `rgb(${pal.hor[0]|0},${pal.hor[1]|0},${pal.hor[2]|0})`);
            q.fillStyle = gr; q.fillRect(0, 0, 512, 256);
            if (s < 0.02) {
                const starA = clamp01((0.02 - s) / 0.35);
                for (let i = 0; i < 130; i++) {
                    const rx = hash2(i, 71), ry = hash2(i, 193) * 0.55, rr = hash2(i, 37);
                    q.fillStyle = `rgba(255,255,255,${(0.35 + rr * 0.6) * starA})`;
                    q.fillRect(rx * 512, ry * 256, rr > 0.8 ? 2 : 1, rr > 0.8 ? 2 : 1);
                }
            }
            if (V.skyTex) V.skyTex.needsUpdate = true; else V.skyTex = canvasTex(c);
        }

        // ---------- рельеф ----------
        function terrainColor(wx, wy, h, m, k, slope) {
            let col;
            if (k === WAT.SEA) {
                // Морское дно по глубине: светло-песчаный мелководный шельф →
                // галька → камень → тёмная бездна. Раньше вся толща воды была
                // окрашена в две точки (24..98), поэтому свал читался плоской
                // синей заливкой; теперь видно, как дно уходит вниз.
                const d = clamp01((SEA_LVL - h) / 0.24);          // 0 у уреза → 1 в глубине
                if (d < 0.30) {
                    col = mix3([188, 176, 138], [140, 150, 128], d / 0.30);        // песок у берега
                } else if (d < 0.62) {
                    col = mix3([140, 150, 128], [86, 108, 104], (d - 0.30) / 0.32); // галька
                } else {
                    col = mix3([86, 108, 104], [26, 52, 74], (d - 0.62) / 0.38);    // камень → бездна
                }
                // Сбросовые слои на свале — как на обрывах суши, только в сине-сером.
                const strata = 0.86 + 0.16 * Math.sin(h * 130 + wx * 0.02);
                const steep = clamp01((slope - 0.10) / 0.30);
                if (steep > 0.02) col = mix3(col, [62 * strata, 84 * strata, 92 * strata], steep * 0.55);
                // Водоросли/тёмные пятна на мелководье — не дают песку быть плоским.
                const algae = clamp01((0.55 + 0.45 * hash2((wx / 55) | 0, (wy / 55) | 0)) - 0.55) * (1 - d);
                col = mix3(col, [58, 92, 70], algae * 0.5);
            } else if (k === WAT.LAKE || k === WAT.RIVER || k === WAT.POND) {
                col = mix3([22, 54, 78], [52, 112, 114], clamp01((h - 0.20) / 0.18));  // озёра и реки: сапфир → бирюза
            } else if (k === WAT.SWAMP) {
                col = mix3([44, 68, 46], [70, 90, 54], clamp01(m));
            } else {
                const dry = [138, 152, 74], mid = [82, 136, 58], wet = [56, 106, 52];
                col = m < 0.5 ? mix3(dry, mid, m / 0.5) : mix3(mid, wet, (m - 0.5) / 0.5);
                // Обрывы и крутые склоны: скальная порода со слоистостью.
                // У самого уреза воды обрыв не рисуем: полоса песка/гальки должна
                // оставаться целой, иначе берег получает серую «бахрому».
                const shore = clamp01((h - SEA_LVL) / 0.10);       // 0 у воды → 1 в 0.10 по высоте
                const cliff = clamp01((slope - 0.26) / 0.34) * shore;
                if (cliff > 0.01) {
                    const strata = 0.88 + 0.14 * Math.sin(h * 95 + wx * 0.015);
                    const rock = [92 * strata, 86 * strata, 78 * strata];
                    col = mix3(col, rock, cliff * 0.85);
                }
                if (h > 0.58) col = mix3(col, [106, 104, 96], clamp01((h - 0.58) / 0.16));      // высокогорные скалы
                if (h > 0.74) col = mix3(col, [176, 174, 162], clamp01((h - 0.74) / 0.12));      // светлые гребни
                if (h < SEA_LVL + 0.032) {
                    const wetSand = clamp01(1 - (h - SEA_LVL) / 0.014);
                    const sand = mix3([216, 196, 137], [198, 178, 122], hash2(wx|0, wy|0));
                    col = mix3(sand, [148, 132, 92], wetSand * 0.55);                            // влажная кромка пляжа
                }
            }
            // Край карты под водой: суша и дно уходят в глубокий цвет моря, чтобы
            // не читался «шельф» с прямоугольной границей. Только ниже уровня моря —
            // прибрежный песок не трогаем.
            if (h < SEA_LVL) {
                const edge = Math.min(wx, wy, WORLD - wx, WORLD - wy);
                const fade = clamp01((320 - edge) / 320);
                if (fade > 0) {
                    const deep = [18, 44, 66];
                    const dk = clamp01((SEA_LVL - h) / 0.35);
                    col = mix3(col, mix3(deep, [10, 30, 48], dk), fade);
                }
            }
            const patch = 0.94 + 0.075 * Math.sin(wx * 0.011 + 1.7) * Math.cos(wy * 0.0093 + 0.6) + 0.055 * hash2((wx / 89) | 0, (wy / 89) | 0);
            col = [col[0] * patch, col[1] * patch, col[2] * patch];
            if (sim.seasonIndex === 3 && k !== WAT.SEA && k !== WAT.LAKE && k !== WAT.RIVER && k !== WAT.POND) {
                const snowA = clamp01((h - 0.30) * 2.6) * 0.74 + 0.17;
                const v = clamp01(snowA * (0.85 + hash2(wx | 0, wy | 0) * 0.3));
                col = [col[0] * (1 - v) + 235 * v, col[1] * (1 - v) + 241 * v, col[2] * (1 - v) + 249 * v];
            } else if (sim.seasonIndex === 2 && k !== WAT.SEA && k !== WAT.LAKE && k !== WAT.RIVER && k !== WAT.POND) {
                col = [col[0] * 1.07 + 6, col[1] * 0.94, col[2] * 0.84];   // осенний подогрев сухой травы
            }
            const luma = 0.2126 * col[0] + 0.7152 * col[1] + 0.0722 * col[2];
            const SAT = 1.30;
            col = [luma + (col[0] - luma) * SAT, luma + (col[1] - luma) * SAT, luma + (col[2] - luma) * SAT];
            const j = 0.92 + hash2((wx|0) * 7 + 13, (wy|0) * 5 + 29) * 0.16;
            return [clamp01(col[0] * j / 255), clamp01(col[1] * j / 255), clamp01(col[2] * j / 255)];
        }

        function groundDetailTex() {
            const c = document.createElement('canvas'); c.width = c.height = 256;
            const q = c.getContext('2d');
            q.fillStyle = '#f2f2f2'; q.fillRect(0, 0, 256, 256);
            for (let i = 0; i < 5200; i++) {
                const x = hash2(i, 11) * 256, y = hash2(i, 23) * 256, r = 0.6 + hash2(i, 37) * 2.6;
                const v = 205 + hash2(i, 51) * 50;
                q.fillStyle = `rgba(${v|0},${v|0},${v|0},0.5)`;
                q.beginPath(); q.arc(x, y, r, 0, 6.3); q.fill();
            }
            for (let i = 0; i < 260; i++) {  // редкие тёмные крапинки (земля/камешки)
                const x = hash2(i, 67) * 256, y = hash2(i, 71) * 256;
                q.fillStyle = 'rgba(150,146,132,0.42)';
                q.fillRect(x, y, 1 + hash2(i, 83) * 2, 1 + hash2(i, 97) * 2);
            }
            const t = canvasTex(c, false);
            t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(36, 36);
            return t;
        }
        function buildTerrain() {
            const N = 176;
            const verts = new Float32Array((N + 1) * (N + 1) * 3);
            const cols = new Float32Array((N + 1) * (N + 1) * 3);
            const uvsT = new Float32Array((N + 1) * (N + 1) * 2);
            let p = 0, pc = 0, pu = 0;
            for (let gy = 0; gy <= N; gy++) {
                const wy = gy / N * WORLD;
                for (let gx = 0; gx <= N; gx++) {
                    const wx = gx / N * WORLD;
                    const h = heightAt(wx, wy), m = moistAt(wx, wy), k = watKind(wx, wy);
                    const dhx = elevAt(wx + 14, wy) - elevAt(wx - 14, wy);
                    const dhy = elevAt(wx, wy + 14) - elevAt(wx, wy - 14);
                    const slope = Math.hypot(dhx, dhy) / 28;
                    verts[p++] = wx; verts[p++] = elevAt(wx, wy); verts[p++] = wy;
                    uvsT[pu++] = gx / N; uvsT[pu++] = gy / N;
                    const c = terrainColor(wx, wy, h, m, k, slope);
                    cols[pc++] = c[0]; cols[pc++] = c[1]; cols[pc++] = c[2];
                }
            }
            const idx = new Uint32Array(N * N * 6);
            let q = 0;
            for (let gy = 0; gy < N; gy++) {
                for (let gx = 0; gx < N; gx++) {
                    const a = gy * (N + 1) + gx, b = a + 1, c2 = a + N + 1, d = c2 + 1;
                    idx[q++] = a; idx[q++] = c2; idx[q++] = b; idx[q++] = b; idx[q++] = c2; idx[q++] = d;
                }
            }
            const geo = new THREE.BufferGeometry();
            geo.setAttribute('position', new THREE.BufferAttribute(verts, 3));
            geo.setAttribute('color', new THREE.BufferAttribute(cols, 3));
            geo.setAttribute('uv', new THREE.BufferAttribute(uvsT, 2));
            geo.setIndex(new THREE.BufferAttribute(idx, 1));
            geo.computeVertexNormals();
            if (!V.groundTex) V.groundTex = groundDetailTex();
            const mat = new THREE.MeshLambertMaterial({ vertexColors: true, map: V.groundTex });
            if (sim.seasonIndex === 2) mat.color.setRGB(1.06, 0.97, 0.86);
            const mesh = new THREE.Mesh(geo, mat);
            mesh.renderOrder = 0;
            return mesh;
        }

        // Дно под водой на всю видимую дальность. Плоское и глубокое (−420):
        // всё, что выше, — рельеф карты. Нужно, чтобы сквозь полупрозрачную воду
        // вдали не просвечивало небо и не читались «плиты».
        // ВАЖНО: не поднимать поверхность у кромки — подъём залезает внутрь карты
        // и виден как светлое пятно с резким краем.
        function buildSeafloor() {
            const geo = new THREE.PlaneGeometry(18000, 18000, 1, 1);
            // цвет дна близок к глубокой воде: сквозь прозрачную воду он не должен
            // читаться «светлой плитой» на горизонте
            const mat = new THREE.MeshBasicMaterial({ color: 0x0e2b3f, depthWrite: true });
            const mesh = new THREE.Mesh(geo, mat);
            mesh.rotation.x = -Math.PI / 2;
            mesh.position.set(WORLD / 2, SEABED_Y - 14, WORLD / 2);
            mesh.renderOrder = -5;
            return mesh;
        }

        function buildWater() {
            if (!V.waterTex) V.waterTex = canvasTex(waveTex(), false);
            const t = V.waterTex;
            t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(7, 7);
            // Плоскость воды заметно больше карты: её край не должен попадать в кадр
            // даже с самой широкой камеры (дальность ~9 км при минимальном зуме).
            const WATER_SIZE = 18000;
            const geo = new THREE.PlaneGeometry(WATER_SIZE, WATER_SIZE, 1, 1);
            // Прозрачность 0.80 делала воду почти непроницаемой: подводный свал
            // (и вся работа по глубине) не читался вовсе — у берега был ровный
            // тёмно-синий лист. 0.62 оставляет глубину тёмной, но показывает дно.
            const mat = new THREE.MeshPhongMaterial({
                color: 0x28597f, transparent: true, opacity: 0.62,
                specular: 0xd6eef8, shininess: 150,
                map: t, emissive: 0x062236, depthWrite: false
            });
            // тайлинг делим по площади, чтобы масштаб волн на экране не изменился
            t.repeat.set(7 * WATER_SIZE / 5200, 7 * WATER_SIZE / 5200);
            const mesh = new THREE.Mesh(geo, mat);
            mesh.rotation.x = -Math.PI / 2;
            mesh.position.set(WORLD / 2, 0.4, WORLD / 2);
            mesh.renderOrder = 2;
            return mesh;
        }

        // дороги как рельефные ленты поверх земли (те же квадратичные кривые, что и в 2D)
        function buildRoads(lvl) {
            const group = new THREE.Group();
            if (!gfx.roads || !gfx.roads.length) return group;
            const roadW = lvl <= 2 ? 9 : lvl === 3 ? 12 : 15;
            const half = roadW / 2;
            const base = lvl <= 2 ? [176, 144, 104] : lvl === 3 ? [168, 160, 144] : [91, 97, 106];
            const edge = lvl <= 2 ? [125, 101, 64] : lvl === 3 ? [110, 106, 94] : [63, 68, 75];
            for (const r of gfx.roads) {
                if (r.minLevel > lvl) continue;
                const N = 40;
                const pos = [], col = [], index = [];
                for (let i = 0; i <= N; i++) {
                    const t = i / N, it = 1 - t;
                    const x = it * it * r.x0 + 2 * it * t * r.cx + t * t * r.x1;
                    const y = it * it * r.y0 + 2 * it * t * r.cy + t * t * r.y1;
                    // нормаль к кривой
                    const dx = 2 * it * (r.cx - r.x0) + 2 * t * (r.x1 - r.cx);
                    const dy = 2 * it * (r.cy - r.y0) + 2 * t * (r.y1 - r.cy);
                    const len = Math.hypot(dx, dy) || 1;
                    const nx = -dy / len, ny = dx / len;
                    const jitter = 0.85 + hash2((x * 3) | 0, (y * 3) | 0) * 0.3;
                    for (const side of [-1, 1]) {
                        const px = x + nx * half * side, py = y + ny * half * side;
                        pos.push(px, elevAt(px, py) + 1.1, py);
                        const c = side === 0 ? base : (Math.abs(side) === 1 && (i % 4 === 0) ? edge : base);
                        const j = (0.82 + hash2((px * 5) | 0, (py * 5) | 0) * 0.36) * jitter;
                        col.push(clamp01(c[0] * j / 255), clamp01(c[1] * j / 255), clamp01(c[2] * j / 255));
                    }
                }
                for (let i = 0; i < N; i++) {
                    const a = i * 2;
                    index.push(a, a + 1, a + 2, a + 1, a + 3, a + 2);
                }
                const geo = new THREE.BufferGeometry();
                geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
                geo.setAttribute('color', new THREE.Float32BufferAttribute(col, 3));
                geo.setIndex(index);
                geo.computeVertexNormals();
                const mat = new THREE.MeshLambertMaterial({ vertexColors: true, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 });
                const mesh = new THREE.Mesh(geo, mat);
                mesh.renderOrder = 1;
                group.add(mesh);
            }
            return group;
        }

        // ---------- небо, солнце, луна, облака ----------
        function buildSky() {
            paintSky(sunNow());
            // Радиус больше максимальной дистанции камеры (760/0.22^0.9 ≈ 2900 от цели)
            // плюс запас, чтобы при любом зуме/наклоне камера была глубоко внутри сферы
            // и её нижняя граница не попадала в кадр.
            const geo = new THREE.SphereGeometry(12000, 32, 18);
            const mat = new THREE.MeshBasicMaterial({ map: V.skyTex, side: THREE.BackSide, fog: false, depthWrite: false, toneMapped: false });
            const mesh = new THREE.Mesh(geo, mat);
            mesh.renderOrder = -100;
            mesh.frustumCulled = false;
            return mesh;
        }
        function buildSunsetFx() {
            const glowCv = radialTex(128, [[0, 'rgba(255,166,64,0.95)'], [0.4, 'rgba(255,110,40,0.42)'], [1, 'rgba(255,90,30,0)']]);
            const gm = new THREE.SpriteMaterial({ map: canvasTex(glowCv, false), transparent: true, depthWrite: false, depthTest: false, fog: false, toneMapped: false, blending: THREE.AdditiveBlending });
            V.sunsetGlow = new THREE.Sprite(gm); V.sunsetGlow.renderOrder = -85; V.sunsetGlow.scale.set(3400, 1500, 1);
            const glCv = radialTex(128, [[0, 'rgba(255,232,150,0.9)'], [0.5, 'rgba(255,190,90,0.32)'], [1, 'rgba(255,170,70,0)']]);
            const lm = new THREE.SpriteMaterial({ map: canvasTex(glCv, false), transparent: true, depthWrite: false, depthTest: false, fog: false, toneMapped: false, blending: THREE.AdditiveBlending });
            V.glitter = new THREE.Sprite(lm); V.glitter.renderOrder = 3;
            return [V.sunsetGlow, V.glitter];
        }
        function buildSunMoon() {
            const sunCv = radialTex(128, [[0, 'rgba(255,250,220,1)'], [0.25, 'rgba(255,224,130,1)'], [0.6, 'rgba(255,190,80,0.6)'], [1, 'rgba(255,180,70,0)']]);
            const moonCv = (() => {
                const c = document.createElement('canvas'); c.width = c.height = 96;
                const q = c.getContext('2d');
                q.fillStyle = '#e9edf5'; q.beginPath(); q.arc(48, 48, 30, 0, 6.3); q.fill();
                q.fillStyle = 'rgba(180,188,204,0.7)'; q.beginPath(); q.arc(38, 42, 7, 0, 6.3); q.arc(56, 56, 5, 0, 6.3); q.arc(52, 34, 4, 0, 6.3); q.fill();
                return c;
            })();
            const glowCv = radialTex(128, [[0, 'rgba(255,214,110,0.85)'], [0.5, 'rgba(255,178,80,0.28)'], [1, 'rgba(255,170,70,0)']]);
            const mk = (cv, scale) => {
                const m = new THREE.SpriteMaterial({ map: canvasTex(cv), transparent: true, depthWrite: false, depthTest: false, fog: false, toneMapped: false });
                const sp = new THREE.Sprite(m); sp.scale.set(scale, scale, 1); sp.renderOrder = -90; return sp;
            };
            V.sun = mk(sunCv, 240); V.moon = mk(moonCv, 150); V.glow = mk(glowCv, 900);
            return [V.sun, V.moon, V.glow];
        }
        function buildClouds() {
            if (!V.cloudTex) V.cloudTex = canvasTex(cloudTex());
            const arr = [];
            for (let i = 0; i < 14; i++) {
                const m = new THREE.SpriteMaterial({ map: V.cloudTex, transparent: true, opacity: 0.78, depthWrite: false, fog: false, color: 0xffffff });
                const sp = new THREE.Sprite(m);
                const w = 340 + hash2(i, 17) * 460, h = w * (0.52 + hash2(i, 29) * 0.18);
                sp.scale.set(w, h, 1);
                sp.position.set(hash2(i, 101) * 2900 - 200, 430 + hash2(i, 103) * 300, hash2(i, 107) * 2900 - 200);
                sp.renderOrder = -80;
                arr.push(sp);
            }
            return arr;
        }
        function updateSkyAndLights(s) {
            paintSky(s);
            const pal = skyPalette(s);
            const hor = new THREE.Color(pal.hor[0] / 255, pal.hor[1] / 255, pal.hor[2] / 255);
            V.scene.fog.color.copy(hor);
            if (V.renderer) V.renderer.setClearColor(hor, 1);
            const dayF = clamp01((s + 0.12) / 0.62);
            const wDim = weatherDim();
            // Туман привязан к дистанции камеры: на минимальном зуме камера уезжает
            // на ~2900 от цели, и фиксированный far=3900 съедал весь остров.
            const camDist = 760 / Math.pow(clamp(sim.camera.zoom, 0.22, 5), 0.9);
            const kf = Math.max(1, camDist / 1900);      // 1 при обычном зуме, ~1.5 на минимальном
            if (sim.weather === 'Дождь') { V.scene.fog.near = 950 * kf; V.scene.fog.far = 2900 * kf; }
            else if (sim.weather === 'Шторм') { V.scene.fog.near = 640 * kf; V.scene.fog.far = 2150 * kf; }
            else if (sim.weather === 'Снег') { V.scene.fog.near = 1050 * kf; V.scene.fog.far = 3050 * kf; }
            // far дальше: туман у горизонта имеет цвет неба (#dff0f6), и на прежнем
            // far=3900 дальняя вода выбеливалась в молоко ещё до горизонта.
            else { V.scene.fog.near = 2100 * kf; V.scene.fog.far = 5600 * kf; }
            V.hemi.intensity = (0.34 + 0.36 * dayF) * wDim + (1 - wDim) * 0.30;
            V.hemi.color.setRGB(lerp(0.34, 0.80, dayF), lerp(0.40, 0.90, dayF), lerp(0.58, 1.0, dayF));
            V.dir.intensity = (0.14 + 1.32 * clamp01((s + 0.08) / 0.6)) * wDim;
            const warm = clamp01(1 - Math.abs(s) * 1.6);
            V.dir.color.setRGB(lerp(1, 1, warm), lerp(0.93, 0.68, warm), lerp(0.84, 0.40, warm));
            const az = 0.9, el = Math.asin(clamp(s, -1, 1));
            V.dir.position.set(Math.cos(az) * Math.cos(el) * 900, Math.max(60, Math.sin(el) * 900 + 260), Math.sin(az) * Math.cos(el) * 900);
            // солнце/луна относительно цели камеры
            const tx = sim.camera.x, tz = sim.camera.y, R = 3300;
            if (V.sun) {
                const horizonF = clamp01(1 - Math.abs(s) / 0.30);
                V.sun.position.set(tx + Math.cos(az) * Math.cos(el) * R, Math.sin(el) * R * 0.55 + 120, tz - Math.sin(az) * Math.cos(el) * R);
                V.sun.scale.set(240 + 150 * horizonF, 240 + 150 * horizonF, 1);
                V.sun.material.opacity = clamp01((s + 0.22) / 0.42);
                V.moon.position.set(tx - Math.cos(az) * Math.cos(el) * R, -Math.sin(el) * R * 0.55 + 160, tz + Math.sin(az) * Math.cos(el) * R);
                V.moon.material.opacity = clamp01((0.15 - s) / 0.4);
                V.glow.position.copy(V.sun.position);
                V.glow.material.opacity = 0.55 * clamp01((s + 0.15) / 0.3) * (1 - clamp01((s - 0.35) / 0.4) * 0.4);
                const duskGlow = clamp01(1 - Math.abs(s - 0.02) / 0.33) * clamp01((s + 0.26) / 0.3);
                V.sunsetGlow.position.set(tx + Math.cos(az) * 3150, 40 + 240 * clamp01(s + 0.1), tz - Math.sin(az) * 3150);
                V.sunsetGlow.material.opacity = 0.58 * duskGlow;
                V.sunsetGlow.scale.set(3200, 1150, 1);
                const glit = clamp01(1 - Math.abs(s - 0.10) / 0.34) * (0.35 + 0.65 * clamp01(s + 0.08));
                V.glitter.position.set(tx + Math.cos(az) * 1150, 3.5, tz - Math.sin(az) * 1150);
                V.glitter.scale.set(1500, 240, 1);
                V.glitter.material.opacity = 0.6 * glit;
            }
            const nightTint = lerp(0.55, 1.0, dayF);
            const duskF = clamp01(1 - Math.abs(s + 0.02) / 0.26);
            for (const c of V.clouds) {
                c.material.opacity = 0.78 * (0.35 + 0.65 * dayF);
                if (duskF > 0.01) c.material.color.setRGB(lerp(nightTint, 1.0, duskF * 0.55), lerp(nightTint, 0.66, duskF * 0.55), lerp(lerp(0.85, 1.0, dayF), 0.52, duskF * 0.55));
                else c.material.color.setRGB(nightTint, nightTint, lerp(0.85, 1.0, dayF));
            }
            if (V.staticShadows) V.staticShadows.material.opacity = (0.42 + 0.58 * dayF) * (sim.weather === 'Ясно' ? 1 : 0.35);
            if (sim.weather !== 'Ясно') for (const c of V.clouds) c.material.opacity = Math.min(1, c.material.opacity * 1.45);
        }

        // ---------- настоящая погода: дождь, снег, гроза ----------
        function streakTex() {
            const c = document.createElement('canvas'); c.width = 32; c.height = 64;
            const q = c.getContext('2d');
            const g = q.createLinearGradient(0, 0, 0, 64);
            g.addColorStop(0, 'rgba(210,230,255,0)'); g.addColorStop(0.35, 'rgba(210,230,255,0.55)'); g.addColorStop(0.8, 'rgba(230,244,255,0.95)'); g.addColorStop(1, 'rgba(230,244,255,0)');
            q.fillStyle = g; q.beginPath(); q.moveTo(18, 2); q.lineTo(24, 2); q.lineTo(14, 62); q.lineTo(8, 62); q.closePath(); q.fill();
            return c;
        }
        function flakeTex() {
            const c = document.createElement('canvas'); c.width = c.height = 32;
            const q = c.getContext('2d');
            const g = q.createRadialGradient(16, 16, 1, 16, 16, 15);
            g.addColorStop(0, 'rgba(255,255,255,1)'); g.addColorStop(0.55, 'rgba(255,255,255,0.85)'); g.addColorStop(1, 'rgba(255,255,255,0)');
            q.fillStyle = g; q.fillRect(0, 0, 32, 32);
            return c;
        }
        function boltTex() {
            const c = document.createElement('canvas'); c.width = 128; c.height = 256;
            const q = c.getContext('2d');
            const pts = [[64, 4]];
            let x = 64;
            for (let y = 26; y <= 236; y += 18 + hash2(y, 5) * 14) { x += (hash2(y, 11) - 0.5) * 56; pts.push([x, y]); }
            const draw = (w, col) => { q.strokeStyle = col; q.lineWidth = w; q.lineJoin = 'round'; q.beginPath(); q.moveTo(pts[0][0], pts[0][1]); for (const p of pts) q.lineTo(p[0], p[1]); q.stroke(); };
            draw(11, 'rgba(190,215,255,0.35)'); draw(5, 'rgba(240,248,255,0.95)'); draw(1.6, '#ffffff');
            return c;
        }
        function buildWeather() {
            const mk = (tex, count) => {
                const pos = new Float32Array(count * 3);
                const cx0 = (typeof WORLD === 'number' ? WORLD : 2500) * 0.5;
                for (let i = 0; i < count; i++) {
                    pos[i * 3] = cx0 + (hash2(i, 3) - 0.5) * 760;
                    pos[i * 3 + 1] = 40 + hash2(i, 5) * 260;
                    pos[i * 3 + 2] = cx0 + (hash2(i, 7) - 0.5) * 760;
                }
                const g = new THREE.BufferGeometry();
                g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
                const m = new THREE.PointsMaterial({ size: 9, map: canvasTex(tex, false), transparent: true, depthWrite: false, opacity: 0.62, color: 0xdde9ff, sizeAttenuation: true });
                const pts = new THREE.Points(g, m);
                pts.frustumCulled = false; pts.visible = false; pts.renderOrder = 5;
                V.scene.add(pts);
                return { pts, pos, count };
            };
            V.rain = mk(streakTex(), 950); V.rain.pts.material.size = 26;
            V.snow = mk(flakeTex(), 650); V.snow.pts.material.size = 11; V.snow.pts.material.opacity = 0.92; V.snow.pts.material.color.set(0xffffff);
            V.bolt = new THREE.Sprite(new THREE.SpriteMaterial({ map: canvasTex(boltTex(), false), transparent: true, depthWrite: false, depthTest: false, fog: false, toneMapped: false, blending: THREE.AdditiveBlending, opacity: 0 }));
            V.bolt.renderOrder = 6; V.bolt.scale.set(420, 940, 1); V.scene.add(V.bolt);
            V.flash = 0; V.nextBoltAt = 0; V.thunderAt = 0; V.boltLife = 0;
        }
        function weatherDim() {
            return sim.weather === 'Шторм' ? 0.52 : sim.weather === 'Дождь' ? 0.70 : sim.weather === 'Снег' ? 0.86 : 1;
        }
        function thunderSound() {
            if (!sim.soundEnabled) return;
            try {
                const AC = window.AudioContext || window.webkitAudioContext; if (!AC) return;
                if (!sim.audioCtx) sim.audioCtx = new AC();
                const a = sim.audioCtx; if (a.state === 'suspended') a.resume();
                const dur = 1.6, buf = a.createBuffer(1, Math.floor(a.sampleRate * dur), a.sampleRate);
                const ch = buf.getChannelData(0);
                for (let i = 0; i < ch.length; i++) {
                    const t = i / ch.length;
                    ch[i] = (Math.random() * 2 - 1) * Math.pow(1 - t, 2.4) * (0.65 + 0.35 * Math.sin(t * 34 + Math.sin(t * 6.5) * 3.5));
                }
                const src = a.createBufferSource(); src.buffer = buf;
                const lp = a.createBiquadFilter(); lp.type = 'lowpass';
                lp.frequency.setValueAtTime(460, a.currentTime);
                lp.frequency.exponentialRampToValueAtTime(78, a.currentTime + dur);
                const g = a.createGain(); g.gain.setValueAtTime(0.5, a.currentTime); g.gain.exponentialRampToValueAtTime(0.001, a.currentTime + dur);
                src.connect(lp); lp.connect(g); g.connect(a.destination); src.start();
            } catch (_) {}
        }
        function updateWeather(dt, now) {
            const w = sim.weather;
            const rain = w === 'Дождь' || w === 'Шторм', storm = w === 'Шторм', snow = w === 'Снег';
            const cam = V.camera.position;
            if (V.rain) {
                V.rain.pts.visible = rain;
                if (rain) {
                    const pos = V.rain.pos, fall = storm ? 980 : 640, slant = storm ? 210 : 60;
                    const cx = cam.x, cy = cam.y, cz = cam.z;
                    for (let i = 0; i < V.rain.count; i++) {
                        let y = pos[i * 3 + 1] - fall * dt;
                        let x = pos[i * 3] - slant * dt;
                        if (y < cy - 60 || x < cx - 480) {
                            y = cy + 60 + hash2(i, (now / 977) | 0) * 150;
                            x = cx + (hash2(i, (now / 631) | 0) - 0.5) * 760;
                            pos[i * 3 + 2] = cz + (hash2(i, (now / 389) | 0) - 0.5) * 760;
                        }
                        pos[i * 3] = ((x - cx + 380) % 760 + 760) % 760 + cx - 380;
                        pos[i * 3 + 1] = y;
                    }
                    V.rain.pts.geometry.attributes.position.needsUpdate = true;
                    V.rain.pts.material.opacity = storm ? 0.78 : 0.58;
                    V.rain.pts.material.size = storm ? 32 : 22;
                }
            }
            if (V.snow) {
                V.snow.pts.visible = snow;
                if (snow) {
                    const pos = V.snow.pos, fall = 105, cx = cam.x, cy = cam.y, cz = cam.z;
                    for (let i = 0; i < V.snow.count; i++) {
                        let y = pos[i * 3 + 1] - fall * dt;
                        let x = pos[i * 3] + Math.sin(now / 1000 * 1.25 + i * 1.7) * 46 * dt;
                        if (y < cy - 60) {
                            y = cy + 80 + hash2(i, (now / 883) | 0) * 130;
                            x = cx + (hash2(i, (now / 547) | 0) - 0.5) * 720;
                            pos[i * 3 + 2] = cz + (hash2(i, (now / 421) | 0) - 0.5) * 720;
                        }
                        pos[i * 3] = ((x - cx + 360) % 720 + 720) % 720 + cx - 360;
                        pos[i * 3 + 1] = y;
                    }
                    V.snow.pts.geometry.attributes.position.needsUpdate = true;
                }
            }
            if (storm) {
                if (now >= V.nextBoltAt) {
                    V.nextBoltAt = now + 3200 + hash2((now / 997) | 0, 13) * 6500;
                    V.flash = 1.15; V.boltLife = 0.85; V.thunderAt = now + 450 + hash2((now / 733) | 0, 29) * 1100;
                    const ang = hash2((now / 389) | 0, 71) * 6.283;
                    V.bolt.position.set(cam.x + Math.cos(ang) * 1250, 480, cam.z + Math.sin(ang) * 1250);
                    V.bolt.material.opacity = 0.95;
                }
                if (V.thunderAt && now >= V.thunderAt) { thunderSound(); V.thunderAt = 0; }
            }
            if (V.boltLife > 0) {
                V.boltLife -= dt * 5.2;
                V.bolt.material.opacity = Math.max(0, Math.min(1, V.boltLife)) * 0.95;
                if (V.boltLife <= 0) V.bolt.material.opacity = 0;
            }
            if (V.flash > 0.02) {
                V.flash *= Math.pow(0.055, dt);
                V.dir.intensity += V.flash * 2.1;
                V.hemi.intensity += V.flash * 1.15;
                const fd = document.getElementById('flash3d');
                if (fd) fd.style.opacity = String(Math.min(0.48, V.flash * 0.42));
            } else if (V.flash !== 0) {
                V.flash = 0;
                const fd = document.getElementById('flash3d');
                if (fd) fd.style.opacity = '0';
            }
        }
        // ---------- атлас деревьев + инстансы ----------
        const TREE_TYPES = ['oak', 'pine', 'birch', 'willow', 'reed', 'bush', 'rock'];
        function loadPainted() {
            if (V.painted || V.paintedLoading) return;
            V.paintedLoading = true;
            const P = window.__PAINTED;
            V.painted = {};
            if (!P) { V.paintedLoading = false; return; }
            let pending = Object.keys(P).length;
            const done = () => {
                if (--pending > 0) return;
                V.paintedLoading = false;
                // мир уже построен — пересобираем деревья с рисованными клетками
                if (V.world && gfx.ready) {
                    const old = V.treeMesh;
                    if (old) { V.world.remove(old); old.geometry.dispose(); old.material.dispose(); }
                    V.treeMesh = buildTrees(); V.world.add(V.treeMesh);
                }
            };
            for (const t of Object.keys(P)) {
                const img = new Image();
                img.onload = () => { V.painted[t] = img; done(); };
                img.onerror = () => { done(); };
                img.src = P[t];
            }
            if (pending === 0) V.paintedLoading = false;
        }
        function loadPaintedAnimals() {
            if (V.paintedAnimals || V.paintedAnimalsLoading) return;
            V.paintedAnimalsLoading = true;
            const P = window.__PAINTED_ANIMALS;
            V.paintedAnimals = {};
            if (!P) { V.paintedAnimalsLoading = false; return; }
            let pending = Object.keys(P).length;
            const done = () => {
                if (--pending > 0) return;
                V.paintedAnimalsLoading = false;
                // звери уже на сцене — перезатирать не нужно: ключ сменится сам (новый bake через paintBake),
                // просто сбрасываем запечённые текстуры, чтобы они пересобрались с рисованными клетками
                for (const [, rec] of V.animals) { rec.key = ''; }
            };
            for (const t of Object.keys(P)) {
                const img = new Image();
                img.onload = () => { V.paintedAnimals[t] = img; done(); };
                img.onerror = () => { done(); };
                img.src = P[t];
            }
            if (pending === 0) V.paintedAnimalsLoading = false;
        }
        // сезонная перекраска рисованной клетки 110×140 (попиксельно, альфа не трогаем)
        function seasonalCell(img, si) {
            if (si === 1) return img;
            const c = document.createElement('canvas'); c.width = 110; c.height = 140;
            const q = c.getContext('2d');
            q.drawImage(img, 0, 0, 110, 140);
            const d = q.getImageData(0, 0, 110, 140), px = d.data;
            for (let i = 0; i < px.length; i += 4) {
                if (px[i + 3] === 0) continue;
                let r = px[i], g = px[i + 1], b = px[i + 2];
                const greenish = g > r && g > b;
                if (si === 2) {              // осень: зелень -> янтарь/кирпич, остальное тёплый сдвиг
                    if (greenish) { r = r * 1.32 + 26; g = g * 0.74 + 8; b = b * 0.42; }
                    else { r *= 1.08; g *= 0.9; b *= 0.78; }
                } else if (si === 3) {       // зима: десатурация + снегопад света
                    const v = 0.2126 * r + 0.7152 * g + 0.0722 * b;
                    r = v + (r - v) * 0.32 + 26; g = v + (g - v) * 0.32 + 30; b = v + (b - v) * 0.28 + 38;
                } else if (si === 0) {       // весна: чуть свежее и ярче
                    g *= 1.08; r *= 1.02; b *= 1.02;
                    const v = 0.2126 * r + 0.7152 * g + 0.0722 * b;
                    r += (v > 118 ? 14 : 5); g += (v > 118 ? 16 : 8); b += (v > 118 ? 12 : 5);
                }
                px[i] = r > 255 ? 255 : r; px[i + 1] = g > 255 ? 255 : g; px[i + 2] = b > 255 ? 255 : b;
            }
            q.putImageData(d, 0, 0);
            return c;
        }
        function loadPaintedPeople() {
            if (V.paintedPeople || V.paintedPeopleLoading) return;
            V.paintedPeopleLoading = true;
            const P = window.__PAINTED_PEOPLE;
            V.paintedPeople = {};
            if (!P) { V.paintedPeopleLoading = false; return; }
            let pending = Object.keys(P).length;
            const done = () => {
                if (--pending > 0) return;
                V.paintedPeopleLoading = false;
                // сбрасываем кэш ключей — жители перерисуются рисованными
                if (V.people) for (const [, rec] of V.people) rec.key = '';
            };
            for (const t of Object.keys(P)) {
                const img = new Image();
                img.onload = () => { V.paintedPeople[t] = img; done(); };
                img.onerror = () => { done(); };
                img.src = P[t];
            }
            if (pending === 0) V.paintedPeopleLoading = false;
        }
        // рисованный житель: клетка по направлению/фазе походки; качание/повороты — в syncPeople (кадр!)
        function drawPaintedPerson(p, q, S, adult, warOn) {
            const PP = V.paintedPeople;
            const base = !adult ? 'child' : (p.sex === 'Ж' ? 'woman' : 'man');
            const sleeping = !!(p.life && p.life.act === 'sleep' && !p.life.walk);
            const dir = S.dir === 'side' ? 'side' : S.dir === 'back' ? 'back' : 'front';
            let cellName = base + '_' + dir;
            if (!sleeping) cellName = walkCellOf(base, S);
            const img = PP && (PP[cellName] || PP[base + '_' + dir] || PP[base + '_front']);
            if (!img) { drawPainterlyPerson(p, q, S, adult, warOn); return; }
            const fcol = (typeof FACTION_COL !== 'undefined' && FACTION_COL[p.faction]) || '#8a8a8a';
            q.drawImage(img, 0, 0, 160, 160);
            // перевязь фракции через грудь (мягкий тканевый бэнд)
            q.save();
            q.translate(80, 78); q.rotate(0.5);
            const band = q.createLinearGradient(0, -4.6, 0, 4.6);
            band.addColorStop(0, shade(fcol, 0.34)); band.addColorStop(0.45, fcol); band.addColorStop(1, shade(fcol, -0.36));
            q.globalAlpha = 0.62;
            q.fillStyle = band; rr(q, -40, -4.6, 80, 9.2, 4.6); q.fill();
            q.globalAlpha = 0.22; q.fillStyle = '#000'; q.fillRect(-40, 2.6, 80, 1.6);
            q.globalAlpha = 0.38; q.fillStyle = 'rgba(255,255,255,0.6)'; q.fillRect(-40, -3.6, 80, 1.1);
            q.restore();
        }
        function buildTreeAtlas() {
            const si = sim.seasonIndex;
            if (V.treeAtlas && V.treeSeason === si) return;
            V.treeSeason = si;
            const tw = 110, th = 140;
            const c = document.createElement('canvas'); c.width = tw * TREE_TYPES.length; c.height = th;
            const q = c.getContext('2d');
            for (let i = 0; i < TREE_TYPES.length; i++) {
                const painted = V.painted && V.painted[TREE_TYPES[i]];
                const src = painted ? seasonalCell(painted, si) : treeSprite(TREE_TYPES[i], si);
                q.drawImage(src, i * tw, 0, tw, th);
            }
            if (V.treeAtlas) V.treeAtlas.dispose();
            V.treeAtlas = canvasTex(c);
        }
        function buildTrees() {
            buildTreeAtlas();
            const si = sim.seasonIndex;
            const list = (gfx.trees || []).filter((t) => !t.hide);
            V.treeCount = list.length;
            const quad = new THREE.BufferGeometry();
            quad.setAttribute('position', new THREE.Float32BufferAttribute([0, 0, 0, 1, 0, 0, 1, 1, 0, 0, 1, 0], 3));
            quad.setAttribute('uv', new THREE.Float32BufferAttribute([0, 0, 1, 0, 1, 1, 0, 1], 2));
            quad.setIndex([0, 1, 2, 0, 2, 3]);
            const inst = new THREE.InstancedBufferGeometry();
            inst.index = quad.index; inst.attributes.position = quad.attributes.position; inst.attributes.uv = quad.attributes.uv;
            inst.instanceCount = list.length;
            const offsets = new Float32Array(list.length * 3), scales = new Float32Array(list.length * 2), uvs = new Float32Array(list.length * 4), flips = new Float32Array(list.length), tints = new Float32Array(list.length * 3);
            const n = TREE_TYPES.length;
            for (let i = 0; i < list.length; i++) {
                const t = list[i];
                const ti = Math.max(0, TREE_TYPES.indexOf(t.type));
                const w = 58 * (t.s || 1), h = w * 140 / 110;
                offsets[i * 3] = t.x; offsets[i * 3 + 1] = elevAt(t.x, t.y) - 2; offsets[i * 3 + 2] = t.y;
                scales[i * 2] = w; scales[i * 2 + 1] = h;
                uvs[i * 4] = ti / n; uvs[i * 4 + 1] = 0; uvs[i * 4 + 2] = 1 / n; uvs[i * 4 + 3] = 1;
                flips[i] = t.flip ? 1 : 0;
                const tb = 0.84 + hash2((t.x * 13) | 0, (t.y * 7) | 0) * 0.34;
                const tw = hash2((t.y * 11) | 0, (t.x * 5) | 0) - 0.5;
                tints[i * 3] = tb * (1 + tw * 0.10); tints[i * 3 + 1] = tb; tints[i * 3 + 2] = tb * (1 - tw * 0.10);
            }
            inst.setAttribute('offset', new THREE.InstancedBufferAttribute(offsets, 3));
            inst.setAttribute('aScale', new THREE.InstancedBufferAttribute(scales, 2));
            inst.setAttribute('aUv', new THREE.InstancedBufferAttribute(uvs, 4));
            inst.setAttribute('aFlip', new THREE.InstancedBufferAttribute(flips, 1));
            inst.setAttribute('aTint', new THREE.InstancedBufferAttribute(tints, 3));
            const mat = new THREE.ShaderMaterial({
                uniforms: THREE.UniformsUtils.merge([THREE.UniformsLib.fog, { map: { value: V.treeAtlas } }]),
                fog: true,
                vertexShader: `
                    attribute vec3 offset; attribute vec2 aScale; attribute vec4 aUv; attribute float aFlip; attribute vec3 aTint;
                    varying vec2 vUv; varying vec3 vTint;
                    #include <fog_pars_vertex>
                    void main() {
                        float ux = aFlip > 0.5 ? 1.0 - uv.x : uv.x;
                        vUv = aUv.xy + vec2(ux, uv.y) * aUv.zw;
                        vTint = aTint;
                        vec4 mv = modelViewMatrix * vec4(offset, 1.0);
                        mv.xy += (vec2(uv.x - 0.5, uv.y)) * aScale;
                        gl_Position = projectionMatrix * mv;
                        vec4 mvPosition = mv;
                        #include <fog_vertex>
                    }`,
                fragmentShader: `
                    uniform sampler2D map;
                    varying vec2 vUv; varying vec3 vTint;
                    #include <fog_pars_fragment>
                    void main() {
                        vec4 c = texture2D(map, vUv);
                        if (c.a < 0.42) discard;
                        c.rgb *= vTint;
                        gl_FragColor = c;
                        #include <fog_fragment>
                    }`,
                side: THREE.DoubleSide
            });
            const mesh = new THREE.Mesh(inst, mat);
            mesh.frustumCulled = false;
            mesh.renderOrder = 0;
            return mesh;
        }

        // ---------- тени (инстансные пятна на земле) ----------
        function shadowBlobTex() {
            return radialTex(96, [[0, 'rgba(8,14,24,0.52)'], [0.55, 'rgba(8,14,24,0.30)'], [1, 'rgba(8,14,24,0)']]);
        }
        function buildStaticShadows(extra) {
            const items = [];
            for (const t of (gfx.trees || [])) {
                if (t.hide) continue;
                const s = 58 * (t.s || 1);
                items.push({ x: t.x + s * 0.10, y: t.y + s * 0.07, sx: s * 0.52, sy: s * 0.34 });
            }
            for (const h of V.houses) items.push({ x: h.x + h.ww * 0.12, y: h.y + h.ww * 0.08, sx: h.ww * 0.52, sy: h.ww * 0.22 });
            for (const b of V.buildings) items.push({ x: b.x + b.ww * 0.12, y: b.y + b.ww * 0.08, sx: b.ww * 0.52, sy: b.ww * 0.22 });
            for (const it of (extra || [])) items.push(it);
            const geo = new THREE.PlaneGeometry(2, 2);
            const mat = new THREE.MeshBasicMaterial({ map: canvasTex(V.shadowCv || (V.shadowCv = shadowBlobTex()), false), transparent: true, depthWrite: false });
            const mesh = new THREE.InstancedMesh(geo, mat, items.length);
            const m4 = new THREE.Matrix4(), q = new THREE.Quaternion().setFromEuler(new THREE.Euler(-Math.PI / 2, 0, 0)), sc = new THREE.Vector3(), pos = new THREE.Vector3();
            for (let i = 0; i < items.length; i++) {
                const it = items[i];
                pos.set(it.x, elevAt(it.x, it.y) + 1.3, it.y);
                sc.set(it.sx, it.sy, 1);
                m4.compose(pos, q, sc);
                mesh.setMatrixAt(i, m4);
            }
            mesh.instanceMatrix.needsUpdate = true;
            mesh.renderOrder = 1;
            mesh.frustumCulled = false;
            return mesh;
        }

        // ---------- здания и дома (рисованные билборды) ----------
        function buildingTexture(kind, lvl, variant) {
            const art = artForBuilding(kind, lvl, variant);
            if (art) { const as = artSprite(art); if (as) return as.cv; }
            const meta = buildingSprite(kind, lvl, variant);
            return meta.cv;
        }
        function landmarkTexture(art) { const as = artSprite(art); return as ? as.cv : null; }
        function addBillboard(list, x, y, w, tex, anchorY = 0.094, renderOrder = 0) {
            if (!tex) return null;
            const mat = new THREE.SpriteMaterial({ map: canvasTex(tex), transparent: true, alphaTest: 0.30, depthWrite: true });
            const sp = new THREE.Sprite(mat);
            sp.center.set(0.5, anchorY);
            sp.scale.set(w, w, 1);
            sp.position.set(x, elevAt(x, y) + 2, y);
            sp.renderOrder = renderOrder;
            list.push(sp);
            return sp;
        }
        function buildHouses() {
            const lvl = sim.settlement?.stageLevel || 1;
            const list = [];
            V.houses = []; V.buildings = [];
            const town = getCurrentSettlementStage ? getCurrentSettlementStage() : null;
            for (const o of (gfx.houses || [])) {
                if (o.minLevel > lvl) continue;
                let tex, ww;
                if (o.art) { tex = landmarkTexture(o.art); ww = 100; }
                else { const meta = houseSprite(lvl, o.v); tex = meta.cv; ww = 74; }
                const sp = addBillboard(list, o.x, o.y, ww, tex);
                V.houses.push({ x: o.x, y: o.y, ww, sp, art: o.art || null });
            }
            for (const b of (sim.buildings || [])) {
                const kind = BUILD_KIND_BY_ID[b.id] || b.kind;
                const ww = 112 * (BUILD_SCALE[kind] || 1) * (0.92 + 0.02 * lvl);
                const tex = buildingTexture(kind, lvl, 0);
                const sp = addBillboard(list, b.x, b.y, ww, tex);
                V.buildings.push({ x: b.x, y: b.y, ww, sp, name: b.name || '' });
            }
            return list;
        }

// ============ рисованные жители v6 (билборды 160×160) ============
        const SKIN_T = ['#f3cfae', '#e8b98f', '#cd9a6c', '#a9764f', '#7c5636'];
        const HAIR_T = ['#241610', '#3d2417', '#5d3a1e', '#7e6a4e', '#b8b0a1'];
        function pHash(str) {
            let h = 2166136261;
            for (let i = 0; i < str.length; i++) { h ^= str.charCodeAt(i); h = Math.imul(h, 16777619); }
            return h >>> 0;
        }
        function classKeyOf(p) {
            const sc = p.socialClass || '';
            if (sc.includes('элита')) return 'elite';
            if (p.inSyndicate || (p.wanted | 0) > 0) return 'synd';
            if (sc.includes('Ремесленник') || p.role === 'Страж/судья') return 'guild';
            return 'folk';
        }
        const CLASS_CLOTH = {
            folk:  ['#6d4b30', '#565123', '#424c2c', '#5e4130'],
            guild: ['#3e5a74', '#37455e', '#43365e', '#2f4a4e'],
            elite: ['#4a2f5e', '#33264a', '#5e2f43', '#2e3a5e'],
            synd:  ['#3d2828', '#2c2c34']
        };
        function rr(q, x, y, w, h, r) {
            q.beginPath();
            q.moveTo(x + r, y);
            q.lineTo(x + w - r, y); q.arcTo(x + w, y, x + w, y + r, r);
            q.lineTo(x + w, y + h - r); q.arcTo(x + w, y + h, x + w - r, y + h, r);
            q.lineTo(x + r, y + h); q.arcTo(x, y + h, x, y + h - r, r);
            q.lineTo(x, y + r); q.arcTo(x, y, x + r, y, r);
            q.closePath();
        }
        function shade(hex, f) {  // f>0 светлее, f<0 темнее; hex #rrggbb
            const n = parseInt(hex.slice(1), 16);
            let r = (n >> 16) & 255, g = (n >> 8) & 255, b = n & 255;
            if (f >= 0) { r += (255 - r) * f; g += (255 - g) * f; b += (255 - b) * f; }
            else { r *= 1 + f; g *= 1 + f; b *= 1 + f; }
            return `rgb(${r|0},${g|0},${b|0})`;
        }
        function drawPainterlyPerson(p, q, S, adult, warOn) {
            const H = pHash(String(p.id || p.name || 'x'));
            const skin = SKIN_T[H % SKIN_T.length];
            const hair = HAIR_T[(H >>> 3) % HAIR_T.length];
            const cls = classKeyOf(p);
            const clothSet = CLASS_CLOTH[cls];
            const cloth = clothSet[(H >>> 5) % clothSet.length];
            const female = p.sex === 'Ж';
            const k = adult ? 1 : 0.74;
            const isSleep = !!(p.life && p.life.act === 'sleep' && !p.life.walk);
            const mv = isSleep ? 0 : (S.mv || 0);
            const phase = S.phase || 0;
            const swing = Math.sin(phase) * mv;
            const dir = S.dir || 'side';
            const faceL = true;  // канон: профиль всегда влево, зеркалит спрайт.scale.x
            const fcol = (typeof FACTION_COL !== 'undefined' && FACTION_COL[p.faction]) || '#8a8a8a';

            q.save();
            q.translate(80, 154); q.scale(k, k); q.translate(-80, -154);

            // ===== ноги (танец походки вокруг бёдер) =====
            const hipY = 112, legL = 36, legW = 11, hipDX = 8.5;
            const legCol = shade(cloth, -0.42), legFar = shade(cloth, -0.58);
            for (const side of [-1, 1]) {
                const ang = swing * 0.52 * side;
                const far = (dir === 'side' && side === (faceL ? 1 : -1));
                q.save();
                q.translate(80 + side * hipDX, hipY);
                q.rotate(ang);
                const gr = q.createLinearGradient(-legW, 0, legW, 0);
                gr.addColorStop(0, far ? legFar : shade(legCol, -0.18));
                gr.addColorStop(0.42, far ? legFar : legCol);
                gr.addColorStop(0.78, far ? legFar : shade(legCol, 0.22));
                gr.addColorStop(1, far ? legFar : shade(legCol, -0.3));
                q.fillStyle = gr; rr(q, -legW / 2, 0, legW, legL, 5); q.fill();
                // ботинок
                q.fillStyle = shade('#241a12', far ? -0.3 : 0.1);
                rr(q, -legW / 2 - 1.2, legL - 9, legW + 2.4, 10, 4); q.fill();
                q.fillStyle = 'rgba(255,235,200,0.28)'; q.fillRect(-legW / 2 - 1.2, legL - 9.5, legW + 2.4, 2);
                q.restore();
            }

            // ===== торс (трапеция с мягким светом) =====
            const shY = 66, waistY = 114, shHW = 17.5, wHW = 13;
            const torsoPath = () => {
                q.beginPath();
                q.moveTo(80 - shHW, shY + 6);
                q.quadraticCurveTo(80 - shHW - 2, shY + 1, 80 - shHW + 4, shY);
                q.lineTo(80 + shHW - 4, shY);
                q.quadraticCurveTo(80 + shHW + 2, shY + 1, 80 + shHW, shY + 6);
                q.lineTo(80 + wHW, waistY);
                q.quadraticCurveTo(80, waistY + 3.5, 80 - wHW, waistY);
                q.closePath();
            };
            torsoPath();
            const tg = q.createLinearGradient(0, shY, 0, waistY);
            tg.addColorStop(0, shade(cloth, 0.20));
            tg.addColorStop(0.55, cloth);
            tg.addColorStop(1, shade(cloth, -0.30));
            q.fillStyle = tg; q.fill();
            // боковое затенение
            torsoPath(); q.save(); q.clip();
            const sideShade = q.createLinearGradient(80 - shHW, 0, 80 + shHW, 0);
            sideShade.addColorStop(0, 'rgba(0,0,0,0)');
            sideShade.addColorStop(0.82, 'rgba(20,12,8,0.34)');
            sideShade.addColorStop(1, 'rgba(20,12,8,0.5)');
            q.fillStyle = sideShade; q.fillRect(0, shY - 2, 160, waistY - shY + 8);
            // складки ткани
            q.strokeStyle = 'rgba(24,14,8,0.30)'; q.lineWidth = 1.15;
            for (const fx of [-7.5, 0, 7.5]) {
                q.beginPath(); q.moveTo(80 + fx, shY + 9); q.quadraticCurveTo(80 + fx * 1.12, (shY + waistY) / 2, 80 + fx * 0.8, waistY - 3); q.stroke();
            }
            // перевязь фракции
            q.save();
            q.translate(80, (shY + waistY) / 2); q.rotate(0.62);
            q.fillStyle = fcol; q.globalAlpha = 0.9; q.fillRect(-26, -4.6, 52, 9.2);
            q.globalAlpha = 0.35; q.fillStyle = '#000'; q.fillRect(-26, 3.1, 52, 1.6);
            q.restore();
            // элита: золотой галун
            if (cls === 'elite') {
                q.strokeStyle = 'rgba(232,197,110,0.95)'; q.lineWidth = 2.1;
                q.beginPath(); q.moveTo(80 - shHW + 5, shY + 4.5); q.lineTo(80 + shHW - 5, shY + 4.5); q.stroke();
            }
            q.restore(); // clip

            // пояс и пряжка
            q.fillStyle = shade('#2a1d12', 0); rr(q, 80 - wHW - 1, 100, (wHW + 1) * 2, 8.5, 3); q.fill();
            q.fillStyle = '#d8b25e'; rr(q, 80 - 4, 101.4, 8, 5.6, 1.6); q.fill();
            q.fillStyle = 'rgba(255,255,255,0.65)'; q.fillRect(80 - 4, 101.4, 8, 1.3);

            // ===== руки (взмах в противофазе ног) =====
            const armL = 32, armW = 8.2, shX = shHW - 2;
            for (const side of [-1, 1]) {
                const far = (dir === 'side' && side === (faceL ? 1 : -1));
                const ang = -swing * 0.5 * side + (isSleep ? 0.16 * side : 0);
                q.save();
                q.translate(80 + side * shX, shY + 6);
                q.rotate(ang);
                const ag = q.createLinearGradient(0, 0, 0, armL);
                ag.addColorStop(0, shade(cloth, far ? -0.30 : -0.08));
                ag.addColorStop(1, shade(cloth, far ? -0.48 : -0.24));
                q.fillStyle = ag; rr(q, -armW / 2, 0, armW, armL, 4.5); q.fill();
                // кисть
                q.fillStyle = far ? shade(skin, -0.3) : skin;
                q.beginPath(); q.arc(0, armL + 1.5, 4.3, 0, 6.3); q.fill();
                q.restore();
            }
            // ===== голова =====
            const headY = 44, headR = 14;
            // шея
            q.fillStyle = shade(skin, -0.22); q.fillRect(80 - 4.5, 52, 9, 7);
            // лицо-сфера
            const fg = q.createRadialGradient(80 - 4.5, headY - 4.5, 2, 80, headY, headR + 2);
            fg.addColorStop(0, shade(skin, 0.30));
            fg.addColorStop(0.55, skin);
            fg.addColorStop(1, shade(skin, -0.34));
            q.fillStyle = fg; q.beginPath(); q.arc(80, headY, headR, 0, 6.3); q.fill();
            // уши
            q.fillStyle = shade(skin, -0.12);
            q.beginPath(); q.arc(80 - headR + 1.5, headY + 1, 2.6, 0, 6.3); q.arc(80 + headR - 1.5, headY + 1, 2.6, 0, 6.3); q.fill();
            const beard = p.sex !== 'Ж' && ((H >>> 9) % 4 === 0);
            if (dir !== 'back') {
                if (dir === 'side') {
                    const sx = faceL ? -1 : 1;
                    // бровь и глаз в профиль
                    q.fillStyle = '#2a1a12';
                    q.beginPath(); q.arc(80 + sx * 5.5, headY - 1.6, 1.65, 0, 6.3); q.fill();
                    q.fillStyle = 'rgba(255,255,255,0.75)'; q.beginPath(); q.arc(80 + sx * 5.5 + 0.5, headY - 2.1, 0.5, 0, 6.3); q.fill();
                    // нос
                    q.strokeStyle = shade(skin, -0.30); q.lineWidth = 1.5;
                    q.beginPath(); q.moveTo(80 + sx * (headR - 1), headY + 2.5); q.lineTo(80 + sx * (headR + 2.6), headY + 5); q.lineTo(80 + sx * (headR - 1.5), headY + 6.4); q.stroke();
                    // рот
                    q.strokeStyle = 'rgba(60,30,22,0.75)'; q.lineWidth = 1.1;
                    q.beginPath(); q.moveTo(80 + sx * 5.5, headY + 8.6); q.lineTo(80 + sx * 8.5, headY + 8.6); q.stroke();
                    if (beard) { q.fillStyle = hair; q.globalAlpha = 0.88; q.beginPath(); q.ellipse(80 + sx * 6.5, headY + 10.5, 5.2, 4.2, 0, 0, 6.3); q.fill(); q.globalAlpha = 1; }
                } else {
                    // два глаза анфас
                    for (const side of [-1, 1]) {
                        q.fillStyle = '#241722';
                        q.beginPath(); q.ellipse(80 + side * 5.6, headY - 1.4, 1.8, 2.15, 0, 0, 6.3); q.fill();
                        q.fillStyle = 'rgba(255,255,255,0.8)';
                        q.beginPath(); q.arc(80 + side * 5.6 + 0.6, headY - 2, 0.55, 0, 6.3); q.fill();
                        q.strokeStyle = shade(hair, -0.25); q.lineWidth = 1.15;
                        q.beginPath(); q.moveTo(80 + side * 3.4, headY - 4.6); q.lineTo(80 + side * 7.8, headY - 5.2); q.stroke();
                    }
                    // нос
                    q.strokeStyle = shade(skin, -0.32); q.lineWidth = 1.35;
                    q.beginPath(); q.moveTo(80, headY + 1.5); q.lineTo(80, headY + 4.6); q.stroke();
                    // рот: улыбка/нейтраль по хешу
                    q.strokeStyle = 'rgba(60,30,22,0.8)'; q.lineWidth = 1.2;
                    const smile = ((H >>> 7) % 3) - 1; // -1 😐  0 :|  1 🙂
                    q.beginPath();
                    if (smile > 0) q.arc(80, headY + 6.2, 3.6, 0.25, Math.PI - 0.25);
                    else if (smile < 0) q.arc(80, headY + 11.6, 3.4, Math.PI + 0.35, -0.35);
                    else { q.moveTo(80 - 3, headY + 8.4); q.lineTo(80 + 3, headY + 8.4); }
                    q.stroke();
                    // румянец
                    q.fillStyle = 'rgba(214,110,95,0.28)';
                    q.beginPath(); q.arc(80 - 8.6, headY + 3.4, 2.4, 0, 6.3); q.arc(80 + 8.6, headY + 3.4, 2.4, 0, 6.3); q.fill();
                    if (beard) { q.fillStyle = hair; q.globalAlpha = 0.88; q.beginPath(); q.ellipse(80, headY + 10, 8, 5.6, 0, 0, 6.3); q.fill(); q.globalAlpha = 1; }
                }
            }
            // ===== волосы =====
            q.fillStyle = hair;
            const hairStyle = female ? ((H >>> 11) % 3) : ((H >>> 11) % 4);
            if (dir === 'back') {
                q.beginPath(); q.arc(80, headY - 1, headR + 0.4, Math.PI * 0.92, Math.PI * 2.08); q.fill();
                if (female) { rr(q, 80 - headR - 1, headY - 2, 7.5, 22, 3.5); q.fill(); rr(q, 80 + headR - 6.5, headY - 2, 7.5, 22, 3.5); q.fill(); }
            } else if (female) {
                q.beginPath(); q.arc(80, headY - 1.2, headR + 0.3, Math.PI, Math.PI * 2); q.fill();
                if (hairStyle === 0) { // длинные curtains
                    rr(q, 80 - headR - 2, headY - 3, 8, 30, 3.6); q.fill();
                    rr(q, 80 + headR - 6, headY - 3, 8, 30, 3.6); q.fill();
                } else if (hairStyle === 1) { // пучок
                    q.beginPath(); q.arc(80, headY - headR - 1.5, 4.6, 0, 6.3); q.fill();
                } else { // коса
                    rr(q, faceL ? 80 + headR - 6 : 80 - headR - 2, headY - 2, 7, 27, 3.2); q.fill();
                }
            } else {
                q.beginPath(); q.arc(80, headY - 1.2, headR + 0.3, Math.PI, Math.PI * 2); q.fill();
                if (hairStyle === 1) { // растрёпанность: три шипа
                    for (let i = -1; i <= 1; i++) {
                        q.beginPath();
                        q.moveTo(80 + i * 7 - 3.2, headY - headR + 1.5);
                        q.lineTo(80 + i * 7 + 0.4, headY - headR - 4.6 - (i === 0 ? 2.4 : 0));
                        q.lineTo(80 + i * 7 + 3.8, headY - headR + 1.5);
                        q.closePath(); q.fill();
                    }
                } else if (hairStyle === 2) { // лысеющая макушка: пробел + блеск
                    q.fillStyle = skin; q.beginPath(); q.ellipse(80, headY - headR + 2.6, 6.2, 3.4, 0, Math.PI, Math.PI * 2); q.fill();
                    q.fillStyle = 'rgba(255,255,255,0.4)'; q.beginPath(); q.ellipse(79, headY - headR + 1.6, 3.2, 1.3, -0.2, 0, 6.3); q.fill();
                }
                // иначе — аккуратная короткая стрижка (уже закрашена дугой)
            }
            // височная проседь элитам — уважением к возрасту
            if (cls === 'elite') {
                q.fillStyle = 'rgba(220,220,226,0.55)';
                q.beginPath(); q.arc(80 - headR + 3, headY + 1, 2.4, 0, 6.3); q.arc(80 + headR - 3, headY + 1, 2.4, 0, 6.3); q.fill();
            }
            q.restore();
        }

        // Исходные клетки нарисованы в обе стороны, поэтому направление каждой
        // профильной клетки указывается отдельно, а не предполагается общим.
        const WALK_SEQ = {
            man: ['man_walk_a', 'man_side', 'man_walk_b', 'man_side'],
            woman: ['woman_walk_a', 'woman_side', 'woman_walk_b', 'woman_side'],
            child: ['child_walk_a', 'child_side', 'child_walk_b', 'child_side']
        };
        const RIGHT_FACING_CELLS = new Set(['man_walk_b', 'man_walk_c', 'woman_walk_a']);
        function walkCellOf(base, S) {
            const dir = S.dir || 'front';
            if ((S.mv || 0) < 0.15) return base + '_' + dir;
            const step = Math.floor(((S.phase || 0) % (2 * Math.PI) + 2 * Math.PI) % (2 * Math.PI) * 2 / Math.PI);
            if (dir === 'side') return WALK_SEQ[base][step];
            return [base + '_' + dir + '_a', base + '_' + dir,
                    base + '_' + dir + '_b', base + '_' + dir][step];
        }
        function personCellFlip(cell, face) {
            return (face > 0) !== RIGHT_FACING_CELLS.has(cell);
        }
        // Сохранение направления до конца искусственного разворота заставляло
        // персонажа несколько кадров идти назад; ориентация следует движению сразу.
        function updateTurn(S, ndir, nface) {
            S.tgtDir = S.dispDir = ndir; S.tgtFace = S.dispFace = nface;
            S.turnT = 1; S.turnLean = 0;
        }
        function turnSquash(S) { return 1; }
        function turnLean(S) { return 0; }
        function movementDirection(dx, dy, az, current, face) {
            const vdx = dx * Math.cos(az) - dy * Math.sin(az);
            const vty = dx * Math.sin(az) + dy * Math.cos(az);
            const ax = Math.abs(vdx), ay = Math.abs(vty);
            let dir = current || 'side';
            if (dir === 'side' ? ay > ax * 1.12 : ay * 1.12 >= ax)
                dir = vty >= 0 ? 'front' : 'back';
            else dir = 'side';
            // Даже при движении в глубину сохраняем знак горизонтальной
            // проекции: у зверей пока только профильные исходные рисунки.
            if (ax > 1e-7) face = vdx > 0 ? 1 : -1;
            return { dir, face };
        }
        // ---------- люди и звери (запекаем как билборды) ----------
        function sleepingCell(p, S, base) {
            return p.life && p.life.act === 'sleep' && !p.life.walk ? base + '_' + S.dir : walkCellOf(base, S);
        }
        function personAppearanceKey(p, S, adult, warOn, tech) {
            const sleeping = p.life && p.life.act === 'sleep' && !p.life.walk;
            const base = !adult ? 'child' : (p.sex === 'Ж' ? 'woman' : 'man');
            const cell = sleeping ? 'sleep' : walkCellOf(base, S);
            return [base, S.dir, cell, (S.dir === 'side' ? ((S.face || 1) > 0 ? 'f' : 'l') : ''), adult ? 'a' : 'k', sleeping ? 's' : '', p.faction || ''].join('#');
        }
        function ensurePerson(p) {
            let rec = V.people.get(p.id);
            if (rec) return rec;
            const cv = document.createElement('canvas'); cv.width = 160; cv.height = 160;
            const tex = new THREE.CanvasTexture(cv);
            tex.colorSpace = THREE.SRGBColorSpace; tex.generateMipmaps = false; tex.minFilter = THREE.LinearFilter;
            const mat = new THREE.SpriteMaterial({ map: tex, transparent: true, alphaTest: 0.25, depthWrite: true });
            const sp = new THREE.Sprite(mat);
            sp.center.set(0.5, 0.04);
            V.scene.add(sp);
            // тень-пятно
            const shGeo = new THREE.PlaneGeometry(1, 1);
            const sh = new THREE.Mesh(shGeo, V.shadowMatPerson = V.shadowMatPerson || new THREE.MeshBasicMaterial({ map: canvasTex(V.shadowCv || (V.shadowCv = shadowBlobTex()), false), transparent: true, depthWrite: false }));
            sh.rotation.x = -Math.PI / 2; sh.renderOrder = 1; V.scene.add(sh);
            rec = { cv, q: cv.getContext('2d'), tex, sp, sh, key: '', H: 34 };
            V.people.set(p.id, rec);
            return rec;
        }
        // рисованный пост-эффект запекания: тёплый свет сверху-слева, нижняя тень, микрофактура
        function paintBake(q, W, H) {
            q.save();
            q.globalCompositeOperation = 'saturation';
            q.fillStyle = 'rgb(150,150,150)';
            q.globalAlpha = 0.0; // оставляем насыщенность как есть — сначала свет/тень
            q.fillRect(0, 0, W, H);
            q.globalAlpha = 1;
            q.globalCompositeOperation = 'source-atop';
            const rim = q.createRadialGradient(W * 0.34, H * 0.16, 2, W * 0.40, H * 0.30, H * 0.78);
            rim.addColorStop(0, 'rgba(255,240,208,0.50)');
            rim.addColorStop(0.45, 'rgba(255,240,208,0.13)');
            rim.addColorStop(1, 'rgba(255,240,208,0)');
            q.fillStyle = rim; q.fillRect(0, 0, W, H);
            const ao = q.createLinearGradient(0, H * 0.55, 0, H);
            ao.addColorStop(0, 'rgba(26,18,12,0)');
            ao.addColorStop(1, 'rgba(26,18,12,0.40)');
            q.fillStyle = ao; q.fillRect(0, 0, W, H);
            for (let i = 0; i < 110; i++) {
                const x = hash2(i, 7) * W, y = hash2(i, 13) * H;
                q.fillStyle = i % 3 ? `rgba(255,255,255,${0.05 + hash2(i, 17) * 0.10})` : `rgba(24,16,10,${0.06 + hash2(i, 19) * 0.09})`;
                q.fillRect(x, y, 1.3, 1.3);
            }
            q.restore();
        }
        function bakePerson(p, rec, S, adult, warOn, tech) {
            const q = rec.q;
            q.setTransform(1, 0, 0, 1, 0, 0); q.clearRect(0, 0, 160, 160);
            const base = !adult ? 'child' : (p.sex === 'Ж' ? 'woman' : 'man');
            const cell = (p.life && p.life.act === 'sleep' && !p.life.walk) ? base + '_' + S.dir : walkCellOf(base, S);
            const flip = S && S.dir === 'side' && personCellFlip(cell, S.face || 1);
            if (flip) { q.save(); q.translate(160, 0); q.scale(-1, 1); }
            drawPaintedPerson(p, q, S, adult, warOn);
            if (flip) q.restore();
            paintBake(q, 160, 160);
            rec.tex.needsUpdate = true;
        }
        // ---------- значки состояния над жителями ----------
        // В 2D значки рисует drawStatusBadge(); в 3D их не было вовсе, и жителей
        // приходилось искать по всему острову. Здесь тот же personStatus(), но
        // вместо canvas-эмодзи — «лицо», нарисованное фигурами: эмодзи в WebGL-
        // текстуре выглядят по-разному на каждой платформе, а фигуры одинаковы.
        const BADGE_STYLE = {
            happy:   { face: 'smile',  c: '#e0a800', ring: '#ffd75e' },
            sad:     { face: 'frown',  c: '#5b7fa6', ring: '#8fb4d8' },
            angry:   { face: 'angry',  c: '#dc2626', ring: '#ff7b6b' },
            fear:    { face: 'fear',   c: '#7c3aed', ring: '#b28bff' },
            hurt:    { face: 'hurt',   c: '#e5484d', ring: '#ff8f93' },
            starve:  { face: 'hungry', c: '#e5484d', ring: '#ff8f93' },
            hungry:  { face: 'hungry', c: '#f59e0b', ring: '#ffc457' },
            tired:   { face: 'sleep',  c: '#7c5ce0', ring: '#a58cff' },
            sleep:   { face: 'sleep',  c: '#6366f1', ring: '#9aa2ff' },
            confused:{ face: 'quest',  c: '#f59e0b', ring: '#ffc457' },
            think:   { face: 'think',  c: '#5b8def', ring: '#9dc0ff' },
            cuddle:  { face: 'heart',  c: '#ec4899', ring: '#ff9ecb' },
            court:   { face: 'heart',  c: '#ec4899', ring: '#ff9ecb' },
            preg:    { face: 'heart',  c: '#ec5b9a', ring: '#ffa8cf' },
            social:  { face: 'talk',   c: '#38bdf8', ring: '#8fe3ff' },
            war:     { face: 'sword',  c: '#ea580c', ring: '#ffa07a' },
            lonely:  { face: 'frown',  c: '#5b7fa6', ring: '#8fb4d8' }
        };
        const BADGE_EMOJI = { eat: '🍽️', forage: '🧺', hunt: '🏹', farm: '🌾', chop: '🪓', craft: '🔨',
            tool: '🛠️', study: '💡', trade: '💰', heal: '💊', patrol: '🛡️', deliver: '📦', play: '🎈',
            home: '🏠', wander: '🚶', drink: '💧', fish: '🐟', swim: '🏊', share: '🤲', council: '🗣️',
            firefight: '🧯', rescue: '🚑', evacuate: '🏃', workday: '⛏️', festival: '🎉' };

        // Сценки действий: эмодзи в headless-рендере и в APK без системного
        // шрифта эмодзи не рисуются — вместо них фигуры. Ключ — код действия
        // из ST (k), цвет — цвет состояния.
        const BADGE_ACTION_SCENE = {
            eat: 'bowl', forage: 'basket', hunt: 'bow', farm: 'wheat', chop: 'axe',
            craft: 'hammer', tool: 'hammer', study: 'bulb', trade: 'coin', heal: 'cross',
            patrol: 'shield', deliver: 'crate', play: 'ball', home: 'house', wander: 'steps',
            drink: 'drop', fish: 'fish', swim: 'wave', share: 'hands', council: 'crowd',
            firefight: 'flame', rescue: 'stretch', workday: 'pick', festival: 'flag',
            crime: 'mask', pursue: 'chase', prison: 'bars', victim: 'bruise', wanted: 'alert'
        };

        function drawActionBadge(g, act, col) {
            const cx = 32, cy = 33, R = 21;
            // тот же белый кружок с цветным кольцом, что и у лиц
            g.fillStyle = 'rgba(6,12,24,0.32)';
            g.beginPath(); g.ellipse(cx + 1, cy + 2, R + 2, R + 2, 0, 0, 6.3); g.fill();
            const gr = g.createRadialGradient(cx - 7, cy - 8, 2, cx, cy, R + 2);
            gr.addColorStop(0, '#ffffff'); gr.addColorStop(0.72, '#eef2f8'); gr.addColorStop(1, '#c9d2e0');
            g.fillStyle = gr; g.beginPath(); g.arc(cx, cy, R, 0, 6.3); g.fill();
            g.lineWidth = 3.0; g.strokeStyle = col; g.beginPath(); g.arc(cx, cy, R - 1, 0, 6.3); g.stroke();
            const ink = '#243044';
            g.save();
            g.lineCap = 'round'; g.lineJoin = 'round';
            g.strokeStyle = ink; g.fillStyle = ink; g.lineWidth = 2.4;
            switch (BADGE_ACTION_SCENE[act]) {
                case 'bowl':
                    // миска: чаша с ободком + пар над ней (дуга читалась как улыбка)
                    g.beginPath(); g.moveTo(cx - 11, cy - 2); g.lineTo(cx + 11, cy - 2);
                    g.quadraticCurveTo(cx + 9, cy + 10, cx, cy + 10);
                    g.quadraticCurveTo(cx - 9, cy + 10, cx - 11, cy - 2); g.closePath(); g.stroke();
                    g.lineWidth = 1.6;
                    for (let i = -1; i <= 1; i++) {
                        g.beginPath(); g.moveTo(cx + i * 5, cy - 12);
                        g.quadraticCurveTo(cx + i * 5 + 3, cy - 9, cx + i * 5, cy - 6); g.stroke();
                    }
                    break;
                case 'basket':
                    g.beginPath(); g.moveTo(cx - 10, cy - 2); g.lineTo(cx + 10, cy - 2); g.lineTo(cx + 7, cy + 9); g.lineTo(cx - 7, cy + 9); g.closePath(); g.stroke();
                    g.lineWidth = 1.5;
                    for (let i = -6; i <= 6; i += 4) { g.beginPath(); g.moveTo(cx + i, cy - 1); g.lineTo(cx + i, cy + 8); g.stroke(); }
                    break;
                case 'bow':
                    g.beginPath(); g.arc(cx + 3, cy, 10, -0.62 * Math.PI, 0.62 * Math.PI); g.stroke();
                    g.beginPath(); g.moveTo(cx + 8, cy - 9); g.lineTo(cx + 8, cy + 9); g.stroke();
                    g.lineWidth = 2.0; g.beginPath(); g.moveTo(cx - 9, cy); g.lineTo(cx + 10, cy); g.stroke();
                    break;
                case 'wheat':
                    g.beginPath(); g.moveTo(cx, cy + 10); g.lineTo(cx, cy - 9); g.stroke();
                    for (let i = 0; i < 3; i++) {
                        const yy = cy - 8 + i * 5;
                        g.beginPath(); g.moveTo(cx, yy); g.lineTo(cx - 7, yy + 4); g.stroke();
                        g.beginPath(); g.moveTo(cx, yy); g.lineTo(cx + 7, yy + 4); g.stroke();
                    }
                    break;
                case 'axe':
                    // топор: рукоять вниз-вправо и широкое лезвие-трапеция
                    g.lineWidth = 3.0; g.beginPath(); g.moveTo(cx - 4, cy + 11); g.lineTo(cx + 6, cy - 10); g.stroke();
                    g.beginPath(); g.moveTo(cx + 2, cy - 10); g.lineTo(cx + 12, cy - 6);
                    g.quadraticCurveTo(cx + 6, cy + 2, cx + 1, cy - 2); g.closePath(); g.fill();
                    break;
                case 'hammer':
                    g.beginPath(); g.moveTo(cx - 5, cy + 10); g.lineTo(cx + 4, cy - 5); g.stroke();
                    g.fillRect(cx + 0, cy - 12, 12, 7);
                    break;
                case 'bulb':
                    g.beginPath(); g.arc(cx, cy - 2, 8, Math.PI, 0); g.stroke();
                    g.beginPath(); g.moveTo(cx - 8, cy - 2); g.lineTo(cx - 6, cy + 5); g.lineTo(cx + 6, cy + 5); g.lineTo(cx + 8, cy - 2); g.stroke();
                    g.fillRect(cx - 4, cy + 7, 8, 3);
                    break;
                case 'coin':
                    g.beginPath(); g.arc(cx, cy, 9, 0, 6.3); g.stroke();
                    g.lineWidth = 2.0; g.beginPath(); g.arc(cx, cy, 4, 0, 6.3); g.stroke();
                    break;
                case 'cross':
                    g.fillRect(cx - 3.2, cy - 10, 6.4, 20); g.fillRect(cx - 10, cy - 3.2, 20, 6.4);
                    break;
                case 'shield':
                    g.beginPath(); g.moveTo(cx, cy - 10); g.lineTo(cx + 9, cy - 6); g.lineTo(cx + 7, cy + 4); g.lineTo(cx, cy + 10); g.lineTo(cx - 7, cy + 4); g.lineTo(cx - 9, cy - 6); g.closePath(); g.stroke();
                    break;
                case 'crate':
                    g.strokeRect(cx - 9, cy - 8, 18, 16);
                    g.beginPath(); g.moveTo(cx - 9, cy - 8); g.lineTo(cx + 9, cy + 8); g.moveTo(cx + 9, cy - 8); g.lineTo(cx - 9, cy + 8); g.stroke();
                    break;
                case 'ball':
                    g.beginPath(); g.arc(cx, cy, 9, 0, 6.3); g.stroke();
                    g.beginPath(); g.arc(cx, cy, 9, -0.5, 0.5); g.stroke();
                    g.beginPath(); g.moveTo(cx - 9, cy + 1); g.quadraticCurveTo(cx, cy - 3, cx + 9, cy + 1); g.stroke();
                    break;
                case 'house':
                    g.beginPath(); g.moveTo(cx - 10, cy - 1); g.lineTo(cx, cy - 10); g.lineTo(cx + 10, cy - 1); g.stroke();
                    g.strokeRect(cx - 7, cy - 1, 14, 10);
                    break;
                case 'steps':
                    // шагающий человечек: голова, туловище, две ноги в шаге
                    // (две стрелки вверх читались как «11»)
                    g.beginPath(); g.arc(cx, cy - 7, 3.6, 0, 6.3); g.fill();
                    g.lineWidth = 2.6;
                    g.beginPath(); g.moveTo(cx, cy - 3); g.lineTo(cx, cy + 4); g.stroke();
                    g.beginPath(); g.moveTo(cx, cy + 4); g.lineTo(cx - 6, cy + 11); g.moveTo(cx, cy + 4); g.lineTo(cx + 6, cy + 10); g.stroke();
                    g.beginPath(); g.moveTo(cx, cy - 1); g.lineTo(cx - 7, cy + 3); g.moveTo(cx, cy - 1); g.lineTo(cx + 7, cy - 4); g.stroke();
                    break;
                case 'drop':
                    g.beginPath(); g.moveTo(cx, cy - 10); g.quadraticCurveTo(cx + 9, cy + 1, cx, cy + 9); g.quadraticCurveTo(cx - 9, cy + 1, cx, cy - 10); g.fill();
                    break;
                case 'fish':
                    g.beginPath(); g.ellipse(cx - 1, cy, 9, 6, 0, 0, 6.3); g.stroke();
                    g.beginPath(); g.moveTo(cx + 7, cy); g.lineTo(cx + 12, cy - 5); g.lineTo(cx + 12, cy + 5); g.closePath(); g.fill();
                    break;
                case 'wave':
                    g.lineWidth = 2.6;
                    for (let i = -1; i <= 1; i++) {
                        g.beginPath(); g.moveTo(cx - 10, cy + i * 7);
                        g.quadraticCurveTo(cx - 5, cy + i * 7 - 5, cx, cy + i * 7);
                        g.quadraticCurveTo(cx + 5, cy + i * 7 + 5, cx + 10, cy + i * 7); g.stroke();
                    }
                    break;
                case 'hands':
                    g.beginPath(); g.arc(cx - 6, cy - 4, 4, 0, 6.3); g.stroke();
                    g.beginPath(); g.arc(cx + 6, cy - 4, 4, 0, 6.3); g.stroke();
                    g.lineWidth = 2.0; g.beginPath(); g.moveTo(cx - 6, cy); g.lineTo(cx - 6, cy + 8); g.moveTo(cx + 6, cy); g.lineTo(cx + 6, cy + 8); g.stroke();
                    break;
                case 'crowd':
                    for (const [dx, dy, r] of [[-7, -3, 4], [7, -3, 4], [0, 6, 4.5]]) { g.beginPath(); g.arc(cx + dx, cy + dy, r, 0, 6.3); g.stroke(); }
                    break;
                case 'flame':
                    g.fillStyle = '#e5484d';
                    g.beginPath(); g.moveTo(cx, cy - 11);
                    g.quadraticCurveTo(cx + 10, cy, cx + 3, cy + 9);
                    g.quadraticCurveTo(cx - 4, cy + 12, cx - 5, cy + 3);
                    g.quadraticCurveTo(cx - 5, cy - 2, cx, cy - 11); g.fill();
                    break;
                case 'stretch':
                    g.strokeRect(cx - 10, cy - 3, 20, 8);
                    g.beginPath(); g.moveTo(cx - 13, cy + 1); g.lineTo(cx - 10, cy + 1); g.moveTo(cx + 10, cy + 1); g.lineTo(cx + 13, cy + 1); g.stroke();
                    break;
                case 'pick':
                    g.beginPath(); g.moveTo(cx - 6, cy + 10); g.quadraticCurveTo(cx + 2, cy - 4, cx + 9, cy - 9); g.stroke();
                    g.lineWidth = 2.0; g.beginPath(); g.moveTo(cx + 3, cy - 9); g.lineTo(cx + 12, cy - 4); g.stroke();
                    break;
                case 'flag':
                    // флаг: древко и полотнище с волной (треугольник читался как «11»)
                    g.lineWidth = 3.0; g.beginPath(); g.moveTo(cx - 9, cy + 12); g.lineTo(cx - 9, cy - 11); g.stroke();
                    g.beginPath(); g.moveTo(cx - 9, cy - 10);
                    g.quadraticCurveTo(cx, cy - 14, cx + 10, cy - 8);
                    g.lineTo(cx + 10, cy + 1);
                    g.quadraticCurveTo(cx, cy - 2, cx - 9, cy + 2); g.closePath(); g.fill();
                    break;
                case 'mask':
                    // идёт на преступление: полумаска с прорезями и завязками
                    g.beginPath();
                    g.moveTo(cx - 11, cy - 4);
                    g.quadraticCurveTo(cx, cy + 2, cx + 11, cy - 4);
                    g.quadraticCurveTo(cx + 9, cy + 10, cx, cy + 11);
                    g.quadraticCurveTo(cx - 9, cy + 10, cx - 11, cy - 4);
                    g.closePath(); g.stroke();
                    g.lineWidth = 1.6;
                    g.beginPath(); g.moveTo(cx - 11, cy - 4); g.lineTo(cx - 15, cy - 8); g.stroke();
                    g.beginPath(); g.moveTo(cx + 11, cy - 4); g.lineTo(cx + 15, cy - 8); g.stroke();
                    g.fillStyle = ink;
                    g.beginPath(); g.ellipse(cx - 4.4, cy + 1, 2.2, 1.5, -0.22, 0, 6.3); g.fill();
                    g.beginPath(); g.ellipse(cx + 4.4, cy + 1, 2.2, 1.5, 0.22, 0, 6.3); g.fill();
                    break;
                case 'chase':
                    // погоня: две бегущие фигурки, у передней — тревожный штрих
                    g.lineWidth = 2.2;
                    g.beginPath(); g.arc(cx - 7, cy - 8, 3.0, 0, 6.3); g.fill();
                    g.beginPath(); g.moveTo(cx - 7, cy - 5); g.lineTo(cx - 3, cy + 3); g.stroke();
                    g.beginPath(); g.moveTo(cx - 3, cy + 3); g.lineTo(cx - 9, cy + 11); g.stroke();
                    g.beginPath(); g.moveTo(cx - 3, cy + 3); g.lineTo(cx + 2, cy + 10); g.stroke();
                    g.beginPath(); g.arc(cx + 6, cy - 9, 2.6, 0, 6.3); g.fill();
                    g.beginPath(); g.moveTo(cx + 6, cy - 6); g.lineTo(cx + 10, cy + 1); g.stroke();
                    g.beginPath(); g.moveTo(cx + 10, cy + 1); g.lineTo(cx + 15, cy + 8); g.stroke();
                    g.beginPath(); g.moveTo(cx + 10, cy + 1); g.lineTo(cx + 5, cy + 9); g.stroke();
                    break;
                case 'bars':
                    // тюрьма: четыре прута за перекладинами
                    g.lineWidth = 2.6;
                    g.beginPath(); g.moveTo(cx - 12, cy - 10); g.lineTo(cx + 12, cy - 10); g.stroke();
                    g.beginPath(); g.moveTo(cx - 12, cy + 11); g.lineTo(cx + 12, cy + 11); g.stroke();
                    g.lineWidth = 2.2;
                    for (let i = -1; i <= 1; i++) {
                        g.beginPath(); g.moveTo(cx + i * 7.5, cy - 10); g.lineTo(cx + i * 7.5, cy + 11); g.stroke();
                    }
                    break;
                case 'bruise':
                    // пострадавший: повязка крест-накрест на щеке и капля
                    g.lineWidth = 2.4;
                    g.beginPath(); g.moveTo(cx - 9, cy - 8); g.lineTo(cx + 9, cy + 6); g.stroke();
                    g.beginPath(); g.moveTo(cx + 9, cy - 8); g.lineTo(cx - 9, cy + 6); g.stroke();
                    g.beginPath(); g.moveTo(cx, cy + 11); g.quadraticCurveTo(cx + 3, cy + 15, cx, cy + 17); g.quadraticCurveTo(cx - 3, cy + 15, cx, cy + 11); g.fill();
                    break;
                case 'alert':
                    // в розыске: восклицательный знак в рамке-мишени
                    g.lineWidth = 2.8;
                    g.beginPath(); g.moveTo(cx, cy - 10); g.lineTo(cx, cy + 3); g.stroke();
                    g.beginPath(); g.arc(cx, cy + 9, 2.0, 0, 6.3); g.fill();
                    g.lineWidth = 1.8;
                    g.beginPath(); g.arc(cx, cy, 15, -2.60, -0.55); g.stroke();
                    g.beginPath(); g.arc(cx, cy, 15, 0.55, 2.60); g.stroke();
                    break;
                default:
                    g.beginPath(); g.arc(cx, cy, 7, 0, 6.3); g.stroke();
            }
            g.restore();
        }

        function drawBadgeFace(g, kind, col) {
            const cx = 32, cy = 33, R = 22;
            // тень и полусфера
            g.fillStyle = 'rgba(6,12,24,0.35)';
            g.beginPath(); g.ellipse(cx + 2, cy + 3, R + 1, R + 1, 0, 0, 6.3); g.fill();
            const gr = g.createRadialGradient(cx - 7, cy - 9, 2, cx, cy, R + 3);
            gr.addColorStop(0, '#ffffff'); gr.addColorStop(0.72, '#eef2f8'); gr.addColorStop(1, '#c9d2e0');
            g.fillStyle = gr; g.beginPath(); g.arc(cx, cy, R, 0, 6.3); g.fill();
            g.lineWidth = 3.2; g.strokeStyle = col; g.beginPath(); g.arc(cx, cy, R - 1, 0, 6.3); g.stroke();
            g.lineCap = 'round';
            const ink = '#25303f';
            if (kind === 'smile' || kind === 'talk') {
                g.fillStyle = ink;
                g.beginPath(); g.arc(cx - 8, cy - 6, 2.7, 0, 6.3); g.fill();
                g.beginPath(); g.arc(cx + 8, cy - 6, 2.7, 0, 6.3); g.fill();
                g.strokeStyle = ink; g.lineWidth = 2.6;
                g.beginPath(); g.arc(cx, cy + 2, 9, 0.25 * Math.PI, 0.75 * Math.PI); g.stroke();
            } else if (kind === 'frown') {
                g.fillStyle = ink;
                g.beginPath(); g.arc(cx - 8, cy - 5, 2.7, 0, 6.3); g.fill();
                g.beginPath(); g.arc(cx + 8, cy - 5, 2.7, 0, 6.3); g.fill();
                g.strokeStyle = ink; g.lineWidth = 2.6;
                g.beginPath(); g.arc(cx, cy + 16, 9, 1.22 * Math.PI, 1.78 * Math.PI); g.stroke();
            } else if (kind === 'angry') {
                g.strokeStyle = ink; g.lineWidth = 3;
                g.beginPath(); g.moveTo(cx - 14, cy - 12); g.lineTo(cx - 4, cy - 7); g.stroke();
                g.beginPath(); g.moveTo(cx + 14, cy - 12); g.lineTo(cx + 4, cy - 7); g.stroke();
                g.fillStyle = ink;
                g.beginPath(); g.arc(cx - 7, cy - 2, 2.6, 0, 6.3); g.fill();
                g.beginPath(); g.arc(cx + 7, cy - 2, 2.6, 0, 6.3); g.fill();
                g.strokeStyle = ink; g.lineWidth = 2.6;
                g.beginPath(); g.moveTo(cx - 8, cy + 12); g.lineTo(cx + 8, cy + 12); g.stroke();
            } else if (kind === 'fear') {
                g.fillStyle = ink;
                g.beginPath(); g.arc(cx - 8, cy - 5, 3.4, 0, 6.3); g.fill();
                g.beginPath(); g.arc(cx + 8, cy - 5, 3.4, 0, 6.3); g.fill();
                g.strokeStyle = ink; g.lineWidth = 2.4;
                g.beginPath(); g.ellipse(cx, cy + 10, 5, 6.5, 0, 0, 6.3); g.stroke();
                // капли пота
                g.fillStyle = '#5b8def';
                g.beginPath(); g.ellipse(cx + 16, cy - 13, 3, 4.6, 0.3, 0, 6.3); g.fill();
            } else if (kind === 'hurt') {
                g.strokeStyle = ink; g.lineWidth = 3;
                g.beginPath(); g.moveTo(cx - 12, cy - 9); g.lineTo(cx - 4, cy - 1); g.moveTo(cx - 4, cy - 9); g.lineTo(cx - 12, cy - 1); g.stroke();
                g.beginPath(); g.moveTo(cx + 4, cy - 9); g.lineTo(cx + 12, cy - 1); g.moveTo(cx + 12, cy - 9); g.lineTo(cx + 4, cy - 1); g.stroke();
                g.beginPath(); g.moveTo(cx - 7, cy + 12); g.lineTo(cx + 7, cy + 12); g.stroke();
                g.fillStyle = col; g.beginPath(); g.arc(cx + 17, cy + 6, 3.4, 0, 6.3); g.fill();
            } else if (kind === 'hungry') {
                g.fillStyle = ink;
                g.beginPath(); g.arc(cx - 8, cy - 5, 2.7, 0, 6.3); g.fill();
                g.beginPath(); g.arc(cx + 8, cy - 5, 2.7, 0, 6.3); g.fill();
                g.strokeStyle = ink; g.lineWidth = 2.6;
                g.beginPath(); g.ellipse(cx, cy + 11, 6, 4.4, 0, 0, 2 * Math.PI); g.stroke();
            } else if (kind === 'sleep') {
                g.strokeStyle = ink; g.lineWidth = 2.6;
                g.beginPath(); g.arc(cx - 8, cy - 3, 5, 0.15 * Math.PI, 0.85 * Math.PI); g.stroke();
                g.beginPath(); g.arc(cx + 8, cy - 3, 5, 0.15 * Math.PI, 0.85 * Math.PI); g.stroke();
                g.beginPath(); g.ellipse(cx, cy + 11, 3.6, 4.4, 0, 0, 6.3); g.stroke();
                // «Z»
                g.strokeStyle = col; g.lineWidth = 2.6;
                g.beginPath(); g.moveTo(cx + 13, cy - 20); g.lineTo(cx + 21, cy - 20); g.lineTo(cx + 13, cy - 12); g.lineTo(cx + 21, cy - 12); g.stroke();
            } else if (kind === 'quest') {
                g.fillStyle = col;
                g.font = 'bold 30px Inter, Arial, sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle';
                g.fillText('?', cx, cy + 1);
            } else if (kind === 'think') {
                g.fillStyle = ink;
                g.beginPath(); g.arc(cx - 8, cy - 5, 2.7, 0, 6.3); g.fill();
                g.beginPath(); g.arc(cx + 8, cy - 5, 2.7, 0, 6.3); g.fill();
                g.strokeStyle = ink; g.lineWidth = 2.6; g.beginPath(); g.moveTo(cx - 6, cy + 11); g.lineTo(cx + 6, cy + 11); g.stroke();
                g.fillStyle = col;
                g.beginPath(); g.arc(cx + 20, cy - 18, 3.4, 0, 6.3); g.fill();
                g.beginPath(); g.arc(cx + 26, cy - 24, 2.4, 0, 6.3); g.fill();
            } else if (kind === 'heart') {
                g.fillStyle = '#ec4899';
                const hx = cx, hy = cy + 1, s0 = 13;
                g.beginPath();
                g.moveTo(hx, hy + s0 * 0.75);
                g.bezierCurveTo(hx - s0 * 1.5, hy - s0 * 0.35, hx - s0 * 0.55, hy - s0 * 1.15, hx, hy - s0 * 0.35);
                g.bezierCurveTo(hx + s0 * 0.55, hy - s0 * 1.15, hx + s0 * 1.5, hy - s0 * 0.35, hx, hy + s0 * 0.75);
                g.fill();
            } else if (kind === 'sword') {
                g.strokeStyle = '#c2410c'; g.lineWidth = 4; g.lineCap = 'round';
                g.beginPath(); g.moveTo(cx - 10, cy + 10); g.lineTo(cx + 10, cy - 10); g.stroke();
                g.strokeStyle = ink; g.lineWidth = 3;
                g.beginPath(); g.moveTo(cx - 12, cy + 2); g.lineTo(cx - 2, cy + 12); g.stroke();
            }
        }
        // Текстура одного значка: состояние → canvas. Кэш, чтобы не перерисовывать.
        // Раньше здесь был атлас 4×4 на Mesh-плоскости, и значки были видны «с ребра»
        // (камера смотрит сверху под углом) — в кадре они превращались в полоски.
        // Теперь каждый значок — THREE.Sprite, он всегда развёрнут к камере.
        const BADGE_TEX = new Map();
        function badgeTexture(k) {
            if (BADGE_TEX.has(k)) return BADGE_TEX.get(k);
            const CELL = 96;
            const cv = document.createElement('canvas');
            cv.width = cv.height = CELL;
            const g = cv.getContext('2d');
            g.save();
            g.scale(CELL / 64, CELL / 64);            // рисуем в системе 64×64
            const style = BADGE_STYLE[k];
            const st = (typeof ST !== 'undefined' && ST[k]) || null;
            const col = (style && style.c) || (st && st.c) || '#64748b';
            // Эмодзи в этом рендере не грузятся (нет шрифта эмодзи), и все
            // действия получали одинаковую «пустую» рожицу. Теперь для каждого
            // действия рисуем фигурами своё: глиф-сценка + цвет кольца.
            const act = (st && st.k) || k;
            if (BADGE_ACTION_SCENE[act]) {
                drawActionBadge(g, act, col);
            } else if (style && style.face && style.face !== 'emoji') {
                drawBadgeFace(g, style.face, col);
            } else {
                // «что делает» — эмодзи в белом кружке с цветным кольцом
                g.fillStyle = 'rgba(6,12,24,0.32)';
                g.beginPath(); g.ellipse(34, 36, 23, 23, 0, 0, 6.3); g.fill();
                const gr = g.createRadialGradient(25, 24, 2, 32, 33, 25);
                gr.addColorStop(0, '#ffffff'); gr.addColorStop(0.72, '#eef2f8'); gr.addColorStop(1, '#c9d2e0');
                g.fillStyle = gr; g.beginPath(); g.arc(32, 33, 22, 0, 6.3); g.fill();
                g.lineWidth = 3.2; g.strokeStyle = col; g.beginPath(); g.arc(32, 33, 21, 0, 6.3); g.stroke();
                g.font = '26px "Apple Color Emoji","Segoe UI Emoji","Noto Color Emoji",sans-serif';
                g.textAlign = 'center'; g.textBaseline = 'middle';
                g.fillText((st && st.g) || '•', 32, 34);
            }
            g.restore();
            const tex = new THREE.CanvasTexture(cv);
            tex.colorSpace = THREE.SRGBColorSpace;
            tex.generateMipmaps = false; tex.minFilter = THREE.LinearFilter;
            BADGE_TEX.set(k, tex);
            return tex;
        }
        function badgeStateOf(p) {
            try { return personStatus(p).k; } catch (_) { return 'think'; }
        }
        function ensureBadge(p) {
            let rec = V.badges.get(p.id);
            if (rec) return rec;
            const mat = new THREE.SpriteMaterial({
                transparent: true, depthWrite: false, depthTest: false,
                toneMapped: false, sizeAttenuation: true
            });
            const sp = new THREE.Sprite(mat);
            sp.renderOrder = 30;              // после людей и домов: значок не прячется
            V.scene.add(sp);
            rec = { sp, mat };
            V.badges.set(p.id, rec);
            return rec;
        }
        function syncBadges() {
            const seen = new Set();
            for (const p of sim.people) {
                const k = badgeStateOf(p);
                const rec = ensureBadge(p);
                const tex = badgeTexture(k);
                if (rec.mat.map !== tex) { rec.mat.map = tex; rec.mat.needsUpdate = true; }
                const S = personGfx(p);
                const sleeping = p.life && p.life.act === 'sleep' && !p.life.walk;
                const adult = isAdult(p);
                const ex = p.x, ez = p.y, ey = elevAt(ex, ez);
                const mv = Math.max(0, Math.min(1, S.mv || 0));
                const lift = sleeping ? 0 : Math.abs(Math.sin(S.phase || 0)) * mv;
                const H = adult ? 34 : 24;
                const bob = Math.sin(sim.tickCount * 0.07 + (p.id.charCodeAt(2) || 7)) * 2.4;
                // Угловой размер постоянный: на общем плане значок не превращается в точку
                const camDist = 760 / Math.pow(clamp(sim.camera.zoom, 0.22, 5), 0.9);
                // Размер значка в МИРОВЫХ единицах. Считаем экранный размер:
                // проекция даёт px = sc * viewportH / (2 * dist * tan(fov/2)).
                // Раньше было 0.042*camDist: на общем плане (zoom 0.42, dist 1700)
                // значок получался 44 px при доме 30 px — лица залепляли посёлок.
                // Теперь цель — ~13 px, но не крупнее дома.
                const viewH = V.renderer ? V.renderer.domElement.clientHeight || 900 : 900;
                const zoomNow = clamp(sim.camera.zoom, 0.22, 5);
                // вблизи лица должны читаться, на общем плане — не залеплять посёлок;
                // в большой толпе чуть мельче, иначе значки сливаются
                const pxBase = zoomNow > 1.15 ? 18 : 13;
                const pxTarget = pxBase * (1 + Math.min(1, Math.max(0, (sim.people.length - 30) / 60)) * 0.25);
                const worldPerPx = (2 * camDist * Math.tan(23 * Math.PI / 180)) / viewH;
                let sc = Math.min(pxTarget * worldPerPx, H * 1.25);
                // На общем плане при 50+ жителях значки всё равно залепляли
                // весь посёлок (сплошные белые кружки). Даём им разъехаться в
                // стороны: у каждого жителя своё направление, величина — от id.
                // Смещение экранное, поэтому не ломает привязку к голове.
                const spread = Math.min(1, Math.max(0, (sim.people.length - 24) / 60)) * 0.55;
                let offX = 0, offZ = 0;
                if (spread > 0.01) {
                    const h = hash2(p.id.charCodeAt(1) || 1, p.id.charCodeAt(2) || 2);
                    const ang = h * Math.PI * 2;
                    offX = Math.cos(ang) * sc * spread;
                    offZ = Math.sin(ang) * sc * spread;
                }
                rec.sp.position.set(ex + offX, ey + 1.5 + lift * 1.5 + H + sc * 0.62 + bob, ez + offZ);
                const st = (typeof ST !== 'undefined' && ST[k]) || null;
                const pulse = (st && st.pulse && !V6_REDUCED) ? 1 + 0.08 * Math.sin(sim.tickCount * 0.22) : 1;
                if (st && st.pulse) V._lastPulse = pulse;   // для автотеста «без движения»
                // вблизи значок крупнее, но при большой толпе мельче — чтобы не слипались
                const crowd = 1 / (1 + Math.max(0, sim.people.length - 30) * 0.006);
                rec.sp.scale.set(sc * pulse * crowd, sc * pulse * crowd, 1);
                rec.sp.visible = true;
                // альфа: у края кадра и в глубине значки тише, чтобы не рябило
                rec.sp.material.opacity = 1;
                seen.add(p.id);
            }
            for (const [id, rec] of V.badges) {
                if (seen.has(id)) continue;
                V.scene.remove(rec.sp); rec.mat.dispose();
                V.badges.delete(id);
            }
        }

        // Повторные клетки берём из ограниченного кэша; каждому объекту
        // остаётся собственная текстура, поэтому удаление соседа её не портит.
        const personCellCache = new Map(), animalCellCache = new Map();
        function cachedBake(cache, key, rec, bake, cacheable) {
            let cv = cacheable && cache.get(key);
            if (cv) {
                rec.q.setTransform(1, 0, 0, 1, 0, 0);
                rec.q.clearRect(0, 0, rec.cv.width, rec.cv.height);
                rec.q.drawImage(cv, 0, 0);
                rec.tex.needsUpdate = true;
                return;
            }
            bake();
            if (!cacheable) return;
            cv = document.createElement('canvas'); cv.width = rec.cv.width; cv.height = rec.cv.height;
            cv.getContext('2d').drawImage(rec.cv, 0, 0);
            if (cache.size >= 256) cache.delete(cache.keys().next().value);
            cache.set(key, cv);
        }
        function syncPeople(now) {
            const warOn = !!sim.war?.active, tech = sim.weaponTech?.level || 1;
            const seen = new Set();
            for (const p of sim.people) {
                const S = personGfx(p);
                const adult = isAdult(p);
                const rec = ensurePerson(p);
                rec.H = adult ? 34 : 24;
                const key = personAppearanceKey(p, S, adult, warOn, tech);
                if (key !== rec.key) {
                    const base = !adult ? 'child' : (p.sex === 'Ж' ? 'woman' : 'man');
                    const cell = sleepingCell(p, S, base);
                    cachedBake(personCellCache, key, rec, () => bakePerson(p, rec, S, adult, warOn, tech),
                        !V.paintedPeopleLoading && !!(V.paintedPeople && V.paintedPeople[cell]));
                    rec.key = key;
                }
                const sleeping = p.life && p.life.act === 'sleep' && !p.life.walk;
                const ex = p.x, ez = p.y, ey = elevAt(ex, ez);
                const mv = Math.max(0, Math.min(1, S.mv || 0));
                const lift = sleeping ? 0 : Math.abs(Math.sin(S.phase || 0)) * mv;       // подъём корпуса
                const sway = Math.sin(now * 0.0016 + (S.seed || 1));                      // дыхание
                rec.sp.position.set(ex, ey + 1.5 + lift * 1.5 + Math.abs(sway) * 0.3 * (1 - mv), ez);
                const sc = rec.H * 0.72;
                const squash = turnSquash(S), lean = turnLean(S);
                rec.sp.scale.set(sc * squash, rec.H, 1);   // зеркало — в канвасе (bakePerson)
                rec.sp.material.rotation = sleeping ? 0 : (lean + Math.sin(S.phase || 0) * 0.075 * mv + sway * 0.022 * (1 - mv * 0.6));
                rec.sp.visible = true;
                rec.sh.position.set(ex + 2.4, ey + 1.2, ez + 1.7);
                const shScale = 1 - 0.17 * lift;
                rec.sh.scale.set(17 * shScale, 9 * shScale, 1);
                rec.sh.visible = true;
                seen.add(p.id);
            }
            for (const [id, rec] of V.people) {
                if (seen.has(id)) continue;
                V.scene.remove(rec.sp); V.scene.remove(rec.sh);
                rec.tex.dispose(); rec.sp.material.dispose();
                V.people.delete(id);
            }
        }

        const ANIMAL_PAINTED = { deer: 1, boar: 1, rabbit: 1, wolf: 1, fox: 1 };
        const ANIMAL_W = { deer: 30, boar: 29, rabbit: 16, wolf: 27, fox: 22, bird: 18, crow: 12 };
        function animalCellOf(w, S) {
            if (!ANIMAL_PAINTED[w.kind]) return null;  // bird/crow — пока процедурный фолбэк
            if (S.dispDir !== 'side') {
                const step = S.mv > 0.15 ? Math.floor(((S.phase || 0) % (2 * Math.PI) + 2 * Math.PI) % (2 * Math.PI) * 4 / Math.PI) : 0;
                return w.kind + '_' + S.dispDir + '_' + step;
            }
            return Math.floor((S.phase || 0) / Math.PI) & 1 ? w.kind + '_b' : w.kind + '_a';
        }
        function animalKey(w) {
            const S = w._g;
            const cell = S ? (animalCellOf(w, S) || (Math.floor((w.ph || 0) * 1.4) % 9)) : '';
            return [w.kind, S ? S.dispDir : 'side', S && S.dispFace > 0 ? 'f' : 'l', cell, S && S.mv > 0.15 ? 'mv' : 'st'].join('#');
        }
        function ensureAnimal(w) {
            let rec = V.animals.get(w.id);
            if (rec) return rec;
            const cv = document.createElement('canvas'); cv.width = 128; cv.height = 80;
            const tex = new THREE.CanvasTexture(cv);
            tex.colorSpace = THREE.SRGBColorSpace; tex.generateMipmaps = false; tex.minFilter = THREE.LinearFilter;
            const mat = new THREE.SpriteMaterial({ map: tex, transparent: true, alphaTest: 0.22, depthWrite: true });
            const sp = new THREE.Sprite(mat);
            sp.center.set(0.5, 0.06);
            V.scene.add(sp);
            rec = { cv, q: cv.getContext('2d'), tex, sp, key: '' };
            V.animals.set(w.id, rec);
            return rec;
        }
        function bakeAnimal(w, rec) {
            const q = rec.q;
            q.setTransform(1, 0, 0, 1, 0, 0); q.clearRect(0, 0, 128, 80);
            const S = w._g;
            const depthView = S && ANIMAL_PAINTED[w.kind] && S.dispDir !== 'side';
            const flip = S && !depthView && S.dispDir === 'side' && (S.dispFace || 1) > 0;
            if (flip) { q.save(); q.translate(128, 0); q.scale(-1, 1); }
            const cell = S ? animalCellOf(w, S) : null;
            const img = cell && V.paintedAnimals && V.paintedAnimals[cell];
            if (depthView) {
                // Для анфаса/спины рисованных клеток нет. Используем направленный
                // процедурный рисунок v5 с восемью фазами шага вместо ложного профиля.
                const step = Number(cell.split('_').pop());
                const view = { ...w, dir: S.dispDir, ph: step * Math.PI / 4, mv: S.mv > 0.15 ? 1 : 0 };
                q.save(); q.scale(128 / 96, 80 / 64); drawAnimalFB(view, 44, 57, 13, q); q.restore();
            } else if (img) {
                q.drawImage(img, 0, 0, 128, 80);
            } else {
                q.save(); q.scale(128 / 96, 80 / 64); drawAnimal(w, 44, 57, 13, q); q.restore();
            }
            if (flip) q.restore();
            paintBake(q, 128, 80);
            rec.tex.needsUpdate = true;
        }
        function syncAnimals(now) {
            const seen = new Set();
            for (const w of (gfx.wild || [])) {
                if (w.gone) continue;
                const S = w._g || animalGaitInit(w);
                const rec = ensureAnimal(w);
                const key = animalKey(w);
                if (key !== rec.key) {
                    const cell = animalCellOf(w, S);
                    cachedBake(animalCellCache, key, rec, () => bakeAnimal(w, rec),
                        !V.paintedAnimalsLoading && !!(cell && ANIMAL_PAINTED[w.kind] && (S.dispDir !== 'side' || (V.paintedAnimals && V.paintedAnimals[cell]))));
                    rec.key = key;
                }
                const baseW = ANIMAL_W[w.kind] || 22;
                const baseH = baseW * 0.625;
                const ey = elevAt(w.x, w.y);
                const mv = Math.max(0, Math.min(1.4, S.mv || 0));
                const squash = turnSquash(S), lean = turnLean(S);
                const breathe = (1 - Math.min(1, mv)) * Math.sin((now || 0) * 0.0016 + (S.seed || 1)) * 0.035;
                const bob = Math.abs(Math.sin(S.phase || 0)) * Math.min(1, mv) * baseW * 0.05;
                rec.sp.position.set(w.x, ey + 0.8 + bob, w.y);
                rec.sp.scale.set(baseW * squash, baseH * (1 + breathe), 1);   // зеркало — в канвасе (bakeAnimal)
                rec.sp.material.rotation = lean + Math.sin(S.phase || 0) * 0.05 * Math.min(1, mv);
                rec.sp.visible = true;
                seen.add(w.id);
            }
            for (const [id, rec] of V.animals) {
                if (seen.has(id)) continue;
                V.scene.remove(rec.sp); rec.tex.dispose(); rec.sp.material.dispose();
                V.animals.delete(id);
            }
        }

        // ---------- огонь на горящих домах ----------
        function syncFires() {
            const want = (gfx.houses || []).filter((h) => h.burning && h.minLevel <= (sim.settlement?.stageLevel || 1));
            while (V.fires.length < want.length) {
                const mat = new THREE.SpriteMaterial({ map: canvasTex(flameTex()), transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, depthTest: false });
                const sp = new THREE.Sprite(mat); sp.renderOrder = 6; V.scene.add(sp); V.fires.push(sp);
            }
            for (let i = 0; i < V.fires.length; i++) {
                const sp = V.fires[i];
                if (i < want.length) {
                    const h = want[i];
                    const s = 34 + Math.sin(gfx.time * 9 + i * 2.1) * 7;
                    sp.position.set(h.x, elevAt(h.x, h.y) + 46, h.y);
                    sp.scale.set(s, s * 1.35, 1);
                    sp.material.opacity = 0.85 + 0.15 * Math.sin(gfx.time * 13 + i);
                    sp.visible = true;
                } else sp.visible = false;
            }
        }

        // ---------- выделение ----------
        function buildSelection() {
            const ring = new THREE.Mesh(
                new THREE.RingGeometry(9.5, 12.2, 28),
                new THREE.MeshBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.9, side: THREE.DoubleSide, depthWrite: false })
            );
            ring.rotation.x = -Math.PI / 2; ring.renderOrder = 4; ring.visible = false;
            V.ring = ring;
            const lineGeo = new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(), new THREE.Vector3()]);
            const line = new THREE.Line(lineGeo, new THREE.LineDashedMaterial({ color: 0x38bdf8, dashSize: 14, gapSize: 9, transparent: true, opacity: 0.75, depthWrite: false }));
            line.renderOrder = 4; line.visible = false;
            V.line = line;
            return [ring, line];
        }
        function updateSelection() {
            const sp = sim.people.find((p) => p.id === sim.selectedPersonId);
            const sa = (gfx.wild || []).find((w) => w.id === sim.selectedAnimalId);
            const sel = sp || sa;
            if (!sel) { V.ring.visible = false; V.line.visible = false; return; }
            const ex = sel.x, ez = sel.y, ey = elevAt(ex, ez);
            V.ring.position.set(ex, ey + 1.6, ez);
            const pulse = V6_REDUCED ? 1 : 1 + 0.16 * Math.sin(gfx.time * 6);
            V.ring.scale.set(pulse, pulse, pulse);
            V.ring.material.color.set(sel === sp ? (sim.war?.active ? 0xfbbf24 : 0x38bdf8) : 0xfbbf24);
            V.ring.visible = true;
            if (sp && sp.targetX !== undefined && (sp.targetX !== sp.x || sp.targetY !== sp.y)) {
                const pts = [new THREE.Vector3(ex, ey + 5, ez), new THREE.Vector3(sp.targetX, elevAt(sp.targetX, sp.targetY) + 5, sp.targetY)];
                V.line.geometry.setFromPoints(pts);
                V.line.computeLineDistances();
                V.line.material.color.copy(V.ring.material.color);
                V.line.visible = true;
            } else V.line.visible = false;
        }

        // ---------- пересборка мира ----------
        function disposeGroup(gr) {
            gr.traverse((o) => {
                if (o.geometry) o.geometry.dispose();
                if (o.material) {
                    const mats = Array.isArray(o.material) ? o.material : [o.material];
                    for (const m of mats) { if (m.map) m.map.dispose(); m.dispose(); }
                }
            });
        }
        function rebuild() {
            if (!V.ready || !gfx.ready || !gfx.H) return;
            // под какую стадию поселения реально собрана сцена — для автотестов
            V.stageBuilt = sim.settlement?.stageLevel || 1;
            V.nBuildings = (sim.buildings || []).length;
            if (V.world) { V.scene.remove(V.world); disposeGroup(V.world); }
            const world = new THREE.Group();
            V.world = world;
            world.add(buildTerrain());
            world.add(buildRoads(sim.settlement?.stageLevel || 1));
            V.treeMesh = buildTrees(); world.add(V.treeMesh);
            for (const sp of buildHouses()) world.add(sp);
            V.staticShadows = buildStaticShadows([]); world.add(V.staticShadows);
            V.scene.add(world);
        }

        // ---------- камера и ввод ----------
        function groundPoint(clientX, clientY) {
            const rect = V.renderer.domElement.getBoundingClientRect();
            const nx = ((clientX - rect.left) / rect.width) * 2 - 1;
            const ny = -((clientY - rect.top) / rect.height) * 2 + 1;
            const rc = new THREE.Raycaster();
            rc.setFromCamera(new THREE.Vector2(nx, ny), V.camera);
            const h = elevAt(sim.camera.x, sim.camera.y) * 0.55 + 8;
            const plane = new THREE.Plane(new THREE.Vector3(0, 1, 0), -h);
            const out = new THREE.Vector3();
            return rc.ray.intersectPlane(plane, out) ? out : null;
        }
        function pickAt(clientX, clientY, touch) {
            const rect = V.renderer.domElement.getBoundingClientRect();
            const X = clientX - rect.left, Y = clientY - rect.top, W = rect.width, H = rect.height;
            let best = null, bestD = touch ? 46 : 26;
            const consider = (o, type) => {
                const v = new THREE.Vector3(o.x, elevAt(o.x, o.y) + 12, o.y).project(V.camera);
                if (v.z > 1) return;
                const sx = (v.x * 0.5 + 0.5) * W, sy = (1 - (v.y * 0.5 + 0.5)) * H;
                const d = Math.hypot(sx - X, sy - Y);
                if (d < bestD) { bestD = d; best = { o, type }; }
            };
            for (const w of (gfx.wild || [])) if (!w.gone) consider(w, 'a');
            for (const p of sim.people) consider(p, 'p');
            if (!best) return;
            if (best.type === 'p') { sim.selectedPersonId = best.o.id; sim.selectedAnimalId = null; updateAllUi(); if (touch && window.innerWidth < 768) toggleDrawer('right'); }
            else { sim.selectedAnimalId = best.o.id; sim.selectedPersonId = null; renderAnimalCard(); updateAllUi(); if (touch && window.innerWidth < 768) toggleDrawer('right'); }
        }
        function attachInput(canvas) {
            const pointers = new Map();
            let lastPinch = 0, downAt = 0, downX = 0, downY = 0, movedPx = 0;
            const cam = V.cam;
            const onDown = (e) => {
                canvas.setPointerCapture && canvas.setPointerCapture(e.pointerId);
                pointers.set(e.pointerId, { x: e.clientX, y: e.clientY, button: e.button });
                if (pointers.size === 1) { downAt = performance.now(); downX = e.clientX; downY = e.clientY; movedPx = 0; lastPinch = 0; }
                if (pointers.size === 2) lastPinch = 0;
                canvas.classList.add('dragging');
                e.preventDefault();
            };
            const onMove = (e) => {
                const pt = pointers.get(e.pointerId);
                if (!pt) return;
                const dx = e.clientX - pt.x, dy = e.clientY - pt.y;
                pt.x = e.clientX; pt.y = e.clientY;
                movedPx += Math.abs(dx) + Math.abs(dy);
                if (pointers.size === 1) {
                    const rotate = pt.button === 2 || e.altKey || e.ctrlKey;
                    if (rotate) {
                        cam.az -= dx * 0.0052;
                        cam.pitch = clamp(cam.pitch + dy * 0.0042, 0.30, 1.35);
                    } else {
                        const a = groundPoint(e.clientX, e.clientY), b = groundPoint(e.clientX - dx, e.clientY - dy);
                        if (a && b) { sim.camera.x += b.x - a.x; sim.camera.y += b.z - a.z; clampCamera(); }
                    }
                } else if (pointers.size === 2) {
                    const pts = [...pointers.values()];
                    const d = Math.hypot(pts[0].x - pts[1].x, pts[0].y - pts[1].y);
                    if (lastPinch > 0) {
                        const z = clamp(sim.camera.zoom * Math.exp((d - lastPinch) * 0.0062), 0.22, 5);
                        sim.camera.zoom = Number(z.toFixed(3));
                    } else {
                        cam.az -= dx * 0.004;
                        cam.pitch = clamp(cam.pitch + dy * 0.0032, 0.30, 1.35);
                    }
                    lastPinch = d;
                }
                e.preventDefault();
            };
            const onUp = (e) => {
                const pt = pointers.get(e.pointerId);
                pointers.delete(e.pointerId);
                if (pointers.size === 0) canvas.classList.remove('dragging');
                if (!pt) return;
                lastPinch = 0;
                const quick = performance.now() - downAt < 380;
                const wasTap = movedPx < 9 && Math.hypot(e.clientX - downX, e.clientY - downY) < 9 && quick;
                if (wasTap && e.type === 'pointerup') pickAt(e.clientX, e.clientY, pt.button === 0 && e.pointerType === 'touch');
            };
            canvas.addEventListener('pointerdown', onDown);
            canvas.addEventListener('pointermove', onMove);
            canvas.addEventListener('pointerup', onUp);
            canvas.addEventListener('pointercancel', onUp);
            canvas.addEventListener('wheel', (e) => {
                e.preventDefault();
                const z = clamp(sim.camera.zoom * Math.exp(-e.deltaY * 0.0011), 0.22, 5);
                sim.camera.zoom = Number(z.toFixed(3));
            }, { passive: false });
            canvas.addEventListener('contextmenu', (e) => e.preventDefault());
            window.addEventListener('keydown', (e) => {
                const tag = (e.target && e.target.tagName) || '';
                if (/INPUT|TEXTAREA|SELECT/.test(tag)) return;
                if (!V.enabled) return;
                const k = e.key.toLowerCase();
                if (k === 'q') cam.az += 0.16;
                else if (k === 'e') cam.az -= 0.16;
                else if (k === 'r' || k === 'у') cam.pitch = clamp(cam.pitch + 0.08, 0.30, 1.35);
                else if (k === 'f' || k === 'а') cam.pitch = clamp(cam.pitch - 0.08, 0.30, 1.35);
            });
        }

        // ---------- кадр ----------
        function personGait(dtFrames) {
            const az = (V && V.cam) ? V.cam.az : 0;
            const ca = Math.cos(az), sa = Math.sin(az);
            for (const p of sim.people) {
                const S = personGfx(p);
                const ddx = p.x - S.rx, ddy = p.y - S.ry;
                const dist = Math.hypot(ddx, ddy);
                const moved = dist > 0.0001 && !sim.paused;
                const asleep = p.life && p.life.act === 'sleep' && !p.life.walk;
                S.mv += ((moved && !sim.paused ? 1 : 0) - S.mv) * (1 - Math.pow(0.82, dtFrames));
                let ndir = S.tgtDir || 'front', nface = S.tgtFace || 1;
                if (moved) {
                    S.vx = ddx; S.vy = ddy;
                    const heading = movementDirection(ddx, ddy, az, ndir, nface);
                    ndir = heading.dir; nface = heading.face;
                    // частота шага от фактической скорости: медленно вброд по берегу, быстро на бегу
                    S.phase += dist * 0.28;
                    S.idleT = 0;
                } else if (!sim.paused && !asleep) {
                    // стоя на месте: изредка осматриваются/поворачиваются
                    S.idleT = (S.idleT || 0) + dtFrames;
                    if (S.idleT > 380 + (S.seed % 260)) {
                        S.idleT = 0;
                        const r = Math.random();
                        if (r < 0.34) ndir = 'side';
                        else if (r < 0.72) ndir = 'front';
                        else ndir = 'back';
                        if (ndir === 'side') nface = Math.random() < 0.5 ? 1 : -1;
                    }
                }
                updateTurn(S, ndir, nface, dtFrames);
                S.dir = S.dispDir; S.face = S.dispFace;
                S.rx = p.x; S.ry = p.y;
            }
        }
        // животные: те же правила — camera-relative ракурс, ход от скорости, плавный доворот
        const ANIMAL_STRIDE = { deer: 0.20, boar: 0.245, rabbit: 0.40, wolf: 0.225, fox: 0.335, bird: 0.95, crow: 0.60 };
        function animalGaitInit(w) {
            const seed = Math.random() * 628;
            return w._g = { rx: w.x, ry: w.y, phase: w.ph || seed, mv: 0, vx: 1, vy: 0,
                dir: 'side', face: w.face || 1, tgtDir: 'side', tgtFace: w.face || 1,
                dispDir: 'side', dispFace: w.face || 1, turnT: 1, turnLean: 0, idleT: 0, seed };
        }
        function animalGait(dtFrames) {
            const az = (V && V.cam) ? V.cam.az : 0;
            const ca = Math.cos(az), sa = Math.sin(az);
            for (const w of (gfx.wild || [])) {
                if (w.gone) continue;
                const S = w._g || animalGaitInit(w);
                const ddx = w.x - S.rx, ddy = w.y - S.ry;
                const dist = Math.hypot(ddx, ddy);
                const moved = dist > 0.0001 && !sim.paused;
                S.mv += ((moved ? 1 : 0) - S.mv) * (1 - Math.pow(0.88, dtFrames));
                let ndir = S.tgtDir || 'side', nface = S.tgtFace || 1;
                if (moved) {
                    S.vx = ddx; S.vy = ddy;
                    const heading = movementDirection(ddx, ddy, az, ndir, nface);
                    ndir = heading.dir; nface = heading.face;
                    S.phase += dist * (ANIMAL_STRIDE[w.kind] || 0.3);
                    w.ph = S.phase;
                    S.idleT = 0;
                } else if (!sim.paused) {
                    // стоя: изредка переносят взгляд / переступают на месте
                    S.idleT += dtFrames;
                    if (S.idleT > 430 + (S.seed % 300)) {
                        S.idleT = 0;
                        const r = Math.random();
                        if (r < 0.4) ndir = 'side';
                        else if (r < 0.7) ndir = 'front';
                        else ndir = 'back';
                        if (ndir === 'side') nface = Math.random() < 0.5 ? 1 : -1;
                    }
                }
                updateTurn(S, ndir, nface, dtFrames);
                S.dir = S.dispDir; S.face = S.dispFace;
                S.rx = w.x; S.ry = w.y;
            }
        }
        function frame() {
            const now = performance.now();
            const dt = Math.min(0.1, V.lastT ? (now - V.lastT) / 1000 : 0.016);
            V.lastT = now;
            gfx.lastT = now;
            gfx.time += dt;
            const dtFrames = dt * 60;
            if (!sim.paused) gfx.day = dayFrac();
            personGait(dtFrames); animalGait(dtFrames);
            const s = sunNow();
            if (V.ready) {
                updateSkyAndLights(s);
                updateWeather(dt, now);
                const z = clamp(sim.camera.zoom, 0.22, 5);
                const tx = sim.camera.x, tz = sim.camera.y;
                const ty = elevAt(tx, tz) * 0.55 + 10;
                const dist = 760 / Math.pow(z, 0.9);
                const cp = Math.cos(V.cam.pitch), sp = Math.sin(V.cam.pitch);
                V.camera.position.set(tx + Math.sin(V.cam.az) * cp * dist, ty + sp * dist, tz + Math.cos(V.cam.az) * cp * dist);
                V.camera.lookAt(tx, ty, tz);
                if (V.sky) V.sky.position.copy(V.camera.position);   // небо всегда вокруг камеры
                V.water.material.map.offset.x += dt * 0.014;
                V.water.material.map.offset.y += dt * 0.007;
                for (let i = 0; i < V.clouds.length; i++) {
                    const c = V.clouds[i];
                    c.position.x += dt * (6 + (i % 3) * 2.4);
                    if (c.position.x > 3000) c.position.x = -300;
                }
                // Стадия поселения тоже меняет застройку (дома рисуются по level).
                // Без этого старт в поздней эпохе показывал 3 лачуги при стадии 6.
                const stageNow = sim.settlement?.stageLevel || 1;
                if ((V.treeSeason !== sim.seasonIndex || V.stageLevel !== stageNow) && V.world) {
                    V.stageLevel = stageNow;
                    V.treeSeason = sim.seasonIndex;   // rebuild() пересоберёт атлас деревьев сам
                    rebuild();
                }
                syncPeople(now); syncBadges(); syncAnimals(now); syncFires(); updateSelection();
                const targetDpr = (gfx.q <= 1 ? 1.0 : Math.min(window.devicePixelRatio || 1, 1.5));
                if (Math.abs(targetDpr - V.dprSet) > 0.02) { V.dprSet = targetDpr; V.renderer.setPixelRatio(targetDpr); }
                V.renderer.render(V.scene, V.camera);
            }
        }

        // ---------- видимость и переключение 2D/3D ----------
        function applyMode() {
            const cv = V.renderer && V.renderer.domElement;
            if (!cv) return;
            cv.style.visibility = V.enabled ? 'visible' : 'hidden';
            document.body.classList.toggle('mode3d', V.enabled);
            const b = document.getElementById('btnMode3D');
            if (b) { b.textContent = V.enabled ? '3D ✓' : '2D'; b.classList.toggle('active', V.enabled); b.title = V.enabled ? 'Переключиться на 2D-вид' : 'Переключиться на 3D-вид'; }
        }
        function setEnabled(v) {
            V.enabled = !!v;
            try { localStorage.setItem('evoSim5x5_mode3d', V.enabled ? '1' : '0'); } catch (_) {}
            applyMode();
        }

        function init() {
            if (V.ready || V.failReason) return V.failReason ? false : true;
            try {
                if (!window.THREE) throw new Error('three.js не загружен');
                const world = document.getElementById('worldCanvas');
                const canvas = document.createElement('canvas');
                canvas.id = 'threeCanvas';
                world.insertAdjacentElement('afterend', canvas);
                const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' });
                renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
                renderer.setSize(window.innerWidth, window.innerHeight);
                renderer.toneMapping = THREE.ACESFilmicToneMapping;
                renderer.toneMappingExposure = 1.18;
                renderer.setClearColor(0x9ec8dc, 1);
                V.renderer = renderer; V.dprSet = Math.min(window.devicePixelRatio || 1, 1.5);
                V.scene = new THREE.Scene();
                V.scene.fog = new THREE.Fog(0x9ec8dc, 1500, 4300);
                V.camera = new THREE.PerspectiveCamera(46, window.innerWidth / window.innerHeight, 1, 26000);
                V.camera.position.set(1250, 500, 1900);
                // свет
                V.hemi = new THREE.HemisphereLight(0xcfe8ff, 0x46583a, 0.62); V.scene.add(V.hemi);
                V.dir = new THREE.DirectionalLight(0xffedd0, 1.08); V.dir.position.set(600, 700, 200); V.scene.add(V.dir);
                // постоянные объекты
                V.sky = buildSky(); V.scene.add(V.sky);
                for (const m of buildSunsetFx()) V.scene.add(m);
                for (const m of buildSunMoon()) V.scene.add(m);
                V.clouds = buildClouds(); for (const c of V.clouds) V.scene.add(c);
                V.seafloor = buildSeafloor(); V.scene.add(V.seafloor);
                V.water = buildWater(); V.scene.add(V.water);
                for (const m of buildSelection()) V.scene.add(m);
                attachInput(canvas);
                window.addEventListener('resize', () => {
                    if (!V.renderer) return;
                    V.camera.aspect = window.innerWidth / window.innerHeight;
                    V.camera.updateProjectionMatrix();
                    V.renderer.setSize(window.innerWidth, window.innerHeight);
                });
                buildWeather();
                loadPainted();
                loadPaintedPeople();
                loadPaintedAnimals();
                // кнопки 3D в шапке
                const on = (id, fn) => document.getElementById(id)?.addEventListener('click', fn);
                on('btnRotL', () => { V.cam.az += 0.35; });
                on('btnRotR', () => { V.cam.az -= 0.35; });
                on('btnTiltU', () => { V.cam.pitch = clamp(V.cam.pitch + 0.11, 0.30, 1.35); });
                on('btnTiltD', () => { V.cam.pitch = clamp(V.cam.pitch - 0.11, 0.30, 1.35); });
                on('btnMode3D', () => setEnabled(!V.enabled));
                V.ready = true;
                let pref = '1';
                try { pref = localStorage.getItem('evoSim5x5_mode3d') || '1'; } catch (_) {}
                V.enabled = pref !== '0';
                if (gfx.ready) rebuild();
                applyMode();
                return true;
            } catch (err) {
                console.error('3D-режим недоступен, оставлен 2D:', err);
                V.failReason = String(err && err.message || err);
                V.enabled = false;
                const bar = document.getElementById('mode3dBar');
                if (bar) bar.style.display = 'none';
                return false;
            }
        }

        return {
            init, frame, rebuild, setEnabled,
            get enabled() { return V.enabled; },
            get ready() { return V.ready; },
            get failReason() { return V.failReason; },
            // что реально собрано в 3D-сцене (для автотестов)
            get builtStage() { return V.stageBuilt || 0; },
            // отладка (только чтение): сцена и вода — для замеров тумана/прозрачности
            get scene() { return V.scene; },
            get camera() { return V.camera; },
            // последний пульс значка: 1.0 при prefers-reduced-motion (автотест)
            get lastPulse() { return V._lastPulse || 1; },
            elevAt: (x, y) => elevAt(x, y),
            get water() { return V.water; },
            get depthProfile() {
                const out = [];
                for (let d = 0; d <= 800; d += 50) out.push([d, Math.round(elevAt(700 - d, 780))]);
                return out;
            },
            get builtBuildings() { return V.nBuildings || 0; },
            cam: V.cam,
            // отладка/авто-тесты: проекция мировой точки (x,y) в экранные пиксели канваса
            project: (x, y) => {
                if (!V.renderer) return null;
                const v = new THREE.Vector3(x, elevAt(x, y) + 12, y).project(V.camera);
                const r = V.renderer.domElement.getBoundingClientRect();
                return { x: (v.x * 0.5 + 0.5) * r.width + r.left, y: (1 - (v.y * 0.5 + 0.5)) * r.height + r.top, behind: v.z > 1 };
            }
        };
    })();
    window.__V6 = V6;
    V6.init();
