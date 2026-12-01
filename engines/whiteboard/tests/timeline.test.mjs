import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import vm from 'node:vm';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { tl, ck, build, WORDS, DRAWINGS, LABELS, ENGINE, HEALTHY, skin, traced } from './helpers.mjs';

const clock = () => tl.makeClock(WORDS);
const job = (c, id) => c.jobs.find((j) => j.id === id);

// ---- the word clock --------------------------------------------------------------------------------------------

test('cue binds to the spoken word', () => {
  const { T } = clock();
  assert.equal(T('person'), 2.2);
  assert.equal(T.end('person'), 2.7);
  assert.equal(T('door'), 3.9, 'punctuation in the heard word ("door.") does not matter');
  assert.equal(T('PERSON'), 2.2, 'case does not matter');
  assert.equal(T('the person'), 2.0, 'a phrase binds to its first word');
  assert.equal(T.end('the person'), 2.7, 'and ends on its last');
  const c = build(`S.art('box', {cx: 500, cy: 400, w: 200}); S.draw('box', T('person'), T.end('person'));`);
  assert.deepEqual([job(c, 'box').t0, job(c, 'box').t1], [2.2, 2.7]);
});

test('n picks the nth occurrence', () => {
  const { T } = clock();
  assert.equal(T('camera', { n: 1 }), 1.2);
  assert.equal(T('camera', { n: 2 }), 5.4);
  assert.equal(T.end('camera', { n: 2 }), 5.9);
  assert.throws(() => T('camera', { n: 3 }), /asked for time 3, but "camera" is said 2 times \(1\.20 s, 5\.40 s\).*Fix: pick n from 1 to 2/);
});

test('after scopes the search', () => {
  const { T } = clock();
  assert.equal(T('the', { after: 3 }), 3.1, 'first "the" at or after 3 s');
  assert.equal(T('camera', { after: 2 }), 5.4);
  assert.equal(T('the', { after: 2.0 }), 2.0, 'after is inclusive');
  assert.equal(T('the', { after: 2.05, n: 1 }), 3.1, 'n counts inside the scope');
  assert.throws(() => T('person', { after: 4 }), /nothing matches at or after 4\.00 s; "person" is said only at 2\.20 s.*Fix:/);
  assert.throws(() => T('camera', { after: 1, n: 3 }), /at or after 1\.00 s, "camera" is said 2 times.*n from 1 to 2/);
});

test('repeated phrase with no n fails, listing occurrences', () => {
  const { T } = clock();
  assert.throws(() => T('camera'), (e) =>
    /"camera" comes up 2 times/.test(e.message) && /1\.20 s/.test(e.message) && /5\.40 s/.test(e.message) &&
    /Fix:.*\{n: 1\.\.2\}/.test(e.message));
});

test('missing phrase fails naming the nearest heard words', () => {
  const { T } = clock();
  assert.throws(() => T('frigate'), (e) => /the word "frigate" never occurs in the narration/.test(e.message) &&
    /closest heard words: "frigid" \(3\.30 s\)/.test(e.message) && /Fix:/.test(e.message));
  assert.throws(() => T('quantum'), /Nothing in the narration is spelled anything like it/);
  assert.throws(() => T('the frigate'), /the word "frigate" never occurs/, 'a phrase names the word that was never heard');
  assert.throws(() => T('person camera'), /each word of "person camera" is in the narration, but never one straight after the other.*Fix:/);
});

test('T.end() with no phrase is the end of the narration', () => {
  assert.equal(clock().T.end(), 6.5);
});

test('a bad option or phrase is a clear error, not a silent wrong time', () => {
  const { T } = clock();
  assert.throws(() => T(''), /no words to listen for.*Fix:/);
  assert.throws(() => T('person', { nth: 2 }), /unknown option "nth".*n, after/);
  assert.throws(() => T('person', { n: 0 }), /n counts from 1.*Fix:/);
  assert.throws(() => T('person', { after: 'door' }), /after takes a time in seconds.*Fix:/);
});

// ---- the scene -> jobs compiler ---------------------------------------------------------------------------------

test('a job carries kind, id, times, bbox and pen length in board px', () => {
  const c = build(`S.art('box', {cx: 500, cy: 400, w: 200}); S.draw('box', 1, 2.5);`);
  assert.deepEqual(Object.keys(c).sort(), ['cams', 'dur', 'frame', 'jobs', 'mode', 'skin']);
  const j = job(c, 'box');
  assert.equal(j.kind, 'art');
  assert.deepEqual(j.bbox, [400, 300, 600, 500], 'a 100 px drawing shown 200 px wide is scaled by 2 about its own corner');
  assert.equal(j.pts_len, 800, '400 source px of stroke x 2');
  assert.equal(j.role, 'ink');
  assert.deepEqual(j.overlapOK, []);
  assert.equal(j.src, 'box');
  assert.equal(j.scale, 2);
});

test('placement scale: w, h and scale each size the art, and from reuses a drawing', () => {
  const c = build(`
    S.art('a', {x: 10, y: 20, w: 50});
    S.art('b', {from: 'box', x: 100, y: 20, h: 25});
    S.art('c', {from: 'box', cx: 300, y: 20, scale: 3});
    S.draw('a', 1, 2); S.draw('b', 2, 3); S.draw('c', 3, 4);`, { drawings: { ...DRAWINGS, a: DRAWINGS.box } });
  assert.deepEqual(job(c, 'a').bbox, [10, 20, 60, 70]);
  assert.deepEqual(job(c, 'b').bbox, [100, 20, 125, 45]);
  assert.equal(job(c, 'b').pts_len, 100);
  assert.deepEqual(job(c, 'c').bbox, [150, 20, 450, 320], 'cx centres the image on x');
  assert.throws(() => build(`S.art('box', {x: 0, y: 0, w: 5, h: 5});`), /only one of w, h, scale/);
  assert.throws(() => build(`S.art('box', {x: 0, cx: 5, y: 0});`), /x \(left edge\) or cx \(centre\)/);
  assert.throws(() => build(`S.art('box', {x: 0});`), /y \(top edge\) or cy \(centre\)/);
});

test('ink bbox is the strokes grown by half the pen, inside the image', () => {
  const c = build(`S.art('inset', {x: 0, y: 0, w: 200}); S.draw('inset', 1, 2);`);
  assert.deepEqual(job(c, 'inset').bbox, [30, 30, 170, 170], 'strokes 20..80, pen 10 wide: 15..85, then x2');
});

