---
name: tool-short
description: "Builds a faceless 'one free tool' YouTube Short on engines/tool-shorts/: a fact-checked ~245-word script, your own recorded narration (or an optional synthetic narrator), kinetic type over code-drawn cards at 1080x1920, a mastered render verified on a phone sheet, code-drawn thumbnails gated by /youtube-thumbnail-review, and titles plus a description checked for phrases copied from the style's source. Hands the finished Short to /youtube-publish."
when_to_use: '"/tool-short <topic>", "make a tool-Short about X", "a Short in this style about X".'
---

**Solves:** turning one tool or feature into a finished, verified vertical Short in the tool-Short style (the hook is the title spoken, a feature stack, a payoff, a plain follow close), on the existing engine. **Does NOT cover:** modelling a new channel's style, long-forms or Shorts cut from a long-form (`/youtube-pipeline`, `/shorts-cutter`), or the upload (`/youtube-publish`). **Failure mode if misapplied:** a feature list written from memory instead of the tool's own docs ships a false claim under a confident narrator, or the style source's phrasing leaks into the copy and the Short reads as a copy, not a style match.

# Tool-Short

## Needs

| App | For | Required? | Without it |
|---|---|---|---|
| `engines/tool-shorts/` (+ `engines/satire/`, which it imports for narrator, timeline, music, mix and master) | the whole build | yes | |
| HyperFrames (`npx hyperframes`, Node) + headless Chrome | `check`, `sheet` and `render` | yes | |
| ffmpeg / ffprobe | mix, master, verify | yes | |
| A microphone (or macOS `say` for a stand-in draft) | narration you record, one file per line (`NARRATOR = {"takes": "takes/"}`, the default) | one of the two narration routes | |
| VoiceStudio (local TTS app at `127.0.0.1:3900`; [github.com/debpalash/VoiceStudio](https://github.com/debpalash/VoiceStudio), this repo hasn't verified the install steps) | a synthetic narrator instead | optional | record the lines yourself |
| Whisper (word timings; `whisper-cli` for single-line checks) | timeline and the verify transcript | yes | |
| MusicGen (local, through the satire engine's `music` step) | an optional music bed | optional | no bed, or a licensed track |
| `tools/verify-media.py` | contact sheet, phone safe-zone sheet, transcript | yes | |

**Licensing call before a monetized channel:** the narrator model weights some local TTS apps ship with, and the MusicGen-small weights, are licensed CC-BY-NC (non-commercial). Whether a Short narrated or scored with them may run on a monetized channel is your call to make with the licences in front of you; if in doubt, record the voice yourself and use a licensed music track. Disclose a synthetic narrator as altered content at upload either way.

Read first: `engines/tool-shorts/README.md` (the look, the build commands, the plan vocabulary) and its worked example.

## Steps

Report progress at each step; stop and ask only where a step says to.

### 1. Topic, channel, narrator

- **Topic:** from the request or the user's idea backlog.
- **Channel:** a slug from `channels.json`; ask if not named, never assume. Read `profiles/<slug>.md` → **Persona**, **Calls to action**, **Never say**, **Thumbnails**.
- **Narrator:** recording it yourself is the default (`NARRATOR = {"takes": "takes/"}`). Offer the synthetic narrator only if VoiceStudio is set up, and if the profile says the channel's voice is the owner's own recording, never default it to a synthetic one; ask when unsure.

### 2. Research gate (before any script line)

Read the tool's own docs or repo, fetched this session. Write a 4 to 8 bullet fact base, each with its URL and the read date, into the Short's `README.md`. **Every feature the script names traces to a bullet.** Plans and prices are read live, never recalled. A fact you couldn't verify stays out of the script.

### 3. Script (`script.txt`)

- **Length:** 245 words (233 to 257); check with `wc -w`. A synthetic narrator reads about 2.6 words a second, so this lands near 90 s.
- **Hook:** the title, spoken in full, as the first line. No warm-up.
- **Problem beat:** what's broken or costly without the tool.
- **Explainer beat:** "there's one detail that changes everything" style, naming one concept in plain words.
- **Feature stack:** four to six abilities, one sentence each, each ending on what the viewer gets. Rule-of-three lists and concrete numbers from the fact base.
- **Turn:** hold the strongest feature for last, behind a turn line in original wording.
- **Payoff line,** then a **plain follow close.** Never a comment-gated giveaway ("comment X and I'll send you…"): engagement bait.
- **Original wording only.** Match how the style works, never its lines.

### 4. Plan (`<short folder>/plan.py`)

The Short's folder can live anywhere you keep projects. Copy the worked example (`engines/tool-shorts/examples/hello/`: `plan.py`, `thumbs.py`, `README.md`, `.gitignore`), keep its `NARRATOR` line for recorded narration, then write the shots:
- `kshot(key, lines, visual, zone)`, one per script beat; `*word*` = heavy keyword, `_words_` = italic accent. One to three emphasized words a line.
- `vis(kind, <moment>_at=VS(i, off) …)` for the card, every moment timed to a narrator line.
- Reuse the engine's shared components first. A one-off card goes in the Short's own `components.py` (`COMPONENTS = {kind: C_fn}`, `CSS = "..."`, kinds and classes prefixed per Short), merged in by the engine; add to the engine itself only a card several Shorts will share. Draw it in the 1080x860 design box, which the engine scales into the Shorts safe area.
- **Drawn screens** (an app, phone or terminal drawn in code): 3 to 7 real strings, placeholder bars at the edges, cropped off an edge, every change moves.
- `SFX` names are the entries of `sfx.ORDER` in `engines/satire/sfx.py`, all synthesized on first use: `copier crash ding fan lock paper printer scribble shutter sparkle stamp tick typing whoosh bleep pop click key thud hit riser softclick`. **Never place an effect on a spoken keyword:** it can mask the word in the mix (a "Type" was once heard as "Stop").

### 5. Build and look

```bash
cd engines/tool-shorts
python3 -I build.py <short folder> takes                  # recorded narration: lists takes/001.wav ... with each line's words
python3 -I build.py <short folder> timeline film check
python3 -I build.py <short folder> sheet
```
**Recorded narration:** after `takes`, record one file per line named as `takes/lines.txt` lists (`001.wav` is the first line in plan order; `.wav`, `.aiff`, `.m4a`, `.flac` or `.mp3`), the words exactly as listed (markers already stripped). `timeline` stops with the list of any missing take, and stops if a line was added, removed or reworded since the list was written: re-record those, then run `takes` again. For a timing draft before recording, the engine README's `say` loop makes stand-in takes.
`check` must end `Check passed`. Known, accepted warnings: the structural ones (`nested_structure`, `too_dense`, `too_large`), mockup text under 28 px (screen texture inside drawn devices), a dimmed background line that flashes. Any `✗` error is fixed, not accepted. **Read `out/sheet.jpg`:** every card on its line, nothing overlapping the type.

### 6. Render and verify

```bash
python3 -I build.py <short folder> music render mix master    # music is optional and slow
python3 <repo>/tools/verify-media.py --expect 1080x1920 --phone --outdir <short folder>/out/verify <short folder>/out/final.mp4
```
Exit 0 is a pass. Exit 3 means the media passed but no transcript was made, so what the audio says is UNVERIFIED: not a pass.
- **Read `out/verify/phone-sheet.png`:** nothing load-bearing in the red Shorts UI zones (the right rail, the bottom band, the top strip).
- **Read the transcript:** its word count equals `script.txt`'s. A key word heard wrong: transcribe that one line alone (`whisper-cli -m <model> -mc 0 -nt <line.wav>`; the line files are in `vo/`, mapped in `beats.json`). Clean alone means the mix masked it: move the effect off it.

### 7. Thumbnails

Write `thumbs.py` in the Short's folder (copy the example's) with three to five concepts, then:
```bash
cd <short folder> && python3 -I <repo>/engines/tool-shorts/thumbs.py .
```
Overlay: a centered mixed-weight block with one phrase in the black pill (`tpill`), in your own words. **If the profile's thumbnail signature is a real face or a real artifact, every concept carries one;** a drawn-mockup-only tile fails that channel's signature check. The tile's text must not repeat the title. Run `/youtube-thumbnail-review` (9:16 Short mode) on the pick.

### 8. Metadata and the copy check

Write `metadata.md` (`## Titles` with three, `## Description` in a code block, `## Upload notes`). Calls to action and footer come from the profile, never improvised. Then:
```bash
cd engines/tool-shorts && python3 -I overlap.py <short folder> --source @SourceChannel
```
`--source` is required: the YouTube handle of the channel whose style the Short models (`yt-dlp` fetches its Short titles, top descriptions and captions fresh each run). Exit 0 = no shared 3- or 4-word runs with that copy. Exit 1: reword the named runs and rerun. Exit 2: the fetch failed, so the check is **unverified**; say so, never call it a pass.

### 9. Hand off

Hand the folder to `/youtube-publish` with the channel slug. A synthetic narrator means altered content is disclosed. If the topic came from an idea backlog, tell the user it can come off once the Short is public.

## Rules

- **Fonts:** name only fonts actually installed on the rendering machine; a missing font fails `check` (`font_family_without_font_face`). The engine's defaults are system fonts for that reason.
- **Import order:** the engine's plan kit APPENDS the satire engine's path. Putting it first makes `import film` load the satire engine's 16:9 builder (the page then asks for `scenes.js`).
- **Class names:** the thumbnail pill is `.tpill`; the film already owns `.pill` (absolutely positioned), and a collision shoves the pill off-center.
- **Frame 0 is the feed thumbnail:** the opening shot's first phrase and visual are on screen at 0 s by design.
- **Synthetic narration is the VoiceStudio app.** `not reachable` on `timeline` means it isn't running; start it, or switch the plan to recorded takes. Several Shorts narrating at once share it at about one line a minute each.
- **Memory (VoiceStudio only):** after narration, unload the narrator model before `music` (for the OmniVoice narrator: `curl -X POST http://127.0.0.1:3900/model/unload/sidecar:omnivoice`). MusicGen next to a loaded narrator model and a render has been killed with exit 137 (out of memory). Run `music` and `render` one Short at a time.
