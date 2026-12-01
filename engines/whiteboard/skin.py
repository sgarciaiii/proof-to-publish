"""Skins for the whiteboard engine.

A skin names colour ROLES (board, ink, problem, solution, highlight), never a
scene's hue: scenes ask for a role and the skin supplies the hex at trace time.

    skin.load("cream") -> dict with exactly the keys in KEYS

A new look is one new file in skins/ (skins/example.json documents each key; keys starting
with _ are notes and are ignored). Every failure is a SystemExit whose message states the cause and the fix.
"""
import json
import re
from pathlib import Path

SKINS_DIR = Path(__file__).resolve().parent / "skins"

ROLES = ("board", "ink", "problem", "solution", "highlight")
KEYS = ROLES + (
    "font", "hand", "music_db", "circuit_traces", "max_groups",
)
HEX = re.compile(r"#[0-9A-Fa-f]{6}")


def _slugs():
    return sorted(p.stem for p in SKINS_DIR.glob("*.json"))


def _is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def load(slug: str) -> dict:
    slugs = _slugs()
    if slug not in slugs:
        raise SystemExit(
            f"unknown skin {slug!r}: no {slug}.json in {SKINS_DIR}. "
            f"Use one of: {', '.join(slugs)}."
        )
    path = SKINS_DIR / f"{slug}.json"
    try:
        data = json.loads(path.read_text())
    except json.JSONDecodeError as e:
        raise SystemExit(f"skin {slug!r} is not valid JSON ({e}). Fix {path}.")

    where = f"skin {slug!r} ({path.name})"
    missing = [k for k in KEYS if k not in data]
    if missing:
        raise SystemExit(f"{where} is missing key(s): {', '.join(missing)}. Add them to {path}.")
    extra = [k for k in data if k not in KEYS and not k.startswith("_")]   # _keys are notes (see skins/example.json)
    if extra:
        raise SystemExit(
            f"{where} has unknown key(s): {', '.join(extra)}. "
            f"Remove them; the engine reads only {', '.join(KEYS)}."
        )

    for role in ROLES:
        if not (isinstance(data[role], str) and HEX.fullmatch(data[role])):
            raise SystemExit(
                f"{where}: {role} is {data[role]!r}, not a #RRGGBB hex colour. "
                f"Set {role} to a value like \"#0B0B0F\"."
            )
    if data["font"] != "Inter":
        raise SystemExit(
            f"{where}: font is {data['font']!r}, and Inter is the only font the engine ships (labels are traced from "
            f"fonts/Inter-Bold.ttf, so any other name would be a promise it cannot keep). "
            f"Fix: set font to \"Inter\"."
        )
    if data["hand"] not in ("dark", "light"):
        raise SystemExit(
            f"{where}: hand is {data['hand']!r}. Set hand to 'dark' or 'light' "
            f"(dark marker on a light board, chalk or white marker on a dark one)."
        )
    if not _is_number(data["music_db"]):
        raise SystemExit(f"{where}: music_db is {data['music_db']!r}, not a number. Use a dB value such as -24.")
    if not isinstance(data["circuit_traces"], bool):
        raise SystemExit(f"{where}: circuit_traces is {data['circuit_traces']!r}. Use true or false.")
    mg = data["max_groups"]
    if mg is not None and not (isinstance(mg, int) and not isinstance(mg, bool) and mg >= 1):
        raise SystemExit(f"{where}: max_groups is {mg!r}. Use null for no limit, or a whole number of 1 or more.")

    return {k: data[k] for k in KEYS}
