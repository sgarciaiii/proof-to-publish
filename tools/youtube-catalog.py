#!/usr/bin/env python3
"""
youtube-catalog.py: resolve YouTube titles <-> video IDs for your channels.

Titles change (title tests, edits) with no signal anywhere else, so any title
written in a note is provisional. Resolve titles at read time with this, and
never treat a stored title as current.

Usage:
  python3 tools/youtube-catalog.py                       # full map, every channel
  python3 tools/youtube-catalog.py "title words"         # title search -> ID
  python3 tools/youtube-catalog.py <video_id>            # ID -> title
  python3 tools/youtube-catalog.py --channel <slug>      # one channel only
  python3 tools/youtube-catalog.py --refresh             # ignore the 6h cache
  python3 tools/youtube-catalog.py --json                # machine-readable
  python3 tools/youtube-catalog.py --status --channel <slug> --json
      # every upload incl. private/unlisted/scheduled: {title, video_id, format,
      # privacy, publish_at}. Live Data API with that channel's OAuth token;
      # skips the cache (the format lookup may still read it). Failure prints
      # {"channel": ..., "error": ...} and exits 1.
  python3 tools/youtube-catalog.py --channel <slug> --status --json --out <path>
      # same pull, merged into <path> as {pulled_at, channels: {<slug>: {videos}|{error}}}:
      # other channels' entries kept, atomic write (temp file + rename).
      # Prints a one-line summary instead of the list.

The default mode needs no OAuth: it runs yt-dlp against the public channel
tabs and caches the result for 6 hours in ~/.cache/youtube-suite-catalog.json
(re-pulled early when channels.json changes). Only --status uses OAuth.
"""

import argparse
import difflib
import json
import os
import re
import tempfile
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ytchannels  # noqa: E402

_CFG = ytchannels.channels()
CHANNELS = {slug: (c["name"], c["channel_id"]) for slug, c in _CFG.items()}

CACHE = Path.home() / ".cache" / "youtube-suite-catalog.json"
CACHE_TTL = 6 * 3600  # titles change rarely; 6h keeps lookups instant
ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")


def pull(channel_id):
    """Pull (id, title, format) for one channel. Shorts and long-form live on
    separate tabs -- that split is the only reliable way to tell them apart."""
    rows = []
    for tab, fmt in (("videos", "long"), ("shorts", "short")):
        try:
            out = subprocess.run(
                ["yt-dlp", "--flat-playlist", "--skip-download",
                 "--print", "%(id)s\t%(title)s",
                 f"https://www.youtube.com/channel/{channel_id}/{tab}"],
                capture_output=True, text=True, timeout=180,
            ).stdout
        except (subprocess.TimeoutExpired, FileNotFoundError) as e:
            print(f"warn: {tab} pull failed ({e.__class__.__name__})", file=sys.stderr)
            continue
        for line in out.strip().splitlines():
            if "\t" in line:
                vid, title = line.split("\t", 1)
                rows.append({"id": vid, "title": title, "format": fmt})
    return rows


# Fallback only, for uploads on no public tab (private, scheduled, unlisted).
# Shorts can run up to 3:00; raise this to 180 if yours run past a minute and
# you have no long-forms under 3:00.
SHORT_MAX_SECONDS = 60


def _iso_seconds(d):
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", d or "")
    h, mi, sec = (int(x or 0) for x in m.groups()) if m else (0, 0, 0)
    return h * 3600 + mi * 60 + sec


def classify_format(video_id, known, duration_s):
    """Reuse the catalog's long/short split (public tabs). `known` maps id ->
    'long'|'short'. Private/unlisted/scheduled uploads sit on neither tab, so
    those fall back to duration."""
    if video_id in known:
        return known[video_id]
    return "short" if duration_s <= SHORT_MAX_SECONDS else "long"


def _build_client(key):
    from googleapiclient.discovery import build
    return build("youtube", "v3", credentials=ytchannels.creds_from(_CFG[key]["token"]))


def _known_formats(key):
    """id -> format from the (possibly cached) public-tab catalog; {} if unavailable."""
    try:
        if CACHE.exists():
            data = json.loads(CACHE.read_text())
        else:
            data = {"channels": {key: {"videos": pull(CHANNELS[key][1])}}}
        return {v["id"]: v["format"] for v in data["channels"].get(key, {}).get("videos", [])}
    except Exception:
        return {}


def status_rows(key, yt=None, known=None):
    """All uploads of one channel with privacy/schedule. Live API, never the cache."""
    name, cid = CHANNELS[key]
    yt = yt or _build_client(key)
    mine = yt.channels().list(part="id", mine=True).execute()["items"][0]["id"]
    if mine != cid:
        raise RuntimeError(f"CHANNEL GATE: token belongs to {mine}, expected {cid} ({name})")
    known = _known_formats(key) if known is None else known
    ids, page = [], None
    uploads = "UU" + cid[2:]
    while True:
        r = yt.playlistItems().list(part="contentDetails", playlistId=uploads,
                                    maxResults=50, pageToken=page).execute()
        ids += [i["contentDetails"]["videoId"] for i in r.get("items", [])]
        page = r.get("nextPageToken")
        if not page:
            break
    rows = []
    for i in range(0, len(ids), 50):
        r = yt.videos().list(part="status,snippet,contentDetails",
                             id=",".join(ids[i:i + 50])).execute()
        for it in r.get("items", []):
            st = it["status"]
            rows.append({
                "title": it["snippet"]["title"],
                "video_id": it["id"],
                "format": classify_format(
                    it["id"], known, _iso_seconds(it["contentDetails"].get("duration"))),
                "privacy": st.get("privacyStatus"),
                "publish_at": st.get("publishAt"),
            })
    return rows


