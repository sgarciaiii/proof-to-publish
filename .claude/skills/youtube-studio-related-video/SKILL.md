---
name: youtube-studio-related-video
description: "Sets the 'Related video' field on YouTube Shorts in YouTube Studio so each Short links to its parent long-form video, through your signed-in browser. Use when asked to set, add, or fix related videos on Shorts."
when_to_use: '"set the related video", "link the Shorts to the long-form", "fix the related video on <Short>".'
---

**Solves:** setting the "Related video" field on Shorts so each one points to its parent long-form. There is no Data API field for it, so it is done in Studio, one Short at a time. **Does NOT cover:** uploading or scheduling Shorts (`/youtube-publish`), the pinned comment (`/pin-youtube-comment`), end screens (`/youtube-studio-end-screen`), or signing in (it never types a password). **Failure mode if misapplied:** editing a Short on the wrong channel because the browser's active channel was not the expected one, or picking a near-match long-form instead of the real parent.

# Set Related Video on Shorts

**Outcome:** every targeted Short has its Related video set to the correct long-form, and the change is saved.

## Setup

1. Use a browser tool that drives your real, signed-in browser (for example Claude in Chrome).
2. **Select the right channel before touching anything.** The browser has one active channel at a time, and it is often not the Shorts' channel.
   - Open `https://studio.youtube.com` and evaluate `ytcfg.get('CHANNEL_ID') === '<channel_id from channels.json>'`; it must return `true`. Compare in the page and return the boolean; some tools mask the raw ID.
   - Switch INSIDE Studio: avatar menu (top right) → **Switch account** → the target channel's card (match name and handle). Write down which channel was active before you switched.
   - A page saying "you don't have permission to view this page" or "something went wrong" means the active channel was wrong. Switch, then re-open `https://studio.youtube.com` fresh; error pages stay stale after a switch.
   - Still wrong after one switch on a fresh Studio page, a sign-in page appears, or the channel has no card: stop and ask. Never type a password.
   - When finished, switch back to the channel that was active when you started, and say so in the report.

## Find the Shorts and their parent

1. Open Content → Shorts tab (`studio.youtube.com/channel/<channel_id>/videos/short`) and read the list as page text.
2. Find each Short's parent long-form. The best source is a line in the Short's description such as `Full video: <title or URL>`. No clear parent, or more than one candidate → ask before changing it.
3. Skip Shorts whose Related video is already correct (the edit page shows the linked title).

## For each Short

1. Open its edit page: `studio.youtube.com/video/<id>/edit`. Works for scheduled and public Shorts.
2. Scroll the right-hand column to the **Related video** card (below Visibility; shows "None" when unset) and click its pencil. Target it by its visible label after the page settles, or by a `find` ref that names the Related video card. The **Subtitles** card sits directly below with its own pencil, and the **Visibility** panel above it can catch a click aimed while the column is still moving. Subtitles editor opened → close it and choose "Discard changes". Visibility opened → press Escape and confirm the page's Save is still disabled.
3. In the "Choose specific video" dialog, find the parent by title (thumbnails with cut-off titles; zoom to read them). The channel's newest upload is the first tile. The search box may not take typed text, so scan rather than rely on it. Click the matching video.
4. Check the Related video card now shows the chosen title, click **Save** (top right), and wait for "Changes saved".
5. Back to the Shorts list; next Short.

## Notes

- Re-check the channel ID before each Save if the page reloaded.
- Change only the Related video field. Saving it does not reschedule a scheduled Short; if Visibility changes after Save, stop and report.
- **A private parent may be missing from the picker** (seen more than once, including a private long-form scheduled for the next morning). Unlisted parents have appeared. Which visibility or age rule decides it is not known. A missing parent: skip the Short, report it, and set the field once the parent is public; the Short needs it before its own go-live.
- Never pick a near match.
- Report a short list: Short title → related video set, and any skipped with the reason.