test('a fill scribble is pen travel too, and the job keeps the fill role', () => {
  const c = build(`S.art('filled', {x: 0, y: 0, w: 100}); S.draw('filled', 1, 2);`);
  assert.equal(job(c, 'filled').pts_len, 400 + 170);
  assert.equal(job(c, 'filled').fill_role, 'solution');
  assert.equal(job(c, 'filled').role, 'ink');
});

test('text: size is the font px on the board; without it the tracer height gives the size', () => {
  const c = build(`
    S.text('hello', {cx: 500, cy: 300, size: 90});
    S.text('m', {from: 'measured', cx: 500, cy: 600, scale: 1});
    S.draw('hello', 1, 2); S.draw('m', 2, 3);`);
  assert.equal(job(c, 'hello').size, 90, 'asked-for font size comes back exactly');
  assert.equal(job(c, 'hello').scale, 1.5);
  assert.equal(job(c, 'hello').pts_len, 680 * 1.5);
  assert.ok(Math.abs(job(c, 'm').size - 60) < 1, `label height 98 is a 60 px font, got ${job(c, 'm').size}`);
});

test('S.text takes a colour role, art does not', () => {
  const c = build(`S.text('hello', {cx: 500, cy: 300, size: 90, color: 'problem'}); S.draw('hello', 1, 2);`);
  assert.equal(job(c, 'hello').role, 'problem');
  assert.throws(() => build(`S.art('box', {x: 0, y: 0, color: 'problem'});`), /unknown option "color"/);
});

test('hex in a scene is rejected', () => {
  const body = (c) => `S.arrow('a', [0, 0], [100, 0], {color: '${c}'});`;
  assert.throws(() => build(body('#FF4D6D')), /"#FF4D6D" is a hex or CSS colour.*roles/);
  assert.throws(() => build(body('#f00')), /hex or CSS colour/);
  assert.throws(() => build(body('rgb(255, 0, 0)')), /hex or CSS colour/);
  assert.throws(() => build(body('red')), /"red" is a hex or CSS colour/);
  assert.throws(() => build(body('RebeccaPurple')), /hex or CSS colour/);
  assert.throws(() => build(`S.text('hello', {cx: 1, cy: 1, size: 50, color: '#fff'});`), /hex or CSS colour/);
});

test('an unknown role name is rejected, a skin role is accepted', () => {
  assert.throws(() => build(`S.line('l', [0, 0], [9, 9], {color: 'accent'});`), /unknown colour role "accent".*board, ink, problem, solution, highlight/);
  for (const role of ['board', 'ink', 'problem', 'solution', 'highlight']) {
    const c = build(`S.line('l', [0, 0], [90, 90], {color: '${role}'}); S.draw('l', 1, 2);`);
    assert.equal(job(c, 'l').role, role);
  }
  assert.throws(() => build(`S.line('l', [0, 0], [9, 9], {color: 4});`), /colour must be a role name/);
});

test('a traced fill_role the skin does not name is rejected', () => {
  const drawings = { ...DRAWINGS, odd: { ...DRAWINGS.filled, id: 'odd', fill_role: 'teal' } };
  assert.throws(() => build(`S.art('odd', {x: 0, y: 0});`, { drawings }), /fill_role "teal".*re-trace/);
});

test('annotation verbs make marks; groups default to one per art or text call', () => {
  const c = build(`
    S.art('box', {cx: 300, cy: 300, w: 100});
    S.text('hello', {cx: 300, cy: 500, size: 60});
    S.art('b2', {from: 'box', cx: 700, cy: 300, w: 100, group: 'pair'});
    S.text('t2', {from: 'hello', cx: 700, cy: 500, size: 60, group: 'pair'});
    S.arrow('ar', [0, 0], [100, 100]);
    S.line('li', [0, 0], [100, 0]);
    S.tick('ti', 500, 500, 60);
    S.cross('cr', 600, 500, 60);
    S.ring('ri', 700, 500, 80, 60);
    S.drop('dr', 800, 500, 50);
    S.marks('mk', [[[0, 0], [30, 30], [60, 0]]]);
    ['box','hello','b2','t2','ar','li','ti','cr','ri','dr','mk'].forEach((id, i) => S.draw(id, 1 + i, 1.8 + i));`);
  assert.equal(job(c, 'box').group, 'box');
  assert.equal(job(c, 'hello').group, 'hello');
  assert.equal(job(c, 'b2').group, 'pair');
  assert.equal(job(c, 't2').group, 'pair');
  for (const id of ['ar', 'li', 'ti', 'cr', 'ri', 'dr', 'mk']) {
    assert.equal(job(c, id).group, null, `${id} is an annotation, not a group`);
    assert.ok(job(c, id).pts_len > 0 && job(c, id).bbox.every(Number.isFinite), id);
    assert.ok(Array.isArray(job(c, id).strokes) && job(c, id).width > 0, `${id} carries its geometry for the renderer`);
  }
  assert.deepEqual(['arrow', 'line', 'tick', 'cross', 'ring', 'drop', 'marks'].map((k) => c.jobs.find((j) => j.kind === k)?.id),
    ['ar', 'li', 'ti', 'cr', 'ri', 'dr', 'mk']);
  assert.throws(() => build(`S.arrow('ar', [0, 0], [9, 9], {group: 'x'});`), /unknown option "group"/);
});

test('S.then draws right after the last job; gap and until are options', () => {
  const c = build(`
    S.art('a', {from: 'box', x: 0, y: 0, w: 100}); S.art('b', {from: 'box', x: 200, y: 0, w: 100});
    S.art('c', {from: 'box', x: 400, y: 0, w: 100});
    S.draw('a', 1, 2); S.then('b', {until: 3}); S.then('c', {gap: 0.5, until: 4});`);
  assert.ok(tl.GAP > 0 && tl.GAP <= 0.25, `the default gap is a short beat, not a pause: ${tl.GAP}`);
  assert.ok(Math.abs(job(c, 'b').t0 - (2 + tl.GAP)) < 1e-9 && job(c, 'b').t1 === 3, 'S.then starts the default gap after the last job');
  assert.ok(Math.abs(job(c, 'c').t0 - 3.5) < 1e-9 && job(c, 'c').t1 === 4);
  const slow = build(`S.art('a', {from: 'bar1500', x: 0, y: 0}); S.draw('a', 1);`);
  assert.ok(Math.abs(job(slow, 'a').t1 - (1 + 1500 / tl.NATURAL_SPEED)) < 1e-9, 'no t1: the pen runs at its natural speed');
  assert.ok(tl.NATURAL_SPEED < ck.LIMITS.speedWarn, 'and the natural speed never trips the speed warning');
  assert.ok(400 / tl.NATURAL_SPEED < 0.25, 'the box below is quick enough to need the floor');
  const quick = build(`S.art('a', {from: 'box', x: 0, y: 0}); S.draw('a', 1);`);
  assert.equal(job(quick, 'a').t1, 1.25, 'but never faster than a quarter second');
  assert.throws(() => build(`S.art('a', {from: 'box', x: 0, y: 0}); S.draw('a', 2, 1);`), /ends at 1\.00 s, before it starts at 2\.00 s/);
});

