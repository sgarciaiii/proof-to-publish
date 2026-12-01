# STATE 5: Production

Read in full before generating or capturing anything. Covers the lanes, visuals, voiceover, assembly, the pre-render gates, the design review, and music and mastering. The project folder (SKILL.md → The project folder) must already exist; everything below writes into it.

## 5.0.5 Voiceover status [GATE]

Ask: **"Is the take clean enough to use as the voiceover, or are you re-recording it?"** and wait. This is not "you or a clone": the narration is your voice either way. The only branch is whether the existing take ships or you record another pass of your own arranged words.

## Lanes (after the shot-list lock and the voiceover answer)

Capture/stills and the thumbnail don't need the voiceover, so start them in parallel (several subagents in one message):

- **Lane 1: capture + gap-fill stills.** `[FACE]`, `[SCREEN-REC]` and `[REAL-BROLL]` rows are your capture: hand over the locked list of what to shoot (device, angle, what must be visible or running) and wait for the files in `hyperframes/`; don't poll. `[CHARACTER]`, `[SCENE]` and `[PROP/INSERT]` rows are generated (below). Verify every generated beat produced a file and report misses.
- **Lane 2: voiceover.** Not a generation lane. Say where the file goes (`hyperframes/vo.wav`) and wait for confirmation.
- **Lane 3: thumbnail.** Execute the STATE 2 concepts (`/thumbnail-concepts` if you have it, compositing with `tools/thumbnail.py`), using only the profile's **Thumbnails → Sources, in order**, then score with `/youtube-thumbnail-review` and report the winner and runner-up. Every concept carries the profile's thumbnail signature before anything is generated; a concept without it fails the review's camouflage test by construction.

Assembly waits for Lane 1 and the voiceover file, runs in the main thread, and renders once. Music comes after assembly.

## 1. Visuals

- **Generated stills** (gap-fill only, sparingly): use whichever engine you have.
  - **Antigravity CLI (`agy --print "<prompt naming the reference image>"`):** scriptable. Name the reference image in the prompt to lock a recurring character. Don't pass `--print-timeout` or `--add-dir`: they derail it into exploring the folder instead of drawing. It reports the size you asked for, not always the size it made; check the file with `ffprobe`.
  - **Google Flow:** best for hero-quality stills and reference-locked characters; browser-driven.
  - **Cloudflare Workers AI (Flux):** free daily allowance, fully scriptable, no reference locking (not for a recurring character). It returns HTTP 429 when the day's allowance is gone; budget a long video's stills as one day's quota.
- Save every still to `hyperframes/beat-NN.png`, named by beat number so assembly finds it.
- **Real footage first** whenever both could cover a beat (profile permitting).
- **HDR phone footage** forces HyperFrames into a slow HDR render path: tone-map clips to SDR first, and render with `--sdr`.
- Never touch a paid video-generation tier without the user's explicit go for that cost.

## 2. Voiceover

- **The take is the voiceover** if it's clean. Don't ask for a second read of the same words for no reason. A re-record is your own arranged words, never Claude prose.
- **TTS pickups** (VoiceStudio or any local TTS) only for short, flat, factual lines. Check the server first; generated audio usually comes back at a different sample rate (resample to 48 kHz) and a different loudness from the take (measure both with `loudnorm=print_format=json`, then `volume=<diff>dB` on the pickup) so the seam doesn't jump.
- **Normalize immediately, every time, before assembly:**
  ```bash
  ffmpeg -i vo.wav -af loudnorm=I=-16:TP=-1.5:LRA=11 -ar 48000 vo-normalized.wav
  ```
  Report before/after LUFS. Assembly uses `vo-normalized.wav`, never the raw file. Home recordings routinely land 10 dB quiet.
- **Word timing** for the edit: see `build-standards.md` §2 TIMING; it must pass `tools/check-word-timing.py` before any cue is timed from it.

## 3. Assembly (main thread, render once)

Hand Claude Code the stills/footage folder, `vo-normalized.wav`, and the shot list. **Time every beat, move and overlay to the real voiceover**, not the STATE 4 estimates. Execute the table; don't add on-screen elements it didn't specify.

### 3-pre. Install the picks before authoring anything

Open the `## Tool + source assignment (STATE 4d)` block and materialize every sourced beat:
```bash
PROJ="$OUTPUT_FOLDER/hyperframes/<project>"     # must hold hyperframes.json
npx --yes hyperframes@0.8.185 add <name> --dir "$PROJ" --no-clipboard --json        # ← catalog: <name>
mkdir -p "$PROJ/compositions/components"
cp "<your skinned-copies folder>/<name>.html" "$PROJ/compositions/components/"   # ← house: <name>
# ← port: author $PROJ/compositions/components/<slug>.html, seek-safe
```
Mount items as built (`data-composition-src`), set their variables, apply the profile's brand tokens, and apply the CTA colour rule. **A beat is hand-authored only if its line says `← author`.** Re-deriving a picked component "from its technique" instead of mounting it is how a build passes the check with dozens of picks installed and one used.

