---
name: youtube-script-review
description: "One-pass review of a recorded transcript (or a script) for one of your YouTube channels, against a 13-dimension production-quality rubric plus that channel's identity layer from profiles/<slug>.md. Returns scores anchored to quoted lines, max 5 surgical fixes, and one verdict. Use when a transcript, recording or script is shared for a verdict before it ships."
when_to_use: '"review this script", "review my take", "is this ready to record", or a pasted transcript or caption file.'
---

**Solves:** ONE structured review of what was actually said on a recording (the normal case) or a written script, scored against a shared rubric plus the channel's identity layer, ending in one verdict. **Does NOT cover:** thumbnails (`/youtube-thumbnail-review`), descriptions and SEO, editing decisions, or rewriting the creator's words wholesale. **Failure mode if misapplied:** reviewing against the wrong channel's profile, scoring a research document as if it were a take, or grinding the same material through several passes; this skill gives one pass and ends.

# YouTube Script Review

## Step 0: The channel and its profile

Resolve the channel slug (from the request or `channels.json`; ask if unclear) and read `profiles/<slug>.md`. It supplies the identity layer: what the channel is, the viewer, the persona, the formats and the defect format, the allowed and banned calls to action, and the never-say list. No profile → say so, ask the user for the identity and viewer in two lines, and offer to save them as the profile.

