---
name: community-posts
description: >-
  Drafts and stages a YouTube Community post (image carousel, question, update or poll) for one of your
  channels, tied to a long-form. Posting is manual by default: the Data API has no community-post endpoint,
  so the owner pastes it in YouTube Studio. An opt-in browser path can post a staged carousel, only when the
  user asks for that in the session.
when_to_use: '"/community-posts", "make a community post", "make a carousel for the video", "make a poll", "post the carousel".'
---

**Solves:** drafting a Community post tied to a long-form and staging it paste-ready (images at the right size, caption verified on disk), the between-uploads visibility lever: image posts also surface in the Shorts feed, so they earn reach at any subscriber count. **Does NOT cover:** the upload, pin or end screen (`/youtube-publish`), cutting Shorts (`/shorts-cutter`), or posting through the Data API (there is no write endpoint). It stops at a paste-ready post unless the user explicitly asks for the browser path in Step 2b. **Failure mode if misapplied:** posting to the wrong channel (gate on the channel ID, never the browser avatar), or a generic "new video is up" with no hook: a post that doesn't stop the scroll is worse than none.

# Community Posts

## Needs

| App | For | Required? | Without it |
|---|---|---|---|
| ffmpeg / ffprobe | reframing photos to 1:1; checking every image is 1080x1080 | yes for image posts | text-only posts |
| `tools/thumbnail.py` + headless Chrome | re-authoring graphics as native square cards (HTML → PNG) | for composed slides | use existing square art |
| A browser signed in to the channel (e.g. Claude in Chrome) | the opt-in auto-post (Step 2b) | optional | the owner posts in Studio (the default) |
| YouTube "Advanced features" on the channel (Studio → Settings → Channel → Feature eligibility) | the Posts tab and composer | yes | no composer appears; this is the first thing to check |

## Step 0: Channel and parent

The channel is a slug from `channels.json`; resolve it from the tied long-form (`python3 tools/youtube-catalog.py --channel <slug> "<title fragment>"` gives its ID) and ask if it's ambiguous. Read `profiles/<slug>.md` → **Persona** (voice), **Calls to action** (what a post may ask for) and **Never say**.

## Input

| Form | Behavior |
|---|---|
| `/community-posts` | Ask: "Which long-form is this tied to (title or URL), and what type: carousel, question, update or poll?" |
| `/community-posts <title or URL>` | Draft a post tied to that long-form |
| called from `/youtube-publish` | Draft for the video just published |
| "post the carousel" / "auto-post it" | An explicit automation request: stage as needed, then Step 2b |

**Where it's staged:** a `community/` folder inside the parent video's project folder (wherever the user keeps it), e.g. `community/carousel-01/`. Never a scratch dir.

## Step 1: Pick the type and draft

| Type | When | Shape |
|---|---|---|
| **Image / carousel** | **The default for a long-form drop.** Image posts (up to 10 images, optional soundtrack) surface in the Shorts feed, so they reach people at any subscriber count | 1 to 10 images + a caption, hook first |
| **Question** | To start a comment thread or gather ideas | One sharp open question, tied to the video's topic |
| **Update / text** | Announce the drop, a build-in-public note, behind the scenes | 1 to 3 lines, hook first, link the long-form |
| **Poll** | Only once the channel HAS an audience: polls reach subscribers, not the Shorts feed. At a low subscriber count a poll is a message to an empty room | A question + 2 to 5 options tied to the video's tension |

**Copy rules:**
- **Front-load the hook.** The feed collapses a post after 2 or 3 lines behind "Read more"; the first line must stop the scroll on its own.
- The channel's own voice (profile → Persona): specific and peer-level, never "Hey everyone! New video is up". No hype, no manufactured urgency.
- One clear ask (watch / answer / vote). Link the parent when announcing.
- Only the calls to action the profile allows. **Never a comment-gated giveaway** ("comment X and I'll DM you"): it's engagement bait and reads as funnel grammar.

**Show the draft and get a one-word `approve` / `revise: …` before staging or posting:**
```
TYPE: carousel
POST:
<first line: the hook>
<optional 1–2 more lines>
SLIDES: 01 … NN (one line each)
TIED TO: <long-form title + URL>
```

### Carousel staging

1. **Up to 10 images, in this order:**

   | Slide | Job | What it is |
   |---|---|---|
   | 1 | **Hook: a bold claim + a real number** | The scroll-stopper and most of the outcome. Thumbnail grammar: `3 PANS. 20 MINUTES.` / `ZERO SUBSCRIPTIONS.` A claim with no number is a caption, not a hook. Re-measure the number every time |
   | 2 | **Stakes** | One line: what it costs a stranger not to know this |
   | 3–7 | **Value** | The substance, **extracted from the long-form, never invented.** A carousel is the video's second surface, not a new writing job |
   | 8 | **Receipts** | Proof it ran: a real screenshot, a real dashboard, the real thing. Show it working, not a diagram of it |
   | 9–10 | **Call to action** | Watch the long-form / subscribe / a link the profile allows. Never a comment-to-DM mechanic |

   Fewer than 10 is fine: collapse 3 to 7, never drop 1, 8 or the call to action.

