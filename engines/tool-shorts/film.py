"""beats.json -> <short>/film/index.html: a native 1080x1920 HyperFrames page in the tool-Short look.

The look: an off-white canvas with a faint dot grid,
kinetic type that IS the caption (light grey connective words, heavy black keywords, italic accents, a few words at a
time on the narrator's clock), and code-drawn cards that float in on big soft shadows. One accent colour. No canvas, no
generator: every visual is DOM/SVG drawn here, so it is sharp at any size and re-renders identically.

Every element is a timed clip with a stable id; all motion is one paused GSAP timeline (HyperFrames' render contract).
Generated: edit the Short's plan.py or this file, never index.html.
"""
if __name__ == "__main__":                            # a module, not a command: say so before the imports
    import sys as _sys
    print(__doc__)
    print("This is a module of the tool-shorts engine; run it through build.py (python3 -I build.py --help).")
    _sys.exit(0 if _sys.argv[1:2] in (["-h"], ["--help"]) else 2)

import hashlib
import html
import json
import re
import shutil
from pathlib import Path

W, H = 1080, 1920
ACCENT = "#D9774F"
FILL = "#B4532F"          # white text on it is 4.8:1; ACCENT under white was 3.1:1
PROTO = Path(__file__).resolve().parent.parent / "satire" / "proto"   # hyperframes.json + package.json (pinned CLI)


def esc(s):
    return html.escape(s, quote=True)


class Page:
    def __init__(self):
        self.clips, self.tw, self.n = [], [], 0

    def uid(self, p):
        self.n += 1
        return f"{p}{self.n}"

    def clip(self, cid, t0, t1, track, inner, cls="", style=""):
        self.clips.append(f'      <div id="{cid}" class="clip {cls}" data-start="{t0:.3f}" data-duration="{max(0.05, t1 - t0):.3f}" '
                          f'data-track-index="{track}" style="{style}">{inner}</div>')

    def t(self, s):
        self.tw.append(s)

    def rise(self, sel, at, dy=70, d=0.45):
        self.t(f'tl.fromTo("{sel}", {{ opacity: 0, y: {dy}, scale: 0.96 }}, {{ opacity: 1, y: 0, scale: 1, duration: {d}, ease: "power3.out" }}, {at:.3f});')

    def pop(self, sel, at, d=0.32):
        self.t(f'tl.fromTo("{sel}", {{ opacity: 0, scale: 0.6 }}, {{ opacity: 1, scale: 1, duration: {d}, ease: "back.out(1.8)" }}, {at:.3f});')

    def fade_in(self, sel, at, d=0.25):
        self.t(f'tl.fromTo("{sel}", {{ opacity: 0 }}, {{ opacity: 1, duration: {d}, ease: "power2.out" }}, {at:.3f});')

    def fade_out(self, sel, at, d=0.2):
        self.t(f'tl.to("{sel}", {{ opacity: 0, duration: {d}, ease: "power2.in" }}, {at:.3f});')


# ---------------------------------------------------------------- kinetic type

TOK = re.compile(r"\*([^*]+)\*|_([^_]+)_|(\S+)")


def tokens(line):
    """-> [(word, style)] with style in light | bold | ital; a marked phrase splits into words of the same style."""
    out = []
    for m in TOK.finditer(line):
        txt, st = (m.group(1), "bold") if m.group(1) else (m.group(2), "ital") if m.group(2) else (m.group(3), "light")
        out += [(w, st) for w in txt.split()]
    return out


def chunks(words, cap=6):
    """split a line's words into on-screen groups: break after , . ? ! or at `cap` words."""
    g, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= cap or w[0][-1] in ",.?!":
            g.append(cur); cur = []
    if cur:
        g.append(cur)
    if len(g) > 1 and len(g[-1]) == 1 and len(g[-2]) < cap:   # no orphan word
        g[-2] += g.pop()
    return g


ZONES = {"top": (250, 640), "center": (640, 1240), "low": (1330, 1640)}


