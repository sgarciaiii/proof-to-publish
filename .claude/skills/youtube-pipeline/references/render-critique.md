# Render critique: one pass, before anyone sees the cut

Every STATE 5 gate measures something mechanical: structure, motion, dead clips, empty pixels. None can tell that a terminal line is unreadable on a phone, that the voice names something the frame doesn't show, or that two captions double-expose at a swap. This pass catches those before the creator does.

**When:** STATE 6, after the post-render gate passes and duration, audio and loudness are checked, before "Here's the cut: what's off?". Once per long-form render.

## 1. Build the review kit (main thread)

```bash
EXP="$OUTPUT_FOLDER/exports/<final>.mp4"
REV="$OUTPUT_FOLDER/pre-production/review"
python3 tools/verify-media.py "$EXP" --frames 24 --outdir "$REV/spread"            # whole-cut spread + transcript
python3 tools/verify-media.py "$EXP" --phone --no-transcribe --outdir "$REV/must-read" \
  --at "0,1,2,3.5,<must-read seconds>"                                            # the must-read moments at phone width
```

**Must-read seconds** come from the shot list and the transcript: every number bomb, every terminal or UI line the voice names, every on-screen claim, every ask, every same-slot text swap. `0,1,2,3.5` covers the cold open. An even spread alone misses all of these.

## 2. Spawn the critic

One fresh subagent that did NOT build the composition. Hand it: the sheet paths, the transcript from the spread run, the shot list (what was promised), the profile's brand tokens, and this file. It judges only the sheets and the transcript, never the code or a preview. When a moment is ambiguous it asks for a still at that second (`--at`); it doesn't guess.

## 3. Criteria: PASS or FAIL, a timestamp on every line

| Criterion | PASS | FAIL if |
|---|---|---|
| Cold open (0 to 4 s) | Frame 0 already reads; the promise lands before 4 s | Frame 0 empty; the open is screen recording |
| Phone readability | Every must-read line reads at phone width; the ask is the most legible thing on its frame | Any must-read line or ask illegible at 360 px |
| Says what it shows | Every noun the voice names is visible at that second; on-screen words match the voice or are a deliberately shorter caption | The voice names something not on screen, or an overlay paraphrases |
| Motion | Hero elements choreographed in and readable ON their word | A fade-only hero entrance, or a hero move visibly late |
| Pacing | Still and card beats change every 2 to 4 s (footage exempt) | A still or card sits more than 4 s unchanged |
| Brand | The profile's tokens, the real fonts rendered, asks in YouTube red + white, real logos | Wrong colours, a fallback font, a brand-tinted ask, a redrawn logo or UI |
| Polish | Clean swaps, cuts and masks | Any failure mode below on screen |

## 4. Failure modes to check one by one

1. Frame 0 empty or black; the first word only reads at frame 3 or later.
2. Hero text or an ask lands after its word (the entrance started ON the word).
3. An ask or URL about 10 px tall at phone width.
4. Two lines in one slot at once at a swap.
5. A caption leaves before its scene moves, orphaning its sub-caption.
6. A container on screen with its content scheduled later (short holes the 2 s frame-content check can miss).
7. Type from one scene leaking outside its window.
8. Type crossing busy footage while the camera moves.
9. Glyph tops showing through a mask on a rise's first frame.
10. A white flash or blank frame at a cut on a dark film.
11. The voice names something too small to see.
12. A must-read terminal line left at full-frame recording scale; it needed a punch-in.

## 5. Output: append to `pre-production/review_log.md`

```
## Render critique: <export filename> · <YYYY-MM-DD>

| Criterion | PASS/FAIL | Evidence (timestamp + what is on screen) |
|---|---|---|

**3 worst problems** (ranked by damage, timestamp + cause; list them even when everything passes)
1.
2.
3.

**Fix for each FAIL** (what changes, where, how it will be verified)

**Verdict:** CLEAN | FIX FIRST
```

## 6. What the main thread does with it

- **FIX FIRST:** fix the FAILs only, re-render once, re-run `tools/frame-content-check.py` plus the failed checks. Not another full critique.
- Show the cut **and** the three worst problems in plain sentences. The non-FAIL ones are the creator's call: not silently fixed, not silently dropped.
- **One pass. It never loops.** Anything still wrong goes to the creator as a known issue.
