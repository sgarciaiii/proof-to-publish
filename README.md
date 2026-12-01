# proof->publish

**YouTube production, publishing and analytics skills for Claude Code.**

https://github.com/user-attachments/assets/29d3f6b0-499b-4206-a876-9cff16c2528d

*The 56-second demo: the four channels these tools came from, a narrated film built and checked by the satire engine, the channel check refusing a wrong account, a publish proven by reading it back, and all 15 skills.*

Scripts, Claude Code skills and three video build engines that make, publish and measure YouTube videos, for one channel or several, with a check before every action that the account it is about to touch is the channel you meant.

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

**Making and editing** (skills in `.claude/skills/`, engines in `engines/`):

| Skill | What it does |
|---|---|
| `/youtube-pipeline` | End to end: topic, research, script (you draft or you talk first), shot list, visuals, assembly in HyperFrames or Remotion, voice, music, thumbnail, hand-off to `/youtube-publish`. Gated states, each with a check before the next |
| `/shorts-cutter` | Turns a long-form into 1080x1920 Shorts: graphics re-rendered vertical (never cropped), talking head letterboxed, word-by-word captions burned on, one thumbnail per Short |
| `/thumbnail-concepts` | Three genuinely different thumbnail concepts, each routed to the cheapest engine that can make it, with measured dimensions |
| `/motion-grammar` | Turns a script beat into specific motion direction (camera move, timing, entrances, focal point) for HyperFrames or Remotion |
| `/whiteboard` | A hand draws an explainer on a whiteboard in time with the voice: a full film, or a silent section laid over a real video |
| `/tool-short` | A 9:16 "one free tool" Short (also renders 16:9 long-forms) on a code-drawn look |
| `/community-posts` | Drafts and stages a Community post (poll, question, carousel) for a video. You post it; there's no API |
| `/youtube-competitor-scan` | What your competitive set shipped, what's carrying each channel, and what's worth copying, through two gates before it changes anything |

| Engine | Makes |
|---|---|
| `engines/satire/` | Narrated, code-drawn films from a `plan.py` shot list and a `scenes.js` canvas file; vertical Shorts from the same drawings. Also supplies the narrator, music, mix and mastering the other two use |
| `engines/tool-shorts/` | The `/tool-short` look, built on the satire engine's sound |
| `engines/whiteboard/` | The `/whiteboard` films and sections |

Each engine has a sample project you can build first (`examples/hello/` in satire and tool-shorts, `tests/fixtures/mini/` in whiteboard). Their outputs are mastered to -14 LUFS.

The production tools in `tools/` (`verify-media.py`, `shorts-cutter.py`, `thumbnail.py`, `flux-image.py`, `frame-content-check.py`, `frozen-footage-check.py`, `motion-density-check.py`, `prebuilt-check.py`, `check-word-timing.py`, `word-align.py`, `title-check.py`, `swipe-pull.py`) are what the skills call to check their own work: a render is not done until a tool has read it back. Each one's `--help` starts with what it needs. `verify-media.py` exits 3 when it checked the picture but couldn't make a transcript: treat that as not passed.

The review and production skills read a short profile of each channel from `profiles/<slug>.md`: who the viewer is, the formats, the allowed calls to action, what must never be said, and the thumbnail signature. Same rubric on every channel; the profile is what changes "right for this channel".

The three Studio skills drive your own signed-in browser (for example with Claude in Chrome), because pins, end screens and a Short's Related video have no API.

## Outside apps

Nothing here bundles these. Each skill, engine and tool opens with its own "Needs" table; this is the union.

