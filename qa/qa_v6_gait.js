// Deterministic tests against the actual V6 gait functions (no copied implementation).
const fs = require('fs'), vm = require('vm'), assert = require('assert');
const src = fs.readFileSync(require('path').join(__dirname, '../v6build/engine.js'), 'utf8');
function section(a, b) { const i = src.indexOf(a), j = src.indexOf(b, i); assert(i >= 0 && j > i); return src.slice(i, j); }
const code = section('        const WALK_SEQ = {', '        // ---------- люди и звери') +
    section('        function personGait(dtFrames)', '        function frame()') +
    '\nthis.api = { walkCellOf, personCellFlip, movementDirection, personGait, animalGait };';
const env = { Math, V: {cam: {az: 0}}, sim: {people: [], paused: false}, gfx: {wild: []}, personGfx: p => p._g };
vm.runInNewContext(code, env);
const a = env.api;
let n = 0;
function check(value, msg) { assert(value, msg); n++; }
for (const az of [0, .85, Math.PI / 2, Math.PI, -1.7]) {
    // Construct world vectors in camera coordinates.
    const world = (x, y) => [x * Math.cos(az) + y * Math.sin(az), -x * Math.sin(az) + y * Math.cos(az)];
    for (const [x, y, dir, face] of [[1,0,'side',1],[-1,0,'side',-1],[0,1,'front',1],[0,-1,'back',1]]) {
        const [dx,dy] = world(x,y), h = a.movementDirection(dx,dy,az,'side',1);
        check(h.dir === dir && h.face === face, `camera ${az}: ${dir} ${face}`);
    }
}
for (const [cell, right] of [['man_walk_a',false],['man_side',false],['man_walk_b',true],['woman_walk_a',true],['woman_side',false],['woman_walk_b',false],['child_walk_a',false],['child_side',false],['child_walk_b',false]]) {
    check(a.personCellFlip(cell, 1) !== right, `${cell} faces right`);
    check(a.personCellFlip(cell, -1) === right, `${cell} faces left`);
}
for (const base of ['man','woman','child']) for (const dir of ['side','front','back']) {
    const seq = [0,1,2,3].map(i => a.walkCellOf(base, {dir, mv:1, phase:(i+.25)*Math.PI/2}));
    check(new Set(seq).size === 3, `${base} ${dir} uses three poses`);
    check(a.walkCellOf(base, {dir,mv:0,phase:2}) === `${base}_${dir}`, 'standing pose');
}
const mk = () => ({rx:0,ry:0,phase:0,mv:1,seed:1,vx:0,vy:0,dir:'front',face:1,tgtDir:'front',tgtFace:1,dispDir:'front',dispFace:1,turnT:1});
const p = {x:1,y:0,_g:mk(),life:{}}, w = {x:1,y:0,_g:mk(),kind:'wolf'};
env.sim.people = [p]; env.gfx.wild = [w];
a.personGait(1); a.animalGait(1);
check(p._g.dir === 'side' && p._g.face === 1 && w._g.face === 1, 'move right');
p.x = -1; w.x = -1; a.personGait(1); a.animalGait(1);
check(p._g.dir === 'side' && p._g.face === -1 && w._g.face === -1, 'reversal responds immediately');
p.x = -1; p.y = 1; w.y = 1; a.personGait(1); a.animalGait(1);
check(p._g.dir === 'front' && w._g.dir === 'front', 'towards camera');
p.y = -1; w.y = -1; a.personGait(1); a.animalGait(1);
check(p._g.dir === 'back' && w._g.dir === 'back', 'away from camera');
const phases = [p._g.phase, w._g.phase]; env.sim.paused = true; p.x += 1; w.x += 1; a.personGait(1); a.animalGait(1);
check(p._g.phase === phases[0] && w._g.phase === phases[1], 'pause freezes gait phase');
console.log(`gait: ${n} checks passed`);
