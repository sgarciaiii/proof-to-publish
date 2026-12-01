---
name: shorts-cutter
description: >-
  Turns a long-form video (or its audio) into correctly formatted 1080x1920 YouTube Shorts for one of your
  channels: motion graphics re-rendered vertical (never cropped), talking-head letterboxed with captions in
  the black bar, stills reframed to fill, word-by-word captions burned on in the channel's colours, plus a
  matching 1080x1920 thumbnail per Short. Stops at finished files and hands them to /youtube-publish.
when_to_use: '"/shorts-cutter", "cut shorts from this", "make shorts from the long-form".'
---

**Solves:** cutting standalone 1080x1920 Shorts from a long-form with the right reframe for each kind of source (re-render, letterbox or fill), captions burned in the channel's colours, and one basename-matched thumbnail per Short, ready for `/youtube-publish`. **Does NOT cover:** uploading, scheduling, pinning or the Related video field (`/youtube-publish` and the Studio skills own those); judging the thumbnails (`/youtube-thumbnail-review`, 9:16 mode); writing new hooks or scripts; retro-thumbnailing Shorts already published. **Failure mode if misapplied:** cropping a motion-graphics render to 9:16 instead of re-rendering it (text gets sliced); cutting a Short with no parent long-form to point back to (it grows nothing); or burning captions in the default colours on a channel whose profile names others.

# Shorts Cutter

## Needs

| App | For | Required? | Without it |
|---|---|---|---|
| ffmpeg / ffprobe | every cut, reframe, caption burn and check | yes | nothing runs |
| `tools/shorts-cutter.py` (this repo) | reframe + karaoke caption burn, one clip or a batch | yes | hand-roll ffmpeg filters (not recommended) |
| `tools/verify-media.py` (this repo) | contact sheet, phone safe-zone sheet, transcript, silence map, specs | yes | no done-condition; don't hand off |
| A heavy static caption font (e.g. Avenir Black on macOS) | burned captions | yes | libass falls back silently to a thin face |
| HyperFrames (`npx hyperframes`, Node) | re-rendering HyperFrames motion graphics vertical | only for HyperFrames sources | re-author the graphic another way, never crop it |
| Remotion (`npx remotion`) | re-rendering Remotion motion graphics vertical | only for Remotion sources | same |
| Whisper (`npx hyperframes transcribe`, or `whisper-cli`) | word-level timings for cut points; verify transcript | strongly recommended | cuts land mid-word; verify transcript is skipped |
| Headless Chrome (via `tools/thumbnail.py`) | rendering an HTML thumbnail card | only for the HTML fallback | use a real frame |
| Image generator: Google Flow / Antigravity (`agy`) / Cloudflare Workers AI (Flux, `tools/flux-image.py`, needs `CLOUDFLARE_WORKERS_AI_TOKEN`) | a generated vertical thumbnail | optional | real frame or the HTML card |
| Pillow (`pip install pillow`) | exact-size fix after Flux | only with Flux | |

## Step 0: Resolve the channel

The channel is a slug from `channels.json`. If the request or the folder does not make it unambiguous, ASK. Read `profiles/<slug>.md` for:
- **Shorts → Caption colours** (`highlight`, `base`, `bg` as hex without `#`). No entry → ask; don't ship the engine defaults on a channel that has its own colours.
- **Shorts → Thumbnail source order** (which of real frame / generated / code-drawn comes first).
- **Shorts → Burned captions** (on, or off for films with no narration: text cards over music already carry the words, so a caption bar would print nothing or double them).
- **Never say** and **Persona** (before writing any hand-off copy).

Every op downstream gates on that slug's `channel_id`; never on a browser avatar.

## What it produces

```
long-form ─► [cut · reframe · caption · thumbnail] ─► <shorts folder>/*.mp4 (1080x1920)
                                                     + <shorts folder>/thumbnails/<same basename>.png
                                                   ─► /youtube-publish
```

**Output location.** Shorts belong to their parent. Write them to a `shorts/` folder inside the parent video's project folder (wherever the user keeps it), thumbnails in `shorts/thumbnails/`, never in a scratch dir or the repo. If the parent has no project folder yet, ask where it lives.

## Input

| Form | Behavior |
|---|---|
| `/shorts-cutter` | Ask: "What's the source long-form (video or audio path), and is there an SRT?" No SRT: make one from the master's audio with `npx --yes hyperframes@0.8.185 transcribe <audio.wav> --to srt -o subtitles.srt`, then proofread it (Rules below). |
| `/shorts-cutter <path>` | Start with that source |

