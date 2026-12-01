---
name: thumbnail-concepts
description: >-
  Generates three genuinely different thumbnail concepts for a video on one of your channels, routing each to
  the cheapest capable source (a real frame from the footage, then agy, Flow, Flux), compositing through
  tools/thumbnail.py, and writing a JSON provenance sidecar with measured (not claimed) dimensions. Hands the
  three to /youtube-thumbnail-review; never scores its own output.
when_to_use: '"/thumbnail-concepts", "make thumbnail concepts", "I need thumbnails for this video".'
---

**Solves:** producing three genuinely different thumbnail concepts for one video, each anchored to a written strategy and to transferred reference mechanisms, routed to the right image source, and logged with verified provenance so a later swap is informed rather than a fresh guess. **Does NOT cover:** scoring a thumbnail (`/youtube-thumbnail-review`, deliberately generation-free), choosing which concept ships (the owner's call), or template output (a tile that could belong to any video is a failure). **Failure mode if misapplied:** letting a generator win on a channel whose tiles should be real photographs; in niches where viewers photograph real hardware, an AI-looking tile reads as low quality to cold strangers, which is why the routing table's first row is not a model at all.

# Thumbnail Concepts

## Needs

| App | For | Required? | Without it |
|---|---|---|---|
| ffmpeg / ffprobe | real-frame pulls; measuring the output | yes | no row 1, and the sidecar falls back to Pillow |
| Pillow (`pip install pillow`) | feed-size check sheet, sidecar fallback | yes | skip the feed check (don't) |
| `tools/thumbnail.py` + headless Chrome | compositing text, face and overlay over a plate | yes for text over images | composite in another editor |
| `tools/thumbnail-tv-crop.py` | the TV top-half check | yes | the TV check is unverified |
| Antigravity CLI (`agy`, Google) | default image generator (Nano Banana) | optional | use Flow, Flux or real frames |
| Google Flow (browser) | 4K, reference-locked characters, the image editor | optional | agy or real frames |
| Cloudflare Workers AI (Flux) via `tools/flux-image.py`, needs `CLOUDFLARE_WORKERS_AI_TOKEN` | free unattended plates | optional | another generator |
| VidIQ MCP (paid outside app) | outlier and similar-channel reference pulls | optional | the `yt-dlp` pulls in Step 2b |
| yt-dlp | free reference pulls and competing-feed tiles | recommended | references by hand |
| `tools/swipe-pull.py` + the channel's OAuth token | downloads the tiles saved to a private playlist named "Swipe" | optional | skip that row |

## Channel gate: ask if not stated

The channel is a slug from `channels.json`; ask if it is ambiguous. Read `profiles/<slug>.md`:
- **Thumbnails → Signature, Palette / ground, Competing feed, Camouflage test.**
- **Thumbnails → Sources, in order** (real frame / generated / code-drawn); the first line is the first choice. If the channel's niche rewards real photos, row 1 below is the default, not a fallback.
- **Thumbnails → Face reference** (only if a real person fronts the channel): the identity reference image used to generate a NEW face shot per video.
- **Persona** (who may appear) and **Never say**.

**Never invent a brand colour.** A colour the profile doesn't name stays unnamed until the owner fills it in.

## Routing table: cheapest capable source wins

Read the source's recipe in `models/` before using it; each records its real constraints.

| Priority | Job | Source | Recipe |
|---|---|---|---|
| 1 | Hardware, screen, place or any real subject on camera | **A frame from the video's own export** | `models/footage.md` |
| 2 | Default concept generation | **agy** (Nano Banana) | `models/agy.md` |
| 3 | Needs 4K, a reference-locked character, or the browser image editor | **Google Flow** | `models/flow.md` |
| 4 | Free batch or unattended plate | **Flux** (`tools/flux-image.py`) | `models/flux.md` |

**Why agy outranks Flow here:** same model family, scriptable with no browser automation, and its 1376x768 cap clears the 1280x720 thumbnail spec.

## Process

### 1. Intake
Resolve the channel. Take the title or topic and, if a pipeline run supplied one, the browse-promise line. Ask ONE question: **"Anything specific that must appear: a logo, a product, a screenshot, a number?"** No taste interview.

### 2. Strategy: four lines, in writing, before any prompt
- `DESIRE: <what the viewer wants that this video touches>`
- `PAIN: <what it costs them now>`
- `OUTCOME: <what the video actually delivers>`
- `CURIOSITY: <the open loop the tile plants, without misleading>`

A concept with no line here is decoration, not a concept.

### 2b. Pull references before generating; never start from a blank prompt

| Source | How | What it gives |
|---|---|---|
| Own outliers | `yt-dlp --flat-playlist --playlist-items 1-80 --print "%(view_count)s\|%(id)s\|%(title)s" "https://www.youtube.com/channel/<channel_id>/videos"`, read against the channel median (or VidIQ `vidiq_channel_videos`) | formats already proven on this audience |
| Niche outliers | `yt-dlp --flat-playlist --print "%(view_count)s\|%(id)s\|%(title)s" "ytsearch20:<niche keyword>"`, or VidIQ `vidiq_outliers` | tiles that beat their own channel's average |
| Same-format channels | VidIQ `vidiq_similar_channels`, or channels you name, then their top videos | same format, other subject |
| Cross-vertical, same mindset | outliers from an UNRELATED niche whose viewer shares the mindset (someone who wants to be taught a technique: home repair, woodworking, car repair, photography gear). **Match the people, not the topic.** Borrow the layout or the title sentence, never the subject | proven grammar nobody in this niche has seen |
| Swipe playlist | `python3 tools/swipe-pull.py --help`, then run it with `--out <folder>`: downloads every tile saved to a private playlist titled "Swipe" on the channel's account. An empty folder means nothing saved yet; never block on it | the tiles that actually stopped the owner scrolling |
| Off-platform | film stills, album art, print, ads | the one source that can't produce niche camouflage |

Tile image for any video ID: `https://i.ytimg.com/vi/<id>/hqdefault.jpg`. Target **10 to 15 tiles, deliberately varied, not topic-matched**: you are collecting approaches.

Then one line per reference:

`REF <n>: it makes you ask <question>; it makes you feel <emotion>; the mechanism is <the visual move that produces it>.`

**The mechanism line is the deliverable.** "Interesting" doesn't transfer; "subversion of expectations: a 2D element rendered 3D" transfers to any subject. Each concept in Step 3 names the mechanism(s) it uses; a concept that names none is a blank-page concept, so go again.

### 3. Three concepts: genuinely different, not recolors
Different main subject or composition, labelled `A`, `B`, `C`. One ships; two are held as swap inventory. State which routing row each used and why. Same source + same composition twice = one concept.

**Each concept names its click reason, and A, B and C use three different ones** (`TYPE:` per concept):

| Type | The click reason |
|---|---|
| Cautionary tale | a pain the viewer fears; the fix is behind the click |
| I want that | an outcome the viewer wants; the how is behind the click |
| Level up | start state next to end state, a gap big enough that the how matters |
| Puzzle to solve | a fact or object the viewer can't explain; often a plain photo plus a few words that make it strange |
| Apples to oranges | two unlike things side by side (cheap vs expensive, old vs new) |
| I did something crazy | an act the viewer has never seen done; decays once others copy it |
| War of two worlds | two sides in conflict, or one person against a hard challenge, outcome open |
| Talkback | answers another creator, a subject or a common belief |
| Duck out of water | a person or thing where it doesn't belong |
| Cliffhanger | the frozen moment just before something happens |
| Text | the idea can't be pictured; still 2 to 3 words, still the stranger test |
| Minimalism | one object, nearly empty frame; only when the object is interesting on its own |
| Maximalism | **not used:** it fails the one-focal-object rule at feed size |

### 3b. Top-weight the payoff (TV shows the top half first)
YouTube's TV app shows only the top part of a tile until the viewer presses down. **When a headline is two lines and line 2 flips the meaning, put the reversal on line 1 or lift both lines above the midline.** The failing shape is always the same: "UP BUT / BROKEN", "HOST FOR / FREE", a crossed-out price with the replacement below the fold (the visible half promises a resolution that isn't there). A bias, not a veto: when TV is a small share of the channel's views and top-weighting weakens the tile for everyone else, take the stronger tile and let the review record the loss. Verify the render:
```bash
python3 tools/thumbnail-tv-crop.py <rendered concept>
```

### 3c. Aim the face at the payoff
When a concept has a face (a real person, a character, a mascot):
1. Place the key element first (the number, the screen, the product), then make the face look toward it.
2. **A real face is a NEW shot per video**, generated from the profile's face reference with the gaze built in (head and eyes toward the element's side, on a light background). Never re-composite a face already used on a past tile: a viewer who sees the same face cutout twice reads the channel as recycled. Never ask the owner to crop photos.
3. A generated character gets gaze as one prompt clause: "looking toward the [element] at frame right".
4. Check it in the render: image models drop gaze clauses.