test('dur is the last word plus the tail; S.hold sets the tail', () => {
  assert.equal(build(`S.art('box', {x: 0, y: 0}); S.draw('box', 1, 2);`).dur, 6.5 + 2.5);
  assert.equal(build(`S.hold(6); S.art('box', {x: 0, y: 0}); S.draw('box', 1, 2);`).dur, 12.5);
  assert.throws(() => build(`S.hold(-1);`), /S\.hold\(seconds\)/);
});

test('the camera: view, cam keys, ease and chaining', () => {
  const c = build(`
    S.view(1000, 500, 2);
    S.cam(2, 3000, 700, 1, 4, 'linear');
    S.cam(10, 0, 0, 0.5, 2, 'linear');`);
  assert.deepEqual(c.cams[0], { t: 0, x: 1000, y: 500, s: 2, dur: 0, ease: 'linear', from: { x: 1000, y: 500, s: 2 } });
  const at = (t) => tl.camAt(c.cams, t);
  assert.deepEqual(at(0), { x: 1000, y: 500, s: 2 });
  assert.deepEqual(at(1.99), { x: 1000, y: 500, s: 2 });
  assert.deepEqual(at(4), { x: 2000, y: 600, s: 1.5 }, 'halfway through a linear move');
  assert.deepEqual(at(6), { x: 3000, y: 700, s: 1 });
  assert.deepEqual(at(9), { x: 3000, y: 700, s: 1 }, 'it holds between moves');
  assert.deepEqual(at(11), { x: 1500, y: 350, s: 0.75 }, 'the next move starts from where the last one ended');
  const eased = build(`S.cam(0, 100, 0, 1, 2);`);   // default ease inOut: 0.5 - 0.5 cos(pi u)
  assert.ok(Math.abs(tl.camAt(eased.cams, 1).x - (960 + (100 - 960) * 0.5)) < 1e-9, 'inOut is half way at half time');
  const quarter = 0.5 - 0.5 * Math.cos(Math.PI / 4);
  assert.ok(Math.abs(tl.camAt(eased.cams, 0.5).x - (960 + (100 - 960) * quarter)) < 1e-9, 'and slow at the start');
  const cut = build(`S.cam(1, 0, 0, 1, 0);`);
  assert.deepEqual(tl.camAt(cut.cams, 1), { x: 0, y: 0, s: 1 }, 'dur 0 is a cut');
  assert.deepEqual(tl.camAt(build('').cams, 3), { x: 960, y: 540, s: 1 }, 'the default view is the first screen');
  assert.throws(() => build(`S.cam(1, 0, 0, 1, 1, 'bounce');`), /unknown ease "bounce".*inOut/);
  assert.throws(() => build(`S.cam(-1, 0, 0, 1, 1);`), /time 0 or later/);
  assert.throws(() => build(`S.cam(1, 0, 0, 0, 1);`), /scale must be above 0/);
});

test('an overlapping camera move starts from where the camera is mid-flight', () => {
  const c = build(`S.cam(0, 1000, 540, 1, 2, 'linear'); S.cam(1, 960, 540, 1, 1, 'linear');`);
  const mid = tl.camAt(c.cams, 1);
  assert.ok(Math.abs(mid.x - 980) < 1e-9, `at 1 s the first move is half done: ${mid.x}`);
  assert.deepEqual(tl.camAt(c.cams, 2), { x: 960, y: 540, s: 1 });
});

test('S.logo places a real file, never recoloured; S.subscribe is red and white beside the board', () => {
  const c = build(`
    S.art('box', {cx: 300, cy: 300, w: 100});
    S.logo('frigate.png', 700, 100, 150, T('person'));
    S.draw('box', 1, 2);
    S.hold(6);
    S.subscribe(T.end());`);
  const logo = job(c, 'frigate');
  assert.equal(logo.kind, 'logo');
  assert.equal(logo.role, null, 'no role: the skin never recolours a real logo');
  assert.deepEqual(logo.bbox, [700, 100, 700 + 300, 250], '200 x 100 file at 150 high is 300 wide');
  assert.equal(logo.pts_len, 0);
  assert.equal(logo.asset, 'frigate.png');
  assert.equal(logo.t0, 2.2);
  assert.ok(Math.abs(logo.t1 - 2.7) < 1e-9, 'the hand arrives for half a second');
  assert.equal(logo.group, 'frigate');
  const sub = job(c, 'subscribe');
  assert.equal(sub.kind, 'subscribe');
  assert.equal(sub.role, null);
  assert.equal(sub.bbox, null, 'it sits in screen space, not on the board');
  assert.equal(sub.group, null);
  assert.deepEqual([sub.t0, sub.t1], [6.5, c.dur], 'it stays on to the last frame');
  assert.throws(() => build(`S.logo('frigate.png', 0, 0, 100, 1, {color: 'ink'});`), /unknown option "color"/);
  assert.throws(() => build(`S.logo('nope.png', 0, 0, 100, 1);`), /no size for logo "nope\.png"/);
  assert.throws(() => build(`S.subscribe(1); S.subscribe(2);`), /only once/);
});

test("S.logo {plate: true} puts a flat plate 12% of the logo's height around it; the plate is part of its box", () => {
  const c = build(`S.logo('frigate.png', 700, 100, 150, 2, {plate: true}); S.hold(6); S.subscribe(T.end());`);
  const logo = job(c, 'frigate');
  assert.deepEqual([logo.x, logo.y, logo.w, logo.h], [700, 100, 300, 150], 'the logo itself does not move or scale');
  assert.deepEqual(logo.plate, { x: 682, y: 82, w: 336, h: 186, r: 18 }, '18 px, 12% of 150, on every side');
  assert.deepEqual(logo.bbox, [682, 82, 1018, 268], 'the checks see the plate');
  assert.equal(logo.role, null, 'the logo is still never recoloured');
  assert.equal(job(build(`S.logo('frigate.png', 700, 100, 150, 2);`), 'frigate').plate, null);
  assert.equal(job(build(`S.logo('frigate.png', 700, 100, 150, 2, {plate: false});`), 'frigate').plate, null);
  assert.deepEqual(job(build(`S.logo('frigate.png', 700, 100, 150, 2, {plate: false});`), 'frigate').bbox, [700, 100, 1000, 250]);
  assert.throws(() => build(`S.logo('frigate.png', 700, 100, 150, 2, {plate: 'yes'});`), /plate must be true or false.*Fix:/s);
  assert.throws(() => build(`S.logo('frigate.png', 700, 100, 150, 2, {plates: true});`), /unknown option "plates"/);
});

