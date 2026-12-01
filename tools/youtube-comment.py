#!/usr/bin/env python3
"""
youtube-comment.py: post, delete and list top-level comments through the YouTube Data API.

Pinning is Studio-only and not in the Data API; this script only posts, deletes and lists.
The pin-youtube-comment skill does the pin in Studio.

Auth: the channel's OAuth token from youtube-uploader.py --setup (~/.config/<slug>-youtube/token.json).
Required scope: https://www.googleapis.com/auth/youtube.force-ssl

Usage:
    python3 tools/youtube-comment.py [--channel <slug>] post <video_id> --text "..."
    python3 tools/youtube-comment.py [--channel <slug>] delete <comment_id>
    python3 tools/youtube-comment.py [--channel <slug>] list <video_id> [--limit 5]

Gate: the token must belong to the channel in channels.json, and `post` refuses a
video that is not on that channel.

All commands print JSON on success. Exit codes: 0 ok, 1 auth/setup/gate, 2 API error.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ytchannels  # noqa: E402

NEEDS = "Needs: the Google API Python packages in requirements.txt, channels.json with this channel's ID,\nand the channel's OAuth token (python3 tools/youtube-uploader.py --setup --channel <slug>); all required."

YOUTUBE_FORCE_SSL_SCOPE = "https://www.googleapis.com/auth/youtube.force-ssl"


def get_youtube_service(cfg):
    from googleapiclient.discovery import build

    if cfg["token"].exists():
        scopes = json.loads(cfg["token"].read_text()).get("scopes") or []
        if YOUTUBE_FORCE_SSL_SCOPE not in scopes:
            sys.stderr.write(f"Token is missing the youtube.force-ssl scope. Re-run: "
                             f"python3 tools/youtube-uploader.py --setup --channel {cfg['slug']}\n")
            sys.exit(1)
    youtube = build("youtube", "v3", credentials=ytchannels.creds_from(cfg["token"]))
    ytchannels.assert_token_channel(youtube, cfg)
    return youtube


def post_comment(youtube, cfg, video_id: str, text: str) -> dict:
    items = youtube.videos().list(part="snippet", id=video_id).execute().get("items", [])
    if not items:
        sys.stderr.write(f"Video {video_id} not found.\n")
        sys.exit(1)
    owner = items[0]["snippet"]["channelId"]
    if owner != cfg["channel_id"]:
        sys.stderr.write(f"✗ CHANNEL GATE: {video_id} belongs to {owner}, not {cfg['name']} "
                         f"({cfg['channel_id']}). Refusing to post.\n")
        sys.exit(1)
    response = youtube.commentThreads().insert(
        part="snippet",
        body={
            "snippet": {
                "videoId": video_id,
                "topLevelComment": {"snippet": {"textOriginal": text}},
            }
        },
    ).execute()

    top = response["snippet"]["topLevelComment"]
    return {
        "thread_id": response["id"],
        "comment_id": top["id"],
        "video_id": video_id,
        "text": top["snippet"]["textDisplay"],
        "author_channel_id": top["snippet"].get("authorChannelId", {}).get("value"),
        "published_at": top["snippet"]["publishedAt"],
    }


def delete_comment(youtube, comment_id: str) -> dict:
    youtube.comments().delete(id=comment_id).execute()
    return {"deleted": comment_id}


def list_comments(youtube, video_id: str, limit: int = 5) -> dict:
    response = youtube.commentThreads().list(
        part="snippet",
        videoId=video_id,
        maxResults=limit,
        order="time",
    ).execute()

    items = []
    for item in response.get("items", []):
        top = item["snippet"]["topLevelComment"]
        items.append({
            "thread_id": item["id"],
            "comment_id": top["id"],
            "text": top["snippet"]["textDisplay"][:200],
            # Full, unescaped original text. Match against THIS, not textDisplay, when
            # checking whether a comment already exists: textDisplay is escaped and cut.
            "text_original": top["snippet"].get("textOriginal", ""),
            "author": top["snippet"]["authorDisplayName"],
            # Match identity on the channel ID; display names are editable.
            "author_channel_id": top["snippet"].get("authorChannelId", {}).get("value"),
            "published_at": top["snippet"]["publishedAt"],
        })
    return {"video_id": video_id, "comments": items}


def main():
    parser = argparse.ArgumentParser(description=NEEDS + "\n" + __doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--channel", choices=sorted(ytchannels.channels()) or None,
                        help="channel slug from channels.json (default: your \"default\")")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_post = sub.add_parser("post", help="Post a top-level comment")
    p_post.add_argument("video_id")
    p_post.add_argument("--text", required=True)

    p_del = sub.add_parser("delete", help="Delete a comment by ID")
    p_del.add_argument("comment_id")

    p_list = sub.add_parser("list", help="List recent comments on a video")
    p_list.add_argument("video_id")
    p_list.add_argument("--limit", type=int, default=5)

    args = ytchannels.parse_args_with_id_guard(parser)
    cfg = ytchannels.resolve(args.channel)

    from googleapiclient.errors import HttpError
    try:
        youtube = get_youtube_service(cfg)
        if args.cmd == "post":
            result = post_comment(youtube, cfg, args.video_id, args.text)
        elif args.cmd == "delete":
            result = delete_comment(youtube, args.comment_id)
        else:
            result = list_comments(youtube, args.video_id, args.limit)
        print(json.dumps(result, indent=2))
    except HttpError as e:
        sys.stderr.write(f"API error: {e}\n")
        sys.exit(2)


if __name__ == "__main__":
    ytchannels.run(main)
