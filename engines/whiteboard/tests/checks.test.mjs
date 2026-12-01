import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { tl, ck, build, skin, ENGINE, HEALTHY, DRAWINGS, traced } from './helpers.mjs';

const run = (scene, o) => ck.check(build(scene, o));
const errs = (r, rule) => r.errors.filter((e) => e.rule === rule);
const warns = (r, rule) => r.warnings.filter((e) => e.rule === rule);
const count = (r, rule) => errs(r, rule).length + warns(r, rule).length;

// A full-film scene around `body`: 6 s of hold and the subscribe logo, so only the rule under test can fire.
const full = (body, { hold = 6, subscribe = true } = {}) =>
  `S.hold(${hold});\n${body}\n${subscribe ? 'S.subscribe(T.end());' : ''}`;
const VERTICAL = { w: 1080, h: 1920 };

test('a healthy full film has no errors and no warnings', () => {
  assert.deepEqual(run(HEALTHY), { errors: [], warnings: [] });
});

test('check results carry rule, time and a fix', () => {
  const r = run(full(`S.art('box', {cx: 500, cy: 400, w: 200}); S.draw('box', 0, 1);`));
  const e = errs(r, 'frame-0')[0];
  assert.deepEqual(Object.keys(e).sort(), ['msg', 'rule', 't']);
  assert.equal(e.t, 0);
  assert.match(e.msg, /Fix:/);
});

test('overlap errors unless overlapOK', () => {
  const two = (extra = '', second = 2.25) => full(`
    S.art('box', {cx: 500, cy: 400, w: 200});
    S.text('hello', {cx: 1200, cy: 400, size: 90});
    S.draw('box', 1.25, 2.75);
    S.draw('hello', ${second}, ${second + 1.25});
    ${extra}`);
  const r = run(two());
  assert.equal(errs(r, 'pen-overlap').length, 1);
  assert.match(errs(r, 'pen-overlap')[0].msg, /"hello" begins at 2\.25 s while "box" is still being drawn \(it runs to 2\.75 s\): 0\.50 s .*Fix:.*T\('word'\) \+ 0\.50.*S\.overlapOK\('box', 'hello'\)/s);
  assert.equal(errs(r, 'pen-overlap')[0].t, 2.25);
  assert.equal(count(run(two("S.overlapOK('box', 'hello');")), 'pen-overlap'), 0, 'a pair is allowed');
  assert.equal(count(run(two("S.overlapOK('hello');")), 'pen-overlap'), 0, 'one id may overlap anything');
  assert.equal(count(run(two('', 2.75)), 'pen-overlap'), 0, 'jobs that touch end to start are fine');
});

test('pen speed warns at 3600, errors at 6000', () => {
  // 900 px of pen in a quarter second is exactly 3600 px/s; 1500 px in a quarter second is exactly 6000
  const speed = (from) => run(full(`S.art('b', {from: '${from}', x: 100, y: 400}); S.draw('b', 1.25, 1.5);`));
  let r = speed('bar900');
  assert.equal(count(r, 'pen-speed'), 0, 'at the limit is fine');
  r = speed('bar901');
  assert.equal(warns(r, 'pen-speed').length, 1);
  assert.equal(errs(r, 'pen-speed').length, 0);
  assert.match(warns(r, 'pen-speed')[0].msg, /"b" lays ink at 3604 px\/s.*3600.*Fix:/s);
  r = speed('bar1500');
  assert.equal(warns(r, 'pen-speed').length, 1, 'exactly 6000 is still only a warning');
  assert.equal(errs(r, 'pen-speed').length, 0);
  r = speed('bar1501');
  assert.equal(errs(r, 'pen-speed').length, 1, 'over 6000 fails the build');
  assert.equal(warns(r, 'pen-speed').length, 0, 'one finding per job, the worse one');
  assert.match(errs(r, 'pen-speed')[0].msg, /6004 px\/s.*6000.*Fix: it needs [\d.]+ s longer/s);
  assert.equal(errs(r, 'pen-speed')[0].t, 1.25);
});

test('pen speed is in board px: the same drawing shown bigger draws faster', () => {
  // the 400 px box shown 800 wide is 3200 px of pen; in half a second that is 6400 px/s
  const r = run(full(`S.art('b', {from: 'box', x: 100, y: 100, w: 800}); S.draw('b', 1.25, 1.75);`));
  assert.equal(errs(r, 'pen-speed').length, 1);
  assert.match(errs(r, 'pen-speed')[0].msg, /6400 px\/s/);
});

