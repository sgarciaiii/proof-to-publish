# satire engine: narrated, code-drawn films

Makes a narrated 1920x1080 film (a satire, an explainer, anything with a narrator and drawings) from two files you write, plus vertical 1080x1920 Shorts re-composed from the same drawings. Every picture is drawn in code on a canvas; every word on screen is a timed DOM element; the narrator's measured lines are the clock everything else hangs on. Change a line and everything after it moves with it.

## Needs

| App | For | Required? | Without it |
|---|---|---|---|
| Python 3.9+ with `numpy`, `soundfile`, `scipy` | every step | yes | nothing runs |
| `ffmpeg` / `ffprobe` | narration, mix, master, Shorts | yes | no sound steps |
| Node.js (`npx`) + HyperFrames CLI `hyperframes@0.8.185` (fetched by `npx`) | `check`, `sheet`, `render`, `vertical` | yes | no film |
| A microphone, or macOS `say` for a stand-in | narration recorded by you (the default) | one of the two narration routes | |
| VoiceStudio (local app, HTTP API on 127.0.0.1:3900) | a synthetic narrator instead of your recording | no | record the lines yourself |
| ImageMagick 7 (`magick`, `montage`) | contact sheets, thumbnails | for `sheet`, `vsheet`, `thumbs.py` | no review sheets |
| Google Chrome or Chromium | `thumbs.py` | for thumbnails | no thumbnails |
| `torch` + `transformers` | MusicGen music bed | no | use your own track or no music |
| `tools/shorts-cutter.py` (repo root) | `vfinish` (burns captions onto a Short) | for finished Shorts | stops at the silent `vrender` picture |

## Quick start: build the sample without any voice app

The sample narrates from your own recordings (`NARRATOR = {"takes": "takes/"}` in its `plan.py`). On a Mac, `say` makes stand-in takes in one paste; run from `engines/satire/`:

```bash
P=examples/hello
python3 -I build.py $P takes                    # writes $P/takes/lines.txt: 001.wav<TAB>words, one row per line
while IFS=$'\t' read -r f text; do say -o "$P/takes/$f" --data-format=LEI16@48000 "$text"; done < "$P/takes/lines.txt"
python3 -I build.py $P timeline film check sheet render mix master
```

Or record the four lines yourself (any app; save them as `takes/001.wav` to `takes/004.wav`). No audio ships with this repo; `takes/` is git-ignored in the examples.

## Narration: your own recording (the default)

`NARRATOR = {"takes": "takes/"}` in `plan.py`. You record one audio file per narrator line:

- **Names:** the line's number in plan order, counted across every shot from 001: `takes/001.wav`, `takes/002.wav`, and so on. `.aiff`, `.m4a`, `.flac` and `.mp3` work too.
- **The list:** `python3 -I build.py <project> takes` writes `takes/lines.txt` (`<file><TAB><words>` per line) and prints the takes still missing. `timeline` prints the same list and stops if any is missing.
- **Any format:** each take is converted to 48 kHz mono, its leading and trailing silence trimmed to 40 ms, and leveled to the same speech loudness as a generated line, so `beats.json`, `vo/vo.wav`, `captions.srt`, the mix and the master work unchanged.
- **Changing a line renumbers the lines after it.** `timeline` compares the plan with `takes/lines.txt` and stops, naming the lines that moved, rather than lay a take under the wrong words. Re-record or rename those takes, then run `takes` again.
- Record each line as spoken, in one breath, with a little room tone at each end; the pauses between lines come from the plan, not the recording.

## VoiceStudio (optional): a synthetic narrator