test('S.overlapOK lists who may overlap whom; one id means anything', () => {
  const c = build(`
    S.art('a', {from: 'box', x: 0, y: 0}); S.art('b', {from: 'box', x: 50, y: 0}); S.art('c', {from: 'box', x: 90, y: 0});
    S.overlapOK('a', 'b'); S.overlapOK('c');
    S.draw('a', 1, 2); S.draw('b', 1.5, 2.5); S.draw('c', 2, 3);`);
  assert.deepEqual(job(c, 'a').overlapOK, ['b']);
  assert.deepEqual(job(c, 'b').overlapOK, ['a']);
  assert.deepEqual(job(c, 'c').overlapOK, ['*']);
  assert.throws(() => build(`S.art('a', {from: 'box', x: 0, y: 0}); S.draw('a', 1, 2); S.overlapOK('a', 'ghost');`), /"ghost" is not on the board/);
});

test('jobs come back in time order', () => {
  const c = build(`
    S.art('a', {from: 'box', x: 0, y: 0}); S.art('b', {from: 'box', x: 200, y: 0});
    S.draw('b', 3, 4); S.draw('a', 1, 2);`);
  assert.deepEqual(c.jobs.map((j) => j.id), ['a', 'b']);
});

test('a scene sees only T and S', () => {
  for (const [name, src] of [['process', 'process.exit(1)'], ['require', "require('node:fs')"], ['console', 'console.log(1)'],
    ['C', 'C.ink'], ['globalThis.fetch', 'fetch("http://x")'], ['document', 'document.title']]) {
    assert.throws(() => build(src), (e) => /scene\.js/.test(e.message) && /not defined|not a function|Cannot read/.test(e.message), name);
  }
  assert.doesNotThrow(() => build(`const r = Math.max(1, 2) + JSON.stringify([1]).length; S.hold(r);`));
});

test('a scene error names the line in scene.js', () => {
  assert.throws(() => build(`S.hold(3);\nS.hold(3);\nT('frigate');`), /\[scene\.js line 3\]/);
  assert.throws(() => build(`S.hold(3);\nS.nonsense();`), /scene\.js.*S\.nonsense is not a function/s);
  assert.throws(() => build(`let = ;`), /scene\.js/);
});

test('an item that is declared and never drawn is an error listing them all', () => {
  assert.throws(() => build(`S.art('box', {x: 0, y: 0}); S.text('hello', {x: 0, y: 200, size: 60});`),
    /never drawn: box, hello.*S\.draw or S\.then/);
});

test('unknown drawings and labels list what was traced', () => {
  assert.throws(() => build(`S.art('car', {x: 0, y: 0});`), /no traced drawing "car".*Traced drawings: box, inset/);
  assert.throws(() => build(`S.text('hello2', {x: 0, y: 0, size: 50});`), /no traced label "hello2".*Traced labels: hello, measured/);
  assert.throws(() => build(`S.text('box', {x: 0, y: 0, size: 50});`), /"box" is a drawing, not a label/);
  assert.throws(() => build(`S.art('hello', {x: 0, y: 0});`), /"hello" is a label, not a drawing/);
  assert.throws(() => build(`S.art('box', {x: 0, y: 0}); S.art('box', {x: 5, y: 0});`), /item "box" is already on the board/);
  assert.throws(() => build(`S.draw('ghost', 1, 2);`), /nothing called "ghost"/);
  assert.throws(() => build(`S.art('box', {x: 0, y: 0, wide: 5});`), /unknown option "wide"/);
});

test('an item is drawn once', () => {
  assert.throws(() => build(`S.art('box', {x: 0, y: 0}); S.draw('box', 1, 2); S.draw('box', 3, 4);`), /"box" is already drawn at 1\.00 s/);
});

test('mode, frame and skin are validated', () => {
  assert.throws(() => build('', { mode: 'film' }), /mode must be "full" or "section"/);
  assert.throws(() => build('', { frame: { w: 0, h: 10 } }), /frame must be \{w, h\}/);
  assert.throws(() => build('', { skin: { ink: '#000' } }), /skin is missing colour role\(s\): board, problem, solution, highlight/);
  assert.throws(() => build('', { words: [] }), /word clock \(build\/words\.json\) has no words/);
});

test('HEALTHY compiles', () => {
  const c = build(HEALTHY);
  assert.deepEqual(c.jobs.map((j) => j.id), ['box', 'hello', 'pointer', 'subscribe']);
  assert.equal(c.frame.w, 1920);
  assert.equal(c.mode, 'full');
  assert.equal(c.skin.max_groups, null);
});

// ---- the command line ------------------------------------------------------------------------------------------

function episode(scene, extra = {}) {
  const ep = fs.mkdtempSync(path.join(os.tmpdir(), 'wb-ep-'));
  fs.mkdirSync(path.join(ep, 'build', 'traced'), { recursive: true });
  fs.writeFileSync(path.join(ep, 'scene.js'), scene);
  fs.writeFileSync(path.join(ep, 'build', 'words.json'), JSON.stringify({ hash: 'abc', words: WORDS }));
  fs.writeFileSync(path.join(ep, 'build', 'traced', 'box.json'), JSON.stringify(DRAWINGS.box));
  fs.writeFileSync(path.join(ep, 'build', 'traced', 'hello.json'), JSON.stringify(LABELS.hello));
  for (const [rel, data] of Object.entries(extra)) {
    fs.mkdirSync(path.dirname(path.join(ep, rel)), { recursive: true });
    fs.writeFileSync(path.join(ep, rel), data);
  }
  return ep;
}
const cli = (ep, ...args) => spawnSync(process.execPath, [path.join(ENGINE, 'js', 'timeline.js'), ep, ...args], { encoding: 'utf8' });
const SKIN = path.join(ENGINE, 'skins', 'chalkboard.json');

