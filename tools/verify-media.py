#!/usr/bin/env python3
"""
verify-media.py: turn a rendered media file into things an AI assistant (or a tired human) can
actually perceive, so "it rendered" stops standing in for "it is right".

Needs: ffmpeg + ffprobe (required). For the transcript (on by default), ONE of:
  - the faster-whisper Python package (in requirements-video.txt). The default model, large-v3, is
    about a 3 GB download the first time it is used (into the Hugging Face cache); --model picks
    another one
  - Node's npx, which runs `npx hyperframes transcribe` (downloads the HyperFrames CLI and a whisper
    model on first use)
Without either, the transcript is UNVERIFIED and the run exits 3, never 0 (pass --transcriber none to
skip it on purpose).

WHY
An assistant cannot see video or hear audio, so every "verification" is really a CONVERSION: artifact
into text or images. When the conversion is skipped, the fallback is a proxy (ffprobe dims, exit code 0,
a tool's own "(added)" printout, an auto-generated SRT). Those proxies pass no matter what is wrong.

    A check that cannot return a surprising answer is a ritual, not a check.

Everything here can CONTRADICT the operator:
  - contact sheet  -> the whole duration, not one lucky frame (catches a crop that bisects a lower third)
  - transcript     -> what the audio ACTUALLY says (an edit can delete the very words a caption file
                      still claims are there)
  - silence map    -> real gaps, in seconds (a "breath before the call to action" you designed at
                      1.6 s may measure 1.3 s)
  - sidecar check  -> a foo.ass/.srt beside foo.mp4 makes players draw captions twice over burned ones
  - phone sheet    -> the same frames at 360 px wide, i.e. what a phone feed shows (--phone)
Failures are LOUD (non-zero exit). A skipped check is reported as SKIPPED, never as a pass.

EXIT CODES
  0  every check ran and passed (warnings may still be printed: read them)
  1  a media check failed (dimensions, audio, sidecar, contact sheet)
  2  bad usage, missing file, or ffmpeg/ffprobe not on PATH
  3  media checks passed but the transcript was asked for and NOT produced (transcriber missing or it
     errored): the audio is UNVERIFIED. --transcriber none (or --no-transcribe) skips it on purpose
     and does not exit 3.

Usage:
    python3 tools/verify-media.py <file.mp4> [--expect 1080x1920] [--frames 12]
                                  [--at 3.2,41,118.5] [--phone]
                                  [--transcriber auto|faster-whisper|hyperframes|none]
                                  [--model large-v3] [--outdir DIR]

  --at     sample THESE seconds instead of an even spread: the must-read moments (number reveals,
           terminal lines the voiceover names, calls to action, text swaps). On a long-form an even
           12-frame spread lands one frame every ~50s and misses all of them.
  --phone  also write phone-sheet.png at 360 px wide. Portrait files get the Shorts UI zones shaded
           (top 14% / bottom 20% / right 12%; the bottom zone matches YouTube's Shorts overlay of
           handle, Subscribe, title and related-video pill). Report-only: it never fails the run.
           A frame can pass the 1080p contact sheet and still be unreadable in the hand: a label
           over a small element can be ~4 physical pixels on a phone.
  --model  whisper model for the transcript. Default large-v3: small English models fail SILENTLY on
           real voiceover (a handful of words for a 17 s clip, one word spanning 15 s), which reads
           like a clean transcript of a quiet clip.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

NEEDS = ("Needs: ffmpeg + ffprobe (required). Transcript (on by default): the faster-whisper package\n"
         "(requirements-video.txt; default model large-v3 is about a 3 GB download on first use) or Node's npx\n"
         "(npx hyperframes transcribe). Without one the run exits 3 unless you pass --transcriber none.")
EXIT_CODES = ("exit codes:\n"
              "  0  every check passed (read any warnings)\n"
              "  1  a media check failed (dimensions, audio, sidecar, contact sheet)\n"
              "  2  bad usage, missing file, or ffmpeg/ffprobe not on PATH\n"
              "  3  media checks passed but the transcript was asked for and not produced (audio UNVERIFIED);\n"
              "     --transcriber none skips it on purpose and does not exit 3")

BOLD, DIM, RED, YEL, GRN, RST = "\033[1m", "\033[2m", "\033[31m", "\033[33m", "\033[32m", "\033[0m"


def run(cmd, **kw):
    """Run a command. Paths go through argv (list form) so apostrophes and dashes in folder names
    can never break quoting."""
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def probe(path, stream, entries):
    r = run(["ffprobe", "-v", "quiet", "-select_streams", stream,
             "-show_entries", entries, "-of", "csv=p=0", path])
    # Some files make ffprobe's CSV end each line with a stray comma ("1920,1080," / "1:1,").
    # Unstripped, that raises a false "SAR is 1:1, not 1:1" warning and falsely fails --expect.
    return "\n".join(line.rstrip(",") for line in r.stdout.strip().splitlines())


def section(title, note=""):
    print(f"\n{BOLD}-- {title}{RST}" + (f" {DIM}{note}{RST}" if note else ""))


def have_faster_whisper():
    try:
        import faster_whisper  # noqa: F401
        return True
    except ImportError:
        return False


def hf_model_cached(model_name):
    """True/False when we can tell whether faster-whisper's weights for model_name are already in the
    Hugging Face cache, None when we can't (a custom repo or local path)."""
    if os.path.isdir(model_name):
        return True
    repo = model_name if "/" in model_name else f"Systran/faster-whisper-{model_name}"
    hub = (os.environ.get("HF_HUB_CACHE")
           or os.path.join(os.environ.get("HF_HOME") or os.path.expanduser("~/.cache/huggingface"), "hub"))
    snap = os.path.join(hub, "models--" + repo.replace("/", "--"), "snapshots")
    if not os.path.isdir(snap):
        return False
    return any(os.path.isfile(os.path.join(snap, d, "model.bin")) for d in os.listdir(snap))