def kinetic(pg, c):
    words = tokens(c["text"])
    t0, t_end, t1 = c["t0"], c["end_at"], c["t1"]
    wts = [len(w) + 3 for w, _ in words]
    tot, acc, times = sum(wts), 0.0, []
    for x in wts:                                   # each word lands as the narrator reaches it (character-weighted)
        times.append(t0 + (t_end - t0) * acc / tot)
        acc += x
    y0, y1 = ZONES[c["zone"]]
    groups = chunks(list(zip(words, times)))
    for gi, grp in enumerate(groups):
        g0 = grp[0][1] - 0.05
        g1 = groups[gi + 1][0][1] - 0.06 if gi + 1 < len(groups) else t1
        opening = gi == 0 and t0 < 0.5             # frame 0 is the feed thumbnail: the hook is already there
        if opening:
            g0 = 0.0
        span = (g1 - g0) * 0.55                    # all words in by 55% of the window, so the whole phrase reads
        n = len(grp)
        grp = [(w, g0 + span * k / max(1, n - 1) if n > 1 else g0) for k, (w, _) in enumerate(grp)]
        cid = pg.uid("k")
        spans = []
        for wi, ((w, st), _) in enumerate(grp):
            spans.append(f'<span id="{cid}-{wi}" class="w {st}">{esc(w)}</span>')
        pg.clip(cid, g0, g1, 2, "".join(spans), cls="ktype",
                style=f"top:{y0}px;height:{y1 - y0}px")
        for wi, (_, at) in enumerate(grp):
            if opening:
                continue
            pg.t(f'tl.fromTo("#{cid}-{wi}", {{ opacity: 0, y: 26 }}, {{ opacity: 1, y: 0, duration: 0.22, ease: "power3.out" }}, {max(g0, at - 0.04):.3f});')
        push(pg, cid, g0, g1, 1.05)
        pg.fade_out(f"#{cid}", g1 - 0.14, 0.12)


# ---------------------------------------------------------------- code-drawn components
# each returns inner HTML for a 1080 x VH box and adds its own tweens. ids are prefixed with the card id.

VH = 860


def phone(inner, w=430, h=860, x=None, y=0, cid=""):
    x = (W - w) // 2 if x is None else x
    return (f'<div class="phone" id="{cid}" style="left:{x}px;top:{y}px;width:{w}px;height:{h}px">'
            f'<div class="notch"></div><div class="screen">{inner}</div></div>')


def laptop(inner, x, y, w=620, cid=""):
    h = int(w * 0.62)
    return (f'<div class="laptop" id="{cid}" style="left:{x}px;top:{y}px;width:{w}px">'
            f'<div class="lid" style="height:{h}px"><div class="lscreen">{inner}</div></div><div class="base"></div></div>')


def term_lines(lines, cid):
    return "".join(f'<div class="tl" id="{cid}-l{i}">{l}</div>' for i, l in enumerate(lines))


def qr_svg(seed, n=25, px=10):
    h = hashlib.sha256(seed.encode()).digest() * 40
    r = []
    for yy in range(n):
        for xx in range(n):
            fin = any(ax <= xx < ax + 7 and ay <= yy < ay + 7 for ax, ay in ((0, 0), (n - 7, 0), (0, n - 7)))
            if fin:
                lx, ly = (xx % (n - 7)) if xx >= n - 7 else xx, (yy % (n - 7)) if yy >= n - 7 else yy
                lx, ly = min(lx, 6), min(ly, 6)
                on = lx in (0, 6) or ly in (0, 6) or (2 <= lx <= 4 and 2 <= ly <= 4)
            else:
                on = h[yy * n + xx] % 2 == 0
            if on:
                r.append(f'<rect x="{xx * px}" y="{yy * px}" width="{px}" height="{px}"/>')
    s = n * px
    return f'<svg viewBox="0 0 {s} {s}" width="{s}" height="{s}" fill="#111">{"".join(r)}</svg>'


def C_desk(pg, c, cid):
    """the problem: a laptop stuck on a permission prompt, an empty chair."""
    lap = laptop(f'<div class="code dim">{term_lines(["$ refactor the billing module", "  editing 14 files…", ""], cid)}</div>'
                 f'<div class="prompt" id="{cid}-p">Allow edit to <b>invoice.ts</b>?<br><span>Yes</span><span>No</span></div>', 230, 120)
    chair = (f'<svg id="{cid}-c" class="chair" viewBox="0 0 200 260" width="200" style="left:440px;top:560px">'
             '<rect x="40" y="10" width="120" height="120" rx="22" fill="#d9d9d6"/><rect x="20" y="130" width="160" height="34" rx="14" fill="#c8c8c4"/>'
             '<rect x="94" y="164" width="12" height="60" fill="#b5b5b0"/><rect x="40" y="224" width="120" height="10" rx="5" fill="#b5b5b0"/></svg>')
    pg.pop(f"#{cid}-p", c["prompt_at"])
    pg.t(f'tl.to("#{cid}-p", {{ boxShadow: "0 0 0 10px rgba(217,119,79,0.35)", duration: 0.5, yoyo: true, repeat: 5, ease: "sine.inOut" }}, {c["prompt_at"] + 0.3:.3f});')
    return lap + chair


