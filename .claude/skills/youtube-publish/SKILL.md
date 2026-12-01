---
name: youtube-publish
description: >-
  Uploads and fully publishes a finished video to one of your YouTube channels: title, description, tags,
  thumbnail, captions, chapters and playlist through the Data API, then the pinned comment and end screen in
  Studio through the pin-youtube-comment and youtube-studio-end-screen skills, then a read-back of the real
  state. Every step is gated on the channel ID in channels.json. The flip to Public stays a human decision.
when_to_use: '"upload this to YouTube", "publish my video", "schedule this video", or after a finished render.'
---

**Solves:** the full publish of one finished video on the right channel: a channel-gated upload (metadata, captions, thumbnail, playlist, chapters), the Studio-only pin and end screen through their own skills, and a read-back of the live state before anything is called done. **Does NOT cover:** making the video, writing the title or description from nothing without the owner's sign-off, going Public on its own initiative, or editing videos already published (`tools/youtube-updater.py` does that, with the read-modify-write rules below). **Failure mode if misapplied:** stopping after the upload without trying the pin and end screen; or the opposite, reporting a Studio step as automated when the user did it by hand; or stating privacy or schedule from a mutate call's return value instead of `tools/youtube-publish-verify.py`.

# YouTube Publish

Default privacy is **unlisted** (or scheduled-private). Going Public is the owner's deliberate call.

## Step 0: Resolve the channel. Ask if it is not stated.

The channel is a slug from `channels.json`. If the request or the folder does not make it unambiguous, ASK; never assume. Every command below takes `--channel <slug>` before its subcommand, and every Studio step gates on that slug's `channel_id`.

First time on a channel:
```bash
ls ~/.config/<slug>-youtube/token.json 2>/dev/null || python3 tools/youtube-uploader.py --setup --channel <slug>
```
Setup needs `~/.config/<slug>-youtube/client_secrets.json` (a Google Cloud "Desktop app" OAuth client with YouTube Data API v3 enabled; the setup command prints the steps). Pick the right channel in Google's chooser: the setup refuses and deletes a token whose channel ID differs from `channels.json`. One token per channel; never copy one channel's token to another.

## Step 1: Collect the video and metadata

1. **The video file.** Exactly one final `.mp4`. More than one candidate → ask which is final. Check it plays and has the expected size (needs ffmpeg installed: `ffprobe -v error -show_entries stream=width,height,duration -of csv=p=0 <file>`; 1080x1920 for a Short).
2. **Look at it before it ships.** Pull a few frames (`ffmpeg -ss <t> -i <file> -frames:v 1 frame.png`) from the start, middle and end, and read them. A file whose picture was never seen is how a wrong cut goes public; a clean `ffprobe` passes no matter what is on screen.
3. **Captions.** An `.srt` of the final cut, if there is one. Chapters come from the FINAL cut's timing, never from a script or voice-only file: timing moves once the edit adds an intro, holds or cards.
4. **Title, description, tags, thumbnail.** Use what the user supplied. Anything missing: draft it from the video and confirm before upload.
   - **Chapters:** `0:00 Title` lines in the description, the first one at `0:00`, at least three, each at least 10 seconds long. YouTube builds chapters from them.
   - **Subscribe line** (optional, recommended): `Subscribe: https://www.youtube.com/channel/<channel_id>`. Use the channel ID, not the `@handle`; handles can be renamed.
   - **Tags:** a few specific multi-word phrases first, broad ones last. Not generic single words.
   - **Shorts cut from a long-form:** put `Full video: <long-form title or URL>` in the Short's description. `/youtube-studio-related-video` reads that line to find the parent.
5. **Altered content.** YouTube asks whether the video contains realistic altered or synthetic media. Pass `--altered-content` when it contains photorealistic generated people, voices, places or objects; `--no-altered-content` otherwise. Omitting both leaves the field unset, which is not a disclosure. The Data API never returns this field, so only Studio's Details page proves it.
6. **Confirm before upload:**
   ```
   Ready to upload (<channel name>):
     Video: <file>
     Title: "..."
     Description: <first 2 lines>
     Tags: N · Thumbnail: <path>
     Playlist: <name or none>
   Upload as unlisted? (yes / edit / cancel)
   ```

## Step 2: Upload

### 2a: Channel preflight
```bash
python3 tools/youtube-uploader.py --channel <slug> --channel-check
```
Expected: `✓ Channel verified: <name> (<handle>) [<channel_id from channels.json>]`. Anything else → HALT. The uploader also checks before it uploads and again after, that the video landed on the right channel.

**Duplicate guard.** Before uploading, check the channel does not already have this video: `python3 tools/youtube-catalog.py --status --channel <slug> --json`, then look for the title. **Check the exit code first:** a failed pull prints `{"error": ...}` and exits 1, and an error is not "no duplicate". Stop and fix it (often an exhausted quota) before uploading. A second session or a retry can upload the same file twice.