| App | Used for | Needed? | Without it |
|---|---|---|---|
| **ffmpeg / ffprobe** | Every cut, mix, check and master | Required for anything that touches media | Those steps exit with a message |
| **[HyperFrames](https://github.com/heygen-com/hyperframes)** (`npx hyperframes`, needs Node) + Chrome/Chromium | Building, checking and rendering the films; thumbnails | Required for the engines and `/youtube-pipeline`'s HTML scenes | No film. Remotion can carry a pipeline video instead |
| **Remotion** | Data-driven, frame-accurate beats in `/youtube-pipeline` and `/shorts-cutter` | Optional | Use HyperFrames |
| **Whisper** (`faster-whisper`, `whisper-cli`, or `hyperframes transcribe`) | Word timings, reading a render back as text | Required for the engines; recommended elsewhere | Transcript checks report UNVERIFIED, never a pass |
| **VoiceStudio** (formerly OmniVoice-Studio, open source, runs locally on port 3900) | An optional synthetic narrator for the satire, tool-Shorts and whiteboard engines; pickup lines in `/youtube-pipeline` | Optional. Every engine's default is your own recording: one take per line (`build.py <project> takes` lists them) | Record the takes yourself, or on a Mac make them with `say` (each engine README has the one-paste loop). You supply a 3 to 10 second reference read; no voice ships with this repo. See the note below |
| **MusicGen** (`facebook/musicgen-small`, via torch + transformers) | Generated music beds | Optional | No bed, or your own licensed track (`MUSIC = {"file": ...}`). **Its weights are CC-BY-NC 4.0 (non-commercial): using its output on a monetized channel is your licensing call** |
| **Cloudflare Workers AI** (Flux; `CLOUDFLARE_ACCOUNT_ID` + `CLOUDFLARE_WORKERS_AI_TOKEN`) | Generated stills, whiteboard art, thumbnail concepts | Required for whiteboard art, optional elsewhere | Bring your own art or images |
| **Google Flow, Antigravity (`agy`)** | Generated stills and recurring characters | Optional | Real frames or Flux |
| **VidIQ** (MCP, paid) | Outlier search, demand checks, transcripts | Optional | The competitor scan uses yt-dlp instead |
| **ImageMagick 7** | Contact sheets | For review sheets | Skip the sheet |
| **A signed-in browser** (for example Claude in Chrome) | Studio-only steps: pins, end screens, Related video, opt-in Community auto-post | For those steps | Do them by hand in Studio |

**VoiceStudio, read before using (only if you choose it over recording yourself):** it must be running on your machine before a narration step (`VOICESTUDIO_URL` overrides the address). It refuses a reference read over 10 seconds. Its voice sidecar grows in memory with every line, so the engines unload it every 25 lines (`NARRATOR_UNLOAD_EVERY`). A long narration garbles a few lines (a repeated phrase, a dropped word), and because the seed is fixed, re-running reproduces the same garble: give that line a new seed with `SEEDS = {"line text": n}` in `plan.py`. Where to download it and its model license: read [its README](https://github.com/debpalash/VoiceStudio) yourself, this repo hasn't verified the install steps. Never clone a voice that isn't yours without that person's consent.

## Setup

1. **Install:**
   ```bash
   pip3 install -r requirements.txt
   ```
   The publish skill also uses `ffmpeg`/`ffprobe` to look at the video before it uploads (`brew install ffmpeg` on a Mac). Every script's `--help` works before setup.

   For the making side, also:
   ```bash
   pip3 install -r requirements-video.txt
   ```
   plus the outside apps above that your skills need.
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
5. **Describe each channel (for the review and production skills):** copy `profiles/example.md` to `profiles/<slug>.md` and fill it in. Skip it and the review skills ask you instead. Profiles are in `.gitignore` too.
6. **Check it:**
   ```bash
   python3 tools/youtube-uploader.py --channel cooking --channel-check
   python3 tools/youtube-stats.py --channel cooking
   ```

Tokens live in `~/.config/<slug>-youtube/`, one folder per channel, outside the repo.

## API quota

Every call spends your Google Cloud project's daily YouTube Data API quota: 10,000 units by default, shared by every script and every channel on that project, reset at midnight Pacific. Reads cost about 1 unit; a search (the uploader's `list`, the updater's `list-videos`) costs 100 per page; a caption download costs 200 (the retention script does one per video); an upload costs far more. When it runs out, every script prints `✗ YouTube API error 403 quotaExceeded` with the reset time. Wait for the reset; retrying in a loop does not help.

## What it does not do

- Record you. Your camera, mic and screen recorder are yours; `/youtube-pipeline` tells you what to capture and checks what you hand it.
- Go public on its own. Uploads are unlisted or scheduled; going live now needs an explicit flag.
- Read impressions or click-through rate: the API does not offer them. `/youtube-analytics` gives you a prompt to paste into YouTube Studio's assistant for those.
- Change a title while a Studio "Test & Compare" exists on the video. YouTube refuses it; cancel the test in Studio first.

## Tested

Every read path was run against a real channel's live tokens, and the channel check was run with a deliberately mislabelled `channels.json` and refused. The write paths (upload, update, comment post, playlist create) were refactored onto the same check but not re-run for this release.

The making side: all three engine samples were built end to end (picture, mix, master at -14.0 LUFS) with no VoiceStudio, from narration takes made with macOS `say`, and a fresh-clone stranger test of the skills, tools and engines was run and its findings fixed. The production tools were run on generated samples. VoiceStudio narration (with a designed voice) and MusicGen music were then run live on the satire and tool-Shorts samples and the whiteboard VoiceStudio tests, and swipe-pull was run read-only against a real channel. Not run live: Flux image generation, takes recorded on a real microphone, and `/youtube-pipeline` start to finish.

## License

MIT. See `LICENSE`.
