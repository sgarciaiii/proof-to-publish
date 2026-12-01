"""The final sound for one project: narration + the music bed ducked under every line + the plan's effects -> out/mix.wav.

Ducking is keyed to the narrator lines' exact times in beats.json (not to a loudness detector): the bed sits at
MUSIC_LUFS between lines and DUCK_DB lower under them, with a fast attack and a slow release, and lifts on the end card.
The master (master.sh) then sets the whole mix to -14 LUFS with one linear gain, so these levels are relative.
"""
if __name__ == "__main__":                            # a module, not a command: say so before the sibling imports
    import sys as _sys
    print(__doc__)
    print("This is a module of the satire engine; run it through build.py (python3 -I build.py --help).")
    _sys.exit(0 if _sys.argv[1:2] in (["-h"], ["--help"]) else 2)

import json
import re
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

import sfx

SR = 48000
VO_LUFS, MUSIC_LUFS, DUCK_DB, END_LIFT_DB, SFX_GAIN = -17.0, -27.0, -9.0, 4.0, 0.55


def lufs(path):
    r = subprocess.run(["ffmpeg", "-nostdin", "-i", str(path), "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True)
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    return float(m[-1])


def _onepole(x, up_s, down_s, rate):
    a_up, a_dn, y, out = np.exp(-1 / (up_s * rate)), np.exp(-1 / (down_s * rate)), 0.0, np.empty_like(x)
    for i, v in enumerate(x):
        a = a_up if v > y else a_dn
        y = a * y + (1 - a) * v
        out[i] = y
    return out


def build(ep):
    ep = Path(ep)
    data = json.loads((ep / "beats.json").read_text())
    dur, beats, n = data["dur"], data["beats"], int(round(data["dur"] * SR))
    out = ep / "out"
    out.mkdir(exist_ok=True)

    # narration: a gentle 3:1 compressor (the synthetic read peaks up to 20 dB over its level), set to VO_LUFS, then a
    # -4.4 dBFS limiter, so the master's limiter only ever touches the effects
    comp = out / "vo_comp.wav"
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(ep / "vo" / "vo.wav"), "-af",
                    "acompressor=threshold=0.063:ratio=3:attack=4:release=90", str(comp)], check=True)
    proc = out / "vo_proc.wav"
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(comp), "-af",
                    f"volume={VO_LUFS - lufs(comp):.2f}dB,alimiter=limit=0.6:attack=3:release=50:level=false", "-c:a", "pcm_f32le", str(proc)], check=True)
    vo, sr = sf.read(proc, dtype="float32")
    assert sr == SR
    vo = np.pad(vo, (0, max(0, n - len(vo))))[:n]

    bed_src = ep / "film" / "assets" / "music" / "bed.wav"
    music = np.zeros(n, dtype="float32")
    if bed_src.exists():
        bed48 = out / "bed48.wav"
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(bed_src), "-ar", str(SR), "-ac", "1", str(bed48)], check=True)
        m, _ = sf.read(bed48, dtype="float32")
        if len(m) < n:                                    # a bed shorter than the film: crossfade-loop it (np.tile left a hard seam)
            from music import loop_crossfade
            m = loop_crossfade(m, n, int(1.0 * SR))
        m = m[:n] * 10 ** ((MUSIC_LUFS - lufs(bed48)) / 20)
        # duck under every narrator line, from the plan's exact times (control signal at 1 kHz)
        rate = 1000
        act = np.zeros(int(dur * rate) + 1)
        for b in beats:
            for f in b["vo"]:
                act[int(max(0, f["t0"] - 0.12) * rate): int((f["t1"] + 0.2) * rate)] = 1.0
        act = _onepole(act, 0.07, 0.4, rate)
        gain_db = DUCK_DB * act
        end = [b for b in beats if b["key"] == "end"]
        if end:
            e0 = end[0]["t0"]
            k = np.clip((np.arange(len(gain_db)) / rate - e0) / 0.6, 0, 1)
            gain_db = gain_db + END_LIFT_DB * k
        g = 10 ** (np.interp(np.arange(n) / SR, np.arange(len(gain_db)) / rate, gain_db) / 20)
        fade = np.minimum(1, np.arange(n) / (0.4 * SR)) * np.minimum(1, (n - np.arange(n)) / (0.7 * SR))
        music = m * g * fade

    fx = np.zeros(n, dtype="float32")
    for b in beats:
        for s in b["sfx"]:
            x = sfx.load(s["name"]) * s["vol"] * SFX_GAIN
            i = int(s["t"] * SR)
            fx[i:i + len(x)] += x[:max(0, n - i)]

    mix = vo + music + fx
    sf.write(out / "mix.wav", np.stack([mix, mix], axis=1), SR, subtype="FLOAT")
    peak = 20 * np.log10(max(1e-9, float(np.abs(mix).max())))
    print(f"mix: {dur:.2f} s, narration {VO_LUFS} LUFS, bed {MUSIC_LUFS} LUFS ducked {DUCK_DB} dB, {sum(len(b['sfx']) for b in beats)} effects, peak {peak:.1f} dBFS"
          + ("" if bed_src.exists() else "  (no music bed)"))
