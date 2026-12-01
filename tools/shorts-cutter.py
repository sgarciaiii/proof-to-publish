#!/usr/bin/env python3
"""
shorts-cutter: cut a YouTube Short (1080x1920) from a long-form video or audio.

Needs: ffmpeg + ffprobe (required; ffmpeg must be built with libass for burned captions, which the
standard Homebrew and most Linux builds are). fc-match from fontconfig (optional; used only to say
which font the caption face resolves to).

Three reframe modes (the /shorts-cutter skill decides which by source type):
  letterbox    talking-head 16:9 video. Scaled to 1080 wide, centered in a 9:16 frame on a dark
               base, captions burned into the bottom black bar.
  fill         stills / Ken Burns clips. Scale-to-cover 1080x1920 (overflow cropped), captions
               overlaid in the lower third.
  passthrough  a source that is ALREADY 9:16 (e.g. a motion-graphics composition re-rendered
               vertical). Only burns captions / muxes audio.

Motion graphics are NOT cropped here: re-render them at 1080x1920 from source, then pass them
back through `passthrough`.

Captions: optional SRT -> ASS karaoke (word-at-a-time highlight), PlayResY 1920, one highlight colour
on a base colour, over a semi-opaque dark box. Colours come from --highlight/--base/--bg or the
config's "brand" block (put your channel's colours in its profile and pass them in); the defaults
are neutral and belong to no channel.

Audio: never uses ffmpeg's bare AAC default (it can render near-silent). Cut+re-encode paths pass
an explicit -b:a 192k; mux-only paths copy the stream. Every render is checked with an ffprobe
audio-bitrate read (>100 kbps) at the end.

Usage, single clip:
  python3 tools/shorts-cutter.py SOURCE --mode letterbox \
      --start 0:35 --end 1:12 --out shorts/01-hook.mp4 --srt subtitles.srt \
      --highlight FFC83D --base FFFFFF --bg 101014

Usage, batch from a JSON config (list of clips, same keys as the CLI flags):
  python3 tools/shorts-cutter.py --config shorts/plan.json

  plan.json:
  {
    "source": "exports/video.mp4",
    "srt": "subtitles.srt",
    "out_dir": "shorts",
    "brand": {"highlight": "FFC83D", "base": "FFFFFF", "bg": "101014"},
    "clips": [
      {"name": "01-hook", "mode": "letterbox", "start": "0:35", "end": "1:12"},
      {"name": "02-still", "mode": "fill", "start": "3:04", "end": "3:40"}
    ]
  }

  An explicitly passed --highlight/--base/--bg WINS over the "brand" block and prints a loud
  OVERRIDES notice; omit them and the JSON stands. A Short in the wrong channel's colours is a
  mix-up a viewer notices, so the override is never silent.

Optional:
  --keep-segs '[[35.1,57.9],[89.0,108.9]]'  filler-cut remap: the SRT is on the ORIGINAL timeline,
        the media on the filler-CUT timeline. Maps SRT word times onto the cut media. Omit when
        SRT and media share a timeline.
  --font "<name>"   caption face (default: a heavy static face per platform; see DEFAULT_FONT)
  --dry-run         print the ffmpeg command(s), render nothing
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# ── Caption defaults (neutral: belong to no channel) ─────────────────────────────
# Pass your channel's colours with --highlight/--base/--bg or a config "brand" block.
DEFAULT_HIGHLIGHT = "FFC83D"   # the karaoke highlight word
DEFAULT_BASE = "FFFFFF"        # the rest of the caption line
DEFAULT_BG = "101014"          # letterbox bars + caption box

# Caption face. RULES:
#  - It must be a real STATIC heavy face. A variable font (e.g. "Montserrat[wght].ttf") gives libass
#    only its Regular instance; libass does not drive the wght axis, so Bold=-1 produces a weak
#    synthetic bold and the captions ship thin and easy to miss.
#  - A font that is not installed system-wide falls back SILENTLY (often to Verdana).
#  - Before changing it, run `fc-match "<name>"` and confirm it returns the heavy face you meant.
# Defaults: "Avenir Black" ships with macOS; "DejaVu Sans" (its static Bold) is on most Linux systems.
DEFAULT_FONT = "Avenir Black" if sys.platform == "darwin" else "DejaVu Sans"

# Caption size. Captions on a phone need to be loud: 108 px at 1080 wide.
# generate_ass DERIVES its per-line character budget from this; never hardcode a line budget
# anywhere, or the libass stacked-bar wrap bug (below) returns.
DEFAULT_FONTSIZE = 108
CAPTION_MARGIN_LR_BASE = 80   # the margin the 20-chars@76px budget was calibrated at
CAPTION_MARGIN_LR = 56        # tightened with the bigger font to buy line width

# Caption vertical margin per mode (ASS MarginV, px from the bottom edge).
# 400 for every mode: YouTube's Shorts overlay (handle + Subscribe, then title, then the
# related-video pill) owns the bottom ~17-20% of the frame (y > ~1536 of 1920). At a MarginV of
# 200-260 the caption sits UNDER it and the burned words are printed over by the handle. 400 puts
# the caption box bottom at ~1528, above that zone and still inside the letterbox bar (the 16:9
# video spans y 656-1264). Check any change with `verify-media.py <short>.mp4 --phone` (it shades
# the zones: top 14% / bottom 20% / right 12%).
CAPTION_MARGINV = {"letterbox": 400, "fill": 400, "passthrough": 400}


# ── Time parsing ────────────────────────────────────────────────────────────────
def parse_time(t):
    """Accept SS(.mmm), MM:SS(.mmm), or HH:MM:SS(.mmm). Return float seconds."""
    if t is None:
        return None
    t = str(t).strip()
    parts = t.split(":")
    parts = [float(p) for p in parts]
    if len(parts) == 1:
        return parts[0]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    if len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    raise ValueError(f"Unrecognized timestamp: {t}")


# ── SRT parsing ─────────────────────────────────────────────────────────────────
def srt_to_seconds(ts):
    h, m, rest = ts.split(":")
    s, ms = rest.split(",")
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


def parse_srt(path):
    with open(path, encoding="utf-8") as f:
        content = f.read()
    pattern = (
        r"(\d+)\s*\n(\d{2}:\d{2}:\d{2},\d{3})\s*-->\s*"
        r"(\d{2}:\d{2}:\d{2},\d{3})\s*\n(.+?)(?=\n\s*\n|\Z)"
    )
    segments = []
    for mobj in re.finditer(pattern, content, re.DOTALL):
        segments.append({
            "idx": int(mobj.group(1)),
            "start": srt_to_seconds(mobj.group(2)),
            "end": srt_to_seconds(mobj.group(3)),
            "text": " ".join(mobj.group(4).split()),
        })
    return segments


# ── Optional filler-cut remap (original SRT timeline -> cut media timeline) ──────
def make_remapper(keep_segs):
    """keep_segs: list of [start,end] kept ranges on the ORIGINAL timeline.
    Returns a fn mapping an original timestamp to its position in the cut media,
    or None if the timestamp fell inside a removed range."""
    if not keep_segs:
        return lambda t: t  # identity: SRT and media share a timeline
    def remap(orig_t):
        offset = 0.0
        for seg_start, seg_end in keep_segs:
            if orig_t < seg_start:
                return None
            if orig_t <= seg_end:
                return offset + (orig_t - seg_start)
            offset += seg_end - seg_start
        return None
    return remap


def words_in_range(segments, start, end, remap):
    """SRT segments whose ORIGINAL time falls in [start,end], remapped to media time
    and rebased so the clip begins at 0."""
    out = []
    base = remap(start)
    if base is None:
        base = 0.0
    for seg in segments:
        if seg["start"] >= start and seg["end"] <= end:
            ms, me = remap(seg["start"]), remap(seg["end"])
            if ms is None or me is None:
                continue
            # SPLIT THE CUE INTO WORDS. generate_ass() highlights one entry at a
            # time, and most SRT exporters write PHRASE-level cues; one entry per
            # cue would highlight a whole line at once (no word-at-a-time motion).
            # Split on whitespace and share the cue's span across the words by
            # character length (longer words hold longer). A cue that already
            # holds one word is unchanged, so a word-level SRT passes through exactly.
            toks = seg["text"].split()
            if not toks:
                continue
            span = max(0.001, me - ms)
            total = sum(len(t) for t in toks) or len(toks)
            acc = 0.0
            for t in toks:
                frac = (len(t) / total) if total else (1.0 / len(toks))
                ws = ms + acc * span
                acc += frac
                we = ms + acc * span
                out.append({"text": t, "start": ws - base, "end": we - base})
    return out


# ── ASS caption generation (word-at-a-time karaoke highlight) ────────────────────
def fmt_ass_time(seconds):
    seconds = max(0.0, seconds)
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    cs = int((seconds % 1) * 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def ass_colour(hex_rgb):
    """#RRGGBB -> ASS &HAABBGGRR (opaque). ASS is BGR, alpha 00 = opaque."""
    hex_rgb = hex_rgb.lstrip("#").upper()
    r, g, b = hex_rgb[0:2], hex_rgb[2:4], hex_rgb[4:6]
    return f"&H00{b}{g}{r}"