test('pen off-frame errors', () => {
  const at = (cx, cam = '') => run(full(`${cam} S.art('box', {cx: ${cx}, cy: 400, w: 200}); S.draw('box', 1.25, 2.75);`));
  assert.equal(count(at(500), 'pen-off-frame'), 0);
  let r = at(2600);
  assert.equal(errs(r, 'pen-off-frame').length, 1);
  assert.match(errs(r, 'pen-off-frame')[0].msg, /"box": at \d\.\d\d s the pen is drawing outside the picture.*Fix:.*camera/s);
  r = at(2600, 'S.cam(0.25, 2600, 540, 1, 0.5);');
  assert.equal(count(r, 'pen-off-frame'), 0, 'the camera got there first');
  r = at(2600, 'S.cam(2.0, 2600, 540, 1, 0.5);');
  assert.equal(errs(r, 'pen-off-frame').length, 1, 'a camera that arrives mid-stroke leaves the pen off-frame at the start');
  assert.ok(errs(r, 'pen-off-frame')[0].t >= 1.25 && errs(r, 'pen-off-frame')[0].t < 2.0);
});

test('drawing cut by edge errors', () => {
  const at = (cx, cam = '') => run(full(`${cam} S.art('box', {cx: ${cx}, cy: 400, w: 200}); S.draw('box', 1.25, 2.75);`));
  assert.equal(count(at(1820), 'cut-by-edge'), 0, 'flush with the right edge (x 1920) is whole');
  const r = at(1900);
  assert.equal(errs(r, 'cut-by-edge').length, 1);
  assert.match(errs(r, 'cut-by-edge')[0].msg, /"box" does not fit in the picture when its pen lifts at 2\.75 s: on screen it spans x 1800\.\.2000.*80 px past the right edge.*Fix:/s);
  assert.equal(errs(r, 'cut-by-edge')[0].t, 2.75);
  assert.equal(count(at(1900, 'S.cam(0, 1100, 540, 1, 0.5);'), 'cut-by-edge'), 0, 'the camera moved over: whole again');
  assert.equal(count(at(40), 'cut-by-edge'), 1, 'any edge');
});

test('the camera at the finish decides what is cut', () => {
  // whole while it is drawn, then the camera leaves before the pen lifts
  const r = run(full(`S.art('box', {cx: 500, cy: 400, w: 200}); S.draw('box', 1.25, 2.75); S.cam(2.5, 5000, 540, 1, 0.125);`));
  assert.equal(errs(r, 'cut-by-edge').length, 1);
});

test('text warns at 40, errors at 26 px', () => {
  const text = (size, scale = 1) => run(full(`S.view(960, 540, ${scale}); S.text('hello', {cx: 960, cy: 540, size: ${size}}); S.draw('hello', 1.25, 2.25);`));
  let r = text(40);
  assert.equal(count(r, 'small-text'), 0, '40 px is enough');
  r = text(39);
  assert.equal(warns(r, 'small-text').length, 1);
  assert.equal(errs(r, 'small-text').length, 0);
  assert.match(warns(r, 'small-text')[0].msg, /"hello" is written at 39 px on screen.*40.*Fix:/s);
  r = text(26);
  assert.equal(warns(r, 'small-text').length, 1, '26 px is the last size that only warns');
  assert.equal(errs(r, 'small-text').length, 0);
  r = text(25);
  assert.equal(errs(r, 'small-text').length, 1);
  assert.equal(warns(r, 'small-text').length, 0);
  assert.match(errs(r, 'small-text')[0].msg, /25 px.*26.*Fix:/s);
});

test('text size is in frame px, so the camera scale counts', () => {
  const text = (size, scale) => run(full(`S.view(960, 540, ${scale}); S.text('hello', {cx: 960, cy: 540, size: ${size}}); S.draw('hello', 1.25, 2.25);`));
  assert.equal(count(text(80, 0.5), 'small-text'), 0, '80 board px at half scale is 40 on screen');
  assert.equal(warns(text(60, 0.5), 'small-text').length, 1, '60 at half scale is 30');
  assert.equal(errs(text(40, 0.5), 'small-text').length, 1, '40 at half scale is 20');
  assert.equal(count(text(20, 2), 'small-text'), 0, 'zoomed in, 20 board px is 40 on screen');
});

test('text size uses the smallest scale while it is being written', () => {
  // the pen starts a 60 px word at scale 1 and the camera pulls back to 0.5 while it is still writing
  const r = run(full(`S.text('hello', {cx: 960, cy: 540, size: 60}); S.draw('hello', 1.25, 3.25); S.cam(1.25, 960, 540, 0.5, 2, 'linear');`));
  assert.equal(warns(r, 'small-text').length, 1);
  assert.match(warns(r, 'small-text')[0].msg, /30 px/);
});

test('a final view that shrinks every label below the small-text error size warns', () => {
  const pulled = (scale) => run(full(`S.text('hello', {cx: 960, cy: 540, size: 100}); S.draw('hello', 1.25, 2.25); S.cam(3, 960, 540, ${scale}, 1);`));
  const r = pulled(0.2);
  assert.equal(warns(r, 'final-view-text').length, 1, '100 px at 0.2 is 20 on screen');
  assert.match(warns(r, 'final-view-text')[0].msg, /20 px.*26.*Fix:/s);
  assert.equal(count(pulled(0.26), 'final-view-text'), 0, '26 px is the last size that passes');
  assert.equal(count(pulled(0.25), 'final-view-text'), 1, '25 px is under it');
});