test('CLI: reads scene.js, words.json and traced/*.json, writes build/jobs.json', () => {
  const ep = episode(`S.art('box', {cx: 500, cy: 400, w: 200}); S.text('hello', {cx: 500, cy: 640, size: 90});
    S.draw('box', T('camera', {n: 1}), 2.5); S.draw('hello', T('person'), 3.2);`);
  const r = cli(ep, '--frame', '1920x1080', '--mode', 'section', '--skin', SKIN);
  assert.equal(r.status, 0, r.stderr);
  const out = JSON.parse(fs.readFileSync(path.join(ep, 'build', 'jobs.json'), 'utf8'));
  assert.deepEqual(Object.keys(out).sort(), ['cams', 'dur', 'frame', 'jobs', 'mode', 'skin']);
  assert.deepEqual(out.frame, { w: 1920, h: 1080 });
  assert.equal(out.mode, 'section');
  assert.equal(out.skin.max_groups, 4);
  assert.equal(out.skin.board, '#0E0F12');
  assert.deepEqual(out.jobs.map((j) => j.id), ['box', 'hello']);
  assert.equal(out.dur, 9);
  assert.match(r.stdout, /2 jobs/);
});

test('CLI: logo size comes from the file itself (PNG header, SVG viewBox)', () => {
  const png = Buffer.alloc(24);
  Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]).copy(png);
  png.writeUInt32BE(13, 8); png.write('IHDR', 12, 'ascii'); png.writeUInt32BE(400, 16); png.writeUInt32BE(100, 20);
  const ep = episode(`S.logo('assets/a.png', 0, 0, 50, 1); S.logo('assets/b.svg', 0, 100, 50, 3);`, {
    'assets/a.png': png, 'assets/b.svg': '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 30 60"></svg>' });
  const r = cli(ep, '--frame', '1920x1080', '--mode', 'section', '--skin', SKIN);
  assert.equal(r.status, 0, r.stderr);
  const out = JSON.parse(fs.readFileSync(path.join(ep, 'build', 'jobs.json'), 'utf8'));
  assert.deepEqual(out.jobs.find((j) => j.id === 'a').bbox, [0, 0, 200, 50], '400 x 100 at 50 high');
  assert.deepEqual(out.jobs.find((j) => j.id === 'b').bbox, [0, 100, 25, 150], '30 x 60 at 50 high');
});

test('CLI: a scene error exits 1 and states cause plus fix on stderr', () => {
  const ep = episode(`S.art('box', {x: 0, y: 0}); S.draw('box', T('frigate'), 3);`);
  const r = cli(ep, '--frame', '1920x1080', '--mode', 'full', '--skin', SKIN);
  assert.equal(r.status, 1);
  assert.match(r.stderr, /the word "frigate" never occurs in the narration/);
  assert.match(r.stderr, /Fix:/);
  assert.equal(fs.existsSync(path.join(ep, 'build', 'jobs.json')), false, 'no half-written jobs.json');
});

test('CLI: bad arguments say what to pass', () => {
  const ep = episode('');
  assert.match(cli(ep, '--frame', 'wide', '--mode', 'full', '--skin', SKIN).stderr, /--frame must look like 1920x1080/);
  assert.match(cli(ep, '--frame', '1920x1080', '--mode', 'film', '--skin', SKIN).stderr, /--mode must be full or section/);
  assert.match(cli(ep, '--frame', '1920x1080', '--mode', 'full').stderr, /--skin <path to a skin json>/);
  assert.match(cli(ep, '--frame', '1920x1080', '--mode', 'full', '--skin', '/nope/skin.json').stderr, /cannot read skin/);
  assert.match(cli('/nope/ep', '--frame', '1920x1080', '--mode', 'full', '--skin', SKIN).stderr, /no scene\.js in/);
});

test('the skin file of each real channel loads and compiles', () => {
  for (const slug of ['cream', 'chalkboard', 'example']) {
    assert.doesNotThrow(() => build(HEALTHY, { skin: skin(slug) }), slug);
  }
});

// ---- other homes ------------------------------------------------------------------------------------------------

test('the same input gives the same bytes: marks wobble by id, never at random', () => {
  const scene = `${HEALTHY}\nS.ring('r', 700, 700, 90, 60); S.draw('r', 4.5, 5);`;
  assert.equal(JSON.stringify(build(scene)), JSON.stringify(build(scene)));
});

test('both files load as plain browser scripts: no require, no module, no DOM', () => {
  const read = (f) => fs.readFileSync(path.join(ENGINE, 'js', f), 'utf8');
  const page = vm.createContext({});                       // a bare global: nothing a browser page would not have
  vm.runInContext(read('timeline.js'), page, { filename: 'timeline.js' });
  vm.runInContext(read('checks.js'), page, { filename: 'checks.js' });
  assert.equal(typeof page.WBTimeline.compile, 'function');
  assert.equal(typeof page.WBChecks.check, 'function');
  const opts = { words: WORDS, drawings: DRAWINGS, labels: LABELS, logos: { 'frigate.png': { w: 200, h: 100 } },
    frame: { w: 1920, h: 1080 }, mode: 'full', skin: skin('cream') };
  const compiled = page.WBTimeline.compile(HEALTHY, opts);
  assert.equal(JSON.stringify(compiled), JSON.stringify(tl.compile(HEALTHY, opts)), 'the browser path compiles to the same list as Node');
  assert.deepEqual(JSON.parse(JSON.stringify(page.WBChecks.check(compiled))), { errors: [], warnings: [] });
  assert.throws(() => page.WBTimeline.compile('document.title', opts), /scene\.js/, 'the browser path hides the page from a scene too');
  assert.throws(() => page.WBTimeline.compile("T('frigate')", opts), /the word "frigate" never occurs in the narration/);
});

test('a traced stroke with no points is refused, not turned into an infinite box', () => {
  const drawings = { box: { ...DRAWINGS.box, strokes: [[]] } };
  assert.throws(() => build(`S.art('box', {x: 0, y: 0});`, { drawings }), /has no strokes or no size/);
});

// ---------------------------------------------------------------- one pen-time model

const hopper = traced('hopper', 1000, 100, [[[0, 10], [100, 10]], [[500, 10], [600, 10]], [[605, 10], [700, 10]]]);