### 2b: Upload (unlisted)
```bash
python3 tools/youtube-uploader.py --channel <slug> upload "<final.mp4>" \
  --title "<title>" --description "$(cat description.md)" --tags "<comma,separated>" \
  --thumbnail "<thumb.png>" --srt "<final.srt>" \
  --no-altered-content --privacy unlisted --playlist "<playlist name>" --bare-ok \
  --output upload-result.json
```
- `--playlist` must name an existing playlist exactly (`python3 tools/youtube-uploader.py --channel <slug> --playlists` lists them); a name that matches nothing is refused before the upload. `--create-playlist` makes a new public one, only on the user's word.
- `--bare-ok` is required and is this skill's job to pass: without it the uploader refuses, so a direct call cannot skip the steps below by accident.
- `--category` defaults to 28 (Science & Technology). Pass another ID if the channel needs one (for example 23 Comedy, 26 Howto & Style, 27 Education).
- **Prove the playlist landed. The uploader's "Added to playlist" line has been wrong.**
  ```bash
  python3 tools/youtube-playlist-verify-fix.py --channel <slug> <video_id> [<playlist_id>] --name "<name>"
  ```
  Exit 0 = confirmed. Exit 1 = not confirmed after a retry; report it as not landed. With no playlist ID it uses the channel's `default_playlist_id`. A second playlist (a topic list, a Shorts list) is the same command with that playlist's ID.
- **Shorts get a thumbnail too** (1080x1920). On Shorts the first set has been seen to report success while Studio kept an auto frame. Re-send it once processing finishes: `python3 tools/youtube-uploader.py --channel <slug> update <id> --thumbnail <png> --no-ab-test`, then check Studio's Thumbnail panel on a fresh load.

### Scheduling
- **Upload scheduled:** `--privacy private --schedule "<ISO 8601 UTC>"`. Already uploaded unlisted: `update <video_id> --schedule "<ISO 8601 UTC>"`. YouTube does the go-live; build no task to flip it.
- **A schedule time in the past publishes immediately, with no error.** Run `date` first, convert the local time to UTC yourself, and confirm it is in the future.
- **Several videos over several days** ("today and tomorrow", "stagger these"): restate the exact mapping before uploading (*"Video A → Tue 9:00, Video B → Wed 9:00, right?"*) and wait for a yes.
- **Live now:** only when the user says so in this conversation. The uploader refuses `--privacy public` without `--confirm-live`; never add it on your own.

## Step 3: Studio-only elements (two skills; hand over what does not land)

The Data API has no endpoint for a pin or an end screen. Each has its own skill, with its own channel-ID gate and its own proof. Pass every input explicitly. Record each one as automated or handed over, and **never report a step as automated when the user did it by hand.**

### 3a: Pinned comment (every video)
- **Private and scheduled videos reject comments.** On a scheduled upload, do this after go-live (log it as the remaining step), and post it after go-live rather than before: an early comment launches with a stale "posted N hours ago".
- Write a one-line comment from the video's own hook; confirm the channel, video and exact text with the user in one line.
- Run `/pin-youtube-comment` with the channel, video ID and text.

### 3b: End screen (long-form only; Shorts do not support one)
- Three elements: **Subscribe + one specific next video + one playlist.** A viewer who finished is the most interested viewer there is; a named video gives them one decision instead of a menu.
- Run `/youtube-studio-end-screen` with the target video, the playlist (default: the channel's `default_playlist_name`), and the video to feature. Ask which video if none is named.

### 3c: Related video (Shorts only)
- No API field. Run `/youtube-studio-related-video` to point each Short at its parent long-form. It does not need the Short to be public. A private parent may be missing from the picker; then it waits until the parent is public.

## Step 4: Verify. Run the script; never assert.

A mutate call's return value is not proof: a schedule call returning "Updated privacy: private" has coexisted with a public video. Memory is not proof. Run:
```bash
python3 tools/youtube-publish-verify.py --channel <slug> <video_id> [<video_id> ...]
```
Quote its output. It shows: the owning channel · privacy and publishAt · caption tracks (flags a nameless duplicate) · default-playlist membership · whether a channel-owner comment exists.

- A Short will print `✗ NOT in '<default playlist>'` when the default is a long-form list. That is expected; the playlist script's exit code in Step 2 is the proof for any other playlist.
- The pin, end screen and Related video are not in the API. Their proof is the skills' own checks: the pin on the public watch page, the end screen by reopening the editor, the Related video by the saved card.
- **Never write a privacy or schedule claim that did not come from this script's current output.**

## Editing a video after it is published

Use `tools/youtube-updater.py --channel <slug> update-video <id> ...` (`--channel` goes before the subcommand).
- **`part="snippet"` replaces the WHOLE snippet.** The updater reads the current title, category, tags and language fields and writes them back, changing only what you passed. A hand-written partial update silently wipes tags and the category.
- **The first read after an update can be stale.** An update can return 200 while an immediate read still shows the old text. Wait about 10 seconds before the proving read, and guard any append with an "already present" check so a retry does not double-write.
- **A title change is refused while a Studio Test & Compare exists on the video, running or completed** (HTTP 400 `UPDATE_TITLE_NOT_ALLOWED_DURING_TEST_AND_COMPARE`). The API cannot see or stop the test; the owner cancels it in Studio first. A description-only write still goes through.
- **Never push a thumbnail through the API while a Test & Compare runs:** the write cancels the test. `update --thumbnail` refuses without `--no-ab-test` for that reason.

## Errors

| Error | Action |
|---|---|
| No channel config / bad channel ID | Fill in `channels.json` (copy `channels.example.json`) |
| Not authenticated | `python3 tools/youtube-uploader.py --setup --channel <slug>` |
| CHANNEL GATE refused | The token belongs to another channel: re-run setup and pick the right channel in Google's chooser |
| Missing packages | `pip3 install -r requirements.txt` |
| Quota exceeded (`✗ YouTube API error 403 quotaExceeded`) | The default daily quota is 10,000 units per Google Cloud project, shared by every script and channel on it; an upload or a search costs far more than a read. Wait for the reset at midnight Pacific. Don't retry in a loop: failed calls can still count |
| Comment rejected | The video is private or scheduled: post after go-live |
