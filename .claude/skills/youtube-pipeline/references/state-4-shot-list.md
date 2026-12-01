# STATE 4: Shot list

<!-- contents: generated from this file's headings; regenerate after adding one -->
**Contents**

- 1. Direction pass first
- 2. Row types (the first thing in the Image Prompt cell)
- 3. Still prompts: five dimensions
  - Recurring character consistency
- 4. The output: two blocks
- 5. STATE 4d: tool decision rules
  - The block format (parsed by `tools/prebuilt-check.py`)
- 6. If this step ever gets a preview
<!-- /toc -->

Read in full when STATE 4 fires. Assembly maps 1:1 onto the table this produces, so build it exactly as below.

## 1. Direction pass first

Run the arranged transcript through the direction layer (`build-standards.md` §1): tag each beat's retention job, decide which lines get NO visual (most of them; the footage is the spine), and apply CLAIM → EVIDENCE → MECHANISM to every teaching point. Only beats that earned a visual get a row with an image prompt or capture note.

Camera moves: if you have `/motion-grammar`, run it per beat for specific direction (move, timing, entrance, focal point) instead of "add motion". On real footage (a face, a screen, hardware) most decisions are FULL / SIDE / OUT (§2 of the build standards); push-ins and pans are for stills.

What each beat needs depends on the profile's **Production model**:
- **face-first:** most beats are carried by your on-camera take. A line you didn't film ships as voice + screen/graphics, never a generated face.
- **real footage + gap-fill:** most beats are screen or hardware footage you capture; this state plans WHAT to capture. A generated still only where nothing can be shot.
- **engine:** the engine's own plan file is the shot list; this reference applies only where the engine's README doesn't cover it.

## 2. Row types (the first thing in the Image Prompt cell)

| Tag | What it is | What the cell holds |
|---|---|---|
| `[FACE]` | Your on-camera footage | The camera move only. Never generated |
| `[SCREEN-REC]` | A live recording of an app or screen | The capture note; the recording is the image |
| `[REAL-BROLL]` | Real hardware or location footage or photos you shoot | What to capture: the device, the angle, what must be visible or running. Prefer this over `[SCENE]` whenever the real thing can be shot; in technical niches a generated image of hardware reads as low quality |
| `[TERM-SYNTH]` | A scripted, synthetic terminal scene rendered in assembly | The exact commands and output to render. **Default for command-line demos:** only the text you wrote appears (no real path, hostname, token or notification can leak), it re-renders deterministically, and it's cleaner. Use `[SCREEN-REC]` only for a real app UI or live behaviour a synthetic scene can't fake |
| `[CHARACTER]` | The profile's recurring character | A still prompt, 2 to 4 pose/expression variants per major beat. Gap-fill only unless the profile says otherwise |
| `[SCENE]` | A generated environment, no character | A still prompt |
| `[PROP/INSERT]` | An object, document or screen detail | A still prompt or a capture note |

## 3. Still prompts: five dimensions

