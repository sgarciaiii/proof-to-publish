---
name: youtube-pipeline
description: >-
  End-to-end production of one YouTube video for one of your channels, as a state machine with gates:
  channel and topic intake with a viewer brief, a demand and packaging check (title, three thumbnail concepts,
  opening line), a recorded take that Claude arranges (never authors), a locked shot list, capture and gap-fill
  stills, HyperFrames or Remotion assembly timed to your real voiceover, music and mastering, a render critique,
  and the hand-off to /youtube-publish. Reads the channel's production model and brand tokens from profiles/<slug>.md.
when_to_use: '"make a YouTube video", "start a new video", "produce this video", "/youtube-pipeline", or resuming a video folder mid-production.'
---

**Solves:** taking one video from idea to a finished, checked MP4 plus its packaging, through eight states with five gates (intake, arranged take, shot-list lock, voiceover status, final review), so the expensive steps (generation, render) only ever run against an approved plan. **Does NOT cover:** the upload itself (`/youtube-publish`), paid video generation (the cost model is real footage and stills plus camera motion built in code; a step that needs a new subscription is a stop-and-ask), or writing the creator's narration for them. **Failure mode if misapplied:** shipping a Claude draft read aloud unchanged (it sounds generated), timing the edit to estimates instead of the real voiceover, letting the research step become a spiral, or calling a render done because `hyperframes check` passed.

# YouTube Pipeline

## Needs

| App | For | Required? | Without it |
|---|---|---|---|
| HyperFrames (`npx hyperframes`) | Scene authoring, the component catalog, snapshots, render | Yes, unless you use Remotion for everything | Use Remotion; the catalog source pass and the HyperFrames-specific traps don't apply |
| Remotion (your own project) | Data-driven, frame-accurate compositions | Optional | Tag those beats `[HyperFrames]` or author them by hand |
| ffmpeg / ffprobe | Audio normalize, loudness, frame grabs, every check tool | Yes | Nothing in STATE 5 or 6 runs |
| Whisper (whisper.cpp `whisper-cli` with the `large-v3` model) | Transcribing your take; word timing for the edit | Yes | Paste a transcript yourself; word timing then has to come from another aligner |
| VoiceStudio (local TTS at `127.0.0.1:3900`) | Short flat pickups only (a forgotten number, a version string) | Optional | Re-record the line. Your own voice stays the voiceover by default |
| Image generation: Google Flow, Antigravity CLI (`agy`), or Cloudflare Workers AI (Flux) | Gap-fill stills, thumbnail concepts | Optional | Real footage and code-drawn graphics only |
| Music: YouTube Audio Library, or MusicGen | The bed under the voice | Optional | No music, or your own licensed track. MusicGen's weights are CC-BY-NC: on a monetized channel that is a licensing call you make, not a default |
| VidIQ MCP | Demand check, competing titles, long-tail tags | Optional | Search YouTube by hand and write the same lines |
| A screen recorder of your choice | Screen and app footage | If the video shows a screen | Synthetic terminal scenes (`[TERM-SYNTH]`) cover command-line demos |

Optional outside skills this pipeline can lean on when you have them installed (none is required): `hyperframes` / `hyperframes-cli` (authoring and CLI help), a motion-direction skill, and in this set `/motion-grammar`, `/thumbnail-concepts`, `/youtube-script-review`, `/youtube-thumbnail-review`, `/shorts-cutter`, `/community-posts`, `/youtube-competitor-scan`, `/youtube-publish`. For specific formats this set also ships `/tool-short` (one-tool Shorts), `/whiteboard` (hand-drawn explainers) and the build engines under `engines/` (`satire`, `tool-shorts`, `whiteboard`).

## What the profile supplies

