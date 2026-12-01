#!/usr/bin/env python3
"""
youtube-uploader.py: upload and manage videos through the YouTube Data API v3.

Every command checks that the OAuth token belongs to the channel ID in
channels.json before it touches anything, and an upload is checked again
after it lands.

First-time setup (once per channel):
    python3 tools/youtube-uploader.py --setup --channel <slug>

Usage:
    python3 tools/youtube-uploader.py [--channel <slug>] upload <video.mp4> --title "..." --bare-ok
    python3 tools/youtube-uploader.py [--channel <slug>] update <video_id> --title "..."
    python3 tools/youtube-uploader.py [--channel <slug>] list [--privacy unlisted]
    python3 tools/youtube-uploader.py [--channel <slug>] --status <video_id>
    python3 tools/youtube-uploader.py [--channel <slug>] --playlists
    python3 tools/youtube-uploader.py [--channel <slug>] --channel-check

--channel goes BEFORE the subcommand.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

# YouTube API constants
YOUTUBE_UPLOAD_SCOPE = "https://www.googleapis.com/auth/youtube.upload"
YOUTUBE_SCOPE = "https://www.googleapis.com/auth/youtube"
YOUTUBE_FORCE_SSL_SCOPE = "https://www.googleapis.com/auth/youtube.force-ssl"
YOUTUBE_API_SERVICE_NAME = "youtube"
YOUTUBE_API_VERSION = "v3"
CATEGORY_ID_EDUCATION = "27"  # Education category
CATEGORY_ID_HOWTO = "26"      # Howto & Style
CATEGORY_ID_SCIENCE = "28"    # Science & Technology

# Resumable upload chunk size (10MB)
CHUNK_SIZE = 10 * 1024 * 1024

# Maximum retries for resumable upload
MAX_RETRIES = 5

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ytchannels  # noqa: E402

NEEDS = "Needs: the Google API Python packages in requirements.txt, channels.json with this channel's ID,\nand the channel's OAuth token (python3 tools/youtube-uploader.py --setup --channel <slug>); all required."

# Module-level config, set by configure_channel() in main()
CREDS_DIR = None
CLIENT_SECRETS_PATH = None
TOKEN_PATH = None
CHANNEL_INFO_PATH = None
EXPECTED_CHANNEL_ID = None
EXPECTED_CHANNEL_LABEL = None
CHANNEL_CFG = None


def configure_channel(channel: str | None):
    """Set path and channel config from channels.json. The channel ID is required
    there, so the gate is always armed, including on the first --setup."""
    global CREDS_DIR, CLIENT_SECRETS_PATH, TOKEN_PATH, CHANNEL_INFO_PATH
    global EXPECTED_CHANNEL_ID, EXPECTED_CHANNEL_LABEL, CHANNEL_CFG

    CHANNEL_CFG = ytchannels.resolve(channel)
    CREDS_DIR = CHANNEL_CFG["creds_dir"]
    CLIENT_SECRETS_PATH = CREDS_DIR / "client_secrets.json"
    TOKEN_PATH = CHANNEL_CFG["token"]
    CHANNEL_INFO_PATH = CREDS_DIR / "channel-info.json"
    EXPECTED_CHANNEL_ID = CHANNEL_CFG["channel_id"]
    EXPECTED_CHANNEL_LABEL = CHANNEL_CFG["slug"]


def check_dependencies():
    """Check if required packages are installed."""
    missing = []
    try:
        import google.oauth2.credentials
    except ImportError:
        missing.append("google-auth")
    try:
        import google_auth_oauthlib.flow
    except ImportError:
        missing.append("google-auth-oauthlib")
    try:
        import googleapiclient.discovery
    except ImportError:
        missing.append("google-api-python-client")

    if missing:
        print("Missing required packages. Install with:")
        print(f"  pip3 install {' '.join(missing)}   (or: pip3 install -r requirements.txt)")
        sys.exit(1)


def setup_credentials():
    """Interactive OAuth 2.0 setup flow."""
    CREDS_DIR.mkdir(parents=True, exist_ok=True)

    if not CLIENT_SECRETS_PATH.exists():
        print("=" * 60)
        print(f"  YouTube Uploader — First-Time Setup ({EXPECTED_CHANNEL_LABEL})")
        print("=" * 60)
        print()
        print("You need a Google Cloud Console project with YouTube Data API v3 enabled.")
        print()
        print("Steps:")
        print("  1. Go to https://console.cloud.google.com/apis/dashboard")
        print("  2. Select or create a project")
        print("  3. Enable 'YouTube Data API v3'")
        print("  4. Go to Credentials > Create Credentials > OAuth 2.0 Client ID")
        print("  5. Application type: 'Desktop app'")
        print("  6. Download the JSON file")
        print(f"  7. Save it as: {CLIENT_SECRETS_PATH}")
        print()
        return False

    # Run the OAuth flow
    from google_auth_oauthlib.flow import InstalledAppFlow

    flow = InstalledAppFlow.from_client_secrets_file(
        str(CLIENT_SECRETS_PATH),
        scopes=[YOUTUBE_UPLOAD_SCOPE, YOUTUBE_SCOPE, YOUTUBE_FORCE_SSL_SCOPE],
    )

    print(f"Opening browser for Google authorization (channel: {EXPECTED_CHANNEL_LABEL})...")
    print("When prompted, select the correct YouTube channel.")
    print("(If browser doesn't open, copy the URL from the terminal)")
    credentials = flow.run_local_server(port=0, open_browser=True)

    # Save token
    token_data = {
        "token": credentials.token,
        "refresh_token": credentials.refresh_token,
        "token_uri": credentials.token_uri,
        "client_id": credentials.client_id,
        "client_secret": credentials.client_secret,
        "scopes": list(credentials.scopes),
    }
    TOKEN_PATH.write_text(json.dumps(token_data, indent=2))
    print(f"\nAuthentication successful! Token saved to {TOKEN_PATH}")

    # Discover and save channel ID for future verification
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    creds = Credentials(
        token=token_data["token"],
        refresh_token=token_data["refresh_token"],
        token_uri=token_data["token_uri"],
        client_id=token_data["client_id"],
        client_secret=token_data["client_secret"],
        scopes=token_data["scopes"],
    )
    yt = build(YOUTUBE_API_SERVICE_NAME, YOUTUBE_API_VERSION, credentials=creds)
    response = yt.channels().list(part="snippet", mine=True).execute()
    if response.get("items"):
        ch = response["items"][0]
        # Hard gate: the consent screen's channel chooser decides which channel
        # this token controls — a wrong pick must fail here, not at upload time.
        if ch["id"] != EXPECTED_CHANNEL_ID:
            TOKEN_PATH.unlink(missing_ok=True)
            print(f"ERROR: authorized channel is '{ch['snippet']['title']}' [{ch['id']}], "
                  f"but profile '{EXPECTED_CHANNEL_LABEL}' expects [{EXPECTED_CHANNEL_ID}].")
            print("Wrong channel selected in the Google consent screen. Token deleted — "
                  "re-run --setup and pick the correct channel in the chooser.")
            sys.exit(1)
        channel_info = {
            "channel_id": ch["id"],
            "channel_name": ch["snippet"]["title"],
            "channel_handle": ch["snippet"].get("customUrl", ""),
        }
        CHANNEL_INFO_PATH.write_text(json.dumps(channel_info, indent=2))
        print(f"Channel: {channel_info['channel_name']} ({channel_info['channel_handle']}) [{channel_info['channel_id']}]")
        print(f"Channel info saved to {CHANNEL_INFO_PATH}")

    return True


def get_authenticated_service():
    """Build an authenticated YouTube API service for the configured channel."""
    check_dependencies()
    from googleapiclient.discovery import build

    if not TOKEN_PATH.exists():
        print(f"Not authenticated. Run: python3 tools/youtube-uploader.py --setup --channel {EXPECTED_CHANNEL_LABEL}")
        sys.exit(1)
    youtube = build(YOUTUBE_API_SERVICE_NAME, YOUTUBE_API_VERSION,
                    credentials=ytchannels.creds_from(TOKEN_PATH))
    # THE GATE: every command goes through here, so every command checks the
    # token's channel before it reads or writes anything.
    verify_channel(youtube)
    return youtube


def verify_channel(youtube) -> dict:
    """
    Hard gate: confirm the authenticated token belongs to the expected channel.
    Exits with a loud error if the token points to any other channel.
    Returns channel info dict on success.
    """
    response = youtube.channels().list(part="snippet", mine=True).execute()
    if not response.get("items"):
        print("\n❌ CHANNEL VERIFICATION FAILED: No YouTube channel found for this token.")
        print(f"   Run: python3 tools/youtube-uploader.py --setup --channel {EXPECTED_CHANNEL_LABEL}")
        sys.exit(1)

    channel = response["items"][0]
    channel_id = channel["id"]
    channel_name = channel["snippet"]["title"]
    channel_handle = channel["snippet"].get("customUrl", "unknown")

    if channel_id != EXPECTED_CHANNEL_ID:
        print(f"\n❌ WRONG CHANNEL — BLOCKED")
        print(f"   Token is authorized for: {channel_name} ({channel_handle}) [{channel_id}]")
        print(f"   Expected ({EXPECTED_CHANNEL_LABEL}):  [{EXPECTED_CHANNEL_ID}]")
        print(f"\n   Re-run OAuth for the correct channel:")
        print(f"   python3 tools/youtube-uploader.py --setup --channel {EXPECTED_CHANNEL_LABEL}")
        sys.exit(1)

    print(f"✓ Channel verified: {channel_name} ({channel_handle}) [{channel_id}]")
    return {"id": channel_id, "name": channel_name, "handle": channel_handle}


def verify_uploaded_video_channel(youtube, video_id: str) -> bool:
    """
    Post-upload check: confirm the video landed on the expected channel.
    Returns True on success, prints error and returns False on mismatch.
    """
    response = youtube.videos().list(part="snippet", id=video_id).execute()
    if not response.get("items"):
        print(f"\n⚠️  POST-UPLOAD WARNING: Could not verify video {video_id} — not found via API.")
        print(f"   Check Studio manually: https://studio.youtube.com/video/{video_id}/edit")
        return False

    actual_channel_id = response["items"][0]["snippet"]["channelId"]
    actual_channel_name = response["items"][0]["snippet"]["channelTitle"]

    if actual_channel_id != EXPECTED_CHANNEL_ID:
        print(f"\n❌ POST-UPLOAD MISMATCH — VIDEO IS ON THE WRONG CHANNEL")
        print(f"   Video {video_id} landed on: {actual_channel_name} [{actual_channel_id}]")
        print(f"   Expected ({EXPECTED_CHANNEL_LABEL}):  [{EXPECTED_CHANNEL_ID}]")
        print(f"   DELETE this video from Studio immediately:")
        print(f"   https://studio.youtube.com/video/{video_id}/edit")
        return False

    print(f"✓ Post-upload verified: video {video_id} is on {actual_channel_name} [{actual_channel_id}]")
    return True


def upload_video(
    youtube,
    video_path: str,
    title: str,
    description: str,
    tags: list[str],
    category_id: str = CATEGORY_ID_EDUCATION,
    privacy_status: str = "unlisted",
    thumbnail_path: str = None,
    playlist: str = None,
    create_playlist: bool = False,
    publish_at: str = None,
) -> dict:
    """
    Upload a video to YouTube with resumable upload.

    Returns dict with video_id, url, and status.
    """
    from googleapiclient.http import MediaFileUpload

    video_path = Path(video_path)
    if not video_path.exists():
        raise FileNotFoundError(f"Video file not found: {video_path}")

    file_size_mb = video_path.stat().st_size / (1024 * 1024)
    print(f"Uploading: {video_path.name} ({file_size_mb:.1f} MB)")
    print(f"Title: {title}")
    print(f"Privacy: {privacy_status}")

    # Build video resource
    body = {
        "snippet": {
            "title": title,
            "description": description,
            "tags": tags,
            "categoryId": category_id,
            "defaultLanguage": "en",
            "defaultAudioLanguage": "en",
        },
        "status": {
            "privacyStatus": privacy_status,
            "selfDeclaredMadeForKids": False,
            "embeddable": True,
            "publicStatsViewable": True,
            "license": "youtube",
        },
    }

    if publish_at:
        # Scheduling requires privacyStatus = "private", not "unlisted"
        body["status"]["privacyStatus"] = "private"
        body["status"]["publishAt"] = publish_at  # ISO 8601 UTC e.g. "2026-04-30T17:00:00Z"

    # Create upload request with resumable upload
    media = MediaFileUpload(
        str(video_path),
        mimetype="video/*",
        resumable=True,
        chunksize=CHUNK_SIZE,
    )

    request = youtube.videos().insert(
        part="snippet,status",
        body=body,
        media_body=media,
    )

    # Execute with retry logic
    response = None
    retry_count = 0

    while response is None:
        try:
            status, response = request.next_chunk()
            if status:
                pct = int(status.progress() * 100)
                print(f"  Upload progress: {pct}%")
        except Exception as e:
            retry_count += 1
            if retry_count > MAX_RETRIES:
                raise RuntimeError(f"Upload failed after {MAX_RETRIES} retries: {e}")
            wait_time = 2 ** retry_count
            print(f"  Upload error, retrying in {wait_time}s... ({e})")
            time.sleep(wait_time)

    video_id = response["id"]
    video_url = f"https://youtu.be/{video_id}"
    studio_url = f"https://studio.youtube.com/video/{video_id}/edit"

    print(f"\nUpload complete!")
    print(f"  Video ID: {video_id}")
    print(f"  URL: {video_url}")
    print(f"  Studio: {studio_url}")

    # Upload thumbnail if provided. The outcome goes into the result so the
    # closing summary reports a failed set instead of claiming success.
    thumbnail_status = None
    if thumbnail_path:
        thumb_path = Path(thumbnail_path)
        if thumb_path.exists():
            try:
                print(f"\nUploading thumbnail: {thumb_path.name}")
                # Detect MIME type from extension
                ext = thumb_path.suffix.lower()
                mime = {"jpg": "image/jpeg", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}.get(ext, "image/jpeg")
                youtube.thumbnails().set(
                    videoId=video_id,
                    media_body=MediaFileUpload(str(thumb_path), mimetype=mime),
                ).execute()
                print("  Thumbnail set successfully!")
                thumbnail_status = "set"
            except Exception as e:
                print(f"  Warning: Thumbnail upload failed: {e}")
                print("  (Your channel may need to be verified for custom thumbnails)")
                thumbnail_status = f"FAILED: {e}"
        else:
            print(f"  Warning: Thumbnail file not found: {thumb_path}")
            thumbnail_status = f"FAILED: file not found: {thumb_path}"

    # Add to playlist if specified
    playlist_id = None
    if playlist:
        try:
            playlist_id = find_or_create_playlist(youtube, playlist, create=create_playlist)
            add_to_playlist(youtube, playlist_id, video_id)
            print(f"\n  Added to playlist: {playlist}")
        except Exception as e:
            print(f"  Warning: Could not add to playlist: {e}")

    return {
        "video_id": video_id,
        "url": video_url,
        "studio_url": studio_url,
        "title": title,
        "privacy_status": privacy_status,
        "file_size_mb": round(file_size_mb, 1),
        "playlist": playlist,
        "playlist_id": playlist_id,
        "thumbnail": thumbnail_status,
    }


def upload_captions(youtube, video_id: str, srt_path: str, language: str = "en", name: str = "English"):
    """Upload an SRT file as a caption track."""
    from googleapiclient.http import MediaFileUpload
    media = MediaFileUpload(srt_path, mimetype="application/octet-stream", resumable=False)
    resp = youtube.captions().insert(
        part="snippet",
        body={"snippet": {"videoId": video_id, "language": language, "name": name, "isDraft": False}},
        media_body=media,
    ).execute()
    print(f"  Subtitles uploaded: {resp['snippet']['name']} ({resp['snippet']['language']})")
    return resp["id"]


def get_playlists(youtube) -> list[dict]:
    """List all playlists on the authenticated channel."""
    playlists = []
    request = youtube.playlists().list(part="snippet", mine=True, maxResults=50)
    while request:
        response = request.execute()
        for item in response.get("items", []):
            playlists.append({
                "id": item["id"],
                "title": item["snippet"]["title"],
            })
        request = youtube.playlists().list_next(request, response)
    return playlists


def find_or_create_playlist(youtube, name: str, create: bool = False) -> str:
    """Find a playlist by name; create it only when create=True. Returns playlist ID."""
    playlists = get_playlists(youtube)
    for p in playlists:
        if p["title"].lower() == name.lower():
            return p["id"]
    if not create:
        raise ValueError(f"no playlist named '{name}' (pass --create-playlist to make one)")

    # Create new playlist
    response = youtube.playlists().insert(
        part="snippet,status",
        body={
            "snippet": {"title": name, "description": ""},
            "status": {"privacyStatus": "public"},
        },
    ).execute()
    print(f"  Created new playlist: {name}")
    return response["id"]


def add_to_playlist(youtube, playlist_id: str, video_id: str):
    """Add a video to a playlist."""
    youtube.playlistItems().insert(
        part="snippet",
        body={
            "snippet": {
                "playlistId": playlist_id,
                "resourceId": {"kind": "youtube#video", "videoId": video_id},
            }
        },
    ).execute()


def list_videos(youtube, privacy_filter: str = None) -> list[dict]:
    """List all videos on the channel with privacy status."""
    videos = []
    request = youtube.search().list(
        part="snippet",
        forMine=True,
        type="video",
        maxResults=50,
        order="date",
    )
    while request:
        response = request.execute()
        ids = [item["id"]["videoId"] for item in response.get("items", [])]
        if ids:
            details = youtube.videos().list(
                part="snippet,status",
                id=",".join(ids),
            ).execute()
            for item in details.get("items", []):
                privacy = item["status"]["privacyStatus"]
                if privacy_filter and privacy != privacy_filter:
                    continue
                videos.append({
                    "video_id": item["id"],
                    "title": item["snippet"]["title"],
                    "privacy_status": privacy,
                    "published_at": item["snippet"]["publishedAt"][:10],
                    "url": f"https://youtu.be/{item['id']}",
                })
        request = youtube.search().list_next(request, response)
    return videos


def update_video(youtube, video_id: str, title: str = None, description: str = None, tags: list = None, thumbnail_path: str = None, publish_at: str = None, ab_test_ack: bool = False) -> dict:
    """Update metadata on an existing video. Only updates fields that are provided."""
    from googleapiclient.http import MediaFileUpload

    current = youtube.videos().list(part="snippet,status", id=video_id).execute()
    if not current.get("items"):
        raise ValueError(f"Video {video_id} not found")

    snippet = current["items"][0]["snippet"]
    status = current["items"][0]["status"]
    # Second gate: the token is right (checked at login), but one Google account can
    # manage several channels, so check the video itself is on this channel too.
    if snippet.get("channelId") != EXPECTED_CHANNEL_ID:
        raise SystemExit(f"✗ CHANNEL GATE: video {video_id} belongs to {snippet.get('channelId')}, "
                         f"not '{EXPECTED_CHANNEL_LABEL}' ({EXPECTED_CHANNEL_ID}). Refusing to update it.")
    if title:
        snippet["title"] = title
    if description:
        snippet["description"] = description
    if tags is not None:
        snippet["tags"] = tags

    parts = "snippet"
    body = {"id": video_id, "snippet": snippet}

    if publish_at:
        status["privacyStatus"] = "private"
        status["publishAt"] = publish_at
        body["status"] = status
        parts = "snippet,status"

    response = youtube.videos().update(part=parts, body=body).execute()

    if thumbnail_path:
        # GUARDRAIL: thumbnails().set SILENTLY CANCELS any running Studio
        # "Test & Compare" thumbnail test on this video. The Data API cannot see
        # or restore tests, so the caller must confirm none is live and pass
        # --no-ab-test to acknowledge.
        if not ab_test_ack:
            raise SystemExit(
                "  REFUSED: updating a thumbnail on an existing video kills any "
                "running Studio Test & Compare, and the API can't detect one. "
                "Confirm in Studio that no A/B test is live, then re-run with "
                "--no-ab-test."
            )
        thumb = Path(thumbnail_path)
        if not thumb.exists():
            raise FileNotFoundError(f"Thumbnail not found: {thumb}")
        mime = "image/png" if thumb.suffix.lower() == ".png" else "image/jpeg"
        media = MediaFileUpload(str(thumb), mimetype=mime)
        youtube.thumbnails().set(videoId=video_id, media_body=media).execute()
        print(f"  Thumbnail applied: {thumb.name}")

    return {
        "video_id": video_id,
        "title": response["snippet"]["title"],
        "url": f"https://youtu.be/{video_id}",
    }


def get_channel_id(youtube) -> str:
    """Get the authenticated channel's ID."""
    response = youtube.channels().list(part="id", mine=True).execute()
    if not response.get("items"):
        raise RuntimeError("No channel found for authenticated account")
    return response["items"][0]["id"]


