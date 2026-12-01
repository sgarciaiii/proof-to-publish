#!/usr/bin/env python3
"""
swipe-pull: download every thumbnail saved to a private YouTube playlist titled "Swipe" on your
channel(s), into a folder with an index.

Needs: the Google API Python packages in requirements.txt and an OAuth token per channel (required;
`python3 tools/youtube-uploader.py --setup --channel <slug>`). Internet access to i.ytimg.com.
Read-only on YouTube.

WHY
The cross-niche borrowing habit: save every thumbnail that stops you while scrolling (most from
OUTSIDE your niche), then find the wrapper that fits when you publish. A screenshot folder is a
filing chore; a playlist save is one tap on the phone. This turns the playlist into the folder.

    python3 tools/swipe-pull.py --out ~/Pictures/swipe          # every channel in channels.json
    python3 tools/swipe-pull.py --channel cooking --out swipe/    # one channel
    python3 tools/swipe-pull.py --title "Thumbs I like"           # another playlist title

Default output: out/swipe/ in this repo (gitignored). Writes <videoId>.jpg per tile plus index.md.
Already-downloaded tiles are kept, so a re-run only fetches new saves.

Rules:
  - The playlist is found by TITLE (case-insensitive), not a fixed ID, so a "Swipe" playlist on any
    of your channels is picked up, whichever channel you happened to be browsing as when you saved.
  - Every token passes the channel-ID gate in ytchannels.py before it is used. A channel with no
    token yet is skipped with a message, not an error.
  - YouTube serves a ~1 KB grey placeholder for a thumbnail size that does not exist; anything under
    2 KB is treated as missing and the next size down is tried (maxres -> sd -> hq).
"""
import argparse
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ytchannels  # noqa: E402

DEFAULT_TITLE = "Swipe"
DEFAULT_OUT = ytchannels.SUITE_ROOT / "out" / "swipe"


def find_playlists(yt, title: str):
    want = title.strip().lower()
    ids, page = [], None
    while True:
        r = yt.playlists().list(part="snippet", mine=True, maxResults=50, pageToken=page).execute()
        for p in r.get("items", []):
            if p["snippet"]["title"].strip().lower() == want:
                ids.append(p["id"])
        page = r.get("nextPageToken")
        if not page:
            return ids


def playlist_items(yt, pid):
    page = None
    while True:
        r = yt.playlistItems().list(part="snippet,contentDetails", playlistId=pid,
                                    maxResults=50, pageToken=page).execute()
        for it in r.get("items", []):
            sn = it["snippet"]
            vid = sn.get("resourceId", {}).get("videoId")
            if not vid:
                continue
            yield {
                "videoId": vid,
                "title": sn.get("title", ""),
                "channel": sn.get("videoOwnerChannelTitle", ""),
                "added": sn.get("publishedAt", ""),
            }
        page = r.get("nextPageToken")
        if not page:
            return


def download_thumb(vid: str, dest: Path) -> str:
    for name in ("maxresdefault", "sddefault", "hqdefault"):
        url = f"https://i.ytimg.com/vi/{vid}/{name}.jpg"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "swipe-pull/1.0"})
            with urllib.request.urlopen(req, timeout=20) as r:
                data = r.read()
            if len(data) > 2000:  # a ~1KB grey placeholder means this size doesn't exist
                dest.write_bytes(data)
                return name
        except Exception:  # noqa: BLE001  try the next size
            continue
    return ""


def main() -> int:
    ap = argparse.ArgumentParser(description="Needs: the Google API Python packages in requirements.txt, channels.json with this channel's ID,\nand the channel's OAuth token (python3 tools/youtube-uploader.py --setup --channel <slug>); all required.\nInternet access to i.ytimg.com. Read-only on YouTube.\n\nPull the thumbnails saved to your private 'Swipe' playlist into a folder.", formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help=f"output folder (default: {DEFAULT_OUT.relative_to(ytchannels.SUITE_ROOT)})")
    ap.add_argument("--channel", help="one channel slug from channels.json (default: every channel)")
    ap.add_argument("--title", default=DEFAULT_TITLE, help=f"playlist title to read (default: {DEFAULT_TITLE!r})")
    args = ap.parse_args()

    from googleapiclient.discovery import build

    chans = [ytchannels.resolve(args.channel)] if args.channel else list(ytchannels.channels().values())
    out: Path = args.out.expanduser()
    out.mkdir(parents=True, exist_ok=True)

    rows, new, found_any = [], 0, False
    for cfg in chans:
        slug = cfg["slug"]
        if not cfg["token"].exists():
            print(f"  [{slug}] no token at {cfg['token']}: skipped "
                  f"(python3 tools/youtube-uploader.py --setup --channel {slug})")
            continue
        yt = build("youtube", "v3", credentials=ytchannels.creds_from(cfg["token"]))
        ytchannels.assert_token_channel(yt, cfg)
        pids = find_playlists(yt, args.title)
        if not pids:
            print(f"  [{slug}] no playlist titled '{args.title}' on this channel")
            continue
        found_any = True
        for pid in pids:
            for it in playlist_items(yt, pid):
                dest = out / f"{it['videoId']}.jpg"
                fresh = not dest.exists()
                size = download_thumb(it["videoId"], dest) if fresh else "cached"
                if fresh and size:
                    new += 1
                rows.append({**it, "account": slug, "file": dest.name, "size": size or "MISSING"})

    if not found_any:
        print(f"  Create a PRIVATE playlist titled '{args.title}' on your channel and save tiles to it "
              f"(Save -> playlist, from any video). Nothing else to do.")
        return 0
    rows.sort(key=lambda r: r["added"], reverse=True)
    lines = [f"# {args.title}: {len(rows)} tiles · pulled {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
             "", f"Saved to the private '{args.title}' playlist; pulled by `tools/swipe-pull.py`.",
             "Mostly OUTSIDE the niche on purpose: match the people, not the topic.", "",
             "| Added | Title | Channel | File | Video |", "|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['added'][:10]} | {r['title'].replace('|', '/')} | {r['channel'].replace('|', '/')} "
                     f"| `{r['file']}` ({r['size']}) | https://youtu.be/{r['videoId']} |")
    (out / "index.md").write_text("\n".join(lines) + "\n")
    missing = sum(1 for r in rows if r["size"] == "MISSING")
    print(f"✓ {len(rows)} tiles in '{args.title}' · {new} new downloaded"
          + (f" · {missing} could not be downloaded" if missing else "") + f" -> {out}")
    return 0


if __name__ == "__main__":
    ytchannels.run(main)
