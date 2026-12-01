# Whiteboard engine: a hand draws the explainer

A hand draws an explainer on a board, mark by mark, in time with the voice. It makes two things:

- **A full film**: voice, drawing, optional music bed, mastered to -14 LUFS, with captions.
- **A section**: a silent drawn clip, exactly as long as a stretch of a real video, laid over that video's own voice by `splice.py`.

The look is set by a skin file (`skins/<slug>.json`), so a new look is one new file and no engine change. It reuses the satire engine's narrator, music and master (`../satire`, loaded by path) and draws only its own picture. It never calls a YouTube API; hand the finished file to `/youtube-publish`.

## Needs

| App | For | Required? | Without it |
|---|---|---|---|
| Python 3 with `numpy`, `scipy`, `soundfile`, `pillow` | every step | yes | nothing runs |
| `faster_whisper` (system Python) | the word clock in `timeline`: when each word is heard | yes | `timeline` stops, and a scene has nothing to cue on |
| The trace venv (`.venv`, from `requirements-trace.txt`: scikit-image, numpy, scipy, pillow, pytest) | `trace`: art and labels into pen strokes | yes | `trace` stops and prints the command that makes the venv |
| Node + `npx` (fetches HyperFrames 0.8.185) | `film`, `check`, `sheet`, `render` | yes | those steps stop: "node is not on the PATH" |
| Headless Chrome | HyperFrames' `render` and `snapshot` drive it | yes | no `check`, `sheet` or `render`; getting one is HyperFrames' own setup |
| Internet on render | the film page loads GSAP 3.14.2 from jsDelivr | yes | an offline `check` or `render` is untested |
| `ffmpeg` + `ffprobe` (5.1 or newer for `splice.py`) | cutting a file voice, the render's picture check, the master, the splice | yes | `timeline` (file voice), `render`, `master` and `splice.py` stop |
| `../satire` (the satire engine, beside this one) | `master.sh` for full films; the narrator for a `charon` voice; the music bed | yes for `master`; otherwise only with those options | `master` stops; a file voice and `music: null` don't need its narrator or music |
| ImageMagick (`montage`) | `sheet`: one labelled frame per job in a contact sheet | optional | no `out/sheet.jpg`; everything else runs |
| VoiceStudio (local HTTP API, `$VOICESTUDIO_URL`, default `127.0.0.1:3900`) plus your own reference read | the `charon` voice: a synthetic narrator reading `script.txt` | optional | use a **file voice** (your own recording), the default |
| `CLOUDFLARE_WORKERS_AI_TOKEN` for the repo's `tools/flux-image.py` | `art`: generating `art/<id>.png` from `drawings.json` | optional | supply `art/<id>.png` yourself (black line art on white, about 1024 px) and skip `art` |
| `torch` + `transformers` | `music`: the satire engine's local MusicGen bed | optional | set `"music": null` |