def update_channel(youtube, description: str = None, keywords: str = None) -> dict:
    """Update channel description and/or keywords via brandingSettings."""
    channel_id = get_channel_id(youtube)

    # Build minimal channel branding object — only include fields we're setting
    channel_branding = {}
    if description is not None:
        channel_branding["description"] = description
    if keywords is not None:
        channel_branding["keywords"] = keywords

    if not channel_branding:
        raise ValueError("Provide at least --description or --keywords")

    response = youtube.channels().update(
        part="brandingSettings",
        body={
            "id": channel_id,
            "brandingSettings": {
                "channel": channel_branding
            },
        },
    ).execute()

    return {
        "channel_id": channel_id,
        "description": response["brandingSettings"]["channel"].get("description", ""),
        "keywords": response["brandingSettings"]["channel"].get("keywords", ""),
    }


def check_video_status(youtube, video_id: str) -> dict:
    """Check processing status of an uploaded video."""
    response = youtube.videos().list(
        part="status,snippet,processingDetails",
        id=video_id,
    ).execute()

    if not response.get("items"):
        return {"error": f"Video {video_id} not found"}

    video = response["items"][0]
    return {
        "video_id": video_id,
        "title": video["snippet"]["title"],
        "upload_status": video["status"].get("uploadStatus"),
        "privacy_status": video["status"].get("privacyStatus"),
        "url": f"https://youtu.be/{video_id}",
    }