test('the final view is judged on its largest label, and only labels in view count', () => {
  const big = run(full(`S.text('a', {from: 'hello', cx: 500, cy: 300, size: 30}); S.text('b', {from: 'hello', cx: 1300, cy: 800, size: 300}); S.draw('a', 1.25, 2); S.draw('b', 2.1, 3.1); S.cam(3.2, 960, 540, 0.5, 1);`));
  assert.equal(count(big, 'final-view-text'), 0, 'the 150 px word reads, so the view reads');
  const away = run(full(`S.text('hello', {cx: 960, cy: 540, size: 100}); S.draw('hello', 1.25, 2.25); S.cam(3, 50000, 540, 0.2, 1);`));
  assert.equal(count(away, 'final-view-text'), 0, 'no label in view: nothing to read, nothing to warn about');
});

test('text collision errors', () => {
  const two = (cx2, extra = '') => full(`
    S.text('h1', {from: 'hello', cx: 600, cy: 400, size: 90});
    S.text('h2', {from: 'hello', cx: ${cx2}, cy: 400, size: 90});
    S.draw('h1', 1.25, 2.25); S.draw('h2', 2.5, 3.5);
    ${extra}`);
  const r = run(two(800));
  assert.equal(errs(r, 'text-collision').length, 1);
  assert.match(errs(r, 'text-collision')[0].msg, /"h2" overlaps "h1".*Fix:.*S\.overlapOK\('h1', 'h2'\)/s);
  assert.equal(errs(r, 'text-collision')[0].t, 2.5, 'at the moment the second one is written');
  assert.equal(count(run(two(1200)), 'text-collision'), 0, 'apart is fine');
  assert.equal(count(run(two(800, "S.overlapOK('h1', 'h2');")), 'text-collision'), 0, 'unless allowed');

  const art = (extra = '') => full(`
    S.art('box', {cx: 600, cy: 400, w: 200});
    S.text('h1', {from: 'hello', cx: 600, cy: 400, size: 90});
    S.draw('box', 1.25, 2.25); S.draw('h1', 2.5, 3.5);
    ${extra}`);
  assert.equal(errs(run(art()), 'text-collision').length, 1, 'a label on top of art');
  assert.equal(count(run(art("S.overlapOK('box', 'h1');")), 'text-collision'), 0);
});

test('only labels collide: art on art and a label under an arrow are fine, and the ink box counts, not the image margin', () => {
  const r = run(full(`
    S.art('a', {from: 'box', cx: 600, cy: 400, w: 200}); S.art('b', {from: 'box', cx: 700, cy: 400, w: 200});
    S.text('h1', {from: 'hello', cx: 1300, cy: 400, size: 90});
    S.arrow('ar', [1100, 400], [1500, 400]);
    S.draw('a', 1.25, 2.25); S.draw('b', 2.5, 3.5); S.draw('h1', 3.75, 4.75); S.draw('ar', 5, 5.5);`));
  assert.equal(count(r, 'text-collision'), 0);
  // the image rectangles overlap by 20 px (each label image is 450 wide, ink inset 15) but the ink has a 10 px gap
  const margins = run(full(`
    S.text('h1', {from: 'hello', cx: 600, cy: 400, size: 90}); S.text('h2', {from: 'hello', cx: 1030, cy: 400, size: 90});
    S.draw('h1', 1.25, 2.25); S.draw('h2', 2.5, 3.5);`));
  assert.equal(count(margins, 'text-collision'), 0, 'ink 390..810 and 820..1240');
  const logo = run(full(`
    S.logo('frigate.png', 400, 330, 150, 1.25);
    S.text('h1', {from: 'hello', cx: 600, cy: 400, size: 90}); S.draw('h1', 2.5, 3.5);`));
  assert.equal(errs(logo, 'text-collision').length, 1, 'a real logo is treated as art');
});

test("a logo's plate counts as part of the logo for collisions", () => {
  // the label's ink ends at x 810; the logo starts at 815, and its 18 px plate reaches back to 797
  const at = (opts) => run(full(`
    S.logo('frigate.png', 815, 330, 150, 1.25${opts});
    S.text('h1', {from: 'hello', cx: 600, cy: 400, size: 90}); S.draw('h1', 2.5, 3.5);`));
  assert.equal(count(at(''), 'text-collision'), 0, 'the bare logo clears the label');
  assert.equal(errs(at(", {plate: true}"), 'text-collision').length, 1, 'its plate does not');
});