test('tips follow the real pen: hops take time, and a tip during a hop is between the strokes', () => {
  const c = build("S.art('hopper', {x: 0, y: 0}); S.draw('hopper', 1, 2);", { drawings: { hopper } });
  const j = job(c, 'hopper');
  const plan = tl.penPlan(hopper.strokes.map(tl.pathOf), 1, 1, 2);
  for (const [t, x, y] of j.tips) {
    const p = tl.penAt(plan, t);
    assert.ok(Math.abs(p.x - x) < 0.01 && Math.abs(p.y - y) < 0.01, `at ${t}`);
  }
  assert.equal(j.tips[0][1], 0);
  assert.equal(j.tips[j.tips.length - 1][1], 700);
});

test('a lift has a minimum time, and stroke ends close together join with no lift', () => {
  const c = build("S.art('hopper', {x: 0, y: 0}); S.draw('hopper', 1, 2);", { drawings: { hopper } });
  const j = job(c, 'hopper');
  assert.ok(Math.abs(j.hop_time - 400 / 6000) < 1e-3, 'one 400 px lift, the 5 px gap is joined');
  const near = traced('near', 200, 100, [[[0, 10], [50, 10]], [[70, 10], [120, 10]]]);
  const n = job(build("S.art('near', {x: 0, y: 0}); S.draw('near', 1, 2);", { drawings: { near } }), 'near');
  assert.ok(Math.abs(n.hop_time - 0.04) < 1e-3, 'a 20 px lift still takes 40 ms');
});

test('natural pace keeps the pen at the natural speed and adds the lifts on top', () => {
  const j = job(build("S.art('hopper', {x: 0, y: 0, scale: 10}); S.then('hopper');", { drawings: { hopper } }), 'hopper');
  const v = j.pts_len / (j.t1 - j.t0 - j.hop_time);
  assert.ok(Math.abs(v - tl.NATURAL_SPEED) < 3, `pen runs at ${v}`);
});

test('placed things have no pen time', () => {
  const c = build("S.logo('frigate.png', 10, 10, 100, 1); S.subscribe(2);");
  for (const j of c.jobs) assert.equal(j.hop_time, 0);
});

test('dur, when given, replaces the last word plus S.hold', () => {
  const scene = "S.hold(9); S.art('box', {cx: 500, cy: 400, w: 200}); S.draw('box', 1, 2);";
  assert.equal(build(scene).dur, WORDS[WORDS.length - 1].t1 + 9);
  assert.equal(tl.compile(scene, { words: WORDS, drawings: DRAWINGS, labels: LABELS, logos: {}, frame: { w: 1920, h: 1080 }, mode: 'section', skin: skin('cream'), dur: 7.5 }).dur, 7.5);
  assert.throws(() => tl.compile(scene, { words: WORDS, drawings: DRAWINGS, labels: LABELS, logos: {}, frame: { w: 1920, h: 1080 }, mode: 'section', skin: skin('cream'), dur: NaN }), /dur must be seconds/);
});

test('camera curves start at 0, land on 1, and in and out lean opposite ways', () => {
  const at = (ease, t) => tl.camAt(build(`S.cam(0, 2960, 540, 1, 2, '${ease}');`).cams, t).x;
  for (const ease of ['inOut', 'linear', 'in', 'out']) {
    assert.equal(at(ease, 0), 960, `${ease} starts where it was`);
    assert.equal(at(ease, 2), 2960, `${ease} lands exactly`);
    assert.equal(at(ease, 5), 2960, `${ease} stays`);
  }
  assert.ok(at('in', 0.5) < at('linear', 0.5) && at('out', 0.5) > at('linear', 0.5));
});

test('board to screen: the view centre lands mid-frame and scale spreads around it', () => {
  const v = tl.boardToScreen({ x: 3360, y: 540, s: 0.5 }, 1920, 1080);
  assert.deepEqual([v.scale * 3360 + v.dx, v.scale * 540 + v.dy], [960, 540]);
  assert.deepEqual([v.scale * 3460 + v.dx, v.scale * 640 + v.dy], [1010, 590]);
});

test('the word key matches the Python one on case, punctuation and accents', () => {
  assert.equal(tl.wordKey("Don't"), 'dont');
  assert.equal(tl.wordKey('CAMERA,'), 'camera');
  assert.equal(tl.wordKey('café—3'), 'café3');
  assert.equal(tl.wordKey('…'), '');
});

