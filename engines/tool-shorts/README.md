# tool-shorts engine: narrated kinetic-type Shorts

Makes native 1080x1920 Shorts in one look: an off-white canvas with a faint dot grid, kinetic type that IS the caption (light grey connective words, heavy black keywords, italic accents, a few words at a time on the narrator's clock), and code-drawn cards (phone, laptop, terminal, lock screen, lists, pills) that float in on soft shadows. One accent colour. No canvas, no image generator: every visual is HTML/SVG drawn here. A plan with `WIDE = True` renders a 1920x1080 long-form in the same look.

It **imports the satire engine's narrator, timeline, music, mix and master unchanged** (`../satire`); only the picture is new. Narration is your own recording by default (one file per line, `NARRATOR = {"takes": "takes/"}`); a synthetic narrator through VoiceStudio ([github.com/debpalash/VoiceStudio](https://github.com/debpalash/VoiceStudio), formerly OmniVoice-Studio; this repo hasn't verified the install steps) is optional. `../satire/README.md` has both narration routes in full and the music licensing note: all of it applies here.

## Needs

| App | For | Required? | Without it |
|---|---|---|---|
| The satire engine at `../satire` | narration, timeline, music, mix, master | yes | nothing runs |
| Python 3.9+ with `numpy`, `soundfile`, `scipy` | every step | yes | nothing runs |
| `ffmpeg` | narration, mix, master | yes | no sound |
| Node.js (`npx`) + `hyperframes@0.8.185` | `check`, `sheet`, `render` | yes | no film |
| A microphone, or macOS `say` for a stand-in | narration recorded by you (the default) | one of the two narration routes | |
| VoiceStudio (local app, 127.0.0.1:3900) + your `narrator/ref.wav` | a synthetic narrator instead of your recording | no | record the lines yourself |
| ImageMagick 7 | `sheet`, `thumbs.py` | for review sheets | none |
| Google Chrome or Chromium | `thumbs.py` | for thumbnails | none |
| `yt-dlp` | `overlap.py` | only for the originality check | skip it |

## A Short

```
my-short/
  plan.py          shots of marked-up narrator lines plus at most one visual each (you write it)
  components.py    optional: this Short's own cards, COMPONENTS = {kind: C_fn} and CSS = "..."
  metadata.md      optional: titles + description, for overlap.py
  takes/           your narration: 001.wav, 002.wav, ... one recording per line, in plan order
  thumbs.py        thumbnail CONCEPTS for ../thumbs.py (copy the example's)
  narrator/        optional, VoiceStudio only: this Short's own voice (ref.wav + ref.txt)
  -- generated --
  beats.json, captions.srt, vo/, film/, out/
```

Start from `examples/hello/` (`plan.py`, `thumbs.py`, `README.md`, `.gitignore`).

## Quick start: build the sample without any voice app

Run from `engines/tool-shorts/`. On a Mac, `say` makes stand-in takes; or record the three lines yourself as `takes/001.wav` to `takes/003.wav`. No audio ships with this repo.

```bash
P=examples/hello
python3 -I build.py $P takes                    # writes $P/takes/lines.txt: 001.wav<TAB>words, one row per line
while IFS=$'\t' read -r f text; do say -o "$P/takes/$f" --data-format=LEI16@48000 "$text"; done < "$P/takes/lines.txt"
python3 -I build.py $P timeline film check sheet render mix master
```

Takes are named by the line's number in plan order across every shot (`001.wav` first); record the words as spoken, without the `*` and `_` markers (`lines.txt` already has them stripped). If a line is added, removed or reworded, `timeline` stops and names the takes that no longer match; re-record them and run `takes` again.

## Build

Run from `engines/tool-shorts/`:

```bash
python3 -I build.py examples/hello takes                  # the takes to record -> takes/lines.txt
python3 -I build.py examples/hello timeline film check   # narration (your takes, or VoiceStudio) -> beats.json, vo/ -> film/index.html -> hyperframes check
python3 -I build.py examples/hello sheet                  # one real frame per shot -> out/sheet.jpg
python3 -I build.py examples/hello music                  # the bed from MUSIC (or none)
python3 -I build.py examples/hello render mix master      # out/final.mp4 at -14 LUFS
python3 -I thumbs.py examples/hello                       # <short>/thumbs.py CONCEPTS -> out/thumbs/*.png + sheet.jpg
python3 -I overlap.py <short> --source @SomeChannel      # needs <short>/metadata.md; --source = the channel whose style you modelled
```

`overlap.py` compares your titles and description (`metadata.md`, between `## Titles` and `## Upload notes`) with the source channel's Short titles, top descriptions and captions, fetched fresh by `yt-dlp`. Exit 0 = no shared 3- or 4-word runs, 1 = reword the runs it names, 2 = the fetch failed, so the check is unverified. Every script here takes `--help`.

## Plan vocabulary (`plan_kit.py`)

- `kshot(key, lines, visual=None, zone="top"|"center"|"low", hold=0)`: in a line, `*word*` sets heavy black type and `_word_` sets italic. The markers are stripped before the narrator reads the line.
- `vis(kind, **moments)`: a card from `film.COMPONENTS` or the Short's `components.py`. Each `<name>_at` moment is a time spec (`V(i)`, `VS(i, off)`, `END()`).
- `SFX(name, at, vol)`: the satire engine's synthesized effects (`../satire/sfx.py`).
- `film.COMPONENTS` (`hero desk split qr bullets photo agents reconnect notif ports plans chair`) are worked examples from one Short about driving a coding agent from a phone. `bullets` and `chair` are generic; treat the rest as patterns to copy into your own `components.py`, prefixing their kinds and CSS classes per Short so several Shorts build at once without editing `film.py`.
- Long-forms: `WIDE = True` routes to `film_wide.py`. Type and card sit side by side or stacked, cards enter from the right and leave to the left. `FEATURES = {shot key: label}` draws a "3 of 17" counter, `STOPS` ends it. Cards go in `components.py`, drawn in the same 1080x860 box.

## Rules

- **Word timing is character-weighted inside each measured line,** not forced alignment. If a word lands visibly early or late, split the line in the plan.
- **Put trailing punctuation inside the markers:** `*one file.*`, not `*one file*.` A mark followed by punctuation splits it into its own word.
- **Keep a line to six words or fewer if it should read as one group.** Longer lines break after `, . ? !` or at six words; a lone last word can end up on its own.
- **Text colours must clear 3:1 against the canvas.** The accent `#D9774F` does not; use `FILL` (`#B4532F`) for text and glyphs, `ACCENT` for shapes only.
- **Hold the last line at least 2 s** (`hold=` on the last shot), or `hyperframes check` flags it as unread.
- **Use fonts that exist on the render machine.** The page asks for Helvetica Neue and Menlo; HyperFrames substitutes a web font when a local one is missing, so check the sheet.