test('frame 0 blank errors in full, not section', () => {
  const scene = (t0) => `S.art('box', {cx: 500, cy: 400, w: 200}); S.draw('box', ${t0}, 1.5);`;
  const r = run(full(scene(0)));
  assert.equal(errs(r, 'frame-0').length, 1);
  assert.match(errs(r, 'frame-0')[0].msg, /The film must open on a clean board, but.*"box" starts at 0\.00 s.*Fix:/s);
  const soon = run(full(scene(0.05)));
  assert.equal(errs(soon, 'frame-0').length, 0, 'ink after frame 0 leaves frame 0 clean');
  assert.equal(warns(soon, 'frame-0').length, 1, 'but the hand, kept off frame 0, cannot reach a stroke 0.05 s in');
  assert.match(warns(soon, 'frame-0')[0].msg, /"box" starts at 0\.05 s.*0\.3 s to come in.*0\.25 s of ink.*Fix:/s);
  assert.equal(count(run(full(scene(tl.HAND_ENTRY))), 'frame-0'), 0, 'from HAND_ENTRY on, the hand walks in ahead of the ink');
  assert.equal(count(run(scene(0.05), { mode: 'section' }), 'frame-0'), 0, 'a section starts on the host video, not on frame 0 of a film');
  assert.equal(count(run(scene(0), { mode: 'section' }), 'frame-0'), 0);
  assert.equal(errs(run(full(`S.logo('frigate.png', 100, 100, 100, 0);`)), 'frame-0').length, 1, 'a logo placed at 0 is on frame 0');
  const sub = run(`S.art('box', {cx: 500, cy: 400, w: 200}); S.draw('box', 1.25, 2.5); S.hold(6); S.subscribe(0);`);
  assert.equal(errs(sub, 'frame-0').length, 1, 'so is the subscribe element');
});

test('a job before the film starts is an error in either mode', () => {
  const scene = `S.art('box', {cx: 500, cy: 400, w: 200}); S.draw('box', T('so') - 0.6, 1.5);`;
  for (const mode of ['full', 'section']) {
    const r = run(full(scene), { mode });
    assert.equal(errs(r, 'before-start').length, 1, mode);
    assert.match(errs(r, 'before-start')[0].msg, /starts at -0\.20 s.*Fix:/s);
  }
});

test('a job that ends after the film is an error in either mode', () => {
  for (const mode of ['full', 'section']) {
    const r = run(`S.hold(0); S.art('box', {cx: 500, cy: 400, w: 200}); S.draw('box', 5, 7);`, { mode });
    assert.equal(errs(r, 'past-end').length, 1, mode);
    assert.match(errs(r, 'past-end')[0].msg, /ends at 7\.00 s but the film ends at 6\.50 s.*Fix:/s);
  }
});

test('final hold under 2.5s errors in full, not section', () => {
  const hold = (h, o) => run(full(`S.art('box', {cx: 500, cy: 400, w: 200}); S.draw('box', 5.0, T.end());`, { hold: h }), o);
  assert.equal(count(hold(2.5), 'final-hold'), 0, '2.5 s is enough');
  const r = hold(2.4);
  assert.equal(errs(r, 'final-hold').length, 1);
  assert.match(errs(r, 'final-hold')[0].msg, /final frame rests 2\.40 s.*2\.5 s.*Fix:.*S\.hold/s);
  assert.equal(errs(r, 'final-hold')[0].t, 6.5);
  assert.equal(count(hold(2.4, { mode: 'section' }), 'final-hold'), 0);
  assert.equal(count(hold(0, { mode: 'section' }), 'final-hold'), 0);
});

test('full film without subscribe on the final frames errors', () => {
  const film = (sub, hold = 6) => run(full(`S.art('box', {cx: 500, cy: 400, w: 200}); S.draw('box', 1.25, 2.5);`, { hold, subscribe: false }) + sub);
  let r = film('');
  assert.equal(errs(r, 'subscribe-end').length, 1);
  assert.match(errs(r, 'subscribe-end')[0].msg, /no like\/subscribe element on the final frames.*S\.subscribe.*Fix:/s);
  assert.equal(errs(r, 'subscribe-end')[0].t, 12.5, 'the error sits at the last frame');
  assert.equal(count(film('S.subscribe(T.end());'), 'subscribe-end'), 0, 'in the hold is right');
  assert.equal(count(film('S.subscribe(1.5);'), 'subscribe-end'), 0, 'earlier is fine, it stays to the end');
  r = film('S.subscribe(11.75);');
  assert.equal(errs(r, 'subscribe-end').length, 1, 'with under a second left it is not really on the final frames');
  assert.match(errs(r, 'subscribe-end')[0].msg, /appears at 11\.75 s/);
  assert.equal(count(run(`S.art('box', {cx: 500, cy: 400, w: 200}); S.draw('box', 0.5, 2);`, { mode: 'section' }), 'subscribe-end'), 0, 'sections have no ending');
});