def C_split(pg, c, cid):
    """runs here / steers here."""
    lap = laptop(f'<div class="code">{term_lines(["<i>●</i> claude  · my-project", "  reading src/…", "  running tests ✓"], cid)}</div>', 40, 150, w=520, cid=f"{cid}-lap")
    ph = phone('<div class="app"><div class="apphd">Claude <b>Code</b></div><div class="bub me">ship the fix</div>'
               '<div class="bub">On it. Running tests…</div></div>', w=300, h=600, x=700, y=110, cid=f"{cid}-ph")
    lab = (f'<div class="tag" id="{cid}-a" style="left:150px;top:590px">your code <b>stays here</b></div>'
           f'<div class="tag" id="{cid}-b" style="left:720px;top:740px">you <b>steer here</b></div>'
           f'<svg class="link" id="{cid}-ln" viewBox="0 0 160 40" width="160" style="left:555px;top:380px"><path d="M4 20 H150" stroke="{ACCENT}" stroke-width="5" stroke-dasharray="10 10"/><path d="M138 8 L154 20 L138 32" fill="none" stroke="{ACCENT}" stroke-width="5"/></svg>')
    pg.rise(f"#{cid}-lap", c["t0"])
    pg.rise(f"#{cid}-ph", c["phone_at"])
    pg.fade_in(f"#{cid}-ln", c["phone_at"] + 0.2)
    pg.pop(f"#{cid}-a", c["stays_at"])
    pg.pop(f"#{cid}-b", c["steer_at"])
    return lap + ph + lab


def C_qr(pg, c, cid):
    """one command -> QR -> the session in the app."""
    term = (f'<div class="term" id="{cid}-t" style="left:90px;top:40px;width:900px;height:430px"><div class="dots"><i></i><i></i><i></i></div>'
            f'<div class="tl cmd">$ <span id="{cid}-cmd"></span></div>'
            f'<div class="qrbox" id="{cid}-q">{qr_svg(cid)}</div></div>')
    ph = phone(f'<div class="app"><div class="apphd">Claude <b>Code</b></div><div class="sess" id="{cid}-s"><i>●</i> my-project<br><small>Remote Control · connected</small></div></div>',
               w=330, h=640, x=375, y=520, cid=f"{cid}-ph")
    cmd = json.dumps("claude remote-control")
    pg.t(f'tl.to({{ p: 0 }}, {{ p: 1, duration: 0.9, ease: "none", onUpdate() {{ const s = {cmd}; '
         f'document.getElementById("{cid}-cmd").textContent = s.slice(0, Math.round(this.progress() * s.length)); }} }}, {c["t0"] + 0.15:.3f});')
    pg.pop(f"#{cid}-q", c["qr_at"])
    pg.rise(f"#{cid}-ph", c["scan_at"], dy=200)
    pg.pop(f"#{cid}-s", c["open_at"])
    return term + ph


def C_bullets(pg, c, cid):
    items = c["items"]
    rows = "".join(f'<div class="bl" id="{cid}-i{i}"><span class="spk">✦</span>{esc(t)}</div>' for i, t in enumerate(items))
    icons = c.get("icons", "")
    for i in range(len(items)):
        pg.t(f'tl.fromTo("#{cid}-i{i}", {{ opacity: 0, x: -40 }}, {{ opacity: 1, x: 0, duration: 0.3, ease: "power3.out" }}, {c[f"i{i}_at"]:.3f});')
    return f'<div class="blist" style="top:{c.get("top", 120)}px">{rows}</div>{icons}'


