"""hello: the smallest vertical Short the tool-shorts engine builds. Three shots of marked-up narrator lines, one card.

In a line, *word* sets heavy black type and _word_ sets italic; the markers are stripped before the narrator reads it.
A visual is a code-drawn card from film.COMPONENTS (or this folder's components.py); its <name>_at moments are time
specs against the measured lines.

    cd engines/tool-shorts && python3 -I build.py examples/hello timeline film check
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))     # engines/tool-shorts
from plan_kit import SFX, V, VS, kshot, vis  # noqa: E402

TITLE = "Three Things This Engine Does"
NARRATOR = {"takes": "takes/"}   # your own recording: takes/001.wav, 002.wav, 003.wav (`build.py examples/hello takes`)
# NARRATOR = {"speed": 1.0}      # or VoiceStudio (see ../satire/README.md)
MUSIC = None                     # or {"file": "music/bed.wav"}, or {"prompt": "...", "seed": 1} (see ../satire/music.py)
WATERMARK = ""                   # optional small line at the bottom of every frame

SHOTS = [
    kshot("hook", ["This whole Short is *one file.*"], zone="center"),
    kshot("list", ["It does _three_ things."],
          visual=vis("bullets", items=["Times every word", "Draws every card", "Mixes the sound"],
                     i0_at=VS(0, 0.4), i1_at=V(0, 0.1), i2_at=V(0, 0.5), top=80),
          hold=2.2, sfx=[SFX("pop", V(0, 0.1))]),
    kshot("end", ["Change a line, and *everything* moves."], zone="center", hold=2.2),
]