test('full film final hold under 5s warns: end-screen room', () => {
  const hold = (h, o) => run(full(`S.art('box', {cx: 500, cy: 400, w: 200}); S.draw('box', 5.0, T.end());`, { hold: h }), o);
  assert.equal(count(hold(5), 'end-screen-room'), 0);
  let r = hold(4.5);
  assert.equal(warns(r, 'end-screen-room').length, 1);
  assert.equal(errs(r, 'final-hold').length, 0, 'it is a warning, not an error');
  assert.match(warns(r, 'end-screen-room')[0].msg, /4\.50 s.*end screen.*5 s.*Fix:.*S\.hold by 0\.50 s/s);
  r = hold(2.4);
  assert.equal(warns(r, 'end-screen-room').length, 1, 'still true under 2.5 s');
  assert.equal(count(hold(4.5, { mode: 'section' }), 'end-screen-room'), 0);
});

test('safe zones apply only at 9:16 (top 220, bottom 380, right 140)', () => {
  const at = (cx, cy, frame = VERTICAL) => run(full(`S.art('box', {cx: ${cx}, cy: ${cy}, w: 200}); S.draw('box', 1.25, 2.75);`), { frame });
  const zone = (r) => errs(r, 'safe-zone').map((e) => e.msg);
  // the box is 200 px square: top cy - 100, bottom cy + 100, right edge cx + 100; the default camera shows the first screen
  assert.deepEqual(zone(at(540, 960)), [], 'middle of the screen');
  assert.deepEqual(zone(at(540, 320)), [], 'top edge exactly at 220 is clear');
  assert.equal(zone(at(540, 319)).length, 1, 'one pixel into the top 220');
  assert.match(zone(at(540, 319))[0], /"box".*the top 220 px \(by 1 px\).*vertical-video apps.*Fix:/s);
  assert.deepEqual(zone(at(540, 1440)), [], 'bottom edge exactly at 1540 is clear');
  assert.equal(zone(at(540, 1441)).length, 1);
  assert.match(zone(at(540, 1441))[0], /bottom 380 px/);
  assert.deepEqual(zone(at(840, 960)), [], 'right edge exactly at 940 is clear');
  assert.equal(zone(at(841, 960)).length, 1);
  assert.match(zone(at(841, 960))[0], /right 140 px/);
  // the same positions on other frames are nobody's business
  assert.deepEqual(zone(at(540, 150, { w: 1920, h: 1080 })), []);
  assert.deepEqual(zone(at(1850, 500, { w: 1920, h: 1080 })), []);
  assert.deepEqual(zone(at(540, 150, { w: 1080, h: 1080 })), [], 'a square frame has none');
});

test('safe zones scale with a smaller 9:16 frame', () => {
  // 720 x 1280 is two thirds of 1080 x 1920, so the top zone is 146.67 px
  const top = (cy) => run(full(`S.art('box', {cx: 360, cy: ${cy}, w: 120}); S.draw('box', 1.25, 2.75);`), { frame: { w: 720, h: 1280 } });
  assert.equal(errs(top(200), 'safe-zone').length, 1, 'top at 140 is inside 146.67');
  assert.equal(errs(top(210), 'safe-zone').length, 0, 'top at 150 is clear');
});

test('safe zones look at what the camera shows when the item finishes', () => {
  const cam = (move) => run(full(`S.art('box', {cx: 540, cy: 960, w: 200}); S.draw('box', 1.25, 2.75); ${move}`), { frame: VERTICAL });
  assert.equal(errs(cam('S.cam(0, 540, 400, 1, 0.5);'), 'safe-zone').length, 1,
    'camera up at 400: the box sits at screen y 1420..1620, past the 1540 line');
  assert.equal(errs(cam('S.cam(3, 540, 400, 1, 0.5);'), 'safe-zone').length, 0, 'a move after it is finished does not count');
});

test('section first mark after 0.5s errors', () => {
  const first = (t0, o = { mode: 'section' }) => run(`S.hold(0); S.art('box', {cx: 500, cy: 400, w: 200}); S.draw('box', ${t0}, ${t0 + 1.5});`, o);
  assert.equal(count(first(0.5), 'first-mark'), 0, 'at 0.5 s it lands in time');
  assert.equal(count(first(0), 'first-mark'), 0);
  const r = first(0.75);
  assert.equal(errs(r, 'first-mark').length, 1);
  assert.match(errs(r, 'first-mark')[0].msg, /first mark is at 0\.75 s.*0\.5 s.*Fix:/s);
  assert.equal(count(first(0.75, { mode: 'full' }), 'first-mark'), 0, 'full films may take their time');
});

