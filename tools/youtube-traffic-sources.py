#!/usr/bin/env python3
"""youtube-traffic-sources.py: where each channel's views actually come from.

Queries the YouTube Analytics API for insightTrafficSourceType x views, per
channel, for two windows (lifetime and trailing N days), and prints a one-line
summary you can paste into notes. Use it instead of quoting a traffic mix from
memory: a remembered mix is usually one video's, not the channel's.

    python3 tools/youtube-traffic-sources.py                 # every channel in channels.json
    python3 tools/youtube-traffic-sources.py --channel <slug>
    python3 tools/youtube-traffic-sources.py --days 90       # different window

Gate: Analytics runs channel==MINE (whoever owns the token), so the token must
belong to the channel being asked about, or nothing is reported for it.

Analytics data lags about 3 days. The trailing window ends on the last day with
data, not today, and the script prints which day that was.
"""
from __future__ import annotations

import argparse
import datetime as dt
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

# API code -> readable label. An UNMAPPED code
# falls through to the raw API string rather than being dropped or bucketed into
# "other": a silently-swallowed source is how a mix stops summing to reality.
LABELS = {
    "SUBSCRIBER": "subscriber/feed",
    "SHORTS": "Shorts feed",
    "NO_LINK_OTHER": "direct",
    "NO_LINK_EMBEDDED": "embedded",
    "YT_SEARCH": "search",
    "EXT_URL": "external",          # ALL off-platform referrers
    "RELATED_VIDEO": "suggested",
    "YT_CHANNEL": "channel pages",
    "PLAYLIST": "playlists",
    "YT_PLAYLIST_PAGE": "playlist pages",
    "NOTIFICATION": "notifications",
    "END_SCREEN": "end screens",
    "YT_OTHER_PAGE": "other YouTube pages",
    "HASHTAGS": "hashtags",
    "SOUND_PAGE": "sound page",
    "VIDEO_REMIXES": "remixes",
    "ANNOTATION": "annotations",
    "CAMPAIGN_CARD": "campaign cards",
    "ADVERTISING": "advertising",
    "PROMOTED": "promoted",
    "LIVE_REDIRECT": "live redirect",
    "IMMERSIVE_LIVE": "immersive live",
    "PRODUCT_PAGE": "product page",
    # The API adds source types without notice; keep the raw-code fallback.
    "SHORTS_CONTENT_LINKS": "Shorts content links",
}


def last_day_with_data(ya) -> str | None:
    """The real end of the usable window. Analytics is batch-processed, so 'today'
    is empty for ~3 days and a window ending today quietly under-reports."""
    rows = ya.reports().query(
        ids="channel==MINE", startDate="2005-01-01", endDate="2099-01-01",
        metrics="views", dimensions="day",
    ).execute().get("rows", [])
    return rows[-1][0] if rows else None


def mix(ya, start: str, end: str):
    """[(label, views, pct)] sorted by views desc, plus the total."""
    rows = ya.reports().query(
        ids="channel==MINE", startDate=start, endDate=end,
        metrics="views", dimensions="insightTrafficSourceType", sort="-views",
    ).execute().get("rows", [])
    total = sum(int(r[1]) for r in rows)
    out = [(LABELS.get(r[0], r[0]), int(r[1]), 100 * int(r[1]) / total if total else 0.0)
           for r in rows if int(r[1]) > 0]
    return out, total


def canonical_line(label: str, rows, total: int, top: int = 6) -> str:
    parts = [f"{lbl} {pct:.1f}%" for lbl, _, pct in rows[:top]]
    return f"{label} = " + " · ".join(parts) + f" ({total:,} views)"


def main() -> None:
    ap = argparse.ArgumentParser(description=NEEDS + "\n\nPer-channel YouTube traffic-source mix.", formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--channel", choices=sorted(CHANNELS) or None,
                    help="One channel; omit for all of them.")
    ap.add_argument("--days", type=int, default=28,
                    help="Trailing window length in days (default 28).")
    a = ap.parse_args()

    slugs = [a.channel] if a.channel else sorted(CHANNELS)
    canon = []

    for slug in slugs:
        cfg = CHANNELS[slug]
        if not cfg["token"].exists():
            print(f"✗ {slug}: OAuth token not found: {cfg['token']}", file=sys.stderr)
            continue
        creds = ytchannels.creds_from(cfg["token"])
        try:
            ytchannels.assert_token_channel(build("youtube", "v3", credentials=creds), cfg)
        except ytchannels.ConfigError as e:
            print(str(e.code), file=sys.stderr)
            continue

        ya = build("youtubeAnalytics", "v2", credentials=creds)
        end = last_day_with_data(ya)
        if not end:
            print(f"✗ {slug}: no analytics rows at all.", file=sys.stderr)
            continue
        start = (dt.date.fromisoformat(end) - dt.timedelta(days=a.days - 1)).isoformat()

        print(f"\n{'='*66}\n{cfg['name']}  ({cfg['handle']})\n"
              f"last day WITH data: {end}\n{'='*66}")

        for wlabel, s, e in (("LIFETIME", "2005-01-01", end),
                             (f"LAST {a.days} DAYS", start, end)):
            rows, total = mix(ya, s, e)
            print(f"\n-- {wlabel}  [{s} .. {e}] --")
            if not rows:
                print("   (no rows)")
                continue
            print(f"   {'source':22} {'views':>9} {'share':>7}")
            for lbl, v, pct in rows:
                print(f"   {lbl:22} {v:9,} {pct:6.1f}%")
            print(f"   {'TOTAL':22} {total:9,}")
            if wlabel == "LIFETIME":
                canon.append(canonical_line(f"{cfg['name']} lifetime", rows, total))
            else:
                shorts = next((p for l, _, p in rows if l == "Shorts feed"), None)
                if shorts is not None:
                    canon[-1] += f"; {a.days}-day Shorts {shorts:.1f}%"

    if canon:
        today = dt.date.today().isoformat()
        print(f"\n{'='*66}\nPASTE-READY SUMMARY\n{'='*66}")
        print(f"**Measured traffic mix (YouTube Analytics API, "
              f"{today}):** " + ". ".join(canon) + ".")
        print("\nNote: `external` is ALL off-platform referrers, not any single site.")


if __name__ == "__main__":
    ytchannels.run(main)
