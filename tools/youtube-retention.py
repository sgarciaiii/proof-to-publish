#!/usr/bin/env python3
"""youtube-retention.py: where viewers left, and the exact line they left on.

Retention is available from the API (dimension elapsedVideoTimeRatio); it is
not Studio-only. A timestamp alone is hard to act on, so this maps each steep
drop to the caption lines spoken in that window: "viewers left during THIS
sentence."

    python3 tools/youtube-retention.py <video_id>
    python3 tools/youtube-retention.py <video_id> --top 8
    python3 tools/youtube-retention.py <video_id> --srt path/to/final.srt   # local SRT
    python3 tools/youtube-retention.py <video_id> --json
    python3 tools/youtube-retention.py                     # no args = newest long-form, every channel
    python3 tools/youtube-retention.py --channel <slug>    # newest long-form, one channel

No arguments is the common case, so it is the default (`--latest` is the same
thing spelled out). Per channel it picks the newest PUBLIC long-form (over 3:00;
Shorts run up to 3:00) that is at least 3 days old, because Analytics lags about
3 days and a younger video returns an empty curve. One channel refusing (no
token, no data yet) never stops the others.

1. Finds the owning channel from the video itself, then applies the token to
   channel-ID gate. `--channel` is optional; if given it must match the owner.
2. Pulls the 100-point lifetime curve (audienceWatchRatio +
   relativeRetentionPerformance by elapsedVideoTimeRatio) and the video's
   averageViewDuration / averageViewPercentage.
3. Ranks the steepest drops and prints the caption lines inside each window,
   from `--srt` when given, otherwise the channel's own uploaded track
   (standard preferred over auto-generated) via captions.download (force-ssl scope).

STILL STUDIO-ONLY: impressions, CTR, and the new-vs-returning split. The API
returns 400 on impressions and CTR.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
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
BY_ID = {cfg["channel_id"]: slug for slug, cfg in CHANNELS.items()}
creds_from = ytchannels.creds_from


def iso_seconds(iso: str) -> int:
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso)
    if not m:
        raise ValueError(f"unparseable duration {iso!r}")
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def mmss(sec: float) -> str:
    sec = int(sec)
    return f"{sec // 60}:{sec % 60:02d}"


def parse_srt(text: str):
    """[(start_s, end_s, text)] — tolerant of BOM, CRLF, and inline tags."""
    cues = []
    ts = re.compile(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)")
    for block in re.split(r"\n\s*\n", text.lstrip("﻿").replace("\r\n", "\n")):
        lines = [ln for ln in block.strip().split("\n") if ln.strip()]
        for i, ln in enumerate(lines):
            m = ts.search(ln)
            if m:
                g = [int(x) for x in m.groups()]
                start = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000
                end = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000
                # Strip HTML tags AND ASS override tags like {\an8} — the channels'
                # uploaded tracks are karaoke-style burned-caption exports that carry them.
                body = re.sub(r"<[^>]+>|\{\\[^}]*\}", "", " ".join(lines[i + 1:])).strip()
                if body:
                    cues.append((start, end, body))
                break
    return cues


def fetch_captions(yt, video_id: str):
    """(cues, source_label). Prefers your uploaded track over YouTube's auto-generated one:
    the uploaded one is the script as delivered; ASR mishears product names."""
    items = yt.captions().list(part="snippet", videoId=video_id).execute().get("items", [])
    if not items:
        return [], "no caption track on the video"
    items.sort(key=lambda c: (c["snippet"].get("trackKind") == "asr",
                              not c["snippet"].get("language", "").startswith("en")))
    pick = items[0]
    raw = yt.captions().download(id=pick["id"], tfmt="srt").execute()
    text = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw
    kind = pick["snippet"].get("trackKind", "?")
    return parse_srt(text), f"YouTube caption track ({pick['snippet'].get('language')}, {kind})"


def said_in(cues, a: float, b: float):
    """(first_cue_start, joined_text) for every cue overlapping [a, b].
    Joined, not listed: karaoke tracks are 2-3 words per cue, so a cue list reads as
    fragments while the joined window reads as the sentence the viewer heard."""
    hit = [c for c in cues if c[1] > a and c[0] < b]
    if not hit:
        return None, ""
    return hit[0][0], re.sub(r"\s+", " ", " ".join(c[2] for c in hit)).strip()


class Refuse(Exception):
    """A per-video stop (gate, missing token, no data yet). Raised, not sys.exit, so
    --latest across several channels reports every channel instead of dying on the first."""


LONG_FORM_MIN_S = 180   # Shorts run up to 3:00; anything longer is a long-form
DATA_LAG_DAYS = 3       # Analytics lags ~3 days; a younger video returns an empty curve


def latest_long_form(slug: str) -> str:
    """Newest PUBLIC long-form on the channel that is at least DATA_LAG_DAYS old."""
    cfg = CHANNELS[slug]
    if not cfg["token"].exists():
        raise Refuse(f"✗ {slug}: OAuth token not found: {cfg['token']}")
    yt = build("youtube", "v3", credentials=creds_from(cfg["token"]))
    ch = yt.channels().list(part="id,contentDetails", mine=True).execute()["items"][0]
    if ch["id"] != cfg["channel_id"]:
        raise Refuse(f"✗ CHANNEL GATE: token at {cfg['token']} belongs to {ch['id']}, "
                     f"expected {cfg['channel_id']} ({cfg['handle']}). Not reporting.")
    uploads = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=DATA_LAG_DAYS)
    page = None
    while True:  # uploads playlist is newest-first; usually resolves on page 1
        r = yt.playlistItems().list(part="contentDetails", playlistId=uploads,
                                    maxResults=50, pageToken=page).execute()
        ids = [it["contentDetails"]["videoId"] for it in r.get("items", [])]
        vids = {v["id"]: v for v in yt.videos().list(
            part="snippet,contentDetails,status", id=",".join(ids)).execute().get("items", [])} if ids else {}
        for vid_id in ids:  # keep playlist order (newest first)
            v = vids.get(vid_id)
            if not v or v["status"]["privacyStatus"] != "public":
                continue
            if iso_seconds(v["contentDetails"]["duration"]) <= LONG_FORM_MIN_S:
                continue
            pub = dt.datetime.fromisoformat(v["snippet"]["publishedAt"].replace("Z", "+00:00"))
            if pub <= cutoff:
                return vid_id
        page = r.get("nextPageToken")
        if not page:
            raise Refuse(f"✗ {slug}: no public long-form at least {DATA_LAG_DAYS} days old.")


def report(video: str, a) -> dict:
    # Resolve the owner with whichever token exists — videos.list is public data,
    # so any valid token can read the snippet. The GATE comes after, on the owner's token.
    probe = next((cfg["token"] for cfg in CHANNELS.values() if cfg["token"].exists()), None)
    if not probe:
        raise Refuse("✗ no channel OAuth token on this machine (~/.config/<slug>-youtube/token.json)")
    items = build("youtube", "v3", credentials=creds_from(probe)).videos().list(
        part="snippet,contentDetails", id=video).execute().get("items", [])
    if not items:
        raise Refuse(f"✗ video {video} not found (wrong ID, or private to a channel we don't hold).")
    vid = items[0]
    owner = vid["snippet"]["channelId"]
    slug = BY_ID.get(owner)
    if not slug:
        raise Refuse(f"✗ {video} belongs to {owner}, which is none of the channels in channels.json. Not reporting.")
    if a.channel and a.channel != slug:
        raise Refuse(f"✗ CHANNEL GATE: --channel {a.channel} but {video} belongs to "
                 f"{CHANNELS[slug]['handle']} ({owner}). Not reporting.")
    cfg = CHANNELS[slug]
    if not cfg["token"].exists():
        raise Refuse(f"✗ {slug}: OAuth token not found: {cfg['token']}")

    creds = creds_from(cfg["token"])
    yt = build("youtube", "v3", credentials=creds)
    mine = yt.channels().list(part="id", mine=True).execute()["items"][0]["id"]
    if mine != cfg["channel_id"]:
        raise Refuse(f"✗ CHANNEL GATE: token at {cfg['token']} belongs to {mine}, "
                 f"expected {cfg['channel_id']} ({cfg['handle']}). Not reporting.")

    dur = iso_seconds(vid["contentDetails"]["duration"])
    title = vid["snippet"]["title"]
    ya = build("youtubeAnalytics", "v2", credentials=creds)
    today = dt.date.today().isoformat()

    curve = ya.reports().query(
        ids="channel==MINE", startDate="2005-01-01", endDate=today,
        metrics="audienceWatchRatio,relativeRetentionPerformance",
        dimensions="elapsedVideoTimeRatio", filters=f"video=={video}",
    ).execute().get("rows", [])
    summ = ya.reports().query(
        ids="channel==MINE", startDate="2005-01-01", endDate=today,
        metrics="views,averageViewDuration,averageViewPercentage",
        filters=f"video=={video}",
    ).execute().get("rows", [])

    if not curve:
        # YouTube withholds the curve below an undisclosed view threshold. That is
        # "no data yet" — never "retention is zero" and never "the API can't".
        raise Refuse(f"✗ no retention rows for {video} yet — YouTube withholds the curve "
                 f"for low-view or very recent videos. Status: unverified, not zero.")

    pts = [(float(r[0]) * dur, float(r[1]), float(r[2])) for r in curve]  # (t, watch, rel)
    views, avd, avp = (summ[0] if summ else [None, None, None])

    # Drops, with t=0 anchored at 100% so the opening cliff is a ranked window too.
    windows = []
    prev_t, prev_w, prev_rising = 0.0, 1.0, False
    for t, w, _ in pts:
        lost = prev_w - w
        if lost > 0:
            windows.append({
                "start": prev_t, "end": t, "before": prev_w, "after": w,
                "points_lost": lost, "share_of_remaining": lost / prev_w if prev_w else 0.0,
                # A fall right after a rise is usually a rewatch/seek spike resolving,
                # not a real exit. Flag it; don't silently drop or silently trust it.
                "after_spike": prev_rising,
            })
        prev_rising = w > prev_w
        prev_t, prev_w = t, w
    windows.sort(key=lambda x: x["points_lost"], reverse=True)
    top = windows[: a.top]

    if a.srt:
        cues, cue_src = parse_srt(a.srt.read_text()), f"local SRT {a.srt}"
    else:
        from googleapiclient.errors import HttpError  # deferred: --help works before setup
        try:
            cues, cue_src = fetch_captions(yt, video)
        except HttpError as e:
            cues, cue_src = [], f"caption download failed (HTTP {e.resp.status}) — lines unverified"
    for wdw in top:
        first, text = said_in(cues, wdw["start"], wdw["end"])
        wdw["said_from"] = mmss(first) if first is not None else None
        wdw["said"] = text

    def at(frac_or_sec, is_sec=False):
        t = frac_or_sec if is_sec else frac_or_sec * dur
        best = min(pts, key=lambda p: abs(p[0] - t))
        return best

    checkpoints = []
    for label, t, is_sec in (("0:30", 30, True), ("1:00", 60, True), ("25%", 0.25, False),
                             ("50%", 0.50, False), ("75%", 0.75, False), ("end", 1.0, False)):
        if is_sec and t > dur:
            continue
        p = at(t, is_sec)
        checkpoints.append({"label": label, "t": mmss(p[0]), "retention": p[1], "relative": p[2]})

    out = {
        "video": video, "title": title, "channel": cfg["name"], "channel_id": owner,
        "duration": mmss(dur), "views": views,
        "avg_view_duration": mmss(avd) if avd is not None else None,
        "avg_view_percentage": avp, "captions": cue_src,
        "checkpoints": checkpoints,
        "drops": [{**w, "start": mmss(w["start"]), "end": mmss(w["end"])} for w in top],
        "pulled": today,
    }
    if a.json:
        return out

    print(f"\n{'=' * 70}\n{title}\n{cfg['name']} · {video} · {mmss(dur)} · pulled {today}")
    avp_s = f"{avp:.1f}%" if avp is not None else "?"
    print(f"views {views} · avg view {out['avg_view_duration']} ({avp_s})")
    print(f"{'=' * 70}")
    print("\nCHECKPOINTS  (retention = share of starters still watching; "
          "relative = vs. similar-length videos, 0-1)")
    for c in checkpoints:
        print(f"  {c['label']:>5} @ {c['t']:>6}   {c['retention'] * 100:5.1f}%   rel {c['relative']:.2f}")
    print(f"\nSTEEPEST DROPS  (top {len(top)}; lines from {cue_src})")
    for i, w in enumerate(out["drops"], 1):
        flag = "  ⚠ follows a rewatch spike — may not be a real exit" if w["after_spike"] else ""
        print(f"\n  {i}. {w['start']}–{w['end']}   {w['before'] * 100:.1f}% → {w['after'] * 100:.1f}%"
              f"   −{w['points_lost'] * 100:.1f} pts ({w['share_of_remaining'] * 100:.0f}% of those still watching){flag}")
        if not w["said"]:
            print("     (no caption in this window — music, silence, or a visual-only beat)")
        else:
            txt = w["said"] if len(w["said"]) <= 240 else w["said"][:237] + "..."
            print(f"     [{w['said_from']}] \"{txt}\"")
    print("\nImpressions / CTR / new-vs-returning are NOT in the API — Studio or Ask Studio only.")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=NEEDS + "\n\nRetention curve -> the lines viewers left on.", formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video", nargs="?",
                    help="YouTube video ID. Omit it = newest long-form per channel (the normal pull).")
    ap.add_argument("--latest", action="store_true",
                    help=f"Newest public long-form >= {DATA_LAG_DAYS} days old, per channel "
                         "(every channel unless --channel).")
    ap.add_argument("--channel", choices=sorted(CHANNELS) or None,
                    help="With a video ID: must match its owner. With --latest: only this channel.")
    ap.add_argument("--srt", type=Path, help="Local SRT to use instead of the YouTube track.")
    ap.add_argument("--top", type=int, default=5, help="How many drops to report (default 5).")
    ap.add_argument("--json", action="store_true", help="Machine-readable output.")
    a = ap.parse_args()

    if a.video and a.latest:
        ap.error("give a video ID or --latest, not both")
    a.latest = not a.video  # no ID = the normal pull; nothing to remember
    if a.latest and a.srt:
        ap.error("--srt names one file; use it with a video ID, not --latest")

    targets = []  # (label, video_id or None, refusal)
    if a.latest:
        for slug in ([a.channel] if a.channel else sorted(CHANNELS)):
            try:
                targets.append((slug, latest_long_form(slug), None))
            except Refuse as r:
                targets.append((slug, None, str(r)))
    else:
        targets.append((a.video, a.video, None))

    outs, failed = [], 0
    for label, video, refusal in targets:
        if refusal is None:
            try:
                out = report(video, a)
                if out is not None:
                    outs.append(out)
                continue
            except Refuse as r:
                refusal = str(r)
        failed += 1
        print(refusal, file=sys.stderr)

    if a.json:
        print(json.dumps(outs[0] if (outs and not a.latest) else outs, indent=2))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    ytchannels.run(main)