A bias, not a veto: never trade expression for gaze; the review scores expression and counts at-camera as neutral.

### 3d. The tile must not restate the title
Settle the title (or shortlist) first. The tile carries what the title doesn't: the stake, a verdict, the proof, the year. Test per concept: cover the title and read the tile, then cover the tile and read the title; if both say the same sentence, rebuild it.

### 3e. One-second test at feed size, before showing anything
One focal object and at most two or three words per concept. Nothing that needs the video's context (annotated screenshots, two-panel layouts with a headline, a quote of more than a few words). Downscale all concepts to feed size side by side and look:
```bash
python3 -c "import sys; from PIL import Image; fs=sys.argv[1:]; s=Image.new('RGB',(346*len(fs),188),(30,30,30)); [s.paste(Image.open(f).convert('RGB').resize((336,188),Image.LANCZOS),(i*346,0)) for i,f in enumerate(fs)]; s.save('feed-check.png')" thumbnails/concept-*.png
```
Say honestly which reads in one second and which doesn't. Then the stranger test: could someone who has never seen the channel say what the video is about from the tile alone? Insider references fail (internal names, dashboards, a question with no subject like "Trust it?", a one-word label like "Fake." with no hint of what is fake). The headline names the subject and the event in plain words; the picture is something the words explain.