def generate_ass(words, font, highlight, base, bg, margin_v, fontsize=DEFAULT_FONTSIZE):
    hi = ass_colour(highlight) + "&"    # inline \c override, ASS BGR (not raw RGB)
    primary = ass_colour(base)          # normal words
    box = f"&H80{bg[4:6]}{bg[2:4]}{bg[0:2]}".upper()  # semi-opaque dark box
    header = f"""[Script Info]
Title: Short
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,{font},{fontsize},{primary},{primary},&H00000000,{box},-1,0,0,0,100,100,0,0,3,8,0,2,{CAPTION_MARGIN_LR},{CAPTION_MARGIN_LR},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    # Group words into caption lines by CHARACTER budget, not word count.
    # A long 5-word group overflows the line and libass WRAPS it into two
    # stacked caption bars, which reads as ghost text behind the captions.
    #
    # The budget is DERIVED from fontsize, never hardcoded: the calibrated pair
    # is ~20 chars @76px bold inside MarginL/R 80. Raising the font without
    # shrinking the budget re-creates that exact wrap bug, so the two scale together.
    MAX_LINE_CHARS = max(8, round(20 * (76.0 / fontsize) * (CAPTION_MARGIN_LR_BASE / CAPTION_MARGIN_LR)))
    groups, cur, cur_len = [], [], 0
    for w in words:
        wlen = len(w["text"].strip())
        if cur and cur_len + 1 + wlen > MAX_LINE_CHARS:
            groups.append(cur)
            cur, cur_len = [], 0
        cur.append(w)
        cur_len += (1 if cur_len else 0) + wlen
        # Strip closing quotes first: `now."` ends a sentence too, and without
        # this its line never breaks and the bar holds through the next pause.
        if w["text"].rstrip().rstrip("\"'”’").endswith((".", "?", "!", ",")):
            groups.append(cur)
            cur, cur_len = [], 0
    if cur:
        groups.append(cur)

    events = []
    # Enforce strictly non-overlapping event windows. Whisper word timings can
    # overlap (word N's end > word N+1's start); libass then renders BOTH events
    # and stacks the lines: the same "ghost text behind the captions" defect. Within a group each word event
    # runs until the next word starts (no flicker gaps); a group's last event is
    # clamped to the next group's first start so two lines never coexist.
    flat = [w for g in groups for w in g]
    for k in range(len(flat) - 1):
        nxt = flat[k + 1]["start"]
        if flat[k]["end"] > nxt:
            flat[k]["end"] = nxt

    for gi, group in enumerate(groups):
        if not group:
            continue
        # One event per word so the current word highlights in place.
        for i, word in enumerate(group):
            ws = word["start"]
            # Hold the line through intra-group gaps: run to the next word's start.
            we = group[i + 1]["start"] if i + 1 < len(group) else word["end"]
            if we <= ws:
                we = ws + 0.04
            if we < 0:
                continue
            parts = []
            for j, w in enumerate(group):
                if j == i:
                    parts.append("{\\c" + hi + "\\b1}" + w["text"] + "{\\c" + primary + "&\\b1}")
                else:
                    parts.append(w["text"])
            line = " ".join(parts)
            events.append(
                f"Dialogue: 0,{fmt_ass_time(ws)},{fmt_ass_time(we)},Caption,,0,0,0,,{line}"
            )
    return header + "\n".join(events) + "\n"


# ── ffmpeg render ────────────────────────────────────────────────────────────────
def video_filter(mode, ass_path, bg):
    ass = f",ass='{ass_path}'" if ass_path else ""
    if mode == "letterbox":
        # 16:9 (or any) scaled to 1080 wide, centered on a dark 9:16 canvas.
        # Captions land in the bottom bar (see CAPTION_MARGINV).
        # setsar=1 is load-bearing: scale=1080:-2 on a 16:9 source lands SAR
        # 1216:1215, which verify-media flags and which breaks concat against
        # square-pixel renders. Cheap to force here, painful later.
        return (
            f"[0:v]scale=1080:-2,setsar=1,"
            f"pad=1080:1920:0:(1920-ih)/2:color=0x{bg}{ass}[v]"
        )
    if mode == "fill":
        # Scale-to-cover the 9:16 frame, crop the overflow (stills / Ken Burns).
        return (
            f"[0:v]scale=1080:1920:force_original_aspect_ratio=increase,"
            f"crop=1080:1920,setsar=1{ass}[v]"
        )
    if mode == "passthrough":
        # Already vertical: normalize to exact 1080x1920, burn captions.
        return f"[0:v]scale=1080:1920,setsar=1{ass}[v]"
    raise ValueError(f"Unknown mode: {mode}")


def build_cmd(source, start, end, mode, ass_path, out, bg, audio_source=None):
    dur = None if (start is None or end is None) else (end - start)
    cmd = ["ffmpeg", "-y"]
    if start is not None:
        cmd += ["-ss", f"{start:.3f}"]
    if dur is not None:
        cmd += ["-t", f"{dur:.3f}"]
    cmd += ["-i", source]

    have_sep_audio = audio_source is not None
    if have_sep_audio:
        cmd += ["-i", audio_source]

    cmd += ["-filter_complex", video_filter(mode, ass_path, bg), "-map", "[v]"]

    if have_sep_audio:
        cmd += ["-map", "1:a:0", "-c:a", "copy"]  # pre-made audio: copy, never re-encode
    else:
        cmd += ["-map", "0:a:0?", "-c:a", "aac", "-b:a", "192k"]  # explicit bitrate, never bare aac

    cmd += ["-c:v", "libx264", "-crf", "18", "-preset", "fast",
            "-pix_fmt", "yuv420p", "-r", "30", "-shortest", out]
    return cmd


def media_duration(path):
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
             "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip()
        return float(out)
    except Exception:
        return 0.0


def audio_bitrate(path):
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "quiet", "-select_streams", "a:0",
             "-show_entries", "stream=bit_rate", "-of", "csv=p=0", path],
            capture_output=True, text=True,
        ).stdout.strip()
        return int(out) if out.isdigit() else None
    except Exception:
        return None


# ── Clip driver ──────────────────────────────────────────────────────────────────
def process_clip(clip, defaults, segments, remap, dry_run):
    name = clip["name"]
    mode = clip.get("mode", "letterbox")
    source = clip.get("source", defaults["source"])
    out_dir = Path(clip.get("out_dir", defaults["out_dir"]))
    out_dir.mkdir(parents=True, exist_ok=True)
    out = clip.get("out") or str(out_dir / f"{name}.mp4")  # `or`: single-clip mode passes out=None
    audio_source = clip.get("audio")  # optional separate pre-made audio (passthrough)

    start = parse_time(clip.get("start"))
    end = parse_time(clip.get("end"))
    brand = defaults["brand"]

    print(f"\n{'='*54}\nShort: {name}  [{mode}]  {clip.get('start','?')} → {clip.get('end','?')}\n{'='*54}")

    # Captions
    ass_path = None
    if segments is not None:
        # Whole-clip mode (no --start/--end) captions the full media duration.
        # Silently skipping captions when the bounds are omitted ships caption-less Shorts.
        cs = start if start is not None else 0.0
        ce = end if end is not None else media_duration(source)
        words = words_in_range(segments, cs, ce, remap)
        print(f"  Caption words in range: {len(words)}")
        if words:
            ass_content = generate_ass(
                words, defaults["font"], brand["highlight"],
                brand["base"], brand["bg"], CAPTION_MARGINV.get(mode, 400),
                defaults.get("fontsize", DEFAULT_FONTSIZE),
            )
            # ffmpeg's ass= filter can't parse apostrophes/special chars in the
            # path (a folder like "Sam's Videos" breaks libass, and the
            # filtergraph double-escaping trick doesn't survive it), so render
            # from a clean temp path.
            fd, ass_path = tempfile.mkstemp(suffix=".ass", prefix="shorts_cap_")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(ass_content)
            # Keep a readable copy for debugging, but NEVER as a subtitle file
            # that shares the .mp4's BASENAME anywhere nearby. Players auto-load
            # a same-named subtitle and draw it ON TOP of the burned captions
            # (doubled text). A subfolder is NOT enough: mpv-based players
            # fuzzy-match on basename across neighbouring folders. The fix is
            # the EXTENSION: .txt, which no player auto-loads. (YouTube is
            # unaffected either way: an upload sends pixels, never sidecars.)
            cap_dir = out_dir / "_captions"
            try:
                cap_dir.mkdir(parents=True, exist_ok=True)
                dbg = cap_dir / f"{name}.burned-debug.txt"
                with open(dbg, "w", encoding="utf-8") as f:
                    f.write(ass_content)
                print(f"  Captions (debug, .txt so no player auto-loads it): {dbg}")
            except OSError:
                print("  Captions: (debug copy skipped)")
        else:
            print("  ⚠ No SRT words fell in this range: rendering without captions.")

    cmd = build_cmd(source, start, end, mode, ass_path, out, brand["bg"], audio_source)
    print("  ffmpeg: " + " ".join(cmd))
    if dry_run:
        if ass_path and os.path.exists(ass_path):
            os.unlink(ass_path)
        return {"name": name, "out": out, "dry_run": True}

    res = subprocess.run(cmd, capture_output=True, text=True)
    if ass_path and os.path.exists(ass_path):
        os.unlink(ass_path)
    if res.returncode != 0:
        print(f"  ✗ FAILED\n{res.stderr[-1500:]}")
        return {"name": name, "out": out, "ok": False, "error": res.stderr[-400:]}

    if not os.path.exists(out):
        print(f"  ✗ FAILED: {out} not created")
        return {"name": name, "out": out, "ok": False}

    size_mb = os.path.getsize(out) / (1024 * 1024)
    br = audio_bitrate(out)
    ok_audio = br is not None and br > 100000
    flag = "✓" if ok_audio else "⚠ AUDIO"
    print(f"  {flag} {out} ({size_mb:.1f} MB, audio {br or 'none'} bps)")
    if not ok_audio:
        print("  ⚠ Audio bitrate under 100 kbps or missing: check before upload.")
    return {"name": name, "out": out, "ok": True, "audio_bps": br, "audio_ok": ok_audio}


def main():
    ap = argparse.ArgumentParser(description='Needs: ffmpeg + ffprobe built with libass (required, for burned captions); fc-match from\nfontconfig (optional, names the resolved caption font). Standard library only.\n\nCut YouTube Shorts (1080x1920) from long-form.', formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", nargs="?", help="Source video or audio (single-clip mode)")
    ap.add_argument("--config", help="Batch JSON config (overrides single-clip flags)")
    ap.add_argument("--mode", choices=["letterbox", "fill", "passthrough"], default="letterbox")
    ap.add_argument("--start")
    ap.add_argument("--end")
    ap.add_argument("--out")
    ap.add_argument("--out-dir", default="shorts")
    ap.add_argument("--name", default="short")
    ap.add_argument("--srt", help="SRT for burned captions (optional)")
    ap.add_argument("--audio", help="Separate pre-made audio to mux (passthrough)")
    ap.add_argument("--keep-segs", help="JSON [[s,e],...] filler-cut remap (optional)")
    ap.add_argument("--font", default=DEFAULT_FONT,
                    help=f"Caption face (default {DEFAULT_FONT!r}); must be a static heavy face, check with fc-match")
    ap.add_argument("--fontsize", type=int, default=DEFAULT_FONTSIZE,
                    help=f"Caption font size (default {DEFAULT_FONTSIZE}); the per-line "
                         "character budget scales with it automatically.")
    # default=None is load-bearing: it makes "explicitly passed" distinguishable
    # from "left alone", which is what lets --config mode honour the flag instead
    # of dropping it. With argparse defaults here, any "CLI wins" rule would let
    # the DEFAULT clobber a correct JSON brand block, worse than the bug.
    ap.add_argument("--highlight", default=None,
                    help=f"Karaoke highlight colour, hex no # (default {DEFAULT_HIGHLIGHT}). "
                         "Wins over a --config brand block.")
    ap.add_argument("--base", default=None,
                    help=f"Caption body colour, hex no # (default {DEFAULT_BASE}). "
                         "Wins over a --config brand block.")
    ap.add_argument("--bg", default=None,
                    help=f"Letterbox/caption-box colour, hex no # (default {DEFAULT_BG}). "
                         "Wins over a --config brand block.")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if args.config:
        with open(args.config, encoding="utf-8") as f:
            cfg = json.load(f)
        brand = {"highlight": DEFAULT_HIGHLIGHT, "base": DEFAULT_BASE, "bg": DEFAULT_BG}
        brand.update(cfg.get("brand", {}))
        # An explicitly passed CLI colour WINS over the JSON, and says so. If
        # these flags were silently dropped in --config mode, a Short would
        # render in the wrong colours with the right flag on the command line;
        # the SILENCE is the defect, so every override that changes something
        # is announced.
        for _flag, _val in (("highlight", args.highlight),
                            ("base", args.base),
                            ("bg", args.bg)):
            if _val is None:
                continue
            if _val != brand[_flag]:
                print(f"  \u26a0 --{_flag} {_val} OVERRIDES --config brand.{_flag} "
                      f"({brand[_flag]})")
            brand[_flag] = _val
        defaults = {
            "source": cfg.get("source"),
            "out_dir": cfg.get("out_dir", "shorts"),
            "font": cfg.get("font", DEFAULT_FONT),
            "fontsize": cfg.get("fontsize", DEFAULT_FONTSIZE),
            "brand": brand,
        }
        srt_path = cfg.get("srt")
        keep_segs = cfg.get("keep_segs")
        clips = cfg["clips"]
    else:
        if not args.source:
            ap.error("SOURCE is required in single-clip mode (or pass --config).")
        if not shutil.which("ffmpeg") and not args.dry_run:
            sys.exit("ffmpeg is required (with libass for captions).")
        defaults = {
            "source": args.source,
            "out_dir": args.out_dir,
            "font": args.font,
            "fontsize": args.fontsize,
            "brand": {"highlight": args.highlight or DEFAULT_HIGHLIGHT,
                      "base": args.base or DEFAULT_BASE,
                      "bg": args.bg or DEFAULT_BG},
        }
        srt_path = args.srt
        keep_segs = json.loads(args.keep_segs) if args.keep_segs else None
        clips = [{
            "name": args.name, "mode": args.mode, "start": args.start,
            "end": args.end, "out": args.out, "audio": args.audio,
        }]

    if shutil.which("fc-match"):
        fm = subprocess.run(["fc-match", defaults["font"]], capture_output=True, text=True).stdout.strip()
        if fm:
            print(f"Caption font {defaults['font']!r} resolves to: {fm}  (must be a heavy face, not a fallback)")

    segments = parse_srt(srt_path) if srt_path else None
    if segments is not None:
        print(f"Parsed SRT: {len(segments)} segments from {srt_path}")
    remap = make_remapper(keep_segs)

    results = [process_clip(c, defaults, segments, remap, args.dry_run) for c in clips]

    print(f"\n{'='*54}\nDONE: {len(results)} clip(s)")
    for r in results:
        if r.get("dry_run"):
            print(f"  [dry-run] {r['name']} → {r['out']}")
        elif r.get("ok"):
            warn = "" if r.get("audio_ok") else "  ⚠ CHECK AUDIO"
            print(f"  ✓ {r['name']} → {r['out']}{warn}")
        else:
            print(f"  ✗ {r['name']}: {r.get('error','failed')}")
    print("Hand finished MP4s to /youtube-publish for upload + pin + schedule.")


if __name__ == "__main__":
    main()
