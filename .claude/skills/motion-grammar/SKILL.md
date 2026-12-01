---
name: motion-grammar
description: >-
  Turns a script or beat list into specific, per-beat motion direction (job, timing against the real voice,
  the move, easing, focal point, density) so a HyperFrames or Remotion build gets a real instruction instead
  of "animate this". The register (face-first, screen-recording-first, or animation) comes from the channel's
  profile. Use when building the motion brief for a video, or whenever a render came back flat or generic.
when_to_use: '"/motion-grammar", "write the motion direction", "this render looks flat", "direct the beats".'
---

**Solves:** the recurring render failure where motion comes back flat, generic or front-loaded because the instruction was vague ("add some motion graphics"). The fix is never a different tool; it's a richer instruction. This skill turns a script into a per-beat direction table specific enough to execute without guessing. **Does NOT cover:** writing the script, generating stills or clips, or running the render; it produces the direction, not the pixels. **Failure mode if misapplied:** treating its estimated timings as final before the real voice exists (they're placeholders; re-time to the real voice and render once), or applying the wrong register, such as face-first direction on a faceless screen-recording channel.

# Motion Grammar

## Needs

| App | For | Required? | Without it |
|---|---|---|---|
| The real voice track + its SRT | timing every beat | yes, before the render | timings stay estimates; don't render |
| Whisper (`npx hyperframes transcribe`) | word timings when there's no SRT | optional | an SRT from elsewhere |
| HyperFrames (`npx hyperframes`) or Remotion | executing the table | the consumer, not this skill | |
| HyperFrames' motion skills (`motion-doctrine`, `cut-the-curve`, `seam-craft`, `oversized-cursor`), if installed | the deeper seam, kinetic-text and pointer catalogs | optional | this file's grammar and named moves still apply |
| Google Flow / Veo (video generation) | the clay-room and dolly moves | optional | pick another move; never fake the shot |

## Contract

- **Input:** the script or beat list, the channel slug, and the real voice timing (SRT) when it exists.
- **Output:** the per-beat direction table (below), consumed by the assembly step of `/youtube-pipeline` or any HyperFrames/Remotion build.
- **Reads:** `profiles/<slug>.md` → **Motion register** (face-first / screen-recording-first / animation), **Persona** (who may appear; e.g. no synthetic face of a real person), **Brand tokens** (the CSS custom properties for colour and type), **Captions** colours.
- **If the HyperFrames motion skills are installed, read `motion-doctrine` first.** Its rules (exit direction sets entry direction, carrier elements, the seam gate, no idle wobble, stillness before the climax) are more specific than this file and supersede it where they overlap.

## Step 0: Confirm the channel (never assume)

Ask if unstated. The register changes what "good motion" means:
- **Face-first:** the real person on camera carries most beats; graphics fill gaps around the face.
- **Screen-recording-first:** the recording is the evidence and owns the frame; graphics are the personality layer laid over or between it.
- **Animation:** everything is drawn; the film's own visual language is the register.

## The core grammar (always true)

Every beat gets a **job**, then specific direction. A beat is never "animate the text". It is:

1. **JOB:** what the beat must do: land a claim / build tension / reveal / transition / let it breathe. One per beat.
2. **TIMING:** in / hold / out, against the real voice (SRT timestamps). Never front-load: one landing per spoken claim, distributed across the whole span.
3. **MOVE:** what enters, from where, what transforms, what exits. Name the element and the direction.
4. **EASING:** eased and settled, never linear, never instant (ease-out cubic plus a fast-settling spring is the default).
5. **FOCAL POINT:** the one element the eye lands on. One per frame.
6. **DENSITY FLOOR:** on stills, gap-fill and B-roll, a visible change every 2 to 4 s and no flat frames. None on real footage (a face, a screen recording): don't over-animate on top of it.

### The transform this skill exists to enforce

| Vague (produces garbage) | Specific (produces the render) |
|---|---|
| "Add a title at the start" | "00:08 to 00:14, JOB=reveal: kinetic lower-third, episode title. 12f ease-in from left, hold 4 s to speaking cadence, ease-out down. Title-safe. Headline = focal point." |
| "Animate the three points" | "Each point lands as its claim is spoken (00:22 / 00:31 / 00:44), NOT all at 00:22. 16f ease-out-cubic opacity + spring slide from left; the prior point dims to 0.4 as the next arrives." |
| "Make it dynamic" | "Backdrop drifts the whole scene (radial-gradient origin oscillating on a ~7 s period); thematic B-roll layer at 0.22 opacity behind the text; one count-up on the stat at 00:38." |