### 4. Generate + composite
Route per the table. Composite with the existing engine, don't build a new one:
```bash
python3 tools/thumbnail.py <card.html or template> --out <path> --face <this video's new face shot> --var KEY=VALUE
```
Templates are **layout assist, never template output.** Add headlines in HTML: generated text is unreliable.

### 5. Provenance sidecar: one per image, mandatory
```bash
python3 .claude/skills/thumbnail-concepts/scripts/sidecar.py <image> \
  --slot A --engine agy --model nano-banana --channel <slug> --date "$(date +%Y-%m-%d)" \
  --prompt "<the exact prompt>" --refs <reference files> --browse-promise "<line>"
```
`--date` is required. A real-frame tile uses `--engine footage --model none --source-timestamp <t>`, with the composite described in `--prompt`. The sidecar records **measured** pixels, never the engine's claim: some generators report the size you asked for, not the size they made.

### 6. Hand off
Write all three into the video's `thumbnails/` folder, print the paths, and hand them to `/youtube-thumbnail-review`. This skill never scores its own output.

## Rules

1. **Three concepts, genuinely different.** Recolors of one layout are one concept, and so are three layouts with the same `TYPE:`.
2. **Never template output.**
3. **Never reuse a face shot; never ask for a crop.** The face reference is for generating a new shot; any face file named in a past sidecar is spent (`grep -rl '<face file name>' --include='*.json' <your video projects folder>`).
4. **Never invent a brand colour.**
5. **This skill does not score.**
6. **No photoreal synthetic face of a real person** presented as the person, on any channel. A faceless channel's characters and mascots fill gaps; they don't front the tile unless the profile says so.
7. **Sidecar or it did not ship.**
8. **`&display=swap` on every webfont import, never `&display=block`.** `block` paints nothing until the font loads, so a headless screenshot that wins the race renders the headline invisible, as a valid PNG at the right size that every other check passes. Check the import you just wrote and open the PNG.
9. **Light ground by default.** Dark backgrounds with dark colours die at feed size on a phone; use the profile's palette as accents on a white or light ground unless the profile says otherwise and the competing-feed check backs it. `tools/thumbnail.py` picks dark text and a dark accent on its own when `BASE` is light; set `--var TEXT='#hex'` only to override it.

## Gotchas

- **Row 1 is a default, not a ban on new visuals.** When the idea is abstract (a thesis, not a thing on screen), make a new visual for it: authored HTML for type-led ideas, `agy` for a photoreal scene. Then put it among the real search-result tiles for the video's query; the useful tile is the one that doesn't blend into that column.
- **A past tile's layout is not a reference, even with new words.** Put each concept next to the channel's last five live tiles at feed size: if someone would call it "the same thumbnail with other words", it's a recolor; go again. Own outliers give a mechanism to transfer, never a composition.
- **A face-led channel needs a real face or a real artifact on the tile.** Drawn graphics alone fail the review's camouflage check on such a channel. If the video isn't recorded yet, hold a placeholder and build the final tile from a real frame.
- **An accent colour is context-dependent.** One that differentiates in one feed is camouflage in another; check the video's actual competing feed before leaning on it.
- **Flow runs through browser automation**, which is why agy is the default; Flow is for when 4K, a locked character or the editor earns the friction.
- **Flux does no reference locking.** Characters and faces never route there.