**VoiceStudio** is a desktop text-to-speech and voice-cloning app with an OmniVoice backend: [github.com/debpalash/VoiceStudio](https://github.com/debpalash/VoiceStudio) (formerly OmniVoice-Studio); this repo hasn't verified the install steps. The engine talks to its local HTTP API (`POST /generate`); nothing goes to a cloud service. Use it by setting `NARRATOR = {"speed": 1.0}` (no `takes`) in `plan.py`.

- **It must be running on the same machine**, listening on `127.0.0.1:3900`. Elsewhere: set `VOICESTUDIO_URL`. If it is not reachable, `timeline` says so and stops.
- **You supply the voice.** No audio ships with this repo. Put a **3 to 10 second** WAV of the narrator in `narrator/ref.wav` and its exact words in `narrator/ref.txt`. The API refuses a longer reference; the engine checks the length first and tells you. Only clone a voice you have the right to use. No recording? `python3 -I narrator.py --design "male, middle-aged, low pitch, american accent"` asks VoiceStudio to invent a synthetic voice and saves it as the reference.
- **One project, its own voice:** put `ref.wav` + `ref.txt` in `<project>/narrator/`, or set `NARRATOR = {"voice": "<folder>", "speed": 1.1}` in `plan.py`. The project folder wins over the engine default.
- **Memory leak:** the OmniVoice sidecar grows with every generation until calls fail with out-of-memory errors. The engine unloads it every 25 fresh lines (`NARRATOR_UNLOAD_EVERY`, `0` = never); the next line reloads it (about 20 s).
- **A garbled line stays garbled.** Generation is deterministic per seed, so a line that came out with a repeated phrase or a dropped word comes out the same on every re-run. Give that line a new seed in `plan.py`: `SEEDS = {"The exact line text.": 7}`, then run `timeline` again. Listen for it: a transcript match score misses short repeats.
- Every line is cached (`vo/.cache/`) by its text, settings and reference, so rebuilding costs nothing until a line changes.

## Music: your licensing call

`plan.py` picks the bed through `MUSIC`:

- `MUSIC = None` (or no `MUSIC`): no music. The mix runs without a bed.
- `MUSIC = {"file": "music/track.wav"}`: your own licensed track, any format ffmpeg reads; looped with a crossfade if shorter than the film.
- `MUSIC = {"prompt": "...", "seed": 7}`: a local MusicGen bed (`facebook/musicgen-small`). **Those weights are licensed CC-BY-NC 4.0 (non-commercial); the code is MIT.** Whether its output can sit under a monetized video is your call, not this engine's.

## A project

```
my-film/
  plan.py                     the shot list: narrator lines, cards, effects, named moments (you write it)
  film/assets/js/scenes.js    one canvas drawing function per shot (you write it)
  shorts.py                   optional: vertical Shorts, windows onto the drawings
  film/thumbs/thumbs.js       optional: thumbnail concepts (+ concepts.json)
  takes/001.wav ...           your narration, one recording per line (NARRATOR = {"takes": "takes/"})
  narrator/ref.wav, ref.txt   optional, VoiceStudio only: this project's own voice
  -- generated --
  beats.json, captions.srt, vo/, film/index.html, film/assets/{vo.wav,js/*}, film-v-<short>/, out/
```

Start from `examples/hello/` (three shots and one Short). `plan_api.py` documents the plan vocabulary: `shot()`, cards `A` (aside) `G`/`M` (speech bubbles) `L` (label) `T`/`D`/`C` (end card title, line, call), `SFX`, and time specs `V(i)` / `VS(i)` / `END()`. `satirekit.js` documents the drawing helpers (a chalk stickman, a screen-headed stickman, speech-bubble characters, a hand, a cursor, a laptop and more) on top of the capsule kit in `vendor/`. A shot named `end` gets the music lift.

## Build

Run from `engines/satire/`:

```bash
python3 -I build.py examples/hello takes                    # the takes to record -> takes/lines.txt (see Quick start)
python3 -I build.py examples/hello timeline film check     # narration (your takes, or VoiceStudio) -> beats.json, vo/vo.wav, captions.srt -> film/index.html -> hyperframes check
python3 -I build.py examples/hello sheet                    # one real frame per shot -> out/sheet.jpg
python3 -I build.py examples/hello music                    # the bed from MUSIC (or "no MUSIC")
python3 -I build.py examples/hello render mix master        # out/render.mp4, out/mix.wav, out/final.mp4 at -14 LUFS
python3 -I thumbs.py examples/hello <output folder> A B C   # code-drawn thumbnails (after the film step)
```

Vertical Shorts, each named in the project's `shorts.py`:

```bash
python3 -I build.py examples/hello vertical idea    # film-v-idea/index.html + hyperframes check
python3 -I build.py examples/hello vsheet idea      # stills with the phone's UI zones drawn on -> out/v-idea/sheet.jpg
python3 -I build.py examples/hello vrender idea     # silent picture -> out/v-idea/render.mp4
python3 -I build.py examples/hello vfinish idea     # sound from out/final.mp4 + captions -> <library>/shorts/idea.mp4
```

`vfinish` needs the long-form mastered first, and `tools/shorts-cutter.py`. The library folder is `LIBRARY` in `shorts.py`, else `$SHORTS_LIBRARY`, else `<project>/out/library`.

## What other engines import from here

`narrator.say(text, out_wav, speed=None, ref=None, seed=None) -> seconds`, `narrator.take(src, out_wav) -> seconds`, `music.build(ep, cfg, dur)`, `music.loop_crossfade(seed, target_len, xf)`, `mix.build(ep)`, `bash master.sh <render.mp4> <mix.wav> <final.mp4> [target_LUFS]`, `sfx.load(name)`, `timeline.build(ep)`, `plan_api`. The tool-shorts engine (`../tool-shorts`) imports them unchanged; keep these names and signatures stable.

## Names in the code

The capsule kit's global is `HouseDrawn` and the stickman helper is `stickGuru`: code names only, kept so scenes written against the kit keep working. The `M` card register was a second character's bubble; it is now just the warm-coloured bubble.

## Rules (each one learned the hard way)

- **Bind a per-shot resolver per shot.** A bare lambda over loop variables resolves every card against the last shot's times.
- **Keep a raised front arm off the face.** The capsule face sits on the facing side; a pose that lifts the front arm across it must raise the arms behind the head.
- **Check a long mix's transcript word count against the script.** Whisper's context carry can loop one line hundreds of times; `whisper-cli -mc 0` reads it correctly.
- **Thumbnails have no letterbox.** The bars belong to the kit's `post()`, which only runs inside `K.frame`.
- **Give ImageMagick `montage` an explicit font** (`MONTAGE_FONT`) on systems where it errors without one.
- **A `(text, gap)` tuple on a shot's first line replaces that shot's `pre`.** To hold silence before a line, make the first line a plain string and set `pre`.
- **A canvas `filter` costs one layer per draw call.** In a portrait Short, skip drawing outside `window.SATIRE_VIEW` and filter a complex copy once as an image, or `hyperframes check` runs past its time budget.
- **Put a caption's full stop outside a closing quote** (`CAPTION_FIX` in `shorts.py`): the caption burner ends a line only on a word ending `. ? ! ,`.
- **GSAP `seek(t)` suppresses callbacks.** To time a page, use `seek(t, false)` and read a pixel back.
- **Append new sound effects to the end of `sfx.ORDER`.** Each effect's seed is its position; inserting one changes every later effect's sound in every film.
- **Render from a local internal disk.** Renders from some external drives fail with ENOENT.

## Licenses

The engine is MIT (repo `LICENSE`). `vendor/capsule.factory.js` wraps `core.js` from cth9191/animate (MIT, `vendor/LICENSE-animate.txt`, commit in `vendor/UPSTREAM-COMMIT`) with the capsule figures written for this engine.