def C_photo(pg, c, cid):
    ph = phone(f'<div class="cam"><div class="vf" id="{cid}-vf"><div class="wb">whiteboard<br>sketch</div></div><div class="shut" id="{cid}-sh"></div></div>',
               w=330, h=640, x=70, y=110, cid=f"{cid}-ph")
    term = (f'<div class="term" id="{cid}-t" style="left:470px;top:180px;width:540px;height:460px"><div class="dots"><i></i><i></i><i></i></div>'
            f'<div class="tl">&gt; build this screen</div><div class="thumb" id="{cid}-th">🖼 sketch.jpg</div>'
            f'<div class="tl dimt" id="{cid}-r">Got it. Matching the layout…</div></div>')
    pg.rise(f"#{cid}-ph", c["t0"])
    pg.t(f'tl.fromTo("#{cid}-sh", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.06, yoyo: true, repeat: 1 }}, {c["snap_at"]:.3f});')
    pg.rise(f"#{cid}-t", c["send_at"] - 0.2)
    pg.t(f'tl.fromTo("#{cid}-th", {{ opacity: 0, x: -420, scale: 0.5 }}, {{ opacity: 1, x: 0, scale: 1, duration: 0.5, ease: "power3.out" }}, {c["send_at"]:.3f});')
    pg.fade_in(f"#{cid}-r", c["sees_at"])
    return ph + term


def C_agents(pg, c, cid):
    rows = ""
    for i, (name, pct) in enumerate([("write tests", 0.8), ("update docs", 0.45), ("refactor auth", 0.6)]):
        rows += (f'<div class="job" id="{cid}-j{i}"><div class="jn">{name}</div><div class="bar"><b id="{cid}-b{i}" style="width:{int(pct * 100)}%"></b></div>'
                 + (f'<div class="stop" id="{cid}-x">Stop</div>' if i == 2 else "") + "</div>")
    ph = phone(f'<div class="app"><div class="apphd">Background <b>tasks</b></div>{rows}</div>', w=430, h=820, cid=f"{cid}-ph")
    pg.rise(f"#{cid}-ph", c["t0"])
    for i in range(3):
        pg.t(f'tl.fromTo("#{cid}-b{i}", {{ scaleX: 0.2 }}, {{ scaleX: 1, transformOrigin: "left center", duration: 2.4, ease: "none" }}, {c["t0"] + 0.2 + i * 0.15:.3f});')
    pg.pop(f"#{cid}-x", c["stop_at"] - 0.5)
    pg.t(f'tl.to("#{cid}-x", {{ backgroundColor: "#111", color: "#fff", scale: 0.92, duration: 0.12 }}, {c["stop_at"]:.3f});')
    pg.t(f'tl.to("#{cid}-j2", {{ opacity: 0.35, duration: 0.3 }}, {c["stop_at"] + 0.15:.3f});')
    return ph


def C_reconnect(pg, c, cid):
    lap = laptop(f'<div class="zz" id="{cid}-z">z z z</div>', 230, 120, cid=f"{cid}-lap")
    wifi = (f'<svg id="{cid}-w" class="wifi" viewBox="0 0 120 100" width="150" style="left:465px;top:560px">'
            '<path d="M10 40 Q60 0 110 40" fill="none" stroke="#111" stroke-width="9" stroke-linecap="round"/>'
            '<path d="M28 58 Q60 30 92 58" fill="none" stroke="#111" stroke-width="9" stroke-linecap="round"/>'
            '<circle cx="60" cy="80" r="9" fill="#111"/>'
            f'<path id="{cid}-wx" d="M18 10 L102 94" stroke="{ACCENT}" stroke-width="10" stroke-linecap="round"/></svg>')
    ok = f'<div class="pill ok" id="{cid}-ok" style="left:330px;top:720px">● Reconnected</div>'
    pg.rise(f"#{cid}-lap", c["t0"])
    pg.t(f'tl.fromTo("#{cid}-z", {{ opacity: 0, y: 20 }}, {{ opacity: 1, y: -10, duration: 0.6, ease: "sine.out" }}, {c["t0"] + 0.2:.3f});')
    pg.pop(f"#{cid}-w", c["wifi_at"])
    pg.fade_out(f"#{cid}-z", c["ok_at"] - 0.1)
    pg.fade_out(f"#{cid}-wx", c["ok_at"] - 0.1)
    pg.pop(f"#{cid}-ok", c["ok_at"])
    return lap + wifi + ok


