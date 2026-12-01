---
name: whiteboard
description: "Builds a hand-drawn whiteboard explainer on engines/whiteboard/ for one of your channels: a script inside a words-and-drawings budget, Flux art traced into pen strokes that land on the spoken words, blocking checks that fail before the render, then either a mastered full film (a synthetic narrator or your own recording) or a silent section to splice over a real video's own voice. Never calls a YouTube API; hands finished files to /thumbnail-concepts and /youtube-publish."
when_to_use: '"/whiteboard <topic>", "make a whiteboard video about X", "a drawn explainer for this", "draw this section for the video".'
---

**Solves:** turning one concept into a finished hand-drawn explainer, as a full film or as a section laid over a real video's voice, on the existing engine, with every drawing landing on the word that names it. **Does NOT cover:** modelling another channel's style, recording or editing real footage (`/youtube-pipeline`), Shorts cut from a long-form (`/shorts-cutter`), or the upload (`/youtube-publish`). **Failure mode if misapplied:** a fussy drawing, a late cue or a misplaced call to action goes unnoticed until someone watches the render, or an unverified claim in the script ships under a confident narrator.

# Whiteboard

## Needs

| App | For | Required? | Without it |
|---|---|---|---|
| `engines/whiteboard/` (+ `engines/satire/`, loaded by path for narrator, music and master) | the whole build | yes | |
| Python venv with `engines/whiteboard/requirements-trace.txt` | the `trace` step | yes | |
| System Python with numpy, scipy, soundfile, pillow, faster_whisper (+ torch, transformers for `music`) | every other step | yes | |
| HyperFrames (`npx hyperframes`, Node) + headless Chrome | `check`, `sheet`, `render`, and real logos (`media-use`) | yes | |
| ffmpeg / ffprobe (5.1 or newer for `splice.py`) | mix, master, splice, verify | yes | |
| ImageMagick (`montage`) | the art and frame sheets | yes | |
| Cloudflare Workers AI (Flux), token in `CLOUDFLARE_WORKERS_AI_TOKEN` | the `art` step | yes, unless you supply art | draw or source black-line art yourself into `art/<id>.png` |
| VoiceStudio (local TTS app at `127.0.0.1:3900`) | the `charon` (synthetic) narrator | optional | a `file` voice: your own recording |
| MusicGen (local, via the satire engine) | an optional bed on full films | optional | no bed |
| Google Flow or `agy` | a recurring character (Flux can't lock one) | optional | avoid recurring characters |
| `tools/verify-media.py` | contact sheet, phone sheet, transcript | yes | |

**Licensing call before a monetized channel:** the OmniVoice narrator weights and the MusicGen-small weights are CC-BY-NC (non-commercial). Whether a film narrated or scored with them runs on a monetized channel is your call, made with the licences in front of you; your own recording and no bed avoid the question. Disclose a synthetic narrator as altered content at upload.

Read first: `engines/whiteboard/README.md` (the look, both forms, the scene vocabulary with a worked example, the checks). The smallest working film is `engines/whiteboard/tests/fixtures/mini/`. Build commands run from `engines/whiteboard` as `python3 -I build.py <film folder> <step>`. Paths like `out/sheet.jpg` are inside the film folder.

## Steps

Report progress at each step (done, left). Stop and ask only where a step says to.

### 1. Channel, form, voice

Ask in one message, each choice named by what it is:
- **Channel:** a slug from `channels.json`; never assume. Its skin is `profiles/<slug>.md` → **Whiteboard skin** (a file in `engines/whiteboard/skins/`). No skin yet: `cp engines/whiteboard/skins/example.json engines/whiteboard/skins/<slug>.json` and fill in the roles from the profile's palette, only when the user asks.
- **Form:** a **full film** (a finished MP4) or a **section** (a silent clip that goes inside a real-footage video: no intro, no ending).
- **Voice:** the **synthetic narrator** (`charon`, through VoiceStudio), or **a recording that already exists**. If the user has no take, offer the narrator and wait; never push anyone to record. Never use a voice clone of a real person.
- **Music (full film only):** none unless asked.

Verify the machine before anything else:
```bash
ls engines/whiteboard/.venv/bin/python
curl -s -m 3 -o /dev/null -w "%{http_code}\n" http://127.0.0.1:3900/   # narrator only: a number = VoiceStudio is up; 000 = start it
ffmpeg -version | head -1                                                # 5.1+ for splice
command -v montage
```
No `.venv`: `cd engines/whiteboard && python3 -m venv .venv && .venv/bin/pip install -r requirements-trace.txt`.

Create the film folder wherever the user keeps projects (lower-case, hyphenated, by topic) with `README.md` (topic, channel, form, voice, status; nothing else), `film.json` and a `.gitignore`:
```
# built media, rebuilt by engines/whiteboard/build.py (art/ and .media/ are sources: keep them)
out/
vo/
build/
film/
__pycache__/
```
`film.json`:
```json
{"channel": "<slug>", "mode": "full", "frame": [1920, 1080], "voice": {"kind": "charon"}, "music": null}
```
A recording: `"voice": {"kind": "file", "path": "<wav or mp4>", "start": 12.5, "end": 47.0}` (seconds in that file). A section: `"mode": "section"`, `"music": null`, no `pauses`, and a file voice pointing at the host video's export.

### 2. Script, inside the budget

| Length | Words | Drawings |
|---|---|---|
| 30 s | 60 | 6–8 |
| 1 min | 120 | 12–15 |
| 2 min | 240 | 20–26 |
| 5 min | 620 | 45–60, one board per minute |

Ceilings on content at 2 words/s. The narrator reads about 2.6 words/s, so 120 words is nearer 46 s before pauses: read the real length off `timeline`, not this table.

Pen time per drawing: simple object 1–1.5 s, detailed 1.5–2.5 s, label 0.5–1.5 s, arrow 0.2–0.3 s. **Detailed art honestly takes longer:** a 57-stroke car needs about 5 s at 720 px wide to clear the pen-speed warning. Budget it now: regenerate fussy art simpler, draw it smaller, or give it a longer window. One pen, so the pen times in a sentence must fit inside that sentence. **A coloured fill is what costs:** its scribble can be most of a drawing's pen time, so fill only the one thing that earns it.

**Every factual claim traces to something read this session** (the tool's docs, the host video's transcript) or to the user's own setup; one you can't trace stays out.

**Full film.** Read the profile's **Persona**, **Calls to action** and **Never say** before writing any call to action. Shape:
1. The first line states the payoff, and **the first drawing is the payoff's proof.** A storyboard that builds to a reveal fails the opening gate.
2. Inside the first 30 s, after the payoff line, the call to action: **spoken** (default), or written with `S.text`. Never `S.subscribe` here: it stays on screen from its start to the last frame, so it goes at the end only.
3. Then how it works, one concrete situation, and a close that restates the payoff in one or two big words.

**Narrator script** (`script.txt`). Sentences split on `. ! ?` and `...`, and abbreviations split too ("Dr.", "e.g.", "9 a.m." each end a sentence; decimals like 3.5 don't): avoid them or respell ("Doctor", "for example", "9 in the morning").

**A recording.** Run `python3 -I build.py <film> timeline` now, before the storyboard, read the word list (step 4 has the command), and storyboard against **what was actually said**, not a draft.

**Section.** No script: the voice is the host video's own stretch. Pick it from the host's SRT: `start` = the first cue's start, `end` = the last cue's end, ending on a sentence. **Point `path` at the host's final export, not a working file:** `start` is then also the number for `splice.py --at`, and levels are set against what the viewer hears (a working WAV can sit seconds off the export's clock and decibels under it). Pick `start` on a whole host frame (`n / fps`) so `--at` doesn't snap. Only an SRT that belongs to the export gives export times; a raw take's SRT is on the take's clock. A narrator line used as a section follows the same rules (no pauses, no music); its voice is `vo/vo.wav`.

### 3. Storyboard, as a pass/fail list

Write the beats in your reply before generating anything (each art image spends the day's Flux allowance): `cue phrase | what is drawn | role colour | where on which board`. The engine enforces the mechanical half in `film`; this is the half it can't see. **Every FAIL is fixed before step 4.**

| # | Rule | FAIL when |
|---|---|---|
| 1 | Sound-off test | reading only the drawings and labels in order doesn't give the point |
| 2 | Draw the noun as it's said | a drawing is cued anywhere but on the word that names it |
| 3 | One concrete situation | the example changes mid-film, or a beat is an abstract diagram |
| 4 | Tell a contrast twice | the contrast is only said or only drawn, not both |
| 5 | Pay off in one or two huge words beside the proof | the payoff is a sentence, or the biggest type in the film isn't the payoff |
| 6 | Label after its illustration | a label is cued before its drawing is finished |
| 7 | Colour has meaning | `problem` isn't what hurts, `solution` isn't the fix, `highlight` isn't the one thing to look at, or a colour is decoration |
| 8 | Fewer and bigger | over the drawing budget, a label under about 60 px type, or more groups in frame than the skin allows |

Full films also FAIL if the first drawing isn't the payoff's proof, or no call to action lands between the payoff line and 0:30. **End on a readable frame:** the payoff drawing and its word, big. A pull-back over every board shrinks everything past reading; if you want one, keep it brief and settle back on the payoff.

**Sections** FAIL if the first mark is later than 0.5 s into the window, if there's an `S.subscribe`, or if the last mark leaves under about a second of finished board before the window ends (the editor needs a board to cut on).

**Dark skins** (`circuit_traces` or a near-black board): no glows, blooms or radial blobs, in art or scene. If the skin sets `max_groups`, name groups with `{group}` on `S.art`, `S.text` and `S.logo` (arrows and marks take no group and don't count). A named product shows its **real logo** (step 5).

**Pacing.** Narrator sentence gaps are about 80 ms unless paused. Where a drawing needs room, add a pause at a sentence or comma break in step 6.

### 4. Art

Write `drawings.json` and `labels.json` (shapes at the top of `engines/whiteboard/art.py`):
```json
[{"id": "camera", "subject": "A simple security camera", "fill": "blue fill on the camera body", "fill_role": "solution", "layout": null, "flip": false}]
[{"id": "door", "text": "The door", "size": 90}]
```
- **Flux by default.** The engine adds the marker-on-white recipe; write only the subject. **One object per image.** Two objects in one image need `layout` spelled out ("Two separate objects side by side with a clear gap, the first in the left quarter, the second filling the right two thirds and more than twice as tall, not overlapping").
- **Fill and role go together.** `fill_role` only when `fill` is set (the tracer stops on a role with no colour). A `fill` with `fill_role: null` traces **unpainted, silently.** At most one fill role per drawing. `flip` mirrors a drawing so two uses face each other.
- **A recurring person** is the one case for Flow or `agy` (Flux has no character lock). The image must still be black marker line on white, no text, about 1024 px (`sips -Z 1024 <file>` or any resizer): the tracer's width limits are absolute pixels, so bigger art fails on lines that are fine at 1024. Save it as `art/<id>.png`.
- Generate and look:
```bash
cd engines/whiteboard
python3 -I build.py <film> art      # skips images that exist; stops clearly at HTTP 429 (the free allowance, about 80 images a day, resets 00:00 UTC)
mkdir -p <film>/out && montage <film>/art/*.png -tile 5x -geometry 300x300+6+6 -background '#ddd' <film>/out/art-sheet.jpg
```
  Read `out/art-sheet.jpg`. **Regenerate** any image with letters in it, shading or hatching, a thick solid mass (the tracer refuses it with "regenerate"), or far more parts than its beat can afford: move it out of `art/` (to the Trash or an `_old/` folder), reword the subject toward fewer parts, run `art` again. Budget about 1.3 images per drawing.
- **A drawing's `w` is the whole 1024 px image, margin included, so the ink comes out about half that wide.** For a drawing that fills a third of the screen ask for `w` 700 to 1000, not 300 to 500. `bend` on an arrow is a fraction of its length (0.12), not pixels.
- Run the clock and the tracer, then **measure the pen now, at script time**, not after the build. A drawing's window is its cue to the next cue, which only `timeline` can tell you; before it runs, estimate at 2 words/s (errs long).
```bash
python3 -I build.py <film> timeline trace
python3 -I -c "import json,sys; [print(i, w['w'], round(w['t0'],2)) for i, w in enumerate(json.load(open(sys.argv[1]))['words'])]" <film>/build/words.json
python3 -I - <film> 560 720 900 <<'PY'
import json, math, sys
from pathlib import Path
ep, widths = Path(sys.argv[1]), [float(w) for w in sys.argv[2:]]
print("drawing  strokes  seconds the pen needs at each width (board px):", *map(int, widths))
for f in sorted((ep / "build" / "traced").glob("*.json")):
    d = json.loads(f.read_text())
    if "glyphs" in d: continue                                     # a label: 0.5 to 1.5 s, the sheet judges it
    strokes = d["strokes"] + ([d["scribble"]] if d.get("scribble") else [])
    length = sum(math.dist(a, b) for s in strokes for a, b in zip(s, s[1:]))
    print(f"{d['id']:16}{len(strokes):5}", *(f"{length * w / d['w'] / 3600 / 0.7:6.1f}" for w in widths))
PY
```
  The word list is what the scene cues on (index, word, start). The table is the seconds each drawing needs to stay under the 3600 px/s warning at those widths (with room for the pen's lifts, up to 30% of a job; `film` is the final judge). If a window is shorter: **regenerate simpler, draw it smaller, or lengthen the window.**

### 5. Real logos

A named product shows its official logo, never a redraw, a trace or a recolour. Per product:
```bash
npx --yes hyperframes@0.8.185 media-use resolve --type logo --entity "<Product>" --intent "<Product> logo" --project <film> --json
```
`--type` and a non-empty `--intent` are both required (0.8.185 is the version this was written against). It prints `"path": ".media/images/logo_001.svg"`: that path, relative to the film folder, goes straight into `S.logo('.media/images/logo_001.svg', x, y, h, t0)` (pass `{id}` for a readable id). Keep `.media/`: it's a source, not built output. The file is the provider's, whatever colour it is; a black logo vanishes on a dark board.

**Look at every logo on the sheet. A dark logo on a dark board gets `{plate: true}`:** a flat rounded plate in the skin's `ink`, 12% of the logo's height of margin, no shadow or glow. Never edit the file's colours. A logo counts as a visual group, and its plate counts in its box for the collision checks.

### 6. Build, sheet, look before rendering

If the script or voice changed since step 4, run `timeline trace` again and re-read the word list.

Write `scene.js` (vocabulary and worked example in the engine README). The rules that bite:
- `T('phrase')` is a word's start, `T.end('phrase')` its end, `T.end()` the narration's end. A phrase said twice is an error until you give `{n: 2}` or `{after: <seconds>}`. **`after` takes seconds (a `T()` result) and is inclusive**, so it returns the same occurrence again; use `n` for the next one.
- **Cue on the word as heard.** Whisper mishears names on real recordings; a missing cue prints the nearest heard words. If it heard "cool flair" for "Coolify", cue `T('cool flair')` and write "Coolify" on the board.
- **No randomness** (`Math.random`, `Date`): a rebuild must draw the same film.
- Scenes name colour roles only (`ink problem solution highlight board`), never a hex.
- One pen: windows can't overlap. Every declared item is drawn exactly once. Leave `t1` out for the natural pace; `S.then` for small marks.
- Boards sit side by side 2400 px apart; `S.cam` to each next board at least a second before its first mark.
- **Dark skin:** never leave the camera on clean board for 2 s or more after the opening; start the next mark within about a second of arriving. A longer wait fails the render with a message that reads like a broken asset (it isn't).
- **Full film:** the first mark starts a little after 0 (frame 0 is blank by design). `S.hold(n)` so the board rests 5 s or more after the last mark. `S.subscribe(T.end())` last. End on the payoff, eased back only as far as clears the bottom centre for the subscribe logo (camera at about scale 0.8); `film` warns if the last view's largest label is under 26 px. **The subscribe logo sits at the bottom centre over whatever the last view shows, and no check looks there:** keep it clear.
- **Section:** `S.hold` is ignored; the length is exactly the voice's. No `S.subscribe`.

**Pauses** (narrator full films only, never a section): `"pauses": [{"after_word": <index>, "dur": 0.4}]` in `film.json`, at a sentence or comma break. A pause that doesn't land in real silence is refused with the reason; usually the fix is the next break (about three sentence breaks in ten, and most comma breaks, have too little silence). Re-run `timeline film`. Expect to need them: a drawing cued on a word plus its label before the next sentence rarely fits without one.

```bash
python3 -I build.py <film> film check sheet
```
Each `ERROR` names the cause and the fix: apply it, run `film` again. **Treat a pen-speed warning as a fail.** A hand-trip warning means two cued jobs are too close for the hand to travel between them: start the later cue a beat later, put the two drawings nearer, or chain the small one with `S.then`. Two `npx hyperframes check` warnings are expected and mean nothing here: `canvas_content_at_edge` (the arm at the frame edge) and `film_silent` (sound is muxed after the render). A stale-input message means run `film` again. Then **Read `out/sheet.jpg`** (one frame per job, near its end) and run the step 3 list against it: nothing overlapping, every drawing recognisable, every label legible, colours meaning what you said, logos visible, no glow on a dark skin. If a dark skin's circuit traces muddy a drawing, `circuit_traces` in the skin is the switch; say so if you flip it.

### 7. Render and verify

Full film:
```bash
curl -s -X POST http://127.0.0.1:3900/model/unload/sidecar:omnivoice   # narrator only, before a bed: frees its memory
python3 -I build.py <film> music          # only if film.json has a bed; minutes
python3 -I build.py <film> render mix captions master
```
Section:
```bash
python3 -I build.py <film> render         # out/render.mp4, a silent picture; sections have no mix
python3 -I splice.py <film> "<host export>.mp4" --at <start seconds> -o <film>/out/spliced-review.mp4   # a review copy
```
`render` fails on a blank board or a run of empty or frozen frames, moves the file to `out/render.failed.mp4`, and names both possible causes (a failed asset or runtime error, or the dark-board clean stretch). If the checker couldn't read the file (exit 2), the render stays unchecked and the message gives the command to check it by hand: don't master it until that passes. **Never kill Chrome or ffmpeg by name;** kill only a PID you started.

Verify with proving observations, not exit codes:
- **Loudness (full):** `master` prints `final ... LUFS`; it must read -14 within 0.5.
- **Picture and words:** `python3 <repo>/tools/verify-media.py --expect 1920x1080 --phone --at <payoff, call to action, last mark> --outdir <film>/out/verify <film>/out/final.mp4`. Read the contact sheet, phone sheet and transcript: nothing important is small, and a narrator film's transcript matches `script.txt`. **A section is verified on `out/spliced-review.mp4`** (the silent `render.mp4` fails with `no audio stream`, by design), with `--at` inside the window; its transcript must be the host's own words, unchanged. Exit 0 is a pass. Exit 3 means the media passed but no transcript was made, so what the audio says is UNVERIFIED: not a pass.
- **Section loudness:** the spliced copy reads the host's loudness: `ffmpeg -nostdin -i <file> -af ebur128 -f null - 2>&1 | grep -E "^ +I: +-?[0-9.]+ LUFS" | tail -1` on both, within 0.5 LU.
- **Sync:** the hand reaches the drawing on the word's frame and ink shows 1 to 3 frames later; that's on time. For three cues (first drawing, a middle label, the last mark) take `ffmpeg -nostdin -y -ss <t> -i <film>/out/render.mp4 -frames:v 1 <film>/out/spot-<t>.png` at the cue minus 0.2 s (nothing yet) and plus 0.4 s (pen on it), and Read them.
- **Dark skin:** Read frames from three places for any glow, bloom or blob.

### 8. Hand off

**Full film.** Read `out/captions.srt` first: on a real recording it spells names as Whisper heard them; correct the text, never the times. Write `metadata.md` (`## Titles` with three, `## Description` in a code block, `## Upload notes`), with calls to action from the profile. Upload notes carry **altered content: Yes** if the narrator is synthetic. Hand `out/final.mp4`, the corrected `out/captions.srt` and `metadata.md` to `/thumbnail-concepts` (each video's thumbnail is its own design) and `/youtube-publish`. A Short from this film is re-staged on a vertical board (`"frame": [1080, 1920]`, a new `scene.js`, the same art), never cropped; the safe-zone check covers text, art and logos only, so judge arrows and marks against the top, bottom and right strips by eye.

**Section.** Give the user the command with real paths:
```bash
python3 -I engines/whiteboard/splice.py <film> "<host export>.mp4" --at <seconds into the export> -o "<a new file>.mp4"
```
`--at` is where the window starts in the export (it snaps to a host frame). The host file is never changed and nothing is mastered here: the host masters once. A narrator section brings `vo/vo.wav` into the edit with the picture; `splice.py` is for sections over the host's own voice. The host video still passes its own review on its own footage.

**The drawing is silent.** Never add a pen or marker sound: the voice (and an optional bed) carry the audio. On the first real film, tell the user to watch the arm.

## Rules

- **`python3 -I` always.** The engine folder holds a `trace.py` that shadows Python's own; the scripts put their folder on the path themselves.
- **A step says the build is stale:** an input changed after `film`. Run `film` again; never edit `build/jobs.json` or `film/index.html`.
- **Whisper (small model) is the clock.** The first `timeline` loads it; an empty result means the voice file or its window is wrong, not the scene.