If the direction reads like the left column, it isn't done.

## Named moves (a catalog, not a quota)

Search for an existing component first (`npx hyperframes catalog --query "<the beat's job>"`, then your own library); build a move by hand only when that misses. A move is a tool, picked when the beat's job calls for it, never to decorate.

| Move | What it looks like | Build path | Use when the job is |
|---|---|---|---|
| **Rope-pull link** | A cord coils above a character, extends across the frame and snaps taut, physically connecting two separate windows | GSAP MotionPath or SVG `stroke-dashoffset` along a quadratic curve; coil → extend → snap, ease-out on the snap | "These separate things are one system": wiring, orchestration, parallel sessions |
| **Concept card (node halo)** | Flat light field, a `// LABEL` in mono uppercase top-left, 2 to 4 simple silhouettes each with a small node graph overhead, one haloed by a soft radial glow | Pure CSS/SVG, no images | An abstract idea between two concrete footage beats; the cheapest high-class insert there is |
| **Glyph disintegration** | An element dissolves into scattered text glyphs that disperse and drift | Canvas particles seeded from a rendered element, or per-glyph spans with staggered GSAP transforms | Entropy, data loss, "this fell apart" |
| **Clay-room focus pull / dolly reveal** | A soft-lit miniature room, shallow depth of field, focus pulling as one figure swaps for another; or a slow crane back through rows of identical workers | Video generation (Flow / Veo), not code. Prompts below | A scale or hand-off beat no screen recording can show: one → many, human → machine |

For seams and kinetic text specifically, `cut-the-curve` (if installed) has the deeper catalog with the actual numbers.

### Drawn screens

A beat that draws an app screen, phone or terminal in code (not a real recording): 3 to 7 real strings, placeholder bars at the edges, the hero cropped off an edge, every change moves, a cursor only when something causes it. On a screen-recording-first channel a drawn screen never stands in for a real recording of the real setup; it fills gaps only.

### Video-generation prompts (clay-room moves)

Structure: the still-image dimensions (subject, setting, light, lens, style) plus three that only exist for video:
- **Camera move:** name the rig and the path (locked, dolly back, crane, orbit, focus pull) and say it runs the whole clip.
- **What changes across the clip:** clips are short; state the one thing that resolves by the end.
- **Audio suppression, non-negotiable.** Video models generate sound. **Every prompt ends with "no dialogue, no music, [ambient] only."** The video's own narration is the voice; a generated voice in B-roll is a synthetic-persona surface nobody approved.

Realism comes from mechanism (lens, grain, grade, depth of field, light source and direction), never from render-killer adjectives (`8K`, `masterpiece`, `hyperdetailed`, `dramatic lighting`, `perfect`, `beautiful`, `stunning`, `award-winning`).

**Prompt A, focus pull (the hand-off beat):**
```
Locked shot, 35mm lens at f/1.8, shallow depth of field. Soft late-afternoon daylight
through a sheer-curtained window camera-left, warm bounce off a pale wall. A small
bedroom: light oak desk, thin-bezel monitor, keyboard, small potted succulent, ceramic
mug; made bed with mint and cream bedding behind. Matte vinyl-toy render style, rounded
edges, soft shadows, no specular highlights. A human figure in a striped sweater rises
and exits frame right, going soft as they cross the focal plane; a rounded toy figure
settles into the desk chair and comes into focus. Focus pull from the foreground desk
edge to the figure's face across the final second. No text, no logos, no readable UI.
No dialogue, no music, ambient room tone only.
```

