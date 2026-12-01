---
name: youtube-studio-end-screen
description: "Sets the end screen on one of your long-form YouTube videos in YouTube Studio through your signed-in browser: Subscribe, one specific video, and one playlist, then reopens the editor to prove the save stuck. /youtube-publish runs it on every long-form publish; it also runs on its own."
when_to_use: '"set the end screen", "add an end screen to <video>", "fix the end screen on <video>".'
---

**Solves:** a three-element end screen (Subscribe + one named video + one playlist) on one long-form, saved and proven by reopening the editor. The Data API has no end-screen endpoint. **Does NOT cover:** Shorts (YouTube does not support end screens on them), choosing which video and playlist to feature (the caller supplies both), cards, or the pinned comment (`/pin-youtube-comment`). **Failure mode if misapplied:** trusting a Save with no error when the editor silently did nothing, or featuring "Best for viewer" / "Most recent upload" instead of the specific video.

# Set a YouTube end screen

## Inputs: all required, ask for any that are missing

| Input | Rule |
|---|---|
| **Channel** | A slug from `channels.json`. Its `channel_id` is the gate. |
| **Target video** | The video ID; the edit page is `https://studio.youtube.com/video/<VIDEO_ID>/edit`. Must be a long-form. |
| **Playlist** to feature | Exact playlist name. Default: the channel's `default_playlist_name` from `channels.json`, if set. |
| **Video** to feature | A specific video's title or ID. |

## Tools

A browser tool that drives your real, signed-in browser (for example Claude in Chrome). If more than one browser is connected and it is not clear which is signed in, ask.

## Steps

1. **Long-form only.** A Short → stop; there is nothing to set. Private, unlisted and scheduled videos all take an end screen.
2. **Channel gate: the channel ID, never the avatar.** Open `https://studio.youtube.com` and evaluate `ytcfg.get('CHANNEL_ID') === '<channel_id>'` in the page; it must return `true`. Wrong channel: avatar menu → **Switch account** → pick the right one → re-run the check. Never sign in or type a password. **Opening `/channel/<ID>` directly is not a switch:** a `/video/<id>/...` URL afterwards loads Studio's default channel again. Re-run the check on the page you are about to write on.
3. **Open the editor.** Read the video's privacy and schedule through the API first (`python3 tools/youtube-publish-verify.py --channel <slug> <id>`). Go to `/video/<VIDEO_ID>/edit`, scroll the right-hand column to the **End screen** row, and click its pencil **by element** (`#endscreen-editor-link`, or a `find` ref), never by screenshot coordinates: the column shifts after load, and a coordinate click can land on the **Visibility** panel above it. If Visibility opens, press Escape, confirm the page's Save is still disabled, and press **Undo changes** if it is not.
   - Alternate entry: `/video/<VIDEO_ID>/editor` → **Get started** → **End screen** tab.
   - **Never the direct `/video/<VIDEO_ID>/endscreen` URL**: it errors even on a valid video.
   - Editor unavailable → the video is too short (under about 25 seconds) or still processing. Report it.
4. **Layout.** YouTube refuses Subscribe alone ("At least one element must be a video or playlist"). Pick the **"1 playlist, 1 subscribe"** template as the starting layout; the Video element is added in step 7, so the saved result has three elements. Keep the default timing (the last 20 seconds) unless asked. If the video has text on screen in its last 20 seconds, check the frames first: the tiles cover it, so move them or shorten their timing.
5. **Subscribe element** should read "Subscribe: <channel name>". Nothing to set.
6. **Playlist element.** Select it in the timeline → pencil next to the playlist name → choose the playlist → the picker's Save. **Then check the element's label reads `Playlist: <name>`.** The picker checkbox can fail to register a scripted click. Still unset after one retry → hand that one click to the user and carry on.
7. **Video element.** **+ Element** → **Video** → the specific-video option (never "Most recent upload" or "Best for viewer") → pencil → pick the video from the grid. The search box may not take typed text; find the tile by its title, scroll it into view and click it. Confirm it reads "Video: <title>".
8. **Check the timeline:** three rows, Subscribe, Video, Playlist. *"You can't have two elements promoting the same playlist"* means that playlist is already there: **Discard changes**; it is set, not an error.
9. **Save** (top right of the End Screens dialog) and wait for the spinner. If the details page's own **Save** is enabled afterwards, click that too.
10. **Prove it stuck: a Save with no error is not proof.** REOPEN the end-screen editor and confirm all three elements are there. Missing → redo once; still missing → hand it to the user. Then re-read privacy and schedule through the API and confirm they did not change.
11. **Report.** Target video, the playlist and video featured, and whether the reopen confirmed them. Never report a handed-over end screen as done.
