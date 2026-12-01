# Channel profile: <slug>

Copy this file to `profiles/<slug>.md` (the slug from `channels.json`) and fill it in. The review and production skills read it as the channel's identity layer: the same quality rubric runs on every channel, and only this file changes what "right for this channel" means. Leave a section out and the skill asks you instead of guessing.

## Identity
One or two sentences: what this channel is, and what a viewer leaves with.
> Example: Weeknight cooking for people who hate recipes. Every video is one dinner, start to finish, with the mistakes left in.

## Viewer
Who watches, what they want, and what stops them. The reviews ask "would this person watch to the end / click this?" against these lines, so make them specific.
- **Who:** 
- **What they want:** 
- **What they believe** (things a video should agree with, or knowingly challenge):
- **What they're afraid of / tired of:** 

## Persona
Who is on screen and whose voice carries it (a real face, a voiceover, a character, a synthetic narrator). Anything that must never appear (for example: no synthetic face of a real person).
- **Narration:** your own recording only, or a synthetic narrator allowed (and where).
> Example: own recording; synthetic narrator OK for Shorts only.

## Formats
The shapes a video on this channel takes, by name, and the shape that counts as a defect here.
> Example: Formats: one-pan dinner, rescue-the-leftovers. Defect: the 10-recipes roundup.

## Calls to action
What a video may ask for (subscribe, a playlist, a free download) and what is banned (courses, funnels, hype).

## Never say
Anything that must not appear in a script or on a thumbnail: an employer's name, internal project names, a family member's name, addresses. The script review treats a hit as a hard fail.

## Thumbnails
- **Signature:** what makes a tile recognizably this channel at a glance (a face, a mascot, a color, a recurring object).
- **Competing feed:** what the neighboring tiles in this niche look like (the look a tile must NOT blend into).
- **Palette / ground:** colors that work, and any you've ruled out.
- **Camouflage test:** "Could any other <niche> channel have made this?"
- **Sources, in order:** which images a thumbnail may use. Example: `1. real frame from the footage 2. generated 3. code-drawn card`.
- **Face reference** (only if a real person fronts the channel): the identity photo used to make a new face shot per video. Example: `images/face-reference.jpg`.

---

The sections below are read by the production skills (`/youtube-pipeline`, `/shorts-cutter`, `/thumbnail-concepts`, `/motion-grammar`, `/youtube-competitor-scan`, `/whiteboard`) and `tools/title-check.py`. Optional unless marked.

## Production model (required for /youtube-pipeline)
What carries the picture, plus hard bans.
> Example: real footage + gap-fill stills. No synthetic face. The mascot never narrates.

## Motion register
`face-first`, `screen-recording-first` or `animation`. `/motion-grammar` picks its moves from this.

## Project folder (required for /youtube-pipeline)
Where this channel's video folders are created. Any path.
> Example: `~/Videos/cooking/`

## Brand tokens
The CSS custom properties every scene, card and thumbnail template uses: colours, two font names, the ground.
> Example: `--accent:#E4572E; --base:#101014; --muted:#8A8A93; "Inter" + "JetBrains Mono"; no glows`

## Layout grammar
Frame rules every scene follows.
> Example: safe frame x 120-1800 / y 96-900; headline left, evidence right.

## Recurring character
Reference image, description, and where it may appear.
> Example: `refs/chef-bear.png`; gap-fill and end card only, never narrates.

## Shorts
- **Caption colours:** highlight, base and box, hex without `#`. Example: `highlight F26B1D · base FFFFFF · bg 0B0B0F`
- **Burned captions:** `on`, or `off` for films with no narration.
- **Thumbnail source order:** Example: `real frame → generated → HTML card`

## Whiteboard skin
A skin file name in `engines/whiteboard/skins/` (copy `example.json`). Example: `chalkboard`

## Opening musts
Extra lines the opening of every video must carry.
> Example: name what the viewer already has in the fridge in the first sentence.

## Core tags
Two or three broad tags that close every tag list. Example: `weeknight dinner, easy recipes`

## Long-form bar
When a topic earns a long-form instead of a Short.
> Example: buyer intent, and you can hold 50% of viewers to the midpoint.

## Known systems
Product or system names viewers actually type into search, one per line. `tools/title-check.py --channel <slug>` checks each title names at least one. Add a term only after you've seen real search demand for it, and never a short word that hides inside longer ones (matching is substring, case-insensitive).
- air fryer
- cast iron

## Competitors
Channels in your set, grouped by tier, each with why it's there. `/youtube-competitor-scan` reads this.
- Tier 1 (craft benchmark): `@<handle>`: steal the hook order
- Tier 2 (same viewer): `@<handle>`: watch what they title

## Constraints
What a tactic must fit before you adopt it. The competitor scan's second gate.
> Example: solo, one video a week, faceless, only gear I own.
