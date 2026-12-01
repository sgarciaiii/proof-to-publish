# Build standards: direction layer, composition rules, traps

<!-- contents: generated from this file's headings; regenerate after adding one -->
**Contents**

- 1. Direction layer: direct each beat before building
- 2. Composition standards (pre-render quality gate)
  - Pre-built first, then author
  - Fonts (the most common bug)
  - Background
  - Animation: every element choreographed in
  - Call-to-action elements
  - Scale
  - Timing: word-level sync
  - Footage presence: FULL / SIDE / OUT
  - Scene checklist (not done until every box checks)
  - Post-render gate (on the encoded MP4, every render)
- 3. HyperFrames traps (each one rendered wrong while checks passed)
<!-- /toc -->

§1 is read at STATE 4 (direction pass). §2 is read at STATE 5 before any composition is authored. §3 holds HyperFrames traps that each broke a real render while every check passed. Channel-specific colours, fonts and layout come from the profile (**Brand tokens**, **Layout grammar**), never from this file.

**The adaptation:** the real footage (the face, the screen recording, the hardware) is the A-roll. Everything here decorates or punctuates it; nothing replaces it.

---

## 1. Direction layer: direct each beat before building

**A visual is a retention device, not decoration.** It lands on the key word, number or concept. If it isn't doing a retention job, cut it; the footage keeps rolling.

**Most lines get no overlay.** Over-animating is the most common amateur tell.

**Name each visual beat's retention job:**

| Job | Example | Treatment |
|---|---|---|
| Number bomb | "it wrote 1,400 lines in 9 minutes" | big number, lands ON the spoken number |
| Claim | "everyone says this can't be done; mine did" | key-phrase callout |
| Evidence | the recording of it working or breaking | full-frame footage, the receipt; no overlay |
| Mechanism | "it broke because the refresh fires twice" | diagram or animated flow |
| Consequence | "skip this and the backups silently stop" | short consequence caption |
| Bridge | "that fixed it. But it caused something worse" | clean cut, no graphic; the line is the hook |
| Payoff | the thing working at the end | hold the footage, let it breathe |

**Default teaching shape: CLAIM → EVIDENCE → MECHANISM.** State it, show the real receipt (never faked, never reduced to a card), then explain why with a mechanism visual. It maps onto mission → problem → process → payoff.

**Timing:**
- Still, scene and card beats: a visible change every 2 to 4 s (a pose-variant cut, an insert, a push-in acceleration, a text entrance). A still that just sits is the failure.
- Screen-recording beats keep breathing room (6 s+ with no overlay is fine); the live recording is the change.
- After posing a question, hold 1 to 2 s before the answer visual. Numbers and payoffs get the strongest entrance.
- Chain sections with a but/therefore bridge line; never hard-stop.

**Line discipline:** split voiceover lines over 30 words at a clause boundary; aim for 20 to 30 words per table row.

**Output per beat:** `beat # → retention job → treatment (footage / still / graphic / none) → what it shows → camera move`.

---

## 2. Composition standards (pre-render quality gate)

### Pre-built first, then author
Source every graphic beat fresh per video, in order: the HyperFrames catalog (query the job in plain English, look at real previews), then a port from a component site, then hand-authoring with the miss logged (SKILL.md STATE 4d). A pre-built item is calibrated, never shipped as its demo: brand tokens into its `:root`, literal font names, copy replaced, the CTA rule applied. Mount the item itself; don't have someone re-derive it.

**Skinning catalog items to your accent:** most catalog items read shared tokens, so one override on the index root skins them together: `#root { --brand:<accent>; --accent:<accent>; --hf-ui-accent:<accent>; }`. Items that hard-code colours or redeclare tokens on their own root don't take it and need an edited copy; light-theme items need a full dark reskin, not a colour swap. Check each new pick with a before/after snapshot: pixel-identical means the override didn't reach it. Keep edited copies in a folder of your own and reuse them only when a later video picks the same item on merit.

### Fonts (the most common bug)
- Load fonts in `<head>` with a `<link>` (Google Fonts or local files). Assume nothing is installed: an unloaded font silently falls back to a system face.
- Use **literal font names** in CSS (`font-family:"JetBrains Mono",monospace;`), **never `var(--font)`** for a font family; the compiler silently falls back. Tokens are fine for colours and radii.

