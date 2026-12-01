---
name: pin-youtube-comment
description: "Posts a channel-owner comment on one of your YouTube videos from YouTube Studio in your signed-in browser and pins it, or pins a comment that is already posted, then proves the pin survived by checking the public watch page. /youtube-publish runs it on every publish; it also runs on its own."
when_to_use: '"pin a comment", "pin the comment on <video>", "post and pin".'
---

**Solves:** getting a channel-owner comment onto a video and pinned, proven on the public watch page. The Data API has no pin endpoint, so this happens in Studio. **Does NOT cover:** writing the comment (the caller supplies the exact text; never invent it), private or scheduled videos (they reject comments until public), end screens (`/youtube-studio-end-screen`), or replying to viewers. **Failure mode if misapplied:** pinning on the wrong channel because the avatar looked right, or reporting "pinned" off the badge that appears on click, which does not prove the pin saved.

# Pin a comment on a YouTube video

## Inputs: ask for any that are missing

| Input | Rule |
|---|---|
| **Channel** | A slug from `channels.json`. Its `channel_id` is the gate. No guessing. |
| **Video** | The 11-character video ID (in the Studio URL), or the title (`python3 tools/youtube-catalog.py "<title>"` resolves it). |
| **Comment text** | Exact wording. Never invent it. |
| **Already posted?** | Yes when an earlier step or attempt posted it: skip Step 5 and pin the existing comment. |

## Tools

A browser tool that drives your real, signed-in browser (for example Claude in Chrome). Not a fresh automation profile: it would not be signed in to Studio. If more than one browser is connected and it is not clear which one is signed in, ask.

## Steps

1. **The video must be public or unlisted.** Private and scheduled videos reject comments. If Studio shows Private or Scheduled, stop and say so; run this after the video goes live.
2. **Channel gate: the channel ID, never the avatar.** Open `https://studio.youtube.com` and evaluate `ytcfg.get('CHANNEL_ID') === '<channel_id>'` in the page; it must return `true`. Compare in the page and return the boolean, because some browser tools mask the raw ID in their output. The avatar menu is NOT this check. Wrong channel: avatar menu → **Switch account** → pick the right channel → re-run the check. Never sign in or type a password; if Studio asks for a login, hand it to the user.
   - **Opening `/channel/<ID>` directly is not a switch.** The check reads true on that page, then a `/video/<id>/...` URL loads Studio's default channel again. Only **Switch account** holds across pages, so re-run the check on the page you are about to write on, and again before every write click (Post, Pin) if the page reloaded.
3. **Open the comments page.** `https://studio.youtube.com/video/<VIDEO_ID>/comments/inbox`. Confirm the title in the left sidebar matches.
4. **Clear the filter.** Studio defaults to a `Response status: Unresponded` chip, and your own comment is not an unresponded viewer comment, so it stays hidden until you remove the chip (its x). Skip this and you will wrongly conclude a post failed. Shortcut: append `?filter=%5B%7B%22isDisabled%22%3Afalse%2C%22isPinned%22%3Atrue%2C%22name%22%3A%22SORT_BY%22%2C%22value%22%3A%22SORT_BY_MOST_RELEVANT%22%7D%5D` to the inbox URL and the chip never appears.
5. **Post** (skip when already posted).
   - **Confirm first: it is public the moment it posts.** State the channel, video title and exact text, and wait for a clear yes unless the request already named all three.
   - Click **Add a comment...**, type the text, click **Comment**, wait for it to appear. A side panel saying "Failed to load the comment" belongs to the reply generator; ignore it.
   - Studio will not post → use the API: `python3 tools/youtube-comment.py --channel <slug> post <video_id> --text "..."`, then continue as already posted.
   - **Posted via the API?** It can take 5 to 30 minutes to show in Studio. Not there after clearing the filter → wait and re-check. **Never re-post**; that makes a duplicate.
6. **Pin.** Hover the comment → **Action menu** (`aria-label="Action menu"`, three dots) → **Pin**. The "Pin this comment?" dialog warns that it replaces any current pin; if one might already be pinned, say so and get a yes. Take a FRESH screenshot before clicking the dialog's **Pin**: coordinates from an earlier capture miss when the page shifts.
7. **Prove it on the public watch page, not in Studio.** "Pinned by @<handle>" appears in Studio the moment you click, and after a reload the Studio inbox has been seen showing the comment unpinned while the public page showed it pinned. The watch page is what viewers see, so it decides.
   - Open `https://www.youtube.com/watch?v=<VIDEO_ID>`, pause the player, scroll to the comments (they lazy-load; a query before scrolling finds nothing), and look for `Pinned by @<handle>` on the first thread.
   - Without a browser: `yt-dlp --skip-download --write-comments --extractor-args "youtube:max_comments=20,all,0,0;comment_sort=top" -o <dir>/<id> <watch-url>`, then read the owner comment's `is_pinned` in `<id>.info.json`.
   - Present → done. Do NOT retry Step 6 because the Studio inbox says `Pin`: a retry can toggle a good pin off. Absent on the watch page → retry Step 6 once, re-check; still absent → leave the comment posted and tell the user to pin it by hand.
8. **Report and clean up.** Channel, video, exact text, and whether the pin was proven on the watch page or handed to the user. Never report a handed-over pin as done. Close any tabs you opened.

## Notes

- Undo: edit, unpin or delete from the same Action menu.
- **Pin opens a phone-verification page instead of the dialog** → the channel is not phone-verified. Leave the comment posted; the owner verifies at `youtube.com/verify`, then pins.
- Blank or half-loaded page after navigation → wait, re-read the page, then click.
- **Unattended runs:** nobody can answer a question, so anything that would need one (an unclear browser, a login, a dialog you cannot clear) is a failure to report, not a prompt. Never report a pin as done unless the watch page proved it.
