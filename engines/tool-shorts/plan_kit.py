"""The vocabulary a tool-Short's plan.py is written in, on top of the satire engine's plan_api (V / VS / END / shot / SFX).

A Short is a list of shots. Each shot is a few narrator lines (the kinetic type IS the caption) plus at most one VISUAL,
a code-drawn card from film.py's component set. Lines carry their own type emphasis:

    "Type *one command*."      *word*  -> heavy black display weight (the keyword)
    "it's _called_ ..."        _word_  -> italic accent
    everything else            light grey connective words

The markers are stripped before the narrator reads the line. Times are specs against the measured lines, as in the satire engine.
"""
if __name__ == "__main__":                            # a module, not a command: say so before the imports
    import sys as _sys
    print(__doc__)
    print("This is a module of the tool-shorts engine; run it through build.py (python3 -I build.py --help).")
    _sys.exit(0 if _sys.argv[1:2] in (["-h"], ["--help"]) else 2)

import re
import sys
from pathlib import Path

# APPEND, never insert at 0: the satire engine has its own film.py, and build.py's `import film` must find this engine's
_SATIRE = str(Path(__file__).resolve().parent.parent / "satire")
if _SATIRE not in sys.path:
    sys.path.append(_SATIRE)
from plan_api import END, SFX, V, VS, card, shot  # noqa: E402,F401

_MARK = re.compile(r"[*_]")


def spoken(line):
    return _MARK.sub("", line)


def kshot(key, lines, visual=None, zone="top", gap=0.25, pre=0.15, post=0.45, sfx=(), hold=0.0):
    """key: a label for the sheet. lines: marked-up narrator lines. visual: vis(...) or None. zone: where the type sits,
    "top" (over a visual), "center" (no visual) or "low" (under a tall visual)."""
    cards = []
    n = len(lines)
    for i, ln in enumerate(lines):
        until = VS(i + 1, -0.02) if i + 1 < n else END(-0.05)
        cards.append(card("K", ln, at=VS(i), until=until, anim="none", zone=zone, end_at=V(i), cid=None))
    if visual:
        cards.append(visual)
    return shot(key, vo=[spoken(x) for x in lines], pre=pre, gap=gap, post=post + hold, cards=cards, sfx=list(sfx))


def vis(kind, at=VS(0), until=None, **kw):
    """A code-drawn visual card. Extra moments the component animates at are passed as <name>_at specs."""
    return card("X", kind, at=at, until=until, anim="none", kind=kind, **kw)