**Prompt B, dolly reveal (the one-becomes-many beat):**
```
Slow crane-back on a motorized dolly, 24mm lens, deep focus, starting at waist height
behind one desk and rising to a high three-quarter view. Flat even overhead office
lighting, cool white, minimal shadow. An open-plan office: identical white desks in long
rows, each with dual monitors showing code editors, node diagrams and heatmap dashboards,
small potted plants, grey carpet tile. Matte vinyl-toy render style, rounded edges, soft
shadows. Dozens of identical rounded toy figures seated at every desk, all facing their
monitors, subtle idle motion. Camera pulls back steadily for the full clip, revealing the
rows continuing past the frame edge. No readable text on screens. No dialogue, no music,
low ambient office hum only.
```

Both use an anonymous toy figure on purpose. Putting the channel's own mascot or character in a clay render adds a second visual style for that character: a branding decision, not a prompt tweak.

## Registers

### Face-first
- Face beats use **FULL / SIDE / OUT**: FULL = the face fills the frame, SIDE = it shares the frame with a graphic, OUT = a graphic or still owns the screen. Change state when what should own the screen changes, not on a timer.
- The face is real footage only; a beat with no footage ships without a face, never with a synthetic one.
- Ken Burns and camera moves apply to B-roll and gap-fill stills only (slow zoom or pan, push-ins on emphasis lines, parallax on wide scenes).
- Illustrated characters, if the profile allows them, are an occasional insert, never the face of the video. A generated still is never lip-synced to look like it speaks.
- Music supports pacing; the voice carries most beats.

### Screen-recording-first
- **The recording owns the frame by default**, under the same FULL / SIDE / OUT states. No density floor on recording beats: a live terminal or app is continuous change.
- Mascots and characters are bumper or gap-fill only; they never carry a beat alone and never narrate.
- **Real footage of the real thing beats a generated still.** In niches where viewers photograph their own hardware, a generated version of "your" device that isn't yours is a factual error and reads as low quality. Generate only for gaps real footage can't cover.

#### Two reusable still-to-motion presets (gap-fill only)

**Preset 1, one still → motion.** Editorial motion is slow parallax and depth, not camera athletics; the failure mode is a still that warps or a camera that swoops.
```
Animate this image with restrained editorial motion. Slow continuous push-in at
roughly 3% over the full clip, plus gentle parallax: foreground subject drifts
slightly faster than the background. Hold all geometry rigid: no morphing,
no warping, no added or removed objects, no text changes. Camera on a locked
dolly, no handheld shake, no roll. Light and shadow stay physically consistent.
Subtle atmospheric drift only (dust, steam, screen glow). 24fps cadence.
```
Vary only the drift direction (push in / push out / lateral left-to-right / right-to-left) so consecutive beats don't pulse identically. Verify on delivery: geometry rigid, no mangled text, no invented hardware.

**Preset 2, 2 or 3 stills → one clip.** Feed the stills in order so the transition happens inside the generation and the cut lands mid-motion; the single biggest "professionally edited" difference.
```
Transition smoothly between these images in the order given. Each hold is
steady with slow push-in; each transition is a continuous camera or lighting
move, never a dissolve or a cut. Preserve every subject's geometry exactly
across the whole sequence. One unbroken camera path start to finish.
```
Use it for the same subject from several angles, a before/after, a build progressing. Never for unrelated subjects: it morphs one into the other.

### Animation
The film's own drawing language is the register; the core grammar still applies to every beat, and the density floor applies everywhere (nothing is real footage).

**Narration first, every register:** lay the real voice on the timeline as the spine, then align visuals to it. It's the guard against building visuals for a beat that gets cut.

## Output: the per-beat direction table

One row per beat. This table is the deliverable.

| # | Voice in–out (SRT) | JOB | MOVE (enter / transform / exit + direction) | EASING | FOCAL POINT | Density note |
|---|---|---|---|---|---|---|

- Face-first: most rows are face beats with occasional gap-fill. Screen-recording-first: most rows are recording beats; don't force every row into a Ken Burns move.
- Timings are estimates until the real voice exists. At assembly, re-time every row to the real SRT and render ONCE. Never render before the voice exists; never re-cut to length.

## Verify before hand-off

- [ ] Every beat has a JOB, not just a move.
- [ ] No beat reads like the vague column.
- [ ] Beats are spread across the voice span; none front-loaded.
- [ ] Face-first: every face beat is real captured footage; no synthetic face anywhere.
- [ ] The right register, brand tokens and caption colours from the profile.
- [ ] Timings flagged as estimates until the real voice exists.
