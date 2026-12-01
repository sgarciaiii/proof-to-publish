#!/usr/bin/env python3
"""
youtube-publish-verify.py: the published-state check for your videos.

A mutate call returning "Updated privacy: private" is not proof the video is
private. This script reads the live state back from the API, so the publish
skill runs it and quotes its output instead of asserting state from memory.

Usage:
  python3 tools/youtube-publish-verify.py [--channel <slug>] <video_id> [<video_id> ...]

Prints, per video: owning channel, privacy, publishAt, caption tracks (flags a
nameless duplicate track), membership in the channel's default playlist (an
explicit n/a line when none is set, never a silent skip), and whether a
channel-owner comment exists. Pin state is not in the Data API; check it in
Studio.

The comment line carries one of three tokens, COMMENT_PRESENT, COMMENT_ABSENT
or COMMENT_UNKNOWN, so another script can parse it. "Could not check" is not
"not there"; keep the three states separate.

Exit code 0 when the report ran (it is a report, not a gate: read the output);
2 on a YouTube API error such as an exhausted quota.
"""
import argparse
import sys
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parent))
import ytchannels  # noqa: E402


def build(*args, **kwargs):
    """googleapiclient's build(), imported on first use so --help works before setup."""
    from googleapiclient.discovery import build as _build
    return _build(*args, **kwargs)

NEEDS = "Needs: the Google API Python packages in requirements.txt, channels.json with this channel's ID,\nand the channel's OAuth token (python3 tools/youtube-uploader.py --setup --channel <slug>); all required."

CHANNELS = ytchannels.channels()


def get_client(cfg):
    return build("youtube", "v3", credentials=ytchannels.creds_from(cfg["token"]))


def playlist_video_ids(youtube, cfg):
    if not cfg["playlist_id"]:
        return None  # channel has no default playlist — verify() prints an explicit n/a line
    ids = set()
    req = youtube.playlistItems().list(part="contentDetails", playlistId=cfg["playlist_id"], maxResults=50)
    while req is not None:
        resp = req.execute()
        for it in resp.get("items", []):
            ids.add(it["contentDetails"]["videoId"])
        req = youtube.playlistItems().list_next(req, resp)
    return ids


def verify(youtube, video_id, pl_ids, cfg):
    out = [f"── {video_id} ──"]

    # Privacy + publishAt + channel gate
    v = youtube.videos().list(part="status,snippet", id=video_id).execute()
    items = v.get("items", [])
    if not items:
        out.append("  ✗ NOT FOUND (wrong id, or not on this channel/token)")
        return "\n".join(out)
    snip, status = items[0]["snippet"], items[0]["status"]
    on_channel = snip.get("channelId") == cfg["channel_id"]
    out.append(f"  title      : {snip['title'][:60]}")
    out.append(f"  channel    : {'✓ ' + cfg['name'] if on_channel else '✗ WRONG CHANNEL ' + snip.get('channelId','?')}")
    out.append(f"  privacy    : {status['privacyStatus'].upper()}"
               + (f"  publishAt={status['publishAt']}" if status.get("publishAt") else ""))

    # Captions — flag a nameless standard dupe beside the named English track
    caps = youtube.captions().list(part="snippet", videoId=video_id).execute().get("items", [])
    standard = [c["snippet"] for c in caps if c["snippet"]["trackKind"] == "standard"]
    named = [c for c in standard if c.get("name")]
    nameless = [c for c in standard if not c.get("name")]
    cap_line = f"  captions   : {len(standard)} standard track(s)"
    if len(named) == 1 and not nameless:
        cap_line += "  ✓ single named English"
    elif nameless:
        cap_line += f"  ⚠ {len(nameless)} NAMELESS DUPE — re-upload clean"
    elif not standard:
        cap_line += "  ⚠ NO manual caption track (SRT not uploaded?)"
    out.append(cap_line)

    # Playlist membership (per-channel default playlist; explicit n/a — never silently skip)
    if pl_ids is None:
        out.append("  playlist   : n/a (channel has no default playlist)")
    else:
        in_pl = video_id in pl_ids
        out.append(f"  playlist   : {'✓ in ' + repr(cfg['playlist_name']) if in_pl else '✗ NOT in ' + repr(cfg['playlist_name'])}")

    # Channel-owner comment. Coarse on purpose: it says whether ANY owner comment
    # exists, not whether it is the one you meant to pin, so never gate a write on it.
    try:
        ct = youtube.commentThreads().list(
            part="snippet", videoId=video_id, maxResults=100, textFormat="plainText"
        ).execute().get("items", [])
        owner = [t for t in ct
                 if t["snippet"]["topLevelComment"]["snippet"].get("authorChannelId", {}).get("value") == cfg["channel_id"]]
        if owner:
            txt = owner[0]["snippet"]["topLevelComment"]["snippet"]["textOriginal"][:50]
            out.append(f"  comment    : COMMENT_PRESENT ✓ channel-owner comment (\"{txt}…\") — PIN state not in API, eyeball Studio")
        else:
            out.append("  comment    : COMMENT_ABSENT ✗ no channel-owner comment found")
    except Exception as e:
        detail = " ".join(str(e).split())[:100]
        out.append(f"  comment    : COMMENT_UNKNOWN ? could not check ({e.__class__.__name__}: {detail})")

    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(
        description=NEEDS + "\n\nAuthoritative published-state check (all channels).", formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--channel", choices=sorted(CHANNELS) or None, help="channel slug from channels.json (default: your \"default\")")
    ap.add_argument("video_ids", nargs="+", metavar="video_id")
    args = ytchannels.parse_args_with_id_guard(ap)
    cfg = ytchannels.resolve(args.channel)

    youtube = get_client(cfg)
    ytchannels.assert_token_channel(youtube, cfg)
    pl_ids = playlist_video_ids(youtube, cfg)
    print(f"Authoritative state — {cfg['name']} ({cfg['channel_id']})\n")
    for vid in args.video_ids:
        print(verify(youtube, vid, pl_ids, cfg))
        print()


if __name__ == "__main__":
    ytchannels.run(main)