1. **Framing:** medium / wide / close, with headroom and edge room for a push-in or pan (a tight crop can't push in).
2. **Style:** from the profile (or photoreal for B-roll).
3. **Lighting:** source, direction, quality.
4. **Setting:** paint the environment without over-specifying.
5. **Subject:** pose, expression or what's in frame. It's a still: "mid-gesture, leaning in", not "walks across the room".

**Realism comes from mechanism, not adjectives.** For anything meant to read as real, name lens and focal length, grain, colour grade, depth of field, light source and direction. Never write `8K`, `masterpiece`, `hyperdetailed`, `dramatic lighting`, `perfect`, `flawless`, `pristine`, `beautiful`, `stunning`, `award-winning`, `trending`: they trigger the plastic AI-render look or get ignored. Stylized character beats are exempt.

**A beat that truly needs a photographed camera move** (a focus pull, a crane-back reveal) can use a video model if you pay for one; that is the user's cost call, never a default. End every such prompt with "no dialogue, no music" or a synthetic voice lands in your B-roll.

### Recurring character consistency

Lock the identity once (the profile's reference image) and point every generation back to it; never free-generate the character per scene. Paste this line into every character prompt:

> Maintain perfect continuity in face, proportions, hairstyle, outfit, accessories, color palette and material details across every shot. No reinterpretation between angles. No identity drift, no style drift, no extra characters unless requested.

Generated stills never get an animated mouth. A rigged puppet mouthing the creator's own recorded voice is the only lip-sync this pipeline allows, and only if the profile permits it.

## 4. The output: two blocks

**Block 1: Character prompt** (only if the video has a `[CHARACTER]` beat). One upfront prompt with the full design from the profile's **Recurring character**, framed with headroom.

**Block 2: The beat table**

| # | ~Dur | Voiceover (≤30 words, verbatim) | Image Prompt | Camera Move |
|---|---|---|---|---|

- **#**: sequential; assembly maps these 1:1.
- **~Dur**: rough seconds (about 10 s is the default unit). An estimate for approval; real timing comes from the recorded voiceover.
- **Voiceover**: the creator's exact words from the arranged transcript, ≤30 words per row, never reworded. Split longer lines at a clause boundary; the second row keeps the move or adds a detail insert.
- **Image Prompt**: the row tag, then the prompt or capture note.
- **Camera Move**: push-in / pull-out / pan / parallax / static-with-graphics for stills; FULL / SIDE / OUT for footage rows. Spell out every overlay and on-screen ask here, because assembly executes this table and adds nothing new.

## 5. STATE 4d: tool decision rules

**`[Remotion]`** when the beat needs: frame-accurate audio sync (beat-locked, waveforms, markers), data-driven animation (charts, counters, live data), an existing Remotion component of yours, or precise frame-level sequencing between elements.

**`[HyperFrames]`** when the beat is: CSS-native effects (blur, glass, masks), GSAP timelines (stagger, complex reveals), shader/WebGL effects, typography-heavy treatment (typewriter, kinetic type), CSS transitions, graphic overlays on footage, or a 3D scene that earns a moving camera (a race, a path, a scale; never decoration, and `check` can't see inside a canvas, so verify with snapshots).

**Tiebreaker:** visual-first → HyperFrames; data/timing-first → Remotion.

**`[SCREEN-REC]` beats:** `[HyperFrames]` if there's a graphic layer, `[Skip]` if it's a pure recording.

**`[Split]`:** distinct elements belonging to different tools; add a one-line note on what each handles and that they composite at render.

### The block format (parsed by `tools/prebuilt-check.py`)

One line per beat, then an indented `→` why-line naming what the search returned:

```
## Tool + source assignment (STATE 4d)

Beat 01 - Opening hook [HyperFrames] ← catalog: weight-wave
  → query "headline letters swell as a wave passes" returned five letter effects; weight-wave's own description matches the job, the other four are plain staggered reveals

Beat 02 - Cost comparison chart [Remotion] ← author | miss: "no matching composition"
  → data-driven and frame-accurate; no chart in the Remotion project

Beat 03 - Captions over the face [HyperFrames] ← house: caption-pill-karaoke
  → picked on merit; this channel's skinned copy already exists, reused

Beat 04 - Line graph over a glass card [Split] ← catalog: mk-line-graph
  → query "line graph draws on with value labels" returned it first and its description is the job; the card is plain CSS

Beat 05 - Two circles merge into one [HyperFrames] ← author | miss: "two circles merge into one shape"
  → results matched on the words "circle" and "merge" only; none is a shape merge; report_gap run

Beat 06 - Pure terminal recording [Skip]

Beat 07 - Approval card for an agent action [HyperFrames] ← port: <site> "Approval Card" as agent-approval-card
  → catalog returned stepper and social cards only; the port site has the exact primitive, ported seek-safe
```

Sources: `catalog: <name>` · `house: <name>` · `port: <site> "<title>" as <slug>` · `remotion: <File.tsx>` · `author | miss: "<query>"`. `[Skip]` lines carry no source.

## 6. If this step ever gets a preview

Make it one HTML file showing the whole plan (scenes, lines, prompt descriptions, timing), placed before the expensive steps, not a scatter of markdown files with no pictures.
