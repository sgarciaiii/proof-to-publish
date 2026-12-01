"""hello's vertical Short: one window of the long-form, re-composed at 1080x1920 from the same drawings (never a crop).

    python3 -I build.py examples/hello vertical idea vsheet idea vrender idea vfinish idea

Times are refs against the measured lines (SS/SE a shot's start/end, LS/LE a narrator line's start/end). Each shot in the
window says which part of the 1920x1080 design to show (full(k, cx, cy): design point (cx, cy) lands mid-frame at scale k)
and where each card goes: add() keeps it on its drawing, free() re-lays it in portrait pixels.
vfinish needs the long-form's out/final.mp4 (run render mix master first) and tools/shorts-cutter.py.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))     # engines/satire
from vertical import SE, SS, free, full, short  # noqa: E402

LIBRARY = None                   # finished Shorts go here; None = $SHORTS_LIBRARY, else out/library
CHANNEL = ""                     # a label written into plan.json

SHORTS = {
    "idea": short(SS("idea"), SE("idea"), title="One plan file. One drawing file.", shots={
        "idea": {"win": [full(1.0, 1000, 560)],
                 "cards": {"s02-g1": free("left:300px;top:420px;font-size:60px")}},
    }),
}