Also settle **which windows** to cut (start/end each) and **each window's source type**: that decides the reframe. If approved hooks and timestamps already exist, go straight to Step 1.

## Step 1: Classify each clip's source type (this is the whole decision)

**Motion graphics are remade to fit 9:16, never cropped. Talking-head video and Ken Burns stills are reframed.**

| Source of the clip | Reframe | How |
|---|---|---|
| **Remotion motion graphics** | Re-render vertical, do NOT crop | Duplicate the composition at `width={1080} height={1920}`, adjust the layout, `npx remotion render <CompositionId> out/<short>.mp4` |
| **HyperFrames motion graphics** | Re-render vertical, do NOT crop | Copy `hyperframes-vertical-starter/` (next to this file), edit the copy, render (below) |
| **Talking-head video** | Letterbox + captions in the black bar | `tools/shorts-cutter.py --mode letterbox` |
| **Generated stills / Ken Burns clips** | Reframe to fill (scale-to-cover) | `tools/shorts-cutter.py --mode fill` |
| **Screen recording** | Letterbox (UI must stay readable) or fill (one region matters), per shot | `--mode letterbox` / `--mode fill` |
| **Already-vertical render** that needs captions | Caption burn only | `tools/shorts-cutter.py --mode passthrough` |

A Short that mixes source types (a talking-head cold open + a motion-graphic payoff): cut each segment in its own mode, then concatenate. Never force one mode across a mixed clip.

### HyperFrames vertical

```bash
cp -R .claude/skills/shorts-cutter/hyperframes-vertical-starter <work dir>/<short>
# edit the copy: kicker, #h1-a / #h1-b, sub, ghost, data-duration, the --accent / --base colours
cd <work dir>/<short>
npx --yes hyperframes@0.8.185 check
npx --yes hyperframes@0.8.185 render --quality high --output <short>.mp4
```
- **Phone legibility floor:** no text under 34 px in a 1080x1920 composition (a kicker with wide tracking may sit near 30 px). A Short displays at about 0.36x on a phone, so 28 px is about 10 pt.
- Diagrams span the safe width (x 80 to 900), never a narrow left column. Panels arrive WITH their content, never blank for seconds.
- Leave about y 1200 to 1528 empty for the burned captions (the engine burns at MarginV 400; the caption box bottom is about y 1528).
- **HyperFrames contract (each one costs a render cycle):** a standalone composition puts content directly in `<body>` (no `<template>` wrapper; that is only for mountable sub-compositions), loads GSAP in `<head>`, and sets size with `data-width` / `data-height` on `#root` plus `data-start="0"`. GSAP outside a `<template>`-wrapped composition fails lint with `missing_gsap_script`, so match the starter's host pattern. Multi-scene: author sub-compositions, mount them from a 1080x1920 `index.html` host, snapshot before rendering.
- A re-authored vertical is hand-built, so the Shorts UI zones (Step 3) are on you: must-read type between y 270 and y 1536, and off the right 130 px.

## Step 2: Cut, reframe, caption

**Single clip:**
```bash
python3 tools/shorts-cutter.py "<source.mp4>" --mode letterbox \
  --start 0:35 --end 1:12 --srt "<subtitles.srt>" \
  --highlight <hex> --base <hex> --bg <hex> \
  --name 01-hook --out-dir "<shorts folder>"
```

**Batch (preferred for a set):** a `plan.json`, run once:
```json
{
  "source": "exports/video.mp4",
  "srt": "subtitles.srt",
  "out_dir": "<shorts folder>",
  "brand": {"highlight": "<hex>", "base": "FFFFFF", "bg": "<hex>"},
  "clips": [
    {"name": "01-hook",   "mode": "letterbox",   "start": "0:35", "end": "1:12"},
    {"name": "02-payoff", "mode": "passthrough", "start": "0:00", "end": "0:34", "source": "shorts/02-vertical.mp4"},
    {"name": "03-still",  "mode": "fill",        "start": "3:04", "end": "3:40"}
  ]
}
```
```bash
python3 tools/shorts-cutter.py --config "<shorts folder>/plan.json"
```