### Background
Full-frame graphic scenes get a layered ground (the profile's: for example a dark base, a low-alpha accent layer, a faint grid or grain), breathing slowly (scale 1 → 1.05 over the scene). Footage beats need none. If the profile bans glows or blobs, none appear anywhere.

### Animation: every element choreographed in
- Titles: `y:60, opacity:0, back.out(1.5)`. Bars and underlines: `scaleX:0→1, expo.out`. Groups: `stagger`. Numbers: count up. Stamps (FAILED / SHIPPED): `scale:1.8→1` plus rotation, `back.out(2)`. Pulses: finite `yoyo`, never `repeat:-1`.
- Vary at least three eases per scene; overlap different elements' exits and entrances by 200 to 300 ms, so there are no empty frames.
- **Text replacing text in the same slot is sequential:** the outgoing line is at least 95% gone before the incoming one lands, or the viewer reads a double exposure. Check by snapshotting each swap time, not by watching at speed.
- **Masked rises start low enough:** text rising through a mask starts at least 140% of its own height below the edge, or glyph tops peek through on the first frame.

### Call-to-action elements
Any like/subscribe graphic (buttons, rings, pills, end-band elements) renders in **YouTube red `#FF0000` + white**, never the channel accent: viewers pattern-match the real control. Every voiced ask gets a synced on-screen ask (visual-only is fine; voice-only is a defect). The last frames carry a subscribe element in a bottom band that coexists with the end-screen zones. Sweep the transcript for ask phrases at assembly and pair each one.

### Scale
At 1920×1080: headlines 80 px+, hero numbers 180 px+, card body 28 px+. One big thing beats five small things; a graphic owns a third to half the frame. **The viewer reads at phone width:** every must-read line (a number, the terminal line the voice names, an ask) must survive a 360 px-wide frame: `python3 tools/verify-media.py <export> --phone --at <seconds>`. On a screen recording you can't enlarge the font after capture, so scale the camera: punch in on the line. Don't name something on screen that renders a few pixels tall.

### Timing: word-level sync
whisper.cpp's default word times run early against the audio (often 0.3 to 1 s), which lands every "on the word" cue early and lets a voice edit clip a word. Use DTW alignment:
```bash
whisper-cli -m "$WHISPER_MODEL" -f vo16.wav -l en -mc 0 -nfa -dtw large.v3 -ojf -of vo-words
```
Read each token's `t_dtw` (hundredths of a second; `-nfa` is required, or `t_dtw` is -1 and you silently get the default times). **Then gate it, against the voice-only stem the words came from (not a mix with music):**
```bash
python3 tools/check-word-timing.py WORDS.json STEM.wav          # 0 = go, 1 = re-time, 2 = could not check (NOT a pass)
python3 tools/word-align.py WORDS.json STEM.wav -o WORDS.aligned.json   # on exit 1: forced alignment, offline
python3 tools/check-word-timing.py WORDS.aligned.json STEM.wav  # must pass; time everything from this file
```
The checker fails any pause (≥0.25 s of silence at -40 dB) that words cover by more than 0.2 s. Limits: it sees errors at pauses, not a uniform shift through continuous speech; an aligned word's start is good to about 20 ms but its end can sit early, so use the next word's start for on-screen duration.
- **"On the word" means readable on the word.** An eased entrance needs 3 to 6 frames before it reads, so start it that much early.
- **On-screen words match the voice word for word, or are a deliberately shorter caption,** never a paraphrase.
- **Verify a voice edit** by re-transcribing the cut file and diffing its words against the approved transcript; a dropped phrase shows as a deletion.

### Footage presence: FULL / SIDE / OUT
- **FULL:** the footage fills the frame (default; evidence and process beats).
- **SIDE:** footage shares the frame with a graphic (connecting a result to its mechanism).
- **OUT:** a graphic or still owns the screen (mechanism, number bomb, character beat).

Change state when the content changes who should own the screen: not on a timer, not every beat.

### Scene checklist (not done until every box checks)
- [ ] Does a real retention job, else cut
- [ ] Hero element big; one focal point
- [ ] Eased in (0.5 to 0.7 s) and motivated out; no empty frames
- [ ] Camera motion on held stills; no still or card sits more than 4 s without a visible change (run `tools/motion-density-check.py`; this line alone never caught it)
- [ ] Brand tokens and literal fonts
- [ ] Word-accurate timing against the gated word file
- [ ] One grade across footage, stills and graphics

### Post-render gate (on the encoded MP4, every render)
```bash
npx --yes hyperframes@0.8.185 render --sdr ...     # always --sdr: one HDR image asset can silently flip the whole encode to HDR
python3 tools/frame-content-check.py <out.mp4> [--allow a-b]
```
It finds EMPTY runs and FROZEN holds in the pixels that ship: a render can exit 0, pass every pre-render check, and be one frozen frame for minutes, or show a card's container seconds before its text. `--allow` is only for windows empty by design (write down why). Frozen holds of 3 s+ are reported; 20 s+ fail.

---

## 3. HyperFrames traps (each one rendered wrong while checks passed)

- **`render --start/--duration` can be ignored** and the full composition rendered anyway. Budget for a full render; trim afterwards.
- **A mounted component's length lives in its own file** (`data-composition-duration`, its root `data-duration`, its internal clip `data-duration`); the host's `data-duration` does not propagate. Set all three in the project copy to the slot length, or it blanks early.
- **Variables don't reach nested mounts:** `data-variable-values` on a host does not reach a component mounted inside a scene sub-composition. Bake the values into a per-scene copy (`<name>.<scene>.html`); never edit the shared file.
- **Nested start times** count from the scene file's root, not from an enclosing clip wrapper.
- **Instance scoping:** give every per-scene copy a unique composition id, and find the host with `document.querySelector('[data-hf-original-composition-id="' + id + '"]') || document.querySelector('[data-composition-id="' + id + '"]')`, never the bare composition-id selector alone. The render path renames each mount (`<id>__hf<n>`) while snapshots and preview don't, so the bare lookup works in every snapshot and returns null in the real render: the timeline never registers and the render log shows `sub_timeline_readiness_timeout`.
- **Timeline-less mounts** (a shader or canvas component with no GSAP timeline) need `data-no-timeline` on the HOST element, not only on the scene root, or the render waits, times out and cancels.
- **Nested `var()` set from JS** (`el.style.setProperty("--x", "var(--accent, #hex)")`) can render as placeholder pure blue. Write the literal colour.
- **Container-unit components** (`cqmin`, `cqw`) scale their type with the host box: a banner-shaped host shrinks the text to unreadable. Size the host to the component's design frame and position it by offsetting a wrapper.
- **Never build a test harness from symlinks** to the real files: the bundler skips them as empty and `check`/snapshots render nothing while lint passes. Copy the small files; symlink only `assets/`.
- **`seam-gate`-style tools that start their own preview** may exit early when a preview server already runs for the project; point them at the running server's URL instead.
- **Real brand marks, never redrawn:** a named product shows its official logo (`npx --yes hyperframes@0.8.185 media-use resolve --type logo --entity <name> --intent "<name> logo"`, the on-dark variant where one exists).
