---
name: youtube-thumbnail-review
description: "One-pass review of a YouTube thumbnail, 16:9 long-form or 9:16 Short, for one of your channels, against conversion-first click-through principles plus the channel's identity layer from profiles/<slug>.md. Scores 6 dimensions, checks title↔thumbnail alignment, promise vs delivery and camouflage against the real competing feed, and gives at most 3 fixes. Use when a thumbnail image is shared for a verdict."
when_to_use: '"review this thumbnail", "is this thumbnail good", or a shared thumbnail image with a title.'
---

**Solves:** scoring a finished thumbnail for cold-stranger click-through, in either format, and catching the failures that bury a video at browse speed. **Does NOT cover:** making, editing or compositing thumbnails; this judges an image that already exists. **Failure mode if misapplied:** judging against the wrong channel's profile, scoring a 9:16 Short tile with the 16:9 scale and budget, or treating the rubric as a generator.

# YouTube Thumbnail Review

Thumbnails are conversion tools, not art. One job: get the click from a stranger scrolling the channel's competing feed at phone speed.

## Input

- The thumbnail image (PNG/JPG).
- The video title.
- **A 2 to 3 sentence summary of what the video actually covers.** Ask for it if missing; the promise-vs-delivery check can't run without it.
- The channel slug → read `profiles/<slug>.md` (Thumbnails and Viewer sections). No profile → ask for the signature and the competing feed in two lines.

## Format gate: 16:9 or 9:16

Read the image's real dimensions; never infer from the filename. About 16:9 (1280×720) → long-form mode. About 9:16 (1080×1920) → **Short mode**, which changes:

| | Short mode |
|---|---|
| **Where it's seen** | Search, browse shelves, suggested rows and the channel's Shorts grid. **Never the swipe-through Shorts feed**, which shows no thumbnail. If the channel's Shorts get no search or shelf traffic, say a strong tile changes little. |
| **Scale** | A narrow vertical tile, ~120×213 (derived from the ratio, not a published spec). |
| **Element budget** | 2, not 3. |
| **Text** | Short, stacked, big: 1 to 3 words per line, middle band. |
| **Competing feed** | The niche's Shorts shelf, not its long-form feed. |

**Short-mode automatic FAIL:** the tile contradicts the Short's opening frame. A shelf click lands straight in the Short; a promise the first second doesn't show is an instant swipe away.

## Process

### Step 1: View it

Read the image. Judge at **small-tile size first** (16:9: 120×68; 9:16: the vertical tile), where most impressions happen. Full size only for quality after that passes.

### Step 1b: TV truncation check (run the tool; don't imagine it)

YouTube's TV app shows only the top part of a thumbnail on home and suggested rows until the viewer presses down.
```bash
python3 tools/thumbnail-tv-crop.py <thumbnail>
```
It writes a 3-panel sheet next to the image (full / top 50% / top 50% at tile scale). Read the sheet and answer from panels B and C: is enough visible to say what the video is about, and to make someone press down?

The common failure: **a two-line headline whose second line carries the reversal** ("UP BUT / BROKEN", "HOST FOR / FREE"). TV cuts line 2, leaving a fragment. Fix: move the reversal to line 1, or lift both lines above the midline. Don't shrink everything; that fails the small-tile test instead.

**Reported, not scored.** TV is usually a small share of views; check the channel's own split (YouTube Analytics, device type). Name the loss and let the stronger tile ship. Make it a hard gate only if TV is 10%+ of the channel's views. The 50% fraction is a conservative proxy, not a published spec (`--fraction` overrides it). For 9:16 tiles, whether TV truncates the same way is unverified.

### Step 2: The 1-second rule

Count distinct elements (a face, a character, a text block, a screen, a prop, a background object). Each must be understood in one second.
- **16:9:** 3 or fewer passes; 4+ = flag, name what to cut.
- **9:16:** 2 or fewer; 3+ = flag.
- If the profile names a recurring character as the signature, count it but never name it as the cut.

### Step 2b: Read order and gaze (reported, not scored)

- **Read order:** name what the eye hits first, then second. Flag if you can't, or if two elements compete for first. Fix: make one clearly bigger or brighter, or cut one.
- **Gaze:** when a face is in frame, eyes on the key element → pass; at the camera → neutral; away or off-frame → flag (the face walks the eye off the tile; mirror it or use a shot looking toward the element). No face → N/A.

### Step 3: Story

Which micro-story does it tell?

| Type | How it works |
|---|---|
| **Progression** | Before/after. The viewer wants the transformation. |
| **Comparison** | A vs B. A conflict the viewer wants resolved. |
| **Tension** | Something about to break or fire. |
| **Peak moment** | The best result, or the funniest disaster, up front. |

None present → flag. A tile without a story is a tile without a click.

### Step 4: Rubric (1 to 10, one line each)

| Dimension | Measures | Anchor |
|---|---|---|
| **1-second clarity** | A stranger gets it in a second at phone size. | 8+ instant · <6 needs study |
| **Simplicity** | Within the element budget; looks like a moment, not a design. | 8+ clean · <6 cluttered |
| **Curiosity gap** | Thumbnail + title raise a question only the click answers. Run the self-answer check first. | 8+ "I need to see this" · <6 "I already get it" |
| **Expression / focal point** | A face doing real, high-energy work, eyes readable at size. No face: how sharply the focal subject reads. A flat or neutral face caps this at 5. | 8+ sells the moment · <6 flat or lost |
| **Color contrast** | Pops against the competing feed at tile size, using the profile's palette. A color that stands out in one feed can be camouflage in another; judge against this video's actual neighbours. | 8+ eye magnet · <6 blends in |
| **Story signal** | Uses one of the four story types. | 8+ clear · <6 none |

