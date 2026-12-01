#!/usr/bin/env python3
"""
youtube-updater.py: update an existing video's title, description and tags, or
the channel's About text, through the YouTube Data API v3.

Usage:
    python3 tools/youtube-updater.py [--channel <slug>] list-videos [--all]
    python3 tools/youtube-updater.py [--channel <slug>] get-video VIDEO_ID
    python3 tools/youtube-updater.py [--channel <slug>] update-video VIDEO_ID --title "..." --description "..." --tags "tag1,tag2"
    python3 tools/youtube-updater.py [--channel <slug>] batch-update FILE.json   # {"VIDEO_ID": "description", ...}
    python3 tools/youtube-updater.py [--channel <slug>] update-channel --description "..."

--channel goes BEFORE the subcommand.

Two gates, both fail closed:
  1. the token's real channel ID must match channels.json, and
  2. every video read or written must belong to that channel. One Google
     account can manage several channels, so a correct token alone does not
     stop a write to another channel's video.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ytchannels  # noqa: E402

NEEDS = "Needs: the Google API Python packages in requirements.txt, channels.json with this channel's ID,\nand the channel's OAuth token (python3 tools/youtube-uploader.py --setup --channel <slug>); all required."

CHANNELS = ytchannels.channels()
YOUTUBE_API_SERVICE_NAME = "youtube"
YOUTUBE_API_VERSION = "v3"
_GATED_CHANNEL_ID = None


def get_authenticated_service(channel: str | None = None):
    """Build a service for ONE channel, then verify the token's channel ID."""
    try:
        from googleapiclient.discovery import build
    except ImportError:
        print("Missing packages. Run: pip3 install -r requirements.txt")
        sys.exit(1)
    global _GATED_CHANNEL_ID
    cfg = ytchannels.resolve(channel)
    youtube = build(YOUTUBE_API_SERVICE_NAME, YOUTUBE_API_VERSION,
                    credentials=ytchannels.creds_from(cfg["token"]))
    ytchannels.assert_token_channel(youtube, cfg)
    print(f"[gate ok] {cfg['name']} ({cfg['channel_id']})")
    _GATED_CHANNEL_ID = cfg["channel_id"]
    return youtube


def list_videos(youtube, include_unlisted=False):
    """List all videos on the channel with their IDs, titles, and privacy status."""
    # Get channel ID first
    channel_response = youtube.channels().list(part="id,snippet", mine=True).execute()
    if not channel_response.get("items"):
        print("No channel found.")
        return []

    channel = channel_response["items"][0]
    channel_id = channel["id"]
    print(f"Channel: {channel['snippet']['title']} ({channel_id})\n")

    # List uploads via search
    videos = []
    request = youtube.search().list(
        part="snippet",
        channelId=channel_id,
        type="video",
        maxResults=50,
        order="date",
    )

    while request:
        response = request.execute()
        for item in response.get("items", []):
            video_id = item["id"]["videoId"]
            title = item["snippet"]["title"]
            published = item["snippet"]["publishedAt"][:10]

            # Get privacy status
            details = youtube.videos().list(
                part="status,snippet",
                id=video_id,
            ).execute()

            if details.get("items"):
                privacy = details["items"][0]["status"]["privacyStatus"]
                if privacy == "public" or include_unlisted:
                    videos.append({
                        "id": video_id,
                        "title": title,
                        "privacy": privacy,
                        "published": published,
                        "url": f"https://youtu.be/{video_id}",
                    })

        request = youtube.search().list_next(request, response)

    return videos


def require_video_on_gated_channel(snippet: dict, video_id: str):
    """Fail closed unless the video belongs to the channel the token gate approved.

    The token gate proves the TOKEN is the right channel. One Google account can
    manage several channels, so this checks the target video too.
    """
    owner = snippet.get("channelId")
    if _GATED_CHANNEL_ID and owner != _GATED_CHANNEL_ID:
        print(f"GATE FAIL: video {video_id} belongs to channel {owner}, but this run is gated to {_GATED_CHANNEL_ID}.")
        print("Pass --channel <slug> BEFORE the subcommand. Refusing.")
        sys.exit(2)


def get_video(youtube, video_id: str) -> dict:
    """Get current metadata for a video."""
    response = youtube.videos().list(
        part="snippet,status",
        id=video_id,
    ).execute()

    if not response.get("items"):
        print(f"Video {video_id} not found.")
        sys.exit(1)

    video = response["items"][0]
    snippet = video["snippet"]
    require_video_on_gated_channel(snippet, video_id)
    return {
        "id": video_id,
        "title": snippet.get("title", ""),
        "description": snippet.get("description", ""),
        "tags": snippet.get("tags", []),
        "categoryId": snippet.get("categoryId", "27"),
        # Carried so update_video can write them back: part="snippet" REPLACES the whole
        # snippet, so any field not sent is wiped.
        "defaultLanguage": snippet.get("defaultLanguage"),
        "defaultAudioLanguage": snippet.get("defaultAudioLanguage"),
        "privacy": video["status"]["privacyStatus"],
        "url": f"https://youtu.be/{video_id}",
    }