test('placing a logo twice says to use {id}, placing art twice says to use {from}', () => {
  const logos = { 'a.png': { w: 100, h: 100 } };
  assert.throws(() => build(`S.logo('a.png', 100, 100, 50, 1); S.logo('a.png', 400, 100, 50, 2);`, { logos }), /already on the board.*\{id: /);
  assert.throws(() => build(`S.art('box', {cx: 100, cy: 100, w: 100}); S.art('box', {cx: 400, cy: 100, w: 100});`), /already on the board.*\{from\}/);
});

// ---------------------------------------------------------------- the pen model's behaviour

test('a job ends exactly at t1 on its last ink point, and ink runs at one speed', () => {
  const paths = hopper.strokes.map(tl.pathOf);
  const plan = tl.penPlan(paths, 1, 1, 2);
  const end = tl.penAt(plan, 2);
  assert.deepEqual([end.x, end.y, end.d, end.lift], [700, 10, 295, 0]);
  const inkTime = 1 - plan.hop_time;
  for (const { t0: a, t1: b } of plan.segs.filter((s) => !s.up && s.t1 > s.t0)) {
    const da = tl.penAt(plan, a + 1e-6).d, db = tl.penAt(plan, b - 1e-6).d;
    assert.ok(Math.abs((db - da) / (b - a) - 295 / inkTime) < 1, 'every touch of the pen inks at the job speed');
  }
});

test('a lift moves smoothly: no jump in x, y or lift between 30 fps frames, and it rises and lands', () => {
  const far = traced('far', 1600, 100, [[[0, 10], [100, 10]], [[1500, 10], [1600, 10]]]);
  const plan = tl.penPlan(far.strokes.map(tl.pathOf), 1, 0, 3);
  const [up] = plan.segs.filter((s) => s.up);
  assert.ok(up && up.t1 - up.t0 > 0.2, 'a 1400 px lift at 6000 px/s takes about a quarter second');
  const fine = [];
  for (let t = up.t0; t <= up.t1; t += 0.002) fine.push(tl.penAt(plan, t));
  const steps = fine.slice(1).map((p, i) => Math.abs(p.x - fine[i].x));
  const lifts = fine.slice(1).map((p, i) => Math.abs(p.lift - fine[i].lift));
  assert.ok(Math.max(...steps) < 30 && Math.max(...lifts) < 0.05, 'continuous at 500 samples a second');
  const frames = [];
  for (let t = up.t0; t <= up.t1 + 1e-9; t += 1 / 30) frames.push(tl.penAt(plan, t).lift);
  assert.ok(frames.slice(1).every((l, i) => Math.abs(l - frames[i]) <= 0.27), 'and at 30 fps the height never leaps');
  assert.ok(steps[0] < steps[Math.floor(steps.length / 2)] / 4, 'eases out of the start');
  assert.ok(steps[steps.length - 1] < steps[Math.floor(steps.length / 2)] / 4, 'and into the landing');
  assert.ok(Math.max(...fine.map((p) => p.lift)) > 0.55 && fine[0].lift < 0.01 && fine[fine.length - 1].lift < 0.01, 'it rises and lands');
  const quick = tl.penPlan(traced('q', 400, 100, [[[0, 10], [10, 10]], [[300, 10], [310, 10]]]).strokes.map(tl.pathOf), 1, 0, 1);
  const hop = quick.segs.find((s) => s.up);
  assert.ok(hop.peak < 0.2, `a 50 ms hop barely leaves the paper: ${hop.peak}`);
});

test('lifts are squeezed only when they would take more than their share of a short job', () => {
  const scattered = traced('sc', 4000, 100, Array.from({ length: 10 }, (_, i) => [[i * 400, 10], [i * 400 + 50, 10]]));
  const paths = scattered.strokes.map(tl.pathOf);
  const roomy = tl.penPlan(paths, 1, 0, 10), tight = tl.penPlan(paths, 1, 0, 0.5);
  assert.ok(Math.abs(roomy.hop_time - roomy.hop_wanted) < 1e-9, 'given time, every lift is unhurried');
  assert.ok(Math.abs(tight.hop_time - tl.HOP_SHARE * 0.5) < 1e-9 && tight.hop_time < tight.hop_wanted);
  assert.ok(Math.abs(tl.spanFor(500, roomy.hop_wanted, 2000) - Math.min(0.25 + roomy.hop_wanted, 0.25 / (1 - tl.HOP_SHARE))) < 1e-12);
});

test('tips sample the job evenly, at least three times, never more than TIP_DT apart', () => {
  const plan = tl.penPlan(hopper.strokes.map(tl.pathOf), 1, 1, 2.05);
  const tips = tl.tipsOf(plan, 1, 0, 0, 1, 2.05);
  const gaps = tips.slice(1).map((p, i) => p[0] - tips[i][0]);
  assert.ok(gaps.every((g) => Math.abs(g - gaps[0]) < 1e-9 && g <= tl.TIP_DT + 1e-9));
  assert.equal(tl.tipsOf(plan, 1, 0, 0, 1, 1.01).length, 3);
});

test('marks start and end exactly where asked and wobble only by id', () => {
  const c = build(`S.line('l1', [100, 100], [900, 140]); S.line('l2', [100, 100], [900, 140]); S.arrow('a', [100, 300], [700, 300], {bend: 0.1});
    S.draw('l1', 1, 2); S.draw('l2', 2, 3); S.draw('a', 3, 4);`);
  const l1 = job(c, 'l1').strokes[0], l2 = job(c, 'l2').strokes[0];
  assert.deepEqual([l1[0], l1[l1.length - 1]], [[100, 100], [900, 140]]);
  assert.notDeepEqual(l1, l2, 'two ids, two different hands');
  assert.ok(l1.some((p, i) => i > 0 && i < l1.length - 1 && Math.abs(p[1] - (100 + 40 * (p[0] - 100) / 800)) > 0.3), 'it is not ruled');
  const [shaft, head] = job(c, 'a').strokes;
  assert.deepEqual([shaft[0], shaft[shaft.length - 1]], [[100, 300], [700, 300]], 'the shaft is drawn first, from p0 to p1');
  assert.ok(head.some((p) => p[0] === 700 && p[1] === 300), 'then the head, through the point');
  const barbs = [head[0], head[head.length - 1]].map((p) => Math.hypot(p[0] - 700, p[1] - 300));
  assert.ok(barbs.every((b) => b >= 20 && b <= 70), `head size bounded: ${barbs}`);
  assert.ok(head[0][0] < 700 && head[head.length - 1][0] < 700 && (head[0][1] - 300) * (head[head.length - 1][1] - 300) < 0, 'two barbs, one each side, behind the point');
});

// ---- the three shaped marks: same id, same line; where they start and end; how big they get

const ids = (n, p) => Array.from({ length: n }, (_, i) => `${p}${i}`);
const turnAbout = (pts, cx, cy) => {                     // signed angle swept round (cx, cy), + is clockwise on screen
  let turn = 0;
  for (let i = 1; i < pts.length; i++) {
    const da = Math.atan2(pts[i][1] - cy, pts[i][0] - cx) - Math.atan2(pts[i - 1][1] - cy, pts[i - 1][0] - cx);
    turn += Math.atan2(Math.sin(da), Math.cos(da));
  }
  return turn;
};
const worstTurn = (pts) => {                             // the sharpest change of heading between two segments
  let worst = 0;
  for (let i = 2; i < pts.length; i++) {
    const a = Math.atan2(pts[i - 1][1] - pts[i - 2][1], pts[i - 1][0] - pts[i - 2][0]);
    const b = Math.atan2(pts[i][1] - pts[i - 1][1], pts[i][0] - pts[i - 1][0]);
    worst = Math.max(worst, Math.abs(Math.atan2(Math.sin(b - a), Math.cos(b - a))));
  }
  return worst;
};
const polyLen = (p) => p.slice(1).reduce((a, q, i) => a + Math.hypot(q[0] - p[i][0], q[1] - p[i][1]), 0);
const markOf = (verb, id, args) => job(build(`S.${verb}('${id}', ${args}); S.draw('${id}', 1, 2);`), id);

test('marks repeat exactly for the same id and differ between ids', () => {
  for (const [verb, args] of [['tick', '500, 500, 80'], ['ring', '500, 500, 100, 60'], ['drop', '500, 500, 120']]) {
    assert.deepEqual(markOf(verb, 'same', args).strokes, markOf(verb, 'same', args).strokes, `${verb}: a rebuild draws the same line`);
    assert.notDeepEqual(markOf(verb, 'one', args).strokes, markOf(verb, 'two', args).strokes, `${verb}: another id, another hand`);
  }
});

test('a tick is one stroke: a short arm down into a valley left of centre, then a long arm up past its start', () => {
  for (const id of ids(30, 'tk')) {
    const j = markOf('tick', id, '500, 500, 80, {w: 10}');
    assert.equal(j.strokes.length, 1);
    const p = j.strokes[0], start = p[0], end = p[p.length - 1];
    const v = p.reduce((low, q) => (q[1] > low[1] ? q : low), p[0]);
    assert.ok(v[0] < 500 && v[1] > 500, `${id}: the valley is low and left (${v})`);
    assert.ok(start[0] < v[0] && start[1] < v[1], `${id}: it starts up-left of the valley`);
    assert.ok(end[0] > v[0] && end[1] < start[1] && end[0] === Math.max(...p.map((q) => q[0])), `${id}: it ends highest-right`);
    const shortArm = Math.hypot(v[0] - start[0], v[1] - start[1]), longArm = Math.hypot(end[0] - v[0], end[1] - v[1]);
    assert.ok(longArm > 2 * shortArm && longArm < 3.5 * shortArm, `${id}: arms ${shortArm.toFixed(1)} and ${longArm.toFixed(1)}`);
    const [x0, y0, x1, y1] = j.bbox;
    assert.ok(x0 >= 455 && x1 <= 545 && y0 >= 455 && y1 <= 545, `${id}: inside its size, pen included: ${j.bbox}`);
    assert.ok(Math.abs((x0 + x1) / 2 - 500) < 6 && Math.abs((y0 + y1) / 2 - 500) < 6, `${id}: centred on the point`);
  }
});

test('a ring goes round once clockwise from the upper right, runs on a tenth of a loop beside its start, and stays its size', () => {
  for (const id of ids(60, 'rg')) {
    const j = markOf('ring', id, '500, 500, 100, 60');
    assert.equal(j.strokes.length, 1);
    const p = j.strokes[0];
    assert.ok(p[0][0] > 500 && p[0][1] < 500, `${id}: it sets down on the upper right (${p[0]})`);
    assert.ok(turnAbout(p, 500, 500) > 2 * Math.PI, `${id}: once round, clockwise, and on`);
    let k = 1;                                         // the first point past one full turn
    for (let acc = 0; k < p.length; k++) {
      const da = Math.atan2(p[k][1] - 500, p[k][0] - 500) - Math.atan2(p[k - 1][1] - 500, p[k - 1][0] - 500);
      acc += Math.atan2(Math.sin(da), Math.cos(da));
      if (acc > 2 * Math.PI) break;
    }
    const runOn = p.slice(k), opening = p.slice(0, p.length - k + 3);
    const share = polyLen(p.slice(k - 1)) / polyLen(p.slice(0, k));
    assert.ok(share > 0.05 && share < 0.19, `${id}: runs on ${(share * 100).toFixed(1)}% of a loop past its start`);
    const apart = Math.min(...runOn.map((q) => Math.min(...opening.map((r) => Math.hypot(q[0] - r[0], q[1] - r[1])))));
    assert.ok(apart > 1.5, `${id}: the run-on lies beside the start, not on it (${apart.toFixed(2)} px)`);
    assert.ok(p.every((q) => Math.hypot((q[0] - 500) / 112, (q[1] - 500) / 72) <= 1.08), `${id}: no wider than the ellipse plus its drift`);
    assert.ok(p.every((q) => Math.hypot((q[0] - 500) / 100, (q[1] - 500) / 60) >= 0.85), `${id}: and never caved in`);
    assert.ok(worstTurn(p) < 0.45, `${id}: smooth, not jagged (worst turn ${worstTurn(p).toFixed(2)} rad)`);
  }
});

test('a drop is one closed stroke, point up: it starts and ends on the point and hangs size px below it', () => {
  for (const id of ids(30, 'dp')) {
    const j = markOf('drop', id, '900, 500, 120');
    assert.equal(j.strokes.length, 1);
    const p = j.strokes[0];
    assert.deepEqual(p[0], [900, 440], `${id}: starts on the point`);
    assert.deepEqual(p[p.length - 1], [900, 440], `${id}: and closes on it`);
    const ys = p.map((q) => q[1]), xs = p.map((q) => q[0]);
    assert.ok(Math.abs(Math.max(...ys) - 560) < 4 && Math.min(...ys) >= 437, `${id}: ${Math.min(...ys)}..${Math.max(...ys)} tall`);
    const width = Math.max(...xs) - Math.min(...xs);
    assert.ok(width > 0.5 * 120 && width < 0.72 * 120, `${id}: ${width.toFixed(1)} px across`);
    const widest = p.reduce((w, q) => (Math.abs(q[0] - 900) > Math.abs(w[0] - 900) ? q : w), p[0]);
    assert.ok(widest[1] > 500, `${id}: widest below the middle, a round end under a point`);
    assert.ok(p.slice(1, Math.floor(p.length / 2) - 2).every((q) => q[0] >= 899), `${id}: down the right side first`);
  }
});

// ---------------------------------------------------------------- S.then leaves the hand time to travel

test('S.then: the gap before a chained job grows with the hand\'s distance, at HAND_SPEED, never under the asked gap', () => {
  assert.ok(tl.HAND_SPEED >= 1200 && tl.HAND_SPEED <= 3000, `a believable hand speed: ${tl.HAND_SPEED} px/s`);
  // each box starts and ends at its top-left corner, so the trip is from one corner to the next
  const gapTo = (x, o = '', frame) => {
    const c = build(`S.art('a', {from: 'box', x: 0, y: 0}); S.art('b', {from: 'box', x: ${x}, y: 0});
      S.draw('a', 1, 2); S.then('b'${o});`, frame ? { frame } : {});
    return job(c, 'b').t0 - 2;
  };
  assert.ok(Math.abs(gapTo(100) - tl.GAP) < 1e-9, 'a short trip keeps the default beat');
  assert.ok(Math.abs(gapTo(1200) - 1200 / tl.HAND_SPEED) < 1e-6, `1200 px: ${gapTo(1200)}`);
  assert.ok(gapTo(1800) > gapTo(1200) && gapTo(1200) > gapTo(600), 'further is later');
  assert.ok(Math.abs(gapTo(1200, ", {gap: 1}") - 1) < 1e-9, 'an asked gap longer than the trip stands');
  assert.ok(Math.abs(gapTo(1200, ", {gap: 0}") - 1200 / tl.HAND_SPEED) < 1e-6, 'a shorter one is a floor, not a jump');
  const narrow = gapTo(1200, '', { w: 1080, h: 1920 });
  assert.ok(Math.abs(narrow - 1200 / (tl.HAND_SPEED * 1080 / 1920)) < 1e-6, 'the speed scales with the frame width, as the hand does');
});
