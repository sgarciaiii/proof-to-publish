# proof->publish

**YouTube publishing and analytics skills for Claude Code.**

https://github.com/user-attachments/assets/97b712fd-5c83-4fb5-b52f-7344121c1d46

*The 45-second demo: the four channels these tools came from, the channel check refusing a wrong account, and a publish proven by reading it back.*

Scripts and Claude Code skills that publish and measure YouTube videos through the official APIs, for one channel or several, with a check before every action that the account it is about to touch is the channel you meant.

Built by Jimmy Garcia III. MIT licensed. Not affiliated with or endorsed by YouTube or Google.

## Why the channel check

One Google account can manage several YouTube channels, and an OAuth token belongs to whichever channel was picked in Google's chooser. A token saved under the wrong name uploads, retitles or comments on the wrong channel, and nothing in the API warns you.

So every script here reads your channels from one file, `channels.json`, where each one carries its real channel ID. Before any script uses your login to read or write anything, it asks YouTube which channel the token belongs to and refuses if it is not that ID. Scripts that write to a video also check that the video is on that channel. The check cannot be turned off: a channel without a valid ID in `channels.json` will not run at all.

## What's in it

**Scripts** (`tools/`, Python 3.9+):

| Script | What it does |
|---|---|
| `youtube-uploader.py` | OAuth setup per channel; upload (unlisted by default, refuses "public now" without `--confirm-live`), update, schedule, list, captions, altered-content flag |
| `youtube-publish-verify.py` | Reads the live state back: owning channel, privacy, schedule, captions, playlist, owner comment. The proof step after any change |
| `youtube-updater.py` | Edit title, description, tags or the channel About text without wiping the fields you did not touch |
| `youtube-playlist-verify-fix.py` | Checks a video is really in a playlist, adds it if not, confirms |
| `youtube-playlist-create.py` | Creates a playlist; never duplicates one with the same title |
| `youtube-comment.py` | Post, list and delete top-level comments |
| `youtube-catalog.py` | Title ↔ video ID lookup (no login needed), and every upload's privacy and schedule (with login) |
| `youtube-stats.py` | Subscribers, views, watch hours over the Partner Program's 365-day window (long-form only and whole channel), viewer age and gender |
| `youtube-traffic-sources.py` | Where views came from, lifetime and trailing 28 days |
| `youtube-retention.py` | The retention curve's steepest drops, each with the caption line spoken when viewers left |
| `thumbnail-tv-crop.py` | Shows what a thumbnail looks like when YouTube's TV app cuts it to the top half |
| `ytchannels.py` | The shared config loader and the channel check every script uses |

**Skills** (`.claude/skills/`, for Claude Code):

| Skill | What it does |
|---|---|
| `/youtube-publish` | The full publish: channel check, upload, playlist proof, then the Studio steps, then a read-back of the real state |
| `/youtube-analytics` | Stats, traffic mix and retention for every channel, plus a fixed-order diagnostic for a video that underperformed |
| `/pin-youtube-comment` | Posts and pins a comment in Studio, then proves the pin on the public watch page |
| `/youtube-studio-end-screen` | Subscribe + one video + one playlist, proven by reopening the editor |
| `/youtube-studio-related-video` | Links each Short to its parent long-form |
| `/youtube-script-review` | One-pass review of a recorded take or script: 13 scored dimensions anchored to quoted lines, a never-say scrub, max 5 fixes, one verdict |
| `/youtube-thumbnail-review` | One-pass thumbnail review, 16:9 or Shorts: small-tile test, TV crop, self-answer check, and camouflage checked against the real competing feed |

The two review skills read a short profile of each channel from `profiles/<slug>.md`: who the viewer is, the formats, the allowed calls to action, what must never be said, and the thumbnail signature. Same rubric on every channel; the profile is what changes "right for this channel".

The three Studio skills drive your own signed-in browser (for example with Claude in Chrome), because pins, end screens and a Short's Related video have no API.

## Setup

1. **Install:**
   ```bash
   pip3 install -r requirements.txt
   ```
   The publish skill also uses `ffmpeg`/`ffprobe` to look at the video before it uploads (`brew install ffmpeg` on a Mac). Every script's `--help` works before setup.
2. **Name your channels.** Copy `channels.example.json` to `channels.json` and fill in one entry per channel. The slug (the key) is the name you pass as `--channel`. Find the channel ID in YouTube Studio → Settings → Channel → Advanced settings; it starts with `UC` and is 24 characters. `channels.json` is in `.gitignore`.
   ```json
   {
     "default": "cooking",
     "channels": {
       "cooking": {
         "name": "My Cooking Channel",
         "handle": "@mycooking",
         "channel_id": "UC...",
         "default_playlist_id": "PL...",
         "default_playlist_name": "All Recipes"
       }
     }
   }
   ```
   `default` is the channel used when you leave out `--channel`. With one channel you can leave it out. The playlist fields are optional; once step 4 is done, `python3 tools/youtube-uploader.py --channel <slug> --playlists` lists your playlists with their IDs.
3. **Make a Google Cloud OAuth client.** In the Google Cloud console: create a project, enable **YouTube Data API v3** and **YouTube Analytics API**, then Credentials → Create credentials → OAuth client ID → **Desktop app**. Download the JSON and save it as `~/.config/<slug>-youtube/client_secrets.json`. While the app is in "Testing", add yourself as a test user; tokens from a Testing app expire after 7 days, so publish the app (it stays unverified, which is fine for your own use) for tokens that last.
4. **Authorize each channel:**
   ```bash
   python3 tools/youtube-uploader.py --setup --channel cooking
   ```
   Pick the right channel in Google's chooser. If you pick another one, setup refuses and deletes the token.
5. **Describe each channel (for the review skills):** copy `profiles/example.md` to `profiles/<slug>.md` and fill it in. Skip it and the review skills ask you instead. Profiles are in `.gitignore` too.
6. **Check it:**
   ```bash
   python3 tools/youtube-uploader.py --channel cooking --channel-check
   python3 tools/youtube-stats.py --channel cooking
   ```

Tokens live in `~/.config/<slug>-youtube/`, one folder per channel, outside the repo.

## API quota

Every call spends your Google Cloud project's daily YouTube Data API quota: 10,000 units by default, shared by every script and every channel on that project, reset at midnight Pacific. Reads cost about 1 unit; a search (the uploader's `list`, the updater's `list-videos`) costs 100 per page; a caption download costs 200 (the retention script does one per video); an upload costs far more. When it runs out, every script prints `✗ YouTube API error 403 quotaExceeded` with the reset time. Wait for the reset; retrying in a loop does not help.

## What it does not do

- Make or edit the video itself.
- Go public on its own. Uploads are unlisted or scheduled; going live now needs an explicit flag.
- Read impressions or click-through rate: the API does not offer them. `/youtube-analytics` gives you a prompt to paste into YouTube Studio's assistant for those.
- Change a title while a Studio "Test & Compare" exists on the video. YouTube refuses it; cancel the test in Studio first.

## Tested

Every read path was run against a real channel's live tokens, and the channel check was run with a deliberately mislabelled `channels.json` and refused. The write paths (upload, update, comment post, playlist create) were refactored onto the same check but not re-run for this release.

## License

MIT. See `LICENSE`.
