#!/usr/bin/env python3
"""
youtube-playlist-create.py: create a playlist on one of your channels, ID-gated and idempotent.

The other playlist script only adds videos to a playlist that already exists;
this one makes the playlist.

Usage:
  python3 tools/youtube-playlist-create.py --channel <slug> \
      --title "My Playlist" --description "..." [--privacy public|unlisted|private]

Gate: the token's real channel ID must match channels.json before anything is written.
Idempotent: a playlist on the channel with the same title is reported, never duplicated.
Prints `playlist_id=<id>` last. Exit 0 = the playlist exists on the right channel and
was read back; 1 = it did not verify.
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


def mine(yt):
    out, req = [], yt.playlists().list(part="snippet,status", mine=True, maxResults=50)
    while req is not None:
        resp = req.execute()
        out += resp.get("items", [])
        req = yt.playlists().list_next(req, resp)
    return out


def main():
    ap = argparse.ArgumentParser(description=NEEDS + "\n" + __doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--channel", choices=sorted(CHANNELS) or None, help="channel slug (default: your \"default\")")
    ap.add_argument("--title", required=True)
    ap.add_argument("--description", default="")
    ap.add_argument("--privacy", default="public", choices=["public", "unlisted", "private"])
    a = ap.parse_args()
    cfg = ytchannels.resolve(a.channel)
    yt = build("youtube", "v3", credentials=ytchannels.creds_from(cfg["token"]))
    ytchannels.assert_token_channel(yt, cfg)
    print(f"✓ Channel verified: {cfg['name']} [{cfg['channel_id']}]")

    same = [p for p in mine(yt) if p["snippet"]["title"] == a.title]
    if same:
        print(f"= '{a.title}' already exists ({same[0]['status']['privacyStatus']}); not creating a duplicate")
        print(f"playlist_id={same[0]['id']}")
        return 0

    made = yt.playlists().insert(part="snippet,status", body={
        "snippet": {"title": a.title, "description": a.description},
        "status": {"privacyStatus": a.privacy}}).execute()
    got = []
    for _ in range(4):                       # a read right after the insert can miss it
        time.sleep(6)
        got = [p for p in mine(yt) if p["id"] == made["id"]]
        if got:
            break
    if not got or got[0]["snippet"]["title"] != a.title:
        print(f"✗ created {made['id']} but 4 re-reads over ~24 s did not find it with that title — investigate")
        return 1
    print(f"✓ '{a.title}' created ({got[0]['status']['privacyStatus']}) and re-read from the channel")
    print(f"playlist_id={made['id']}")
    return 0


if __name__ == "__main__":
    ytchannels.run(main)