**Recording-first.** Most creators talk on camera rather than read a script, so every finding must be actionable on a recording: a re-take, a cut, an on-screen caption, an added line. "Rewrite paragraph 3" is useless on a take. When the input is a drafted script (nobody's voice recorded yet), line edits are fine.

## Input

In order of how often it happens:
- **A transcript of the take:** pasted text, an SRT/VTT, or a video file (transcribe it first). For a YouTube URL: `yt-dlp --write-subs --write-auto-subs --sub-langs "en.*" --skip-download <url>`, and use the creator-uploaded track over the auto-generated one when both arrive (it is the corrected text). A 429 error is YouTube rate-limiting; wait and retry.
- A script: pasted text or a document link.

### Wrong-input guard: STOP before scoring

**If the input is not spoken words, do not score it.** Research notes, beat sheets, fact tables and outlines are ingredients; the take is the dish. Eight of the 13 dimensions (hook, arc, time-compression, voice, personality, density, payoff, most of real-failure) only exist in delivery, so scoring a document produces a meaningless low verdict.

**Tells:** addressed to the creator in second person ("don't say X") · tables and bullets instead of sentences · editorial instructions · no first-person narration.

**Read the intent: pasting research into a script review usually means "make this script-shaped."** Deliver a **story flow** in the same turn: an ordered beat list, each beat carrying its own facts, numbers and cautions inline, so nothing needs cross-referencing. Do not split beats and facts into two lists. Ordering that applies every time: open on the story with almost no numbers, put the first payoff before any ask, put the measurement that kills the obvious objection at the beat where the objection occurs, and put the honest limitation at the climax, not buried.

Alongside it, score only what material can show (dimension 13 specificity, dimension 2 scar depth graded per block, dimension 10 and the never-say scrub) and mark the rest `cannot assess — lives in delivery`. Add a do-not-say list: competitor names, unverified specs, and any line whose only source is Claude's own prose. Then emit `**No verdict — wrong input type.**` This does not use up the one pass.

## Process

### Step 1: Extract

Pull the full text and note: title (or options), runtime or word count, which of the profile's formats it reads as (none = a finding, not a guess), the section structure, any production notes, and, on a transcript, every place the words lean on the screen ("as you can see here"): those are dimension 13 defects whose only fix is a re-take or a voiced callout.

### Step 2: Score the 13 dimensions

Score each 0 to 10. **Anchor every score to a quoted line.** A score with no anchor is a defect.

| # | Dimension | What it measures | Anchor |
|---|---|---|---|
| 1 | **Hook (outcome in ~18 s)** | The first ~18 seconds name the outcome or the stakes. Not throat-clearing ("hey everyone, today…"). The outcome is the most surprising measured RESULT, not the premise of the comparison. The first ask (subscribe or a free item) comes after the first payoff line, still inside 0:30. A strong alternative: credibility by having LEFT the usual tool ("I stopped using X") → promise → an honest counter-tease, which scores only if the counter is paid off honestly. | 8+ = stakes or result in the first sentence. Below 6 = preamble first, an ask before the payoff, or the strongest result buried past 1:00. |
| 2 | **Scar depth (S / C / A / R)** | Grade each beat: **S**urface (searchable, an AI answers it free) · **C**ompetence (a process any competent person could film) · **A**dversity (what broke, the pattern, what fixed it, with real numbers) · **R**eframe (an insight earned from real volume that flips how the viewer sees it). Tutorials are fine; a tutorial that stays S/C is clonable. | 8+ = the spine is A/R, every teaching segment carries a scar. Below 6 = mostly S/C. Quote each flat beat and name the scar that belongs there; never invent one. |
| 3 | **Arc** | Mission → problem → process → payoff, all present, in order. | 8+ = all four land. Below 6 = one missing (usually the problem or the payoff). |
| 4 | **Real failure shown raw** | At least one real stumble or dead end, shown unsanitized, not a humble-brag that resolves in five seconds. | 8+ = a genuine break with consequences. Below 6 = everything worked. |
| 5 | **Outcome-first** | A stranger (the profile's viewer) wants this result. | 8+ = the result is the draw. Below 6 = tool-first, inside-baseball. |
| 6 | **Time-compression** | Waits (renders, generation, installs) are cut to the result in the writing: prompt → cut to the finding → reaction. | 8+ = waits compressed. Below 6 = "now we wait…" narrated. |
| 7 | **Voice** | Sounds like the profile's persona actually talking. Not smooth, not template. | 8+ = unmistakably them. Below 6 = could be any channel. |
| 8 | **No hype / course / funnel** | No soft-pitch, no "link for my course", no hype adjectives, no "smash that like". | 8+ = clean. Below 6 = any pitch bolted on. |
| 9 | **Personality** | It has a pulse: reactions, opinions, a point of view committed to. | 8+ = alive. Below 6 = flat narration. |
| 10 | **CTA + never-say + close** | The ask matches the profile's allowed calls to action. The last spoken beat is ONE sentence naming the specific next video (the one the end screen will carry), after the payoff, no recap, no outro. A close with no named next video caps this at 6. Plus the never-say scrub below. | 8+ = right ask, named next video, scrub clean. Below 6 = a banned CTA, or a never-say hit. |
| 11 | **Density** | Every line moves the story, teaches, or lands a reaction. Filler ("anyway", "so basically", "without further ado", restating) is an exit ramp. | 8+ = under ~5% filler. Below 6 = ~15%+. Quote the filler. |
| 12 | **Payoff matches the promise** | The payoff cashes the hook's check. An honest failure satisfies a hook that framed an uncertain attempt; overpromising a triumph does not. | 8+ = cashed. Below 6 = overpromised. |
| 13 | **Specificity** | Every concrete fact is SPOKEN: numbers, costs, model names, commands, error messages. Vague verbs ("it blew up", "pretty expensive", "as you can see") are the defect: a transcript with numbers is what search and AI answers quote. Every measured claim also states where it stops holding (one run, this machine, what it does not show). | 8+ = quotable, bounded claims. Below 6 = vague verbs carry key beats. Quote each and name the specific it needs. |

#### Never-say scrub (binary)

Search the text for every item in the profile's **Never say** list, and for anything that plainly identifies an employer, a private person, an internal project or an address even if the list forgot it. Flag each hit with its location and a generic replacement. **Any hit forces Needs Rework.**

#### Named-person claims (binary)

Satire or commentary about an unnamed type can invent freely. A claim of fact about a **named real person or company** (what they did, said, sold, or got caught doing) must trace to a source in front of you, and the joke cannot change what the source says. List each as `sourced` / `unsourced` / `contradicted`. **An unsourced accusation of fraud, cheating, a crime or incompetence against a named person forces Needs Rework.** Fix: source it, cut it, or make the target unnamed.

#### Satire and commentary channels

If the profile says the channel is satire, read the rubric through that lens: 2 → depth of the observation (S = restating the news, C = a one-liner on a fact, A = the absurd detail shown, R = the quiet part said out loud); 3 → setup, escalation, topper; 4 → the target's real absurdity shown, not asserted; 6 → usually N/A, score pacing; 7 → the channel's narrator voice, with generic sarcasm ("dumpster fire", "lost its collective mind") as the defect; 13 → invented numbers about an unnamed genre are part of the bit, facts about named people are not. **Punch up:** the target is the seller, never the buyer who fell for it.

### Step 3: Title

For each title option: does it promise the OUTCOME, not the tool? 50 to 70 characters? Would the profile's viewer, a stranger, click it? A curiosity title is fine; then the description and tags carry the search terms. Recommend one.

### Step 3b: Accessibility

- **Outsider test:** would a non-technical family member get the premise from the title (plus the thumbnail if one exists)? If it only lands for insiders, that's a title finding.
- **Jargon:** every acronym or term needs a one-sentence plain definition at first use, or a real reason the viewer already knows it. Quote the line where an undefined term first appears. Always emit `JARGON: N terms, M undefined`.
- **Viewer test:** would the profile's viewer watch to the end? Answer by naming the specific belief, want or fear from the profile's **Viewer** section that the take serves or violates. Never a generic sentence. No Viewer section → mark it `unverified`.
- **Beginner videos:** if the user says the video is for complete beginners, the outsider test and jargon check become binary: any undefined term, or a title an outsider can't parse, forces Needs Rework.

### Step 3c: Close read (always runs)

Read it once more as a viewer hearing it once. Flag up to 5, each with the line and the fix type (cut / caption / pickup), plus a rewrite in their words for a tangled sentence:
- contradictions (one thing named two ways, or called current after it was said to be gone)
- a payoff claim with no sentence explaining why it worked
- two lines making the same point (keep the stronger)
- a sentence that only parses on paper
- a price, plan or "free" claim about a named product that may be wrong (mark `unverified` and say what to check)

These appear even on Ready to Record and don't change the verdict alone.

### Step 4: Fixes

If any dimension is below 7, the scrub flagged, or a binary gate fired: up to 5 surgical fixes, each saying WHAT, WHERE, WHY. Never rewrite whole sections. Aim for under 15 minutes total; say so when they won't fit.

### Step 5: Production notes

1 to 3 edit notes: which waits to cut, where a reaction or callout reinforces the payoff, where an on-screen caption saves a re-take.

### Step 6: Check before emitting

Every score cites a line, every fix states WHAT/WHERE/WHY, the verdict follows the logic below, and any scrub hit forced Needs Rework. Report `Self-Audit: PASS` or the unmet item.

## Output

```
## Script Review: [Title]

**Channel:** [slug]   **Overall:** [average of 13, 1 decimal]/10
**Self-Audit:** [PASS | unmet item | no verdict issued — input was not a take]
**Never-say scrub:** [Clean | N hits below]
**Named-person claims:** [Clean | N unsourced below | N/A]
**Format:** [a format from the profile | none detected]
**Verdict:** [Ready to Record | One Fix Needed | Needs Rework]

### Scores
| Dimension | Score | Note (quoted anchor) |
|---|---|---|
| Hook | X/10 | |
| Scar depth | X/10 | |
| Arc | X/10 | |
| Real failure | X/10 | |
| Outcome-first | X/10 | |
| Time-compression | X/10 | |
| Voice | X/10 | |
| No hype/course/funnel | X/10 | |
| Personality | X/10 | |
| CTA + never-say + close | X/10 | |
| Density | X/10 | |
| Payoff vs promise | X/10 | |
| Specificity | X/10 | |

### Title
### Accessibility (outsider test · JARGON: N terms, M undefined · viewer test)
### Close Read
### Fixes
### Production Notes
### Verdict
[One sentence.]
```

## Verdict logic

- **Ready to Record:** all 13 at 7+, scrub clean, no unsourced named-person claim.
- **One Fix Needed:** exactly one dimension below 7 (and it is 6), scrub clean.
- **Needs Rework:** two or more dimensions below 7, OR any dimension below 6, OR any never-say hit, OR an unsourced accusation against a named person, OR the beginner-video gate fired.

Every result lands in exactly one bucket; if it seems not to, re-read these three lines.

## Hard rules

1. **Never rewrite the creator's voice.** Fixes are surgical and doable on a recording: "cut X", "re-take the line at 2:10 and say the actual number", "add a caption after Y".
2. **Bias toward Ready to Record.** 7+ across the board and a clean scrub: say so and stop. Don't hunt.
3. **One pass.** No second round unless something is genuinely broken.
4. **Respect the author's production notes** unless they break the profile.