- **The `brand` block is how a batch gets the channel's caption colours** (from the profile). Omit it and the engine's defaults ship, which are right for no channel in particular.
- **Precedence:** an explicit `--highlight/--base/--bg` wins over the JSON's `brand` block and prints an `OVERRIDES` line naming both values. No override line with a flag passed means the JSON already agreed.
- **Caption face:** a heavy static face at size 108 by default; the per-line character budget is derived from the size, so `--fontsize N` is safe and a hardcoded line budget anywhere else is not. **Before changing `--font`, run `fc-match "<name>"`** and confirm it returns that heavy face, not a fallback such as Verdana. A variable font gives libass only its Regular instance, so a "bold" variable face ships thin captions; a font not installed system-wide falls back silently.
- **Filler-cut media:** if ranges were removed from the media but the SRT is on the original timeline, pass the kept ranges: `--keep-segs '[[35.1,57.9],[89.0,108.9]]'`. Omit it when SRT and media share a timeline.
- **`--dry-run`** prints the ffmpeg commands without rendering.

## Step 3: Verify every Short (the done-condition)

```bash
python3 tools/verify-media.py "<short>.mp4" --expect 1080x1920 --phone
python3 tools/frame-content-check.py "<short>.mp4"     # re-rendered verticals: no blank or frozen stretch
```
Exit 0 is a pass. Exit 3 means the media passed but no transcript was made, so what the audio says is UNVERIFIED: not a pass.
`--phone` writes a 360 px-wide sheet with YouTube's Shorts UI zones shaded red (top 14%, bottom 20%, right 12%). Nothing must-read sits in red: not a caption, a number or the payoff word.

**A green exit code does not satisfy the gate.** Read the contact sheet, read the transcript, then read them **against each other**: for every noun the voice names, the frame at that moment must show it, at a size a phone viewer can see. If the voice names it and the frame doesn't show it: punch in, pick another window, or drop the line. Specs passing proves only that the file is a file. *A check that cannot return a surprising answer is a ritual, not a check.*

Why each check exists:
- **Contact sheet, not one frame:** a defect can run from 9 s to the end and miss a single spot check.
- **Transcript:** what the audio really says, not what an auto SRT claims.
- **Caption text is a burn, not a draft:** a burned recognition error is unfixable without delete and re-upload. Proofread the SRT against the audio BEFORE rendering.
- **Silence map:** pacing; a missing breath before the payoff shows up as a measured gap.
- **Sidecar check:** a same-basename `.ass` or `.srt` next to the `.mp4` makes some players draw it over the burned captions (doubled text).
- **SAR:** letterbox `scale=1080:-2` can yield a non-square SAR (1216:1215) that fails concat against square-pixel renders; add `setsar=1`.

`ls` the actual MP4s before calling anything done: after a long run or a context reset, the plan can say "done" while the disk says otherwise.

## Step 4: One thumbnail per Short

Custom thumbnails work on Shorts (`thumbnails().set()` through the uploader). Where a Shorts thumbnail is seen: search, browse shelves, suggested rows and the channel's Shorts grid, never the swipe-through feed. It only pays if the channel's Shorts get search or shelf traffic; it's a cheap render, not a proven lever.

**Source order follows the channel's long-form thumbnail lane** (profile → Shorts → Thumbnail source order). A channel whose long-form tiles are real frames keeps real frames on its Shorts; don't collapse every channel into "generate first".

| Source | How |
|---|---|
| **Real frame** | `ffmpeg -ss <t> -i "<source>" -frames:v 1 -q:v 2 "<shorts folder>/thumbnails/<basename>.png"`. Pull from the long-form when the Short's own frames are mid-motion: a graded source frame beats a compressed vertical re-render |
| **Generated, 9:16** | Google Flow or `agy` at vertical, with the same character/face references the long-form uses so the Short doesn't look like another channel |
| **Flux (unattended fallback)** | `python3 tools/flux-image.py "<prompt>" --width 1080 --height 1920 --out "<thumbnails>/<basename>.png"`. No reference lock: scene, prop and abstract plates only, never a character or a real face |
| **Code-drawn** | For an animated channel, the film's own drawing code at 1080x1920: matches the characters exactly |
| **HTML card (last resort)** | `python3 tools/thumbnail.py <card.html> --out "<thumbnails>/<basename>.png" --width 1080 --height 1920`. A clean text card beats a bad photo |

**Flux rules:**
1. **It does not return the width you asked for.** 1080 is not a multiple of 16, so `--width 1080` comes back 1072 wide. Fix it to exact: `python3 -c "from PIL import Image; Image.open('<f>.png').resize((1080,1920), Image.LANCZOS).save('<f>.png')"`. A 1072-wide "1080x1920" tile is the defect; the 0.7% stretch is invisible.
2. **Output moderation (error 3030) is prompt-sensitive, not model-specific.** A benign prompt can trip it on the default model. Reword in plainer, more literal object language and re-run; switching models is not the fix.

