"""The vocabulary a project's plan.py is written in. A project is a list of SHOTS; every time inside a shot is a
SPEC, resolved against the narrator's measured line lengths by timeline.py, so nothing is typed in absolute seconds.

Time specs (relative to the shot):
    1.2                      seconds after the shot starts
    V(i)  / V(i, 0.3)        when narrator line i of this shot ENDS (+ offset)
    VS(i) / VS(i, -0.1)      when narrator line i STARTS (+ offset)
    END(-0.4)                the shot's end (+ offset; the shot's end is known only after its lines are placed)

A narrator line is a str, or (str, gap_before_seconds) for a deliberate comic pause, or (str, gap, shown) when the
captions must read differently from what is spoken (a bleeped word: spoken "Easy.", shown "[bleep] Easy.").
Card registers: A aside (the side-comment track), G a speech bubble (light), M a second speech bubble (warm), L any label (style given), and the end card
T (title), D (diagnosis), C (command). Cards run to END(-0.1) unless `until` says otherwise; `keep=True` cuts instead of fading.
anim: fade | pop | slam | stamp | drop | type | count | strike | none
"""
if __name__ == "__main__":                            # a module, not a command: say so before the sibling imports
    import sys as _sys
    print(__doc__)
    print("This is a module of the satire engine; run it through build.py (python3 -I build.py --help).")
    _sys.exit(0 if _sys.argv[1:2] in (["-h"], ["--help"]) else 2)


def V(i, off=0.0):
    return ("vo", i, "end", off)


def VS(i, off=0.0):
    return ("vo", i, "start", off)


def END(off=0.0):
    return ("end", off)


def shot(key, vo=(), pre=0.5, gap=0.4, post=1.2, dur=None, cards=(), sfx=(), ev=None, music=None):
    """key: the scenes.js draw function. pre: silence before the first line. post: hold after the last line.
    dur: a minimum length (for shots with no lines). ev: named times the drawing needs, e.g. {"stamp": V(0, 0.2)}.
    sfx: [(name, at, volume)]. music: optional (name, at) markers for the mix."""
    return dict(key=key, vo=list(vo), pre=pre, gap=gap, post=post, dur=dur, cards=list(cards), sfx=list(sfx),
                ev=dict(ev or {}), music=music)


def card(reg, text, at=0.25, until=None, style="", anim="fade", cls="", keep=False, cid=None, **kw):
    return dict(reg=reg, text=text, at=at, until=until, style=style, anim=anim, cls=cls, keep=keep, cid=cid, **kw)


def A(text, at, style="", **kw):
    return card("A", text, at, style=style, **kw)


def G(text, at, style="", **kw):
    return card("G", text, at, style=style, anim=kw.pop("anim", "pop"), **kw)


def M(text, at, style="", **kw):
    return card("M", text, at, style=style, anim=kw.pop("anim", "pop"), **kw)


def L(text, at, style="", anim="fade", **kw):
    return card("L", text, at, style=style, anim=anim, **kw)


def SFX(name, at, vol=1.0, caption=None):
    return (name, at, vol, caption)
