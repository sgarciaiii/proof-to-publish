"""Sound effects, every one synthesized here in numpy with a fixed seed, so every build is identical. No sample files,
no downloads, nothing from the network.

    python3 -I sfx.py            # (re)writes sfx/*.wav for every name
As a module: load(name) -> float32 stereo array at 48 kHz, peak-normalized to -3 dBFS.
"""
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfilt

SR = 48000
HERE = Path(__file__).resolve().parent
OUT = HERE / "sfx"


def _t(d):
    return np.arange(int(SR * d)) / SR


def _bp(x, lo, hi, order=4):
    return sosfilt(butter(order, [lo, hi], btype="band", fs=SR, output="sos"), x)


def _lp(x, hi, order=4):
    return sosfilt(butter(order, hi, btype="low", fs=SR, output="sos"), x)


def _env(n, a=0.002, d=0.1):
    t = np.arange(n) / SR
    return np.minimum(1, t / max(a, 1e-4)) * np.exp(-t / max(d, 1e-4))


def _place(out, x, t):
    i = int(t * SR)
    out[i:i + len(x)] += x[:max(0, len(out) - i)]


def tick(r):
    n = int(SR * 0.05); t = np.arange(n) / SR
    return (np.sin(2 * np.pi * 3200 * t) * 0.6 + r.standard_normal(n) * 0.3) * _env(n, 0.0005, 0.008)


def stamp(r):
    t = _t(0.35); f = 55 + 120 * np.exp(-t * 30)
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(len(t), 0.002, 0.09)
    slap = _bp(r.standard_normal(len(t)), 800, 4000) * _env(len(t), 0.0005, 0.02)
    return body * 1.0 + slap * 0.8


def scribble(r):
    out = np.zeros(int(SR * 0.42))
    for k, (s, d) in enumerate([(0.0, 0.11), (0.14, 0.1), (0.27, 0.12)]):
        n = int(SR * d); t = np.arange(n) / SR
        sq = _bp(r.standard_normal(n), 1800, 5200) * np.sin(np.pi * t / d) ** 0.7
        sq *= 1 + 0.6 * np.sin(2 * np.pi * (38 + 9 * k) * t)
        _place(out, sq * 0.7, s)
    return out


def sparkle(r):
    out = np.zeros(int(SR * 0.9))
    for k, f in enumerate([2093, 2637, 3136, 3951, 4699]):
        n = int(SR * 0.5); t = np.arange(n) / SR
        _place(out, np.sin(2 * np.pi * f * t) * _env(n, 0.001, 0.12) * 0.35, k * 0.07)
    return out


def typing(r):
    out = np.zeros(int(SR * 1.5)); t = 0.0
    while t < 1.35:
        n = int(SR * 0.03)
        _place(out, _bp(r.standard_normal(n), 1500, 6000) * _env(n, 0.0005, 0.006) * r.uniform(0.5, 1.0), t)
        t += r.uniform(0.045, 0.11)
    return out


def shutter(r):
    out = np.zeros(int(SR * 2.0))
    for k in range(16):
        for dt in (0.0, 0.035):
            n = int(SR * 0.025)
            _place(out, _bp(r.standard_normal(n), 2000, 7000) * _env(n, 0.0003, 0.005) * 0.8, k * 0.11 + dt)
    return out


def whoosh(r):
    n = int(SR * 0.45); t = np.arange(n) / SR
    x = r.standard_normal(n); y = np.zeros(n)
    for a, b in [(0, 0.15), (0.15, 0.3), (0.3, 0.45)]:
        i0, i1 = int(a * SR), int(b * SR)
        fc = 600 + 3500 * np.sin(np.pi * ((a + b) / 2) / 0.45)
        y[i0:i1] = _bp(x, fc * 0.6, min(fc * 1.6, 20000))[i0:i1]
    return y * np.sin(np.pi * t / 0.45) ** 1.5


