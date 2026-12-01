"""hello: the smallest project the satire engine builds. Three shots, two narrator lines each, a few cards.

Every time is a spec against the narrator's measured lines (V = a line's end, VS = its start, END = the shot's end), so a
reworded line moves everything after it. Drawings: film/assets/js/scenes.js, one function per shot key.
Coordinates are the 1920x1080 frame; the picture is 96..984 high (the kit's letterbox).

    cd engines/satire && python3 -I build.py examples/hello timeline film check
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))     # engines/satire
from plan_api import A, G, SFX, V, VS, card, shot  # noqa: E402

TITLE = "Hello, Engine"
NARRATOR = {"takes": "takes/"}   # your own recording: takes/001.wav, 002.wav, ... one per line (`build.py <project> takes`)
# NARRATOR = {"speed": 1.0}      # or VoiceStudio: narrator/ref.wav beside the engine, or this project's own narrator/ folder
MUSIC = None                     # or {"file": "music/bed.wav"}, or {"prompt": "...", "seed": 1} (MusicGen, see music.py)

SHOTS = [
    shot("intro",
         vo=["This is a narrated film, drawn entirely in code.",
             "Every word you see is timed to the voice."],
         ev={"look": V(0)},
         cards=[A("drawn in code", V(0, -0.8), style="left:1180px;top:230px")],
         sfx=[SFX("pop", VS(1))]),
    shot("idea",
         vo=["One plan file. One drawing file.",
             ("That is the whole project.", 0.6)],
         ev={"guru": VS(1)},
         cards=[G("Wait, that's it?", VS(1, 0.3), style="left:1080px;top:250px")],
         sfx=[SFX("ding", V(1))]),
    shot("end", vo=[], dur=3.0,
         cards=[card("T", "HELLO", 0.2, anim="slam"),
                card("D", "made with the satire engine", 0.7)]),
]