def main():
    parser = argparse.ArgumentParser(
        description=NEEDS + "\n\nYouTube Uploader: upload and manage videos via YouTube Data API v3.\n"
                            "--setup needs client_secrets.json in ~/.config/<slug>-youtube/ (README, Setup step 3).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--channel", choices=sorted(ytchannels.channels()) or None,
        help="Channel slug from channels.json (default: your \"default\"). Every command checks the token against that channel's ID.",
    )
    subparsers = parser.add_subparsers(dest="command")

    # Upload command
    upload_parser = subparsers.add_parser("upload", help="Upload a video")
    upload_parser.add_argument("video", help="Path to video file")
    upload_parser.add_argument("--title", "-t", required=True, help="Video title")
    upload_parser.add_argument("--description", "-d", default="", help="Video description")
    upload_parser.add_argument("--tags", default="", help="Comma-separated tags")
    upload_parser.add_argument("--thumbnail", help="Path to thumbnail image")
    upload_parser.add_argument(
        "--category", default=None,
        help="Category ID (default: 28 Science & Technology)",
    )
    upload_parser.add_argument(
        "--privacy", default="unlisted", choices=["unlisted", "private", "public"],
        help="Privacy status (default: unlisted)",
    )
    upload_parser.add_argument("--playlist", "-p", help="Add to an existing playlist by name (refused if no playlist has that name)")
    upload_parser.add_argument("--create-playlist", action="store_true", help="With --playlist: create it as a new public playlist if no playlist has that name")
    upload_parser.add_argument("--srt", help="Path to SRT file — uploaded as English captions")
    synthetic_group = upload_parser.add_mutually_exclusive_group()
    synthetic_group.add_argument("--no-altered-content", action="store_true", help="Declare no altered/synthetic AI content (containsSyntheticMedia=False)")
    synthetic_group.add_argument("--altered-content", action="store_true", help="Disclose altered/synthetic AI content (containsSyntheticMedia=True)")
    upload_parser.add_argument("--schedule", metavar="DATETIME", help="Schedule publish time ISO 8601 UTC e.g. '2026-04-30T17:00:00Z'")
    upload_parser.add_argument("--confirm-live", action="store_true", help="Required acknowledgement when using --privacy public. Without it, public uploads are refused. Forces a human/agent to explicitly accept that the video goes LIVE immediately.")
    upload_parser.add_argument("--bare-ok", action="store_true", help="Acknowledge a bare upload outside the youtube-publish skill (which also sets the playlist check, pinned comment and end screen). The skill passes this; a direct call is refused without it so the full publish flow is not skipped by accident.")
    upload_parser.add_argument("--output", "-o", help="Write result JSON to file")

    # List command
    list_parser = subparsers.add_parser("list", help="List videos with privacy status")
    list_parser.add_argument("--privacy", choices=["public", "unlisted", "private"], help="Filter by privacy status")

    # Update command
    update_parser = subparsers.add_parser("update", help="Update metadata on an existing video")
    update_parser.add_argument("video_id", help="YouTube video ID")
    update_parser.add_argument("--title", "-t", help="New title")
    update_parser.add_argument("--description", "-d", help="New description")
    update_parser.add_argument("--tags", help="Comma-separated tags (replaces existing)")
    update_parser.add_argument("--thumbnail", help="Path to thumbnail image (PNG or JPG)")
    update_parser.add_argument("--srt", help="Path to SRT file — uploaded as English captions")
    update_parser.add_argument("--schedule", metavar="DATETIME", help="Schedule publish time (ISO 8601 UTC, e.g. '2026-05-01T17:00:00Z'). Sets privacy to private+scheduled.")
    update_parser.add_argument("--no-ab-test", action="store_true", help="Required with --thumbnail: acknowledges that no Studio Test & Compare A/B test is running on this video (the API silently cancels a running test and cannot detect one). Check Studio first.")

    # Channel command
    channel_parser = subparsers.add_parser("channel", help="Update channel description and/or keywords")
    channel_parser.add_argument("--description", "-d", help="New channel description")
    channel_parser.add_argument("--keywords", "-k", help="New channel keywords string")

    # Setup command
    parser.add_argument("--setup", action="store_true", help="Run OAuth setup")
    parser.add_argument("--status", metavar="VIDEO_ID", help="Check video processing status")
    parser.add_argument("--playlists", action="store_true", help="List all playlists")
    parser.add_argument("--channel-check", action="store_true", help="Verify the token is authorized for the selected channel")

    args = ytchannels.parse_args_with_id_guard(parser)

    # Configure paths and channel ID for the selected channel profile
    configure_channel(args.channel)

    # Default category when not explicitly passed: Science & Technology.
    if getattr(args, "category", None) is None and getattr(args, "command", None) == "upload":
        args.category = CATEGORY_ID_SCIENCE

    if args.setup:
        setup_credentials()
        return

    if getattr(args, "channel_check", False):
        get_authenticated_service()  # runs the channel check and prints it
        return

    if args.status:
        youtube = get_authenticated_service()
        result = check_video_status(youtube, args.status)
        print(json.dumps(result, indent=2))
        return

    if getattr(args, "playlists", False):
        youtube = get_authenticated_service()
        playlists = get_playlists(youtube)
        if playlists:
            print("Your playlists:")
            for p in playlists:
                print(f"  {p['title']}  ({p['id']})")
        else:
            print("No playlists found.")
        return

    if args.command == "list":
        youtube = get_authenticated_service()
        videos = list_videos(youtube, privacy_filter=getattr(args, "privacy", None))
        if videos:
            print(f"{'ID':<15} {'Privacy':<10} {'Date':<12} Title")
            print("-" * 80)
            for v in videos:
                print(f"{v['video_id']:<15} {v['privacy_status']:<10} {v['published_at']:<12} {v['title']}")
        else:
            print("No videos found.")
        return

    if args.command == "update":
        youtube = get_authenticated_service()
        tags = [t.strip() for t in args.tags.split(",") if t.strip()] if getattr(args, "tags", None) else None
        result = update_video(
            youtube,
            video_id=args.video_id,
            title=getattr(args, "title", None),
            description=getattr(args, "description", None),
            tags=tags,
            thumbnail_path=getattr(args, "thumbnail", None),
            publish_at=getattr(args, "schedule", None),
            ab_test_ack=getattr(args, "no_ab_test", False),
        )
        print(f"Updated: {result['title']}")
        print(f"URL: {result['url']}")
        if getattr(args, "srt", None):
            upload_captions(youtube, args.video_id, args.srt)
        return

    if args.command == "channel":
        youtube = get_authenticated_service()
        result = update_channel(
            youtube,
            description=getattr(args, "description", None),
            keywords=getattr(args, "keywords", None),
        )
        print(f"Channel updated: {result['channel_id']}")
        print(f"Description (first 100 chars): {result['description'][:100]}...")
        return

    if args.command == "upload":
        # HARD GATE: a bare uploader call skips everything the publish skill does
        # after the upload (playlist check, pinned comment, end screen). The skill
        # passes --bare-ok; a direct call is refused without it.
        if not getattr(args, "bare_ok", False):
            print(
                "REFUSED: bare uploader call. This tool ONLY uploads — it does NOT set the\n"
                "  playlist check, pinned comment, or end screen. Those live in the\n"
                "  youtube-publish skill.\n"
                "  → Run /youtube-publish (it owns the full flow).\n"
                "  → If you truly need a one-off raw upload, re-run with --bare-ok.",
                file=sys.stderr,
            )
            sys.exit(3)

        # HARD GATE: a "public now" upload is irreversible exposure. Refuse it unless
        # the caller explicitly acknowledges with --confirm-live AND there is no --schedule.
        # This is a structural guard: skills can be skipped, this cannot.
        scheduled = bool(getattr(args, "schedule", None))
        if args.privacy == "public" and not scheduled and not args.confirm_live:
            print(
                "REFUSED: --privacy public publishes the video LIVE immediately.\n"
                "  The default is unlisted; scheduled-private is the other safe choice.\n"
                "  If you truly mean to go live now, re-run with --confirm-live.\n"
                "  To schedule instead, use --privacy private --schedule '<ISO 8601 UTC>'.",
                file=sys.stderr,
            )
            sys.exit(2)

        youtube = get_authenticated_service()  # includes the channel check

        # A playlist name that matches nothing would otherwise create a new public
        # playlist. Resolve it BEFORE uploading; create only when asked to.
        if args.playlist and not getattr(args, "create_playlist", False):
            names = [p["title"] for p in get_playlists(youtube)]
            if args.playlist.lower() not in (n.lower() for n in names):
                print(f"REFUSED: no playlist named '{args.playlist}' on this channel.\n"
                      f"  Yours: {', '.join(names) or '(none)'}\n"
                      f"  Fix the name, or add --create-playlist to make a new public one.",
                      file=sys.stderr)
                sys.exit(2)

        tags = [t.strip() for t in args.tags.split(",") if t.strip()] if args.tags else []

        result = upload_video(
            youtube,
            video_path=args.video,
            title=args.title,
            description=args.description,
            tags=tags,
            category_id=args.category,
            privacy_status=args.privacy,
            thumbnail_path=args.thumbnail,
            playlist=args.playlist,
            create_playlist=getattr(args, "create_playlist", False),
            publish_at=getattr(args, "schedule", None),
        )

        video_id = result["video_id"]

        # POST-UPLOAD VERIFICATION: confirm the video landed on the expected channel.
        # A mismatch stops here: no captions, no flags, no success summary.
        if not verify_uploaded_video_channel(youtube, video_id):
            sys.exit(1)

        # Upload SRT subtitles if provided
        if getattr(args, "srt", None):
            try:
                upload_captions(youtube, video_id, args.srt)
            except Exception as e:
                print(f"  Warning: Caption upload failed: {e}")

        # Declare (or deny) altered/synthetic content if flagged
        synthetic = True if getattr(args, "altered_content", False) else False if getattr(args, "no_altered_content", False) else None
        if synthetic is not None:
            try:
                current = youtube.videos().list(part="status", id=video_id).execute()
                status = current["items"][0]["status"]
                status["containsSyntheticMedia"] = synthetic
                youtube.videos().update(
                    part="status",
                    body={"id": video_id, "status": status},
                ).execute()
                print(f"  Altered content: {'Yes' if synthetic else 'No'} (containsSyntheticMedia={synthetic})")
            except Exception as e:
                print(f"  Warning: Could not set altered content flag: {e}")

        if args.output:
            Path(args.output).write_text(json.dumps(result, indent=2))
            print(f"\nResult saved to {args.output}")

        print(f"\n{'=' * 60}")
        print(f"  ── Set just now by API ──────────────────────────────")
        print(f"  category={args.category}, not-for-kids, embeddable, public-stats,")
        thumb = result.get("thumbnail")
        print(f"  license=standard"
              + (", captions" if getattr(args, "srt", None) else "")
              + ("" if thumb is None else ", thumbnail" if thumb == "set" else "") + ".")
        if thumb and thumb != "set":
            print(f"  ⚠ THUMBNAIL NOT SET: {thumb}")
        if result.get("playlist_id"):
            print(f"  playlist: {result.get('playlist')} (added).")
        else:
            print(f"  playlist: NOT SET (no --playlist passed). Add it with:")
            print(f"            python3 tools/youtube-playlist-verify-fix.py --channel {EXPECTED_CHANNEL_LABEL} {video_id}")
        print(f"  chapters: auto-generated by YouTube from description timestamps")
        print(f"            (works automatically when the first is 0:00).")
        print(f"  Review at: {result['studio_url']}")
        print(f"\n  ── NOT in the Data API (Studio only; the skills drive these in a browser) ──")
        print(f"  [ ] End screen                    → /youtube-studio-end-screen")
        print(f"  [ ] Pin comment                   → youtube-comment.py post + /pin-youtube-comment")
        print(f"  [ ] Shorts Related video          → /youtube-studio-related-video (Shorts only)")
        print(f"  [ ] Cards, auto chapters toggles  → Studio (optional)")
        print(f"\n  ── Deliberate HUMAN decision (not an API limitation) ──")
        print(f"  [ ] Flip visibility to Public when you're ready")
        print(f"{'=' * 60}")
    else:
        parser.print_help()


if __name__ == "__main__":
    ytchannels.run(main)