**HTML card rules:**
- Image paths inside the HTML resolve from the HTML file's own folder (`tools/thumbnail.py` renders a temp copy beside it). The wrong prefix renders a blank box with no error.
- Any shared card carries fixed colours and possibly a fixed handle. Check it and set them to this channel before rendering; never ship another channel's colour or handle.
- Two elements, not seven: a vertical shelf tile has room for a subject and a few words. Words over about 9 characters clip in a card with no shrink-to-fit; pick a shorter word or break the line deliberately.
- **Templates are layout assist, never template output.** Every tile is designed for its own Short.

**Naming:** the basename matches its MP4 (`one-pan-trick.mp4` → `thumbnails/one-pan-trick.png`). A generator's export dropped in unrenamed breaks the hand-off silently.

**Gate:** Read every rendered PNG, then run `/youtube-thumbnail-review` in 9:16 Short mode on each. Don't re-derive its criteria here.

## Step 5: Hand off to /youtube-publish

> N Shorts ready in `<folder>` (all 1080x1920, audio verified, captions burned), each with a matching thumbnail in `<folder>/thumbnails/`. Run `/youtube-publish` on them, channel `<slug>`.

- Name each thumbnail explicitly (`--thumbnail "<thumbnails>/<basename>.png"` per Short), or the render sits unused.
- Put `Full video: <parent title or URL>` in each Short's description: `/youtube-studio-related-video` reads it to link the parent.
- Remind the caller of the publish rules: Shorts go up scheduled-private and staggered (one at a time, not a batch going live together); a scheduled Short isn't rescheduled casually.
- **Don't retro-thumbnail a published Short from here.** An API thumbnail write cancels a running Studio Test & Compare; the uploader refuses without `--no-ab-test` for that reason. Backfilling old Shorts is a separate, deliberate action.

## Rules (hard-won)

- **Never trust an auto SRT for voice cut points; get word timings first.** Auto SRTs drop and mangle words while keeping rough segment timing, so a cut from one lands mid-word.
  ```bash
  ffmpeg -ss <t> -t <dur> -i <master> -vn -ac 1 -ar 16000 -c:a pcm_s16le probe.wav
  npx --yes hyperframes@0.8.185 transcribe probe.wav --model large-v3     # word-level transcript.json
  npx --yes hyperframes@0.8.185 transcribe probe.wav --to srt -o probe.srt   # the SRT the cutter's --srt takes, if you don't already have the video's caption file
  ```
  Small Whisper models can fail silently on real speech (a handful of words for 17 s, one word spanning 15 s); use a large model. Cut on the word boundary, then prove the cut by transcribing the finished segment back.
- **Segment seams need a breath.** Hold about 1.2 s after a payoff line and give the next card about 0.4 s of silence before its voice. Check with `silencedetect`, which logs at INFO: `-v error` hides it and looks like "no silence found". `adelay` after an input `-ss` does not produce leading silence; use `anullsrc` + `concat`.
- **There is no crop path.** Motion graphics re-render; talking-head letterboxes; stills fill.
- **Silent audio:** never ffmpeg's bare AAC default (near-zero bitrate). Cut paths pass `-b:a 192k`, mux paths `-c:a copy`, and every output is bitrate-checked (`verify-media.py` fails under 100 kbps).
- **No parent, no Short.** A Short is a teaser for a long-form. If one has no parent, stop and ask why it exists.
- **A pre-cut clip needs its own rebased SRT.** `--start/--end` seek the media AND filter the SRT on the same numbers, so a vertical re-render of a window (media starts at 0, SRT on the long-form clock) gets "Caption words in range: 0". Write a per-Short SRT shifted to 0 and run passthrough with `--start 0`. A cue that ends past `--end` is dropped whole: clamp the tail cue. `--audio` is stream-copied, so hand it AAC, not WAV.
- **Cut a Short's audio on word timestamps, not beat boundaries.** A 0.25 s lead-in catches the previous line's tail, and a trailing 1.5 s of breath makes Whisper hallucinate text ("Thank you.") in the verify transcript. Check a suspicious tail with `volumedetect` in 0.2 s slices before calling it speech.
- **`fill` on a silent source:** stills exported without audio render silent; the tool flags `CHECK AUDIO`. Mux the voice in before hand-off.