def C_notif(pg, c, cid):
    lock = (f'<div class="lock"><div class="clock">9:41</div>'
            f'<div class="nt" id="{cid}-n1"><div class="ni">C</div><div><b>Claude Code</b><br>Tests finished. 142 passed.</div></div>'
            f'<div class="nt" id="{cid}-n2"><div class="ni">C</div><div><b>Claude Code</b><br>Needs a decision: run the migration?</div></div>'
            f'<div class="reply" id="{cid}-r">Yes, go ahead</div></div>')
    ph = phone(lock, w=430, h=860, cid=f"{cid}-ph")
    pg.rise(f"#{cid}-ph", c["t0"])
    for k in ("n1", "n2"):
        pg.t(f'tl.fromTo("#{cid}-{k}", {{ opacity: 0, y: -120 }}, {{ opacity: 1, y: 0, duration: 0.45, ease: "back.out(1.4)" }}, {c[k + "_at"]:.3f});')
    pg.pop(f"#{cid}-r", c["reply_at"])
    return ph


def C_ports(pg, c, cid):
    box = (f'<div class="mac" id="{cid}-m">your<br><b>machine</b></div>'
           f'<div class="cloud" id="{cid}-c">Anthropic<br><b>API</b></div>'
           f'<svg class="arrows" viewBox="0 0 400 260" width="400" style="left:340px;top:300px">'
           f'<g id="{cid}-out"><path d="M10 70 H370" stroke="#111" stroke-width="8"/><path d="M350 50 L380 70 L350 90" fill="none" stroke="#111" stroke-width="8"/>'
           f'<text x="190" y="40" text-anchor="middle" font-size="32" font-family="Helvetica Neue">outbound only</text></g>'
           f'<g id="{cid}-in"><path d="M380 190 H30" stroke="#bbb" stroke-width="8" stroke-dasharray="14 12"/><path d="M50 170 L20 190 L50 210" fill="none" stroke="#bbb" stroke-width="8"/>'
           f'<path id="{cid}-x" d="M170 150 L230 230 M230 150 L170 230" stroke="{ACCENT}" stroke-width="12" stroke-linecap="round"/></g></svg>')
    pg.rise(f"#{cid}-m", c["t0"])
    pg.rise(f"#{cid}-c", c["t0"] + 0.15)
    pg.fade_in(f"#{cid}-out", c["out_at"])
    pg.fade_in(f"#{cid}-in", c["in_at"])
    pg.pop(f"#{cid}-x", c["in_at"] + 0.35)
    return box


def C_plans(pg, c, cid):
    names = ["Pro", "Max", "Team", "Enterprise"]
    pills = "".join(f'<div class="plan{" pro" if n == "Pro" else ""}" id="{cid}-p{i}">{n}</div>' for i, n in enumerate(names))
    for i in range(len(names)):
        pg.pop(f"#{cid}-p{i}", c["t0"] + 0.12 * i)
    pg.t(f'tl.to("#{cid}-p0", {{ backgroundColor: "{FILL}", color: "#fff", scale: 1.15, duration: 0.3, ease: "back.out(2)" }}, {c["pro_at"]:.3f});')
    return f'<div class="plans">{pills}</div>'


def C_hero(pg, c, cid):
    """the hook: a phone driving a laptop."""
    lap = laptop(f'<div class="code">{term_lines(["<i>●</i> claude  · working", "  ✓ src/api.ts", "  ✓ src/db.ts", "  … src/ui.tsx"], cid)}</div>', 60, 260, w=600, cid=f"{cid}-lap")
    ph = phone('<div class="app"><div class="apphd">Claude <b>Code</b></div><div class="bub me">add dark mode</div><div class="bub">Editing 3 files…</div></div>',
               w=300, h=600, x=700, y=40, cid=f"{cid}-ph")
    for i in range(1, 4):
        pg.fade_in(f"#{cid}-l{i}", c["t0"] + 0.8 + 0.5 * i)
    return lap + ph


def C_chair(pg, c, cid):
    chair = (f'<svg id="{cid}-c" viewBox="0 0 200 260" width="300" style="position:absolute;left:390px;top:200px">'
             '<rect x="40" y="10" width="120" height="120" rx="22" fill="#d9d9d6"/><rect x="20" y="130" width="160" height="34" rx="14" fill="#c8c8c4"/>'
             '<rect x="94" y="164" width="12" height="60" fill="#b5b5b0"/><rect x="40" y="224" width="120" height="10" rx="5" fill="#b5b5b0"/></svg>')
    pg.rise(f"#{cid}-c", c["t0"])
    return chair


COMPONENTS = {"desk": C_desk, "split": C_split, "qr": C_qr, "bullets": C_bullets, "photo": C_photo, "agents": C_agents,
              "reconnect": C_reconnect, "notif": C_notif, "ports": C_ports, "plans": C_plans, "hero": C_hero, "chair": C_chair}