test('section first mark: arrows count; a logo does not; an empty section is an error', () => {
  const sec = (body) => run(`S.hold(0);\n${body}`, { mode: 'section' });
  assert.equal(count(sec(`S.arrow('a', [100, 100], [300, 100]); S.draw('a', 0.25, 0.5); S.art('box', {x: 300, y: 300}); S.draw('box', 3, 4);`), 'first-mark'), 0);
  assert.equal(errs(sec(`S.logo('frigate.png', 0, 0, 100, 0.25); S.art('box', {x: 300, y: 300}); S.draw('box', 3, 4);`), 'first-mark').length, 1,
    'the first drawing job is what counts, and a logo is placed, not drawn');
  const empty = sec(`S.logo('frigate.png', 0, 0, 100, 0.25);`);
  assert.equal(errs(empty, 'first-mark').length, 1);
  assert.match(errs(empty, 'first-mark')[0].msg, /draws nothing/);
});

test('over max_groups in frame errors on the chalkboard skin only', () => {
  const chalk = skin('chalkboard');
  // five drawings side by side, all in the first screen, one every 0.75 s
  const five = full([300, 700, 1100, 1500, 1750].map((x, i) =>
    `S.art('a${i}', {from: 'box', cx: ${x}, cy: 400, w: 150}); S.draw('a${i}', ${1.25 + i * 0.75}, ${1.75 + i * 0.75});`).join('\n'));
  const r = run(five, { skin: chalk });
  assert.equal(errs(r, 'max-groups').length, 1);
  assert.match(errs(r, 'max-groups')[0].msg, /5 visual groups in frame at 4\.25 s.*limit is 4.*a0, a1, a2, a3, a4.*Fix:/s);
  assert.equal(errs(r, 'max-groups')[0].t, 4.25);
  assert.equal(count(run(five, { skin: skin('cream') }), 'max-groups'), 0, 'the cream skin has no limit');
  assert.equal(count(run(five, { skin: skin('cream') }), 'max-groups'), 0);
  // four is the limit
  const four = full([300, 700, 1100, 1500].map((x, i) =>
    `S.art('a${i}', {from: 'box', cx: ${x}, cy: 400, w: 150}); S.draw('a${i}', ${1.25 + i * 0.75}, ${1.75 + i * 0.75});`).join('\n'));
  assert.equal(count(run(four, { skin: chalk }), 'max-groups'), 0);
});

test('a group is one thing in frame, however many calls draw it', () => {
  const chalk = skin('chalkboard');
  const scene = (extra) => full(`
    S.art('a0', {from: 'box', cx: 300, cy: 400, w: 150, group: 'pair'});
    S.text('a1', {from: 'hello', cx: 300, cy: 600, size: 60, group: 'pair'});
    S.arrow('ar', [400, 400], [600, 400]);
    ${[700, 1100, 1500].map((x, i) => `S.art('b${i}', {from: 'box', cx: ${x}, cy: 400, w: 150});`).join('\n')}
    S.draw('a0', 1.25, 1.75); S.draw('a1', 2, 2.5); S.draw('ar', 2.75, 3);
    ${[0, 1, 2].map((i) => `S.draw('b${i}', ${3.25 + i * 0.75}, ${3.75 + i * 0.75});`).join('\n')}
    ${extra}`);
  assert.equal(count(run(scene(''), { skin: chalk }), 'max-groups'), 0, 'six calls but pair + 3 = 4 groups, and the arrow is not one');
  const over = scene(`S.art('b3', {from: 'box', cx: 1750, cy: 400, w: 150}); S.draw('b3', 5.5, 6);`);
  assert.equal(errs(run(over, { skin: chalk }), 'max-groups').length, 1, 'a fifth group trips it');
});

test('groups outside the camera view do not count', () => {
  const chalk = skin('chalkboard');
  const left = [300, 700, 1100, 1500], right = [2500, 2900, 3300, 3700];
  const draws = (xs, t0, pre) => xs.map((x, i) => `S.art('${pre}${i}', {from: 'box', cx: ${x}, cy: 400, w: 150}); S.draw('${pre}${i}', ${t0 + i * 0.75}, ${t0 + 0.5 + i * 0.75});`).join('\n');
  // wide view: all eight are on screen together
  const wide = full(`S.view(1920, 540, 0.5);\n${draws(left, 1.25, 'l')}\n${draws(right, 4.5, 'r')}`);
  assert.equal(errs(run(wide, { skin: chalk }), 'max-groups').length >= 1, true);
  // same eight with the camera moving on between the two halves: never more than four in view
  const pan = full(`${draws(left, 1.25, 'l')}\nS.cam(4.25, 3300, 540, 1, 0.25);\n${draws(right, 4.75, 'r')}`);
  assert.equal(count(run(pan, { skin: chalk }), 'max-groups'), 0);
});