### Authoring

Read `build-standards.md` §2 first and paste the profile's **Brand tokens** into every composition's `:root{}`.
- **Face-first:** cut on the face per FULL / SIDE / OUT, timed to the voiceover; camera motion only on the stills around it.
- **Real footage:** cut between clips; never pan over real footage, cut it. Camera motion is for stills only.
- **Stills:** slow push-ins, pans, parallax (separate character and background layers for 2.5D if you generated them that way), plus pose-variant cuts.
- **Graphics:** key-phrase callouts, number bombs, mechanism diagrams, only where the direction pass put them.
- **If you author through the `hyperframes` skill,** it doesn't know these rules: carry them into its spec explicitly (the brand tokens, all three pre-render gates below, the STATE 4d source block as an `ASSETS:` list, the required elements, the CTA colour rule).
- **Launch a long render as a background task,** never `cmd &` inside a foreground call: when the call returns, its process group dies and the render cancels mid-way (`render_cancelled_parent_exited`), which looks like a content failure.

## 3b. Pre-render gates (run them; don't eyeball)

```bash
python3 tools/motion-density-check.py "$PROJ/index.html"
python3 tools/frozen-footage-check.py "$PROJ/index.html"
python3 tools/prebuilt-check.py "$OUTPUT_FOLDER" --project "$PROJ"
```
- **Motion density:** non-zero = a beat sits more than 4 s with nothing changing. It follows sub-compositions.
- **Frozen footage:** non-zero = a video clip sits on dead source inside the window that will actually render. **The two are complements:** the motion check counts a playing clip as motion, so a clip on frozen source passes it by construction. Thresholds: fail under 1.0 unique frames/s, warn under 3.0 (a deliberately slow pan lives in the warning band; normal live footage is 20 to 30).
- **Pre-built:** non-zero = a sourced beat's file isn't in the project, or an authored beat has no logged miss. Install the item or fix the block; never edit the checker.

**Required elements, every long-form:**
- [ ] A cold open of 4 s or less that is not screen recording. When packaging planned a hover hook, frame 0 is the thumbnail's composition; if the thumbnail changes after the build, rebuild scene 1.
- [ ] A visual ask landing ON every voiced ask (YouTube red `#FF0000` + white).
- [ ] An end band with the channel name and subscribe, with footage still running behind the end-screen zones.
- [ ] Optional: a short sound on each ask (a sting or pop of your own).

**Shot discipline:** no shot over about 10 s; every still gets a move; every card 8 to 10 s, then cut away. Generate gap coverage from the timeline; never hand-place spans (that is how a floating ask ends up over seconds of black).

## 3c. Design review by the orchestrator (before you show anyone)

The gates are structural; none judges design. A scene author reviewing its own scene catches collisions, not "this frame is mostly empty", because it has nothing to compare against. So the orchestrator runs an independent pass:
1. `npx hyperframes snapshot <project> --at <every ≤6 s across the film>` and look at every frame for: sparse frames (a caption on an empty canvas, a tiny hero), dim leftovers lingering, component demo defaults on screen (stock labels, placeholder panels, off-palette colours), glows the profile bans, connectors over text, clipping at the frame edge, and the profile's **Layout grammar**.
2. Send each finding back to whoever owns the scene, with exact master times; snapshot again.
3. Render a draft and run `python3 tools/frame-content-check.py <draft.mp4>`: sampled snapshots miss empty stretches that fall between samples. Its EMPTY test is brightness, so a dim-but-visible grid fails; give such beats a bright anchor.
4. **Read the render log.** Any `sub_timeline_readiness_timeout` is a FAIL even though the render exits 0: every composition it names never registered and rendered frozen or blank. Snapshots and preview can't show this (see the instance-scoping and timeline-less traps in `build-standards.md`).

## 4. Music and master

- **YouTube Audio Library** (in Studio): free, filter by mood; most tracks need no attribution, and the ones that do say so. Or **MusicGen** (local generation): its weights are CC-BY-NC, so using its output on a monetized channel is a licensing decision for you to make. Or your own licensed track.
- Music supports pacing under the voice; duck it well under the narration (roughly -20 to -25 dB below the voice for teaching content).
- **Master the finished mix to -14 LUFS integrated, true peak ≤ -1 dBTP.** This is separate from, and after, the -16 LUFS voiceover normalize. AAC inter-sample peaks run hot, so aim near -1.6 dBTP before encoding.
