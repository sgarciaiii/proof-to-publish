#!/usr/bin/env python3
"""
youtube-playlist-verify-fix.py: check a video really landed in a playlist; add it if not.

Why: an upload call can report "Added to playlist" while the playlist is in fact
missing the video. Run this right after every upload that used --playlist; the
uploader's own claim is not proof either way.

Usage:
  python3 tools/youtube-playlist-verify-fix.py [--channel <slug>] <video_id> [<playlist_id>] [--name "My Shorts"]

With no playlist_id it uses the channel's default_playlist_id from channels.json.

Exit codes: 0 = confirmed in the playlist (already there, or added and confirmed)
            1 = added but membership still not confirmed after a wait; do not
                report it as done, look at it in Studio
"""
import argparse
import sys
import time
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parent))
import ytchannels  # noqa: E402


def build(*args, **kwargs):
    """googleapiclient's build(), imported on first use so --help works before setup."""
    from googleapiclient.discovery import build as _build
    return _build(*args, **kwargs)

NEEDS = "Needs: the Google API Python packages in requirements.txt, channels.json with this channel's ID,\nand the channel's OAuth token (python3 tools/youtube-uploader.py --setup --channel <slug>); all required."

CHANNELS = ytchannels.channels()


def playlist_has_video(youtube, playlist_id, video_id):
    req = youtube.playlistItems().list(part="contentDetails", playlistId=playlist_id, maxResults=50)
    while req is not None:
        resp = req.execute()
        if any(it["contentDetails"]["videoId"] == video_id for it in resp.get("items", [])):
            return True
        req = youtube.playlistItems().list_next(req, resp)
    return False


def main():
    ap = argparse.ArgumentParser(description=NEEDS + "\n" + __doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--channel", choices=sorted(CHANNELS) or None, help="channel slug (default: your \"default\")")
    ap.add_argument("video_id")
    ap.add_argument("playlist_id", nargs="?", default=None)
    ap.add_argument("--name", default=None, help="playlist display name, for readable output only")
    args = ytchannels.parse_args_with_id_guard(ap)

    cfg = ytchannels.resolve(args.channel)
    if not args.playlist_id:
        if not cfg["playlist_id"]:
            sys.exit(f"✗ No playlist_id given and '{cfg['slug']}' has no default_playlist_id in channels.json.")
        args.playlist_id = cfg["playlist_id"]
        args.name = args.name or cfg["playlist_name"]
    youtube = build("youtube", "v3", credentials=ytchannels.creds_from(cfg["token"]))
    ytchannels.assert_token_channel(youtube, cfg)
    label = args.name or args.playlist_id

    if playlist_has_video(youtube, args.playlist_id, args.video_id):
        print(f"✓ {args.video_id} already in '{label}'")
        return 0

    print(f"✗ {args.video_id} NOT in '{label}' — the uploader's claim, if any, was wrong. Inserting.")
    youtube.playlistItems().insert(
        part="snippet",
        body={"snippet": {"playlistId": args.playlist_id, "resourceId": {"kind": "youtube#video", "videoId": args.video_id}}},
    ).execute()

    time.sleep(8)  # a read right after the insert can still show it absent
    if playlist_has_video(youtube, args.playlist_id, args.video_id):
        print(f"✓ {args.video_id} confirmed in '{label}' after insert")
        return 0

    print(f"✗ {args.video_id} STILL not confirmed in '{label}' after insert + 8s wait — do not report this as done")
    return 1


if __name__ == "__main__":
    ytchannels.run(main)