def local_components(ep):
    """<short>/components.py may add its own cards: COMPONENTS = {kind: C_fn} and CSS = "...". Keeps one Short's cards
    out of this shared file, so several Shorts can be built at once without editing it."""
    f = Path(ep) / "components.py"
    if not f.exists():
        return {}, ""
    import importlib.util
    spec = importlib.util.spec_from_file_location(f"components_{Path(ep).name.replace('-', '_')}", f)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return getattr(m, "COMPONENTS", {}), getattr(m, "CSS", "")


def visual(pg, c, extra=None):
    cid = pg.uid("v")
    top = c.get("y", 700)
    if c["t0"] < 0.5:
        c["t0"] = 0.0
    inner = {**COMPONENTS, **(extra or {})}[c["kind"]](pg, c, cid)
    inner = f'<div class="safe">{inner}</div>'      # every card inside the Shorts safe box (clear of the right rail + bottom UI)
    pg.clip(cid, c["t0"], c["t1"], 1, inner, cls="vis", style=f"top:{top}px;height:{VH}px")
    if c["t0"] > 0:
        pg.fade_in(f"#{cid}", c["t0"], 0.15)
    push(pg, cid, c["t0"], c["t1"], 1.04)
    pg.fade_out(f"#{cid}", c["t1"] - 0.2, 0.18)


def push(pg, cid, t0, t1, to):
    """the camera never stops: one slow linear push-in across the clip (the reference keeps every card drifting)."""
    pg.t(f'tl.fromTo("#{cid}", {{ scale: 1 }}, {{ scale: {to}, duration: {t1 - t0:.3f}, ease: "none" }}, {t0:.3f});')


# ---------------------------------------------------------------- page

def project_files(film, pid, title):
    (film / "assets").mkdir(parents=True, exist_ok=True)
    for f in ("hyperframes.json", "package.json"):
        if not (film / f).exists():
            shutil.copyfile(PROTO / f, film / f)
    if not (film / "meta.json").exists():
        (film / "meta.json").write_text(json.dumps({"id": pid, "name": title}, indent=2) + "\n")


def build(ep, watermark=""):
    ep = Path(ep)
    data = json.loads((ep / "beats.json").read_text())
    DUR, beats = data["dur"], data["beats"]
    film = ep / "film"
    project_files(film, ep.name, data["title"])
    pg = Page()
    extra, css = local_components(ep)
    for b in beats:
        for c in b["cards"]:
            kinetic(pg, c) if c["reg"] == "K" else visual(pg, c, extra)
    if watermark:
        pg.clip("wm", 0, DUR, 3, esc(watermark), cls="wm")
    pg.clip("end-fade", DUR - 0.5, DUR, 6, '<div id="end-fade-k"></div>', style="inset:0")
    pg.t(f'tl.fromTo("#end-fade-k", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.45, ease: "power1.in" }}, {DUR - 0.5:.3f});')
    shutil.copyfile(ep / "vo" / "vo.wav", film / "assets/vo.wav")
    audio = f'      <audio id="vo" class="clip" data-start="0" data-duration="{DUR}" data-track-index="8" data-volume="1" src="assets/vo.wav"></audio>'
    page = (TEMPLATE.replace("@@CLIPS@@", "\n".join(pg.clips)).replace("@@AUDIO@@", audio)
            .replace("@@TWEENS@@", "\n      ".join(pg.tw)).replace("@@DUR@@", f"{DUR}").replace("@@ACCENT@@", ACCENT).replace("@@FILL@@", FILL)
            .replace("@@TITLE@@", html.escape(data["title"])).replace("@@LOCALCSS@@", css))
    (film / "index.html").write_text(page)
    print(f"index.html: {len(pg.clips)} clips, {len(pg.tw)} tweens, {DUR} s")


