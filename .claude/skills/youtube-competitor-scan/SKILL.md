---
name: youtube-competitor-scan
description: >-
  One-pass scan of one channel's competitive set: what each competitor shipped recently, what actually
  carries each channel (the view distribution, not the subscriber count), and the Style DNA worth stealing
  from the outliers. Works on free yt-dlp pulls; uses the VidIQ MCP when it's connected. Findings land as
  observations, not as edits to any skill. Use when asked what the competition shipped, what carries a
  channel, or for Style DNA on an outlier.
when_to_use: '"/youtube-competitor-scan", "what did the competitors ship", "what carries <channel>", "Style DNA on this outlier".'
---

**Solves:** a one-pass read of the channels next to one of yours: recent uploads, what actually carries each channel, and the specific method worth replicating, tagged verdict-first. **Does NOT cover:** inventing video ideas from scratch (this validates and finds white space; ideas come from what you actually build or do), scanning two of your channels in one report, or editing any skill or pipeline from a finding. **Failure mode if misapplied:** reverse-engineering one transcript into "what drives the channel" and pushing it into the production pipeline; one video is not evidence, which is what the two-gate rule below exists to stop.

# YouTube Competitor Scan

## Needs

| App | For | Required? | Without it |
|---|---|---|---|
| yt-dlp | the free view-spread pull, oldest uploads, captions, handles | yes | nothing to measure |
| VidIQ MCP (paid outside app; its tools appear as `mcp__<server>__vidiq_*`) | channel search, outliers, similar channels, transcripts | optional | everything below has a yt-dlp route; you lose `vidiq_outliers` and similar-channel discovery |
| The competitor list in `profiles/<slug>.md` → **Competitors** | what to scan | yes | ask the user for 3 to 6 handles and why each is in the set |

## The competitor list lives in the profile

`profiles/<slug>.md` → `## Competitors`, one line per channel, grouped by tier, each with why it's in the set:
```
## Competitors
- Tier 1 (craft benchmark): @<handle-1>: steal the hook order and packaging
- Tier 2 (adjacency): @<handle-2>: same audience, a format this channel does NOT run
```
**Resolve channel IDs at runtime; never hardcode them.** Names drift, IDs go stale, and a fabricated ID is worse than none. Adding a channel = one line with its reason. Two reasons earn a slot: a **craft benchmark** (steal the method) or an **adjacency benchmark** (shares the audience or defines what this channel is NOT).

**Don't grow the set by similarity search alone.** A similar-channels pull in a hot niche returns mostly content farms; the tell is a huge 30-day subscriber jump with mediocre average views. Adding them poisons every later scan.

## Steps

0. **Pick ONE channel.** Ask if the user didn't say. Two channels in one report blend two unrelated lenses and double the cost. Read that profile's **Identity**, **Viewer**, **Formats** and **Constraints**.