2. **Size: 1080x1080, 1:1. Non-negotiable.** YouTube center-crops community images to square in the composer and feed; a 16:9 image loses its edges (a thumbnail's headline and character, a wide diagram's legibility). Every file must ffprobe as `1080,1080`.

   **Remake to fit, never crop (same rule as Shorts):**
   - **Composed graphics** (thumbnails, diagrams, title cards) → re-author natively square: `python3 tools/thumbnail.py <card>.html --out <x>.png --width 1080 --height 1080`. A wide diagram can't survive 1:1; re-author it as a square summary (grouped chips or a list).
   - **Real photos and B-roll frames** → reframing to 1:1 is legitimate. **Check the crop for sliced on-screen text:** a center crop bisects lower-thirds and chips, leaving fragments. Walk the x-offset until overlay text is fully in or fully out, never half.
   - Cheapest usable source first: existing square art → a re-authored square card → newly generated art only if nothing else works.

3. **Write the caption, and verify the write in the same shell call that writes it.** A heredoc whose body expands to nothing leaves `caption.txt` at 1 byte (a bare newline), silently; `ls` shows a file that looks staged.
   ```bash
   CAP="<parent folder>/community/carousel-01/caption.txt"
   cat > "$CAP" <<'EOF'
   <caption text>
   EOF
   [ -s "$CAP" ] && [ "$(wc -c < "$CAP")" -ge 20 ] || { echo "FAIL: caption truncated"; exit 1; }
   ```
   A `cat` in a later call is not the gate: if the turn is interrupted, the check never runs and the empty file ships. Note the optional soundtrack separately; it's picked in the composer, not uploaded.

4. Show the ordered list + caption; `approve` / `revise: …` before delivery.

**Staged bundle:** `01.png` … `NN.png` + `caption.txt`, directly in `carousel-XX/` (a `_src/` subfolder for sources may sit alongside and is never uploaded).

## Step 2: Deliver (manual by default)

Posting is **manual** unless the user asks for automation in this session. Present the approved post and the staged folder, and tell the owner to post it in Studio (**Create → Post**, or the channel's Posts tab), adding the images in numeric order, the poll options or soundtrack as staged. Print the approved text and options exactly so they can be pasted. Don't drive the browser and don't pitch the auto-post path unprompted.

## Step 2b: Auto-post a staged carousel (opt-in only)

Run only when the user explicitly asked for automation this session, the Step 1 draft is approved, and the carousel folder is staged. Work by outcome, not by replaying clicks, in the user's own signed-in browser (for example Claude in Chrome; work in a new tab).

1. **Channel gate.** Use the `channel_id` from `channels.json` for every URL. Confirm the page shows that channel before doing anything; never trust the avatar.
2. **Pre-flight the files.** Every `NN.png` is `1080,1080`, the count matches the approved list, `caption.txt` is at least 20 bytes. Read the caption verbatim; don't rewrite it. Any failure → stop and report.
3. **The tied video must be Public**, so the post's link doesn't point at a private video. If it isn't, say so; flipping it is the owner's call, done only on their word.
4. **Open the composer directly:** `https://www.youtube.com/channel/<channel_id>/posts?show_create_dialog=1`. Check it shows the channel's name and Visibility: Public; pick the Image post type if there's a selector.
5. **Caption:** paste the exact `caption.txt`; screenshot-check the whole text landed, including any link line.
6. **Images:** attach `01.png` … `NN.png` in order through the composer's file input. Only the numbered PNGs, never `caption.txt` or `_src/`.
7. **Verify, then Post.** The strip shows NN images, slide 01 first, caption intact. Post is irreversible and public: the approved draft plus the user's automation request is the go-ahead; any mismatch → stop and ask.
8. **Confirm:** the Posts tab shows the new post on top with the slide counter `1 / NN`. Slow to appear → reload and wait; **never re-post** (that makes duplicates).

## Step 3: Report

```
Community post <staged | LIVE> (<channel name>):
  Type: carousel · Tied to: <long-form title>
  <first line of the post>
  Files: <staged folder>   Post URL: <if live and captured>
```

## Rules

- **No Data API endpoint.** Don't hunt for a community-post insert call; it doesn't exist.
- **Advanced features must be on.** If the composer is missing, check that before anything else.
- **Propagation delay:** a fresh post can take minutes to show in Studio. Reload and wait; never re-post.
- **Composer image limits:** up to 10 images, aspect between 2:5 and 5:2; 1080x1080 is always in range.
- **Step 2b is opt-in.** A staged carousel with no automation request stays manual.
