---
name: youtube-analytics
description: "Pulls live YouTube analytics for your channels: Partner Program progress (subscribers and watch hours), views, video count, the traffic-source mix, and the retention curve of the newest long-form with the line viewers left on. Includes a fixed-order diagnostic for a video that underperformed. Use when asked for stats, Partner Program progress, where views came from, retention, or why a video underperformed."
when_to_use: '"analytics", "how are the channels doing", "where did the views come from", "why did this video flop", "retention on the new video".'
---

**Solves:** live stats, traffic mix and retention for the channels in `channels.json`, each pulled through a channel-ID-gated script, plus a fixed-order diagnostic for an underperforming video. **Does NOT cover:** publishing or editing videos, or taking YouTube's own AI assistant's advice (the bridge below extracts numbers only; the diagnosis lives here). **Failure mode if misapplied:** diagnosing against the wrong baseline (a lifetime channel average instead of a same-type video in its first week, or another channel's numbers), or layering several fixes when the rule is "the first failure found is the diagnosis."

# YouTube Analytics

## Steps

1. **Pull live stats** for the channel asked about; no channel named = every channel in `channels.json`.
   ```bash
   python3 tools/youtube-stats.py --channel <slug>
   ```
   Writes `out/<slug>-stats.json` and stops on a token/channel mismatch. Each channel has its own token in `~/.config/<slug>-youtube/`; never reuse another channel's.

   > **The numbers do not share a vintage. Never report them as one snapshot.**
   > - **Watch hours lag about 3 days** (the Analytics API is batch-processed). Flat watch hours right after a launch is the API, not the audience. `tools/youtube-traffic-sources.py` prints the last day that has data.
   > - **`video_count` is a YouTube aggregate that can under-count.** If it drops, check `python3 tools/youtube-catalog.py --channel <slug> --refresh` before saying videos disappeared.
   > - **Channel views trail the per-video sum.** A jump between pulls is traffic landing late: say "accrued since <date>", never "in the last N hours".

2. **Traffic-source mix**, when the question is where views came from:
   ```bash
   python3 tools/youtube-traffic-sources.py                  # every channel
   python3 tools/youtube-traffic-sources.py --channel <slug>
   ```
   Lifetime and trailing 28 days, per channel, plus a one-line summary to paste into notes.
   - The window ends on the last day WITH data, not today. Don't override it.
   - **`external` is every off-platform referrer**, not any one site. It is the ceiling on a single referrer's share, never its value.
   - A raw SCREAMING_CASE source code in the output is a new type the API added. Add it to `LABELS` in the script; never fold it into "other".

3. **Retention on the newest long-form**, every pull:
   ```bash
   python3 tools/youtube-retention.py          # no arguments is the normal pull
   ```
   Each channel's newest public long-form at least 3 days old (a younger one returns an empty curve). Prints checkpoints plus the steepest drops, each with the caption line spoken when viewers left. `--channel <slug>` narrows it; pass a video ID for a specific video. Quota: about 250 units per channel.

4. **Summarize**, short and per channel: Partner Program progress (subscribers / 1,000, watch hours against the current bar; the stats script carries it), views, video count, the change since the last pull if notable, and one retention line: the newest long-form's biggest drop, quoted, for example *"lost 14 points at 0:04 to 0:08, on 'Don't you hate when…'"*. That is an observation, not a verdict.

---

## The Studio-only inputs: the Ask Studio bridge

Per-video **impressions, CTR and the new-vs-returning split are Studio-only**: the API returns 400 on impressions and CTR. **Retention is not Studio-only**; use `tools/youtube-retention.py`.

**Ask Studio** (the assistant inside YouTube Studio, desktop browser) is the bridge: Claude writes the prompt, the user pastes it into Ask Studio and pastes the raw numbers back, and the diagnostic runs on them. Make sure Studio is on the right channel first (`ytcfg.get('CHANNEL_ID')` in the page against `channels.json`).

**Extract numbers, not Ask Studio's advice.** Its tips are model output; the diagnosis stays here.

```
For my video "<TITLE A>" — and for comparison, my video "<TITLE B>" — report ONLY these
raw figures, each video's FIRST 7 DAYS after publish (set the window manually). No advice,
just the numbers:

| Metric (first 7 days)        | <TITLE A> | <TITLE B> |
| Impressions                  |           |           |
| Impressions CTR (%)          |           |           |
| Views                        |           |           |
| Average view duration (mm:ss)|           |           |
| Average percentage viewed (%)|           |           |
| New viewers (%)              |           |           |
| Returning viewers (%)        |           |           |
```

Without Ask Studio, the same numbers come from Studio's Analytics tab by hand.

---

## Click-through baseline: which old videos deserve a thumbnail test

1. **Baseline** = the average **first-7-days impressions CTR** of the channel's **last 10 public long-forms**. One Ask Studio paste (prompt below). Keep it dated in your notes; add a line per refresh rather than overwriting.
2. **Below baseline → candidate for Studio's Test & Compare.** Test a big change (a different concept, not a color tweak), thumbnail first, title only after that test ends. One variable at a time.
3. **Refresh** after 3 or more new long-forms.
4. Which candidates get a test is the owner's call. This produces the list.

> **Never push a thumbnail through the API while a Test & Compare runs on that video:** the API write cancels the test. `youtube-uploader.py update --thumbnail` refuses without `--no-ab-test` for that reason.

```
For my 10 most recent public long-form videos (exclude Shorts), report ONLY these raw
figures for each video's FIRST 7 DAYS after publish. No advice, just the numbers:

| Video title | Publish date | Impressions (first 7 days) | Impressions CTR % (first 7 days) |
```

Claude computes the average and flags the videos below it.

---

## Underperformer diagnostic

Run when a video has been up 48+ hours and something looks off. Fixed order: **the first failure found is the diagnosis.** One fix at a time.

**Inputs:** time up · impressions + CTR · average view duration / % viewed · retention shape and the line at each drop (`tools/youtube-retention.py <video_id>`) · title and what the thumbnail shows · **new-vs-returning split** (the clearest sign of whether it escaped the core audience).

**The right comparison:** a **same-type video on the same channel**, both in their **first week**. Not the lifetime channel average, not another channel.

**Under 48 hours or no Studio access:** shrink the thumbnail to phone size. Can a stranger tell what the video is about before reading the title? Does the first sentence deliver the title's promise? Those two catch most failures without a number.

1. **Packaging failure.** CTR clearly below the channel's similar videos: seen, not clicked. Fix: a new thumbnail (3 to 4 words, clear on its own) and a plainer title. The only failure worth fixing on a live video.
2. **Intro failure.** CTR fine, but a steep drop in the first 30 to 60 seconds: the video did not deliver what the click promised. Fix: name the line the drop sits on and note the mismatch for next time.
3. **Body failure.** The intro holds but retention bleeds through the middle: pacing. Fix: quote the line where the bleed starts and trim that kind of section next time. A drop flagged "follows a rewatch spike" is usually viewers seeking, not leaving.
4. **Idea failure.** CTR and retention healthy, impressions never grew: a demand problem. Near-zero new viewers = it never left the core audience; healthy new viewers with flat impressions = the topic pool is small. Fix: check demand before the next one.

> **One video's drop is an observation, not a rule.** A kind of line becomes a script rule only after it drops viewers on several videos.

**Output:** Diagnosis (one word) · Evidence (which numbers) · Fix for this video (only packaging is fixable live) · Fix for the next video (one action) · Lesson (one sentence; keep a running list).