def copier(r):
    n = int(SR * 0.6); t = np.arange(n) / SR
    hum = np.sign(np.sin(2 * np.pi * 110 * t)) * 0.08
    sweep = _bp(r.standard_normal(n), 400, 2400) * 0.35
    shape = np.sin(np.pi * np.minimum(1, t / 0.5)) ** 0.8
    out = (hum + sweep) * shape
    k = int(SR * 0.08); _place(out, _bp(r.standard_normal(k), 200, 1500) * _env(k, 0.001, 0.02) * 0.9, 0.5)
    return out


def lock(r):
    out = np.zeros(int(SR * 0.2))
    for s, f in [(0.0, 2600), (0.04, 3900)]:
        n = int(SR * 0.06); t = np.arange(n) / SR
        _place(out, (np.sin(2 * np.pi * f * t) * 0.5 + _bp(r.standard_normal(n), 2000, 8000) * 0.5) * _env(n, 0.0003, 0.012), s)
    return out


def crash(r):
    n = int(SR * 1.4); t = np.arange(n) / SR
    noise = _lp(r.standard_normal(n), 5000) * _env(n, 0.001, 0.25)
    metal = sum(np.sin(2 * np.pi * f * t + r.uniform(0, 6)) * _env(n, 0.001, d) for f, d in [(523, 0.5), (1371, 0.35), (2177, 0.3), (3301, 0.2)]) * 0.25
    thump = np.sin(2 * np.pi * np.cumsum(50 + 90 * np.exp(-t * 25)) / SR) * _env(n, 0.002, 0.12)
    out = noise * 0.7 + metal + thump
    for s in (0.18, 0.31, 0.47):                                   # bits still falling
        k = int(SR * 0.08); _place(out, _bp(r.standard_normal(k), 1500, 6000) * _env(k, 0.0005, 0.02) * 0.4, s)
    return out


def fan(r):
    n = int(SR * 2.2); t = np.arange(n) / SR
    f = 300 + 1700 * (t / 2.2) ** 1.6
    whine = np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.25
    air = _bp(r.standard_normal(n), 300, 3000) * (0.2 + 0.5 * t / 2.2)
    return (whine + air) * np.minimum(1, t / 0.2) * np.minimum(1, (2.2 - t) / 0.1)


def printer(r):
    out = np.zeros(int(SR * 1.6))
    for k in range(26):
        n = int(SR * 0.02)
        _place(out, (_bp(r.standard_normal(n), 900, 5000) * 0.6 + np.sin(2 * np.pi * 180 * np.arange(n) / SR) * 0.3) * _env(n, 0.0005, 0.007), k * 0.055)
    return out


def ding(r):
    out = np.zeros(int(SR * 1.5))
    for s in (0.0, 0.32):
        n = int(SR * 1.0); t = np.arange(n) / SR
        _place(out, sum(np.sin(2 * np.pi * f * t) * a for f, a in [(2210, 0.5), (3080, 0.3), (5240, 0.15)]) * _env(n, 0.001, 0.35), s)
    return out


def paper(r):
    n = int(SR * 0.25); t = np.arange(n) / SR
    return _bp(r.standard_normal(n), 1200, 7000) * np.sin(np.pi * t / 0.25) * 0.5


def bleep(r):
    """the broadcast censor tone: 1 kHz, 0.5 s, 5 ms edges so it doesn't click."""
    n = int(SR * 0.5); t = np.arange(n) / SR
    edge = np.minimum(1, np.minimum(t, t[::-1]) / 0.005)
    return np.sin(2 * np.pi * 1000 * t) * edge


def pop(r):
    """a cartoon pop: a fast downward pitch sweep with a tiny noise puff."""
    t = _t(0.12); f = 900 * np.exp(-t * 28) + 260
    tone = np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(len(t), 0.0008, 0.035)
    return tone + _bp(r.standard_normal(len(t)), 1000, 5000) * _env(len(t), 0.0003, 0.006) * 0.4