def run_status(key, **kw):
    try:
        return status_rows(key, **kw)
    except Exception as e:  # a token/API failure is data, not a crash
        return {"channel": key, "error": f"{e.__class__.__name__}: {e}"}


def merge_status(path, key, result):
    """Merge one channel's run_status() result into the status file at `path`:
    {pulled_at, channels: {<key>: {"videos": [...]} | {"error": ...}}}. Other
    channels' entries survive; an unreadable file starts fresh. Atomic: the new
    content goes to a temp file in the same folder, then os.replace()."""
    from datetime import datetime
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = None
    if not isinstance(data, dict) or not isinstance(data.get("channels"), dict):
        data = {"channels": {}}
    if isinstance(result, dict) and "error" in result:
        data["channels"][key] = {"error": str(result["error"])}
    else:
        data["channels"][key] = {"videos": list(result)}
    data["pulled_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1)
            f.write("\n")
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return data


def load(refresh=False):
    if not refresh and CACHE.exists():
        try:
            data = json.loads(CACHE.read_text())
            same_channels = {k: v.get("id") for k, v in data.get("channels", {}).items()} == \
                {k: cid for k, (_, cid) in CHANNELS.items()}
            if same_channels and time.time() - data.get("pulled_at", 0) < CACHE_TTL:
                return data, True
        except (json.JSONDecodeError, OSError):
            pass  # corrupt cache is not worth a failure; just re-pull

    data = {"pulled_at": time.time(), "channels": {}}
    for key, (name, cid) in CHANNELS.items():
        data["channels"][key] = {"name": name, "id": cid, "videos": pull(cid)}
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(data, indent=2))
    return data, False


def flatten(data, only=None):
    for key, ch in data["channels"].items():
        if only and key != only:
            continue
        for v in ch["videos"]:
            yield {**v, "channel": ch["name"], "slug": key}


def search(rows, query):
    q = query.lower().strip()
    if ID_RE.match(query):
        return [r for r in rows if r["id"] == query]
    hits = [r for r in rows if q in r["title"].lower()]
    if hits:
        return hits
    # nothing literal -- fall back to closest titles so a half-remembered
    # name still lands somewhere useful instead of returning nothing
    titles = {r["title"]: r for r in rows}
    return [titles[t] for t in difflib.get_close_matches(query, titles, n=5, cutoff=0.3)]


def show(rows, header=None):
    if not rows:
        print("no match")
        return
    if header:
        print(f"\n{header}")
    width = max(len(r["title"]) for r in rows)
    for r in sorted(rows, key=lambda r: (r["channel"], r["format"], r["title"])):
        tag = "SHORT" if r["format"] == "short" else "long "
        print(f"  {r['id']}  {tag}  {r['title']:<{width}}  [{r['channel']}]")


def main():
    p = argparse.ArgumentParser(description="Needs: channels.json (required). Default mode: yt-dlp (requirements.txt), no login.\n--status: the Google API packages in requirements.txt and the channel's OAuth token\n(python3 tools/youtube-uploader.py --setup --channel <slug>).\n\nResolve YouTube titles <-> video IDs for your channels; --status lists every upload's privacy.", formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("query", nargs="?", help="title fragment or 11-char video ID")
    p.add_argument("--channel", help="channel slug from channels.json: " + " | ".join(CHANNELS))
    p.add_argument("--refresh", action="store_true", help="ignore cache")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.add_argument("--status", action="store_true",
                   help="live per-upload privacy/schedule via OAuth (needs --channel)")
    p.add_argument("--out", help="with --status: merge this channel's result into this JSON file")
    a = ytchannels.parse_args_with_id_guard(p)
    if a.out and not a.status:
        sys.exit("--out only works with --status")

    only = None
    if a.channel:
        only = a.channel.lower()
        if only not in CHANNELS:
            sys.exit(f"unknown channel '{a.channel}' -- use: {', '.join(CHANNELS)}")

    if a.status:
        if not only:
            only = ytchannels.default_slug()
        if not only:
            sys.exit("--status needs --channel (" + " | ".join(CHANNELS) + ")")
        out = run_status(only)
        if a.out:
            merge_status(a.out, only, out)
            summary = {"channel": only, "out": a.out}
            summary.update({"error": out["error"]} if isinstance(out, dict) else {"videos": len(out)})
            print(json.dumps(summary))
            return 1 if isinstance(out, dict) else 0
        print(json.dumps(out, indent=2))
        # An error is not "no videos": exit non-zero so a caller checking for a
        # duplicate upload cannot read a failed pull as "nothing there".
        return 1 if isinstance(out, dict) else 0

    data, cached = load(refresh=a.refresh)
    rows = list(flatten(data, only))
    rows = search(rows, a.query) if a.query else rows

    if a.json:
        print(json.dumps(rows, indent=2))
        return

    age = int((time.time() - data["pulled_at"]) / 60)
    show(rows, header=f"{len(rows)} video(s) — pulled {age}m ago"
                      f"{' (cached; --refresh to re-pull)' if cached else ''}")


if __name__ == "__main__":
    ytchannels.run(main)