Make the trace venv once, from this folder:

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-trace.txt
```

## The look

- **A real pen, really making the marks.** Art is black line on white, traced into ordered pen strokes (skeleton, junction merging, stroke order). The strokes act as a growing mask over the exact final image, so the last frame is pixel-exact. Colour fills are revealed by a zig-zag scribble. Words are traced glyph by glyph from the bundled Inter Bold (`fonts/`, OFL), so no browser font is involved and the build fails if the file is missing.
- **Colour is a role, never a hue.** A scene says `problem`, `solution`, `highlight`, `ink` or `board`; the skin supplies the hex. Masks are alpha-only, so a skin swap is a recompile and a rebuild, never a re-trace. A scene that contains a hex or a CSS colour name fails to compile.
- **The board is bigger than the frame.** The camera moves between boards and ends on a readable frame. The hand (`hands/`, a generic hand generated with Flux and cut out, no real person) lives in screen space above the board, lifts between jobs, leaves the frame when the board will be idle long enough, and keeps its size when the camera pulls back.
- **A film is a pure function of time.** The browser runtime draws any frame from `build/jobs.json` alone, so HyperFrames can seek anywhere. Nothing in a scene may be random.

### Skins

| Skin | Board | Hand | Notes |
|---|---|---|---|
| `cream` | warm off-white | dark marker | the default light board |
| `chalkboard` | near-black | white marker | faint circuit traces behind the board; at most 4 visual groups in frame |
| `example` | light | dark marker | every key documented in `_` notes; copy it for a new look |

**A new look is one new file:** `cp skins/example.json skins/<slug>.json`, edit the values, and set `"channel": "<slug>"` in the film's `film.json` (`channel` names the skin). Keys starting with `_` are notes and are ignored. The roles:

| Key | Meaning |
|---|---|
| `board` | the board colour |
| `ink` | the default pen colour; logo plates are drawn in it too, so it must contrast with the board |
| `problem` / `solution` | what is wrong or costly / the fix; keep them clearly different |
| `highlight` | the accent for arrows, rings, the one thing to look at |
| `font` | must be `Inter` (the only font shipped; anything else is refused) |
| `hand` | `dark` (dark marker, for a light board) or `light` (white marker, for a dark board) |
| `music_db` | the bed's loudness in LUFS before ducking (full films) |
| `circuit_traces` | `true` draws faint traces behind the board |
| `max_groups` | `null`, or the most visual groups allowed in frame at once (enforced by the checks) |

## The two forms

| | Full film | Section |
|---|---|---|
| `"mode"` | `"full"` | `"section"` |
| Output | `out/final.mp4` at -14 LUFS, `out/captions.srt` | silent `out/render.mp4`, laid over the host by `splice.py` |
| Length | the last word plus `S.hold` (default 2.5 s) | exactly the voice's length; `S.hold` is ignored |
| Music | optional bed, default -24 LUFS, ducked under speech | none: the host video owns the music |
| Voice | a file voice (your take), or `charon` (`script.txt`) | the host video's own stretch (`{"kind": "file", "start", "end"}`) |
| Pauses | optional, only in real silence | refused: the section runs over the host's continuous voice |
| Master | `master` step, through `../satire/master.sh` | none; `master` refuses it |
| Ends | like/subscribe graphic, then a held board | holds the finished board to cut on |
| Extra checks | frame 0 blank, final hold, subscribe at the end | first mark within 0.5 s |

The drawing makes no sound in either form.

## A film folder

A film is any folder. Inputs:

| File | What |
|---|---|
| `film.json` | the settings below |
| `scene.js` | what is drawn when (see Scene vocabulary) |
| `drawings.json` | `[{"id", "subject", "fill": "<colour> fill on <part>" \| null, "fill_role": role \| null, "layout": "..." \| null, "flip": bool}]` |
| `labels.json` | `[{"id", "text", "size"}]` |
| `art/<id>.png` | one image per drawing, made by `art` or supplied by you |
| a voice file, or `script.txt` | the narration (file voice, or the `charon` voice) |
| `narrator/ref.wav` + `narrator/ref.txt` | optional, `charon` only: a 3-10 s reference read and its exact words, used instead of the narrator's default reference |
| `.media/` | real logos for `S.logo` |

The build writes `vo/ build/ film/ out/` inside the film folder and nowhere else.

```json
{"channel": "cream", "mode": "full", "frame": [1920, 1080],
 "voice": {"kind": "file", "path": "voice.wav", "start": 0, "end": null},
 "music": null,
 "pauses": [{"after_word": 41, "dur": 0.4}]}