**Self-answer check (before Curiosity gap):** does anything on the tile answer the question the tile asks? Walk every label, badge, arrow, ring and caption: "if I delete this, does the viewer lose something needed, or does the tile get MORE intriguing?" Any element that resolves the gap caps Curiosity gap at 4, and the fix is to delete it. The tile may pose the puzzle loudly; it may never solve it.

**Honesty rule:** if the write-up names a friction in a dimension, that dimension cannot score 7+. Score it down or delete the sentence.

### Step 5: Title ↔ thumbnail

Best: they carry DIFFERENT information (the tile shows the moment, the title names the stakes). Bad: they repeat each other. Worst: they're disconnected. One sentence.

**Accessibility:** would a non-technical family member get the premise from title + tile together? Name the term or assumption that breaks it. Any acronym on the tile must read on its own or be explained by the title. **Viewer test:** would the profile's viewer click this? Name the specific belief, want or fear from the profile it serves or violates; never a generic line. For a video aimed at complete beginners (the user says so), an outsider-test FAIL forces Redo.

### Step 5b: Promise vs delivery

Compare the title + tile promise with the content summary. **PASS:** clickers get what they expected. **FLAG:** the hook is broader or more dramatic than the content; name the gap. **FAIL:** the mismatch will sink early retention whatever the production quality; forces Redo on the packaging direction.

### Step 6: Category camouflage, from the real feed (never from memory)

1. Name the video's real search queries (Studio's search terms when they exist, otherwise the title's anchors).
2. Fetch about 6 competing thumbnails for them: `yt-dlp --flat-playlist --print id "ytsearch6:<query>"`, then `https://i.ytimg.com/vi/<id>/hqdefault.jpg` for each.
3. Look at the candidate IN that column at tile size. It must be separable in one glance, with the profile's signature readable. A tile only ever judged alone is `unverified`, not passing.

Run the profile's camouflage test ("Could any other <niche> channel have made this?"). For a parody of a specific channel, ask instead: what on this tile does the source channel never do? **FAIL forces Redo.**

## Output

```
## Thumbnail Review: [Title]

**Channel:** [slug]   **Format:** [16:9 long-form | 9:16 Short] (from the real dimensions)
**Overall:** [average of 6, 1 decimal]/10
**Verdict:** [Ship It | One Tweak | Redo]
**Story type:** [Progression | Comparison | Tension | Peak moment | None]
**TV truncation:** [pass | fails — what is lost] (reported, not scored)

### The 1-second test
[What a stranger sees in one second.]
- Read order: [first, then second | FLAG + fix]
- Gaze: [at the key element | at camera | FLAG + fix | N/A]

### Scores
| Dimension | Score | Note |
|---|---|---|
| 1-second clarity | X/10 | |
| Simplicity | X/10 | |
| Curiosity gap | X/10 | |
| Expression / focal point | X/10 | |
| Color contrast | X/10 | |
| Story signal | X/10 | |

### Self-answer check
### Title ↔ thumbnail
### Accessibility (outsider · jargon · viewer test)
### Promise vs delivery
### Category camouflage (with the feed it was checked against)
### Fixes (max 3; skip on Ship It)
### Verdict
[One sentence.]
```

## Verdict logic

- **Ship It:** all 6 at 7+, strong title alignment, a story type, camouflage PASS, promise vs delivery PASS.
- **One Tweak:** exactly one dimension below 7 (and it is 6), fix under 10 minutes, camouflage and promise still PASS.
- **Redo:** two or more dimensions below 7, OR any dimension below 6, OR no story type, OR fails the 1-second test, OR camouflage FAIL, OR promise vs delivery FAIL, OR the self-answer check found a resolving element, OR the beginner-video outsider gate failed.

## Hard rules

1. **One pass.** No "try this and show me again."
2. **Small tile first.** Then a quick look at it large (a TV tile can expose a flat, low-detail image).
3. **No template.** Every thumbnail is designed for its own click.
4. **Max 3 fixes.** More than that is a Redo.
5. **Strangers, not subscribers.** It has to work on someone who has never heard of the channel.
6. **When in doubt, remove an element.** Screenshot energy beats design energy.
7. **Review only.** Not scripts, SEO or generation.

## Gotchas

- **16:9: the duration badge covers the bottom-right corner.** Nothing load-bearing there. On 9:16 tiles the overlay is different and its safe zone is unverified; flag the bottom band as at risk.
- **Dark on dark dies at tile size.** A subject without its own contrast vanishes into a dark background on a phone. Check at small size first.
- **A neutral mascot or character is a wasted asset.** An illustrated character earns its place by reacting and doing something in the story; a static logo-style placement reads as branding, not a moment.
- **No recognizable IP** (film, show or brand iconography): copyright exposure, and strangers misread the meme.
- **Don't let the overlay caption the image.** If the text says what the picture already shows, the hook is wasted; text should carry different information (the stakes, the punchline).
- **Held alternates.** If the creator made more than one concept, the others are the swap inventory: if early click-through comes in below the channel's normal range, swap the thumbnail before retitling. On low-traffic channels that is a safety net, not a controlled test.
