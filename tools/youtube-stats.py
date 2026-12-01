#!/usr/bin/env python3
"""
youtube-stats.py: pull live channel stats and write a JSON snapshot.

Subscribers, views and video count come from the YouTube Data API. Watch hours
come from the YouTube Analytics API (estimatedMinutesWatched, channel==MINE) over
the Partner Program's rolling 365-day window: `watch_hours` is the whole channel,
`watch_hours_ypp` is long-form only, because Shorts watch time does not count
toward the program bar. Both are proxies; only Studio shows the qualified figure.

    python3 tools/youtube-stats.py [--channel <slug>] [--out path.json]

Default output: out/<slug>-stats.json at the repo root.
"""
import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parent))
import ytchannels  # noqa: E402


def build(*args, **kwargs):
    """googleapiclient's build(), imported on first use so --help works before setup."""
    from googleapiclient.discovery import build as _build
    return _build(*args, **kwargs)

NEEDS = "Needs: the Google API Python packages in requirements.txt, channels.json with this channel's ID,\nand the channel's OAuth token (python3 tools/youtube-uploader.py --setup --channel <slug>); all required."

SUBS_GOAL = 1000
# Partner Program watch-hour bar: 4,000 in 12 months, rising to 8,000 for channels
# not yet in the program from Feb 1, 2027 (YouTube Help, "Changes to the YouTube
# Partner Program"). Check that page; YouTube changes these.
WH_GOAL = 8000 if datetime.now(timezone.utc).date() >= datetime(2027, 2, 1).date() else 4000


def _iso_seconds(d: str) -> int:
    """ISO-8601 duration (PT1H2M3S) → seconds."""
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", d or "")
    h, mi, sec = (int(x or 0) for x in m.groups()) if m else (0, 0, 0)
    return h * 3600 + mi * 60 + sec


def main() -> None:
    ap = argparse.ArgumentParser(description=NEEDS + "\n\nPer-channel YouTube stats -> JSON snapshot.", formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--channel", choices=sorted(ytchannels.channels()) or None,
                    help="channel slug (default: your \"default\")")
    ap.add_argument("--out", type=Path, help="output file (default: out/<slug>-stats.json)")
    a = ap.parse_args()
    cfg = ytchannels.resolve(a.channel)
    slug = cfg["slug"]

    creds = ytchannels.creds_from(cfg["token"])
    yt = build("youtube", "v3", credentials=creds)

    # The gate: Data API numbers are fetched by id=, Analytics numbers by
    # channel==MINE (the token's channel). Without this check they could
    # silently come from two different channels.
    ytchannels.assert_token_channel(yt, cfg)

    item = yt.channels().list(part="statistics,snippet", id=cfg["channel_id"]).execute()["items"][0]
    s, snip = item["statistics"], item["snippet"]
    subs = int(s.get("subscriberCount", 0))
    views = int(s.get("viewCount", 0))
    videos = int(s.get("videoCount", 0))

    ya = None
    try:
        ya = build("youtubeAnalytics", "v2", credentials=creds)
    except Exception as e:  # noqa: BLE001
        print(f"  [analytics] client unavailable: {str(e)[:100]}")

    # The program counts a rolling 365-day window, not lifetime. Videos of 3:00
    # or less are treated as Shorts: duration is the only Shorts signal the API offers.
    since = (datetime.now(timezone.utc) - timedelta(days=365)).strftime("%Y-%m-%d")
    watch_hours = None
    watch_hours_ypp = None
    if ya is not None:
        try:
            rows = ya.reports().query(
                ids="channel==MINE", startDate=since, endDate="2099-01-01",
                metrics="estimatedMinutesWatched",
            ).execute().get("rows") or [[0]]
            watch_hours = round(rows[0][0] / 60, 2)
        except Exception as e:  # noqa: BLE001
            print(f"  [analytics] watch hours unavailable: {str(e)[:100]}")
        try:
            per_video: dict[str, float] = {}
            start = 1
            while True:  # video dimension caps at 200 rows per call; page by startIndex
                page = ya.reports().query(
                    ids="channel==MINE", startDate=since, endDate="2099-01-01",
                    metrics="estimatedMinutesWatched", dimensions="video",
                    sort="-estimatedMinutesWatched", maxResults=200, startIndex=start,
                ).execute().get("rows") or []
                per_video.update({r[0]: r[1] for r in page})
                if len(page) < 200:
                    break
                start += 200
            ids = list(per_video)
            long_form = set()
            for i in range(0, len(ids), 50):
                for v in yt.videos().list(
                    part="contentDetails", id=",".join(ids[i:i + 50]),
                ).execute().get("items", []):
                    if _iso_seconds(v["contentDetails"]["duration"]) > 180:
                        long_form.add(v["id"])
            watch_hours_ypp = round(
                sum(m for vid, m in per_video.items() if vid in long_form) / 60, 2)
        except Exception as e:  # noqa: BLE001
            print(f"  [analytics] long-form (YPP) watch hours unavailable: {str(e)[:100]}")

    # Viewer demographics: % of views by age bracket and gender, lifetime. YouTube
    # hides brackets under a sample threshold, so a MISSING bracket means "too few
    # to report", not zero. Never fill it in as 0.
    demographics = None
    if ya is not None:
        try:
            today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

            def pct(dim: str) -> dict:
                rows = ya.reports().query(
                    ids="channel==MINE", startDate="2005-01-01", endDate=today,
                    metrics="viewerPercentage", dimensions=dim, sort="-viewerPercentage",
                ).execute().get("rows") or []
                return {r[0]: round(r[1], 1) for r in rows}

            demographics = {"age": pct("ageGroup"), "gender": pct("gender")}
        except Exception as e:  # noqa: BLE001
            print(f"  [analytics] demographics unavailable: {str(e)[:100]}")

    data = {
        "channel": snip["title"],
        "handle": cfg["handle"],
        "channel_id": cfg["channel_id"],
        "subscribers": subs,
        "subs_goal": SUBS_GOAL,
        "watch_hours": watch_hours,
        "watch_hours_ypp": watch_hours_ypp,
        "watch_hours_window_start": since,
        "wh_goal": WH_GOAL,
        "total_views": views,
        "video_count": videos,
        "demographics": demographics,
        "as_of": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    }
    out = a.out or ytchannels.SUITE_ROOT / "out" / f"{slug}-stats.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, indent=2))
    print(f"✓ {data['channel']}: {subs} subs · "
          f"{watch_hours if watch_hours is not None else '?'} watch hrs "
          f"(long-form {watch_hours_ypp if watch_hours_ypp is not None else '?'}, since {since}) · "
          f"{views} views · {videos} videos")
    if demographics and demographics.get("age"):
        top = max(demographics["age"], key=demographics["age"].get)
        print(f"  demographics: top bracket {top} {demographics['age'][top]}% · "
              f"male {demographics['gender'].get('male', '?')}%")
    print(f"  → {out}")


if __name__ == "__main__":
    ytchannels.run(main)
