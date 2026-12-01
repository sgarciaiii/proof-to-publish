// Shared fixtures for the scene-language and check tests. Not a test file: `node --test tests/` runs *.test.mjs only.
import { createRequire } from 'node:module';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
export const ENGINE = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
export const tl = require('../js/timeline.js');
export const ck = require('../js/checks.js');
export const skin = (slug) => JSON.parse(fs.readFileSync(path.join(ENGINE, 'skins', `${slug}.json`), 'utf8'));

// A made-up narration with real-looking timings. "camera" is said twice (1.2, 5.4), "the" three times, "frigid" once.
const word = (w, t0, t1) => ({ w, t0, t1 });
export const WORDS = [
  word('So', 0.4, 0.6), word('you', 0.6, 0.8), word('see', 0.8, 1.1), word('a', 1.1, 1.2), word('camera,', 1.2, 1.7),
  word('the', 2.0, 2.1), word('person', 2.2, 2.7), word('near', 2.8, 3.1), word('the', 3.1, 3.2),
  word('frigid', 3.3, 3.8), word('door.', 3.9, 4.3), word('Then', 5.0, 5.3), word('camera', 5.4, 5.9),
  word('again', 6.0, 6.5),
];

// Traced dicts shaped like the tracer's. pen_width 0 keeps bboxes exact in assertions unless a test sets it.
export const traced = (id, w, h, strokes, extra = {}) =>
  ({ id, w, h, strokes, fill_role: null, scribble: [], pen_width: 0, scribble_width: 0, ...extra });
export const outline = (id, x0, y0, x1, y1, w, h, extra = {}) =>
  traced(id, w, h, [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]], extra);
export const bar = (len) => traced(`bar${len}`, len, 20, [[[0, 10], [len, 10]]]);

export const DRAWINGS = {
  box: outline('box', 0, 0, 100, 100, 100, 100),                    // 400 px of pen, 100 x 100
  inset: outline('inset', 20, 20, 80, 80, 100, 100, { pen_width: 10 }),
  filled: traced('filled', 100, 100, [[[0, 0], [100, 0], [100, 100], [0, 100], [0, 0]]],
    { fill_role: 'solution', scribble: [[10, 10], [90, 10], [90, 20], [10, 20]], pen_width: 10, scribble_width: 20 }),
  bar900: bar(900), bar901: bar(901), bar1500: bar(1500), bar1501: bar(1501),
};
// label ink is a 280 x 60 rectangle inside a 300 x 100 image, traced at font size 60 (680 px of pen)
export const LABELS = {
  hello: outline('hello', 10, 20, 290, 80, 300, 100, { glyphs: [[0, 1]], size: 60 }),
  measured: outline('measured', 10, 20, 290, 80, 300, 98, { glyphs: [[0, 1]] }),   // the tracer does not write size yet
};
export const LOGOS = { 'frigate.png': { w: 200, h: 100 } };

export function build(scene, o = {}) {
  return tl.compile(scene, {
    words: o.words || WORDS,
    drawings: o.drawings || DRAWINGS,
    labels: o.labels || LABELS,
    logos: o.logos || LOGOS,
    frame: o.frame || { w: 1920, h: 1080 },
    mode: o.mode || 'full',
    skin: o.skin || skin('cream'),
  });
}

// A scene that passes every check in a full film: two drawn groups and an arrow, 6 s of hold, subscribe on the end.
// Every gap leaves the hand time to reach the next start (checks.js hand-trip).
export const HEALTHY = `
S.hold(6);
S.art('box', {cx: 500, cy: 400, w: 200});
S.text('hello', {cx: 500, cy: 640, size: 90});
S.arrow('pointer', [650, 400], [900, 400], {color: 'problem'});
S.draw('box', T('camera', {n: 1}), T('camera', {n: 1}) + 0.85);
S.draw('hello', T('person'), T('person') + 1.0);
S.draw('pointer', T('frigid') + 0.05, T('frigid') + 0.55);
S.subscribe(T.end());
`;