1. **Pull each competitor's real view spread first; it's free:**
   ```bash
   yt-dlp --flat-playlist --playlist-items 1-80 \
     --print "%(view_count)s|%(duration)s|%(id)s|%(title)s" "https://www.youtube.com/@<handle>/videos"
   ```
   That gives the median, the top videos and how many are on-topic. The load-bearing question is **what carries the channel**: many channels survive on one outlier and a long tail far below it. The outlier is the signal; the median is the floor. (With VidIQ: `vidiq_channel_search` for format mix and counts, `vidiq_youtube_search` ordered by viewCount; it has been seen to miss outliers the free pull found.)
   - Note the last ~5 uploads per channel: title pattern, long or Short, views against the channel median.
   - **For a channel far bigger than yours, pull its oldest uploads too:** `yt-dlp --flat-playlist --print "%(view_count)s|%(title).70s" --playlist-items "-30:" "https://www.youtube.com/@<handle>/videos"`. Today's production is usually out of reach for one person; the format that first broke through may not be. Flat-playlist dates are unreliable; the list position marks them as oldest.
   - Handles from a video ID: `yt-dlp --print "%(uploader_url)s" <id>` (VidIQ's channel lookup returns no handle).

2. **Classify each recent upload** against the profile's **Formats** (the shapes this channel runs, and the defect shape), not a generic list. Mark formats this channel doesn't run as adjacency. **Carry:** outlier for its channel, or median? Only outliers get Style DNA.
   > **Never call a lane empty from a channel's niche tag alone.** The tag is its center of mass; its outliers are where white space actually gets tested. Run the view pull first.

3. **Style DNA on the outliers only, at most 3 per scan.** Transcript: `yt-dlp --skip-download --write-auto-subs --write-subs --sub-langs en --sub-format vtt -o "%(id)s" <url>` (or `vidiq_video_transcript` when connected). Fetch captions one video at a time: parallel fetches draw HTTP 429. Extract **how it works, not what it's about**:

   | Element | What to extract |
   |---|---|
   | Hook | How the first 18 to 30 s work: cold open, claim, stat, scene drop? Does it name the outcome fast? |
   | Arc | Challenge/experiment, list, narrative, reaction? A mission → payoff shape? |
   | Curiosity gaps | Open loops and teases: how set up, how paid off |
   | Retention craft | Re-hooks, pattern interrupts, time compression (do they show the waiting or cut it?) |
   | Explainer clarity | Benefit first, low friction ("you already have this, try it today") |
   | Tone / energy | Authority, humour, irreverence, vulnerability |
   | **Title format** | The title as slots, not words: `[N] levels of [X]`, `[$cheap] vs [$expensive]: [metric] doesn't mean what you think`, `[SUBJECT] JUST [VERB]`. A format transfers across niches |
   | **Thumbnail format** | The structure, not the picture: three panels / face + contrast / one bold subject. What varies across panels? |
   | **Click emotion** | Why a cold stranger clicks: curiosity gap · universally understood topic · wow/contrast · a divisive detail. Name ONE |

   > **Run the three pre-click rows on the scanned channel's OWN best performer before any competitor's.** A format proven on your own audience outranks a stolen one.

4. **Tag every finding verdict-first**, framed as what to replicate, never what they're doing:
   - `REPLICATE`: a specific method, hook or structure worth copying into a video on this channel (name the element and where it goes). Still subject to the two gates below before it edits anything.
   - `TRACK`: worth watching, not acting on.
   - `IGNORE`: off-identity, off-format (needs a cadence one person can't sustain), or fails a gate.

5. **Suggest 1 or 2 white-space angles:** "this method is working for [channel] as [format]; this channel's version is [angle] with [its differentiator]." It names where the white space is; it doesn't invent the video.

One pass. No rabbit holes.

## Two-gate rule: intel is an observation before it changes anything

A finding lands as an **observation** first (in the user's notes for that channel). It may change a skill, the pipeline or the idea queue only after BOTH:
- **Gate A, verified against real data, not one sample:** the channel's real format mix and view distribution, not one transcript.
- **Gate B, fits this channel's constraints** (profile → **Constraints**): production cadence one person can sustain, the persona (face or faceless), the subject matter. A tactic that needs daily-upload volume fails even though it "works" for them. A benchmark or comparison this channel can't genuinely perform (hardware or a subscription it doesn't have) fails outright.

Fail either → it stays an observation.

## Output

Deliver the scan inline. Anything durable (a notable new competitor, a strategic shift) goes into the user's notes for that channel, not only chat; a finding left in chat disappears. **Quote the proving line verbatim** (a title, a view count, a transcript line): paraphrased it's an opinion, quoted it's evidence. Name videos by title in the report, not by ID.

## Rules

- **VidIQ costs credits.** With it connected, call `vidiq_balance` at the start of a large scan; cap Style DNA at 3 outliers for signal, not cost. Check that a VidIQ tool exists on this machine's MCP before relying on it.
- **Before calling a cluster an opportunity, check whether the user already ruled it out** (their idea notes or the profile). A ruled-out cluster is reported as a record of what the lane rewards, never as a direction.
- **Similar-channel search on your own channel matches words in the name**, not the subject; a channel name with an ordinary word in it returns unrelated niches. Seed it with a competitor instead.
- **Volume channels are adjacency, not aspiration.** Same-news-same-day channels are worth scanning for explainer clarity and packaging (REPLICATE), never for their cadence (IGNORE).