def update_video(youtube, video_id: str, title: str = None, description: str = None, tags: list = None) -> dict:
    """Update title, description, and/or tags for an existing video."""
    # Fetch current metadata to preserve unchanged fields
    current = get_video(youtube, video_id)

    new_title = title if title is not None else current["title"]
    new_description = description if description is not None else current["description"]
    new_tags = tags if tags is not None else current["tags"]
    category_id = current["categoryId"]

    print(f"Updating video: {video_id}")
    if title:
        print(f"  Title: {current['title'][:60]}...")
        print(f"      → {new_title[:60]}...")
    if description is not None:
        print(f"  Description: updating ({len(new_description)} chars)")
    if tags is not None:
        print(f"  Tags: {new_tags}")

    snippet_body = {
        "title": new_title,
        "description": new_description,
        "tags": new_tags,
        "categoryId": category_id,
    }
    # Preserve the language fields when the video has them. Omitted only when the
    # video never had them; never written as null.
    for lang_key in ("defaultLanguage", "defaultAudioLanguage"):
        if current.get(lang_key):
            snippet_body[lang_key] = current[lang_key]

    response = youtube.videos().update(
        part="snippet",
        body={"id": video_id, "snippet": snippet_body},
    ).execute()

    print(f"  ✅ Updated: https://youtu.be/{video_id}")
    return response


def batch_update_descriptions(youtube, updates: dict) -> None:
    """Update descriptions for multiple videos from a {video_id: description} dict."""
    total = len(updates)
    for i, (video_id, new_desc) in enumerate(updates.items(), 1):
        resp = youtube.videos().list(part="snippet", id=video_id).execute()
        items = resp.get("items", [])
        if not items:
            print(f"[{i}/{total}] SKIP {video_id} — not found")
            continue
        snippet = items[0]["snippet"]
        require_video_on_gated_channel(snippet, video_id)
        snippet["description"] = new_desc
        youtube.videos().update(
            part="snippet",
            body={"id": video_id, "snippet": snippet}
        ).execute()
        print(f"[{i}/{total}] OK   {video_id} — {snippet['title'][:55]}")
    print(f"\nDone. {total} videos updated.")


def update_channel_description(youtube, description: str) -> dict:
    """Update the channel About section (description)."""
    # Fetch current brandingSettings to preserve all existing fields
    channel_response = youtube.channels().list(
        part="id,brandingSettings",
        mine=True,
    ).execute()

    if not channel_response.get("items"):
        print("No channel found.")
        sys.exit(1)

    channel = channel_response["items"][0]
    channel_id = channel["id"]

    # Preserve existing branding settings, only update description
    existing_branding = channel.get("brandingSettings", {})
    existing_channel_branding = existing_branding.get("channel", {})
    existing_channel_branding["description"] = description

    print(f"Updating channel About section ({len(description)} chars)...")

    response = youtube.channels().update(
        part="brandingSettings",
        body={
            "id": channel_id,
            "brandingSettings": {
                "channel": existing_channel_branding,
            },
        },
    ).execute()

    print("  ✅ Channel description updated.")
    return response


def main():
    parser = argparse.ArgumentParser(
        description=NEEDS + "\n\nYouTube metadata updater (channel-ID gated).", formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--channel", choices=sorted(CHANNELS) or None,
        help="Channel slug from channels.json (default: your \"default\"). Every run checks the token's real channel ID.",
    )
    subparsers = parser.add_subparsers(dest="command")

    # list-videos
    list_parser = subparsers.add_parser("list-videos", help="List all channel videos with IDs")
    list_parser.add_argument("--all", action="store_true", help="Include unlisted videos")

    # get-video
    get_parser = subparsers.add_parser("get-video", help="Show current metadata for a video")
    get_parser.add_argument("video_id", help="YouTube video ID")

    # update-video
    update_parser = subparsers.add_parser("update-video", help="Update video metadata")
    update_parser.add_argument("video_id", help="YouTube video ID")
    update_parser.add_argument("--title", "-t", help="New title")
    update_parser.add_argument("--description", "-d", help="New description (or path to .txt file)")
    update_parser.add_argument("--tags", help="Comma-separated tags")

    # batch-update
    batch_parser = subparsers.add_parser("batch-update", help="Bulk update descriptions from a JSON file")
    batch_parser.add_argument("file", help="Path to JSON file: {video_id: description, ...}")

    # update-channel
    channel_parser = subparsers.add_parser("update-channel", help="Update channel About section")
    channel_parser.add_argument("--description", "-d", required=True, help="New description (or path to .txt file)")

    args = ytchannels.parse_args_with_id_guard(parser)

    if not args.command:
        parser.print_help()
        return

    youtube = get_authenticated_service(args.channel)

    if args.command == "list-videos":
        videos = list_videos(youtube, include_unlisted=getattr(args, "all", False))
        if not videos:
            print("No videos found.")
            return
        print(f"{'Privacy':<10} {'Published':<12} {'ID':<15} Title")
        print("-" * 80)
        for v in videos:
            print(f"{v['privacy']:<10} {v['published']:<12} {v['id']:<15} {v['title'][:50]}")

    elif args.command == "get-video":
        video = get_video(youtube, args.video_id)
        print(json.dumps(video, indent=2))

    elif args.command == "update-video":
        description = None
        if args.description:
            try:
                desc_path = Path(args.description)
                if desc_path.exists():
                    description = desc_path.read_text().strip()
                else:
                    description = args.description
            except OSError:
                description = args.description

        tags = None
        if args.tags:
            tags = [t.strip() for t in args.tags.split(",") if t.strip()]

        update_video(youtube, args.video_id, title=args.title, description=description, tags=tags)

    elif args.command == "batch-update":
        updates_path = Path(args.file)
        if not updates_path.exists():
            print(f"File not found: {updates_path}")
            sys.exit(1)
        updates = json.loads(updates_path.read_text())
        if not isinstance(updates, dict):
            print("JSON must be an object: {video_id: description, ...}")
            sys.exit(1)
        batch_update_descriptions(youtube, updates)

    elif args.command == "update-channel":
        try:
            desc_path = Path(args.description)
            if desc_path.exists():
                description = desc_path.read_text().strip()
            else:
                description = args.description
        except OSError:
            description = args.description

        update_channel_description(youtube, description)


if __name__ == "__main__":
    ytchannels.run(main)
