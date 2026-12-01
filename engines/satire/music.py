"""The music bed for one project -> <project>/film/assets/music/bed.wav. Optional: mix.py runs without a bed.

plan.py chooses, through MUSIC:
    MUSIC = None                               no bed (also when MUSIC is absent)
    MUSIC = {"file": "music/my-track.wav"}     your own licensed track (path relative to the project), crossfade-looped
                                               to the film's length by mix.py when it is shorter
    MUSIC = {"prompt": "...", "seed": 7}       a local MusicGen seed (facebook/musicgen-small, <=28 s), crossfade-looped
                                               to the film's length. Needs torch + transformers; first run downloads
                                               the weights. Sampling on the Apple GPU is not bit-identical across runs,
                                               so keep the copy you like.

LICENSING: the musicgen-small WEIGHTS are CC-BY-NC 4.0 (non-commercial; the code is MIT). Whether its output can sit
under a monetized video is your call, not this engine's. Use {"file": ...} or no music when in doubt.
"""
if __name__ == "__main__":                            # a module, not a command: say so before the sibling imports
    import sys as _sys
    print(__doc__)
    print("This is a module of the satire engine; run it through build.py (python3 -I build.py --help).")
    _sys.exit(0 if _sys.argv[1:2] in (["-h"], ["--help"]) else 2)

import math
import shutil
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

SEED_S, TOKEN_RATE, XF_S = 28.0, 50, 1.0


def loop_crossfade(seed, target_len, xf):
    if seed.shape[0] >= target_len:
        return seed[:target_len]
    t = np.linspace(0.0, 1.0, xf, dtype="float32")
    fo, fi = np.cos(t * math.pi / 2), np.sin(t * math.pi / 2)
    out = seed.copy()
    while out.shape[0] < target_len:
        out = np.concatenate([out[:-xf], out[-xf:] * fo + seed[:xf] * fi, seed[xf:]])
    return out[:target_len]


def build(ep, cfg, dur):
    outdir = Path(ep) / "film" / "assets" / "music"
    path = outdir / "bed.wav"
    if not cfg:
        print("music: plan.py has no MUSIC; no bed (the mix runs without one)")
        return None
    outdir.mkdir(parents=True, exist_ok=True)
    if cfg.get("file"):
        src = Path(ep) / cfg["file"]
        if not src.exists():
            raise SystemExit(f"music: MUSIC['file'] points at {src}, which does not exist")
        if shutil.which("ffmpeg") is None:
            raise SystemExit("music: ffmpeg is needed to read your track")
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(src), "-ac", "1", "-ar", "48000", str(path)], check=True)
        print(f"bed: your track {src.name} -> {path}")
        return path
    import torch
    from transformers import AutoProcessor, MusicgenForConditionalGeneration
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    processor = AutoProcessor.from_pretrained("facebook/musicgen-small")
    model = MusicgenForConditionalGeneration.from_pretrained("facebook/musicgen-small").to(device).eval()
    sr = int(model.config.audio_encoder.sampling_rate)
    torch.manual_seed(cfg["seed"])
    inputs = processor(text=[cfg["prompt"]], padding=True, return_tensors="pt").to(device)
    with torch.no_grad():
        audio = model.generate(**inputs, max_new_tokens=int(math.ceil(SEED_S * TOKEN_RATE)), do_sample=True)
    seed = audio[0, 0].detach().float().cpu().numpy()
    seed *= 0.89 / max(1e-6, float(np.abs(seed).max()))
    bed = loop_crossfade(seed, int(round((dur + 1.0) * sr)), int(XF_S * sr))
    k = int(0.05 * sr); bed[:k] *= np.linspace(0, 1, k, dtype="float32")
    sf.write(path, bed, sr)
    print(f"bed: {bed.shape[0] / sr:.1f} s @ {sr} Hz on {device} (seed {SEED_S:.0f} s) -> {path}")
    return path