def click(r):
    """a UI click: two short bright transients."""
    out = np.zeros(int(SR * 0.06))
    for s, a in ((0.0, 1.0), (0.012, 0.5)):
        n = int(SR * 0.02)
        _place(out, _bp(r.standard_normal(n), 2500, 9000) * _env(n, 0.0002, 0.003) * a, s)
    return out


def key(r):
    """one keyboard key press: a click on a soft low body."""
    n = int(SR * 0.09); t = np.arange(n) / SR
    body = np.sin(2 * np.pi * 190 * t) * _env(n, 0.001, 0.02) * 0.5
    return body + _bp(r.standard_normal(n), 1800, 7000) * _env(n, 0.0003, 0.008)


def thud(r):
    """a soft bass impact."""
    t = _t(0.7); f = 38 + 70 * np.exp(-t * 18)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(len(t), 0.002, 0.22) + _lp(r.standard_normal(len(t)), 400) * _env(len(t), 0.001, 0.04) * 0.5


def hit(r):
    """a harder bass impact with a crack on top."""
    t = _t(0.9); f = 45 + 110 * np.exp(-t * 22)
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(len(t), 0.001, 0.3)
    crack = _bp(r.standard_normal(len(t)), 600, 6000) * _env(len(t), 0.0004, 0.03)
    return body + crack * 0.7


def riser(r):
    """a 2 s rising noise sweep that stops dead (lands on the hit)."""
    n = int(SR * 2.0); t = np.arange(n) / SR
    x = r.standard_normal(n); y = np.zeros(n); seg = int(SR * 0.1)
    for i0 in range(0, n, seg):
        fc = 300 + 5000 * (i0 / n) ** 2
        y[i0:i0 + seg] = _bp(x, fc * 0.7, min(fc * 1.4, 20000))[i0:i0 + seg]
    tone = np.sin(2 * np.pi * np.cumsum(200 + 900 * (t / 2.0) ** 2) / SR) * 0.25
    return (y + tone) * (t / 2.0) ** 1.5


def softclick(r):
    """a quiet, dull click."""
    n = int(SR * 0.04)
    return _bp(r.standard_normal(n), 800, 3500) * _env(n, 0.0003, 0.004) * 0.6


# SEED ORDER IS LOAD-BEARING: each effect's seed is its index here, so a new effect is APPENDED, never sorted in.
# Inserting one shifts every later effect's seed and silently changes the sound of every film already made.
ORDER = sorted(("tick", "stamp", "scribble", "sparkle", "typing", "shutter", "whoosh", "copier", "lock", "crash", "fan", "printer",
                "ding", "paper")) + ["bleep", "pop", "click", "key", "thud", "hit", "riser", "softclick"]
SYNTH = {k: globals()[k] for k in ORDER}


def make_all():
    OUT.mkdir(exist_ok=True)
    for i, (name, fn) in enumerate(SYNTH.items()):
        x = fn(np.random.default_rng(1000 + i)).astype("float32")
        x *= 10 ** (-3 / 20) / max(1e-6, float(np.abs(x).max()))
        sf.write(OUT / f"{name}.wav", x, SR, subtype="PCM_16")
    print(f"{len(SYNTH)} effects -> {OUT}")


def load(name):
    if name not in SYNTH:
        raise SystemExit(f"unknown sound effect {name!r}; known: {', '.join(ORDER)}")
    path = OUT / f"{name}.wav"
    if not path.exists():
        make_all()
    x, sr = sf.read(path, dtype="float32")
    if x.ndim > 1:
        x = x.mean(axis=1)
    assert sr == SR, (name, sr)
    x *= 10 ** (-3 / 20) / max(1e-6, float(np.abs(x).max()))
    return x

if __name__ == "__main__":
    if sys.argv[1:2] in (["-h"], ["--help"]):
        print(__doc__)
        print("Run with no arguments to (re)build every effect into sfx/. Names, in seed order: " + ", ".join(ORDER))
        sys.exit(0)
    make_all()