test('logo and subscribe skip recolouring and pen speed; a logo is a group unless it joins one', () => {
  const chalk = skin('chalkboard');
  const four = (logo) => run(full(`
    S.art('a0', {from: 'box', cx: 300, cy: 400, w: 150}); S.art('a1', {from: 'box', cx: 700, cy: 400, w: 150});
    S.art('a2', {from: 'box', cx: 1100, cy: 400, w: 150}); S.art('a3', {from: 'box', cx: 1500, cy: 400, w: 150});
    S.draw('a0', 1.25, 1.75); S.draw('a1', 2, 2.5); S.draw('a2', 2.75, 3.25); S.draw('a3', 3.5, 4);
    S.logo('frigate.png', 100, 700, 100, 4.25${logo});`), { skin: chalk });
  assert.equal(count(four(", {group: 'a0'}"), 'max-groups'), 0, 'a logo sharing a group adds none');
  assert.equal(errs(four(''), 'max-groups').length, 1, 'a loose logo is a fifth visual group');
  const c = build(`S.logo('frigate.png', 100, 700, 100, 1.25); S.subscribe(2);`, { mode: 'section' });
  assert.deepEqual(c.jobs.map((j) => [j.kind, j.role, j.pts_len]), [['logo', null, 0], ['subscribe', null, 0]]);
  assert.equal(count(ck.check(c), 'pen-speed'), 0);
});

test('a logo uses the one pen for the half second the hand arrives', () => {
  const r = run(full(`
    S.art('box', {cx: 500, cy: 400, w: 200}); S.logo('frigate.png', 1000, 300, 100, 2);
    S.draw('box', 1.25, 2.25);`));
  assert.equal(errs(r, 'pen-overlap').length, 1);
});

test('a missing subscribe job in a hand-built compiled object does not crash the checks', () => {
  const c = build(HEALTHY);
  const bare = { ...c, jobs: c.jobs.filter((j) => j.kind !== 'subscribe') };
  assert.equal(errs(ck.check(bare), 'subscribe-end').length, 1);
});

// ---- the command line ------------------------------------------------------------------------------------------

function jobsFile(scene, o = {}) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'wb-jobs-'));
  const file = path.join(dir, 'jobs.json');
  fs.writeFileSync(file, JSON.stringify(build(scene, o)));
  return file;
}
const cli = (...args) => spawnSync(process.execPath, [path.join(ENGINE, 'js', 'checks.js'), ...args], { encoding: 'utf8' });

test('CLI: a clean jobs.json exits 0', () => {
  const r = cli(jobsFile(HEALTHY));
  assert.equal(r.status, 0, r.stdout + r.stderr);
  assert.match(r.stdout, /0 errors, 0 warnings/);
});

test('CLI: errors print rule, time and a fix, and exit 1', () => {
  const r = cli(jobsFile(full(`S.art('box', {cx: 500, cy: 400, w: 200}); S.draw('box', 0, T.end());`, { hold: 3 })));
  assert.equal(r.status, 1);
  assert.match(r.stdout, /ERROR +\[frame-0\] +0\.00 s +The film must open on a clean board, but.*Fix:/);
  assert.match(r.stdout, /WARN +\[end-screen-room\] +\d+\.\d\d s/);
  assert.match(r.stdout, /1 error, 1 warning/);
});

test('CLI: warnings alone exit 0', () => {
  const r = cli(jobsFile(full(`S.art('box', {cx: 500, cy: 400, w: 200}); S.draw('box', 1.25, T.end());`, { hold: 4 })));
  assert.equal(r.status, 0);
  assert.match(r.stdout, /WARN +\[end-screen-room\]/);
});

test('CLI: a missing or broken file says what to pass', () => {
  assert.match(cli().stderr, /usage: node js\/checks\.js <jobs\.json>/);
  assert.match(cli('/nope/jobs.json').stderr, /cannot read \/nope\/jobs\.json.*Fix: run the film step/s);
  const bad = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'wb-bad-')), 'jobs.json');
  fs.writeFileSync(bad, '{"jobs": []}');
  const r = cli(bad);
  assert.equal(r.status, 1);
  assert.match(r.stderr, /not a compiled timeline.*missing cams, dur, frame, mode, skin/s);
});

// ---------------------------------------------------------------- one pen-time model

const scatter = (n, len, apart) => traced(`scatter${n}`, n * apart + len, 100, Array.from({ length: n }, (_, i) => [[i * apart, 10], [i * apart + len, 10]]));