def decode_16k_mono(path):
    """Decode the audio to 16 kHz mono float32 with ffmpeg and return a numpy array.

    faster-whisper takes the samples directly, so its own PyAV file-open path is never used (some
    faster-whisper / PyAV version pairs fail there with "open() got an unexpected keyword argument
    'metadata_errors'")."""
    import numpy as np

    r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", path, "-vn", "-ac", "1", "-ar", "16000",
                        "-f", "f32le", "-acodec", "pcm_f32le", "-"], capture_output=True)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg could not decode the audio: " + r.stderr.decode(errors="replace").strip()[:200])
    samples = np.frombuffer(r.stdout, dtype=np.float32)
    if samples.size == 0:
        raise RuntimeError("ffmpeg decoded no audio samples")
    return samples


def transcribe_faster_whisper(path, outdir, model_name):
    """Word-level transcript via faster-whisper. Writes outdir/transcript.json as
    [{"text","start","end"}] and returns that list."""
    from faster_whisper import WhisperModel

    if hf_model_cached(model_name) is False:
        print(f"  {YEL}first use of whisper model '{model_name}': downloading it now"
              + (" (about 3 GB; pass --model small for a ~0.5 GB one, which is weaker on real voiceover)"
                 if model_name == "large-v3" else "") + f"{RST}", flush=True)
    samples = decode_16k_mono(path)
    model = WhisperModel(model_name, device="auto", compute_type="auto")
    segments, _info = model.transcribe(samples, word_timestamps=True)
    words = []
    for seg in segments:
        for w in (seg.words or []):
            words.append({"text": w.word.strip(), "start": round(w.start, 3), "end": round(w.end, 3)})
    with open(os.path.join(outdir, "transcript.json"), "w", encoding="utf-8") as f:
        json.dump(words, f, indent=1)
    return words


def transcribe_hyperframes(path, outdir, model_name):
    """Word-level transcript via `npx hyperframes transcribe`. -d pins where transcript.json lands."""
    r = run(["npx", "--yes", "hyperframes", "transcribe", path,
             "--model", model_name, "-d", outdir], cwd=outdir)
    tj = os.path.join(outdir, "transcript.json")
    if not os.path.isfile(tj):
        raise RuntimeError("no transcript.json" + (f": {r.stderr.strip()[:200]}" if r.stderr.strip() else ""))
    with open(tj, encoding="utf-8") as f:
        return json.load(f)