```

- `voice`: `{"kind": "file", "path": "<wav or mp4>", "start": 12.5, "end": 47.0}` (seconds in that file; `end: null` is the rest of the take), or `{"kind": "charon"}`. A relative `path` is read from the film folder, then from `$WHITEBOARD_MEDIA` if set (a folder of takes kept elsewhere, such as an external drive). A file voice's level is left untouched.
- `music`: `{"prompt": "...", "seed": 7}` or `null`.
- `frame`: `[1920, 1080]`, or `[1080, 1920]` for a vertical board (the vertical safe-zone checks are on).

## Build commands

From this folder (always `python3 -I`, see Rules):

```bash
python3 -I build.py <film folder> timeline art trace film check sheet
python3 -I build.py <film folder> music render mix captions master
```

| Step | What it does |
|---|---|
| `timeline` | the voice -> `vo/vo.wav` (48 kHz mono), then Whisper word times -> `build/words.json` |
| `art` | `drawings.json` -> `art/*.png` through `tools/flux-image.py`; skips images that exist |
| `trace` | art and labels -> `build/traced/`, under `.venv` |
| `film` | `scene.js` -> `build/jobs.json`, the checks, then `film/index.html` |
| `check` | the checks again, then `npx hyperframes check` |
| `sheet` | one real frame per job -> `out/sheet.jpg` |
| `music` | the satire engine's MusicGen bed, only if `film.json` asks for one; slow |
| `render` | `film/` -> `out/render.mp4` (silent picture), then the encoded frames are checked |
| `mix` | `out/mix.wav`: the voice and the ducked bed; full films only |
| `captions` | `out/captions.srt` from the word times |
| `master` | `out/render.mp4` + `out/mix.wav` -> `out/final.mp4` at -14 LUFS; full films only |

**Laying a section into a video.** `splice.py` writes a copy of a host export with the section's picture over exactly the section's length. The host's audio is copied byte for byte, the host file is never changed, and nothing is mastered.

```bash
python3 -I splice.py <section folder> "<host export>.mp4" --at 83.4 -o "<a new file>.mp4"
```

`--at` is seconds into the host, snapped to the nearest host frame. The host must be yuv420p, limited range, BT.709, constant frame rate, one audio stream; the section must be the host's frame size (refused, never scaled).

**Try it on the mini fixture.** `tests/fixtures/mini/` is the smallest working film: one drawing, one label, a subscribe graphic. Copy it somewhere, put a 48 kHz mono `voice.wav` of someone saying "The camera sees a person on the front steps, and then it watches the door." beside `film.json`, and run the two command lines above (skip `art`: `art/camera.png` is there).

## Scene vocabulary

`scene.js` runs in a sandbox that holds only `T` and `S` (and the language's own `Math`, `JSON`, ...). A rebuild must draw the same film, so no `Math.random()`, no `Date`.

**`T`, the word clock.** Cues follow the words as *heard* (Whisper), not as written. `T('the camera')` is the start of the phrase, `T.end('the camera')` the end of its last word, `T.end()` the end of the narration. Matching ignores case and punctuation. A phrase said more than once is an error until you say which: `{n: 2}` for the second one, `{after: seconds}` to search from a time (inclusive). A phrase that was not heard lists the nearest heard words.

**`S`, the one pen.** Everything is declared, then drawn once. Times are seconds; positions are board px (the first screen is 0 to the frame width, 0 to the frame height).

| Verb | Does |
|---|---|
| `S.art(id, {cx\|x, cy\|y, w\|h\|scale, from, group})` | declare a traced drawing; `from` reuses another drawing under a new id. `w`/`h` are the whole 1024 px image including its margin, so the ink is about half that: a drawing that fills a third of the screen wants `w` 700-1000 |
| `S.text(id, {cx\|x, cy\|y, size\|w\|scale, color, from, group})` | declare a label from `labels.json`; `size` is font px on the board |
| `S.line(id, p0, p1, {bend, color, w})` `S.arrow(id, p0, p1, {bend, head, color, w})` | hand-wobbled line or arrow; `bend` is the bulge as a fraction of its length (positive bulges right of the direction of travel); `head` is the barb length in px |
| `S.tick(id, cx, cy, size)` `S.cross(...)` `S.drop(...)` `S.ring(id, cx, cy, rx, ry)` `S.marks(id, strokes)` | a tick, a cross, a teardrop point-up, a loop that overshoots its start, or free strokes `[[[x, y], ...]]` |
| `S.logo(file, x, y, h, t0, {id, group, plate})` | place a real logo file (PNG or SVG, relative to the film folder) as the hand arrives; never recoloured or traced. `plate: true` sets it on a flat rounded plate in the skin's `ink`, for a dark logo on a dark board |
| `S.draw(id, t0, t1)` | draw it from `t0` to `t1`; leave `t1` out for the pen's natural pace (2400 px/s of ink) |
| `S.then(id, {gap, until})` | draw it right after the pen's last job, plus `gap` (default 0.2 s) or the hand's trip, whichever is longer |
| `S.overlapOK(a, b)` `S.overlapOK(a)` | allow two jobs at once; one id means "with anything" |
| `S.cam(t, x, y, scale, dur, ease)` `S.view(x, y, scale)` | move the camera (`inOut`, `linear`, `out`, `in`); set the starting view |
| `S.subscribe(t0)` | the like/subscribe graphic, YouTube red and white, from `t0` to the last frame, bottom centre in screen space: call it once, at the end, and keep the bottom centre of the last view clear |
| `S.hold(seconds)` | rest on the finished board (full films) |

A mark's `color` is a role (`ink` by default). Boards go side by side 2400 px apart: board *b*'s camera sits at `(b * 2400 + 960, 540)`, and a pull-back such as `S.cam(t, 2 * 2400 + 960, 540, 0.15, 3)` can pass over all of them.

**Worked example** (compiles clean against `tests/fixtures/mini/`):

```js
S.hold(7);                                                      // rest on the finished board
S.art('camera', {cx: 620, cy: 500, w: 560});                    // traced drawing "camera", centred, 560 board px wide
S.text('door', {cx: 1340, cy: 500, size: 90});                  // label "door" from labels.json, 90 px type
S.arrow('look', [920, 500], [1120, 500], {color: 'highlight'}); // a colour is a skin role, never a hex
S.tick('ok', 1340, 650, 90, {color: 'solution'});
S.draw('camera', T('camera'), T('watches') - 0.1);              // the pen starts on the word, done just before the next cue
S.then('look');                                                 // straight after, at the pen's natural pace
S.draw('door', T('door'), T.end() + 1);
S.then('ok');
S.cam(T.end() + 1.2, 960, 540, 0.8, 1.5);                       // pull back: from t, look at (x, y) at scale, over dur seconds
S.subscribe(T.end() + 1.1);                                     // last, so it rests on the final frames
```

## The checks

`film` runs them; any error stops the build before a frame renders. The limits are in `js/checks.js`.

| Check | Limit |
|---|---|
| Pen overlap | two jobs at once is an error unless `S.overlapOK` |
| Hand trip | warns when the gap between two jobs is too short for the hand to cross at 3000 screen px/s |
| Pen speed | warns over 3600 board px/s, errors over 6000 |
| Pen off-frame, or a drawing cut by the edge | error |
| Small text | warns under 40 px on screen, errors under 26 |
| Text collisions | a label's ink box on another label or drawing is an error |
| Visual groups in frame | the skin's `max_groups`; name a group with `{group}` |
| Vertical safe zones (9:16) | top 220, bottom 380, right 140 px at 1920 high, for text, art and logos |
| Final view | warns if the largest label in the last view is under 26 px on screen |
| Full films | frame 0 blank, hand included; final hold at least 2.5 s (warns under 5 s); `S.subscribe` at least 1 s before the end |
| Sections | the first mark within 0.5 s; no `S.subscribe` |

## Rules

- **Run every engine command as `python3 -I`.** `trace.py` shadows Python's own `trace` module; the scripts put the engine folder first on the path themselves.
- **Steps check their inputs are current and stop if not, naming the step to run.** Editing the script, or `film.json`'s voice or pauses, needs `timeline`. A newer art image, `drawings.json` or `labels.json` needs `trace`. Re-running `timeline`, re-tracing, or editing `scene.js`, `film.json` or the skin needs `film` before anything later.
- **Only a checked render can be mastered or spliced.** `render` writes `out/render.ok`, the hash of the render that passed its picture check (`tools/frame-content-check.py`). `master` and `splice.py` refuse a render that doesn't match it, or that is older than the film. A blank or black render moves to `out/render.failed.mp4`. If the checker could not read the file (exit 2), the render stays put with no `render.ok`: fix what the message names and run `render` again; checking it by hand does not clear it.
- **An engine change isn't an input.** After changing `trace.py` or `labels.py`, touch the film's `drawings.json` and `labels.json` and run `trace`.
- **Pen speed is honest, and detailed art is slow.** A drawing with ~60 strokes needs about 5 s at 720 px wide to stay under the 3600 px/s warning. Make fussy art simpler, draw it smaller, or give it a longer window.
- **On a dark skin, a clean board in view for 2 s or more after the opening fails the render.** The picture check reads it as an empty screen, and the message can look like a broken asset. Start the next mark sooner, or keep the camera on something already drawn. The opening (0 to the first mark plus 1 s) is allowed.
- **Art is traced at about 1024 px.** The tracer's limits are absolute pixels, so a bigger image can fail on lines that are fine at 1024. One solid black mass fails with "regenerate": make it an outline. Never give `fill_role` to a drawing whose `fill` is null; a `fill` with no `fill_role` traces unpainted.
- **A section is exactly its voice.** No tail, no pacing, no music, no master. Take its voice from the host export itself: a working wav can sit on another clock and level.
- **`charon` sentences split on `. ! ?` and `...`.** An abbreviation splits too ("Dr.", "e.g."); decimals do not. A pause is refused unless it lands in real silence at a sentence or comma break; the fix is usually no pause there.
- **Whisper mishears names in your own takes** (no script is passed, so cues bind to what was said). A missing cue lists the nearest heard words: cue the word as heard and write the right spelling on the board.
- **Real logos, never redrawn.** A named product shows its official logo file, whatever its colour; a dark logo on a dark board gets `{plate: true}`. One way to fetch one: `npx --yes hyperframes@0.8.185 media-use resolve --type logo --entity "<name>" --intent "<name> logo" --project <film folder> --json`, then pass the printed `.media/...` path to `S.logo`.
- **`art` has a daily quota.** Workers AI's free allowance runs out (HTTP 429, code 4006, resets 00:00 UTC); `art` keeps what it made and skips existing images on the next run.

## Tests

```bash
python3 -m pytest -m "not slow" --ignore=tests/test_trace.py --ignore=tests/test_labels.py   # system Python; -m slow adds real renders
.venv/bin/python -m pytest tests/test_trace.py tests/test_labels.py                          # the tracer needs scikit-image (the venv)
node --test tests/                                                                           # the scene language and the checks
```

Several `test_film.py` tests trace real labels and need `.venv`. The slow `charon` test skips when VoiceStudio is not running.

## Rendering

`npx --yes hyperframes@0.8.185 render`, default workers. On a 12-core machine a 5-minute stress film (5 boards, 45 drawings, 2160 strokes, 1920x1080 at 30 fps) rendered in about 3 minutes. `tests/film_probe.cjs` measures per-frame cost in the browser; it forces a raster with a one-pixel read, because timing a canvas seek alone reads about 0 ms.