test('pen-speed: a job with heavy hops is judged at the speed the pen really runs', () => {
  const drawings = { ...DRAWINGS, s: scatter(20, 100, 400) };             // 2000 px of pen, 19 lifts of 300 px
  const c = build("S.art('s', {x: 0, y: 0}); S.draw('s', 1, 1.4);", { drawings });
  const j = c.jobs[0];
  assert.equal(j.pts_len, 2000);
  assert.ok(Math.abs(j.hop_wanted - 19 * 300 / 6000) < 1e-3, 'unhurried, the 19 lifts want 0.95 s');
  assert.ok(Math.abs(j.hop_time - tl.HOP_SHARE * 0.4) < 1e-3, 'squeezed to the largest share a job allows its lifts');
  assert.ok(tl.HOP_SHARE < 0.5, 'drawing keeps the larger share of the job');
  const r = ck.check(c);
  assert.equal(errs(r, 'pen-speed').length, 1, `pts_len / span is 5000, only a warning; the pen really runs ${Math.round(2000 / (0.4 - j.hop_time))}`);
  assert.match(errs(r, 'pen-speed')[0].msg, /spent lifting the pen/, 'the message says the lifts took part of the time');
});

test('pen-speed: the same pen is not flagged once the job has the time it needs', () => {
  const drawings = { ...DRAWINGS, s: scatter(20, 100, 400) };
  const c = build("S.art('s', {x: 0, y: 0}); S.draw('s', 1, 2.5);", { drawings });
  assert.equal(count(ck.check(c), 'pen-speed'), 0);
});

test('pen-speed: the fix asks for enough time for the pen and its lifts', () => {
  const drawings = { ...DRAWINGS, s: scatter(20, 100, 400) };
  const c = build("S.art('s', {x: 0, y: 0}); S.draw('s', 1, 1.4);", { drawings });
  const asked = parseFloat(/needs ([\d.]+) s longer/.exec(errs(ck.check(c), 'pen-speed')[0].msg)[1]);
  const again = build(`S.art('s', {x: 0, y: 0}); S.draw('s', 1, ${1.4 + asked});`, { drawings });
  assert.equal(count(ck.check(again), 'pen-speed'), 0, `asked for ${asked} s more, and that is enough`);
  const less = build(`S.art('s', {x: 0, y: 0}); S.draw('s', 1, ${1.4 + asked - 0.1});`, { drawings });
  assert.equal(count(ck.check(less), 'pen-speed'), 1, `and a tenth less is not: the figure is not padded`);
});


// ---------------------------------------------------------------- the hand between word-cued jobs

test('hand-trip: a word-cued pair too close in time for the hand to cross warns, naming both, the distance and the gaps', () => {
  // box ends with its pen at (400, 300); the far box starts at (1600, 300): 1200 px apart on screen at scale 1
  const pair = (gap) => run(full(`S.art('a', {from: 'box', x: 400, y: 300}); S.art('b', {from: 'box', x: 1600, y: 300});
    S.draw('a', 1.25, 2); S.draw('b', ${2 + gap}, ${3 + gap});`));
  const tight = pair(0.05);
  assert.equal(errs(tight, 'hand-trip').length, 0, 'a warning, never an error');
  assert.equal(warns(tight, 'hand-trip').length, 1);
  const msg = warns(tight, 'hand-trip')[0].msg;
  assert.match(msg, /"a".*"b", 1200 px across the screen, in 0\.05 s.*needs 0\.40 s\. Fix: start "b" 0\.35 s later.*S\.then\('b'\)/s);
  assert.equal(warns(tight, 'hand-trip')[0].t, 2);
  assert.equal(count(pair(0.4), 'hand-trip'), 0, 'with 1200 / 3000 = 0.4 s the hand makes it');
  assert.equal(count(pair(0.38), 'hand-trip'), 1);
  const near = run(full(`S.art('a', {from: 'box', x: 400, y: 300}); S.art('b', {from: 'box', x: 420, y: 300});
    S.draw('a', 1.25, 2); S.draw('b', 2, 3);`));
  assert.equal(count(near, 'hand-trip'), 0, 'a 20 px step needs no time');
  const away = run(full(`S.view(960, 540, 4); S.art('a', {from: 'box', x: 400, y: 300}); S.art('b', {from: 'box', x: 1600, y: 300});
    S.draw('a', 1.25, 2); S.draw('b', 3.2, 4.2); S.cam(2.1, 1600, 300, 4, 1);`));
  assert.equal(count(away, 'hand-trip'), 0, 'a gap of ck.LIMITS.handLeave or more: the hand leaves the frame and comes back, it does not cross');
  const ok = run(full(`S.art('a', {from: 'box', x: 400, y: 300}); S.art('b', {from: 'box', x: 1600, y: 300});
    S.draw('a', 1.25, 2); S.then('b');`));
  assert.equal(count(ok, 'hand-trip'), 0, 'S.then leaves the hand its time');
});

test('hand-trip: the distance is on screen, so a zoomed-out camera shortens the trip', () => {
  const r = run(full(`S.view(1000, 540, 0.5); S.art('a', {from: 'box', x: 400, y: 300}); S.art('b', {from: 'box', x: 1600, y: 300});
    S.draw('a', 1.25, 2); S.draw('b', 2.25, 3.25);`));
  assert.equal(count(r, 'hand-trip'), 0, '600 px at half scale is 0.2 s');
});