def main():
    ap = argparse.ArgumentParser(
        description=NEEDS + "\n\nVerify rendered media by making it perceivable: specs, contact sheet, silence map,\n"
                    "sidecar check and a transcript.",
        epilog=EXIT_CODES, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--expect", help="Assert dimensions, e.g. 1080x1920 (Shorts) or 1920x1080 (long-form)")
    ap.add_argument("--frames", type=int, default=12, help="Frames in the contact sheet (default 12)")
    ap.add_argument("--at", help="Comma-separated seconds to sample instead of an even spread (the must-read moments)")
    ap.add_argument("--phone", action="store_true",
                    help="Also write a 360px-wide phone sheet; portrait files get the Shorts UI zones shaded")
    ap.add_argument("--transcriber", choices=["auto", "faster-whisper", "hyperframes", "none"], default="auto",
                    help="auto = faster-whisper if installed, else npx hyperframes if npx exists, else SKIPPED")
    ap.add_argument("--model", default="large-v3",
                    help="whisper model for the transcript (default large-v3, about a 3 GB download on first use; "
                         "small is ~0.5 GB but weaker on real voiceover)")
    ap.add_argument("--no-transcribe", action="store_true", help="Same as --transcriber none (reported as SKIPPED, not pass)")
    ap.add_argument("--outdir", help="Where to write the sheets and transcript (default: a new temp dir)")
    ap.add_argument("--min-audio-bps", type=int, default=100000, help="Fail under this audio bitrate (silent-audio bug)")
    args = ap.parse_args()

    if not shutil.which("ffprobe") or not shutil.which("ffmpeg"):
        print(f"{RED}FAIL: ffmpeg and ffprobe must be on PATH{RST}")
        return 2
    path = os.path.abspath(args.file)
    if not os.path.isfile(path):
        print(f"{RED}FAIL: no such file: {path}{RST}")
        return 2

    outdir = os.path.abspath(args.outdir) if args.outdir else tempfile.mkdtemp(prefix="verify-media-")
    os.makedirs(outdir, exist_ok=True)
    fails, warns = [], []
    transcript_missing = None  # set when a transcript was asked for and not produced

    print(f"{BOLD}=== VERIFY: {os.path.basename(path)} ==={RST}")

    # -- specs -------------------------------------------------------------------
    section("SPECS")
    dims = probe(path, "v:0", "stream=width,height").replace("\n", "x")
    sar = probe(path, "v:0", "stream=sample_aspect_ratio") or "n/a"
    fps = probe(path, "v:0", "stream=r_frame_rate")
    dur_s = probe(path, "", "format=duration")
    abps = probe(path, "a:0", "stream=bit_rate")
    dur = float(dur_s) if dur_s else 0.0
    print(f"  {dims or '?'} · SAR {sar} · {dur:.2f}s · {fps or '?'}fps")
    print(f"  audio: {abps or 'NO AUDIO STREAM'} bps")

    if args.expect:
        want = args.expect.lower().replace("×", "x")
        got = (dims or "").replace(",", "x")
        if got != want:
            fails.append(f"dimensions {got or 'none'} != expected {want}")
            print(f"  {RED}✗ expected {want}, got {got or 'none'}{RST}")
        else:
            print(f"  {GRN}✓ dimensions {got}{RST}")

    if sar not in ("1:1", "n/a", ""):
        # scale=1080:-2 on a 16:9 source yields SAR 1216:1215; concat with square-pixel renders then
        # fails outright. setsar=1 before concat.
        warns.append(f"SAR is {sar}, not 1:1 (concat with square-pixel sources will fail; use setsar=1)")
        print(f"  {YEL}⚠ SAR {sar}: not square pixels{RST}")

    if not abps:
        fails.append("no audio stream")
    elif not abps.isdigit():
        warns.append(f"audio bitrate not reported ({abps!r}); audio level UNVERIFIED")
    elif int(abps) < args.min_audio_bps:
        # ffmpeg's bare AAC default can render near-silent; always pass an explicit -b:a.
        fails.append(f"audio {abps} bps < {args.min_audio_bps} (the silent-audio bug)")
        print(f"  {RED}✗ audio bitrate too low{RST}")

    # -- sidecar check -------------------------------------------------------------
    section("SIDECAR CHECK", "(a same-basename subtitle beside the file = players double-render captions)")
    stem = os.path.splitext(path)[0]
    sidecars = [stem + ext for ext in (".ass", ".srt", ".vtt", ".ssa") if os.path.isfile(stem + ext)]
    if sidecars:
        for s in sidecars:
            print(f"  {RED}✗ {os.path.basename(s)}{RST}")
        fails.append(f"{len(sidecars)} same-basename subtitle sidecar(s) next to the media: rename them "
                     f"to a non-subtitle extension or players will draw them OVER burned-in captions")
    else:
        print(f"  {GRN}✓ none{RST}")

    # -- contact sheet -------------------------------------------------------------
    section("CONTACT SHEET", "<- LOOK AT THIS (whole duration, not one lucky frame)")
    sheet = os.path.join(outdir, "contact-sheet.png")
    times = []
    if args.at:
        try:
            times = sorted({float(t) for t in args.at.split(",") if t.strip()})
        except ValueError:
            fails.append(f"--at must be comma-separated seconds, got {args.at!r}")
        times = [t for t in times if 0 <= t < dur]
    if times:
        n = len(times)
        # First frame at/after each requested second. prev_pts is NAN on frame 0, so isnan()
        # lets t=0 select it. Commas inside a filter expression must be escaped (\,).
        pick = "select='" + "+".join(
            f"(isnan(prev_pts)+lt(prev_pts*TB\\,{t}))*gte(pts*TB\\,{t})" for t in times) + "'"
        spread = "at " + ", ".join(f"{t:g}s" for t in times)
    else:
        n = max(2, args.frames)
        rate = n / dur if dur > 0 else 0  # N frames spread evenly across the whole file
        pick = f"fps={rate:.6f}"
        spread = f"one every ~{dur/n:.1f}s" if dur > 0 else ""
    cols = min(4, n)  # --at can ask for fewer than 4: don't pad the sheet with empty slots
    rows = (n + cols - 1) // cols
    if dur > 0:
        vf = f"{pick},scale=260:-1,tile={cols}x{rows}"
        r = run(["ffmpeg", "-v", "error", "-i", path, "-vf", vf, "-frames:v", "1", sheet, "-y"])
        if os.path.isfile(sheet):
            print(f"  {sheet}")
            print(f"  {DIM}{n} frames · {cols}x{rows} · {spread}{RST}")
        else:
            fails.append("contact sheet failed to render: " + (r.stderr.strip()[:200] or "unknown"))
            print(f"  {RED}✗ FAILED{RST}")
    else:
        fails.append("could not read duration; contact sheet skipped")

    # -- phone sheet ---------------------------------------------------------------
    if args.phone and dur > 0:
        section("PHONE SHEET", "<- LOOK AT THIS (360 px wide: every must-read line has to read HERE)")
        phone = os.path.join(outdir, "phone-sheet.png")
        try:
            w, h = (int(x) for x in (dims or "0x0").replace(",", "x").split("x")[:2])
        except ValueError:
            w, h = 0, 0
        portrait = h > w > 0
        zones = ""
        if portrait:
            # Shorts UI zones: handle/title/pill at the bottom, the action rail on the right,
            # search/header at the top. Shaded, not masked, so you can see what sits under them.
            box = "color=red@0.35:t=fill"
            zones = (f",drawbox=x=0:y=0:w=iw:h=ih*0.14:{box}"
                     f",drawbox=x=0:y=ih*0.80:w=iw:h=ih*0.20:{box}"
                     f",drawbox=x=iw*0.88:y=ih*0.14:w=iw*0.12:h=ih*0.66:{box}")
        pcols = min(6 if portrait else 4, n)
        prows = (n + pcols - 1) // pcols
        vf = f"{pick},scale=360:-2{zones},tile={pcols}x{prows}"
        r = run(["ffmpeg", "-v", "error", "-i", path, "-vf", vf, "-frames:v", "1", phone, "-y"])
        if os.path.isfile(phone):
            print(f"  {phone}")
            note = " · red = Shorts UI zones: nothing must-read inside them" if portrait else ""
            print(f"  {DIM}{n} frames at 360 px wide{note}{RST}")
        else:
            warns.append("phone sheet failed to render: " + (r.stderr.strip()[:200] or "unknown"))
            print(f"  {YEL}⚠ FAILED{RST}")

    # -- silence map ---------------------------------------------------------------
    section("SILENCE MAP", "(gaps >= 0.4s: pacing/breath)")
    # silencedetect logs at INFO on stderr. `-v error` silently suppresses it and looks identical
    # to "no silence found". Do not add -v error here.
    r = run(["ffmpeg", "-i", path, "-af", "silencedetect=noise=-40dB:d=0.4", "-f", "null", "-"])
    starts = re.findall(r"silence_start: (-?[\d.]+)", r.stderr)
    ends = re.findall(r"silence_end: ([\d.]+) \| silence_duration: ([\d.]+)", r.stderr)
    if ends:
        for i, (e, d) in enumerate(ends):
            s = float(starts[i]) if i < len(starts) else float("nan")
            print(f"  {s:7.2f} -> {float(e):7.2f}   ({float(d):.2f}s)")
    else:
        print(f"  {DIM}no gaps >= 0.4s{RST}")

    # -- transcript ----------------------------------------------------------------
    section("TRANSCRIPT", "<- READ THIS (what the audio ACTUALLY says)")
    engine = "none" if args.no_transcribe else args.transcriber
    if engine == "auto":
        engine = ("faster-whisper" if have_faster_whisper()
                  else "hyperframes" if shutil.which("npx") else "unavailable")
    if engine == "none":
        print(f"  {YEL}SKIPPED (asked for no transcript): this is a SKIP, not a pass{RST}")
        warns.append("transcription skipped: audio content is UNVERIFIED")
    elif engine == "unavailable":
        print(f"  {RED}✗ no transcriber: pip3 install -r requirements-video.txt (faster-whisper), or install "
              f"Node for npx. --transcriber none skips this on purpose{RST}")
        transcript_missing = "no transcriber installed: audio content is UNVERIFIED"
    elif not abps:
        print(f"  {YEL}SKIPPED: no audio stream{RST}")
    elif engine == "faster-whisper" and not have_faster_whisper():
        print(f"  {RED}✗ faster-whisper is not installed (pip3 install -r requirements-video.txt){RST}")
        transcript_missing = "faster-whisper not installed: audio content is UNVERIFIED"
    elif engine == "hyperframes" and not shutil.which("npx"):
        print(f"  {RED}✗ npx not found (install Node){RST}")
        transcript_missing = "npx not found: audio content is UNVERIFIED"
    else:
        try:
            if engine == "faster-whisper":
                words = transcribe_faster_whisper(path, outdir, args.model)
            else:
                words = transcribe_hyperframes(path, outdir, args.model)
            text = " ".join(str(w.get("text", "")).strip() for w in words)
            print(f"  \"{text}\"")
            print(f"  {DIM}{len(words)} words · {dur:.1f}s · {engine} {args.model}{RST}")
            if dur > 10 and len(words) < dur / 4:
                warns.append(f"only {len(words)} words in {dur:.0f}s: either a quiet file or a transcriber "
                             f"failing silently; listen before trusting it")
        except Exception as e:  # noqa: BLE001  LOUD: never let a failed transcription look like a pass
            transcript_missing = f"transcription failed ({engine}): {str(e)[:200]}; audio content UNVERIFIED"
            print(f"  {RED}✗ FAILED{RST}")

    # -- verdict -------------------------------------------------------------------
    section("VERDICT")
    for w in warns:
        print(f"  {YEL}⚠ {w}{RST}")
    for f in fails:
        print(f"  {RED}✗ {f}{RST}")
    if transcript_missing:
        print(f"  {RED}✗ {transcript_missing}{RST}")
    if not fails and not warns and not transcript_missing:
        print(f"  {GRN}✓ specs/sidecar/audio clean{RST}")
    print(f"\n  {BOLD}This is NOT a pass until the contact sheet has been LOOKED AT")
    print(f"  and the transcript has been READ.{RST} Specs passing proves the file is a file.\n")
    if fails:
        return 1
    if transcript_missing:
        print(f"  {DIM}exit 3: the transcript was asked for and not produced{RST}\n")
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