Resolve the channel slug from `channels.json` (ask if it isn't stated or obvious) and read `profiles/<slug>.md`. Besides the sections the review skills use (Identity, Viewer, Persona, Formats, Calls to action, Never say, Thumbnails), this skill reads these. A missing one is asked once, then offered back as a profile edit.

| Field | Meaning | Example |
|---|---|---|
| `## Production model` | What carries the picture and what is banned. One of: **face-first** (you on camera), **real footage + gap-fill** (screen and hardware footage, generated stills only where nothing can be shot), or **engine** (code-drawn scenes from one of the `engines/`, synthetic narrator). Plus hard bans. | `real footage + gap-fill. No synthetic face. The mascot never narrates.` |
| `## Project folder` | Where this channel's video folders are created. Any path you like. | `~/Videos/cooking/` |
| `## Brand tokens` | A CSS `:root{}` block pasted first into every composition, the two font names, caption colours, and the ground (what a full-frame graphic sits on). | `--bg:#101014; --accent:#E4572E; fonts "Inter" + "JetBrains Mono"; ground: dark with a faint grid, no glows` |
| `## Layout grammar` (optional) | Frame rules every scene obeys. | `safe frame x 120-1800 / y 96-900; headline left, evidence right; one loud word per headline in the accent` |
| `## Recurring character` (optional) | A drawn or generated character reused across videos: reference image path, one-paragraph description, and where it may appear. | `refs/chef-bear.png; a round brown bear in a white apron; gap-fill and end card only, never narrates` |
| `## Thumbnails` → **Sources, in order** | Which imagery is legal on this channel's thumbnails, in order. | `1. my own photos of the dish  2. frames from the footage  3. never AI-generated food` |
| `## Opening musts` (optional) | Extra lines the arranged opening must carry, checked at STATE 3. | `name what the viewer already has in the fridge before anything else` |
| `## Core tags` | Two or three broad tags that close every tag list. | `weeknight dinner, easy recipes` |
| `## Long-form bar` (optional) | Your rule for when a topic earns a long-form instead of a Short. | `long-form only when the topic has buyer intent and holds 50% at the midpoint` |

## The project folder

Every asset for a video lives in one folder, named by the working title, created under the profile's **Project folder** before anything is generated. Rename it to the final title at publish if the title changes.

```bash
TITLE="<Working Video Title>"
OUTPUT_FOLDER="<project folder from the profile>/$TITLE"
mkdir -p "$OUTPUT_FOLDER"/{pre-production,subtitles,hyperframes,exports,thumbnails,shorts,community}
```

- `title.txt`, `description.md`, `tags.txt` sit at the folder root (that is where `/youtube-publish` looks).
- `pre-production/`: viewer brief, packaging, raw material, arranged transcript, shot list, review log. `subtitles/`: the SRT. `hyperframes/` (or `remotion/`): compositions, stills, `vo.wav`. `exports/`: the final MP4. `thumbnails/`, `shorts/`, `community/`: their skills write there.
- Nothing goes in Downloads, a scratch folder or the repo. Scattered assets are how a finished video ends up missing a file at publish.

## How to run it

- States run in order, 1 to 8. Stop at every **[GATE]** and wait. At other states produce the deliverable and keep going.
- **Resuming:** if the request names an existing video folder, read it before asking anything. `pre-production/arranged-transcript.md` exists → STATES 1 to 3 are done; continue from the first state whose artifact is missing (no `shot-list.md` → STATE 4, otherwise STATE 5).
- **A collapsed run** (the user wants an edit or upload without the interview) still owes: the thumbnail, title/description/tags, the opening-order check, the STATE 5 voiceover-status question, and the altered-content answer. Skipping the interview is not skipping the outputs.

---

## STATE 1: Channel + topic intake [GATE]

Ask in one message (skip what is already answered):
1. Which channel? Resolve against `channels.json` and read the profile.
2. What is the video about: topic, angle, the specific thing it covers?
3. What type: explainer, tutorial, tool demo, story, satire, other?
4. Long-form or Short? Long-form and Shorts do different jobs: long-form is where ad revenue comes from, Shorts bring viewers and subscribers. A topic's long-form value is **advertiser rate × retention**: high-rate subject matter (software, tools, buying decisions) that also holds people. A topic that fails either side is not killed; it ships as a Short. Apply the profile's **Long-form bar** if it has one.
5. Is it for complete beginners? If yes, carry `BEGINNER: yes` into both review skills (their jargon and outsider tests become binary).

**Viewer brief** (written to `pre-production/viewer-brief.md`; Claude drafts, the user is asked only what Claude can't answer):
- `WHO:` the viewer of THIS video in one sentence: the profile's viewer plus where they stand on this topic.
- `REACH:` who else it should land with, or `same`.
- `WANTS:` what they want from this topic, in their words.
- `BETTER THAN:` one named video already out there on this topic and what this one has that it lacks (a receipt, a test, an angle). Your own catalog doesn't count. `unchecked` is allowed here; STATE 2 fills it.
- `WORTH IT:` what they leave with, concrete enough to film.
- `NEXT STEP:` what the viewer is pointed to afterwards, chosen from the profile's **Calls to action** for this viewer (a playlist, a free download that exists today, nothing). `none` is a fine answer; never name something that doesn't exist yet.

**Operator fit:** name what the creator must claim, own or do on camera, and check it against what they actually run. A test they can run passes. A workflow, bill or habit they don't have fails here, not in production.

A blank or hand-waved line holds the video at this gate. The moves are: answer it, ship knowingly with the gap stated, or drop the idea. Satire answers `WANTS:` and `WORTH IT:` with the laugh and the take; it is not exempt.

Stop and wait.

## STATE 2: Research + packaging gate

**Demand check, one pass, no spiral.** With VidIQ: `vidiq_youtube_search` / `vidiq_keyword_research` on the topic, `vidiq_balance` if credits are a question (never trust a remembered figure). Without it: search YouTube and read the top results by hand. Use it to size the topic, find the words people use, and fill `BETTER THAN:` (the title does not leave this state while that line reads `unchecked`).

**Comment themes (optional second signal).** Search measures what people type; most views come from browse and suggested, where nobody typed anything. For what the niche argues about, read a busy thread's comments (pick by comment count, not upvotes; a partial corpus is fine, but say it is partial). Discourse forums expose JSON: `https://<forum>/t/<topic-id>.json`, then `.../t/<topic-id>/posts.json?post_ids[]=<id>...` in batches of 20, and `https://<forum>/search.json?q=<terms>`; space the calls or they rate-limit. Pull 5 to 8 recurring themes and the one counterintuitive position (that is a hook). A mined theme is a candidate idea, never an automatic entry.

**Source research:** creative, satire and personal-story videos skip it. Explainers, tutorials and demos get 3 to 6 primary sources (docs, READMEs, forum threads, not generic blog posts), one line each on what it contributes.

### The packaging gate (blocking)

Gate on **browse**, not search: a browse viewer typed nothing and decides in one second from title plus thumbnail. Create the project folder now if it doesn't exist, then write `pre-production/packaging.md`:

```
BROWSE PROMISE: "<what a cold stranger grasps and wants from title + thumbnail in one second>"
PACKAGING: accessible <Y/N> · specific <Y/N> · stakes <Y/N> · question <Y/N>
FORMAT: title "<the title as slots, e.g. [cheap thing] vs [expensive thing]: [metric] doesn't mean what you think>" · thumb "<structure: three-panel / face + contrast / one bold subject>" · source <own outlier | competitor | other niche>
EMOTION: <ONE driver: curiosity gap | juxtaposition | universally understood topic | wow-contrast>
THUMB A: "<concept: main subject + what makes a stranger curious>"
THUMB B: "<a genuinely different concept, not a recolour>"
THUMB C: "<a third genuinely different concept>"
OPENING LINE: "<first spoken sentence: names the viewer's problem in their words and pays the browse promise>"
ANCHOR: "<keyword>" | competition <N> | est. <N>/mo   (or: none found, advisory)
GATE: PASS   (or: FAIL: <failing legs>)
```

- **The four legs** (all four Y to pass): **accessible** (a viewer with zero niche context gets the premise; an insider product name in the first slot fails it), **specific** (names the actual thing), **stakes** (what is won, lost, tested or at risk), **question** (an open loop that doesn't mislead).
- **On FAIL** the user picks one: reframe around the failing leg, ship it knowingly with the tradeoff stated, or kill it.
- **ANCHOR is advisory.** A title that is both browse-legible and search-anchored is better, but a missing anchor never blocks. Reading a VidIQ result: competition under ~45 with five-figure volume is an opening, over ~55 is crowded.
- **`OPENING LINE:`** is packaging, not script: it is what the click lands on. It's a proposal until the creator says it their way; if the take finds a better first sentence, the take wins and this line is updated.
- **Thumbnail concepts are decided here, not at upload,** because a concept can change what gets shot (a close-up, a reaction, two things side by side). Hand the three concepts to `/thumbnail-concepts` if you have it (it composites with `tools/thumbnail.py`), then to `/youtube-thumbnail-review`. A and B ride to the end as held alternates; without an alternate, a flat launch can only be retitled.
- **Hover hook:** the feed starts playing the video from the tile, so plan frame 0 to match the chosen thumbnail. On code-rendered channels, scene 1 opens on the thumbnail's own composition, holds its text 1 to 2 s, then animates into the hook. On real-footage channels, only when the opening shot can be framed that way at record time. Never re-thumbnail a published video from its first frame.

**Second gate: the title linter.**
```bash
python3 tools/title-check.py --channel <slug> "<candidate title>"
```
It hard-fails on two or more hype markers and on a title that names no concrete system. A hard fail is rewritten, not overridden. Warnings are advisory; anything printed `[UNVERIFIED]` never gates a decision. The named-systems half only runs with `--channel <slug>`, which reads the profile's `## Known systems`; without it that half prints `NOT RUN`. If a real product is missing, add it to `## Known systems` in the profile rather than ignoring the check.

Tell the user the verdict in one plain sentence, then continue to STATE 3.

## STATE 3: Take + arrange [GATE]

The creator's recorded voice is the narration. Three capture modes; the user picks:
- **Claude drafts, you edit, then record** (common): Claude drafts from the interview below; you change it in your own words before recording. A Claude draft read verbatim is the failure this whole state exists to prevent.
- **Talk it out:** you talk, Claude arranges and points at what's missing.
- **Talk sheet:** one page you glance at: the `OPENING LINE:` (the only full sentence), who it's for, the promise, the problem, three points with their numbers, one action. Keep recording through a stumble: pause, look down, say it again; the arrange step cuts the first attempt.

### 3a: Before anyone records

1. **Where the last video lost people.** `python3 tools/youtube-retention.py --channel <slug>` on the newest public long-form at least 3 days old. Say in one or two sentences what the steepest drops have in common and keep that shape out of this video's first minute. One video is an observation, not a rule; a thin curve says so. If the tool refuses for lack of data, say so and move on.
2. **The specifics brief.** A missing number can't be added in review, only re-taken. Hand over the facts to SAY: exact product and model names and versions, real costs, counts, runtimes, the actual commands and error messages, what broke and exactly how.
3. **Jargon glosses.** For every acronym or technical term likely to come up, a one-clause plain-English gloss to say right after it.
4. **The scar interview**, before any draft. Read the build record first (the project's notes, failure logs, the STATE 2 research) and open each question with a receipt from it ("this failed at X: walk me through it"); no receipt, skip that question. One at a time:
   - What broke the first time you did this?
   - What's the pattern you've now seen enough times to name?
   - What does everyone get wrong about this, and what did it cost you to learn that?

   Push once on a generic answer ("what was the number, what exactly broke"). Answers can be typed or a voice memo. Write `pre-production/raw-material.md`: each question, the answer, vivid lines marked verbatim. **Claude never writes the scar**: an unanswered question stays blank. Scrub anything on the profile's **Never say** list as it comes up. "Skip" is a full answer.

### 3b: You record

Camera or voice memo. If nothing is recorded yet, prompt with the beats: mission, what went wrong, what it cost, how it resolved.

### 3c: Claude arranges (never paraphrases)

**Transcribe locally:**
```bash
ffmpeg -v error -i take.mp4 -vn -ac 1 -ar 16000 -c:a pcm_s16le -y take16.wav
whisper-cli -m "$WHISPER_MODEL" -f take16.wav -l en -mc 0 -osrt -of take
ls take.srt   # never trust the exit code; confirm the file exists
```
- `$WHISPER_MODEL` is your `ggml-large-v3.bin`. Use `large-v3`, not `large-v3-turbo`, for anything that ships: turbo's mistakes are plausible English, so they don't look like mistakes.
- `-mc 0` (no context carry) on any full-length file, or a long take can loop one sentence for thousands of words.
- Whisper doesn't know product names. Correct them against the project's own shot list and notes, as a re-runnable script with a logged diff, never from memory.
- Whisper invents duplicate phrases as readily as it hides real retakes. Never cut a "false start" on the transcript alone: check the time gap can hold two takes, or cut and re-transcribe that window.

Then arrange:
- Keep the creator's phrasings verbatim, self-corrections included. Cut dead air, false starts and circling. Reorder into mission → problem → process → payoff if told out of order.
- **Speak the specifics.** "It blew up" becomes the number it blew up at; never "as you can see here". A vague verb is a re-take of one line, flagged, not written in.
- **Grade each beat S / C / A / R** (Surface: searchable, an AI answers it free; Competence: any competent person could film it; Adversity: what broke and what fixed it, with numbers; Reframe: an insight that flips how the viewer sees it). Flag the flat beats and which scar from 3a belongs there. Don't write the scar.
- **The ask comes after the first payoff, inside 0:30.** If the strongest measured result first lands after ~1:00, flag it as the line to move up.
- **The close** is one sentence naming the next video (it is also the end-screen video and the first "watch next" line in the description). No recap, no outro.
- Length: roughly 600 to 900 spoken words for 3 to 5 minutes. A thin take (no story, no specifics) goes back to 3b. **Never paper over a thin take by writing the missing parts.**

**Opening-order check (hard stop).** List every line of the arranged opening up to and including the first payoff, and label each:

| Label | What it is |
|---|---|
| `VIEWER HAS` | what the viewer already owns or puts up with, named before anything about the build |
| `PROMISE` | the title's result, in the viewer's words |
| `PAYOFF` | the first thing the viewer can use: the answer, the number, the first step |
| `ASK` | like, subscribe, a link, a download |
| `CHANNEL` | any line about the channel or the creator |
| `BACKSTORY` | how they got here, spec lists, tours |

- **Pass:** no `ASK`, `CHANNEL` or `BACKSTORY` ahead of the first `PAYOFF`. `VIEWER HAS` or `PROMISE` may open.
- **Fail → fix by moving the creator's own lines:** the ask goes right after the first payoff; channel and backstory go behind it, cut to one sentence or out. Never write a bridging line.
- **No payoff in the first minute** is a one-line re-take. Don't relabel a promise as a payoff to pass.
- Apply the profile's **Opening musts**; a missing one is written as `<must>: missing` and offered as a pickup, never written for them.
- Put the labelled list under **Opening order** in `pre-production/arranged-transcript.md`, with PASS or FAIL-then-fixed.

Run `/youtube-script-review` on the arranged transcript (with `BEGINNER: yes` if set). On an engine-built channel the script is the narrator lines, and the review runs before any narration is generated: generated audio is the costly step.

Give 2 to 4 notes (real problems only), then ask: **"Good to go, or do you want to re-take anything before visuals?"** Stop and wait.

## STATE 4: Shot list

Read `references/state-4-shot-list.md` in full, then build the shot list from the arranged transcript: direction pass first (`references/build-standards.md` §1), camera moves from `/motion-grammar` if you have it, then the beat table. Write it to `pre-production/shot-list.md`.

## STATE 4c: Shot-list lock [GATE]

Nothing generates or gets shot until this is approved: every still generated against an unapproved beat is wasted, and a shoot against the wrong plan is a re-shoot. Before showing it, check:
- It obeys the profile's **Production model** (face-first: a beat with no footage is re-tagged to voice + screen/graphics, never a generated stand-in face; real footage: each `[REAL-BROLL]` row names a shootable thing, and generated gap-fill appears only where nothing can be shot; a recurring character never narrates unless the profile says it may).
- No beat drifts into paid video generation.
- No photoreal image prompt carries a render-killer word (`8K`, `masterpiece`, `beautiful`, `flawless`, `dramatic lighting`, `award-winning`, `stunning`, `trending`); realism comes from lens, grain, grade and light.
- The ask lands inside 0:00 to 0:30, after the first payoff.

Ask: **"Shot list locked? Once you approve, every beat generates or gets shot against this table and nothing else."** Stop and wait.

## STATE 4d: Tool + source assignment (no gate; the checker is the stop)

Tag each beat `[HyperFrames]`, `[Remotion]`, `[Split]` or `[Skip]` (rules in `references/state-4-shot-list.md`), and give every `[HyperFrames]` / `[Split]` beat a SOURCE, searched fresh every video:
1. **catalog:** one query per scene, worded as the JOB in plain English, not the mechanism you imagine:
   ```bash
   npx --yes hyperframes@0.8.185 catalog --query "<scene or beat JOB>" --json
   ```
   Read the top five titles and look at previews (a snapshot render when the hosted poster won't load). Pick or reject in one clause. A weak keyword result: reword once before calling it a miss.
2. **port:** a component library site you trust; port the design into a seek-safe component.
3. **author:** only after both miss, with the miss on the record (`| miss: "<query>"`), and run the `report_gap` line the CLI printed.

After the pick, if you keep a folder of components already skinned for this channel and that exact item is in it, reuse the skinned copy (`← house: <name>`). Never pick something because it's already skinned. Within one video a component repeats only when the same recurring object repeats.

`[Remotion]` beats: a composition of yours that fits → `← remotion: <File.tsx>`, else `← author | miss: "no matching composition"`.

Write the block under `## Tool + source assignment (STATE 4d)` in `pre-production/shot-list.md` (format and a worked example in the reference), then:
```bash
python3 tools/prebuilt-check.py "$OUTPUT_FOLDER"
```
Non-zero = a beat has no source, an author has no logged miss, or a line doesn't parse. Fix the block, never the checker.

## STATE 5: Production

Read `references/state-5-production.md` in full before generating or capturing anything, and `references/build-standards.md` §2 before authoring any composition.

**STATE 5.0.5: Voiceover status [GATE].** Ask: **"Is the take clean enough to use as the voiceover, or are you re-recording it?"** Stop and wait. It decides the edit's shape (cut locked to the recording, or graphics placed freely against separate narration). Then fan out the lanes in the reference.

## STATE 6: Final review [GATE]

Verify the RENDER, not the composition:
- duration matches the voiceover; audio present (`tools/verify-media.py <export>`); no black or frozen stretches (`tools/frame-content-check.py <export>`);
- master at **-14 LUFS integrated, true peak ≤ -1 dBTP**;
- any timeline change after captions were made means the SRT is stale: re-derive it and spot-check against the rendered audio.

Then run the render critique once (`references/render-critique.md`): a fresh subagent judges the exported MP4. Fix its FAILs, re-render once, and bring its three worst problems with the cut. Ask: **"Here's the cut: what's off?"** Stop and wait.

On approval, a last check: does the first 30 seconds earn the next 30? Is the thing shown working, not just described (a timestamp you can name)? Anything flagged is surfaced, not silently fixed.

## STATE 7: Upload metadata

- **Title:** three options, browse-first for a stranger who typed nothing, specific, under ~70 characters, no inside references. Each through `tools/title-check.py`.
- **Description:** the first two lines say what the video actually is; chapters for anything 5 minutes or longer, timed from the FINAL cut; at most one natural resource link; the `NEXT STEP:` line from the viewer brief if it isn't `none`; the "watch next" video named in the close. Nothing the profile bans.
- **Tags:** 8 to 12, most specific first: 2 to 4 long-tail phrases (3+ words) taken from the same STATE 2 search (no new call), each with its volume and competition written beside it, then the profile's **Core tags**. Advisory, never blocking. The Data API returns tags alphabetized, so a read-back proves membership, not order.
- **Altered content:** answer it explicitly. Photorealistic generated people, voices, places or events → yes. Real footage, your own voice, clearly animated or drawn graphics → no. A synthetic narrator voice counts as altered (say yes). `/youtube-publish` passes the flag.
- **Thumbnail:** execute the STATE 2 concept, don't invent a new one. No `THUMB A/B/C` lines means STATE 2 was skipped; go back. Use only the profile's **Thumbnails → Sources, in order**.

Write `title.txt`, `description.md`, `tags.txt` at the folder root.

## STATE 8: Hand-off

Hand the folder to `/youtube-publish` (it gates on the channel ID, uploads unlisted or scheduled, and proves the result). Then, as the channel does them: `/shorts-cutter` for Shorts from the long-form, `/community-posts` for a post tied to it. Going public stays the creator's call.

---

## Rules (the traps behind the gates)

- **The narration is your voice.** A TTS pickup is allowed only for a short, flat, factual line (a number, a version string, a one-line correction). Test: does the line carry emotion, opinion, reaction or story? Then you say it. A whole video is never a pickup job; that's a re-take. An engine-built channel whose profile says "synthetic narrator" is the stated exception, disclosed as altered content.
- **Time everything to the real voiceover.** The shot-list durations are estimates for approval. Render once, against real word timing, and don't invent on-screen elements at assembly that would force a re-cut.
- **Never write instructions for an app you haven't opened.** A button name or menu path from general knowledge is fabrication with a plausible shape, and it fails when the viewer (or you) is in front of the app. Open it, screenshot it, then write. When an app has a GUI and your audience uses the GUI, film the GUI; the terminal is for off-camera measurement.
- **No angle-bracket placeholders in anything runnable.** `<model>` is input redirection in a shell. Write the literal value.
- **Public names, not slugs,** in titles, descriptions and on screen. Slugs belong to tooling only.
- **Passing checks are not a finished video.** `hyperframes check` validates structure; it has no opinion on motion, dead footage, empty frames or design. The gates in STATE 5 and 6 exist because each of those shipped past a clean `check`.
- **One review pass each.** The script review, the render critique and the final review each run once; what's left goes to the creator as known issues.
- **No research spiral.** STATE 2 is one pass. The gates are the only stops; everything else keeps moving.