TEMPLATE = """<!doctype html>
<!-- GENERATED by engines/tool-shorts/film.py from ../beats.json (@@TITLE@@). Edit plan.py / film.py, never this. -->
<html lang="en" data-resolution="portrait">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1080, height=1920" />
    <script src="https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"></script>
    <style>
      * { margin: 0; padding: 0; box-sizing: border-box; }
      html, body { width: 1080px; height: 1920px; overflow: hidden; background: #F6F6F3; }
      #root { position: relative; width: 100%; height: 100%; font-family: "Helvetica Neue", Helvetica, Arial, sans-serif; color: #111;
        background: radial-gradient(circle, rgba(0,0,0,0.09) 1.6px, transparent 1.8px) 0 0 / 44px 44px, radial-gradient(ellipse at 50% 45%, #FFFFFF 0%, #F1F1EE 75%); }
      .clip { position: absolute; left: 0; width: 1080px; }
      .ktype { display: flex; flex-wrap: wrap; justify-content: center; align-content: center; align-items: baseline; gap: 6px 18px; padding: 0 150px; text-align: center; z-index: 3; }
      .w { display: inline-block; line-height: 1.05; }
      .w.light { font-size: 52px; font-weight: 400; color: #8C8C88; }
      .w.bold { font-size: 92px; font-weight: 800; color: #111; letter-spacing: -1.5px; }
      .w.ital { font-size: 70px; font-weight: 600; font-style: italic; color: #111; }
      .vis { z-index: 1; }
      .safe { position: absolute; left: 60px; top: 0; width: 1080px; height: 860px; transform: scale(0.78); transform-origin: 0 0; }
      .safe > * { position: absolute; }
      .phone { background: #111; border-radius: 56px; padding: 16px; box-shadow: 0 50px 90px rgba(0,0,0,0.22), 0 12px 24px rgba(0,0,0,0.12); }
      .notch { position: absolute; top: 26px; left: 50%; width: 110px; height: 28px; margin-left: -55px; background: #000; border-radius: 16px; z-index: 2; }
      .screen { width: 100%; height: 100%; background: #FAFAF8; border-radius: 42px; overflow: hidden; position: relative; }
      .app { padding: 76px 20px 0; font-size: 28px; }
      .apphd { font-size: 30px; color: #777; margin-bottom: 22px; } .apphd b { color: #111; }
      .bub { background: #EEEEEA; border-radius: 22px; padding: 14px 18px; margin: 10px 0; max-width: 88%; }
      .bub.me { background: @@FILL@@; color: #fff; margin-left: auto; }
      .sess { background: #fff; border-radius: 20px; padding: 18px; box-shadow: 0 8px 24px rgba(0,0,0,0.10); font-size: 30px; font-weight: 600; }
      .sess i, .code i { color: #3BB273; font-style: normal; } .sess small { font-weight: 400; color: #666; font-size: 28px; }
      .laptop { position: absolute; } .lid { background: #1B1B1D; border-radius: 22px 22px 6px 6px; padding: 16px; box-shadow: 0 50px 90px rgba(0,0,0,0.22); }
      .lscreen { width: 100%; height: 100%; background: #0E0F12; border-radius: 8px; position: relative; overflow: hidden; }
      .base { height: 22px; margin: 0 -40px; background: linear-gradient(#D4D4D0, #A9A9A4); border-radius: 0 0 22px 22px; }
      .code { padding: 22px; font-family: Menlo, monospace; font-size: 28px; color: #D8D8D2; line-height: 1.6; } .code.dim { opacity: 0.55; }
      .tl { font-family: Menlo, monospace; font-size: 28px; color: #D8D8D2; line-height: 1.6; white-space: pre; }
      .dimt { color: #8FD3A6; }
      .prompt { position: absolute; left: 40px; right: 40px; bottom: 34px; background: #fff; color: #111; border-radius: 16px; padding: 18px 22px; font-size: 28px; }
      .prompt span { display: inline-block; margin: 12px 14px 0 0; padding: 6px 22px; border-radius: 10px; background: #EEE; font-weight: 700; }
      .chair { position: absolute; }
      .tag { background: #fff; border-radius: 40px; padding: 16px 30px; font-size: 32px; color: #666; box-shadow: 0 18px 40px rgba(0,0,0,0.14); white-space: nowrap; }
      .tag b { color: #111; }
      .link { position: absolute; }
      .term { background: #0E0F12; border-radius: 22px; padding: 64px 34px 30px; box-shadow: 0 50px 90px rgba(0,0,0,0.24); }
      .dots { position: absolute; top: 24px; left: 26px; display: flex; gap: 10px; } .dots i { width: 16px; height: 16px; border-radius: 50%; background: #555; }
      .cmd { font-size: 34px; color: #fff; }
      .qrbox { position: absolute; right: 40px; top: 120px; background: #fff; padding: 14px; border-radius: 10px; }
      .blist { left: 120px; right: 80px; }
      .bl { font-size: 64px; font-weight: 700; margin: 38px 0; display: flex; align-items: center; gap: 30px; }
      .spk { color: @@FILL@@; font-size: 54px; }   /* FILL, not ACCENT: the accent is 2.9:1 on the canvas, under the 3:1 floor */
      .cam { position: absolute; inset: 0; background: #222; }
      .vf { position: absolute; left: 24px; right: 24px; top: 90px; height: 380px; background: #EDEBE4; border-radius: 12px; display: flex; align-items: center; justify-content: center; }
      .wb { font-style: italic; font-weight: 700; font-size: 34px; color: #2C5BA8; text-align: center; transform: rotate(-4deg); }
      .shut { position: absolute; inset: 0; background: #fff; opacity: 0; }
      .thumb { display: inline-block; margin: 14px 0; background: #EDEBE4; color: #333; border-radius: 12px; padding: 18px 22px; font-size: 30px; }
      .job { background: #fff; border-radius: 20px; padding: 20px; margin: 16px 0; box-shadow: 0 8px 24px rgba(0,0,0,0.08); position: relative; }
      .jn { font-size: 30px; font-weight: 600; margin-bottom: 12px; }
      .bar { height: 12px; background: #EEE; border-radius: 6px; overflow: hidden; } .bar b { display: block; height: 100%; background: @@ACCENT@@; }
      .stop { position: absolute; right: 18px; top: 14px; padding: 6px 18px; border-radius: 12px; border: 3px solid #111; font-weight: 700; font-size: 28px; }
      .zz { position: absolute; left: 0; right: 0; top: 40%; text-align: center; font-size: 60px; font-weight: 700; color: #6B6E7A; letter-spacing: 10px; }
      .wifi { position: absolute; }
      .pill { position: absolute; background: #fff; border-radius: 50px; padding: 18px 40px; font-size: 40px; font-weight: 700; box-shadow: 0 18px 40px rgba(0,0,0,0.14); white-space: nowrap; }
      .pill.ok { color: #2E9B5F; }
      .lock { position: absolute; inset: 0; background: linear-gradient(160deg, #3A3F55, #1C1E29); padding: 70px 18px 0; }
      .clock { text-align: center; color: #fff; font-size: 92px; font-weight: 300; margin-bottom: 40px; }
      .nt { display: flex; gap: 14px; background: rgba(255,255,255,0.92); border-radius: 26px; padding: 18px; margin: 16px 0; font-size: 28px; line-height: 1.3; }
      .ni { flex: 0 0 52px; height: 52px; border-radius: 14px; background: @@FILL@@; color: #fff; font-weight: 800; font-size: 30px; display: flex; align-items: center; justify-content: center; }
      .reply { margin: 22px auto 0; width: 80%; text-align: center; background: @@FILL@@; color: #fff; border-radius: 40px; padding: 16px; font-size: 30px; font-weight: 700; }
      .mac, .cloud { top: 300px; width: 300px; height: 260px; border-radius: 30px; background: #fff; box-shadow: 0 40px 80px rgba(0,0,0,0.16);
        display: flex; align-items: center; justify-content: center; text-align: center; font-size: 34px; color: #777; line-height: 1.25; }
      .mac b, .cloud b { color: #111; font-size: 44px; } .mac { left: 50px; } .cloud { left: 730px; }
      .arrows { position: absolute; }
      .plans { position: absolute; left: 0; right: 0; top: 260px; display: flex; flex-wrap: wrap; justify-content: center; gap: 28px; padding: 0 80px; }
      .plan { background: #fff; border-radius: 60px; padding: 26px 54px; font-size: 52px; font-weight: 800; box-shadow: 0 20px 44px rgba(0,0,0,0.14); }
      .wm { top: 1820px; height: 40px; text-align: center; font-size: 28px; color: rgba(0,0,0,0.22); z-index: 4; }
      #end-fade-k { position: absolute; inset: 0; background: #000; }
@@LOCALCSS@@
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="@@DUR@@" data-width="1080" data-height="1920">
@@CLIPS@@
@@AUDIO@@
    </div>
    <script>
      (function () {
        var tl = gsap.timeline({ paused: true });
      @@TWEENS@@
        tl.set({}, {}, @@DUR@@);
        window.__timelines = window.__timelines || {};
        window.__timelines["main"] = tl;
      })();
    </script>
  </body>
</html>
"""
